/**
 * The weather outside, in the sky (5.0.0): clouds that drift with the wind, rain that falls on the hill, snow that
 * settles on it, fog, and far-off lightning. Drawn on one canvas behind One, her words and the appointments.
 *
 * It must cost little, because the language model needs the computer: the clouds are drawn once and only moved, the
 * canvas is smaller than the window, 24 pictures a second at most, 10 beside an open page, none while hidden.
 */
import { useEffect, useRef } from "react";
import { type Horizon, WAVES_HEIGHT, hillAt, mix } from "./Horizon";

export interface SkyKind {
  /** How much of the sky the clouds cover, 0 to 1. */
  cover: number;
  rain: number;
  snow: number;
  fog: number;
  thunder: boolean;
  /** Wind in km/h. */
  wind: number;
}

export const CLEAR: SkyKind = { cover: 0, rain: 0, snow: 0, fog: 0, thunder: false, wind: 0 };

/** What a weather code (WMO) looks like. The measured cloud cover counts where the code says nothing stronger. */
export function skyKind(code: number, clouds: number, wind: number): SkyKind {
  const least = code === 3 ? 0.85 : code === 2 ? 0.4 : code === 1 ? 0.12 : code === 45 || code === 48 ? 0.5 : code >= 51 ? 0.75 : 0;
  const most = code === 0 ? 0.1 : code === 1 ? 0.3 : code === 2 ? 0.6 : 1;
  const amount: Record<number, number> = { 51: 0.15, 53: 0.25, 55: 0.35, 56: 0.2, 57: 0.35, 61: 0.35, 63: 0.6, 65: 1, 66: 0.4, 67: 0.7, 71: 0.35, 73: 0.65, 75: 1, 77: 0.3, 80: 0.4, 81: 0.65, 82: 1, 85: 0.5, 86: 1, 95: 0.8, 96: 0.9, 99: 1 };
  const much = amount[code] ?? 0;
  const snows = (code >= 71 && code <= 77) || code === 85 || code === 86;
  return {
    cover: Math.min(most, Math.max(least, clouds / 100)),
    rain: snows ? 0 : much,
    snow: snows ? much : 0,
    fog: code === 45 || code === 48 ? 1 : 0,
    thunder: code >= 95,
    wind: Math.max(0, wind),
  };
}

function numbers(seed: number): () => number {
  let s = seed;
  return () => {
    s = (s * 16807) % 2147483647;
    return s / 2147483647;
  };
}

/** One cloud: soft round pieces on a flat base, lighter on top. */
function cloudPicture(seed: number, light: string, shade: string): HTMLCanvasElement {
  const el = document.createElement("canvas");
  el.width = 460;
  el.height = 190;
  const c = el.getContext("2d");
  if (!c) return el;
  const next = numbers(seed);
  const puff = (x: number, y: number, r: number, colour: string, a: number) => {
    const g = c.createRadialGradient(x, y, 0, x, y, r);
    const hex = (v: number) => Math.round(v * 255).toString(16).padStart(2, "0");
    g.addColorStop(0, colour + hex(a));
    g.addColorStop(0.55, colour + hex(a * 0.62));
    g.addColorStop(1, `${colour}00`);
    c.fillStyle = g;
    c.fillRect(x - r, y - r, r * 2, r * 2);
  };
  const parts = Array.from({ length: 15 }, (_, i) => {
    const u = (i + 0.5) / 15;
    const high = Math.sin(Math.PI * u) ** 0.8;
    return { x: 62 + u * 336 + (next() - 0.5) * 26, y: 128 - high * (26 + next() * 40), r: 30 + high * (22 + next() * 26) };
  });
  for (const p of parts) puff(p.x, p.y + 17, p.r * 1.05, shade, 0.55);
  for (const p of parts) puff(p.x, p.y - 5, p.r * 0.92, light, 0.7);
  return el;
}

