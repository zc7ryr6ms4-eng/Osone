import { type CSSProperties, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { sound } from "../sound";
import { arc } from "./VolumeDial";
import { type Horizon, hillAt, mix, WAVES_HEIGHT, type WaveTab } from "./Horizon";

/** Zero, the place where a dial rests: straight up. */
const ZERO = 270;
const MIDDLE = 69;
const OPEN_AFTER = 420; // ms: wheel and keys open a page only when the dial stands still
const still = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** The lower edge of the snow that lies on the hill, from right to left: uneven, as snow lies. */
function snowUnder(W: number): string {
  let path = "";
  for (let x = Math.ceil(W / 8) * 8 + 8; x >= 0; x -= 8) path += `L${x} ${(hillAt(x, W) + 6 + 2.6 * Math.sin(x / 31) + 1.8 * Math.sin(x / 13 + 1)).toFixed(1)}`;
  return path;
}

interface Place { x: number; y: number; left: boolean; angle: number }

/** Names left of the dial run upwards, right of it downwards: turning to the right goes through them in their order. */
function placesFor(count: number, cx: number, d: number, gap: number): Place[] {
  const nLeft = Math.floor(count / 2);
  return Array.from({ length: count }, (_, i) => {
    const left = i < nLeft;
    const inColumn = left ? nLeft : count - nLeft;
    const step = (left ? i : i - nLeft) - (inColumn - 1) / 2;
    const y = (left ? -1 : 1) * step * (inColumn > 2 ? 34 : 38);
    const a = (y / (d * 0.62)) * 50;
    return { x: cx + (left ? -gap : gap), y: MIDDLE + y, left, angle: left ? 180 - a : 360 + a };
  });
}

function Dial({ tabs, places, cx, d, number, onRest }: { tabs: WaveTab[]; places: Place[]; cx: number; d: number; number: number; onRest: () => void }) {
  const face = useRef<HTMLDivElement>(null);
  const line = useRef<SVGPathElement>(null);
  const shine = useRef<SVGPathElement>(null);
  // The places the dial clicks into: the names, and zero between left and right. The microphone is a switch, not a page.
  const stops = useMemo(() => {
    const named = tabs.map((t, i) => ({ angle: places[i]?.angle ?? ZERO, tab: i })).filter((s) => tabs[s.tab]?.switchOn === undefined);
    return [...named, { angle: ZERO, tab: -1 }].sort((a, b) => a.angle - b.angle);
  }, [tabs, places]);
  const zero = stops.findIndex((s) => s.tab < 0);
  const active = tabs.findIndex((t) => t.active);
  const home = active < 0 ? zero : Math.max(0, stops.findIndex((s) => s.tab === active));
  const [aim, setAim] = useState<number | null>(null);
  const move = useRef({ v: ZERO, speed: 0, to: ZERO, last: -1, frame: 0, at: 0, held: false, lit: false, stops });
  move.current.stops = stops;
  const drag = useRef<{ angle: number; raw: number } | null>(null);
  const timer = useRef(0);
  const wheelAt = useRef(0);

  const near = (deg: number) => {
    const list = move.current.stops;
    return list.reduce((best, s, i) => (Math.abs(s.angle - deg) < Math.abs((list[best]?.angle ?? 0) - deg) ? i : best), 0);
  };

  /** Writes the angle into the drawing. No React render while the dial turns. */
  const draw = () => {
    const m = move.current;
    if (!face.current) return;
    face.current.style.setProperty("--turn", `${m.v + 90}deg`);
    const from = Math.min(ZERO, m.v);
    const to = Math.max(ZERO, m.v);
    const on = (m.lit || m.held) && to - from > 0.6;
    line.current?.setAttribute("d", on ? arc(from, to, 74) : "");
    shine.current?.setAttribute("d", on ? arc(from, to, 73.4) : "");
    face.current.dataset.zero = String(Math.abs(m.v - ZERO) < 8);
    const n = near(m.v);
    if (n !== m.last) {
      if (m.last >= 0) sound.detent(n / m.stops.length, m.held || m.lit ? 1 : 0.35);
      m.last = n;
    }
  };

  const run = useCallback(() => {
    const m = move.current;
    if (m.frame) return;
    m.at = performance.now();
    const step = (t: number) => {
      const dt = Math.min(0.04, Math.max(0.001, (t - m.at) / 1000));
      m.at = t;
      for (let i = 0; i < 4; i++) {
        m.speed += ((m.to - m.v) * 150 - m.speed * 2 * Math.sqrt(150) * 0.62) * (dt / 4);
        m.v += m.speed * (dt / 4);
      }
      const rest = Math.abs(m.to - m.v) < 0.05 && Math.abs(m.speed) < 0.5;
      if (rest || still()) {
        m.v = m.to;
        m.speed = 0;
      }
      draw();
      m.frame = rest || still() ? 0 : requestAnimationFrame(step);
    };
    m.frame = requestAnimationFrame(step);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(
    () => () => {
      cancelAnimationFrame(move.current.frame);
      move.current.frame = 0;
      window.clearTimeout(timer.current);
    },
    [],
  );

  const shown = aim ?? home;
  const target = stops[shown]?.angle ?? ZERO;
  useEffect(() => {
    const m = move.current;
    m.lit = active >= 0 || aim !== null;
    if (!m.held) m.to = target;
    if (m.last < 0) {
      m.v = target; // the first look: already there
      m.last = near(target);
    }
    draw();
    run();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [target, active, aim, run]);

  const open = (n: number) => {
    window.clearTimeout(timer.current);
    setAim(null);
    const stop = stops[n];
    move.current.to = stops[home]?.angle ?? ZERO; // a program (Spotify, Messages) opens beside OSone: back to where it was
    run();
    if (!stop || n === home) return;
    sound.click("tab");
    if (stop.tab >= 0) tabs[stop.tab]?.onSelect();
    else onRest();
  };

  const nudge = (by: number) => {
    const limit = (n: number) => Math.max(0, Math.min(stops.length - 1, n));
    let n = limit(shown + by);
    // Zero is "Reden". On the dial that holds "Reden" it would lead back to where one comes from: go on to the next name.
    if (n === zero && active >= 0 && tabs.some((t) => t.key === "reden")) n = limit(n + by);
    if (n === shown) return;
    setAim(n);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => open(n), OPEN_AFTER);
  };
  const nudgeNow = useRef(nudge);
  nudgeNow.current = nudge;

  // React listens to the wheel passively; turning the dial must not scroll what lies below.
  useEffect(() => {
    const el = face.current;
    if (!el) return;
    const wheel = (e: WheelEvent) => {
      e.preventDefault();
      if (e.timeStamp - wheelAt.current < 70 || e.deltaY === 0) return;
      wheelAt.current = e.timeStamp;
      nudgeNow.current(e.deltaY < 0 ? 1 : -1);
    };
    el.addEventListener("wheel", wheel, { passive: false });
    return () => el.removeEventListener("wheel", wheel);
  }, []);

  const angleOf = (e: { clientX: number; clientY: number }) => {
    const r = face.current!.getBoundingClientRect();
    return (Math.atan2(e.clientY - r.top - r.height / 2, e.clientX - r.left - r.width / 2) * 180) / Math.PI;
  };
  const drop = () => {
    if (!drag.current) return;
    const n = near(drag.current.raw);
    drag.current = null;
    move.current.held = false;
    open(n);
  };
  const first = stops[0]?.angle ?? ZERO;
  const last = stops[stops.length - 1]?.angle ?? ZERO;
  const said = stops[shown];

  return (
    <div
      ref={face}
      className="osone-dial-face osone-menu-dial"
      data-lit={active >= 0}
      data-dial={number}
      role="slider"
      tabIndex={0}
      aria-label={`Menü, Schalter ${number}`}
      aria-valuemin={0}
      aria-valuemax={stops.length - 1}
      aria-valuenow={shown}
      aria-valuetext={said && said.tab >= 0 ? tabs[said.tab]?.label : "Null"}
      style={{ "--d": `${d}px`, left: cx - d / 2, top: MIDDLE - d / 2, width: d, height: d } as CSSProperties}
      onPointerDown={(e) => {
        if (e.button !== 0) return;
        e.currentTarget.setPointerCapture(e.pointerId);
        window.clearTimeout(timer.current);
        setAim(null);
        drag.current = { angle: angleOf(e), raw: move.current.v };
        move.current.held = true;
      }}
      onPointerMove={(e) => {
        if (!drag.current) return;
        const angle = angleOf(e);
        const by = ((angle - drag.current.angle + 540) % 360) - 180;
        const raw = Math.max(first - 9, Math.min(last + 9, drag.current.raw + by));
        drag.current = { angle, raw };
        const stop = stops[near(raw)]?.angle ?? ZERO;
        move.current.to = stop + (raw - stop) * 0.35; // it holds on to each place a little
        run();
      }}
      onPointerUp={drop}
      onPointerCancel={drop}
      onKeyDown={(e) => {
        const by = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[e.key];
        if (by) nudge(by);
        else if ((e.key === "Enter" || e.key === " ") && aim !== null) open(aim);
        else if (e.key === "Escape" && aim !== null) {
          window.clearTimeout(timer.current);
          setAim(null);
        } else return;
        e.preventDefault();
        e.stopPropagation();
      }}
    >
      <i className="osone-dial-plate" />
      <svg viewBox="0 0 200 200" aria-hidden="true">
        <path className="osone-dial-groove" d={arc(first, last, 74)} />
        <path ref={line} className="osone-dial-arc" />
        <path ref={shine} className="osone-dial-shine" />
      </svg>
      <i className="osone-dial-knurl" />
      <i className="osone-dial-metal" />
      <i className="osone-dial-mark" />
      <b><i className="osone-menu-lamp" /></b>
      <em />
    </div>
  );
}

/**
 * The menu since 4.0.0: four dials of brushed metal, each with up to six names around it. A click on a name opens it;
 * a dial opens what it is turned to. Only the dial of the open page points at a name, the others rest at zero (the small
 * line at the top); turned to zero it closes the page and "Reden" is there. The ground is one hill in the sky's colours.
 */
export function DialMenu({ horizon: z, rows, corner }: { horizon: Horizon; rows: WaveTab[][]; corner: WaveTab[] }) {
  const { W } = z;
  const H = WAVES_HEIGHT;
  const quarter = W / 4;
  const d = Math.min(134, quarter * 0.335);
  const gap = d / 2 + Math.min(34, quarter * 0.045);
  const px = Math.min(20, Math.max(10.5, W / 107));
  // Terracotta by day (6.0.0), so the ground stands apart from the painted hills; dark at night.
  const clay = z.night ? 0 : 0.55;
  const [top, bottom] = [mix(mix(z.palette.hills[1] ?? "#a93e2a", z.palette.hills[2] ?? "#7f2f22", 0.5), "#b04b33", clay), mix(z.palette.hills[3] ?? "#57221b", "#94402c", clay)];

  const hill = (off: number, calm = 1) => {
    let path = "";
    for (let x = 0; x <= W + 8; x += 8) path += `${path ? "L" : "M"}${x} ${(off + 9 + 9 * calm * Math.cos((2 * Math.PI * x) / quarter) + (1 - calm) * 5 * Math.sin(x / 170 + off)).toFixed(1)}`;
    return path;
  };

  const all = useMemo(() => rows.map((row, r) => (r === rows.length - 1 ? [...row, ...corner] : row)), [rows, corner]);
  const layout = useMemo(
    () =>
      all.map((row, r) => {
        const cx = quarter * (r + 0.5) - (W < 1400 ? quarter * 0.045 : 0);
        return { cx, places: placesFor(row.length, cx, d, gap) };
      }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [all.map((r) => r.length).join(), quarter, W, d, gap],
  );
  const rest = () => rows.flat().find((t) => t.key === "reden")?.onSelect();

  const name = (tab: WaveTab, p: Place) => (
    <button
      key={tab.key}
      type="button"
      className={tab.className}
      data-tab={tab.key}
      data-active={tab.active}
      data-side={p.left ? "left" : "right"}
      data-hint={tab.hint}
      data-light={tab.light}
      title={tab.title ?? (tab.hint ? `${tab.label} · ${tab.hint}` : undefined)}
      role={tab.switchOn === undefined ? undefined : "switch"}
      aria-checked={tab.switchOn}
      aria-expanded={tab.expanded}
      style={{ top: p.y, ...(p.left ? { right: W - p.x } : { left: p.x }) }}
      onClick={tab.onSelect}
    >
      <span>{tab.label}</span>
      {tab.extra}
    </button>
  );
  const lead = ({ cx, places }: (typeof layout)[number]) =>
    places
      .map((p) => {
        const a = (p.angle * Math.PI) / 180;
        const side = p.left ? -1 : 1;
        return `M${(cx + Math.cos(a) * d * 0.515).toFixed(1)} ${(MIDDLE + Math.sin(a) * d * 0.515).toFixed(1)}L${(cx + side * (d / 2 + (gap - d / 2) * 0.55)).toFixed(1)} ${p.y.toFixed(1)}H${(p.x - side * 2).toFixed(1)}`;
      })
      .join("");

  return (
    <div className="osone-waves osone-dials" data-narrow={W < 1250 ? "very" : W < 1700} style={{ height: H, "--n": `${px}px` } as CSSProperties}>
      <svg className="osone-hill" width={W} height={H + 8} aria-hidden="true">
        <defs>
          <linearGradient id="osone-ground" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor={top} />
            <stop offset="1" stopColor={bottom} />
          </linearGradient>
          <radialGradient id="osone-ground-light" gradientUnits="userSpaceOnUse" cx={z.sun.x} cy="0" r={W * 0.34} gradientTransform={`translate(0 0) scale(1 ${(H / (W * 0.34)).toFixed(3)})`}>
            <stop offset="0" stopColor="#ffd9a8" stopOpacity={z.night ? 0.1 : 0.2} />
            <stop offset="1" stopColor="#ffd9a8" stopOpacity="0" />
          </radialGradient>
        </defs>
        <path d={`${hill(0)}V${H + 8}H0Z`} fill="url(#osone-ground)" />
        <path d={`${hill(0)}V${H + 8}H0Z`} fill="url(#osone-ground-light)" />
        {[31, 62, 93].map((off, i) => (
          <path key={off} d={hill(off, 0.72 - i * 0.28)} fill="none" stroke="#fff1dc" strokeOpacity="0.13" strokeWidth="1.2" />
        ))}
        {/* Snow that has settled on the hill (5.0.0). */}
        {z.weather.snow > 0 && <path className="osone-snow" d={`${hill(-2)}${snowUnder(W)}Z`} fill="#fffdf9" />}
        <path d={hill(0.8)} fill="none" stroke="#fff1dc" strokeOpacity={z.night ? 0.38 : 0.6} strokeWidth="2" />
      </svg>
      {/* Before the conversation there is only the ground: no menu, not even an empty one. */}
      {rows.length > 0 && (
        <>
          <svg className="osone-dial-leads" width={W} height={H} aria-hidden="true">
            <path d={layout.map(lead).join("")} fill="none" stroke="#fff1dc" strokeOpacity="0.5" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          <nav className="osone-dock" aria-label="OSone-Oberflächen">
            {all.map((tabs, r) => (
              <Dial key={r} number={r + 1} tabs={tabs} places={layout[r]!.places} cx={layout[r]!.cx} d={d} onRest={rest} />
            ))}
            {rows.map((row, r) => row.map((tab, i) => name(tab, layout[r]!.places[i]!)))}
          </nav>
          <div className="osone-corner-row">{corner.map((tab, i) => name(tab, layout[rows.length - 1]!.places[(rows[rows.length - 1]?.length ?? 0) + i]!))}</div>
        </>
      )}
    </div>
  );
}

