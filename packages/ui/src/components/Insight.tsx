import { sound } from "../sound";
import { PageHead } from "./PageHead";
import { type FormEvent, useEffect, useMemo, useRef, useState } from "react";
import type { MemoryCategory, MemoryItem } from "../types";
import type { SystemStatus } from "./SettingsPanel";

/** One line of the conversation, spoken or typed. `ki` says which AI answered. */
export interface ChatLine {
  id: string;
  who: "user" | "one";
  text: string;
  at: number;
  ki?: string;
}

const clock = new Intl.DateTimeFormat("de-DE", { hour: "2-digit", minute: "2-digit" });

const SAMPLE_CHAT: ChatLine[] = [
  { id: "1", who: "user", text: "Guten Abend, One. Was steht morgen an?", at: Date.UTC(2026, 11, 2, 21, 4) },
  { id: "2", who: "one", text: "Guten Abend. Morgen um halb zehn hast du den Zahnarzt in Bergheim, sonst ist der Tag frei.", at: Date.UTC(2026, 11, 2, 21, 4), ki: "Lokales Modell · qwen3.5:4b" },
  { id: "3", who: "user", text: "Lies mir die Nachrichten vor.", at: Date.UTC(2026, 11, 2, 21, 6) },
  { id: "4", who: "one", text: "Darf ich dafür online zu n-tv.de gehen?", at: Date.UTC(2026, 11, 2, 21, 6), ki: "Lokales Modell · qwen3.5:4b" },
];

/**
 * "Dein Chat": the conversation as text. Everything said or typed, with the AI that answered
 * (the model on this computer), and a field to write instead of speaking.
 */
export function ChatSurface({
  lines,
  assistantName,
  onSend,
  onClear,
  onBack,
  preview = false,
}: {
  lines: ChatLine[];
  assistantName: string;
  onSend: (text: string) => void;
  onClear: () => void;
  onBack: () => void;
  preview?: boolean;
}) {
  const shown = preview ? SAMPLE_CHAT : lines;
  const [draft, setDraft] = useState("");
  const list = useRef<HTMLDivElement | null>(null);

  // Keep the newest line in view by scrolling the list itself (never the window around it).
  useEffect(() => {
    if (list.current) list.current.scrollTop = list.current.scrollHeight;
  }, [shown.length]);

  const send = (e: FormEvent) => {
    e.preventDefault();
    const text = draft.trim();
    if (!text) return;
    onSend(text);
    setDraft("");
  };

  return (
    <div className="osone-sheet osone-chat">
      <PageHead title="Dein Chat" sub={`Euer Gespräch zum Mitlesen. Du kannst ${assistantName} hier auch schreiben.`}>
        <button type="button" className="osone-pill" onClick={onClear}>
          Verlauf leeren
        </button>
        <button type="button" className="osone-pill" onClick={onBack}>
          Zurück zum Gespräch
        </button>
      </PageHead>

      <div className="osone-chat-lines osone-scroll" ref={list}>
        {shown.length === 0 && <p className="osone-chat-empty">Noch nichts gesagt. Sprich mit {assistantName} oder schreib unten.</p>}
        {shown.map((line) => (
          <div key={line.id} className={`osone-chat-line ${line.who}`}>
            <small>
              {line.who === "user" ? "Du" : assistantName}
              {line.ki ? ` · ${line.ki}` : ""} · {clock.format(new Date(line.at))}
            </small>
            <p>{line.text}</p>
          </div>
        ))}
      </div>

      <form className="osone-chat-form" onSubmit={send}>
        <input placeholder={`Nachricht an ${assistantName} schreiben …`} value={draft} onChange={(e) => setDraft(e.target.value)} />
        <button type="submit" className="osone-pill">
          Senden
        </button>
      </form>
    </div>
  );
}

// --------------------------------------------------------------------------- memory graph (Schwarm)

const CATEGORY_LABELS: Record<MemoryCategory, string> = {
  people: "Menschen",
  places: "Orte",
  things_you_love: "Was du liebst",
  things_that_hurt: "Was wehtut",
  promises: "Versprechen",
};

