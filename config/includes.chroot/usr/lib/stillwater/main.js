// Stillwater — a calm, news-free web browser.  Electron main process.
const {
  app, BrowserWindow, session, ipcMain, protocol, net, Menu, MenuItem, clipboard, shell, webContents, dialog,
} = require('electron');
const path = require('path');
const fs = require('fs');
const { pathToFileURL } = require('url');
const Lists = require('./src/blocklists');
const Shield = require('./src/shield');
const GoodNews = require('./src/goodnews');
const Guardian = require('./src/guardian');
const Privacy = require('./src/privacy');
const BlockLog = require('./src/blocklog');
const Extensions = require('./src/extensions');
let blockLog = null;
/** Adds to today's "Blocked today" list (never for incognito tabs). */
function logBlock(kind, host, wc, n = 1) {
  try {
    if (!blockLog || !host) return;
    if (wc && !wc.isDestroyed() && wc.session && !wc.session.isPersistent()) return;
    const page = wc && !wc.isDestroyed() ? hostOfUrl(wc.getURL()).replace(/^www\./, '') : '';
    blockLog.add(kind, host.replace(/^www\./, ''), page.startsWith('app') ? '' : page, n);
  } catch { /* never get in the way of browsing */ }
}
const { domainToUnicode } = require('url');

const PARTITION = 'persist:stillwater';
const INCOGNITO = 'stillwater-incognito'; // no 'persist:' = kept in memory only
const NEWTAB = 'stillwater://app/newtab.html';
const PAGES_DIR = path.join(__dirname, 'pages');

protocol.registerSchemesAsPrivileged([
  { scheme: 'stillwater', privileges: { standard: true, secure: true, supportFetchAPI: true } },
]);

if (!app.requestSingleInstanceLock()) { app.quit(); }

const OWN_TITLEBAR = process.platform === 'win32' || process.platform === 'darwin';
function appIcon() {
  for (const p of [path.join(__dirname, 'build', 'icon.png'), path.join(__dirname, 'assets', 'icon.png')]) {
    if (fs.existsSync(p)) return p;
  }
  return undefined;
}

// ---------------------------------------------------------------- store
const DEFAULTS = {
  settings: {
    shield: true,
    filterMode: 'hide',            // 'hide' | 'blur'
    categories: { politics: true, war: true, money: true, doom: true, brands: true },
    adblock: true,
    searchEngine: 'duckduckgo',
    showBookmarksBar: true,
    restoreTabs: true,
    accent: 'violet',
    name: '',
    blockNewsSearch: true,
    commentCalm: true,
    guardMinutes: 20,
    goodNews: false,
    translate: true,
    guardian: { threats: true, lookalike: true, downloads: true, scam: true, breach: true, impersonation: true, newSite: true },
    trustedSites: [],
    extensions: true,
    sitePerms: {}, // host -> { camera, microphone, location: 'allow' | 'block' }  (missing = ask)
    disabledExtensions: {},
    cleanLinks: true,
    httpsOnly: true,
    dns: 'cloudflare',
    adCosmetic: true,
    ytAds: true,
    noTranslate: [],
    folioInbox: '',
    lastReport: '',
    calmTopics: ['retro games', 'Peak District walks', 'Victorian history', 'pixel art', 'nature documentaries', 'cosy cooking'],
  },
  // Shield modes: switch on automatically at set times. First match wins.
  profiles: [
    { id: 'work', name: 'Work', enabled: false, days: [1, 2, 3, 4, 5], start: '09:00', end: '17:30',
      categories: { politics: true, war: true, money: true, doom: true, brands: true }, mode: 'hide', commentCalm: true, guardMinutes: 10 },
    { id: 'evening', name: 'Evening', enabled: true, days: [0, 1, 2, 3, 4, 5, 6], start: '19:00', end: '23:30',
      categories: { politics: true, war: true, money: true, doom: true, brands: true }, mode: 'swap', commentCalm: true, guardMinutes: 15 },
    { id: 'weekend', name: 'Weekend', enabled: true, days: [0, 6], start: '00:00', end: '24:00',
      categories: { politics: true, war: true, money: true, doom: true, brands: true }, mode: 'swap', commentCalm: false, guardMinutes: 30 },
  ],
  customBlock: [],
  allow: [],
  customKeywords: [],
  exceptions: Lists.defaultExceptions.slice(),
  bookmarks: [
    { title: 'YouTube', url: 'https://www.youtube.com/', folder: '' },
    { title: 'Bedroom Code Studios', url: 'https://bedroomcodestudios.co.uk/', folder: '' },
    { title: 'GitHub', url: 'https://github.com/', folder: '' },
    { title: 'Claude', url: 'https://claude.ai/', folder: '' },
  ],
  bookmarkFolders: [],
  history: [],
  stats: {},
  session: [],
  pauseUntil: 0,
};

let store;
let storePath;
let saveTimer = null;

function loadStore() {
  storePath = path.join(app.getPath('userData'), 'stillwater.json');
  let data = {};
  try { data = JSON.parse(fs.readFileSync(storePath, 'utf8')); } catch { /* first run */ }
  store = { ...structuredClone(DEFAULTS), ...data };
  store.settings = { ...DEFAULTS.settings, ...(data.settings || {}) };
  store.settings.categories = { ...DEFAULTS.settings.categories, ...((data.settings || {}).categories || {}) };
  store.settings.guardian = { ...DEFAULTS.settings.guardian, ...((data.settings || {}).guardian || {}) };
  store.bookmarks = (store.bookmarks || []).map((b) => ({ title: b.title || b.url, url: b.url, folder: b.folder || '' }));
  store.bookmarkFolders = (store.bookmarkFolders || []).filter(Boolean);
  // older versions saved the session as a plain list of tabs
  if (Array.isArray(store.session)) store.session = { tabs: store.session, groups: [] };
  const saved = Array.isArray(data.profiles) ? data.profiles : [];
  store.profiles = DEFAULTS.profiles.map((d) => ({ ...structuredClone(d), ...(saved.find((p) => p.id === d.id) || {}) }));
}

// ---------------------------------------------------------------- Guardian: threat + ad lists
const G = {
  phishing: new Set(), malware: new Set(),
  ads: null, genericCss: '', cssCache: new Map(),
  updated: 0, counts: { phishing: 0, malware: 0, adRules: 0, cosmetic: 0 },
  allowOnce: new Map(), // host -> expiry (after "visit anyway")
  gestures: new Map(), // webContents id -> last click/key time
  scamWcs: new Set(),
};
function guardianDir() { return path.join(app.getPath('userData'), 'guardian'); }

function applyLists(texts) {
  if (texts.phishing) G.phishing = Guardian.parseDomains(texts.phishing);
  if (texts.malware) G.malware = Guardian.parseDomains(texts.malware);
  if (texts.easylist || texts.easyprivacy) {
    let acc = Guardian.parseAdList(texts.easylist || '');
    acc = Guardian.parseAdList(texts.easyprivacy || '', acc);
    G.ads = acc;
    G.trackers = texts.easyprivacy ? Guardian.parseAdList(texts.easyprivacy).block : null;
    G.genericCss = Guardian.cosmeticCss(acc.generic);
    G.cssCache.clear();
  }
  G.counts = {
    phishing: G.phishing.size, malware: G.malware.size,
    adRules: G.ads ? G.ads.block.size : 0, cosmetic: G.ads ? G.ads.generic.size : 0,
  };
}

function loadCachedLists() {
  const texts = {};
  let newest = 0;
  for (const l of [...Guardian.THREAT_LISTS, ...Guardian.AD_LISTS]) {
    const f = path.join(guardianDir(), l.id + '.txt');
    try {
      texts[l.id] = fs.readFileSync(f, 'utf8');
      newest = Math.max(newest, fs.statSync(f).mtimeMs);
    } catch { /* not downloaded yet */ }
  }
  applyLists(texts);
  G.updated = newest;
}

let refreshing = false;
async function refreshLists(force = false) {
  if (refreshing || (!force && Date.now() - G.updated < 6 * 3600e3)) return;
  refreshing = true;
  const ses = session.fromPartition(PARTITION);
  const texts = {};
  fs.mkdirSync(guardianDir(), { recursive: true });
  for (const l of [...Guardian.THREAT_LISTS, ...Guardian.AD_LISTS]) {
    for (const u of l.urls) {
      try {
        const r = await ses.fetch(u, { bypassCustomProtocolHandlers: true });
        if (!r.ok) continue;
        const t = await r.text();
        if (t.length < 200) continue;
        texts[l.id] = t;
        fs.writeFileSync(path.join(guardianDir(), l.id + '.txt'), t);
        break;
      } catch { /* try the mirror */ }
    }
  }
  if (Object.keys(texts).length) {
    // keep lists we couldn't refresh this time
    for (const l of [...Guardian.THREAT_LISTS, ...Guardian.AD_LISTS]) {
      if (!texts[l.id]) { try { texts[l.id] = fs.readFileSync(path.join(guardianDir(), l.id + '.txt'), 'utf8'); } catch { /* none */ } }
    }
    applyLists(texts);
    G.updated = Date.now();
    sendUI('state', publicState());
  }
  refreshing = false;
}

