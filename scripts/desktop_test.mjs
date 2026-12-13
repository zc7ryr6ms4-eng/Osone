// Meine Lieferungen and Deine Spiele (1.4.0) in the INSTALLED program, and that nothing of Muse is left (2.0.0).
//
// The window test (live_ui_test.mjs) runs in a plain browser, where shops do not let their pages be embedded.
// This one talks to the real OSone program, started with --remote-debugging-port, and looks at what its own
// web view does: the shops' pages load there, the store is the deliveries' own, what a shop stores survives a
// restart of OSone, and "Abmelden" removes it. Nobody signs in here: that needs the person's own account.
//
//   node scripts/desktop_test.mjs <port> first    after the first start
//   node scripts/desktop_test.mjs <port> second   after OSone was closed and started again
import { chromium } from "playwright";

const [port = "9333", phase = "first"] = process.argv.slice(2);
const failures = [];
const fail = (what) => {
  failures.push(what);
  console.log("FAILED:", what);
};
const check = async (name, body) => {
  try {
    await body();
    console.log("ok:", name);
  } catch (e) {
    fail(`${name}: ${String(e).slice(0, 400)}`);
  }
};

let browser = null;
for (let i = 0; i < 60 && !browser; i++) {
  browser = await chromium.connectOverCDP(`http://127.0.0.1:${port}`).catch(() => null);
  if (!browser) await new Promise((r) => setTimeout(r, 1000));
}
if (!browser) {
  console.log("DESKTOP TEST FAILED\n  - the program did not open its debugging port");
  process.exit(1);
}
// The window of OSone itself (not a web view inside it). It starts by asking for the first name, as for any
// person; after that the tab bar is there.
let page = null;
let named = false;
let prepared = false;
for (let i = 0; i < 150 && !page; i++) {
  for (const context of browser.contexts()) {
    for (const candidate of context.pages()) {
      if (!candidate.url().includes("renderer/index.html")) continue;
      if (!prepared) {
        // Past One's first interview, the way the window test does it: on a fresh installation she would first
        // ask her five questions aloud. The window reads the profile when it loads, so it is loaded anew.
        const config = await candidate.evaluate(() => window.osone.getConfig()).catch(() => null);
        if (!config?.orchestratorUrl) continue;
        const answer = await fetch(`${config.orchestratorUrl}/osone/profile`, {
          method: "PATCH",
          headers: { Authorization: `Bearer ${config.clientToken ?? ""}`, "Content-Type": "application/json" },
          body: JSON.stringify({ onboarded: true, name: "Test" }),
        }).catch(() => null);
        if (!answer?.ok) continue;
        prepared = true;
        console.log("   profile set (no first interview); loading the window anew");
        await candidate.reload().catch(() => undefined);
        await new Promise((r) => setTimeout(r, 3000));
        continue;
      }
      if (await candidate.locator("nav.osone-dock").count().catch(() => 0)) page = candidate;
      else if (!named && (await candidate.getByPlaceholder("Dein Vorname").isVisible().catch(() => false))) {
        await candidate.getByPlaceholder("Dein Vorname").fill("Test");
        await candidate.keyboard.press("Enter");
        named = true;
        console.log("   gave the first name; waiting for the tab bar");
      }
    }
  }
  if (!page) await new Promise((r) => setTimeout(r, 1000));
}
if (!page) {
  const seen = [];
  for (const context of browser.contexts()) {
    for (const candidate of context.pages()) {
      const text = await candidate.evaluate(() => `${document.querySelector("main")?.getAttribute("data-surface")} | ${document.body.innerText.slice(0, 300)}`).catch(() => "?");
      seen.push(`${candidate.url().slice(-40)} :: ${text.replace(/\s+/g, " ")}`);
    }
  }
  console.log("DESKTOP TEST FAILED\n  - the window with its tab bar did not appear; it shows:\n    " + seen.join("\n    "));
  process.exit(1);
}
const dock = (label) => page.locator("nav.osone-dock button", { hasText: new RegExp(`^${label}$`) });
const guest = (code) => page.evaluate((js) => document.querySelector(".osone-deliveries webview, .osone-browser webview").executeJavaScript(js), code);
const guestUrl = () => page.evaluate(() => document.querySelector(".osone-deliveries webview, .osone-browser webview")?.getURL() ?? "");
const stored = () => page.evaluate(() => window.osone.deliveries.stored());
const until = async (what, test, ms = 45_000) => {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    if (await test().catch(() => false)) return;
    await page.waitForTimeout(500);
  }
  throw new Error(what);
};

