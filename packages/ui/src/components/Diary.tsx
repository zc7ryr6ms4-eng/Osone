import { useCallback, useEffect, useState } from "react";
import type { LocalApi } from "./LocalApps";

interface DiaryLine { date: string; day: string; first: string; photo: boolean }
interface DiaryEntry { date: string; day: string; text: string; told: string; photo: string }
interface DiaryDraft { date: string; text: string; told: string; at: string }
interface DiaryList { ok: boolean; folder: string; today: string; entries: DiaryLine[]; draft: DiaryDraft | null }
export interface DiaryLookback { label: string; date: string; day: string; text: string; photo: string }

const shortDate = new Intl.DateTimeFormat("de-DE", { weekday: "short", day: "numeric", month: "numeric" });
const SAMPLE_ENTRIES: DiaryEntry[] = [
  {
    date: "2026-12-02",
    day: "Mittwoch, 2. Dezember 2026",
    text: "Ich habe lange geschlafen und dann im Garten das Laub zusammengeharkt. Mittags kam Besuch, es gab Suppe. Am Abend habe ich einen Film gesehen und bin früh ins Bett gegangen.",
    told: "Also heute hab ich erst mal lange geschlafen, das war nötig. Dann war ich draußen und hab das ganze Laub zusammengeharkt, mittags kam Besuch …",
    photo: "",
  },
  { date: "2026-12-01", day: "Dienstag, 1. Dezember 2026", text: "Ich war viel am Rechner. Abends war ich beim Sport.", told: "", photo: "" },
  { date: "2026-11-29", day: "Sonntag, 29. November 2026", text: "Erster Advent. Zum Kaffee kam Besuch.", told: "", photo: "" },
];
const SAMPLE_LIST: DiaryList = {
  ok: true,
  folder: "~/Dokumente/OSone/Tagebuch",
  today: "2026-12-03",
  entries: SAMPLE_ENTRIES.map((e) => ({ date: e.date, day: e.day, first: e.text.split(". ")[0] + ".", photo: false })),
  draft: null,
};
export const SAMPLE_LOOKBACK: DiaryLookback = { label: "Heute vor einem Jahr", date: "2025-12-03", day: "Mittwoch, 3. Dezember 2025", text: "Es hat zum ersten Mal geschneit. Nachmittags war ich auf dem Weihnachtsmarkt.", photo: "" };

/** A small picture out of the photo folder, by its path there. Shows nothing when it cannot be loaded. */
export function DiaryPhoto({ path, load, className }: { path: string; load?: (path: string) => Promise<string | null>; className?: string }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let gone = false;
    let made: string | null = null;
    setSrc(null);
    if (path && load) {
      void load(`photos/thumb?path=${encodeURIComponent(path)}`).then((url) => {
        made = url;
        if (gone) {
          if (url) URL.revokeObjectURL(url);
        } else setSrc(url);
      });
    }
    return () => {
      gone = true;
      if (made) URL.revokeObjectURL(made);
    };
  }, [path, load]);
  return src ? <img className={className} src={src} alt="Foto des Tages aus deinem Bilderordner" /> : null;
}

/**
 * "Dein Tagebuch" (2.7.0): one entry a day, written by One from what the person told her, kept as plain text
 * files in Dokumente/OSone/Tagebuch. Left the days, right the open entry with its picture and the person's own
 * words. A new entry waits here as a draft until "Speichern" (or a spoken yes).
 */
