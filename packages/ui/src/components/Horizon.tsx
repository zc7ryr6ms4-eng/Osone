/**
 * 3.0.0 "Horizont": OSone as a landscape that goes along with the day. The sky changes its colours by the hour,
 * One is the sun on an arc from 6 to 22 o'clock (at night the moon), today's appointments lie on that arc, and
 * the menu is four waves at the bottom edge. Drawn in the sizes of the window; the draft was 2490 x 1300.
 */
import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import type { PresenceState } from "./Presence";

/* ------------------------------------------------------------------ colours by the hour */

interface Palette { sky: string[]; hills: string[] }

const MORNING: Palette = { sky: ["#df7a57", "#f2ad86", "#fbe3c4"], hills: ["#e0946c", "#c94c31", "#9b3b28", "#5e251d"] };
const NOON: Palette = { sky: ["#cd4f33", "#e98863", "#f8d3ab"], hills: ["#dc8359", "#c2452b", "#923524", "#57221b"] };
const AFTERNOON: Palette = { sky: ["#d2623f", "#e58a5c", "#edc08d"], hills: ["#cf7449", "#b9412a", "#883122", "#4f1f19"] };
const SUNSET: Palette = { sky: ["#7c3444", "#cf5a3f", "#f4ae72"], hills: ["#b0563f", "#8c3830", "#64282b", "#3a181c"] };
const NIGHT: Palette = { sky: ["#1d1220", "#472741", "#b4513c"], hills: ["#7b3a40", "#532735", "#361a29", "#1e1019"] };

const DAY: [number, Palette][] = [
  [0, NIGHT],
  [5.25, NIGHT],
  [6.5, SUNSET],
  [8, MORNING],
  [10, MORNING],
  [12, NOON],
  [14, NOON],
  [15.5, AFTERNOON],
  [17, AFTERNOON],
  [19, SUNSET],
  [21, NIGHT],
  [24, NIGHT],
];

const channels = (hex: string): number[] => [1, 3, 5].map((i) => Number.parseInt(hex.slice(i, i + 2), 16));

function mix(a: string, b: string, u: number): string {
  const to = channels(b);
  return `#${channels(a)
    .map((v, i) => Math.round(v + ((to[i] ?? v) - v) * u).toString(16).padStart(2, "0"))
    .join("")}`;
}

