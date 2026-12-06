import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import type { LocalApi } from "./LocalApps";

/**
 * Einstellungen › Konten und Apps: the e-mail login (read-only IMAP), the folder for Deine Photos, and which
 * programs OSone found. The same things stay where they were (Apps tab, Deine Photos); here they are once more,
 * so every setting can be reached from Einstellungen.
 */
type Status = {
  mail?: { configured: boolean; host: string; port: number; user: string };
  spotify?: { installed: boolean };
  calendar?: { app_installed: boolean };
};

export function AccountsSettings({ api, preview = false }: { api: LocalApi; preview?: boolean }) {
  const [status, setStatus] = useState<Status | null>(null);
  const [login, setLogin] = useState({ user: "", password: "", host: "imap.ionos.de", port: "993" });
  const [mailNote, setMailNote] = useState("");
  const [folder, setFolder] = useState("");
  const [folderNote, setFolderNote] = useState("");
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    if (preview) return;
    const s = await api("GET", "status");
    if (s) setStatus(s as Status);
    const p = await api("GET", "photos");
    if (p && typeof p.folder === "string") setFolder(p.folder);
  }, [api, preview]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const signIn = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setMailNote("Anmeldung wird geprüft …");
    const r = await api("PUT", "mail", { user: login.user, password: login.password, host: login.host, port: Number(login.port) || 993 });
    setBusy(false);
    setMailNote(r ? String(r.message ?? "") : "OSone antwortet gerade nicht.");
    if (r?.ok) setLogin((l) => ({ ...l, password: "" }));
    await refresh();
  };

  const signOut = async () => {
    await api("DELETE", "mail");
    setMailNote("Abgemeldet. Die Zugangsdaten sind gelöscht.");
    await refresh();
  };

  const saveFolder = async (e: FormEvent) => {
    e.preventDefault();
    if (!folder.trim()) return;
    const r = await api("PUT", "photos/folder", { folder: folder.trim() });
    setFolderNote(r ? "Gespeichert." : "Diesen Ordner gibt es nicht oder OSone antwortet nicht.");
  };

  const mail = status?.mail;
  const found = (yes: boolean | undefined) => (yes === undefined ? "unbekannt" : yes ? "installiert" : "nicht installiert");
  return (
    <>
      <div className="osone-settings-section">
        <div className="osone-settings-label">E-Mail (nur lesen)</div>
        {mail?.configured ? (
          <div className="osone-settings-place">
            <span>
              Angemeldet als <b>{mail.user}</b> ({mail.host})
            </span>
            <button type="button" onClick={() => void signOut()}>
              Abmelden
            </button>
          </div>
        ) : (
          <form className="osone-settings-place" onSubmit={(e) => void signIn(e)}>
            <input type="email" required placeholder="E-Mail-Adresse" aria-label="E-Mail-Adresse" autoComplete="username" value={login.user} onChange={(e) => setLogin({ ...login, user: e.target.value })} />
            <input type="password" required placeholder="Passwort" aria-label="Passwort" autoComplete="current-password" value={login.password} onChange={(e) => setLogin({ ...login, password: e.target.value })} />
            <input aria-label="IMAP-Server" value={login.host} onChange={(e) => setLogin({ ...login, host: e.target.value })} />
            <input aria-label="Port" style={{ maxWidth: 90 }} value={login.port} onChange={(e) => setLogin({ ...login, port: e.target.value })} />
            <button type="submit" disabled={busy}>
              Anmelden
            </button>
          </form>
        )}
        <div className="osone-settings-note">{mailNote || "IMAP-Anmeldung wie im Mailprogramm. OSone liest nur: nichts wird gesendet, verschoben oder gelöscht. Den Posteingang zeigt der Reiter Post."}</div>
      </div>
      <div className="osone-settings-section">
        <div className="osone-settings-label">Bildordner für Deine Photos</div>
        <form className="osone-settings-place" onSubmit={(e) => void saveFolder(e)}>
          <input aria-label="Bildordner" value={folder} spellCheck={false} onChange={(e) => setFolder(e.target.value)} placeholder="zum Beispiel ~/Bilder" />
          <button type="submit" disabled={!folder.trim()}>
            Speichern
          </button>
        </form>
        {folderNote && <div className="osone-settings-note">{folderNote}</div>}
      </div>
      <div className="osone-settings-section">
        <div className="osone-settings-label">Programme</div>
        <span>
          Spotify: {found(status?.spotify?.installed)} · Kalender-App: {found(status?.calendar?.app_installed)}
        </span>
        <div className="osone-settings-note">Die Karten im Reiter Apps und der Ordner-Knopf in Deine Photos bleiben, wie sie sind.</div>
      </div>
    </>
  );
}
