import { existsSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { BrowserWindow, Menu, app, globalShortcut, ipcMain, session, shell } from "electron";
import { CuaTunnelHost } from "./cuaHost";
import { startServices, stopServices } from "./services";
import { openSetupWindow, setupNeeded } from "./setup";

/**
 * A packaged app started from the desktop menu has no shell environment, so read OSONE_* settings
 * from ~/.config/osone/desktop.env (or $OSONE_DESKTOP_ENV). Real environment variables win.
 */
function loadDesktopEnv(): void {
  const file =
    process.env.OSONE_DESKTOP_ENV ??
    join(process.env.XDG_CONFIG_HOME ?? join(homedir(), ".config"), "osone", "desktop.env");
  if (!existsSync(file)) return;
  for (const line of readFileSync(file, "utf8").split(/\r?\n/)) {
    const m = /^\s*(OSONE_[A-Z0-9_]+)\s*=\s*(.*?)\s*$/.exec(line);
    if (!m || process.env[m[1]] !== undefined) continue;
    process.env[m[1]] = m[2].replace(/^(["'])(.*)\1$/, "$2");
  }
}
loadDesktopEnv();

const ORCHESTRATOR_URL = process.env.OSONE_ORCHESTRATOR_URL ?? "http://127.0.0.1:8787";
const CLIENT_TOKEN = process.env.OSONE_CLIENT_TOKEN ?? "";
const CORAL = "#cd4f33";

const cuaHost = new CuaTunnelHost(ORCHESTRATOR_URL, CLIENT_TOKEN);
// True once this app instance has started the background services and so must stop them again.
let ownsServices = false;
// A second OSone window would stop the first one's services when it closes.
const isPrimaryInstance = app.requestSingleInstanceLock();

function createWindow(): BrowserWindow {
  const win = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 960,
    minHeight: 640,
    backgroundColor: CORAL,
    titleBarStyle: process.platform === "darwin" ? "hiddenInset" : "default",
    autoHideMenuBar: true,
    show: false,
    webPreferences: {
      preload: join(__dirname, "../preload/index.js"),
      contextIsolation: true,
      sandbox: true,
      webviewTag: true, // the in-app browser (Apps → Browser); guests are locked down in lockDownBrowserGuests()
      autoplayPolicy: "no-user-gesture-required", // startup sound plays before any click
    },
  });
  // Starts as a maximised window (fills the screen, keeps the title bar and the Ubuntu panel).
  // F11 switches to real full screen and back; OSONE_FULLSCREEN=1 starts in full screen.
  win.once("ready-to-show", () => {
    if (process.env.OSONE_FULLSCREEN === "1") win.setFullScreen(true);
    else win.maximize();
    win.show();
  });
  win.webContents.setWindowOpenHandler(({ url }) => {
    // A document opens in a window of its own: the Euro-Office editor page served by the orchestrator.
    if (url.startsWith(`${ORCHESTRATOR_URL.replace(/\/$/, "")}/osone/office/editor?`)) {
      return {
        action: "allow",
        overrideBrowserWindowOptions: {
          width: 1360,
          height: 900,
          minWidth: 800,
          minHeight: 560,
          title: "OSone Office",
          autoHideMenuBar: true,
          backgroundColor: "#f4f4f4",
          webPreferences: { contextIsolation: true, sandbox: true, nodeIntegration: false },
        },
      };
    }
    void shell.openExternal(url);
    return { action: "deny" };
  });
  const hash = process.env.OSONE_PREVIEW ? `preview=${process.env.OSONE_PREVIEW}` : undefined;
  if (process.env.ELECTRON_RENDERER_URL) void win.loadURL(process.env.ELECTRON_RENDERER_URL + (hash ? `#${hash}` : ""));
  else void win.loadFile(join(__dirname, "../renderer/index.html"), { hash });
  return win;
}

/** The in-app browser shows web pages in a <webview>. Pages there get no access to OSone or the computer:
 *  no preload, no Node, their own storage, no permissions (camera, microphone, location, ...), web addresses only. */
const BROWSER_PARTITION = "persist:osone-browser";
/** "Meine Lieferungen" (1.4.0): the person's own pages at Amazon and DHL, in a store of their own, apart from the
 *  browser tab. They sign in there themselves; OSone never sees or keeps a password and reads nothing from the pages. */
const DELIVERY_PARTITION = "persist:osone-lieferungen";
/** "Muse" (1.5.1): muse.ai, the own page of Meta's assistant, in a store of its own. The person signs in there
 *  themselves; OSone keeps no password and reads nothing from the page. The page gets the microphone only while
 *  the person has allowed it in Einstellungen → KI, and never the camera or anything else. */
const MUSE_PARTITION = "persist:osone-muse";
let museMicrophone = false;
const GUEST_PARTITIONS = [BROWSER_PARTITION, DELIVERY_PARTITION, MUSE_PARTITION];
/** The sites whose stored sign-in "Abmelden" removes, by provider. Fixed here: the window cannot name others. */
const DELIVERY_SITES: Record<string, string[]> = { amazon: ["amazon.de"], dhl: ["dhl.de", "deutschepost.de"] };
const isWebAddress = (url: string): boolean => /^https?:\/\//i.test(url);
const onSite = (domain: string | undefined, site: string): boolean => {
  const host = (domain ?? "").replace(/^\./, "").toLowerCase();
  return host === site || host.endsWith(`.${site}`);
};

/** How many cookies each delivery site has left in OSone's store (0: nothing is stored, nobody is signed in). */
async function deliveriesStored(): Promise<Record<string, number>> {
  const store = session.fromPartition(DELIVERY_PARTITION);
  await store.cookies.flushStore().catch(() => undefined); // what was just stored is on disk before OSone is closed
  const cookies = await store.cookies.get({});
  const stored: Record<string, number> = {};
  for (const [provider, sites] of Object.entries(DELIVERY_SITES)) {
    stored[provider] = cookies.filter((c) => sites.some((site) => onSite(c.domain, site))).length;
  }
  return stored;
}

/** "Abmelden": everything one delivery site stored in OSone goes, so its next page asks for the sign-in again. */
async function deliveriesForget(provider: string): Promise<Record<string, number>> {
  const sites = DELIVERY_SITES[provider];
  if (!sites) return deliveriesStored();
  const store = session.fromPartition(DELIVERY_PARTITION);
  for (const cookie of await store.cookies.get({})) {
    if (!sites.some((site) => onSite(cookie.domain, site))) continue;
    const host = (cookie.domain ?? "").replace(/^\./, "");
    await store.cookies.remove(`http${cookie.secure ? "s" : ""}://${host}${cookie.path ?? "/"}`, cookie.name).catch(() => undefined);
  }
  for (const site of sites) {
    for (const origin of [`https://www.${site}`, `https://${site}`]) {
      await store.clearStorageData({ origin, storages: ["localstorage", "indexdb", "serviceworkers", "cachestorage"] }).catch(() => undefined);
    }
  }
  await store.cookies.flushStore().catch(() => undefined);
  return deliveriesStored();
}

/** How many cookies Meta's pages have left in OSone's store for Muse (0: nothing is stored, nobody is signed in). */
async function museStored(): Promise<number> {
  const store = session.fromPartition(MUSE_PARTITION);
  await store.cookies.flushStore().catch(() => undefined);
  return (await store.cookies.get({})).length;
}

/** "Abmelden": everything in the store for Muse goes (the sign-in may involve several of Meta's sites). */
async function museForget(): Promise<number> {
  const store = session.fromPartition(MUSE_PARTITION);
  await store.clearStorageData().catch(() => undefined);
  await store.clearCache().catch(() => undefined);
  await store.cookies.flushStore().catch(() => undefined);
  return museStored();
}

function lockDownBrowserGuests(): void {
  for (const partition of GUEST_PARTITIONS) {
    const guestSession = session.fromPartition(partition);
    guestSession.setPermissionRequestHandler((_wc, _permission, callback) => callback(false));
    guestSession.setPermissionCheckHandler(() => false);
    guestSession.on("will-download", (event) => event.preventDefault());
  }
  // The shops' sign-in pages are shown the browser OSone is built on, without the words "Electron" and "OSone":
  // some sign-in pages turn an unknown program away.
  const plain = `Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/${process.versions.chrome} Safari/537.36`;
  session.fromPartition(DELIVERY_PARTITION).setUserAgent(plain);
  const museSession = session.fromPartition(MUSE_PARTITION);
  museSession.setUserAgent(plain);
  // The page of Muse may listen (sound only, never video) while the person allows it; everything else stays refused.
  museSession.setPermissionRequestHandler((_wc, permission, callback, details) => {
    const types = (details as { mediaTypes?: string[] }).mediaTypes ?? [];
    callback(museMicrophone && permission === "media" && types.length > 0 && types.every((type) => type === "audio"));
  });
  museSession.setPermissionCheckHandler((_wc, permission, _origin, details) => {
    return museMicrophone && permission === "media" && (details as { mediaType?: string }).mediaType === "audio";
  });
  app.on("web-contents-created", (_event, contents) => {
    contents.on("will-attach-webview", (event, webPreferences, params) => {
      delete webPreferences.preload;
      webPreferences.nodeIntegration = false;
      webPreferences.contextIsolation = true;
      webPreferences.sandbox = true;
      if (!GUEST_PARTITIONS.includes(params.partition ?? "") || !isWebAddress(params.src ?? "")) event.preventDefault();
    });
    if (contents.getType() === "webview") {
      contents.on("will-navigate", (event, url) => {
        if (!isWebAddress(url)) event.preventDefault();
      });
      contents.setWindowOpenHandler(({ url }) => {
        if (isWebAddress(url)) void contents.loadURL(url); // links that want a new window open in the same view
        return { action: "deny" };
      });
    }
  });
}

function buildMenu(): void {
  const replayOnboarding = async () => {
    await fetch(`${ORCHESTRATOR_URL}/osone/dev/reset-onboarding`, {
      method: "POST",
      headers: { Authorization: `Bearer ${CLIENT_TOKEN}` },
    }).catch(() => undefined);
    BrowserWindow.getAllWindows().forEach((w) => w.webContents.reload());
  };
  Menu.setApplicationMenu(
    Menu.buildFromTemplate([
      ...(process.platform === "darwin" ? [{ role: "appMenu" as const }] : []),
      { role: "editMenu" },
      {
        label: "Develop",
        submenu: [
          { label: "Replay Onboarding", accelerator: "CmdOrCtrl+Shift+R", click: () => void replayOnboarding() },
          { label: "Let Me Drive (Revoke Cua)", accelerator: "CmdOrCtrl+Shift+Escape", click: () => void cuaHost.revokeAll() },
          { role: "reload" },
          { role: "toggleDevTools" },
        ],
      },
      {
        label: "Ansicht",
        submenu: [
          { role: "togglefullscreen", label: "Vollbild", accelerator: "F11" },
          { role: "quit", label: "OSone beenden", accelerator: "CmdOrCtrl+Q" },
        ],
      },
      { role: "windowMenu" },
    ]),
  );
}

app.on("second-instance", () => {
  const win = BrowserWindow.getAllWindows()[0];
  if (win) {
    if (win.isMinimized()) win.restore();
    win.focus();
  }
});

app.whenReady().then(async () => {
  if (!isPrimaryInstance) {
    app.quit();
    return;
  }
  session.defaultSession.setPermissionRequestHandler((_wc, permission, callback) => {
    callback(permission === "media");
  });
  lockDownBrowserGuests();

  ipcMain.handle("osone:config", () => ({
    orchestratorUrl: ORCHESTRATOR_URL,
    clientToken: CLIENT_TOKEN,
    version: app.getVersion(),
  }));
  ipcMain.handle("osone:cua:revoke", () => cuaHost.revokeAll());
  ipcMain.handle("osone:cua:status", () => cuaHost.status());
  ipcMain.handle("osone:deliveries:stored", () => deliveriesStored());
  ipcMain.handle("osone:deliveries:forget", (_event, provider: unknown) => deliveriesForget(String(provider)));
  ipcMain.handle("osone:muse:stored", () => museStored());
  ipcMain.handle("osone:muse:forget", () => museForget());
  ipcMain.handle("osone:muse:microphone", (_event, allowed: unknown) => {
    museMicrophone = allowed === true;
    return museMicrophone;
  });

  if (setupNeeded()) {
    // First start after installing or updating the .deb: guide the user through the setup.
    // Finishing it relaunches the app, which then reads the freshly written settings.
    buildMenu();
    openSetupWindow(join(__dirname, "../preload/index.js"));
    return;
  }

  if (!process.env.OSONE_PREVIEW) {
    // The AI runs only while OSone is open: start it now, stop it when the app quits.
    ownsServices = true;
    await startServices(ORCHESTRATOR_URL);
    cuaHost.start();
    // Global kill switch: works even when another app is in front.
    try {
      globalShortcut.register("CommandOrControl+Shift+Escape", () => {
        void cuaHost.revokeAll();
      });
    } catch {
      /* shortcut unavailable in headless X11 */
    }
  }

  buildMenu();
  createWindow();
  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

// Quit cleanly (and stop the services) when the session or a terminal asks the app to end.
for (const signal of ["SIGTERM", "SIGINT", "SIGHUP"] as const) {
  process.on(signal, () => app.quit());
}

app.on("will-quit", () => {
  globalShortcut.unregisterAll();
  cuaHost.stop();
  if (ownsServices) stopServices();
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") app.quit();
});