function hostOfUrl(u) { try { return new URL(u).hostname.toLowerCase(); } catch { return ''; } }

/** Is this page dangerous? Returns { kind, brand?, real? } or null. */
function threatFor(url) {
  const g = store.settings.guardian;
  const host = hostOfUrl(url);
  if (!host || !/^https?:/i.test(url)) return null;
  const allowed = G.allowOnce.get(host);
  if (allowed && allowed > Date.now()) return null;
  if (g.threats) {
    if (Guardian.inSet(host, G.malware)) return { kind: 'malware' };
    if (Guardian.inSet(host, G.phishing)) return { kind: 'phishing' };
  }
  if (g.lookalike) {
    const hit = Guardian.lookalike(domainToUnicode(host) || host);
    if (hit) return { kind: 'lookalike', brand: hit.brand, real: hit.real };
  }
  return null;
}
function dangerUrl(url, t) {
  const q = new URLSearchParams({ u: url, k: t.kind, b: t.brand || '', r: t.real || '' });
  return `stillwater://app/danger.html?${q}`;
}

/** Ad or tracker request? (never blocks the site you're actually on) */
function isAdRequest(url, pageUrl) {
  if (Shield.isAd(url)) return true;
  if (!G.ads) return false;
  const host = hostOfUrl(url);
  if (!host) return false;
  const page = hostOfUrl(pageUrl);
  if (page && Guardian.registrable(page) === Guardian.registrable(host)) return false;
  if (Guardian.inSet(host, G.ads.allow)) return false;
  if (page && Guardian.inSet(page, G.ads.noGeneric)) return false;
  return !!Guardian.inSet(host, G.ads.block);
}

/** CSS that hides ad spaces on this page (generic + site rules, minus the site's exceptions). */
function cosmeticFor(host) {
  if (!G.ads || !store.settings.adblock || !store.settings.adCosmetic || !host) return '';
  if (G.cssCache.has(host)) return G.cssCache.get(host);
  const exceptions = new Set();
  let h = host;
  for (;;) {
    (G.ads.siteAllow.get(h) || []).forEach((x) => exceptions.add(x));
    const i = h.indexOf('.');
    if (i < 0) break;
    h = h.slice(i + 1);
  }
  const generic = Guardian.inSet(host, G.ads.noGeneric) ? ''
    : exceptions.size ? Guardian.cosmeticCss([...G.ads.generic].filter((x) => !exceptions.has(x))) : G.genericCss;
  const site = Guardian.cosmeticCss(Guardian.siteSelectors(G.ads, host).filter((x) => !exceptions.has(x)));
  const css = generic + '\n' + site;
  if (G.cssCache.size > 200) G.cssCache.clear();
  G.cssCache.set(host, css);
  return css;
}

const RISKY = /\.(exe|msi|msix|bat|cmd|com|scr|pif|vbs|vbe|js|jse|wsf|wsh|ps1|psm1|hta|cpl|jar|apk|appx|dll|reg|lnk|iso|img|vhd|dmg|pkg|msp)$/i;

// ---------------------------------------------------------------- privacy: https-only, private DNS, breach check
const upgraded = new Map(); // https url we upgraded to -> { http, t }
const httpOk = new Set(); // hosts you chose to visit without https (this session)
const pwnedCache = new Map(); // 5-char prefix -> Map(suffix -> count), memory only

function applyDns() {
  const p = Privacy.DNS_PROVIDERS[store.settings.dns];
  try {
    if (p) app.configureHostResolver({ secureDnsMode: 'secure', secureDnsServers: [p.url] });
    else app.configureHostResolver({ secureDnsMode: 'automatic' });
  } catch (err) { console.error('DNS', err); }
}

function insecureUrl(httpUrl, why) {
  return `stillwater://app/insecure.html?${new URLSearchParams({ u: httpUrl, w: why })}`;
}

// ---- how old is a website? (RDAP — the modern WHOIS). Scam sites are usually days old.
const ageCache = new Map(); // registrable domain -> days (or -1)
async function domainAgeDays(host) {
  const reg = Guardian.registrable(host);
  if (ageCache.has(reg)) return ageCache.get(reg);
  let days = -1;
  try {
    const r = await session.fromPartition(PARTITION).fetch(`https://rdap.org/domain/${encodeURIComponent(reg)}`, {
      headers: { Accept: 'application/rdap+json, application/json' },
    });
    if (r.ok) {
      const j = await r.json();
      const ev = (j.events || []).find((x) => /^registration$/i.test(x.eventAction));
      if (ev && ev.eventDate) days = Math.max(0, Math.floor((Date.now() - Date.parse(ev.eventDate)) / 864e5));
    }
  } catch { /* unknown */ }
  if (ageCache.size > 500) ageCache.clear();
  ageCache.set(reg, days);
  return days;
}
function isTrusted(host) {
  const reg = host ? Guardian.registrable(host) : '';
  return !!reg && (store.settings.trustedSites || []).includes(reg);
}

// ---- per-site permissions (camera, microphone, location)
function permKinds(permission, details) {
  if (permission === 'geolocation') return ['location'];
  if (permission === 'media') {
    const t = (details && details.mediaTypes) || [];
    const out = [];
    if (t.includes('video') || (details && details.mediaType === 'video')) out.push('camera');
    if (t.includes('audio') || (details && details.mediaType === 'audio')) out.push('microphone');
    return out.length ? out : ['camera', 'microphone'];
  }
  return [];
}
function sitePerm(host, kind) {
  const p = (store.settings.sitePerms || {})[host];
  return (p && p[kind]) || 'ask';
}
function setSitePerm(host, kind, value) {
  const all = store.settings.sitePerms || (store.settings.sitePerms = {});
  const p = all[host] || (all[host] = {});
  if (value === 'ask') delete p[kind]; else p[kind] = value;
  if (!Object.keys(p).length) delete all[host];
  saveStore();
}
const permAsks = new Map();
let permId = 0;
const sessionPerms = new Map(); // incognito answers, forgotten when the app closes
function askPermission(wc, host, kinds, incognito) {
  return new Promise((resolve) => {
    const owner = hostOf(wc);
    if (!owner) return resolve(false);
    const key = host + '|' + kinds.join(',');
    if (incognito && sessionPerms.has(key)) return resolve(sessionPerms.get(key));
    const id = ++permId;
    permAsks.set(id, { resolve, host, kinds, incognito, key });
    sendTo(owner, 'perm:ask', { id, host, kinds, wcId: wc.id });
    setTimeout(() => { const a = permAsks.get(id); if (a) { permAsks.delete(id); a.resolve(false); } }, 60e3);
  });
}

// ---- certificate details for the padlock
const tls = require('tls');
const certCache = new Map();
function certFor(host) {
  const c = certCache.get(host);
  if (c && Date.now() - c.t < 10 * 60e3) return Promise.resolve(c.v);
  return new Promise((resolve) => {
    let done = false;
    const finish = (v) => { if (done) return; done = true; certCache.set(host, { t: Date.now(), v }); resolve(v); };
    try {
      const sock = tls.connect({ host, port: 443, servername: host, rejectUnauthorized: false, timeout: 5000 }, () => {
        const pc = sock.getPeerCertificate();
        const name = (o) => (o && (o.O || o.CN)) || '';
        finish(pc && pc.valid_to ? {
          valid: sock.authorized, error: sock.authorized ? '' : String(sock.authorizationError || ''),
          issuer: name(pc.issuer), subject: (pc.subject && pc.subject.CN) || host, owner: (pc.subject && pc.subject.O) || '',
          from: Date.parse(pc.valid_from), to: Date.parse(pc.valid_to),
        } : null);
        sock.end();
      });
      sock.on('error', () => finish(null));
      sock.on('timeout', () => { sock.destroy(); finish(null); });
    } catch { finish(null); }
  });
}

async function pwnedCount(hash) {
  if (!/^[0-9A-F]{40}$/.test(hash)) return 0;
  const prefix = hash.slice(0, 5);
  const suffix = hash.slice(5);
  let map = pwnedCache.get(prefix);
  if (!map) {
    const r = await session.fromPartition(PARTITION).fetch(`https://api.pwnedpasswords.com/range/${prefix}`, {
      headers: { 'Add-Padding': 'true', 'User-Agent': 'Stillwater-browser' },
    });
    if (!r.ok) return 0;
    map = new Map();
    for (const line of (await r.text()).split(/\r?\n/)) {
      const [suf, n] = line.trim().split(':');
      if (suf && Number(n) > 0) map.set(suf, Number(n));
    }
    if (pwnedCache.size > 50) pwnedCache.clear();
    pwnedCache.set(prefix, map);
  }
  return map.get(suffix) || 0;
}

