import { PageHead } from "../components/PageHead";
import { OneSun } from "../components/Horizon";
import type { PresenceState } from "../components/Presence";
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
    <div className="osone-sheet osone-home">
      <PageHead title="Start" sub={activeRuns.length === 0 ? `${assistantName} ist da.` : activeRuns.length === 1 ? "Eine Aufgabe läuft im Hintergrund." : `${activeRuns.length} Aufgaben laufen im Hintergrund.`} />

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
        <OneSun state={presence} getLevel={() => levels.current.agent} r={54} name={assistantName} colour="#f8d3ab" ring="#cd4f33" />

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
                    <div style={{ font: "400 1em/1.25 var(--font-sans)", color: "var(--ink)" }}>{run.label}</div>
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
              width: "100%",
              height: 1,
              transform: "translateX(-50%)",
              background: "linear-gradient(90deg, transparent 5%, rgba(168,72,50,0.4) 50%, transparent 95%)",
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
