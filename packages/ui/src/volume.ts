/** How loud One speaks, 0 to 1. Kept in this window's storage; it changes only the playback, never her voice. */
const VOLUME_KEY = "osone.voice.volume";

export const readVolume = (): number => {
  try {
    const kept = localStorage.getItem(VOLUME_KEY);
    const v = kept === null ? 1 : Number(kept);
    return Number.isFinite(v) ? Math.min(1, Math.max(0, v)) : 1;
  } catch {
    return 1;
  }
};

export const keepVolume = (v: number): void => {
  try {
    localStorage.setItem(VOLUME_KEY, String(v));
  } catch {
    /* per-viewer convenience only */
  }
};

/** The ear hears in ratios: half way round the dial should sound about half as loud. */
export const gainOf = (v: number): number => v ** 1.5;