const STOP = new Set(
  ("aber alle allem allen aller alles also andere anderen auch beim bereits bevor bist dabei damit dann dass dein deine deinem deinen " +
    "deiner denn dessen diese diesem diesen dieser dieses doch dort durch eine einem einen einer eines etwas euch falls fast ganz gegen " +
    "geht gerne gibt habe haben hast hatte hier ihre ihrem ihren ihrer immer jede jedem jeden jeder jetzt kann kein keine können mehr " +
    "meine meinem meinen meiner mich nach nicht noch oder ohne schon sehr sein seine seinem seinen seiner seit sich sind soll sonst über " +
    "unter viel vom wann warum weil wenn werden wieder will wird wurde zwischen liebsten lieber gern mag").split(" "),
);

/** The graph in OSone's own colours: paper white and warm tones on the coral ground. */
const GRAPH_COLOURS = {
  core: "#fffdf9",
  model: "#ffe0a3",
  category: "#e06a4c",
  memory: "rgba(255, 253, 249, 0.86)",
  word: "rgba(255, 253, 249, 0.48)",
} as const;

interface GraphNode {
  id: string;
  label: string;
  kind: "core" | "model" | "category" | "memory" | "word";
  text?: string;
  x: number;
  y: number;
  vx: number;
  vy: number;
  weight: number;
}
interface GraphLink { a: number; b: number }

function buildGraph(memories: MemoryItem[], assistantName: string, status: SystemStatus | null): { nodes: GraphNode[]; links: GraphLink[] } {
  const nodes: GraphNode[] = [];
  const links: GraphLink[] = [];
  const index = new Map<string, number>();
  const add = (id: string, label: string, kind: GraphNode["kind"], text?: string) => {
    if (!index.has(id)) {
      const angle = nodes.length * 2.399963; // golden angle: a calm, even start
      const r = 30 + 14 * Math.sqrt(nodes.length);
      index.set(id, nodes.length);
      nodes.push({ id, label, kind, text, x: Math.cos(angle) * r, y: Math.sin(angle) * r, vx: 0, vy: 0, weight: 0 });
    }
    return index.get(id) as number;
  };
  const link = (a: number, b: number) => {
    links.push({ a, b });
    nodes[a].weight += 1;
    nodes[b].weight += 1;
  };

  const core = add("core", assistantName, "core");
  if (status) {
    const local = add("model:local", `Lokales Modell · ${status.model.name}`, "model", "Antwortet auf diesem Rechner.");
    link(core, local);
  }
  const words = new Map<string, number[]>();
  for (const m of memories) {
    const cat = add(`cat:${m.category}`, CATEGORY_LABELS[m.category] ?? m.category, "category");
    if (nodes[cat].weight === 0) link(core, cat);
    const short = m.summary.length > 46 ? `${m.summary.slice(0, 44)}…` : m.summary;
    const node = add(`mem:${m.id}`, short, "memory", [m.summary, m.detail].filter(Boolean).join(" — "));
    link(cat, node);
    const seen = new Set<string>();
    for (const raw of `${m.summary} ${m.detail}`.toLowerCase().split(/[^a-zäöüß]+/)) {
      if (raw.length < 4 || STOP.has(raw) || seen.has(raw)) continue;
      seen.add(raw);
      words.set(raw, [...(words.get(raw) ?? []), node]);
    }
  }
  // A word that occurs in two or more memories ties them together.
  const shared = [...words.entries()].filter(([, owners]) => owners.length >= 2).sort((a, b) => b[1].length - a[1].length).slice(0, 40);
  for (const [word, owners] of shared) {
    const w = add(`word:${word}`, word, "word");
    for (const owner of owners) link(w, owner);
  }
  return { nodes, links };
}

