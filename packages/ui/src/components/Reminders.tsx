/**
 * Erinnerungen und Timer (5.0.0): what is due stands on a card in the sky until it is done with, a running timer counts
 * down under the date, and "Dein Tag" holds the list. One says them herself (services/voice, `_watch_reminders`); the
 * card and its sound are there also while no conversation is running.
 */
import { type FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { sound } from "../sound";
import type { LocalApi } from "./LocalApps";

export interface Reminder { id: string; kind: "erinnerung" | "timer"; text: string; due: number; seconds: number; rung?: boolean }

const time = new Intl.DateTimeFormat("de-DE", { hour: "2-digit", minute: "2-digit" });
const day = new Intl.DateTimeFormat("de-DE", { weekday: "short", day: "numeric", month: "numeric" });

export const sampleReminders = (): Reminder[] => {
  const now = Date.now() / 1000;
  return [
    { id: "a", kind: "timer", text: "Nudeln", due: now + 452, seconds: 600 },
    { id: "b", kind: "erinnerung", text: "Zahnarzt", due: now + 86400, seconds: 86400 },
  ];
};

function left(seconds: number): string {
  const s = Math.max(0, Math.ceil(seconds));
  const h = Math.floor(s / 3600);
  const two = (n: number) => String(n).padStart(2, "0");
  return h ? `${h}:${two(Math.floor((s % 3600) / 60))}:${two(s % 60)}` : `${Math.floor(s / 60)}:${two(s % 60)}`;
}

function when(due: number): string {
  const d = new Date(due * 1000);
  const days = Math.round((new Date(d).setHours(0, 0, 0, 0) - new Date().setHours(0, 0, 0, 0)) / 86_400_000);
  return `${days === 0 ? "heute" : days === 1 ? "morgen" : day.format(d)}, ${time.format(d)} Uhr`;
}

const nameOf = (r: Reminder) => r.text || (r.kind === "timer" ? "Timer" : "Erinnerung");

/** A clock that ticks every second only while something runs out. */
function useNow(items: Reminder[]): number {
  const [now, setNow] = useState(() => Date.now() / 1000);
  const next = Math.min(...items.map((i) => i.due).filter((d) => d > now));
  const soon = items.some((i) => i.kind === "timer" && i.due > now) || next - now < 120;
  useEffect(() => {
    if (!Number.isFinite(next)) return;
    const id = window.setInterval(() => setNow(Date.now() / 1000), soon ? 1000 : 15_000);
    return () => window.clearInterval(id);
  }, [soon, next]);
  // A list that has just changed is looked at with the time of now.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const fresh = useMemo(() => Date.now() / 1000, [items]);
  return Math.max(now, fresh);
}

export function ReminderCards({ items, api, preview = false }: { items: Reminder[]; api: LocalApi; preview?: boolean }) {
  const now = useNow(items);
  const due = items.filter((i) => i.due <= now);
  const running = items.filter((i) => i.kind === "timer" && i.due > now);
  const rang = useRef(new Set<string>());
  const fresh = due.filter((i) => !rang.current.has(i.id)).map((i) => i.id).join();
  useEffect(() => {
    if (!fresh) return;
    for (const id of fresh.split(",")) rang.current.add(id);
    sound.remind();
  }, [fresh]);

  const done = (r: Reminder) => !preview && void api("DELETE", `reminders?id=${encodeURIComponent(r.id)}`);
  const later = async (r: Reminder) => {
    if (preview) return;
    const put = await api("POST", "reminders", { text: r.text, kind: r.kind, seconds: 600 });
    if (put?.ok) done(r); // the old one goes only when the new one is there
  };
  return (
    <>
      {running.length > 0 && (
        <div className="osone-timers" aria-label="Laufende Timer">
          {running.slice(0, 3).map((r) => (
            <span key={r.id}>
              {nameOf(r)} <b>{left(r.due - now)}</b>
              <button type="button" aria-label={`Timer ${r.text} stoppen`} title="Stoppen" onClick={() => done(r)}>×</button>
            </span>
          ))}
        </div>
      )}
      {due.length > 0 && (
        <div className="osone-due" role="alert">
          {due.slice(0, 4).map((r) => (
            <section key={r.id}>
              <div>
                <small>{r.kind === "timer" ? "Timer abgelaufen" : `Erinnerung · ${when(r.due)}`}</small>
                <strong>{nameOf(r)}</strong>
              </div>
              <button type="button" className="osone-pill-ink" onClick={() => void later(r)}>In 10 Minuten</button>
              <button type="button" className="osone-pill-ink primary" onClick={() => done(r)}>Erledigt</button>
            </section>
          ))}
        </div>
      )}
    </>
  );
}

/** The part of "Dein Tag": everything open, and a way to enter one without speaking. */
export function ReminderNote({ items, api, preview = false }: { items: Reminder[]; api: LocalApi; preview?: boolean }) {
  const now = useNow(items);
  const [text, setText] = useState("");
  const [at, setAt] = useState("");
  const [said, setSaid] = useState("");
  const [open, setOpen] = useState(false);
  const add = async (e: FormEvent) => {
    e.preventDefault();
    if (preview || !text.trim() || !at) return;
    const r = await api("POST", "reminders", { text, at });
    setSaid(r ? (r.ok ? "" : String(r.message ?? "")) : "OSone antwortet gerade nicht.");
    if (r?.ok) {
      setText("");
      setAt("");
      setOpen(false);
    }
  };
  return (
    <section className="osone-note" data-note="erinnerungen">
      <div className="osone-note-label">Erinnerungen</div>
      {items.length === 0 && !open && <div className="dim">Sag „Erinnere mich morgen um neun an …“ oder „Timer auf zehn Minuten“.</div>}
      {items.slice(0, open ? 1 : 3).map((r) => (
        <div key={r.id} className="osone-note-row">
          <span>
            <b>{nameOf(r)}</b>
            <small>{r.due <= now ? "jetzt fällig" : r.kind === "timer" ? `Timer, noch ${left(r.due - now)}` : when(r.due)}</small>
          </span>
          <button type="button" className="osone-app-link" aria-label={`${nameOf(r)} löschen`} onClick={() => !preview && void api("DELETE", `reminders?id=${encodeURIComponent(r.id)}`)}>
            Löschen
          </button>
        </div>
      ))}
      {items.length > 3 && !open && <div className="dim">und {items.length - 3} weitere</div>}
      {!open && (
        <button type="button" className="osone-app-link" onClick={() => setOpen(true)}>
          Neue Erinnerung
        </button>
      )}
      {open && <form className="osone-remind-form" onSubmit={(e) => void add(e)}>
        <input aria-label="Woran erinnern?" placeholder="Woran?" maxLength={200} value={text} onChange={(e) => setText(e.target.value)} />
        <input type="datetime-local" aria-label="Wann erinnern?" value={at} onChange={(e) => setAt(e.target.value)} />
        <button type="submit" className="osone-pill-ink" disabled={!text.trim() || !at}>Erinnern</button>
      </form>}
      {said && <div role="status">{said}</div>}
    </section>
  );
}
