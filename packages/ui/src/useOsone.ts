import type { MailCount } from "./components/Mail1";
import type { Reminder } from "./components/Reminders";
import { useCallback, useEffect, useRef, useState } from "react";
import type { ChatLine } from "./components/Insight";
import {
  ConnectionState,
  type Participant,
  type RemoteAudioTrack,
  type RemoteParticipant,
  type RemoteTrack,
  Room,
  RoomEvent,
  Track,
} from "livekit-client";
import { gainOf, keepVolume, readVolume } from "./volume";
import type {
  ActiveSurface,
  AgentState,
  ConnectorPolicy,
  MemoryCategory,
  OsoneBusState,
  OsoneConfig,
  OsoneState,
  Phase,
  WorkItem,
} from "./types";
import type { SystemStatus } from "./components/SettingsPanel";

export type { AgentState, OsoneBusState, OsoneConfig, OsoneState, Phase, WorkItem };

const INITIAL: OsoneState = {
  connection: "idle",
  phase: "preflight",
  agentState: "initializing",
  chips: [],
  work: [],
  voice: "",
  agentLine: "",
  userLine: "",
};

export const INITIAL_BUS: OsoneBusState = {
  connected: false,
  activeSurface: "conversation",
  mood: { warmth: 0.45, pace: 0.45, overwhelm: 0.15, compactMode: false },
  runs: [],
  canvas: null,
  pendingAction: null,
  undoToast: null,
  rememberedShimmer: null,
  memories: [],
  connectors: [],
  inbox: [],
  voice: { voiceKey: "voice_1_warm", speed: 0.96, temperature: 0.72, styleNote: "" },
  cua: {
    connected: false,
    status: "disconnected",
    manifest: {
      version: "3",
      mode: "bounded",
      allowedApps: ["Files", "Text Editor", "Calendar", "Firefox", "Google Chrome", "Document Viewer", "Rhythmbox"],
      allowedPaths: ["~/Desktop", "~/Documents", "~/Downloads"],
      blockedApps: ["Terminal", "Console", "Passwords and Keys", "Settings", "1Password", "Bitwarden"],
      telemetryEnabled: false,
    },
    recentActivity: [],
  },
  herComputer: { online: true, resolution: "1920x1080", recentActivity: [] },
  visiblePhrases: [],
};

function parseJson<T>(raw: string | undefined, fallback: T): T {
  if (!raw) return fallback;
  try {
    return JSON.parse(raw) as T;
  } catch {
    return fallback;
  }
}

const MIC_KEY = "osone.mic.on";

function readMicChoice(): boolean {
  try {
    return localStorage.getItem(MIC_KEY) !== "0";
  } catch {
    return true;
  }
}

/** How long the window waits for One in a room before it enters a fresh one, and when it gives up (2.5.1). */
const ONE_WAIT_MS = 8_000;
const ONE_GIVE_UP_MS = 90_000;

interface TokenResponse {
  url: string;
  token: string;
}

