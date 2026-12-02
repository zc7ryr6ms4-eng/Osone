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
      autoplayPolicy: "no-user-gesture-required", // startup sound plays before any click
    },
  });
  win.once("ready-to-show", () => win.show());
  win.webContents.setWindowOpenHandler(({ url }) => {
    void shell.openExternal(url);
    return { action: "deny" };
  });
  const hash = process.env.OSONE_PREVIEW ? `preview=${process.env.OSONE_PREVIEW}` : undefined;
  if (process.env.ELECTRON_RENDERER_URL) void win.loadURL(process.env.ELECTRON_RENDERER_URL + (hash ? `#${hash}` : ""));
  else void win.loadFile(join(__dirname, "../renderer/index.html"), { hash });
  return win;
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

  ipcMain.handle("osone:config", () => ({
    orchestratorUrl: ORCHESTRATOR_URL,
    clientToken: CLIENT_TOKEN,
    version: app.getVersion(),
  }));
  ipcMain.handle("osone:cua:revoke", () => cuaHost.revokeAll());
  ipcMain.handle("osone:cua:status", () => cuaHost.status());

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