const SAMPLE_MEMORIES: MemoryItem[] = [
  ["people", "Anna ist die Schwester, sie wohnt in Köln.", "Geburtstag am 4. Dezember."],
  ["people", "Jürgen ist ein Kollege und mag Jazz.", ""],
  ["places", "Bergheim ist das Zuhause.", "Spaziergänge an der Erft."],
  ["places", "Köln für Konzerte und den Dom.", ""],
  ["things_you_love", "Musik hören mit Spotify, am liebsten Jazz.", ""],
  ["things_you_love", "Fotografieren, Bilder liegen auf dem Laufwerk Volume.", ""],
  ["things_you_love", "Konzerte in kleinen Clubs.", ""],
  ["promises", "Anna zum Geburtstag anrufen.", ""],
  ["promises", "Bilder vom Sommer sortieren.", ""],
  ["things_that_hurt", "Zu wenig Zeit für Musik.", ""],
].map(([category, summary, detail], i) => ({ id: `s${i}`, category: category as MemoryCategory, summary, detail, source: "voice", created_at: 0 }));

/**
 * Schwarm tab: what One knows, drawn as a graph in the manner of a notes program's graph view.
 * Nodes are One, the language models, the memory categories, every memory, and words that tie
 * memories together; a node's size is its weight (how many connections it has).
 */
