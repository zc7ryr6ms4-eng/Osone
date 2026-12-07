import { createElement, useCallback, useEffect, useRef, useState } from "react";
import type { HTMLAttributes } from "react";

/**
 * "Meine Lieferungen" and "Deine Spiele" (1.4.0).
 *
 * Meine Lieferungen shows the person's own pages at Amazon ("Meine Bestellungen") and DHL ("Meine Sendungen") in
 * a web view inside OSone, with a store of its own. They sign in on the shop's real page, second factor and all;
 * OSone never sees a password, keeps none, and reads nothing from the pages. Amazon offers buyers no interface
 * for their orders, so showing the page is the honest way. The sign-in is started from Einstellungen → Lieferungen.
 *
 * Deine Spiele is a page of tiles; a tile opens a game on the web in OSone's browser.
 */

export type Provider = "amazon" | "dhl";
export const DELIVERY_PARTITION = "persist:osone-lieferungen";

type ProviderInfo = { label: string; page: string; site: string; url: string };
export const PROVIDERS: Record<Provider, ProviderInfo> = {
  // Both addresses were asked from outside on 7 December 2026: Amazon's leads to its sign-in page when nobody is
  // signed in and to the orders afterwards; DHL's shows its sign-in form on the page itself.
  amazon: { label: "Amazon", page: "Meine Bestellungen", site: "amazon.de", url: "https://www.amazon.de/gp/css/order-history" },
  dhl: { label: "DHL", page: "Meine Sendungen", site: "dhl.de", url: "https://www.dhl.de/de/privatkunden/kundenkonto/meine-sendungen.html" },
};
const ORDER: Provider[] = ["amazon", "dhl"];

type Seen = { signedIn: boolean | null; at: number };
type SeenAll = Partial<Record<Provider, Seen>>;
const SEEN_KEY = "osone.lieferungen.gesehen";

function readSeen(): SeenAll {
  try {
    const raw = JSON.parse(window.localStorage.getItem(SEEN_KEY) ?? "{}") as SeenAll;
    return raw && typeof raw === "object" ? raw : {};
  } catch {
    return {};
  }
}

function writeSeen(provider: Provider, seen: Seen | null): void {
  try {
    const all = readSeen();
    if (seen) all[provider] = seen;
    else delete all[provider];
    window.localStorage.setItem(SEEN_KEY, JSON.stringify(all));
  } catch {
    // no storage: the state is simply not remembered
  }
}

/** What an address says about the sign-in. Amazon moves between its sign-in pages (/ap/…) and the orders; DHL
 *  keeps one address either way, so nothing can be read from it (null). */
