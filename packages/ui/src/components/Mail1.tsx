import { type FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Lcd, type LcdContent } from "./Lcd";
import type { LocalApi } from "./LocalApps";
import { DeviceKey } from "./Music";
import { PageHead } from "./PageHead";

interface Folder { id: string; role: string; name: string; path: string }
interface Account { id: string; label: string; email: string; folders: Folder[]; error: string }
interface Mail {
  account: string; account_name: string; folder: string; uid: number; from: string; address: string; to: string; subject: string; date: string;
  preview: string; unread: boolean; flagged: boolean; answered: boolean; files: boolean;
}
interface OpenMail {
  account: string; folder: string; uid: number; from_name: string; from_address: string; to: string[]; cc: string[]; subject: string; date: string;
  text: string; html: string; blocked: number; files: { n: number; name: string; size: number; type: string }[];
}
interface Draft {
  mode: string; account: string; source: string; folder: string; uid: number; to: string; cc: string; bcc: string; subject: string; text: string; quote: string;
  signature: string; files: string[]; with_files: boolean; attachments: { name: string; data: string; size: number }[]; ticket: string;
}
/** What the services say about the inboxes after each look. */
export interface MailCount { unread: number; total: number; newest: string; checked: string }

const ICONS = {
  reply: "M10 6L4 12l6 6M4 12h10a6 6 0 0 1 6 6", all: "M8 6l-6 6 6 6M13 6l-6 6 6 6M7 12h8a5 5 0 0 1 5 6", forward: "M14 6l6 6-6 6M20 12H10a6 6 0 0 0-6 6",
  archive: "M4 5h16v4H4zM6 9v10h12V9M10 13h4", trash: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13", mail: "M3 5h18v14H3zM3 6l9 7 9-7", again: "M20 11a8 8 0 1 0-2 6M20 5v6h-6",
};
const time = (iso: string) => (iso ? new Date(iso).toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" }) : "--:--");
function when(iso: string, long = false): string {
  const d = new Date(iso);
  if (!iso || Number.isNaN(d.getTime())) return "";
  if (long) return d.toLocaleString("de-DE", { weekday: "short", day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit" });
  const days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 86_400_000);
  return days === 0 ? time(iso) : days === 1 ? "gestern" : days > 1 && days < 7 ? d.toLocaleDateString("de-DE", { weekday: "short" }) : d.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "2-digit" });
}
const size = (n: number) => (n > 1_000_000 ? `${(n / 1_000_000).toFixed(1).replace(".", ",")} MB` : `${Math.max(1, Math.round(n / 1000))} KB`);
const same = (a: { account: string; folder: string; uid: number } | null, b: { account: string; folder: string; uid: number }) => a !== null && a.uid === b.uid && a.account === b.account && a.folder === b.folder;

function display(count: MailCount, busy: boolean, step: number, line: string, small: boolean): LcdContent {
  const [W, H] = small ? [420, 112] : [272, 114];
  const cells = small ? 30 : 20;
  const num = (n: number) => String(Math.min(999, n)).padStart(3, "0");
  const lit = busy ? step % (cells + 1) : count.total ? Math.ceil(Math.sqrt(count.unread / count.total) * cells) : 0;
  const at = small ? 100 : 104;
  return {
    width: W, height: H, label: `MAIL-1: ${count.unread} ungelesen von ${count.total}`,
    texts: [{ text: "Unread", x: 14, y: 20, size: 9.5 }, { text: "Total", x: at, y: 20, size: 9.5 }, { text: "Sync", x: W - 14, y: 20, size: 9.5, right: true, on: busy && step % 2 === 0 },
      { text: "Online", x: W - 14, y: 34, size: 9.5, right: true, on: Boolean(count.checked) }, { text: line, x: 14, y: 83, size: small ? 13 : 9.5, max: W - 28 }],
    digits: [{ text: num(count.unread), x: 14, y: 27, w: small ? 18 : 17, h: small ? 36 : 32, step: 24 }, { text: num(count.total), x: at, y: 27, w: small ? 18 : 17, h: small ? 36 : 32, step: 24 }],
    cells: [{ x: 14, y: 93, w: W - 28, h: 8, count: cells, lit, amber: "last" }],
  };
}
function useStep(busy: boolean) {
  const [step, setStep] = useState(0);
  useEffect(() => {
    if (!busy) return;
    const id = window.setInterval(() => setStep((s) => s + 1), 90);
    return () => window.clearInterval(id);
  }, [busy]);
  return step;
}

