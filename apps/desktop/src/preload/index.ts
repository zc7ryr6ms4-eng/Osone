import { contextBridge, ipcRenderer } from "electron";

contextBridge.exposeInMainWorld("osone", {
  getConfig: () => ipcRenderer.invoke("osone:config") as Promise<{ orchestratorUrl: string; clientToken?: string }>,
  cua: {
    revokeAll: () => ipcRenderer.invoke("osone:cua:revoke"),
    status: () => ipcRenderer.invoke("osone:cua:status"),
  },
});
