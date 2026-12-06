import { useCallback, useEffect, useRef, useState } from "react";
import type { LocalApi } from "./LocalApps";

type Backup = { id: string; created_at: number; kind: string; kind_label: string; memories: number; lessons: number };
type View = {
  auto: boolean;
  dir: string;
  keep: number;
  auto_hour: number;
  backups: Backup[];
  last: Backup | null;
  today: { memories: number; lessons: number };
};

const DAY = 86400;
const SAMPLE: View = {
  auto: true,
  dir: "~/OSone-Sicherung",
  keep: 14,
  auto_hour: 3,
  today: { memories: 3, lessons: 2 },
  last: null,
  backups: [
    { id: "gedaechtnis-a", created_at: Date.now() / 1000 - 3600, kind: "auto", kind_label: "automatisch", memories: 3, lessons: 2 },
    { id: "gedaechtnis-b", created_at: Date.now() / 1000 - DAY, kind: "auto", kind_label: "automatisch", memories: 2, lessons: 2 },
    { id: "gedaechtnis-c", created_at: Date.now() / 1000 - 2 * DAY, kind: "manual", kind_label: "von dir gestartet", memories: 2, lessons: 1 },
  ],
};

/** "Heute, 03:00" · "Gestern, 03:00" · "3. Dezember, 18:42" */
export function backupWhen(stamp: number, now = Date.now()): string {
  const then = new Date(stamp * 1000);
  const clock = then.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
  const start = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const days = Math.round((start(new Date(now)) - start(then)) / (DAY * 1000));
  if (days === 0) return `Heute, ${clock}`;
  if (days === 1) return `Gestern, ${clock}`;
  return `${then.toLocaleDateString("de-DE", { day: "numeric", month: "long" })}, ${clock}`;
}

const entries = (n: number) => (n === 1 ? "1 Eintrag" : `${n} Einträge`);

/**
 * Backups of One's memory, shown beside the entries in the Gedächtnis tab: back up now, the daily
 * backup, the folder, and the backups there are. Restoring always asks first.
 */
