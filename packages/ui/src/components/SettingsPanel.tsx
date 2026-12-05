import { type ReactNode, useCallback, useEffect, useState } from "react";

/** What GET /osone/system/status returns (local services only). */
export interface SystemStatus {
  assistant_name: string;
  brain_provider: string;
  ollama: { url: string; reachable: boolean; version: string | null; kind: string };
  model: { name: string; installed: boolean; loaded: boolean };
  speech: { url: string; enabled: boolean; reachable: boolean; voice: string; stt_model: string };
  livekit: { url: string; reachable: boolean };
  brain: { provider: "local" | "claude"; claude_model: string; has_key: boolean; key_hint: string; local_model?: string };
}

/** A model installed in Ollama on this computer. */
export interface LocalModel {
  name: string;
  size_gb: number;
  parameters: string;
}

export interface BrainPatch {
  provider?: "local" | "claude";
  claude_model?: string;
  api_key?: string;
  local_model?: string;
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
  saveBrain,
  testBrain,
  loadLocalModels,
  onClose,
  children,
}: {
  version?: string;
  assistantName: string;
  loadStatus: () => Promise<SystemStatus | null>;
  saveName: (name: string) => Promise<boolean>;
  saveBrain: (patch: BrainPatch) => Promise<boolean>;
  testBrain: () => Promise<{ ok: boolean; message: string } | null>;
  /** The models installed in Ollama on this computer; with it, the local model can be chosen (1.0.1). */
  loadLocalModels?: () => Promise<LocalModel[] | null>;
  onClose: () => void;
  /** Further sections: the place for the weather, and the way to Mein Ubuntu and Stimme. */
  children?: ReactNode;
}) {
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [failed, setFailed] = useState(false);
  const [name, setName] = useState(assistantName);
  const [saved, setSaved] = useState<"" | "ok" | "error">("");
  const [apiKey, setApiKey] = useState("");
  const [model, setModel] = useState("");
  const [brainNote, setBrainNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [localModels, setLocalModels] = useState<LocalModel[]>([]);

  useEffect(() => {
    if (!loadLocalModels) return;
    let alive = true;
    void loadLocalModels().then((items) => {
      if (alive && items) setLocalModels(items);
    });
    return () => {
      alive = false;
    };
  }, [loadLocalModels]);

  const chooseLocalModel = async (local_model: string) => {
    setBusy(true);
    const ok = await saveBrain({ local_model });
    setBrainNote(
      ok
        ? `One antwortet ab dem nächsten Satz mit ${local_model}. Der erste Satz dauert länger, weil das Modell geladen wird.`
        : `${local_model} konnte nicht gewählt werden. Ist es in Ollama installiert?`,
    );
    await refresh();
    setBusy(false);
  };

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

  const choose = async (provider: "local" | "claude") => {
    setBusy(true);
    const ok = await saveBrain({ provider });
    setBrainNote(
      !ok
        ? "Die Auswahl konnte nicht gespeichert werden."
        : provider === "local"
          ? "One antwortet ab dem nächsten Satz lokal."
          : status?.brain.has_key
            ? "One antwortet ab dem nächsten Satz online mit Claude."
            : "Online gewählt. Es fehlt noch der API-Schlüssel.",
    );
    await refresh();
    setBusy(false);
  };

  const saveOnline = async () => {
    setBusy(true);
    const patch: BrainPatch = {};
    if (apiKey.trim()) patch.api_key = apiKey.trim();
    if (model.trim()) patch.claude_model = model.trim();
    const ok = await saveBrain(patch);
    setBrainNote(ok ? "Gespeichert." : "Konnte nicht gespeichert werden.");
    if (ok) {
      setApiKey("");
      setModel("");
    }
    await refresh();
    setBusy(false);
  };

  const runTest = async () => {
    setBusy(true);
    setBrainNote("Teste die Verbindung zu Anthropic …");
    const res = await testBrain();
    setBrainNote(res ? res.message : "Der Test konnte nicht gestartet werden.");
    setBusy(false);
  };

  const local = status?.brain_provider === "local";
  return (
    <div className="osone-settings" role="dialog" aria-label="Einstellungen">
      <div className="osone-settings-head">
        <strong>Einstellungen</strong>
        <span style={{ display: "flex", gap: 8 }}>
          <button type="button" title="Beendet OSone und die KI-Dienste (auch Strg+Q). Vollbild an/aus: F11" onClick={() => window.close()}>
            OSone beenden
          </button>
          <button type="button" onClick={onClose}>
            Schließen
          </button>
        </span>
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

      {status && (
        <div className="osone-settings-brain">
          <strong>Welche KI antwortet?</strong>
          <label>
            <input
              type="radio"
              name="osone-brain"
              checked={status.brain.provider === "local"}
              disabled={busy}
              onChange={() => void choose("local")}
            />
            Lokal auf diesem Rechner ({status.model.name}). Nichts verlässt den Rechner.
          </label>
          {localModels.length > 0 && (
            <div className="osone-settings-local-model">
              <label htmlFor="osone-local-model">Lokales Modell</label>
              <select
                id="osone-local-model"
                value={localModels.some((m) => m.name === status.model.name) ? status.model.name : ""}
                disabled={busy}
                onChange={(e) => {
                  if (e.target.value) void chooseLocalModel(e.target.value);
                }}
              >
                {!localModels.some((m) => m.name === status.model.name) && <option value="">{status.model.name} (nicht installiert)</option>}
                {localModels.map((m) => (
                  <option key={m.name} value={m.name}>
                    {m.name}
                    {m.size_gb > 0 ? ` · ${m.size_gb.toLocaleString("de-DE")} GB` : ""}
                  </option>
                ))}
              </select>
              <small>Zur Wahl steht, was in Ollama auf diesem Rechner installiert ist. Größere Modelle antworten klüger, aber langsamer.</small>
            </div>
          )}
          <label>
            <input
              type="radio"
              name="osone-brain"
              checked={status.brain.provider === "claude"}
              disabled={busy}
              onChange={() => void choose("claude")}
            />
            Online mit Claude. Jeder Satz und dein Gedächtnis gehen dafür an Anthropic.
          </label>
          <form
            className="osone-settings-name"
            onSubmit={(e) => {
              e.preventDefault();
              void saveOnline();
            }}
          >
            <label htmlFor="osone-claude-key">API-Schlüssel</label>
            <input
              id="osone-claude-key"
              type="password"
              autoComplete="off"
              value={apiKey}
              placeholder={status.brain.has_key ? `gespeichert ${status.brain.key_hint}` : "sk-ant-…"}
              onChange={(e) => setApiKey(e.target.value)}
              style={{ width: 210 }}
            />
            <label htmlFor="osone-claude-model">Modell</label>
            <input
              id="osone-claude-model"
              value={model}
              placeholder={status.brain.claude_model}
              onChange={(e) => setModel(e.target.value)}
              style={{ width: 150 }}
            />
            <button type="submit" disabled={busy || (!apiKey.trim() && !model.trim())}>
              Speichern
            </button>
            <button type="button" disabled={busy || !status.brain.has_key} onClick={() => void runTest()}>
              Verbindung testen
            </button>
          </form>
          <div className="osone-settings-note">
            Für die Online-KI brauchst du einen API-Schlüssel aus der Claude Console von Anthropic (ein eigenes Konto mit
            Guthaben, getrennt von einem claude.ai-Abo). Der Schlüssel wird nur auf diesem Rechner gespeichert.
            Spracherkennung und Stimme bleiben in beiden Fällen lokal.
          </div>
          {brainNote && <div className="osone-settings-note">{brainNote}</div>}
        </div>
      )}

      {failed && <div className="osone-settings-note">Der Status ist nicht abrufbar: Der OSone-Dienst antwortet nicht.</div>}
      {status && (
        <>
          <Row
            label="Ollama"
            ok={local ? status.ollama.reachable : null}
            text={
              !local
                ? "wird gerade nicht verwendet (Online-KI gewählt)"
                : status.ollama.reachable
                  ? `läuft · Version ${status.ollama.version ?? "?"} · ${status.ollama.kind} · ${status.ollama.url}`
                  : `nicht erreichbar · ${status.ollama.url}`
            }
          />
          <Row
            label="KI-Modell"
            ok={local ? status.model.installed : status.brain.has_key}
            text={
              !local
                ? `Claude online · ${status.brain.claude_model}${status.brain.has_key ? "" : " · API-Schlüssel fehlt"}`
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
      {children}
      <div className="osone-settings-note">OSone {version ?? ""} · Der Status kommt nur von diesem Rechner und aktualisiert sich von selbst.</div>
      <div className="osone-settings-section osone-settings-credit">
        <span className="osone-settings-label">Ursprung</span>
        <span>
          Erster Entwickler: <b>Nick Vasilescu</b> · GitHub: nickvasilescu · Ursprungsprojekt os1-her, MIT-Lizenz
        </span>
        <span>Ein Dank an Nick Vasilescu, dass er dieses Projekt zur Weiterentwicklung bereitgestellt hat.</span>
      </div>
    </div>
  );
}