function luminance(hex: string): number {
  const [r = 0, g = 0, b = 0] = channels(hex).map((v) => {
    const c = v / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

const INK = "#38281e";
const PAPER = "#fffdf9";

/** Ink or paper, whichever reads better on this colour. */
function readableOn(hex: string): string {
  const l = luminance(hex) + 0.05;
  return 1.05 / l >= l / (luminance(INK) + 0.05) ? PAPER : INK;
}

function paletteAt(hour: number): Palette {
  const next = Math.max(1, DAY.findIndex(([h]) => h > hour));
  const [h0, a] = DAY[next - 1] ?? [0, NIGHT];
  const [h1, b] = DAY[next] ?? [24, NIGHT];
  const u = Math.min(1, Math.max(0, (hour - h0) / (h1 - h0)));
  return { sky: a.sky.map((c, i) => mix(c, b.sky[i] ?? c, u)), hills: a.hills.map((c, i) => mix(c, b.hills[i] ?? c, u)) };
}

/* ------------------------------------------------------------------ sizes and the hour */

export interface Horizon {
  W: number;
  H: number;
  /** Scale against the draft, for letters and the sun. */
  k: number;
  hour: number;
  night: boolean;
  palette: Palette;
  /** The colour of letters on the sky. */
  ink: string;
  /** The colour of letters low in the sky, just above the waves. */
  inkBelow: string;
  sun: { x: number; y: number; r: number };
  /** Where an hour of the day lies on the arc. */
  at: (hour: number) => { x: number; y: number };
}

/** How much of the bottom edge the waves take. */
export const WAVES_HEIGHT = 132;
const FIRST_HOUR = 6;
const LAST_HOUR = 22;

/** `open`: a page lies on its sheet; the sun climbs a little higher and is smaller, so it looks over the edge. */
export function useHorizon(fixedHour?: number, open = false): Horizon {
  const [size, setSize] = useState(() => ({ W: window.innerWidth, H: window.innerHeight }));
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const onResize = () => setSize({ W: window.innerWidth, H: window.innerHeight });
    window.addEventListener("resize", onResize);
    const id = window.setInterval(() => setNow(new Date()), 20_000);
    return () => {
      window.removeEventListener("resize", onResize);
      window.clearInterval(id);
    };
  }, []);
  // The picture moves on by the minute, not with every render.
  const minute = now.getHours() * 60 + now.getMinutes();
  const hour = fixedHour ?? minute / 60;
  return useMemo(() => {
    const { W, H } = size;
    const k = Math.min(1.4, Math.max(0.6, Math.min(W / 2490, H / 1300)));
    const kx = W / 2490;
    const ground = open ? H * 0.77 : H - 140;
    const top = (open ? 60 : 150) * (H / 1300);
    const at = (h: number) => {
      const u = Math.min(1, Math.max(0, (h - FIRST_HOUR) / (LAST_HOUR - FIRST_HOUR)));
      return { x: 130 * kx + u * (W - 260 * kx), y: ground - Math.sin(Math.PI * u) * (ground - top) };
    };
    const night = hour < FIRST_HOUR || hour >= 20.75;
    const place = night ? { x: 2060 * kx, y: (open ? 96 : 330) * (H / 1300) } : at(hour);
    return { W, H, k, hour, night, palette: paletteAt(hour), ink: hour >= 7 && hour < 10.75 ? INK : PAPER, inkBelow: readableOn(paletteAt(hour).sky[2] ?? INK), sun: { ...place, r: (open ? 70 : 84) * k }, at };
  }, [size, hour, open]);
}

/* ------------------------------------------------------------------ One: the sun, at night the moon */

const RINGS = 5;
const STATE_WORD: Record<PresenceState, string> = {
  asleep: "schläft",
  listening: "hört zu",
  thinking: "denkt nach",
  speaking: "spricht",
  working: "arbeitet",
};

/**
 * One as the sun. The rings around her follow the voices: hers while she speaks, the person's while she listens.
 * Drawn on a small canvas about 30 times a second, so it costs little even while a model is thinking.
 */
export function OneSun({
  state,
  getLevel,
  r,
  night = false,
  name = "One",
  colour = "#fff6e4",
  ring = PAPER,
}: {
  state: PresenceState;
  getLevel: () => number;
  /** Radius of the disc in pixels. */
  r: number;
  night?: boolean;
  name?: string;
  colour?: string;
  /** Colour of the rings. */
  ring?: string;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const levelRef = useRef(getLevel);
  const stateRef = useRef(state);
  levelRef.current = getLevel;
  stateRef.current = state;
  const size = Math.round(r * 6.4);

  useEffect(() => {
    const el = canvas.current;
    const ctx = el?.getContext("2d");
    if (!el || !ctx) return;
    const dpr = window.devicePixelRatio || 1;
    el.width = size * dpr;
    el.height = size * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const unit = r / 84;
    let frame = 0;
    let last = 0;
    let smooth = 0;
    const draw = (t: number) => {
      frame = requestAnimationFrame(draw);
      if (t - last < 32) return;
      last = t;
      const s = stateRef.current;
      const heard = s === "asleep" ? 0 : Math.min(1, Math.max(0, levelRef.current()) * 2.2);
      smooth += (heard - smooth) * 0.25;
      const time = reduced ? 0 : t / 1000;
      const speed = s === "thinking" ? 1.6 : s === "speaking" ? 0.9 : 0.35;
      const swing = (s === "asleep" ? 0.15 : 0.55) + smooth * 1.9;
      ctx.clearRect(0, 0, size, size);
      ctx.strokeStyle = ring;
      ctx.lineWidth = 2.5 * Math.max(0.7, unit);
      for (let i = 1; i <= RINGS; i++) {
        const base = (86 + i * (27 + smooth * 5)) * unit;
        ctx.globalAlpha = Math.max(0.05, 0.85 - i * 0.14) * (s === "asleep" ? 0.35 : 1);
        ctx.beginPath();
        for (let a = 0; a <= 360; a += 3) {
          const q = (a * Math.PI) / 180;
          const wave = Math.sin(q * (5 + i) + time * speed * (i % 2 ? 1 : -1)) * (12 - i * 1.6) * Math.abs(Math.sin(q + i + time * 0.12));
          const d = base + wave * swing * unit;
          const x = size / 2 + d * Math.cos(q);
          const y = size / 2 + d * Math.sin(q);
          if (a === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.closePath();
        ctx.stroke();
      }
      if (s === "working") {
        // Working in the background: one brighter piece runs around her.
        ctx.globalAlpha = 0.95;
        ctx.lineWidth = 4 * Math.max(0.7, unit);
        ctx.beginPath();
        ctx.arc(size / 2, size / 2, 100 * unit, time * 1.6, time * 1.6 + 1.3);
        ctx.stroke();
      }
    };
    frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  }, [size, r, ring]);

  return (
    <div className="osone-sun" data-night={night} role="img" aria-label={`${name} ${STATE_WORD[state]}`} style={{ width: size, height: size, color: colour }}>
      <canvas ref={canvas} style={{ width: size, height: size }} />
      <svg viewBox="-84 -84 168 168" width={r * 2} height={r * 2} aria-hidden="true">
        <circle r="84" fill={night ? "#fff3df" : colour} />
        {night && <circle cx="-24" cy="-30" r="13" fill="#e9cfae" opacity="0.55" />}
        {night && <circle cx="30" cy="36" r="19" fill="#e9cfae" opacity="0.5" />}
        <text y="11" textAnchor="middle" fontSize={Math.min(32, 230 / Math.max(3, name.length))} fontWeight="500" fill="#a84832">
          {name}
        </text>
      </svg>
    </div>
  );
}

/* ------------------------------------------------------------------ the sky */

export interface SkyEvent { title: string; hour: number }

interface Label { event: SkyEvent; x: number; y: number; tx: number; ty: number; words: boolean; past: boolean }

const short = (title: string) => (title.length > 24 ? `${title.slice(0, 23).trimEnd()}…` : title);
const clock = (hour: number) => {
  const m = Math.round(hour * 60);
  return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
};

/** Puts the words beside their point: right of it, else below it, else above it; where all is taken the point stands alone. */
function placeLabels(events: SkyEvent[], z: Horizon, big: number, small: number): Label[] {
  const taken: { x: number; y: number; w: number; h: number }[] = [
    { x: z.sun.x - z.sun.r, y: z.sun.y - z.sun.r, w: z.sun.r * 2, h: z.sun.r * 2 },
    // The line at the top: day and time, One's state, the weather.
    { x: 0, y: 0, w: z.W, h: 52 },
  ];
  return events.map((event) => {
    const { x, y } = z.at(event.hour);
    const w = Math.max(big * 2.7, short(event.title).length * small * 0.54);
    const h = big + small * 1.25;
    const gap = 24 * z.k;
    // Outside the arc, so the dotted line does not run through the letters: higher where the arc is flat.
    const above = y - h + h * 0.4 * Math.min(1, Math.abs(x - z.W / 2) / (z.W * 0.2));
    const right = { x: x + gap, y: above };
    const left = { x: x - w - gap, y: above };
    const free = [
      ...(x < z.W * 0.49 ? [left, right] : [right, left]),
      { x: x - w / 2, y: y + gap },
      { x: x - w / 2, y: y - gap - h },
      { x: x + z.sun.r + gap * 1.6, y: y - h / 2 },
    ].find((c) => {
      if (c.x < 8 || c.x + w > z.W - 8 || c.y + h > z.H - WAVES_HEIGHT - 8) return false;
      return !taken.some((b) => c.x < b.x + b.w + 10 && c.x + w + 10 > b.x && c.y < b.y + b.h + 4 && c.y + h + 4 > b.y);
    });
    if (free) taken.push({ ...free, w, h });
    return { event, x, y, tx: free?.x ?? 0, ty: free?.y ?? 0, words: Boolean(free), past: event.hour < z.hour };
  });
}

/** Stars at fixed places, thicker towards the top. */
const STARS = (() => {
  let seed = 7;
  const next = () => {
    seed = (seed * 16807) % 2147483647;
    return seed / 2147483647;
  };
  return Array.from({ length: 230 }, () => ({ y: next() * next() * 0.6, x: next(), r: 0.8 + next() * 1.9, o: 0.25 + next() * 0.7 }));
})();

export function HorizonSky({ horizon: z, events, plain = false, children }: {
  horizon: Horizon;
  events: SkyEvent[];
  /** Only the sky and its light: a page is open, or the conversation has not begun. */
  plain?: boolean;
  children?: ReactNode;
}) {
  const big = Math.max(19, 32 * z.k);
  const small = Math.max(14, 22 * z.k);
  const arc = useMemo(() => {
    let d = "";
    for (let h = FIRST_HOUR; h <= LAST_HOUR + 0.01; h += 0.1) {
      const p = z.at(h);
      d += `${d ? "L" : "M"}${p.x.toFixed(1)} ${p.y.toFixed(1)}`;
    }
    return d;
  }, [z]);
  // At night the past day has left the sky; what is still to come stays.
  const labels = useMemo(() => placeLabels(z.night ? events.filter((e) => e.hour >= z.hour) : events, z, big, small), [events, z, big, small]);
  const glow = z.night ? "255, 243, 223" : "255, 246, 228";
  const strength = z.night ? 0.5 : 0.95;
  return (
    <div className="osone-sky" data-night={z.night} style={{ background: `linear-gradient(${z.palette.sky[0]} 0%, ${z.palette.sky[1]} 45%, ${z.palette.sky[2]} 78%)` }}>
      <svg width={z.W} height={z.H} aria-hidden="true">
        {z.night && STARS.map((s, i) => <circle key={i} cx={s.x * z.W} cy={s.y * z.H} r={s.r * Math.max(0.7, z.k)} fill="#fff3df" opacity={s.o} />)}
        {!plain && <path d={arc} fill="none" stroke={z.ink} strokeOpacity="0.34" strokeWidth="2" strokeDasharray="2 12" strokeLinecap="round" />}
      </svg>
      {children && <div
        className="osone-sky-glow"
        style={{
          left: z.sun.x,
          top: z.sun.y,
          width: z.sun.r * 10.2,
          height: z.sun.r * 10.2,
          background: `radial-gradient(circle closest-side, rgba(${glow}, ${strength}) 0%, rgba(${glow}, ${strength / 2}) 25%, rgba(${glow}, 0) 100%)`,
        }}
      />}
      <div className="osone-sky-one" style={{ left: z.sun.x, top: z.sun.y }}>
        {children}
      </div>
      {!plain && <ul className="osone-sky-events" aria-label="Termine heute" style={{ color: z.ink }}>
        {labels.map((l, i) => (
          <li key={`${l.event.hour}-${l.event.title}-${i}`} data-past={l.past} title={`${clock(l.event.hour)} Uhr · ${l.event.title}`}>
            {Math.hypot(l.x - z.sun.x, l.y - z.sun.y) > z.sun.r + 10 && <i style={{ left: l.x, top: l.y }} />}
            <span className={l.words ? undefined : "osone-unseen"} style={l.words ? { left: l.tx, top: l.ty } : undefined}>
              <b style={{ fontSize: big }}>{clock(l.event.hour)}</b>
              <em style={{ fontSize: small }}>{short(l.event.title)}</em>
            </span>
          </li>
        ))}
      </ul>}
    </div>
  );
}

/* ------------------------------------------------------------------ the waves with the menu */

export interface WaveTab {
  key: string;
  label: string;
  active: boolean;
  onSelect: () => void;
  /** A small word after the name ("14:00", "3 neue"). */
  hint?: string;
  /** Something new: a small light before the name. */
  light?: boolean;
  className?: string;
  /** Extra attributes for the button (the microphone is a switch). */
  switchOn?: boolean;
  expanded?: boolean;
  title?: string;
  extra?: ReactNode;
}

const ROW_STEP = 28.5;
const FIRST_ROW = WAVES_HEIGHT - 17;

let measuring: CanvasRenderingContext2D | null | undefined;
function widthOf(text: string, px: number): number {
  measuring ??= document.createElement("canvas").getContext("2d");
  if (!measuring) return text.length * px * 0.56;
  measuring.font = `500 ${px}px "DM Sans", sans-serif`;
  return measuring.measureText(text).width;
}

/**
 * The menu: four rows on four waves. The letters run along the wave, so they are drawn; over each name lies a
 * real button (keyboard, screen reader, tests). The hills sway a little, the names stay where they are.
 */
export function WaveMenu({ horizon: z, rows, corner }: { horizon: Horizon; rows: WaveTab[][]; corner: WaveTab[] }) {
  // Names are measured; measure again once the font has arrived.
  const [, setFontReady] = useState(false);
  useEffect(() => {
    let alive = true;
    void document.fonts?.ready.then(() => alive && setFontReady(true));
    return () => {
      alive = false;
    };
  }, []);

  const { W } = z;
  const H = WAVES_HEIGHT;
  // Six waves over the window, whatever its width: every name keeps its valley (rows 1 to 3) or its crest (row 4).
  const wave = W / 6;
  const swing = Math.min(15, Math.max(10, (15 * wave) / 415));
  const px = Math.min(20, Math.max(13, wave * 0.075));
  const ridge = (row: number) => (x: number) => H - FIRST_ROW + row * ROW_STEP + swing * Math.cos((2 * Math.PI * x) / wave);
  const line = (row: number, from: number, to: number, off = 0) => {
    const g = ridge(row);
    let d = "";
    for (let x = from; x < to; x += 5) d += `${d ? "L" : "M"}${x.toFixed(1)} ${(g(x) + off).toFixed(1)}`;
    return `${d}L${to.toFixed(1)} ${(g(to) + off).toFixed(1)}`;
  };

  const last = rows.length - 1;
  const placed = rows.flatMap((tabs, row) => {
    const all = row === last ? [...tabs, ...corner] : tabs;
    return all.map((tab, i) => {
      // Four names leave the middle valley free, so the row stays even on both sides.
      const valley = all.length === 3 ? 1 + i * 2 : all.length === 4 && i > 1 ? i + 2 : i + 1;
      const x = (row === last ? i + 0.5 : valley) * wave;
      const name = widthOf(tab.label, px);
      const hint = tab.hint ? widthOf(tab.hint, px * 0.8) + 10 : 0;
      const extra = tab.extra ? 36 : 0;
      const w = name + hint + extra;
      return { tab, row, x, w, extra, inCorner: row === last && i >= tabs.length, y: ridge(row)(x) + ROW_STEP / 2 };
    });
  });

  const button = ({ tab, x, y, w, row, extra }: (typeof placed)[number]) => {
    const width = Math.min(wave - 6, Math.max(44, w + Math.min(40, Math.max(8, (wave - 260) * 0.3))));
    return (
      <button
        key={tab.key}
        type="button"
        className={tab.className}
        data-tab={tab.key}
        data-active={tab.active}
        title={tab.title ?? (tab.hint ? `${tab.label} · ${tab.hint}` : undefined)}
        role={tab.switchOn === undefined ? undefined : "switch"}
        aria-checked={tab.switchOn}
        aria-expanded={tab.expanded}
        style={{ left: x - width / 2, top: y - ROW_STEP / 2, width, height: row === last ? ROW_STEP + 6 : ROW_STEP }}
        onClick={tab.onSelect}
      >
        <span className="osone-unseen">{tab.label}</span>
        {tab.extra && (
          <span className="osone-wave-extra" style={{ left: width / 2 + w / 2 - extra + 10 }}>
            {tab.extra}
          </span>
        )}
      </button>
    );
  };

  return (
    <div className="osone-waves" style={{ height: H }}>
      {z.palette.hills.map((colour, row) => (
        <svg key={row} className="osone-hill" width={W} height={H + 8} aria-hidden="true" style={{ animationDelay: `${row * -2.3}s` }}>
          <defs>
            <linearGradient id={`osone-hill-${row}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stopColor={colour} />
              <stop offset="1" stopColor={z.palette.hills[Math.min(3, row + 1)]} />
            </linearGradient>
          </defs>
          <path d={`${line(row, 0, W)}L${W} ${H + 8}L0 ${H + 8}Z`} fill={`url(#osone-hill-${row})`} />
          <path d={line(row, 0, W)} fill="none" stroke="#fff1dc" strokeOpacity={z.night ? 0.3 : 0.45} strokeWidth="2" />
        </svg>
      ))}
      <svg className="osone-wave-names" width={W} height={H} aria-hidden="true">
        {placed.map(({ tab, row, x, w, extra }) => {
          const id = `osone-name-${tab.key}`;
          const letters = tab.active ? "#a84832" : readableOn(z.palette.hills[row] ?? INK);
          const lx = x - w / 2 - 14;
          const ly = ridge(row)(lx) + ROW_STEP / 2;
          return (
            <g key={tab.key}>
              <path id={id} d={line(row, x - wave / 2 - extra / 2, x + wave / 2 - extra / 2, ROW_STEP / 2 + px * 0.34)} fill="none" />
              {tab.active && (
                <path d={line(row, x - w / 2 - 10, x + w / 2 + 10, ROW_STEP / 2)} fill="none" stroke={PAPER} strokeWidth={Math.min(26, px + 6)} strokeLinecap="round" strokeLinejoin="round" />
              )}
              {tab.light && !tab.active && (
                <>
                  <circle cx={lx} cy={ly} r="11" fill="#fff6e4" opacity="0.28" />
                  <circle cx={lx} cy={ly} r="5" fill="#fff6e4" />
                </>
              )}
              <text fontSize={px} fontWeight={tab.active ? 500 : 400} fill={letters} textAnchor="middle">
                <textPath href={`#${id}`} startOffset="50%">
                  {tab.label}
                  {tab.hint && (
                    <tspan dx="10" fontSize={px * 0.8} fontWeight="400">
                      {tab.hint}
                    </tspan>
                  )}
                </textPath>
              </text>
            </g>
          );
        })}
      </svg>
      {/* Before the conversation there are only the hills: no menu, not even an empty one. */}
      {rows.length > 0 && (
        <>
          <nav className="osone-dock" aria-label="OSone-Oberflächen">
            {placed.filter((p) => !p.inCorner).map(button)}
          </nav>
          <div className="osone-corner-row">{placed.filter((p) => p.inCorner).map(button)}</div>
        </>
      )}
    </div>
  );
}
