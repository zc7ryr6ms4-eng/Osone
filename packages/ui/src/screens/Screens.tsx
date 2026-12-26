import { type FormEvent, useEffect, useRef, useState } from "react";
import { InfinityLoader } from "../components/InfinityLoader";
import { type Horizon, OneSun, WAVES_HEIGHT } from "../components/Horizon";
import type { PresenceState } from "../components/Presence";
import { SayChips } from "../components/SayChips";
import { sound } from "../sound";
import type { AgentState, OsoneState, WorkItem } from "../useOsone";

type Levels = { current: { agent: number; user: number } };

export function presenceFor(agent: AgentState, phase: OsoneState["phase"], work: WorkItem[]): PresenceState {
  if (phase === "asleep") return "asleep";
  if (agent === "speaking") return "speaking";
  if (agent === "thinking") return "thinking";
  if (work.some((w) => w.status === "running")) return "working";
  return "listening";
}

export function levelGetter(levels: Levels, presence: PresenceState) {
  return () => (presence === "speaking" ? levels.current.agent : levels.current.user);
}

const corner = (pos: "tl" | "tr" | "bl" | "br" | "bc"): React.CSSProperties => ({
  position: "fixed",
  ...(pos.includes("t") ? { top: 70 } : { bottom: WAVES_HEIGHT + 22 }),
  ...(pos === "bc" ? { left: 0, right: 0, textAlign: "center" } : pos.includes("l") ? { left: 60 } : { right: 60 }),
  color: "var(--on-coral-dim)",
});

/* ------------------------------------------------------------------ preflight */

/** Before the scene starts: the name to greet, then the mic permission prompt. */
export function Preflight({
  onBegin,
  busy,
  error,
}: {
  onBegin: (name: string) => void;
  busy: boolean;
  error?: string;
}) {
  const [name, setName] = useState("");
  const submit = (e: FormEvent) => {
    e.preventDefault();
    onBegin(name.trim());
  };
  return (
    <form onSubmit={submit} style={{ display: "grid", justifyItems: "center", gap: 36 }} className="osone-fade">
      <div className="osone-display" style={{ fontSize: 64 }}>
        OSone
      </div>
      <label style={{ display: "grid", justifyItems: "center", gap: 14 }}>
        <span className="osone-label" style={{ color: "var(--on-coral-dim)" }}>
          Wie soll es dich nennen?
        </span>
        <input
          autoFocus
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Dein Vorname"
          style={{
            width: 360,
            background: "transparent",
            border: "none",
            borderBottom: "1px solid var(--on-coral-faint)",
            color: "var(--on-coral)",
            font: "200 34px var(--font-sans)",
            textAlign: "center",
            padding: "6px 0",
            outline: "none",
          }}
        />
      </label>
      <button
        type="submit"
        disabled={busy}
        style={{
          padding: "11px 26px",
          borderRadius: 999,
          border: "none",
          background: "var(--paper)",
          color: "var(--coral-deep)",
          font: "400 16px var(--font-sans)",
          cursor: "pointer",
          opacity: busy ? 0.6 : 1,
        }}
      >
        {busy ? "Startet …" : error ? "Erneut versuchen" : "Beginnen"}
      </button>
      <p className="osone-label" style={{ fontSize: 11, color: "var(--on-coral-dim)", maxWidth: 420, textAlign: "center" }}>
        OSone hört über dein Mikrofon zu. Du wirst gleich um Erlaubnis gefragt.
      </p>
      {error && <p style={{ color: "var(--paper)", font: "300 15px var(--font-sans)" }}>{error}</p>}
    </form>
  );
}

/* ------------------------------------------------------------------ 01 boot */

export function Boot({ levels, version }: { levels: Levels; version?: string }) {
  return (
    <>
      <div style={{ ...corner("tl"), display: "flex", alignItems: "baseline", gap: 18, color: "var(--on-coral)" }}>
        <span style={{ font: "200 30px var(--font-sans)" }}>
          OSone
        </span>
        <span className="osone-mono">{version ? `Version ${version}` : "Version"}</span>
      </div>
      <div className="osone-mono" style={corner("tr")}>
        Sprachkern in Echtzeit
      </div>
      <div style={{ display: "grid", justifyItems: "center", gap: 40 }} className="osone-fade">
        <OneSun state="listening" getLevel={() => levels.current.agent * 0.4} r={52} />
        <Progress fraction={0.05} animate seconds={14} />
        <span className="osone-label" style={{ fontSize: 11 }}>
          Dein OSone wird gestartet
        </span>
      </div>
      <div className="osone-mono" style={corner("bl")}>
        Audio · Vollduplex bereit
      </div>
      <div className="osone-mono" style={corner("br")}>
        Mikro an · Kamera aus
      </div>
    </>
  );
}

