/**
 * The land under the sky: photographs of nature in the light of the hour. Since 6.1.0 each season has two countries,
 * one for the first half of a month and one from the 16th on. The picture follows the sun: two times of day lie over
 * each other and one fades into the next. One, the arc, the appointments and the weather are drawn over it.
 */
import { useState } from "react";
import { type DayTime, type Land, PICTURES } from "./landscapePictures";

/** Winter, spring, summer, autumn: until the 15th, from the 16th. */
const LANDS: [Land, Land][] = [
  ["norway", "iceland"],
  ["canada", "newzealand"],
  ["spain", "thailand"],
  ["japan", "china"],
];

/** The seasons begin with the months of the weather services: March, June, September, December. `month` counts from 0. */
export function landOf(month: number, day: number, south: boolean): Land {
  const pair = LANDS[(Math.floor(((month + 1) % 12) / 3) + (south ? 2 : 0)) % 4] ?? ["norway", "iceland"];
  return pair[day >= 16 ? 1 : 0];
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

/** One picture for the whole day (7.0.0: paper land or an own picture); `dark` is how much of the night lies on it. */
export interface Still { src: string; dark: number }
export interface Scene { still?: Still; land: Land; under: DayTime; over: DayTime; /** How much of `over` is seen, 0 to 1. */ u: number }

export function sceneAt(tone: number, land: Land): Scene {
  const next = Math.max(1, HOURS.findIndex(([h]) => h > tone));
  const [h0, under] = HOURS[next - 1]!;
  const [h1, over] = HOURS[next]!;
  return { land, under, over, u: under === over ? 0 : Math.min(1, Math.max(0, (tone - h0) / (h1 - h0))) };
}

export const skyOf = (scene: Scene): [[string, string, string], [string, string, string]] => [PICTURES[scene.land][scene.under].sky, PICTURES[scene.land][scene.over].sky];

/** Under clouds, and more so in rain and snow, the land loses colour and light. */
export function Landscape({ scene, cover, wet, fog }: { scene: Scene; cover: number; wet: number; fog: number }) {
  const { land, under, over, u } = scene;
  const grey = Math.max(0, cover - 0.45) / 0.55;
  const picture = (time: DayTime, opacity: number) => <Shot key={`${land}-${time}`} src={PICTURES[land][time].src} opacity={opacity} />;
  return (
    <div className="osone-land" data-land={land} data-time={u > 0.5 ? over : under} aria-hidden="true" style={{ filter: grey > 0.02 ? `saturate(${(1 - 0.5 * grey).toFixed(2)}) brightness(${(1 - 0.1 * grey - 0.14 * Math.min(1, wet * 1.6)).toFixed(2)})` : undefined }}>
      {scene.still ? <Shot key={scene.still.src} src={scene.still.src} opacity={1} /> : picture(under, 1)}
      {!scene.still && under !== over && picture(over, u)}
      {scene.still && <b style={{ opacity: scene.still.dark }} />}
      {fog > 0 && <i />}
    </div>
  );
}

function Shot({ src, opacity }: { src: string; opacity: number }) {
  const [there, setThere] = useState(false);
  return <img src={src} alt="" draggable={false} decoding="async" onLoad={() => setThere(true)} style={{ opacity: there ? opacity : 0 }} />;
}
