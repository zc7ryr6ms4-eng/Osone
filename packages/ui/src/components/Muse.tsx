import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import type { LocalApi } from "./LocalApps";

/**
 * "Muse von Meta" (1.5.0).
 *
 * Muse is Meta's assistant. It is off until the person switches it on here, in Einstellungen → KI, and says yes
 * in the window that explains what that means. Everything of Meta's is in a second package, "osone-muse"; without
 * it the switch stays grey. Muse then runs at Meta; on this computer its commands run as the account "osone-muse",
 * which has no sudo and none of the person's files.
 *
 * The tab "Muse" sends a typed question to Muse and shows the answer as text. One never treats that text as an
 * instruction. No picture or figure of Meta is part of OSone: the tab's sign is a plain speech bubble.
 */

export type MuseState = {
  package: boolean;
  enabled: boolean;
  show_tab: boolean;
  set_up: boolean;
  token: boolean;
  token_hint: string;
  paired: boolean;
  problem: string;
  ble_name: string;
  service: boolean;
  busy: string;
  message: string;
  chat: MuseLine[];
};
export type MuseLine = { who: "du" | "muse"; text: string; note?: string; at?: number };

export const MUSE_OFF: MuseState = {
  package: false,
  enabled: false,
  show_tab: true,
  set_up: false,
  token: false,
  token_hint: "",
  paired: false,
  problem: "",
  ble_name: "",
  service: false,
  busy: "",
  message: "",
  chat: [],
};

const SAMPLE: MuseState = {
  ...MUSE_OFF,
  package: true,
  enabled: true,
  set_up: true,
  token: true,
  token_hint: "9c41",
  paired: true,
  ble_name: "MuseGadget4F21A0",
  service: true,
  chat: [
    { who: "du", text: "Schreib mir eine Einkaufsliste für Lasagne." },
    { who: "muse", text: "Hier steht die Antwort von Muse, unverändert so, wie Meta sie schickt." },
  ],
};

export function asMuseState(raw: Record<string, unknown> | null): MuseState | null {
  if (!raw || typeof raw.package !== "boolean") return null;
  const chat = Array.isArray(raw.chat) ? (raw.chat as MuseLine[]).filter((c) => c && (c.who === "du" || c.who === "muse")) : [];
  return {
    package: raw.package,
    enabled: raw.enabled === true,
    show_tab: raw.show_tab !== false,
    set_up: raw.set_up === true,
    token: raw.token === true,
    token_hint: String(raw.token_hint ?? ""),
    paired: raw.paired === true,
    problem: String(raw.problem ?? ""),
    ble_name: String(raw.ble_name ?? ""),
    service: raw.service === true,
    busy: String(raw.busy ?? ""),
    message: String(raw.message ?? ""),
    chat,
  };
}

/** A plain speech bubble: the sign of the tab. No figure of Meta is drawn. */
function Bubble({ size = 22 }: { size?: number }) {
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
      <path d="M4 6h16v10H9l-5 4z" />
      <path d="M9 11h6" />
    </svg>
  );
}

const TOKEN_SHAPE = /^mgst_[A-Za-z0-9_-]{42}[AEIMQUYcgkosw048]$/;

