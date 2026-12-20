import { type FormEvent, useCallback, useEffect, useState } from "react";
import type { LocalApi } from "./LocalApps";

interface Note { id: string; text: string; at: string }

const noteDay = new Intl.DateTimeFormat("de-DE", { weekday: "short", day: "numeric", month: "numeric" });
const noteTime = new Intl.DateTimeFormat("de-DE", { hour: "2-digit", minute: "2-digit" });
const SAMPLE_NOTES: Note[] = [
  { id: "a", text: "Milch kaufen", at: "2026-12-03T10:57" },
  { id: "b", text: "Geschenk für Samstag besorgen, am besten ein Buch", at: "2026-12-02T18:20" },
  { id: "c", text: "Reifen wechseln lassen. Termin in der Werkstatt ausmachen", at: "2026-11-30T09:05" },
  { id: "d", text: "Steuerunterlagen: Belege bis Ende Januar zusammensuchen", at: "2026-11-28T14:40" },
];
const TILTS = ["tilt-a", "tilt-b", "tilt-d", "tilt-e", "tilt-c"];

function when(at: string, today: Date): string {
  if (!at) return "Notiz";
  const d = new Date(at);
  const same = d.toDateString() === today.toDateString();
  return same ? `Heute, ${noteTime.format(d)} Uhr` : noteDay.format(d);
}

/**
 * "Deine Notizen" (2.8.0): short notes, said to One ("One, notiere: Milch kaufen") or typed here, hanging on
 * the board until they are taken off. Kept as one plain text file in Dokumente/OSone.
 */
export function NotesView({ api, onBack, preview = false }: { api: LocalApi; onBack: () => void; preview?: boolean }) {
  const [notes, setNotes] = useState<Note[] | null>(preview ? SAMPLE_NOTES : null);
  const [file, setFile] = useState("Dokumente/OSone/Notizen.md");
  const [failed, setFailed] = useState(false);
  const [text, setText] = useState("");
  const [said, setSaid] = useState("");
  const today = preview ? new Date("2026-12-03T11:10:00") : new Date();

  const load = useCallback(async () => {
    if (preview) return;
    const r = await api("GET", "notes");
    setFailed(!r || !r.ok);
    if (r && r.ok) {
      setNotes(r.notes as Note[]);
      setFile(String(r.file ?? ""));
    }
  }, [api, preview]);

  useEffect(() => {
    void load();
    if (preview) return;
    // A note One has just pinned appears by itself.
    const again = window.setInterval(() => void load(), 4000);
    return () => window.clearInterval(again);
  }, [load, preview]);

  const add = async (e: FormEvent) => {
    e.preventDefault();
    if (preview || !text.trim()) return;
    const r = await api("POST", "notes", { text });
    if (r && r.ok) {
      setText("");
      setSaid("Angeheftet.");
    } else setSaid(r ? String(r.message ?? "Das Anheften hat nicht geklappt.") : "OSone antwortet gerade nicht.");
    await load();
  };
  const take = async (id: string) => {
    if (preview) return;
    await api("DELETE", `notes?id=${encodeURIComponent(id)}`);
    setSaid("Abgenommen.");
    await load();
  };

  const list = notes ?? [];
  const columns = [0, 1, 2].map((c) => list.filter((_, i) => i % 3 === c));
  return (
    <div className="osone-day osone-day-view osone-notes-view">
      <div className="osone-apps-head">
        <div>
          <div className="osone-label" style={{ color: "var(--on-coral-dim)" }}>
            Deine Notizen
          </div>
          <h2>{notes === null ? "…" : list.length === 0 ? "Keine Notiz" : list.length === 1 ? "1 Notiz" : `${list.length} Notizen`}</h2>
        </div>
        <button type="button" className="osone-pill" onClick={onBack}>
          Zurück zum Gespräch
        </button>
      </div>

      <div className="osone-board">
        <div className="osone-board-notes osone-scroll" data-notes={list.length}>
          {list.length === 0 ? (
            <section className="osone-note tilt-a" data-note="leer">
              <div className="osone-note-label">Noch nichts hier</div>
              <div>{failed ? "OSone antwortet gerade nicht." : "Sag „One, notiere: Milch kaufen“, oder schreib unten eine Notiz."}</div>
            </section>
          ) : (
            columns.map((col, c) => (
              <div key={c} className="osone-board-col">
                {col.map((n, i) => (
                  <section key={n.id} className={`osone-note ${TILTS[(c * 2 + i) % TILTS.length]}`} data-note="notiz">
                    <div className="osone-note-label">{when(n.at, today)}</div>
                    <div className="osone-notes-text">{n.text}</div>
                    <div className="osone-note-foot">
                      <span />
                      <button type="button" className="osone-pill-ink" onClick={() => void take(n.id)}>
                        Abnehmen
                      </button>
                    </div>
                  </section>
                ))}
              </div>
            ))
          )}
        </div>

        <form className="osone-board-one" data-note="neu" onSubmit={(e) => void add(e)}>
          <div>
            <label className="osone-note-label" htmlFor="osone-new-note">
              Neue Notiz{said ? ` · ${said}` : ""}
            </label>
            <input
              id="osone-new-note"
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="Sag „One, notiere: …“ oder schreib sie hier"
              maxLength={300}
              spellCheck={false}
            />
          </div>
          <button type="submit" className="osone-pill-ink primary" disabled={!text.trim()}>
            Anheften
          </button>
        </form>
      </div>

      <div className="osone-apps-foot">Textdatei {file}, nur auf diesem Rechner. Abnehmen per Stimme: „One, nimm den Zettel Milch ab“.</div>
    </div>
  );
}
