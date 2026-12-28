import { type ReactNode, useCallback, useEffect, useState } from "react";

/** What GET /osone/system/status returns (local services only). */
export interface SystemStatus {
  assistant_name: string;
  ollama: { url: string; reachable: boolean; version: string | null; kind: string };
  model: { name: string; installed: boolean; loaded: boolean };
  speech: { url: string; reachable: boolean; voice: string; stt_model: string };
  livekit: { url: string; reachable: boolean };
}

export type SettingsTab = "allgemein" | "ki" | "stimme" | "wetter" | "presse" | "musik" | "mail1" | "lieferungen" | "gedaechtnis" | "konten" | "schluessel" | "display" | "ubuntu";

/** The tabs of Einstellungen, in their order: key, name, what is in it. */
export const SETTINGS_TABS: [SettingsTab, string, string][] = [
  ["allgemein", "Allgemein", "Name, Zustand der Dienste, Version"],
  ["konten", "Meine Angaben", "Name, Ort, E-Mail, Kalender, Schutz"],
  ["schluessel", "Schlüssel", "Kopieren, Wochensicherung"],
  ["display", "Display", "Hintergrund, eigene Bilder"],
  ["ki", "KI", "Das Modell auf diesem Rechner"],
  ["stimme", "Stimme", "Sprachausgabe, Jürgen, Hörprobe"],
  ["wetter", "Wetter", "Ort"],
  ["presse", "Presse", "10 Quellen, stündlich neu"],
  ["musik", "Musik", "MMP-1, Ordner, CD-Import"],
  ["mail1", "MAIL-1", "Postfächer, Server, Signatur"],
  ["lieferungen", "Lieferungen", "Anmeldung bei Amazon und DHL"],
  ["gedaechtnis", "Gedächtnis", "Gelerntes, Sicherung"],
  ["ubuntu", "Mein Ubuntu", "Steuerung des Rechners"],
];

function Row({ label, ok, text }: { label: string; ok: boolean | null; text: string }) {
  return (
    <div className="osone-settings-row">
      <span className={`osone-settings-dot ${ok === null ? "" : ok ? "ok" : "bad"}`} />
      <span className="osone-settings-label">{label}</span>
      <span>{text}</span>
    </div>
  );
}

/**
 * Einstellungen: the assistant's name, and the state of Ollama, the language model, speech and
 * audio on this computer. The status refreshes every few seconds while the panel is open.
 */