/** The HTML of a mail in a frame of its own: no scripts, nothing from the internet, links only on a click. */
function MailPage({ html, onLink }: { html: string; onLink: (url: string) => void }) {
  const frame = useRef<HTMLIFrameElement>(null);
  const [height, setHeight] = useState(200);
  const doc = `<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'"><style>html,body{margin:0;background:#fbfbfa;color:#1f1f21;font:16px/1.5 "DM Sans",Ubuntu,sans-serif;overflow-wrap:anywhere}img{max-width:100%;height:auto}table{max-width:100%}pre{white-space:pre-wrap}[data-href]{color:#a84832;text-decoration:underline;cursor:pointer}</style><body>${html}`;
  return (
    <iframe
      ref={frame}
      title="Inhalt der Mail"
      sandbox="allow-same-origin"
      srcDoc={doc}
      style={{ height }}
      onLoad={() => {
        const inside = frame.current?.contentDocument;
        if (!inside?.body) return;
        const fit = () => setHeight(Math.min(30_000, Math.max(inside.body.scrollHeight, inside.body.offsetHeight) + 4));
        fit();
        inside.querySelectorAll("img").forEach((i) => i.addEventListener("load", fit));
        const follow = (e: Event) => {
          const link = (e.target as Element | null)?.closest?.("[data-href]")?.getAttribute("data-href");
          if (link) {
            e.preventDefault();
            onLink(link);
          }
        };
        inside.addEventListener("click", follow);
        inside.addEventListener("keydown", (e) => e.key === "Enter" && follow(e));
      }}
    />
  );
}

