import { App, type OsoneConfig } from "@osone/ui";
import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";

declare global {
  interface Window {
    osone?: {
      config?: OsoneConfig;
      getConfig?: () => Promise<OsoneConfig>;
    };
  }
}

const FALLBACK_CONFIG: OsoneConfig = { orchestratorUrl: "http://127.0.0.1:8787" };

function Root() {
  const [config, setConfig] = useState<OsoneConfig | null>(() => window.osone?.config ?? (window.osone?.getConfig ? null : FALLBACK_CONFIG));

  useEffect(() => {
    if (config || !window.osone?.getConfig) return;
    let alive = true;
    void window.osone
      .getConfig()
      .then((c) => {
        if (alive) setConfig(c);
      })
      .catch(() => {
        if (alive) setConfig(FALLBACK_CONFIG);
      });
    return () => {
      alive = false;
    };
  }, [config]);

  if (!config) return null;
  return <App config={config} />;
}

// biome-ignore lint/style/noNonNullAssertion: root exists in index.html
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Root />
  </StrictMode>,
);
