'use strict';
/**
 * Chrome extensions for Stillwater (PC only).
 *
 * Uses two open-source libraries by Samuel Maddock:
 *  - electron-chrome-extensions: the chrome.* APIs (tabs, popups, toolbar actions…)
 *  - electron-chrome-web-store: "Add to Chrome" on the real Chrome Web Store, plus updates
 * Extensions only run in normal windows — never incognito.
 * If either library is missing, Stillwater still works, just without extensions.
 */
const fs = require('fs');
const path = require('path');
const { BrowserWindow, dialog, nativeImage, webContents: allWebContents } = require('electron');

let ctx = null; // { store, saveStore, PARTITION, ses, uiSession, normalWindow, openWindow, sendTo }
let crx = null;
let cws = null;
let ready = false;
let failed = '';
const pending = new Map(); // request id -> resolve(webContents)
let reqId = 0;

function extApi(ses) { return ses.extensions || ses; } // Electron 36+ moved these to ses.extensions

async function init(options) {
  ctx = options;
  if (!ctx.store.settings.extensions) return;
  let ECE;
  try {
    ({ ElectronChromeExtensions: ECE } = require('electron-chrome-extensions'));
    cws = require('electron-chrome-web-store');
  } catch (err) {
    failed = 'The extension add-ons are not installed yet. Close Stillwater and start it again with Start-Stillwater.bat.';
    console.error('Extensions unavailable:', err.message);
    return;
  }
  try {
    crx = new ECE({
      license: 'GPL-3.0', // Stillwater is personal, non-commercial software
      session: ctx.ses,
      createTab: async (details) => {
        const win = (typeof details.windowId === 'number' && BrowserWindow.fromId(details.windowId)) || ctx.normalWindow();
        if (!win) throw new Error('No Stillwater window');
        const wc = await askUiForTab(win, details.url || 'stillwater://app/newtab.html', details.active !== false);
        return [wc, win];
      },
      selectTab: (wc, win) => ctx.sendTo(win, 'ext:selectTab', { wcId: wc.id }),
      removeTab: (wc, win) => ctx.sendTo(win, 'tab:closeWc', { wcId: wc.id }),
      createWindow: async (details) => {
        const w = ctx.openWindow(details.url || null);
        await new Promise((r) => w.once('ready-to-show', r));
        return w;
      },
      removeWindow: (w) => { if (!w.isDestroyed()) w.close(); },
    });
    // extension icons in the toolbar come from crx:// in the browser window's own session
    ECE.handleCRXProtocol(ctx.uiSession);
    if (ctx.uiSession !== ctx.ses) ECE.handleCRXProtocol(ctx.ses);

    await cws.installChromeWebStore({
      session: ctx.ses,
      beforeInstall: async (d) => {
        const win = (d.browserWindow && !d.browserWindow.isDestroyed() && d.browserWindow) || ctx.normalWindow();
        const perms = [...(d.manifest.permissions || []), ...(d.manifest.host_permissions || [])];
        const nice = perms.length ? `\n\nIt will be able to: ${describePermissions(perms)}` : '';
        const r = await dialog.showMessageBox(win, {
          type: 'question',
          title: 'Add extension',
          message: `Add “${d.localizedName}” to Stillwater?`,
          detail: `Only add extensions you trust — they can see the pages you visit.${nice}`,
          icon: d.icon,
          buttons: ['Cancel', 'Add extension'],
          defaultId: 1,
          cancelId: 0,
        });
        if (r.response === 1) setTimeout(() => notifyAll(`Added ${d.localizedName}`), 1500);
        return { action: r.response === 1 ? 'allow' : 'deny' };
      },
    });
    // switched-off extensions stay installed but not running
    const off = ctx.store.settings.disabledExtensions || {};
    for (const id of Object.keys(off)) {
      try { if (extApi(ctx.ses).getExtension(id)) extApi(ctx.ses).removeExtension(id); } catch { /* ignore */ }
    }
    crx.on('browser-action-popup-created', () => {});
    ready = true;
    // tabs that opened before we were ready
    for (const wc of allWebContents.getAllWebContents()) {
      if (wc.getType() === 'webview' && wc.session === ctx.ses && wc.hostWebContents) {
        addTab(wc, BrowserWindow.fromWebContents(wc.hostWebContents));
      }
    }
    for (const w of BrowserWindow.getAllWindows()) ctx.sendTo(w, 'ext:ready', true);
  } catch (err) {
    failed = 'Extensions could not start: ' + err.message;
    console.error(err);
  }
}

function notifyAll(msg) { for (const w of BrowserWindow.getAllWindows()) ctx.sendTo(w, 'toast', msg); }

