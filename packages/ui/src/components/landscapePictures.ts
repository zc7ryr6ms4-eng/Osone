/**
 * The pictures of the land and the colours of their skies. Made with Nano Banana (Google Gemini).
 * Each is 2560 x 1440, taken from the original of 2688 x 1512 and only made smaller, never enlarged (6.2.0).
 * `sky` is measured in each picture: its upper edge, the middle where One's words stand, just above the land.
 */
import norwayMorning from "../assets/landscape/norway-morning.webp";
import norwayDay from "../assets/landscape/norway-day.webp";
import norwayEvening from "../assets/landscape/norway-evening.webp";
import norwayNight from "../assets/landscape/norway-night.webp";
import icelandMorning from "../assets/landscape/iceland-morning.webp";
import icelandDay from "../assets/landscape/iceland-day.webp";
import icelandEvening from "../assets/landscape/iceland-evening.webp";
import icelandNight from "../assets/landscape/iceland-night.webp";
import canadaMorning from "../assets/landscape/canada-morning.webp";
import canadaDay from "../assets/landscape/canada-day.webp";
import canadaEvening from "../assets/landscape/canada-evening.webp";
import canadaNight from "../assets/landscape/canada-night.webp";
import newzealandMorning from "../assets/landscape/newzealand-morning.webp";
import newzealandDay from "../assets/landscape/newzealand-day.webp";
import newzealandEvening from "../assets/landscape/newzealand-evening.webp";
import newzealandNight from "../assets/landscape/newzealand-night.webp";
import spainMorning from "../assets/landscape/spain-morning.webp";
import spainDay from "../assets/landscape/spain-day.webp";
import spainEvening from "../assets/landscape/spain-evening.webp";
import spainNight from "../assets/landscape/spain-night.webp";
import thailandMorning from "../assets/landscape/thailand-morning.webp";
import thailandDay from "../assets/landscape/thailand-day.webp";
import thailandEvening from "../assets/landscape/thailand-evening.webp";
import thailandNight from "../assets/landscape/thailand-night.webp";
import japanMorning from "../assets/landscape/japan-morning.webp";
import japanDay from "../assets/landscape/japan-day.webp";
import japanEvening from "../assets/landscape/japan-evening.webp";
import japanNight from "../assets/landscape/japan-night.webp";
import chinaMorning from "../assets/landscape/china-morning.webp";
import chinaDay from "../assets/landscape/china-day.webp";
import chinaEvening from "../assets/landscape/china-evening.webp";
import chinaNight from "../assets/landscape/china-night.webp";

export type Land = "norway" | "iceland" | "canada" | "newzealand" | "spain" | "thailand" | "japan" | "china";
export type DayTime = "morning" | "day" | "evening" | "night";
export interface Picture { src: string; sky: [string, string, string] }

export const PICTURES: Record<Land, Record<DayTime, Picture>> = {
  norway: {
    morning: { src: norwayMorning, sky: ["#89a4c5", "#c3d0df", "#a6acb5"] },
    day: { src: norwayDay, sky: ["#74a1cd", "#aecce5", "#a0acb8"] },
    evening: { src: norwayEvening, sky: ["#3d5784", "#7f8eab", "#85838b"] },
    night: { src: norwayNight, sky: ["#1d3652", "#4d7483", "#657687"] },
  },
  iceland: {
    morning: { src: icelandMorning, sky: ["#82a4cf", "#c3d4e4", "#acabaf"] },
    day: { src: icelandDay, sky: ["#7ea5d3", "#bbd6ec", "#a8adb5"] },
    evening: { src: icelandEvening, sky: ["#4b5c7f", "#9c9ca8", "#9e8d8a"] },
    night: { src: icelandNight, sky: ["#213e57", "#517c8d", "#75818f"] },
  },
  canada: {
    morning: { src: canadaMorning, sky: ["#92abd0", "#c1d0e5", "#81858a"] },
    day: { src: canadaDay, sky: ["#779fcd", "#a9c4e1", "#7e868d"] },
    evening: { src: canadaEvening, sky: ["#3e5b87", "#9395a5", "#726c6b"] },
    night: { src: canadaNight, sky: ["#182b45", "#384a63", "#4f555d"] },
  },
  newzealand: {
    morning: { src: newzealandMorning, sky: ["#839ec8", "#b5c7dc", "#a0a7af"] },
    day: { src: newzealandDay, sky: ["#6097d3", "#9bc4e8", "#96adbe"] },
    evening: { src: newzealandEvening, sky: ["#6179a4", "#a4a8b2", "#887e7b"] },
    night: { src: newzealandNight, sky: ["#273145", "#535867", "#484f5a"] },
  },
  spain: {
    morning: { src: spainMorning, sky: ["#a0b9da", "#d4d9de", "#969184"] },
    day: { src: spainDay, sky: ["#78a5d6", "#b0cbe4", "#898d8a"] },
    evening: { src: spainEvening, sky: ["#6d83b0", "#b4b8c3", "#887968"] },
    night: { src: spainNight, sky: ["#192a41", "#425266", "#494c4a"] },
  },
  thailand: {
    morning: { src: thailandMorning, sky: ["#8cadd1", "#c5ccd3", "#868783"] },
    day: { src: thailandDay, sky: ["#78a9d8", "#b5cbdd", "#76858b"] },
    evening: { src: thailandEvening, sky: ["#617ba6", "#aea4a6", "#74695e"] },
    night: { src: thailandNight, sky: ["#0f223a", "#3c4d65", "#34404a"] },
  },
  japan: {
    morning: { src: japanMorning, sky: ["#84a1c6", "#acc0d7", "#aeaeb5"] },
    day: { src: japanDay, sky: ["#6796c9", "#89b2da", "#95a5bb"] },
    evening: { src: japanEvening, sky: ["#476595", "#6982ab", "#818396"] },
    night: { src: japanNight, sky: ["#324664", "#495a74", "#4c556a"] },
  },
  china: {
    morning: { src: chinaMorning, sky: ["#80a4ce", "#c8d5e2", "#ada9a6"] },
    day: { src: chinaDay, sky: ["#76a4d4", "#c0d6e9", "#aaadb0"] },
    evening: { src: chinaEvening, sky: ["#627aa2", "#b9b6be", "#a9968c"] },
    night: { src: chinaNight, sky: ["#182e49", "#506782", "#666a71"] },
  },
};
