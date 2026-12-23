import { type ReactNode, useCallback, useEffect, useState } from "react";
import type { LocalApi } from "./LocalApps";

/** Einstellungen › Musik and › MAIL-1 (4.0.0): what the two programs can be told, and how OSone uses them. */
function Row({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return (
    <div className="osone-set-row">
      <div>{title}{note && <small>{note}</small>}</div>
      {children}
    </div>
  );
}
function Toggle({ title, note, on, onChange }: { title: string; note?: string; on: boolean; onChange: (on: boolean) => void }) {
  return (
    <Row title={title} note={note}>
      <button type="button" role="switch" aria-checked={on} aria-label={title} className="osone-toggle" onClick={() => onChange(!on)} />
    </Row>
  );
}
function Part({ title, children }: { title: string; children: ReactNode }) {
  return <section className="osone-set-part"><h3>{title}</h3>{children}</section>;
}

interface MusicSettings {
  installed: boolean; message?: string; max: number; running: boolean; folders: { path: string; count: number; there: boolean }[]; formats: { id: string; name: string }[];
  settings: { locations: string[]; auto_covers: boolean; covers_to_folder: boolean; import_format: string; import_dir: string; import_paranoia: boolean; import_cover: boolean; import_eject: boolean; cd_device: string };
  prefs: { player: string; mini: boolean; duck: boolean };
}

export function MusicSettings({ api, preview = false, onPrefs }: { api: LocalApi; preview?: boolean; onPrefs: (p: { mini: boolean; duck: boolean }) => void }) {
  const [got, setGot] = useState<MusicSettings | null>(preview ? PREVIEW_MUSIC : null);
  const [mine, setMine] = useState<Partial<MusicSettings["settings"]>>({});
  const [folder, setFolder] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!preview) void api("GET", "mmp1/settings").then((r) => (r ? setGot(r as unknown as MusicSettings) : setNote("OSone antwortet gerade nicht.")));
  }, [api, preview]);
  if (!got) return <p>{note || "Einen Moment …"}</p>;
  const s = { ...got.settings, ...mine };
  const set = (change: Partial<MusicSettings["settings"]>) => setMine((m) => ({ ...m, ...change }));
  const pref = (change: Partial<MusicSettings["prefs"]>) => {
    const prefs = { ...got.prefs, ...change };
    setGot({ ...got, prefs });
    onPrefs(prefs);
    if (!preview) void api("PUT", "mmp1/prefs", change);
  };
  const changed = Object.keys(mine).length > 0;
  const save = async () => {
    setBusy(true);
    setNote("Wird gespeichert …");
    const r = await api("PUT", "mmp1/settings", { settings: mine });
    setBusy(false);
    setNote(String(r?.message ?? "OSone antwortet gerade nicht."));
    if (r?.ok) {
      setGot(r as unknown as MusicSettings);
      setMine({});
    }
  };
  const count = (path: string) => got.folders.find((f) => f.path === path);
  return (
    <div className="osone-set">
      <div>
        {!got.installed && <Part title="MMP-1"><p>{got.message}</p></Part>}
        {got.installed && (
          <>
            <Part title={`Musikordner, ${s.locations.length} von ${got.max}`}>
              {s.locations.map((p) => {
                const f = count(p);
                return (
                  <Row key={p} title={p.split("/").filter(Boolean).pop() ?? p} note={`${p}${f ? (f.there ? `, ${f.count} Titel` : ", gerade nicht erreichbar") : ", noch nicht gespeichert"}`}>
                    <button type="button" onClick={() => set({ locations: s.locations.filter((q) => q !== p) })}>Entfernen</button>
                  </Row>
                );
              })}
              <Row title="Weiterer Ordner" note="auch externe Platten und Netzlaufwerke">
                <input aria-label="Weiterer Ordner" placeholder="~/Musik" value={folder} spellCheck={false} onChange={(e) => setFolder(e.target.value)} />
                <button type="button" disabled={!folder.trim() || s.locations.length >= got.max} onClick={() => { set({ locations: [...s.locations, folder.trim()] }); setFolder(""); }}>Hinzufügen</button>
              </Row>
              <Row title="Mediathek neu einlesen" note="Der MMP-1 startet dafür neu.">
                <button type="button" disabled={busy || changed} onClick={() => { setNote("Der MMP-1 startet …"); void api("POST", "mmp1/rescan").then((r) => setNote(String(r?.message ?? "OSone antwortet gerade nicht."))); }}>Einlesen</button>
              </Row>
            </Part>
            <Part title="Cover">
              <Toggle title="Fehlende Cover im Internet suchen" note="MusicBrainz, sonst iTunes und Deezer" on={s.auto_covers} onChange={(auto_covers) => set({ auto_covers })} />
              <Toggle title="Cover in den Albumordner speichern" note="als cover.jpg, nur wenn dort keins liegt" on={s.covers_to_folder} onChange={(covers_to_folder) => set({ covers_to_folder })} />
            </Part>
          </>
        )}
      </div>
      <div>
        {got.installed && (
          <Part title="CD importieren">
            <Row title="Laufwerk" note="leer: der MMP-1 findet es selbst"><input aria-label="Laufwerk" placeholder="automatisch" value={s.cd_device} onChange={(e) => set({ cd_device: e.target.value })} /></Row>
            <Row title="Format">
              <select aria-label="Format" value={s.import_format} onChange={(e) => set({ import_format: e.target.value })}>{got.formats.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}</select>
            </Row>
            <Row title="Zielordner" note="leer: der erste Musikordner"><input aria-label="Zielordner" value={s.import_dir} spellCheck={false} onChange={(e) => set({ import_dir: e.target.value })} /></Row>
            <Toggle title="Fehlerkorrektur" note="liest genau, dauert länger" on={s.import_paranoia} onChange={(import_paranoia) => set({ import_paranoia })} />
            <Toggle title="Cover holen und einbetten" note="von MusicBrainz" on={s.import_cover} onChange={(import_cover) => set({ import_cover })} />
            <Toggle title="CD danach auswerfen" on={s.import_eject} onChange={(import_eject) => set({ import_eject })} />
          </Part>
        )}
        <Part title="In OSone">
          <Row title="„Spiel Musik“ startet" note="per Stimme">
            <select aria-label="Spiel Musik startet" value={got.prefs.player} onChange={(e) => pref({ player: e.target.value })}><option value="mmp1">MMP-1</option><option value="spotify">Spotify</option></select>
          </Row>
          <Toggle title="Kleiner Spieler unter Reden" note="nur solange der MMP-1 einen Titel hat" on={got.prefs.mini} onChange={(mini) => pref({ mini })} />
          <Toggle title="Musik leiser, wenn One spricht" note="so lange nicht bit-perfect" on={got.prefs.duck} onChange={(duck) => pref({ duck })} />
        </Part>
      </div>
      <p className="osone-set-save" role="status">
        {changed && <button type="button" className="primary" disabled={busy} onClick={() => void save()}>Speichern</button>}
        {changed && !note && (got.running ? "Der MMP-1 wird zum Speichern beendet." : "Noch nicht gespeichert.")} {note}
      </p>
    </div>
  );
}

