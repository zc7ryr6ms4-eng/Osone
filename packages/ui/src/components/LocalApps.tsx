import { gainOf, readVolume } from "../volume";
import { PageHead } from "./PageHead";
import { type Reminder, ReminderNote, sampleReminders } from "./Reminders";
import { DiaryPhoto, type DiaryLookback, SAMPLE_LOOKBACK } from "./Diary";
import { type CSSProperties, type FormEvent, type HTMLAttributes, type ReactNode, createElement, useCallback, useEffect, useRef, useState } from "react";

/** Talks to /osone/local/<path> on the orchestrator; null when it cannot be reached. */
export type LocalApi = (method: string, path: string, body?: unknown) => Promise<Record<string, unknown> | null>;

interface MailState { configured: boolean; host: string; port: number; user: string }
interface MailItem { from: string; subject: string; date: string; unread: boolean }
interface CalendarItem { title: string; start: string; end: string; all_day: boolean; location: string }
interface MusicState { installed: boolean; running: boolean; state: string; title: string; artist: string; message?: string; ok?: boolean }
interface NewsItem { title: string; summary: string; link: string; published: string }
interface Overview {
  mail: MailState;
  calendar: { available: boolean; sources: number; app_installed?: boolean };
  music: MusicState;
  news: { source: string };
  spotify: { installed: boolean };
  checks?: { mail_last: number | null; mail_every_minutes: number; calendar_last: number | null; calendar_every_hours: number };
}

/** Sample state for the layout pictures (`#preview=connectors`); nothing is fetched then. */
const SAMPLE: { overview: Overview; inbox: MailItem[]; calendar: CalendarItem[]; news: NewsItem[] } = {
  overview: {
    mail: { configured: true, host: "imap.beispiel.de", port: 993, user: "ich@beispiel.de" },
    calendar: { available: true, sources: 2 },
    music: { installed: true, running: true, state: "playing", title: "Abendlicht", artist: "Die Band" },
    news: { source: "n-tv.de" },
    spotify: { installed: true },
  },
  inbox: [
    { from: "Anna", subject: "Bilder vom Wochenende", date: "2026-12-02T18:20:00+01:00", unread: true },
    { from: "Stadtwerke", subject: "Ihre Abrechnung", date: "2026-12-01T09:05:00+01:00", unread: false },
  ],
  calendar: [
    { title: "Zahnarzt", start: "2026-12-03T09:30:00+01:00", end: "2026-12-03T10:00:00+01:00", all_day: false, location: "Bergheim" },
    { title: "Geburtstag Anna", start: "2026-12-04T00:00:00+01:00", end: "2026-12-05T00:00:00+01:00", all_day: true, location: "" },
  ],
  news: [
    { title: "Erster Schnee im Rheinland", summary: "In der Nacht fallen bis zu fünf Zentimeter.", link: "https://www.n-tv.de/", published: "" },
    { title: "Bahn stellt Winterfahrplan vor", summary: "Mehr Verbindungen zwischen Köln und Berlin.", link: "https://www.n-tv.de/", published: "" },
  ],
};

const dayFmt = new Intl.DateTimeFormat("de-DE", { weekday: "short", day: "numeric", month: "short" });
const timeFmt = new Intl.DateTimeFormat("de-DE", { hour: "2-digit", minute: "2-digit" });

function when(iso: string, allDay = false): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return allDay ? `${dayFmt.format(d)} · ganztägig` : `${dayFmt.format(d)} · ${timeFmt.format(d)} Uhr`;
}

type AppIcon = "mail" | "calendar" | "news" | "music" | "browser";

/** Small symbols for the apps, drawn for OSone: one line weight, round ends, paper on coral. */
function AppSymbol({ kind }: { kind: AppIcon }) {
  const shapes: Record<AppIcon, ReactNode> = {
    mail: (
      <>
        <rect x="3.5" y="6" width="17" height="12" rx="2.5" />
        <path d="M4.5 8l7.5 5.5L19.5 8" />
      </>
    ),
    calendar: (
      <>
        <rect x="4" y="5.5" width="16" height="14" rx="2.5" />
        <path d="M4 10h16M8.5 3.500v4M15.5 3.500v4" />
        <circle cx="12" cy="14.7" r="1.3" fill="currentColor" stroke="none" />
      </>
    ),
    news: (
      <>
        <path d="M5 5h11v13.500a1.5 1.5 0 0 0 3 0V9h-3" />
        <path d="M5 5v12.500A2.5 2.5 0 0 0 7.5 20h10" />
        <path d="M8 9h5M8 12.500h5M8 16h3" />
      </>
    ),
    music: (
      <>
        <path d="M9.5 17.5V6.5l9-2v11" />
        <circle cx="7.2" cy="17.5" r="2.3" />
        <circle cx="16.2" cy="15.5" r="2.3" />
      </>
    ),
    browser: (
      <>
        <circle cx="12" cy="12" r="8.5" />
        <path d="M3.5 12h17M12 3.500c2.6 2.6 2.6 14.4 0 17M12 3.500c-2.6 2.6-2.6 14.4 0 17" />
      </>
    ),
  };
  return (
    <span className="osone-app-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
        {shapes[kind]}
      </svg>
    </span>
  );
}

function Card({ title, sub, icon, children }: { title: string; sub: string; icon: AppIcon; children: ReactNode }) {
  return (
    <section className="osone-app-card">
      <header>
        <AppSymbol kind={icon} />
        <strong>{title}</strong>
        <span>{sub}</span>
      </header>
      {children}
    </section>
  );
}

/**
 * Apps: what One can use on this computer. Mail (read-only), the Ubuntu calendar, music in Spotify,
 * news from n-tv.de, and a browser. Online only on a tap here or after a spoken yes.
 */
