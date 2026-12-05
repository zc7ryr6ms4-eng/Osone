import { type FormEvent, useState } from "react";
import type { LocalApi } from "../components/LocalApps";
import { MemoryBackup } from "../components/MemoryBackup";
import { SayChips } from "../components/SayChips";
import type { MemoryCategory, MemoryItem, VoiceSettings } from "../types";

/**
 * Paper 14 — Voice: two-voice presets (Warm / Bright / Grounded Drama 3) + spoken warmth & pace tweaks.
 */
export function VoiceSurface({
  voice,
  onUpdate,
  onSay,
  onBack,
}: {
  voice: VoiceSettings;
  onUpdate: (patch: Partial<VoiceSettings>) => void;
  onSay: (phrase: string) => void;
  onBack: () => void;
}) {
  const presets = [
    { key: "voice_1_warm", name: "Stimme I", desc: "Warm · ruhig · Fish Drama 3", speed: 0.96, temperature: 0.72 },
    { key: "voice_2_bright", name: "Stimme II", desc: "Hell · lebhaft · Fish Drama 3", speed: 1.05, temperature: 0.65 },
    { key: "voice_male", name: "Stimme III", desc: "Geerdet · gelassen · Fish Drama 3", speed: 0.97, temperature: 0.68 },
  ];

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        padding: "52px 56px 96px",
        display: "grid",
        gridTemplateRows: "auto 1fr auto",
        gap: 24,
        maxWidth: 980,
        margin: "0 auto",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end" }}>
        <div>
          <div className="osone-label" style={{ color: "var(--on-coral-dim)" }}>
            14 · Stimme
          </div>
          <h2 style={{ margin: "6px 0 0", font: "200 40px/1.1 var(--font-sans)" }}>Wie sie klingt</h2>
        </div>
        <button type="button" className="osone-pill" onClick={onBack}>
          Zurück zum Gespräch
        </button>
      </div>

      <div style={{ display: "grid", gap: 20, alignContent: "start" }}>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 16 }}>
          {presets.map((p) => {
            const active = voice.voiceKey === p.key;
            return (
              <button
                key={p.key}
                type="button"
                onClick={() => onUpdate({ voiceKey: p.key, speed: p.speed, temperature: p.temperature })}
                className={active ? "osone-paper-card" : "osone-glass"}
                style={{
                  padding: 24,
                  textAlign: "left",
                  cursor: "pointer",
                  display: "grid",
                  gap: 8,
                  border: active ? "2px solid var(--paper)" : undefined,
                }}
              >
                <div className="osone-mono" style={{ fontSize: 11, color: active ? "var(--coral)" : "var(--on-coral-dim)" }}>
                  {active ? "● ACTIVE" : "PRESET"}
                </div>
                <div style={{ font: "300 28px var(--font-sans)" }}>{p.name}</div>
                <div style={{ font: "300 14px var(--font-sans)", opacity: 0.78 }}>{p.desc}</div>
              </button>
            );
          })}
        </div>

        <div className="osone-paper-card" style={{ padding: 26, display: "grid", gridTemplateColumns: "1fr 1fr", gap: 28 }}>
          <label style={{ display: "grid", gap: 10 }}>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span className="osone-label" style={{ color: "var(--ink-dim)" }}>
                Tempo
              </span>
              <span className="osone-mono">{voice.speed.toFixed(2)}×</span>
            </div>
            <input
              type="range"
              min={0.82}
              max={1.18}
              step={0.02}
              value={voice.speed}
              onChange={(e) => onUpdate({ speed: Number(e.target.value) })}
              style={{ accentColor: "var(--coral)" }}
            />
          </label>
          <label style={{ display: "grid", gap: 10 }}>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span className="osone-label" style={{ color: "var(--ink-dim)" }}>
                Wärme / Ausdruck
              </span>
              <span className="osone-mono">{Math.round(voice.temperature * 100)}%</span>
            </div>
            <input
              type="range"
              min={0.45}
              max={0.95}
              step={0.02}
              value={voice.temperature}
              onChange={(e) => onUpdate({ temperature: Number(e.target.value) })}
              style={{ accentColor: "var(--coral)" }}
            />
          </label>
        </div>
      </div>

      <div style={{ display: "flex", justifyContent: "center" }}>
        <SayChips chips={["Etwas wärmer", "Langsamer", "Etwas schneller", "Zurück zum Gespräch"]} onSay={onSay} />
      </div>
    </div>
  );
}

