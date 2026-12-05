// Stillwater Guardian — dangerous-site lists, lookalike detection and ad-list parsing.
// Pure logic (no Electron) so it can be tested with plain Node. The Android app has a
// Kotlin copy of the same rules in Guardian.kt.

// ---------------------------------------------------------------- lists
const THREAT_LISTS = [
  { id: 'phishing', urls: ['https://malware-filter.gitlab.io/malware-filter/phishing-filter-domains.txt', 'https://curbengh.github.io/malware-filter/phishing-filter-domains.txt'] },
  { id: 'malware', urls: ['https://malware-filter.gitlab.io/malware-filter/urlhaus-filter-domains.txt', 'https://curbengh.github.io/malware-filter/urlhaus-filter-domains.txt'] },
];
const AD_LISTS = [
  { id: 'easylist', urls: ['https://easylist.to/easylist/easylist.txt', 'https://easylist-downloads.adblockplus.org/easylist.txt'] },
  { id: 'easyprivacy', urls: ['https://easylist.to/easylist/easyprivacy.txt', 'https://easylist-downloads.adblockplus.org/easyprivacy.txt'] },
];

/** One domain (or IP) per line; '#' comments. */
function parseDomains(text) {
  const out = new Set();
  for (const raw of String(text).split('\n')) {
    const line = raw.trim().toLowerCase();
    if (!line || line.startsWith('#') || line.startsWith('!')) continue;
    const d = line.split(/\s+/).pop().replace(/^\*\./, '');
    if (/^[a-z0-9.-]+\.[a-z0-9-]+$/.test(d) || /^\d{1,3}(\.\d{1,3}){3}$/.test(d)) out.add(d);
  }
  return out;
}

/** Walk example.co.uk -> co.uk -> uk looking for a hit. */
function inSet(host, set) {
  let h = host;
  for (;;) {
    if (set.has(h)) return h;
    const i = h.indexOf('.');
    if (i < 0) return null;
    h = h.slice(i + 1);
  }
}

