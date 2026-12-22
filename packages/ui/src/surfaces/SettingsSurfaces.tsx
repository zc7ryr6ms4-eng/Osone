import { PageHead } from "../components/PageHead";
import { type FormEvent, useState } from "react";
import type { LocalApi } from "../components/LocalApps";
import { MemoryBackup } from "../components/MemoryBackup";
import type { MemoryCategory, MemoryItem } from "../types";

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
    <div className="osone-sheet osone-memory">
      <PageHead title="Was One sich merkt" sub="Nur auf diesem Rechner. Du kannst jeden Eintrag ändern; vergessen heißt wirklich weg.">
        {api && (
          <button type="button" className="osone-pill" aria-pressed={backupOpen} data-active={backupOpen} onClick={() => setBackupOpen((open) => !open)}>
            Sicherung
          </button>
        )}
        <button type="button" className="osone-pill" onClick={onBack}>
          Zurück zum Gespräch
        </button>
      </PageHead>

      {/* Category filter pills */}
      <div className="osone-sheet-tabs">
        <button
          type="button"
          className="osone-pill"
          data-active={cat === "all"}
          onClick={() => setCat("all")}
        >
          Alles ({memories.length})
        </button>
        {MEMORY_META.map((m) => (
          <button
            key={m.key}
            type="button"
            className="osone-pill"
            data-active={cat === m.key}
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
              <div key={mem.id} className="osone-paper-card osone-memory-card">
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
                      <button type="button" className="osone-pill-ink" onClick={() => setEditing(null)}>
                        Abbrechen
                      </button>
                      <button type="submit" className="osone-pill-ink" >
                        Speichern
                      </button>
                    </div>
                  </form>
                ) : (
                  <div className="osone-memory-text">{mem.summary}</div>
                )}
                {mem.detail && <div style={{ font: "300 13px/1.45 var(--font-sans)", color: "var(--ink-dim)" }}>{mem.detail}</div>}
                <div style={{ display: editing?.id === mem.id ? "none" : "flex", justifyContent: "flex-end", gap: 8 }}>
                  {onChange && (
                    <button
                      type="button"
                      className="osone-pill-ink"
                      onClick={() => setEditing({ id: mem.id, text: mem.summary })}
                    >
                      Bearbeiten
                    </button>
                  )}
                  <button
                    type="button"
                    className="osone-pill-ink"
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
      <form className="osone-memory-add" onSubmit={submit}>
        <select
          value={draftCat}
          onChange={(e) => setDraftCat(e.target.value as MemoryCategory)}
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
          placeholder="Etwas, das One sich merken soll …"
        />
        <button type="submit" className="osone-pill">
          Merken
        </button>
      </form>
    </div>
  );
}
