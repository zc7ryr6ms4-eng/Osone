import { contextBridge, ipcRenderer } from "electron";

contextBridge.exposeInMainWorld("osone", {
  getConfig: () => ipcRenderer.invoke("osone:config") as Promise<{ orchestratorUrl: string; clientToken?: string; version?: string }>,
  cua: {
    revokeAll: () => ipcRenderer.invoke("osone:cua:revoke"),
    status: () => ipcRenderer.invoke("osone:cua:status"),
  },
  setup: {
    start: () => ipcRenderer.invoke("osone:setup:start"),
    launch: () => ipcRenderer.invoke("osone:setup:launch"),
    onEvent: (cb: (ev: { type: string; text?: string; code?: number }) => void) => {
      ipcRenderer.on("osone:setup:event", (_e, ev) => cb(ev));
    },
  },
});
