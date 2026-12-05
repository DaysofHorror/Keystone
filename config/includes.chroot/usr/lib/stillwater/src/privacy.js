'use strict';
/**
 * Stillwater privacy helpers: tracking-link cleaner and HTTPS-only rules.
 * The Android app has the same rules in Privacy.kt.
 */

// Query parameters that only exist to track you.
const EXACT = new Set([
  'fbclid', 'gclid', 'gclsrc', 'dclid', 'gbraid', 'wbraid', 'msclkid', 'yclid', 'ttclid', 'twclid', 'li_fat_id',
  'igshid', 'igsh', 'mc_cid', 'mc_eid', '_hsenc', '_hsmi', '__hssc', '__hstc', '__hsfp', 'hsctatracking',
  'mkt_tok', 'oly_anon_id', 'oly_enc_id', 'vero_id', 'vero_conv', 'rb_clickid', 's_cid', 'ef_id', 'srsltid',
  '_ga', '_gl', 'ga_source', 'ga_medium', 'ga_campaign', 'ga_content', 'ga_term', 'wickedid', 'cmpid',
  'ncid', 'sr_share', 'ref_src', 'ref_url', 'trk', 'trkcampaign', 'spm', 'scm', 'pk_campaign', 'pk_kwd',
  'pk_source', 'pk_medium', 'piwik_campaign', 'piwik_kwd', 'matomo_campaign', 'at_medium', 'at_campaign',
  'xtor', 'zanpid', 'irclickid', 'irgwc', 'awc', 'epik', 'guccounter', 'guce_referrer', 'guce_referrer_sig',
]);
const PREFIX = ['utm_', 'hmb_', 'pf_rd_', 'pd_rd_', 'stm_', 'mtm_'];
// Parameters that are tracking only on certain sites (elsewhere they might mean something).
const SITE = {
  'youtube.com': ['si', 'feature', 'pp'],
  'youtu.be': ['si', 'feature'],
  'spotify.com': ['si', 'context'],
  'amazon.': ['ref', 'ref_', 'pd_rd_w', 'pd_rd_wg', 'pd_rd_r', 'pd_rd_i', 'content-id', 'linkcode', 'tag', 'linkid', 'camp', 'creative', 'creativeasin'],
  'ebay.': ['_trkparms', '_trksid', 'mkevt', 'mkcid', 'mkrid', 'campid', 'toolid', 'customid', 'hash', 'amdata'],
  'twitter.com': ['s', 't', 'ref_src'],
  'x.com': ['s', 't'],
  'instagram.com': ['igsh', 'igshid', 'img_index'],
  'tiktok.com': ['_r', '_t', 'is_from_webapp', 'sender_device', 'sender_web_id', 'share_app_id', 'share_link_id'],
  'linkedin.com': ['trackingid', 'refid', 'lipi', 'midtoken', 'midsig', 'trk', 'trkemail', 'eid', 'otptoken'],
  'reddit.com': ['share_id', 'rdt', 'utm_name', 'ref_campaign', 'ref_source'],
  'aliexpress.com': ['spm', 'scm', 'algo_pvid', 'algo_expid', 'aff_platform', 'aff_trace_key', 'gatewayadapt', 'pdp_ext_f', 'pdp_npi'],
};

// Redirect wrappers: the real address is inside a parameter.
const WRAPPERS = [
  { host: /(^|\.)google\.[a-z.]+$/, path: /^\/url$/, param: ['q', 'url'] },
  { host: /^l\.facebook\.com$|^lm\.facebook\.com$|^l\.messenger\.com$/, path: /^\/l\.php$/, param: ['u'] },
  { host: /^l\.instagram\.com$/, path: /^\/$/, param: ['u'] },
  { host: /(^|\.)youtube\.com$/, path: /^\/redirect$/, param: ['q'] },
  { host: /^out\.reddit\.com$/, path: /^\//, param: ['url'] },
  { host: /^steamcommunity\.com$/, path: /^\/linkfilter\/?$/, param: ['url', 'u'] },
  { host: /^(www\.)?linkedin\.com$/, path: /^\/redir\/redirect/, param: ['url'] },
];

function hostMatches(host, key) {
  if (key.endsWith('.')) return host.split('.').some((_, i, a) => a.slice(i).join('.').startsWith(key));
  return host === key || host.endsWith('.' + key);
}

/** Returns a cleaned copy of the URL, or null if there was nothing to remove. */
function cleanUrl(input) {
  let u;
  try { u = new URL(input); } catch { return null; }
  if (!/^https?:$/.test(u.protocol)) return null;
  const host = u.hostname.toLowerCase();

  for (const w of WRAPPERS) {
    if (w.host.test(host) && w.path.test(u.pathname)) {
      for (const p of w.param) {
        const inner = u.searchParams.get(p);
        if (inner && /^https?:\/\//i.test(inner)) return cleanUrl(inner) || inner;
      }
    }
  }

  const siteParams = new Set();
  for (const [k, list] of Object.entries(SITE)) if (hostMatches(host, k)) list.forEach((x) => siteParams.add(x));
  let changed = false;
  for (const key of [...u.searchParams.keys()]) {
    const k = key.toLowerCase();
    if (EXACT.has(k) || PREFIX.some((p) => k.startsWith(p)) || siteParams.has(k)) {
      u.searchParams.delete(key);
      changed = true;
    }
  }
  // Amazon hides tracking in the path too: /dp/B0XXXX/ref=sr_1_3
  if (/(^|\.)amazon\./.test(host) && /\/ref=[^/]*$/.test(u.pathname)) {
    u.pathname = u.pathname.replace(/\/ref=[^/]*$/, '');
    changed = true;
  }
  // tracking in the #fragment, e.g. #utm_source=…
  if (/^#(utm_|fbclid|gclid)/i.test(u.hash)) { u.hash = ''; changed = true; }
  if (!changed) return null;
  let out = u.toString();
  if (!u.search && out.includes('?#')) out = out.replace('?#', '#');
  return out.replace(/\?$/, '');
}

/** Hosts that never get forced onto https (your own network). */
function isLocal(host) {
  return host === 'localhost' || /\.(local|lan|home|internal|localhost|home\.arpa)$/.test(host) ||
    /^(127\.|10\.|192\.168\.|169\.254\.|172\.(1[6-9]|2\d|3[01])\.)/.test(host) || host === '[::1]' || !host.includes('.');
}

const DNS_PROVIDERS = {
  cloudflare: { name: 'Cloudflare', url: 'https://cloudflare-dns.com/dns-query', android: 'one.one.one.one', note: 'Fastest, private' },
  quad9: { name: 'Quad9', url: 'https://dns.quad9.net/dns-query', android: 'dns.quad9.net', note: 'Private, also blocks known malware sites' },
  adguard: { name: 'AdGuard', url: 'https://dns.adguard-dns.com/dns-query', android: 'dns.adguard-dns.com', note: 'Private, also blocks ads and trackers' },
};

module.exports = { cleanUrl, isLocal, DNS_PROVIDERS };
