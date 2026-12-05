// Stillwater shield engine — pure logic, no Electron, so it can be unit-tested with plain Node.
const Lists = require('./blocklists');

function hostMatches(host, domain) {
  return host === domain || host.endsWith('.' + domain);
}

// Normalise anything a user might type ("https://www.Foo.com/news/") into "foo.com/news"
function normaliseRule(input) {
  let s = String(input || '').trim().toLowerCase();
  if (!s) return '';
  s = s.replace(/^[a-z]+:\/\//, '').replace(/^www\./, '').split(/[?#]/)[0].replace(/\/+$/, '');
  return s;
}

function matchRule(u, rule) {
  const slash = rule.indexOf('/');
  const host = slash === -1 ? rule : rule.slice(0, slash);
  const pathPart = slash === -1 ? '' : rule.slice(slash); // starts with '/'
  const h = u.hostname.toLowerCase();
  if (!hostMatches(h, host)) return false;
  if (!pathPart) return true;
  const p = u.pathname.toLowerCase().replace(/\/+$/, '');
  return p === pathPart || p.startsWith(pathPart + '/');
}

function parse(url) {
  try { return new URL(url); } catch { return null; }
}

/**
 * Returns the rule that blocks this URL, or null.
 * @param {string} url
 * @param {{customBlock:string[], allow:string[]}} store
 */
function checkNews(url, store) {
  const u = parse(url);
  if (!u || !/^https?:$/.test(u.protocol)) return null;
  const host = u.hostname.toLowerCase();
  // Google Translate's proxy (www-bbc-co-uk.translate.goog) must not be a way round the shield
  if (host.endsWith('.translate.goog')) {
    const orig = host.slice(0, -'.translate.goog'.length).replace(/--/g, '\u0000').replace(/-/g, '.').replace(/\u0000/g, '-');
    return checkNews(`https://${orig}${u.pathname}`, store);
  }
  if (/(^|\.)translate\.google\.[a-z.]+$/.test(host) && u.searchParams.get('u')) return checkNews(u.searchParams.get('u'), store);
  if ((store.allow || []).some((r) => matchRule(u, r))) return null;
  for (const d of Lists.newsDomains) if (hostMatches(host, d)) return d;
  for (const r of Lists.newsPaths) if (matchRule(u, r)) return r;
  for (const r of store.customBlock || []) if (r && matchRule(u, r)) return r;
  for (const q of Lists.newsQueries) {
    if (!q.host.test(host)) continue;
    if (q.param && u.searchParams.get(q.param) === q.value) return host + ' news search';
    if (q.path && (u.pathname === q.path || u.pathname.startsWith(q.path + '/'))) return host + q.path;
  }
  return null;
}

function isAd(url) {
  const u = parse(url);
  if (!u) return false;
  const host = u.hostname.toLowerCase();
  return Lists.adDomains.some((d) => hostMatches(host, d));
}

function escapeWord(w) {
  const star = w.endsWith('*');
  let core = w.replace(/\*$/, '').trim();
  core = core.replace(/[.+?^${}()|[\]\\]/g, '\\$&').replace(/\s+/g, '\\s+');
  // word boundaries only where the edge is a word character
  const startB = /^[a-z0-9]/i.test(w) ? '\\b' : '';
  const endB = star ? '[\\w\'’-]*' : (/[a-z0-9]$/i.test(core) ? '\\b' : '');
  return startB + core + endB;
}

function buildPattern(words) {
  const clean = [...new Set(words.map((w) => String(w).trim().toLowerCase()).filter(Boolean))];
  if (!clean.length) return null;
  // longest first so multi-word phrases win
  clean.sort((a, b) => b.length - a.length);
  return clean.map(escapeWord).join('|');
}

/** Everything the page filter needs, as plain data (sent across IPC). `eff` = effective settings (mode-aware). */
function filterConfig(store, pageUrl, eff, searchTpl) {
  const s = store.settings;
  const e = eff || { categories: s.categories, mode: s.filterMode, commentCalm: s.commentCalm, guardMinutes: s.guardMinutes };
  const active = s.shield && Date.now() > (store.pauseUntil || 0);
  const u = parse(pageUrl);
  const allowed = u && (store.allow || []).some((r) => matchRule(u, r));
  const words = [];
  for (const [key, t] of Object.entries(Lists.topics)) if (e.categories[key] !== false) words.push(...t.words);
  words.push(...(store.customKeywords || []));
  return {
    active: !!active && !allowed,
    mode: ['blur', 'swap'].includes(e.mode) ? e.mode : 'hide',
    words,
    exceptions: store.exceptions || [],
    newsDomains: Lists.newsDomains,
    newsPaths: Lists.newsPaths.concat(store.customBlock || []),
    allow: store.allow || [],
    commentCalm: !!e.commentCalm,
    guardMinutes: Number(e.guardMinutes) || 0,
    calmTopics: s.calmTopics || [],
    searchTpl: searchTpl || 'https://duckduckgo.com/?q=%s',
    translate: s.translate !== false,
    noTranslate: s.noTranslate || [],
  };
}

module.exports = { hostMatches, normaliseRule, matchRule, checkNews, isAd, buildPattern, filterConfig };