export function useOsone(config: OsoneConfig) {
  const [state, setState] = useState<OsoneState>(INITIAL);
  const [bus, setBus] = useState<OsoneBusState>(INITIAL_BUS);
  const room = useRef<Room | null>(null);
  const levels = useRef({ agent: 0, user: 0 });
  // Microphone switch: the choice is remembered and applied to every connection.
  const [micOn, setMicOn] = useState<boolean>(() => readMicChoice());
  const micWanted = useRef(micOn);
  const [volume, setVolumeState] = useState(readVolume);
  const volumeNow = useRef(volume);
  // The conversation as text ("Dein Chat"): spoken and typed lines, kept for this user in this app.
  const [chat, setChat] = useState<ChatLine[]>(() => {
    try {
      return (JSON.parse(window.localStorage.getItem("osone.chat") ?? "[]") as ChatLine[]).slice(-300);
    } catch {
      return [];
    }
  });
  const localModel = useRef("");
  const addChat = useCallback((who: ChatLine["who"], text: string, ki?: string, segment?: string) => {
    const line = text.trim();
    if (!line) return;
    setChat((all) => {
      const last = all[all.length - 1];
      if (last && last.who === who && last.text === line && Date.now() - last.at < 4000) return all;
      const id = segment ? `seg-${segment}` : `${Date.now()}-${all.length}`;
      const next = (
        all.some((l) => l.id === id)
          ? all.map((l) => (l.id === id ? { ...l, text: line, ki: ki ?? l.ki } : l))
          : [...all, { id, who, text: line, at: Date.now(), ki }]
      ).slice(-300);
      try {
        window.localStorage.setItem("osone.chat", JSON.stringify(next));
      } catch {
        /* storage may be unavailable; the list still lives in memory */
      }
      return next;
    });
  }, []);
  const clearChat = useCallback(() => {
    setChat([]);
    try {
      window.localStorage.removeItem("osone.chat");
    } catch {
      /* ignore */
    }
  }, []);
  // "Internet" indicator: the services report when they are online; requests made by the window itself
  // (weather, browser pages) are counted through a small window event.
  const [serverOnline, setServerOnline] = useState(false);
  const [windowOnline, setWindowOnline] = useState(0);
  const [officeAsked, setOfficeAsked] = useState(0); // counts spoken "open Office" requests
  // One opens a tab herself: which extra view (day, weather, office, browser; "" = none) and a counter.
  /** What MAIL-1 holds, after each look at its inboxes (4.0.0). */
  const [mail1, setMail1] = useState<MailCount | null>(null);
  /** Erinnerungen und Timer that are still open (5.0.0). */
  const [reminders, setReminders] = useState<Reminder[]>([]);
  const [tabAsked, setTabAsked] = useState<{ tab: string; n: number }>({ tab: "", n: 0 });
  const [activity, setActivity] = useState(""); // what One is doing right now (running line at the top)
  useEffect(() => {
    const onCount = (e: Event) => setWindowOnline((n) => Math.max(0, n + ((e as CustomEvent<number>).detail || 0)));
    window.addEventListener("osone-online", onCount);
    return () => window.removeEventListener("osone-online", onCount);
  }, []);
  useEffect(() => {
    if (!serverOnline) return;
    const t = window.setTimeout(() => setServerOnline(false), 120_000); // never stuck if a report is lost
    return () => window.clearTimeout(t);
  }, [serverOnline]);
  // A short message from the regular checks (new mail, calendar), shown for a few seconds.
  const [notice, setNotice] = useState<string | null>(null);
  useEffect(() => {
    if (!notice) return;
    const t = window.setTimeout(() => setNotice(null), 9000);
    return () => window.clearTimeout(t);
  }, [notice]);
  // The in-app browser: an address to show, or null when it is closed.
  const [browserUrl, setBrowserUrl] = useState<string | null>(null);

  const apiFetch = useCallback(
    async (path: string, init?: RequestInit) => {
      const headers: Record<string, string> = {
        "Content-Type": "application/json",
        ...(config.clientToken ? { Authorization: `Bearer ${config.clientToken}` } : {}),
        ...((init?.headers as Record<string, string>) ?? {}),
      };
      const resp = await fetch(`${config.orchestratorUrl.replace(/\/$/, "")}${path}`, { ...init, headers });
      return resp;
    },
    [config.orchestratorUrl, config.clientToken],
  );

  // Subscribe to the orchestrator's realtime WS /osone/events state bus (works even with voice off).
  useEffect(() => {
    if (window.location.hash.includes("preview=")) return;
    let alive = true;
    let ws: WebSocket | null = null;
    let retryTimer = 0;

    const applySnapshot = (snap: Partial<OsoneBusState>) => {
      setBus((prev) => ({
        ...prev,
        ...snap,
        connected: true,
      }));
    };

    const loadHttp = async () => {
      try {
        const res = await apiFetch("/osone/state");
        if (res.ok && alive) applySnapshot((await res.json()) as Partial<OsoneBusState>);
      } catch {
        /* orchestrator may be starting */
      }
    };

    const openWs = () => {
      if (!alive) return;
      const base = config.orchestratorUrl.replace(/\/$/, "").replace(/^http/, "ws");
      const tokenQ = config.clientToken ? `?token=${encodeURIComponent(config.clientToken)}` : "";
      try {
        ws = new WebSocket(`${base}/osone/events${tokenQ}`);
        ws.onmessage = (ev) => {
          try {
            const data = JSON.parse(String(ev.data)) as Partial<OsoneBusState> & { type?: string; url?: string };
            if (data.type === "snapshot") applySnapshot(data);
            else if (data.type === "online") setServerOnline(Boolean((data as { active?: unknown }).active));
            else if (data.type === "reminders") setReminders((data as unknown as { items: Reminder[] }).items ?? []);
            else if (data.type === "mail1") setMail1(data as unknown as MailCount);
            else if (data.type === "office") setOfficeAsked((n) => n + 1);
            else if (data.type === "tab" && typeof (data as { tab?: unknown }).tab === "string") {
              const tab = (data as { tab: string }).tab;
              setTabAsked((t) => ({ tab, n: t.n + 1 }));
            } else if (data.type === "activity" && typeof (data as { text?: unknown }).text === "string") setActivity((data as { text: string }).text);
            else if (data.type === "notice" && typeof (data as { text?: unknown }).text === "string") setNotice((data as { text: string }).text);
            else if (data.type === "browser" && typeof data.url === "string" && /^https?:\/\//i.test(data.url)) setBrowserUrl(data.url);
          } catch {
            /* ignore malformed frames */
          }
        };
        ws.onopen = () => {
          setBus((b) => ({ ...b, connected: true }));
          void apiFetch("/osone/local/reminders")
            .then((r) => r.json())
            .then((r: { ok?: boolean; items?: Reminder[] }) => alive && r.ok && setReminders(r.items ?? []))
            .catch(() => undefined);
        };
        ws.onclose = () => {
          setBus((b) => ({ ...b, connected: false }));
          if (alive) retryTimer = window.setTimeout(openWs, 2500);
        };
        ws.onerror = () => ws?.close();
      } catch {
        if (alive) retryTimer = window.setTimeout(openWs, 3000);
      }
    };

    void loadHttp();
    openWs();
    return () => {
      alive = false;
      window.clearTimeout(retryTimer);
      ws?.close();
    };
  }, [apiFetch, config.orchestratorUrl, config.clientToken]);

  const readAgent = useCallback((p: Participant) => {
    const a = p.attributes;
    setState((s) => ({
      ...s,
      agentState: (a["lk.agent.state"] as AgentState) ?? s.agentState,
      phase: (a["osone.phase"] as Phase) ?? s.phase,
      chips: parseJson(a["osone.chips"], s.chips),
      work: parseJson(a["osone.work"], s.work),
      voice: a["osone.voice"] ?? s.voice,
    }));
  }, []);

  /** Which AI is answering: the model on this computer, by its name. */
  const whichAi = useCallback(async (): Promise<string | undefined> => {
    try {
      if (!localModel.current) {
        const st = await apiFetch("/osone/system/status");
        if (st.ok) localModel.current = String(((await st.json()) as { model?: { name?: string } }).model?.name ?? "");
      }
      return `Lokales Modell${localModel.current ? ` · ${localModel.current}` : ""}`;
    } catch {
      return undefined;
    }
  }, [apiFetch]);

  // 2.5.1: One is called into the conversation once, when its room is made. If her voice worker is not signed in
  // yet (the first seconds after the program opens), that call is lost and she never comes. So the window looks
  // after connecting: if she is not there after ONE_WAIT_MS, it leaves the room and enters a fresh one, which calls
  // her again. After ONE_GIVE_UP_MS it stops and says so; "Erneut versuchen" starts over.
  const joinRun = useRef(0);
  const connect = useCallback(
    async (name?: string) => {
      const run = ++joinRun.current;
      const current = () => joinRun.current === run;
      const startedAt = Date.now();
      setState((s) => ({ ...s, connection: "connecting", error: undefined }));

      const join = async (first: boolean): Promise<Room> => {
        const resp = await apiFetch("/osone/token", {
          method: "POST",
          body: JSON.stringify({ name: first ? name : undefined }),
        });
        if (!resp.ok) throw new Error((await resp.json().catch(() => ({}))).detail ?? `token ${resp.status}`);
        const t = (await resp.json()) as TokenResponse;
        const { url, token } = t;

        const r = new Room({ adaptiveStream: true, dynacast: true });
        room.current = r;
        r.on(RoomEvent.ParticipantAttributesChanged, (_changed, p) => {
          if (p !== r.localParticipant) readAgent(p);
        });
        r.on(RoomEvent.ParticipantConnected, (p: RemoteParticipant) => readAgent(p));
        r.on(RoomEvent.TrackSubscribed, (track: RemoteTrack) => {
          if (track.kind !== Track.Kind.Audio) return;
          (track as RemoteAudioTrack).setVolume(gainOf(volumeNow.current));
          document.body.appendChild(track.attach());
        });
        r.on(RoomEvent.ConnectionStateChanged, (cs) => {
          // A room the window left on purpose (to call One again) must not send it back to the first page.
          if (cs === ConnectionState.Disconnected && room.current === r) setState((s) => ({ ...s, connection: "idle" }));
        });
        r.registerTextStreamHandler("lk.transcription", async (reader, participant) => {
          const mine = participant.identity === r.localParticipant.identity;
          let text = "";
          for await (const delta of reader) {
            text += delta;
            const line = text.trim();
            setState((s) => (mine ? { ...s, userLine: line } : { ...s, agentLine: line }));
          }
          // One spoken sentence can arrive as several streams (first guesses, then the final text):
          // they share a segment id, and the later one replaces the earlier line.
          const segment = (reader as { info?: { attributes?: Record<string, string> } }).info?.attributes?.["lk.segment_id"];
          if (mine) addChat("user", text, undefined, segment);
          else addChat("one", text, await whichAi(), segment);
        });

        await r.connect(url, token);
        await r.localParticipant.setMicrophoneEnabled(micWanted.current);
        r.remoteParticipants.forEach(readAgent);
        return r;
      };

      const leave = async (r: Room | null) => {
        if (!r) return;
        if (room.current === r) room.current = null;
        await r.disconnect().catch(() => undefined);
      };

      let first = true;
      let lastError = "";
      while (current()) {
        let r: Room | null = null;
        try {
          r = await join(first);
          first = false;
          if (!current()) {
            await leave(r);
            return;
          }
          setState((s) => ({ ...s, connection: "connected" }));
          const waitUntil = Date.now() + ONE_WAIT_MS;
          while (current() && room.current === r && r.remoteParticipants.size === 0 && Date.now() < waitUntil) {
            await new Promise((done) => window.setTimeout(done, 250));
          }
          if (!current() || room.current !== r || r.remoteParticipants.size > 0) return; // One is there (or the user left)
          lastError = "";
        } catch (err) {
          lastError = err instanceof Error ? err.message : String(err);
          // The very first try failing is shown at once, as before (services not running, no microphone, ...).
          if (first) {
            await leave(r ?? room.current);
            if (current()) setState((s) => ({ ...s, connection: "error", error: lastError }));
            return;
          }
        }
        await leave(r ?? room.current);
        if (!current()) return;
        if (Date.now() - startedAt > ONE_GIVE_UP_MS) {
          setState((s) => ({
            ...s,
            connection: "error",
            error: `One meldet sich nicht. Bitte „Erneut versuchen“ antippen.${lastError ? ` (${lastError})` : ""}`,
          }));
          return;
        }
        if (lastError) await new Promise((done) => window.setTimeout(done, 1500));
      }
    },
    [apiFetch, readAgent],
  );

  /** The "Stopp" button: One stops speaking at once. Not a turn; the voice worker knows the word. */
  const stopSpeaking = useCallback(async () => {
    if (room.current?.state === ConnectionState.Connected) {
      await room.current.localParticipant.sendText("/stopp", { topic: "lk.chat" }).catch(() => undefined);
    }
  }, []);

  /** A tapped say-chip is sent as if spoken (and also checked by orchestrator pills). */
  const say = useCallback(
    async (phrase: string) => {
      setState((s) => ({ ...s, userLine: phrase }));
      addChat("user", phrase);
      if (room.current?.state === ConnectionState.Connected) {
        await room.current.localParticipant.sendText(phrase, { topic: "lk.chat" });
      } else {
        // Voice off: route straight through orchestrator pill matcher so buttons always work!
        await apiFetch("/osone/actions", { method: "POST", body: JSON.stringify({ phrase, source: "tap" }) }).catch(() => undefined);
      }
    },
    [apiFetch, addChat],
  );

  const dispatchAction = useCallback(
    async (opts: { phrase?: string; target?: string; action?: string; payload?: Record<string, unknown> }) => {
      if (opts.target === "surface" && opts.action) {
        setBus((b) => ({ ...b, activeSurface: opts.action as ActiveSurface }));
      }
      try {
        const res = await apiFetch("/osone/actions", {
          method: "POST",
          body: JSON.stringify({ ...opts, source: "tap" }),
        });
        return res.ok ? await res.json() : null;
      } catch {
        return null;
      }
    },
    [apiFetch],
  );

  const setSurface = useCallback(
    (surface: ActiveSurface) => {
      setBus((b) => ({ ...b, activeSurface: surface }));
      void dispatchAction({ target: "surface", action: surface });
    },
    [dispatchAction],
  );

  const respondApproval = useCallback(
    async (actionId: string, choice: string) => {
      setBus((b) => (b.pendingAction?.id === actionId ? { ...b, pendingAction: null } : b));
      await apiFetch(`/osone/approvals/${actionId}/respond`, {
        method: "POST",
        body: JSON.stringify({ choice }),
      }).catch(() => undefined);
    },
    [apiFetch],
  );

  const undo = useCallback(
    async (undoId?: string) => {
      setBus((b) => ({ ...b, undoToast: null }));
      await apiFetch("/osone/undo", { method: "POST", body: JSON.stringify({ undo_id: undoId }) }).catch(() => undefined);
    },
    [apiFetch],
  );

  const addMemory = useCallback(
    async (category: MemoryCategory, summary: string, detail = "") => {
      await apiFetch("/osone/memories", {
        method: "POST",
        body: JSON.stringify({ category, summary, detail, source: "manual" }),
      }).catch(() => undefined);
    },
    [apiFetch],
  );

  const changeMemory = useCallback(
    async (memoryId: string, summary: string): Promise<boolean> => {
      const res = await apiFetch(`/osone/memories/${encodeURIComponent(memoryId)}`, {
        method: "PATCH",
        body: JSON.stringify({ summary }),
      }).catch(() => null);
      return Boolean(res && (res as Response).ok);
    },
    [apiFetch],
  );

  const requestForgetMemory = useCallback(
    async (memoryId: string) => {
      await apiFetch("/osone/memories/forget", {
        method: "POST",
        body: JSON.stringify({ memory_id: memoryId, confirmed: false }),
      }).catch(() => undefined);
    },
    [apiFetch],
  );

  const updateConnector = useCallback(
    async (slug: string, patch: { policy?: ConnectorPolicy; connected?: boolean }) => {
      await apiFetch(`/osone/connectors/${slug}`, { method: "PATCH", body: JSON.stringify(patch) }).catch(() => undefined);
    },
    [apiFetch],
  );

  // --- Einstellungen: the assistant's name and the state of the local services ---
  const [assistantName, setAssistantName] = useState("One");
  useEffect(() => {
    let alive = true;
    void apiFetch("/osone/profile")
      .then((r) => (r.ok ? r.json() : null))
      .then((p: { assistant_name?: string } | null) => {
        if (alive && p?.assistant_name) setAssistantName(p.assistant_name);
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [apiFetch]);

  const saveAssistantName = useCallback(
    async (name: string) => {
      try {
        const r = await apiFetch("/osone/profile", { method: "PATCH", body: JSON.stringify({ assistant_name: name }) });
        if (!r.ok) return false;
        setAssistantName(name);
        return true;
      } catch {
        return false;
      }
    },
    [apiFetch],
  );

  const fetchSystemStatus = useCallback(async () => {
    try {
      const r = await apiFetch("/osone/system/status");
      return r.ok ? ((await r.json()) as SystemStatus) : null;
    } catch {
      return null;
    }
  }, [apiFetch]);

  /** Apps on this computer (mail, calendar, music, news, Spotify, browser). null when it cannot be reached. */
  const localApi = useCallback(
    async (method: string, path: string, body?: unknown): Promise<Record<string, unknown> | null> => {
      try {
        const r = await apiFetch(`/osone/local/${path}`, { method, body: body === undefined ? undefined : JSON.stringify(body) });
        return r.ok ? ((await r.json()) as Record<string, unknown>) : null;
      } catch {
        return null;
      }
    },
    [apiFetch],
  );

  /** Office (Euro-Office): /osone/office/<path>. null when it cannot be reached. */
  const officeApi = useCallback(
    async (method: string, path: string, body?: unknown): Promise<Record<string, unknown> | null> => {
      try {
        const r = await apiFetch(`/osone/office/${path}`, { method, body: body === undefined ? undefined : JSON.stringify(body) });
        return r.ok ? ((await r.json()) as Record<string, unknown>) : null;
      } catch {
        return null;
      }
    },
    [apiFetch],
  );

  /** A picture from /osone/local/<path> as an address the page can show (the request carries the login). */
  const localBlob = useCallback(
    async (path: string): Promise<string | null> => {
      try {
        const r = await apiFetch(`/osone/local/${path}`);
        return r.ok ? URL.createObjectURL(await r.blob()) : null;
      } catch {
        return null;
      }
    },
    [apiFetch],
  );

  const revokeCua = useCallback(async () => {
    // Also trigger local Electron kill switch if running inside Desktop app.
    try {
      const osone = (window as unknown as { osone?: { cua?: { revokeAll?: () => Promise<void> } } }).osone;
      await osone?.cua?.revokeAll?.();
    } catch {
      /* ignore */
    }
    await apiFetch("/osone/your-computer/revoke", { method: "POST" }).catch(() => undefined);
  }, [apiFetch]);

  const disconnect = useCallback(async () => {
    joinRun.current += 1; // stops a join that is still waiting for One
    await room.current?.disconnect();
    room.current = null;
    setState(INITIAL);
  }, []);

  // The microphone's signal strength, measured in the window from the microphone itself
  // (the room only reports a coarse value, and only while someone counts as speaking).
  const micMeter = useRef<{ id: string; ctx: AudioContext; analyser: AnalyserNode; data: Float32Array } | null>(null);
  const micLevel = (r: Room): number => {
    const track = r.localParticipant.getTrackPublication(Track.Source.Microphone)?.track?.mediaStreamTrack;
    if (!track || track.readyState !== "live" || !track.enabled || r.localParticipant.isMicrophoneEnabled === false) return 0;
    if (micMeter.current?.id !== track.id) {
      void micMeter.current?.ctx.close().catch(() => undefined);
      micMeter.current = null;
      try {
        const ctx = new AudioContext();
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 512;
        ctx.createMediaStreamSource(new MediaStream([track])).connect(analyser);
        micMeter.current = { id: track.id, ctx, analyser, data: new Float32Array(analyser.fftSize) };
      } catch {
        return r.localParticipant.audioLevel;
      }
    }
    const meter = micMeter.current;
    if (!meter) return r.localParticipant.audioLevel;
    meter.analyser.getFloatTimeDomainData(meter.data as never); // typed-array generics differ between TypeScript versions
    let sum = 0;
    for (const v of meter.data) sum += v * v;
    return Math.sqrt(sum / meter.data.length);
  };

  useEffect(() => {
    let frame = 0;
    const tick = () => {
      const r = room.current;
      if (r) {
        let agent = 0;
        r.remoteParticipants.forEach((p) => (agent = Math.max(agent, p.audioLevel)));
        levels.current = { agent, user: micLevel(r) };
      }
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(frame);
      void room.current?.disconnect();
    };
  }, []);

  /** How loud One is played in this window, 0 to 1. */
  const setVolume = useCallback((v: number) => {
    volumeNow.current = v;
    setVolumeState(v);
    keepVolume(v);
    room.current?.remoteParticipants.forEach((p) => p.audioTrackPublications.forEach((pub) => (pub.track as RemoteAudioTrack | undefined)?.setVolume(gainOf(v))));
  }, []);

  /** Turns the microphone on or off. Off means no audio leaves the app until it is switched on again. */
  const setMic = useCallback(async (on: boolean) => {
    micWanted.current = on;
    setMicOn(on);
    try {
      localStorage.setItem(MIC_KEY, on ? "1" : "0");
    } catch {
      /* storage unavailable */
    }
    try {
      await room.current?.localParticipant.setMicrophoneEnabled(on);
    } catch {
      /* not connected yet: applied on connect */
    }
  }, []);

  return {
    state,
    bus,
    levels,
    micOn,
    setMic,
    volume,
    setVolume,
    assistantName,
    saveAssistantName,
    fetchSystemStatus,
    localApi,
    localBlob,
    chat,
    clearChat,
    notice,
    officeApi,
    officeAsked,
    mail1,
    reminders,
    tabAsked,
    activity,
    online: serverOnline || windowOnline > 0,
    browserUrl,
    setBrowserUrl,
    connect,
    say,
    stopSpeaking,
    disconnect,
    dispatchAction,
    setSurface,
    respondApproval,
    undo,
    addMemory,
    changeMemory,
    requestForgetMemory,
    updateConnector,
    revokeCua,
  };
}