interface MailAccount {
  id: string; label: string; name: string; email: string; user: string; imap_host: string; imap_port: number; smtp_host: string; smtp_port: number;
  imap_security: string; smtp_security: string; signature: string; keyring: boolean;
}
interface MailSettings { accounts: MailAccount[]; remote_images: boolean; every: number[]; running: boolean; installed: boolean; folder: string; prefs: { every: number; notify: boolean; read_aloud: boolean; mini: boolean } }
const NEW: MailAccount = { id: "", label: "", name: "", email: "", user: "", imap_host: "", imap_port: 993, smtp_host: "", smtp_port: 587, imap_security: "Auto", smtp_security: "Auto", signature: "", keyring: true };

export function MailSettings({ api, preview = false, onPrefs }: { api: LocalApi; preview?: boolean; onPrefs: (p: { mini: boolean; configured: boolean }) => void }) {
  const [got, setGot] = useState<MailSettings | null>(preview ? PREVIEW_MAIL : null);
  const [acc, setAcc] = useState<MailAccount | null>(preview ? (PREVIEW_MAIL.accounts[0] ?? null) : null);
  const [password, setPassword] = useState("");
  const [note, setNote] = useState("");
  const [hint, setHint] = useState("");
  const [busy, setBusy] = useState(false);
  const [sure, setSure] = useState(false);
  const take = useCallback(
    (r: Record<string, unknown> | null): boolean => {
      setNote(String(r?.message ?? (r ? "" : "OSone antwortet gerade nicht.")));
      if (!r?.ok || !Array.isArray(r.accounts)) return false;
      const next = r as unknown as MailSettings;
      setGot(next);
      onPrefs({ mini: next.prefs.mini, configured: next.accounts.length > 0 });
      return true;
    },
    [onPrefs],
  );
  useEffect(() => {
    if (!preview) void api("GET", "mail1/settings").then(take);
  }, [api, preview, take]);
  if (!got) return <p>{note || "Einen Moment …"}</p>;
  const edit = (a: MailAccount | null) => {
    setAcc(a);
    setPassword("");
    setNote("");
    setHint("");
    setSure(false);
  };
  const set = (change: Partial<MailAccount>) => setAcc((a) => a && { ...a, ...change });
  const pref = (change: Partial<MailSettings["prefs"]>) => {
    const prefs = { ...got.prefs, ...change };
    setGot({ ...got, prefs });
    onPrefs({ mini: prefs.mini, configured: got.accounts.length > 0 });
    if (!preview) void api("PUT", "mail1/prefs", change);
  };
  const guess = async () => {
    if (!acc || acc.id || !acc.email.includes("@") || acc.imap_host) return;
    const r = await api("GET", `mail1/preset?address=${encodeURIComponent(acc.email)}`);
    if (!r) return;
    set({ user: acc.user || acc.email, imap_host: String(r.imap_host), imap_port: Number(r.imap_port), smtp_host: String(r.smtp_host), smtp_port: Number(r.smtp_port) });
    setHint(String(r.hint ?? ""));
  };
  const run = async (method: string, path: string, body: unknown, saying: string) => {
    setBusy(true);
    setNote(saying);
    const r = await api(method, path, body);
    setBusy(false);
    if (path === "mail1/account/test" || !take(r)) return setNote(String(r?.message ?? "OSone antwortet gerade nicht."));
    edit(null);
    setNote(String(r?.message ?? ""));
  };
  const server = (host: "imap_host" | "smtp_host", port: "imap_port" | "smtp_port", sec: "imap_security" | "smtp_security", title: string) =>
    acc && (
      <>
        <Row title={title}><input aria-label={title} value={acc[host]} spellCheck={false} onChange={(e) => set({ [host]: e.target.value })} /></Row>
        <Row title="Port und Verschlüsselung">
          <input className="short" type="number" min={1} max={65535} aria-label={`${title}, Port`} value={acc[port] || ""} onChange={(e) => set({ [port]: Number(e.target.value) })} />
          <select aria-label={`${title}, Verschlüsselung`} value={acc[sec]} onChange={(e) => set({ [sec]: e.target.value })}><option value="Auto">nach Port</option><option value="Tls">SSL/TLS</option><option value="StartTls">STARTTLS</option></select>
        </Row>
      </>
    );
  return (
    <div className="osone-set">
      <div>
        <Part title="Konten">
          {got.accounts.map((a) => (
            <Row key={a.id} title={a.label} note={a.email}><button type="button" aria-pressed={acc?.id === a.id} onClick={() => edit(a)}>Bearbeiten</button></Row>
          ))}
          <Row title="Weiteres Konto" note="Server bekannter Anbieter kommen von selbst."><button type="button" onClick={() => edit(NEW)}>Hinzufügen</button></Row>
          <small>Es sind dieselben Konten wie im Programm MAIL-1. „Post“ in OSone ist etwas anderes und bleibt unter „Konten und Apps“.</small>
        </Part>
        {acc && (
          <Part title={acc.id ? `Konto „${acc.label}“` : "Neues Konto"}>
            <Row title="Name" note="so heißt es in der Liste"><input aria-label="Name des Kontos" value={acc.name} onChange={(e) => set({ name: e.target.value })} /></Row>
            <Row title="E-Mail-Adresse"><input type="email" aria-label="E-Mail-Adresse des Kontos" value={acc.email} onChange={(e) => set({ email: e.target.value })} onBlur={() => void guess()} /></Row>
            <Row title="Benutzername"><input aria-label="Benutzername" autoComplete="off" value={acc.user} onChange={(e) => set({ user: e.target.value })} /></Row>
            <Row title="Passwort" note={acc.id ? (acc.keyring ? "liegt im Schlüsselbund von Ubuntu" : "liegt in einer Datei, die nur du lesen kannst") : "kommt in den Schlüsselbund von Ubuntu"}>
              <input type="password" aria-label="Passwort des Kontos" autoComplete="new-password" placeholder={acc.id ? "unverändert" : ""} value={password} onChange={(e) => setPassword(e.target.value)} />
            </Row>
            {hint && <small>{hint}</small>}
          </Part>
        )}
      </div>
      <div>
        {acc && (
          <>
            <Part title="Server">
              {server("imap_host", "imap_port", "imap_security", "Eingang (IMAP)")}
              {server("smtp_host", "smtp_port", "smtp_security", "Ausgang (SMTP)")}
            </Part>
            <Part title="Signatur"><textarea aria-label="Signatur" rows={3} value={acc.signature} onChange={(e) => set({ signature: e.target.value })} /></Part>
            <div className="osone-set-buttons">
              <button type="button" className="primary" disabled={busy || (!acc.id && !password)} onClick={() => void run("PUT", "mail1/account", { account: acc, password }, "Empfang und Versand werden geprüft …")}>Speichern</button>
              <button type="button" disabled={busy || (!acc.id && !password)} onClick={() => void run("POST", "mail1/account/test", { account: acc, password }, "Empfang und Versand werden geprüft …")}>Verbindung prüfen</button>
              <button type="button" onClick={() => edit(null)}>Abbrechen</button>
              {acc.id && <button type="button" disabled={busy} onClick={() => (sure ? void run("DELETE", `mail1/account?id=${encodeURIComponent(acc.id)}`, undefined, "") : setSure(true))}>{sure ? "Wirklich entfernen, auch aus MAIL-1" : "Konto entfernen"}</button>}
            </div>
          </>
        )}
        <Part title="Schutz">
          <Toggle title="Bilder aus dem Netz laden" note="aus: Absender sehen nicht, ob du liest" on={got.remote_images} onChange={(on) => void api("PUT", "mail1/images", { on }).then(take)} />
        </Part>
        <Part title="In OSone">
          <Row title="Post abrufen">
            <select aria-label="Post abrufen" value={got.prefs.every} onChange={(e) => pref({ every: Number(e.target.value) })}>{got.every.map((n) => <option key={n} value={n}>alle {n} Minuten</option>)}</select>
          </Row>
          <Toggle title="Neue Post melden" on={got.prefs.notify} onChange={(notify) => pref({ notify })} />
          <Toggle title="One darf Post vorlesen" note="Absender und Betreff. Senden kannst nur du." on={got.prefs.read_aloud} onChange={(read_aloud) => pref({ read_aloud })} />
          <Toggle title="Kleine Anzeige unter Reden" on={got.prefs.mini} onChange={(mini) => pref({ mini })} />
          <small>Gespeicherte Anhänge und Kopien gesendeter Mails liegen in {got.folder}.</small>
        </Part>
      </div>
      <p className="osone-set-save" role="status">{note}</p>
    </div>
  );
}