export function AppsSurface({
  api,
  onOpenBrowser,
  onBack,
  preview = false,
}: {
  api: LocalApi;
  onOpenBrowser: (target: string) => void;
  onBack: () => void;
  preview?: boolean;
}) {
  const [overview, setOverview] = useState<Overview | null>(preview ? SAMPLE.overview : null);
  const [unreachable, setUnreachable] = useState(false);
  const [inbox, setInbox] = useState<MailItem[] | null>(preview ? SAMPLE.inbox : null);
  const [calendar, setCalendar] = useState<CalendarItem[] | null>(preview ? SAMPLE.calendar : null);
  const [news, setNews] = useState<NewsItem[] | null>(preview ? SAMPLE.news : null);
  const [note, setNote] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState("");
  const [login, setLogin] = useState({ user: "", password: "", host: "", port: "993" });
  const [address, setAddress] = useState("");

  const say = (key: string, text: string) => setNote((n) => ({ ...n, [key]: text }));

  const refresh = useCallback(async () => {
    if (preview) return;
    const o = (await api("GET", "status")) as Overview | null;
    setUnreachable(o === null);
    if (o) setOverview(o);
  }, [api, preview]);

  const loadCalendar = useCallback(async () => {
    if (preview) return;
    const r = await api("GET", "calendar?days=7");
    if (r) setCalendar((r.items as CalendarItem[]) ?? []);
  }, [api, preview]);

  useEffect(() => {
    void refresh();
    void loadCalendar(); // stored on this computer, so it can be shown right away
    const t = window.setInterval(() => void refresh(), 5000);
    return () => window.clearInterval(t);
  }, [refresh, loadCalendar]);

  // The programs on this computer are read anew each time OSone starts and each time this tab opens.
  const [programs, setPrograms] = useState<InstalledApp[]>(preview ? SAMPLE_INSTALLED : []);
  const [programNote, setProgramNote] = useState("");
  useEffect(() => {
    if (preview) return;
    void api("GET", "programs").then((r) => {
      if (r?.ok) setPrograms((r.items as InstalledApp[]) ?? []);
    });
  }, [api, preview]);

  const run = async (key: string, fn: () => Promise<void>) => {
    if (preview) return;
    setBusy(key);
    try {
      await fn();
    } finally {
      setBusy("");
    }
  };

  const signIn = (e: FormEvent) => {
    e.preventDefault();
    void run("mail", async () => {
      say("mail", "Anmeldung wird geprüft …");
      const r = await api("PUT", "mail", { user: login.user, password: login.password, host: login.host, port: Number(login.port) || 993 });
      say("mail", r ? String(r.message ?? "") : "OSone antwortet gerade nicht.");
      if (r?.ok) setLogin((l) => ({ ...l, password: "" }));
      await refresh();
    });
  };

  const loadInbox = () =>
    run("inbox", async () => {
      const r = await api("GET", "mail/inbox?limit=8");
      if (!r) return say("mail", "OSone antwortet gerade nicht.");
      setInbox(r.ok ? ((r.items as MailItem[]) ?? []) : null);
      say("mail", r.ok ? `${Number(r.unread ?? 0)} ungelesen` : String(r.message ?? ""));
    });

  const signOut = () =>
    run("mail", async () => {
      await api("DELETE", "mail");
      setInbox(null);
      say("mail", "Abgemeldet. Die Zugangsdaten sind gelöscht.");
      await refresh();
    });

  const music = (action: string) =>
    run(`music-${action}`, async () => {
      const r = (await api("POST", "music", { action })) as (MusicState & { message?: string }) | null;
      say("music", r ? String(r.message ?? "") : "OSone antwortet gerade nicht.");
      if (r) setOverview((o) => (o ? { ...o, music: r } : o));
    });

  const loadNews = () =>
    run("news", async () => {
      const r = await api("GET", "news?limit=8");
      if (!r) return say("news", "OSone antwortet gerade nicht.");
      setNews(r.ok ? ((r.items as NewsItem[]) ?? []) : null);
      say("news", r.ok ? "" : String(r.message ?? ""));
    });

  const openCalendar = () =>
    run("calendar", async () => {
      const r = await api("POST", "calendar/open");
      say("calendar", r ? String(r.message ?? "") : "OSone antwortet gerade nicht.");
    });

  const startProgram = (app: InstalledApp) => {
    if (preview) return;
    setProgramNote(`${app.name} wird geöffnet …`);
    void api("POST", "programs/start", { id: app.id }).then((r) => setProgramNote(r ? String(r.message ?? "") : "OSone antwortet gerade nicht."));
  };

  const mail = overview?.mail;
  const player = overview?.music;
  const playing = player ? [player.artist, player.title].filter(Boolean).join(" – ") : "";

  return (
    <div className="osone-sheet osone-apps">
      <PageHead title="Apps" sub="Was One auf diesem Rechner erreicht, und alle Programme nach Gruppen.">
        <button type="button" className="osone-pill" onClick={onBack}>
          Zurück zum Gespräch
        </button>
      </PageHead>

      <div className="osone-apps-grid osone-scroll">
        <Card title="E-Mail" icon="mail" sub="Dein Postfach · nur lesen">
          {mail?.configured ? (
            <>
              <p>
                Angemeldet als <b>{mail.user}</b> ({mail.host})
              </p>
              <div className="osone-app-row">
                <button type="button" className="osone-pill-ink primary" disabled={busy === "inbox"} onClick={() => void loadInbox()}>
                  Posteingang abrufen
                </button>
                <button type="button" className="osone-pill-ink" onClick={() => void signOut()}>
                  Abmelden
                </button>
              </div>
              {inbox && (
                <ul className="osone-app-list">
                  {inbox.length === 0 && <li>Der Posteingang ist leer.</li>}
                  {inbox.map((m, i) => (
                    <li key={`${m.date}-${i}`} className={m.unread ? "unread" : ""}>
                      <b>{m.from}</b> {m.subject}
                      <small>{when(m.date)}</small>
                    </li>
                  ))}
                </ul>
              )}
            </>
          ) : (
            <form className="osone-app-form" onSubmit={signIn}>
              <input type="email" required placeholder="E-Mail-Adresse" autoComplete="username" value={login.user} onChange={(e) => setLogin({ ...login, user: e.target.value })} onBlur={() => {
                // 4.1.0: the server is found from the address, unless one was entered.
                if (preview || login.host || !login.user.includes("@")) return;
                void api("GET", `me/mail-server?address=${encodeURIComponent(login.user)}`).then((r) => r?.ok && setLogin((l) => (l.host ? l : { ...l, host: String(r.host), port: String(r.port) })));
              }} />
              <input type="password" required placeholder="Passwort" autoComplete="current-password" value={login.password} onChange={(e) => setLogin({ ...login, password: e.target.value })} />
              <div className="osone-app-row">
                <input aria-label="IMAP-Server" placeholder="Server, z. B. imap.anbieter.de" value={login.host} onChange={(e) => setLogin({ ...login, host: e.target.value })} />
                <input aria-label="Port" style={{ width: 70 }} value={login.port} onChange={(e) => setLogin({ ...login, port: e.target.value })} />
              </div>
              <button type="submit" className="osone-pill-ink primary" disabled={busy === "mail"}>
                Anmelden
              </button>
            </form>
          )}
          <small className="osone-app-note">{note.mail || "IMAP-Anmeldung wie im Mailprogramm. OSone liest nur: nichts wird gesendet, verschoben oder gelöscht."}</small>
          {mail?.configured && (
            <small className="osone-app-note">
              Neue E-Mails werden alle {overview?.checks?.mail_every_minutes ?? 30} Minuten geprüft
              {overview?.checks?.mail_last ? ` · zuletzt ${timeFmt.format(new Date(overview.checks.mail_last * 1000))} Uhr` : ""}.
            </small>
          )}
        </Card>

        <Card title="Kalender" icon="calendar" sub="Ubuntu-Kalender · nächste 7 Tage">
          {calendar && calendar.length > 0 ? (
            <ul className="osone-app-list">
              {calendar.slice(0, 8).map((ev, i) => (
                <li key={`${ev.start}-${i}`}>
                  <b>{ev.title}</b> {ev.location}
                  <small>{when(ev.start, ev.all_day)}</small>
                </li>
              ))}
            </ul>
          ) : (
            <p>{overview && !overview.calendar.available ? "Im Ubuntu-Kalender ist auf diesem Rechner noch nichts gespeichert." : "Keine Termine in den nächsten 7 Tagen."}</p>
          )}
          <div className="osone-app-row">
            <button type="button" className="osone-pill-ink primary" disabled={busy === "calendar"} onClick={() => void openCalendar()}>
              Kalender öffnen
            </button>
            <button type="button" className="osone-pill-ink" onClick={() => void loadCalendar()}>
              Aktualisieren
            </button>
          </div>
          <small className="osone-app-note">
            Wird beim Start und alle {overview?.checks?.calendar_every_hours ?? 4} Stunden geprüft
            {overview?.checks?.calendar_last ? ` · zuletzt ${timeFmt.format(new Date(overview.checks.calendar_last * 1000))} Uhr` : ""}.
          </small>
          <small className="osone-app-note">{note.calendar || "Liest, was die App „Kalender“ gespeichert hat, auch von dort eingebundenen Online-Konten. Nur lesen."}</small>
        </Card>

        <Card title="Nachrichten" icon="news" sub="n-tv.de">
          <div className="osone-app-row">
            <button type="button" className="osone-pill-ink primary" disabled={busy === "news"} onClick={() => void loadNews()}>
              Schlagzeilen abrufen
            </button>
          </div>
          {news && (
            <ul className="osone-app-list">
              {news.slice(0, 6).map((n, i) => (
                <li key={`${n.link}-${i}`}>
                  <button type="button" className="osone-app-link" onClick={() => n.link && onOpenBrowser(n.link)}>
                    {n.title}
                  </button>
                  <small>{n.summary}</small>
                </li>
              ))}
            </ul>
          )}
          <small className="osone-app-note">{note.news || "Per Sprache: „Lies mir die Nachrichten vor“."}</small>
        </Card>

        <Card title="Spotify" icon="music" sub="Musik · App auf diesem Rechner">
          <p>
            {!player?.installed && !player?.running
              ? "Spotify ist auf diesem Rechner nicht installiert."
              : !player.running
                ? "Spotify ist geschlossen."
                : playing || (player.state === "playing" ? "Musik läuft." : "Bereit.")}
            {player?.running && playing ? <small>{player.state === "playing" ? "läuft" : player.state === "paused" ? "pausiert" : "gestoppt"}</small> : null}
          </p>
          <div className="osone-app-row">
            <button type="button" className="osone-pill-ink" aria-label="Vorheriges Stück" onClick={() => void music("previous")}>
              ⏮
            </button>
            <button type="button" className="osone-pill-ink primary" aria-label="Wiedergabe oder Pause" onClick={() => void music("toggle")}>
              {player?.state === "playing" ? "Pause" : "Abspielen"}
            </button>
            <button type="button" className="osone-pill-ink" aria-label="Nächstes Stück" onClick={() => void music("next")}>
              ⏭
            </button>
            <button type="button" className="osone-pill-ink" onClick={() => void music("open")}>
              Spotify öffnen
            </button>
          </div>
          <small className="osone-app-note">{note.music || "Steuert die Spotify-App. Per Sprache: „Spiel Musik“, „Nächstes Lied“, „Musik aus“, „Öffne Spotify“."}</small>
        </Card>

        <Card title="Browser" icon="browser" sub="Internet in OSone anzeigen">
          <form
            className="osone-app-form"
            onSubmit={(e) => {
              e.preventDefault();
              if (address.trim()) onOpenBrowser(address.trim());
            }}
          >
            <input placeholder="Adresse oder Suchbegriff" value={address} onChange={(e) => setAddress(e.target.value)} />
            <button type="submit" className="osone-pill-ink primary">
              Anzeigen
            </button>
          </form>
          <small className="osone-app-note">Per Sprache: „Such im Internet nach …“ oder „Öffne n-tv.de“. One sucht und sagt dir das Ergebnis.</small>
        </Card>
        {programs.length > 0 && <InstalledApps apps={programs} note={programNote} onStart={startProgram} />}
      </div>

      <div className="osone-apps-foot">
        {unreachable ? "OSone antwortet gerade nicht." : "Online geht OSone nur auf deinen Klick hier oder nach deinem gesprochenen Ja."}
      </div>
    </div>
  );
}

