/**
 * Sun and moon for a place and a day (5.0.0), worked out on this computer: nothing is asked of the internet for it.
 * Sunrise and sunset after the usual sunrise equation (good to about two minutes); the moon's phase from the
 * largest terms of its orbit (good to about one degree, that is two hours).
 */
const RAD = Math.PI / 180;
const DAY_MS = 86_400_000;
const J2000 = Date.UTC(2000, 0, 1, 12);
const sin = (d: number) => Math.sin(d * RAD);
const cos = (d: number) => Math.cos(d * RAD);

const sunLongitude = (d: number): number => {
  const m = 357.5291 + 0.98560028 * d;
  return m + 1.9148 * sin(m) + 0.02 * sin(2 * m) + 0.0003 * sin(3 * m) + 282.9372;
};

/** Hours of this computer's clock (8.6 is 8:36), or null where the sun does not rise or not set that day. */
export function sunTimes(day: Date, latitude: number, longitude: number): { rise: number; set: number } | null {
  const noonUtc = Date.UTC(day.getFullYear(), day.getMonth(), day.getDate(), 12);
  const d = Math.round((noonUtc - J2000) / DAY_MS) - longitude / 360;
  const m = 357.5291 + 0.98560028 * d;
  const l = sunLongitude(d);
  const transit = d + 0.0053 * sin(m) - 0.0069 * sin(2 * l);
  const decl = Math.asin(sin(l) * sin(23.4397)) / RAD;
  const c = (sin(-0.833) - sin(latitude) * sin(decl)) / (cos(latitude) * cos(decl));
  if (Math.abs(c) >= 1) return null;
  const half = Math.acos(c) / RAD / 360;
  const midnight = new Date(day.getFullYear(), day.getMonth(), day.getDate()).getTime();
  const hour = (t: number) => (J2000 + t * DAY_MS - midnight) / 3_600_000;
  const rise = hour(transit - half);
  const set = hour(transit + half);
  return rise > 0 && set < 24 ? { rise, set } : null;
}

/** How far the moon has gone round since new moon: 0 new, 0.25 first quarter, 0.5 full, 0.75 last quarter. */
export function moonPhase(at: Date): number {
  const d = (at.getTime() - J2000) / DAY_MS;
  const m = 134.963 + 13.064993 * d;
  const ms = 357.5291 + 0.98560028 * d;
  const moon = 218.316 + 13.176396 * d;
  const e = moon - sunLongitude(d);
  const true_ = e + 6.289 * sin(m) + 1.274 * sin(2 * e - m) + 0.658 * sin(2 * e) - 0.186 * sin(ms);
  return (((true_ % 360) + 360) % 360) / 360;
}

/** The lit part of a disc of radius r around 0,0 as an SVG path, as seen from the northern half of the earth. */
export function litPath(phase: number, r: number, south = false): string {
  const waxing = phase <= 0.5;
  const right = waxing !== south;
  const angle = (waxing ? phase : 1 - phase) * 360;
  const rx = (Math.abs(cos(angle)) * r).toFixed(2);
  const outer = right ? 1 : 0;
  const inner = angle < 90 === right ? 0 : 1;
  return `M0 ${-r}A${r} ${r} 0 0 ${outer} 0 ${r}A${rx} ${r} 0 0 ${inner} 0 ${-r}Z`;
}

export function phaseWord(phase: number): string {
  if (phase < 0.03 || phase > 0.97) return "Neumond";
  if (phase < 0.22) return "zunehmende Sichel";
  if (phase < 0.28) return "erstes Viertel";
  if (phase < 0.47) return "zunehmender Mond";
  if (phase <= 0.53) return "Vollmond";
  if (phase < 0.72) return "abnehmender Mond";
  return phase < 0.78 ? "letztes Viertel" : "abnehmende Sichel";
}
