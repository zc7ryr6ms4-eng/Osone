/** Shared types of the window: its pages, the state bus, questions, memory and computers. */

export type Phase =
  | "preflight"
  | "operator_welcome"
  | "operator_q1"
  | "operator_q1_hesitance"
  | "operator_q2"
  | "operator_q3"
  | "initiating"
  | "one_first_meeting"
  | "active"
  | "asleep";

export type AgentState = "initializing" | "idle" | "listening" | "thinking" | "speaking";

export type ActiveSurface =
  | "conversation"
  | "home"
  | "inbox_cascade"
  | "your_computer"
  | "her_computer"
  | "swarm"
  | "made_just_now"
  | "connectors"
  | "memory";

export type Surface = "startup" | "preflight" | "boot" | "setup" | "waking" | "naming" | ActiveSurface;

export interface PendingAction {
  id: string;
  source: string;
  title: string;
  summaryLines: string[];
  stakes: "forget" | "computer";
  options: { phrase: string; choice: string }[];
  createdAt?: number;
}

export interface RememberedShimmer {
  id: string;
  category: string;
  summary: string;
  at: number;
}

export type MemoryCategory = "people" | "places" | "things_you_love" | "things_that_hurt" | "promises";

export interface MemoryItem {
  id: string;
  category: MemoryCategory;
  summary: string;
  detail: string;
  source: string;
  created_at: number;
}

export interface InboxItem {
  id: string;
  number: number;
  sender: string;
  subject: string;
  snippet: string;
  received_at: string;
  keeper_score: number;
  is_vip: boolean;
  category: string;
  status: string;
}

export interface ActivityItem {
  id: string;
  source: string;
  title: string;
  detail: string;
  status: string;
  created_at: number;
}

export interface CuaManifest {
  version: string;
  mode: string;
  allowedApps: string[];
  allowedPaths: string[];
  blockedApps: string[];
  telemetryEnabled: boolean;
}

export interface CuaState {
  connected: boolean;
  status: string;
  manifest: CuaManifest;
  recentActivity: ActivityItem[];
}

export interface OsoneBusState {
  connected: boolean;
  activeSurface: ActiveSurface;
  pendingAction: PendingAction | null;
  rememberedShimmer: RememberedShimmer | null;
  /** Why the memory cannot be read now (the keyring is locked); empty when it can. */
  memoryLocked?: string;
  memories: MemoryItem[];
  inbox: InboxItem[];
  cua: CuaState;
}

export interface OsoneState {
  connection: "idle" | "connecting" | "connected" | "error";
  error?: string;
  phase: Phase;
  agentState: AgentState;
  chips: string[];
  agentLine: string;
  userLine: string;
}

export interface OsoneConfig {
  orchestratorUrl: string;
  clientToken?: string;
  /** App version, e.g. "0.2.0" (shown in the interface). */
  version?: string;
}