function PlainText({ text, onLink }: { text: string; onLink: (url: string) => void }) {
  return (
    <div className="osone-mail-text">
      {text.split(/(https?:\/\/[^\s<>"]+[^\s<>".,;:!?)\]'])/g).map((part, i) => (i % 2 ? <button type="button" key={i} onClick={() => onLink(part)}>{part}</button> : part))}
    </div>
  );
}

const NOTHING: MailCount = { unread: 0, total: 0, newest: "", checked: "" };
let kept: Draft | null = null; // a mail someone is writing stays when another page is opened

/** "MAIL-1" (4.0.0): its mailboxes as a page. OSone reads, sends and sorts with the accounts MAIL-1 keeps. */
export function Mail1View({ api, count, preview = false, onSettings, onLink }: { api: LocalApi; count: MailCount | null; preview?: boolean; onSettings: () => void; onLink: (url: string) => void }) {
  const [accounts, setAccounts] = useState<Account[] | null>(preview ? PREVIEW_ACCOUNTS : null);
  const [place, setPlace] = useState({ account: "", folder: "" });
  const [kind, setKind] = useState("all");
  const [query, setQuery] = useState("");
  const [limit, setLimit] = useState(50);
  const [mails, setMails] = useState<Mail[] | null>(preview ? PREVIEW_MAILS : null);
  const [totals, setTotals] = useState({ total: preview ? 8 : 0, unread: preview ? 3 : 0, more: false });
  const [open, setOpen] = useState<OpenMail | null>(preview ? PREVIEW_OPEN : null);
  const [chosen, setChosen] = useState<Mail | null>(preview ? (PREVIEW_MAILS[0] ?? null) : null);
  const [plain, setPlain] = useState(false);
  const [draft, setDraftNow] = useState<Draft | null>(kept);
  const [quick, setQuick] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [sending, setSending] = useState(false);
  const step = useStep(busy);
  const wanted = useRef(0);
  const setDraft = (d: Draft | null) => {
    kept = d;
    setDraftNow(d);
  };

  const list = useCallback(async () => {
    if (preview) return;
    const mine = ++wanted.current;
    setBusy(true);
    const r = await api("GET", `mail1/list?account=${encodeURIComponent(place.account)}&folder=${encodeURIComponent(place.folder)}&limit=${limit}&kind=${kind}&q=${encodeURIComponent(query.trim())}`);
    if (mine !== wanted.current) return;
    setBusy(false);
    if (!r) return setNote("OSone antwortet gerade nicht.");
    if (typeof r.message === "string" && r.message) setNote(r.message);
    if (!r.ok) return setMails((m) => m ?? []);
    setMails(r.items as Mail[]);
    setTotals({ total: Number(r.total), unread: Number(r.unread), more: Boolean(r.more) });
  }, [api, preview, place, kind, query, limit]);
  useEffect(() => {
    const id = window.setTimeout(() => void list(), query ? 500 : 0);
    return () => window.clearTimeout(id);
  }, [list, query]);
  const readFolders = useCallback(async () => {
    if (preview) return;
    const r = await api("GET", "mail1/folders");
    setAccounts(r?.ok ? (r.accounts as Account[]) : []);
    if (!r) setNote("OSone antwortet gerade nicht.");
  }, [api, preview]);
  useEffect(() => void readFolders(), [readFolders]);
  // The regular look at the inboxes found something: the list follows.
  const seen = useRef(count?.checked);
  useEffect(() => {
    if (!count || seen.current === count.checked) return;
    seen.current = count.checked;
    if (!place.account && !query && count.unread !== totals.unread) void list();
  }, [count, list, place.account, query, totals.unread]);

  const patch = (m: Mail, change: Partial<Mail>) => setMails((all) => all?.map((x) => (same(x, m) ? { ...x, ...change } : x)) ?? null);
  const show = async (m: Mail, images = false, keepNote = false) => {
    setChosen(m);
    if (!keepNote) setNote("");
    setQuick("");
    if (!images) setPlain(false);
    if (preview) return;
    if (!images) setOpen(null);
    const r = await api("GET", `mail1/message?account=${encodeURIComponent(m.account)}&folder=${encodeURIComponent(m.folder)}&uid=${m.uid}${images ? "&images=true" : ""}`);
    if (!r?.ok) return setNote(String(r?.message ?? "OSone antwortet gerade nicht."));
    setChosen((now) => {
      if (same(now, m)) setOpen(r as unknown as OpenMail);
      return now;
    });
    if (m.unread) {
      patch(m, { unread: false });
      setTotals((t) => ({ ...t, unread: Math.max(0, t.unread - 1) }));
    }
  };
  const act = async (action: string, m: Mail, extra: Record<string, unknown> = {}) => {
    if (preview) return;
    const r = await api("POST", "mail1/act", { action, account: m.account, folder: m.folder, uid: m.uid, ...extra });
    setNote(String(r?.message ?? "OSone antwortet gerade nicht."));
    if (!r?.ok) return;
    if (action === "flagged") patch(m, { flagged: Boolean(extra.on) });
    else if (action === "seen") {
      patch(m, { unread: !extra.on });
      setTotals((t) => ({ ...t, unread: Math.max(0, t.unread + (extra.on ? -1 : 1)) }));
    } else {
      const at = mails?.findIndex((x) => same(x, m)) ?? -1;
      const rest = mails?.filter((x) => !same(x, m)) ?? [];
      setMails(rest);
      setTotals((t) => ({ ...t, total: Math.max(0, t.total - 1), unread: Math.max(0, t.unread - (m.unread ? 1 : 0)) }));
      if (action === "archive" || action === "trash") void readFolders(); // it may have made the folder
      const next = rest[Math.min(at, rest.length - 1)];
      setOpen(null);
      setChosen(null);
      if (next && !next.unread) void show(next, false, true); // an unread one is not opened, and so not marked, by itself
    }
  };
  const write = async (mode: string, m: Mail | null = chosen, start: Partial<Draft> = {}) => {
    if (draft && !window.confirm("Du schreibst schon an einer Mail. Soll sie verworfen werden?")) return;
    const r = preview
      ? { ok: true, account: "a", to: m?.address ?? "", cc: "", subject: m ? `Re: ${m.subject}` : "", quote: "", signature: "Viele Grüße", files: [] }
      : await api("GET", `mail1/draft?mode=${mode}${mode !== "new" && m ? `&account=${encodeURIComponent(m.account)}&folder=${encodeURIComponent(m.folder)}&uid=${m.uid}` : place.account ? `&account=${encodeURIComponent(place.account)}` : ""}`);
    if (!r?.ok) return setNote(String(r?.message ?? "OSone antwortet gerade nicht."));
    setNote("");
    setDraft({ ...(r as unknown as Draft), mode, source: m && mode !== "new" ? m.account : "", bcc: "", with_files: true, attachments: [], ticket: crypto.randomUUID(), text: "", ...start });
  };
  const send = async (d: Draft): Promise<boolean> => {
    if (preview || sending) return false;
    setSending(true);
    setNote("Die Mail wird gesendet …");
    const r = await api("POST", "mail1/send", { mail: d });
    setSending(false);
    setNote(String(r?.message ?? "OSone hat nicht geantwortet. Schau in „Gesendet“ nach, bevor du die Mail noch einmal schickst."));
    if (r?.ok && chosen && d.mode !== "new" && d.mode !== "forward") patch(chosen, { answered: true });
    return Boolean(r?.ok);
  };
  const quickSend = async (e: FormEvent) => {
    e.preventDefault();
    if (!chosen || !quick.trim() || sending) return;
    const r = await api("GET", `mail1/draft?mode=reply&account=${encodeURIComponent(chosen.account)}&folder=${encodeURIComponent(chosen.folder)}&uid=${chosen.uid}`);
    if (!r?.ok) return setNote(String(r?.message ?? "OSone antwortet gerade nicht."));
    const d = { ...(r as unknown as Draft), mode: "reply", source: chosen.account, bcc: "", with_files: false, attachments: [], ticket: crypto.randomUUID(), text: quick };
    if (await send(d)) setQuick("");
  };
  const follow = (url: string) => {
    if (/^mailto:/i.test(url)) {
      const [to = "", rest = ""] = url.slice(7).split("?");
      void write("new", null, { to: decodeURIComponent(to), subject: new URLSearchParams(rest).get("subject") ?? "" });
    } else onLink(url);
  };

  const folders = useMemo(() => accounts?.find((a) => a.id === (place.account || chosen?.account))?.folders ?? [], [accounts, place.account, chosen]);
  const title = place.account ? (folders.find((f) => f.id === place.folder)?.name ?? "Eingang") : "Alle Eingänge";
  const shownCount = place.account || query || kind !== "all" ? (count ?? { ...NOTHING, ...totals }) : { ...(count ?? NOTHING), unread: totals.unread, total: totals.total, checked: count?.checked || (mails ? new Date().toISOString() : "") };
  const none = accounts !== null && accounts.length === 0;

  return (
    <div className="osone-sheet osone-mail1">
      <PageHead title="MAIL-1" sub={note || "Deine Postfächer aus thisismade MAIL-1"}>
        {!none && (
          <>
            <input type="search" placeholder="Mails suchen" aria-label="Mails suchen" value={query} onChange={(e) => setQuery(e.target.value)} />
            <button type="button" className="osone-pill" onClick={() => { void list(); void readFolders(); }} disabled={busy}>Abrufen</button>
          </>
        )}
        <button type="button" className="osone-pill" onClick={onSettings}>Einstellen</button>
        <button type="button" className="osone-pill" onClick={() => void api("POST", "mail1/open").then((r) => setNote(String(r?.message ?? "")))}>Programm öffnen</button>
        {!none && <button type="button" className="osone-device-pill main" onClick={() => void write("new", null)}>Neue Mail</button>}
      </PageHead>
      {none ? (
        <div className="osone-empty">
          <b>Hier ist noch kein Postfach.</b>
          <p>Trag unter „Einstellen“ dein Konto ein. Hast du es schon im Programm MAIL-1 eingerichtet, erscheint es hier von selbst.</p>
        </div>
      ) : (
        <div className="osone-device osone-mail">
          <nav className="osone-mail-folders osone-scroll" aria-label="Postfächer">
            <Lcd content={display(shownCount, busy, step, `${accounts?.length ?? 0} ${accounts?.length === 1 ? "Konto" : "Konten"} · Abruf ${time(shownCount.checked)}`, false)} />
            <button type="button" aria-pressed={!place.account} onClick={() => setPlace({ account: "", folder: "" })}>
              <i />Alle Eingänge{shownCount.unread > 0 && <b>{shownCount.unread}</b>}
            </button>
            {accounts?.map((a) => (
              <div key={a.id}>
                <small title={a.email}>{a.label}</small>
                {a.error && <p>{a.error}</p>}
                {a.folders.map((f) => (
                  <button
                    type="button" key={f.id} title={f.path} aria-pressed={place.account === a.id && place.folder === f.id} onClick={() => setPlace({ account: a.id, folder: f.id })}
                    onDragOver={(e) => chosen?.account === a.id && e.preventDefault()}
                    onDrop={(e) => { e.preventDefault(); if (chosen?.account === a.id) void act("move", chosen, { target: f.id }); }}
                  >{f.name}</button>
                ))}
              </div>
            ))}
          </nav>
          <div className="osone-mail-list osone-scroll">
            <header>
              <b>{title}</b>
              <span>{totals.total === 1 ? "1 Nachricht" : `${totals.total} Nachrichten`}, {totals.unread} ungelesen</span>
              <div>
                {([["all", "alle"], ["unread", "ungelesen"], ["flagged", "markiert"]] as const).map(([k, name]) => (
                  <button type="button" key={k} className="osone-device-pill" aria-pressed={kind === k} onClick={() => setKind(k)}>{name}</button>
                ))}
              </div>
            </header>
            {mails === null && <p>Die Post wird geholt …</p>}
            {mails?.length === 0 && <p>{query ? "Nichts gefunden." : "Hier ist keine Post."}</p>}
            {mails?.map((m) => (
              <button
                type="button" key={`${m.account}${m.folder}${m.uid}`} className="osone-mail-row" data-unread={m.unread} aria-pressed={same(chosen, m)} onClick={() => void show(m)}
                draggable onDragStart={() => setChosen(m)}
              >
                <b><span>{m.from}</span>{m.flagged && <i title="markiert">⚑</i>}{m.answered && <i title="beantwortet">↩</i>}{m.files && <svg viewBox="0 0 24 24" aria-label="mit Anhang"><path d="M20 11l-8.500 8.500a5 5 0 0 1-7-7L13 4a3.500 3.500 0 0 1 5 5l-8.500 8.500a1.700 1.700 0 0 1-2.500-2.500L14.500 7.500" /></svg>}<time>{when(m.date)}</time></b>
                <span>{m.subject}</span>
                <em>{m.preview}</em>
              </button>
            ))}
            {totals.more && mails && <button type="button" className="osone-device-pill" onClick={() => setLimit((n) => Math.min(300, n + 50))} disabled={limit >= 300}>{limit >= 300 ? "Ältere findet die Suche" : "Ältere laden"}</button>}
          </div>
          {draft ? (
            <Writer draft={draft} accounts={accounts ?? []} sending={sending} onChange={setDraft} onNote={setNote}
              onClose={() => { if (!(draft.text.trim() || draft.attachments.length) || window.confirm("Soll diese Mail verworfen werden?")) setDraft(null); }}
              onSend={async () => { if (await send(draft)) { setDraft(null); void list(); } }} />
          ) : (
            <div className="osone-mail-read">
              <article className="osone-scroll" key={chosen ? `${chosen.account}${chosen.folder}${chosen.uid}` : "none"}>
                {!chosen && <p>Wähl links eine Nachricht.</p>}
                {chosen && !open && <p>Die Nachricht wird geholt …</p>}
                {chosen && open && (
                  <>
                    <header>
                      <i aria-hidden="true">{open.from_name.split(/\s+/).map((w) => w[0]).slice(0, 2).join("").toUpperCase()}</i>
                      <div>
                        <b>{open.from_name}</b>
                        <small>{open.from_address}</small>
                        <small>An: {open.to.join(", ") || "(nicht genannt)"}{open.cc.length > 0 && ` · Kopie: ${open.cc.join(", ")}`}</small>
                      </div>
                      <time>{when(open.date, true)}</time>
                    </header>
                    <h3>{open.subject}</h3>
                    {open.blocked > 0 && !plain && (
                      <p className="osone-mail-hint">Bilder aus dem Netz sind nicht geladen, damit der Absender nicht sieht, dass du liest. <button type="button" className="osone-device-pill" onClick={() => void show(chosen, true)}>Bilder laden</button></p>
                    )}
                    {open.html && !plain ? <MailPage html={open.html} onLink={follow} /> : <PlainText text={open.text} onLink={follow} />}
                    {open.files.length > 0 && (
                      <ul className="osone-mail-files">
                        {open.files.map((f) => (
                          <li key={f.n}>
                            <button type="button" title="In Dokumente/OSone/Mail-1 speichern" onClick={() => void api("POST", "mail1/file", { account: open.account, folder: open.folder, uid: open.uid, n: f.n }).then((r) => setNote(String(r?.message ?? "OSone antwortet gerade nicht.")))}>
                              <b>{f.name}</b><small>{size(f.size)}, speichern</small>
                            </button>
                          </li>
                        ))}
                      </ul>
                    )}
                  </>
                )}
              </article>
              {chosen && (
                <footer>
                  <div className="osone-mail-more">
                    <button type="button" className="osone-device-pill" aria-pressed={chosen.flagged} onClick={() => { const on = !chosen.flagged; void act("flagged", chosen, { on }); setChosen({ ...chosen, flagged: on }); }}>{chosen.flagged ? "Markierung weg" : "Markieren"}</button>
                    <button type="button" className="osone-device-pill" onClick={() => void act("seen", chosen, { on: false })}>Als ungelesen</button>
                    {open?.html && <button type="button" className="osone-device-pill" aria-pressed={plain} onClick={() => setPlain((p) => !p)}>Nur Text</button>}
                    <select aria-label="Verschieben nach" value="" onChange={(e) => e.target.value && void act("move", chosen, { target: e.target.value })}>
                      <option value="">Verschieben nach …</option>
                      {folders.filter((f) => f.id !== chosen.folder).map((f) => <option key={f.id} value={f.id}>{f.role ? f.name : f.path}</option>)}
                    </select>
                  </div>
                  <div className="osone-keys line">
                    <DeviceKey icon={ICONS.reply} label="Antworten" main onClick={() => void write("reply")}>Antworten</DeviceKey>
                    <DeviceKey icon={ICONS.all} label="Allen antworten" onClick={() => void write("all")}>Allen</DeviceKey>
                    <DeviceKey icon={ICONS.forward} label="Weiterleiten" onClick={() => void write("forward")}>Weiter</DeviceKey>
                    <DeviceKey icon={ICONS.archive} label="Ins Archiv" onClick={() => void act("archive", chosen)}>Archiv</DeviceKey>
                    <DeviceKey icon={ICONS.trash} label="In den Papierkorb" onClick={() => void act("trash", chosen)}>Löschen</DeviceKey>
                    <form onSubmit={(e) => void quickSend(e)}>
                      <input aria-label="Schnellantwort" placeholder={`Antwort an ${chosen.from} schreiben`} value={quick} onChange={(e) => setQuick(e.target.value)} />
                      <button type="submit" className="osone-device-pill main" disabled={!quick.trim() || sending}>Senden</button>
                    </form>
                  </div>
                </footer>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function Writer({ draft: d, accounts, sending, onChange, onClose, onSend, onNote }: { draft: Draft; accounts: Account[]; sending: boolean; onChange: (d: Draft) => void; onClose: () => void; onSend: () => void; onNote: (n: string) => void }) {
  const now = useRef(d);
  now.current = d;
  const attach = async (files: FileList | null) => {
    for (const f of Array.from(files ?? [])) {
      if (now.current.attachments.reduce((n, a) => n + a.size, f.size) > 25_000_000) return onNote("Die Anhänge sind zusammen größer als 25 MB.");
      const url = await new Promise<string>((done) => {
        const r = new FileReader();
        r.onload = () => done(String(r.result));
        r.onerror = () => done("");
        r.readAsDataURL(f);
      });
      if (!url) onNote(`„${f.name}“ ließ sich nicht lesen.`);
      else onChange({ ...now.current, attachments: [...now.current.attachments, { name: f.name, size: f.size, data: url.slice(url.indexOf(",") + 1) }] });
    }
  };
  return (
    <form className="osone-mail-read osone-mail-write" onSubmit={(e) => { e.preventDefault(); onSend(); }} onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); void attach(e.dataTransfer.files); }}>
      <article className="osone-scroll">
        {accounts.length > 1 && (
          <label>Von
            <select value={d.account} onChange={(e) => onChange({ ...d, account: e.target.value })}>{accounts.map((a) => <option key={a.id} value={a.id}>{a.label} ({a.email})</option>)}</select>
          </label>
        )}
        <label>An<input value={d.to} autoFocus={!d.to} onChange={(e) => onChange({ ...d, to: e.target.value })} /></label>
        <label>Kopie<input value={d.cc} onChange={(e) => onChange({ ...d, cc: e.target.value })} /></label>
        <label>Blindkopie<input value={d.bcc} onChange={(e) => onChange({ ...d, bcc: e.target.value })} /></label>
        <label>Betreff<input value={d.subject} onChange={(e) => onChange({ ...d, subject: e.target.value })} /></label>
        <textarea aria-label="Text" autoFocus={Boolean(d.to)} value={d.text} onChange={(e) => onChange({ ...d, text: e.target.value })} />
        <label>Signatur<textarea className="small" value={d.signature} onChange={(e) => onChange({ ...d, signature: e.target.value })} /></label>
        {d.quote && (
          <details>
            <summary>{d.mode === "forward" ? "Weitergeleitete Mail" : "Zitierte Mail"}</summary>
            <textarea aria-label="Zitat" value={d.quote} onChange={(e) => onChange({ ...d, quote: e.target.value })} />
          </details>
        )}
        {(d.files.length > 0 || d.attachments.length > 0) && (
          <ul className="osone-mail-files">
            {d.files.length > 0 && <li><label><input type="checkbox" checked={d.with_files} onChange={(e) => onChange({ ...d, with_files: e.target.checked })} /> mitschicken: {d.files.join(", ")}</label></li>}
            {d.attachments.map((a, i) => <li key={`${a.name}${i}`}><button type="button" title="Entfernen" onClick={() => onChange({ ...d, attachments: d.attachments.filter((_, n) => n !== i) })}><b>{a.name}</b><small>{size(a.size)}, entfernen</small></button></li>)}
          </ul>
        )}
      </article>
      <footer>
        <div className="osone-keys line">
          <button type="submit" className="osone-device-pill main" disabled={sending}>{sending ? "Wird gesendet …" : "Senden"}</button>
          <label className="osone-device-pill">Datei anhängen<input type="file" multiple hidden onChange={(e) => { void attach(e.target.files); e.target.value = ""; }} /></label>
          <button type="button" className="osone-device-pill" onClick={onClose}>Verwerfen</button>
        </div>
      </footer>
    </form>
  );
}

/** The small display in the sky under "Reden": how many are unread, and who wrote last. */
export function MiniMail({ count, onOpen, onCheck }: { count: MailCount; onOpen: () => void; onCheck: () => Promise<unknown> }) {
  const [busy, setBusy] = useState(false);
  const step = useStep(busy);
  return (
    <section className="osone-device osone-mini" aria-label="MAIL-1">
      <button type="button" className="osone-mini-face" title="MAIL-1 öffnen" onClick={onOpen}>
        <Lcd content={display(count, busy, step, count.newest || (count.checked ? "Keine neue Post" : "Noch nicht abgerufen"), true)} />
      </button>
      <div>
        <DeviceKey icon={ICONS.mail} label="MAIL-1 öffnen" onClick={onOpen} />
        <DeviceKey icon={ICONS.again} label="Post abrufen" disabled={busy} onClick={() => { setBusy(true); void onCheck().finally(() => setBusy(false)); }} />
      </div>
    </section>
  );
}

const PREVIEW_ACCOUNTS: Account[] = [
  { id: "a", label: "Privat", email: "ich@beispiel.example", error: "", folders: ["Eingang", "Entwürfe", "Gesendet", "Archiv", "Papierkorb"].map((name, i) => ({ id: name, name, path: name, role: ["inbox", "drafts", "sent", "archive", "trash"][i] ?? "" })) },
  { id: "b", label: "Studio", email: "studio@beispiel.example", error: "", folders: ["Eingang", "Gesendet", "Projekte"].map((name) => ({ id: name, name, path: name, role: "" })) },
];
const PREVIEW_MAILS: Mail[] = ([
  ["Lena Hartmann", "Farbmuster für die Gerätefront", "Hallo, die drei Muster sind da. Das Orange wirkt neben der roten Anzeige jetzt ruhiger.", 0, true, false],
  ["Jonas Weber", "Re: Termin Werkstatt", "Dienstag passt mir gut. Ich bringe die Drehregler mit.", 0, true, true],
  ["Reisebüro Nordwind", "Deine Fahrkarte nach Hamburg", "Vielen Dank für deine Buchung. Die Fahrkarte liegt im Anhang.", 0, true, false],
  ["Mira Okafor", "Schriftprobe gedruckt", "Ich habe beide Varianten ausgedruckt.", 1, false, false],
  ["Paul Schneider", "Mittagessen nach den Feiertagen?", "Hey, lange nicht gesehen! Hast du am 5. Januar Zeit?", 1, false, false],
  ["Anna Becker", "Angebot Gehäusefertigung", "Wie besprochen das Angebot für 500 Stück, pulverbeschichtet.", 2, false, true],
  ["Klangwerk", "Neu im Laden: alte CD-Laufwerke", "Diese Woche frisch überholt: drei Geräte aus den Achtzigern.", 3, false, false],
  ["Stadtbücherei", "Zwei Bücher liegen bereit", "Deine Vormerkungen sind da.", 4, false, false],
] as [string, string, string, number, boolean, boolean][]).map(([from, subject, preview, days, unread, flagged], i) => ({
  account: "a", account_name: "Privat", folder: "Eingang", uid: i + 1, from, address: "post@beispiel.example", to: "ich@beispiel.example", subject, preview, unread, flagged, answered: false, files: i === 2,
  date: new Date(Date.now() - days * 86_400_000 - i * 600_000).toISOString(),
}));
const PREVIEW_OPEN: OpenMail = {
  account: "a", folder: "Eingang", uid: 1, from_name: "Lena Hartmann", from_address: "lena@beispiel.example", to: ["ich@beispiel.example"], cc: [], subject: "Farbmuster für die Gerätefront", date: new Date().toISOString(), html: "", blocked: 0,
  text: "Hallo,\n\ndie drei Muster sind da. Das Orange wirkt neben der roten Anzeige jetzt ruhiger, und das Weiß der Tasten ist einen Ton wärmer geworden.\n\nIch lege sie dir am Montag auf den Tisch. Sag kurz Bescheid, ob das passt.\n\nViele Grüße\nLena",
  files: [{ n: 0, name: "Farbmuster.pdf", size: 2_400_000, type: "application/pdf" }],
};
