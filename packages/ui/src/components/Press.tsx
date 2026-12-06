import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import type { LocalApi } from "./LocalApps";

/**
 * Meine Presse-Nachrichten: the top ten of up to ten sources the person chose, all news of one source
 * ("Die Quelle"), topics several sources report on, headlines only one source has, and the list of sources.
 * A click on a headline opens the article in the browser inside OSone. Loaded anew every hour and with
 * "Aktualisieren". OSone rates no source: kind and owner are what the person typed in.
 */

type Item = { title: string; link: string; summary: string; published: string; also?: number; source?: string };
type SourceView = { id: string; name: string; url: string; kind: string; owner: string; ok: boolean; message: string; total: number; items: Item[] };
type Topic = { title: string; count: number; of: number; headlines: { source: string; title: string; link: string }[]; missing: string[] };
type Overview = {
  sources: SourceView[];
  topics: Topic[];
  blind: Item[];
  week: { total: number; by_source: { name: string; count: number }[]; unread: string[] };
  loaded_at: number | null;
  kept: number;
  keep_hours: number;
  top: number;
  max: number;
};
type Row = { id: string; name: string; url: string; kind: string; owner: string; active: boolean };
type OneSource = { ok: boolean; message: string; source?: { name: string; url: string; kind: string; owner: string; configured: boolean }; items: Item[]; total?: number };
export type PressMode = "top" | "one" | "topics" | "blind" | "settings";

const MODES: [PressMode, string][] = [
  ["top", "Top 10 je Quelle"],
  ["one", "Die Quelle: alle Nachrichten"],
  ["topics", "Themen im Vergleich"],
  ["blind", "Blinder Fleck"],
  ["settings", "Quellen einstellen"],
];
const EMPTY_ROW: Row = { id: "", name: "", url: "", kind: "", owner: "", active: true };

function age(published: string): string {
  const then = Date.parse(published);
  if (!then) return "";
  const minutes = Math.max(0, Math.round((Date.now() - then) / 60_000));
  if (minutes < 60) return `${Math.max(1, minutes)} Min`;
  if (minutes < 24 * 60) return `${Math.round(minutes / 60)} Std`;
  return new Date(then).toLocaleDateString("de-DE", { day: "numeric", month: "numeric" });
}

function clock(stamp: number | null): string {
  return stamp ? new Date(stamp * 1000).toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" }) : "";
}

function alsoText(also: number | undefined): string {
  if (also === undefined) return "";
  return also === 0 ? "Nur bei dieser Quelle" : `Auch bei ${also} ${also === 1 ? "weiteren Quelle" : "weiteren Quellen"}`;
}

