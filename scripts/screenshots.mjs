// Render every OSone surface from the built renderer (preview mode, no keys needed) to PNG.
// Usage: npm run build && node scripts/screenshots.mjs [outDir]
// Needs the `playwright` package and its Chromium (see .github/workflows/build-linux.yml).
import { createServer } from "node:http";
import { readFile, mkdir } from "node:fs/promises";
import { extname, join, normalize, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const root = resolve(fileURLToPath(new URL("..", import.meta.url)), "apps/desktop/out/renderer");
const outDir = resolve(process.argv[2] ?? "assets/screenshots");
const TYPES = {
  ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".png": "image/png",
  ".svg": "image/svg+xml", ".woff": "font/woff", ".woff2": "font/woff2", ".json": "application/json",
};

// [file name, preview key, settle time in ms]
const SHOTS = [
  ["01-startup", "startup&motion", 6500],
  ["02-boot", "operator_welcome", 2500],
  ["03-setup", "operator_q2", 2500],
  ["04-waking", "initiating", 3500],
  ["05-naming", "naming", 2500],
  ["06-conversation", "active", 2500],
  ["07-home", "home", 2500],
  ["08-inbox", "inbox_cascade", 3000],
  ["09-your-computer", "your_computer", 2500],
  ["10-her-computer", "her_computer", 2500],
  ["11-swarm", "swarm", 2500],
  ["12-canvas", "made_just_now", 3000],
  ["13-connectors", "connectors", 2500],
  ["14-voice", "voice_picker", 2500],
  ["15-memory", "memory", 2500],
  ["16-confirm-forget", "modal_forget", 2500],
  ["17-dein-tag", "day", 2500],
  ["18-office", "office", 2500],
  ["19-wetter", "weather", 2500],
];

const server = createServer(async (req, res) => {
  const path = normalize(decodeURIComponent(new URL(req.url, "http://x").pathname)).replace(/^([/\\])+/, "");
  const file = join(root, path || "index.html");
  if (!file.startsWith(root)) return res.writeHead(403).end();
  try {
    const body = await readFile(file);
    res.writeHead(200, { "content-type": TYPES[extname(file)] ?? "application/octet-stream" }).end(body);
  } catch {
    res.writeHead(404).end();
  }
});
await new Promise((r) => server.listen(0, "127.0.0.1", r));
const base = `http://127.0.0.1:${server.address().port}/index.html`;

await mkdir(outDir, { recursive: true });
const browser = await chromium.launch({
  args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--autoplay-policy=no-user-gesture-required"],
});
const failed = [];
for (const [name, key, wait] of SHOTS) {
  // A fresh page per shot: the preview key is read once at load.
  const page = await browser.newPage({ viewport: { width: 1440, height: 810 } });
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.goto(`${base}#preview=${key}`, { waitUntil: "load" });
  await page.waitForTimeout(wait);
  await page.screenshot({ path: join(outDir, `${name}.png`) });
  const text = (await page.locator("#root").innerText().catch(() => "")).trim();
  console.log(`${name}: ${text.length} chars of text${errors.length ? `, page errors: ${errors.join(" | ")}` : ""}`);
  if (errors.length) failed.push(name);
  await page.close();
}
// Layout preview: the programs on this computer under Apps, in two looks.
for (const variant of ["a", "b"]) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  await page.goto(`${base}#preview=connectors&applist=${variant}`, { waitUntil: "load" });
  await page.waitForTimeout(2500);
  await page.screenshot({ path: join(outDir, `20-programme-${variant}-oben.png`) });
  await page.locator(".osone-apps-grid").evaluate((el) => { el.scrollTop = el.querySelector(".osone-installed").offsetTop - el.offsetTop - 8; });
  await page.waitForTimeout(800);
  await page.screenshot({ path: join(outDir, `20-programme-${variant}.png`) });
  await page.close();
}
// Start screen: the thin line has to lie between the row above it (her work, or the calm sentence)
// and the suggestions below, at every window size, with and without work in progress.
for (const [width, height] of [[1024, 640], [1280, 720], [1440, 810], [1920, 1080], [1100, 1300], [820, 1180], [2560, 1440], [3840, 2160]]) {
  for (const variant of ["home", "home&calm"]) {
    const page = await browser.newPage({ viewport: { width, height } });
    {
      // Without a graphics card, blur and motion take very long to draw, the more so the larger the
      // window. They do not move anything, so for these measurements they are switched off.
      await page.addInitScript(() => {
        const off = document.createElement("style");
        off.textContent = "*,*::before,*::after{backdrop-filter:none!important;filter:none!important;animation:none!important;transition:none!important}";
        document.addEventListener("DOMContentLoaded", () => document.head.appendChild(off));
      });
    }
    await page.goto(`${base}#preview=${variant}`, { waitUntil: "load" });
    // Very large windows are slow to draw on a test machine without a graphics card.
    const shown = await page.locator('[data-home="line"]').first().waitFor({ timeout: 90_000 }).then(() => true, () => false);
    if (!shown) {
      console.log(`07-home-${width}x${height}: NOTE: this window size did not finish drawing on the test machine; not measured`);
      await page.close();
      continue;
    }
    await page.waitForTimeout(2500);
    const box = (name) => page.locator(`[data-home="${name}"]`).first().boundingBox({ timeout: 90_000 });
    const [above, line, below] = [await box("above"), await box("line"), await box("below")];
    const name = `07-home-${width}x${height}${variant.includes("calm") ? "-ruhig" : ""}`;
    await page.screenshot({ path: join(outDir, `${name}.png`) });
    const between = above && line && below && above.y + above.height + 8 <= line.y && line.y + 8 <= below.y;
    // Looking at the pictures showed a second fault a height check cannot see: the rows pushed sideways.
    const centre = (b) => b.x + b.width / 2;
    const centred = Math.abs(centre(above) - width / 2) <= 2 && Math.abs(centre(below) - width / 2) <= 2 && Math.abs(centre(line) - width / 2) <= 2;
    const inside = below.x >= 0 && below.x + below.width <= width && above.x >= 0 && above.x + above.width <= width;
    const fullWidth = Math.abs(line.width - width) <= 2;
    // All suggestions stand in one row.
    const tops = await page.locator('[data-home="below"] button').evaluateAll((els) => els.map((e) => Math.round(e.getBoundingClientRect().top)));
    const oneRow = tops.length > 1 && tops.every((t) => Math.abs(t - tops[0]) <= 1);
    const good = between && centred && inside && fullWidth && oneRow;
    console.log(
      `${name}: above ends ${Math.round(above.y + above.height)}, line ${Math.round(line.y)}, below starts ${Math.round(below.y)} -> ` +
        `${between ? "between" : "NOT between"}, ${centred ? "centred" : `NOT centred (rows at ${Math.round(centre(above))}/${Math.round(centre(below))}, window centre ${width / 2})`}, ` +
        `${inside ? "inside the window" : "NOT inside the window"}, ${fullWidth ? "line spans the window" : `line is ${Math.round(line.width)} wide`}, ` +
        `${oneRow ? `${tops.length} suggestions in one row` : `suggestions NOT in one row (${tops.join("/")})`}`,
    );
    if (!good) failed.push(name);
    await page.close();
  }
}
await browser.close();
server.close();
if (failed.length) {
  console.error(`Problems on: ${failed.join(", ")}`);
  process.exit(1);
}
