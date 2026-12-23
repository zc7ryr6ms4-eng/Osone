import { useEffect, useRef } from "react";

/** The red display of the thisismade devices (MMP-1, MAIL-1), drawn as they draw it: seven segments, level cells. */
const ON = "#ff2114";
const OFF = "#330a09";
const SEGMENTS: Record<string, string> = { "0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abcdfg" };

export interface LcdText { text: string; x: number; y: number; size: number; on?: boolean; right?: boolean; max?: number; raw?: boolean }
export interface LcdDigits { text: string; x: number; y: number; w: number; h: number; step: number }
export interface LcdCells { x: number; y: number; w: number; h: number; count: number; lit: number; amber?: "last" | "end" }
export interface LcdContent { width: number; height: number; texts: LcdText[]; digits: LcdDigits[]; cells: LcdCells[]; label: string }

export function Lcd({ content }: { content: LcdContent }) {
  const box = useRef<HTMLCanvasElement>(null);
  const now = useRef(content);
  now.current = content;
  const paint = useRef(() => undefined as void);
  paint.current = () => {
    const el = box.current;
    const c = el?.getContext("2d");
    const { width: W, height: H, texts, digits, cells } = now.current;
    if (!el || !c || !el.clientWidth) return;
    const sharp = Math.min(3, window.devicePixelRatio || 1);
    const w = Math.round(el.clientWidth * sharp);
    const h = Math.round((el.clientWidth * sharp * H) / W);
    if (el.width !== w || el.height !== h) {
      el.width = w;
      el.height = h;
    }
    const k = w / W;
    c.setTransform(k, 0, 0, k, 0, 0);
    c.clearRect(0, 0, W, H);
    c.fillStyle = "#0f0e0e";
    c.beginPath();
    c.roundRect(0, 0, W, H, 9);
    c.fill();
    const glass = c.createLinearGradient(0, 0, 0, H);
    glass.addColorStop(0, "#ffffff12");
    glass.addColorStop(0.5, "#ffffff00");
    c.fillStyle = glass;
    c.fill();
    for (const d of digits) [...d.text].forEach((ch, i) => segment(c, ch, d.x + i * d.step, d.y, d.w, d.h, k));
    for (const t of texts) {
      c.font = `600 ${t.size}px "DM Sans", sans-serif`;
      c.textAlign = t.right ? "right" : "left";
      c.fillStyle = t.on === false ? OFF : ON;
      let said = t.raw ? t.text : t.text.toUpperCase();
      if (t.max) while (said.length > 1 && c.measureText(said).width > t.max) said = `${said.slice(0, -2)}…`;
      c.fillText(said, t.x, t.y);
    }
    for (const b of cells) {
      const step = b.w / b.count;
      for (let i = 0; i < b.count; i++) {
        const lit = i < b.lit;
        const amber = b.amber === "last" ? lit && i === b.lit - 1 && b.lit > 1 : b.amber === "end" && i >= b.count - 6;
        c.fillStyle = amber ? (lit ? "#ff9e24" : "#331c08") : lit ? ON : OFF;
        c.fillRect(b.x + i * step, b.y, step - 2.2, b.h);
      }
    }
  };
  useEffect(() => paint.current());
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const seen = new ResizeObserver(() => paint.current());
    seen.observe(el);
    void document.fonts?.ready.then(() => paint.current());
    return () => seen.disconnect();
  }, []);
  return <canvas ref={box} className="osone-lcd" role="img" aria-label={content.label} style={{ aspectRatio: `${content.width} / ${content.height}` }} />;
}

function segment(c: CanvasRenderingContext2D, ch: string, x: number, y: number, w: number, h: number, k: number) {
  if (ch === ":") {
    c.fillStyle = ON;
    for (const e of [0.31, 0.69]) {
      c.beginPath();
      c.arc(x + 2 + h * (1 - e) * 0.08, y + h * e, h * 0.066, 0, 7);
      c.fill();
    }
    return;
  }
  const lit = SEGMENTS[ch] ?? "";
  const t = Math.max(2, w * 0.17);
  const half = h / 2;
  const slant = (a: number, b: number): [number, number] => [x + a + (h - b) * 0.08, y + b];
  const flat = (b: number): [number, number][] => {
    const a = t / 2 + 1;
    const l = w - t - 2;
    return [[a, b], [a + t / 2, b - t / 2], [a + l - t / 2, b - t / 2], [a + l, b], [a + l - t / 2, b + t / 2], [a + t / 2, b + t / 2]];
  };
  const tall = (a: number, b: number): [number, number][] => {
    const l = half - t / 2 - 2;
    return [[a, b], [a + t / 2, b + t / 2], [a + t / 2, b + l - t / 2], [a, b + l], [a - t / 2, b + l - t / 2], [a - t / 2, b + t / 2]];
  };
  const shapes: Record<string, [number, number][]> = {
    a: flat(t / 2), g: flat(half), d: flat(h - t / 2),
    f: tall(t / 2, t / 2 + 1), e: tall(t / 2, half + 1), b: tall(w - t / 2, t / 2 + 1), c: tall(w - t / 2, half + 1),
  };
  for (const [name, points] of Object.entries(shapes)) {
    const on = lit.includes(name);
    c.fillStyle = on ? ON : OFF;
    c.shadowColor = on ? ON : "transparent";
    c.shadowBlur = on ? 7 * k : 0;
    c.beginPath();
    points.forEach(([a, b], i) => (i ? c.lineTo(...slant(a, b)) : c.moveTo(...slant(a, b))));
    c.fill();
  }
  c.shadowBlur = 0;
}

/** A time as the display shows it: digits, colon, digits. */
export function clockDigits(text: string, x: number, y: number, w: number, h: number, step: number): LcdDigits[] {
  const [minutes = "", seconds = ""] = text.split(":");
  const left = minutes.padStart(3);
  return [
    { text: left, x, y, w, h, step },
    { text: ":", x: x + 3 * step, y, w, h, step },
    { text: seconds, x: x + 3 * step + h * 0.24, y, w, h, step },
  ];
}
