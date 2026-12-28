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
// 4.1.0: no place is set in advance; one that the services know (from an earlier version) is taken over by the window.
await api("PUT", "/osone/local/weather/place", { name: "Bergheim", country: "Deutschland", latitude: 50.955, longitude: 6.64 });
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
  // "Gedächtnis" is no longer in the tab bar: since 1.3.0 it has its own button above "Einstellungen".
  const tabButton = (tab) =>
    tab === "Gedächtnis" ? page.locator("button.osone-memory-button") : page.locator("nav.osone-dock button", { hasText: new RegExp(`^${tab}$`) });
  const go = async (tab) => {
    // A real click: fails when the tab bar is covered or does not react.
    await tabButton(tab).click({ timeout: 8000 });
    await page.waitForTimeout(1200);
    if ((await tabButton(tab).getAttribute("data-active")) !== "true") fail(`clicking "${tab}" did not switch to it`);
    const broken = await page.getByText("Diese Ansicht hat einen Fehler").count();
    if (broken) fail(`tab ${tab}: ${await page.locator("code").first().textContent()}`);
  };
  // "Messages" and "Spotify" start a program instead of showing a view; they have checks of their own below.
  const PROGRAM_TABS = ["Messages", "Spotify"];
  for (const tab of tabs) {
    if (PROGRAM_TABS.includes(tab)) continue;
    await go(tab).catch((e) => fail(`tab ${tab}: ${String(e).slice(0, 200)}`));
    if (tab === "Browser") await tabButton("Browser").click(); // close it again
  }
  // Leaving Karten has to work, in both directions and repeatedly.
  for (const tab of ["Chat", "Post", "Chat", "Apps", "Chat", "Reden"]) {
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
  const until = async (what, test, ms = 20_000) => {
    const end = Date.now() + ms;
    while (Date.now() < end) {
      if (await test()) return;
      await page.waitForTimeout(500);
    }
    throw new Error(what);
  };
  // Einstellungen has tabs since 1.1.0: every area is one click away.
  const settingsTab = async (name) => {
    await page.locator(".osone-settings-tabs button", { has: page.locator("b", { hasText: new RegExp(`^${name}$`) }) }).click();
    await page.waitForTimeout(300);
  };
  const within = (card) => page.locator(".osone-app-card", { has: page.locator("header strong", { hasText: new RegExp(`^${card}$`) }) });

  await go("Apps");
  await check("Apps: the mail card offers the IMAP login, and the server is found from the address", async () => {
    await within("E-Mail").getByPlaceholder("E-Mail-Adresse").waitFor({ timeout: 8000 });
    if ((await within("E-Mail").getByLabel("IMAP-Server").inputValue()) !== "") throw new Error("a server is set in advance");
    await within("E-Mail").getByPlaceholder("E-Mail-Adresse").fill("niemand@gmx.de");
    await within("E-Mail").getByPlaceholder("Passwort").focus();
    await page.waitForFunction(() => document.querySelector('[aria-label="IMAP-Server"]')?.value === "imap.gmx.net", null, { timeout: 8000 });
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
    await go("Photos");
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
    await (await api("POST", "/osone/local/tab", { tab: "schwarm" })).json();
    await page.locator(".osone-graph canvas").waitFor({ timeout: 8000 });
    const head = await page.locator(".osone-graph header span").textContent();
    if (!/[1-9]\d* Erinnerungen/.test(head ?? "")) throw new Error(`header says: ${head}`);
  });
  await check("Dein Tag: the board with its notes and what One says is there", async () => {
    await go("Tag");
    await page.locator(".osone-board").waitFor({ timeout: 8000 });
    // 2.6.0: five notes (appointments, mail, the week, weather, headlines) and below them what One says.
    for (const note of ["termine", "post", "woche", "wetter", "presse", "one"]) {
      if ((await page.locator(`.osone-board [data-note="${note}"]`).count()) !== 1) throw new Error(`the note "${note}" is missing`);
    }
    if ((await page.locator('[data-note="woche"] .osone-note-row').count()) !== 6) throw new Error("the week (six days after today) is missing");
    const one = page.locator('[data-note="one"]');
    await one.getByText(/Guten (Morgen|Tag|Abend)\./).waitFor({ timeout: 30_000 });
    const notes = await page.locator(".osone-board-notes").boundingBox();
    const oneBox = await one.boundingBox();
    if (!(oneBox.y >= notes.y + notes.height - 1)) throw new Error("what One says is not below the notes");
    if ((await one.getByRole("button", { name: "Vorlesen" }).count()) !== 1) throw new Error('the "Vorlesen" button is missing');
    const dates = page.locator('[data-note="termine"]');
    await dates.getByRole("button", { name: "Kalender öffnen" }).click();
    await dates.getByText(/Kalender wird geöffnet|nicht installiert/).waitFor({ timeout: 10_000 });
  });
  await check("Dein Tagebuch: the days, the open entry and the way to a new one are there", async () => {
    await go("Tagebuch");
    await page.locator(".osone-diary").waitFor({ timeout: 8000 });
    for (const part of ["eintraege", "neu"]) {
      if ((await page.locator(`.osone-diary [data-note="${part}"]`).count()) !== 1) throw new Error(`the part "${part}" is missing`);
    }
    if ((await page.getByRole("button", { name: "Jetzt erzählen" }).count()) !== 1) throw new Error('the "Jetzt erzählen" button is missing');
    // A draft waits for the yes: it is shown, and "Verwerfen" leaves no entry.
    const before = (await (await api("GET", "/osone/local/diary")).json()).entries.length;
    await api("POST", "/osone/local/diary/draft", { text: "Ein Probeeintrag der Prüfung.", told: "nur zur Probe" });
    await page.locator('[data-note="entwurf"] textarea').waitFor({ timeout: 10_000 });
    await page.getByRole("button", { name: "Verwerfen" }).click();
    await page.locator('[data-note="entwurf"]').waitFor({ state: "detached", timeout: 10_000 });
    const after = await (await api("GET", "/osone/local/diary")).json();
    if (after.draft !== null || after.entries.length !== before) throw new Error("the dropped draft left something behind");
  });
  await check("Deine Notizen: a note is pinned, shown and taken off", async () => {
    await go("Notizen");
    await page.locator(".osone-notes-view").waitFor({ timeout: 8000 });
    const before = (await (await api("GET", "/osone/local/notes")).json()).notes.length;
    await page.locator("#osone-new-note").fill("Probezettel der Prüfung");
    await page.getByRole("button", { name: "Anheften" }).click();
    const pinned = page.locator('.osone-notes-view [data-note="notiz"]', { hasText: "Probezettel der Prüfung" });
    await pinned.waitFor({ timeout: 10_000 });
    await pinned.getByRole("button", { name: "Abnehmen" }).click();
    await pinned.waitFor({ state: "detached", timeout: 10_000 });
    if ((await (await api("GET", "/osone/local/notes")).json()).notes.length !== before) throw new Error("the note that was taken off is still there");
  });
  await check("Erinnerungen: a due one appears by itself and goes with Erledigt; a timer counts down", async () => {
    const list = async () => (await (await api("GET", "/osone/local/reminders")).json()).items;
    await api("POST", "/osone/local/reminders", { text: "Probe der Prüfung", seconds: 2 });
    await api("POST", "/osone/local/reminders", { text: "Nudeln", kind: "timer", seconds: 600 });
    await page.locator(".osone-timers", { hasText: "Nudeln" }).waitFor({ timeout: 10_000 });
    const card = page.locator(".osone-due section", { hasText: "Probe der Prüfung" });
    await card.waitFor({ timeout: 20_000 });
    await card.getByRole("button", { name: "Erledigt" }).click();
    await card.waitFor({ state: "detached", timeout: 10_000 });
    await page.locator(".osone-timers button").first().click();
    await page.locator(".osone-timers").waitFor({ state: "detached", timeout: 10_000 });
    if ((await list()).length) throw new Error("something is still open");
  });
  await check("Wetter: current weather and seven days are loaded", async () => {
    await go("Wetter");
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
  await check("Einstellungen: thirteen tabs, and what stood there before is in one of them", async () => {
    await page.getByRole("button", { name: "Einstellungen" }).click();
    const panel = page.locator(".osone-settings");
    const names = await panel.locator(".osone-settings-tabs button b").allTextContents();
    if (names.join("|") !== "Allgemein|Meine Angaben|Schlüssel|Display|KI|Stimme|Wetter|Presse|Musik|MAIL-1|Lieferungen|Gedächtnis|Mein Ubuntu") throw new Error(`tabs are ${names.join("|")}`);
    await panel.getByLabel("Name der KI").waitFor({ timeout: 5000 });
    await panel.getByText("Ursprung").first().waitFor({ timeout: 5000 });
    await panel.getByRole("button", { name: "OSone beenden" }).waitFor({ timeout: 5000 });
    await settingsTab("KI");
    await panel.getByText("Welche KI antwortet?").waitFor({ timeout: 8000 });
    await panel.locator(".osone-settings-brain .osone-settings-row").first().waitFor({ timeout: 5000 }); // model and Ollama
    await settingsTab("Stimme");
    await panel.getByText("Stimme von One").waitFor({ timeout: 8000 });
    await panel.locator(".osone-voice-row", { hasText: "Jürgen" }).waitFor({ timeout: 5000 });
    await settingsTab("Wetter");
    await panel.getByText("Ort für das Wetter").waitFor({ timeout: 5000 });
    await settingsTab("Gedächtnis");
    await panel.getByText("Was One gelernt hat").waitFor({ timeout: 8000 });
    await panel.locator(".osone-backup").getByRole("button", { name: "Jetzt sichern" }).waitFor({ timeout: 8000 });
    await settingsTab("Meine Angaben");
    await panel.getByLabel("Mein Bildordner").waitFor({ timeout: 8000 });
    if ((await panel.getByLabel("Mein Name").inputValue()) !== "Test") throw new Error("the name is not shown");
    await panel.getByLabel("E-Mail-Adresse").fill("niemand@web.de");
    await panel.getByLabel("Passwort", { exact: true }).focus();
    await page.waitForFunction(() => document.querySelector('[aria-label="Posteingangsserver"]')?.value === "imap.web.de", null, { timeout: 8000 });
    await panel.getByLabel("Woher kommen die Termine?").selectOption("server");
    await panel.getByLabel("Kalender-Server").fill("http://kalender.example");
    await panel.getByLabel("Benutzername des Kalenders").fill("ich");
    await panel.getByLabel("Passwort des Kalenders").fill("falsch");
    await panel.locator("form", { has: page.getByLabel("Kalender-Server") }).getByRole("button", { name: "Prüfen und speichern" }).click();
    await panel.getByText(/muss mit https beginnen/).waitFor({ timeout: 8000 }); // a password never leaves unencrypted
    await panel.getByRole("button", { name: "Prüfen", exact: true }).click();
    await panel.getByText("Es ist noch kein Anbieter eingetragen.").waitFor({ timeout: 15_000 });
    await settingsTab("Schlüssel");
    const secret = panel.locator(".osone-secret", { hasText: "Tagebuch und Notizen" });
    await secret.getByRole("button", { name: /zeigen$/ }).click({ timeout: 8000 });
    const shown = (await secret.locator("code").textContent({ timeout: 8000 })) ?? "";
    if (!/^osone-texte-[0-9a-f]{8}-[0-9a-f]{64}-[0-9a-f]{4}$/.test(shown)) throw new Error("the key is not shown whole");
    await panel.getByLabel("Gesicherter Schlüssel").fill(shown);
    await panel.getByRole("button", { name: "Einsetzen" }).click();
    await panel.getByText(/^Eingesetzt\./).waitFor({ timeout: 8000 });
    await secret.getByRole("button", { name: /verbergen$/ }).click();
    if (await secret.locator("code").count()) throw new Error("the key stayed on the page");
    await panel.getByLabel("Laufwerk der Wochensicherung").waitFor({ timeout: 5000 });
    await settingsTab("Mein Ubuntu");
    await panel.getByRole("button", { name: "Seite Mein Ubuntu öffnen" }).waitFor({ timeout: 5000 });
    await settingsTab("Presse");
    await panel.getByRole("button", { name: "Quellen einstellen" }).click();
    const rows = page.locator(".osone-press-settings .osone-press-row:not(.head)");
    await rows.first().waitFor({ timeout: 10_000 });
    if ((await rows.count()) !== 10) throw new Error(`expected ten places for sources, saw ${await rows.count()}`);
    if ((await rows.first().getByLabel("Adresse der Quelle 1").inputValue()) !== "n-tv.de") throw new Error("the first source is not n-tv.de");
    if (await page.locator(".osone-settings").count()) throw new Error("Einstellungen did not close");
    await go("Reden");
  });
  await check("Display: the paper land, the season, nature, and an own picture that stays until it is taken away", async () => {
    await go("Reden");
    const land = (part) => page.waitForFunction((p) => { const i = document.querySelector(".osone-land img"); return i && i.complete && i.naturalWidth > 0 && i.src.includes(p); }, part, { timeout: 8000 });
    // Every paper land is there in its full size.
    const open = async () => {
      await page.getByRole("button", { name: "Einstellungen" }).click();
      await settingsTab("Display");
    };
    await open();
    const panel = page.locator(".osone-bg-page");
    for (const [name, file] of [["Frühling", "spring"], ["Sommer", "summer"], ["Herbst", "autumn"], ["Winter", "winter"]]) {
      await panel.getByRole("button", { name, exact: true }).click();
      await land(file);
      const size = await page.evaluate(() => { const i = document.querySelector(".osone-land img"); return `${i.naturalWidth}x${i.naturalHeight}`; });
      if (size !== "2560x1440") throw new Error(`${name} is ${size}`);
    }
    await panel.getByRole("button", { name: /^Naturbilder/ }).click();
    await page.waitForFunction(() => !document.querySelector(".osone-land b"), null, { timeout: 8000 });
    // An own picture: made here, taken in, kept by the service, then taken away.
    const made = await page.evaluate(() => { const c = document.createElement("canvas"); c.width = 1600; c.height = 900; const g = c.getContext("2d"); g.fillStyle = "#2f6f9f"; g.fillRect(0, 0, 1600, 900); return c.toDataURL("image/png").split(",")[1]; });
    const input = panel.locator('input[type="file"]');
    await input.setInputFiles({ name: "kein Bild.png", mimeType: "image/png", buffer: Buffer.from("das ist Text") });
    await panel.getByText(/kann OSone nicht lesen/).waitFor({ timeout: 8000 });
    await input.setInputFiles({ name: "Mein Müllersee.png", mimeType: "image/png", buffer: Buffer.from(made, "base64") });
    await panel.getByRole("button", { name: "Mein Müllersee.png", exact: true }).waitFor({ timeout: 8000 });
    await land("blob:");
    const listed = await (await api("GET", "/osone/local/backgrounds")).json();
    if (listed.items.length !== 1 || listed.items[0].sky[1] !== "#2f6f9f") throw new Error(`the service holds ${JSON.stringify(listed)}`);
    await page.locator(".osone-settings").getByRole("button", { name: "Schließen" }).click();
    await page.evaluate(() => localStorage.getItem("osone.background")).then((s) => { if (JSON.parse(s ?? "{}").kind !== "eigen") throw new Error("the choice is not kept"); });
    await open();
    await panel.getByRole("button", { name: "Mein Müllersee.png entfernen" }).click();
    await land("winter");
    if ((await (await api("GET", "/osone/local/backgrounds")).json()).items.length) throw new Error("the picture is still there");
    await panel.getByRole("switch", { name: "Jahreszeit von selbst wechseln" }).click();
    await page.locator(".osone-settings").getByRole("button", { name: "Schließen" }).click();
  });
  await check("Horizont: One is in the sky, and settings make room when a tab is chosen", async () => {
    await go("Reden");
    await page.locator(".osone-sky .osone-sun canvas").waitFor({ timeout: 8000 });
    await page.locator(".osone-words").waitFor({ timeout: 8000 });
    // The land lies under the sky and its picture has really arrived.
    await page.waitForFunction(() => [...document.querySelectorAll(".osone-land img")].some((i) => i.complete && i.naturalWidth > 2000), null, { timeout: 8000 });
    await page.getByRole("button", { name: "Einstellungen" }).click();
    await page.locator(".osone-settings").waitFor({ timeout: 5000 });
    await go("Wetter");
    if (await page.locator(".osone-settings").count()) throw new Error("the settings stayed over the page");
    await go("Reden");
    if (await page.locator(".osone-sheet").count()) throw new Error("a page stayed open over the sky");
  });
  await check("Meine Lieferungen: the tab, its two providers, and the sign-in is reached from Einstellungen", async () => {
    // This test runs in a plain browser window, where shops do not let their pages be embedded: the real pages
    // in OSone's own web view are checked against the installed program (scripts/desktop_test.mjs).
    await go("Lieferungen");
    const view = page.locator(".osone-deliveries");
    await view.waitFor({ timeout: 8000 });
    const tabsShown = (await view.locator(".osone-deliveries-tabs button").allTextContents()).join("|");
    if (tabsShown !== "Amazon · Meine Bestellungen|DHL · Meine Sendungen") throw new Error(`providers are ${tabsShown}`);
    await view.getByText("Hier steht die Seite „Meine Bestellungen\" von Amazon").waitFor({ timeout: 5000 });
    await view.getByRole("tab", { name: /DHL/ }).click();
    await view.getByText("Hier steht die Seite „Meine Sendungen\" von DHL").waitFor({ timeout: 5000 });
    await view.getByRole("button", { name: "Anmeldung in den Einstellungen" }).click();
    const panel = page.locator(".osone-settings");
    await panel.getByText("Anmeldung für Meine Lieferungen").waitFor({ timeout: 8000 });
    const cards = panel.locator(".osone-deliveries-card");
    if ((await cards.count()) !== 2) throw new Error(`expected a card for Amazon and one for DHL, saw ${await cards.count()}`);
    await panel.getByText(/OSone\s+speichert kein Passwort/).waitFor({ timeout: 5000 });
    // "Anmelden" leads to the provider's page in the tab.
    await cards.nth(1).getByRole("button", { name: "Bei DHL anmelden" }).click();
    await page.locator('.osone-deliveries[data-provider="dhl"]').waitFor({ timeout: 8000 });
    if (await panel.isVisible().catch(() => false)) throw new Error("the settings stayed open over the tab");
    // By voice: One opens the tab, and DHL's part of it.
    await go("Reden");
    await api("POST", "/osone/local/tab", { tab: "Meine Lieferungen" });
    await page.locator('.osone-deliveries[data-provider="amazon"]').waitFor({ timeout: 8000 });
    await api("POST", "/osone/local/tab", { tab: "DHL" });
    await page.locator('.osone-deliveries[data-provider="dhl"]').waitFor({ timeout: 8000 });
    await go("Reden");
    if (await page.locator(".osone-deliveries").count()) throw new Error("the tab stayed open");
  });
  await check("2.0.0: one AI only. No choice of another model, no key field, no Muse anywhere", async () => {
    const museTab = () => page.locator("nav.osone-dock button", { hasText: /Muse/ });
    if (await museTab().count()) throw new Error("the bar still shows a tab for Muse");
    for (const gone of ["/osone/local/muse", "/osone/brain"]) {
      const answer = await api("GET", gone);
      if (answer.status !== 404) throw new Error(`${gone} still answers with ${answer.status}`);
    }
    const refused = await (await api("POST", "/osone/local/tab", { tab: "Muse" })).json();
    if (refused.ok !== false || !String(refused.message).includes("gibt es nicht")) throw new Error(`opening a tab Muse answered ${JSON.stringify(refused)}`);
    if ((refused.tabs ?? []).some((name) => /muse/i.test(name))) throw new Error("One would still name a tab Muse");
    const status = await (await api("GET", "/osone/system/status")).json();
    if ("brain" in status || "brain_provider" in status) throw new Error("the status still names a choice of the brain");
    if (!(await page.locator(".osone-settings").count())) await page.getByRole("button", { name: "Einstellungen" }).click();
    try {
      const panel = page.locator(".osone-settings");
      await settingsTab("KI");
      await panel.getByText("Welche KI antwortet?").waitFor({ timeout: 8000 });
      await panel.getByText("Es ist die einzige KI in OSone").waitFor({ timeout: 5000 });
      const shown = (await panel.locator(".osone-settings-pane").textContent()) ?? "";
      for (const word of ["Claude", "Anthropic", "API-Schlüssel", "Muse", "Meta", "Online mit"]) {
        if (shown.includes(word)) throw new Error(`Einstellungen → KI still says "${word}"`);
      }
      if (await panel.locator('input[type="password"], input[type="radio"]').count()) throw new Error("Einstellungen → KI still has a key field or a choice");
    } finally {
      if (await page.locator(".osone-settings").count()) await page.getByRole("button", { name: "Einstellungen" }).click();
    }
    await go("Reden");
  });
  await check("Deine Spiele: one tile, and it opens the game in the browser of OSone", async () => {
    await go("Spiele");
    const view = page.locator(".osone-games");
    await view.waitFor({ timeout: 8000 });
    const tiles = view.locator(".osone-games-tile");
    if ((await tiles.count()) !== 1) throw new Error(`expected one game, saw ${await tiles.count()}`);
    const tile = (await tiles.first().textContent()) ?? "";
    if (!tile.includes("Pac-Man online") || !tile.includes("pacmanonline.org/game-de") || !tile.includes("Spielen")) throw new Error(`the tile says: ${tile}`);
    await tiles.first().click();
    const browser = page.locator(".osone-browser");
    await browser.waitFor({ timeout: 8000 });
    const address = await browser.getByLabel("Adresse").inputValue();
    if (address !== "https://pacmanonline.org/game-de") throw new Error(`the browser opened ${address}`);
    await browser.getByRole("button", { name: "Schließen" }).click();
    await view.waitFor({ timeout: 5000 }); // back on Deine Spiele
    await api("POST", "/osone/local/tab", { tab: "Reden" });
    await api("POST", "/osone/local/tab", { tab: "Deine Spiele" });
    await view.waitFor({ timeout: 8000 });
    await go("Reden");
  });
  await check("Presse: the top ten of a source, all its news, and a headline opens in the browser", async () => {
    await go("Presse");
    const card = page.locator('.osone-press-card[data-source="n-tv.de"]');
    await card.waitFor({ timeout: 30_000 });
    let loaded = false;
    for (let attempt = 1; attempt <= 3 && !loaded; attempt++) {
      loaded = await card.locator(".osone-press-list li").first().waitFor({ timeout: 30_000 }).then(() => true, () => false);
      if (!loaded) await page.getByRole("button", { name: "Aktualisieren" }).click();
    }
    if (!loaded) {
      console.log("   NOTE: n-tv.de did not answer from this test machine; the card says:", ((await card.textContent()) ?? "").slice(0, 160));
      await go("Reden");
      return;
    }
    const top = await card.locator(".osone-press-list li").count();
    if (top < 1 || top > 10) throw new Error(`expected up to ten headlines, saw ${top}`);
    const first = ((await card.locator(".osone-press-link").first().textContent()) ?? "").trim();
    console.log(`   n-tv.de: ${top} headlines, first: ${first.slice(0, 80)}`);
    // One reads along: the headline is known to the services (for 24 hours).
    const view = await (await api("GET", "/osone/local/press")).json();
    if (view.keep_hours !== 24 || view.refresh_minutes !== 60 || view.kept < top) throw new Error(`kept ${view.kept}, keep_hours ${view.keep_hours}, refresh ${view.refresh_minutes}`);
    // All news of the source.
    await card.locator(".osone-press-more").click();
    await page.locator(".osone-press-articles li").first().waitFor({ timeout: 30_000 });
    const all = await page.locator(".osone-press-articles li").count();
    if (all < top) throw new Error(`"Die Quelle" shows ${all} news, fewer than the top ${top}`);
    // A click on a headline opens the article in the browser inside OSone.
    await page.locator(".osone-press-articles .osone-press-link").first().click();
    await page.locator(".osone-browser").waitFor({ timeout: 8000 });
    const address = await page.locator(".osone-browser").getByLabel("Adresse").inputValue();
    if (!/^https?:\/\//.test(address)) throw new Error(`the browser shows ${address}`);
    await page.locator(".osone-browser").getByRole("button", { name: "Schließen" }).click();
    await page.locator(".osone-press").waitFor({ timeout: 5000 }); // the press tab is still there
    await go("Reden");
  });
  await check("Volume: the dial above the menu turns by key, keeps its place and turns One down", async () => {
    await go("Reden");
    const dial = page.getByRole("slider", { name: "Lautstärke von One" });
    await dial.focus();
    await page.keyboard.press("Home");
    if ((await dial.getAttribute("aria-valuenow")) !== "0") throw new Error("Home did not turn it to 0");
    await page.keyboard.press("PageUp");
    if ((await dial.getAttribute("aria-valuenow")) !== "20") throw new Error("four steps are not 20");
    if ((await page.evaluate(() => localStorage.getItem("osone.voice.volume"))) !== "0.2") throw new Error("the volume was not kept");
    const loud = await page.evaluate(() => [...document.querySelectorAll("audio")].map((a) => a.volume));
    if (loud.some((v) => v > 0.1)) throw new Error(`One still plays at ${loud.join(", ")}`);
    await page.keyboard.press("End");
    if ((await dial.getAttribute("aria-valuenow")) !== "100") throw new Error("End did not turn it to 100");
  });
  await check("Menu: four dials with their names in the order asked for, every name in the window and reachable, at three widths", async () => {
    const want = "Messages|Chat|Reden|Post|MAIL-1|Lieferungen|Tagebuch|Tag|Notizen|Wetter|Presse|Spotify|Musik|Photos|Spiele|Browser|Office|Apps|Schwarm";
    const got = (await page.locator("nav.osone-dock button").allTextContents()).join("|");
    if (got !== want) throw new Error(`order is ${got}`);
    const memory = page.locator("button.osone-memory-button");
    if (((await memory.textContent()) ?? "").trim() !== "Gedächtnis") throw new Error(`the button says ${await memory.textContent()}`);
    for (const width of [2490, 1920, 1440]) {
      await page.setViewportSize({ width, height: 1000 });
      await page.waitForTimeout(300);
      const bad = await page.evaluate(() =>
        [...document.querySelectorAll(".osone-waves button")]
          .filter((b) => {
            const r = b.getBoundingClientRect();
            const top = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
            return r.left < 0 || r.right > innerWidth || r.top + r.height / 2 > innerHeight || top?.closest("button") !== b;
          })
          .map((b) => b.textContent),
      );
      if (bad.length) throw new Error(`at ${width} px these cannot be reached: ${bad.join(", ")}`);
      // Right of the fourth dial: Gedächtnis, Einstellungen, microphone, one below the other.
      const ys = await page.evaluate(() => [".osone-memory-button", ".osone-settings-button", ".osone-mic"].map((c) => document.querySelector(`.osone-waves ${c}`)?.getBoundingClientRect().y ?? -1));
      if (!(ys[0] > 0 && ys[0] < ys[1] && ys[1] < ys[2])) throw new Error(`order at the fourth dial: ${ys.join(", ")}`);
    }
    // 4.0.0: a dial opens what it is turned to, only the dial of the open page is off zero, and zero is "Reden".
    const dials = () => page.locator(".osone-menu-dial").evaluateAll((all) => all.map((d) => d.getAttribute("aria-valuetext")).join());
    await go("Wetter");
    if ((await dials()) !== "Null,Wetter,Null,Null") throw new Error(`the dials show ${await dials()}`);
    await page.locator('.osone-menu-dial[data-dial="2"]').focus();
    await page.keyboard.press("ArrowRight");
    await page.keyboard.press("Enter");
    await until("the dial did not open Presse", async () => (await tabButton("Presse").getAttribute("data-active")) === "true", 8000);
    // Left of "Notizen", the first name right of the dial, lies zero.
    await go("Notizen");
    await page.locator('.osone-menu-dial[data-dial="2"]').focus();
    await page.keyboard.press("ArrowLeft");
    await until("zero did not lead to Reden", async () => (await tabButton("Reden").getAttribute("data-active")) === "true", 8000);
    // The top is one line too: One's state in the middle and "Internet" (when it shows) at the same height.
    const act = await page.locator(".osone-activity").boundingBox();
    const net = await page.locator(".osone-online").boundingBox().catch(() => null);
    if (act && net && Math.abs(act.y + act.height / 2 - (net.y + net.height / 2)) > 2) throw new Error(`top line: ${JSON.stringify([act, net])}`);
    await page.setViewportSize({ width: 1440, height: 900 });
    await go("Gedächtnis");
    if ((await page.locator("main").getAttribute("data-surface")) !== "memory") throw new Error("the button did not open the memory");
    await go("Reden");
  });
  await check("Deine Messages: the tab asks for Whatsie and says plainly when it is not installed", async () => {
    // Whatsie is not on the test computer: the tab has to say so (and how to install it) instead of doing nothing.
    await page.locator("nav.osone-dock").getByRole("button", { name: "Messages", exact: true }).click();
    await page.locator(".osone-activity", { hasText: /Whatsie ist auf diesem Rechner nicht installiert/ }).waitFor({ timeout: 8000 });
    const asked = await (await api("POST", "/osone/local/tab", { tab: "WhatsApp" })).json();
    if (asked.ok !== false || asked.tab !== "messages" || !/snap install whatsie/.test(asked.message)) throw new Error(JSON.stringify(asked));
  });
  await check("Spotify: the tab asks for Spotify and says plainly when it is not installed", async () => {
    await page.locator("nav.osone-dock").getByRole("button", { name: "Spotify", exact: true }).click();
    await page.locator(".osone-activity", { hasText: /Spotify ist auf diesem Rechner nicht installiert/ }).waitFor({ timeout: 15_000 });
    const asked = await (await api("POST", "/osone/local/tab", { tab: "Spotify" })).json();
    if (asked.ok !== false || asked.tab !== "spotify") throw new Error(JSON.stringify(asked));
    const read = await (await api("GET", "/osone/local/tab/read?tab=spotify")).json();
    if (!read.ok || !/Spotify/.test(read.text)) throw new Error(JSON.stringify(read));
  });
  await check("Musik and MAIL-1: both pages open and say plainly what is missing on this computer", async () => {
    await go("Musik");
    await page.locator(".osone-music", { hasText: /MMP-1 ist auf diesem Rechner nicht installiert/ }).waitFor({ timeout: 10_000 });
    await go("MAIL-1");
    await page.locator(".osone-mail1", { hasText: /Hier ist noch kein Postfach/ }).waitFor({ timeout: 10_000 });
    const sent = await (await api("POST", "/osone/local/mail1/send", { mail: { to: "a@example.org", text: "x" } })).json();
    if (sent.ok !== false) throw new Error(JSON.stringify(sent));
  });
  await check("Corner: day, time and the weather stand together and the weather loads by itself", async () => {
    await go("Reden");
    const line = page.locator(".osone-info");
    await line.waitFor({ timeout: 8000 });
    await line.getByText(/°|Wetter nicht erreichbar/).waitFor({ timeout: 20_000 });
    const text = await line.innerText();
    const place = await page.locator(".osone-info-weather").getAttribute("title");
    if (!/Version test/.test(text)) throw new Error(`the version is missing: ${text}`);
    if (!/\d{2}\.\d{2}\. · \d{2}:\d{2}/.test(text) || !/Bergheim/i.test(place ?? "")) throw new Error(`the line says: ${text} (${place})`);
    console.log("   top line:", text.replace(/\n/g, " "));
    if ((await page.getByText(/Ort ändern/i).count()) > 0) throw new Error("the place button is still in the corner");
  });
  await check("Einstellungen: place for the weather, Mein Ubuntu and Stimme are there", async () => {
    await page.getByRole("button", { name: "Einstellungen" }).click();
    const panel = page.locator(".osone-settings");
    await settingsTab("Wetter");
    await panel.getByText("Ort für das Wetter").waitFor({ timeout: 8000 });
    await panel.getByPlaceholder("Stadt").fill("Köln");
    await panel.getByRole("button", { name: "Ort suchen" }).click();
    const found = await panel.locator(".osone-settings-hits button", { hasText: /Köln/ }).first().waitFor({ timeout: 25_000 }).then(() => true, () => false);
    if (found) {
      await panel.locator(".osone-settings-hits button", { hasText: /Köln/ }).first().click();
      await panel.getByText(/Jetzt: Köln/).waitFor({ timeout: 5000 });
      await page.locator('.osone-info-weather[title*="Köln"]').waitFor({ timeout: 5000 });
    } else {
      if (!(await panel.getByText(/nicht erreichbar|Nichts gefunden/).count())) throw new Error("no result and no message");
      console.log("   NOTE: the place search (Open-Meteo) did not answer from this test machine.");
    }
    await settingsTab("Stimme");
    // 2.0.1: the page "Stimme" of the original project (three presets) is gone, and so is the way to it.
    if (await panel.getByRole("button", { name: "Seite Stimme öffnen" }).count()) throw new Error("the page Stimme can still be opened");
    await settingsTab("Mein Ubuntu");
    await page.locator(".osone-settings").getByRole("button", { name: "Seite Mein Ubuntu öffnen" }).click();
    await page.waitForTimeout(1200);
    if ((await page.locator("main").getAttribute("data-surface")) !== "your_computer") throw new Error("Mein Ubuntu did not open");
    await go("Reden");
  });
  await check("Einstellungen: Jürgen is the only voice and speech output can be switched", async () => {
    await page.getByRole("button", { name: "Einstellungen" }).click();
    await settingsTab("Stimme");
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
    // One voice on this computer since 2.0.1: Jürgen (Pocket TTS). Nothing to choose, no pace to set.
    const rows = voices.locator(".osone-voice-row");
    if ((await rows.count()) !== 1) throw new Error(`expected Jürgen alone, saw ${await rows.count()} rows`);
    const row = (await rows.first().textContent()) ?? "";
    if (!row.includes("Jürgen") || !row.includes("24 kHz") || !row.includes("Probe hören")) throw new Error(`the voice row says: ${row}`);
    if (/Ramona/.test((await voices.textContent()) ?? "")) throw new Error("Ramona is still named in the settings");
    if (await voices.locator("#osone-pace, input[type=radio]").count()) throw new Error("a choice of voice or pace is still shown");
    const view = await (await api("GET", "/osone/local/voice")).json();
    if (view.chosen.engine !== "pocket" || view.chosen.voice !== "juergen" || "standard" in view) throw new Error(`the voice is ${JSON.stringify(view)}`);
    const juergen = await api("GET", "/osone/local/voice/sample?voice=pocket");
    if (!juergen.ok || (await juergen.arrayBuffer()).byteLength < 48000) throw new Error("no sample from Jürgen");
    const ramona = await api("GET", "/osone/local/voice/sample?voice=standard");
    if (ramona.ok) throw new Error("Ramona still speaks a sample");
    const back = await api("PUT", "/osone/local/voice", { engine: "standard" });
    if (back.status !== 400) throw new Error(`choosing Ramona answered ${back.status}`);
    // No further voice and no way to one: neither sections nor addresses for the OpenAI voice or a local voice service.
    if (await voices.locator(".osone-openai, .osone-local-voice").count()) throw new Error("a section for another voice is still shown");
    for (const path of ["/osone/local/openai", "/osone/local/local-voice"]) {
      const gone = await api("GET", path);
      if (gone.status !== 404) throw new Error(`${path} still answers (${gone.status})`);
    }
    if (view.voices.length !== 1 || view.voices[0].id !== "juergen" || view.openai || view.local) throw new Error(JSON.stringify(view));
    await page.locator(".osone-settings").getByRole("button", { name: "Schließen" }).click();
  });
  await check("Mikrofon: the bars show the signal strength (a test tone is fed into the microphone)", async () => {
    await page.locator(".osone-mic-level").waitFor({ timeout: 5000 });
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
  // From here on One is written to. The test browser's microphone plays a tone without end, and now and then
  // the speech recognition hears a sentence in it ("Das war's."), which then takes the place of the written one.
  // So the microphone is switched off for the written checks, as a person would do who types.
  {
    const mic = page.locator(".osone-mic");
    if ((await mic.getAttribute("aria-checked")) === "true") await mic.click();
    console.log("microphone for the written checks:", (await mic.getAttribute("aria-checked")) === "true" ? "on" : "off");
  }

  // Karten: write to One, her answer has to appear as text.
  await page.locator("nav.osone-dock button", { hasText: /^Chat$/ }).click();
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
  await check("Gedächtnis by voice: a backup is made, and restoring happens only after the spoken yes", async () => {
    const overview = async () => (await api("GET", "/osone/local/backup")).json();
    let answer = await tell("Sichere dein Gedächtnis");
    await until("no backup was made", async () => (await overview()).backups.some((b) => b.kind === "voice"));
    const made = (await overview()).backups.length;
    console.log("   One:", (await answer()).slice(0, 140));
    await (await api("POST", "/osone/memories", { category: "places", summary: "Nur bis zum gesprochenen Ja" })).json();
    answer = await tell("Stell die letzte Sicherung wieder her");
    const question = await answer();
    console.log("   One:", question.slice(0, 200));
    // The question is the program's own sentence, word for word, whatever model is running.
    if (!/Soll ich den Stand von heute um .{3,40} zurückholen\? Das ersetzt mein heutiges Gedächtnis mit .{3,30} durch .{3,30}\. Sag Ja, dann mache ich es\./.test(question)) throw new Error("One did not ask the fixed question");
    if (!(await memories()).includes("Nur bis zum gesprochenen Ja")) throw new Error("the memory was restored before the yes");
    if ((await overview()).backups.some((b) => b.kind === "before-restore") || (await overview()).backups.length < made) throw new Error("something was restored before the yes");
    answer = await tell("Ja");
    await until("the yes did not restore the backup", async () => !(await memories()).includes("Nur bis zum gesprochenen Ja"), 30_000);
    const done = await answer();
    console.log("   One:", done.slice(0, 200));
    if (!/Erledigt\. Mein Gedächtnis ist wieder auf dem Stand von heute/.test(done)) throw new Error("One did not confirm the restore in the fixed words");
    if (!(await overview()).backups.some((b) => b.kind === "before-restore")) throw new Error("today's state was not backed up before restoring");
  });
  await check("One learns by voice: a lesson is stored and handed to her from then on", async () => {
    const answer = await tell("Ab jetzt antwortest du mir immer in höchstens zwei Sätzen");
    await until("the lesson was not stored", async () => (await (await api("GET", "/osone/local/lessons")).json()).items.some((l) => /zwei Sätzen/.test(l.text)));
    await answer();
  });
  await check("Search over everything by voice: a note is found and stands on the page", async () => {
    await api("POST", "/osone/local/notes", { text: "Geschenk für Quentin besorgen" });
    const answer = await tell("Was habe ich über Quentin?");
    await page.locator('.osone-find [data-group="notizen"]', { hasText: "Geschenk für Quentin" }).waitFor({ timeout: 20_000 });
    const said = await answer();
    if (!/Quentin/.test(said) || !/Notizen/.test(said)) throw new Error(`One said: ${said}`);
    const notes = (await (await api("GET", "/osone/local/notes")).json()).notes;
    await api("DELETE", `/osone/local/notes?id=${encodeURIComponent(notes.find((n) => n.text.includes("Quentin")).id)}`);
    await page.locator(".osone-find").getByRole("button", { name: "Zurück zum Gespräch" }).click();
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
  await check("Rule 3: a question of knowledge is searched on the web first and the answer names where", async () => {
    const search = await (await api("GET", "/osone/local/search?q=" + encodeURIComponent("Wie hoch ist der Kölner Dom"))).json();
    console.log(`   web search from this machine: ok=${search.ok} ${search.ok ? `${search.items.length} results via ${search.source}` : search.message}`);
    // A plain question is conversation: the window may go back to "Reden" while One answers (it did in the
    // first runs of this check). Her answer is read in "Dein Chat", where the conversation stands as text.
    const karten = async () => {
      if (await field.isVisible().catch(() => false)) return;
      await page.locator("nav.osone-dock button", { hasText: /^Chat$/ }).click();
      await field.waitFor({ timeout: 15_000 });
    };
    const ask = async (sentence) => {
      await karten();
      const before = await page.locator(".osone-chat-line.one").count();
      await field.fill(sentence);
      await page.keyboard.press("Enter");
      await until(`no answer to "${sentence}"`, async () => {
        await karten();
        return (await page.locator(".osone-chat-line.one").count()) > before;
      }, 180_000);
      return (await page.locator(".osone-chat-line.one").last().textContent()) ?? "";
    };
    const said = await ask("Wie hoch ist der Kölner Dom?");
    console.log("   One:", said.slice(0, 260));
    if (search.ok && search.items.length) {
      if (!/Nachgeschlagen bei \S+|Quellen?\b/.test(said)) throw new Error("the answer names no source");
    } else if (!said.includes("Im Internet konnte ich das gerade nicht prüfen")) throw new Error("the answer does not say that it could not be checked");
    // Small talk is not sent to a search engine and gets no source.
    const chat = await ask("Danke, das war nett.");
    console.log("   One:", chat.slice(0, 140));
    if (/Nachgeschlagen bei|nicht prüfen/.test(chat)) throw new Error("small talk was checked on the web");
    await karten();
  });
  await check("Rule 2: while One speaks the running line offers Stopp, and only then", async () => {
    const stop = page.locator(".osone-activity-stop");
    await api("POST", "/osone/local/activity", { text: "One spricht" });
    await stop.waitFor({ timeout: 8000 });
    await stop.click({ timeout: 5000 }); // a real click: the line must take the pointer while she speaks
    await api("POST", "/osone/local/activity", { text: "One hört zu" });
    await until("Stopp stayed although One no longer speaks", async () => (await stop.count()) === 0, 8000);
  });
  await check("Presse by voice: One opens the first news item of a source in the browser", async () => {
    const source = await (await api("GET", "/osone/local/press/source?q=n-tv")).json();
    if (!source.ok || !source.items.length) return console.log("   NOTE: n-tv.de did not answer on this test machine:", source.message);
    const answer = await tell("Öffne die erste Nachricht von n-tv");
    await page.locator(".osone-browser").waitFor({ timeout: 30_000 });
    const address = await page.locator(".osone-browser").getByLabel("Adresse").inputValue();
    if (new URL(address).hostname !== new URL(source.items[0].link).hostname) throw new Error(`the browser shows ${address}, the first news item is ${source.items[0].link}`);
    console.log("   One:", (await answer()).slice(0, 160));
    await page.locator(".osone-browser").getByRole("button", { name: "Schließen" }).click();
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
    await page.locator(".osone-board").waitFor({ timeout: 20_000 });
    await answer().catch(() => undefined);
    for (const [tab, label] of [["wetter", "Wetter"], ["office", "Office"], ["gedaechtnis", "Gedächtnis"], ["photos", "Photos"], ["apps", "Apps"], ["schwarm", "Schwarm"], ["post", "Post"], ["mail1", "MAIL-1"], ["musik", "Musik"], ["start", "Start"], ["karten", "Chat"]]) {
      const opened = await (await api("POST", "/osone/local/tab", { tab })).json();
      if (!opened.ok) throw new Error(`tab ${tab} was not opened: ${JSON.stringify(opened)}`);
      // "Start" has no button in the bar since 2.5.0; One still opens the page.
      if (tab === "start") await until("the window did not show Start", async () => (await page.locator("main").getAttribute("data-surface")) === "home", 8000);
      else await until(`the window did not show ${label}`, async () => (await tabButton(label).getAttribute("data-active")) === "true", 8000);
      const read = await (await api("GET", `/osone/local/tab/read?tab=${tab}`)).json();
      if (!read.ok || !read.text) throw new Error(`tab ${tab} could not be read`);
    }
    if (await page.locator(".osone-board").count()) throw new Error("Dein Tag stayed open over another tab");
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
  await check("Gedächtnis: the memory is backed up and restored from the window, and restoring asks first", async () => {
    const overview = async () => (await api("GET", "/osone/local/backup")).json();
    const had = (await overview()).backups.length;
    await go("Gedächtnis");
    await page.getByRole("button", { name: "Sicherung", exact: true }).click();
    const card = page.locator(".osone-backup");
    await card.getByText(/Zuletzt gesichert|Noch nicht gesichert/).waitFor({ timeout: 8000 });
    await card.getByRole("button", { name: "Jetzt sichern" }).click();
    await card.getByText("Gesichert.").waitFor({ timeout: 10_000 });
    const after = await overview();
    if (after.backups.length <= had || after.last.kind !== "manual") throw new Error(`backups: ${had} -> ${after.backups.length}, last ${after.last?.kind}`);
    const before = after.backups.filter((b) => b.kind === "before-restore").length;
    if (!/^Zuletzt gesichert: Heute, \d\d:\d\d$/.test((await card.locator("h3").first().textContent()) ?? "")) throw new Error(`headline: ${await card.locator("h3").first().textContent()}`);
    // The backup holds the memory and never the mail access or the key.
    const text = await (await import("node:fs/promises")).readFile(`${process.env.HOME}/OSone-Sicherung/${after.last.id}.json`, "utf8");
    if (!text.includes("Probe nach dem Bearbeiten")) throw new Error("the backup file does not hold the memory");
    if (/password|api_key|sk-ant-/i.test(text)) throw new Error("the backup file holds a secret");
    // An entry made after the backup is gone after restoring it; "Abbrechen" changes nothing.
    await (await api("POST", "/osone/memories", { category: "places", summary: "Nur bis zum Wiederherstellen" })).json();
    await page.locator(".osone-paper-card", { hasText: "Nur bis zum Wiederherstellen" }).first().waitFor({ timeout: 8000 });
    const ask = page.locator(".osone-backup-ask");
    await card.getByRole("button", { name: "Wiederherstellen…" }).first().click();
    await ask.getByText(/zurückholen\?/).waitFor({ timeout: 5000 });
    await ask.getByRole("button", { name: "Abbrechen" }).click();
    await ask.waitFor({ state: "detached", timeout: 5000 });
    if (!(await memories()).includes("Nur bis zum Wiederherstellen")) throw new Error("Abbrechen changed the memory");
    await card.getByRole("button", { name: "Wiederherstellen…" }).first().click();
    await ask.getByRole("button", { name: "Wiederherstellen", exact: true }).click();
    await card.getByText(/^Wiederhergestellt/).waitFor({ timeout: 10_000 });
    await until("the entry made after the backup is still there", async () => !(await memories()).includes("Nur bis zum Wiederherstellen"));
    if (!(await memories()).includes("Probe nach dem Bearbeiten")) throw new Error("the backed-up entry is missing after restoring");
    await page.locator(".osone-paper-card", { hasText: "Nur bis zum Wiederherstellen" }).first().waitFor({ state: "detached", timeout: 8000 });
    const restored = await overview();
    if (restored.backups.filter((b) => b.kind === "before-restore").length !== before + 1) throw new Error("today's state was not backed up before restoring");
    // The folder: a place outside the home folder is refused with the reason; the daily backup can be switched.
    await card.getByRole("button", { name: "Ändern…" }).click();
    await card.getByLabel("Ordner").fill("/etc/osone");
    await card.getByRole("button", { name: "Übernehmen" }).click();
    await card.getByText(/persönlichen Ordner/).waitFor({ timeout: 8000 });
    await card.getByRole("button", { name: "Abbrechen" }).click();
    if ((await overview()).dir !== "~/OSone-Sicherung") throw new Error("the refused folder was stored");
    await card.getByLabel(/Täglich automatisch sichern/).click();
    await until("the daily backup was not switched off", async () => (await overview()).auto === false);
    await card.getByLabel(/Täglich automatisch sichern/).click();
    await until("the daily backup was not switched on again", async () => (await overview()).auto === true);
    await page.getByRole("button", { name: "Sicherung", exact: true }).click();
    if (await card.count()) throw new Error("the backup card did not close");
  });
  await check("Einstellungen: lessons are listed", async () => {
    if (!(await page.locator(".osone-settings").count())) await page.getByRole("button", { name: "Einstellungen" }).click();
    await settingsTab("Gedächtnis");
    await page.locator(".osone-lessons").getByText(/zwei Sätzen/).waitFor({ timeout: 8000 });
    await page.locator(".osone-settings").getByRole("button", { name: "Schließen" }).click();
  });
  await go("Chat");

  // After a written exchange: leaving Karten still works, and the lines are there on return.
  await go("Post");
  await go("Gedächtnis");
  await go("Chat");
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
