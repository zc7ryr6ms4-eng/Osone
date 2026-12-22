import type { CuaState } from "../types";

/**
 * Paper 09 — Computer use on YOUR machine (embedded Cua Driver in bounded mode + instant kill switch).
 */
export function YourComputerSurface({
  cua,
  onRevoke,
  onBack,
}: {
  cua: CuaState;
  onRevoke: () => void;
  onBack: () => void;
}) {
  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        padding: "60px 56px 142px",
        display: "grid",
        gridTemplateRows: "auto 1fr auto",
        gap: 24,
        maxWidth: 1120,
        margin: "0 auto",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", gap: 16 }}>
        <div>
          <div className="osone-label" style={{ color: "var(--on-coral-dim)" }}>
            09 · Dein Computer · Cua-Treiber begrenzt
          </div>
          <h2 style={{ margin: "6px 0 0", font: "200 40px/1.1 var(--font-sans)" }}>Was ich auf deinem Ubuntu mache</h2>
        </div>
        <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
          <button
            type="button"
            onClick={onRevoke}
            style={{
              padding: "11px 22px",
              borderRadius: 999,
              border: "none",
              background: "var(--crimson)",
              color: "var(--paper)",
              font: "500 14px var(--font-sans)",
              cursor: "pointer",
              boxShadow: "0 10px 28px rgba(168, 39, 60, 0.35)",
            }}
          >
            “Ich übernehme” · Alles entziehen
          </button>
          <button type="button" className="osone-pill" onClick={onBack}>
            Zurück zum Gespräch
          </button>
        </div>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1.35fr 1fr", gap: 20, minHeight: 0 }}>
        {/* Live activity stream */}
        <div className="osone-paper-card osone-scroll" style={{ padding: 24, display: "grid", gap: 14, alignContent: "start" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span className="osone-label" style={{ color: "var(--ink-dim)" }}>
              Aktivität
            </span>
            <span
              className="osone-mono"
              style={{
                fontSize: 11,
                color: cua.connected ? "var(--teal)" : "var(--ink-dim)",
              }}
            >
              ● {cua.connected ? cua.status : "Tunnel bereit"}
            </span>
          </div>

          {cua.recentActivity.length === 0 ? (
            <p style={{ margin: "12px 0", color: "var(--ink-dim)", font: "300 16px/1.5 var(--font-sans)" }}>
              One hat dein Ubuntu nicht angerührt. Sie fragt hier vor jeder Aktion.
            </p>
          ) : (
            cua.recentActivity.map((act) => (
              <div
                key={act.id}
                style={{
                  padding: "12px 14px",
                  borderRadius: 12,
                  background: "rgba(56, 40, 30, 0.04)",
                  display: "flex",
                  justifyContent: "space-between",
                  gap: 12,
                }}
              >
                <div>
                  <div style={{ font: "500 14px var(--font-sans)", color: "var(--ink)" }}>{act.title}</div>
                  {act.detail && (
                    <div style={{ font: "300 13px var(--font-sans)", color: "var(--ink-dim)", marginTop: 2 }}>
                      {act.detail}
                    </div>
                  )}
                </div>
                <span className="osone-mono" style={{ fontSize: 10, color: "var(--coral)", alignSelf: "center" }}>
                  {act.status}
                </span>
              </div>
            ))
          )}
        </div>

        {/* Bounded v3 capability manifest */}
        <div className="osone-studio-card osone-scroll" style={{ padding: 24, display: "grid", gap: 16, alignContent: "start" }}>
          <div className="osone-label" style={{ color: "var(--ink-dim)" }}>
            Bounded safety fence · v{cua.manifest.version}
          </div>
          <div>
            <div className="osone-mono" style={{ fontSize: 11, color: "var(--teal)", marginBottom: 6 }}>
              Erlaubte Apps
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
              {cua.manifest.allowedApps.map((app) => (
                <span
                  key={app}
                  style={{
                    padding: "4px 10px",
                    borderRadius: 999,
                    background: "rgba(56,40,30,0.08)",
                    font: "400 12px var(--font-sans)",
                  }}
                >
                  {app}
                </span>
              ))}
            </div>
          </div>
          <div>
            <div className="osone-mono" style={{ fontSize: 11, color: "var(--ink-dim)", marginBottom: 6 }}>
              Erlaubte Ordner
            </div>
            <div style={{ font: "400 13px/1.6 var(--font-mono)", color: "var(--ink)" }}>
              {cua.manifest.allowedPaths.join(" · ")}
            </div>
          </div>
          <div>
            <div className="osone-mono" style={{ fontSize: 11, color: "var(--crimson)", marginBottom: 6 }}>
              Immer gesperrt
            </div>
            <div style={{ font: "300 13px/1.6 var(--font-sans)", color: "var(--ink-dim)" }}>
              {cua.manifest.blockedApps.join(", ")} · Raw display capture off · Telemetry off
            </div>
          </div>
          <div className="osone-mono" style={{ fontSize: 11, color: "var(--ink-dim)" }}>
            Notaus: sag „Ich übernehme“ oder drück Strg+Umschalt+Esc
          </div>
        </div>
      </div>

      <div style={{ textAlign: "center" }} className="osone-mono">
        Ausgehender, angemeldeter Tunnel · keine offenen lokalen Ports
      </div>
    </div>
  );
}
