// Bridge for the browser's own UI (tabs, toolbar, panels).
const { contextBridge, ipcRenderer } = require('electron');

const invoke = (ch) => (...args) => ipcRenderer.invoke(ch, ...args);
const on = (ch) => (fn) => ipcRenderer.on(ch, (_e, payload) => fn(payload));

contextBridge.exposeInMainWorld('sw', {
  getState: invoke('state:get'),
  setSettings: invoke('settings:set'),
  setList: (key, value) => ipcRenderer.invoke('list:set', { key, value }),
  pause: invoke('shield:pause'),
  resume: invoke('shield:resume'),
  check: invoke('shield:check'),
  addBlock: invoke('block:add'),
  searchUrl: invoke('search:url'),
  saveSession: invoke('session:save'),
  addHistory: (url, title) => ipcRenderer.invoke('history:add', { url, title }),
  setHistoryTitle: (url, title) => ipcRenderer.invoke('history:title', { url, title }),
  suggest: invoke('history:suggest'),
  dlOpen: invoke('dl:open'),
  dlShow: invoke('dl:show'),
  dlCancel: invoke('dl:cancel'),
  dlFolder: invoke('dl:folder'),
  fullscreen: invoke('win:fullscreen'),
  newWindow: invoke('win:new'),
  readerSource: invoke('reader:source'),
  setProfiles: invoke('profiles:set'),
  reportDue: invoke('report:due'),
  dlDecide: (id, allow) => ipcRenderer.invoke('dl:decide', { id, allow }),
  onDlConfirm: on('dl:confirm'),
  refreshGuardian: invoke('guardian:refresh'),
  pickFolio: invoke('folio:pick'),
  openFolio: invoke('folio:open'),
  clipPage: invoke('page:clip'),
  translatePage: invoke('page:translate'),
  onCloseWc: on('tab:closeWc'),
  setBookmarks: (bookmarks, folders) => ipcRenderer.invoke('bookmarks:set', { bookmarks, folders }),
  clearData: invoke('data:clear'),
  onCmd: on('cmd'),
  onOpenTab: on('tab:open'),
  siteInfo: (wcId) => ipcRenderer.invoke('site:info', wcId),
  setSitePerm: (host, kind, value) => ipcRenderer.invoke('site:setPerm', { host, kind, value }),
  clearSite: (wcId) => ipcRenderer.invoke('site:clear', wcId),
  untrustSite: (host) => ipcRenderer.invoke('site:untrust', host),
  onPermAsk: on('perm:ask'),
  permAnswer: (id, allow, remember) => ipcRenderer.invoke('perm:answer', { id, allow, remember }),
  // Chrome extensions (talks straight to the extension library's toolbar API)
  ext: {
    getState: () => ipcRenderer.invoke('crx-msg-remote', 'persist:stillwater', 'browserAction.getState'),
    activate: (details) => ipcRenderer.invoke('crx-msg-remote', 'persist:stillwater', 'browserAction.activate', details),
    observe: (fn) => {
      ipcRenderer.invoke('crx-msg-remote', 'persist:stillwater', 'browserAction.addObserver').catch(() => {});
      ipcRenderer.on('browserAction.update', () => fn());
    },
    tabActive: (wcId) => ipcRenderer.send('ext:tabActive', wcId),
    tabCreated: (req, wcId) => ipcRenderer.send('ext:tabCreated', { req, wcId }),
    onCreateTab: on('ext:createTab'),
    onSelectTab: on('ext:selectTab'),
    onReady: on('ext:ready'),
    onChanged: on('ext:changed'),
  },
  onHidden: on('tab:hidden'),
  onState: on('state'),
  onStats: on('stats:changed'),
  onDownload: on('dl:update'),
  onToast: on('toast'),
  onFullscreen: on('fullscreen'),
  platform: process.platform,
});
