import { useCallback, useEffect, useState } from "react";

/** What GET /osone/system/status returns (local services only). */
export interface SystemStatus {
  assistant_name: string;
  brain_provider: string;
  ollama: { url: string; reachable: boolean; version: string | null; kind: string };
  model: { name: string; installed: boolean; loaded: boolean };
  speech: { url: string; enabled: boolean; reachable: boolean; voice: string; stt_model: string };
  livekit: { url: string; reachable: boolean };
}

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
}: {
  version?: string;
  assistantName: string;
  loadStatus: () => Promise<SystemStatus | null>;
  saveName: (name: string) => Promise<boolean>;
  onClose: () => void;
}) {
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

  const local = status?.brain_provider === "local";
  return (
    <div className="osone-settings" role="dialog" aria-label="Einstellungen">
      <div className="osone-settings-head">
        <strong>Einstellungen</strong>
        <button type="button" onClick={onClose}>
          Schließen
        </button>
      </div>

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

      {failed && <div className="osone-settings-note">Der Status ist nicht abrufbar: Der OSone-Dienst antwortet nicht.</div>}
      {status && (
        <>
          <Row
            label="Ollama"
            ok={local ? status.ollama.reachable : null}
            text={
              !local
                ? "wird nicht verwendet (Cloud-Modell eingestellt)"
                : status.ollama.reachable
                  ? `läuft · Version ${status.ollama.version ?? "?"} · ${status.ollama.kind} · ${status.ollama.url}`
                  : `nicht erreichbar · ${status.ollama.url}`
            }
          />
          <Row
            label="KI-Modell"
            ok={local ? status.model.installed : null}
            text={
              !local
                ? "Cloud-Modell"
                : !status.model.installed
                  ? `${status.model.name} · nicht installiert`
                  : status.model.loaded
                    ? `${status.model.name} · geladen und bereit`
                    : `${status.model.name} · installiert, wird beim nächsten Satz geladen`
            }
          />
          <Row
            label="Sprache"
            ok={status.speech.enabled ? status.speech.reachable : null}
            text={
              !status.speech.enabled
                ? "Cloud-Sprachdienst eingestellt"
                : status.speech.reachable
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
      <div className="osone-settings-note">OSone {version ?? ""} · Der Status kommt nur von diesem Rechner und aktualisiert sich von selbst.</div>
    </div>
  );
}
