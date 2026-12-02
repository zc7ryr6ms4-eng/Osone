import { SayChips } from "../components/SayChips";
import type { InboxItem } from "../types";

/**
 * Paper 07/08 — Spatial Inbox: numbered tactile paper/studio tiles ranked by Jev keeper score.
 * Everything on screen can be named aloud ("open number two", "archive number four", "trash the newsletters").
 */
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

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        padding: "52px 56px 96px",
        display: "grid",
        gridTemplateRows: "auto 1fr auto",
        gap: 24,
        maxWidth: 1220,
        margin: "0 auto",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", gap: 16 }}>
        <div>
          <div className="osone-label" style={{ color: "var(--on-coral-dim)" }}>
            07 · Posteingang
          </div>
          <h2 style={{ margin: "6px 0 0", font: "200 40px/1.1 var(--font-sans)" }}>
            {readOnly ? `${items.length} Nachrichten · ${unread} ungelesen` : `${items.length} warten`}
            {newsletterCount > 0 ? ` · ${newsletterCount} Newsletter` : ""}
          </h2>
        </div>
        <div style={{ display: "flex", gap: 10 }}>
          {newsletterCount > 0 && (
            <button type="button" className="osone-pill" onClick={() => onAction("trash_newsletters")}>
              “Lösch die Newsletter”
            </button>
          )}
          <button type="button" className="osone-pill" onClick={() => onAction("refresh")}>
            Mails neu laden
          </button>
          <button type="button" className="osone-pill" onClick={onBack}>
            Zurück zum Gespräch
          </button>
        </div>
      </div>

      <div
        className="osone-scroll"
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fill, minmax(280px, 1fr))",
          gap: 16,
          alignContent: "start",
        }}
      >
        {shown.length === 0 ? (
          <div className="osone-glass" style={{ gridColumn: "1 / -1", padding: 36, textAlign: "center" }}>
            <p className="osone-lead" style={{ margin: 0 }}>
              Dein Posteingang ist leer.
            </p>
            <p style={{ margin: "8px 0 0", color: "var(--on-coral-dim)", fontSize: 15 }}>
              Richte dein Postfach im Reiter „Apps“ unter E-Mail ein. Danach zeigt „Mails neu laden“ oder „Zeig mir meinen
              Posteingang“ hier deine Nachrichten.
            </p>
          </div>
        ) : (
          shown.map((msg) => {
            const isKeeper = msg.keeper_score >= 0.7;
            const isJunk = msg.keeper_score < 0.35;
            return (
              <div
                key={msg.id}
                className={isKeeper ? "osone-paper-card" : "osone-studio-card"}
                style={{
                  padding: "18px 20px",
                  display: "grid",
                  gap: 10,
                  opacity: isJunk ? 0.84 : 1,
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <span
                      className="osone-mono"
                      style={{
                        fontSize: 12,
                        padding: "2px 8px",
                        borderRadius: 999,
                        background: isKeeper ? "var(--coral)" : "rgba(56,40,30,0.12)",
                        color: isKeeper ? "var(--paper)" : "var(--ink)",
                      }}
                    >
                      {String(msg.number).padStart(2, "0")}
                    </span>
                    {msg.is_vip && (
                      <span className="osone-mono" style={{ fontSize: 10, color: "var(--coral)" }}>
                        ★ VIP
                      </span>
                    )}
                  </div>
                  <span className="osone-mono" style={{ fontSize: 10, color: "var(--ink-dim)" }}>
                    {msg.category}
                  </span>
                </div>

                <div>
                  <div style={{ font: "500 14px/1.3 var(--font-sans)", color: "var(--ink-dim)" }}>{msg.sender}</div>
                  <div style={{ font: "400 17px/1.3 var(--font-sans)", color: "var(--ink)", marginTop: 2 }}>
                    {msg.subject}
                  </div>
                </div>

                {readOnly && received(msg.received_at) && (
                  <div style={{ font: "300 13px/1.4 var(--font-sans)", color: "var(--ink-dim)" }}>{received(msg.received_at)}</div>
                )}

                {msg.snippet && (
                  <p
                    style={{
                      margin: 0,
                      font: "300 14px/1.45 var(--font-sans)",
                      color: "var(--ink-dim)",
                      display: "-webkit-box",
                      WebkitLineClamp: 2,
                      WebkitBoxOrient: "vertical",
                      overflow: "hidden",
                    }}
                  >
                    {msg.snippet}
                  </p>
                )}

                {/* Jev keeper score bar */}
                <div style={{ height: 2, background: "rgba(56,40,30,0.10)", borderRadius: 2, overflow: "hidden" }}>
                  <div
                    style={{
                      width: `${Math.round(msg.keeper_score * 100)}%`,
                      height: "100%",
                      background: isKeeper ? "var(--coral)" : isJunk ? "var(--ink-dim)" : "var(--mustard)",
                    }}
                  />
                </div>

                {!readOnly && (
                <div style={{ display: "flex", gap: 8, marginTop: 2 }}>
                  <button
                    type="button"
                    className="osone-pill-ink primary"
                    style={{ fontSize: 12, padding: "6px 12px" }}
                    onClick={() => onAction("open", { number: msg.number })}
                  >
                    „Öffne {msg.number}“
                  </button>
                  <button
                    type="button"
                    className="osone-pill-ink"
                    style={{ fontSize: 12, padding: "6px 12px" }}
                    onClick={() => onAction("archive", { number: msg.number })}
                  >
                    Archivieren
                  </button>
                  <button
                    type="button"
                    className="osone-pill-ink"
                    style={{ fontSize: 12, padding: "6px 12px" }}
                    onClick={() => onAction("trash", { number: msg.number })}
                  >
                    Löschen
                  </button>
                </div>
                )}
              </div>
            );
          })
        )}
      </div>

      <div style={{ display: "flex", justifyContent: "center" }}>
        <SayChips
          chips={
            readOnly
              ? ["Mails neu laden", "Zurück zum Gespräch"]
              : items.length > 0
                ? [`Öffne Nummer ${items[0].number}`, "Lösch die Newsletter", "Zurück zum Gespräch"]
                : ["Mails neu laden", "Zurück zum Gespräch"]
          }
          onSay={(phrase) => {
            if (phrase.toLowerCase().includes("neu laden")) onAction("refresh");
            else if (phrase.toLowerCase().includes("lösch")) onAction("trash_newsletters");
            else if (phrase.toLowerCase().includes("öffne")) onAction("open", { number: items[0]?.number ?? 1 });
            else onBack();
          }}
        />
      </div>
    </div>
  );
}
