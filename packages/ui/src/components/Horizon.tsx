/**
 * 3.0.0 "Horizont": OSone as a landscape that goes along with the day. The sky changes its colours by the hour,
 * One is the sun on an arc from sunrise to sunset at the person's place (5.0.0; at night the moon in its real phase),
 * the weather outside is there (SkyWeather.tsx), today's appointments lie on that arc and before and after it, and
 * the menu stands on a hill at the bottom edge (since 4.0.0 four dials, DialMenu.tsx). Drawn in the sizes of the window; the draft was 2490 x 1300.
 */
import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { litPath, moonPhase, phaseWord, sunTimes } from "../astro";
import { PAPER_LANDS, seasonOf, useBackground } from "../background";
import { Landscape, type Scene, landOf, sceneAt, skyOf } from "./Landscape";
import type { PresenceState } from "./Presence";
import { CLEAR, type SkyKind, SkyWeather } from "./SkyWeather";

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

export function mix(a: string, b: string, u: number): string {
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

/** The colours above belong to a day from 6:30 to 19:20. This is the hour in that day which fits the real sun. */
function colourHour(hour: number, sun: { rise: number; set: number } | null): number {
  if (!sun) return hour;
  const { rise, set } = sun;
  const day = set - rise;
  const knots: [number, number][] = [
    [0, 0],
    [Math.max(0.01, rise - 1.25), 5.25],
    [rise, 6.5],
    [rise + Math.min(1.5, day * 0.25), 8],
    [(rise + set) / 2, 13],
    [set - Math.min(2, day * 0.3), 17],
    [set, 19.35],
    [Math.min(23.99, set + 1.5), 21],
    [24, 24],
  ];
  const i = Math.max(1, knots.findIndex(([h]) => h >= hour));
  const [h0, c0] = knots[i - 1]!;
  const [h1, c1] = knots[i]!;
  return c0 + ((hour - h0) / Math.max(0.001, h1 - h0)) * (c1 - c0);
}

/** The top edge of the hill the menu stands on, in pixels below the top of the menu. */
export const hillAt = (x: number, W: number): number => 9 + 9 * Math.cos((2 * Math.PI * x) / (W / 4));

/* ------------------------------------------------------------------ sizes and the hour */

export interface Horizon {
  W: number;
  H: number;
  /** Scale against the draft, for letters and the sun. */
  k: number;
  hour: number;
  night: boolean;
  /** The hour of a common day whose colours the sky has now, whenever the sun really rises. */
  tone: number;
  /** 0 new moon, 0.5 full moon. */
  moon: number;
  south: boolean;
  weather: SkyKind;
  /** Which pictures of the land are seen (Landscape.tsx). */
  scene: Scene;
  palette: Palette;
  /** The colour of letters on the sky. */
  ink: string;
  /** The colour of the line at the top. */
  inkAbove: string;
  /** The colour of letters low down, on the hills: always light, with a shade (tokens.css). */
  inkBelow: string;
  sun: { x: number; y: number; r: number };
  /** Where an hour of the day lies on the arc. */
  at: (hour: number) => { x: number; y: number };
  /** The room for words inside the arc, from left to right. */
  inside: [number, number];
}

/** How much of the bottom edge the waves take. */
export const WAVES_HEIGHT = 132;
const FIRST_HOUR = 6;
const LAST_HOUR = 22;

/** `open`: a page lies on its sheet; the sun stands whole in the strip above it, still on her side of the sky. */
export function useHorizon(fixedHour?: number, open = false, place?: { latitude: number; longitude: number } | null, weather: SkyKind = CLEAR, fixedDay?: Date, devices = false): Horizon {
  const background = useBackground();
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
  const day = fixedDay ?? now;
  const date = day.toDateString();
  const sunny = useMemo(() => (place ? sunTimes(new Date(date), place.latitude, place.longitude) : null), [date, place?.latitude, place?.longitude]); // eslint-disable-line react-hooks/exhaustive-deps
  const moon = Math.round(moonPhase(new Date(day.getFullYear(), day.getMonth(), day.getDate(), Math.floor(hour))) * 500) / 500;
  const south = (place?.latitude ?? 1) < 0;
  const month = day.getMonth();
  const dayOfMonth = day.getDate();
  return useMemo(() => {
    const { W, H } = size;
    const k = Math.min(1.4, Math.max(0.6, Math.min(W / 2490, H / 1300)));
    const kx = W / 2490;
    const ground = open ? H * 0.77 : H - 140;
    const top = (open ? 60 : 150) * (H / 1300);
    // The day's arc from sunrise to sunset. What lies before and after it stands low, beside its feet. In winter the
    // hours of the day take more room than those of the night, so the arc always spans the window.
    const rise = sunny?.rise ?? FIRST_HOUR;
    const set = sunny?.set ?? LAST_HOUR;
    const first = Math.min(FIRST_HOUR, rise);
    const last = Math.max(LAST_HOUR, set);
    const width = W - 260 * kx;
    const share = Math.max(0.78, (set - rise) / (last - first)) * width;
    const outside = Math.max(0.001, rise - first + (last - set));
    const start = 130 * kx + ((width - share) * (rise - first)) / outside;
    const end = start + share;
    // The small devices stand in the lower left corner (tokens.css, .osone-minis): One rises beside them, never behind
    // them, and the arc is steeper then, so the room for her words inside it stays the same.
    const between = (low: number, v: number, high: number) => Math.min(high, Math.max(low, v));
    const beside = devices && !open && W >= 1200 && H > 780;
    const taken = between(14, W * 0.0177, 44) + between(200, W * 0.173, 430) + 30 + 3.6 * between(12, W * 0.0072, 17);
    const x0 = beside ? Math.max(start, taken + 84 * k + 18) : start;
    const wide = end - x0;
    const steep = beside ? 0.6 : 1;
    const at = (h: number) => {
      const t = Math.min(last, Math.max(first, h));
      if (t <= rise) return { x: 130 * kx + ((x0 - 130 * kx) * (t - first)) / Math.max(0.001, rise - first), y: ground };
      if (t >= set) return { x: end + ((width + 130 * kx - end) * (t - set)) / Math.max(0.001, last - set), y: ground };
      const u = (t - rise) / (set - rise);
      return { x: x0 + u * wide, y: ground - Math.max(0, Math.sin(Math.PI * u)) ** steep * (ground - top) };
    };
    const foot = (Math.asin(between(0, (ground - H * 0.4) / (ground - top), 1) ** (1 / steep)) / Math.PI) * wide + 24 * kx;
    const inside: [number, number] = [x0 + foot, x0 + wide - foot];
    const tone = colourHour(hour, sunny);
    const night = sunny ? hour < rise || hour >= set : hour < FIRST_HOUR || hour >= 20.75;
    const clear = paletteAt(tone);
    // Under clouds the sky loses some of its glow.
    const grey = night ? 0.22 * weather.cover : 0.5 * weather.cover;
    const scene = sceneAt(tone, landOf(month, dayOfMonth, south));
    const { set: wish, own } = background;
    const still = wish.kind === "papier" ? PAPER_LANDS[wish.season === "auto" ? seasonOf(month, south) : wish.season] : wish.kind === "eigen" ? own.find((o) => o.id === wish.own) : undefined;
    const DARK = { morning: 0.08, day: 0, evening: 0.3, night: 0.62 };
    const dark = wish.light ? DARK[scene.under] + (DARK[scene.over] - DARK[scene.under]) * scene.u : 0;
    if (still) scene.still = { src: still.src, dark };
    const [skyUnder, skyOver] = skyOf(scene);
    const seen: string[] = still ? still.sky.map((c) => mix(c, "#0d1428", dark)) : skyUnder.map((c, i) => mix(c, skyOver[i] ?? c, scene.u)); // the colours of the picture itself
    const palette = { sky: seen.map((c, i) => mix(c, (night ? ["#1c232e", "#36404c", "#4a545f"] : ["#8794a0", "#a9b4bd", "#bcc4ca"])[i] ?? c, grey)), hills: clear.hills };
    // On a photograph light letters with a shade read better than dark ones, unless the sky is really pale.
    const ink = luminance(palette.sky[1] ?? INK) > 0.44 ? INK : PAPER;
    const spot = night ? { x: 2060 * kx, y: (open ? 96 : 330) * (H / 1300) } : at(hour);
    // Beside a page (4.0.0): never cut by the sheet (its top edge as in tokens.css), nor behind the line in the middle.
    const strip = Math.min(150, Math.max(58, (H - 600) * 0.214));
    const r = open ? Math.min(70 * k, strip * 0.42) : 84 * k;
    if (open) {
      const free = 150 + r;
      const x = Math.min(W * 0.86, Math.max(W * 0.14, spot.x));
      spot.x = Math.abs(x - W / 2) >= free ? x : W / 2 + (x < W / 2 ? -free : free);
      spot.y = strip * 0.5;
    }
    return { W, H, k, hour, night, tone, moon, south, weather, scene, palette, ink, inkAbove: readableOn(palette.sky[0] ?? INK), inkBelow: PAPER, sun: { ...spot, r }, at, inside };
  }, [size, hour, open, sunny, moon, south, month, dayOfMonth, weather, devices, background]);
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
  moon = 0.5,
  south = false,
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
  /** The moon's phase, 0.5 is full (at night). */
  moon?: number;
  south?: boolean;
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

  const label = (fill: string) => (
    <text y="11" textAnchor="middle" fontSize={Math.min(32, 230 / Math.max(3, name.length))} fontWeight="500" fill={fill}>
      {name}
    </text>
  );
  return (
    <div className="osone-sun" data-night={night} data-moon={night ? moon : undefined} title={night ? phaseWord(moon) : undefined} role="img" aria-label={`${name} ${STATE_WORD[state]}`} style={{ width: size, height: size, color: colour }}>
      <canvas ref={canvas} style={{ width: size, height: size }} />
      <svg viewBox="-84 -84 168 168" width={r * 2} height={r * 2} aria-hidden="true">
        {night ? (
          <>
            <defs>
              <clipPath id="osone-moon-lit">
                <path d={litPath(moon, 84, south)} />
              </clipPath>
            </defs>
            {/* The dark part still shows a little, as in a clear night. */}
            <circle r="83.5" fill="#4b2d3c" stroke="#fff3df" strokeOpacity="0.35" strokeWidth="1" />
            {label("#fff3df")}
            <g clipPath="url(#osone-moon-lit)">
              <circle r="84" fill="#fff3df" />
              <circle cx="-24" cy="-30" r="13" fill="#e9cfae" opacity="0.55" />
              <circle cx="30" cy="36" r="19" fill="#e9cfae" opacity="0.5" />
              <circle cx="38" cy="-28" r="8" fill="#e9cfae" opacity="0.45" />
              {label("#a84832")}
            </g>
          </>
        ) : (
          <>
            <circle r="84" fill={colour} />
            {label("#a84832")}
          </>
        )}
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
    // The dial for the volume and the small devices, at the lower corners.
    { x: z.W - Math.max(190, 250 * z.k), y: z.H - 370, w: 400, h: 230 },
    ...(z.W >= 1200 && z.H > 780 ? [{ x: 0, y: z.H - 350, w: 470 * z.k + 90, h: 200 }] : []),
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
      // Low in the sky, where the evening stands close together: one above the other, also a little to the left.
      ...[1, 2, 3, 4].flatMap((n) => [
        { x: x - w / 2, y: y - gap - h * (1 + n * 1.12) },
        { x: x - w + gap, y: y - gap - h * (1 + n * 1.12) },
      ]),
    ].find((c) => {
      if (c.x < 8 || c.x + w > z.W - 8 || c.y + h > z.H - WAVES_HEIGHT - 8) return false;
      return !taken.some((b) => c.x < b.x + b.w + 10 && c.x + w + 10 > b.x && c.y < b.y + b.h + 4 && c.y + h + 4 > b.y);
    });
    if (free) taken.push({ ...free, w, h });
    return { event, x, y, tx: free?.x ?? 0, ty: free?.y ?? 0, words: Boolean(free), past: event.hour < z.hour };
  });
}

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
    for (let h = 0; h <= 24; h += 0.1) {
      const p = z.at(h);
      if (d.endsWith(`L${p.x.toFixed(1)} ${p.y.toFixed(1)}`) || d === `M${p.x.toFixed(1)} ${p.y.toFixed(1)}`) continue;
      d += `${d ? "L" : "M"}${p.x.toFixed(1)} ${p.y.toFixed(1)}`;
    }
    return d;
  }, [z]);
  // At night the past day has left the sky; what is still to come stays.
  const labels = useMemo(() => placeLabels(z.night ? events.filter((e) => e.hour >= z.hour) : events, z, big, small), [events, z, big, small]);
  const glow = z.night ? "255, 243, 223" : "255, 246, 228";
  const warm = z.night ? "255, 226, 190" : "255, 222, 160";
  const strength = (z.night ? 0.2 + 0.3 * (1 - Math.abs(1 - 2 * z.moon)) : 0.95) * (1 - 0.45 * z.weather.cover);
  // The pictures have stars and a few clouds of their own: more are drawn only when the sky is really covered.
  const drawn = useMemo(() => ({ ...z.weather, cover: Math.max(0, z.weather.cover - 0.5) * 1.8 }), [z.weather]);
  return (
    <div className="osone-sky" data-night={z.night} style={{ background: `linear-gradient(${z.palette.sky[0]} 0%, ${z.palette.sky[1]} 50%, ${z.palette.sky[2]} 72%)` }}>
      <Landscape scene={z.scene} cover={z.weather.cover} wet={Math.max(z.weather.rain, z.weather.snow * 0.5)} fog={z.weather.fog} />
      <svg width={z.W} height={z.H} aria-hidden="true">
        {!plain && <path d={arc} fill="none" stroke={z.ink} strokeOpacity="0.34" strokeWidth="2" strokeDasharray="2 12" strokeLinecap="round" />}
      </svg>
      <SkyWeather horizon={z} kind={drawn} beside={plain} />
      {children && <div
        className="osone-sky-glow"
        style={{
          left: z.sun.x,
          top: z.sun.y,
          width: z.sun.r * (plain ? 10.2 : 17),
          height: z.sun.r * (plain ? 10.2 : 17),
          background: `radial-gradient(circle closest-side, rgba(${glow}, ${strength}) 0%, rgba(${glow}, ${strength * 0.86}) 13%, rgba(${warm}, ${strength * 0.5}) 24%, rgba(${warm}, ${strength * 0.17}) 52%, rgba(${warm}, 0) 100%)`,
        }}
      />}
      <div className="osone-sky-one" style={{ left: z.sun.x, top: z.sun.y }}>
        {children}
      </div>
      {!plain && <ul className="osone-sky-events" data-light={z.ink === PAPER} aria-label="Termine heute" style={{ color: z.ink }}>
        {labels.map((l, i) => (
          <li key={`${l.event.hour}-${l.event.title}-${i}`} data-past={l.past} title={`${clock(l.event.hour)} Uhr · ${l.event.title}`}>
            {Math.hypot(l.x - z.sun.x, l.y - z.sun.y) > z.sun.r + 10 && <i style={{ left: l.x, top: l.y }} />}
            <span className={l.words ? undefined : "osone-unseen"} data-low={l.ty > z.H * 0.46} style={l.words ? { left: l.tx, top: l.ty, color: l.ty > z.H * 0.46 ? z.inkBelow : undefined } : undefined}>
              <b style={{ fontSize: big }}>{clock(l.event.hour)}</b>
              <em style={{ fontSize: small }}>{short(l.event.title)}</em>
            </span>
          </li>
        ))}
      </ul>}
    </div>
  );
}

/* ------------------------------------------------------------------ what a name in the menu is (DialMenu.tsx) */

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
