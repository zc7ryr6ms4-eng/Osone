import { Component, type ReactNode, useEffect, useState } from "react";
import { DialMenu } from "./DialMenu";
import type { Horizon, WaveTab } from "./Horizon";
import type { ActiveSurface, PendingAction, RememberedShimmer, UndoToast } from "../types";

/**
 * Paper S2 Modals — unified overlay for asking (`shared`), interrupting (`triage`),
 * computer confirmation (`computer`), and high-stakes read-back (`money` / `forget`).
 */
export function PendingActionModal({
  action,
  onRespond,
}: {
  action: PendingAction;
  onRespond: (actionId: string, choice: string) => void;
}) {
  const highStakes = action.stakes === "money" || action.stakes === "forget";
  const eyebrow =
    action.stakes === "forget"
      ? "Wirklich weg · Bestätigung mit Vorlesen"
      : action.stakes === "money"
        ? "Geld · Bestätigung mit Vorlesen"
        : action.source === "web"
            ? "Internet · braucht dein OK"
            : action.stakes === "computer"
              ? "Dein Ubuntu · begrenzte Aktion"
          : action.source === "triage"
            ? "Dringende Unterbrechung"
            : "Ich frage dich zuerst";

  return (
    <div
      role="dialog"
      aria-modal="true"
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(32, 12, 6, 0.52)",
        backdropFilter: "blur(10px)",
        display: "grid",
        placeItems: "center",
        padding: 32,
        zIndex: 50,
      }}
    >
      <div
        className="osone-paper-card osone-fade"
        style={{
          width: "100%",
          maxWidth: 540,
          padding: 30,
          display: "grid",
          gap: 18,
          border: highStakes ? "2px solid var(--crimson)" : undefined,
        }}
      >
        <div className="osone-mono" style={{ fontSize: 11, color: highStakes ? "var(--crimson)" : "var(--coral)" }}>
          {eyebrow}
        </div>
        <h3 style={{ margin: 0, font: "300 28px/1.2 var(--font-sans)", color: "var(--ink)" }}>{action.title}</h3>
        {action.summaryLines.length > 0 && (
          <div
            style={{
              padding: "14px 16px",
              borderRadius: 14,
              background: highStakes ? "rgba(168, 39, 60, 0.06)" : "rgba(237, 215, 189, 0.44)",
              display: "grid",
              gap: 8,
            }}
          >
            {action.summaryLines.map((line) => (
              <div key={line} style={{ font: "400 15px/1.45 var(--font-sans)", color: "var(--ink)" }}>
                {line}
              </div>
            ))}
          </div>
        )}
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginTop: 4 }}>
          {action.options.map((opt, idx) => {
            const isDanger = highStakes && idx === 0;
            const isPrimary = !highStakes && idx === 0;
            return (
              <button
                key={opt.choice}
                type="button"
                className={`osone-pill-ink ${isDanger ? "danger" : isPrimary ? "primary" : ""}`}
                onClick={() => onRespond(action.id, opt.choice)}
              >
                “{opt.phrase}”
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}

/** 60-second Undo Toast ("4 Newsletter im Papierkorb · Sag »Mach das rückgängig«"). */
export function UndoToastBar({ toast, onUndo }: { toast: UndoToast; onUndo: (id: string) => void }) {
  const [remaining, setRemaining] = useState(() => Math.max(0, Math.ceil(toast.expiresAt - Date.now() / 1000)));
  useEffect(() => {
    const id = window.setInterval(() => {
      setRemaining(Math.max(0, Math.ceil(toast.expiresAt - Date.now() / 1000)));
    }, 500);
    return () => window.clearInterval(id);
  }, [toast.expiresAt]);
  if (remaining <= 0) return null;

  return (
    <div
      className="osone-fade"
      style={{
        position: "fixed",
        bottom: 146, // above the waves
        left: "50%",
        transform: "translateX(-50%)",
        display: "flex",
        alignItems: "center",
        gap: 14,
        padding: "10px 16px 10px 20px",
        borderRadius: 999,
        background: "var(--paper)",
        color: "var(--ink)",
        boxShadow: "0 14px 40px rgba(32, 12, 6, 0.3)",
        zIndex: 45,
      }}
    >
      <span style={{ font: "400 14px var(--font-sans)" }}>{toast.label}</span>
      <span className="osone-mono" style={{ fontSize: 11, color: "var(--ink-dim)" }}>
        {remaining}s
      </span>
      <button
        type="button"
        className="osone-pill-ink primary"
        style={{ padding: "5px 12px", fontSize: 12 }}
        onClick={() => onUndo(toast.id)}
      >
        “Mach das rückgängig”
      </button>
    </div>
  );
}

/** Tactile "Remembered" shimmer when a new moment is saved into the Memory Ledger. */
export function RememberedShimmerBadge({ shimmer }: { shimmer: RememberedShimmer }) {
  return (
    <div
      className="osone-toast"
      style={{
        background: "rgba(255, 253, 249, 0.22)",
        border: "1px solid rgba(255, 253, 249, 0.45)",
        animation: "osone-fade 300ms var(--ease-soft) both, osone-pulse-ring 1.8s ease-out infinite",
      }}
    >
      ✦ Remembered · {shimmer.summary.slice(0, 48)}
    </div>
  );
}

type ExtraTab = "day" | "diary" | "notes" | "weather" | "office" | "browser" | "press" | "deliveries" | "games" | "music" | "mail1";
type DockEntry =
  | { label: string; surface: ActiveSurface }
  | { label: string; extra: ExtraTab }
  | { label: string; program: "messages" | "spotify" };

/** The menu: four dials with their names (4.0.0; since 6.1.0 one subject for each dial), the first half left of the dial from
 * the bottom up, the rest right of it from the top down. Gedächtnis, Einstellungen and the microphone stand at the last one. "Start" is not in the menu; One opens
 * it by voice. */
const DOCK: DockEntry[][] = [
  // Talking and writing: One, people, what arrives.
  [
    { label: "Messages", program: "messages" },
    { label: "Chat", surface: "made_just_now" },
    { label: "Reden", surface: "conversation" },
    { label: "Post", surface: "inbox_cascade" },
    { label: "MAIL-1", extra: "mail1" },
    { label: "Lieferungen", extra: "deliveries" },
  ],
  // The day.
  [
    { label: "Tagebuch", extra: "diary" },
    { label: "Tag", extra: "day" },
    { label: "Notizen", extra: "notes" },
    { label: "Wetter", extra: "weather" },
    { label: "Presse", extra: "press" },
  ],
  // Leisure.
  [
    { label: "Spotify", program: "spotify" },
    { label: "Musik", extra: "music" },
    { label: "Photos", surface: "her_computer" },
    { label: "Spiele", extra: "games" },
    { label: "Browser", extra: "browser" },
  ],
  // Programs, and One herself: the swarm lies opposite her memory.
  [
    { label: "Office", extra: "office" },
    { label: "Apps", surface: "connectors" },
    { label: "Schwarm", surface: "swarm" },
  ],
];

/** What stands small behind a name; `light` marks something new. */
export type DockHints = Record<string, { text: string; light?: boolean } | undefined>;

/** The menu, so every page is reachable by voice OR pointer. */
export function AmbientDock({
  horizon,
  hints = {},
  corner,
  covered = false,
  onUncover,
  active,
  onSelect,
  browserOpen = false,
  onBrowser,
  dayOpen = false,
  onDay,
  officeOpen = false,
  onOffice,
  weatherOpen = false,
  onWeather,
  pressOpen = false,
  onPress,
  deliveriesOpen = false,
  onDeliveries,
  gamesOpen = false,
  onGames,
  diaryOpen = false,
  onDiary,
  notesOpen = false,
  onNotes,
  musicOpen = false,
  onMusic,
  mail1Open = false,
  onMail1,
  onProgram,
}: {
  horizon: Horizon;
  hints?: DockHints;
  /** Gedächtnis, Einstellungen, Mikrofon. */
  corner: WaveTab[];
  /** Einstellungen lie over the page: no other tab is shown as open, and choosing one closes them. */
  covered?: boolean;
  onUncover?: () => void;
  active: ActiveSurface;
  onSelect: (s: ActiveSurface) => void;
  browserOpen?: boolean;
  onBrowser?: () => void;
  dayOpen?: boolean;
  onDay?: () => void;
  officeOpen?: boolean;
  onOffice?: () => void;
  weatherOpen?: boolean;
  onWeather?: () => void;
  pressOpen?: boolean;
  onPress?: () => void;
  deliveriesOpen?: boolean;
  onDeliveries?: () => void;
  gamesOpen?: boolean;
  onGames?: () => void;
  diaryOpen?: boolean;
  onDiary?: () => void;
  notesOpen?: boolean;
  onNotes?: () => void;
  musicOpen?: boolean;
  onMusic?: () => void;
  mail1Open?: boolean;
  onMail1?: () => void;
  onProgram?: (tab: "messages" | "spotify") => void;
}) {
  const extras = {
    day: { open: dayOpen, toggle: onDay },
    weather: { open: weatherOpen, toggle: onWeather },
    office: { open: officeOpen, toggle: onOffice },
    browser: { open: browserOpen, toggle: onBrowser },
    press: { open: pressOpen, toggle: onPress },
    deliveries: { open: deliveriesOpen, toggle: onDeliveries },
    games: { open: gamesOpen, toggle: onGames },
    diary: { open: diaryOpen, toggle: onDiary },
    notes: { open: notesOpen, toggle: onNotes },
    music: { open: musicOpen, toggle: onMusic },
    mail1: { open: mail1Open, toggle: onMail1 },
  };
  const anyExtra = dayOpen || weatherOpen || officeOpen || browserOpen || pressOpen || deliveriesOpen || gamesOpen || diaryOpen || notesOpen || musicOpen || mail1Open;
  const rows = DOCK.map((row) =>
    row.map((entry): WaveTab => {
      const base = { key: entry.label.toLowerCase(), label: entry.label, hint: hints[entry.label]?.text, light: hints[entry.label]?.light };
      if ("surface" in entry) return { ...base, active: active === entry.surface && !anyExtra && !covered, onSelect: () => { onUncover?.(); onSelect(entry.surface); } };
      // Starts a program of its own (Whatsie, Spotify); no page of the window belongs to it.
      if ("program" in entry) return { ...base, active: false, onSelect: () => onProgram?.(entry.program) };
      const extra = extras[entry.extra];
      return { ...base, active: extra.open && !covered, onSelect: () => {
        onUncover?.();
        // The page under the settings is already the chosen one: uncovering it is enough.
        if (!(covered && extra.open)) extra.toggle?.();
      } };
    }),
  );
  return <DialMenu horizon={horizon} rows={rows} corner={corner} />;
}


/** Keeps one broken screen from blanking the whole app: shows what went wrong and a way back. */
export class SurfaceBoundary extends Component<{ name: string; onBack: () => void; children: ReactNode }, { error: string | null }> {
  state: { error: string | null } = { error: null };

  static getDerivedStateFromError(error: unknown): { error: string } {
    return { error: error instanceof Error ? `${error.name}: ${error.message}` : String(error) };
  }

  componentDidUpdate(prev: { name: string }): void {
    if (prev.name !== this.props.name && this.state.error) this.setState({ error: null });
  }

  render(): ReactNode {
    if (!this.state.error) return this.props.children;
    return (
      <div style={{ position: "fixed", inset: 0, display: "grid", placeContent: "center", gap: 14, padding: 40, textAlign: "center" }}>
        <h2 style={{ margin: 0, font: "200 34px/1.1 var(--font-sans)" }}>Diese Ansicht hat einen Fehler</h2>
        <code style={{ maxWidth: 720, whiteSpace: "pre-wrap", opacity: 0.85 }}>{this.state.error}</code>
        <div>
          <button type="button" className="osone-pill" onClick={this.props.onBack}>
            Zurück zum Gespräch
          </button>
        </div>
      </div>
    );
  }
}
