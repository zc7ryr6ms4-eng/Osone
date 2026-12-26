/**
 * The land under the sky (6.0.0): sixteen painted pictures of one and the same valley, four for each season. They were
 * made with Nano Banana (Google Gemini) in OSone's colours. The picture follows the sun: two times of day lie over each
 * other and one fades into the next. One, the arc, the appointments and the weather are drawn over it as before.
 */
import { useState } from "react";
import autumnDay from "../assets/landscape/autumn-day.webp";
import autumnEvening from "../assets/landscape/autumn-evening.webp";
import autumnMorning from "../assets/landscape/autumn-morning.webp";
import autumnNight from "../assets/landscape/autumn-night.webp";
import springDay from "../assets/landscape/spring-day.webp";
import springEvening from "../assets/landscape/spring-evening.webp";
import springMorning from "../assets/landscape/spring-morning.webp";
import springNight from "../assets/landscape/spring-night.webp";
import summerDay from "../assets/landscape/summer-day.webp";
import summerEvening from "../assets/landscape/summer-evening.webp";
import summerMorning from "../assets/landscape/summer-morning.webp";
import summerNight from "../assets/landscape/summer-night.webp";
import winterDay from "../assets/landscape/winter-day.webp";
import winterEvening from "../assets/landscape/winter-evening.webp";
import winterMorning from "../assets/landscape/winter-morning.webp";
import winterNight from "../assets/landscape/winter-night.webp";

export type Season = "spring" | "summer" | "autumn" | "winter";
export type DayTime = "morning" | "day" | "evening" | "night";

interface Picture { src: string; /** Measured in the picture: its upper edge, the middle where One's words stand, just above the hills. */ sky: [string, string, string] }

const PICTURES: Record<Season, Record<DayTime, Picture>> = {
  spring: {
    morning: { src: springMorning, sky: ["#d9a89f", "#f6dfc8", "#f8e3c8"] },
    day: { src: springDay, sky: ["#d98f81", "#efd3b6", "#f1d8b9"] },
    evening: { src: springEvening, sky: ["#ce6956", "#f7c18d", "#f7c083"] },
    night: { src: springNight, sky: ["#20151e", "#6a4945", "#7f594e"] },
  },
  summer: {
    morning: { src: summerMorning, sky: ["#e1997b", "#f7debf", "#f9e2c1"] },
    day: { src: summerDay, sky: ["#d78f81", "#eed2b6", "#f0d7b9"] },
    evening: { src: summerEvening, sky: ["#ca6957", "#f5c18e", "#f6c084"] },
    night: { src: summerNight, sky: ["#1f131d", "#6b4945", "#7f584e"] },
  },
  autumn: {
    morning: { src: autumnMorning, sky: ["#e3997b", "#f8debf", "#fae2c1"] },
    day: { src: autumnDay, sky: ["#da8e80", "#f1d3b6", "#f3d9b9"] },
    evening: { src: autumnEvening, sky: ["#c96856", "#f5c08c", "#f5bf83"] },
    night: { src: autumnNight, sky: ["#1d121b", "#6b4844", "#80584d"] },
  },
  winter: {
    morning: { src: winterMorning, sky: ["#d8a9a0", "#f5dec8", "#f7e2c8"] },
    day: { src: winterDay, sky: ["#e39a8d", "#f3dac4", "#f5dfc6"] },
    evening: { src: winterEvening, sky: ["#90656d", "#e6b091", "#eeb88f"] },
    night: { src: winterNight, sky: ["#21161e", "#694a46", "#7e594e"] },
  },
};

/** The seasons begin with the months of the weather services: March, June, September, December. */
export function seasonOf(month: number, south: boolean): Season {
  const seasons: Season[] = ["winter", "spring", "summer", "autumn"];
  return seasons[(Math.floor(((month + 1) % 12) / 3) + (south ? 2 : 0)) % 4] ?? "winter";
}

/** The hour in a common day (Horizon.tsx, `tone`) at which a picture stands alone; between two it fades. */
const HOURS: [number, DayTime][] = [
  [0, "night"],
  [5.3, "night"],
  [6.9, "morning"],
  [9.6, "morning"],
  [11.6, "day"],
  [16.4, "day"],
  [18.2, "evening"],
  [19.5, "evening"],
  [21, "night"],
  [24, "night"],
];

export interface Scene { season: Season; under: DayTime; over: DayTime; /** How much of `over` is seen, 0 to 1. */ u: number }

export function sceneAt(tone: number, season: Season): Scene {
  const next = Math.max(1, HOURS.findIndex(([h]) => h > tone));
  const [h0, under] = HOURS[next - 1]!;
  const [h1, over] = HOURS[next]!;
  return { season, under, over, u: under === over ? 0 : Math.min(1, Math.max(0, (tone - h0) / (h1 - h0))) };
}

export const skyOf = (scene: Scene): [[string, string, string], [string, string, string]] => [PICTURES[scene.season][scene.under].sky, PICTURES[scene.season][scene.over].sky];

/** Under clouds the land loses colour and light. */
export function Landscape({ scene, cover, fog }: { scene: Scene; cover: number; fog: number }) {
  const { season, under, over, u } = scene;
  const grey = Math.max(0, cover - 0.45) / 0.55;
  const picture = (time: DayTime, opacity: number) => <Shot key={`${season}-${time}`} src={PICTURES[season][time].src} opacity={opacity} />;
  return (
    <div className="osone-land" data-season={season} data-time={u > 0.5 ? over : under} aria-hidden="true" style={{ filter: grey > 0.02 ? `saturate(${(1 - 0.42 * grey).toFixed(2)}) brightness(${(1 - 0.07 * grey).toFixed(2)})` : undefined }}>
      {picture(under, 1)}
      {under !== over && picture(over, u)}
      {fog > 0 && <i />}
    </div>
  );
}

function Shot({ src, opacity }: { src: string; opacity: number }) {
  const [there, setThere] = useState(false);
  return <img src={src} alt="" draggable={false} decoding="async" onLoad={() => setThere(true)} style={{ opacity: there ? opacity : 0 }} />;
}
