/**
 * OSone's background services (language model, speech, audio server, orchestrator, voice worker)
 * run only while the app is open: started when it launches, stopped when it quits.
 * They are systemd user units written by the setup; units that do not exist are skipped.
 */

import { execFile, execFileSync } from "node:child_process";
import { existsSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { promisify } from "node:util";

const execFileAsync = promisify(execFile);

// Start order: what the others need comes first.
// "osone-pocket" (Jürgen, 1.2.0) is only there when the setup could install it.
const UNITS = ["osone-ollama", "osone-speech", "osone-pocket", "osone-livekit", "osone-orchestrator", "osone-voice"];

function installedUnits(): string[] {
  const dir = join(process.env.XDG_CONFIG_HOME ?? join(homedir(), ".config"), "systemd", "user");
  return UNITS.filter((u) => existsSync(join(dir, `${u}.service`))).map((u) => `${u}.service`);
}

/** Starts the services and waits (up to `waitMs`) until the orchestrator answers. */
export async function startServices(orchestratorUrl: string, waitMs = 25_000): Promise<boolean> {
  const units = installedUnits();
  if (units.length === 0) return false;
  try {
    await execFileAsync("systemctl", ["--user", "start", ...units], { timeout: 20_000 });
  } catch {
    /* a unit may fail to start; the health check below decides */
  }
  const deadline = Date.now() + waitMs;
  while (Date.now() < deadline) {
    try {
      const res = await fetch(`${orchestratorUrl}/health`, { signal: AbortSignal.timeout(1500) });
      if (res.ok) return true;
    } catch {
      /* not up yet */
    }
    await new Promise((r) => setTimeout(r, 500));
  }
  return false;
}

/** Stops the services. Synchronous and non-blocking so it can run while the app is quitting. */
export function stopServices(): void {
  const units = [...installedUnits()].reverse();
  if (units.length === 0) return;
  try {
    execFileSync("systemctl", ["--user", "stop", "--no-block", ...units], { timeout: 5000, stdio: "ignore" });
  } catch {
    /* nothing to stop, or no user session */
  }
}
