const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('projetPlus', {
  checkForUpdates: () => ipcRenderer.invoke('projet-plus:check-updates'),
});
