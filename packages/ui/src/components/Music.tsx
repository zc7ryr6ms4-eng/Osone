import { type CSSProperties, type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { clockDigits, Lcd, type LcdContent } from "./Lcd";
import type { LocalApi } from "./LocalApps";
import { PageHead } from "./PageHead";

/** What GET /osone/local/mmp1 says about the player. */
export interface PlayerState {
  installed: boolean; running: boolean; state: string; title: string; artist: string; album: string; track: number; total: number;
  position: number; length: number; shuffle: boolean; repeat: string; cover: string; format: string; bit_perfect: boolean; volume: number; loved: boolean;
}
interface Album { key: string; album: string; artist: string; year: string; cover: string; count: number }
interface Track { title: string; artist: string; album: string; album_key: string; track: number; duration: number; cover: string; loved: boolean; format: string }
interface Library { ok: boolean; message?: string; installed?: boolean; total?: number; playlists?: string[]; albums?: Album[]; tracks?: Track[]; names?: { name: string; count: number }[]; more?: number }
type Load = (path: string) => Promise<string | null>;
interface View { view: string; arg: string; title: string }

const QUIET: PlayerState = { installed: true, running: false, state: "", title: "", artist: "", album: "", track: 0, total: 0, position: 0, length: 0, shuffle: false, repeat: "None", cover: "", format: "", bit_perfect: false, volume: 100, loved: false };
const VIEWS: [string, string][] = [["recent", "Zuletzt hinzugefügt"], ["artists", "Künstler"], ["albums", "Alben"], ["titles", "Titel"], ["genres", "Genres"], ["loved", "Lieblingstitel"], ["played", "Meistgespielt"]];
const clock = (s: number) => `${Math.floor(Math.max(0, s) / 60)}:${String(Math.floor(Math.max(0, s) % 60)).padStart(2, "0")}`;

/** The player's state, asked for again and again while someone looks; between two answers the time runs on by itself. */
export function usePlayer(api: LocalApi, watch: boolean, preview = false) {
  const [player, setPlayer] = useState<PlayerState>(preview ? PREVIEW_PLAYER : QUIET);
  const [, tick] = useState(0);
  const got = useRef(performance.now());
  const take = useCallback((r: Record<string, unknown> | null) => {
    if (!r || typeof r.state !== "string") return;
    got.current = performance.now();
    setPlayer(r as unknown as PlayerState);
  }, []);
  const asking = useRef(false);
  const refresh = useCallback(async () => {
    if (preview || asking.current) return;
    asking.current = true;
    take(await api("GET", "mmp1"));
    asking.current = false;
  }, [api, preview, take]);
  const pace = !watch ? 0 : player.running ? 2000 : 6000;
  useEffect(() => {
    if (!pace || preview) return;
    void refresh();
    const id = window.setInterval(() => !document.hidden && void refresh(), pace);
    return () => window.clearInterval(id);
  }, [pace, preview, refresh]);
  const playing = player.state === "playing";
  useEffect(() => {
    if (!watch || !playing || preview) return;
    const id = window.setInterval(() => tick((n) => n + 1), 500);
    return () => window.clearInterval(id);
  }, [watch, playing, preview]);
  const at = playing && !preview ? player.position + (performance.now() - got.current) / 1000 : player.position;
  const act = useCallback(
    async (path: string, body: unknown): Promise<string> => {
      if (preview) return "";
      const r = await api("POST", path, body);
      take(r);
      return r ? (r.ok ? "" : String(r.message ?? "")) : "OSone antwortet gerade nicht.";
    },
    [api, preview, take],
  );
  return { player: { ...player, position: player.length ? Math.min(at, player.length) : at }, refresh, act };
}

function display(p: PlayerState, small: boolean): LcdContent {
  const line = p.title ? `${p.artist} – ${p.title}` : p.running ? "Kein Titel gewählt" : "Bereit";
  const time = clock(p.position);
  const label = p.title ? `${p.artist}, ${p.title}, ${time}` : line;
  const share = p.length ? p.position / p.length : 0;
  if (small)
    return {
      width: 420, height: 112, label,
      texts: [{ text: "Track", x: 14, y: 20, size: 10 }, { text: "Time", x: 90, y: 20, size: 10 }, { text: "Pause", x: 406, y: 20, size: 10, right: true, on: p.state === "paused" },
        { text: "Bit-perfect", x: 406, y: 34, size: 10, right: true, on: p.bit_perfect }, { text: line, x: 14, y: 84, size: 13, max: 392 }],
      digits: [{ text: String(p.track || "").padStart(2), x: 14, y: 27, w: 22, h: 38, step: 28 }, ...clockDigits(time, 90, 27, 22, 38, 28)],
      cells: [{ x: 14, y: 95, w: 392, h: 7, count: 30, lit: Math.round(share * 30) }],
    };
  return {
    width: 600, height: 150, label,
    texts: [{ text: "Track", x: 16, y: 22, size: 10 }, { text: "Total", x: 124, y: 22, size: 10 }, { text: "Time", x: 232, y: 22, size: 10 },
      ...([["Repeat", p.repeat !== "None"], ["Shuffle", p.shuffle], ["Pause", p.state === "paused"], ["Bit-perfect", p.bit_perfect]] as const).map(([text, on], i) => ({ text, x: 586, y: 21 + i * 15, size: 9.5, right: true, on })),
      { text: line, x: 14, y: 96, size: 13, max: p.format ? 372 : 570 }, ...(p.format ? [{ text: p.format, x: 586, y: 96, size: 11, right: true, raw: true }] : []),
      { text: "Vol", x: 16, y: 110, size: 9 }, { text: "Zeit", x: 82, y: 131, size: 9 }],
    digits: [{ text: String(p.track || "").padStart(3), x: 16, y: 30, w: 24, h: 42, step: 31 }, { text: String(p.total || "").padStart(3), x: 124, y: 30, w: 24, h: 42, step: 31 },
      ...clockDigits(time, 232, 30, 24, 42, 31), { text: String(p.volume).padStart(3), x: 16, y: 115, w: 13, h: 22, step: 17 }],
    cells: [{ x: 108, y: 121, w: 478, h: 12, count: 38, lit: Math.round(share * 38) }],
  };
}

const ICONS = {
  previous: "M5 4h2.5v16H5zM20 4v16L8.5 12z", next: "M16.5 4H19v16h-2.5zM4 4v16l11.5-8z", stop: "M5 5h14v14H5z",
  play: "M6 3.500v17L20.500 12z", pause: "M6 4h4.500v16H6zM13.500 4H18v16h-4.500z",
};
export function DeviceKey({ icon, label, main, onClick, children, disabled }: { icon: string; label: string; main?: boolean; onClick: () => void; children?: ReactNode; disabled?: boolean }) {
  return (
    <button type="button" className="osone-key" data-main={main} aria-label={children ? undefined : label} title={label} disabled={disabled} onClick={onClick}>
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d={icon} /></svg>
      {children}
    </button>
  );
}

const pictures = new Map<string, Promise<string | null>>();
function Cover({ name, load, label }: { name: string; load: Load; label: string }) {
  const box = useRef<HTMLSpanElement>(null);
  const [url, setUrl] = useState("");
  useEffect(() => {
    setUrl("");
    const el = box.current;
    if (!name || !el) return;
    let alive = true;
    const seen = new IntersectionObserver(
      (entries) => {
        if (!entries.some((e) => e.isIntersecting)) return;
        seen.disconnect();
        const wanted = pictures.get(name) ?? load(`mmp1/cover?key=${encodeURIComponent(name)}`);
        pictures.set(name, wanted);
        void wanted.then((u) => alive && setUrl(u ?? ""));
      },
      { rootMargin: "300px" },
    );
    seen.observe(el);
    return () => {
      alive = false;
      seen.disconnect();
    };
  }, [name, load]);
  return (
    <span className="osone-cover" ref={box}>
      {url ? <img src={url} alt="" /> : <i aria-hidden="true">{label.slice(0, 1).toUpperCase()}</i>}
    </span>
  );
}

/** "Musik" (4.0.0): the front of the MMP-1 and its library. The player itself stays a program of its own and makes the sound. */
export function MusicView({ api, load, preview = false, onSettings }: { api: LocalApi; load: Load; preview?: boolean; onSettings: () => void }) {
  const { player, act } = usePlayer(api, true, preview);
  const [view, setView] = useState<View>({ view: "albums", arg: "", title: "" });
  const [library, setLibrary] = useState<Library | null>(preview ? PREVIEW_LIBRARY : null);
  const [query, setQuery] = useState("");
  const [note, setNote] = useState("");
  const [seek, setSeek] = useState<number | null>(null);
  const list = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (preview) return;
    let alive = true;
    const wait = window.setTimeout(
      () => {
        const asked = query.trim() ? { view: "search", arg: query.trim() } : view;
        void api("GET", `mmp1/library?view=${asked.view}&arg=${encodeURIComponent(asked.arg)}`).then((r) => {
          if (!alive) return;
          setLibrary(r ? (r as unknown as Library) : { ok: false, message: "OSone antwortet gerade nicht." });
          if (list.current) list.current.scrollTop = 0;
        });
      },
      query ? 250 : 0,
    );
    return () => {
      alive = false;
      window.clearTimeout(wait);
    };
  }, [api, preview, view, query]);

  const say = async (job: Promise<string>, first = "") => {
    setNote(first);
    setNote(await job);
  };
  const press = (action: string, value = 0) => void say(act("mmp1", { action, value }), !player.running && action !== "pause" && action !== "stop" ? "Der MMP-1 startet …" : "");
  const play = (what: string, arg: string, index = 0) => void say(act("mmp1/play", { view: what, arg, index }), player.running ? "" : "Der MMP-1 startet …");
  const go = (next: View) => {
    setQuery("");
    setView(next);
  };
  const asked = query.trim() ? { view: "search", arg: query.trim() } : view;
  const playing = player.state === "playing";
  const missing = library !== null && library.installed === false;

  return (
    <div className="osone-sheet osone-music">
      <PageHead title="Musik" sub="thisismade MMP-1">
        <input type="search" placeholder="Musik suchen" aria-label="Musik suchen" value={query} onChange={(e) => setQuery(e.target.value)} />
        <button type="button" className="osone-pill" onClick={onSettings}>Einstellen</button>
        <button type="button" className="osone-pill" onClick={() => press("open")}>MMP-1 öffnen</button>
      </PageHead>
      <section className="osone-device osone-deck" aria-label="MMP-1">
        <div>
          <div className="osone-keys">
            <DeviceKey icon={ICONS.previous} label="Vorheriger Titel" onClick={() => press("previous")} />
            <DeviceKey icon={ICONS.next} label="Nächster Titel" onClick={() => press("next")} />
            <DeviceKey icon={ICONS.stop} label="Stopp" onClick={() => press("stop")} />
            <DeviceKey icon={playing ? ICONS.pause : ICONS.play} label={playing ? "Pause" : "Wiedergabe"} main onClick={() => press(playing ? "pause" : "play")} />
          </div>
          <div className="osone-keys">
            <button type="button" className="osone-device-pill" aria-pressed={player.shuffle} onClick={() => press("shuffle")}><i />Zufall</button>
            <button type="button" className="osone-device-pill" aria-pressed={player.repeat !== "None"} onClick={() => press("repeat")}><i />{player.repeat === "Track" ? "Titel wiederholen" : "Wiederholen"}</button>
          </div>
        </div>
        <Lcd content={display(seek === null ? player : { ...player, position: seek }, false)} />
        <Cover name={player.cover} load={load} label={player.album || "M"} />
        <div className="osone-seek">
          <output>{clock(seek ?? player.position)}</output>
          <input
            type="range" min={0} max={Math.max(1, Math.round(player.length))} value={Math.round(seek ?? player.position)} aria-label="Stelle im Titel" aria-valuetext={clock(seek ?? player.position)} disabled={!player.length}
            style={{ "--p": `${player.length ? ((seek ?? player.position) / player.length) * 100 : 0}%` } as CSSProperties}
            onChange={(e) => setSeek(Number(e.target.value))}
            onPointerUp={(e) => { press("seek", Number(e.currentTarget.value)); setSeek(null); }}
            onKeyUp={(e) => { if (seek !== null) { press("seek", Number(e.currentTarget.value)); setSeek(null); } }}
          />
          <output>−{clock(player.length - (seek ?? player.position))}</output>
        </div>
      </section>
      {note && <p className="osone-music-note" role="status">{note}</p>}
      <div className="osone-library">
        <nav className="osone-scroll" aria-label="Mediathek">
          {VIEWS.map(([key, name]) => (
            <button type="button" key={key} aria-pressed={!query && view.view === key} onClick={() => go({ view: key, arg: "", title: "" })}>{name}</button>
          ))}
          {(library?.playlists?.length ?? 0) > 0 && <small>Playlists</small>}
          {library?.playlists?.map((name) => (
            <button type="button" key={name} aria-pressed={!query && view.view === "playlist" && view.arg === name} onClick={() => go({ view: "playlist", arg: name, title: name })}>{name}</button>
          ))}
        </nav>
        <div className="osone-scroll osone-library-list" ref={list}>
          {library === null && <p className="dim">Die Mediathek wird gelesen …</p>}
          {library && (!library.ok || missing) && <p>{library.message}</p>}
          {library?.ok && !missing && library.total === 0 && (
            <p>In der Mediathek des MMP-1 ist noch keine Musik. Trag unter „Einstellen“ deine Musikordner ein und lies sie dann ein.</p>
          )}
          {!query && view.title && (
            <h3>
              {view.title} <button type="button" className="osone-pill" onClick={() => play(view.view, view.arg)}>Abspielen</button>
            </h3>
          )}
          {library?.names && (
            <ul className="osone-names">
              {library.names.map((n) => (
                <li key={n.name}>
                  <button type="button" onClick={() => go({ view: view.view === "genres" ? "genre" : "artist", arg: n.name, title: n.name })}>{n.name}<small>{n.count} Titel</small></button>
                </li>
              ))}
            </ul>
          )}
          {library?.albums && (
            <div className="osone-albums">
              {library.albums.map((a) => (
                <div key={a.key} data-on={Boolean(player.album) && a.album === player.album}>
                  <button type="button" className="osone-album" aria-label={`${a.album} von ${a.artist} abspielen`} title="Abspielen" onClick={() => play("album", a.key)}><Cover name={a.cover} load={load} label={a.album} /></button>
                  <button type="button" className="osone-album-name" title="Titel zeigen" onClick={() => go({ view: "album", arg: a.key, title: a.album })}><b>{a.album}</b><small>{a.artist}</small></button>
                </div>
              ))}
            </div>
          )}
          {library?.tracks && (
            <ol className="osone-tracks">
              {library.tracks.map((t, i) => (
                <li key={`${t.album_key}${t.track}${t.title}${i}`} data-on={t.title === player.title && t.artist === player.artist}>
                  <button type="button" onClick={() => play(asked.view, asked.arg, i)}>
                    <span>{view.view === "album" && !query ? t.track || i + 1 : ""}</span>
                    <b>{t.title}</b><span>{t.artist}</span><span>{t.album}</span><small>{t.format}</small><time>{clock(t.duration)}</time>
                  </button>
                </li>
              ))}
              {(library.more ?? 0) > 0 && <li className="dim">und {library.more} weitere. Die Suche oben findet sie.</li>}
            </ol>
          )}
          {query && library?.ok && library.tracks?.length === 0 && <p>Nichts gefunden.</p>}
          {!query && library?.ok && !missing && (library.total ?? 0) > 0 && library.tracks?.length === 0 && <p>Hier ist noch nichts.</p>}
        </div>
      </div>
    </div>
  );
}

