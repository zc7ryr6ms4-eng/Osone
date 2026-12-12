import { createElement, useCallback, useEffect, useRef, useState } from "react";
import type { HTMLAttributes } from "react";
import type { LocalApi } from "./LocalApps";

/**
 * "Muse von Meta" (since 1.5.1: the page muse.ai).
 *
 * Muse is Meta's assistant. It runs at Meta. The tab "Dein Muse" shows its own page, muse.ai, in a web view inside
 * OSone with a store of its own, the way Meine Lieferungen shows the shops' pages. The person signs in on Meta's
 * real page; OSone never sees a password, keeps none, and reads nothing from the page. Muse gets no access to
 * this computer.
 *
 * Muse is off until the person switches it on in Einstellungen → KI and says yes in the window that explains what
 * that means. While it is off there is no tab and no page of Meta is loaded. No picture or figure of Meta is part
 * of OSone: the sign here is a plain speech bubble; what the page shows comes from Meta when it is open.
 */

export const MUSE_PARTITION = "persist:osone-muse";
export const MUSE_PAGE = "https://muse.ai/";

export type MuseState = { enabled: boolean; show_tab: boolean; mic: boolean };
export const MUSE_OFF: MuseState = { enabled: false, show_tab: true, mic: false };

export function asMuseState(raw: Record<string, unknown> | null): MuseState | null {
  if (!raw || typeof raw.enabled !== "boolean") return null;
  return { enabled: raw.enabled, show_tab: raw.show_tab !== false, mic: raw.mic === true };
}

type MuseBridge = { stored: () => Promise<number>; forget: () => Promise<number>; microphone: (allowed: boolean) => Promise<boolean> };
const bridge = (): MuseBridge | undefined => (window as unknown as { osone?: { muse?: MuseBridge } }).osone?.muse;
/** The web view, "Abmelden" and the microphone exist where the desktop program offers Muse's own store. A plain
 *  browser window (and the window test, which runs in one) gets the explaining text instead. */
const isDesktop = (): boolean => Boolean(bridge());

/** Tells the desktop program whether the page of Muse may listen. Called whenever the switch or the tick moves. */
export function syncMuseMicrophone(state: MuseState): void {
  void bridge()
    ?.microphone(state.enabled && state.mic)
    .catch(() => undefined);
}

/** A plain speech bubble: the sign of Muse in OSone. No figure of Meta is drawn. */
function Bubble({ size = 22 }: { size?: number }) {
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
      <path d="M4 6h16v10H9l-5 4z" />
      <path d="M9 11h6" />
    </svg>
  );
}