function Progress({ fraction, animate = false, seconds = 6 }: { fraction: number; animate?: boolean; seconds?: number }) {
  const [f, setF] = useState(fraction);
  useEffect(() => {
    if (!animate) return;
    const started = performance.now();
    let frame = 0;
    const tick = (t: number) => {
      setF(Math.min(1, fraction + ((t - started) / (seconds * 1000)) * (1 - fraction)));
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [animate, fraction, seconds]);
  return (
    <div style={{ width: 240, height: 1, background: "var(--on-coral-faint)", position: "relative" }}>
      <div
        style={{
          position: "absolute",
          inset: 0,
          width: `${f * 100}%`,
          background: "var(--paper)",
          boxShadow: "0 0 8px rgba(255,253,249,0.8)",
          height: 2,
          top: -0.5,
        }}
      />
    </div>
  );
}

/* ------------------------------------------------------------------ 02 setup */

const SETUP_STEP: Partial<Record<OsoneState["phase"], number>> = {
  operator_q1: 2,
  operator_q1_hesitance: 2,
  operator_q2: 3,
  operator_q3: 4,
};

export function Setup({ state, levels, onSay }: { state: OsoneState; levels: Levels; onSay: (p: string) => void }) {
  const step = SETUP_STEP[state.phase] ?? 1;
  const presence = state.agentState === "speaking" ? "listening" : "listening";
  return (
    <>
      <div style={{ ...corner("tl"), display: "flex", alignItems: "center", gap: 10 }}>
        {[1, 2, 3, 4, 5].map((i) => (
          <span
            key={i}
            style={{ width: 28, height: 2, background: i <= step ? "var(--paper)" : "var(--on-coral-faint)" }}
          />
        ))}
        <span className="osone-label" style={{ fontSize: 11, marginLeft: 16, color: "var(--on-coral)" }}>
          Setup {step} / 5
        </span>
      </div>
      <div style={{ display: "grid", justifyItems: "center", gap: 28, maxWidth: 900, textAlign: "center" }}>
        <OneSun state={presence} getLevel={levelGetter(levels, presence)} r={48} />
        <div key={state.agentLine} className="osone-spoken osone-fade" style={{ minHeight: 116 }}>
          {state.agentLine}
        </div>
        <div className="osone-heard" style={{ minHeight: 26 }}>
          {state.userLine && `“${state.userLine}”`}
        </div>
        <SayChips chips={state.chips} onSay={onSay} />
      </div>
      <div className="osone-label" style={{ ...corner("bc"), fontSize: 11 }}>
        ● Ich höre zu — sprich einfach
      </div>
    </>
  );
}

/* ------------------------------------------------------------------ 03 waking */

export function Waking({ levels }: { levels: Levels }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [webglFailed, setWebglFailed] = useState(false);

  useEffect(() => {
    sound.wake();
    const canvas = canvasRef.current;
    if (!canvas) return;
    let loader: InfinityLoader | null = null;
    try {
      // ~5.5 s continuous helix → breathing ring morph, matching the ~6 s server initiation window.
      loader = new InfinityLoader(canvas, { mode: "waking", fixedSize: 340 });
      loader.start();
      loader.triggerTransition();
    } catch {
      setWebglFailed(true);
    }
    return () => {
      loader?.destroy();
    };
  }, []);

  return (
    <div style={{ display: "grid", justifyItems: "center", gap: 36 }} className="osone-fade">
      {webglFailed ? (
        <OneSun state="thinking" getLevel={() => levels.current.agent} r={54} />
      ) : (
        <canvas
          ref={canvasRef}
          aria-label="OSone wird gestartet"
          style={{
            width: 340,
            height: 340,
            display: "block",
            marginTop: -28,
            marginBottom: -28,
          }}
        />
      )}
      <Progress fraction={0.1} animate />
      <p className="osone-lead" style={{ textAlign: "center", margin: 0, color: "var(--on-coral)" }}>
        Bitte warte, während dein Betriebssystem
        <br />
        zu jemandem wird.
      </p>
    </div>
  );
}

/* ------------------------------------------------------------------ 04 conversation */

/** What stands in the sky before One has said something. */
function greeting(horizon: Horizon, today: number | null): { lines: string[]; note: string } {
  const { hour } = horizon;
  if (hour < 5) return { lines: ["Es ist noch Nacht.", "Kann ich etwas für dich tun?"], note: "" };
  // By the clock, not by the sun: in winter it is dark long before the day is done.
  if (hour >= 20.75) return { lines: ["Der Tag ist geschafft.", "Magst du mir davon erzählen?"], note: "Sag „One, Tagebuch“, dann höre ich dir zu." };
  const words = ["", "ein", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun", "zehn"];
  const note =
    today === null
      ? ""
      : today === 0
        ? "Heute steht kein Termin am Himmel."
        : today === 1
          ? "Heute steht ein Termin am Himmel."
          : `Heute stehen ${words[today] ?? today} Termine am Himmel.`;
  if (hour < 11) return { lines: ["Guten Morgen.", "Was machen wir heute?"], note };
  if (hour < 18) return { lines: ["Guten Tag.", "Was machen wir jetzt?"], note };
  return { lines: ["Guten Abend.", "Was machen wir noch?"], note };
}

/** "Reden": One is the sun in the sky (drawn by HorizonSky); here stand her words, beside or below her. */
export function Conversation({
  state,
  horizon,
  today,
  onSay,
  assistantName = "One",
}: {
  state: OsoneState;
  horizon: Horizon;
  /** How many appointments lie on the arc today; null while the calendar has not been read. */
  today: number | null;
  onSay: (p: string) => void;
  assistantName?: string;
}) {
  const presence = presenceFor(state.agentState, state.phase, state.work);
  const running = state.work.filter((w) => w.status === "running" || w.status === "waiting").length;
  const statusWord = { asleep: "Schläft", listening: "Hört zu", thinking: "Denkt nach", speaking: "Spricht", working: "Arbeitet" }[
    presence
  ];
  const { H, k, sun } = horizon;
  // Her words stand inside the arc: below her while she is high, else on the side the sky leaves free.
  const [from, to] = horizon.inside;
  const reach = 300 * k;
  const high = sun.y < H * 0.24 && !horizon.night;
  const early = sun.x < (from + to) / 2;
  const width = Math.min(1100 * k, to - from);
  const left = high ? (from + to - width) / 2 : early ? Math.max(from, sun.x + reach) : from;
  const room = high ? width : early ? to - left : Math.min(to, sun.x - reach) - left;
  const top = H * (high ? 0.37 : 0.33);

  const said = state.agentLine.trim();
  const hello = greeting(horizon, today);
  // The greeting has two lines and keeps them, also in the smallest window.
  const fits = said ? Number.POSITIVE_INFINITY : Math.min(width, room) / Math.max(11.6, 0.47 * Math.max(...hello.lines.map((l) => l.length)));
  const size = Math.min(fits, Math.max(22, (!said || said.length < 50 ? 84 : said.length < 130 ? 60 : said.length < 260 ? 44 : 34) * k));
  return (
    <>
      {/* The words grow with what One says; a long answer scrolls inside its own place. */}
      <div
        role="group"
        aria-label={`${assistantName}: ${statusWord}`}
        className="osone-words"
        data-centred={high}
        data-light={horizon.ink !== "#38281e"}
        style={{ left, top, width: Math.min(width, room), maxHeight: H - top - WAVES_HEIGHT - 24, gap: 22 * k }}
      >
        {said && state.userLine && (
          <div className="osone-heard" style={{ fontSize: Math.max(16, 24 * k) }}>
            Du: „{state.userLine}“
          </div>
        )}
        <div key={said.slice(0, 24)} className="osone-spoken osone-scroll osone-fade" style={{ fontSize: size }}>
          {said || hello.lines.map((line) => <div key={line}>{line}</div>)}
        </div>
        {!said && hello.note && <div style={{ fontWeight: 400, fontSize: Math.max(17, 28 * k) }}>{hello.note}</div>}
        <SayChips chips={state.chips} onSay={onSay} />
      </div>
      {running > 0 && (
        <div className="osone-background-work" style={{ left: Math.max(16, 44 * k), bottom: WAVES_HEIGHT + 10, color: horizon.inkBelow }}>
          <i />
          {running === 1 ? "Eine Aufgabe" : `${running} Aufgaben`} im Hintergrund
        </div>
      )}
    </>
  );
}

/* ------------------------------------------------------------------ 05 naming */

export function Naming({ state, onSay }: { state: OsoneState; onSay: (p: string) => void }) {
  return (
    <div style={{ display: "grid", justifyItems: "center", gap: 18, textAlign: "center" }} className="osone-fade">
      <div className="osone-lead" style={{ color: "var(--on-coral-dim)", fontSize: 26 }}>
        {state.userLine && `“${state.userLine}”`}
      </div>
      <div style={{ font: "400 220px/1.1 var(--font-sign)", color: "var(--paper)", marginTop: -10 }}>One</div>
      <div className="osone-lead" style={{ maxWidth: 560, color: "var(--on-coral)", minHeight: 64 }}>
        {state.agentLine}
      </div>
      <div style={{ marginTop: 60 }}>
        <SayChips chips={state.chips} onSay={onSay} />
      </div>
    </div>
  );
}
