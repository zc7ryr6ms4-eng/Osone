// End-to-end check of Office: the orchestrator starts Euro-Office, creates documents in the
// folder, the editor opens them in a real browser, text is typed and saved back to the file.
// Usage: node scripts/office/e2e.mjs <outDir>   (needs OSONE_CLIENT_TOKEN, a running orchestrator)
import { mkdir, stat } from "node:fs/promises";
import { resolve } from "node:path";
import { chromium } from "playwright";

const base = process.env.ORCHESTRATOR_URL ?? "http://127.0.0.1:8787";
const outDir = resolve(process.argv[2] ?? "office-shots");
const headers = { Authorization: `Bearer ${process.env.OSONE_CLIENT_TOKEN}`, "Content-Type": "application/json" };
const api = async (method, path, body) => {
  const r = await fetch(`${base}/osone/office/${path}`, { method, headers, body: body ? JSON.stringify(body) : undefined });
  if (!r.ok) throw new Error(`${method} ${path}: ${r.status} ${await r.text()}`);
  return r.json();
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

await mkdir(outDir, { recursive: true });
console.log("start:", JSON.stringify(await api("POST", "start")));
let status;
for (let i = 0; i < 80; i++) {
  status = await api("GET", "status");
  if (status.ready && !status.busy) break;
  await sleep(3000);
}
console.log("status:", JSON.stringify(status));
if (!status.ready) throw new Error("the document server did not become ready");

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
page.on("console", (m) => m.type() === "error" && console.log("  page error:", m.text().slice(0, 200)));
let failed = false;

for (const [kind, name] of [["docx", "Probe Text"], ["xlsx", "Probe Tabelle"], ["pptx", "Probe Folien"]]) {
  const created = await api("POST", "files", { kind, name });
  const { url } = await api("POST", "open", { path: created.path });
  const file = `${status.folder}/${created.path}`;
  const before = (await stat(file)).mtimeMs;
  await page.goto(url);
  try {
    await page.waitForFunction(() => document.body.dataset.ready === "1" || document.body.dataset.error, null, { timeout: 150_000 });
  } catch {
    console.log(`${kind}: the editor did not report ready`);
  }
  const state = await page.evaluate(() => ({ ready: document.body.dataset.ready, error: document.body.dataset.error, title: document.title }));
  console.log(`${kind}: ${JSON.stringify(state)}`);
  await sleep(4000);
  await page.screenshot({ path: `${outDir}/office-${kind}.png` });
  if (state.ready !== "1") {
    failed = true;
    continue;
  }
  if (kind === "docx") {
    // Type into the document and save with Ctrl+S; the file in the folder has to change.
    await page.mouse.click(720, 520);
    await page.keyboard.type("Hallo von OSone", { delay: 40 });
    await sleep(1500);
    await page.keyboard.press("Control+s");
    let saved = false;
    for (let i = 0; i < 40 && !saved; i++) {
      await sleep(1500);
      saved = (await stat(file)).mtimeMs !== before;
    }
    await page.screenshot({ path: `${outDir}/office-docx-typed.png` });
    console.log(`docx: saved back to the folder: ${saved}`);
    if (!saved) failed = true;
  }
}
await browser.close();
console.log("files:", JSON.stringify((await api("GET", "files")).items.map((i) => `${i.name} ${i.size}`)));
if (failed) process.exit(1);
