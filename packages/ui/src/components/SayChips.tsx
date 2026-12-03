interface Props {
  chips: string[];
  /** Taps behave exactly like saying the phrase. */
  onSay?: (phrase: string) => void;
}

/** "Say" chips: hints of what you can say, not buttons. The likeliest phrase is filled. */
export function SayChips({ chips, onSay }: Props) {
  if (!chips.length) return null;
  return (
    // Always one row: the suggestions shrink with the window instead of breaking into a second line.
    <div
      style={{ display: "flex", flexWrap: "nowrap", justifyContent: "center", alignItems: "center", gap: "0.6em", width: "max-content", fontSize: "clamp(11px, 1.22vw, 18px)" }}
      className="osone-fade"
    >
      <span className="osone-label" style={{ fontSize: 11, color: "var(--on-coral-dim)", marginRight: 4 }}>
        Sag
      </span>
      {chips.map((chip, i) => (
        <button
          key={chip}
          type="button"
          onClick={() => onSay?.(chip)}
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: "0.55em",
            padding: "0.5em 1em 0.5em 0.78em",
            whiteSpace: "nowrap",
            borderRadius: 999,
            border: `1px solid ${i === 0 ? "transparent" : "var(--on-coral-faint)"}`,
            background: i === 0 ? "var(--paper)" : "rgba(255,253,249,0.08)",
            color: i === 0 ? "var(--coral-deep)" : "var(--on-coral)",
            font: "italic 300 1em var(--font-sans)",
            cursor: "pointer",
          }}
        >
          <span
            aria-hidden
            style={{
              width: "0.6em",
              height: "0.6em",
              flex: "0 0 auto",
              borderRadius: "50%",
              border: `1.6px solid ${i === 0 ? "var(--coral)" : "var(--on-coral)"}`,
            }}
          />
          “{chip}”
        </button>
      ))}
    </div>
  );
}
