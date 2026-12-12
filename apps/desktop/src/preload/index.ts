import { contextBridge, ipcRenderer } from "electron";

contextBridge.exposeInMainWorld("osone", {
  getConfig: () => ipcRenderer.invoke("osone:config") as Promise<{ orchestratorUrl: string; clientToken?: string; version?: string }>,
  cua: {
    revokeAll: () => ipcRenderer.invoke("osone:cua:revoke"),
    status: () => ipcRenderer.invoke("osone:cua:status"),
  },
  deliveries: {
    stored: () => ipcRenderer.invoke("osone:deliveries:stored") as Promise<Record<string, number>>,
    forget: (provider: string) => ipcRenderer.invoke("osone:deliveries:forget", provider) as Promise<Record<string, number>>,
  },
  muse: {
    stored: () => ipcRenderer.invoke("osone:muse:stored") as Promise<number>,
    forget: () => ipcRenderer.invoke("osone:muse:forget") as Promise<number>,
    microphone: (allowed: boolean) => ipcRenderer.invoke("osone:muse:microphone", allowed) as Promise<boolean>,
  },
  setup: {
    start: () => ipcRenderer.invoke("osone:setup:start"),
    launch: () => ipcRenderer.invoke("osone:setup:launch"),
    onEvent: (cb: (ev: { type: string; text?: string; code?: number }) => void) => {
      ipcRenderer.on("osone:setup:event", (_e, ev) => cb(ev));
    },
  },
});