// The services, asked the way the window asks them.
const services = async (method, path, body) => {
  const config = await page.evaluate(() => window.osone.getConfig());
  const answer = await fetch(`${config.orchestratorUrl}${path}`, {
    method,
    headers: { Authorization: `Bearer ${config.clientToken ?? ""}`, "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  return { status: answer.status, data: await answer.json().catch(() => null) };
};

if (phase === "first") {
  await check("2.0.0: the installed program knows one AI only, and nothing of Muse or of another model is left", async () => {
    if (await dock("Dein Muse").count()) throw new Error("the bar shows a tab for Muse");
    const bridge = await page.evaluate(() => Object.keys(window.osone));
    if (bridge.includes("muse")) throw new Error("the window still has a bridge for Muse");
    for (const gone of ["/osone/local/muse", "/osone/brain"]) {
      const answer = await services("GET", gone);
      if (answer.status !== 404) throw new Error(`${gone} still answers with ${answer.status}`);
    }
    const status = (await services("GET", "/osone/system/status")).data ?? {};
    if ("brain" in status || "brain_provider" in status) throw new Error("the status still names a choice of the brain");
    console.log(`   the only AI: ${status.model?.name} (installed: ${status.model?.installed}) at ${status.ollama?.url}`);
    if (!status.model?.name) throw new Error("the status names no model on this computer");
  });
  await check("Meine Lieferungen: Amazon's own page loads in OSone's web view, in the deliveries' own store", async () => {
    await dock("Meine Lieferungen").click();
    const view = page.locator('.osone-deliveries[data-provider="amazon"] webview');
    await view.waitFor({ timeout: 10_000 });
    if ((await view.getAttribute("partition")) !== "persist:osone-lieferungen") throw new Error("the web view uses another store");
    await until("Amazon's page did not load", async () => /(^|\.)amazon\.de$/.test(new URL(await guestUrl()).hostname));
    await page.waitForTimeout(4000);
    const url = await guestUrl();
    const seen = await guest(`({ title: document.title, form: Boolean(document.querySelector('input[type="email"], input[name="email"], form[name="signIn"]')), agent: navigator.userAgent })`);
    console.log(`   Amazon: ${url.slice(0, 90)}\n   title "${seen.title}", sign-in form: ${seen.form}`);
    console.log(`   the page is told: ${seen.agent}`);
    if (/Electron|OSone/i.test(seen.agent)) throw new Error("the page is told that it runs in Electron or OSone");
    if (!seen.form) console.log("   NOTE: no sign-in form was found on this machine (Amazon may ask a test machine something else first)");
    else if (!/\/ap\//.test(new URL(url).pathname)) throw new Error("a sign-in form outside Amazon's sign-in pages");
  });
  await check("Meine Lieferungen: what a shop stores is kept in OSone, apart from the browser tab", async () => {
    // A stand-in for a sign-in: the page stores something lasting, as a sign-in does.
    await guest(`document.cookie = "osone_probe=bleibt; max-age=86400; path=/; secure"`);
    await until("nothing was stored for Amazon", async () => ((await stored()).amazon ?? 0) > 0, 15_000);
    console.log("   stored now:", JSON.stringify(await stored()));
  });
  await check("Meine Lieferungen: DHL's page Meine Sendungen loads with its sign-in", async () => {
    await page.locator(".osone-deliveries-tabs").getByRole("tab", { name: /DHL/ }).click();
    await page.locator('.osone-deliveries[data-provider="dhl"] webview').waitFor({ timeout: 10_000 });
    await until("DHL's page did not load", async () => /(^|\.)dhl\.de$/.test(new URL(await guestUrl()).hostname));
    await page.waitForTimeout(5000);
    const seen = await guest(`({ title: document.title, login: /login|anmelden/i.test(document.documentElement.innerHTML) })`);
    console.log(`   DHL: ${(await guestUrl()).slice(0, 90)}\n   title "${seen.title}", sign-in on the page: ${seen.login}`);
    if (!/Sendungen/i.test(seen.title)) console.log("   NOTE: the title is not the one of Meine Sendungen");
  });
  await check("Einstellungen → Lieferungen: the state of both providers, and Abmelden for what is stored", async () => {
    await page.locator(".osone-deliveries").getByRole("button", { name: "Anmeldung in den Einstellungen" }).click();
    const panel = page.locator(".osone-settings");
    const amazon = panel.locator('.osone-deliveries-card[data-provider="amazon"]');
    await amazon.waitFor({ timeout: 8000 });
    const state = (await amazon.locator(".osone-deliveries-state").textContent()) ?? "";
    console.log("   Amazon in the settings:", state);
    if (/^angemeldet/.test(state)) throw new Error("nobody signed in, yet the settings say so");
    if (await amazon.getByRole("button", { name: "Abmelden" }).isDisabled()) throw new Error("Abmelden is off although Amazon stored something");
    await panel.getByRole("button", { name: "Schließen" }).first().click().catch(() => page.keyboard.press("Escape"));
  });
  await check("Deine Spiele: the tile opens the game in OSone's browser and the game page loads", async () => {
    await dock("Deine Spiele").click();
    await page.locator(".osone-games-tile").first().click();
    await page.locator(".osone-browser webview").waitFor({ timeout: 10_000 });
    await until("the game page did not load", async () => (await guestUrl()).startsWith("https://pacmanonline.org/"));
    await page.waitForTimeout(4000);
    const seen = await guest(`({ title: document.title, canvas: document.querySelectorAll("canvas").length })`);
    console.log(`   game page: title "${seen.title}", drawing areas: ${seen.canvas}`);
    if (!seen.title) throw new Error("the game page has no title");
    await page.locator(".osone-browser").getByRole("button", { name: "Schließen" }).click();
    await page.locator(".osone-games").waitFor({ timeout: 5000 });
    // The browser tab has its own store: nothing of it shows up among the deliveries.
    const now = await stored();
    if ((now.dhl ?? 0) < 0 || Object.keys(now).join() !== "amazon,dhl") throw new Error(`unexpected stores: ${JSON.stringify(now)}`);
  });
} else {
  await check("After OSone was closed and started again, what Amazon stored is still there", async () => {
    await until("the store is not readable", async () => typeof (await stored()).amazon === "number");
    const now = await stored();
    console.log("   stored after the restart:", JSON.stringify(now));
    if (!(now.amazon > 0)) throw new Error("nothing is stored for Amazon any more: a sign-in would not survive a restart");
    await dock("Meine Lieferungen").click();
    await page.locator('.osone-deliveries[data-provider="amazon"] webview').waitFor({ timeout: 10_000 });
    await until("Amazon's page did not load", async () => /(^|\.)amazon\.de$/.test(new URL(await guestUrl()).hostname));
    await page.waitForTimeout(3000);
    const cookie = await guest("document.cookie");
    if (!cookie.includes("osone_probe=bleibt")) throw new Error("the page no longer has what it stored before the restart");
  });
  await check("Abmelden removes everything Amazon stored", async () => {
    // With DHL's page in view, so that no open Amazon page stores something anew while we look.
    await page.locator(".osone-deliveries-tabs").getByRole("tab", { name: /DHL/ }).click();
    await page.locator('.osone-deliveries[data-provider="dhl"] webview').waitFor({ timeout: 10_000 });
    await page.waitForTimeout(1500);
    await page.locator(".osone-deliveries").getByRole("button", { name: "Anmeldung in den Einstellungen" }).click();
    const panel = page.locator(".osone-settings");
    const amazon = panel.locator('.osone-deliveries-card[data-provider="amazon"]');
    await amazon.getByRole("button", { name: "Abmelden" }).click();
    await panel.getByText("Abgemeldet: Bei Amazon ist in OSone nichts mehr gespeichert.").waitFor({ timeout: 15_000 });
    const now = await stored();
    console.log("   stored after Abmelden:", JSON.stringify(now));
    if (now.amazon !== 0) throw new Error(`Amazon still has ${now.amazon} entries`);
    if (!(await amazon.getByRole("button", { name: "Abmelden" }).isDisabled())) throw new Error("Abmelden stays on with nothing stored");
  });
}

await browser.close().catch(() => undefined); // only lets go of the program; it keeps running
if (failures.length) {
  console.log(`DESKTOP TEST FAILED (${phase})\n  - ${failures.join("\n  - ")}`);
  process.exit(1);
}
console.log(`DESKTOP TEST PASSED (${phase})`);
