import { type ReactNode, useCallback, useEffect, useState } from "react";
import type { LocalApi } from "./LocalApps";
import { backupWhen } from "./MemoryBackup";

/**
 * Einstellungen › Schlüssel (6.2.1): every key OSone uses, to look at and to copy, and the weekly backup that needs one
 * of them. A key is fetched only on a click, stands here for a minute at most and is forgotten when the page closes.
 */
interface Kept { ok: boolean; texts_in_file: boolean; login_in_file: boolean; login: boolean }
interface Week {
  drive: string; name: string; connected: boolean; last: number; next: number;
  drives: { path: string; name: string }[];
  backups: { id: string; at: number }[];
}

const HIDE_AFTER = 60;
const DEAF = "OSone antwortet gerade nicht.";
const NOON = new Date("2026-12-27T12:00").getTime() / 1000;
const SAMPLE: Kept = { ok: true, texts_in_file: false, login_in_file: false, login: true };
const SAMPLE_WEEK: Week = {
  drive: "/media/ich/Stick", name: "Stick", connected: true, last: NOON, next: NOON + 7 * 86400,
  drives: [{ path: "/media/ich/Stick", name: "Stick" }], backups: [{ id: "a", at: NOON }],
};
/** Made up, opens nothing. */
const SAMPLE_KEY = "osone-texte-7c1e90b4-3f8a16d25be07c49a1f3640e92bd785c0e6b47fa13d8295ce4706b1fa85d2c93-0000";

async function copy(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  return <section className="osone-set-part"><h3>{title}</h3>{children}</section>;
}