export function MemoryGraph({
  memories,
  assistantName,
  loadStatus,
  onBack,
  preview = false,
}: {
  memories: MemoryItem[];
  assistantName: string;
  loadStatus: () => Promise<SystemStatus | null>;
  onBack: () => void;
  preview?: boolean;
}) {
  const canvas = useRef<HTMLCanvasElement | null>(null);
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [picked, setPicked] = useState<GraphNode | null>(null);
  const source = preview ? SAMPLE_MEMORIES : memories;
  const graph = useMemo(() => buildGraph(source, assistantName, status), [source, assistantName, status]);

  useEffect(() => {
    if (!preview) void loadStatus().then(setStatus);
  }, [loadStatus, preview]);

  useEffect(() => {
    const el = canvas.current;
    const ctx = el?.getContext("2d");
    if (!el || !ctx) return;
    const { nodes, links } = graph;
    const neighbours = nodes.map(() => new Set<number>());
    for (const l of links) {
      neighbours[l.a].add(l.b);
      neighbours[l.b].add(l.a);
    }
    const radius = (n: GraphNode) => (n.kind === "core" ? 13 : 3.5 + 2.1 * Math.sqrt(n.weight));
    let hover = -1;
    let drag = -1;
    let frame = 0;
    let energy = 1;
    let heard = -1;
    let width = 0;
    let height = 0;
    const view = { x: 0, y: 0, k: 1 };

    const resize = () => {
      const ratio = window.devicePixelRatio || 1;
      width = el.clientWidth;
      height = el.clientHeight;
      el.width = Math.round(width * ratio);
      el.height = Math.round(height * ratio);
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    };
    resize();
    window.addEventListener("resize", resize);

    const toWorld = (px: number, py: number) => ({ x: (px - width / 2 - view.x) / view.k, y: (py - height / 2 - view.y) / view.k });
    const at = (px: number, py: number) => {
      const p = toWorld(px, py);
      let best = -1;
      let bestD = Infinity;
      nodes.forEach((n, i) => {
        const d = Math.hypot(n.x - p.x, n.y - p.y);
        if (d < radius(n) + 6 / view.k && d < bestD) {
          best = i;
          bestD = d;
        }
      });
      return best;
    };

    const step = () => {
      for (let i = 0; i < nodes.length; i++) {
        const a = nodes[i];
        for (let j = i + 1; j < nodes.length; j++) {
          const b = nodes[j];
          let dx = a.x - b.x;
          let dy = a.y - b.y;
          let d2 = dx * dx + dy * dy;
          if (d2 < 0.01) {
            dx = Math.random() - 0.5;
            dy = Math.random() - 0.5;
            d2 = 1;
          }
          const f = Math.min(900 / d2, 4);
          const d = Math.sqrt(d2);
          a.vx += (dx / d) * f;
          a.vy += (dy / d) * f;
          b.vx -= (dx / d) * f;
          b.vy -= (dy / d) * f;
        }
      }
      for (const l of links) {
        const a = nodes[l.a];
        const b = nodes[l.b];
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const d = Math.hypot(dx, dy) || 1;
        const f = (d - 62) * 0.012;
        a.vx += (dx / d) * f;
        a.vy += (dy / d) * f;
        b.vx -= (dx / d) * f;
        b.vy -= (dy / d) * f;
      }
      energy = 0;
      nodes.forEach((n, i) => {
        n.vx -= n.x * 0.0022;
        n.vy -= n.y * 0.0022;
        n.vx *= 0.86;
        n.vy *= 0.86;
        if (i === drag) return;
        n.x += n.vx;
        n.y += n.vy;
        energy += Math.abs(n.vx) + Math.abs(n.vy);
      });
    };

    const draw = () => {
      ctx.clearRect(0, 0, width, height);
      ctx.save();
      ctx.translate(width / 2 + view.x, height / 2 + view.y);
      ctx.scale(view.k, view.k);
      const lit = (i: number) => hover < 0 || i === hover || neighbours[hover].has(i);
      for (const l of links) {
        const on = hover >= 0 && (l.a === hover || l.b === hover);
        ctx.strokeStyle = on ? "rgba(255, 253, 249, 0.95)" : hover >= 0 ? "rgba(255, 253, 249, 0.1)" : "rgba(255, 253, 249, 0.3)";
        ctx.lineWidth = (on ? 1.4 : 0.8) / view.k;
        ctx.beginPath();
        ctx.moveTo(nodes[l.a].x, nodes[l.a].y);
        ctx.lineTo(nodes[l.b].x, nodes[l.b].y);
        ctx.stroke();
      }
      nodes.forEach((n, i) => {
        const on = lit(i);
        const colour = GRAPH_COLOURS[n.kind];
        ctx.globalAlpha = on ? 1 : 0.2;
        ctx.fillStyle = colour;
        ctx.beginPath();
        ctx.arc(n.x, n.y, radius(n), 0, Math.PI * 2);
        ctx.fill();
        if (i === hover || n.kind === "category") {
          // a paper ring: around the dark area nodes always, around the node under the pointer
          ctx.strokeStyle = "#fffdf9";
          ctx.lineWidth = (i === hover ? 2.4 : 1.2) / view.k;
          ctx.stroke();
        }
        const named = i === hover || (hover >= 0 && neighbours[hover].has(i)) || n.kind !== "memory" || view.k > 1.5;
        if (named && on) {
          ctx.fillStyle = i === hover ? "#ffffff" : "rgba(255, 253, 249, 0.86)";
          ctx.font = `${(n.kind === "core" ? 14 : 11.5) / Math.max(view.k, 0.75)}px system-ui, sans-serif`;
          ctx.textAlign = "center";
          ctx.fillText(n.label, n.x, n.y + radius(n) + 13 / Math.max(view.k, 0.75));
        }
      });
      ctx.globalAlpha = 1;
      ctx.restore();
    };

    // The point that moves most gives the next note; the one just heard lets another go first (3.1.0).
    const sing = () => {
      let most = -1;
      let speed = 0.45;
      nodes.forEach((n, i) => {
        const v = Math.hypot(n.vx, n.vy);
        if (i === heard || v <= speed) return;
        most = i;
        speed = v;
      });
      if (most < 0) return;
      heard = most;
      // Another page may lie over the graph while it still settles: what is not seen is not heard.
      const r = el.getBoundingClientRect();
      if (document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2) !== el) return;
      sound.swarm(nodes.length > 1 ? most / (nodes.length - 1) : 0.5, speed, (nodes[most].x * view.k * 2) / Math.max(1, width));
    };

    const loop = () => {
      if (energy > 0.05 || drag >= 0) {
        step();
        sing();
      }
      draw();
      frame = requestAnimationFrame(loop);
    };
    for (let i = 0; i < 24; i++) step(); // the rest unfolds before the eye, and can be heard
    energy = 1;
    frame = requestAnimationFrame(loop);

    let pan: { x: number; y: number } | null = null;
    const pos = (e: PointerEvent | WheelEvent) => {
      const r = el.getBoundingClientRect();
      return { x: e.clientX - r.left, y: e.clientY - r.top };
    };
    const down = (e: PointerEvent) => {
      const p = pos(e);
      drag = at(p.x, p.y);
      if (drag < 0) pan = { x: e.clientX - view.x, y: e.clientY - view.y };
      else setPicked(nodes[drag]);
      el.setPointerCapture(e.pointerId);
    };
    const move = (e: PointerEvent) => {
      const p = pos(e);
      if (drag >= 0) {
        const w = toWorld(p.x, p.y);
        sound.swarm(drag / Math.max(1, nodes.length - 1), Math.hypot(w.x - nodes[drag].x, w.y - nodes[drag].y) / 2, (w.x * view.k * 2) / Math.max(1, width));
        nodes[drag].x = w.x;
        nodes[drag].y = w.y;
        nodes[drag].vx = 0;
        nodes[drag].vy = 0;
        energy = 1;
      } else if (pan) {
        sound.swarm(0.5 - (e.clientY - pan.y) / Math.max(1, height), Math.hypot(e.clientX - pan.x - view.x, e.clientY - pan.y - view.y) / 5, (e.clientX - pan.x) / Math.max(1, width));
        view.x = e.clientX - pan.x;
        view.y = e.clientY - pan.y;
      } else {
        hover = at(p.x, p.y);
        el.style.cursor = hover >= 0 ? "pointer" : "grab";
      }
    };
    const up = () => {
      drag = -1;
      pan = null;
    };
    const wheel = (e: WheelEvent) => {
      e.preventDefault();
      view.k = Math.min(4, Math.max(0.35, view.k * (e.deltaY < 0 ? 1.1 : 0.9)));
      sound.swarm((view.k - 0.35) / 3.65, 2);
    };
    el.addEventListener("pointerdown", down);
    el.addEventListener("pointermove", move);
    el.addEventListener("pointerup", up);
    el.addEventListener("pointerleave", () => (hover = -1));
    el.addEventListener("wheel", wheel, { passive: false });
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", resize);
      el.removeEventListener("pointerdown", down);
      el.removeEventListener("pointermove", move);
      el.removeEventListener("pointerup", up);
      el.removeEventListener("wheel", wheel);
    };
  }, [graph]);

  return (
    <div className="osone-sheet osone-dusk osone-graph">
      <canvas ref={canvas} />
      <header>
        <div>
          <strong>Schwarm</strong>
          <span>
            {source.length} Erinnerungen · {graph.nodes.length} Knoten · {graph.links.length} Verbindungen
          </span>
        </div>
        <button type="button" onClick={onBack}>
          Zurück zum Gespräch
        </button>
      </header>
      <aside>
        <div className="osone-graph-legend">
          <i style={{ background: GRAPH_COLOURS.core }} /> {assistantName}
          <i style={{ background: GRAPH_COLOURS.model }} /> KI-Modell
          <i style={{ background: GRAPH_COLOURS.category }} /> Bereich
          <i style={{ background: GRAPH_COLOURS.memory }} /> Erinnerung
          <i style={{ background: GRAPH_COLOURS.word }} /> gemeinsames Wort
        </div>
        {picked ? (
          <p>
            <b>{picked.label}</b>
            {picked.text ? ` — ${picked.text}` : ""} · Gewicht {picked.weight}
          </p>
        ) : (
          <p>
            Die Größe eines Knotens ist sein Gewicht: die Zahl seiner Verbindungen. Ziehen verschiebt, das Mausrad zoomt, ein Klick zeigt
            den Inhalt. Neue Einträge im Gedächtnis erscheinen hier sofort.
          </p>
        )}
        <small>
          Gezeigt wird Ones Gedächtnis und seine Verknüpfungen. Die inneren Gewichte des Sprachmodells sind Milliarden Zahlen ohne lesbare
          Bedeutung und lassen sich so nicht darstellen.
        </small>
      </aside>
    </div>
  );
}
