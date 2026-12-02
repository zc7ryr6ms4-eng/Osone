import { type FormEvent, type HTMLAttributes, type ReactNode, createElement, useCallback, useEffect, useRef, useState } from "react";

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
    mail: { configured: true, host: "imap.ionos.de", port: 993, user: "ich@beispiel.de" },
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

function Card({ title, sub, children }: { title: string; sub: string; children: ReactNode }) {
  return (
    <section className="osone-app-card">
      <header>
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
  const [login, setLogin] = useState({ user: "", password: "", host: "imap.ionos.de", port: "993" });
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

  const mail = overview?.mail;
  const player = overview?.music;
  const playing = player ? [player.artist, player.title].filter(Boolean).join(" – ") : "";

  return (
    <div className="osone-apps">
      <div className="osone-apps-head">
        <div>
          <div className="osone-label" style={{ color: "var(--on-coral-dim)" }}>
            13 · Apps auf diesem Rechner
          </div>
          <h2>Was sie erreichen kann</h2>
        </div>
        <button type="button" className="osone-pill" onClick={onBack}>
          Zurück zum Gespräch
        </button>
      </div>

      <div className="osone-apps-grid osone-scroll">
        <Card title="E-Mail" sub="IONOS · nur lesen">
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
              <input type="email" required placeholder="E-Mail-Adresse" autoComplete="username" value={login.user} onChange={(e) => setLogin({ ...login, user: e.target.value })} />
              <input type="password" required placeholder="Passwort" autoComplete="current-password" value={login.password} onChange={(e) => setLogin({ ...login, password: e.target.value })} />
              <div className="osone-app-row">
                <input aria-label="IMAP-Server" value={login.host} onChange={(e) => setLogin({ ...login, host: e.target.value })} />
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

        <Card title="Kalender" sub="Ubuntu-Kalender · nächste 7 Tage">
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

        <Card title="Nachrichten" sub="n-tv.de">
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
          <small className="osone-app-note">{note.news || "Per Sprache: „Lies mir die Nachrichten vor“. One fragt vorher, ob sie online gehen darf."}</small>
        </Card>

        <Card title="Spotify" sub="Musik · App auf diesem Rechner">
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

        <Card title="Browser" sub="Internet in OSone anzeigen">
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
          <small className="osone-app-note">Per Sprache: „Such im Internet nach …“ oder „Öffne n-tv.de“. One fragt vorher.</small>
        </Card>
      </div>

      <div className="osone-apps-foot">
        {unreachable ? "OSone antwortet gerade nicht." : "Online geht OSone nur auf deinen Klick hier oder nach deinem gesprochenen Ja."}
      </div>
    </div>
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
    el.addEventListener("did-navigate", onMove);
    el.addEventListener("did-navigate-in-page", onMove);
    return () => {
      el.removeEventListener("did-navigate", onMove);
      el.removeEventListener("did-navigate-in-page", onMove);
    };
  }, [desktop]);

  return (
    <div className="osone-browser" role="dialog" aria-label="Browser">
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
