import { Presence, type PresenceState } from "../components/Presence";
import { SayChips } from "../components/SayChips";
import type { ActiveSurface, MoodState, WorkItem } from "../types";

type Levels = { current: { agent: number; user: number } };

const SHAPE_COLORS = ["#fffdf9", "#edd7bd", "#d9a53a", "#8fa88f", "#4a78c8", "#8a5866"];

/**
 * Paper 06 — Desktop Home: calm coral horizon with softly drifting translucent shapes,
 * one per active background run. Never cluttered; voice stays front and center.
 */
export function HomeSurface({
  runs,
  mood,
  presence,
  levels,
  onOpenSurface,
  onSay,
  assistantName = "One",
}: {
  assistantName?: string;
  runs: WorkItem[];
  mood: MoodState;
  presence: PresenceState;
  levels: Levels;
  onOpenSurface: (s: ActiveSurface) => void;
  onSay: (phrase: string) => void;
}) {
  const activeRuns = runs.filter((r) => r.status === "running" || r.status === "waiting");
  return (
    <div style={{ position: "fixed", inset: 0, display: "grid", placeItems: "center", padding: "64px 56px 96px" }}>
      {/* Top corners */}
      <div className="osone-label" style={{ position: "fixed", top: 44, left: 52, display: "flex", gap: 12, alignItems: "center" }}>
        <span style={{ width: 7, height: 7, borderRadius: "50%", background: "var(--paper)" }} />
        <span>{assistantName}</span>
        <span style={{ color: "var(--on-coral-dim)" }}>
          {activeRuns.length > 0 ? `${activeRuns.length} running` : "Ruhiger Horizont"}
        </span>
      </div>
      <div className="osone-mono" style={{ position: "fixed", top: 44, right: 52, color: "var(--on-coral-dim)" }}>
        Warmth {Math.round(mood.warmth * 100)}%
      </div>

      {/* Floating translucent shapes representing active work */}
      <div
        style={{
          position: "relative",
          width: "100%",
          maxWidth: 1080,
          display: "grid",
          // One column exactly as wide as this block: a row that is wider (the suggestions) overflows
          // evenly to both sides instead of widening the column and pushing everything off centre.
          gridTemplateColumns: "minmax(0, 1fr)",
          justifyItems: "center",
          gap: 28,
        }}
      >
        <Presence state={presence} getLevel={() => levels.current.agent} size={340} />

        {activeRuns.length > 0 ? (
          <div
            data-home="above"
            style={{
              display: "flex",
              flexWrap: "wrap",
              justifyContent: "center",
              gap: 20,
              maxWidth: 920,
            }}
          >
            {activeRuns.map((run, idx) => {
              const accent = SHAPE_COLORS[idx % SHAPE_COLORS.length];
              const isCircle = idx % 2 === 0;
              return (
                <button
                  key={run.id}
                  type="button"
                  onClick={() => onOpenSurface("swarm")}
                  className="osone-glass"
                  style={{
                    padding: "16px 22px",
                    borderRadius: isCircle ? 999 : 24,
                    display: "flex",
                    alignItems: "center",
                    gap: 14,
                    cursor: "pointer",
                    animation: `osone-float ${4.2 + idx * 0.7}s ease-in-out infinite`,
                    textAlign: "left",
                  }}
                >
                  <span
                    style={{
                      width: 12,
                      height: 12,
                      borderRadius: isCircle ? "50%" : 3,
                      background: accent,
                      boxShadow: `0 0 12px ${accent}`,
                      flexShrink: 0,
                    }}
                  />
                  <div>
                    <div style={{ font: "400 15px/1.25 var(--font-sans)", color: "var(--paper)" }}>{run.label}</div>
                    <div className="osone-mono" style={{ fontSize: 10, color: "var(--on-coral-dim)", marginTop: 3 }}>
                      {run.status === "waiting" ? "Braucht dein OK" : "Arbeitet im Hintergrund"}
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        ) : (
          <p data-home="above" className="osone-lead" style={{ margin: 0, color: "var(--on-coral-dim)", textAlign: "center" }}>
            Alles ist ruhig. Sprich einfach, wenn du so weit bist.
          </p>
        )}

        {/* The horizon line: always between the line above (her work, or the calm sentence) and the
            suggestions below. It is part of the layout, so it keeps its place at every window size. */}
        <div style={{ position: "relative", width: "100%", height: 1 }}>
          {/* As wide as the window, but outside the layout's width, so it cannot push the rows sideways. */}
          <div
            data-home="line"
            style={{
              position: "absolute",
              top: 0,
              left: "50%",
              width: "100vw",
              height: 1,
              transform: "translateX(-50%)",
              background: "linear-gradient(90deg, transparent 5%, rgba(255,253,249,0.22) 50%, transparent 95%)",
              pointerEvents: "none",
            }}
          />
        </div>

        {/* May be wider than the column above; centred, so it grows evenly to both sides. */}
        <div style={{ width: "100%", minWidth: 0, display: "flex", justifyContent: "center" }}>
          <div data-home="below" style={{ flex: "0 0 auto" }}>
        <SayChips
          chips={
            mood.compactMode
              ? ["Zeig mir meinen Posteingang", "Einfach reden"]
              : ["Zeig mir meinen Posteingang", "Zeig mir deinen Computer", "Zeig mir, was du dir merkst", "Einfach reden"]
          }
          onSay={onSay}
        />
          </div>
        </div>
      </div>
    </div>
  );
}

/**
 * Paper 11 — Swarm ("Viele von ihr"): each parallel Hermes run rendered as an orbital floating card
 * with live status and speakable control chips.
 */
export function SwarmSurface({
  runs,
  onSay,
  onBack,
}: {
  runs: WorkItem[];
  onSay: (phrase: string) => void;
  onBack: () => void;
}) {
  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        padding: "56px 56px 96px",
        display: "grid",
        gridTemplateRows: "auto 1fr auto",
        gap: 28,
        maxWidth: 1180,
        margin: "0 auto",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
        <div>
          <div className="osone-label" style={{ color: "var(--on-coral-dim)" }}>
            11 · Schwarm
          </div>
          <h2 style={{ margin: "6px 0 0", font: "200 40px/1.1 var(--font-sans)" }}>Viele von ihr</h2>
        </div>
        <button type="button" className="osone-pill" onClick={onBack}>
          Zurück zum Gespräch
        </button>
      </div>

      <div
        className="osone-scroll"
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fill, minmax(290px, 1fr))",
          gap: 18,
          alignContent: "start",
        }}
      >
        {runs.length === 0 ? (
          <div className="osone-glass" style={{ padding: 28, gridColumn: "1 / -1", textAlign: "center" }}>
            <p className="osone-lead" style={{ margin: 0, color: "var(--on-coral-dim)" }}>
              Gerade läuft nichts im Hintergrund. Bitte One, etwas nachzusehen, dann kreist es hier.
            </p>
          </div>
        ) : (
          runs.map((run, idx) => {
            const running = run.status === "running";
            const waiting = run.status === "waiting";
            return (
              <div
                key={run.id}
                className="osone-paper-card"
                style={{
                  padding: 22,
                  display: "grid",
                  gap: 14,
                  animation: running ? `osone-float ${4.5 + (idx % 3) * 0.8}s ease-in-out infinite` : undefined,
                }}
              >
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
                  <span
                    className="osone-mono"
                    style={{
                      fontSize: 11,
                      color: waiting ? "var(--crimson)" : running ? "var(--coral)" : "var(--sage)",
                    }}
                  >
                    ● {run.status}
                  </span>
                  <span className="osone-mono" style={{ fontSize: 10, color: "var(--ink-dim)" }}>
                    {run.id.slice(0, 10)}
                  </span>
                </div>
                <div style={{ font: "400 18px/1.3 var(--font-sans)", color: "var(--ink)" }}>{run.label}</div>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  <button
                    type="button"
                    className="osone-pill-ink"
                    onClick={() => onSay(`How is ${run.label} going?`)}
                  >
                    “Wie läuft's?”
                  </button>
                  {(running || waiting) && (
                    <button
                      type="button"
                      className="osone-pill-ink danger"
                      onClick={() => onSay(`Stop ${run.label}`)}
                    >
                      “Stopp”
                    </button>
                  )}
                </div>
              </div>
            );
          })
        )}
      </div>

      <div style={{ display: "flex", justifyContent: "center" }}>
        <SayChips chips={["Wie läuft's?", "Zeig mir deinen Computer", "Zurück zum Gespräch"]} onSay={onSay} />
      </div>
    </div>
  );
}
