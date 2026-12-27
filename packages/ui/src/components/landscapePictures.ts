/**
 * The pictures of the land (6.1.0) and the colours of their skies. Made with Nano Banana (Google Gemini).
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
    morning: { src: norwayMorning, sky: ["#8aa4c5", "#c3d1df", "#a6acb5"] },
    day: { src: norwayDay, sky: ["#75a2cd", "#afcde6", "#a1adb9"] },
    evening: { src: norwayEvening, sky: ["#3d5885", "#808fab", "#85838b"] },
    night: { src: norwayNight, sky: ["#1d3753", "#4e7584", "#657787"] },
  },
  iceland: {
    morning: { src: icelandMorning, sky: ["#82a5d0", "#c4d5e4", "#acaaaf"] },
    day: { src: icelandDay, sky: ["#7ea6d3", "#bbd7ec", "#a9adb6"] },
    evening: { src: icelandEvening, sky: ["#4c5d7f", "#9c9da8", "#9e8d8a"] },
    night: { src: icelandNight, sky: ["#213f58", "#527c8e", "#758190"] },
  },
  canada: {
    morning: { src: canadaMorning, sky: ["#93acd0", "#c1d1e6", "#81858a"] },
    day: { src: canadaDay, sky: ["#78a0ce", "#aac5e2", "#7f868e"] },
    evening: { src: canadaEvening, sky: ["#3e5c87", "#9396a5", "#726c6b"] },
    night: { src: canadaNight, sky: ["#172b45", "#384b64", "#50555e"] },
  },
  newzealand: {
    morning: { src: newzealandMorning, sky: ["#839fc8", "#b5c8dc", "#9fa7af"] },
    day: { src: newzealandDay, sky: ["#6097d3", "#9bc5e9", "#97aebf"] },
    evening: { src: newzealandEvening, sky: ["#617aa4", "#a5a8b2", "#877d7b"] },
    night: { src: newzealandNight, sky: ["#273145", "#535967", "#484f5a"] },
  },
  spain: {
    morning: { src: spainMorning, sky: ["#a1b9da", "#d4d9de", "#969184"] },
    day: { src: spainDay, sky: ["#78a5d6", "#b0cce5", "#898e8a"] },
    evening: { src: spainEvening, sky: ["#6e84b0", "#b5b8c3", "#877968"] },
    night: { src: spainNight, sky: ["#182a41", "#425266", "#494c4b"] },
  },
  thailand: {
    morning: { src: thailandMorning, sky: ["#8caed2", "#c5cdd3", "#868783"] },
    day: { src: thailandDay, sky: ["#78aad8", "#b5cbde", "#76858b"] },
    evening: { src: thailandEvening, sky: ["#617ca6", "#aea4a6", "#73695f"] },
    night: { src: thailandNight, sky: ["#0f233b", "#3d4e66", "#34404a"] },
  },
  japan: {
    morning: { src: japanMorning, sky: ["#84a1c7", "#adc1d7", "#afafb7"] },
    day: { src: japanDay, sky: ["#6797c9", "#89b3db", "#95a6bc"] },
    evening: { src: japanEvening, sky: ["#476596", "#6983ab", "#818497"] },
    night: { src: japanNight, sky: ["#314764", "#495b74", "#4d566b"] },
  },
  china: {
    morning: { src: chinaMorning, sky: ["#81a5cf", "#c8d6e3", "#adaaa7"] },
    day: { src: chinaDay, sky: ["#76a5d4", "#c1d7ea", "#abaeb1"] },
    evening: { src: chinaEvening, sky: ["#637ba2", "#bab7bf", "#a9978c"] },
    night: { src: chinaNight, sky: ["#182f4a", "#516782", "#676b72"] },
  },
};
