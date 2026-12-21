const { contextBridge, ipcRenderer } = require('electron');
contextBridge.exposeInMainWorld('tvb', {
  state: () => ipcRenderer.invoke('desktop:state'),
  action: (action) => ipcRenderer.invoke('desktop:action', action),
  copy: (kind) => ipcRenderer.invoke('desktop:copy', kind),
  autostart: (enabled) => ipcRenderer.invoke('desktop:autostart', enabled),
  dismissPassword: () => ipcRenderer.invoke('desktop:dismiss'),
  onState: (callback) => {
    const listener = (_event, state) => callback(state);
    ipcRenderer.on('desktop:state', listener);
    return () => ipcRenderer.removeListener('desktop:state', listener);
  },
  onPage: (callback) => ipcRenderer.on('desktop:page', (_event, page) => callback(page)),
});