/** The small player in the sky under "Reden": there while the MMP-1 has a title. */
export function MiniPlayer({ api, preview = false, onOpen, onShown }: { api: LocalApi; preview?: boolean; onOpen: () => void; onShown?: (shown: boolean) => void }) {
  const { player, act } = usePlayer(api, true, preview);
  const shown = player.running && Boolean(player.title);
  useEffect(() => onShown?.(shown), [shown, onShown]);
  if (!shown) return null;
  const playing = player.state === "playing";
  return (
    <section className="osone-device osone-mini" aria-label="MMP-1">
      <button type="button" className="osone-mini-face" title="Musik öffnen" onClick={onOpen}><Lcd content={display(player, true)} /></button>
      <div>
        <DeviceKey icon={playing ? ICONS.pause : ICONS.play} label={playing ? "Pause" : "Wiedergabe"} main onClick={() => void act("mmp1", { action: "toggle" })} />
        <DeviceKey icon={ICONS.next} label="Nächster Titel" onClick={() => void act("mmp1", { action: "next" })} />
      </div>
    </section>
  );
}

const PREVIEW_PLAYER: PlayerState = { ...QUIET, running: true, state: "playing", title: "Nachtzug nach Süden", artist: "Mara Linden", album: "Nachtzug", track: 2, total: 5, position: 48, length: 233, format: "96 kHz · 24 bit · FLAC", bit_perfect: true };
const PREVIEW_LIBRARY: Library = {
  ok: true, installed: true, total: 214, playlists: ["Abends", "Autofahrt"],
  albums: ["Nachtzug|Mara Linden", "Warme Röhren|Kassettenkind", "Halbe Stille|Duo Nordlicht", "Kupferdraht|Elektro Beier", "Sechs Uhr Süd|Trio Tamburin", "Bandsalat|Kassettenkind", "Tiefe See|Hanno Meer", "Papierflieger|Lina Koss", "Orangenbaum|Mara Linden", "Zweite Etage|Hinterhof Quartett", "Langer Sommer|Lina Koss", "Mondfähre|Hanno Meer"].map((t) => {
    const [album = "", artist = ""] = t.split("|");
    return { key: t, album, artist, year: "2024", cover: "", count: 5 };
  }),
};
