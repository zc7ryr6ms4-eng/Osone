import { type CSSProperties, useEffect, useRef, useState } from "react";
import { sound } from "../sound";

const STEPS = 20;
const START = 135; // degrees, clockwise from the right: the dial begins at the lower left
const SWEEP = 270;
const KEYS: Record<string, number | undefined> = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1, PageUp: 4, PageDown: -4, Home: -STEPS, End: STEPS };
export const at = (deg: number, r: number) => [100 + r * Math.cos((deg * Math.PI) / 180), 100 + r * Math.sin((deg * Math.PI) / 180)] as const;
export const arc = (from: number, to: number, r: number) => {
  const [x0, y0] = at(from, r);
  const [x1, y1] = at(to, r);
  return `M${x0.toFixed(2)} ${y0.toFixed(2)}A${r} ${r} 0 ${to - from > 180 ? 1 : 0} 1 ${x1.toFixed(2)} ${y1.toFixed(2)}`;
};

/**
 * One's volume as a dial of brushed metal above the menu (3.1.0). It turns by hand, by wheel and by key, and clicks
 * into twenty steps. `beside` says a page is open: then the dial shows only where the sky beside the page is wide enough.
 */
export function VolumeDial({ value, onChange, beside = false, night = false }: { value: number; onChange: (v: number) => void; beside?: boolean; night?: boolean }) {
  const box = useRef<HTMLDivElement>(null);
  const turn = useRef<{ angle: number; v: number } | null>(null);
  const wheelAt = useRef(0);
  const now = useRef(value);
  now.current = value;
  const [held, setHeld] = useState(false);

  const set = (v: number) => {
    const next = Math.round(Math.min(1, Math.max(0, v)) * STEPS) / STEPS;
    if (next === now.current) return;
    now.current = next;
    sound.detent(next);
    onChange(next);
  };
  const angleOf = (x: number, y: number) => {
    const r = box.current!.getBoundingClientRect();
    return (Math.atan2(y - r.top - r.height / 2, x - r.left - r.width / 2) * 180) / Math.PI;
  };

  // React listens to the wheel passively; turning the dial must not scroll what lies below.
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const wheel = (e: WheelEvent) => {
      e.preventDefault();
      if (e.timeStamp - wheelAt.current < 45) return;
      wheelAt.current = e.timeStamp;
      set(now.current + (e.deltaY < 0 ? 1 : -1) / STEPS);
    };
    el.addEventListener("wheel", wheel, { passive: false });
    return () => el.removeEventListener("wheel", wheel);
  });

  const percent = Math.round(value * 100);
  const end = START + SWEEP * value;
  return (
    <div className="osone-dial" data-beside={beside} data-night={night} data-held={held}>
      <span className="osone-dial-name" aria-hidden="true">Lautstärke</span>
      <div
        ref={box}
        className="osone-dial-face"
        role="slider"
        tabIndex={0}
        aria-label="Lautstärke von One"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percent}
        aria-valuetext={`${percent} Prozent`}
        title="Lautstärke von One: drehen, Mausrad oder Pfeiltasten"
        style={{ "--turn": `${end + 90}deg` } as CSSProperties}
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId);
          turn.current = { angle: angleOf(e.clientX, e.clientY), v: now.current };
          setHeld(true);
        }}
        onPointerMove={(e) => {
          if (!turn.current) return;
          const angle = angleOf(e.clientX, e.clientY);
          const by = ((angle - turn.current.angle + 540) % 360) - 180;
          turn.current = { angle, v: Math.min(1.02, Math.max(-0.02, turn.current.v + by / SWEEP)) };
          set(turn.current.v);
        }}
        onPointerUp={() => {
          turn.current = null;
          setHeld(false);
        }}
        onPointerCancel={() => {
          turn.current = null;
          setHeld(false);
        }}
        onKeyDown={(e) => {
          const by = KEYS[e.key];
          if (!by) return;
          e.preventDefault();
          set(now.current + by / STEPS);
        }}
      >
        <svg viewBox="0 0 200 200" aria-hidden="true">
          {Array.from({ length: STEPS + 1 }, (_, i) => {
            const deg = START + (SWEEP * i) / STEPS;
            const [x0, y0] = at(deg, 90);
            const [x1, y1] = at(deg, 98);
            return <line key={i} className="osone-dial-tick" data-on={i <= percent / 5 && percent > 0} x1={x0} y1={y0} x2={x1} y2={y1} />;
          })}
        </svg>
        <i className="osone-dial-plate" />
        <svg viewBox="0 0 200 200" aria-hidden="true">
          <path className="osone-dial-groove" d={arc(START, START + SWEEP, 74)} />
          {percent > 0 && <path className="osone-dial-arc" d={arc(START, end, 74)} />}
          {percent > 0 && <path className="osone-dial-shine" d={arc(START, end, 73.4)} />}
        </svg>
        <i className="osone-dial-knurl" />
        <i className="osone-dial-metal" />
        <i className="osone-dial-mark" />
        <b>{percent}</b>
      </div>
    </div>
  );
}