export function signedInAt(provider: Provider, url: string): boolean | null {
  if (provider !== "amazon") return null;
  let at: URL;
  try {
    at = new URL(url);
  } catch {
    return null;
  }
  if (!/(^|\.)amazon\.de$/i.test(at.hostname)) return null;
  if (/^\/ap\//.test(at.pathname)) return false;
  if (/your-orders|order-history|order-details/.test(at.pathname)) return true;
  return null;
}

type DesktopBridge = { deliveries?: { stored: () => Promise<Record<string, number>>; forget: (provider: string) => Promise<Record<string, number>> } };
const bridge = (): DesktopBridge | undefined => (window as unknown as { osone?: DesktopBridge }).osone;
/** The web view and "Abmelden" exist where the desktop program offers the deliveries' own store. A plain browser
 *  window (and the window test, which runs in one) gets the explaining text instead. */
const isDesktop = (): boolean => Boolean(bridge()?.deliveries);

type WebviewElement = HTMLElement & { getURL: () => string; goBack: () => void; reload: () => void; loadURL: (url: string) => Promise<void> };

export function DeliveriesView({
  start = "amazon",
  preview = false,
  onBack,
  onSettings,
}: {
  start?: Provider;
  preview?: boolean;
  onBack: () => void;
  onSettings: () => void;
}) {
  const [provider, setProvider] = useState<Provider>(start);
  const [address, setAddress] = useState(PROVIDERS[start].url);
  const [signedIn, setSignedIn] = useState<boolean | null>(null);
  const view = useRef<WebviewElement | null>(null);
  const desktop = isDesktop() && !preview;
  const info = PROVIDERS[provider];

  useEffect(() => {
    setProvider(start);
  }, [start]);

  useEffect(() => {
    setAddress(PROVIDERS[provider].url);
    setSignedIn(null);
    const el = view.current;
    if (!el || !desktop) return;
    const onMove = () => {
      const url = el.getURL();
      setAddress(url);
      const state = signedInAt(provider, url);
      setSignedIn(state);
      writeSeen(provider, { signedIn: state, at: Date.now() });
    };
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
  }, [provider, desktop]);

  const host = (() => {
    try {
      return new URL(address).hostname.replace(/^www\./, "");
    } catch {
      return info.site;
    }
  })();

  return (
    <div className="osone-deliveries" data-provider={provider}>
      <div className="osone-apps-head">
        <div>
          <div className="osone-label" style={{ color: "var(--on-coral-dim)" }}>
            Die echten Seiten von Amazon und DHL · OSone zeigt sie an und liest sie nicht aus
          </div>
          <h2>Meine Lieferungen</h2>
        </div>
        <div className="osone-press-top">
          <button type="button" className="osone-pill" onClick={onSettings}>
            Anmeldung in den Einstellungen
          </button>
          <button type="button" className="osone-pill" onClick={onBack}>
            Schließen
          </button>
        </div>
      </div>
      <div className="osone-deliveries-tabs" role="tablist" aria-label="Anbieter">
        {ORDER.map((key) => (
          <button type="button" role="tab" key={key} aria-selected={provider === key} data-active={provider === key} onClick={() => setProvider(key)}>
            {PROVIDERS[key].label} · {PROVIDERS[key].page}
          </button>
        ))}
      </div>
      <div className="osone-deliveries-frame">
        <div className="osone-browser-bar">
          {desktop && (
            <>
              <button type="button" aria-label="Zurück" onClick={() => view.current?.goBack()}>
                ←
              </button>
              <button type="button" aria-label="Neu laden" onClick={() => view.current?.reload()}>
                ↻
              </button>
              <button type="button" onClick={() => void view.current?.loadURL(info.url)}>
                {info.page}
              </button>
            </>
          )}
          <span className="osone-deliveries-address" title={address}>
            {host}
            {signedIn === true ? " · angemeldet" : signedIn === false ? " · bitte auf dieser Seite anmelden" : ""}
          </span>
          <button type="button" onClick={() => window.open(address, "_blank", "noopener")}>
            In Firefox öffnen
          </button>
        </div>
        {desktop ? (
          // Electron's <webview>: its own process and its own store, locked down by the desktop app.
          createElement("webview", {
            key: provider,
            ref: view,
            src: info.url,
            partition: DELIVERY_PARTITION,
            className: "osone-browser-view",
          } as HTMLAttributes<HTMLElement>)
        ) : (
          <div className="osone-deliveries-empty">
            <b>
              Hier steht die Seite „{info.page}" von {info.label}
            </b>
            <span>
              Sie erscheint im OSone-Programm auf deinem Rechner. In einem gewöhnlichen Browserfenster lassen {info.label} und andere Anbieter ihre
              Seiten nicht einbetten.
            </span>
            <button type="button" className="osone-pill-ink primary" onClick={() => window.open(info.url, "_blank", "noopener")}>
              {info.page} im Browser öffnen
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

const when = new Intl.DateTimeFormat("de-DE", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });

/** Einstellungen → Lieferungen: one card for each provider with the state of the sign-in, "Anmelden" and "Abmelden". */
export function DeliveriesSettings({ onOpen }: { onOpen: (provider: Provider) => void }) {
  const [stored, setStored] = useState<Record<string, number> | null>(null);
  const [seen, setSeen] = useState<SeenAll>(() => readSeen());
  const [note, setNote] = useState("");
  const desktop = isDesktop();

  const refresh = useCallback(async () => {
    setSeen(readSeen());
    const api = bridge()?.deliveries;
    if (api) setStored(await api.stored().catch(() => null));
  }, []);
  useEffect(() => {
    void refresh();
  }, [refresh]);

  const forget = async (provider: Provider) => {
    const api = bridge()?.deliveries;
    if (!api) return;
    const left = await api.forget(provider).catch(() => null);
    writeSeen(provider, null);
    setSeen(readSeen());
    setStored(left);
    setNote(left && !left[provider] ? `Abgemeldet: Bei ${PROVIDERS[provider].label} ist in OSone nichts mehr gespeichert.` : "Das Abmelden ist nicht gelungen.");
  };

  return (
    <div className="osone-settings-section osone-deliveries-settings">
      <div className="osone-settings-label">Anmeldung für Meine Lieferungen</div>
      <span>Hier meldest du dich an. Der Reiter „Meine Lieferungen" zeigt danach deine Bestellungen und Sendungen.</span>
      {ORDER.map((key) => {
        const info = PROVIDERS[key];
        const count = stored ? (stored[key] ?? 0) : null;
        const last = seen[key];
        let state = "noch nicht geöffnet";
        if (count === 0) state = "nicht angemeldet";
        else if (last?.signedIn === true) state = `angemeldet · zuletzt gesehen ${when.format(last.at)}`;
        else if (last?.signedIn === false) state = "nicht angemeldet";
        else if (count) state = "Seite geöffnet · ob du angemeldet bist, zeigt die Seite";
        return (
          <div className="osone-deliveries-card" key={key} data-provider={key}>
            <div>
              <b>{info.label}</b>
              <small>
                {info.site} · {info.page}
              </small>
            </div>
            <span className="osone-deliveries-state">{state}</span>
            <div className="osone-settings-hits">
              <button type="button" onClick={() => onOpen(key)}>
                {last?.signedIn === true ? `${info.page} öffnen` : `Bei ${info.label} anmelden`}
              </button>
              {desktop && (
                <button type="button" disabled={count === 0} onClick={() => void forget(key)}>
                  Abmelden
                </button>
              )}
            </div>
          </div>
        );
      })}
      {note && (
        <div className="osone-settings-note" role="status">
          {note}
        </div>
      )}
      <div className="osone-settings-note">
        „Anmelden" öffnet die echte Anmeldeseite im Reiter „Meine Lieferungen". E-Mail, Passwort und Bestätigungscode gibst du dort selbst ein. OSone
        speichert kein Passwort und liest die Seiten nicht aus; gespeichert wird nur die Anmeldung, die der Anbieter im Fenster hinterlegt.
      </div>
      <div className="osone-settings-note">
        Amazon lässt dich in der Regel angemeldet. DHL meldet dich nach 15 Minuten ohne Eingabe selbst wieder ab; dort meldest du dich bei jedem Besuch
        neu an.
      </div>
      {!desktop && <div className="osone-settings-note">Anmelden und Abmelden gibt es im OSone-Programm auf deinem Rechner.</div>}
    </div>
  );
}

export type Game = { name: string; site: string; url: string };
/** The games of "Deine Spiele". The address is the one the user named. */
export const GAMES: Game[] = [{ name: "Pac-Man online", site: "pacmanonline.org/game-de", url: "https://pacmanonline.org/game-de" }];

/** A plain game controller: the tile's sign. No figure of any game is drawn. */
function Controller() {
  return (
    <svg aria-hidden="true" width="64" height="64" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round">
      <path d="M7 8h10a5 5 0 0 1 4.9 4l.9 4.3a2.2 2.2 0 0 1-3.8 1.9L16.8 16H7.2L5 18.2a2.2 2.2 0 0 1-3.8-1.9L2.1 12A5 5 0 0 1 7 8z" />
      <path d="M7.5 10.6v3M6 12.1h3" />
      <circle cx="15.2" cy="13" r="0.6" />
      <circle cx="17.6" cy="11.2" r="0.6" />
    </svg>
  );
}

export function GamesView({ onBack, onOpen }: { onBack: () => void; onOpen: (url: string) => void }) {
  return (
    <div className="osone-games">
      <div className="osone-apps-head">
        <div>
          <div className="osone-label" style={{ color: "var(--on-coral-dim)" }}>
            Ein Klick öffnet das Spiel im Browser von OSone
          </div>
          <h2>Deine Spiele</h2>
        </div>
        <div className="osone-press-top">
          <button type="button" className="osone-pill" onClick={onBack}>
            Schließen
          </button>
        </div>
      </div>
      <div className="osone-games-grid">
        {GAMES.map((game) => (
          <button type="button" className="osone-games-tile" key={game.url} onClick={() => onOpen(game.url)}>
            <span className="osone-games-sign">
              <Controller />
            </span>
            <b>{game.name}</b>
            <small>{game.site}</small>
            <span className="osone-games-play">Spielen</span>
          </button>
        ))}
      </div>
    </div>
  );
}
