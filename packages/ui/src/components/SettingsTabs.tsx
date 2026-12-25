import { type ReactNode, useCallback, useEffect, useState } from "react";
import type { LocalApi } from "./LocalApps";

/**
 * Einstellungen › Meine Angaben (4.1.0): everything a person enters about themselves, in one place. Nothing is set in
 * advance. Logins go into the vault (encrypted, its key in Ubuntu's keyring); a password never comes back to the window.
 */
interface Place { name: string; country: string; latitude: number; longitude: number }
interface Hit extends Place { region: string }
interface Mail { configured: boolean; host: string; port: number; user: string; locked?: string }
interface Calendar { source: "ubuntu" | "server"; url: string; user: string; kept: boolean; calendars: string[]; locked?: string }
interface Me { ok: boolean; name: string; photo_folder: string; mail: Mail; calendar: Calendar; vault: { kept: boolean; key: "schluesselbund" | "datei"; locked: string }; texts?: { key: "schluesselbund" | "datei"; locked: string } }
interface Line { name: string; host: string; ok: boolean; quantum: boolean | null; words: string }

const DEAF = "OSone antwortet gerade nicht.";
const NOBODY: Me = {
  ok: true, name: "", photo_folder: "", mail: { configured: false, host: "", port: 993, user: "" },
  calendar: { source: "ubuntu", url: "", user: "", kept: false, calendars: [] }, vault: { kept: false, key: "schluesselbund", locked: "" },
};

function Row({ title, note, children }: { title: string; note?: string; children?: ReactNode }) {
  return (
    <div className="osone-set-row">
      <div>{title}{note && <small>{note}</small>}</div>
      {children}
    </div>
  );
}
function Part({ title, children }: { title: string; children: ReactNode }) {
  return <section className="osone-set-part"><h3>{title}</h3>{children}</section>;
}

