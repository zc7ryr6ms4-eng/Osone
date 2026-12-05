import { useCallback, useEffect, useRef, useState } from "react";
import type { ChatLine } from "./components/Insight";
import {
  ConnectionState,
  type Participant,
  type RemoteParticipant,
  type RemoteTrack,
  Room,
  RoomEvent,
  Track,
} from "livekit-client";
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
import type { BrainPatch, SystemStatus } from "./components/SettingsPanel";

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

interface TokenResponse {
  engine: "drama3" | "live3";
  url: string;
  token: string;
  session_id?: string;
  brain_url?: string;
}

export function useOsone(config: OsoneConfig) {
  const [state, setState] = useState<OsoneState>(INITIAL);
  const [bus, setBus] = useState<OsoneBusState>(INITIAL_BUS);
  const room = useRef<Room | null>(null);
  const levels = useRef({ agent: 0, user: 0 });
  const engine = useRef<TokenResponse["engine"]>("drama3");
  const events = useRef<{ close: () => void } | null>(null);
  const switching = useRef(false);
  const connectRef = useRef<(name?: string) => Promise<void>>(async () => {});
  // Microphone switch: the choice is remembered and applied to every connection.
  const [micOn, setMicOn] = useState<boolean>(() => readMicChoice());
  const micWanted = useRef(micOn);
  // The conversation as text (Karten tab): spoken and typed lines, kept for this user in this app.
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
            else if (data.type === "office") setOfficeAsked((n) => n + 1);
            else if (data.type === "tab" && typeof (data as { tab?: unknown }).tab === "string") {
              const tab = (data as { tab: string }).tab;
              setTabAsked((t) => ({ tab, n: t.n + 1 }));
            } else if (data.type === "activity" && typeof (data as { text?: unknown }).text === "string") setActivity((data as { text: string }).text);
            else if (data.type === "notice" && typeof (data as { text?: unknown }).text === "string") setNotice((data as { text: string }).text);
            else if (data.type === "browser" && typeof data.url === "string" && /^https?:\/\//i.test(data.url)) setBrowserUrl(data.url);
            else if (data.type === "open_url" && typeof data.url === "string" && data.url.startsWith("https://connect.composio.dev/")) {
              window.open(data.url, "_blank", "noopener");
            }
          } catch {
            /* ignore malformed frames */
          }
        };
        ws.onopen = () => setBus((b) => ({ ...b, connected: true }));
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

  /** live3: Fish's client protocol takes text as a `user.message` on the `client-event` topic. */
  const sendFish = useCallback(async (text: string) => {
    const payload = new TextEncoder().encode(JSON.stringify({ type: "user.message", text }));
    await room.current?.localParticipant.publishData(payload, { reliable: true, topic: "client-event" });
  }, []);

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
    if (a["osone.handoff"] === "live3" && engine.current === "drama3" && !switching.current) {
      switching.current = true;
      void (async () => {
        await room.current?.disconnect();
        await connectRef.current();
        switching.current = false;
      })();
    }
  }, []);

  /** Which AI is answering right now: the local model or Claude online (as set in Einstellungen). */
  const whichAi = useCallback(async (): Promise<string | undefined> => {
    try {
      if (!localModel.current) {
        const st = await apiFetch("/osone/system/status");
        if (st.ok) localModel.current = String(((await st.json()) as { model?: { name?: string } }).model?.name ?? "");
      }
      const r = await apiFetch("/osone/brain");
      if (!r.ok) return undefined;
      const b = (await r.json()) as { provider: string; claude_model: string };
      return b.provider === "claude" ? `Claude online · ${b.claude_model}` : `Lokales Modell${localModel.current ? ` · ${localModel.current}` : ""}`;
    } catch {
      return undefined;
    }
  }, [apiFetch]);

  const connect = useCallback(
    async (name?: string) => {
      setState((s) => ({ ...s, connection: "connecting", error: undefined }));
      try {
        const resp = await apiFetch("/osone/token", {
          method: "POST",
          body: JSON.stringify({ name }),
        });
        if (!resp.ok) throw new Error((await resp.json().catch(() => ({}))).detail ?? `token ${resp.status}`);
        const t = (await resp.json()) as TokenResponse;
        const { url, token } = t;
        engine.current = t.engine ?? "drama3";
        events.current?.close();
        events.current = null;

        const r = new Room({ adaptiveStream: true, dynacast: true });
        room.current = r;
        r.on(RoomEvent.ParticipantAttributesChanged, (_changed, p) => {
          if (p !== r.localParticipant) readAgent(p);
        });
        r.on(RoomEvent.ParticipantConnected, (p: RemoteParticipant) => readAgent(p));
        r.on(RoomEvent.TrackSubscribed, (track: RemoteTrack) => {
          if (track.kind === Track.Kind.Audio) document.body.appendChild(track.attach());
        });
        r.on(RoomEvent.ConnectionStateChanged, (cs) => {
          if (cs === ConnectionState.Disconnected && !switching.current) setState((s) => ({ ...s, connection: "idle" }));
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
        if (engine.current === "live3") {
          setState((s) => ({ ...s, phase: "active" }));
          if (t.brain_url && t.session_id) {
            const pollUrl = `${t.brain_url}/osone/sessions/${t.session_id}/poll`;
            const headers = config.clientToken ? { Authorization: `Bearer ${config.clientToken}` } : undefined;
            const timer = window.setInterval(async () => {
              try {
                const res = await fetch(pollUrl, { headers });
                if (!res.ok) return;
                const data = (await res.json()) as { chips: string[]; events: { type: string; [k: string]: unknown }[] };
                setState((s) => ({ ...s, chips: data.chips }));
                for (const ev of data.events) {
                  if (ev.type === "work") setState((s) => ({ ...s, work: ev.items as WorkItem[] }));
                  else if (ev.type === "phase") setState((s) => ({ ...s, phase: ev.phase as Phase }));
                  else if (ev.type === "narrate") void sendFish(ev.text as string);
                }
              } catch {
                /* transient */
              }
            }, 1000);
            events.current = { close: () => window.clearInterval(timer) };
          }
        }
        setState((s) => ({ ...s, connection: "connected" }));
      } catch (err) {
        setState((s) => ({ ...s, connection: "error", error: err instanceof Error ? err.message : String(err) }));
      }
    },
    [apiFetch, config.clientToken, readAgent, sendFish],
  );
  connectRef.current = connect;

  /** A tapped say-chip is sent as if spoken (and also checked by orchestrator pills). */
  const say = useCallback(
    async (phrase: string) => {
      setState((s) => ({ ...s, userLine: phrase }));
      addChat("user", phrase);
      if (room.current?.state === ConnectionState.Connected) {
        if (engine.current === "live3") await sendFish(phrase);
        else await room.current.localParticipant.sendText(phrase, { topic: "lk.chat" });
      } else {
        // Voice off: route straight through orchestrator pill matcher so buttons always work!
        await apiFetch("/osone/actions", { method: "POST", body: JSON.stringify({ phrase, source: "tap" }) }).catch(() => undefined);
      }
    },
    [apiFetch, sendFish, addChat],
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

  const connectConnector = useCallback(
    async (slug: string): Promise<{ ok: boolean; redirect_url?: string; message?: string }> => {
      try {
        const res = await apiFetch(`/osone/connectors/${slug}/connect`, { method: "POST" });
        return (await res.json()) as { ok: boolean; redirect_url?: string; message?: string };
      } catch {
        return { ok: false, message: "Orchestrator unreachable" };
      }
    },
    [apiFetch],
  );

  const updateVoice = useCallback(
    async (patch: { voiceKey?: string; speed?: number; temperature?: number; styleNote?: string }) => {
      setBus((b) => ({ ...b, voice: { ...b.voice, ...patch } }));
      await apiFetch("/osone/voices", { method: "PATCH", body: JSON.stringify(patch) }).catch(() => undefined);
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

  const saveBrain = useCallback(
    async (patch: BrainPatch) => {
      try {
        const r = await apiFetch("/osone/brain", { method: "PATCH", body: JSON.stringify(patch) });
        return r.ok;
      } catch {
        return false;
      }
    },
    [apiFetch],
  );

  const testBrain = useCallback(async () => {
    try {
      const r = await apiFetch("/osone/brain/test", { method: "POST" });
      return r.ok ? ((await r.json()) as { ok: boolean; message: string }) : null;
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

  /** „Text sprechen" with the user's own voice service: the WAV file as an address the page can play, or
   *  the reason it could not be made. The request can be cancelled through `signal`. */
  const localSpeak = useCallback(
    async (text: string, signal?: AbortSignal): Promise<{ url?: string; message?: string; cancelled?: boolean }> => {
      try {
        const r = await apiFetch("/osone/local/local-voice/speak", { method: "POST", body: JSON.stringify({ text }), signal });
        if (!r.ok) {
          const detail = ((await r.json().catch(() => null)) as { detail?: unknown } | null)?.detail;
          return { message: typeof detail === "string" ? detail : "Die lokale Stimme konnte den Text nicht sprechen." };
        }
        const blob = await r.blob(); // the WAV file as binary data, never read as text
        if (!blob.type.startsWith("audio/")) return { message: "Die lokale Stimme hat keine Audiodatei geliefert." };
        return { url: URL.createObjectURL(blob) };
      } catch (err) {
        if ((err as Error)?.name === "AbortError") return { cancelled: true };
        return { message: "OSone antwortet gerade nicht." };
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

  const fetchVncSession = useCallback(async () => {
    const res = await apiFetch("/osone/her-computer/vnc-session", { method: "POST" });
    if (!res.ok) throw new Error(`VNC session failed (${res.status})`);
    return (await res.json()) as { wsPath: string; password: string; readOnlyDefault: boolean; resolution: string };
  }, [apiFetch]);

  const disconnect = useCallback(async () => {
    events.current?.close();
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
    assistantName,
    saveAssistantName,
    fetchSystemStatus,
    saveBrain,
    testBrain,
    localApi,
    localBlob,
    localSpeak,
    chat,
    clearChat,
    notice,
    officeApi,
    officeAsked,
    tabAsked,
    activity,
    online: serverOnline || windowOnline > 0,
    browserUrl,
    setBrowserUrl,
    connect,
    say,
    disconnect,
    dispatchAction,
    setSurface,
    respondApproval,
    undo,
    addMemory,
    changeMemory,
    requestForgetMemory,
    updateConnector,
    connectConnector,
    updateVoice,
    revokeCua,
    fetchVncSession,
  };
}
