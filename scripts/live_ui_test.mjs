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
  const tabButton = (tab) => page.locator("nav.osone-dock button", { hasText: new RegExp(`^${tab}$`) });
  const go = async (tab) => {
    // A real click: fails when the tab bar is covered or does not react.
    await tabButton(tab).click({ timeout: 8000 });
    await page.waitForTimeout(1200);
    if ((await tabButton(tab).getAttribute("data-active")) !== "true") fail(`clicking "${tab}" did not switch to it`);
    const broken = await page.getByText("Diese Ansicht hat einen Fehler").count();
    if (broken) fail(`tab ${tab}: ${await page.locator("code").first().textContent()}`);
  };
  // "Deine Messages" and "Meine Musik" start a program instead of showing a view; they have checks of their own below.
  const PROGRAM_TABS = ["Deine Messages", "Meine Musik"];
  for (const tab of tabs) {
    if (PROGRAM_TABS.includes(tab)) continue;
    await go(tab).catch((e) => fail(`tab ${tab}: ${String(e).slice(0, 200)}`));
    if (tab === "Browser") await tabButton("Browser").click(); // close it again
  }
  // Leaving Karten has to work, in both directions and repeatedly.
  for (const tab of ["Deine Karten", "Start", "Deine Karten", "Apps", "Deine Karten", "Reden"]) {
    await go(tab).catch((e) => fail(`leaving/entering via ${tab}: ${String(e).slice(0, 200)}`));
  }

  // ---- One function after another. Each check reports on its own; none may take the others down.
  const check = async (what, fn) => {
    try {
      await fn();
      console.log(`ok: ${what}`);
    } catch (e) {
      fail(`${what}: ${String(e).split("\n")[0].slice(0, 220)}`);
    }
  };
  const within = (card) => page.locator(".osone-app-card", { has: page.locator("header strong", { hasText: new RegExp(`^${card}$`) }) });

  await go("Apps");
  await check("Apps: the mail card offers the IMAP login with the IONOS server preset", async () => {
    await within("E-Mail").getByPlaceholder("E-Mail-Adresse").waitFor({ timeout: 8000 });
    if ((await within("E-Mail").getByLabel("IMAP-Server").inputValue()) !== "imap.ionos.de") throw new Error("server preset missing");
  });
  await check("Apps: a wrong mail login is refused and nothing is stored", async () => {
    await within("E-Mail").getByPlaceholder("E-Mail-Adresse").fill("niemand@example.invalid");
    await within("E-Mail").getByPlaceholder("Passwort").fill("falsch");
    await within("E-Mail").getByLabel("IMAP-Server").fill("127.0.0.1");
    await within("E-Mail").getByRole("button", { name: "Anmelden" }).click();
    await within("E-Mail").getByText(/Keine Verbindung|abgelehnt/).waitFor({ timeout: 30_000 });
    await within("E-Mail").getByPlaceholder("E-Mail-Adresse").waitFor();
  });
  await check("Apps: the calendar card answers", async () => {
    await within("Kalender").getByText(/noch nichts gespeichert|Keine Termine|Uhr|ganztägig/).first().waitFor({ timeout: 10_000 });
  });
  await check("Apps: headlines come from n-tv.de", async () => {
    await within("Nachrichten").getByRole("button", { name: "Schlagzeilen abrufen" }).click();
    await within("Nachrichten").locator(".osone-app-list li").first().waitFor({ timeout: 30_000 });
    console.log("   first headline:", (await within("Nachrichten").locator(".osone-app-link").first().textContent())?.slice(0, 80));
  });
  await check("Apps: the Spotify controls answer (Spotify is not installed on this test machine)", async () => {
    await within("Spotify").getByRole("button", { name: /Abspielen|Pause/ }).click();
    await within("Spotify").getByText(/nicht installiert|läuft|Umgeschaltet|gestartet/).first().waitFor({ timeout: 25_000 });
  });
  await check("Apps: the browser opens with a typed address and closes again", async () => {
    await within("Browser").getByPlaceholder("Adresse oder Suchbegriff").fill("example.com");
    await within("Browser").getByRole("button", { name: "Anzeigen" }).click();
    await page.locator(".osone-browser").waitFor({ timeout: 8000 });
    if (!(await page.locator(".osone-browser input").inputValue()).startsWith("https://example.com")) throw new Error("address not shown");
    await page.locator(".osone-browser").getByRole("button", { name: "Schließen" }).click();
    await page.locator(".osone-browser").waitFor({ state: "detached", timeout: 5000 });
  });

  await check("Apps: the programs of this computer are listed by group and only listed ones can be started", async () => {
    const list = await (await api("GET", "/osone/local/programs")).json();
    console.log("   programs found on this machine:", list.items.length);
    const refused = await (await api("POST", "/osone/local/programs/start", { id: "../../bin/sh" })).json();
    if (refused.ok) throw new Error("an unlisted program was accepted");
    if (!list.items.length) return console.log("   NOTE: no programs on this test machine; the list stays hidden");
    if ((await tabButton("Apps").getAttribute("data-active")) !== "true") await go("Apps");
    await page.locator(".osone-installed-tile").first().waitFor({ timeout: 10_000 });
    const tiles = await page.locator(".osone-installed-tile").count();
    if (tiles !== list.items.length) throw new Error(`list has ${list.items.length} programs, window shows ${tiles}`);
    const first = page.locator(".osone-installed-tile").first();
    if (!(await first.locator(".osone-installed-name").textContent())?.trim()) throw new Error("a program has no name");
    if (!(await first.locator(".osone-installed-badge svg").count())) throw new Error("a program has no symbol");
  });

  await check("Photos: the pictures of the chosen folder are shown with thumbnails", async () => {
    const r = await api("PUT", "/osone/local/photos/folder", { folder: process.env.TEST_PHOTO_FOLDER });
    if (!r.ok) throw new Error(`folder: ${r.status}`);
    await go("Deine Photos");
    await page.locator(".osone-photo-thumb img").first().waitFor({ timeout: 30_000 });
    const count = await page.locator(".osone-photos-grid > button").count();
    if (count !== 3) throw new Error(`expected 3 pictures, saw ${count}`);
    await page.locator(".osone-photos-grid > button").first().dblclick();
    await page.locator(".osone-photos-stage img").waitFor({ timeout: 15_000 });
    await page.keyboard.press("Escape");
  });
  await check("Gedächtnis: a new entry is stored and shown", async () => {
    await go("Gedächtnis");
    const entry = `Testeintrag ${Date.now()}`;
    await page.locator("form input").last().fill(entry);
    await page.locator("form button[type=submit]").last().click();
    await page.getByText(entry).first().waitFor({ timeout: 10_000 });
    const saved = await (await api("GET", "/osone/memories")).json();
    if (!JSON.stringify(saved).includes(entry)) throw new Error("not in the memory ledger");
  });
  await check("Schwarm: the memory graph is drawn and counts the memories", async () => {
    await go("Schwarm");
    await page.locator(".osone-graph canvas").waitFor({ timeout: 8000 });
    const head = await page.locator(".osone-graph header span").textContent();
    if (!/[1-9]\d* Erinnerungen/.test(head ?? "")) throw new Error(`header says: ${head}`);
  });
  await check("Dein Tag: the time line of today is there", async () => {
    await go("Dein Tag");
    await page.locator(".osone-day-grid").waitFor({ timeout: 8000 });
    const labels = await page.locator(".osone-day-hour span").allTextContents();
    if (labels[0] !== "08:00" || labels.at(-1) !== "23:00" || labels.length !== 16) throw new Error(`hours shown: ${labels[0]} … ${labels.at(-1)} (${labels.length})`);
    // The line for "now" belongs to the hours shown (08:00 to 24:00).
    const hourNow = await page.evaluate(() => new Date().getHours());
    const lines = await page.locator(".osone-day-now").count();
    if ((hourNow >= 8) !== (lines === 1)) throw new Error(`at ${hourNow} h the now-line count is ${lines}`);
    if ((await page.locator(".osone-week-day").count()) !== 6) throw new Error("the week (six days after today) is missing");
    const left = await page.locator(".osone-day-columns > .osone-day-card").boundingBox();
    const right = await page.locator(".osone-day-side").boundingBox();
    if (!(left.x + left.width <= right.x)) throw new Error("today is not to the left of the week");
    const ask = page.locator(".osone-day-ask");
    if (!(await ask.innerText()).includes("Soll ich den Kalender öffnen?")) throw new Error("the question is missing");
    const week = await page.locator(".osone-day-week").boundingBox();
    const askBox = await ask.boundingBox();
    if (!(askBox.y >= week.y + week.height)) throw new Error("the question is not below the week");
    await ask.getByRole("button", { name: "Ja, öffnen" }).click();
    await ask.getByText(/Kalender wird geöffnet|nicht installiert/).waitFor({ timeout: 10_000 });
  });
  await check("Wetter: current weather and seven days are loaded", async () => {
    await go("Dein Wetter");
    // The weather service is outside our hands: try again a few times before judging.
    for (let attempt = 1; attempt <= 4; attempt++) {
      const loaded = await page.locator(".osone-wx-now strong").waitFor({ timeout: 20_000 }).then(() => true, () => false);
      if (loaded) break;
      const said = await page.locator(".osone-weather-view .osone-day-card").innerText();
      if (attempt === 4) {
        if (!said.includes("konnte nicht geladen werden")) throw new Error("neither weather nor the error message is shown");
        console.log("   NOTE: Open-Meteo did not answer from this test machine; the tab showed its error message instead.");
        return;
      }
      await page.getByRole("button", { name: "Aktualisieren" }).click();
    }
    if ((await page.locator(".osone-wx-tile").count()) !== 8) throw new Error("the eight station values are missing");
    if ((await page.locator(".osone-wx-chart .dot").count()) < 6) throw new Error("the 24-hour curve is missing");
    const days = await page.locator(".osone-wx-days > div").count();
    if (days !== 7) throw new Error(`expected 7 days, saw ${days}`);
    console.log("   now:", await page.locator(".osone-wx-now").innerText().then((t) => t.replace(/\n/g, " · ").slice(0, 120)));
  });
  await check("Office: the tab reports the state of Euro-Office", async () => {
    await go("Office");
    await page.locator(".osone-office-state").getByText(/eingerichtet|läuft|startet|angehalten|Podman/).waitFor({ timeout: 10_000 });
  });
  await check("Einstellungen: status of Ollama, model, speech and audio is shown", async () => {
    await go("Reden");
    await page.getByRole("button", { name: "Einstellungen" }).click();
    for (const label of ["Ollama", "KI-Modell", "Sprache", "Audio"]) await page.locator(".osone-settings-row", { hasText: label }).first().waitFor({ timeout: 10_000 });
    await page.locator(".osone-settings-row .osone-settings-dot.ok").first().waitFor({ timeout: 10_000 });
    await page.locator(".osone-settings").getByRole("button", { name: "Schließen" }).click();
  });
  await check("Tab bar: the order asked for, without Mein Ubuntu and Stimme", async () => {
    const want = "Reden|Start|Dein Tag|Dein Wetter|Schwarm|Deine Karten|Post|Deine Messages|Meine Musik|Gedächtnis|Deine Photos|Apps|Office|Browser";
    const got = (await page.locator("nav.osone-dock button").allTextContents()).join("|");
    if (got !== want) throw new Error(`order is ${got}`);
  });
  await check("Deine Messages: the tab asks for Whatsie and says plainly when it is not installed", async () => {
    // Whatsie is not on the test computer: the tab has to say so (and how to install it) instead of doing nothing.
    await page.locator("nav.osone-dock").getByRole("button", { name: "Deine Messages", exact: true }).click();
    await page.locator(".osone-activity", { hasText: /Whatsie ist auf diesem Rechner nicht installiert/ }).waitFor({ timeout: 8000 });
    const asked = await (await api("POST", "/osone/local/tab", { tab: "WhatsApp" })).json();
    if (asked.ok !== false || asked.tab !== "messages" || !/snap install whatsie/.test(asked.message)) throw new Error(JSON.stringify(asked));
  });
  await check("Meine Musik: the tab asks for Spotify and says plainly when it is not installed", async () => {
    await page.locator("nav.osone-dock").getByRole("button", { name: "Meine Musik", exact: true }).click();
    await page.locator(".osone-activity", { hasText: /Spotify ist auf diesem Rechner nicht installiert/ }).waitFor({ timeout: 15_000 });
    const asked = await (await api("POST", "/osone/local/tab", { tab: "Meine Musik" })).json();
    if (asked.ok !== false || asked.tab !== "musik") throw new Error(JSON.stringify(asked));
    const read = await (await api("GET", "/osone/local/tab/read?tab=musik")).json();
    if (!read.ok || !/Spotify/.test(read.text)) throw new Error(JSON.stringify(read));
  });
  await check("Corner: day, time and the weather stand together and the weather loads by itself", async () => {
    await go("Start");
    const line = page.locator(".osone-info-line");
    await line.waitFor({ timeout: 8000 });
    const text = await line.innerText();
    if (!/\d{4} · \d{2}:\d{2}/.test(text) || !/Bergheim/i.test(text)) throw new Error(`corner says: ${text}`);
    console.log("   corner:", text.replace(/\n/g, " "));
    if ((await page.getByText(/Ort ändern/i).count()) > 0) throw new Error("the place button is still in the corner");
  });
  await check("Einstellungen: place for the weather, Mein Ubuntu and Stimme are there", async () => {
    await page.getByRole("button", { name: "Einstellungen" }).click();
    const panel = page.locator(".osone-settings");
    await panel.getByText("Ort für das Wetter").waitFor({ timeout: 8000 });
    await panel.getByPlaceholder("Stadt").fill("Köln");
    await panel.getByRole("button", { name: "Ort suchen" }).click();
    const found = await panel.locator(".osone-settings-hits button", { hasText: /Köln/ }).first().waitFor({ timeout: 25_000 }).then(() => true, () => false);
    if (found) {
      await panel.locator(".osone-settings-hits button", { hasText: /Köln/ }).first().click();
      await panel.getByText(/Jetzt: Köln/).waitFor({ timeout: 5000 });
      await page.locator(".osone-info-weather", { hasText: /Köln/i }).waitFor({ timeout: 5000 });
    } else {
      if (!(await panel.getByText(/nicht erreichbar|Nichts gefunden/).count())) throw new Error("no result and no message");
      console.log("   NOTE: the place search (Open-Meteo) did not answer from this test machine.");
    }
    await panel.getByRole("button", { name: "Stimme", exact: true }).click();
    await page.waitForTimeout(1200);
    if ((await page.locator("main").getAttribute("data-surface")) !== "voice_picker") throw new Error("Stimme did not open");
    await page.getByRole("button", { name: "Einstellungen" }).click();
    await page.locator(".osone-settings").getByRole("button", { name: "Mein Ubuntu", exact: true }).click();
    await page.waitForTimeout(1200);
    if ((await page.locator("main").getAttribute("data-surface")) !== "your_computer") throw new Error("Mein Ubuntu did not open");
    await go("Reden");
  });
  await check("Einstellungen: Ramona is the only local voice, speech output can be switched, an OpenAI key is checked", async () => {
    await page.getByRole("button", { name: "Einstellungen" }).click();
    const voices = page.locator(".osone-settings .osone-voices");
    await voices.getByText("Stimme von One").waitFor({ timeout: 8000 });
    // Speech output is on unless switched off, and the switch is kept.
    const speak = voices.getByLabel("One spricht ihre Antworten");
    if (!(await speak.isChecked())) throw new Error("speech output is off without having been switched off");
    const spoken = async () => (await (await api("GET", "/osone/local/voice")).json()).speak;
    await speak.click();
    await voices.getByText(/Gespeichert/).first().waitFor({ timeout: 8000 });
    if ((await spoken()) !== false) throw new Error("speech output was not switched off");
    await speak.click();
    await page.waitForTimeout(1200);
    if ((await spoken()) !== true) throw new Error("speech output was not switched on again");
    // 0.9.9: one local voice.
    const rows = voices.locator(".osone-voice-row:not(.osone-voice-pace)");
    if ((await rows.count()) !== 2) throw new Error(`expected Ramona and the local voice, saw ${await rows.count()} rows`);
    const row = (await rows.first().textContent()) ?? "";
    if (!row.includes("Ramona") || !row.includes("16 kHz")) throw new Error(`the voice row says: ${row}`);
    const sample = await api("GET", "/osone/local/voice/sample?voice=standard");
    if (!sample.ok || (await sample.arrayBuffer()).byteLength < 16000) throw new Error("no sample from Ramona");
    // OpenAI: a made-up key is tried against the real service and has to be refused in plain words.
    const openai = voices.locator(".osone-openai");
    await openai.getByText("OpenAI-Stimme (online)", { exact: true }).waitFor({ timeout: 8000 });
    await openai.getByLabel(/API-Schlüssel/).fill("sk-osone-test-kein-echter-schluessel");
    await openai.getByRole("button", { name: "Schlüssel speichern" }).click();
    await openai.getByText(/nimmt den Schlüssel nicht an|nicht erreichbar|antwortet mit Fehler/).waitFor({ timeout: 30_000 });
    console.log("   OpenAI said:", await openai.locator("[role=status]").innerText());
    const state = await (await api("GET", "/osone/local/openai")).json();
    if (state.configured) throw new Error("a refused key was stored");
    if ((await rows.count()) !== 2) throw new Error("an OpenAI voice is offered without a key");
    await page.locator(".osone-settings").getByRole("button", { name: "Schließen" }).click();
  });
  await check("Lokale Stimme: status, switch, sample and speech with a stand-in for the user's own voice service", async () => {
    // A small server on this computer stands in for the user's service: GET /health, POST /speak -> WAV.
    const http = await import("node:http");
    const rate = 22050;
    const tone = Buffer.alloc(44 + rate * 2);
    tone.write("RIFF", 0); tone.writeUInt32LE(36 + rate * 2, 4); tone.write("WAVEfmt ", 8); tone.writeUInt32LE(16, 16);
    tone.writeUInt16LE(1, 20); tone.writeUInt16LE(1, 22); tone.writeUInt32LE(rate, 24); tone.writeUInt32LE(rate * 2, 28);
    tone.writeUInt16LE(2, 32); tone.writeUInt16LE(16, 34); tone.write("data", 36); tone.writeUInt32LE(rate * 2, 40);
    for (let i = 0; i < rate; i++) tone.writeInt16LE(Math.round(9000 * Math.sin(i / 12)), 44 + i * 2);
    const asked = [];
    const server = http.createServer((req, res) => {
      if (req.method === "GET" && req.url === "/health") return res.writeHead(200, { "Content-Type": "application/json" }).end('{"status":"ok","model":"stand-in"}');
      let body = "";
      req.on("data", (c) => (body += c));
      req.on("end", () => {
        asked.push({ url: req.url, ...JSON.parse(body || "{}") });
        res.writeHead(200, { "Content-Type": "audio/wav", "Content-Length": tone.length }).end(tone);
      });
    });
    await page.getByRole("button", { name: "Einstellungen" }).click();
    const local = page.locator(".osone-settings .osone-local-voice");
    await local.getByText("Lokale Stimme", { exact: true }).waitFor({ timeout: 8000 });
    // Not running yet: the status says so, and the switch cannot be turned on.
    await local.locator(".osone-local-voice-status", { hasText: /nicht erreichbar/ }).waitFor({ timeout: 8000 });
    if (await local.getByLabel("Lokale Stimme verwenden").isEnabled()) throw new Error("the switch can be turned on although the service is down");
    // OSone's own port is refused in plain words.
    await local.locator("#osone-local-voice-port").fill("8003");
    await local.getByRole("button", { name: "Port speichern" }).click();
    await local.getByText(/Port 8003 gehört zu OSones Sprachdienst/).waitFor({ timeout: 8000 });
    await local.locator("#osone-local-voice-port").fill("8000");
    // „Text sprechen" while the service is down, and without a text: plain sentences.
    await local.getByRole("button", { name: "Text sprechen" }).click();
    await local.getByText("Bitte gib einen Text ein.").waitFor({ timeout: 5000 });
    await local.locator("#osone-local-voice-text").fill("Guten Tag! Wie kann ich dir helfen?");
    await local.getByRole("button", { name: "Text sprechen" }).click();
    await local.locator("[role=alert]", { hasText: /nicht erreichbar/ }).waitFor({ timeout: 15_000 });
    if (await local.locator("audio").count()) throw new Error("a player is shown although nothing was made");
    // The stand-in listens on port 8000, the port the user's service uses (OSone's own speech server left it).
    await new Promise((resolve) => server.listen(8000, "127.0.0.1", resolve));
    try {
      await local.getByRole("button", { name: "Status prüfen" }).click();
      await local.locator(".osone-local-voice-status", { hasText: /ist bereit/ }).waitFor({ timeout: 8000 });
      await local.getByLabel("Lokale Stimme verwenden").check();
      await page.locator(".osone-settings .osone-voices").getByText(/Gespeichert/).first().waitFor({ timeout: 8000 });
      if ((await (await api("GET", "/osone/local/voice")).json()).chosen.engine !== "local") throw new Error("the local voice was not chosen");
      const row = (await page.locator(".osone-settings .osone-voice-row", { hasText: "Lokale Stimme" }).textContent()) ?? "";
      if (!row.includes("Lumen2")) throw new Error(`the voice is not called Lumen2: ${row}`);
      // „Text sprechen": loading display, then the player with the WAV file, and a download link.
      await local.getByRole("button", { name: "Text sprechen" }).click();
      const player = local.locator(".osone-local-voice-player audio");
      await player.waitFor({ timeout: 15_000 });
      const src = (await player.getAttribute("src")) ?? "";
      if (!src.startsWith("blob:")) throw new Error(`the player has no sound: ${src}`);
      // The window may play such an address but not fetch it (its content policy), so the player itself is asked:
      // the stand-in's WAV file is exactly one second long.
      const seconds = await player.evaluate(
        (a) =>
          new Promise((resolve) => {
            if (a.readyState >= 1) return resolve(a.duration);
            a.addEventListener("loadedmetadata", () => resolve(a.duration), { once: true });
            a.addEventListener("error", () => resolve(-1), { once: true });
            setTimeout(() => resolve(-2), 8000);
          }),
      );
      if (Math.abs(seconds - 1) > 0.05) throw new Error(`the player holds ${seconds} s of sound, the service made 1 s`);
      if ((await local.locator(".osone-local-voice-player a").getAttribute("download")) !== "lumen2.wav") throw new Error("no download link");
      if (asked[0]?.text !== "Guten Tag! Wie kann ich dir helfen?") throw new Error(`asked: ${JSON.stringify(asked)}`);
      // A second text replaces the first sound; the first address is given back. (Whether an address was given
      // back is recorded here; trying to play it again does not tell, the browser may still hold the sound.)
      await page.evaluate(() => {
        window.__osoneFreed = [];
        const giveBack = URL.revokeObjectURL.bind(URL);
        URL.revokeObjectURL = (u) => {
          window.__osoneFreed.push(u);
          giveBack(u);
        };
      });
      await local.locator("#osone-local-voice-text").fill("Noch ein Satz.");
      await local.getByRole("button", { name: "Text sprechen" }).click();
      // The player is taken away while the new sound is being made: wait until it is back with another address.
      await page.waitForFunction(
        (old) => {
          const now = document.querySelector(".osone-local-voice-player audio")?.getAttribute("src");
          return Boolean(now) && now !== old;
        },
        src,
        { timeout: 15_000 },
      );
      const freed = await page.evaluate((u) => window.__osoneFreed.includes(u), src);
      if (!freed) throw new Error("the replaced sound was not freed");
      asked.length = 0;
      const sample = await api("GET", "/osone/local/voice/sample?voice=local");
      if (!sample.ok || (await sample.arrayBuffer()).byteLength !== tone.length) throw new Error("the sample is not the service's WAV file");
      const spoken = await api("POST", "/osone/localvoice/v1/audio/speech", { input: "Hallo. Ich bin One.", response_format: "pcm" });
      const bytes = (await spoken.arrayBuffer()).byteLength;
      if (!spoken.ok || bytes !== 2 * 2 * (24000 + 6000)) throw new Error(`speech: ${spoken.status}, ${bytes} bytes`);
      if (asked.length !== 3 || asked[1].text !== "Hallo." || asked[2].text !== "Ich bin One." || asked.some((a) => a.url !== "/speak")) throw new Error(`asked: ${JSON.stringify(asked)}`);
    } finally {
      await new Promise((resolve) => server.close(resolve));
    }
    // The service stops: Ramona takes over and the settings say why.
    const fallback = await api("POST", "/osone/localvoice/v1/audio/speech", { input: "Hallo.", response_format: "pcm" });
    if (!fallback.ok || (await fallback.arrayBuffer()).byteLength < 16000) throw new Error("Ramona did not take over");
    const state = await (await api("GET", "/osone/local/local-voice")).json();
    if (state.up || !/nicht erreichbar/.test(state.problem)) throw new Error(JSON.stringify(state));
    await page.locator(".osone-settings .osone-voices").getByLabel(/Ramona · Standard/).click();
    await page.waitForTimeout(800);
    if ((await (await api("GET", "/osone/local/voice")).json()).chosen.engine !== "standard") throw new Error("going back to Ramona failed");
    await page.locator(".osone-settings").getByRole("button", { name: "Schließen" }).click();
  });
  await check("Mikrofon: the symbol shows the signal strength (a test tone is fed into the microphone)", async () => {
    await page.locator(".osone-mic-symbol").waitFor({ timeout: 5000 });
    if ((await page.locator(".osone-mic-level i").count()) !== 8) throw new Error("level bars missing");
    let top = 0;
    for (let i = 0; i < 40; i++) {
      top = Math.max(top, Number(await page.locator(".osone-mic-level").getAttribute("data-level")));
      await page.waitForTimeout(150);
    }
    console.log("   highest level seen:", top, "of 8");
    if (top < 1) throw new Error("the level never moved");
  });
  await check("Mikrofon: the switch turns off and on", async () => {
    const mic = page.locator(".osone-mic");
    const before = await mic.getAttribute("aria-checked");
    await mic.click();
    if ((await mic.getAttribute("aria-checked")) === before) throw new Error("did not change");
    await mic.click();
    if ((await mic.getAttribute("aria-checked")) !== before) throw new Error("did not change back");
  });

  // Karten: write to One, her answer has to appear as text.
  await page.locator("nav.osone-dock button", { hasText: /^Deine Karten$/ }).click();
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
  await check("Karten: a written command for an app is answered (calendar, read on this computer)", async () => {
    const before = await page.locator(".osone-chat-line.one").count();
    await field.fill("Was steht heute an?");
    await page.keyboard.press("Enter");
    await page.waitForFunction((n) => document.querySelectorAll(".osone-chat-line.one").length > n, before, { timeout: 180_000 });
  });
  await check("Karten: going online needs no permission any more (news are fetched at once)", async () => {
    const before = await page.locator(".osone-chat-line.one").count();
    const asked = Date.now();
    await field.fill("Lies mir die Nachrichten vor");
    await page.keyboard.press("Enter");
    await page.waitForFunction((n) => document.querySelectorAll(".osone-chat-line.one").length > n, before, { timeout: 180_000 });
    const said = (await page.locator(".osone-chat-line.one").last().textContent()) ?? "";
    console.log(`   One after ${Math.round((Date.now() - asked) / 1000)}s: ${said.slice(0, 160)}`);
    if (/darf ich|soll ich .*(online|internet)|erlaub/i.test(said)) throw new Error(`One still asks for permission: ${said.slice(0, 200)}`);
  });
  await check("Search: One's web search answers through the orchestrator, and local addresses are refused", async () => {
    const found = await (await api("GET", "/osone/local/search?q=" + encodeURIComponent("Kölner Dom Höhe"))).json();
    console.log(`   search: ok=${found.ok} source=${found.source ?? "-"} results=${found.items?.length ?? 0} ${found.message ?? ""}`);
    if (found.ok) {
      if (!found.items[0].title || !/^https?:\/\//.test(found.items[0].url)) throw new Error("a result has no title or address");
    } else console.log("   NOTE: no search results on this test machine (the search engines may refuse data centres)");
    const local = await (await api("GET", "/osone/local/page?url=" + encodeURIComponent("http://127.0.0.1:8787/osone/state"))).json();
    if (local.ok) throw new Error("a page on this computer was read");
    const page1 = await (await api("GET", "/osone/local/page?url=" + encodeURIComponent("https://de.wikipedia.org/wiki/Kölner_Dom"))).json();
    console.log(`   page: ok=${page1.ok} title=${page1.title ?? "-"} characters=${page1.text?.length ?? 0} ${page1.message ?? ""}`);
    if (/codec|encode/i.test(page1.message ?? "")) throw new Error(`an address with an umlaut could not be read: ${page1.message}`);
    if (page1.ok && page1.text.length < 500) throw new Error("the page text is too short to be the article");
  });

  // 0.9.2: everything by voice. The same sentences one would speak, written to One in Karten.
  const tell = async (sentence) => {
    const before = await page.locator(".osone-chat-line.one").count();
    await field.fill(sentence);
    await page.keyboard.press("Enter");
    return async () => {
      await page.waitForFunction((n) => document.querySelectorAll(".osone-chat-line.one").length > n, before, { timeout: 180_000 });
      return (await page.locator(".osone-chat-line.one").last().textContent()) ?? "";
    };
  };
  const memories = async () => (await (await api("GET", "/osone/memories")).json()).items.map((m) => m.summary);
  const until = async (what, test, ms = 20_000) => {
    const end = Date.now() + ms;
    while (Date.now() < end) {
      if (await test()) return;
      await page.waitForTimeout(500);
    }
    throw new Error(what);
  };
  await check("Gedächtnis by voice: an entry is made, changed and removed, and it is really stored", async () => {
    let answer = await tell("Merk dir, dass mein Hund Bello heißt");
    await until("the entry was not stored", async () => (await memories()).includes("mein Hund Bello heißt"));
    console.log("   One:", (await answer()).slice(0, 140));
    answer = await tell("Ändere im Gedächtnis Bello in Rex");
    await until("the entry was not changed", async () => (await memories()).includes("mein Hund Rex heißt"));
    await answer();
    if ((await memories()).includes("mein Hund Bello heißt")) throw new Error("the old wording is still there");
    answer = await tell("Lösche den Eintrag Rex aus dem Gedächtnis");
    await until("the entry was not removed", async () => !(await memories()).some((m) => m.includes("Rex")));
    await answer();
  });
  await check("One learns by voice: a lesson is stored and handed to her from then on", async () => {
    const answer = await tell("Ab jetzt antwortest du mir immer in höchstens zwei Sätzen");
    await until("the lesson was not stored", async () => (await (await api("GET", "/osone/local/lessons")).json()).items.some((l) => /zwei Sätzen/.test(l.text)));
    await answer();
  });
  await check("Weather by voice: One gets it from the weather service and answers", async () => {
    const service = await (await api("GET", "/osone/local/weather")).json();
    console.log(`   weather service: ok=${service.ok} ${service.ok ? `${service.place.name} ${service.now.temperature} °C ${service.now.word}` : service.message}`);
    const answer = await tell("Wie ist das Wetter heute?");
    const said = await answer();
    console.log("   One:", said.slice(0, 200));
    if (!service.ok) return console.log("   NOTE: the weather service did not answer on this test machine");
    if (typeof service.now.temperature !== "number" || service.days.length < 3) throw new Error("the weather has no values");
  });
  await check("The running line at the top shows what One does", async () => {
    const line = page.locator(".osone-activity");
    await line.waitFor({ timeout: 5000 });
    const text = ((await line.textContent()) ?? "").trim();
    console.log("   running line:", text);
    if (!/^One /.test(text)) throw new Error(`it says: ${text}`);
    const box = await line.boundingBox();
    const middle = box.x + box.width / 2;
    if (Math.abs(middle - 720) > 40 || box.y > 40) throw new Error(`not at the top centre: x=${Math.round(middle)} y=${Math.round(box.y)}`);
  });
  await check("Tabs by voice: One opens Dein Tag, and every tab can be opened and read by her", async () => {
    const answer = await tell("Zeig mir Dein Tag");
    await page.locator(".osone-day-grid").waitFor({ timeout: 20_000 });
    await answer().catch(() => undefined);
    for (const [tab, label] of [["wetter", "Dein Wetter"], ["office", "Office"], ["gedaechtnis", "Gedächtnis"], ["photos", "Deine Photos"], ["apps", "Apps"], ["schwarm", "Schwarm"], ["post", "Post"], ["start", "Start"], ["karten", "Deine Karten"]]) {
      const opened = await (await api("POST", "/osone/local/tab", { tab })).json();
      if (!opened.ok) throw new Error(`tab ${tab} was not opened: ${JSON.stringify(opened)}`);
      await until(`the window did not show ${label}`, async () => (await tabButton(label).getAttribute("data-active")) === "true", 8000);
      const read = await (await api("GET", `/osone/local/tab/read?tab=${tab}`)).json();
      if (!read.ok || !read.text) throw new Error(`tab ${tab} could not be read`);
    }
    if (await page.locator(".osone-day-grid").count()) throw new Error("Dein Tag stayed open over another tab");
  });
  await check("Gedächtnis in the window: an entry is edited and saved", async () => {
    await (await api("POST", "/osone/memories", { category: "people", summary: "Probe vor dem Bearbeiten" })).json();
    await go("Gedächtnis");
    const card = page.locator(".osone-paper-card", { hasText: "Probe vor dem Bearbeiten" }).first();
    await card.getByRole("button", { name: "Bearbeiten" }).click();
    const form = page.locator(".osone-memory-edit");
    await form.getByLabel("Eintrag bearbeiten").fill("Probe nach dem Bearbeiten");
    await form.getByRole("button", { name: "Speichern" }).click();
    // Saved means: the edit field closes by itself and the card shows the new text.
    await form.waitFor({ state: "detached", timeout: 8000 }).catch(() => {
      throw new Error("the edit field stayed open after saving");
    });
    await page.locator(".osone-paper-card", { hasText: "Probe nach dem Bearbeiten" }).first().waitFor({ timeout: 8000 });
    const now = await memories();
    if (!now.includes("Probe nach dem Bearbeiten") || now.includes("Probe vor dem Bearbeiten")) throw new Error(`stored: ${JSON.stringify(now).slice(0, 200)}`);
    if (await page.getByText("Konnte nicht gespeichert werden").count()) throw new Error("the window says saving failed");
  });
  await check("Einstellungen: the reading pace is slow by rule and can be changed; lessons are listed", async () => {
    if (!(await page.locator(".osone-settings").count())) await page.getByRole("button", { name: "Einstellungen" }).click();
    const pace = page.locator("#osone-pace");
    await pace.waitFor({ timeout: 8000 });
    if ((await pace.inputValue()) !== "slow") throw new Error(`pace is ${await pace.inputValue()}`);
    await pace.selectOption("very_slow");
    await until("the pace was not stored", async () => (await (await api("GET", "/osone/local/voice")).json()).chosen.pace === "very_slow");
    await pace.selectOption("slow");
    await until("the pace was not set back", async () => (await (await api("GET", "/osone/local/voice")).json()).chosen.pace === "slow");
    await page.locator(".osone-lessons").getByText(/zwei Sätzen/).waitFor({ timeout: 8000 });
    await page.locator(".osone-settings").getByRole("button", { name: "Schließen" }).click();
  });
  await go("Deine Karten");

  // After a written exchange: leaving Karten still works, and the lines are there on return.
  await go("Start");
  await go("Gedächtnis");
  await go("Deine Karten");
  if ((await page.locator(".osone-chat-line").count()) < 2) fail("the chat history was lost when switching tabs");
  await page.getByRole("button", { name: "Zurück zum Gespräch" }).click();
  await page.waitForTimeout(1000);
  if ((await tabButton("Reden").getAttribute("data-active")) !== "true") fail("\"Zurück zum Gespräch\" did not leave Karten");
} catch (e) {
  fail(String(e).slice(0, 400));
  const where = await page.evaluate(() => ({ surface: document.querySelector("main")?.dataset.surface, phase: document.querySelector("main")?.dataset.phase, text: document.body.innerText.slice(0, 300) })).catch(() => null);
  console.log("window state:", JSON.stringify(where));
  await page.screenshot({ path: `${outDir}/live-failed.png` }).catch(() => undefined);
}
for (const p of problems) fail(p);
await browser.close();
server.close();
process.exit(ok ? 0 : 1);