export function KeysSettings({ api, preview = false }: { api: LocalApi; preview?: boolean }) {
  const [kept, setKept] = useState<Kept | null>(preview ? SAMPLE : null);
  const [week, setWeek] = useState<Week | null>(preview ? SAMPLE_WEEK : null);
  const [shown, setShown] = useState({ id: "", value: "" });
  const [copied, setCopied] = useState("");
  const [typed, setTyped] = useState("");
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<Record<string, string>>({});
  const say = (part: string, text: string) => setNote((n) => ({ ...n, [part]: text }));

  const load = useCallback(async () => {
    if (preview) return;
    const [k, w] = await Promise.all([api("GET", "keys"), api("GET", "weekly")]);
    if (k?.ok) setKept(k as unknown as Kept);
    else say("schluessel", String(k?.message ?? DEAF));
    if (w?.ok) setWeek(w as unknown as Week);
  }, [api, preview]);
  useEffect(() => void load(), [load]);
  useEffect(() => {
    if (!shown.id) return;
    const id = setTimeout(() => setShown({ id: "", value: "" }), HIDE_AFTER * 1000);
    return () => clearTimeout(id);
  }, [shown]);
  useEffect(() => {
    if (!copied) return;
    const id = setTimeout(() => setCopied(""), 2500);
    return () => clearTimeout(id);
  }, [copied]);

  const fetchKey = async (id: string): Promise<string> => {
    say("schluessel", "");
    if (preview) return SAMPLE_KEY;
    const r = await api("POST", "keys/show", { id });
    if (!r?.ok) say("schluessel", String(r?.message ?? DEAF));
    return r?.ok ? String(r.value) : "";
  };
  const show = async (id: string) => {
    if (shown.id === id) return setShown({ id: "", value: "" });
    const value = await fetchKey(id);
    if (value) setShown({ id, value });
  };
  const take = async (id: string) => {
    const value = await fetchKey(id);
    if (!value) return;
    if (await copy(value)) setCopied(id);
    else {
      setShown({ id, value });
      say("schluessel", "Das Kopieren ging nicht. Markiere den Schlüssel und drücke Strg+C.");
    }
  };
  const insert = async () => {
    if (preview) return;
    const r = await api("POST", "keys/insert", { text: typed });
    say("einsetzen", String(r?.message ?? DEAF));
    if (r?.ok) {
      setTyped("");
      await load();
    }
  };
  const weekly = async (saying: string, method: string, path: string, body?: unknown) => {
    if (preview || busy) return;
    setBusy(true);
    setAsking(false);
    say("woche", saying);
    const r = await api(method, path, body);
    setBusy(false);
    say("woche", String(r?.message ?? DEAF));
    if (r?.ok) setWeek(r as unknown as Week);
  };

  const place = (file: boolean) => (file ? "Er liegt in einer Datei, die nur du lesen kannst." : "Er liegt im Schlüsselbund von Ubuntu.");
  const key = (id: string, name: string, words: string) => (
    <div className="osone-secret">
      <div className="osone-set-row">
        <div>{name}<small>{words}</small></div>
        <button type="button" aria-expanded={shown.id === id} aria-label={`${name}: Schlüssel ${shown.id === id ? "verbergen" : "zeigen"}`} onClick={() => void show(id)}>{shown.id === id ? "Verbergen" : "Zeigen"}</button>
        <button type="button" className="primary" aria-label={`${name}: Schlüssel kopieren`} onClick={() => void take(id)}>{copied === id ? "Kopiert" : "Kopieren"}</button>
      </div>
      {shown.id === id && <code>{shown.value}</code>}
    </div>
  );

  if (!kept) return <p>{note.schluessel || "Einen Moment …"}</p>;
  const newest = week?.backups[0];
  return (
    <div className="osone-set osone-keys">
      <div>
        <Part title="Diese Schlüssel sichern">
          {key("texte", "Gedächtnis, Tagebuch und Notizen", `Ohne ihn lassen sich deine Texte nicht mehr öffnen. ${place(kept.texts_in_file)}`)}
          {kept.login && key("angaben", "Meine Angaben", `Zugang zu Post und Kalender. Fehlt er, trägst du beides neu ein. ${place(kept.login_in_file)}`)}
          <small role="status">{note.schluessel || "Heb sie getrennt vom Rechner und vom Stick auf, am besten ausgedruckt. Wer Schlüssel und Sicherung hat, kann alles lesen."}</small>
        </Part>
        <Part title="Nur für diesen Rechner">
          {key("dienste", "Fenster und Dienste", "Damit spricht nur OSone mit seinen eigenen Diensten.")}
          {key("office", "Office", "Verbindet OSone mit Euro-Office.")}
          {key("ton", "Ton im Gespräch", "Bei jedem OSone gleich, kein Geheimnis.")}
          <small>Diese musst du nicht sichern. OSone legt sie beim Einrichten selbst an.</small>
        </Part>
      </div>
      <div>
        <Part title="Einmal die Woche sichern">
          <div className="osone-set-row">
            <div>Laufwerk<small>USB-Stick oder andere Platte</small></div>
            <select aria-label="Laufwerk der Wochensicherung" disabled={busy || !week} value={week?.drive ?? ""} onChange={(e) => void weekly("", "PUT", "weekly", { drive: e.target.value })}>
              <option value="">keine Sicherung</option>
              {week?.drives.map((d) => <option key={d.path} value={d.path}>{d.name}</option>)}
              {week?.drive && !week.connected && <option value={week.drive}>{week.name} (nicht angesteckt)</option>}
            </select>
          </div>
          {week?.drive && (
            <div className="osone-set-row">
              <div>
                {week.last ? `Zuletzt: ${backupWhen(week.last)}` : "Noch nicht gesichert"}
                <small>{week.connected ? (week.next ? `Nächste ab ${new Date(week.next * 1000).toLocaleDateString("de-DE", { weekday: "long", day: "numeric", month: "long" })}` : "Die erste kommt von selbst in den nächsten Minuten.") : `Steck „${week.name}“ an, dann holt OSone sie nach.`}</small>
              </div>
              <button type="button" disabled={busy || !week.connected} onClick={() => void weekly("Wird gesichert …", "POST", "weekly")}>Jetzt sichern</button>
            </div>
          )}
          {newest && (
            <div className="osone-set-row">
              <div>{asking ? "Wirklich zurückholen?" : "Neueste Sicherung zurückholen"}<small>Holt, was hier fehlt, auch Gelöschtes. Vorhandenes bleibt.</small></div>
              {asking && <button type="button" onClick={() => setAsking(false)}>Abbrechen</button>}
              <button type="button" className={asking ? "primary" : undefined} disabled={busy} onClick={() => (asking ? void weekly("Wird zurückgeholt …", "POST", "weekly/restore", { id: newest.id }) : setAsking(true))}>Zurückholen</button>
            </div>
          )}
          <small role="status">{note.woche || (week && !week.drives.length && !week.drive ? "Steck einen Stick oder eine Platte an und öffne diese Seite noch einmal." : "Gesichert werden Tagebuch, Notizen und Gedächtnis, verschlüsselt. Die letzten acht bleiben.")}</small>
        </Part>
        <Part title="Gesicherten Schlüssel einsetzen">
          <form onSubmit={(e) => { e.preventDefault(); void insert(); }}>
            <div className="osone-set-row">
              <input aria-label="Gesicherter Schlüssel" placeholder="osone-texte-…" spellCheck={false} autoComplete="off" value={typed} onChange={(e) => setTyped(e.target.value)} />
              <button type="submit" disabled={!typed.trim()}>Einsetzen</button>
            </div>
          </form>
          <small role="status">{note.einsetzen || "Auf einem neuen Rechner: erst Laufwerk wählen und Schlüssel einsetzen, dann zurückholen."}</small>
        </Part>
      </div>
    </div>
  );
}