// ---------------------------------------------------------------- Adblock Plus / EasyList syntax (the useful subset)
const PROCEDURAL = /:-abp-|:has-text|:style\(|:matches-|:xpath|:upward|:remove|:min-text|:watch-attr|:if\(|:nth-ancestor|:others|:matches-css/;
function parseAdList(text, acc) {
  const r = acc || { block: new Set(), allow: new Set(), generic: new Set(), site: new Map(), siteAllow: new Map(), noGeneric: new Set() };
  for (const raw of String(text).split('\n')) {
    const line = raw.trim();
    if (!line || line[0] === '!' || line[0] === '[') continue;

    // cosmetic rules
    const hideAt = line.indexOf('##');
    const allowAt = line.indexOf('#@#');
    if (allowAt >= 0) {
      const sel = line.slice(allowAt + 3);
      for (const d of line.slice(0, allowAt).split(',').map((x) => x.trim().toLowerCase()).filter((x) => x && !x.startsWith('~'))) {
        if (!r.siteAllow.has(d)) r.siteAllow.set(d, new Set());
        r.siteAllow.get(d).add(sel);
      }
      continue;
    }
    if (hideAt >= 0) {
      if (line.includes('#?#') || line.includes('#$#')) continue;
      const sel = line.slice(hideAt + 2);
      if (!sel || PROCEDURAL.test(sel) || sel.length > 300) continue;
      const doms = line.slice(0, hideAt);
      if (!doms) { r.generic.add(sel); continue; }
      for (const d of doms.split(',').map((x) => x.trim().toLowerCase()).filter((x) => x && !x.startsWith('~'))) {
        if (!r.site.has(d)) r.site.set(d, []);
        r.site.get(d).push(sel);
      }
      continue;
    }
    if (line.includes('#?#') || line.includes('#$#')) continue;

    // network rules: only whole-domain ones (||example.com^ with optional options)
    const isAllow = line.startsWith('@@');
    const body = isAllow ? line.slice(2) : line;
    const m = /^\|\|([a-z0-9.-]+\.[a-z0-9-]+)\^(\$(.*))?$/i.exec(body);
    if (!m) continue;
    const opts = (m[3] || '').toLowerCase();
    const domain = m[1].toLowerCase();
    if (isAllow) {
      if (/(^|,)(generichide|elemhide)(,|$)/.test(opts)) r.noGeneric.add(domain);
      else if (!/domain=/.test(opts)) r.allow.add(domain);
      continue;
    }
    if (/domain=|~third-party|popup|redirect|removeparam|csp=|rewrite|header=/.test(opts)) continue;
    r.block.add(domain);
  }
  return r;
}

/** CSS that hides ad slots. Selectors are grouped so one bad selector only drops its own group. */
function cosmeticCss(selectors) {
  const list = [...selectors];
  const out = [];
  for (let i = 0; i < list.length; i += 20) out.push(list.slice(i, i + 20).join(',\n') + '{display:none!important}');
  return out.join('\n');
}

function siteSelectors(ads, host) {
  if (!ads) return [];
  const out = [];
  let h = host;
  for (;;) {
    const s = ads.site.get(h);
    if (s) out.push(...s);
    const i = h.indexOf('.');
    if (i < 0) break;
    h = h.slice(i + 1);
  }
  return out;
}

// ---------------------------------------------------------------- lookalike detection
// Brands people get phished for, with the domains that really belong to them.
const BRANDS = {
  paypal: ['paypal.com', 'paypal.me', 'paypalobjects.com', 'paypal-community.com'],
  amazon: ['amazon.com', 'amazon.co.uk', 'amazon.de', 'amazon.fr', 'amazon.it', 'amazon.es', 'amazon.ca', 'amazon.com.au', 'amazonaws.com', 'media-amazon.com', 'amazon.jobs', 'primevideo.com', 'a2z.com'],
  apple: ['apple.com', 'icloud.com', 'apple.news', 'cdn-apple.com', 'mzstatic.com'],
  icloud: ['icloud.com', 'apple.com'],
  microsoft: ['microsoft.com', 'microsoftonline.com', 'live.com', 'office.com', 'outlook.com', 'msn.com', 'bing.com', 'azure.com', 'windows.com', 'xbox.com', 'skype.com', 'sharepoint.com', 'onedrive.com', 'microsoft365.com'],
  outlook: ['outlook.com', 'live.com', 'office.com', 'microsoft.com'],
  office: ['office.com', 'microsoft.com', 'office365.com', 'microsoft365.com'],
  google: ['google.com', 'google.co.uk', 'googleapis.com', 'gstatic.com', 'googleusercontent.com', 'youtube.com', 'gmail.com', 'goo.gl', 'googlevideo.com', 'withgoogle.com', 'google.dev'],
  gmail: ['gmail.com', 'google.com'],
  facebook: ['facebook.com', 'fb.com', 'fbcdn.net', 'messenger.com', 'meta.com'],
  instagram: ['instagram.com', 'cdninstagram.com', 'facebook.com'],
  whatsapp: ['whatsapp.com', 'whatsapp.net', 'wa.me'],
  netflix: ['netflix.com', 'nflxext.com', 'nflximg.net', 'nflxvideo.net'],
  ebay: ['ebay.com', 'ebay.co.uk', 'ebay.de', 'ebayimg.com', 'ebaystatic.com'],
  hsbc: ['hsbc.co.uk', 'hsbc.com', 'hsbc.uk'],
  barclays: ['barclays.co.uk', 'barclays.com', 'barclaycard.co.uk'],
  lloyds: ['lloydsbank.com', 'lloydsbank.co.uk', 'lloydsbankinggroup.com'],
  lloydsbank: ['lloydsbank.com', 'lloydsbank.co.uk'],
  natwest: ['natwest.com', 'natwestgroup.com'],
  santander: ['santander.co.uk', 'santander.com'],
  halifax: ['halifax.co.uk', 'halifax-online.co.uk'],
  nationwide: ['nationwide.co.uk'],
  monzo: ['monzo.com', 'monzo.me'],
  starling: ['starlingbank.com'],
  revolut: ['revolut.com', 'revolut.me'],
  royalmail: ['royalmail.com', 'royalmail.co.uk', 'royalmailgroup.com'],
  evri: ['evri.com'],
  hermes: ['evri.com', 'hermes-europe.co.uk'],
  dpd: ['dpd.co.uk', 'dpd.com', 'dpdlocal.co.uk'],
  hmrc: ['gov.uk'],
  dvla: ['gov.uk'],
  govuk: ['gov.uk'],
  steam: ['steampowered.com', 'steamcommunity.com', 'steamstatic.com'],
  steamcommunity: ['steamcommunity.com'],
  roblox: ['roblox.com', 'rbxcdn.com'],
  coinbase: ['coinbase.com'],
  binance: ['binance.com'],
  github: ['github.com', 'githubusercontent.com', 'github.io', 'githubassets.com'],
  dropbox: ['dropbox.com', 'dropboxusercontent.com'],
  docusign: ['docusign.com', 'docusign.net'],
  tesco: ['tesco.com'],
  sainsburys: ['sainsburys.co.uk'],
  argos: ['argos.co.uk'],
  vodafone: ['vodafone.co.uk', 'vodafone.com'],
  ee: ['ee.co.uk'],
  virginmedia: ['virginmedia.com'],
  bt: ['bt.com'],
  sky: ['sky.com'],
  dhl: ['dhl.com', 'dhl.co.uk', 'dhlparcel.co.uk'],
  ups: ['ups.com'],
  fedex: ['fedex.com'],
  linkedin: ['linkedin.com', 'licdn.com'],
  spotify: ['spotify.com', 'scdn.co'],
  disney: ['disneyplus.com', 'disney.com', 'disney.co.uk'],
  claude: ['claude.ai', 'anthropic.com'],
  britishgas: ['britishgas.co.uk', 'britishgas.com', 'centrica.com'],
  fasthosts: ['fasthosts.co.uk', 'fasthosts.com'],
  octopusenergy: ['octopus.energy', 'octopusenergy.com', 'octopusenergy.co.uk'],
  edf: ['edfenergy.com', 'edf.fr', 'edf.co.uk'],
  edfenergy: ['edfenergy.com'],
  eon: ['eonenergy.com', 'eon.com', 'eonnext.com'],
  eonnext: ['eonnext.com', 'eonenergy.com'],
  ovo: ['ovoenergy.com', 'ovo.com'],
  ovoenergy: ['ovoenergy.com'],
  scottishpower: ['scottishpower.co.uk', 'scottishpower.com'],
  thameswater: ['thameswater.co.uk'],
  unitedutilities: ['unitedutilities.com'],
  severntrent: ['stwater.co.uk', 'severntrent.com'],
  yorkshirewater: ['yorkshirewater.com'],
  tvlicensing: ['tvlicensing.co.uk'],
  ionos: ['ionos.co.uk', 'ionos.com', '1and1.co.uk'],
  '123reg': ['123-reg.co.uk'],
  godaddy: ['godaddy.com'],
  namecheap: ['namecheap.com'],
  tsb: ['tsb.co.uk'],
  virginmoney: ['virginmoney.com'],
  firstdirect: ['firstdirect.com'],
  metrobank: ['metrobankonline.co.uk'],
  bankofscotland: ['bankofscotland.co.uk'],
  rbs: ['rbs.co.uk', 'rbs.com'],
  talktalk: ['talktalk.co.uk'],
  plusnet: ['plus.net', 'plusnet.com'],
  o2: ['o2.co.uk', 'virginmediao2.co.uk'],
  currys: ['currys.co.uk'],
  johnlewis: ['johnlewis.com'],
  nhs: ['nhs.uk', 'nhs.net'],
  dvsa: ['gov.uk'],
};
// Short brands only match exactly (too many innocent words contain them).
const SHORT_EXACT = new Set(['ee', 'bt', 'sky', 'ups', 'dpd', 'dhl', 'evri', 'hsbc', 'hmrc', 'dvla', 'edf', 'eon', 'ovo', 'tsb', 'rbs', 'o2', 'nhs', 'dvsa']);
// Brands distinctive enough that "one letter off" is almost certainly a fake.
const FUZZY = new Set(['britishgas', 'fasthosts', 'scottishpower', 'thameswater', 'tvlicensing', 'godaddy', 'virginmoney', 'firstdirect', 'paypal', 'amazon', 'google', 'netflix', 'facebook', 'instagram', 'whatsapp', 'microsoft', 'coinbase',
  'binance', 'barclays', 'santander', 'nationwide', 'royalmail', 'docusign', 'linkedin', 'dropbox', 'icloud', 'hsbc', 'natwest']);

const MULTI_SUFFIX = new Set(['co.uk', 'org.uk', 'gov.uk', 'ac.uk', 'me.uk', 'ltd.uk', 'plc.uk', 'net.uk', 'com.au', 'net.au', 'org.au', 'co.nz', 'co.za', 'com.br', 'co.jp', 'co.in', 'com.mx', 'com.tr', 'com.cn', 'co.kr', 'com.sg']);
const ABUSED_TLDS = new Set(['xyz', 'top', 'club', 'online', 'site', 'icu', 'buzz', 'shop', 'live', 'info', 'click', 'link', 'rest', 'cfd', 'sbs', 'cyou', 'monster', 'quest', 'work', 'support', 'help', 'loan', 'win', 'bid', 'vip', 'pw', 'tk', 'ml', 'ga', 'cf', 'gq', 'ru', 'cn', 'su', 'zip', 'mov']);
const BAIT = new Set(['renew', 'renewal', 'renewals', 'domain', 'domains', 'hosting', 'energy', 'bill', 'bills', 'invoice', 'rebate', 'discount', 'grant', 'licence', 'license', 'tax', 'voucher', 'reward', 'rewards', 'cashback', 'compensation', 'overdue', 'due', 'suspended', 'blocked', 'reactivate', 'validate', 'secure', 'security', 'login', 'log', 'signin', 'sign', 'verify', 'verification', 'account', 'accounts', 'support', 'update', 'help', 'billing', 'service', 'services', 'online', 'uk', 'gb', 'customer', 'confirm', 'auth', 'id', 'alert', 'notice', 'refund', 'payment', 'pay', 'parcel', 'delivery', 'track', 'tracking', 'redelivery', 'team', 'center', 'centre', 'unlock', 'recovery', 'wallet', 'gift', 'claim', 'web', 'app', 'portal', 'mail', 'my', 'official', 'check']);

// Letters from other alphabets that look like Latin ones, plus common digit swaps.
const CONFUSABLE = {
  'а': 'a', 'е': 'e', 'о': 'o', 'р': 'p', 'с': 'c', 'у': 'y', 'х': 'x', 'і': 'i', 'ј': 'j', 'ѕ': 's', 'ԁ': 'd', 'ɡ': 'g', 'ӏ': 'l', 'һ': 'h', 'ԛ': 'q', 'ԝ': 'w', 'к': 'k', 'м': 'm', 'н': 'h', 'т': 't', 'в': 'b',
  'ο': 'o', 'α': 'a', 'ν': 'v', 'ρ': 'p', 'τ': 't', 'ι': 'i', 'κ': 'k', 'χ': 'x', 'υ': 'u', 'ϲ': 'c', 'ε': 'e',
  'ı': 'i', 'ł': 'l', 'ß': 'ss', 'à': 'a', 'á': 'a', 'â': 'a', 'ä': 'a', 'å': 'a', 'è': 'e', 'é': 'e', 'ê': 'e', 'ë': 'e', 'ì': 'i', 'í': 'i', 'î': 'i', 'ï': 'i', 'ò': 'o', 'ó': 'o', 'ô': 'o', 'ö': 'o', 'ø': 'o', 'ù': 'u', 'ú': 'u', 'û': 'u', 'ü': 'u', 'ñ': 'n', 'ç': 'c', 'ý': 'y',
  '0': 'o', '1': 'l', '3': 'e', '4': 'a', '5': 's', '7': 't', '8': 'b', '@': 'a', '$': 's',
};
function skeleton(s, digraphs = true) {
  let out = '';
  for (const ch of s.normalize('NFKC').toLowerCase()) out += CONFUSABLE[ch] ?? ch;
  return digraphs ? out.replace(/rn/g, 'm').replace(/vv/g, 'w').replace(/cl/g, 'd') : out;
}

function registrable(host) {
  const parts = host.split('.');
  if (parts.length <= 2) return host;
  const last2 = parts.slice(-2).join('.');
  return MULTI_SUFFIX.has(last2) ? parts.slice(-3).join('.') : last2;
}

function editDistance1(a, b) {
  if (Math.abs(a.length - b.length) > 1 || a === b) return a === b;
  let i = 0; let j = 0; let edits = 0;
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) { i++; j++; continue; }
    if (++edits > 1) return false;
    if (a.length > b.length) i++;
    else if (b.length > a.length) j++;
    else { i++; j++; }
  }
  return edits + (a.length - i) + (b.length - j) <= 1;
}