const PREVIEW_MUSIC: MusicSettings = {
  installed: true, max: 40, running: false, folders: [{ path: "/home/ich/Musik", count: 1284, there: true }, { path: "/media/ich/Archiv", count: 3910, there: true }],
  formats: [{ id: "flac", name: "FLAC" }, { id: "opus", name: "Opus" }],
  settings: { locations: ["/home/ich/Musik", "/media/ich/Archiv"], auto_covers: true, covers_to_folder: true, import_format: "flac", import_dir: "", import_paranoia: true, import_cover: true, import_eject: true, cd_device: "" },
  prefs: { player: "mmp1", mini: true, duck: false },
};
const PREVIEW_MAIL: MailSettings = {
  accounts: [["a", "Privat", "ich"], ["b", "Studio", "studio"]].map(([id = "", name = "", who = ""]) => ({ ...NEW, id, name, label: name, email: `${who}@beispiel.example`, user: `${who}@beispiel.example`, imap_host: "imap.beispiel.example", smtp_host: "smtp.beispiel.example", smtp_port: 465, signature: "Viele Grüße\nthisismade" })),
  remote_images: false, every: [2, 5, 15, 30, 60], running: false, installed: true, folder: "Dokumente/OSone/Mail-1", prefs: { every: 15, notify: true, read_aloud: true, mini: true },
};
