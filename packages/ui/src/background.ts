/**
 * Einstellungen › Display (7.0.0): which picture lies behind everything. The choice is kept for this window
 * (localStorage); own pictures are copied into OSone's folder by the service, so they are there after a restart.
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
/** `src` is empty until the picture has been read from the service. */
export interface Own extends Picture { id: string; name: string }
export interface Shelf {
  api: (method: string, path: string) => Promise<Record<string, unknown> | null>;
  load: (path: string) => Promise<string | null>;
  upload: (path: string, file: Blob, about: Record<string, string>) => Promise<Record<string, unknown> | null>;
}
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

/** The list of own pictures; the chosen one is read at once, the others when Display is opened (`all`). */
export async function readOwn(shelf: Shelf, all = false): Promise<void> {
  const got = await shelf.api("GET", "backgrounds");
  if (!got) return;
  const known = new Map(now.own.map((o) => [o.id, o.src]));
  change({ own: (got.items as Omit<Own, "src">[]).map((o) => ({ ...o, src: known.get(o.id) ?? "" })) });
  if (now.set.kind === "eigen" && !now.own.some((o) => o.id === now.set.own)) setBackground({ kind: "papier", own: "" });
  await Promise.all(
    now.own.filter((o) => !o.src && (all || o.id === now.set.own)).map(async (o) => {
      const src = await shelf.load(`backgrounds/${o.id}`);
      if (src) change({ own: now.own.map((x) => (x.id === o.id ? { ...x, src } : x)) });
    }),
  );
}

/** The colours of a picture's sky, so One's words stay readable on it. */
async function measure(src: string): Promise<Sky> {
  const im = new Image();
  im.src = src;
  await im.decode();
  const c = document.createElement("canvas");
  c.width = c.height = 20;
  const g = c.getContext("2d", { willReadFrequently: true })!;
  g.drawImage(im, 0, 0, 20, 20);
  const mean = (x: number, y: number, w: number, h: number) => {
    const d = g.getImageData(x, y, w, h).data;
    const part = (k: number) => {
      let sum = 0;
      for (let i = k; i < d.length; i += 4) sum += d[i]!;
      return Math.round(sum / (d.length / 4)).toString(16).padStart(2, "0");
    };
    return `#${part(0)}${part(1)}${part(2)}`;
  };
  return [mean(0, 0, 20, 2), mean(6, 6, 8, 5), mean(0, 12, 20, 4)];
}

/** Takes a picture in and shows it. Returns what the person should read when that did not work, else "". */
export async function addOwn(shelf: Shelf, file: File): Promise<string> {
  const src = URL.createObjectURL(file);
  const failed = (words: string) => {
    URL.revokeObjectURL(src);
    return words;
  };
  let sky: Sky;
  try {
    sky = await measure(src);
  } catch {
    return failed("Dieses Bild kann OSone nicht lesen. Es gehen JPG, PNG, WebP und AVIF.");
  }
  const got = await shelf.upload("backgrounds", file, { "X-Name": encodeURIComponent(file.name), "X-Sky": sky.join(",") });
  if (!got?.ok) return failed(String(got?.message ?? "Das Bild konnte nicht gespeichert werden: OSones Dienst antwortet nicht."));
  const own: Own = { ...(got.item as Omit<Own, "src">), src };
  change({ own: [...now.own, own] });
  setBackground({ kind: "eigen", own: own.id });
  return "";
}

/** Takes an own picture away again. The file it came from stays where it is. */
export async function removeOwn(shelf: Shelf, id: string): Promise<boolean> {
  if (!(await shelf.api("DELETE", `backgrounds/${id}`))?.ok) return false;
  const gone = now.own.find((o) => o.id === id);
  if (now.set.own === id) setBackground({ kind: now.set.kind === "eigen" ? "papier" : now.set.kind, own: "" });
  change({ own: now.own.filter((o) => o.id !== id) });
  if (gone?.src) URL.revokeObjectURL(gone.src);
  return true;
}
