// The real window against the real services: join the conversation like the app does, open the
// Karten tab, write to One and wait for her written answer. Also visits every tab and fails on
// any screen that reports an error.
// Usage: node scripts/live_ui_test.mjs <outDir>   (needs OSONE_CLIENT_TOKEN and the running services)
import { createServer } from "node:http";
import { readFile, mkdir } from "node:fs/promises";
import { extname, join, normalize, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const root = resolve(fileURLToPath(new URL("..", import.meta.url)), "apps/desktop/out/renderer");
const outDir = resolve(process.argv[2] ?? "live-shots");
const orchestratorUrl = process.env.ORCHESTRATOR_URL ?? "http://127.0.0.1:8787";
const clientToken = process.env.OSONE_CLIENT_TOKEN ?? "";
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".png": "image/png", ".svg": "image/svg+xml", ".woff2": "font/woff2", ".json": "application/json", ".mp3": "audio/mpeg", ".wav": "audio/wav" };

const server = createServer(async (req, res) => {
  const path = normalize(decodeURIComponent(new URL(req.url, "http://x").pathname)).replace(/^([/\\])+/, "");
  const file = join(root, path || "index.html");
  if (!file.startsWith(root)) return res.writeHead(403).end();
  try {
    res.writeHead(200, { "Content-Type": TYPES[extname(file)] ?? "application/octet-stream" }).end(await readFile(file));
  } catch {
    res.writeHead(404).end();
  }
});
await new Promise((r) => server.listen(5173, "127.0.0.1", r));
await mkdir(outDir, { recursive: true });

const api = (method, path, body) =>
  fetch(`${orchestratorUrl}${path}`, { method, headers: { Authorization: `Bearer ${clientToken}`, "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined });
// Past the first-run interview: One herself answers.
console.log("profile:", (await api("PATCH", "/osone/profile", { onboarded: true, name: "Test" })).status);

const browser = await chromium.launch({ args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--autoplay-policy=no-user-gesture-required"] });
const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, permissions: ["microphone"] });
await context.addInitScript((config) => {
  window.osone = { config };
}, { orchestratorUrl, clientToken, version: "test" });
const page = await context.newPage();
const problems = [];
page.on("pageerror", (e) => problems.push(`page error: ${e.message}`));
page.on("console", (m) => m.type() === "error" && console.log("  console:", m.text().slice(0, 240)));

let ok = true;
const fail = (why) => {
  ok = false;
  console.log("FAILED:", why);
};
try {
  await page.goto("http://127.0.0.1:5173/index.html");
  await page.getByPlaceholder("Dein Vorname").waitFor({ timeout: 60_000 });
  await page.getByPlaceholder("Dein Vorname").fill("Test");
  await page.keyboard.press("Enter");
  await page.locator("nav.osone-dock").waitFor({ timeout: 90_000 });
  console.log("joined the conversation; tab bar is there");
  await page.screenshot({ path: `${outDir}/live-1-conversation.png` });

  // Every tab opens without an error screen.
  const tabs = await page.locator("nav.osone-dock button").allTextContents();
  console.log("tabs:", tabs.join(" | "));
  for (const tab of tabs) {
    await page.locator("nav.osone-dock button", { hasText: new RegExp(`^${tab}$`) }).click();
    await page.waitForTimeout(1200);
    const broken = await page.getByText("Diese Ansicht hat einen Fehler").count();
    if (broken) fail(`tab ${tab}: ${await page.locator("code").first().textContent()}`);
    if (tab === "Browser") await page.locator("nav.osone-dock button", { hasText: /^Browser$/ }).click(); // close it again
  }

  // Karten: write to One, her answer has to appear as text.
  await page.locator("nav.osone-dock button", { hasText: /^Karten$/ }).click();
  const field = page.getByPlaceholder(/Nachricht an .* schreiben/);
  await field.waitFor({ timeout: 15_000 });
  await field.fill("Hallo, sag bitte kurz Guten Tag.");
  await page.keyboard.press("Enter");
  await page.locator(".osone-chat-line.user").first().waitFor({ timeout: 10_000 });
  console.log("my line is shown:", await page.locator(".osone-chat-line.user p").first().textContent());
  try {
    await page.locator(".osone-chat-line.one").first().waitFor({ timeout: 180_000 });
    await page.waitForTimeout(6000);
    const lines = await page.locator(".osone-chat-line").evaluateAll((els) => els.map((e) => e.innerText.replace(/\n/g, " ⏎ ")));
    console.log("chat:\n  " + lines.join("\n  "));
    if (!(await page.locator(".osone-chat-line.one small").first().textContent())?.includes("Modell")) fail("the answering AI is not named");
  } catch {
    fail("One's answer did not appear in the Karten tab");
  }
  await page.screenshot({ path: `${outDir}/live-2-karten.png` });

  // The line is still there after leaving and coming back.
  await page.locator("nav.osone-dock button", { hasText: /^Reden$/ }).click();
  await page.locator("nav.osone-dock button", { hasText: /^Karten$/ }).click();
  if ((await page.locator(".osone-chat-line").count()) < 2) fail("the chat history was lost when switching tabs");
} catch (e) {
  fail(String(e).slice(0, 400));
  await page.screenshot({ path: `${outDir}/live-failed.png` }).catch(() => undefined);
}
for (const p of problems) fail(p);
await browser.close();
server.close();
process.exit(ok ? 0 : 1);