function isLegit(brand, reg) { return BRANDS[brand].includes(reg); }

/**
 * Is this host pretending to be a well-known brand?
 * @param {string} unicodeHost the host in readable form (punycode already decoded)
 * @returns {{brand:string, real:string}|null}
 */
function lookalike(unicodeHost) {
  const host = unicodeHost.toLowerCase().replace(/\.$/, '');
  if (!host.includes('.') || /^\d+(\.\d+){3}$/.test(host)) return null;
  if (host === 'gov.uk' || host.endsWith('.gov.uk') || host === 'nhs.uk' || host.endsWith('.nhs.uk') || host.endsWith('.police.uk')) return null;
  const reg = registrable(host);
  const tld = reg.split('.').slice(1).join('.');
  for (const brand of Object.keys(BRANDS)) if (isLegit(brand, reg)) return null; // it's the real thing
  const label = reg.split('.')[0];
  const ascii = /^[a-z0-9-]+$/.test(label);
  const result = (brand) => ({ brand, real: BRANDS[brand][0] });
  // check with and without the two-letter tricks (rn→m), so "icloud" isn't read as "idoud"
  for (const skel of new Set([skeleton(label, false), skeleton(label)])) {
  const tokens = skel.split('-').filter(Boolean);
  for (const brand of Object.keys(BRANDS)) {
    const short = SHORT_EXACT.has(brand) || brand.length < 5;
    // 1. exactly the brand once look-alike letters are swapped: paypa1, аpple (Cyrillic a)
    if (skel === brand || skel.replace(/-/g, '') === brand) {
      if (!ascii || label !== brand) return result(brand); // disguised letters
      if (ABUSED_TLDS.has(tld)) return result(brand);       // amazon.xyz
      continue;                                              // brand name on another normal TLD: leave it
    }
    // 2. brand + bait words: amazon-security, secure-paypal-login, royalmail-redelivery
    if (tokens.length > 1 && tokens.some((t) => t === brand) && tokens.every((t) => t === brand || BAIT.has(t) || /^\d+$/.test(t))) return result(brand);
    if (!short && tokens.length === 1) {
      for (const bait of BAIT) {
        if (bait.length >= 3 && (skel === brand + bait || skel === bait + brand)) return result(brand); // paypalsecure, loginpaypal
      }
    }
    // 3. one letter off a longer brand: paypall, amazn, micros0ft
    if (FUZZY.has(brand) && skel.length >= 5 && editDistance1(skel.replace(/-/g, ''), brand)) return result(brand);
  }
  }
  // 4. a real brand domain used as a subdomain: paypal.com.account-check.xyz
  for (const brand of Object.keys(BRANDS)) {
    for (const legit of BRANDS[brand]) {
      if (legit !== 'gov.uk' && ('.' + host).includes('.' + legit + '.')) return result(brand);
    }
  }
  if (/(^|\.)gov\.uk\./.test(host) || /(^|[.-])(hmrc|dvla)[.-]/.test(host)) return result('hmrc');
  return null;
}

module.exports = {
  THREAT_LISTS, AD_LISTS, parseDomains, inSet, parseAdList, cosmeticCss, siteSelectors,
  lookalike, registrable, skeleton, BRANDS,
};