export function AccountsSettings({ api, place, searchPlaces, savePlace, onOpen, preview = false }: {
  api: LocalApi;
  place: Place;
  searchPlaces: (city: string, country: string) => Promise<Hit[]>;
  savePlace: (place: Place) => void;
  /** Another area of Einstellungen that holds the rest of the accounts. */
  onOpen: (tab: "mail1" | "lieferungen") => void;
  preview?: boolean;
}) {
  const [me, setMe] = useState<Me | null>(preview ? NOBODY : null);
  const [name, setName] = useState("");
  const [folder, setFolder] = useState("");
  const [city, setCity] = useState("");
  const [hits, setHits] = useState<Hit[] | null>(null);
  const [mail, setMail] = useState({ user: "", password: "", host: "", port: "993" });
  const [hint, setHint] = useState("");
  const [cal, setCal] = useState({ source: "ubuntu", url: "", user: "", password: "" });
  const [note, setNote] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState("");
  const [lines, setLines] = useState<Line[] | null>(null);
  const say = (part: string, text: string) => setNote((n) => ({ ...n, [part]: text }));

  const load = useCallback(async () => {
    if (preview) return;
    const r = (await api("GET", "me")) as Me | null;
    if (!r) return setNote((n) => ({ ...n, ich: DEAF }));
    setMe(r);
    setName(r.name);
    setFolder(r.photo_folder);
    setCal({ source: r.calendar.source, url: r.calendar.url, user: r.calendar.user, password: "" });
  }, [api, preview]);
  useEffect(() => void load(), [load]);

  const run = async (part: string, saying: string, job: () => Promise<Record<string, unknown> | null>): Promise<boolean> => {
    if (preview) return false;
    setBusy(part);
    say(part, saying);
    const r = await job();
    setBusy("");
    say(part, String(r?.message ?? (r ? "Gespeichert." : DEAF)));
    return Boolean(r?.ok);
  };

  const findPlace = async () => {
    say("ich", "Ort wird gesucht …");
    try {
      const got = await searchPlaces(city, "");
      setHits(got);
      say("ich", got.length ? "Welcher ist es?" : "Diesen Ort habe ich nicht gefunden.");
    } catch {
      say("ich", "Die Ortssuche ist nicht erreichbar.");
    }
  };
  /** The server for the address, as soon as it is written; what was entered by hand stays. */
  const findServer = async () => {
    if (preview || !mail.user.includes("@") || mail.host) return;
    setHint("Server wird gesucht …");
    const r = await api("GET", `me/mail-server?address=${encodeURIComponent(mail.user)}`);
    if (r?.ok) setMail((m) => (m.host ? m : { ...m, host: String(r.host), port: String(r.port) }));
    setHint(r?.ok ? String(r.hint ?? "") : "Für diese Adresse habe ich keinen Server gefunden. Er steht in der Hilfe deines Anbieters, meist unter „IMAP“.");
  };
  const signIn = async () => {
    const ok = await run("mail", "Anmeldung wird geprüft …", () => api("PUT", "mail", { user: mail.user, password: mail.password, host: mail.host, port: Number(mail.port) || 993 }));
    if (ok) {
      setMail({ user: "", password: "", host: "", port: "993" });
      setHint("");
      await load();
    }
  };
  const signOut = async () => {
    if (await run("mail", "", async () => { const r = await api("DELETE", "mail"); return r?.ok ? { ...r, message: "Abgemeldet. Die Zugangsdaten sind gelöscht." } : r; })) await load();
  };
  const saveCalendar = async (source: string) => {
    if (await run("kalender", source === "server" ? "Der Kalender-Server wird gefragt …" : "", () => api("PUT", "me/calendar", { ...cal, source }))) await load();
  };
  const checkLines = async () => {
    if (preview) return;
    setBusy("schutz");
    say("schutz", "Die Anbieter werden gefragt …");
    const r = await api("POST", "me/check");
    setBusy("");
    setLines(r?.ok ? (r.items as Line[]) : null);
    say("schutz", r ? ((r.items as Line[])?.length ? "" : "Es ist noch kein Anbieter eingetragen.") : DEAF);
  };

  if (!me) return <p>{note.ich || "Einen Moment …"}</p>;
  const m = me.mail;
  const c = me.calendar;
  const calendarChanged = cal.url !== c.url || cal.user !== c.user || Boolean(cal.password) || c.source !== "server";
  return (
    <div className="osone-set osone-me">
      <div>
        <Part title="Über mich">
          <Row title="Mein Name" note="so spricht One dich an">
            <input aria-label="Mein Name" placeholder="Vorname" maxLength={60} value={name} onChange={(e) => setName(e.target.value)} />
            {name.trim() !== me.name && <button type="button" onClick={() => void run("ich", "", async () => { const r = await api("PUT", "me", { name }); if (r) setMe(r as unknown as Me); return r; })}>Speichern</button>}
          </Row>
          <Row title="Mein Ort" note={place.name ? `für das Wetter, jetzt ${place.name}` : "für das Wetter"}>
            <input aria-label="Mein Ort" placeholder="Ort oder Postleitzahl" value={city} onChange={(e) => { setCity(e.target.value); setHits(null); }} onKeyDown={(e) => e.key === "Enter" && city.trim() && void findPlace()} />
            {city.trim() && !hits && <button type="button" onClick={() => void findPlace()}>Suchen</button>}
          </Row>
          {hits && hits.length > 0 && (
            <div className="osone-settings-hits">
              {hits.map((h) => (
                <button type="button" key={`${h.latitude},${h.longitude}`} onClick={() => { savePlace({ name: h.name, country: h.country, latitude: h.latitude, longitude: h.longitude }); setHits(null); setCity(""); say("ich", `Gespeichert: ${h.name}.`); }}>
                  {[h.name, h.region, h.country].filter(Boolean).join(" · ")}
                </button>
              ))}
            </div>
          )}
          <Row title="Mein Bildordner" note="für Deine Photos">
            <input aria-label="Mein Bildordner" placeholder="~/Bilder" spellCheck={false} value={folder} onChange={(e) => setFolder(e.target.value)} />
            {folder.trim() !== me.photo_folder && <button type="button" disabled={!folder.trim()} onClick={() => void run("ich", "", async () => { const r = await api("PUT", "photos/folder", { folder: folder.trim() }); if (r) await load(); return r ? { ok: true, message: "Gespeichert." } : { ok: false, message: "Diesen Ordner gibt es nicht." }; })}>Speichern</button>}
          </Row>
          <small role="status">{note.ich}</small>
        </Part>
        <Part title="Weitere Konten">
          <Row title="MAIL-1" note="mehrere Postfächer, auch zum Senden"><button type="button" onClick={() => onOpen("mail1")}>Eintragen</button></Row>
          <Row title="Amazon und DHL" note="Anmeldung auf der Seite des Anbieters"><button type="button" onClick={() => onOpen("lieferungen")}>Anmelden</button></Row>
        </Part>
        <Part title="Schutz">
          <Row
            title={me.vault.kept ? "Deine Zugänge sind verschlüsselt" : "Zugänge werden verschlüsselt gespeichert"}
            note={me.vault.locked || (me.vault.key === "datei" ? "AES-256. Es gibt hier keinen Schlüsselbund, der Schlüssel liegt deshalb in einer Datei, die nur du lesen kannst." : "AES-256, der Schlüssel liegt im Schlüsselbund von Ubuntu.")}
          />
          <Row
            title="Gedächtnis, Tagebuch und Notizen sind verschlüsselt"
            note={me.texts?.locked || `AES-256, ${me.texts?.key === "datei" ? "der Schlüssel liegt in einer Datei, die nur du lesen kannst" : "der Schlüssel liegt im Schlüsselbund von Ubuntu"}. Die Sicherungen des Gedächtnisses bleiben lesbar.`}
          />
          <Row title="Was unterstützen deine Anbieter?" note="Verschlüsselung der Verbindung, auch quantensicher">
            <button type="button" disabled={busy === "schutz"} onClick={() => void checkLines()}>Prüfen</button>
          </Row>
          {lines?.map((l) => (
            <Row key={`${l.name}${l.host}`} title={`${l.name}: ${l.host}`} note={l.words}>
              <i className={`osone-settings-dot ${l.ok ? (l.quantum ? "ok" : "") : "bad"}`} />
            </Row>
          ))}
          <small role="status">{note.schutz}</small>
        </Part>
      </div>
      <div>
        <Part title="Meine E-Mail">
          {m.locked ? (
            <Row title="Dein Postfach ist noch eingetragen" note={m.locked}><button type="button" onClick={() => void load()}>Noch einmal</button></Row>
          ) : m.configured ? (
            <Row title={m.user} note={`angemeldet bei ${m.host}`}><button type="button" onClick={() => void signOut()}>Abmelden</button></Row>
          ) : (
            <form onSubmit={(e) => { e.preventDefault(); void signIn(); }}>
              <Row title="E-Mail-Adresse"><input type="email" required aria-label="E-Mail-Adresse" autoComplete="off" placeholder="name@anbieter.de" value={mail.user} onChange={(e) => setMail({ ...mail, user: e.target.value })} onBlur={() => void findServer()} /></Row>
              <Row title="Passwort"><input type="password" required aria-label="Passwort" autoComplete="new-password" value={mail.password} onChange={(e) => setMail({ ...mail, password: e.target.value })} /></Row>
              <Row title="Server" note="bei bekannten Anbietern schon ausgefüllt, immer änderbar"><input required aria-label="Posteingangsserver" placeholder="imap.anbieter.de" spellCheck={false} value={mail.host} onChange={(e) => setMail({ ...mail, host: e.target.value })} /></Row>
              <Row title="Port"><input className="short" inputMode="numeric" aria-label="Port" value={mail.port} onChange={(e) => setMail({ ...mail, port: e.target.value })} /></Row>
              {hint && <small>{hint}</small>}
              <div className="osone-set-buttons"><button type="submit" className="primary" disabled={busy === "mail"}>Prüfen und speichern</button></div>
            </form>
          )}
          <small role="status">{note.mail || "Für den Reiter Post. OSone liest dort nur: Nichts wird gesendet, verschoben oder gelöscht."}</small>
        </Part>
        <Part title="Mein Kalender">
          <Row title="Woher kommen die Termine?">
            <select aria-label="Woher kommen die Termine?" value={cal.source} onChange={(e) => { setCal({ ...cal, source: e.target.value }); if (e.target.value === "ubuntu" && c.source === "server") void saveCalendar("ubuntu"); }}>
              <option value="ubuntu">Ubuntu-Kalender</option>
              <option value="server">Eigener Server</option>
            </select>
          </Row>
          {cal.source === "server" && (
            <form onSubmit={(e) => { e.preventDefault(); void saveCalendar("server"); }}>
              <Row title="Server" note="CalDAV-Adresse deines Anbieters"><input required aria-label="Kalender-Server" placeholder="https://anbieter.de" spellCheck={false} value={cal.url} onChange={(e) => setCal({ ...cal, url: e.target.value })} /></Row>
              <Row title="Benutzername"><input required aria-label="Benutzername des Kalenders" autoComplete="off" value={cal.user} onChange={(e) => setCal({ ...cal, user: e.target.value })} /></Row>
              <Row title="Passwort"><input type="password" aria-label="Passwort des Kalenders" autoComplete="new-password" placeholder={c.kept ? "unverändert" : ""} value={cal.password} onChange={(e) => setCal({ ...cal, password: e.target.value })} /></Row>
              <div className="osone-set-buttons">
                {calendarChanged && <button type="submit" className="primary" disabled={busy === "kalender"}>Prüfen und speichern</button>}
                {c.kept && <button type="button" onClick={() => void run("kalender", "", () => api("DELETE", "me/calendar")).then((ok) => (ok ? load() : undefined))}>Zugang löschen</button>}
              </div>
            </form>
          )}
          <small role="status">{note.kalender || c.locked || (c.source === "server" ? `Verbunden: ${c.calendars.join(", ")}. OSone liest nur, alle vier Stunden neu.` : "OSone liest deine Termine nur.")}</small>
        </Part>
      </div>
    </div>
  );
}
