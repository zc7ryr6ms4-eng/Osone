import { Component, type ReactNode, useEffect, useState } from "react";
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
        : action.source === "claude"
          ? "Claude · braucht dein OK"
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
        bottom: 72,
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

const DOCK_ITEMS: { surface: ActiveSurface; label: string }[] = [
  { surface: "conversation", label: "Reden" },
  { surface: "home", label: "Start" },
  { surface: "inbox_cascade", label: "Post" },
  { surface: "her_computer", label: "Photos" },
  { surface: "your_computer", label: "Mein Ubuntu" },
  { surface: "swarm", label: "Schwarm" },
  { surface: "made_just_now", label: "Karten" },
  { surface: "memory", label: "Gedächtnis" },
  { surface: "connectors", label: "Apps" },
  { surface: "voice_picker", label: "Stimme" },
];

/** Quiet bottom whisper dock so every Paper surface is reachable by voice OR pointer. */
export function AmbientDock({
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
}: {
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
}) {
  return (
    <nav className="osone-dock" aria-label="OSone-Oberflächen">
      {DOCK_ITEMS.map((item) => (
        <button
          key={item.surface}
          type="button"
          data-active={active === item.surface && !browserOpen && !dayOpen && !officeOpen && !weatherOpen}
          onClick={() => onSelect(item.surface)}
        >
          {item.label}
        </button>
      ))}
      {onWeather && (
        <button type="button" data-active={weatherOpen} onClick={onWeather}>
          Wetter
        </button>
      )}
      {onOffice && (
        <button type="button" data-active={officeOpen} onClick={onOffice}>
          Office
        </button>
      )}
      {onDay && (
        <button type="button" data-active={dayOpen && !officeOpen} onClick={onDay}>
          Dein Tag
        </button>
      )}
      {onBrowser && (
        <button type="button" data-active={browserOpen && !dayOpen} onClick={onBrowser}>
          Browser
        </button>
      )}
    </nav>
  );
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