function describePermissions(perms) {
  const out = new Set();
  for (const p of perms) {
    if (p === '<all_urls>' || /^\*:\/\/\*\/|^https?:\/\/\*\//.test(p)) out.add('read and change every website you visit');
    else if (p === 'tabs' || p === 'activeTab') out.add('see your open tabs');
    else if (p === 'history') out.add('read your history');
    else if (p === 'bookmarks') out.add('read and change your bookmarks');
    else if (p === 'cookies') out.add('read and change cookies');
    else if (p === 'downloads') out.add('manage downloads');
    else if (p === 'clipboardRead' || p === 'clipboardWrite') out.add('use your clipboard');
    else if (p === 'webRequest' || p === 'declarativeNetRequest') out.add('see or block network requests');
    else if (p === 'storage' || p === 'contextMenus' || p === 'alarms' || p === 'notifications') continue;
    else if (/^https?:\/\//.test(p)) out.add('read and change some websites');
  }
  return out.size ? [...out].join(', ') : 'basic features only';
}

function askUiForTab(win, url, active) {
  return new Promise((resolve, reject) => {
    const req = ++reqId;
    pending.set(req, resolve);
    ctx.sendTo(win, 'ext:createTab', { req, url, active });
    setTimeout(() => { if (pending.delete(req)) reject(new Error('Tab did not open')); }, 15000);
  });
}

function tabCreated(req, wcId) {
  const resolve = pending.get(req);
  if (!resolve) return;
  pending.delete(req);
  const wc = allWebContents.fromId(Number(wcId));
  if (wc) { addTab(wc, wc.hostWebContents ? BrowserWindow.fromWebContents(wc.hostWebContents) : null); resolve(wc); }
}

const added = new WeakSet();
function addTab(wc, win) {
  if (!crx || !ready || !wc || wc.isDestroyed() || !win || added.has(wc)) return;
  if (!wc.session.isPersistent()) return; // never in incognito
  added.add(wc);
  try { crx.addTab(wc, win); } catch (err) { console.error('addTab', err.message); }
}

function selectTab(wc) {
  if (!crx || !ready || !wc || wc.isDestroyed() || !added.has(wc)) return;
  try { crx.selectTab(wc); } catch { /* ignore */ }
}

function contextMenuItems(wc, params) {
  if (!crx || !ready || !added.has(wc)) return [];
  try { return crx.getContextMenuItems(wc, params) || []; } catch { return []; }
}

// ------------------------------------------------------------------ extensions page
function iconFor(ext) {
  try {
    const icons = (ext.manifest && ext.manifest.icons) || {};
    const best = Object.keys(icons).map(Number).sort((a, b) => b - a).find((n) => n <= 128) || Object.keys(icons).map(Number)[0];
    if (best === undefined) return '';
    const file = path.join(ext.path, icons[best]);
    const img = nativeImage.createFromPath(file);
    return img.isEmpty() ? '' : img.resize({ width: 48, height: 48 }).toDataURL();
  } catch { return ''; }
}

function list() {
  const s = ctx.store.settings;
  const base = { on: !!s.extensions, ready, failed, items: [] };
  if (!crx) return base;
  const live = extApi(ctx.ses).getAllExtensions();
  const items = live.map((e) => ({
    id: e.id, name: e.name, version: e.version, description: (e.manifest && e.manifest.description) || '',
    enabled: true, icon: iconFor(e), options: optionsUrl(e),
  }));
  for (const [id, info] of Object.entries(s.disabledExtensions || {})) {
    if (!items.some((i) => i.id === id)) items.push({ id, name: info.name, version: info.version, description: info.description || '', enabled: false, icon: info.icon || '', options: '' });
  }
  base.items = items.sort((a, b) => a.name.localeCompare(b.name));
  return base;
}

function optionsUrl(e) {
  const m = e.manifest || {};
  const page = m.options_page || (m.options_ui && m.options_ui.page);
  return page ? `chrome-extension://${e.id}/${page.replace(/^\//, '')}` : '';
}

async function toggle(id, on) {
  if (!crx) return list();
  const s = ctx.store.settings;
  s.disabledExtensions = s.disabledExtensions || {};
  const api = extApi(ctx.ses);
  if (!on) {
    const e = api.getExtension(id);
    if (e) {
      s.disabledExtensions[id] = { path: e.path, name: e.name, version: e.version, description: (e.manifest || {}).description || '', icon: iconFor(e) };
      api.removeExtension(id);
    }
  } else {
    const info = s.disabledExtensions[id];
    if (info && info.path && fs.existsSync(info.path)) {
      try { await api.loadExtension(info.path); } catch (err) { console.error(err); }
    }
    delete s.disabledExtensions[id];
  }
  ctx.saveStore();
  for (const w of BrowserWindow.getAllWindows()) ctx.sendTo(w, 'ext:changed', true);
  return list();
}

async function remove(id) {
  if (!cws) return list();
  const s = ctx.store.settings;
  try {
    if (s.disabledExtensions && s.disabledExtensions[id]) {
      // reload briefly so the web store library can uninstall it properly
      const info = s.disabledExtensions[id];
      if (info.path && fs.existsSync(info.path)) { try { await extApi(ctx.ses).loadExtension(info.path); } catch { /* ignore */ } }
      delete s.disabledExtensions[id];
      ctx.saveStore();
    }
    await cws.uninstallExtension(id, { session: ctx.ses });
  } catch (err) { console.error('uninstall', err.message); }
  for (const w of BrowserWindow.getAllWindows()) ctx.sendTo(w, 'ext:changed', true);
  return list();
}

module.exports = { init, addTab, selectTab, tabCreated, contextMenuItems, list, toggle, remove, isReady: () => ready };