const MEMORY_META: { key: MemoryCategory; label: string; color: string }[] = [
  { key: "people", label: "Menschen", color: "var(--coral)" },
  { key: "places", label: "Orte", color: "var(--teal)" },
  { key: "things_you_love", label: "Was du liebst", color: "var(--mustard)" },
  { key: "things_that_hurt", label: "Was wehtut", color: "var(--plum)" },
  { key: "promises", label: "Versprechen", color: "var(--cobalt)" },
];

/**
 * Paper 15 — Memory Ledger: 5 warm categories with real hard-delete ("Ja, vergiss es" cascade).
 */
export function MemorySurface({
  memories,
  onAdd,
  onChange,
  onForget,
  onBack,
  api,
  preview = false,
}: {
  memories: MemoryItem[];
  onAdd: (category: MemoryCategory, summary: string) => void;
  onChange?: (memoryId: string, summary: string) => Promise<boolean>;
  onForget: (memoryId: string) => void;
  onBack: () => void;
  /** With it, the tab offers backups of the memory (1.0.1). */
  api?: LocalApi;
  preview?: boolean;
}) {
  const [cat, setCat] = useState<MemoryCategory | "all">("all");
  const [backupOpen, setBackupOpen] = useState(false);
  // One entry at a time can be edited in place; "Speichern" writes it to the memory.
  const [editing, setEditing] = useState<{ id: string; text: string; failed?: boolean } | null>(null);
  const saveEdit = async () => {
    if (!editing || !onChange) return;
    const text = editing.text.trim();
    if (!text) return;
    if (await onChange(editing.id, text)) setEditing(null);
    else setEditing({ ...editing, failed: true });
  };
  const [draft, setDraft] = useState("");
  const [draftCat, setDraftCat] = useState<MemoryCategory>("things_you_love");

  const filtered = cat === "all" ? memories : memories.filter((m) => m.category === cat);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!draft.trim()) return;
    onAdd(draftCat, draft.trim());
    setDraft("");
  };

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        padding: "52px 56px 96px",
        display: "grid",
        gridTemplateRows: "auto auto 1fr auto",
        gap: 18,
        maxWidth: 1120,
        margin: "0 auto",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end" }}>
        <div>
          <div className="osone-label" style={{ color: "var(--on-coral-dim)" }}>
            15 · Gedächtnis · Vergessen heißt wirklich weg
          </div>
          <h2 style={{ margin: "6px 0 0", font: "200 40px/1.1 var(--font-sans)" }}>Was sie sich merkt</h2>
        </div>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap", justifyContent: "flex-end" }}>
          {api && (
            <button
              type="button"
              className="osone-pill"
              aria-pressed={backupOpen}
              style={{ background: backupOpen ? "var(--paper)" : undefined, color: backupOpen ? "var(--coral-deep)" : undefined }}
              onClick={() => setBackupOpen((open) => !open)}
            >
              Sicherung
            </button>
          )}
          <button type="button" className="osone-pill" onClick={onBack}>
            Zurück zum Gespräch
          </button>
        </div>
      </div>

      {/* Category filter pills */}
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        <button
          type="button"
          className="osone-pill"
          style={{ background: cat === "all" ? "var(--paper)" : undefined, color: cat === "all" ? "var(--coral-deep)" : undefined }}
          onClick={() => setCat("all")}
        >
          All ({memories.length})
        </button>
        {MEMORY_META.map((m) => (
          <button
            key={m.key}
            type="button"
            className="osone-pill"
            style={{ background: cat === m.key ? "var(--paper)" : undefined, color: cat === m.key ? "var(--coral-deep)" : undefined }}
            onClick={() => setCat(m.key)}
          >
            {m.label}
          </button>
        ))}
      </div>

      {/* Ledger list, with the backups beside it when they are open */}
      <div className="osone-memory-body" data-backup={backupOpen && Boolean(api)}>
      <div
        className="osone-scroll"
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fill, minmax(300px, 1fr))",
          gap: 14,
          alignContent: "start",
        }}
      >
        {filtered.length === 0 ? (
          <div className="osone-glass" style={{ gridColumn: "1 / -1", padding: 32, textAlign: "center" }}>
            <p className="osone-lead" style={{ margin: 0 }}>
              Hier ist noch nichts gespeichert.
            </p>
            <p style={{ margin: "6px 0 0", color: "var(--on-coral-dim)" }}>
              Was es wert ist, behalten zu werden, erscheint hier beim Reden von selbst. Oder füg unten etwas hinzu.
            </p>
          </div>
        ) : (
          filtered.map((mem) => {
            const meta = MEMORY_META.find((m) => m.key === mem.category) ?? MEMORY_META[2];
            const dateStr = new Date(mem.created_at * 1000).toLocaleDateString("de-DE", { month: "short", day: "numeric" });
            return (
              <div key={mem.id} className="osone-paper-card" style={{ padding: "18px 20px", display: "grid", gap: 10 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span className="osone-mono" style={{ fontSize: 10, color: meta.color }}>
                    ● {meta.label}
                  </span>
                  <span className="osone-mono" style={{ fontSize: 10, color: "var(--ink-dim)" }}>
                    {dateStr}
                  </span>
                </div>
                {editing?.id === mem.id ? (
                  <form
                    className="osone-memory-edit"
                    onSubmit={(e) => {
                      e.preventDefault();
                      void saveEdit();
                    }}
                  >
                    <textarea
                      autoFocus
                      rows={3}
                      maxLength={320}
                      aria-label="Eintrag bearbeiten"
                      value={editing.text}
                      onChange={(e) => setEditing({ id: mem.id, text: e.target.value })}
                      onKeyDown={(e) => {
                        if (e.key === "Escape") setEditing(null);
                        if (e.key === "Enter" && !e.shiftKey) {
                          e.preventDefault();
                          void saveEdit();
                        }
                      }}
                    />
                    {editing.failed && <small>Konnte nicht gespeichert werden.</small>}
                    <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
                      <button type="button" className="osone-pill-ink" style={{ fontSize: 12, padding: "5px 12px" }} onClick={() => setEditing(null)}>
                        Abbrechen
                      </button>
                      <button type="submit" className="osone-pill-ink" style={{ fontSize: 12, padding: "5px 12px" }}>
                        Speichern
                      </button>
                    </div>
                  </form>
                ) : (
                  <div style={{ font: "400 16px/1.4 var(--font-sans)", color: "var(--ink)" }}>{mem.summary}</div>
                )}
                {mem.detail && <div style={{ font: "300 13px/1.45 var(--font-sans)", color: "var(--ink-dim)" }}>{mem.detail}</div>}
                <div style={{ display: editing?.id === mem.id ? "none" : "flex", justifyContent: "flex-end", gap: 8 }}>
                  {onChange && (
                    <button
                      type="button"
                      className="osone-pill-ink"
                      style={{ fontSize: 12, padding: "5px 12px" }}
                      onClick={() => setEditing({ id: mem.id, text: mem.summary })}
                    >
                      Bearbeiten
                    </button>
                  )}
                  <button
                    type="button"
                    className="osone-pill-ink"
                    style={{ fontSize: 12, padding: "5px 12px" }}
                    onClick={() => onForget(mem.id)}
                  >
                    Vergessen…
                  </button>
                </div>
              </div>
            );
          })
        )}
      </div>
      {backupOpen && api && <MemoryBackup api={api} preview={preview} />}
      </div>

      {/* Add a moment directly */}
      <form onSubmit={submit} style={{ display: "flex", gap: 10, alignItems: "center" }}>
        <select
          value={draftCat}
          onChange={(e) => setDraftCat(e.target.value as MemoryCategory)}
          style={{
            padding: "10px 14px",
            borderRadius: 999,
            border: "1px solid rgba(255,253,249,0.34)",
            background: "rgba(56,20,10,0.28)",
            color: "var(--paper)",
            font: "400 13px var(--font-sans)",
          }}
        >
          {MEMORY_META.map((m) => (
            <option key={m.key} value={m.key} style={{ color: "#38281e" }}>
              {m.label}
            </option>
          ))}
        </select>
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Etwas, das sie sich merken soll…"
          style={{
            flex: 1,
            padding: "10px 18px",
            borderRadius: 999,
            border: "1px solid rgba(255,253,249,0.34)",
            background: "rgba(255,253,249,0.12)",
            color: "var(--paper)",
            font: "300 15px var(--font-sans)",
            outline: "none",
          }}
        />
        <button type="submit" className="osone-pill">
          Merken
        </button>
      </form>
    </div>
  );
}