/* ---- Voice: Jürgen, the only voice since 2.0.1 ---- */

interface VoiceView {
  speak?: boolean;
  chosen: { engine: string; voice: string };
  voices: { engine?: string; id: string; label: string; rate: number; ready?: boolean }[];
}

const SAMPLE_VOICES: VoiceView = {
  speak: true,
  chosen: { engine: "pocket", voice: "juergen" },
  voices: [{ engine: "pocket", id: "juergen", label: "Jürgen", rate: 24000, ready: true }],
};

/** Settings: whether One speaks, and her voice (Jürgen) with its state and a sample to listen to. */
export function VoiceQuality({
  api,
  load,
  preview = false,
}: {
  api: LocalApi;
  load: (path: string) => Promise<string | null>;
  preview?: boolean;
}) {
  const [view, setView] = useState<VoiceView | null>(preview ? SAMPLE_VOICES : null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState("");
  const player = useRef<HTMLAudioElement | null>(null);
  const sampleUrl = useRef("");
  useEffect(
    () => () => {
      player.current?.pause();
      if (sampleUrl.current) URL.revokeObjectURL(sampleUrl.current);
    },
    [],
  );

  useEffect(() => {
    if (preview) return;
    void api("GET", "voice").then((r) => {
      if (r?.ok) setView(r as unknown as VoiceView);
    });
  }, [api, preview]);

  if (!view) return null;
  const kHz = (rate: number) => `${String(rate / 1000).replace(".", ",")} kHz`;
  const rows = (view.voices ?? [])
    .filter((v) => v.engine === "pocket")
    .map((v) => ({ engine: "pocket", id: v.id, label: `${v.label} · Pocket TTS`, rate: v.rate, ready: v.ready === true }));
  const missing = rows.length === 0 || rows.some((row) => !row.ready);
  const listen = async (key: string) => {
    if (preview) return;
    setBusy(key);
    setNote("");
    const url = await load(`voice/sample?voice=${encodeURIComponent(key)}`);
    setBusy("");
    if (!url) return setNote("Diese Stimme ist gerade nicht bereit.");
    player.current?.pause();
    if (sampleUrl.current) URL.revokeObjectURL(sampleUrl.current); // the sample before this one is not needed any more
    sampleUrl.current = url;
    player.current = new Audio(url);
    player.current.volume = gainOf(readVolume());
    void player.current.play().catch(() => setNote("Die Probe konnte nicht abgespielt werden."));
  };

  return (
    <div className="osone-settings-section osone-voices">
      <div className="osone-settings-label">Sprachausgabe</div>
      <label className="osone-speak-switch">
        <input
          type="checkbox"
          checked={view.speak !== false}
          onChange={(e) => {
            if (preview) return;
            const speak = e.target.checked;
            setView({ ...view, speak }); // shown at once; taken back if it cannot be stored
            void api("PUT", "voice/output", { speak }).then((r) => {
              if (r?.ok) setNote("Gespeichert. Gilt ab dem nächsten Gespräch (Mikro aus und wieder an).");
              else {
                setView((v) => (v ? { ...v, speak: !speak } : v));
                setNote("Konnte nicht gespeichert werden.");
              }
            });
          }}
        />
        One spricht ihre Antworten
      </label>
      <div className="osone-settings-note">Aus: One hört dir über das Mikrofon zu und antwortet als Text im Fenster.</div>
      <div className="osone-settings-label">Stimme von One</div>
      {rows.map((row) => (
        <div className="osone-voice-row" key={row.id}>
          <span className="osone-voice-name">
            {row.label}
            <small>{row.ready ? "bereit" : "nicht bereit"}</small>
          </span>
          <span>{kHz(row.rate)}</span>
          <button type="button" disabled={!row.ready || busy !== ""} onClick={() => void listen(row.engine)}>
            {busy === row.engine ? "lädt …" : "Probe hören"}
          </button>
        </div>
      ))}
      {missing && (
        <div className="osone-settings-note">
          Jürgens Stimme antwortet gerade nicht. One startet sie beim nächsten Gespräch neu; bis dahin antwortet sie als Text. Fehlt sie ganz,
          lädt die Einrichtung von OSone sie neu (rund 1,2 GB).
        </div>
      )}
      {note && <div className="osone-settings-note" role="status">{note}</div>}
    </div>
  );
}

/* ---- Programs installed on this computer ---- */

type AppGroup = "mail" | "browser" | "office" | "media" | "graphics" | "dev" | "system" | "tools" | "games";
interface InstalledApp { id: string; name: string; group: AppGroup; new?: boolean }

const GROUP_NAMES: Record<AppGroup, string> = {
  mail: "E-Mail",
  browser: "Browser",
  office: "Office",
  media: "Musik & Video",
  graphics: "Grafik & Photos",
  dev: "Entwicklung",
  system: "System",
  tools: "Zubehör",
  games: "Spiele",
};
const GROUP_ORDER: AppGroup[] = ["mail", "browser", "office", "media", "graphics", "dev", "system", "tools", "games"];

const SAMPLE_INSTALLED: InstalledApp[] = [
  ["Thunderbird", "mail"], ["Evolution", "mail"],
  ["Firefox", "browser"], ["Chromium", "browser"],
  ["Writer", "office"], ["Calc", "office"], ["Impress", "office"], ["Dokumente", "office"], ["Kalender", "office"],
  ["Spotify", "media"], ["Rhythmbox", "media"], ["Videos", "media"], ["VLC", "media"],
  ["GIMP", "graphics"], ["Inkscape", "graphics"], ["Darktable", "graphics"], ["Bildbetrachter", "graphics"],
  ["Terminal", "dev"], ["Code", "dev"],
  ["Dateien", "system"], ["Einstellungen", "system"], ["Systemüberwachung", "system"], ["Software", "system"], ["Laufwerke", "system"],
  ["Taschenrechner", "tools"], ["Texteditor", "tools"], ["Uhren", "tools"], ["Bildschirmfoto", "tools"],
  ["Mahjongg", "games"], ["Minen", "games"],
].map(([name, group]) => ({ id: String(name), name: String(name), group: group as AppGroup, new: name === "Darktable" }));

/** Own drawings, one per group. */
function GroupSymbol({ group, size = 24 }: { group: AppGroup; size?: number }) {
  const shapes: Record<AppGroup, ReactNode> = {
    mail: (<><rect x="3.5" y="6" width="17" height="12" rx="2.5" /><path d="M4.5 8l7.5 5.5L19.5 8" /></>),
    browser: (<><circle cx="12" cy="12" r="8.5" /><path d="M3.5 12h17M12 3.5c2.6 2.6 2.6 14.4 0 17M12 3.5c-2.6 2.6-2.6 14.4 0 17" /></>),
    office: (<><path d="M7 3.5h7l4 4v13H7z" /><path d="M14 3.5v4h4M9.5 12h6M9.5 15.5h6" /></>),
    media: (<><path d="M9.5 17.5V6.5l9-2v11" /><circle cx="7.2" cy="17.5" r="2.3" /><circle cx="16.2" cy="15.5" r="2.3" /></>),
    graphics: (<><rect x="3.5" y="5" width="17" height="14" rx="2.5" /><circle cx="9" cy="10" r="1.6" /><path d="M4.5 17l5-4.5 3.5 3 3-2.5 3.5 3.5" /></>),
    dev: (<><rect x="3.5" y="5" width="17" height="14" rx="2.5" /><path d="M7.5 10l3 2.5-3 2.5M12.5 15.5h4" /></>),
    system: (<><circle cx="12" cy="12" r="3" /><path d="M12 3.5v3M12 17.5v3M3.5 12h3M17.500 12h3M6 6l2.1 2.1M15.9 15.9L18 18M18 6l-2.1 2.1M8.1 15.9L6 18" /></>),
    tools: (<><rect x="5.5" y="3.5" width="13" height="17" rx="2.5" /><path d="M8.5 7.5h7M8.500 12h1M11.5 12h1M14.5 12h1M8.500 16h1M11.5 16h1M14.5 16h1" /></>),
    games: (<><rect x="4" y="4" width="16" height="16" rx="3.5" /><circle cx="9" cy="9" r="1" fill="currentColor" /><circle cx="15" cy="15" r="1" fill="currentColor" /><circle cx="12" cy="12" r="1" fill="currentColor" /></>),
  };
  return (
    <svg viewBox="0 0 24 24" width={size} height={size} fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {shapes[group]}
    </svg>
  );
}

/** All programs on this computer, sorted by group. The symbol is the start button. */
function InstalledApps({ apps, note, onStart }: { apps: InstalledApp[]; note: string; onStart: (app: InstalledApp) => void }) {
  const groups = GROUP_ORDER.map((g) => ({ g, items: apps.filter((a) => a.group === g) })).filter((x) => x.items.length);
  return (
    <section className="osone-installed">
      <div className="osone-installed-rule">
        <span>Programme auf diesem Rechner</span>
      </div>
      {note && (
        <div className="osone-installed-note" role="status">
          {note}
        </div>
      )}
      <div className="osone-installed-groups">
        {groups.map(({ g, items }) => (
          <div className="osone-installed-group" key={g}>
            <h3>
              <GroupSymbol group={g} size={16} />
              {GROUP_NAMES[g]}
            </h3>
            <div className="osone-installed-tiles">
              {items.map((a) => (
                <button type="button" key={a.id} className="osone-installed-tile" title={`${a.name} starten`} onClick={() => onStart(a)}>
                  <span className="osone-installed-badge">
                    <GroupSymbol group={a.group} size={26} />
                    {a.new && <i>neu</i>}
                  </span>
                  <span className="osone-installed-name">{a.name}</span>
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}

/** Turns what was typed into an address: a web address as it is, anything else a web search. */
export function browserAddress(input: string): string {
  const text = input.trim();
  if (/^https?:\/\//i.test(text)) return text;
  if (/^[\w.-]+\.[a-z]{2,}(\/\S*)?$/i.test(text)) return `https://${text}`;
  return `https://duckduckgo.com/?q=${encodeURIComponent(text)}`;
}

interface WebviewElement extends HTMLElement {
  src: string;
  goBack(): void;
  goForward(): void;
  reload(): void;
  getURL(): string;
}

/**
 * The browser inside OSone, so One can put a page or search results on screen.
 * In the desktop app this is a separate, locked-down web view; in a plain browser tab a frame.
 */
export function BrowserPanel({ url, onNavigate, onClose }: { url: string; onNavigate: (url: string) => void; onClose: () => void }) {
  const [address, setAddress] = useState(url);
  const view = useRef<WebviewElement | null>(null);
  const desktop = typeof (window as unknown as { osone?: unknown }).osone !== "undefined";

  useEffect(() => setAddress(url), [url]);

  useEffect(() => {
    const el = view.current;
    if (!el || !desktop) return;
    const onMove = () => setAddress(el.getURL());
    let loading = false;
    const count = (on: boolean) => {
      if (on === loading) return;
      loading = on;
      window.dispatchEvent(new CustomEvent("osone-online", { detail: on ? 1 : -1 }));
    };
    const onStart = () => count(true);
    const onStop = () => count(false);
    el.addEventListener("did-start-loading", onStart);
    el.addEventListener("did-stop-loading", onStop);
    el.addEventListener("did-navigate", onMove);
    el.addEventListener("did-navigate-in-page", onMove);
    return () => {
      count(false);
      el.removeEventListener("did-start-loading", onStart);
      el.removeEventListener("did-stop-loading", onStop);
      el.removeEventListener("did-navigate", onMove);
      el.removeEventListener("did-navigate-in-page", onMove);
    };
  }, [desktop]);

  return (
    <div className="osone-sheet osone-flat osone-browser" role="dialog" aria-label="Browser">
      <form
        className="osone-browser-bar"
        onSubmit={(e) => {
          e.preventDefault();
          if (address.trim()) onNavigate(browserAddress(address));
        }}
      >
        {desktop && (
          <>
            <button type="button" aria-label="Zurück" onClick={() => view.current?.goBack()}>
              ←
            </button>
            <button type="button" aria-label="Vor" onClick={() => view.current?.goForward()}>
              →
            </button>
            <button type="button" aria-label="Neu laden" onClick={() => view.current?.reload()}>
              ↻
            </button>
          </>
        )}
        <input aria-label="Adresse" value={address} onChange={(e) => setAddress(e.target.value)} spellCheck={false} />
        <button type="submit">Los</button>
        <button type="button" onClick={() => window.open(address, "_blank", "noopener")}>
          In Firefox öffnen
        </button>
        <button type="button" onClick={onClose}>
          Schließen
        </button>
      </form>
      {desktop ? (
        // Electron's <webview>: its own process and storage, locked down by the desktop app.
        createElement("webview", {
          ref: view,
          src: url,
          partition: "persist:osone-browser",
          className: "osone-browser-view",
        } as HTMLAttributes<HTMLElement>)
      ) : (
        <iframe title="Browser" src={url} className="osone-browser-view" sandbox="allow-scripts allow-same-origin allow-forms" />
      )}
    </div>
  );
}

const longDay = new Intl.DateTimeFormat("de-DE", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
const SAMPLE_DAY: CalendarItem[] = [
  { title: "Geburtstag in der Familie", start: "2026-12-03T00:00:00", end: "2026-12-04T00:00:00", all_day: true, location: "" },
  { title: "Zahnarzt", start: "2026-12-03T09:30:00", end: "2026-12-03T10:15:00", all_day: false, location: "Bergheim" },
  { title: "Mittagessen", start: "2026-12-03T12:30:00", end: "2026-12-03T13:30:00", all_day: false, location: "" },
  { title: "Konzert", start: "2026-12-03T20:00:00", end: "2026-12-03T22:30:00", all_day: false, location: "Köln" },
  { title: "Werkstatt", start: "2026-12-04T08:00:00", end: "2026-12-04T09:00:00", all_day: false, location: "" },
  { title: "Kino", start: "2026-12-05T20:15:00", end: "2026-12-05T22:30:00", all_day: false, location: "Köln" },
  { title: "Besuch bei den Eltern", start: "2026-12-06T00:00:00", end: "2026-12-07T00:00:00", all_day: true, location: "" },
  { title: "Teamrunde", start: "2026-12-07T10:00:00", end: "2026-12-07T11:00:00", all_day: false, location: "" },
  { title: "Sport", start: "2026-12-07T18:30:00", end: "2026-12-07T20:00:00", all_day: false, location: "" },
  { title: "Steuerberater", start: "2026-12-09T14:00:00", end: "2026-12-09T15:00:00", all_day: false, location: "Bergheim" },
];

interface BriefEvent { title: string; start: string; end: string; all_day: boolean; location: string; past: boolean }
interface BriefDay { word: string; min: string | null; max: string | null; rain_chance: number | null }
interface Briefing {
  ok: boolean;
  at: string;
  spoken: string;
  ask_press: boolean;
  calendar: { available: boolean; today: BriefEvent[]; items: CalendarItem[] };
  mail: { ok: boolean; message: string; unread: number; items: { from: string; subject: string; unread: boolean }[] };
  weather: { ok: boolean; message?: string; place?: string; temperature?: string | null; word?: string; today?: BriefDay | null; tomorrow?: BriefDay | null };
  press: { ok: boolean; source: string; items: { title: string; link: string }[] };
}
const shortDay = new Intl.DateTimeFormat("de-DE", { weekday: "short" });
const SAMPLE_BRIEFING: Briefing = {
  ok: true,
  at: "2026-12-03T11:10",
  spoken:
    "Guten Tag. Heute hast du 4 Termine. Als Nächstes um 12:30 Uhr: Mittagessen. In der Post sind 3 ungelesene Nachrichten. In Bergheim sind es 4 Grad, bedeckt. Heute werden es höchstens 6 Grad, es kann regnen. Soll ich dir noch die Schlagzeilen vorlesen?",
  ask_press: true,
  calendar: {
    available: true,
    today: [
      { title: "Geburtstag in der Familie", start: "2026-12-03T00:00:00", end: "2026-12-04T00:00:00", all_day: true, location: "", past: false },
      { title: "Zahnarzt", start: "2026-12-03T09:30:00", end: "2026-12-03T10:15:00", all_day: false, location: "Bergheim", past: true },
      { title: "Mittagessen", start: "2026-12-03T12:30:00", end: "2026-12-03T13:30:00", all_day: false, location: "", past: false },
      { title: "Konzert", start: "2026-12-03T20:00:00", end: "2026-12-03T22:30:00", all_day: false, location: "Köln", past: false },
    ],
    items: SAMPLE_DAY,
  },
  mail: {
    ok: true,
    message: "",
    unread: 3,
    items: [
      { from: "Stadtwerke", subject: "Ihre Jahresabrechnung", unread: true },
      { from: "Sportverein", subject: "Trainingszeiten im Januar", unread: true },
      { from: "Buchhandlung", subject: "Ihre Bestellung liegt bereit", unread: true },
    ],
  },
  weather: { ok: true, place: "Bergheim", temperature: "4", word: "bedeckt", today: { word: "Regen", min: "2", max: "6", rain_chance: 45 }, tomorrow: { word: "klar", min: "0", max: "5", rain_chance: 5 } },
  press: { ok: true, source: "Beispielquelle", items: [{ title: "Erste Schlagzeile der Quelle", link: "" }, { title: "Zweite Schlagzeile der Quelle", link: "" }, { title: "Dritte Schlagzeile der Quelle", link: "" }] },
};

function rainWords(chance: number | null | undefined): string {
  if (chance === null || chance === undefined) return "";
  return chance >= 60 ? "mit Regen ist zu rechnen" : chance >= 30 ? "es kann regnen" : "es bleibt wohl trocken";
}

/**
 * "Dein Tag" (2.6.0): a board with notes. Today's appointments, the unread mail, the week, the weather and the
 * first headlines, and below what One says when asked "Was liegt an?". Everything is read only; the sentences
 * come finished from OSone (no model writes them), so the board shows exactly what One says.
 */
export function DayView({
  api,
  load,
  onBack,
  onReadAloud,
  onOpenDiary,
  reminders,
  preview = false,
}: {
  api: LocalApi;
  /** Loads a picture of the photo folder (for the note that looks back into the diary). */
  load?: (path: string) => Promise<string | null>;
  onBack: () => void;
  /** Opens "Dein Tagebuch" at a day (the note "Heute vor einem Jahr"). */
  onOpenDiary?: (date: string) => void;
  reminders: Reminder[];
  /** Asks One to say the overview; undefined while no conversation is running. */
  onReadAloud?: () => void;
  preview?: boolean;
}) {
  const [brief, setBrief] = useState<Briefing | null>(preview ? SAMPLE_BRIEFING : null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [now, setNow] = useState(() => (preview ? new Date("2026-12-03T11:10:00") : new Date()));
  const [opened, setOpened] = useState("");
  // 2.7.0: the diary entry of a year, a month or a week ago, when there is one.
  const [past, setPast] = useState<DiaryLookback | null>(preview ? SAMPLE_LOOKBACK : null);

  const [samples] = useState(sampleReminders);

  const refresh = useCallback(
    async (fresh = false) => {
      if (preview) return;
      setBusy(true);
      const [r, back] = await Promise.all([api("GET", fresh ? "briefing?refresh=1" : "briefing"), api("GET", "diary/lookback")]);
      setBusy(false);
      setFailed(!r || !r.ok);
      if (r && r.ok) setBrief(r as unknown as Briefing);
      if (back && back.ok) setPast((back.note as DiaryLookback | null) ?? null);
    },
    [api, preview],
  );

  useEffect(() => {
    void refresh();
    if (preview) return;
    const reload = window.setInterval(() => void refresh(), 5 * 60_000);
    const tick = window.setInterval(() => setNow(new Date()), 60_000);
    return () => {
      window.clearInterval(reload);
      window.clearInterval(tick);
    };
  }, [refresh, preview]);

  const openCalendar = async () => {
    if (preview) return;
    const r = await api("POST", "calendar/open");
    setOpened(r ? String(r.message ?? "") : "OSone antwortet gerade nicht.");
  };

  const today = brief?.calendar.today ?? [];
  const shownToday = today.slice(0, 6);
  const midnight = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const dayOffset = (d: Date) => Math.round((new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime() - midnight.getTime()) / 86_400_000);
  // The week: the six days after today, each with what is entered.
  const week = Array.from({ length: 6 }, (_, i) => {
    const date = new Date(midnight.getTime() + (i + 1) * 86_400_000);
    return { date, events: (brief?.calendar.items ?? []).filter((e) => dayOffset(new Date(e.start)) === i + 1) };
  });
  const w = brief?.weather;
  const stand = brief ? timeFmt.format(new Date(brief.at)) : "";

  // The day as a line from morning to evening; it grows when something lies earlier or later.
  const timed = shownToday.filter((e) => !e.all_day).map((e) => ({ ...e, hour: hourOf(e.start) }));
  const allDay = today.filter((e) => e.all_day);
  const from = Math.min(8, ...timed.map((e) => Math.floor(e.hour)));
  const to = Math.max(20, ...timed.map((e) => Math.ceil(e.hour)));
  const at = (hour: number) => 1 + ((hour - from) / (to - from)) * 88;
  const nowHour = now.getHours() + now.getMinutes() / 60;
  // Appointments close to each other stand on stems of different height.
  const lanes: number[] = [];
  const placed = timed.map((e) => {
    const x = at(e.hour);
    let lane = lanes.findIndex((end) => x >= end);
    if (lane < 0) lane = lanes.length;
    lanes[lane] = x + 17;
    return { e, x, lane };
  });
  const next = timed.find((e) => !e.past);
  const ticks = Array.from({ length: Math.floor((to - from) / 2) + 1 }, (_, i) => from + i * 2);

  return (
    <div className="osone-sheet osone-day osone-day-view">
      <PageHead title="Dein Tag" sub={`${longDay.format(now)}${next ? ` · als Nächstes um ${timeFmt.format(new Date(next.start))} Uhr: ${next.title}` : ""}`}>
        <button type="button" className="osone-pill" disabled={busy} onClick={() => void refresh(true)}>
          {busy ? "Lädt …" : "Aktualisieren"}
        </button>
        <button type="button" className="osone-pill" onClick={onBack}>
          Zurück zum Gespräch
        </button>
      </PageHead>

      <div className="osone-board">
        <div className="osone-board-notes osone-scroll">
          <section className="osone-note osone-timeline-box" data-note="termine">
            <div className="osone-note-foot">
              <span>
                {opened ||
                  (brief === null
                    ? "…"
                    : !brief.calendar.available
                      ? "Im Ubuntu-Kalender ist auf diesem Rechner noch nichts gespeichert."
                      : [
                          today.length === 0 ? "Heute frei." : "",
                          allDay.length > 0 ? `Ganztägig: ${allDay.map((e) => e.title).join(", ")}` : "",
                          today.length > shownToday.length ? `und ${today.length - shownToday.length} weitere Termine` : "",
                        ]
                          .filter(Boolean)
                          .join(" · "))}
              </span>
              <button type="button" className="osone-pill-ink" onClick={() => void openCalendar()}>
                Kalender öffnen
              </button>
            </div>
            <div className="osone-timeline" style={{ "--lanes": Math.max(1, lanes.length) } as CSSProperties}>
              <i className="line" />
              {ticks.map((h) => (
                <span key={h} className="tick" style={{ left: `${at(h)}%` }}>
                  {h} Uhr
                </span>
              ))}
              {nowHour >= from && nowHour <= to && <i className="now" style={{ left: `${at(nowHour)}%` }} title="Jetzt" />}
              {placed.map(({ e, x, lane }, i) => (
                <div key={`${e.start}-${i}`} className="event" data-past={e.past} style={{ left: `${x}%`, "--lane": lane } as CSSProperties}>
                  <b>{timeFmt.format(new Date(e.start))}</b>
                  <em>{e.title}</em>
                  <small>
                    bis {timeFmt.format(new Date(e.end))} Uhr{e.location ? ` · ${e.location}` : ""}
                  </small>
                </div>
              ))}
            </div>
          </section>
          <div className="osone-day-cols">
            <ReminderNote items={preview ? samples : reminders} api={api} preview={preview} />
            <section className="osone-note" data-note="post">
              <div className="osone-note-label">Post</div>
              {brief === null ? (
                <div className="osone-note-big">…</div>
              ) : !brief.mail.ok ? (
                <>
                  <div className="osone-note-big">Nicht gelesen</div>
                  <div className="dim">{brief.mail.message}</div>
                </>
              ) : (
                <>
                  <div className="osone-note-big">{brief.mail.unread === 0 ? "Nichts Neues" : brief.mail.unread === 1 ? "1 neue" : `${brief.mail.unread} neue`}</div>
                  {brief.mail.items.map((m, i) => (
                    <div key={`${m.from}-${i}`} className="osone-note-line">
                      {m.from} · {m.subject}
                    </div>
                  ))}
                </>
              )}
            </section>
            <section className="osone-note" data-note="wetter">
              <div className="osone-note-label">Wetter{w?.ok && w.place ? ` · ${w.place}` : ""}</div>
              {brief === null || !w ? (
                <div className="osone-note-big">…</div>
              ) : !w.ok ? (
                <>
                  <div className="osone-note-big">Nicht abgerufen</div>
                  <div className="dim">{w.message}</div>
                </>
              ) : (
                <>
                  <div className="osone-note-big">
                    {w.temperature} Grad{w.word ? `, ${w.word}` : ""}
                  </div>
                  {w.today?.max != null && (
                    <div>
                      Heute höchstens {w.today.max} Grad{rainWords(w.today.rain_chance) ? `, ${rainWords(w.today.rain_chance)}` : ""}.
                    </div>
                  )}
                  {w.tomorrow?.max != null && (
                    <div className="dim">
                      Morgen: {w.tomorrow.max} Grad{w.tomorrow.word ? `, ${w.tomorrow.word}` : ""}
                    </div>
                  )}
                </>
              )}
            </section>
            <section className="osone-note" data-note="woche">
              <div className="osone-note-label">Die Woche</div>
              {week.map(({ date, events }) => (
                <div key={date.toISOString()} className="osone-note-row">
                  <i>{shortDay.format(date)}</i>
                  <span>
                    {events.length === 0
                      ? "frei"
                      : `${events[0].all_day ? "ganztägig" : `${timeFmt.format(new Date(events[0].start))} Uhr`} · ${events[0].title}${events.length > 1 ? ` und ${events.length - 1} mehr` : ""}`}
                  </span>
                </div>
              ))}
            </section>
            <section className="osone-note" data-note="presse">
              <div className="osone-note-label">Presse{brief?.press.ok ? ` · ${brief.press.source}` : ""}</div>
              {brief === null ? (
                <div className="osone-note-big">…</div>
              ) : !brief.press.ok ? (
                <div className="dim">Keine Schlagzeilen geladen. Die Quellen stehen in den Einstellungen unter Presse.</div>
              ) : (
                <>
                  {brief.press.items.map((n, i) => (
                    <div key={`${n.title}-${i}`} className="osone-note-row">
                      <i className="num">{i + 1}</i>
                      <span>{n.title}</span>
                    </div>
                  ))}
                  <div className="dim">One liest sie auf Nachfrage vor.</div>
                </>
              )}
            </section>
            {past && (
              <button type="button" className="osone-note osone-note-past" data-note="rueckblick" title="Im Tagebuch öffnen" onClick={() => onOpenDiary?.(past.date)}>
                <span className="osone-note-label">{past.label}</span>
                <span className="osone-note-past-body">
                  <DiaryPhoto path={past.photo} load={load} className="osone-note-past-photo" />
                  <span>{past.text}</span>
                </span>
              </button>
            )}
          </div>
        </div>

        <section className="osone-board-one" data-note="one">
          <div>
            <div className="osone-note-label">Das sagt One{stand ? ` · Stand ${stand} Uhr` : ""}</div>
            <p>{brief ? brief.spoken : failed ? "OSone antwortet gerade nicht." : "Ich stelle deinen Überblick zusammen …"}</p>
          </div>
          <button
            type="button"
            className="osone-pill-ink primary"
            disabled={!brief || (!preview && !onReadAloud)}
            title={!preview && !onReadAloud ? "One ist gerade nicht im Gespräch." : "One liest den Überblick vor. Oder sag: „Was liegt an?“"}
            onClick={() => onReadAloud?.()}
          >
            Vorlesen
          </button>
        </section>
      </div>

      <div className="osone-apps-foot">Aus Ubuntu-Kalender, Postfach, Wetterdienst und deinen Pressequellen, nur lesend. Wird alle fünf Minuten neu gelesen.</div>
    </div>
  );
}

const hourOf = (iso: string) => {
  const d = new Date(iso);
  return d.getHours() + d.getMinutes() / 60;
};

interface OfficeStatus { podman: boolean; image: boolean; running: boolean; ready: boolean; busy: string; message: string; folder: string }
interface OfficeFile { path: string; name: string; folder: string; type: "word" | "cell" | "slide" | "pdf"; modified: string; size: number }

const OFFICE_KIND: Record<OfficeFile["type"], string> = { word: "Text", cell: "Tabelle", slide: "Präsentation", pdf: "PDF" };
const SAMPLE_OFFICE: OfficeFile[] = [
  { path: "Brief an Anna.docx", name: "Brief an Anna.docx", folder: "", type: "word", modified: "2026-12-02T18:20:00+01:00", size: 18_400 },
  { path: "Haushalt 2026.xlsx", name: "Haushalt 2026.xlsx", folder: "", type: "cell", modified: "2026-12-01T09:05:00+01:00", size: 9_200 },
  { path: "Vortrag.pptx", name: "Vortrag.pptx", folder: "", type: "slide", modified: "2026-11-28T14:30:00+01:00", size: 240_000 },
];

/**
 * Office: Euro-Office inside OSone. Documents are ordinary files in Dokumente/OSone; the editor
 * comes from the Euro-Office document server, which runs on this computer while OSone is open.
 */
export function OfficeView({ api, onBack, preview = false }: { api: LocalApi; onBack: () => void; preview?: boolean }) {
  const [status, setStatus] = useState<OfficeStatus | null>(
    preview ? { podman: true, image: true, running: true, ready: true, busy: "", message: "", folder: "/home/du/Dokumente/OSone" } : null,
  );
  const [files, setFiles] = useState<OfficeFile[]>(preview ? SAMPLE_OFFICE : []);
  const [note, setNote] = useState("");

  const refresh = useCallback(async () => {
    if (preview) return;
    const s = (await api("GET", "status")) as OfficeStatus | null;
    setStatus(s);
    const f = await api("GET", "files");
    if (f) setFiles((f.items as OfficeFile[]) ?? []);
  }, [api, preview]);

  useEffect(() => {
    void refresh();
    if (preview) return;
    const t = window.setInterval(() => void refresh(), 4000);
    return () => window.clearInterval(t);
  }, [refresh, preview]);

  const openFile = async (path: string) => {
    if (preview) return;
    const r = await api("POST", "open", { path });
    if (!r?.url) return setNote("Das Dokument konnte nicht geöffnet werden.");
    // Each document gets a window of its own.
    window.open(String(r.url), `osone-office-${path}`);
    setNote(`„${String(r.name)}“ ist in einem eigenen Fenster geöffnet. Speichern: Strg+S oder das Fenster schließen.`);
  };

  const create = async (kind: string) => {
    if (preview) return;
    const r = await api("POST", "files", { kind });
    if (!r?.path) return setNote("Das Dokument konnte nicht angelegt werden.");
    await refresh();
    await openFile(String(r.path));
  };

  const act = async (what: "setup" | "start" | "stop") => {
    if (preview) return;
    const s = (await api("POST", what)) as OfficeStatus | null;
    if (s) setStatus(s);
  };

  const state = !status
    ? "OSone antwortet gerade nicht."
    : !status.podman
      ? "Für Euro-Office fehlt das Programm Podman. Im Terminal: sudo apt install podman"
      : status.busy === "download"
        ? "Euro-Office wird geladen (rund 3 GB). Das dauert je nach Leitung einige Minuten."
        : !status.image
          ? "Euro-Office ist noch nicht eingerichtet."
          : status.ready
            ? "Euro-Office läuft."
            : status.running || status.busy === "start"
              ? "Euro-Office startet (etwa eine Minute) …"
              : "Euro-Office ist angehalten.";

  return (
    <div className="osone-sheet osone-office">
      <PageHead title="Office" sub="Deine Dokumente mit Euro-Office.">
        <button type="button" className="osone-pill" onClick={onBack}>
          Zurück zum Gespräch
        </button>
      </PageHead>

      <div className="osone-office-card osone-scroll">
        <div className="osone-office-state">
          <span className={`osone-settings-dot ${status?.ready ? "ok" : status && !status.podman ? "bad" : ""}`} />
          <span>{status?.message || state}</span>
          {status?.podman && !status.image && !status.busy && (
            <button type="button" className="osone-pill-ink primary" onClick={() => void act("setup")}>
              Euro-Office einrichten (rund 3 GB)
            </button>
          )}
          {status?.image && !status.running && !status.busy && (
            <button type="button" className="osone-pill-ink primary" onClick={() => void act("start")}>
              Starten
            </button>
          )}
        </div>

        <div className="osone-app-row">
          {(["docx", "xlsx", "pptx"] as const).map((kind) => (
            <button key={kind} type="button" className="osone-pill-ink primary" disabled={!status?.ready} onClick={() => void create(kind)}>
              {kind === "docx" ? "Neuer Text" : kind === "xlsx" ? "Neue Tabelle" : "Neue Präsentation"}
            </button>
          ))}
        </div>

        <ul className="osone-app-list osone-office-files">
          {files.length === 0 && <li>Noch keine Dokumente im Ordner.</li>}
          {files.map((f) => (
            <li key={f.path}>
              <button type="button" className="osone-app-link" disabled={!status?.ready} onClick={() => void openFile(f.path)}>
                {f.name}
              </button>
              <small>
                {OFFICE_KIND[f.type]}
                {f.folder ? ` · ${f.folder}` : ""} · {when(f.modified)} · {Math.max(1, Math.round(f.size / 1024))} KB
              </small>
            </li>
          ))}
        </ul>
        {note && <small className="osone-app-note">{note}</small>}
      </div>

      <div className="osone-apps-foot">
        Ordner: {status?.folder ?? "Dokumente/OSone"} · Dokumente öffnen in einem eigenen Fenster · Euro-Office läuft nur, solange OSone offen ist.
      </div>
    </div>
  );
}

/** Top right: the word "Internet" and a small turning white ring while OSone is online. */
/** The running line at the top centre: what One is doing right now. Long texts run through. */
export function ActivityLine({ text, onStop }: { text: string; onStop?: () => void }) {
  const shown = text.trim() || "One hört zu";
  // 1.3.0: One speaks her whole answer and a sound no longer stops her; this button does.
  const speaking = Boolean(onStop) && shown.startsWith("One spricht");
  return (
    <div className="osone-activity" role="status" aria-live="polite" title={shown} data-speaking={speaking}>
      <i />
      <div className="osone-activity-track">
        <span key={shown} data-long={shown.length > 46}>
          {shown}
        </span>
      </div>
      {speaking && (
        <button type="button" className="osone-activity-stop" onClick={onStop} title="One hört auf zu sprechen">
          Stopp
        </button>
      )}
    </div>
  );
}

/** Settings: what One has learned about how to speak and act. Each lesson can be removed. */
export function Lessons({ api, preview = false }: { api: LocalApi; preview?: boolean }) {
  const [items, setItems] = useState<{ id: string; text: string }[]>(
    preview ? [{ id: "1", text: "Antworte kürzer." }, { id: "2", text: "Ab jetzt nennst du mich Tom." }] : [],
  );
  const [draft, setDraft] = useState("");
  useEffect(() => {
    if (preview) return;
    void api("GET", "lessons").then((r) => {
      if (r?.ok) setItems((r.items as { id: string; text: string }[]) ?? []);
    });
  }, [api, preview]);
  const take = (r: Record<string, unknown> | null) => {
    if (r && Array.isArray(r.items)) setItems(r.items as { id: string; text: string }[]);
  };
  return (
    <div className="osone-settings-section osone-lessons">
      <div className="osone-settings-label">Was One gelernt hat</div>
      {items.length === 0 && <div className="osone-settings-note">Noch nichts. Sag zum Beispiel: „In Zukunft antwortest du kürzer.“</div>}
      {items.map((l) => (
        <div className="osone-lesson-row" key={l.id}>
          <span>{l.text}</span>
          <button type="button" onClick={() => void api("DELETE", `lessons/${encodeURIComponent(l.id)}`).then(take)}>
            Entfernen
          </button>
        </div>
      ))}
      <form
        className="osone-lesson-row"
        onSubmit={(e) => {
          e.preventDefault();
          if (draft.trim().length < 4 || preview) return;
          void api("POST", "lessons", { text: draft.trim() }).then(take);
          setDraft("");
        }}
      >
        <input value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="Neue Regel für One …" aria-label="Neue Regel für One" />
        <button type="submit">Beibringen</button>
      </form>
    </div>
  );
}

export function OnlineIndicator({ active }: { active: boolean }) {
  if (!active) return null;
  return (
    <div className="osone-online" role="status" aria-label="OSone ist im Internet">
      <span>Internet</span>
      <i />
    </div>
  );
}
