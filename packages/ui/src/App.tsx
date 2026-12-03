import { useEffect, useRef, useState } from "react";
import { ChatSurface, MemoryGraph } from "./components/Insight";
import { AppsSurface, BrowserPanel, DayView, OfficeView, OnlineIndicator, browserAddress } from "./components/LocalApps";
import { PhotoLibrary } from "./components/PhotoLibrary";
import { SettingsPanel } from "./components/SettingsPanel";
import { AmbientDock, PendingActionModal, RememberedShimmerBadge, SurfaceBoundary, UndoToastBar } from "./components/Modals";
import { Boot, Conversation, Naming, Preflight, Setup, Waking, presenceFor } from "./screens/Screens";
import { StartupSequence } from "./screens/StartupSequence";
import { sound } from "./sound";
import { YourComputerSurface } from "./surfaces/ComputerSurfaces";
import { HomeSurface } from "./surfaces/HomeAndSwarm";
import { InboxSurface } from "./surfaces/InboxSurface";
import { MemorySurface, VoiceSurface } from "./surfaces/SettingsSurfaces";
import type { ActiveSurface, OsoneBusState, OsoneConfig, OsoneState, Surface } from "./types";
import { INITIAL_BUS, useOsone } from "./useOsone";

export type { Surface };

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
  "voice_picker",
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
  const phase = (isSurface || naming || key === "modal_forget" || key === "day" || key === "office" ? "active" : key) as OsoneState["phase"];

  const state: OsoneState = {
    connection: "connected",
    phase,
    agentState: phase === "active" ? "speaking" : "listening",
    chips: naming
      ? ["Gefällt mir", "Lieber ein anderer"]
      : phase === "operator_q2"
        ? ["Weiblich", "Männlich", "Überrasch mich"]
        : ["Zeig mal", "Warte kurz", "Gute Nacht, One"],
    work: [
      { id: "run_101", label: "Newsletter im Posteingang aufräumen", status: "running" },
      { id: "run_102", label: "Fähren nach Sausalito vergleichen", status: "running" },
      { id: "run_103", label: "Wetter in SF prüfen", status: "done" },
    ],
    voice: "voice_1_warm",
    agentLine: naming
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
        sender: "Mom",
        subject: "Sonntagsessen in North Beach?",
        snippet: "Ich würde die Zitronenpasta machen, die du so magst, wenn du gegen sechs Zeit hast.",
        received_at: "10m ago",
        keeper_score: 0.96,
        is_vip: true,
        category: "personal",
        status: "active",
      },
      {
        id: "m2",
        number: 2,
        sender: "Erin · Studio",
        subject: "Letzte Druckfahnen für das Buch",
        snippet: "Anbei die Muster in warmem Creme. Sag mir, welches Papier sich richtig anfühlt.",
        received_at: "1h ago",
        keeper_score: 0.88,
        is_vip: true,
        category: "work",
        status: "active",
      },
      {
        id: "m3",
        number: 3,
        sender: "Golden Gate Ferry",
        subject: "Neuer Fahrplan fürs Wochenende",
        snippet: "10:30 Uhr and 13:45 Uhr sailings confirmed from Ferry Building Gate B.",
        received_at: "2h ago",
        keeper_score: 0.68,
        is_vip: false,
        category: "work",
        status: "active",
      },
      {
        id: "m4",
        number: 4,
        sender: "Daily Tech Digest",
        subject: "47 things you missed this week — unsubscribe",
        snippet: "Gesponserte Übersicht und Blitzangebot nur noch heute.",
        received_at: "3h ago",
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
        summary: "Schaut dem Nebel über Ocean Beach zu, wenn große Entscheidungen anstehen.",
        detail: "Am liebsten am späten Nachmittag mit heißem Kaffee.",
        source: "voice",
        created_at: Date.now() / 1000 - 86400 * 3,
      },
      {
        id: "mem_2",
        category: "people",
        summary: "Mama macht sonntagabends Zitronenpasta in North Beach.",
        detail: "Ihre E-Mails immer als VIP markieren.",
        source: "onboarding",
        created_at: Date.now() / 1000 - 86400 * 5,
      },
      {
        id: "mem_3",
        category: "promises",
        summary: "Erin bis Freitag Rückmeldung zu den Druckfahnen schicken.",
        detail: "",
        source: "voice",
        created_at: Date.now() / 1000 - 3600 * 4,
      },
    ],
    connectors: [
      { slug: "gmail", label: "Mail", policy: "ask_before_write", connected: true, account_label: "nick@osone.local", spoken_status: "Mail · fragt vor dem Senden" },
      { slug: "googlecalendar", label: "Kalender", policy: "full_access", connected: true, account_label: "Privat", spoken_status: "Kalender · voller Zugriff" },
      { slug: "googledrive", label: "Dateien", policy: "read_only", connected: true, account_label: "Drive", spoken_status: "Dateien · nur lesen" },
      { slug: "spotify", label: "Musik", policy: "full_access", connected: false, account_label: "", spoken_status: "Musik · nicht verbunden" },
      { slug: "stripe", label: "Zahlungen", policy: "ask_every_time", connected: false, account_label: "", spoken_status: "Zahlungen · fragt jedes Mal" },
    ],
    canvas: {
      title: "Zwei Fähren nach Sausalito",
      subtitle: "Sonnig · leichte Brise",
      cards: [
        {
          kind: "ChoicePairCard",
          id: "ferry",
          prompt: "Welches Boot passt besser für Samstag?",
          left: { title: "10:30 Uhr", detail: "Ruhige Überfahrt am Morgen · Kaffee an Deck", speakablePhrase: "Die um 10:30" },
          right: { title: "13:45 Uhr", detail: "Entspannter Vormittag · goldenes Licht zurück", speakablePhrase: "Die um 13:45" },
        },
        {
          kind: "AudioSketchCard",
          id: "sketch",
          title: "Später Nachmittag an der Bucht",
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
        { id: "a2", source: "her_computer", title: "Fährzeiten nach Sausalito geprüft", detail: "Freie Plätze um 10:30 und 13:45 gefunden", status: "done", created_at: Date.now() / 1000 - 300 },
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
            summaryLines: ["Orte: Schaut dem Nebel über Ocean Beach zu."],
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

const DEFAULT_PLACE: WeatherPlace = { name: "Bergheim", country: "Deutschland", latitude: 50.955, longitude: 6.64 };
const PLACE_KEY = "osone.weather.place";

function readPlace(): WeatherPlace {
  try {
    const p = JSON.parse(localStorage.getItem(PLACE_KEY) ?? "null") as Partial<WeatherPlace> | null;
    if (p && typeof p.name === "string" && typeof p.latitude === "number" && typeof p.longitude === "number") {
      return { name: p.name, country: typeof p.country === "string" ? p.country : "", latitude: p.latitude, longitude: p.longitude };
    }
  } catch {
    /* nothing stored */
  }
  return DEFAULT_PLACE;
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

type Weather =
  | { status: "idle" | "loading" | "error" }
  | { status: "ok"; temperature: number; word: string; wind: number; at: string };

/**
 * Date and time plus the weather for Bergheim, bottom left. The weather goes out to the internet
 * (Open-Meteo), so it is only fetched when the user taps it: never on its own, never on a timer.
 */
function InfoCorner({ showDate, version }: { showDate: boolean; version?: string }) {
  const [now, setNow] = useState(() => new Date());
  const [weather, setWeather] = useState<Weather>({ status: "idle" });
  const [place, setPlace] = useState<WeatherPlace>(() => readPlace());
  const [picking, setPicking] = useState(false);
  const [city, setCity] = useState("");
  const [country, setCountry] = useState("");
  const [hits, setHits] = useState<PlaceHit[] | "searching" | "error" | null>(null);
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 15_000);
    return () => clearInterval(id);
  }, []);
  const date = now.toLocaleDateString("de-DE", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  const time = now.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });

  const loadWeather = async (at: WeatherPlace = place) => {
    setWeather({ status: "loading" });
    try {
      const url =
        "https://api.open-meteo.com/v1/forecast" +
        `?latitude=${at.latitude}&longitude=${at.longitude}` +
        "&current=temperature_2m,weather_code,wind_speed_10m&timezone=auto";
      const res = await onlineFetch(url);
      if (!res.ok) throw new Error(String(res.status));
      const cur = ((await res.json()) as { current?: Record<string, number> }).current;
      if (!cur || typeof cur.temperature_2m !== "number") throw new Error("no data");
      setWeather({
        status: "ok",
        temperature: Math.round(cur.temperature_2m),
        word: weatherWord(cur.weather_code ?? -1),
        wind: Math.round(cur.wind_speed_10m ?? 0),
        at: new Date().toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" }),
      });
    } catch {
      setWeather({ status: "error" });
    }
  };

  const label =
    weather.status === "ok"
      ? `${place.name} · ${weather.temperature} °C · ${weather.word} · ${weather.at}`
      : weather.status === "loading"
        ? `Wetter ${place.name} wird geladen …`
        : weather.status === "error"
          ? `Wetter ${place.name} nicht erreichbar · erneut laden`
          : `Wetter ${place.name} laden`;

  const search = async () => {
    if (!city.trim()) return;
    setHits("searching");
    try {
      setHits(await searchPlaces(city, country));
    } catch {
      setHits("error");
    }
  };

  const choose = (hit: PlaceHit) => {
    const next: WeatherPlace = { name: hit.name, country: hit.country, latitude: hit.latitude, longitude: hit.longitude };
    setPlace(next);
    try {
      localStorage.setItem(PLACE_KEY, JSON.stringify(next));
    } catch {
      /* storage unavailable: the choice lasts until the app closes */
    }
    setPicking(false);
    setHits(null);
    void loadWeather(next);
  };

  return (
    <div className="osone-info">
      {version && <div className="osone-version">OSone {version}</div>}
      {picking && (
        <form
          className="osone-place"
          onSubmit={(e) => {
            e.preventDefault();
            void search();
          }}
        >
          <input value={city} onChange={(e) => setCity(e.target.value)} placeholder="Stadt" aria-label="Stadt" autoFocus />
          <input value={country} onChange={(e) => setCountry(e.target.value)} placeholder="Land (optional)" aria-label="Land" />
          <button type="submit" disabled={hits === "searching" || !city.trim()}>
            Suchen
          </button>
          {hits === "searching" && <span>Suche …</span>}
          {hits === "error" && <span>Ortssuche nicht erreichbar</span>}
          {Array.isArray(hits) && hits.length === 0 && <span>Nichts gefunden</span>}
          {Array.isArray(hits) &&
            hits.map((h) => (
              <button
                type="button"
                key={`${h.latitude},${h.longitude}`}
                className="osone-place-hit"
                onClick={() => {
                  sound.tap();
                  choose(h);
                }}
              >
                {[h.name, h.region, h.country].filter(Boolean).join(" · ")}
              </button>
            ))}
        </form>
      )}
      {showDate && (
        <div>
          {date} · {time}
        </div>
      )}
      <button
        type="button"
        className="osone-weather"
        title={
          weather.status === "ok"
            ? `Wind ${weather.wind} km/h · Stand ${weather.at} · antippen lädt neu aus dem Internet (Open-Meteo)`
            : "Lädt das Wetter aus dem Internet (Open-Meteo)"
        }
        disabled={weather.status === "loading"}
        onClick={() => {
          sound.tap();
          void loadWeather();
        }}
      >
        {label}
      </button>
      <button
        type="button"
        className="osone-weather"
        title="Stadt und Land für das Wetter wählen (die Ortssuche geht ins Internet)"
        onClick={() => {
          sound.tap();
          setPicking((v) => !v);
          setHits(null);
        }}
      >
        {picking ? "Schließen" : `Ort ändern${place.country ? ` · ${place.country}` : ""}`}
      </button>
    </div>
  );
}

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

  const onSelectSurface = (next: ActiveSurface) => {
    sound.tap();
    if (preview) setPreviewSurface(next);
    else {
      // Opening the Post tab loads the mailbox set up under Apps (IMAP, read-only); the click is the permission.
      live.setSurface(next);
      if (next === "inbox_cascade") void live.dispatchAction({ target: "inbox", action: "refresh" });
    }
  };

  const onSay = (phrase: string) => {
    sound.tap();
    void say(phrase);
  };

  const mergedRuns = bus.runs.length > 0 ? bus.runs : state.work;
  const presence = presenceFor(state.agentState, state.phase, mergedRuns);
  const isPostOnboarding = ACTIVE_SURFACES.includes(surface as ActiveSurface);

  return (
    <main className="osone-coral" data-surface={surface} data-phase={state.phase}>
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

          {surface === "conversation" && <Conversation state={{ ...state, work: mergedRuns }} levels={levels} onSay={onSay} assistantName={live.assistantName} />}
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
          {surface === "voice_picker" && (
            <VoiceSurface
              voice={bus.voice}
              onUpdate={(patch) => void live.updateVoice(patch)}
              onSay={onSay}
              onBack={() => onSelectSurface("conversation")}
            />
          )}
          {surface === "memory" && (
            <MemorySurface
              memories={bus.memories}
              onAdd={(category, summary) => void live.addMemory(category, summary)}
              onForget={(id) => void live.requestForgetMemory(id)}
              onBack={() => onSelectSurface("conversation")}
            />
          )}
          </SurfaceBoundary>
        </div>
      )}

      {isPostOnboarding && (
        <AmbientDock
          active={surface as ActiveSurface}
          onSelect={(next) => {
            live.setBrowserUrl(null);
            setDayOpen(false);
            setOfficeOpen(false);
            onSelectSurface(next);
          }}
          browserOpen={Boolean(live.browserUrl)}
          officeOpen={officeOpen}
          onOffice={() => {
            sound.tap();
            live.setBrowserUrl(null);
            setDayOpen(false);
            setOfficeOpen((open) => !open);
          }}
          onBrowser={() => {
            sound.tap();
            setDayOpen(false);
            setOfficeOpen(false);
            live.setBrowserUrl(live.browserUrl ? null : BROWSER_HOME);
          }}
          dayOpen={dayOpen}
          onDay={() => {
            sound.tap();
            live.setBrowserUrl(null);
            setOfficeOpen(false);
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
            showToast("Undone");
          }}
        />
      )}

      {officeOpen && surface !== "startup" && <OfficeView api={live.officeApi} preview={Boolean(preview)} onBack={() => setOfficeOpen(false)} />}

      <OnlineIndicator active={live.online || window.location.hash.includes("preview=office")} />

      {dayOpen && surface !== "startup" && <DayView api={live.localApi} preview={Boolean(preview)} onBack={() => setDayOpen(false)} />}

      {live.browserUrl && <BrowserPanel url={live.browserUrl} onNavigate={live.setBrowserUrl} onClose={() => live.setBrowserUrl(null)} />}

      {surface !== "startup" && surface !== "preflight" && surface !== "her_computer" && surface !== "swarm" && <InfoCorner showDate={surface !== "conversation"} version={config.version} />}

      {surface !== "startup" && (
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
      {settingsOpen && (
        <SettingsPanel
          version={config.version}
          assistantName={live.assistantName}
          loadStatus={live.fetchSystemStatus}
          saveName={live.saveAssistantName}
          saveBrain={live.saveBrain}
          testBrain={live.testBrain}
          onClose={() => setSettingsOpen(false)}
        />
      )}

      {surface !== "startup" && surface !== "preflight" && (
        <button
          type="button"
          role="switch"
          aria-checked={live.micOn}
          aria-label="Mikrofon"
          className={`osone-mic ${live.micOn ? "on" : "off"}`}
          onClick={() => {
            sound.tap();
            const next = !live.micOn;
            void live.setMic(next);
            showToast(next ? "Mikrofon an" : "Mikrofon aus");
          }}
        >
          <span className="osone-mic-track">
            <span className="osone-mic-knob" />
          </span>
          <span>{live.micOn ? "Mikro an" : "Mikro aus"}</span>
        </button>
      )}

      {bus.rememberedShimmer && !toast && <RememberedShimmerBadge shimmer={bus.rememberedShimmer} />}
      {(toast || live.notice) && <div className="osone-toast">{toast || live.notice}</div>}
    </main>
  );
}
