import { useState } from "react";
import { PageHead } from "../components/PageHead";
import type { InboxItem } from "../types";

/** "Post": the messages as a list on the left, the chosen one on the right. The mailbox set up under Apps is read-only. */
export function InboxSurface({
  items,
  compact,
  onAction,
  onBack,
}: {
  items: InboxItem[];
  compact?: boolean;
  onAction: (action: string, payload?: Record<string, unknown>) => void;
  onBack: () => void;
}) {
  const [chosen, setChosen] = useState("");
  const shown = compact ? items.slice(0, 4) : items;
  // Messages from the mailbox set up under Apps (IMAP): read-only, so no archive or delete here.
  const readOnly = items.length > 0 && items.every((m) => m.id.startsWith("msg_imap_"));
  const unread = items.filter((m) => m.category === "ungelesen").length;
  const newsletterCount = readOnly ? 0 : items.filter((m) => m.keeper_score < 0.35 || m.category === "newsletter").length;
  const received = (iso: string) => {
    const d = new Date(iso);
    return Number.isNaN(d.getTime())
      ? ""
      : new Intl.DateTimeFormat("de-DE", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }).format(d);
  };
  const open = shown.find((m) => m.id === chosen) ?? shown[0];
  const count = items.length === 1 ? "1 Nachricht" : `${items.length} Nachrichten`;

  return (
    <div className="osone-sheet osone-inbox">
      <PageHead title="Post" sub={items.length === 0 ? "Hier steht deine Post, nur lesend." : readOnly ? `${count}, ${unread} ungelesen. Nur lesend abgerufen.` : count}>
        {newsletterCount > 0 && (
          <button type="button" className="osone-pill" onClick={() => onAction("trash_newsletters")}>
            Newsletter löschen
          </button>
        )}
        <button type="button" className="osone-pill" onClick={() => onAction("refresh")}>
          Mails neu laden
        </button>
        <button type="button" className="osone-pill" onClick={onBack}>
          Zurück zum Gespräch
        </button>
      </PageHead>

      {!open ? (
        <div className="osone-empty">
          <b>Dein Posteingang ist leer.</b>
          <p>
            Richte dein Postfach im Reiter „Apps“ unter E-Mail ein. Danach zeigt „Mails neu laden“ oder „Zeig mir meinen Posteingang“ hier
            deine Nachrichten.
          </p>
        </div>
      ) : (
        <div className="osone-inbox-body">
          <div className="osone-inbox-list osone-scroll">
            {shown.map((m) => (
              <button key={m.id} type="button" data-active={m.id === open.id} data-unread={m.category === "ungelesen"} onClick={() => setChosen(m.id)}>
                <b>{m.sender}</b>
                <span>{m.subject}</span>
                {received(m.received_at) && <small>{received(m.received_at)}</small>}
              </button>
            ))}
          </div>
          <article className="osone-inbox-open osone-scroll">
            <h3>{open.subject || "(ohne Betreff)"}</h3>
            <p className="dim">
              {[open.sender, received(open.received_at), open.category === "ungelesen" ? "ungelesen" : ""].filter(Boolean).join(" · ")}
            </p>
            {open.snippet && <p className="osone-inbox-text">{open.snippet}</p>}
            {readOnly ? (
              <p className="dim">OSone holt nur Absender, Betreff und Datum. Den Text liest du in deinem Mailprogramm.</p>
            ) : (
              <div className="osone-inbox-actions">
                <button type="button" className="osone-pill-ink primary" onClick={() => onAction("open", { number: open.number })}>
                  Öffnen
                </button>
                <button type="button" className="osone-pill-ink" onClick={() => onAction("archive", { number: open.number })}>
                  Archivieren
                </button>
                <button type="button" className="osone-pill-ink" onClick={() => onAction("trash", { number: open.number })}>
                  Löschen
                </button>
              </div>
            )}
          </article>
        </div>
      )}
    </div>
  );
}