export function DiaryView({
  api,
  load,
  onBack,
  onTell,
  openDate,
  preview = false,
}: {
  api: LocalApi;
  load?: (path: string) => Promise<string | null>;
  onBack: () => void;
  /** Starts a new entry by voice; undefined while no conversation is running. */
  onTell?: () => void;
  /** The day to open first (from the note on "Dein Tag"). */
  openDate?: string;
  preview?: boolean;
}) {
  const [list, setList] = useState<DiaryList | null>(preview ? SAMPLE_LIST : null);
  const [failed, setFailed] = useState(false);
  const [chosen, setChosen] = useState<string>(openDate ?? "");
  const [entry, setEntry] = useState<DiaryEntry | null>(preview ? SAMPLE_ENTRIES[0] : null);
  const [editing, setEditing] = useState<string | null>(null);
  const [draftText, setDraftText] = useState<{ at: string; text: string } | null>(null);
  const [sure, setSure] = useState(false);
  const [note, setNote] = useState("");

  const loadList = useCallback(async () => {
    if (preview) return;
    const r = await api("GET", "diary");
    setFailed(!r || !r.ok);
    if (r && r.ok) setList(r as unknown as DiaryList);
  }, [api, preview]);

  useEffect(() => {
    void loadList();
    if (preview) return;
    // A draft One has just written appears by itself.
    const again = window.setInterval(() => void loadList(), 5000);
    return () => window.clearInterval(again);
  }, [loadList, preview]);

  const entries = list?.entries ?? [];
  const shown = chosen && entries.some((e) => e.date === chosen) ? chosen : (entries[0]?.date ?? "");
  useEffect(() => {
    setEditing(null);
    setSure(false);
    if (preview) {
      setEntry(SAMPLE_ENTRIES.find((e) => e.date === shown) ?? null);
      return;
    }
    if (!shown) {
      setEntry(null);
      return;
    }
    let gone = false;
    void api("GET", `diary/entry?date=${shown}`).then((r) => {
      if (!gone) setEntry(r && r.ok ? (r.entry as DiaryEntry) : null);
    });
    return () => {
      gone = true;
    };
  }, [api, preview, shown]);

  const draft = list?.draft ?? null;
  const draftValue = draft ? (draftText && draftText.at === draft.at ? draftText.text : draft.text) : "";

  const keepDraft = async () => {
    if (!draft) return;
    const r = await api("POST", "diary/draft/keep", { text: draftValue });
    if (r && r.ok) {
      setNote("Gespeichert.");
      setDraftText(null);
      setChosen(draft.date);
      setEntry(r.entry as DiaryEntry);
    } else setNote(r ? String(r.message ?? "Das Speichern hat nicht geklappt.") : "OSone antwortet gerade nicht.");
    await loadList();
  };
  const dropDraft = async () => {
    await api("DELETE", "diary/draft");
    setDraftText(null);
    setNote("Entwurf verworfen. Es wurde nichts gespeichert.");
    await loadList();
  };
  const saveEdit = async () => {
    if (!entry || editing === null) return;
    const r = await api("PUT", "diary/entry", { date: entry.date, text: editing });
    if (r && r.ok) {
      setEntry(r.entry as DiaryEntry);
      setEditing(null);
      setNote("Geändert.");
    } else setNote(r ? String(r.message ?? "Das Ändern hat nicht geklappt.") : "OSone antwortet gerade nicht.");
    await loadList();
  };
  const remove = async () => {
    if (!entry) return;
    if (!sure) {
      setSure(true);
      return;
    }
    await api("DELETE", `diary/entry?date=${entry.date}`);
    setSure(false);
    setChosen("");
    setNote("Eintrag gelöscht.");
    await loadList();
  };

  const count = entries.length;
  return (
    <div className="osone-day osone-day-view osone-diary-view">
      <div className="osone-apps-head">
        <div>
          <div className="osone-label" style={{ color: "var(--on-coral-dim)" }}>
            Dein Tagebuch
          </div>
          <h2>{list === null ? "…" : count === 0 ? "Noch kein Eintrag" : count === 1 ? "1 Eintrag" : `${count} Einträge`}</h2>
        </div>
        <button type="button" className="osone-pill" onClick={onBack}>
          Zurück zum Gespräch
        </button>
      </div>

      <div className="osone-board osone-diary">
        <div className="osone-diary-columns">
          <section className="osone-note tilt-c osone-diary-list osone-scroll" data-note="eintraege">
            <div className="osone-note-label">Einträge</div>
            {count === 0 && <div className="dim">{failed ? "OSone antwortet gerade nicht." : "Hier steht jeder Tag, von dem du One erzählt hast."}</div>}
            {entries.map((e) => (
              <button key={e.date} type="button" data-active={e.date === shown && !draft} onClick={() => setChosen(e.date)}>
                <b>{shortDate.format(new Date(`${e.date}T12:00:00`))}</b>
                <span>{e.first}</span>
              </button>
            ))}
          </section>

          {draft ? (
            <section className="osone-note osone-diary-entry" data-note="entwurf">
              <div className="osone-diary-entry-head">
                <div className="osone-note-label">Entwurf · noch nicht gespeichert</div>
                <div className="osone-diary-actions">
                  <button type="button" className="osone-pill-ink primary" onClick={() => void keepDraft()}>
                    Speichern
                  </button>
                  <button type="button" className="osone-pill-ink" onClick={() => void dropDraft()}>
                    Verwerfen
                  </button>
                </div>
              </div>
              <label className="osone-note-label" htmlFor="osone-diary-draft">
                So hat One es aufgeschrieben. Du kannst es ändern.
              </label>
              <textarea id="osone-diary-draft" value={draftValue} onChange={(e) => setDraftText({ at: draft.at, text: e.target.value })} rows={6} spellCheck={false} />
              {draft.told && (
                <div className="osone-diary-told">
                  <div className="osone-note-label">So hast du es erzählt</div>
                  <p>„{draft.told}“</p>
                </div>
              )}
            </section>
          ) : entry ? (
            <section className="osone-note osone-diary-entry osone-scroll" data-note="eintrag">
              <div className="osone-diary-entry-head">
                <div className="osone-note-label">{entry.day}</div>
                <div className="osone-diary-actions">
                  {editing === null ? (
                    <button type="button" className="osone-pill-ink" onClick={() => setEditing(entry.text)}>
                      Ändern
                    </button>
                  ) : (
                    <>
                      <button type="button" className="osone-pill-ink primary" onClick={() => void saveEdit()}>
                        Speichern
                      </button>
                      <button type="button" className="osone-pill-ink" onClick={() => setEditing(null)}>
                        Abbrechen
                      </button>
                    </>
                  )}
                  <button type="button" className={`osone-pill-ink ${sure ? "danger" : ""}`} onClick={() => void remove()}>
                    {sure ? "Wirklich löschen?" : "Löschen"}
                  </button>
                </div>
              </div>
              <div className="osone-diary-body">
                <DiaryPhoto path={entry.photo} load={load} className="osone-diary-photo" />
                {editing === null ? (
                  <p className="osone-diary-text">{entry.text}</p>
                ) : (
                  <textarea aria-label="Eintrag ändern" value={editing} onChange={(e) => setEditing(e.target.value)} rows={7} spellCheck={false} />
                )}
              </div>
              {entry.told && (
                <div className="osone-diary-told">
                  <div className="osone-note-label">So hast du es erzählt</div>
                  <p>„{entry.told}“</p>
                </div>
              )}
            </section>
          ) : (
            <section className="osone-note osone-diary-entry" data-note="leer">
              <div className="osone-note-label">Noch nichts hier</div>
              <p className="osone-diary-text">Sag „One, Tagebuch“ und erzähl von deinem Tag. Wenn du fertig bist, sag „Fertig“.</p>
            </section>
          )}
        </div>

        <section className="osone-board-one" data-note="neu">
          <div>
            <div className="osone-note-label">Neuer Eintrag{note ? ` · ${note}` : ""}</div>
            <p>Sag „One, Tagebuch“ und erzähl einfach. One hört zu, schreibt den Eintrag und zeigt ihn dir, bevor er gespeichert wird.</p>
          </div>
          <button
            type="button"
            className="osone-pill-ink primary"
            disabled={!preview && !onTell}
            title={!preview && !onTell ? "One ist gerade nicht im Gespräch." : "One hört dir zu, bis du „Fertig“ sagst."}
            onClick={() => onTell?.()}
          >
            Jetzt erzählen
          </button>
        </section>
      </div>

      <div className="osone-apps-foot">Textdateien im Ordner {list?.folder ?? "Dokumente/OSone/Tagebuch"}, nur auf diesem Rechner. Fotos werden nicht kopiert.</div>
    </div>
  );
}
