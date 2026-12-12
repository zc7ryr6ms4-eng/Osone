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
  // Einstellungen has tabs since 1.1.0: every area is one click away.
  const settingsTab = async (name) => {
    await page.locator(".osone-settings-tabs button", { has: page.locator("b", { hasText: new RegExp(`^${name}$`) }) }).click();
    await page.waitForTimeout(300);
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
  await check("Einstellungen: nine tabs, and what stood there before is in one of them", async () => {
    await page.getByRole("button", { name: "Einstellungen" }).click();
    const panel = page.locator(".osone-settings");
    const names = await panel.locator(".osone-settings-tabs button b").allTextContents();
    if (names.join("|") !== "Allgemein|KI|Stimme|Wetter|Presse|Lieferungen|Gedächtnis|Konten und Apps|Mein Ubuntu") throw new Error(`tabs are ${names.join("|")}`);
    await panel.getByLabel("Name der KI").waitFor({ timeout: 5000 });
    await panel.getByText("Ursprung").first().waitFor({ timeout: 5000 });
    await panel.getByRole("button", { name: "OSone beenden" }).waitFor({ timeout: 5000 });
    await settingsTab("KI");
    await panel.getByText("Welche KI antwortet?").waitFor({ timeout: 8000 });
    await panel.getByLabel("API-Schlüssel").waitFor({ timeout: 5000 });
    await panel.getByRole("button", { name: "Verbindung testen" }).waitFor({ timeout: 5000 });
    await settingsTab("Stimme");
    await panel.getByText("Stimme von One").waitFor({ timeout: 8000 });
    await panel.locator("#osone-pace").waitFor({ timeout: 5000 });
    await panel.getByRole("button", { name: "Seite Stimme öffnen" }).waitFor({ timeout: 5000 });
    await settingsTab("Wetter");
    await panel.getByText("Ort für das Wetter").waitFor({ timeout: 5000 });
    await settingsTab("Gedächtnis");
    await panel.getByText("Was One gelernt hat").waitFor({ timeout: 8000 });
    await panel.locator(".osone-backup").getByRole("button", { name: "Jetzt sichern" }).waitFor({ timeout: 8000 });
    await settingsTab("Konten und Apps");
    await panel.getByText("E-Mail (nur lesen)").waitFor({ timeout: 8000 });
    await panel.getByLabel("Bildordner").waitFor({ timeout: 5000 });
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
  await check("Meine Lieferungen: the tab, its two providers, and the sign-in is reached from Einstellungen", async () => {
    // This test runs in a plain browser window, where shops do not let their pages be embedded: the real pages
    // in OSone's own web view are checked against the installed program (scripts/desktop_test.mjs).
    await go("Meine Lieferungen");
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
  await check("Muse von Meta: off by default; switching it on asks first, then the tab is in the bar; off again and it is gone", async () => {
    const museTab = () => page.locator("nav.osone-dock button", { hasText: /^Dein Muse$/ });
    const muse = async () => (await api("GET", "/osone/local/muse")).json();
    const waitUntil = async (what, test, ms) => {
      const end = Date.now() + ms;
      while (Date.now() < end) {
        if (await test().catch(() => false)) return;
        await page.waitForTimeout(250);
      }
      throw new Error(what);
    };
    const before = await muse();
    if (before.enabled !== false || before.mic !== false) throw new Error(`Muse does not start off: ${JSON.stringify(before)}`);
    if (await museTab().count()) throw new Error("the bar shows the tab Dein Muse although Muse is off");
    const refused = await (await api("POST", "/osone/local/tab", { tab: "Muse" })).json();
    if (refused.ok !== false || !String(refused.message).includes("Muse ist aus")) throw new Error(`opening the tab answered ${JSON.stringify(refused)}`);
    if (!(await page.locator(".osone-settings").count())) await page.getByRole("button", { name: "Einstellungen" }).click();
    try {
      const panel = page.locator(".osone-settings");
      await settingsTab("KI");
      await panel.getByText("Welche KI antwortet?").waitFor({ timeout: 8000 }); // the choice of the brain is still there
      const card = panel.locator(".osone-muse-settings");
      await card.getByText("Aus. Kein Reiter in der Leiste").waitFor({ timeout: 8000 });
      const toggle = card.getByRole("switch", { name: "Muse einschalten" });
      if ((await toggle.getAttribute("aria-checked")) !== "false") throw new Error("the switch is not off");
      // One click does not switch it on: the window that says what it means comes first, and "Abbrechen" leaves it off.
      await toggle.click();
      const ask = card.getByRole("dialog");
      await ask.getByText("Muse bekommt keinen Zugriff auf diesen Rechner").waitFor({ timeout: 5000 });
      if ((await muse()).enabled !== false) throw new Error("Muse was switched on before the yes");
      await ask.getByRole("button", { name: "Abbrechen" }).click();
      if ((await muse()).enabled !== false || (await museTab().count())) throw new Error("Abbrechen switched Muse on");
      await toggle.click();
      await card.getByRole("button", { name: "Ja, Muse einschalten" }).click();
      await waitUntil("the switch did not go on", async () => (await toggle.getAttribute("aria-checked")) === "true", 8000);
      const on = await muse();
      if (on.enabled !== true || on.mic !== false) throw new Error(`after the yes: ${JSON.stringify(on)}`);
      await card.getByText("So läuft die Anmeldung").waitFor({ timeout: 5000 });
      const mic = card.getByRole("checkbox", { name: /Mikrofon im Reiter/ });
      if (await mic.isChecked()) throw new Error("the microphone is allowed without being asked for");
      await waitUntil("the tab Muse did not appear in the bar", async () => (await museTab().count()) === 1, 8000);
      // "Bei Muse anmelden" leads to the tab; in this plain browser window it explains where the page appears.
      await card.getByRole("button", { name: "Bei Muse anmelden" }).click();
      const view = page.locator(".osone-muse");
      await view.getByText("Hier steht die Seite muse.ai von Meta").waitFor({ timeout: 8000 });
      if (((await view.locator("h2").textContent()) ?? "").trim() !== "Dein Muse") throw new Error("the tab is not headed Dein Muse");
      if ((await museTab().getAttribute("data-active")) !== "true") throw new Error("the tab Muse is not marked as open");
      if (await page.locator(".osone-settings").count()) throw new Error("Einstellungen stayed open over the tab");
      // One can open it too, and is told that she cannot read it.
      await view.getByRole("button", { name: "Schließen" }).click();
      const opened = await (await api("POST", "/osone/local/tab", { tab: "Muse" })).json();
      if (opened.label !== "Dein Muse") throw new Error(`One calls the tab ${opened.label}`);
      if (!opened.ok) throw new Error(`One could not open the tab: ${JSON.stringify(opened)}`);
      await view.waitFor({ timeout: 8000 });
      const read = await (await api("GET", "/osone/local/tab/read?tab=muse")).json();
      if (!String(read.text).includes("cannot read that page")) throw new Error(`One is told: ${read.text}`);
      // The tick for the bar hides the tab without switching Muse off.
      await api("PUT", "/osone/local/muse", { show_tab: false });
      await waitUntil("the tab stayed in the bar without its tick", async () => (await museTab().count()) === 0, 8000);
      await api("PUT", "/osone/local/muse", { show_tab: true });
      await waitUntil("the tab did not come back", async () => (await museTab().count()) === 1, 8000);
      // Off again, from the switch: the view closes and the tab leaves the bar.
      await view.getByRole("button", { name: "Anmeldung in den Einstellungen" }).click();
      await card.getByRole("switch", { name: "Muse einschalten" }).click();
      await waitUntil("the tab Muse stayed in the bar", async () => (await museTab().count()) === 0, 8000);
      if (await view.count()) throw new Error("the page of Muse stayed open after switching off");
      if ((await muse()).enabled !== false) throw new Error("the switch did not reach the services");
    } finally {
      // Whatever this check finds: Muse is off again and Einstellungen is closed, so the next checks see what they expect.
      await api("PUT", "/osone/local/muse", { enabled: false, show_tab: true, mic: false });
      if (await page.locator(".osone-settings").count()) await page.getByRole("button", { name: "Einstellungen" }).click();
    }
    await go("Reden");
  });
  await check("Deine Spiele: one tile, and it opens the game in the browser of OSone", async () => {
    await go("Deine Spiele");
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
    await go("Meine Presse-Nachrichten");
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
  await check("Tab bar: the order asked for (Deine Photos after Post), and Gedächtnis sits above Einstellungen", async () => {
    const want = "Reden|Start|Dein Tag|Dein Wetter|Schwarm|Deine Karten|Post|Deine Photos|Meine Presse-Nachrichten|Meine Lieferungen|Deine Messages|Meine Musik|Deine Spiele|Apps|Office|Browser";
    const got = (await page.locator("nav.osone-dock button").allTextContents()).join("|");
    if (got !== want) throw new Error(`order is ${got}`);
    const memory = page.locator("button.osone-memory-button");
    if (((await memory.textContent()) ?? "").trim() !== "Gedächtnis") throw new Error(`the button says ${await memory.textContent()}`);
    const [m, e] = [await memory.boundingBox(), await page.locator("button.osone-settings-button").boundingBox()];
    if (!m || !e) throw new Error("a button is not on the screen");
    if (m.y + m.height > e.y || Math.abs(m.x + m.width - (e.x + e.width)) > 2) throw new Error(`Gedächtnis ${JSON.stringify(m)} is not directly above Einstellungen ${JSON.stringify(e)}`);
    await go("Gedächtnis");
    if ((await page.locator("main").getAttribute("data-surface")) !== "memory") throw new Error("the button did not open the memory");
    await go("Reden");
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
    await settingsTab("Wetter");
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
    await settingsTab("Stimme");
    await panel.getByRole("button", { name: "Seite Stimme öffnen" }).click();
    await page.waitForTimeout(1200);
    if ((await page.locator("main").getAttribute("data-surface")) !== "voice_picker") throw new Error("Stimme did not open");
    await page.getByRole("button", { name: "Einstellungen" }).click();
    await settingsTab("Mein Ubuntu");
    await page.locator(".osone-settings").getByRole("button", { name: "Seite Mein Ubuntu öffnen" }).click();
    await page.waitForTimeout(1200);
    if ((await page.locator("main").getAttribute("data-surface")) !== "your_computer") throw new Error("Mein Ubuntu did not open");
    await go("Reden");
  });
  await check("Einstellungen: Ramona and Jürgen can be chosen and speech output can be switched", async () => {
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
    // Two voices on this computer: Ramona (standard) and, since 1.2.0, Jürgen (Pocket TTS).
    const rows = voices.locator(".osone-voice-row:not(.osone-voice-pace)");
    if ((await rows.count()) !== 2) throw new Error(`expected Ramona and Jürgen, saw ${await rows.count()} rows`);
    const row = (await rows.first().textContent()) ?? "";
    if (!row.includes("Ramona") || !row.includes("16 kHz")) throw new Error(`the voice row says: ${row}`);
    const second = (await rows.nth(1).textContent()) ?? "";
    if (!second.includes("Jürgen") || !second.includes("24 kHz") || !second.includes("Probe hören")) throw new Error(`the second voice row says: ${second}`);
    // Choosing Jürgen is kept and shown; choosing Ramona again as well.
    const chosenNow = async () => (await (await api("GET", "/osone/local/voice")).json()).chosen;
    await rows.nth(1).getByRole("radio").check();
    // His model is loaded when he is chosen; that takes a few seconds the first time.
    for (let i = 0; i < 360 && (await chosenNow()).engine !== "pocket"; i++) await page.waitForTimeout(250);
    let now = await chosenNow();
    if (now.engine !== "pocket" || now.voice !== "juergen") throw new Error(`Jürgen was not stored: ${JSON.stringify(now)}`);
    if (!(await rows.nth(1).getByRole("radio").isChecked())) throw new Error("Jürgen is not shown as chosen");
    const juergen = await api("GET", "/osone/local/voice/sample?voice=pocket");
    if (!juergen.ok || (await juergen.arrayBuffer()).byteLength < 48000) throw new Error("no sample from Jürgen");
    await rows.first().getByRole("radio").check();
    for (let i = 0; i < 40 && (await chosenNow()).engine !== "standard"; i++) await page.waitForTimeout(250);
    now = await chosenNow();
    if (now.engine !== "standard") throw new Error(`Ramona was not stored again: ${JSON.stringify(now)}`);
    const sample = await api("GET", "/osone/local/voice/sample?voice=standard");
    if (!sample.ok || (await sample.arrayBuffer()).byteLength < 16000) throw new Error("no sample from Ramona");
    // No further voice and no way to one: neither sections nor addresses for the OpenAI voice or a local voice service.
    if (await voices.locator(".osone-openai, .osone-local-voice").count()) throw new Error("a section for another voice is still shown");
    for (const path of ["/osone/local/openai", "/osone/local/local-voice"]) {
      const gone = await api("GET", path);
      if (gone.status !== 404) throw new Error(`${path} still answers (${gone.status})`);
    }
    const view = await (await api("GET", "/osone/local/voice")).json();
    if (view.voices.length !== 1 || view.voices[0].id !== "juergen" || view.openai || view.local || view.chosen.engine !== "standard") throw new Error(JSON.stringify(view));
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
  // From here on One is written to. The test browser's microphone plays a tone without end, and now and then
  // the speech recognition hears a sentence in it ("Das war's."), which then takes the place of the written one.
  // So the microphone is switched off for the written checks, as a person would do who types.
  {
    const mic = page.locator(".osone-mic");
    if ((await mic.getAttribute("aria-checked")) === "true") await mic.click();
    console.log("microphone for the written checks:", (await mic.getAttribute("aria-checked")) === "true" ? "on" : "off");
  }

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
    // first runs of this check). Her answer is read in "Deine Karten", where the conversation stands as text.
    const karten = async () => {
      if (await field.isVisible().catch(() => false)) return;
      await page.locator("nav.osone-dock button", { hasText: /^Deine Karten$/ }).click();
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
  await check("Einstellungen: the reading pace is slow by rule and can be changed; lessons are listed", async () => {
    if (!(await page.locator(".osone-settings").count())) await page.getByRole("button", { name: "Einstellungen" }).click();
    await settingsTab("Stimme");
    const pace = page.locator("#osone-pace");
    await pace.waitFor({ timeout: 8000 });
    if ((await pace.inputValue()) !== "slow") throw new Error(`pace is ${await pace.inputValue()}`);
    await pace.selectOption("very_slow");
    await until("the pace was not stored", async () => (await (await api("GET", "/osone/local/voice")).json()).chosen.pace === "very_slow");
    await pace.selectOption("slow");
    await until("the pace was not set back", async () => (await (await api("GET", "/osone/local/voice")).json()).chosen.pace === "slow");
    await settingsTab("Gedächtnis");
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