/** Einstellungen → KI: the switch, signing in and out, the microphone for the page, the tab in the bar. */
export function MuseSettings({
  api,
  preview = false,
  onChanged,
  onOpenTab,
}: {
  api: LocalApi;
  preview?: boolean;
  onChanged?: (state: MuseState) => void;
  onOpenTab?: () => void;
}) {
  const [state, setState] = useState<MuseState | null>(preview ? { enabled: true, show_tab: true, mic: false } : null);
  const [stored, setStored] = useState<number | null>(null);
  const [asking, setAsking] = useState(false); // the window "Muse von Meta einschalten?"
  const [note, setNote] = useState("");
  const changed = useRef(onChanged);
  changed.current = onChanged;
  const desktop = isDesktop() && !preview;

  const take = useCallback((raw: Record<string, unknown> | null) => {
    const next = asMuseState(raw);
    if (next) {
      setState(next);
      syncMuseMicrophone(next);
      changed.current?.(next);
    }
    return next;
  }, []);

  const refresh = useCallback(async () => {
    if (preview) return;
    take(await api("GET", "muse"));
    const muse = bridge();
    if (muse) setStored(await muse.stored().catch(() => null));
  }, [api, preview, take]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const change = async (patch: Partial<MuseState>) => {
    setNote("");
    if (!take(await api("PUT", "muse", patch))) setNote("OSone antwortet gerade nicht.");
  };

  const signOut = async () => {
    const muse = bridge();
    if (!muse) return;
    const left = await muse.forget().catch(() => null);
    setStored(left);
    setNote(left === 0 ? "Abgemeldet: Von Muse ist in OSone nichts mehr gespeichert." : "Das Abmelden ist nicht gelungen.");
  };

  if (!state) {
    return (
      <div className="osone-settings-section osone-muse-settings">
        <div className="osone-settings-label">Muse von Meta</div>
        <span>Der Stand wird gelesen …</span>
      </div>
    );
  }

  const on = state.enabled;
  const signIn = stored === null ? "noch nicht geöffnet" : stored === 0 ? "nicht angemeldet · in OSone ist nichts gespeichert" : "Seite geöffnet · ob du angemeldet bist, zeigt die Seite";

  return (
    <div className="osone-settings-section osone-muse-settings" data-on={on}>
      <div className="osone-muse-head">
        <span className="osone-muse-sign">
          <Bubble />
        </span>
        <div>
          <b>Muse von Meta</b>
          <small>{on ? "muse.ai · die echte Seite von Meta, in OSone geöffnet" : "Aus. Kein Reiter in der Leiste, keine Verbindung zu Meta, One erwähnt Muse nicht."}</small>
        </div>
        <label className="osone-muse-switch">
          <span>Muse einschalten</span>
          <button
            type="button"
            role="switch"
            aria-checked={on}
            aria-label="Muse einschalten"
            onClick={() => {
              if (on) void change({ enabled: false });
              else setAsking(true);
            }}
          >
            <i />
          </button>
          <span>{on ? "an" : "aus"}</span>
        </label>
      </div>

      {asking && !on && (
        <div className="osone-muse-ask" role="dialog" aria-modal="false" aria-labelledby="osone-muse-ask-title">
          <b id="osone-muse-ask-title">Muse von Meta einschalten?</b>
          <span>Das passiert erst, wenn du „Ja" drückst. Du kannst Muse jederzeit wieder ausschalten und dich abmelden.</span>
          <ol>
            <li>Muse läuft bei Meta. Was du auf der Seite schreibst oder sagst, geht an Meta. Dein Gedächtnis in OSone geht nicht mit.</li>
            <li>OSone zeigt nur die Seite muse.ai in einem eigenen Fenster. Muse bekommt keinen Zugriff auf diesen Rechner, deine Dateien oder deine Post.</li>
            <li>Du brauchst ein Meta-Konto, zum Beispiel von Facebook oder Instagram. Ein Token oder die Handy-App brauchst du nicht.</li>
            <li>OSone speichert kein Passwort und liest die Seite nicht aus.</li>
          </ol>
          <div className="osone-settings-hits">
            <button type="button" onClick={() => setAsking(false)}>
              Abbrechen
            </button>
            <button
              type="button"
              className="primary"
              onClick={() => {
                setAsking(false);
                void change({ enabled: true });
              }}
            >
              Ja, Muse einschalten
            </button>
          </div>
        </div>
      )}

      {on && (
        <>
          <div className="osone-muse-signin">
            <span className="osone-muse-state" data-some={Boolean(stored)}>
              {desktop ? signIn : "Anmelden und Abmelden gibt es im OSone-Programm auf deinem Rechner."}
            </span>
            <div className="osone-settings-hits">
              {onOpenTab && (
                <button type="button" className="primary" onClick={onOpenTab}>
                  {stored ? "Dein Muse öffnen" : "Bei Muse anmelden"}
                </button>
              )}
              {desktop && (
                <button type="button" disabled={!stored} onClick={() => void signOut()}>
                  Abmelden
                </button>
              )}
            </div>
          </div>
          <div className="osone-settings-note">„Abmelden" löscht alles, was Meta in OSone gespeichert hat. Kein Token, keine Handy-App, kein Bluetooth nötig.</div>

          <label className="osone-muse-check">
            <input type="checkbox" checked={state.mic} onChange={(e) => void change({ mic: e.target.checked })} />
            Mikrofon im Reiter „Dein Muse" erlauben (zum Sprechen mit Muse; der Ton geht dann an Meta)
          </label>
          <label className="osone-muse-check">
            <input type="checkbox" checked={state.show_tab} onChange={(e) => void change({ show_tab: e.target.checked })} />
            Reiter „Dein Muse" in der Leiste zeigen
          </label>

          <div className="osone-muse-steps">
            <b>So läuft die Anmeldung</b>
            <span>1. „Bei Muse anmelden" öffnet die Seite von Meta im Reiter „Dein Muse".</span>
            <span>2. Du gibst dort dein Meta-Konto, das Passwort und den Bestätigungscode selbst ein.</span>
            <span>3. Die Anmeldung bleibt gespeichert, bis du „Abmelden" drückst. OSone speichert kein Passwort und liest die Seite nicht aus.</span>
          </div>
          <div className="osone-settings-note">Ausschalten meldet nicht ab. Wer ganz weg will, drückt vorher „Abmelden".</div>
        </>
      )}

      {note && (
        <div className="osone-settings-note" role="status">
          {note}
        </div>
      )}
    </div>
  );
}

type WebviewElement = HTMLElement & { getURL: () => string; goBack: () => void; reload: () => void; loadURL: (url: string) => Promise<void> };

/** The tab "Dein Muse": Meta's own page in a web view of OSone. */
export function MuseView({ onBack, onSettings, preview = false }: { onBack: () => void; onSettings: () => void; preview?: boolean }) {
  const [address, setAddress] = useState(MUSE_PAGE);
  const view = useRef<WebviewElement | null>(null);
  const desktop = isDesktop() && !preview;

  useEffect(() => {
    const el = view.current;
    if (!el || !desktop) return;
    const onMove = () => setAddress(el.getURL());
    // The "Internet" sign in the corner is on while the page loads, as for every trip online.
    let loading = false;
    const count = (now: boolean) => {
      if (now === loading) return;
      loading = now;
      window.dispatchEvent(new CustomEvent("osone-online", { detail: now ? 1 : -1 }));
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

  const host = (() => {
    try {
      return new URL(address).hostname.replace(/^www\./, "");
    } catch {
      return "muse.ai";
    }
  })();

  return (
    <div className="osone-muse">
      <div className="osone-apps-head">
        <div>
          <div className="osone-label" style={{ color: "var(--on-coral-dim)" }}>
            Die echte Seite von Meta · OSone zeigt sie an und liest sie nicht aus
          </div>
          <h2>Dein Muse</h2>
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
              <button type="button" onClick={() => void view.current?.loadURL(MUSE_PAGE)}>
                Muse-Startseite
              </button>
            </>
          )}
          <span className="osone-deliveries-address" title={address}>
            {host}
          </span>
          <button type="button" onClick={() => window.open(address, "_blank", "noopener")}>
            In Firefox öffnen
          </button>
        </div>
        {desktop ? (
          // Electron's <webview>: its own process and its own store, locked down by the desktop app.
          createElement("webview", {
            ref: view,
            src: MUSE_PAGE,
            partition: MUSE_PARTITION,
            className: "osone-browser-view",
          } as HTMLAttributes<HTMLElement>)
        ) : (
          <div className="osone-deliveries-empty">
            <span className="osone-muse-sign big">
              <Bubble size={30} />
            </span>
            <b>Hier steht die Seite muse.ai von Meta</b>
            <span>
              Mit deinem Gespräch mit Muse und allem, was Meta dort zeigt, genau wie im Browser. Sie erscheint im OSone-Programm auf deinem Rechner; in
              einem gewöhnlichen Browserfenster lässt sie sich nicht einbetten.
            </span>
            <button type="button" className="osone-pill-ink primary" onClick={() => window.open(MUSE_PAGE, "_blank", "noopener")}>
              muse.ai im Browser öffnen
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