export function SettingsPanel({
  version,
  assistantName,
  loadStatus,
  saveName,
  onClose,
  tabs,
  startTab = "allgemein",
}: {
  version?: string;
  assistantName: string;
  loadStatus: () => Promise<SystemStatus | null>;
  saveName: (name: string) => Promise<boolean>;
  onClose: () => void;
  /** What the tabs beyond Allgemein and KI hold: voice, weather place, press sources, memory, accounts, Mein Ubuntu. */
  tabs?: Partial<Record<SettingsTab, ReactNode>>;
  startTab?: SettingsTab;
}) {
  const [tab, setTab] = useState<SettingsTab>(startTab);
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [failed, setFailed] = useState(false);
  const [name, setName] = useState(assistantName);
  const [saved, setSaved] = useState<"" | "ok" | "error">("");

  const refresh = useCallback(async () => {
    const next = await loadStatus();
    setStatus(next);
    setFailed(next === null);
  }, [loadStatus]);

  useEffect(() => {
    void refresh();
    const id = setInterval(() => void refresh(), 4000);
    return () => clearInterval(id);
  }, [refresh]);

  return (
    <div className="osone-sheet osone-settings" role="dialog" aria-label="Einstellungen">
      <div className="osone-settings-head">
        <div>
          <h2>Einstellungen</h2>
          <p>Alles an einem Ort, in dreizehn Bereichen.</p>
        </div>
        <span style={{ display: "flex", gap: 8 }}>
          <button type="button" title="Beendet OSone und die KI-Dienste (auch Strg+Q). Vollbild an/aus: F11" onClick={() => window.close()}>
            OSone beenden
          </button>
          <button type="button" onClick={onClose}>
            Schließen
          </button>
        </span>
      </div>

      <div className="osone-settings-tabs" role="tablist" aria-label="Bereiche der Einstellungen">
        {SETTINGS_TABS.map(([key, label, sub]) => (
          <button type="button" role="tab" key={key} aria-selected={tab === key} data-active={tab === key} onClick={() => setTab(key)}>
            <b>{label}</b>
            <small>{sub}</small>
          </button>
        ))}
      </div>

      <div className="osone-settings-pane" role="tabpanel" data-tab={tab}>
      {tab === "allgemein" && (
      <form
        className="osone-settings-name"
        onSubmit={(e) => {
          e.preventDefault();
          const next = name.trim();
          if (!next) return;
          void saveName(next).then((ok) => setSaved(ok ? "ok" : "error"));
        }}
      >
        <label htmlFor="osone-ai-name">Name der KI</label>
        <input
          id="osone-ai-name"
          value={name}
          maxLength={24}
          onChange={(e) => {
            setName(e.target.value);
            setSaved("");
          }}
        />
        <button type="submit" disabled={!name.trim() || name.trim() === assistantName}>
          Speichern
        </button>
        {saved === "ok" && <span>Gespeichert. Gilt ab dem nächsten Satz.</span>}
        {saved === "error" && <span>Konnte nicht gespeichert werden.</span>}
      </form>
      )}

      {tab === "ki" && status && (
        <div className="osone-settings-brain">
          <strong>Welche KI antwortet?</strong>
          <div>
            Das Modell <b>{status.model.name}</b> auf diesem Rechner. Es ist die einzige KI in OSone: Kein Satz und kein
            Eintrag aus deinem Gedächtnis geht an einen KI-Dienst im Internet.
          </div>
          <Row
            label="KI-Modell"
            ok={status.model.installed}
            text={
              !status.model.installed
                ? `${status.model.name} · nicht installiert`
                : status.model.loaded
                  ? `${status.model.name} · geladen und bereit`
                  : `${status.model.name} · installiert, wird beim nächsten Satz geladen`
            }
          />
          <Row
            label="Ollama"
            ok={status.ollama.reachable}
            text={
              status.ollama.reachable
                ? `läuft · Version ${status.ollama.version ?? "?"} · ${status.ollama.kind} · ${status.ollama.url}`
                : `nicht erreichbar · ${status.ollama.url}`
            }
          />
          <div className="osone-settings-note">
            Ins Internet geht One nur, um etwas nachzuschlagen: Websuche, Wetter, Presse, Post. Spracherkennung und Stimme
            laufen ebenfalls auf diesem Rechner.
          </div>
        </div>
      )}

      {(tab === "allgemein" || tab === "ki") && failed && <div className="osone-settings-note">Der Status ist nicht abrufbar: Der OSone-Dienst antwortet nicht.</div>}
      {tab === "allgemein" && status && (
        <>
          <Row
            label="Ollama"
            ok={status.ollama.reachable}
            text={
              status.ollama.reachable
                ? `läuft · Version ${status.ollama.version ?? "?"} · ${status.ollama.kind} · ${status.ollama.url}`
                : `nicht erreichbar · ${status.ollama.url}`
            }
          />
          <Row
            label="KI-Modell"
            ok={status.model.installed}
            text={
              !status.model.installed
                ? `${status.model.name} · nicht installiert`
                : status.model.loaded
                  ? `${status.model.name} · geladen und bereit`
                  : `${status.model.name} · installiert, wird beim nächsten Satz geladen`
            }
          />
          <Row
            label="Sprache"
            ok={status.speech.reachable}
            text={
              status.speech.reachable
                ? `läuft · Stimme ${status.speech.voice || "?"} · Erkennung ${status.speech.stt_model || "?"}`
                : "Sprachdienst nicht erreichbar"
            }
          />
          <Row
            label="Audio"
            ok={status.livekit.url ? status.livekit.reachable : false}
            text={!status.livekit.url ? "nicht eingerichtet" : status.livekit.reachable ? "Audio-Server läuft" : "Audio-Server nicht erreichbar"}
          />
        </>
      )}
      {tab !== "allgemein" && tab !== "ki" && tabs?.[tab]}
      {tab === "allgemein" && (
      <>
      <div className="osone-settings-note">OSone {version ?? ""} · Der Status kommt nur von diesem Rechner und aktualisiert sich von selbst.</div>
      <div className="osone-settings-section osone-settings-credit">
        <span className="osone-settings-label">Ursprung</span>
        <span>
          Erster Entwickler: <b>Nick Vasilescu</b> · GitHub: nickvasilescu · Ursprungsprojekt os1-her, MIT-Lizenz
        </span>
        <span>Ein Dank an Nick Vasilescu, dass er dieses Projekt zur Weiterentwicklung bereitgestellt hat.</span>
      </div>
      </>
      )}
      </div>
    </div>
  );
}
