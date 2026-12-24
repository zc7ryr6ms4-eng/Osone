import { type FormEvent, useEffect, useState } from "react";
import type { LocalApi } from "./LocalApps";
import { PageHead } from "./PageHead";

interface Row { at: string; label: string; text: string }
interface Group { key: string; title: string; count: number; items: Row[]; message: string }
interface Found { query: string; total: number; groups: Group[]; say: string }

const SAMPLE: Found = {
  query: "Anna", total: 4, say: "Zu „Anna“ habe ich 4 Stellen gefunden, im Tagebuch, in den Notizen, in der Post und im Gedächtnis. Zuletzt hast du am 12. Dezember geschrieben: Anna war zum Kaffee da.",
  groups: [
    { key: "tagebuch", title: "Tagebuch", count: 1, message: "", items: [{ at: "2026-12-12", label: "12. Dezember", text: "Anna war zum Kaffee da." }] },
    { key: "notizen", title: "Notizen", count: 1, message: "", items: [{ at: "2026-12-09T10:00", label: "9. Dezember", text: "Geschenk für Anna besorgen" }] },
    { key: "post", title: "Post", count: 1, message: "", items: [{ at: "2026-12-21T09:00", label: "21. Dezember", text: "Anna Beispiel: Bilder vom Wochenende" }] },
    { key: "gedaechtnis", title: "Gedächtnis", count: 1, message: "", items: [{ at: "", label: "Menschen", text: "Anna hat im Mai Geburtstag." }] },
  ],
};
const OPEN: Record<string, string> = { tagebuch: "Tagebuch öffnen", notizen: "Notizen öffnen", post: "Post öffnen", gedaechtnis: "Gedächtnis öffnen" };

/** The words that were looked for, marked. */
function Marked({ text, query }: { text: string; query: string }) {
  const words = query.split(/\s+/).filter((w) => w.length > 1).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  if (words.length === 0) return <>{text}</>;
  return <>{text.split(new RegExp(`(${words.join("|")})`, "gi")).map((part, i) => (i % 2 ? <mark key={`${i}-${part}`}>{part}</mark> : part))}</>;
}

/**
 * Die Suche über alles (4.1.0): what stands about one word in the diary, the notes, the inbox (sender and subject) and
 * the memory. One opens it ("Was habe ich über Anna?"); a new word can be typed here. `asked` counts her searches.
 */
export function FindView({ api, asked, onBack, preview = false }: { api: LocalApi; asked: number; onBack: () => void; preview?: boolean }) {
  const [found, setFound] = useState<Found | null>(preview ? SAMPLE : null);
  const [text, setText] = useState("");
  const [note, setNote] = useState("");
  // biome-ignore lint/correctness/useExhaustiveDependencies: read anew each time One has searched
  useEffect(() => {
    if (preview) return;
    void api("GET", "find").then((r) => (r ? setFound(r as unknown as Found) : setNote("OSone antwortet gerade nicht.")));
  }, [api, preview, asked]);
  const search = async (e: FormEvent) => {
    e.preventDefault();
    if (preview || !text.trim()) return;
    setNote("Ich suche …");
    const r = await api("POST", "find", { query: text });
    setNote(r ? String(r.message ?? "") : "OSone antwortet gerade nicht.");
    if (r?.ok) {
      setFound(r as unknown as Found);
      setText("");
    }
  };
  const count = found?.total ?? 0;
  return (
    <div className="osone-sheet osone-find">
      <PageHead title={found?.query ? `Gefunden: ${found.query}` : "Suche"} sub={found?.query ? `${count === 0 ? "Keine Stelle" : count === 1 ? "Eine Stelle" : `${count} Stellen`} in deinen Sachen, die neuesten zuerst.` : "In Tagebuch, Notizen, Post und Gedächtnis."}>
        <button type="button" className="osone-pill" onClick={onBack}>Zurück zum Gespräch</button>
      </PageHead>
      <div className="osone-find-grid osone-scroll">
        {found?.groups.map((g) => (
          <section key={g.key} data-group={g.key}>
            <h3>{g.title}<small>{g.count === 0 ? "nichts" : g.count === 1 ? "1 Stelle" : `${g.count} Stellen`}</small></h3>
            {g.message && <p className="dim">{g.message}</p>}
            {g.items.map((r, i) => (
              <div className="osone-find-row" key={`${r.at}-${i}`}><small>{r.label}</small><p><Marked text={r.text} query={found.query} /></p></div>
            ))}
            {g.count > 0 && <button type="button" className="osone-pill-ink" onClick={() => !preview && void api("POST", "tab", { tab: g.key })}>{OPEN[g.key]}</button>}
          </section>
        ))}
      </div>
      <form className="osone-chat-form" onSubmit={(e) => void search(e)}>
        <input aria-label="Wonach suchen?" placeholder={note || "Wonach soll ich suchen?"} maxLength={120} value={text} onChange={(e) => setText(e.target.value)} />
        <button type="submit" className="osone-pill" disabled={!text.trim()}>Suchen</button>
      </form>
    </div>
  );
}
