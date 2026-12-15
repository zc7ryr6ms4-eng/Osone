/**
 * Guided first-run setup. The .deb only installs the app; everything that belongs to the
 * user account (services, local AI, voice) is set up here, without a password, by running
 * the bundled installer script and showing its progress.
 */

import { spawn } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { BrowserWindow, app, ipcMain } from "electron";

const SETUP_DIR = join(process.resourcesPath ?? "", "setup");
const OSONE_HOME = process.env.OSONE_HOME ?? join(homedir(), ".local", "share", "osone");

function readText(file: string): string {
  try {
    return readFileSync(file, "utf8").trim();
  } catch {
    return "";
  }
}

/** True when this app version has not been set up for this user yet. */
export function setupNeeded(): boolean {
  if (process.env.OSONE_PREVIEW || !app.isPackaged) return false;
  const want = readText(join(SETUP_DIR, "VERSION"));
  if (!want || !existsSync(join(SETUP_DIR, "install.sh"))) return false;
  return readText(join(OSONE_HOME, ".setup-version")) !== want;
}

type SetupEvent = { type: "step" | "log" | "done"; text?: string; code?: number };

let running = false;

/** True while the installer script is at work (its services must not be stopped under it). */
export function setupRunning(): boolean {
  return running;
}

function runSetup(win: BrowserWindow | null): Promise<number> {
  return new Promise((resolve) => {
    if (running) {
      resolve(-1);
      return;
    }
    running = true;
    const send = (ev: SetupEvent) => {
      if (win && !win.isDestroyed()) win.webContents.send("osone:setup:event", ev);
    };
    const child = spawn("bash", [join(SETUP_DIR, "install.sh")], {
      env: process.env,
      stdio: ["ignore", "pipe", "pipe"],
    });
    let buffer = "";
    const feed = (chunk: Buffer) => {
      buffer += chunk.toString("utf8");
      const lines = buffer.split("\n");
      buffer = lines.pop() ?? "";
      for (const raw of lines) {
        // Progress bars redraw with carriage returns: keep what the line ended up showing.
        const line = (raw.split("\r").pop() ?? "").replace(/\u001b\[[0-9;?]*[A-Za-z]/g, "");
        if (!line.trim()) continue;
        if (process.env.OSONE_SETUP_AUTO) console.log(line);
        if (line.startsWith("==> ")) send({ type: "step", text: line.slice(4) });
        else send({ type: "log", text: line });
      }
    };
    child.stdout.on("data", feed);
    child.stderr.on("data", feed);
    child.on("error", (err) => send({ type: "log", text: String(err) }));
    child.on("close", (code) => {
      running = false;
      send({ type: "done", code: code ?? 1 });
      resolve(code ?? 1);
    });
  });
}

const STEPS = [
  ["Dienste nach", "Dienste kopieren"],
  ["Python-Werkzeug", "Python-Werkzeug bereitstellen"],
  ["Python-Umgebungen", "Python-Umgebungen einrichten"],
  ["Einstellungen", "Einstellungen und Zugangstoken"],
  ["Lokales Sprachmodell", "Sprachmodell laden (mehrere GB)"],
  ["Lokale Sprache", "Spracherkennung und Ones Stimme"],
  ["Zweite Stimme", "Zweite Stimme Jürgen (rund 1,2 GB)"],
  ["Audioverbindung", "Audioverbindung"],
  ["OSone-Dienste", "Dienste starten"],
];

const SETUP_HTML = `<!doctype html>
<html lang="de"><head><meta charset="utf-8"><title>OSone einrichten</title>
<style>
  html,body{height:100%;margin:0}
  body{background:#cd4f33;color:#fffdf9;font:16px/1.5 system-ui,"DM Sans",sans-serif;display:flex;flex-direction:column;padding:34px 44px;box-sizing:border-box}
  h1{font-weight:200;font-size:38px;margin:0 0 6px}
  p{margin:0 0 14px;opacity:.92;max-width:60ch}
  ol{list-style:none;margin:10px 0 16px;padding:0}
  li{display:flex;gap:12px;align-items:center;padding:5px 0;opacity:.55}
  li.active{opacity:1;font-weight:600} li.done{opacity:.9}
  .dot{width:18px;height:18px;border-radius:50%;border:2px solid #fffdf9;box-sizing:border-box;flex:none;display:grid;place-items:center;font-size:12px;line-height:1}
  li.done .dot{background:#fffdf9;color:#cd4f33} li.active .dot{animation:pulse 1.2s ease-in-out infinite}
  @keyframes pulse{50%{box-shadow:0 0 0 6px rgba(255,253,249,.25)}}
  pre{flex:1;min-height:70px;margin:0 0 16px;padding:12px 14px;background:rgba(56,40,30,.28);border-radius:12px;overflow:auto;font:12px/1.5 ui-monospace,"DM Mono",monospace;white-space:pre-wrap;word-break:break-word}
  .row{display:flex;gap:12px;align-items:center}
  button{font:inherit;border:0;border-radius:999px;padding:11px 26px;background:#fffdf9;color:#a84832;cursor:pointer}
  button.ghost{background:transparent;color:#fffdf9;border:1px solid rgba(255,253,249,.6)}
  button[hidden]{display:none}
  #status{opacity:.9}
</style></head>
<body>
  <h1>OSone einrichten</h1>
  <p id="intro">Beim ersten Start richtet OSone alles für dich ein: die Dienste, das lokale Sprachmodell, die Spracherkennung und Ones Stimme. Es werden mehrere GB geladen; das dauert je nach Leitung 10 bis 30 Minuten. Ein Passwort ist nicht nötig, und alles bleibt auf diesem Rechner.</p>
  <ol id="steps"></ol>
  <pre id="log" hidden></pre>
  <div class="row">
    <button id="start">Einrichten</button>
    <button id="launch" hidden>OSone starten</button>
    <button id="details" class="ghost">Details anzeigen</button>
    <span id="status"></span>
  </div>
<script>
  var STEPS = ${JSON.stringify(STEPS)};
  var list = document.getElementById("steps"), log = document.getElementById("log");
  var start = document.getElementById("start"), launch = document.getElementById("launch");
  var details = document.getElementById("details"), status = document.getElementById("status");
  var items = STEPS.map(function (s) {
    var li = document.createElement("li"), dot = document.createElement("span"), label = document.createElement("span");
    dot.className = "dot"; label.textContent = s[1]; li.appendChild(dot); li.appendChild(label); list.appendChild(li);
    return li;
  });
  var current = -1, lines = [];
  function mark(index) {
    items.forEach(function (li, i) {
      li.className = i < index ? "done" : i === index ? "active" : "";
      li.firstChild.textContent = i < index ? "\\u2713" : "";
    });
    current = index;
  }
  function begin() {
    start.hidden = true; launch.hidden = true; status.textContent = "Läuft …"; lines = []; log.textContent = ""; mark(0);
    window.osone.setup.start();
  }
  start.onclick = begin;
  launch.onclick = function () { window.osone.setup.launch(); };
  details.onclick = function () { log.hidden = !log.hidden; details.textContent = log.hidden ? "Details anzeigen" : "Details ausblenden"; };
  window.osone.setup.onEvent(function (ev) {
    if (ev.type === "step") {
      for (var i = 0; i < STEPS.length; i++) if (ev.text.indexOf(STEPS[i][0]) === 0) mark(i);
    }
    if (ev.type === "step" || ev.type === "log") {
      lines.push(ev.text); if (lines.length > 400) lines.shift();
      log.textContent = lines.join("\\n"); log.scrollTop = log.scrollHeight;
    }
    if (ev.type === "done") {
      if (ev.code === 0) { mark(STEPS.length); status.textContent = "Fertig. One ist bereit."; launch.hidden = false; }
      else {
        status.textContent = "Die Einrichtung ist nicht durchgelaufen. Unter Details steht, woran es lag.";
        start.textContent = "Erneut versuchen"; start.hidden = false; log.hidden = false; details.textContent = "Details ausblenden";
        if (current >= 0 && current < items.length) items[current].className = "";
      }
    }
  });
  if (location.hash === "#auto") begin();
</script>
</body></html>`;

/** Opens the guided setup window. With OSONE_SETUP_AUTO=1 it starts by itself and the app exits with the result. */
export function openSetupWindow(preload: string): BrowserWindow {
  const auto = Boolean(process.env.OSONE_SETUP_AUTO);
  const win = new BrowserWindow({
    width: 780,
    height: 680,
    minWidth: 640,
    minHeight: 560,
    backgroundColor: "#cd4f33",
    autoHideMenuBar: true,
    title: "OSone einrichten",
    webPreferences: { preload, contextIsolation: true, sandbox: true },
  });
  ipcMain.handle("osone:setup:start", () => {
    void runSetup(win).then((code) => {
      if (auto) app.exit(code === 0 ? 0 : 1);
    });
  });
  ipcMain.handle("osone:setup:launch", () => {
    app.relaunch();
    app.exit(0);
  });
  const html = SETUP_HTML.replace("<h1>OSone einrichten</h1>", `<h1>OSone ${app.getVersion()} einrichten</h1>`);
  void win.loadURL(`data:text/html;charset=utf-8,${encodeURIComponent(html)}${auto ? "#auto" : ""}`);
  return win;
}