export function MemoryBackup({ api, preview = false }: { api: LocalApi; preview?: boolean }) {
  const [view, setView] = useState<View | null>(preview ? { ...SAMPLE, last: SAMPLE.backups[0] } : null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [folder, setFolder] = useState<string | null>(null);
  const [asking, setAsking] = useState<Backup | null>(null);
  const cancel = useRef<HTMLButtonElement>(null);

  const take = useCallback((r: Record<string, unknown> | null, done: string) => {
    if (!r) {
      setNote("OSone antwortet gerade nicht.");
      return false;
    }
    if (r.ok === false) {
      setNote(String(r.message ?? "Das hat nicht geklappt."));
      return false;
    }
    if (Array.isArray(r.backups)) setView(r as unknown as View);
    setNote(done);
    return true;
  }, []);

  useEffect(() => {
    if (preview) return;
    void api("GET", "backup").then((r) => {
      if (r && Array.isArray(r.backups)) setView(r as unknown as View);
      else setNote("Die Sicherungen lassen sich gerade nicht lesen.");
    });
  }, [api, preview]);

  useEffect(() => {
    if (asking) cancel.current?.focus();
  }, [asking]);

  const run = async (work: () => Promise<Record<string, unknown> | null>, done: string) => {
    if (preview || busy) return false;
    setBusy(true);
    setNote("");
    try {
      return take(await work(), done);
    } finally {
      setBusy(false);
    }
  };

  if (!view) {
    return (
      <section className="osone-paper-card osone-backup" aria-label="Sicherung">
        <div className="osone-backup-label">Sicherung</div>
        <p className="osone-backup-note" role="status">
          {note || "Wird gelesen …"}
        </p>
      </section>
    );
  }

  const hour = `${String(view.auto_hour).padStart(2, "0")}:00`;
  return (
    <section className="osone-paper-card osone-backup" aria-label="Sicherung">
      <div className="osone-backup-head">
        <div>
          <div className="osone-backup-label">Sicherung</div>
          <h3>{view.last ? `Zuletzt gesichert: ${backupWhen(view.last.created_at)}` : "Noch nicht gesichert"}</h3>
        </div>
        <button type="button" className="osone-pill-ink primary" disabled={busy} onClick={() => void run(() => api("POST", "backup", { kind: "manual" }), "Gesichert.")}>
          Jetzt sichern
        </button>
      </div>
      <p className="osone-backup-note">
        Gesichert werden Einträge, Gelerntes und dein Profil; zurückgeholt werden Einträge und Gelerntes, deine Einstellungen bleiben. Mail-Zugang und API-Schlüssel sind nie Teil der Sicherung.
      </p>

      <div className="osone-backup-rows">
        <label className="osone-backup-row">
          <span>Täglich automatisch sichern ({hour})</span>
          <input
            type="checkbox"
            checked={view.auto}
            disabled={busy}
            onChange={(e) => {
              const auto = e.target.checked;
              void run(() => api("PUT", "backup/settings", { auto }), auto ? "Die tägliche Sicherung ist an." : "Die tägliche Sicherung ist aus.");
            }}
          />
        </label>
        {folder === null ? (
          <div className="osone-backup-row">
            <span>
              Ordner: <code>{view.dir}</code>
            </span>
            <button type="button" className="osone-pill-ink" onClick={() => setFolder(view.dir)}>
              Ändern…
            </button>
          </div>
        ) : (
          <form
            className="osone-backup-row osone-backup-folder"
            onSubmit={(e) => {
              e.preventDefault();
              void run(() => api("PUT", "backup/settings", { dir: folder.trim() }), "Der Ordner ist geändert. Frühere Sicherungen bleiben im alten Ordner.").then((ok) => {
                if (ok) setFolder(null);
              });
            }}
          >
            <label htmlFor="osone-backup-dir">Ordner</label>
            <input id="osone-backup-dir" autoFocus value={folder} maxLength={400} spellCheck={false} onChange={(e) => setFolder(e.target.value)} />
            <button type="button" className="osone-pill-ink" onClick={() => setFolder(null)}>
              Abbrechen
            </button>
            <button type="submit" className="osone-pill-ink primary" disabled={busy || !folder.trim()}>
              Übernehmen
            </button>
          </form>
        )}
        <div className="osone-backup-row">
          <span>Aufbewahren</span>
          <span className="osone-backup-dim">die letzten {view.keep} Sicherungen</span>
        </div>
      </div>

      <p className="osone-backup-note" role="status" aria-live="polite">
        {note}
      </p>

      <ul className="osone-backup-list">
        {view.backups.length === 0 && <li className="osone-backup-dim">Hier erscheinen deine Sicherungen.</li>}
        {view.backups.map((b) => (
          <li key={b.id}>
            <div>
              <div>{backupWhen(b.created_at)}</div>
              <small>
                {entries(b.memories)} · {b.lessons} Gelerntes · {b.kind_label}
              </small>
            </div>
            <button type="button" className="osone-pill-ink" disabled={busy} onClick={() => setAsking(b)}>
              Wiederherstellen…
            </button>
          </li>
        ))}
      </ul>

      {asking && (
        <div
          className="osone-backup-ask"
          role="dialog"
          aria-modal="true"
          aria-labelledby="osone-backup-ask-title"
          onKeyDown={(e) => {
            if (e.key === "Escape") setAsking(null);
          }}
        >
          <div className="osone-paper-card">
            <div className="osone-backup-label">Wiederherstellen</div>
            <h3 id="osone-backup-ask-title">Stand von {backupWhen(asking.created_at).replace(/^(Heute|Gestern)/, (w) => w.toLowerCase())} zurückholen?</h3>
            <p>Das ersetzt das heutige Gedächtnis durch den gesicherten Stand.</p>
            <div className="osone-backup-compare">
              <div>
                <small>Heute</small>
                <strong>{entries(view.today.memories)}</strong>
                <small>{view.today.lessons} Gelerntes</small>
              </div>
              <div>
                <small>{backupWhen(asking.created_at)}</small>
                <strong>{entries(asking.memories)}</strong>
                <small>{asking.lessons} Gelerntes</small>
              </div>
            </div>
            <p className="osone-backup-dim">Der heutige Stand wird vorher selbst gesichert. Du kannst also jederzeit wieder zurück.</p>
            <div className="osone-backup-actions">
              <button ref={cancel} type="button" className="osone-pill-ink" onClick={() => setAsking(null)}>
                Abbrechen
              </button>
              <button
                type="button"
                className="osone-pill-ink primary"
                disabled={busy}
                onClick={() => {
                  const id = asking.id;
                  setAsking(null);
                  void run(() => api("POST", `backup/${encodeURIComponent(id)}/restore`), "Wiederhergestellt. Der Stand von vorher ist gesichert.");
                }}
              >
                Wiederherstellen
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