// ---------------------------------------------------------------- shield modes
function toMin(t) {
  const m = /^(\d{1,2}):(\d{2})$/.exec(String(t || ''));
  return m ? Math.min(1440, Number(m[1]) * 60 + Number(m[2])) : 0;
}
function activeProfile(d = new Date()) {
  const day = d.getDay();
  const mins = d.getHours() * 60 + d.getMinutes();
  for (const p of store.profiles || []) {
    if (!p.enabled || !Array.isArray(p.days)) continue;
    const s = toMin(p.start);
    const e = toMin(p.end);
    const on = s <= e
      ? p.days.includes(day) && mins >= s && mins < e
      : (p.days.includes(day) && mins >= s) || (p.days.includes((day + 6) % 7) && mins < e); // runs past midnight
    if (on) return p;
  }
  return null;
}
/** Settings in force right now: your normal settings, or the active mode's. */
function effective() {
  const s = store.settings;
  const p = activeProfile();
  if (!p) return { profile: null, categories: s.categories, mode: s.filterMode, commentCalm: s.commentCalm, guardMinutes: s.guardMinutes };
  return {
    profile: { id: p.id, name: p.name, end: p.end },
    categories: { ...s.categories, ...(p.categories || {}) },
    mode: p.mode, commentCalm: p.commentCalm, guardMinutes: p.guardMinutes,
  };
}
let lastProfileId;
function checkProfile() {
  const p = activeProfile();
  const id = p ? p.id : null;
  if (lastProfileId !== undefined && id !== lastProfileId) {
    broadcastFilter();
    sendUI('toast', p ? `${p.name} mode is on` : 'Back to your normal shield');
  }
  lastProfileId = id;
}

function cleanBookmarks(list, folders) {
  const fset = new Set((folders || []).map((f) => String(f).trim().slice(0, 40)).filter(Boolean));
  const bms = (list || [])
    .filter((b) => b && typeof b.url === 'string' && /^(https?:|stillwater:)/i.test(b.url))
    .slice(0, 5000)
    .map((b) => ({ title: String(b.title || b.url).slice(0, 300), url: b.url.slice(0, 4000), folder: fset.has(b.folder) ? b.folder : '' }));
  return { bookmarks: bms, folders: [...fset] };
}

function saveStore() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    try {
      fs.mkdirSync(path.dirname(storePath), { recursive: true });
      fs.writeFileSync(storePath + '.tmp', JSON.stringify(store));
      fs.renameSync(storePath + '.tmp', storePath);
    } catch (e) { console.error('save failed', e); }
  }, 400);
}

function today() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

function bump(kind, n = 1) {
  const k = today();
  const s = (store.stats[k] = store.stats[k] || { sites: 0, headlines: 0, ads: 0 });
  s[kind] = (s[kind] || 0) + n;
  if (kind === 'threats' && Date.now() - (bump.lastThreatToast || 0) > 15e3) {
    bump.lastThreatToast = Date.now();
    sendUI('toast', 'Guardian blocked something dangerous');
  }
  if (kind === 'nudges') sendUI('toast', 'Doomscroll guard: time for a breather');
  const keys = Object.keys(store.stats).sort();
  while (keys.length > 90) delete store.stats[keys.shift()];
  saveStore();
  sendUI('stats:changed', statsSummary());
}

function statsSummary() {
  const days = [];
  for (let i = 6; i >= 0; i--) {
    const d = new Date(Date.now() - i * 864e5);
    const k = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
    days.push({ date: k, ...(store.stats[k] || { sites: 0, headlines: 0, ads: 0 }) });
  }
  const total = Object.values(store.stats).reduce(
    (a, s) => ({ sites: a.sites + (s.sites || 0), headlines: a.headlines + (s.headlines || 0), ads: a.ads + (s.ads || 0) }),
    { sites: 0, headlines: 0, ads: 0 });
  const t = store.stats[today()] || {};
  const time = Object.entries(t.time || {}).sort((a, b) => b[1] - a[1]);
  const day = {
    total: time.reduce((a, [, v]) => a + v, 0),
    sites: time.slice(0, 6).map(([host, secs]) => ({ host, secs })),
    nudges: t.nudges || 0,
  };
  return { today: days[6], week: days, total, day };
}

function addTime(host, secs) {
  const k = today();
  const s = (store.stats[k] = store.stats[k] || { sites: 0, headlines: 0, ads: 0 });
  s.time = s.time || {};
  s.time[host] = (s.time[host] || 0) + secs;
  // keep the per-site list tidy
  const keys = Object.keys(s.time);
  if (keys.length > 300) {
    keys.sort((a, b) => s.time[a] - s.time[b]).slice(0, keys.length - 300).forEach((h) => delete s.time[h]);
  }
  saveStore();
}

function shieldActive() {
  return store.settings.shield && Date.now() > (store.pauseUntil || 0);
}

function publicState() {
  const { history, stats, session: _s, ...rest } = store;
  return {
    ...rest, shieldActive: shieldActive(), topics: topicMeta(), stats: statsSummary(), activeProfile: effective().profile,
    listCounts: { domains: Lists.newsDomains.length, paths: Lists.newsPaths.length, ads: Lists.adDomains.length },
    guardianInfo: { ...G.counts, updated: G.updated },
    dnsProviders: Object.fromEntries(Object.entries(Privacy.DNS_PROVIDERS).map(([k, v]) => [k, { name: v.name, note: v.note }])),
  };
}

function topicMeta() {
  return Object.fromEntries(Object.entries(Lists.topics).map(([k, t]) => [k, { label: t.label, desc: t.desc, count: t.words.length }]));
}

// ---------------------------------------------------------------- windows
// Several windows can be open: normal ones and incognito ones.
const windows = new Map(); // BrowserWindow id -> { win, incognito }
let win = null;            // the "primary" normal window (owns the saved session)

function infoOf(bw) { return bw ? windows.get(bw.id) : null; }

/** The browser window that owns this webContents (a UI page or a tab inside one). */
function hostOf(wc) {
  if (!wc || wc.isDestroyed()) return null;
  const owner = wc.getType() === 'webview' ? wc.hostWebContents : wc;
  return owner ? BrowserWindow.fromWebContents(owner) : null;
}

function sendTo(bw, channel, payload) {
  if (bw && !bw.isDestroyed()) bw.webContents.send(channel, payload);
}
/** Send to every window. */
function sendUI(channel, payload) {
  for (const { win: w } of windows.values()) sendTo(w, channel, payload);
}
function isIncognitoWc(wc) {
  const info = infoOf(hostOf(wc));
  return !!(info && info.incognito);
}

function broadcastFilter() {
  for (const wc of webContents.getAllWebContents()) {
    if (wc.getType() === 'webview' && !wc.isDestroyed()) wc.send('filter:refresh');
  }
  sendUI('state', publicState());
}

function createWindow({ incognito = false, url = null } = {}) {
  const bg = incognito ? '#100b1f' : '#0c0b14';
  const w = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 760,
    minHeight: 480,
    show: false,
    backgroundColor: bg,
    title: incognito ? 'Stillwater — Incognito' : 'Stillwater',
    icon: appIcon(),
    // Windows/Mac: tabs sit in the title bar. Linux (Keystone): the desktop draws the title bar.
    ...(OWN_TITLEBAR ? {
      titleBarStyle: 'hidden',
      titleBarOverlay: { color: bg, symbolColor: '#c4b5fd', height: 44 },
    } : { autoHideMenuBar: true }),
    webPreferences: {
      preload: path.join(__dirname, 'src', 'preload.js'),
      webviewTag: true,
      contextIsolation: true,
      nodeIntegration: false,
      spellcheck: true,
    },
  });
  windows.set(w.id, { win: w, incognito });
  if (!incognito && !win) win = w;
  const query = {};
  if (incognito) query.incognito = '1';
  if (url) query.open = url;
  if (w !== win && !incognito) query.fresh = '1'; // extra normal windows don't restore the session
  w.loadFile(path.join(__dirname, 'ui', 'index.html'), { query });
  w.once('ready-to-show', () => w.show());

  w.webContents.on('will-attach-webview', (e, wp, params) => {
    delete wp.preloadURL;
    wp.preload = path.join(__dirname, 'src', 'page-preload.js');
    wp.nodeIntegration = false;
    wp.contextIsolation = true;
    wp.sandbox = true;
    params.partition = incognito ? INCOGNITO : PARTITION;
    const ok = incognito ? /^(https?:|stillwater:|about:)/i : /^(https?:|stillwater:|about:|chrome-extension:)/i;
    if (!ok.test(params.src || '')) e.preventDefault();
  });

  w.webContents.on('did-attach-webview', (_e, guest) => { if (!incognito) Extensions.addTab(guest, w); });
  w.webContents.on('before-input-event', (e, input) => handleShortcut(e, input, w));
  // mouse back/forward buttons
  w.on('app-command', (_e, cmd) => {
    if (cmd === 'browser-backward') sendTo(w, 'cmd', 'back');
    if (cmd === 'browser-forward') sendTo(w, 'cmd', 'forward');
  });
  w.on('enter-full-screen', () => sendTo(w, 'fullscreen', true));
  w.on('leave-full-screen', () => sendTo(w, 'fullscreen', false));
  // stop the UI page itself from navigating away (e.g. a dropped file)
  w.webContents.on('will-navigate', (e) => e.preventDefault());

  const id = w.id;
  w.on('closed', () => {
    windows.delete(id);
    if (win === w) win = [...windows.values()].find((x) => !x.incognito)?.win || null;
    // last incognito window gone: wipe everything it stored
    if (incognito && ![...windows.values()].some((x) => x.incognito)) {
      const ses = session.fromPartition(INCOGNITO);
      ses.clearStorageData().catch(() => {});
      ses.clearCache().catch(() => {});
      ses.clearAuthCache().catch(() => {});
    }
  });
  return w;
}

