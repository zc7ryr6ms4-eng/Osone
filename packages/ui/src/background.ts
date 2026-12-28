/**
 * Einstellungen › Display (7.0.0): which picture lies behind everything. Kept for this window (localStorage).
 * The paper lands are made with Nano Banana (Google Gemini), one for each season.
 */
import { useSyncExternalStore } from "react";
import autumn from "./assets/paper/autumn.webp";
import spring from "./assets/paper/spring.webp";
import summer from "./assets/paper/summer.webp";
import winter from "./assets/paper/winter.webp";

export type Season = "winter" | "spring" | "summer" | "autumn";
type Sky = [string, string, string];
export interface Picture { src: string; sky: Sky }
/** `sky` is measured in each picture: its upper edge, the middle where One's words stand, below it. */
export const PAPER_LANDS: Record<Season, Picture> = {
  spring: { src: spring, sky: ["#f5e2da", "#ebd4c8", "#b9b09e"] },
  summer: { src: summer, sky: ["#f1dca8", "#e0ca96", "#8a9a78"] },
  autumn: { src: autumn, sky: ["#9a4f31", "#be6e43", "#8a482f"] },
  winter: { src: winter, sky: ["#cad2d4", "#bcc6ca", "#7b8790"] },
};
export const SEASONS: [Season, string][] = [["spring", "Frühling"], ["summer", "Sommer"], ["autumn", "Herbst"], ["winter", "Winter"]];

export interface Background { kind: "papier" | "natur" | "eigen"; season: "auto" | Season; own: string; light: boolean }
export interface Own extends Picture { id: string; name: string }
const KEY = "osone.background";
const START: Background = { kind: "papier", season: "auto", own: "", light: true };

function read(): Background {
  const asked = /[&#]bg=([a-z]+)/.exec(window.location.hash)?.[1];
  if (asked === "natur") return { ...START, kind: "natur" };
  if (asked) return { ...START, season: asked as Season };
  try {
    return { ...START, ...(JSON.parse(localStorage.getItem(KEY) ?? "{}") as Partial<Background>) };
  } catch {
    return START;
  }
}
let now = { set: read(), own: [] as Own[] };
const heard = new Set<() => void>();
function change(next: Partial<typeof now>) {
  now = { ...now, ...next };
  heard.forEach((f) => f());
}
export function setBackground(part: Partial<Background>) {
  change({ set: { ...now.set, ...part } });
  try {
    localStorage.setItem(KEY, JSON.stringify(now.set));
  } catch { /* it lasts until the window closes */ }
}
export const useBackground = () => useSyncExternalStore((f) => (heard.add(f), () => heard.delete(f)), () => now);
export const seasonOf = (month: number, south: boolean): Season => (["winter", "spring", "summer", "autumn"] as const)[(Math.floor(((month + 1) % 12) / 3) + (south ? 2 : 0)) % 4]!;

/** An own picture: its sky is measured here, so One's words stay readable on it. */
export async function addOwn(file: File): Promise<void> {
  const src = URL.createObjectURL(file);
  const im = new Image();
  im.src = src;
  await im.decode();
  const c = document.createElement("canvas");
  c.width = c.height = 20;
  const g = c.getContext("2d")!;
  g.drawImage(im, 0, 0, 20, 20);
  const mean = (x: number, y: number, w: number, h: number) => {
    const d = g.getImageData(x, y, w, h).data;
    return "#" + [0, 1, 2].map((k) => { let s = 0; for (let i = k; i < d.length; i += 4) s += d[i]!; return Math.round(s / (d.length / 4)).toString(16).padStart(2, "0"); }).join("");
  };
  const own: Own = { id: `${Date.now()}`, name: file.name, src, sky: [mean(0, 0, 20, 2), mean(6, 6, 8, 5), mean(0, 12, 20, 4)] };
  change({ own: [...now.own, own] });
  setBackground({ kind: "eigen", own: own.id });
}
