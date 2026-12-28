import { type CSSProperties, type FormEvent, type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { ChatSurface, MemoryGraph } from "./components/Insight";
import { ActivityLine, AppsSurface, BrowserPanel, DayView, Lessons, OfficeView, OnlineIndicator, VoiceQuality, browserAddress } from "./components/LocalApps";
import { VolumeDial } from "./components/VolumeDial";
import { PhotoLibrary } from "./components/PhotoLibrary";
import { SettingsPanel, type SettingsTab } from "./components/SettingsPanel";
import { MemoryBackup } from "./components/MemoryBackup";
import { type PressMode, PressView } from "./components/Press";
import { DeliveriesSettings, DeliveriesView, GamesView, type Provider } from "./components/Deliveries";
import { PageHead } from "./components/PageHead";
import { DiaryView } from "./components/Diary";
import { NotesView } from "./components/Notes";
import { AccountsSettings } from "./components/SettingsTabs";
import { DisplaySettings } from "./components/Display";
import { KeysSettings } from "./components/Keys";
import { FindView } from "./components/Find";
import { HorizonSky, OneSun, type SkyEvent, type WaveTab, useHorizon } from "./components/Horizon";
import { DialMenu } from "./components/DialMenu";
import { MailSettings, MusicSettings } from "./components/DeviceSettings";
import { Mail1View, MiniMail } from "./components/Mail1";
import { MiniPlayer, MusicView } from "./components/Music";
import { ReminderCards, sampleReminders } from "./components/Reminders";
import { CLEAR, skyKind } from "./components/SkyWeather";
import { AmbientDock, type DockHints, PendingActionModal, RememberedShimmerBadge, SurfaceBoundary, UndoToastBar } from "./components/Modals";
import { Boot, Conversation, Naming, Preflight, Setup, Waking, levelGetter, presenceFor } from "./screens/Screens";
import { StartupSequence } from "./screens/StartupSequence";
import { sound } from "./sound";
import { YourComputerSurface } from "./surfaces/ComputerSurfaces";
import { HomeSurface } from "./surfaces/HomeAndSwarm";
import { InboxSurface } from "./surfaces/InboxSurface";
import { MemorySurface } from "./surfaces/SettingsSurfaces";
import type { ActiveSurface, OsoneBusState, OsoneConfig, OsoneState, Surface } from "./types";
import { INITIAL_BUS, useOsone } from "./useOsone";

export type { Surface };

/** Einstellungen › Stimme: the sounds of clicking, on or off. */
function ClickSounds() {
  const [on, setOn] = useState(sound.clicks);
  return (
    <div className="osone-settings-section">
      <div className="osone-settings-label">Klicks und Schwarm</div>
      <span>Jeder Knopf, Reiter und Schalter klickt leise, der Regler für die Lautstärke rastet hörbar, und der Schwarm klingt, wenn er sich bewegt.</span>
      <div className="osone-settings-hits">
        <button
          type="button"
          aria-pressed={on}
          onClick={() => {
            sound.clicks = !on;
            setOn(!on);
            if (!on) sound.click("on");
          }}
        >
          {on ? "Klänge ausschalten" : "Klänge einschalten"}
        </button>
      </div>
    </div>
  );
}

/** What the Browser tab shows first. */
const BROWSER_HOME = "https://duckduckgo.com/";

const ACTIVE_SURFACES: ActiveSurface[] = [
  "conversation",
  "home",
  "inbox_cascade",
  "your_computer",
  "her_computer",
  "swarm",
  "made_just_now",
  "connectors",
  "memory",
];

export function surfaceFor(state: OsoneState, busSurface: ActiveSurface = "conversation"): Exclude<Surface, "startup"> {
  if (state.connection !== "connected") return "preflight";
  switch (state.phase) {
    case "preflight":
    case "operator_welcome":
      return "boot";
    case "operator_q1":
    case "operator_q1_hesitance":
    case "operator_q2":
    case "operator_q3":
      return "setup";
    case "initiating":
      return "waking";
    default:
      if (state.chips.includes("Gefällt mir")) return "naming";
      return busSurface;
  }
}

/** Dev-only: `#preview=<phase-or-surface>` renders any Paper screen with rich sample state, no LiveKit needed. */
function previewFixtures(): { state: OsoneState; bus: OsoneBusState } | null {
  const m = /preview=([a-z_0-9]+)/.exec(window.location.hash);
  if (!m) return null;
  const key = m[1];
  const isSurface = ACTIVE_SURFACES.includes(key as ActiveSurface);
  const naming = key === "naming";
  const phase = (isSurface || naming || key === "modal_forget" || key === "day" || key === "diary" || key === "notes" || key === "office" || key === "weather" ? "active" : key) as OsoneState["phase"];

  const state: OsoneState = {
    connection: "connected",
    phase,
    agentState: phase === "active" ? "speaking" : "listening",
    chips: naming
      ? ["Gefällt mir", "Lieber ein anderer"]
      : phase === "operator_q2"
        ? ["Weiblich", "Männlich", "Überrasch mich"]
        : ["Zeig mal", "Warte kurz", "Gute Nacht, One"],
    work: window.location.hash.includes("calm")
      ? []
      : [
          { id: "run_101", label: "Newsletter im Posteingang aufräumen", status: "running" },
          { id: "run_102", label: "Züge nach Hamburg vergleichen", status: "running" },
          { id: "run_103", label: "Wetter in Köln prüfen", status: "done" },
        ],
    voice: "voice_1_warm",
    agentLine: window.location.hash.includes("calm")
      ? ""
      : naming
      ? "One. Hab ich mir gerade ausgesucht. Gefällt er dir?"
      : phase === "operator_q2"
        ? "Die nächste. Welche Stimme soll deins haben: weiblich oder männlich?"
        : "Ich bin schon durch. Das meiste waren Newsletter, die du nie öffnest. Die, bei denen ich lachen musste, habe ich behalten.",
    userLine: naming
      ? "Wie soll ich dich nennen?"
      : phase === "operator_q2"
        ? "Weiblich, glaube ich."
        : "Kannst du meine E-Mails für mich durchsehen?",
  };

  const bus: OsoneBusState = {
    ...INITIAL_BUS,
    connected: true,
    activeSurface: isSurface ? (key as ActiveSurface) : "conversation",
    runs: state.work,
    inbox: [
      {
        id: "m1",
        number: 1,
        sender: "Mama",
        subject: "Sonntag zum Essen?",
        snippet: "Ich würde die Zitronenpasta machen, die du so magst, wenn du gegen eins Zeit hast.",
        received_at: "vor 10 Min.",
        keeper_score: 0.96,
        is_vip: true,
        category: "personal",
        status: "active",
      },
      {
        id: "m2",
        number: 2,
        sender: "Jana · Druckerei",
        subject: "Letzte Druckfahnen für das Buch",
        snippet: "Anbei die Muster in warmem Creme. Sag mir, welches Papier sich richtig anfühlt.",
        received_at: "vor 1 Std.",
        keeper_score: 0.88,
        is_vip: true,
        category: "work",
        status: "active",
      },
      {
        id: "m3",
        number: 3,
        sender: "Rheinschifffahrt",
        subject: "Neuer Fahrplan fürs Wochenende",
        snippet: "Abfahrt um 10:30 und um 13:45 Uhr am Anleger 2.",
        received_at: "vor 2 Std.",
        keeper_score: 0.68,
        is_vip: false,
        category: "work",
        status: "active",
      },
      {
        id: "m4",
        number: 4,
        sender: "Technik am Morgen",
        subject: "47 Dinge, die du diese Woche verpasst hast",
        snippet: "Gesponserte Übersicht und Blitzangebot nur noch heute.",
        received_at: "vor 3 Std.",
        keeper_score: 0.12,
        is_vip: false,
        category: "newsletter",
        status: "active",
      },
    ],
    memories: [
      {
        id: "mem_1",
        category: "places",
        summary: "Geht am Rhein spazieren, wenn große Entscheidungen anstehen.",
        detail: "Am liebsten am späten Nachmittag mit heißem Kaffee.",
        source: "voice",
        created_at: Date.now() / 1000 - 86400 * 3,
      },
      {
        id: "mem_2",
        category: "people",
        summary: "Mama macht sonntags Zitronenpasta.",
        detail: "Ihre E-Mails sind immer wichtig.",
        source: "onboarding",
        created_at: Date.now() / 1000 - 86400 * 5,
      },
      {
        id: "mem_3",
        category: "promises",
        summary: "Jana bis Freitag Rückmeldung zu den Druckfahnen schicken.",
        detail: "",
        source: "voice",
        created_at: Date.now() / 1000 - 3600 * 4,
      },
    ],
    connectors: [
      { slug: "gmail", label: "Mail", policy: "ask_before_write", connected: true, account_label: "ich@beispiel.de", spoken_status: "Mail · fragt vor dem Senden" },
      { slug: "googlecalendar", label: "Kalender", policy: "full_access", connected: true, account_label: "Privat", spoken_status: "Kalender · voller Zugriff" },
      { slug: "googledrive", label: "Dateien", policy: "read_only", connected: true, account_label: "Drive", spoken_status: "Dateien · nur lesen" },
      { slug: "spotify", label: "Musik", policy: "full_access", connected: false, account_label: "", spoken_status: "Musik · nicht verbunden" },
      { slug: "stripe", label: "Zahlungen", policy: "ask_every_time", connected: false, account_label: "", spoken_status: "Zahlungen · fragt jedes Mal" },
    ],
    canvas: {
      title: "Zwei Züge nach Hamburg",
      subtitle: "Sonnig · leichte Brise",
      cards: [
        {
          kind: "ChoicePairCard",
          id: "ferry",
          prompt: "Welcher Zug passt besser für Samstag?",
          left: { title: "10:30 Uhr", detail: "Früh da · ein Umstieg", speakablePhrase: "Die um 10:30" },
          right: { title: "13:45 Uhr", detail: "Entspannter Vormittag · ohne Umstieg", speakablePhrase: "Die um 13:45" },
        },
        {
          kind: "AudioSketchCard",
          id: "sketch",
          title: "Später Nachmittag am Rhein",
          mood: "Warmes Klavier · 76 bpm",
          duration: "0:48",
          actions: [
            { label: "Spiel es", speakablePhrase: "Spiel es", tone: "primary" },
            { label: "Sanfter", speakablePhrase: "Etwas sanfter" },
          ],
        },
      ],
    },
    herComputer: {
      online: true,
      resolution: "1920x1080",
      recentActivity: [
        { id: "a1", source: "her_computer", title: "34 Newsletter sortiert", detail: "3 Essays behalten, die du sonst liest", status: "done", created_at: Date.now() / 1000 - 900 },
        { id: "a2", source: "her_computer", title: "Zugzeiten nach Hamburg geprüft", detail: "Freie Plätze um 10:30 und 13:45 gefunden", status: "done", created_at: Date.now() / 1000 - 300 },
      ],
    },
    cua: {
      ...INITIAL_BUS.cua,
      connected: true,
      status: "ready",
      recentActivity: [
        { id: "c1", source: "your_computer", title: "Notizen geöffnet · Buchkorrekturen", detail: "Nur gelesen in ~/Documents", status: "done", created_at: Date.now() / 1000 - 240 },
      ],
    },
    pendingAction:
      key === "modal_forget"
        ? {
            id: "pa_preview",
            source: "memory",
            title: "Für immer vergessen?",
            summaryLines: ["Orte: Geht am Rhein spazieren."],
            stakes: "forget",
            options: [
              { phrase: "Ja, vergiss es", choice: "forget" },
              { phrase: "Behalt es", choice: "cancel" },
            ],
          }
        : null,
  };
  return { state, bus };
}

/** Quiet cues that follow what's happening (all synthesized; see sound.ts). */
function useSoundCues(state: OsoneState) {
  const prev = useRef(state);
  useEffect(() => {
    const p = prev.current;
    prev.current = state;
    if (p.connection !== "connected" && state.connection === "connected" && state.phase === "active") sound.listen();
    if (p.connection === "connected" && state.connection !== "connected") sound.disconnect();
    if (p.phase !== "asleep" && state.phase === "asleep") sound.sleep();
    if (p.phase === "asleep" && state.phase === "active") sound.wakeUp();
    const running = (w: OsoneState["work"]) => new Set(w.filter((x) => x.status === "running").map((x) => x.id));
    const before = running(p.work);
    const now = running(state.work);
    if ([...now].some((id) => !before.has(id))) sound.workStart();
    if (state.work.some((w) => w.status === "done" && before.has(w.id))) sound.workDone();
  }, [state]);
}

interface WeatherPlace {
  name: string;
  country: string;
  latitude: number;
  longitude: number;
}

/** 4.1.0: no place is set in advance. It is entered in Einstellungen › Meine Angaben; until then no weather is asked for. */
const NO_PLACE: WeatherPlace = { name: "", country: "", latitude: 0, longitude: 0 };
const PLACE_KEY = "osone.weather.place";

/** Remember the place for the weather and tell every open view (corner, Dein Wetter). */
function savePlace(place: WeatherPlace): void {
  try {
    localStorage.setItem(PLACE_KEY, JSON.stringify(place));
  } catch {
    /* storage unavailable: the choice lasts until the app closes */
  }
  window.dispatchEvent(new CustomEvent("osone-place", { detail: place }));
}

/** The chosen place, kept up to date when it is changed in Einstellungen. */
function usePlace(): WeatherPlace {
  const [place, setPlace] = useState<WeatherPlace>(readPlace);
  useEffect(() => {
    const onChange = (e: Event) => setPlace((e as CustomEvent<WeatherPlace>).detail);
    window.addEventListener("osone-place", onChange);
    return () => window.removeEventListener("osone-place", onChange);
  }, []);
  return place;
}

function readPlace(): WeatherPlace {
  try {
    const p = JSON.parse(localStorage.getItem(PLACE_KEY) ?? "null") as Partial<WeatherPlace> | null;
    if (p && typeof p.name === "string" && typeof p.latitude === "number" && typeof p.longitude === "number") {
      return { name: p.name, country: typeof p.country === "string" ? p.country : "", latitude: p.latitude, longitude: p.longitude };
    }
  } catch {
    /* nothing stored */
  }
  return NO_PLACE;
}

interface PlaceHit extends WeatherPlace {
  region: string;
}

/** A request from the window to the internet; the "Internet" indicator turns while it runs. */
async function onlineFetch(url: string): Promise<Response> {
  window.dispatchEvent(new CustomEvent("osone-online", { detail: 1 }));
  try {
    return await fetch(url, { signal: AbortSignal.timeout(10_000) });
  } finally {
    window.dispatchEvent(new CustomEvent("osone-online", { detail: -1 }));
  }
}

/** Looks a town up by name (Open-Meteo geocoding); `country` narrows the hits when it matches any. */
async function searchPlaces(city: string, country: string): Promise<PlaceHit[]> {
  const url =
    "https://geocoding-api.open-meteo.com/v1/search" +
    `?name=${encodeURIComponent(city.trim())}&count=10&language=de&format=json`;
  const res = await onlineFetch(url);
  if (!res.ok) throw new Error(String(res.status));
  const raw = ((await res.json()) as { results?: Array<Record<string, unknown>> }).results ?? [];
  const hits: PlaceHit[] = raw
    .filter((r) => typeof r.latitude === "number" && typeof r.longitude === "number")
    .map((r) => ({
      name: String(r.name ?? ""),
      country: String(r.country ?? ""),
      region: String(r.admin1 ?? ""),
      latitude: r.latitude as number,
      longitude: r.longitude as number,
    }));
  const want = country.trim().toLowerCase();
  const narrowed = want ? hits.filter((h) => h.country.toLowerCase().includes(want)) : hits;
  return (narrowed.length > 0 ? narrowed : hits).slice(0, 6);
}

/** WMO weather codes as short German words. */
function weatherWord(code: number): string {
  if (code === 0) return "klar";
  if (code === 1) return "überwiegend klar";
  if (code === 2) return "teils bewölkt";
  if (code === 3) return "bedeckt";
  if (code === 45 || code === 48) return "Nebel";
  if (code >= 51 && code <= 57) return "Nieselregen";
  if (code === 61 || code === 80) return "leichter Regen";
  if (code === 63 || code === 81) return "Regen";
  if (code === 65 || code === 82) return "starker Regen";
  if (code === 66 || code === 67) return "gefrierender Regen";
  if (code >= 71 && code <= 77) return "Schnee";
  if (code === 85 || code === 86) return "Schneeschauer";
  if (code >= 95) return "Gewitter";
  return "wechselhaft";
}

interface Forecast {
  now: {
    temperature: number; feels: number; humidity: number; wind: number; rain: number; code: number;
    /** station values */
    pressure: number; pressureTrend: number; dewPoint: number; clouds: number; visibility: number; uv: number; windDirection: number; gusts: number;
  };
  hours: { time: string; temperature: number; code: number; rainChance: number }[];
  days: { date: string; code: number; max: number; min: number; rain: number; sunrise: string; sunset: string; uvMax: number; sunshine: number; rainChance: number }[];
}

const SAMPLE_FORECAST: Forecast = {
  now: { temperature: 4, feels: 1, humidity: 82, wind: 14, rain: 0, code: 3, pressure: 1016, pressureTrend: -1.8, dewPoint: 1, clouds: 88, visibility: 14, uv: 0.6, windDirection: 240, gusts: 31 },
  hours: Array.from({ length: 24 }, (_, i) => ({
    time: `2026-12-${i < 13 ? "03" : "04"}T${String((11 + i) % 24).padStart(2, "0")}:00`,
    temperature: 4 + Math.round(Math.sin((i - 2) / 3.8) * 3.2 * 10) / 10 - (i > 12 ? 2 : 0),
    code: i > 7 && i < 14 ? 61 : 3,
    rainChance: i > 7 && i < 14 ? 65 : i > 18 ? 25 : 10,
  })),
  days: Array.from({ length: 7 }, (_, i) => ({
    date: `2026-12-${String(3 + i).padStart(2, "0")}`,
    code: [3, 61, 2, 0, 71, 3, 45][i],
    max: 5 + (i % 3),
    min: -1 + (i % 2),
    rain: [0, 4.2, 0, 0, 1.5, 0, 0][i],
    sunrise: "2026-12-03T08:14",
    sunset: "2026-12-03T16:28",
    uvMax: [0.8, 0.5, 1.1, 1.3, 0.4, 0.7, 0.6][i],
    sunshine: [1.2, 0, 3.4, 5.6, 0, 0.8, 0.3][i],
    rainChance: [20, 85, 15, 5, 70, 30, 25][i],
  })),
};

/** The current weather, station values and the next days for one place (Open-Meteo). One request to the internet. */
async function loadForecast(at: WeatherPlace): Promise<Forecast> {
  const url =
    "https://api.open-meteo.com/v1/forecast" +
    `?latitude=${at.latitude}&longitude=${at.longitude}` +
    "&current=temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m,wind_direction_10m,wind_gusts_10m,precipitation,pressure_msl,cloud_cover" +
    "&hourly=temperature_2m,weather_code,precipitation_probability,pressure_msl,dew_point_2m,visibility,uv_index" +
    "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,sunrise,sunset,uv_index_max,sunshine_duration,precipitation_probability_max" +
    "&forecast_days=7&timezone=auto";
  const res = await onlineFetch(url);
  if (!res.ok) throw new Error(String(res.status));
  const raw = (await res.json()) as {
    current: Record<string, number | string>;
    hourly: Record<string, (number | string)[]>;
    daily: Record<string, (number | string)[]>;
  };
  const c = raw.current;
  const start = Math.max(0, raw.hourly.time.findIndex((t) => String(t) >= String(c.time)));
  const at0 = (name: string, index = start) => Number(raw.hourly[name]?.[index] ?? 0);
  return {
    now: {
      temperature: Number(c.temperature_2m),
      feels: Number(c.apparent_temperature),
      humidity: Number(c.relative_humidity_2m),
      wind: Number(c.wind_speed_10m),
      rain: Number(c.precipitation),
      code: Number(c.weather_code),
      pressure: Number(c.pressure_msl),
      // change over the last three hours: falling pressure means the weather is turning
      pressureTrend: Number(c.pressure_msl) - at0("pressure_msl", Math.max(0, start - 3)),
      dewPoint: at0("dew_point_2m"),
      clouds: Number(c.cloud_cover),
      visibility: at0("visibility") / 1000,
      uv: at0("uv_index"),
      windDirection: Number(c.wind_direction_10m),
      gusts: Number(c.wind_gusts_10m),
    },
    hours: raw.hourly.time.slice(start, start + 24).map((t, i) => ({
      time: String(t),
      temperature: Number(raw.hourly.temperature_2m[start + i]),
      code: Number(raw.hourly.weather_code[start + i]),
      rainChance: Number(raw.hourly.precipitation_probability?.[start + i] ?? 0),
    })),
    days: raw.daily.time.map((d, i) => ({
      date: String(d),
      code: Number(raw.daily.weather_code[i]),
      max: Number(raw.daily.temperature_2m_max[i]),
      min: Number(raw.daily.temperature_2m_min[i]),
      rain: Number(raw.daily.precipitation_sum[i]),
      sunrise: String(raw.daily.sunrise[i]),
      sunset: String(raw.daily.sunset[i]),
      uvMax: Number(raw.daily.uv_index_max?.[i] ?? 0),
      sunshine: Number(raw.daily.sunshine_duration?.[i] ?? 0) / 3600,
      rainChance: Number(raw.daily.precipitation_probability_max?.[i] ?? 0),
    })),
  };
}

const COMPASS = ["N", "NO", "O", "SO", "S", "SW", "W", "NW"];
const compass = (degrees: number) => COMPASS[Math.round(degrees / 45) % 8];
const uvWord = (uv: number) => (uv < 3 ? "niedrig" : uv < 6 ? "mäßig" : uv < 8 ? "hoch" : uv < 11 ? "sehr hoch" : "extrem");

/** The next 24 hours as a curve: temperature as a line, the chance of rain as bars behind it. */
function HoursChart({ hours }: { hours: Forecast["hours"] }) {
  const W = 1500;
  const H = 190;
  const pad = { left: 34, right: 12, top: 22, bottom: 30 };
  const temps = hours.map((h) => h.temperature);
  const low = Math.floor(Math.min(...temps) - 1);
  const high = Math.ceil(Math.max(...temps) + 1);
  const x = (i: number) => pad.left + (i * (W - pad.left - pad.right)) / Math.max(1, hours.length - 1);
  const y = (t: number) => pad.top + ((high - t) * (H - pad.top - pad.bottom)) / Math.max(1, high - low);
  const line = hours.map((h, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(h.temperature).toFixed(1)}`).join(" ");
  const bar = (W - pad.left - pad.right) / hours.length;
  return (
    <svg className="osone-wx-chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Temperatur und Regenwahrscheinlichkeit der nächsten 24 Stunden">
      {[low, Math.round((low + high) / 2), high].map((t) => (
        <g key={t}>
          <line x1={pad.left} x2={W - pad.right} y1={y(t)} y2={y(t)} className="grid" />
          <text x={pad.left - 6} y={y(t) + 4} textAnchor="end">
            {t}°
          </text>
        </g>
      ))}
      {hours.map((h, i) => (
        <rect key={h.time} className="rain" x={x(i) - bar * 0.32} width={bar * 0.64} y={H - pad.bottom - (h.rainChance / 100) * (H - pad.top - pad.bottom)} height={(h.rainChance / 100) * (H - pad.top - pad.bottom)} rx="2" />
      ))}
      <path d={line} className="temp" />
      {hours.map((h, i) =>
        i % 3 === 0 ? (
          <g key={h.time}>
            <circle cx={x(i)} cy={y(h.temperature)} r="3.2" className="dot" />
            <text x={x(i)} y={y(h.temperature) - 9} textAnchor="middle" className="value">
              {Math.round(h.temperature)}°
            </text>
            <text x={x(i)} y={H - 9} textAnchor="middle">
              {h.time.slice(11, 13)} Uhr
            </text>
          </g>
        ) : null,
      )}
    </svg>
  );
}

/** A small wind rose: the arrow points where the wind blows to; the letters say where it comes from. */
function WindRose({ from }: { from: number }) {
  return (
    <svg className="osone-wx-rose" viewBox="0 0 64 64" width="58" height="58" aria-hidden="true">
      <circle cx="32" cy="32" r="26" />
      {["N", "O", "S", "W"].map((d, i) => (
        <text key={d} x={32 + [0, 21, 0, -21][i]} y={32 + [-17, 3.5, 24, 3.5][i]} textAnchor="middle">
          {d}
        </text>
      ))}
      <g transform={`rotate(${from + 180} 32 32)`}>
        <path d="M32 13l6 15h-4.2v19h-3.6V28H26z" className="arrow" />
      </g>
    </svg>
  );
}

function StationValue({ label, value, unit, note, children }: { label: string; value: string; unit?: string; note?: string; children?: ReactNode }) {
  return (
    <div className="osone-wx-tile">
      <small>{label}</small>
      <div>
        <strong>
          {value}
          {unit && <span>{unit}</span>}
        </strong>
        {children}
      </div>
      {note && <em>{note}</em>}
    </div>
  );
}

/**
 * Dein Wetter: now, the values of a weather station, the next 24 hours as a curve, and seven days.
 * The place is chosen in Einstellungen.
 */
function WeatherView({ onBack, preview }: { onBack: () => void; preview: boolean }) {
  const place = usePlace();
  const [data, setData] = useState<Forecast | null>(preview ? SAMPLE_FORECAST : null);
  const [state, setState] = useState<"loading" | "ok" | "error">(preview ? "ok" : "loading");

  const load = async (at: WeatherPlace) => {
    if (preview || !at.name) return;
    setState("loading");
    try {
      setData(await loadForecast(at));
      setState("ok");
    } catch {
      setState("error");
    }
  };
  // biome-ignore lint/correctness/useExhaustiveDependencies: load when the tab opens and when the place changes
  useEffect(() => void load(place), [place.latitude, place.longitude]);

  const day = (iso: string, i: number) => (i === 0 ? "Heute" : new Intl.DateTimeFormat("de-DE", { weekday: "short", day: "numeric", month: "numeric" }).format(new Date(`${iso}T12:00`)));
  const deg = (n: number) => `${Math.round(n)}°`;
  const one = (n: number) => n.toFixed(1).replace(".", ",");
  const n = data?.now;
  const trend = n ? (n.pressureTrend > 1 ? "steigt" : n.pressureTrend < -1 ? "fällt" : "gleichbleibend") : "";

  return (
    <div className="osone-sheet osone-weather-view">
      <PageHead title="Dein Wetter" sub={!place.name && !preview ? "Es ist noch kein Ort eingetragen." : `${place.name}${place.country ? `, ${place.country}` : ""}${n ? `: ${weatherWord(n.code)}, ${deg(n.temperature)}` : ""}`}>
        <button type="button" className="osone-pill" onClick={() => void load(place)}>
          Aktualisieren
        </button>
        <button type="button" className="osone-pill" onClick={onBack}>
          Zurück zum Gespräch
        </button>
      </PageHead>

      <div className="osone-day-card osone-scroll">
        {!place.name && !preview && <p>Trag deinen Ort in den Einstellungen unter „Meine Angaben“ ein, dann steht hier dein Wetter.</p>}
        {state === "loading" && place.name && <p>Wetter wird geladen …</p>}
        {state === "error" && <p>Das Wetter konnte nicht geladen werden. Ist das Internet erreichbar?</p>}
        {data && n && state !== "loading" && (
          <>
            <div className="osone-wx-top">
              <div className="osone-wx-now">
                <strong>{deg(n.temperature)}</strong>
                <div>
                  <b>{weatherWord(n.code)}</b>
                  <span>gefühlt {deg(n.feels)}</span>
                  {data.days[0] && (
                    <span>
                      Sonne {data.days[0].sunrise.slice(11, 16)} – {data.days[0].sunset.slice(11, 16)} Uhr
                    </span>
                  )}
                </div>
              </div>
              <div className="osone-wx-station">
                <StationValue label="Luftdruck" value={String(Math.round(n.pressure))} unit="hPa" note={`${trend} (${n.pressureTrend > 0 ? "+" : ""}${one(n.pressureTrend)} in 3 Std.)`} />
                <StationValue label="Wind" value={String(Math.round(n.wind))} unit="km/h" note={`aus ${compass(n.windDirection)} · Böen ${Math.round(n.gusts)} km/h`}>
                  <WindRose from={n.windDirection} />
                </StationValue>
                <StationValue label="Luftfeuchte" value={String(Math.round(n.humidity))} unit="%" note={`Taupunkt ${deg(n.dewPoint)}`} />
                <StationValue label="Bewölkung" value={String(Math.round(n.clouds))} unit="%" note={`Sicht ${one(n.visibility)} km`} />
                <StationValue label="Niederschlag" value={one(n.rain)} unit="mm" note={data.days[0] ? `heute ${one(data.days[0].rain)} mm · ${Math.round(data.days[0].rainChance)} % Risiko` : undefined} />
                <StationValue label="UV-Index" value={one(n.uv)} note={`${uvWord(n.uv)}${data.days[0] ? ` · heute bis ${one(data.days[0].uvMax)}` : ""}`} />
                <StationValue label="Sonnenschein" value={data.days[0] ? one(data.days[0].sunshine) : "–"} unit="Std." note="heute erwartet" />
                <StationValue label="Gefühlt" value={deg(n.feels)} note={n.feels < n.temperature - 1 ? "kälter durch Wind" : n.feels > n.temperature + 1 ? "wärmer durch Feuchte" : "wie gemessen"} />
              </div>
            </div>

            <div className="osone-day-title">Die nächsten 24 Stunden · Temperatur und Regenrisiko</div>
            <HoursChart hours={data.hours} />

            <div className="osone-day-title">Sieben Tage</div>
            <div className="osone-wx-days">
              {data.days.map((d, i) => (
                <div key={d.date}>
                  <b>{day(d.date, i)}</b>
                  <span>{weatherWord(d.code)}</span>
                  <span>
                    {deg(d.max)} / {deg(d.min)}
                  </span>
                  <small>{d.rain > 0 ? `${one(d.rain)} mm` : "trocken"}</small>
                  <small>{Math.round(d.rainChance)} % Regen</small>
                  <small>{one(d.sunshine)} Std. Sonne</small>
                </div>
              ))}
            </div>
          </>
        )}
      </div>

      <div className="osone-apps-foot">Quelle: Open-Meteo · Den Ort änderst du in den Einstellungen.</div>
    </div>
  );
}

/** Einstellungen: the place for the weather (town and country, looked up through Open-Meteo). */
function PlacePicker() {
  const place = usePlace();
  const [city, setCity] = useState("");
  const [country, setCountry] = useState("");
  const [hits, setHits] = useState<PlaceHit[] | "searching" | "error" | null>(null);

  const search = async (e: FormEvent) => {
    e.preventDefault();
    if (!city.trim()) return;
    setHits("searching");
    try {
      setHits(await searchPlaces(city, country));
    } catch {
      setHits("error");
    }
  };

  return (
    <div className="osone-settings-section">
      <div className="osone-settings-label">Ort für das Wetter</div>
      <div className="osone-settings-note">
        {place.name ? `Jetzt: ${place.name}` : "Noch kein Ort eingetragen"}
        {place.country ? `, ${place.country}` : ""}
      </div>
      <form className="osone-settings-place" onSubmit={search}>
        <input value={city} onChange={(e) => setCity(e.target.value)} placeholder="Stadt" aria-label="Stadt" />
        <input value={country} onChange={(e) => setCountry(e.target.value)} placeholder="Land (optional)" aria-label="Land" />
        <button type="submit" disabled={hits === "searching" || !city.trim()}>
          Ort suchen
        </button>
      </form>
      {hits === "searching" && <div className="osone-settings-note">Suche …</div>}
      {hits === "error" && <div className="osone-settings-note">Die Ortssuche ist nicht erreichbar.</div>}
      {Array.isArray(hits) && hits.length === 0 && <div className="osone-settings-note">Nichts gefunden.</div>}
      {Array.isArray(hits) && hits.length > 0 && (
        <div className="osone-settings-hits">
          {hits.slice(0, 6).map((h) => (
            <button
              type="button"
              key={`${h.latitude},${h.longitude}`}
              onClick={() => {
                sound.tap();
                savePlace({ name: h.name, country: h.country, latitude: h.latitude, longitude: h.longitude });
                setHits(null);
                setCity("");
                setCountry("");
              }}
            >
              {[h.name, h.region, h.country].filter(Boolean).join(" · ")}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/** The signal strength of the microphone: eight bars that follow what the microphone hears. */
function MicLevel({ levels, on }: { levels: { current: { agent: number; user: number } }; on: boolean }) {
  const bars = useRef<HTMLSpanElement | null>(null);
  useEffect(() => {
    let frame = 0;
    let shown = 0;
    const draw = () => {
      const heard = on ? Math.min(1, Math.sqrt(Math.max(0, levels.current.user)) * 1.6) : 0;
      shown = heard > shown ? heard : shown * 0.9; // fast up, slow down, like a level meter
      const lit = Math.round(shown * 8);
      bars.current?.querySelectorAll("i").forEach((bar, i) => bar.classList.toggle("lit", i < lit));
      if (bars.current) bars.current.dataset.level = String(lit);
      frame = requestAnimationFrame(draw);
    };
    frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  }, [levels, on]);
  return (
    <span className="osone-mic-level" ref={bars} aria-hidden="true">
      {Array.from({ length: 8 }, (_, i) => (
        <i key={i} style={{ height: 4 + i * 1.3 }} />
      ))}
    </span>
  );
}

const NO_TABS: WaveTab[][] = [];
const PREVIEW_COUNT = { unread: 3, total: 8, newest: "Lena Hartmann – Farbmuster für die Gerätefront", checked: "2026-12-23T08:52:00+01:00" };

type Weather =
  | { status: "idle" | "loading" | "error" }
  | { status: "ok"; temperature: number; word: string; wind: number; at: string; code: number; clouds: number };

/** How often the weather in the sky is fetched by itself (the user asked for it to be shown automatically). */
const WEATHER_EVERY_MS = 30 * 60_000;

/** The weather for the chosen place (Open-Meteo): loaded when the app opens, when the place changes, then every half hour. */
function useSkyWeather(off: boolean): Weather {
  const [weather, setWeather] = useState<Weather>({ status: "idle" });
  const place = usePlace();
  // biome-ignore lint/correctness/useExhaustiveDependencies: the place decides
  useEffect(() => {
    if (off || !place.name) return;
    let alive = true;
    const load = async () => {
      try {
        const url =
          "https://api.open-meteo.com/v1/forecast" +
          `?latitude=${place.latitude}&longitude=${place.longitude}` +
          "&current=temperature_2m,weather_code,wind_speed_10m,cloud_cover&timezone=auto";
        const res = await onlineFetch(url);
        if (!res.ok) throw new Error(String(res.status));
        const cur = ((await res.json()) as { current?: Record<string, number> }).current;
        if (!cur || typeof cur.temperature_2m !== "number") throw new Error("no data");
        if (alive)
          setWeather({
            status: "ok",
            temperature: Math.round(cur.temperature_2m),
            word: weatherWord(cur.weather_code ?? -1),
            wind: Math.round(cur.wind_speed_10m ?? 0),
            code: cur.weather_code ?? 0,
            clouds: cur.cloud_cover ?? 0,
            at: new Date().toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" }),
          });
      } catch {
        if (alive) setWeather((w) => (w.status === "ok" ? w : { status: "error" }));
      }
    };
    void load();
    const id = setInterval(() => void load(), WEATHER_EVERY_MS);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, [place.name, place.latitude, place.longitude, off]);
  return weather;
}

/** The line at the top of the sky: day and time on the left, "Internet" and the weather on the right. */
function SkyLine({ version, weather, date, online, onOpenWeather }: { version?: string; weather: Weather; date?: Date; online: boolean; onOpenWeather: () => void }) {
  const [now, setNow] = useState(() => date ?? new Date());
  const place = usePlace();
  useEffect(() => {
    if (date) return;
    const id = setInterval(() => setNow(new Date()), 15_000);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const long = now.toLocaleDateString("de-DE", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  const day =
    `${now.toLocaleDateString("de-DE", { weekday: "short" }).replace(/\.$/, "")}. ` +
    `${String(now.getDate()).padStart(2, "0")}.${String(now.getMonth() + 1).padStart(2, "0")}.`;
  const time = now.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
  const words =
    weather.status === "ok" ? `${weather.temperature}° ${weather.word}` : !place.name ? "Ort eintragen" : weather.status === "error" ? "Wetter nicht erreichbar" : "Wetter …";
  return (
    <div className="osone-info">
      <span className="osone-info-date" title={long}>
        {day} · {time}
        {version && <small className="osone-info-version">Version {version}</small>}
      </span>
      <span className="osone-info-right">
        <OnlineIndicator active={online} />
        <button
          type="button"
          className="osone-info-weather"
          title={weather.status === "ok" ? `${place.name} · Wind ${weather.wind} km/h · Stand ${weather.at} · öffnet das Wetter` : `${place.name || "Noch kein Ort"} · öffnet das Wetter`}
          onClick={() => {
            sound.tap();
            onOpenWeather();
          }}
        >
          {words}
        </button>
      </span>
    </div>
  );
}

/** The user's rule: the calendar is read when the program starts and every four hours. */
const CALENDAR_EVERY_MS = 4 * 60 * 60_000;

/** Today's appointments for the arc and the number of notes. Read again when the person comes back to the sky. */
function useSkyData(api: ReturnType<typeof useOsone>["localApi"], ready: boolean, sky: boolean): { events: SkyEvent[] | null; notes: number } {
  const [events, setEvents] = useState<SkyEvent[] | null>(null);
  const [notes, setNotes] = useState(0);
  useEffect(() => {
    if (!ready || !sky) return;
    let alive = true;
    const load = async () => {
      const [cal, pinned] = await Promise.all([api("GET", "calendar?days=1"), api("GET", "notes")]);
      if (!alive) return;
      if (cal?.ok && cal.available) {
        const today = new Date().toDateString();
        const items = (cal.items as { title: string; start: string; all_day: boolean }[]) ?? [];
        setEvents(
          items
            .map((i) => ({ title: i.title, start: new Date(i.start), allDay: i.all_day }))
            .filter((i) => !i.allDay && i.start.toDateString() === today)
            .map((i) => ({ title: i.title, hour: i.start.getHours() + i.start.getMinutes() / 60 }))
            // The sky holds the hours from 6 to 22.
            .filter((i) => i.hour >= 6 && i.hour <= 22),
        );
      }
      if (pinned?.ok && Array.isArray(pinned.notes)) setNotes(pinned.notes.length);
    };
    void load();
    const id = window.setInterval(() => void load(), CALENDAR_EVERY_MS);
    return () => {
      alive = false;
      window.clearInterval(id);
    };
  }, [api, ready, sky]);
  return { events, notes };
}

const PREVIEW_EVENTS: SkyEvent[] = [
  { title: "Zahnarzt", hour: 14 },
  { title: "Essen mit Anna", hour: 18.5 },
];
const PREVIEW_PLACE: WeatherPlace = { name: "Köln", country: "Deutschland", latitude: 50.94, longitude: 6.96 };
/** `&wx=73` shows the sky with that weather code, `&day=2026-06-21` on that day. */
const previewCode = () => Number(/[&#]wx=(\d+)/.exec(window.location.hash)?.[1] ?? 1);
const previewDay = () => new Date(`${/[&#]day=([\d-]{10})/.exec(window.location.hash)?.[1] ?? "2026-12-22"}T12:00`);
const previewWeather = (code: number): Weather => ({ status: "ok", temperature: 6, word: weatherWord(code), wind: 11, at: "09:00", code, clouds: code === 1 ? 20 : 60 });

export function App({ config }: { config: OsoneConfig }) {
  const live = useOsone(config);
  const preview = previewFixtures();
  const { levels, connect, say } = live;
  const state = preview?.state ?? live.state;
  const bus = preview?.bus ?? live.bus;
  const [previewSurface, setPreviewSurface] = useState<ActiveSurface | null>(preview ? preview.bus.activeSurface : null);
  const [booted, setBooted] = useState(() => Boolean(preview) && !window.location.hash.includes("preview=startup"));
  const [toast, setToast] = useState<string | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  // "Dein Tag": today's calendar, opened from the tab bar. `#preview=day` shows it with sample data.
  const [dayOpen, setDayOpen] = useState(() => window.location.hash.includes("preview=day"));
  // "Office": Euro-Office, opened from the tab bar or by voice. `#preview=office` shows it with sample data.
  const [officeOpen, setOfficeOpen] = useState(() => window.location.hash.includes("preview=office"));
  useEffect(() => {
    if (live.officeAsked > 0) setOfficeOpen(true);
  }, [live.officeAsked]);
  // "Wetter": now and the next days. `#preview=weather` shows it with sample data.
  const [weatherOpen, setWeatherOpen] = useState(() => window.location.hash.includes("preview=weather"));
  // "Meine Presse-Nachrichten": the top ten of the person's news sources. Holds the view it starts in, or null when closed.
  const [pressOpen, setPressOpen] = useState<PressMode | null>(null);
  // "Meine Lieferungen" (1.4.0): the provider whose page is shown, or null when closed. "Deine Spiele": open or not.
  const [deliveriesOpen, setDeliveriesOpen] = useState<Provider | null>(null);
  const [gamesOpen, setGamesOpen] = useState(false);
  // "Dein Tagebuch" (2.7.0): open or not, and the day it opens at (from the note on "Dein Tag").
  // `#preview=diary` shows it with sample data.
  const [diaryOpen, setDiaryOpen] = useState(() => window.location.hash.includes("preview=diary"));
  const [diaryDate, setDiaryDate] = useState<string | undefined>(undefined);
  // "Deine Notizen" (2.8.0). `#preview=notes` shows it with sample data.
  const [notesOpen, setNotesOpen] = useState(() => window.location.hash.includes("preview=notes"));
  // 4.0.0: "Musik" with the MMP-1 and "MAIL-1". `#preview=music` and `#preview=mail1` show them with sample data.
  const [musicOpen, setMusicOpen] = useState(() => window.location.hash.includes("preview=music"));
  const [mail1Open, setMail1Open] = useState(() => window.location.hash.includes("preview=mail1"));
  const [musicPrefs, setMusicPrefs] = useState({ mini: true, duck: false });
  const [mailPrefs, setMailPrefs] = useState({ mini: true, configured: Boolean(preview) });
  // 4.1.0: what One found in everything ("Was habe ich über Anna?"). `#preview=find` shows it with sample data.
  const [findOpen, setFindOpen] = useState(() => window.location.hash.includes("preview=find"));
  const closeNewTabs = () => {
    setFindOpen(false);
    setMusicOpen(false);
    setMail1Open(false);
    setDeliveriesOpen(null);
    setGamesOpen(false);
    setDiaryOpen(false);
    setNotesOpen(false);
  };
  // Einstellungen opens on this tab (the gear opens Allgemein; "Quellen einstellen" elsewhere may ask for another).
  const [settingsTab, setSettingsTab] = useState<SettingsTab>("allgemein");
  // "Messages" starts Whatsie and "Spotify" Spotify; what happened is shown in the running line for a few seconds.
  const [dockNote, setDockNote] = useState("");
  useEffect(() => {
    if (!dockNote) return;
    const timer = window.setTimeout(() => setDockNote(""), 9000);
    return () => window.clearTimeout(timer);
  }, [dockNote]);
  // One opens tabs herself (by voice): the extra views follow what the services announce.
  useEffect(() => {
    if (live.tabAsked.n === 0) return;
    const tab = live.tabAsked.tab;
    setSettingsOpen(false); // they lie over every page
    setDayOpen(tab === "day");
    setWeatherOpen(tab === "weather");
    setPressOpen(tab === "press" ? "top" : null);
    setDeliveriesOpen(tab === "deliveries" ? "amazon" : tab === "deliveries-dhl" ? "dhl" : null);
    setGamesOpen(tab === "games");
    setDiaryOpen(tab === "diary");
    setNotesOpen(tab === "notes");
    setFindOpen(tab === "find");
    setMusicOpen(tab === "music");
    setMail1Open(tab === "mail1");
    setOfficeOpen(tab === "office");
    live.setBrowserUrl(tab === "browser" ? (live.browserUrl ?? BROWSER_HOME) : null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [live.tabAsked]);
  // One answers weather questions for the place chosen in the settings: tell the services which one it is.
  const weatherPlace = usePlace();
  useEffect(() => {
    if (preview || !booted) return;
    if (!weatherPlace.name) {
      // Nothing chosen in this window, but perhaps known to the services (from an earlier version): that one goes on.
      void live.localApi("GET", "me").then((r) => {
        const p = r?.place as WeatherPlace | null | undefined;
        if (p?.name) savePlace(p);
      });
      return;
    }
    void live.localApi("PUT", "weather/place", weatherPlace as unknown as Record<string, unknown>);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [weatherPlace.name, weatherPlace.latitude, weatherPlace.longitude, booted]);
  useSoundCues(state);

  const showToast = (msg: string) => {
    setToast(msg);
    window.setTimeout(() => setToast(null), 1800);
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.shiftKey && e.key.toLowerCase() === "m") {
        sound.muted = !sound.muted;
        showToast(sound.muted ? "Ton aus" : "Ton an");
      }
      if ((e.metaKey || e.ctrlKey) && e.shiftKey && e.key === "Escape") {
        void live.revokeCua();
        showToast("Ich übernehme · jeder Computerzugriff entzogen");
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [live]);

  const activeBusSurface = previewSurface ?? bus.activeSurface;
  const surface: Surface = booted ? surfaceFor(state, activeBusSurface) : "startup";

  // One goes to another page by voice while Einstellungen lie over it: they make room.
  const lastSurface = useRef(activeBusSurface);
  useEffect(() => {
    if (lastSurface.current === activeBusSurface) return;
    lastSurface.current = activeBusSurface;
    setSettingsOpen(false);
  }, [activeBusSurface]);

  const onSelectSurface = (next: ActiveSurface) => {
    sound.tap();
    if (preview) setPreviewSurface(next);
    else {
      // Opening the Post tab loads the mailbox set up under Apps (IMAP, read-only); the click is the permission.
      live.setSurface(next);
      if (next === "inbox_cascade") void live.dispatchAction({ target: "inbox", action: "refresh" });
    }
  };

  /** From Einstellungen to one of the pages that used to stand under "Weitere Bereiche". */
  const leaveSettingsFor = (target: ActiveSurface) => {
    sound.tap();
    setSettingsOpen(false);
    setSettingsTab("allgemein");
    live.setBrowserUrl(null);
    setDayOpen(false);
    setOfficeOpen(false);
    setWeatherOpen(false);
    setPressOpen(null);
    closeNewTabs();
    onSelectSurface(target);
  };

  const onSay = (phrase: string) => {
    sound.tap();
    void say(phrase);
  };

  const mergedRuns = bus.runs.length > 0 ? bus.runs : state.work;
  const presence = presenceFor(state.agentState, state.phase, mergedRuns);
  const isPostOnboarding = ACTIVE_SURFACES.includes(surface as ActiveSurface);

  // 3.0.0 "Horizont": the sky is there while One is talked to; an open page lies over it.
  const pageOpen =
    dayOpen || officeOpen || weatherOpen || pressOpen !== null || deliveriesOpen !== null || gamesOpen || diaryOpen || notesOpen || findOpen || musicOpen || mail1Open || Boolean(live.browserUrl);
  // Every click has a sound (3.1.0): one place for all buttons, tabs and switches, the ones to come included.
  useEffect(() => {
    const heard = (e: MouseEvent) => {
      const el = e.target instanceof Element ? e.target.closest<HTMLElement>('button, a[href], summary, select, label, [role="button"], [role="switch"], input[type="checkbox"], input[type="radio"]') : null;
      if (!el || el.matches(":disabled, [aria-disabled='true']")) return;
      // A label passes its click on to its field; that second click is the one to hear.
      if (el.tagName === "LABEL") return;
      const box = el instanceof HTMLInputElement ? el : null;
      const flips = el.getAttribute("role") === "switch";
      if (box || flips) sound.click((box ? box.checked : el.getAttribute("aria-checked") !== "true") ? "on" : "off");
      else sound.click(el.closest("nav, [role='tablist'], .osone-sheet-tabs, .osone-corner-row") ? "tab" : "button");
    };
    document.addEventListener("click", heard, true);
    return () => document.removeEventListener("click", heard, true);
  }, []);

  // 5.0.0: the keyring is locked, so the memory cannot be read now. Said on its pages, instead of showing it as empty.
  const lockedNote = (surface === "memory" || surface === "swarm") && bus.memoryLocked ? bus.memoryLocked : "";
  const skyOpen = surface === "conversation" && !pageOpen;
  /** Opens (or closes) "Musik" or "MAIL-1" in place of whatever page is there. */
  const openDevice = (which: "music" | "mail1", on = true) => {
    setSettingsOpen(false);
    live.setBrowserUrl(null);
    setDayOpen(false);
    setOfficeOpen(false);
    setWeatherOpen(false);
    setPressOpen(null);
    closeNewTabs();
    if (which === "music") setMusicOpen(on);
    else setMail1Open(on);
  };
  const openSettings = (tab: SettingsTab) => {
    setSettingsTab(tab);
    setSettingsOpen(true);
  };
  useEffect(() => {
    if (preview || !isPostOnboarding) return;
    void live.localApi("GET", "mmp1/settings").then((r) => r?.prefs && setMusicPrefs(r.prefs as { mini: boolean; duck: boolean }));
    void live.localApi("GET", "mail1/settings").then((r) => r?.prefs && setMailPrefs({ mini: (r.prefs as { mini: boolean }).mini, configured: (r.accounts as unknown[]).length > 0 }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isPostOnboarding, live.localApi]);
  // "Musik leiser, wenn One spricht": off unless chosen in the settings.
  const speaks = presence === "speaking";
  useEffect(() => {
    if (preview || !musicPrefs.duck || !speaks) return;
    void live.localApi("POST", "mmp1/duck", { on: true });
    return () => void live.localApi("POST", "mmp1/duck", { on: false });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [speaks, musicPrefs.duck, live.localApi]);
  // `&due` shows a reminder whose time has come.
  const [previewReminders] = useState(() => (window.location.hash.includes("due") ? sampleReminders().map((x, i) => ({ ...x, due: x.due - 86400 * i - 460 * (1 - i) })) : sampleReminders()));
  const mailCount = preview ? PREVIEW_COUNT : live.mail1;
  // `#preview=conversation&t=13.5` shows the sky at that hour.
  const previewHour = preview ? Number(/[&#]t=([\d.]+)/.exec(window.location.hash)?.[1] ?? 9.17) : undefined;
  const covered = isPostOnboarding && (!skyOpen || settingsOpen);
  // Before the conversation it is not day yet: a dark sky with the first light at the bottom.
  const liveWeather = useSkyWeather(Boolean(preview) || surface === "startup" || surface === "preflight");
  const [fixedDay] = useState(() => (preview ? previewDay() : undefined));
  const weather = useMemo(() => (preview ? previewWeather(previewCode()) : liveWeather), [Boolean(preview), liveWeather]); // eslint-disable-line react-hooks/exhaustive-deps
  // 5.0.0: the real sun, moon and weather of the person's place. Without a place the day goes from 6 to 22, as before.
  const [code, clouds, wind] = weather.status === "ok" ? [weather.code, weather.clouds, weather.wind] : [-1, 0, 0];
  const outside = useMemo(() => (code < 0 ? CLEAR : skyKind(code, clouds, wind)), [code, clouds, wind]);
  const skyPlace = preview ? PREVIEW_PLACE : weatherPlace.name ? weatherPlace : null;
  const horizon = useHorizon(isPostOnboarding ? previewHour : 5.6, covered, isPostOnboarding ? skyPlace : null, isPostOnboarding ? outside : CLEAR, fixedDay, musicPrefs.mini || (mailPrefs.mini && mailPrefs.configured));
  const skyData = useSkyData(live.localApi, !preview && isPostOnboarding, skyOpen);
  const skyEvents = preview ? PREVIEW_EVENTS : skyData.events;
  const nextEvent = skyEvents?.find((e) => e.hour >= horizon.hour);
  const unread = preview ? 3 : bus.inbox.filter((m) => m.category === "ungelesen").length;
  const notesCount = preview ? 4 : skyData.notes;
  const hints: DockHints = {
    Wetter: weather.status === "ok" ? { text: `${weather.temperature}°` } : undefined,
    Tag: nextEvent ? { text: `${String(Math.floor(nextEvent.hour)).padStart(2, "0")}:${String(Math.round((nextEvent.hour % 1) * 60)).padStart(2, "0")}` } : undefined,
    Notizen: notesCount > 0 ? { text: String(notesCount) } : undefined,
    "MAIL-1": mailCount && mailCount.unread > 0 ? { text: `${mailCount.unread} neue`, light: true } : undefined,
    Post: unread > 0 ? { text: `${unread} neue`, light: true } : undefined,
  };
  const corner: WaveTab[] = [
    {
      key: "gedaechtnis",
      label: "Gedächtnis",
      className: "osone-memory-button",
      active: surface === "memory" && !settingsOpen && !pageOpen,
      onSelect: () => leaveSettingsFor("memory"),
    },
    {
      key: "einstellungen",
      label: "Einstellungen",
      className: "osone-settings-button",
      active: settingsOpen,
      expanded: settingsOpen,
      onSelect: () => {
        sound.tap();
        setSettingsOpen((v) => !v);
      },
    },
    {
      key: "mikrofon",
      label: "Mikrofon",
      hint: live.micOn || preview ? "an" : "aus",
      className: `osone-mic ${live.micOn ? "on" : "off"}`,
      active: false,
      switchOn: live.micOn,
      title: live.micOn ? "Mikrofon ist an – antippen schaltet es aus" : "Mikrofon ist aus – antippen schaltet es an",
      extra: <MicLevel levels={levels} on={live.micOn} />,
      onSelect: () => {
        sound.tap();
        const next = !live.micOn;
        void live.setMic(next);
        showToast(next ? "Mikrofon an" : "Mikrofon aus");
      },
    },
  ];

  return (
    <main
      className="osone-coral"
      data-surface={surface}
      data-phase={state.phase}
      data-sky={surface !== "startup"}
      style={{ "--sky-ink": horizon.ink, "--words-shade": horizon.scene.still ? `radial-gradient(closest-side, ${horizon.ink === "#fffdf9" ? "rgba(26, 14, 14, 0.36), rgba(26, 14, 14, 0.24) 55%, rgba(26, 14, 14, 0)" : "rgba(255, 253, 249, 0.62), rgba(255, 253, 249, 0.4) 55%, rgba(255, 253, 249, 0)"})` : undefined, "--sky-ink-above": horizon.inkAbove, "--sky-pill": horizon.ink === "#fffdf9" ? "rgba(96, 34, 20, 0.62)" : "rgba(255, 253, 249, 0.55)", "--sky-size": `${Math.max(15, 21 * horizon.k)}px` } as CSSProperties}
    >
      {surface !== "startup" && (
        <HorizonSky horizon={horizon} events={skyEvents ?? []} plain={covered || !isPostOnboarding}>
          {isPostOnboarding && (
            <OneSun state={presence} getLevel={levelGetter(levels, presence)} r={horizon.sun.r} night={horizon.night} moon={horizon.moon} south={horizon.south} name={live.assistantName} />
          )}
        </HorizonSky>
      )}
      {surface === "startup" && <StartupSequence onDone={() => setBooted(true)} />}

      {surface !== "startup" && (
        <div key={surface} className="osone-surface">
          <SurfaceBoundary name={surface} onBack={() => onSelectSurface("conversation")}>
          {surface === "preflight" && (
            <Preflight onBegin={(name) => void connect(name)} busy={state.connection === "connecting"} error={state.error} />
          )}
          {surface === "boot" && <Boot levels={levels} version={config.version} />}
          {surface === "setup" && <Setup state={state} levels={levels} onSay={onSay} />}
          {surface === "waking" && <Waking levels={levels} />}
          {surface === "naming" && <Naming state={state} onSay={onSay} />}

          {skyOpen && !settingsOpen && (
            <Conversation state={{ ...state, work: mergedRuns }} horizon={horizon} today={skyEvents ? skyEvents.length : null} onSay={onSay} assistantName={live.assistantName} />
          )}
          {surface === "home" && (
            <HomeSurface
              runs={mergedRuns}
              mood={bus.mood}
              presence={presence}
              levels={levels}
              onOpenSurface={onSelectSurface}
              onSay={onSay}
              assistantName={live.assistantName}
            />
          )}
          {surface === "swarm" && (
            <MemoryGraph
              memories={bus.memories}
              assistantName={live.assistantName}
              loadStatus={live.fetchSystemStatus}
              preview={Boolean(preview)}
              onBack={() => onSelectSurface("conversation")}
            />
          )}
          {surface === "inbox_cascade" && (
            <InboxSurface
              items={bus.inbox}
              compact={bus.mood.compactMode}
              onAction={(action, payload) => void live.dispatchAction({ target: "inbox", action, payload })}
              onBack={() => onSelectSurface("conversation")}
            />
          )}
          {surface === "your_computer" && (
            <YourComputerSurface
              cua={bus.cua}
              onRevoke={() => {
                void live.revokeCua();
                showToast("Ich übernehme · entzogen");
              }}
              onBack={() => onSelectSurface("conversation")}
            />
          )}
          {surface === "her_computer" && (
            <PhotoLibrary api={live.localApi} load={live.localBlob} preview={Boolean(preview)} onBack={() => onSelectSurface("conversation")} />
          )}
          {surface === "made_just_now" && (
            <ChatSurface
              lines={live.chat}
              assistantName={live.assistantName}
              preview={Boolean(preview)}
              onSend={onSay}
              onClear={live.clearChat}
              onBack={() => onSelectSurface("conversation")}
            />
          )}
          {surface === "connectors" && (
            <AppsSurface
              api={live.localApi}
              preview={Boolean(preview)}
              onOpenBrowser={(target) => live.setBrowserUrl(browserAddress(target))}
              onBack={() => onSelectSurface("conversation")}
            />
          )}
          {surface === "memory" && (
            <MemorySurface
              memories={bus.memories}
              onAdd={(category, summary) => void live.addMemory(category, summary)}
              onChange={(id, summary) => live.changeMemory(id, summary)}
              onForget={(id) => void live.requestForgetMemory(id)}
              onBack={() => onSelectSurface("conversation")}
              api={live.localApi}
              preview={Boolean(preview)}
            />
          )}
          </SurfaceBoundary>
        </div>
      )}

      {/* 3.0.0: day and time, "Internet" and the weather stand at the top of the sky; the menu is the waves below. */}
      {surface !== "startup" && surface !== "preflight" && (
        <SkyLine
          version={config.version}
          weather={weather}
          date={fixedDay ? new Date(fixedDay.getFullYear(), fixedDay.getMonth(), fixedDay.getDate(), Math.floor(horizon.hour), Math.round((horizon.hour % 1) * 60)) : undefined}
          online={live.online || window.location.hash.includes("preview=office")}
          onOpenWeather={() => {
            live.setBrowserUrl(null);
            setDayOpen(false);
            setOfficeOpen(false);
            setPressOpen(null);
            closeNewTabs();
            setWeatherOpen(true);
          }}
        />
      )}
        {isPostOnboarding && <ReminderCards items={preview ? previewReminders : live.reminders} api={live.localApi} preview={Boolean(preview)} />}
        {surface !== "startup" && !isPostOnboarding && <DialMenu horizon={horizon} rows={NO_TABS} corner={NO_TABS[0] ?? []} />}
        {isPostOnboarding && !live.browserUrl && !officeOpen && <VolumeDial value={live.volume} onChange={live.setVolume} beside={covered} night={horizon.night} />}
        {isPostOnboarding && (
          <AmbientDock
            horizon={horizon}
            hints={hints}
            corner={corner}
            covered={settingsOpen}
            onUncover={() => setSettingsOpen(false)}
            active={surface as ActiveSurface}
            onSelect={(next) => {
              live.setBrowserUrl(null);
              setDayOpen(false);
              setOfficeOpen(false);
              setWeatherOpen(false);
              setPressOpen(null);
              closeNewTabs();
              onSelectSurface(next);
            }}
            browserOpen={Boolean(live.browserUrl)}
            weatherOpen={weatherOpen}
            pressOpen={pressOpen !== null}
            deliveriesOpen={deliveriesOpen !== null}
            onDeliveries={() => {
              sound.tap();
              live.setBrowserUrl(null);
              setDayOpen(false);
              setOfficeOpen(false);
              setWeatherOpen(false);
              setPressOpen(null);
              closeNewTabs();
              setDeliveriesOpen((open) => (open === null ? "amazon" : null));
            }}
            musicOpen={musicOpen}
            onMusic={() => {
              sound.tap();
              openDevice("music", !musicOpen);
            }}
            mail1Open={mail1Open}
            onMail1={() => {
              sound.tap();
              openDevice("mail1", !mail1Open);
            }}
            notesOpen={notesOpen}
            onNotes={() => {
              sound.tap();
              live.setBrowserUrl(null);
              setDayOpen(false);
              setOfficeOpen(false);
              setWeatherOpen(false);
              setPressOpen(null);
              closeNewTabs();
              setNotesOpen((open) => !open);
            }}
            diaryOpen={diaryOpen}
            onDiary={() => {
              sound.tap();
              live.setBrowserUrl(null);
              setDayOpen(false);
              setOfficeOpen(false);
              setWeatherOpen(false);
              setPressOpen(null);
              closeNewTabs();
              setDiaryDate(undefined);
              setDiaryOpen((open) => !open);
            }}
            gamesOpen={gamesOpen}
            onGames={() => {
              sound.tap();
              live.setBrowserUrl(null);
              setDayOpen(false);
              setOfficeOpen(false);
              setWeatherOpen(false);
              setPressOpen(null);
              closeNewTabs();
              setGamesOpen((open) => !open);
            }}
            onPress={() => {
              sound.tap();
              live.setBrowserUrl(null);
              setDayOpen(false);
              setOfficeOpen(false);
              setWeatherOpen(false);
              setPressOpen((open) => (open === null ? "top" : null));
              closeNewTabs();
            }}
            onProgram={(tab) => {
              sound.tap();
              setDockNote(tab === "spotify" ? "Spotify wird geöffnet …" : "Whatsie wird geöffnet …");
              void live.localApi("POST", "tab", { tab }).then((r) => setDockNote(r ? String(r.message ?? "") : "OSone antwortet gerade nicht."));
            }}
            onWeather={() => {
              sound.tap();
              live.setBrowserUrl(null);
              setDayOpen(false);
              setOfficeOpen(false);
              setPressOpen(null);
              closeNewTabs();
              setWeatherOpen((open) => !open);
            }}
            officeOpen={officeOpen}
            onOffice={() => {
              sound.tap();
              live.setBrowserUrl(null);
              setDayOpen(false);
              setWeatherOpen(false);
              setPressOpen(null);
              closeNewTabs();
              setOfficeOpen((open) => !open);
            }}
            onBrowser={() => {
              sound.tap();
              setDayOpen(false);
              setOfficeOpen(false);
              setWeatherOpen(false);
              setPressOpen(null);
              closeNewTabs();
              live.setBrowserUrl(live.browserUrl ? null : BROWSER_HOME);
            }}
            dayOpen={dayOpen}
            onDay={() => {
              sound.tap();
              live.setBrowserUrl(null);
              setOfficeOpen(false);
              setWeatherOpen(false);
              setPressOpen(null);
              closeNewTabs();
              setDayOpen((open) => !open);
            }}
          />
        )}

      {bus.pendingAction && (
        <PendingActionModal
          action={bus.pendingAction}
          onRespond={(id, choice) => {
            sound.tap();
            void live.respondApproval(id, choice);
          }}
        />
      )}

      {bus.undoToast && (
        <UndoToastBar
          toast={bus.undoToast}
          onUndo={(id) => {
            sound.tap();
            void live.undo(id);
            showToast("Rückgängig gemacht");
          }}
        />
      )}

      {weatherOpen && surface !== "startup" && <WeatherView preview={Boolean(preview)} onBack={() => setWeatherOpen(false)} />}

      {pressOpen !== null && surface !== "startup" && (
        <PressView
          key={pressOpen}
          api={live.localApi}
          start={pressOpen}
          preview={Boolean(preview)}
          onBack={() => setPressOpen(null)}
          onSay={onSay}
          onOpen={(link) => {
            // A news item opens in the browser inside OSone; closing the browser brings the press tab back.
            sound.tap();
            live.setBrowserUrl(link);
          }}
        />
      )}

      {deliveriesOpen !== null && surface !== "startup" && (
        <DeliveriesView
          start={deliveriesOpen}
          preview={Boolean(preview)}
          onBack={() => setDeliveriesOpen(null)}
          onSettings={() => {
            setSettingsTab("lieferungen");
            setSettingsOpen(true);
          }}
        />
      )}

      {gamesOpen && surface !== "startup" && (
        <GamesView
          onBack={() => setGamesOpen(false)}
          onOpen={(link) => {
            // A game opens in the browser inside OSone; closing the browser brings "Deine Spiele" back.
            sound.tap();
            live.setBrowserUrl(link);
          }}
        />
      )}

      {officeOpen && surface !== "startup" && <OfficeView api={live.officeApi} preview={Boolean(preview)} onBack={() => setOfficeOpen(false)} />}

      {surface !== "startup" && (
        <ActivityLine text={preview ? (skyOpen ? "One hört zu" : "One liest den Reiter Dein Tag") : dockNote || live.activity} onStop={preview ? undefined : () => void live.stopSpeaking()} />
      )}

      {dayOpen && surface !== "startup" && (
        <DayView
          reminders={live.reminders}
          api={live.localApi}
          preview={Boolean(preview)}
          onBack={() => setDayOpen(false)}
          load={live.localBlob}
          onReadAloud={state.connection === "connected" ? () => void live.say("Was liegt an?") : undefined}
          onOpenDiary={(date) => {
            setDayOpen(false);
            setDiaryDate(date);
            setDiaryOpen(true);
          }}
        />
      )}

      {findOpen && surface !== "startup" && <FindView api={live.localApi} asked={live.tabAsked.n} preview={Boolean(preview)} onBack={() => setFindOpen(false)} />}
      {notesOpen && surface !== "startup" && <NotesView api={live.localApi} preview={Boolean(preview)} onBack={() => setNotesOpen(false)} />}

      {diaryOpen && surface !== "startup" && (
        <DiaryView
          key={diaryDate ?? "newest"}
          api={live.localApi}
          load={live.localBlob}
          preview={Boolean(preview)}
          openDate={diaryDate}
          onBack={() => setDiaryOpen(false)}
          onTell={state.connection === "connected" ? () => void live.say("Tagebuch") : undefined}
        />
      )}

      {musicOpen && surface !== "startup" && <MusicView api={live.localApi} load={live.localBlob} preview={Boolean(preview)} onSettings={() => openSettings("musik")} />}

      {mail1Open && surface !== "startup" && (
        <Mail1View
          api={live.localApi}
          count={mailCount}
          preview={Boolean(preview)}
          onSettings={() => openSettings("mail1")}
          onLink={(url) => {
            // A link in a mail opens in the browser inside OSone; closing the browser brings the mail back.
            sound.tap();
            live.setBrowserUrl(url);
          }}
        />
      )}

      {skyOpen && !settingsOpen && isPostOnboarding && (
        <div className="osone-minis">
          {mailPrefs.mini && mailPrefs.configured && mailCount && <MiniMail count={mailCount} onOpen={() => openDevice("mail1")} onCheck={() => live.localApi("GET", "mail1/list?limit=40")} />}
          {musicPrefs.mini && <MiniPlayer api={live.localApi} preview={Boolean(preview)} onOpen={() => openDevice("music")} />}
        </div>
      )}

      {live.browserUrl && <BrowserPanel url={live.browserUrl} onNavigate={live.setBrowserUrl} onClose={() => live.setBrowserUrl(null)} />}

      {/* Before the conversation there are no waves: there the settings keep a button of their own. */}
      {surface !== "startup" && !isPostOnboarding && (
        <button
          type="button"
          className="osone-settings-button"
          aria-expanded={settingsOpen}
          onClick={() => {
            sound.tap();
            setSettingsOpen((v) => !v);
          }}
        >
          Einstellungen
        </button>
      )}
      {surface !== "startup" && surface !== "preflight" && !isPostOnboarding && (
        <button type="button" role="switch" aria-checked={live.micOn} aria-label="Mikrofon" className={`osone-mic ${live.micOn ? "on" : "off"}`} onClick={corner[2]?.onSelect}>
          <MicLevel levels={levels} on={live.micOn} />
          <span className="osone-mic-word">{live.micOn ? "an" : "aus"}</span>
        </button>
      )}
      {settingsOpen && (
        <SettingsPanel
          key={settingsTab}
          version={config.version}
          assistantName={live.assistantName}
          loadStatus={live.fetchSystemStatus}
          saveName={live.saveAssistantName}
          startTab={settingsTab}
          onClose={() => {
            setSettingsOpen(false);
            setSettingsTab("allgemein");
          }}
          tabs={{
            display: <DisplaySettings day={fixedDay} />,
            schluessel: <KeysSettings api={live.localApi} preview={Boolean(preview)} />,
            musik: <MusicSettings api={live.localApi} preview={Boolean(preview)} onPrefs={setMusicPrefs} />,
            mail1: <MailSettings api={live.localApi} preview={Boolean(preview)} onPrefs={setMailPrefs} />,
            stimme: (
              <>
                <VoiceQuality api={live.localApi} load={live.localBlob} preview={Boolean(preview)} />
                <ClickSounds />
              </>
            ),
            wetter: <PlacePicker />,
            lieferungen: (
              <DeliveriesSettings
                onOpen={(provider) => {
                  // The sign-in happens on the provider's own page, in the tab "Meine Lieferungen".
                  setSettingsOpen(false);
                  live.setBrowserUrl(null);
                  setDayOpen(false);
                  setOfficeOpen(false);
                  setWeatherOpen(false);
                  setPressOpen(null);
                  closeNewTabs();
                  setDeliveriesOpen(provider);
                }}
              />
            ),
            presse: (
              <div className="osone-settings-section">
                <div className="osone-settings-label">Quellen für Meine Presse-Nachrichten</div>
                <span>Bis zu zehn Quellen. Sie werden jede Stunde neu geladen; One liest 24 Stunden mit, danach wird gelöscht.</span>
                <div className="osone-settings-hits">
                  <button
                    type="button"
                    onClick={() => {
                      sound.tap();
                      setSettingsOpen(false);
                      setSettingsTab("allgemein");
                      live.setBrowserUrl(null);
                      setDayOpen(false);
                      setOfficeOpen(false);
                      setWeatherOpen(false);
                      setPressOpen("settings");
                    }}
                  >
                    Quellen einstellen
                  </button>
                </div>
              </div>
            ),
            gedaechtnis: (
              <>
                {/* Schwarm is also in the menu since 3.1.0. */}
                <div className="osone-settings-section">
                  <div className="osone-settings-label">Schwarm</div>
                  <span>Ones Gedächtnis als Netz gezeichnet: jeder Eintrag ein Punkt, Verwandtes ist verbunden.</span>
                  <div className="osone-settings-hits">
                    <button type="button" onClick={() => leaveSettingsFor("swarm")}>
                      Schwarm öffnen
                    </button>
                  </div>
                </div>
                <Lessons api={live.localApi} preview={Boolean(preview)} />
                <div className="osone-settings-section">
                  <div className="osone-settings-label">Sicherung</div>
                  <MemoryBackup api={live.localApi} preview={Boolean(preview)} />
                </div>
              </>
            ),
            konten: <AccountsSettings api={live.localApi} place={weatherPlace} searchPlaces={searchPlaces} savePlace={savePlace} onOpen={setSettingsTab} preview={Boolean(preview)} />,
            ubuntu: (
              <div className="osone-settings-section">
                <div className="osone-settings-label">Mein Ubuntu</div>
                <span>Was One auf deinem Rechner tun darf. Jede Aktion braucht dein gesprochenes OK.</span>
                <div className="osone-settings-hits">
                  <button type="button" onClick={() => leaveSettingsFor("your_computer")}>
                    Seite Mein Ubuntu öffnen
                  </button>
                </div>
              </div>
            ),
          }}
        />
      )}


      {bus.rememberedShimmer && !toast && <RememberedShimmerBadge shimmer={bus.rememberedShimmer} />}
      {(toast || live.notice || lockedNote) && <div className="osone-toast">{toast || live.notice || lockedNote}</div>}
    </main>
  );
}