// ---------------------------------------------------------------- shortcuts
function shortcutFor(input) {
  if (input.type !== 'keyDown') return null;
  const ctrl = input.control || input.meta;
  const k = (input.key || '').toLowerCase();
  if (ctrl && input.shift) {
    if (k === 't') return 'reopenTab';
    if (k === 'tab') return 'prevTab';
    if (k === 'r') return 'hardReload';
    if (k === 'b') return 'toggleBookmarksBar';
    if (k === 'f') return 'zenMode';
    if (k === 'delete') return 'clearData';
    if (k === 's') return 'shieldPanel';
    if (k === '+') return 'zoomIn';
    if (k === 'n') return 'incognitoWindow';
    if (k === 'o') return 'bookmarkManager';
    if (k === 'g') return 'groupTab';
  }
  if (ctrl && !input.shift) {
    const map = {
      t: 'newTab', w: 'closeTab', l: 'focusAddress', r: 'reload', f: 'find', d: 'bookmark',
      h: 'history', j: 'downloads', k: 'palette', p: 'print', '=': 'zoomIn', '+': 'zoomIn',
      '-': 'zoomOut', '0': 'zoomReset', tab: 'nextTab', e: 'focusAddress', n: 'newWindow',
    };
    if (map[k]) return map[k];
    if (/^[1-9]$/.test(k)) return 'tab' + k;
  }
  if (input.alt && !ctrl) {
    if (k === 'arrowleft') return 'back';
    if (k === 'arrowright') return 'forward';
    if (k === 'home') return 'home';
  }
  if (!ctrl && !input.alt) {
    if (k === 'f5') return 'reload';
    if (k === 'f11') return 'fullscreen';
    if (k === 'f12') return 'devtools';
    if (k === 'f6') return 'focusAddress';
    if (k === 'f9') return 'reader';
  }
  return null;
}

function handleShortcut(e, input, w) {
  const cmd = shortcutFor(input);
  if (cmd === 'newWindow' || cmd === 'incognitoWindow') {
    e.preventDefault();
    createWindow({ incognito: cmd === 'incognitoWindow' });
    return;
  }
  if (cmd) { e.preventDefault(); sendTo(w, 'cmd', cmd); return; }
  if (input.type === 'keyDown' && input.key === 'Escape') sendTo(w, 'cmd', 'escape');
}

// ---------------------------------------------------------------- web contents (tabs)
app.on('web-contents-created', (_e, contents) => {
  if (contents.getType() !== 'webview') return;

  contents.setWindowOpenHandler(({ url, disposition }) => {
    if (/^(https?:|about:blank)/i.test(url) || (/^chrome-extension:/i.test(url) && contents.session.isPersistent())) {
      sendTo(hostOf(contents), 'tab:open', { url, background: disposition === 'background-tab' });
    }
    return { action: 'deny' };
  });

  // Web pages may never navigate into the browser's own pages.
  const guardInternal = (e, url) => {
    const target = typeof url === 'string' ? url : e.url;
    if (/^stillwater:/i.test(target || '') && !/^stillwater:/i.test(contents.getURL())) e.preventDefault();
  };
  contents.on('will-navigate', guardInternal);
  contents.on('will-redirect', guardInternal);

  contents.on('before-input-event', (e, input) => handleShortcut(e, input, hostOf(contents)));
  contents.on('context-menu', (_e, params) => showContextMenu(contents, params));
  // ad blocker: hide empty ad spaces
  contents.on('dom-ready', () => {
    try {
      const css = cosmeticFor(hostOfUrl(contents.getURL()));
      if (css.trim()) contents.insertCSS(css, { cssOrigin: 'user' }).catch(() => {});
    } catch { /* ignore */ }
  });
  // HTTPS-only: the secure version didn't work
  contents.on('did-navigate', (_e, url) => upgraded.delete(url));
  contents.on('did-fail-load', (_e, code, _desc, url, isMain) => {
    if (!isMain || code === -3) return;
    const up = upgraded.get(url);
    if (!up) return;
    upgraded.delete(url);
    contents.loadURL(insecureUrl(up.http, 'fail'));
  });
  contents.on('did-start-navigation', (e, _url, _inPage, isMain) => {
    if (e.isMainFrame ?? isMain) G.scamWcs.delete(contents.id);
  });
  // scam pages trap you with "are you sure you want to leave?" — let you leave
  contents.on('will-prevent-unload', (e) => { if (G.scamWcs.has(contents.id)) e.preventDefault(); });
  contents.on('destroyed', () => { G.gestures.delete(contents.id); G.scamWcs.delete(contents.id); });
});

function showContextMenu(wc, p) {
  const t = [];
  const host = hostOf(wc);
  const incognito = isIncognitoWc(wc);
  const openTab = (url, background) => sendTo(host, 'tab:open', { url, background });
  if (p.linkURL && /^https?:/i.test(p.linkURL)) {
    t.push(
      { label: 'Open link in new tab', click: () => openTab(p.linkURL, false) },
      { label: 'Open link in background tab', click: () => openTab(p.linkURL, true) },
      incognito
        ? { label: 'Open link in new window', click: () => createWindow({ url: p.linkURL }) }
        : { label: 'Open link in incognito window', click: () => createWindow({ incognito: true, url: p.linkURL }) },
      { label: 'Copy link address', click: () => clipboard.writeText((store.settings.cleanLinks && Privacy.cleanUrl(p.linkURL)) || p.linkURL) },
      { type: 'separator' });
  }
  if (p.mediaType === 'image' && p.srcURL) {
    t.push(
      { label: 'Open image in new tab', click: () => openTab(p.srcURL, false) },
      { label: 'Save image as…', click: () => { G.gestures.set(wc.id, Date.now()); wc.downloadURL(p.srcURL); } },
      { label: 'Copy image', click: () => wc.copyImageAt(p.x, p.y) },
      { label: 'Copy image address', click: () => clipboard.writeText(p.srcURL) },
      { label: 'Clip image to Folio', click: () => clipToFolio(wc, { image: p.srcURL }) },
      { type: 'separator' });
  }
  if (p.isEditable) {
    t.push({ role: 'undo' }, { role: 'redo' }, { type: 'separator' }, { role: 'cut' }, { role: 'copy' },
      { role: 'paste' }, { role: 'pasteAndMatchStyle' }, { role: 'selectAll' }, { type: 'separator' });
    if (p.misspelledWord && p.dictionarySuggestions.length) {
      t.unshift(...p.dictionarySuggestions.slice(0, 4).map((s) => ({ label: s, click: () => wc.replaceMisspelling(s) })), { type: 'separator' });
    }
  } else if (p.selectionText && p.selectionText.trim()) {
    const sel = p.selectionText.trim();
    const short = sel.length > 28 ? sel.slice(0, 28) + '…' : sel;
    t.push({ role: 'copy' },
      { label: `Search for “${short}”`, click: () => openTab(searchUrl(sel), false) },
      { label: 'Clip to Folio', click: () => clipToFolio(wc, { text: sel }) },
      { label: 'Hide headlines containing this', click: () => { addKeyword(sel); } },
      { type: 'separator' });
  }
  t.push(
    { label: 'Back', enabled: wc.navigationHistory.canGoBack(), click: () => wc.navigationHistory.goBack() },
    { label: 'Forward', enabled: wc.navigationHistory.canGoForward(), click: () => wc.navigationHistory.goForward() },
    { label: 'Reload', click: () => wc.reload() },
    { type: 'separator' });
  const pageUrl = wc.getURL();
  if (/^https?:/i.test(pageUrl)) {
    const site = new URL(pageUrl).hostname.replace(/^www\./, '');
    t.push({ label: 'Reading mode', click: () => sendTo(host, 'cmd', 'reader') });
    t.push({ label: 'Translate to English', click: () => wc.loadURL(translateUrl(pageUrl)) });
    t.push({ label: 'Clip page to Folio', click: () => clipToFolio(wc, {}) });
    t.push({ label: `Block ${site} forever`, click: () => { addBlock(site); wc.reload(); } }, { type: 'separator' });
  }
  t.push({ label: 'Inspect', click: () => { wc.inspectElement(p.x, p.y); } });
  const menu = Menu.buildFromTemplate(t);
  const extItems = Extensions.contextMenuItems(wc, p);
  if (extItems.length) {
    menu.insert(menu.items.length - 1, new MenuItem({ type: 'separator' }));
    extItems.forEach((it) => menu.insert(menu.items.length - 1, it));
  }
  menu.popup({ window: host || undefined });
}

function translateUrl(u) {
  return 'https://translate.google.com/translate?sl=auto&tl=en&u=' + encodeURIComponent(u);
}