function SourceSettings({ api, onSaved }: { api: LocalApi; onSaved: () => void }) {
  const [rows, setRows] = useState<Row[] | null>(null);
  const [max, setMax] = useState(10);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [checked, setChecked] = useState<Record<string, string>>({});

  const fill = useCallback((list: Row[], most: number) => {
    setMax(most);
    setRows([...list, ...Array.from({ length: Math.max(0, most - list.length) }, () => ({ ...EMPTY_ROW }))]);
  }, []);

  useEffect(() => {
    void api("GET", "press/sources").then((r) => {
      if (r) fill((r.sources as Row[]) ?? [], Number(r.max ?? 10));
      else setNote("OSone antwortet gerade nicht.");
    });
  }, [api, fill]);

  const change = (index: number, patch: Partial<Row>) => setRows((now) => (now ? now.map((row, i) => (i === index ? { ...row, ...patch } : row)) : now));
  const move = (index: number) => setRows((now) => {
    if (!now || index === 0) return now;
    const next = [...now];
    [next[index - 1], next[index]] = [next[index], next[index - 1]];
    return next;
  });

  const save = async (e: FormEvent) => {
    e.preventDefault();
    if (!rows) return;
    setBusy(true);
    const r = await api("PUT", "press/sources", { sources: rows.filter((row) => row.url.trim()) });
    setBusy(false);
    if (!r) return setNote("OSone antwortet gerade nicht.");
    if (!r.ok) return setNote(String(r.message ?? "Das Speichern hat nicht geklappt."));
    fill((r.sources as Row[]) ?? [], Number(r.max ?? max));
    setNote("Gespeichert.");
    onSaved();
  };

  const check = async () => {
    setBusy(true);
    setNote("Die Quellen werden geprüft …");
    const r = await api("POST", "press/check");
    setBusy(false);
    if (!r) return setNote("OSone antwortet gerade nicht.");
    const results = (r.results as { id: string; ok: boolean; message: string }[]) ?? [];
    setChecked(Object.fromEntries(results.map((x) => [x.id, x.message])));
    setNote(`${results.filter((x) => x.ok).length} von ${results.length} Quellen erreichbar. Geprüft wird der gespeicherte Stand.`);
    onSaved();
  };

  if (!rows) return <p className="osone-press-note">{note || "Die Quellen werden geladen …"}</p>;
  const used = rows.filter((row) => row.url.trim()).length;
  return (
    <form className="osone-press-card osone-press-settings" onSubmit={(e) => void save(e)}>
      <header>
        <strong>Deine Quellen</strong>
        <span>
          {used} von {max} Plätzen belegt · die Reihenfolge hier ist die Reihenfolge im Reiter
        </span>
      </header>
      <div className="osone-press-rows">
        <div className="osone-press-row head" aria-hidden="true">
          <span>Nr.</span>
          <span>Name</span>
          <span>Adresse (Webseite oder Feed)</span>
          <span>Art</span>
          <span>Eigentümer</span>
          <span>Aktiv</span>
          <span />
        </div>
        {rows.map((row, i) => (
          <div className="osone-press-row" key={i}>
            <span className="nr">{i + 1}</span>
            <input aria-label={`Name der Quelle ${i + 1}`} value={row.name} maxLength={60} placeholder="Name der Quelle" onChange={(e) => change(i, { name: e.target.value })} />
            <input aria-label={`Adresse der Quelle ${i + 1}`} value={row.url} maxLength={300} spellCheck={false} placeholder="zum Beispiel zeit.de" onChange={(e) => change(i, { url: e.target.value })} />
            <input aria-label={`Art der Quelle ${i + 1}`} value={row.kind} maxLength={60} placeholder="frei eintragbar" onChange={(e) => change(i, { kind: e.target.value })} />
            <input aria-label={`Eigentümer der Quelle ${i + 1}`} value={row.owner} maxLength={60} placeholder="frei eintragbar" onChange={(e) => change(i, { owner: e.target.value })} />
            <input type="checkbox" aria-label={`Quelle ${i + 1} aktiv`} checked={row.active} onChange={(e) => change(i, { active: e.target.checked })} />
            <span className="tools">
              <button type="button" aria-label={`Quelle ${i + 1} nach oben`} disabled={i === 0} onClick={() => move(i)}>
                ↑
              </button>
              <button type="button" aria-label={`Quelle ${i + 1} entfernen`} onClick={() => change(i, { ...EMPTY_ROW })}>
                ×
              </button>
            </span>
            {row.id && checked[row.id] && <small>{checked[row.id]}</small>}
          </div>
        ))}
      </div>
      <div className="osone-press-actions">
        <button type="submit" className="osone-pill-ink primary" disabled={busy}>
          Speichern
        </button>
        <button type="button" className="osone-pill-ink" disabled={busy} onClick={() => void check()}>
          Alle Quellen prüfen
        </button>
        <span role="status">{note}</span>
      </div>
      <p className="osone-press-note">
        Du trägst nur die Adresse der Webseite ein. OSone sucht dort den Nachrichten-Feed und liest ihn, nur lesend. Findet es keinen, steht das nach dem Prüfen neben der
        Quelle; dann hilft die Adresse des Feeds selbst. Art und Eigentümer trägst du selbst ein: OSone bewertet keine Quelle.
      </p>
    </form>
  );
}