export function SkyWeather({ horizon: z, kind, beside }: { horizon: Horizon; kind: SkyKind; beside: boolean }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const { W, H, k, night } = z;
  const sky = z.palette.sky[1] ?? "#cd4f33";
  const onDark = z.ink === "#fffdf9";
  // Light letters stand on this sky: then the clouds stay close to its colour. Steps, so the clouds are not drawn anew every minute.
  const light = mix(sky, "#fffdf9", night ? 0.2 : onDark ? 0.3 : 0.62);
  const shade = mix(sky, "#3a181c", night ? 0.25 : onDark ? 0.2 : 0.1);
  const colours = useRef({ light, shade });
  colours.current = { light, shade };
  const { cover, rain, snow, fog, thunder, wind } = kind;
  const nothing = cover < 0.05 && !rain && !snow && !fog;

  useEffect(() => {
    const el = canvas.current;
    const c = el?.getContext("2d");
    if (!el || !c || nothing) return;
    const scale = Math.min(1, 1500 / W);
    const w = Math.round(W * scale);
    const h = Math.round(H * scale);
    el.width = w;
    el.height = h;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const next = numbers(4711);
    const area = (w * h) / 1_000_000;
    const kk = k * scale;

    let made = "";
    let pictures: HTMLCanvasElement[] = [];
    const count = Math.round(cover * 17);
    const clouds = Array.from({ length: count }, (_, i) => {
      const deep = next(); // 0 far away, 1 near
      return { x: ((i + next() * 0.7) / Math.max(1, count)) * (w + 700 * kk) - 350 * kk, y: h * (0.03 + 0.3 * next() * (0.5 + cover / 2)), size: (0.95 + deep * 1.5) * kk, speed: (1.5 + wind * 0.22) * (0.4 + deep) * scale, of: i % 5, a: 0.5 + 0.4 * deep };
    });
    const slant = Math.min(0.75, wind / 70);
    const drops = Array.from({ length: Math.round(rain * 760 * area) }, (_, i) => {
      // Three depths (6.1.0): many fine drops far away, fewer in between, a few long ones close by.
      const deep = i % 10 < 6 ? 0 : i % 10 < 9 ? 1 : 2;
      return { deep, x: next() * w * 1.4 - w * 0.4, y: next() * h, v: (560 + deep * 330 + next() * 260) * scale, l: 11 + deep * 15 + next() * 13 };
    });
    const rings: { x: number; y: number; age: number }[] = [];
    const flakes = Array.from({ length: Math.round(snow * 430 * area) }, () => {
      const near = next();
      return { x: next() * w, y: next() * h, r: (1 + near ** 4 * 6.4) * Math.max(0.75, kk), v: (26 + near * near * 92) * scale, p: next() * 6.3 };
    });
    let flashAt = 5 + next() * 8;
    const ground = (x: number) => h - (WAVES_HEIGHT - hillAt(x / scale, W)) * scale;

    let frame = 0;
    let last = 0;
    let time = 0;
    const gap = beside ? 100 : rain || snow ? 41 : 66;
    const draw = (t: number) => {
      if (!still) frame = requestAnimationFrame(draw);
      if (last && t - last < gap - 4) return;
      const dt = last ? Math.min(0.12, (t - last) / 1000) : 0;
      last = t;
      time += dt;
      const now = colours.current;
      if (made !== now.light + now.shade) {
        made = now.light + now.shade;
        pictures = [3, 11, 23, 37, 53].map((s) => cloudPicture(s, now.light, now.shade));
      }
      c.clearRect(0, 0, w, h);
      if (thunder && !still && time > flashAt) {
        // One soft glow behind the clouds, never a flicker.
        const age = time - flashAt;
        if (age < 0.9) {
          c.fillStyle = `rgba(255, 246, 228, ${(0.3 * Math.sin((Math.PI * age) / 0.9)).toFixed(3)})`;
          c.fillRect(0, 0, w, h * 0.62);
        } else flashAt = time + 14 + Math.random() * 20;
      }
      for (const cl of clouds) {
        const pic = pictures[cl.of];
        if (!pic) continue;
        cl.x += cl.speed * dt;
        const cw = pic.width * cl.size;
        if (cl.x > w + 20) cl.x = -cw;
        c.globalAlpha = cl.a;
        c.drawImage(pic, cl.x, cl.y, cw, pic.height * cl.size);
      }
      if (fog) {
        for (let i = 0; i < 4; i++) {
          const y = h * (0.36 + i * 0.15) + Math.sin(time * 0.07 + i * 2) * 14 * kk;
          const g = c.createLinearGradient(0, y - 100 * kk, 0, y + 100 * kk);
          g.addColorStop(0, `${now.light}00`);
          g.addColorStop(0.5, `${now.light}8c`);
          g.addColorStop(1, `${now.light}00`);
          c.globalAlpha = 0.75 + 0.25 * Math.sin(time * 0.11 + i);
          c.fillStyle = g;
          c.fillRect(0, y - 100 * kk, w, 200 * kk);
        }
      }
      c.globalAlpha = 1;
      if (drops.length) {
        for (let deep = 0; deep < 3; deep++) {
        c.strokeStyle = `rgba(245, 249, 252, ${((night ? 0.3 : 0.44) + deep * 0.1).toFixed(2)})`;
        c.lineWidth = Math.max(0.8, (1.1 + deep * 0.85) * kk);
        c.beginPath();
        for (const d of drops) {
          if (d.deep !== deep) continue;
          d.y += d.v * dt;
          d.x += d.v * slant * dt;
          const floor = ground(d.x);
          if (d.y > floor) {
            if (rings.length < 130 && d.x > 0 && d.x < w) rings.push({ x: d.x, y: floor, age: 0 });
            d.y = -30 * Math.random();
            d.x = Math.random() * w * 1.4 - w * 0.4;
          }
          c.moveTo(d.x, d.y);
          c.lineTo(d.x - d.l * kk * slant, d.y - d.l * kk);
        }
        c.stroke();
        }
        for (let i = rings.length - 1; i >= 0; i--) {
          const r = rings[i]!;
          r.age += dt;
          if (r.age > 0.32) {
            rings.splice(i, 1);
            continue;
          }
          c.globalAlpha = 0.7 * (1 - r.age / 0.32);
          c.beginPath();
          c.ellipse(r.x, r.y - 1, (2 + r.age * 26) * kk, (0.8 + r.age * 8) * kk, 0, Math.PI, 2 * Math.PI);
          c.stroke();
        }
        c.globalAlpha = 1;
      }
      if (flakes.length) {
        c.fillStyle = "#fffdf9";
        c.globalAlpha = 0.86;
        c.beginPath();
        for (const f of flakes) {
          f.y += f.v * dt;
          f.x += (Math.sin(time * 0.9 + f.p) * 13 * kk + wind * 1.1 * scale) * dt;
          if (f.y > ground(f.x) + 2) {
            f.y = -6;
            f.x = Math.random() * w;
          }
          if (f.x > w + 5) f.x = -5;
          c.moveTo(f.x + f.r, f.y);
          c.arc(f.x, f.y, f.r, 0, 6.3);
        }
        c.fill();
        c.globalAlpha = 1;
      }
    };
    if (still) draw(1);
    else frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  }, [W, H, k, cover, rain, snow, fog, thunder, wind, night, beside, nothing]);

  if (nothing) return null;
  return <canvas ref={canvas} className="osone-sky-weather" aria-hidden="true" data-rain={rain > 0} data-snow={snow > 0} data-cover={cover.toFixed(2)} />;
}