// ---------------------------------------------------------------- Clip to Folio
// Clips land as Markdown files (plus any image) in Folio's inbox folder.
function folioInbox() {
  return store.settings.folioInbox || path.join(app.getPath('documents'), 'Folio', 'Inbox');
}
function safeName(s) {
  return String(s || 'Clip').replace(/[\\/:*?"<>|\r\n\t]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 60) || 'Clip';
}
async function clipToFolio(wc, { text = '', image = '' }) {
  const host = hostOf(wc);
  try {
    const dir = folioInbox();
    fs.mkdirSync(dir, { recursive: true });
    const url = wc.getURL();
    const title = wc.getTitle() || url;
    const now = new Date();
    const stamp = `${today()} ${String(now.getHours()).padStart(2, '0')}-${String(now.getMinutes()).padStart(2, '0')}-${String(now.getSeconds()).padStart(2, '0')}`;
    const base = `${stamp} ${safeName(title)}`;
    let imageLine = '';
    if (image) {
      const res = await wc.session.fetch(image);
      if (!res.ok) throw new Error('image ' + res.status);
      const type = res.headers.get('content-type') || '';
      const ext = (/image\/(png|jpeg|jpg|gif|webp|svg\+xml|avif)/.exec(type)?.[1] || 'png').replace('jpeg', 'jpg').replace('svg+xml', 'svg');
      const imgName = `${base}.${ext}`;
      fs.writeFileSync(path.join(dir, imgName), Buffer.from(await res.arrayBuffer()));
      imageLine = `![](${encodeURI(imgName)})\n\n`;
    }
    let body = text;
    if (!text && !image) {
      // whole page: grab the description so the clip says what the page is
      body = await wc.executeJavaScript(`(document.querySelector('meta[name="description"],meta[property="og:description"]')||{}).content||''`).catch(() => '');
    }
    const quote = body ? body.trim().split(/\r?\n/).map((l) => '> ' + l).join('\n') + '\n\n' : '';
    const md = `---\ntitle: ${JSON.stringify(title)}\nsource: ${url}\nclipped: ${now.toISOString()}\nfrom: Stillwater\n---\n\n# ${title}\n\n${quote}${imageLine}[Open source page](${url})\n`;
    fs.writeFileSync(path.join(dir, `${base}.md`), md);
    sendTo(host, 'toast', 'Clipped to Folio');
  } catch (e) {
    console.error(e);
    sendTo(host, 'toast', 'Couldn’t clip that — check the Folio inbox folder in Settings');
  }
}

function addKeyword(word) {
  const w = String(word).trim().toLowerCase().slice(0, 60);
  if (!w || store.customKeywords.includes(w)) return;
  store.customKeywords.push(w);
  saveStore();
  broadcastFilter();
  sendUI('toast', `Hiding headlines that mention “${w}”`);
}

function addBlock(rule) {
  const r = Shield.normaliseRule(rule);
  if (!r || store.customBlock.includes(r)) return;
  store.customBlock.push(r);
  store.allow = store.allow.filter((a) => a !== r);
  saveStore();
  broadcastFilter();
  sendUI('toast', `${r} is now blocked`);
}

const ENGINES = {
  duckduckgo: 'https://duckduckgo.com/?q=%s',
  google: 'https://www.google.com/search?q=%s',
  bing: 'https://www.bing.com/search?q=%s',
  brave: 'https://search.brave.com/search?q=%s',
  ecosia: 'https://www.ecosia.org/search?q=%s',
};
function searchUrl(q) {
  return (ENGINES[store.settings.searchEngine] || ENGINES.duckduckgo).replace('%s', encodeURIComponent(q));
}

// ---------------------------------------------------------------- session: blocking, protocol, downloads
function setupSession(ses) {

  ses.protocol.handle('stillwater', (req) => {
    const u = new URL(req.url);
    const rel = decodeURIComponent(u.pathname).replace(/^[/\\]+/, '') || 'newtab.html';
    const file = path.normalize(path.join(PAGES_DIR, rel));
    if (!file.startsWith(PAGES_DIR) || !fs.existsSync(file)) return new Response('Not found', { status: 404 });
    return net.fetch(pathToFileURL(file).toString());
  });

  ses.webRequest.onBeforeRequest({ urls: ['http://*/*', 'https://*/*'] }, (d, cb) => {
    try {
      // Guardian first: dangerous sites are stopped even when the news shield is paused
      if (d.resourceType === 'mainFrame' && d.method === 'GET') {
        // tracking-link cleaner
        if (store.settings.cleanLinks) {
          const clean = Privacy.cleanUrl(d.url);
          if (clean && clean !== d.url) {
            bump('links');
            logBlock('link', hostOfUrl(d.url), d.webContents || webContents.fromId(d.webContentsId));
            return cb({ redirectURL: clean });
          }
        }
        // HTTPS-only
        if (store.settings.httpsOnly && d.url.startsWith('http://')) {
          const h = hostOfUrl(d.url);
          if (h && !Privacy.isLocal(h) && !httpOk.has(h)) {
            const https = 'https://' + d.url.slice(7);
            const prev = upgraded.get(https);
            const wc = d.webContents || webContents.fromId(d.webContentsId);
            if (prev && Date.now() - prev.t < 10e3) {
              // the site sent us back to http: it has no secure version
              upgraded.delete(https);
              cb({ cancel: true });
              if (wc && !wc.isDestroyed()) setTimeout(() => { if (!wc.isDestroyed()) wc.loadURL(insecureUrl(d.url, 'redirect')); }, 0);
              return;
            }
            upgraded.set(https, { http: d.url, t: Date.now() });
            if (upgraded.size > 200) upgraded.delete(upgraded.keys().next().value);
            return cb({ redirectURL: https });
          }
        }
      }
      if (d.resourceType === 'mainFrame') {
        const t = threatFor(d.url);
        if (t) {
          cb({ cancel: true });
          bump('threats');
          const wc = d.webContents || webContents.fromId(d.webContentsId);
          logBlock('danger', hostOfUrl(d.url), wc);
          if (wc && !wc.isDestroyed()) setTimeout(() => { if (!wc.isDestroyed()) wc.loadURL(dangerUrl(d.url, t)); }, 0);
          return;
        }
      } else if (store.settings.guardian.threats) {
        const h = hostOfUrl(d.url);
        if (h && Guardian.inSet(h, G.malware)) { bump('threats'); logBlock('danger', h, d.webContents); return cb({ cancel: true }); }
      }
      if (shieldActive()) {
        const rule = Shield.checkNews(d.url, store);
        if (rule && (d.resourceType === 'mainFrame' || d.resourceType === 'subFrame')) {
          cb({ cancel: true });
          logBlock('news', hostOfUrl(d.url), d.webContents || webContents.fromId(d.webContentsId));
          if (d.resourceType === 'mainFrame') {
            bump('sites');
            const wc = d.webContents || webContents.fromId(d.webContentsId);
            const target = `stillwater://app/blocked.html?u=${encodeURIComponent(d.url)}&r=${encodeURIComponent(rule)}`;
            if (wc && !wc.isDestroyed()) setTimeout(() => { if (!wc.isDestroyed()) wc.loadURL(target); }, 0);
          }
          return;
        }
      }
      const pageUrl = (d.webContents && !d.webContents.isDestroyed()) ? d.webContents.getURL() : (d.referrer || '');
      if (store.settings.adblock && d.resourceType !== 'mainFrame' && isAdRequest(d.url, pageUrl)) {
        bump('ads');
        const ah = hostOfUrl(d.url);
        logBlock(BlockLog.kindFor(ah, G.trackers, Guardian.inSet), ah, d.webContents);
        return cb({ cancel: true });
      }
    } catch (e) { console.error(e); }
    cb({});
  });

  // A friendlier user agent (some sites treat "Electron" oddly)
  const ua = ses.getUserAgent().replace(/\s?Electron\/[\d.]+/, '').replace(/\s?stillwater-browser\/[\d.]+/i, '');
  ses.setUserAgent(ua);

  ses.setPermissionRequestHandler((wc, permission, cb, details) => {
    // notifications are refused: scam and spam sites love them
    if (['fullscreen', 'clipboard-sanitized-write', 'pointerLock'].includes(permission)) return cb(true);
    const kinds = permKinds(permission, details);
    if (!kinds.length) return cb(false);
    const host = hostOfUrl((details && details.requestingUrl) || (wc && !wc.isDestroyed() ? wc.getURL() : ''));
    if (!host) return cb(false);
    const saved = kinds.map((k) => sitePerm(host, k));
    if (saved.includes('block')) return cb(false);
    if (saved.every((v) => v === 'allow')) return cb(true);
    askPermission(wc, host, kinds.filter((k, i) => saved[i] !== 'allow'), !ses.isPersistent()).then(cb);
  });
  ses.setPermissionCheckHandler((wc, permission, origin, details) => {
    if (['fullscreen', 'clipboard-sanitized-write', 'pointerLock'].includes(permission)) return true;
    const kinds = permKinds(permission, details);
    const host = hostOfUrl(origin || (wc && !wc.isDestroyed() ? wc.getURL() : ''));
    return !!kinds.length && !!host && kinds.every((k) => sitePerm(host, k) === 'allow');
  });

  ses.on('will-download', (_e, item, wc) => {
    const owner = hostOf(wc) || win;
    const id = ++dlId;
    const dir = app.getPath('downloads');
    const base = item.getFilename();
    let target = path.join(dir, base);
    const ext = path.extname(base);
    let i = 1;
    while (fs.existsSync(target)) target = path.join(dir, `${path.basename(base, ext)} (${i++})${ext}`);
    item.setSavePath(target);
    // ---- Guardian download guard
    const g = store.settings.guardian;
    const srcHost = hostOfUrl(item.getURL());
    if (g.threats && srcHost && (Guardian.inSet(srcHost, G.malware) || Guardian.inSet(srcHost, G.phishing))) {
      item.cancel();
      bump('threats');
      logBlock('danger', srcHost, wc);
      sendTo(owner, 'toast', `Blocked a download from a dangerous site (${srcHost})`);
      return;
    }
    const lastClick = (wc && G.gestures.get(wc.id)) || 0;
    const unasked = Date.now() - lastClick > 4000;
    const risky = RISKY.test(base);
    if (g.downloads && (unasked || risky)) {
      item.pause();
      pendingDownloads.set(id, item);
      const pageHost = wc && !wc.isDestroyed() ? hostOfUrl(wc.getURL()) : '';
      sendTo(owner, 'dl:confirm', { id, file: path.basename(target), host: srcHost || pageHost, page: pageHost, unasked, risky, size: item.getTotalBytes() });
      setTimeout(() => { if (pendingDownloads.has(id)) { pendingDownloads.delete(id); try { item.cancel(); } catch { /* gone */ } } }, 120e3);
    }
    const send = (state) => sendTo(owner, 'dl:update', {
      id, state, file: path.basename(target), path: target,
      received: item.getReceivedBytes(), total: item.getTotalBytes(),
    });
    downloads.set(id, item);
    if (!pendingDownloads.has(id)) {
      send('progressing');
      sendTo(owner, 'toast', `Downloading ${path.basename(target)}`);
    }
    item.on('updated', (_ev, state) => send(state === 'interrupted' ? 'interrupted' : item.isPaused() ? 'paused' : 'progressing'));
    item.once('done', (_ev, state) => { send(state); downloads.delete(id); });
  });
}
const downloads = new Map();
const pendingDownloads = new Map();
let dlId = 0;

// ---------------------------------------------------------------- IPC
function fromInternal(e) {
  try { return /^stillwater:/i.test(e.sender.getURL()); } catch { return false; }
}
function fromUI(e) {
  const bw = BrowserWindow.fromWebContents(e.sender);
  return !!(bw && windows.has(bw.id) && e.sender === bw.webContents);
}
function senderIncognito(e) {
  const info = infoOf(BrowserWindow.fromWebContents(e.sender));
  return !!(info && info.incognito);
}
const READER_JS = fs.readFileSync(path.join(PAGES_DIR, 'reader.js'), 'utf8');

function registerIpc() {
  // --- browser UI
  ipcMain.handle('state:get', (e) => {
    if (!fromUI(e)) return null;
    const primary = BrowserWindow.fromWebContents(e.sender) === win;
    return { ...publicState(), incognito: senderIncognito(e), session: primary ? store.session : { tabs: [], groups: [] } };
  });
  ipcMain.handle('win:new', (e, opts) => { if (fromUI(e)) createWindow({ incognito: !!(opts && opts.incognito), url: opts && opts.url }); });
  ipcMain.handle('reader:source', () => READER_JS);
  ipcMain.handle('bookmarks:set', (e, { bookmarks, folders }) => {
    if (!fromUI(e)) return;
    const c = cleanBookmarks(bookmarks, folders);
    store.bookmarks = c.bookmarks;
    store.bookmarkFolders = c.folders;
    saveStore();
    sendUI('state', publicState());
    return publicState();
  });
  ipcMain.handle('settings:set', (e, patch) => {
    if (!fromUI(e)) return;
    const next = { ...store.settings, ...patch };
    if (patch.categories) next.categories = { ...store.settings.categories, ...patch.categories };
    const dnsChanged = 'dns' in patch && patch.dns !== store.settings.dns;
    store.settings = next;
    saveStore();
    if (dnsChanged) applyDns();
    broadcastFilter();
    return publicState();
  });
  ipcMain.handle('list:set', (e, { key, value }) => {
    if (!fromUI(e)) return;
    if (!['customBlock', 'allow', 'customKeywords', 'exceptions'].includes(key)) return;
    if (key === 'customBlock' || key === 'allow') value = [...new Set(value.map(Shield.normaliseRule).filter(Boolean))];
    if (key === 'customKeywords' || key === 'exceptions') value = [...new Set(value.map((v) => String(v).trim().toLowerCase()).filter(Boolean))];
    store[key] = value;
    saveStore();
    broadcastFilter();
    return publicState();
  });
  ipcMain.handle('shield:pause', (e, minutes) => {
    if (!fromUI(e)) return;
    store.pauseUntil = Date.now() + Math.min(60, Math.max(1, minutes)) * 60e3;
    saveStore();
    broadcastFilter();
    setTimeout(() => broadcastFilter(), store.pauseUntil - Date.now() + 500);
    return publicState();
  });
  ipcMain.handle('shield:resume', (e) => {
    if (!fromUI(e)) return;
    store.pauseUntil = 0;
    store.settings.shield = true;
    saveStore();
    broadcastFilter();
    return publicState();
  });
  ipcMain.handle('shield:check', (_e, url) => (shieldActive() ? Shield.checkNews(url, store) : null));
  ipcMain.handle('block:add', (e, rule) => { if (fromUI(e)) addBlock(rule); return publicState(); });
  ipcMain.handle('search:url', (_e, q) => searchUrl(q));
  ipcMain.handle('session:save', (e, data) => {
    if (!fromUI(e) || BrowserWindow.fromWebContents(e.sender) !== win) return;
    const tabs = ((data && data.tabs) || []).filter((t) => /^(https?:|stillwater:)/.test(t.url)).slice(0, 80)
      .map((t) => ({ url: t.url, title: String(t.title || '').slice(0, 300), group: t.group || null }));
    const groups = ((data && data.groups) || []).slice(0, 40)
      .map((g) => ({ id: String(g.id), name: String(g.name || '').slice(0, 40), color: String(g.color || 'violet'), collapsed: !!g.collapsed }));
    store.session = { tabs, groups };
    saveStore();
  });
  ipcMain.handle('history:add', (e, { url, title }) => {
    if (!fromUI(e) || senderIncognito(e) || !/^https?:/i.test(url)) return;
    const now = Date.now();
    const last = store.history[0];
    if (last && last.url === url && now - last.t < 30 * 60e3) {
      if (title) last.title = title;
      last.t = now;
    } else {
      store.history.unshift({ url, title: title || url, t: now });
      if (store.history.length > 6000) store.history.length = 6000;
    }
    saveStore();
  });
  ipcMain.handle('history:title', (e, { url, title }) => {
    if (!fromUI(e) || senderIncognito(e)) return;
    const h = store.history.find((x) => x.url === url);
    if (h && title) { h.title = title; saveStore(); }
  });
  ipcMain.handle('history:suggest', (_e, q) => suggest(q));

  ipcMain.handle('dl:open', (e, p) => { if (fromUI(e)) shell.openPath(p); });
  ipcMain.handle('dl:show', (e, p) => { if (fromUI(e)) shell.showItemInFolder(p); });
  ipcMain.handle('dl:cancel', (e, id) => { if (fromUI(e)) downloads.get(id)?.cancel(); });
  ipcMain.handle('dl:folder', (e) => { if (fromUI(e)) shell.openPath(app.getPath('downloads')); });

  ipcMain.handle('win:fullscreen', (e) => {
    const bw = BrowserWindow.fromWebContents(e.sender);
    if (fromUI(e) && bw) bw.setFullScreen(!bw.isFullScreen());
  });
  ipcMain.handle('data:clear', async (e, what) => {
    if (!fromUI(e)) return;
    const ses = session.fromPartition(PARTITION);
    if (what.includes('history')) store.history = [];
    if (what.includes('cache')) await ses.clearCache();
    if (what.includes('cookies')) await ses.clearStorageData();
    saveStore();
    return true;
  });

  // --- page filter (any web page) — read-only config + counters
  ipcMain.on('filter:config', (e, url) => {
    const cfg = Shield.filterConfig(store, url, effective(), ENGINES[store.settings.searchEngine] || ENGINES.duckduckgo);
    cfg.adblock = !!store.settings.adblock;
    cfg.ytAds = !!store.settings.ytAds;
    cfg.scamGuard = !!store.settings.guardian.scam;
    cfg.breachCheck = !!store.settings.guardian.breach;
    cfg.impersonation = !!store.settings.guardian.impersonation;
    cfg.newSite = !!store.settings.guardian.newSite;
    cfg.trusted = isTrusted(hostOfUrl(url));
    e.returnValue = cfg;
  });
  ipcMain.on('filter:time', (e, d) => {
    if (isIncognitoWc(e.sender) || !d) return;
    const secs = Math.max(0, Math.min(120, Number(d.secs) || 0));
    const h = String(d.host || '').toLowerCase().slice(0, 100);
    if (secs && h) addTime(h, secs);
  });
  ipcMain.on('filter:nudge', () => bump('nudges'));
  ipcMain.on('filter:gesture', (e) => { G.gestures.set(e.sender.id, Date.now()); });
  ipcMain.on('filter:scam', (e) => {
    G.scamWcs.add(e.sender.id);
    bump('threats');
    logBlock('danger', hostOfUrl(e.sender.getURL()), e.sender);
  });
  ipcMain.on('filter:ads', (e, n) => {
    const k = Math.max(0, Math.min(20, Number(n) || 0));
    bump('ads', k);
    if (k) logBlock('ad', 'YouTube video ads', e.sender, k);
  });
  // ---- site info padlock
  ipcMain.handle('perm:answer', (e, { id, allow, remember }) => {
    if (!fromUI(e)) return;
    const a = permAsks.get(id);
    if (!a) return;
    permAsks.delete(id);
    if (remember && !a.incognito) a.kinds.forEach((k) => setSitePerm(a.host, k, allow ? 'allow' : 'block'));
    if (a.incognito) sessionPerms.set(a.key, !!allow);
    a.resolve(!!allow);
  });
  ipcMain.handle('site:info', async (e, wcId) => {
    if (!fromUI(e)) return null;
    const wc = webContents.fromId(Number(wcId));
    if (!wc || wc.isDestroyed()) return null;
    const url = wc.getURL();
    const host = hostOfUrl(url);
    const info = { url, host, secure: url.startsWith('https:'), web: /^https?:/.test(url), incognito: !wc.session.isPersistent() };
    if (!info.web) return info;
    const p = (store.settings.sitePerms || {})[host] || {};
    info.perms = { camera: p.camera || 'ask', microphone: p.microphone || 'ask', location: p.location || 'ask' };
    info.trusted = isTrusted(host);
    info.reg = Guardian.registrable(host);
    try { info.cookies = (await wc.session.cookies.get({ domain: info.reg })).length; } catch { info.cookies = 0; }
    // what Stillwater blocked on this site today
    const short = host.replace(/^www\./, '');
    const counts = { ad: 0, tracker: 0, companies: 0 };
    if (blockLog && !info.incognito) {
      for (const it of blockLog.view().items) {
        if ((it.kind === 'ad' || it.kind === 'tracker') && it.pages.includes(short)) { counts[it.kind] += it.count; counts.companies++; }
      }
    }
    info.blocked = counts;
    info.cert = info.secure ? await certFor(host) : null;
    return info;
  });
  ipcMain.handle('site:setPerm', (e, { host, kind, value }) => {
    if (!fromUI(e) || !['camera', 'microphone', 'location'].includes(kind) || !['ask', 'allow', 'block'].includes(value)) return;
    setSitePerm(String(host), kind, value);
  });
  ipcMain.handle('site:clear', async (e, wcId) => {
    if (!fromUI(e)) return false;
    const wc = webContents.fromId(Number(wcId));
    if (!wc || wc.isDestroyed()) return false;
    const url = wc.getURL();
    const host = hostOfUrl(url);
    if (!host) return false;
    const reg = Guardian.registrable(host);
    const ses = wc.session;
    try {
      for (const c of await ses.cookies.get({ domain: reg })) {
        const d = c.domain.replace(/^\./, '');
        await ses.cookies.remove(`${c.secure ? 'https' : 'http'}://${d}${c.path || '/'}`, c.name).catch(() => {});
      }
    } catch { /* ignore */ }
    const origins = new Set([new URL(url).origin, `https://${reg}`, `https://www.${reg}`]);
    for (const origin of origins) {
      try { await ses.clearStorageData({ origin, storages: ['localstorage', 'indexdb', 'serviceworkers', 'cachestorage', 'filesystem', 'websql', 'shadercache'] }); } catch { /* ignore */ }
    }
    wc.reload();
    return true;
  });
  ipcMain.handle('site:untrust', (e, host) => {
    if (!fromUI(e)) return;
    const reg = Guardian.registrable(String(host));
    store.settings.trustedSites = (store.settings.trustedSites || []).filter((x) => x !== reg);
    saveStore();
  });

  // ---- extensions
  ipcMain.on('ext:tabActive', (e, wcId) => { if (fromUI(e)) Extensions.selectTab(webContents.fromId(Number(wcId))); });
  ipcMain.on('ext:tabCreated', (e, { req, wcId }) => { if (fromUI(e)) Extensions.tabCreated(req, wcId); });
  ipcMain.handle('internal:extList', (e) => (fromInternal(e) ? Extensions.list() : null));
  ipcMain.handle('internal:extToggle', (e, { id, on }) => (fromInternal(e) ? Extensions.toggle(id, !!on) : null));
  ipcMain.handle('internal:extRemove', (e, id) => (fromInternal(e) ? Extensions.remove(id) : null));
  ipcMain.handle('internal:extSetEnabled', (e, on) => {
    if (!fromInternal(e)) return;
    store.settings.extensions = !!on;
    saveStore();
    return true;
  });
  ipcMain.handle('internal:blockLog', (e) => (fromInternal(e) && blockLog ? blockLog.view() : null));
  ipcMain.handle('dl:decide', (e, { id, allow }) => {
    if (!fromUI(e)) return;
    const item = pendingDownloads.get(id);
    if (!item) return;
    pendingDownloads.delete(id);
    if (allow) item.resume(); else item.cancel();
  });
  ipcMain.handle('guardian:refresh', async (e) => {
    if (!fromUI(e)) return;
    await refreshLists(true);
    return publicState();
  });
  ipcMain.handle('filter:domainAge', async (e) => {
    const h = hostOfUrl(e.sender.getURL());
    if (!store.settings.guardian.newSite || !h || Privacy.isLocal(h) || isTrusted(h)) return -1;
    const d = await domainAgeDays(h);
    if (d >= 0 && d < 30) bump('threats');
    return d;
  });
  ipcMain.on('filter:trust', (e) => {
    const h = hostOfUrl(e.sender.getURL());
    if (!h) return;
    const reg = Guardian.registrable(h);
    const list = store.settings.trustedSites || [];
    if (!list.includes(reg)) { store.settings.trustedSites = [...list, reg]; saveStore(); }
    G.scamWcs.delete(e.sender.id);
    sendTo(hostOf(e.sender), 'toast', `You trust ${reg} — Stillwater won't warn about it again`);
  });
  ipcMain.handle('filter:pwned', async (_e, hash) => {
    if (!store.settings.guardian.breach) return 0;
    try {
      const n = await pwnedCount(String(hash || ''));
      if (n > 0) bump('leaked');
      return n;
    } catch { return 0; }
  });
  ipcMain.handle('internal:allowHttp', (e, url) => {
    if (!fromInternal(e) || !/^stillwater:\/\/app\/insecure\.html/.test(e.sender.getURL())) return;
    const h = hostOfUrl(url);
    if (h && url.startsWith('http://')) httpOk.add(h);
  });
  ipcMain.handle('internal:allowOnce', (e, url) => {
    if (!fromInternal(e) || !/^stillwater:\/\/app\/danger\.html/.test(e.sender.getURL())) return;
    const h = hostOfUrl(url);
    if (h) G.allowOnce.set(h, Date.now() + 30 * 60e3);
  });
  ipcMain.on('filter:neverTranslate', (_e, h) => {
    const site = String(h || '').toLowerCase().slice(0, 100);
    if (site && !store.settings.noTranslate.includes(site)) { store.settings.noTranslate.push(site); saveStore(); broadcastFilter(); }
  });
  ipcMain.handle('report:due', (e) => {
    if (!fromUI(e) || senderIncognito(e) || BrowserWindow.fromWebContents(e.sender) !== win) return false;
    const d = new Date();
    const dow = d.getDay(); // Sunday = 0; also catch up on Monday/Tuesday if missed
    if (![0, 1, 2].includes(dow)) return false;
    const sunday = new Date(d.getTime() - (dow === 0 ? 0 : dow) * 864e5);
    const key = `${sunday.getFullYear()}-${String(sunday.getMonth() + 1).padStart(2, '0')}-${String(sunday.getDate()).padStart(2, '0')}`;
    if (store.settings.lastReport === key) return false;
    const hasData = Object.keys(store.stats).length >= 2;
    store.settings.lastReport = key;
    saveStore();
    return hasData;
  });
  ipcMain.handle('folio:pick', async (e) => {
    if (!fromUI(e)) return;
    const bw = BrowserWindow.fromWebContents(e.sender);
    const r = await dialog.showOpenDialog(bw, { title: 'Choose Folio’s inbox folder', defaultPath: folioInbox(), properties: ['openDirectory', 'createDirectory'] });
    if (r.canceled || !r.filePaths[0]) return publicState();
    store.settings.folioInbox = r.filePaths[0];
    saveStore();
    return publicState();
  });
  ipcMain.handle('folio:open', (e) => {
    if (!fromUI(e)) return;
    fs.mkdirSync(folioInbox(), { recursive: true });
    shell.openPath(folioInbox());
  });
  ipcMain.handle('page:clip', (e, wcId) => {
    if (!fromUI(e)) return;
    const wc = webContents.fromId(wcId);
    if (wc) clipToFolio(wc, {});
  });
  ipcMain.handle('page:translate', (e, wcId) => {
    if (!fromUI(e)) return;
    const wc = webContents.fromId(wcId);
    if (wc && /^https?:/.test(wc.getURL())) wc.loadURL(translateUrl(wc.getURL()));
  });
  ipcMain.on('filter:closeTab', (e) => sendTo(hostOf(e.sender), 'tab:closeWc', { wcId: e.sender.id }));
  ipcMain.handle('profiles:set', (e, list) => {
    if (!fromUI(e) || !Array.isArray(list)) return;
    store.profiles = store.profiles.map((p) => {
      const n = list.find((x) => x && x.id === p.id);
      if (!n) return p;
      return {
        ...p,
        enabled: !!n.enabled,
        days: (Array.isArray(n.days) ? n.days : p.days).map(Number).filter((x) => x >= 0 && x <= 6),
        start: /^\d{1,2}:\d{2}$/.test(n.start) ? n.start : p.start,
        end: /^\d{1,2}:\d{2}$/.test(n.end) ? n.end : p.end,
        categories: { ...p.categories, ...(n.categories || {}) },
        mode: ['hide', 'blur', 'swap'].includes(n.mode) ? n.mode : p.mode,
        commentCalm: !!n.commentCalm,
        guardMinutes: Math.max(0, Math.min(120, Number(n.guardMinutes) || 0)),
      };
    });
    saveStore();
    lastProfileId = activeProfile()?.id ?? null;
    broadcastFilter();
    return publicState();
  });
  ipcMain.on('filter:hidden', (e, n) => {
    const count = Math.max(0, Math.min(500, Number(n) || 0));
    if (!count) return;
    bump('headlines', count);
    sendTo(hostOf(e.sender), 'tab:hidden', { wcId: e.sender.id, n: count });
  });

  // --- internal pages (stillwater://) only
  ipcMain.handle('internal:home', (e) => {
    if (!fromInternal(e)) return null;
    return {
      name: store.settings.name,
      accent: store.settings.accent,
      bookmarks: store.bookmarks.filter((b) => !b.folder).slice(0, 10),
      top: isIncognitoWc(e.sender) ? [] : topSites(),
      stats: statsSummary(),
      shieldActive: shieldActive(),
      pauseUntil: store.pauseUntil,
      profile: effective().profile,
      day: isIncognitoWc(e.sender) ? null : statsSummary().day,
      goodNews: !!store.settings.goodNews,
    };
  });
  ipcMain.handle('internal:search', (e, q) => (fromInternal(e) ? searchUrl(q) : null));
  ipcMain.handle('internal:history', (e, q) => {
    if (!fromInternal(e)) return [];
    if (isIncognitoWc(e.sender)) return [];
    const s = String(q || '').toLowerCase();
    return (s ? store.history.filter((h) => (h.title + ' ' + h.url).toLowerCase().includes(s)) : store.history).slice(0, 1500);
  });
  ipcMain.handle('internal:historyRemove', (e, t) => {
    if (!fromInternal(e)) return;
    store.history = store.history.filter((h) => h.t !== t);
    saveStore();
  });
  ipcMain.handle('internal:historyClear', (e) => {
    if (!fromInternal(e)) return;
    store.history = [];
    saveStore();
  });
  ipcMain.handle('internal:accent', (e) => (fromInternal(e) ? store.settings.accent : null));
  ipcMain.handle('internal:goodNews', async (e) => {
    if (!fromInternal(e)) return null;
    const ses = e.sender.session;
    const items = await GoodNews.getGoodNews(async (u) => {
      const r = await ses.fetch(u, { headers: { 'User-Agent': ses.getUserAgent() } });
      if (!r.ok) throw new Error(String(r.status));
      return r.text();
    });
    const cfg = Shield.filterConfig(store, 'https://stillwater.local/', effective());
    // never show items from sites on the shield
    const safe = items.filter((it) => !Shield.checkNews(it.link, store));
    return { items: safe, words: cfg.words, exceptions: cfg.exceptions };
  });
  ipcMain.handle('internal:setGoodNews', (e, on) => {
    if (!fromInternal(e)) return;
    store.settings.goodNews = !!on;
    saveStore();
    sendUI('state', publicState());
  });
  ipcMain.handle('internal:weekReport', (e) => {
    if (!fromInternal(e)) return null;
    const key = (t) => { const d = new Date(t); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };
    const dayData = (k) => {
      const s = store.stats[k] || {};
      const secs = Object.values(s.time || {}).reduce((a, v) => a + v, 0);
      return { date: k, secs, sites: s.sites || 0, headlines: s.headlines || 0, ads: s.ads || 0, nudges: s.nudges || 0, time: s.time || {} };
    };
    const days = [];
    for (let i = 6; i >= 0; i--) days.push(dayData(key(Date.now() - i * 864e5)));
    const prevDays = [];
    for (let i = 13; i >= 7; i--) prevDays.push(dayData(key(Date.now() - i * 864e5)));
    const per = {};
    days.forEach((d) => Object.entries(d.time).forEach(([h, v]) => { per[h] = (per[h] || 0) + v; }));
    const top = Object.entries(per).sort((a, b) => b[1] - a[1]).slice(0, 8).map(([host, secs]) => ({ host, secs }));
    return {
      days: days.map(({ time, ...d }) => d),
      top,
      prev: { secs: prevDays.reduce((a, d) => a + d.secs, 0), headlines: prevDays.reduce((a, d) => a + d.headlines, 0) },
    };
  });
  ipcMain.handle('internal:bookmarks', (e) => (fromInternal(e) ? { bookmarks: store.bookmarks, folders: store.bookmarkFolders } : null));
  ipcMain.handle('internal:saveBookmarks', (e, { bookmarks, folders }) => {
    if (!fromInternal(e)) return;
    const c = cleanBookmarks(bookmarks, folders);
    store.bookmarks = c.bookmarks;
    store.bookmarkFolders = c.folders;
    saveStore();
    sendUI('state', publicState());
  });
}

function topSites() {
  const counts = new Map();
  for (const h of store.history.slice(0, 3000)) {
    let host;
    try { host = new URL(h.url).hostname.replace(/^www\./, ''); } catch { continue; }
    const c = counts.get(host) || { host, url: new URL(h.url).origin + '/', n: 0, title: host };
    c.n++;
    counts.set(host, c);
  }
  return [...counts.values()].sort((a, b) => b.n - a.n).slice(0, 8);
}

function suggest(q) {
  const s = String(q || '').toLowerCase().trim();
  if (!s) return [];
  const out = [];
  const seen = new Set();
  const add = (type, title, url) => {
    if (seen.has(url) || out.length >= 7) return;
    seen.add(url);
    out.push({ type, title, url });
  };
  for (const b of store.bookmarks) if ((b.title + ' ' + b.url).toLowerCase().includes(s)) add('bookmark', b.title, b.url);
  const scored = new Map();
  for (const h of store.history) {
    const hay = (h.title + ' ' + h.url).toLowerCase();
    if (!hay.includes(s)) continue;
    const cur = scored.get(h.url);
    const bonus = h.url.replace(/^https?:\/\/(www\.)?/, '').startsWith(s) ? 20 : 0;
    if (cur) cur.score += 1; else scored.set(h.url, { ...h, score: 1 + bonus });
  }
  [...scored.values()].sort((a, b) => b.score - a.score).forEach((h) => add('history', h.title, h.url));
  return out;
}

// ---------------------------------------------------------------- lifecycle
app.on('second-instance', (_e, argv) => {
  if (argv.includes('--incognito')) { createWindow({ incognito: true }); return; }
  if (!win) { createWindow({ url: argv.find((a) => /^https?:\/\//i.test(a)) || null }); return; }
  if (win.isMinimized()) win.restore();
  win.focus();
  const url = argv.find((a) => /^https?:\/\//i.test(a));
  if (url) sendTo(win, 'tab:open', { url, background: false });
});

app.whenReady().then(() => {
  app.setAppUserModelId('uk.co.bedroomcodestudios.stillwater');
  loadStore();
  Menu.setApplicationMenu(null);
  setupSession(session.fromPartition(PARTITION));
  setupSession(session.fromPartition(INCOGNITO));
  Extensions.init({
    store, saveStore, PARTITION,
    ses: session.fromPartition(PARTITION),
    uiSession: session.defaultSession,
    normalWindow: () => win,
    openWindow: (url) => createWindow({ url }),
    sendTo,
  });
  blockLog = new BlockLog(path.join(app.getPath('userData'), 'blocked-today.json'));
  registerIpc();
  applyDns();
  loadCachedLists();
  setTimeout(() => refreshLists(), 4000);
  setInterval(() => refreshLists(), 3600e3);
  checkProfile();
  setInterval(checkProfile, 30e3);
  const startUrl = process.argv.slice(1).find((a) => /^https?:\/\//i.test(a));
  createWindow({ url: startUrl || null });
  if (process.argv.includes('--incognito')) createWindow({ incognito: true });
});

app.on('window-all-closed', () => {
  clearTimeout(saveTimer);
  try { fs.writeFileSync(storePath, JSON.stringify(store)); } catch { /* ignore */ }
  app.quit();
});

module.exports = { NEWTAB };