export function PressView({
  api,
  onBack,
  onOpen,
  onSay,
  start = "top",
  preview = false,
}: {
  api: LocalApi;
  onBack: () => void;
  onOpen: (link: string) => void;
  onSay: (phrase: string) => void;
  start?: PressMode;
  preview?: boolean;
}) {
  const [mode, setMode] = useState<PressMode>(start);
  const [view, setView] = useState<Overview | null>(null);
  const [note, setNote] = useState("");
  const [loading, setLoading] = useState(false);
  const [query, setQuery] = useState("");
  const [found, setFound] = useState<{ query: string; items: Item[] } | null>(null);
  const [wanted, setWanted] = useState("");
  const [one, setOne] = useState<OneSource | null>(null);

  const load = useCallback(
    async (force: boolean) => {
      if (preview) return;
      setLoading(true);
      const r = await api("GET", force ? "press?refresh=1" : "press");
      setLoading(false);
      if (!r) return setNote("OSone antwortet gerade nicht.");
      setNote("");
      setView(r as unknown as Overview);
    },
    [api, preview],
  );

  useEffect(() => {
    void load(false);
    if (preview) return;
    // The services load the sources anew every hour; the tab follows.
    const reload = window.setInterval(() => void load(false), 60 * 60_000);
    return () => window.clearInterval(reload);
  }, [load, preview]);

  const open = (item: { link: string; title: string }, source: string) => {
    if (!item.link) return setNote(`„${item.title}“ hat im Feed keine Adresse.`);
    void api("POST", "press/opened", { link: item.link, source });
    onOpen(item.link);
  };

  const search = async (e: FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return setFound(null);
    const r = await api("GET", `press/search?q=${encodeURIComponent(query.trim())}`);
    setFound(r ? { query: query.trim(), items: (r.items as Item[]) ?? [] } : null);
    if (!r) setNote("OSone antwortet gerade nicht.");
  };

  const showSource = async (name: string) => {
    setWanted(name);
    setMode("one");
    if (!name.trim()) return;
    setOne(null);
    setNote("Die Quelle wird geladen …");
    const r = await api("GET", `press/source?q=${encodeURIComponent(name.trim())}`);
    setNote(r ? "" : "OSone antwortet gerade nicht.");
    if (r) setOne(r as unknown as OneSource);
  };

  const sources = view?.sources ?? [];
  const working = sources.filter((s) => s.ok);
  const headlines = working.reduce((n, s) => n + s.items.length, 0);
  const weekTotal = view?.week.total ?? 0;

  const line = (item: Item, source: string, nr?: number) => (
    <li key={`${source}|${item.title}`}>
      {nr !== undefined && <span className="nr">{nr}</span>}
      <button type="button" className="osone-press-link" title={item.summary || "Im Browser öffnen"} onClick={() => open(item, source)}>
        {item.title}
      </button>
      <span className="age">{age(item.published)}</span>
    </li>
  );

  return (
    <div className="osone-press">
      <div className="osone-apps-head">
        <div>
          <div className="osone-label" style={{ color: "var(--on-coral-dim)" }}>
            {view?.loaded_at ? `Zuletzt geladen ${clock(view.loaded_at)} Uhr · wird jede Stunde neu geladen` : "Nachrichten deiner Quellen"}
          </div>
          <h2>Meine Presse-Nachrichten</h2>
        </div>
        <div className="osone-press-top">
          <form onSubmit={(e) => void search(e)} role="search">
            <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="In allen Quellen suchen" aria-label="In allen Quellen suchen" />
          </form>
          <button type="button" className="osone-pill" disabled={loading} onClick={() => void load(true)}>
            {loading ? "Lädt …" : "Aktualisieren"}
          </button>
          <button type="button" className="osone-pill" onClick={onBack}>
            Zurück zum Gespräch
          </button>
        </div>
      </div>

      <div className="osone-press-modes" role="tablist" aria-label="Ansichten der Presse-Nachrichten">
        {MODES.map(([key, label]) => (
          <button type="button" role="tab" key={key} aria-selected={mode === key} data-active={mode === key} onClick={() => setMode(key)}>
            {label}
          </button>
        ))}
        <span>
          {working.length} von {sources.length} Quellen geladen · {headlines} Schlagzeilen
          {view ? ` · One liest ${view.keep_hours} Stunden mit (${view.kept} Meldungen)` : ""}
        </span>
      </div>

      <div className="osone-press-body osone-scroll">
        {note && (
          <p className="osone-press-note on-coral" role="status">
            {note}
          </p>
        )}

        {found && (
          <section className="osone-press-card">
            <header>
              <strong>Suche: „{found.query}“</strong>
              <button type="button" className="osone-pill-ink" onClick={() => setFound(null)}>
                Suche schließen
              </button>
            </header>
            {found.items.length === 0 ? (
              <p className="osone-press-note">Keine der geladenen Meldungen enthält das.</p>
            ) : (
              <ul className="osone-press-list">
                {found.items.map((item) => (
                  <li key={`${item.source}|${item.title}`}>
                    <span className="src">{item.source}</span>
                    <button type="button" className="osone-press-link" onClick={() => open(item, item.source ?? "")}>
                      {item.title}
                    </button>
                    <span className="age">{age(item.published)}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}

        {mode === "top" && (
          <div className="osone-press-columns">
            <div className="osone-press-grid">
              {view === null && !note && <p className="osone-press-note on-coral">Die Quellen werden geladen …</p>}
              {view !== null && sources.length === 0 && (
                <p className="osone-press-note on-coral">Es ist noch keine Quelle eingerichtet. Unter „Quellen einstellen“ trägst du bis zu zehn ein.</p>
              )}
              {sources.map((s) => (
                <section className="osone-press-card" key={s.id} data-source={s.name}>
                  <header>
                    <div>
                      <strong>{s.name}</strong>
                      <small>{[s.kind, s.owner].filter(Boolean).join(" · ") || s.url}</small>
                    </div>
                    <button type="button" className="osone-pill-ink" title={`One liest vor, was ${s.name} schreibt`} onClick={() => onSay(`Was schreibt ${s.name}?`)}>
                      Vorlesen
                    </button>
                  </header>
                  {s.ok ? (
                    <ol className="osone-press-list">{s.items.map((item, i) => line(item, s.name, i + 1))}</ol>
                  ) : (
                    <p className="osone-press-note">{s.message}</p>
                  )}
                  {s.ok && (
                    <button type="button" className="osone-press-more" onClick={() => void showSource(s.name)}>
                      Alle {s.total} Nachrichten dieser Quelle
                    </button>
                  )}
                </section>
              ))}
            </div>
            <aside className="osone-press-side">
              {view && view.topics.length > 0 && (
                <section className="osone-press-card studio">
                  <div className="osone-label">Thema im Vergleich</div>
                  <b>{view.topics[0].title}</b>
                  <div className="osone-press-bar" role="img" aria-label={`${view.topics[0].count} von ${view.topics[0].of} Quellen berichten`}>
                    {Array.from({ length: view.topics[0].of }, (_, i) => (
                      <span key={i} data-on={i < view.topics[0].count} />
                    ))}
                  </div>
                  <span>
                    {view.topics[0].count} von {view.topics[0].of} deiner Quellen berichten.
                    {view.topics[0].missing.length > 0 ? ` Nicht dabei: ${view.topics[0].missing.join(", ")}.` : ""}
                  </span>
                  <button type="button" className="osone-pill-ink primary" onClick={() => setMode("topics")}>
                    Schlagzeilen nebeneinander
                  </button>
                </section>
              )}
              {view && view.blind.length > 0 && (
                <section className="osone-press-card">
                  <div className="osone-label">Blinder Fleck</div>
                  <span className="dim">Meldungen, die gerade nur eine deiner Quellen hat.</span>
                  <ul className="osone-press-list">
                    {view.blind.slice(0, 3).map((item) => (
                      <li key={`${item.source}|${item.title}`}>
                        <button type="button" className="osone-press-link" onClick={() => open(item, item.source ?? "")}>
                          {item.title}
                        </button>
                        <span className="age">nur {item.source}</span>
                      </li>
                    ))}
                  </ul>
                </section>
              )}
              <section className="osone-press-card">
                <div className="osone-label">Deine Woche</div>
                <span className="dim">Aus welchen Quellen du Artikel geöffnet hast. Bleibt auf diesem Rechner.</span>
                {weekTotal === 0 ? (
                  <span>Diese Woche hast du noch keinen Artikel geöffnet.</span>
                ) : (
                  <>
                    <div className="osone-press-share" role="img" aria-label="Anteile der gelesenen Quellen">
                      {view?.week.by_source.slice(0, 5).map((w, i) => <span key={w.name} data-rank={i} style={{ flexGrow: w.count }} title={`${w.name}: ${w.count}`} />)}
                    </div>
                    <span>
                      {view?.week.by_source[0]?.name} am meisten
                      {view && view.week.unread.length > 0 ? ` · nicht geöffnet: ${view.week.unread.join(", ")}` : ""}
                    </span>
                  </>
                )}
              </section>
              <section className="osone-press-card voice">
                <div className="osone-label">Per Stimme</div>
                <span>„Lies mir die Presse vor“</span>
                <span>„Was schreibt {working[0]?.name ?? "die Zeit"}?“</span>
                <span>„Öffne die dritte“ · „Öffne die Nachricht über …“</span>
                <span>„Welche Quellen berichten über …?“</span>
              </section>
            </aside>
          </div>
        )}

        {mode === "one" && (
          <>
            <form
              className="osone-press-card"
              onSubmit={(e) => {
                e.preventDefault();
                void showSource(wanted);
              }}
            >
              <label htmlFor="osone-press-source" className="osone-label">
                Welche Quelle?
              </label>
              <div className="osone-press-actions">
                <input id="osone-press-source" value={wanted} onChange={(e) => setWanted(e.target.value)} placeholder="Name einer deiner Quellen oder eine Adresse, zum Beispiel zeit.de" spellCheck={false} />
                <button type="submit" className="osone-pill-ink primary" disabled={!wanted.trim()}>
                  Alle Nachrichten zeigen
                </button>
              </div>
              <div className="osone-press-chips">
                {sources.map((s) => (
                  <button type="button" key={s.id} className="osone-pill-ink" data-active={one?.source?.name === s.name} onClick={() => void showSource(s.name)}>
                    {s.name}
                  </button>
                ))}
              </div>
            </form>
            {one && !one.ok && <p className="osone-press-note on-coral">{one.message}</p>}
            {one && one.ok && one.source && (
              <section className="osone-press-card">
                <header>
                  <div>
                    <strong>{one.source.name}</strong>
                    <small>
                      Alle {one.total ?? one.items.length} Meldungen aus dem Feed, in der Reihenfolge der Quelle
                      {[one.source.kind, one.source.owner].filter(Boolean).length > 0 ? ` · ${[one.source.kind, one.source.owner].filter(Boolean).join(" · ")}` : ""}
                    </small>
                  </div>
                  <button type="button" className="osone-pill-ink" onClick={() => onSay(`Was schreibt ${one.source?.name}?`)}>
                    Vorlesen
                  </button>
                </header>
                {!one.source.configured && <p className="osone-press-note">Diese Adresse gehört noch nicht zu deinen Quellen. Unter „Quellen einstellen“ kannst du sie eintragen.</p>}
                <ul className="osone-press-articles">
                  {one.items.map((item) => (
                    <li key={item.title}>
                      <span className="age">{age(item.published)}</span>
                      <div>
                        <button type="button" className="osone-press-link" onClick={() => open(item, one.source?.name ?? "")}>
                          {item.title}
                        </button>
                        {item.summary && <p>{item.summary}</p>}
                        <small>{alsoText(item.also)}</small>
                      </div>
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </>
        )}

        {mode === "topics" && (
          <>
            {view && view.topics.length === 0 && <p className="osone-press-note on-coral">Gerade berichten keine zwei deiner Quellen über dasselbe Thema.</p>}
            {view?.topics.map((topic) => (
              <section className="osone-press-card" key={topic.title}>
                <header>
                  <div>
                    <strong>{topic.title}</strong>
                    <small>
                      {topic.count} von {topic.of} deiner Quellen{topic.missing.length > 0 ? ` · nicht dabei: ${topic.missing.join(", ")}` : ""}
                    </small>
                  </div>
                </header>
                <ul className="osone-press-list">
                  {topic.headlines.map((h) => (
                    <li key={`${h.source}|${h.title}`}>
                      <span className="src">{h.source}</span>
                      <button type="button" className="osone-press-link" onClick={() => open(h, h.source)}>
                        {h.title}
                      </button>
                    </li>
                  ))}
                </ul>
              </section>
            ))}
            <p className="osone-press-note on-coral">Zusammengestellt nach gemeinsamen Wörtern in den Schlagzeilen. Das ist ein Wortvergleich, keine Bewertung.</p>
          </>
        )}

        {mode === "blind" && (
          <section className="osone-press-card">
            <header>
              <div>
                <strong>Blinder Fleck</strong>
                <small>Meldungen unter den ersten dreien einer Quelle, die gerade keine andere deiner Quellen hat</small>
              </div>
            </header>
            {view && view.blind.length === 0 ? (
              <p className="osone-press-note">Gerade gibt es keine.</p>
            ) : (
              <ul className="osone-press-list">
                {view?.blind.map((item) => (
                  <li key={`${item.source}|${item.title}`}>
                    <span className="src">{item.source}</span>
                    <button type="button" className="osone-press-link" onClick={() => open(item, item.source ?? "")}>
                      {item.title}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}

        {mode === "settings" && <SourceSettings api={api} onSaved={() => void load(true)} />}
      </div>
    </div>
  );
}