/** Einstellungen → KI: the switch, the state, setting up, pairing, removing. */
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
  const [state, setState] = useState<MuseState | null>(preview ? SAMPLE : null);
  const [asking, setAsking] = useState(false); // the window "Muse von Meta einschalten?"
  const [read, setRead] = useState(false); // "Ich habe die Gadget SDK Terms gelesen"
  const [token, setToken] = useState("");
  const [note, setNote] = useState("");
  const [sure, setSure] = useState(false); // second click on "Muse entfernen"
  const changed = useRef(onChanged);
  changed.current = onChanged;

  const take = useCallback((raw: Record<string, unknown> | null) => {
    const next = asMuseState(raw);
    if (next) {
      setState(next);
      changed.current?.(next);
    }
    return next;
  }, []);

  const refresh = useCallback(
    async (fresh = false) => {
      if (preview) return;
      take(await api("GET", fresh ? "muse?fresh=true" : "muse"));
    },
    [api, preview, take],
  );

  // The state is asked again every few seconds while this tab is open, faster while a step runs.
  const busy = state?.busy ?? "";
  useEffect(() => {
    void refresh(true);
    const timer = window.setInterval(() => void refresh(), busy ? 2000 : 5000);
    return () => window.clearInterval(timer);
  }, [refresh, busy]);

  const switchTo = async (on: boolean) => {
    setNote("");
    const next = take(await api("PUT", "muse", { enabled: on }));
    if (!next) setNote("OSone antwortet gerade nicht.");
  };

  const start = async (path: string, method = "POST", body?: unknown) => {
    setNote("");
    const r = await api(method, path, body);
    if (!r) setNote("OSone antwortet gerade nicht.");
    else if (r.started === false) setNote(String(r.message ?? "Das ging nicht."));
    await refresh();
  };

  const setUp = async (e: FormEvent) => {
    e.preventDefault();
    const typed = token.trim();
    if (typed && !TOKEN_SHAPE.test(typed)) {
      setNote("Das ist kein gültiges SDK-Token. Kopiere es noch einmal von gadgets.muse.ai.");
      return;
    }
    setToken(""); // the token leaves this field at once; OSone keeps it nowhere
    await start("muse/setup", "POST", { token: typed });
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
  const working = Boolean(state.busy);
  const step = state.busy === "setup" ? "Muse wird eingerichtet. Das dauert ein paar Minuten." : state.busy === "pair" ? "Die Kopplung ist offen (10 Minuten)." : state.busy === "remove" ? "Muse wird entfernt." : "";

  return (
    <div className="osone-settings-section osone-muse-settings" data-on={on}>
      <div className="osone-muse-head">
        <span className="osone-muse-sign">
          <Bubble />
        </span>
        <div>
          <b>Muse von Meta</b>
          <small>{on ? "Zusätzlich zu One. Läuft bei Meta, nicht auf diesem Rechner." : "Aus. Kein Dienst läuft, kein Reiter in der Leiste, One erwähnt Muse nicht."}</small>
        </div>
        <label className="osone-muse-switch">
          <span>Muse einschalten</span>
          <button
            type="button"
            role="switch"
            aria-checked={on}
            aria-label="Muse einschalten"
            disabled={!state.package || working}
            onClick={() => {
              if (on) void switchTo(false);
              else {
                setRead(false);
                setAsking(true);
              }
            }}
          >
            <i />
          </button>
          <span>{on ? "an" : "aus"}</span>
        </label>
      </div>

      {!state.package && <div className="osone-settings-note">Paket osone-muse fehlt. Installiere es, wenn du Muse nutzen willst: osone-muse_…_all.deb aus derselben Lieferung wie OSone.</div>}

      {asking && !on && (
        <div className="osone-muse-ask" role="dialog" aria-modal="false" aria-labelledby="osone-muse-ask-title">
          <b id="osone-muse-ask-title">Muse von Meta einschalten?</b>
          <span>Das passiert erst, wenn du „Ja" drückst. Du kannst Muse jederzeit wieder ausschalten oder ganz entfernen.</span>
          <ol>
            <li>Muse läuft bei Meta. Was du Muse fragst, geht an Meta. Dein Gedächtnis in OSone geht nicht mit.</li>
            <li>Muse darf auf diesem Rechner Befehle ausführen und Dateien schreiben, aber nur im eigenen Konto „osone-muse" ohne sudo. An deine Dateien, deine Post und Ones Gedächtnis kommt Muse nicht.</li>
            <li>Du brauchst die Muse-App auf dem Handy, ein SDK-Token von gadgets.muse.ai und Bluetooth für die Kopplung.</li>
            <li>OSone fragt einmal nach deinem Passwort, um den Dienst einzurichten. Dabei lädt Metas Installer zwei Hilfsteile aus dem Internet.</li>
            <li>Was Muse antwortet, behandelt One als fremden Text und nie als Anweisung.</li>
          </ol>
          <label className="osone-muse-check">
            <input type="checkbox" checked={read} onChange={(e) => setRead(e.target.checked)} />
            Ich habe die Gadget SDK Terms von Meta gelesen (gadgets.muse.ai/sdk-terms).
          </label>
          <div className="osone-settings-hits">
            <button type="button" onClick={() => setAsking(false)}>
              Abbrechen
            </button>
            <button
              type="button"
              className="primary"
              disabled={!read}
              onClick={() => {
                setAsking(false);
                void switchTo(true);
              }}
            >
              Ja, Muse einschalten
            </button>
          </div>
        </div>
      )}

      {on && (
        <>
          <div className="osone-muse-facts">
            <div>
              <small>Paket</small>
              <span>osone-muse · installiert</span>
            </div>
            <div>
              <small>Kopplung</small>
              <span>{state.paired ? "gekoppelt mit deiner Muse-App" : state.set_up ? "noch nicht gekoppelt" : "noch nicht eingerichtet"}</span>
            </div>
            <div>
              <small>Dienst</small>
              <span>{state.service ? "läuft, solange OSone offen ist" : "läuft nicht"}</span>
            </div>
            <div>
              <small>Konto für Muse</small>
              <span>osone-muse · ohne sudo</span>
            </div>
          </div>

          <form className="osone-settings-place" onSubmit={(e) => void setUp(e)}>
            <input
              type="password"
              autoComplete="off"
              spellCheck={false}
              aria-label="SDK-Token von gadgets.muse.ai"
              placeholder={state.token ? `Token gespeichert${state.token_hint ? ` (Kennung ${state.token_hint})` : ""} · neues eintragen` : "SDK-Token von gadgets.muse.ai (mgst_…)"}
              value={token}
              onChange={(e) => setToken(e.target.value)}
            />
            <button type="submit" disabled={working || (!token.trim() && !state.token)}>
              {state.set_up ? "Neu einrichten" : "Einrichten"}
            </button>
            <button type="button" disabled={working || !state.set_up} onClick={() => void start("muse/pair")}>
              {state.paired ? "Neu koppeln" : "Koppeln"}
            </button>
            <button type="button" disabled={working} onClick={() => void refresh(true)}>
              Stand prüfen
            </button>
          </form>
          <div className="osone-settings-note">
            Das Token bleibt nur auf diesem Rechner, lesbar nur für root; OSone selbst speichert es nicht. „Einrichten" und „Koppeln" fragen nach deinem
            Passwort.
          </div>

          {state.busy === "pair" && (
            <div className="osone-muse-steps" role="status">
              <b>Jetzt in der Muse-App koppeln</b>
              <span>1. Einstellungen → Geräte → Entwicklermodus: „Community-Geräte erlauben" einschalten.</span>
              <span>
                2. „Gerät hinzufügen" und <b>{state.ble_name || "MuseGadget…"}</b> wählen. Die Warnung zu Community-Geräten bestätigen, wenn es dein Gerät ist.
              </span>
              <span>3. Beim WLAN das angezeigte Netz wählen. Mach das nur in einem Netz, dem du vertraust.</span>
            </div>
          )}
          {state.problem === "other-token" && <div className="osone-settings-note">Gekoppelt ist noch mit einem anderen Token. „Neu koppeln" verwendet das jetzt gespeicherte.</div>}
          {state.problem === "pair-again" && <div className="osone-settings-note">Die gespeicherte Kopplung gilt nicht mehr. Bitte „Koppeln".</div>}

          <label className="osone-muse-check">
            <input
              type="checkbox"
              checked={state.show_tab}
              onChange={(e) => {
                void api("PUT", "muse", { show_tab: e.target.checked }).then(take);
              }}
            />
            Reiter „Muse" in der Leiste zeigen
          </label>

          <div className="osone-settings-hits">
            {onOpenTab && (
              <button type="button" disabled={!state.set_up} onClick={onOpenTab}>
                Reiter Muse öffnen
              </button>
            )}
            {sure ? (
              <>
                <button
                  type="button"
                  className="danger"
                  disabled={working}
                  onClick={() => {
                    setSure(false);
                    void start("muse", "DELETE");
                  }}
                >
                  Wirklich entfernen
                </button>
                <button type="button" onClick={() => setSure(false)}>
                  Doch nicht
                </button>
              </>
            ) : (
              <button type="button" disabled={working || !(state.set_up || state.token)} onClick={() => setSure(true)}>
                Muse entfernen
              </button>
            )}
          </div>
          <div className="osone-settings-note">„Muse entfernen" löscht Dienst, Kopplung und Token von diesem Rechner. Das Paket osone-muse bleibt installiert, bis du es selbst entfernst.</div>
        </>
      )}

      {/* Without the package the line above already says so; the same sentence from the services is not shown twice. */}
      {(step || note || (state.package && state.message)) && (
        <div className="osone-settings-note" role="status">
          {step || note || state.message}
        </div>
      )}
    </div>
  );
}

/** The tab "Muse": typed questions to Muse and its answers, as text. */
export function MuseView({ api, onBack, onSettings, preview = false, changed = 0 }: { api: LocalApi; onBack: () => void; onSettings: () => void; preview?: boolean; changed?: number }) {
  const [state, setState] = useState<MuseState | null>(preview ? SAMPLE : null);
  const [text, setText] = useState("");
  const [waiting, setWaiting] = useState("");
  const [note, setNote] = useState("");
  const end = useRef<HTMLDivElement | null>(null);

  const refresh = useCallback(async () => {
    if (preview) return;
    const next = asMuseState(await api("GET", "muse"));
    if (next) setState(next);
  }, [api, preview]);

  useEffect(() => {
    void refresh();
  }, [refresh, changed]);

  const lines = state?.chat ?? [];
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [lines.length, waiting]);

  const send = async (e: FormEvent) => {
    e.preventDefault();
    const question = text.trim();
    if (!question || waiting) return;
    setText("");
    setNote("");
    setWaiting(question);
    const r = preview ? { ok: true } : await api("POST", "muse/ask", { text: question, wait: 60 });
    setWaiting("");
    if (!r) setNote("OSone antwortet gerade nicht.");
    await refresh();
  };

  const ready = Boolean(state?.enabled && state.set_up && state.paired);
  const why = !state
    ? "Der Stand wird gelesen …"
    : !state.enabled
      ? "Muse ist aus. Einschalten: Einstellungen → KI → Muse einschalten."
      : !state.set_up
        ? "Muse ist noch nicht eingerichtet."
        : !state.paired
          ? "Muse ist noch nicht mit deiner Muse-App gekoppelt."
          : "";

  return (
    <div className="osone-muse">
      <div className="osone-apps-head">
        <div>
          <div className="osone-label" style={{ color: "var(--on-coral-dim)" }}>
            Der Assistent von Meta · läuft bei Meta, nicht auf diesem Rechner
          </div>
          <h2>Muse</h2>
        </div>
        <div className="osone-press-top">
          <span className="osone-muse-pill" data-ok={ready && state?.service}>
            {ready ? (state?.service ? "Muse · verbunden" : "Muse · Dienst läuft nicht") : "Muse · nicht bereit"}
          </span>
          <button type="button" className="osone-pill" onClick={onSettings}>
            Einstellungen
          </button>
          <button type="button" className="osone-pill" onClick={onBack}>
            Schließen
          </button>
        </div>
      </div>

      <section className="osone-muse-chat" aria-label="Frag Muse">
        <div className="osone-muse-chat-head">
          <h3>Frag Muse</h3>
          <small>Nur deine Frage geht an Meta. Ones Gedächtnis, deine Post und deine Dateien gehen nicht mit.</small>
        </div>
        <div className="osone-muse-lines" role="log" aria-live="polite">
          {lines.length === 0 && !waiting && (
            <div className="osone-muse-empty">
              <span className="osone-muse-sign big">
                <Bubble size={30} />
              </span>
              <b>{why || "Noch keine Frage gestellt"}</b>
              <span>{why ? "Das geht in den Einstellungen unter KI." : "Schreib unten eine Frage, oder sag zu One: „Frag Muse: …“. One liest die Antwort dann vor."}</span>
              {why && (
                <button type="button" className="osone-pill-ink primary" onClick={onSettings}>
                  Zu den Einstellungen
                </button>
              )}
            </div>
          )}
          {lines.map((line, i) => (
            <div className="osone-muse-line" data-who={line.who} key={`${line.at ?? i}-${i}`}>
              <small>{line.who === "du" ? "Du" : "Muse · Text von Meta"}</small>
              {line.text && <span>{line.text}</span>}
              {line.note && <em>{line.note}</em>}
            </div>
          ))}
          {waiting && (
            <>
              <div className="osone-muse-line" data-who="du">
                <small>Du</small>
                <span>{waiting}</span>
              </div>
              <div className="osone-muse-wait" role="status">
                Muse antwortet … (wartet bis zu 60 Sekunden)
              </div>
            </>
          )}
          <div ref={end} />
        </div>
        <form className="osone-muse-form" onSubmit={(e) => void send(e)}>
          <input aria-label="Frage an Muse" placeholder="Frage an Muse schreiben …" maxLength={2000} value={text} disabled={!ready && !preview} onChange={(e) => setText(e.target.value)} />
          <button type="submit" disabled={(!ready && !preview) || !text.trim() || Boolean(waiting)}>
            Senden
          </button>
          <button
            type="button"
            className="quiet"
            disabled={lines.length === 0 || Boolean(waiting)}
            onClick={() => {
              void api("DELETE", "muse/chat").then(() => refresh());
            }}
          >
            Liste leeren
          </button>
        </form>
        {note && (
          <div className="osone-muse-wait" role="status">
            {note}
          </div>
        )}
      </section>

      <div className="osone-muse-cards">
        <section>
          <small>Per Stimme</small>
          <b>„Frag Muse: …“</b>
          <span>One schickt den Satz an Muse und liest die Antwort als Ramona oder Jürgen vor. Davor sagt sie: „Muse antwortet:“. Auch „Öffne Muse“ geht.</span>
        </section>
        <section>
          <small>Was Muse in OSone darf</small>
          <b>Zwei Befehle</b>
          <span>Einen Reiter öffnen und eine kurze Zeile im Fenster zeigen. Speichern, löschen, lernen oder Programme starten kann Muse in OSone nicht.</span>
        </section>
        <section>
          <small>Auf diesem Rechner</small>
          <b>Eigenes Konto ohne sudo</b>
          <span>Muses Befehle laufen als „osone-muse“. An deine Dateien kommt dieses Konto nicht. Der Dienst läuft nur, solange OSone offen ist.</span>
        </section>
      </div>
    </div>
  );
}
