import { PageHead } from "../components/PageHead";
import { OneSun } from "../components/Horizon";
import type { PresenceState } from "../components/Presence";
import { SayChips } from "../components/SayChips";

type Levels = { current: { agent: number; user: number } };

/** "Start": One, one calm sentence, and what can be said. */
export function HomeSurface({
  presence,
  levels,
  onSay,
  assistantName = "One",
}: {
  assistantName?: string;
  presence: PresenceState;
  levels: Levels;
  onSay: (phrase: string) => void;
}) {
  return (
    <div className="osone-sheet osone-home">
      <PageHead title="Start" sub={`${assistantName} ist da.`} />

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

          <p data-home="above" className="osone-lead" style={{ margin: 0, color: "var(--on-coral-dim)", textAlign: "center" }}>
            Alles ist ruhig. Sprich einfach, wenn du so weit bist.
          </p>

        {/* The horizon line: always between the calm sentence above and the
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
            ["Zeig mir meinen Posteingang", "Zeig mir deinen Computer", "Zeig mir, was du dir merkst", "Einfach reden"]
          }
          onSay={onSay}
        />
          </div>
        </div>
      </div>
    </div>
  );
}
