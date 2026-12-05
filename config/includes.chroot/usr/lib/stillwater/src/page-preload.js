// Runs inside every web page (sandboxed). Two jobs:
//  1. On Stillwater's own pages (stillwater://) expose a tiny read API.
//  2. On every other page run the shield: hide news headlines (or swap them for
//     something calm), hide comment sections, the doomscroll guard and the
//     "Your day" time counter.
const { contextBridge, ipcRenderer } = require('electron');

if (location.protocol === 'stillwater:') {
  contextBridge.exposeInMainWorld('sw', {
    home: () => ipcRenderer.invoke('internal:home'),
    searchUrl: (q) => ipcRenderer.invoke('internal:search', q),
    history: (q) => ipcRenderer.invoke('internal:history', q),
    removeHistory: (t) => ipcRenderer.invoke('internal:historyRemove', t),
    clearHistory: () => ipcRenderer.invoke('internal:historyClear'),
    accent: () => ipcRenderer.invoke('internal:accent'),
    bookmarks: () => ipcRenderer.invoke('internal:bookmarks'),
    saveBookmarks: (d) => ipcRenderer.invoke('internal:saveBookmarks', { bookmarks: d.bookmarks, folders: d.folders }),
    allowOnce: (url) => ipcRenderer.invoke('internal:allowOnce', url),
    goodNews: () => ipcRenderer.invoke('internal:goodNews'),
    setGoodNews: (on) => ipcRenderer.invoke('internal:setGoodNews', on),
    allowHttp: (url) => ipcRenderer.invoke('internal:allowHttp', url),
    blockLog: () => ipcRenderer.invoke('internal:blockLog'),
    extList: () => ipcRenderer.invoke('internal:extList'),
    extToggle: (id, on) => ipcRenderer.invoke('internal:extToggle', { id, on }),
    extRemove: (id) => ipcRenderer.invoke('internal:extRemove', id),
    extSetEnabled: (on) => ipcRenderer.invoke('internal:extSetEnabled', on),
    weekReport: () => ipcRenderer.invoke('internal:weekReport'),
  });
} else if (/^https?:$/.test(location.protocol)) {
  startFilter({
    config: (url) => ipcRenderer.sendSync('filter:config', url),
    hidden: (n) => ipcRenderer.send('filter:hidden', n),
    time: (host, secs) => ipcRenderer.send('filter:time', { host, secs }),
    nudge: () => ipcRenderer.send('filter:nudge'),
    closeTab: () => ipcRenderer.send('filter:closeTab'),
    neverTranslate: (h) => ipcRenderer.send('filter:neverTranslate', h),
    gesture: () => ipcRenderer.send('filter:gesture'),
    scam: () => ipcRenderer.send('filter:scam'),
    ads: (n) => ipcRenderer.send('filter:ads', n),
    pwned: (hash, cb) => ipcRenderer.invoke('filter:pwned', hash).then(cb, () => {}),
    domainAge: (cb) => ipcRenderer.invoke('filter:domainAge').then(cb, () => cb(-1)),
    trust: () => ipcRenderer.send('filter:trust'),
    onRefresh: (fn) => ipcRenderer.on('filter:refresh', fn),
  });
}

// ==== FILTER CORE START (shared with the Android app's assets/page-filter.js) ====
function startFilter(host) {
  let cfg = null;
  let re = null;
  let exRe = null;
  let seen = new WeakMap(); // element -> signature of what we last checked
  let pendingCount = 0;
  let scanQueued = false;
  let observer = null;
  let swapIndex = 0;

  // Containers that represent "one item" on popular sites.
  const CARD = [
    'ytd-rich-item-renderer', 'ytd-video-renderer', 'ytd-compact-video-renderer', 'ytd-grid-video-renderer',
    'ytd-reel-item-renderer', 'ytd-playlist-renderer', 'ytd-radio-renderer', 'ytd-rich-section-renderer',
    'ytd-compact-radio-renderer', 'ytd-channel-renderer', 'yt-lockup-view-model', 'ytm-shorts-lockup-view-model',
    'ytm-shorts-lockup-view-model-v2', 'ytd-notification-renderer', 'ytm-video-with-context-renderer', 'ytm-rich-item-renderer',
    'shreddit-post', 'faceplate-tracker[noun="post"]', 'search-telemetry-tracker',
    '[data-testid="cellInnerDiv"]', '[data-testid="tweet"]',
    '[role="article"]', 'article', '[data-pagelet^="FeedUnit"]',
    '.g', '.MjjYud', '.result', '[data-testid="result"]', '.b_algo', '.snippet',
    'li',
  ].join(',');

  const ITEM = [
    'ytd-rich-item-renderer', 'ytd-video-renderer', 'ytd-compact-video-renderer', 'yt-lockup-view-model',
    'ytm-video-with-context-renderer', 'ytm-rich-item-renderer',
    'a[href]', '#video-title', 'shreddit-post', '[data-testid="tweet"]', '[role="article"]', 'article', 'h1', 'h2', 'h3',
  ].join(',');

  // Comment sections on YouTube and the common comment systems news-style sites use.
  const COMMENTS = [
    'ytd-comments#comments', 'ytd-comments', 'ytm-comment-section-renderer', 'ytm-comments-entry-point-header-renderer',
    'ytd-comments-entry-point-header-renderer', 'ytm-item-section-renderer[section-identifier="comment-item-section"]',
    '#disqus_thread', '#comments', '#respond', '.comments-area', '.comment-section', '#comment-section',
    '[data-component="comments"]', '.fb-comments', '#coral_thread', '#coral_talk_stream', '.coral-stream',
    '#spot-im-root', '[data-spotim-module]', '.vf-comments', '#comments-container', '.article-comments',
  ].join(',');

  // ------------------------------------------------------------ config
  function escapeWord(w) {
    const star = w.endsWith('*');
    let core = w.replace(/\*$/, '').trim();
    core = core.replace(/[.+?^${}()|[\]\\]/g, '\\$&').replace(/\s+/g, '\\s+');
    const startB = /^[a-z0-9]/i.test(w) ? '\\b' : '';
    const endB = star ? "[\\w'’-]*" : (/[a-z0-9]$/i.test(core) ? '\\b' : '');
    return startB + core + endB;
  }
  function buildPattern(words) {
    const clean = [...new Set((words || []).map((w) => String(w).trim().toLowerCase()).filter(Boolean))];
    if (!clean.length) return null;
    clean.sort((a, b) => b.length - a.length);
    return clean.map(escapeWord).join('|');
  }

  function load() {
    try {
      const c = host.config(location.href);
      cfg = typeof c === 'string' ? JSON.parse(c) : c;
    } catch (e) { cfg = null; }
    const p = cfg && cfg.active ? buildPattern(cfg.words) : null;
    const x = cfg ? buildPattern(cfg.exceptions) : null;
    re = p ? new RegExp(p, 'i') : null;
    exRe = x ? new RegExp(x, 'gi') : null;
  }

  // ------------------------------------------------------------ matching
  function hostMatches(h, d) { return h === d || h.endsWith('.' + d); }
  function linkIsNews(href) {
    if (!cfg || !href) return false;
    let u;
    try { u = new URL(href, location.href); } catch (e) { return false; }
    if (!/^https?:$/.test(u.protocol)) return false;
    // unwrap search-engine redirect links (google /url?q=, ddg uddg=)
    const inner = u.searchParams.get('q') || u.searchParams.get('url') || u.searchParams.get('uddg') || u.searchParams.get('u');
    if (inner && /^https?:\/\//i.test(inner)) { try { u = new URL(inner); } catch (e) { /* ignore */ } }
    const h = u.hostname.toLowerCase();
    const p = u.pathname.toLowerCase().replace(/\/+$/, '');
    const match = (rule) => {
      const i = rule.indexOf('/');
      if (i === -1) return hostMatches(h, rule);
      const rp = rule.slice(i);
      return hostMatches(h, rule.slice(0, i)) && (p === rp || p.startsWith(rp + '/'));
    };
    if (cfg.allow.some(match)) return false;
    // never hide links to the page you're already on
    if (hostMatches(location.hostname.toLowerCase(), h.replace(/^www\./, '')) && !cfg.newsDomains.some((d) => hostMatches(h, d))) {
      return cfg.newsPaths.some(match);
    }
    return cfg.newsDomains.some((d) => hostMatches(h, d)) || cfg.newsPaths.some(match);
  }

  function textMatches(text) {
    if (!re || !text) return false;
    let t = text.slice(0, 700);
    if (exRe) t = t.replace(exRe, ' ');
    return re.test(t);
  }

  function itemText(el) {
    const parts = [];
    if (el.tagName === 'SHREDDIT-POST') parts.push(el.getAttribute('post-title') || '', el.getAttribute('subreddit-prefixed-name') || '');
    parts.push(el.getAttribute('aria-label') || '', el.getAttribute('title') || '');
    parts.push((el.textContent || '').slice(0, 600));
    return parts.join(' \n ');
  }

  function isTooBig(el) {
    if (!el || el === document.body || el === document.documentElement) return true;
    if (el.matches('main, [role="main"], #content, ytd-app, ytd-browse, ytd-watch-flexy, body > div:only-child')) return true;
    const len = (el.textContent || '').length;
    return len > 2200 || el.querySelectorAll('a[href]').length > 14;
  }

  function containerFor(el) {
    const card = el.closest(CARD);
    if (card && !isTooBig(card)) return card;
    // climb a few levels while it still looks like a single item
    let cur = el;
    for (let i = 0; i < 5; i++) {
      const p = cur.parentElement;
      if (!p || isTooBig(p) || (p.textContent || '').length > 450 || p.querySelectorAll('a[href]').length > 4) break;
      cur = p;
    }
    return cur;
  }

  // On a page you deliberately opened, only filter its "pointers" (links, cards,
  // feed posts) — never the headline of the article you're reading.
  function isOwnHeading(el) {
    return /^H[1-3]$/.test(el.tagName) && !el.closest('a[href]') && !el.querySelector('a[href]') && !el.closest(CARD);
  }

  // ------------------------------------------------------------ hiding / swapping
  function calmLink(topic) {
    const q = encodeURIComponent(topic);
    const h = location.hostname;
    if (/(^|\.)youtube\.com$/.test(h)) return location.origin + '/results?search_query=' + q;
    if (/(^|\.)reddit\.com$/.test(h)) return 'https://www.reddit.com/search/?q=' + q;
    return (cfg.searchTpl || 'https://duckduckgo.com/?q=%s').replace('%s', q);
  }

  function swapCard() {
    const topics = cfg.calmTopics && cfg.calmTopics.length ? cfg.calmTopics : ['nature walks'];
    const topic = topics[swapIndex++ % topics.length];
    const card = document.createElement('sw-calm');
    const leaf = document.createElement('sw-leaf');
    leaf.textContent = '~';
    const box = document.createElement('sw-text');
    const b = document.createElement('b');
    b.textContent = 'Swapped for something calmer';
    const a = document.createElement('a');
    a.href = calmLink(topic);
    a.textContent = 'Explore “' + topic + '” →';
    a.setAttribute('data-sw-calm', '1');
    box.appendChild(b);
    box.appendChild(a);
    card.appendChild(leaf);
    card.appendChild(box);
    return card;
  }

  function hide(el) {
    if (!el || el.dataset.swOk === '1' || el.classList.contains('sw-hidden') || el.classList.contains('sw-blur') || el.classList.contains('sw-swap')) return false;
    if (cfg.mode === 'blur') el.classList.add('sw-blur');
    else if (cfg.mode === 'swap') {
      const r = el.getBoundingClientRect();
      if (r.width >= 140 && r.height >= 56) {
        el.classList.add('sw-swap');
        el.appendChild(swapCard());
      } else el.classList.add('sw-hidden');
    } else el.classList.add('sw-hidden');
    pendingCount++;
    return true;
  }

  function hideComments() {
    if (!cfg.commentCalm) return;
    document.querySelectorAll(COMMENTS).forEach((el) => {
      if (el.dataset.swOk === '1' || el.classList.contains('sw-cc')) return;
      if (el.parentElement && el.parentElement.closest('.sw-cc')) return;
      el.classList.add('sw-cc');
      const note = document.createElement('sw-note');
      note.appendChild(document.createTextNode('Comments hidden by Comment calm '));
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.textContent = 'Show anyway';
      btn.addEventListener('click', (e) => {
        e.preventDefault();
        e.stopPropagation();
        el.classList.remove('sw-cc');
        el.dataset.swOk = '1';
        note.remove();
      });
      note.appendChild(btn);
      el.parentNode.insertBefore(note, el);
    });
  }

  function scan(root) {
    if (!cfg || !cfg.active) return;
    const scope = root && root.querySelectorAll ? root : document;
    const nodes = scope.querySelectorAll(ITEM);
    for (const el of nodes) {
      if (el.closest('sw-calm, sw-note')) continue;
      const text = itemText(el);
      const href = el.tagName === 'A' ? el.getAttribute('href') : '';
      const sig = href + '\u0000' + text;
      if (seen.get(el) === sig) continue; // unchanged since last check (sites like YouTube recycle elements)
      seen.set(el, sig);
      if (el.closest('.sw-hidden, .sw-blur, .sw-swap, [data-sw-ok="1"]')) continue;
      if (isOwnHeading(el)) continue;
      let bad = false;
      if (href && linkIsNews(href)) bad = true;
      else if (textMatches(text)) bad = true;
      if (bad) hide(containerFor(el));
    }
    hideComments();
    flushCount();
  }

  let countTimer = null;
  function flushCount() {
    if (!pendingCount || countTimer) return;
    countTimer = setTimeout(() => {
      countTimer = null;
      const n = pendingCount;
      pendingCount = 0;
      try { host.hidden(n); } catch (e) { /* ignore */ }
    }, 800);
  }

  function queueScan() {
    if (scanQueued) return;
    scanQueued = true;
    setTimeout(() => { scanQueued = false; scan(document); }, 180);
  }

  function injectStyle() {
    if (document.getElementById('sw-style')) return;
    const st = document.createElement('style');
    st.id = 'sw-style';
    st.textContent = `
      .sw-hidden,.sw-cc{display:none!important}
      .sw-blur{filter:blur(12px) grayscale(1)!important;opacity:.45!important;cursor:pointer!important;
        transition:filter .3s,opacity .3s;position:relative}
      .sw-blur *{pointer-events:none!important}
      .sw-blur:hover{opacity:.6!important}
      .sw-swap{position:relative!important}
      .sw-swap > :not(sw-calm){display:none!important}
      sw-calm{display:flex!important;align-items:center!important;gap:12px!important;box-sizing:border-box!important;
        min-height:84px!important;width:100%!important;height:100%!important;padding:14px 16px!important;border-radius:14px!important;
        background:linear-gradient(135deg,rgba(139,92,246,.14),rgba(59,130,246,.12))!important;
        border:1px solid rgba(139,92,246,.28)!important;font:14px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif!important;color:inherit!important}
      sw-leaf{display:grid!important;place-items:center!important;flex:none!important;width:34px!important;height:34px!important;
        border-radius:50%!important;background:linear-gradient(135deg,#8b5cf6,#3b82f6)!important;color:#fff!important;font:700 18px system-ui!important}
      sw-text{display:flex!important;flex-direction:column!important;gap:2px!important;min-width:0!important}
      sw-text b{font-weight:600!important;opacity:.75!important;font-size:12.5px!important}
      sw-text a{color:#8b5cf6!important;font-weight:600!important;text-decoration:none!important}
      sw-note{display:flex!important;align-items:center!important;gap:10px!important;margin:16px 0!important;padding:12px 14px!important;
        border-radius:12px!important;background:rgba(139,92,246,.1)!important;border:1px solid rgba(139,92,246,.25)!important;
        font:13.5px system-ui,-apple-system,"Segoe UI",sans-serif!important;color:inherit!important}
      sw-note button{margin-left:auto!important;font:600 12.5px system-ui!important;padding:6px 12px!important;border-radius:9px!important;
        border:1px solid rgba(139,92,246,.4)!important;background:transparent!important;color:#8b5cf6!important;cursor:pointer!important}`;
    (document.head || document.documentElement).appendChild(st);
  }

  function onReveal(e) {
    const b = e.target.closest && e.target.closest('.sw-blur');
    if (!b) return;
    e.preventDefault();
    e.stopPropagation();
    b.classList.remove('sw-blur');
    b.dataset.swOk = '1';
  }

  function unhideAll() {
    document.querySelectorAll('.sw-hidden, .sw-blur, .sw-cc').forEach((el) => el.classList.remove('sw-hidden', 'sw-blur', 'sw-cc'));
    document.querySelectorAll('.sw-swap').forEach((el) => el.classList.remove('sw-swap'));
    document.querySelectorAll('sw-calm, sw-note').forEach((el) => el.remove());
  }

  // ------------------------------------------------------------ Your day: active time on this site
  let activeSecs = 0;
  let lastInput = Date.now();
  const touched = () => { lastInput = Date.now(); };
  ['wheel', 'keydown', 'pointerdown', 'mousemove', 'touchstart'].forEach((ev) => window.addEventListener(ev, touched, { passive: true, capture: true }));
  function mediaPlaying() {
    const vids = document.querySelectorAll('video, audio');
    for (const v of vids) if (!v.paused && !v.ended) return true;
    return false;
  }
  setInterval(() => {
    if (document.visibilityState === 'visible' && (Date.now() - lastInput < 60e3 || mediaPlaying())) activeSecs += 5;
  }, 5000);
  function flushTime() {
    if (!activeSecs) return;
    const s = activeSecs;
    activeSecs = 0;
    try { host.time(location.hostname.replace(/^www\./, ''), s); } catch (e) { /* ignore */ }
  }
  setInterval(flushTime, 30000);
  window.addEventListener('pagehide', flushTime);
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') flushTime(); });

  // ------------------------------------------------------------ doomscroll guard
  let scrollEvents = 0;
  let scrollMinutes = 0;
  let lastScroll = 0;
  let guardAt = 0;
  let guardShown = false;
  window.addEventListener('scroll', () => { scrollEvents++; lastScroll = Date.now(); }, { passive: true, capture: true });
  setInterval(() => {
    if (scrollEvents >= 6) scrollMinutes++;
    else if (Date.now() - lastScroll > 4 * 60e3) scrollMinutes = 0; // a proper break resets the count
    scrollEvents = 0;
    const limit = cfg && cfg.active ? (cfg.guardMinutes || 0) : 0;
    if (!limit || guardShown || document.visibilityState !== 'visible') return;
    if (scrollMinutes >= Math.max(limit, guardAt)) showGuard();
  }, 60e3);

  function showGuard() {
    guardShown = true;
    try { host.nudge(); } catch (e) { /* ignore */ }
    const hostEl = document.createElement('div');
    hostEl.style.cssText = 'position:fixed;inset:0;z-index:2147483647';
    const sh = hostEl.attachShadow({ mode: 'open' });
    sh.innerHTML = `<style>
      .bg{position:fixed;inset:0;background:rgba(10,8,20,.72);backdrop-filter:blur(10px);display:grid;place-items:center;
        font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;color:#ecebf5;animation:f .4s ease}
      @keyframes f{from{opacity:0}}
      .box{width:min(420px,88vw);padding:28px 24px 22px;border-radius:22px;background:#15121f;border:1px solid rgba(196,181,253,.18);
        box-shadow:0 30px 80px rgba(0,0,0,.5);text-align:center}
      .orb{width:74px;height:74px;margin:0 auto 18px;border-radius:50%;background:linear-gradient(135deg,#8b5cf6,#3b82f6);
        box-shadow:0 0 40px rgba(139,92,246,.55);transform:scale(.7);transition:transform 4s ease-in-out}
      h2{margin:0 0 6px;font-size:21px;font-weight:600}p{margin:0 0 20px;color:#a7a3bf}
      button{display:block;width:100%;margin-top:8px;padding:13px;border-radius:13px;border:1px solid rgba(196,181,253,.2);
        background:#221d33;color:#ecebf5;font:600 14.5px system-ui;cursor:pointer}
      button.p{background:linear-gradient(135deg,#8b5cf6,#3b82f6);border:0;color:#fff}</style>
      <div class="bg"><div class="box"><div class="orb"></div>
      <h2>You've been scrolling for ${scrollMinutes} minute${scrollMinutes === 1 ? '' : 's'}</h2>
      <p>Nothing out there is going anywhere. How about a pause?</p>
      <button class="p" data-a="breathe">Take a slow breath</button>
      <button data-a="more">5 more minutes</button>
      <button data-a="close">Close this tab</button></div></div>`;
    const orb = sh.querySelector('.orb');
    const title = sh.querySelector('h2');
    const sub = sh.querySelector('p');
    const done = () => { hostEl.remove(); guardShown = false; };
    sh.addEventListener('click', (e) => {
      const b = e.target.closest('button');
      if (!b) return;
      if (b.dataset.a === 'more') { guardAt = scrollMinutes + 5; done(); }
      if (b.dataset.a === 'close') { try { host.closeTab(); } catch (er) { done(); } }
      if (b.dataset.a === 'breathe') {
        sh.querySelectorAll('button').forEach((x) => { x.style.display = 'none'; });
        let round = 0;
        const step = () => {
          if (round >= 3) {
            title.textContent = 'Lovely.';
            sub.textContent = 'Carry on, or go and do something nice.';
            scrollMinutes = 0;
            guardAt = 0;
            setTimeout(done, 2200);
            return;
          }
          title.textContent = 'Breathe in…';
          sub.textContent = '';
          orb.style.transform = 'scale(1.15)';
          setTimeout(() => {
            title.textContent = 'And slowly out…';
            orb.style.transform = 'scale(.7)';
            setTimeout(() => { round++; step(); }, 5000);
          }, 4000);
        };
        step();
      }
    });
    document.documentElement.appendChild(hostEl);
  }

  // ------------------------------------------------------------ translate offer
  let translateOffered = false;
  function offerTranslate() {
    if (translateOffered || !cfg || cfg.translate === false) return;
    if (/\.translate\.goog$/.test(location.hostname)) return;
    const lang = (document.documentElement.getAttribute('lang') || '').toLowerCase().split(/[-_]/)[0];
    if (!lang || lang === 'en' || lang === 'und' || lang.length > 3) return;
    const site = location.hostname.replace(/^www\./, '');
    if ((cfg.noTranslate || []).includes(site)) return;
    translateOffered = true;
    let name = lang;
    try { name = new Intl.DisplayNames(['en'], { type: 'language' }).of(lang) || lang; } catch (e) { /* ignore */ }
    const hostEl = document.createElement('div');
    hostEl.style.cssText = 'position:fixed;left:0;right:0;bottom:16px;z-index:2147483646;display:flex;justify-content:center;pointer-events:none';
    const sh = hostEl.attachShadow({ mode: 'open' });
    sh.innerHTML = `<style>
      .bar{pointer-events:auto;display:flex;align-items:center;gap:10px;flex-wrap:wrap;max-width:min(560px,92vw);padding:10px 12px 10px 16px;
        border-radius:16px;background:#15121f;color:#ecebf5;border:1px solid rgba(196,181,253,.25);box-shadow:0 14px 40px rgba(0,0,0,.4);
        font:14px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif;animation:u .35s ease}
      @keyframes u{from{transform:translateY(20px);opacity:0}}
      span{flex:1;min-width:150px}
      button{font:600 13px system-ui;border-radius:10px;padding:8px 12px;cursor:pointer;border:1px solid rgba(196,181,253,.25);background:#221d33;color:#ecebf5}
      button.p{background:linear-gradient(135deg,#8b5cf6,#3b82f6);border:0;color:#fff}
      button.x{background:none;border:0;color:#a7a3bf;padding:8px}</style>
      <div class="bar"><span>This page is in <b></b>.</span>
      <button class="p" data-a="go">Translate to English</button><button data-a="never">Never for this site</button><button class="x" data-a="x">✕</button></div>`;
    sh.querySelector('b').textContent = name;
    sh.addEventListener('click', (e) => {
      const b = e.target.closest('button');
      if (!b) return;
      if (b.dataset.a === 'go') location.href = 'https://translate.google.com/translate?sl=auto&tl=en&u=' + encodeURIComponent(location.href);
      if (b.dataset.a === 'never') { try { host.neverTranslate(site); } catch (er) { /* ignore */ } }
      hostEl.remove();
    });
    document.documentElement.appendChild(hostEl);
    setTimeout(() => { if (hostEl.isConnected) hostEl.remove(); }, 25000);
  }

  // ------------------------------------------------------------ Guardian: did *you* click? (download guard)
  let lastGesture = 0;
  const gesture = (e) => {
    if (e.type === 'keydown' && e.key !== 'Enter' && e.key !== ' ') return;
    const now = Date.now();
    if (now - lastGesture < 300) return;
    lastGesture = now;
    try { host.gesture(); } catch (er) { /* ignore */ }
  };
  window.addEventListener('pointerdown', gesture, true);
  window.addEventListener('keydown', gesture, true);

  // ------------------------------------------------------------ Guardian: tech-support scam pop-ups
  const SCAM = [
    'your computer is infected', 'your pc is infected', 'your device is infected', 'virus detected', 'viruses detected',
    'windows defender security', 'windows defender alert', 'microsoft security alert', 'call microsoft', 'contact microsoft support',
    'call apple support', 'apple security alert', 'your iphone has been', 'do not shut down', 'do not restart your computer',
    'access to this pc has been blocked', 'your computer has been locked', 'spyware detected', 'pornographic spyware',
    'error code: 0x', 'error # 0x', 'toll free', 'call support immediately', 'your system is heavily damaged',
    'your files will be deleted', 'unauthorized access detected', 'firewall has blocked', 'trojan spyware',
    'your browser has been locked', 'security breach detected', 'do not ignore this critical alert',
  ];
  let scamShown = false;
  function checkScam() {
    if (scamShown || !cfg || !cfg.scamGuard || !document.body) return;
    const text = (document.body.innerText || '').slice(0, 8000).toLowerCase();
    const hits = SCAM.filter((p) => text.includes(p)).length;
    if (!hits) return;
    const phone = /(call|helpline|support)[^\n]{0,60}(\+?\d[\d\s().-]{8,}\d)/.test(text);
    const full = !!document.fullscreenElement;
    if ((hits >= 2 && text.length < 5000 && (phone || full)) || (hits >= 3 && (phone || full)) || hits >= 4) showScamWarning();
  }
  function showScamWarning() {
    scamShown = true;
    try { if (document.fullscreenElement) document.exitFullscreen(); } catch (e) { /* ignore */ }
    try { host.scam(); } catch (e) { /* ignore */ }
    const el = document.createElement('div');
    el.style.cssText = 'position:fixed;inset:0;z-index:2147483647';
    const sh = el.attachShadow({ mode: 'open' });
    sh.innerHTML = `<style>
      .bg{position:fixed;inset:0;display:grid;place-items:center;background:radial-gradient(circle at 50% 30%,#7f1d1d,#1a0508 70%);
        font:16px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;color:#fff;animation:f .3s}
      @keyframes f{from{opacity:0}}
      .box{width:min(520px,90vw);text-align:center;padding:10px}
      .icon{width:84px;height:84px;margin:0 auto 18px;border-radius:50%;background:#ef4444;display:grid;place-items:center;font:800 46px system-ui;
        box-shadow:0 0 0 10px rgba(239,68,68,.25),0 0 60px rgba(239,68,68,.6)}
      h1{font-size:28px;margin:0 0 10px}p{margin:0 0 12px;color:#fecaca}
      ul{text-align:left;margin:16px auto 22px;max-width:400px;color:#fee2e2;padding-left:22px}
      button{display:block;width:100%;max-width:360px;margin:8px auto 0;padding:14px;border-radius:14px;border:0;font:700 15px system-ui;cursor:pointer}
      .a{background:#fff;color:#991b1b}.b{background:rgba(255,255,255,.12);color:#fff;border:1px solid rgba(255,255,255,.25)}</style>
      <div class="bg"><div class="box"><div class="icon">!</div>
      <h1>Stop — this looks like a scam</h1>
      <p>This page is pretending your device has a problem. Real companies like Microsoft, Apple or your bank never show warnings like this in a web page.</p>
      <ul><li>Don't call any number it shows.</li><li>Don't download or install anything it asks for.</li><li>Your device is fine — just close this page.</li></ul>
      <button class="a" data-a="close">Close this tab</button><button class="b" data-a="back">Take me back</button></div></div>`;
    sh.addEventListener('click', (e) => {
      const b = e.target.closest('button');
      if (!b) return;
      if (b.dataset.a === 'close') { try { host.closeTab(); } catch (er) { /* ignore */ } }
      if (b.dataset.a === 'back') { if (history.length > 1) history.back(); else location.replace('about:blank'); }
    });
    document.documentElement.appendChild(el);
  }
  document.addEventListener('fullscreenchange', () => setTimeout(checkScam, 300));

  // ------------------------------------------------------------ ad blocker: page parts + YouTube ads
  const YT_AD_CSS = `ytd-ad-slot-renderer,ytd-in-feed-ad-layout-renderer,ytd-promoted-sparkles-web-renderer,ytd-promoted-video-renderer,
    ytd-display-ad-renderer,ytd-banner-promo-renderer,ytd-statement-banner-renderer,#player-ads,#masthead-ad,ytd-merch-shelf-renderer,
    ytd-rich-item-renderer:has(ytd-ad-slot-renderer),ytd-rich-section-renderer:has(ytd-statement-banner-renderer),
    ytm-promoted-sparkles-web-renderer,ad-slot-renderer,ytm-companion-ad-renderer,.ytp-ad-overlay-container,.ytp-featured-product
    {display:none!important}`;
  let ytTimer = null;
  function adBlockPage() {
    if (!cfg || !cfg.adblock) return;
    if (cfg.cosmeticUrl && !document.getElementById('sw-cosmetic')) {
      const l = document.createElement('link');
      l.id = 'sw-cosmetic';
      l.rel = 'stylesheet';
      l.href = cfg.cosmeticUrl;
      (document.head || document.documentElement).appendChild(l);
    }
    if (cfg.siteCss && !document.getElementById('sw-sitecss')) {
      const st = document.createElement('style');
      st.id = 'sw-sitecss';
      st.textContent = cfg.siteCss;
      (document.head || document.documentElement).appendChild(st);
    }
    if (!/(^|\.)youtube\.com$/.test(location.hostname)) return;
    if (!document.getElementById('sw-ytads')) {
      const st = document.createElement('style');
      st.id = 'sw-ytads';
      st.textContent = YT_AD_CSS;
      (document.head || document.documentElement).appendChild(st);
    }
    if (!cfg.ytAds || ytTimer) return;
    let inAd = false;
    let wasMuted = false;
    let rate = 1;
    ytTimer = setInterval(() => {
      const p = document.querySelector('.html5-video-player');
      if (!p) return;
      const v = p.querySelector('video');
      const ad = p.classList.contains('ad-showing') || p.classList.contains('ad-interrupting');
      if (ad) {
        if (!inAd && v) { wasMuted = v.muted; rate = v.playbackRate || 1; try { host.ads(1); } catch (e) { /* ignore */ } }
        inAd = true;
        const skip = document.querySelector('.ytp-ad-skip-button, .ytp-ad-skip-button-modern, .ytp-skip-ad-button, .ytp-ad-skip-button-slot button, button[class*="skip-ad"]');
        if (skip) skip.click();
        if (v) {
          v.muted = true;
          try { v.playbackRate = 16; } catch (e) { /* ignore */ }
          if (isFinite(v.duration) && v.duration > 0.5) v.currentTime = v.duration - 0.1;
        }
      } else if (inAd) {
        inAd = false;
        if (v) { v.muted = wasMuted; try { v.playbackRate = rate; } catch (e) { /* ignore */ } }
      }
    }, 250);
  }

  // ------------------------------------------------------------ impersonation + new-site check
  // A copy of a real company's login or payment page on an address that isn't theirs.
  // s = strict: the name is too common to count from body text alone.
  const IMP_BRANDS = [
    ['British Gas', /british\s*gas/i, ['britishgas.co.uk', 'britishgas.com', 'centrica.com', 'hivehome.com']],
    ['Fasthosts', /fasthosts?/i, ['fasthosts.co.uk', 'fasthosts.com']],
    ['Octopus Energy', /octopus\s*energy/i, ['octopus.energy', 'octopusenergy.com']],
    ['EDF', /\bEDF(\s*Energy)?\b/, ['edfenergy.com', 'edf.fr', 'edf.co.uk']],
    ['E.ON', /\bE\.ON(\s*Next)?\b/, ['eonenergy.com', 'eon.com', 'eonnext.com']],
    ['OVO Energy', /\bOVO(\s*Energy)?\b/, ['ovoenergy.com', 'ovo.com']],
    ['ScottishPower', /scottish\s*power/i, ['scottishpower.co.uk', 'scottishpower.com']],
    ['Thames Water', /thames\s*water/i, ['thameswater.co.uk']],
    ['United Utilities', /united\s*utilities/i, ['unitedutilities.com']],
    ['Severn Trent', /severn\s*trent/i, ['stwater.co.uk', 'severntrent.com']],
    ['Yorkshire Water', /yorkshire\s*water/i, ['yorkshirewater.com']],
    ['TV Licensing', /tv\s*licen[cs]ing/i, ['tvlicensing.co.uk']],
    ['HMRC', /\bHMRC\b|HM\s*Revenue/i, ['gov.uk'], 1],
    ['DVLA', /\bDVLA\b/, ['gov.uk'], 1],
    ['GOV.UK', /\bGOV\.UK\b/, ['gov.uk'], 1],
    ['NHS', /\bNHS\b/, ['nhs.uk', 'nhs.net'], 1],
    ['Royal Mail', /royal\s*mail/i, ['royalmail.com', 'royalmail.co.uk', 'royalmailgroup.com'], 1],
    ['Evri', /\bEvri\b/i, ['evri.com'], 1],
    ['DPD', /\bDPD\b/, ['dpd.co.uk', 'dpd.com', 'dpdlocal.co.uk'], 1],
    ['DHL', /\bDHL\b/, ['dhl.com', 'dhl.co.uk', 'dhlparcel.co.uk'], 1],
    ['Barclays', /barclays|barclaycard/i, ['barclays.co.uk', 'barclays.com', 'barclaycard.co.uk']],
    ['HSBC', /\bHSBC\b/i, ['hsbc.co.uk', 'hsbc.com', 'hsbc.uk']],
    ['Lloyds Bank', /lloyds\s*bank/i, ['lloydsbank.com', 'lloydsbank.co.uk']],
    ['NatWest', /nat\s*west/i, ['natwest.com']],
    ['Santander', /santander/i, ['santander.co.uk', 'santander.com']],
    ['Halifax', /\bHalifax\b/, ['halifax.co.uk', 'halifax-online.co.uk'], 1],
    ['Nationwide', /\bNationwide\b/, ['nationwide.co.uk'], 1],
    ['Monzo', /\bmonzo\b/i, ['monzo.com', 'monzo.me']],
    ['Starling Bank', /starling\s*bank/i, ['starlingbank.com']],
    ['Revolut', /revolut/i, ['revolut.com', 'revolut.me']],
    ['TSB', /\bTSB\b/, ['tsb.co.uk']],
    ['Virgin Money', /virgin\s*money/i, ['virginmoney.com']],
    ['first direct', /first\s*direct/i, ['firstdirect.com']],
    ['Metro Bank', /metro\s*bank/i, ['metrobankonline.co.uk']],
    ['Bank of Scotland', /bank\s*of\s*scotland/i, ['bankofscotland.co.uk']],
    ['RBS', /royal\s*bank\s*of\s*scotland|\bRBS\b/, ['rbs.co.uk', 'rbs.com']],
    ['Co-operative Bank', /co-?op(erative)?\s*bank/i, ['co-operativebank.co.uk']],
    ['BT', /\bBT\b/, ['bt.com'], 1],
    ['Sky', /\bSky\b/, ['sky.com'], 1],
    ['Virgin Media', /virgin\s*media/i, ['virginmedia.com', 'virginmediao2.co.uk']],
    ['Vodafone', /vodafone/i, ['vodafone.co.uk', 'vodafone.com']],
    ['EE', /\bEE\b/, ['ee.co.uk'], 1],
    ['O2', /\bO2\b/, ['o2.co.uk', 'virginmediao2.co.uk'], 1],
    ['TalkTalk', /talk\s*talk/i, ['talktalk.co.uk']],
    ['Plusnet', /plusnet/i, ['plus.net', 'plusnet.com']],
    ['123 Reg', /123[\s-]?reg/i, ['123-reg.co.uk']],
    ['IONOS', /\bIONOS\b/i, ['ionos.co.uk', 'ionos.com', '1and1.co.uk']],
    ['GoDaddy', /go\s*daddy/i, ['godaddy.com']],
    ['Namecheap', /namecheap/i, ['namecheap.com']],
    ['PayPal', /pay\s*pal/i, ['paypal.com', 'paypal.me'], 1],
    ['Amazon', /\bAmazon\b/, ['amazon.co.uk', 'amazon.com', 'amazon.de', 'amazon.fr', 'amazon.it', 'amazon.es', 'amazon.ca', 'amazon.com.au', 'primevideo.com'], 1],
    ['Apple', /\bApple\s*(ID|Account)\b|\biCloud\b/, ['apple.com', 'icloud.com']],
    ['Microsoft', /\bMicrosoft\b|\bOffice\s*365\b|\bOutlook\b/, ['microsoft.com', 'microsoftonline.com', 'live.com', 'office.com', 'outlook.com', 'microsoft365.com', 'sharepoint.com'], 1],
    ['Google', /\bGoogle\b|\bGmail\b/, ['google.com', 'google.co.uk', 'youtube.com', 'gmail.com'], 1],
    ['Facebook', /\bFacebook\b/, ['facebook.com', 'messenger.com', 'meta.com'], 1],
    ['Instagram', /\bInstagram\b/, ['instagram.com'], 1],
    ['WhatsApp', /\bWhatsApp\b/, ['whatsapp.com'], 1],
    ['Netflix', /\bNetflix\b/i, ['netflix.com']],
    ['eBay', /\beBay\b/i, ['ebay.co.uk', 'ebay.com']],
    ['Disney+', /disney\s*\+|disney\s*plus/i, ['disneyplus.com']],
    ['Spotify', /\bSpotify\b/, ['spotify.com'], 1],
    ['Steam', /\bSteam\b/, ['steampowered.com', 'steamcommunity.com'], 1],
    ['Coinbase', /coinbase/i, ['coinbase.com']],
    ['Argos', /\bArgos\b/, ['argos.co.uk'], 1],
    ['Tesco', /\bTesco\b/, ['tesco.com'], 1],
    ["Sainsbury's", /sainsbury'?s/i, ['sainsburys.co.uk', 'sainsburysbank.co.uk'], 1],
    ['Currys', /\bCurrys\b/, ['currys.co.uk'], 1],
    ['John Lewis', /john\s*lewis/i, ['johnlewis.com']],
  ];
  const IMP_HOST = location.hostname.toLowerCase();
  const esc = (t) => String(t).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const onDomain = (list) => list.some((d) => IMP_HOST === d || IMP_HOST.endsWith('.' + d));
  let impDone = false;
  let ageAsked = false;
  let ageBanner = null;

  function visibleEl(el) {
    if (!el || el.disabled) return false;
    const r = el.getBoundingClientRect();
    return r.width > 4 && r.height > 4 && getComputedStyle(el).visibility !== 'hidden';
  }
  /** The password or card box on the page, if it has one. */
  function sensitiveInput() {
    const ins = document.querySelectorAll('input');
    for (const i of ins) {
      if (i.type === 'hidden' || !visibleEl(i)) continue;
      if (i.type === 'password') return i;
      const ac = (i.getAttribute('autocomplete') || '').toLowerCase();
      if (/cc-number|cc-csc|cc-exp/.test(ac)) return i;
      const hint = (i.name + ' ' + i.id + ' ' + (i.placeholder || '') + ' ' + (i.getAttribute('aria-label') || '')).toLowerCase();
      if (/card.?num|cc.?num|cvv|cvc|security.?code|sort.?code|account.?num/.test(hint)) return i;
    }
    return null;
  }
  // "Sign in with Google", "Pay with PayPal", "Delivered by Royal Mail" don't count
  const stripWith = (t) => t.replace(/\b(with|using|via|by|through|or)\s+[\w.&'+-]+(\s+[\w.&'+-]+)?/gi, ' ');

  function checkImpersonation() {
    if (impDone || !cfg || !cfg.impersonation || cfg.trusted || !/^https?:$/.test(location.protocol) || window !== window.top) return;
    const input = sensitiveInput();
    if (!input) return;
    const title = stripWith(document.title + ' ' + ((document.querySelector('meta[property="og:site_name"]') || {}).content || ''));
    const body = stripWith((document.body ? document.body.innerText : '').slice(0, 6000));
    // the area round the form
    let area = input.closest('form') || input.parentElement;
    for (let n = 0; area && n < 4 && (area.innerText || '').length < 200; n++) area = area.parentElement;
    const areaText = stripWith(((area && area.innerText) || '').slice(0, 2500));
    // logos near the top of the page
    let logos = '';
    document.querySelectorAll('img, svg, [class*="logo" i], [id*="logo" i]').forEach((el) => {
      const r = el.getBoundingClientRect();
      if (r.top > 320 + window.scrollY || r.width < 12) return;
      if (el.closest('button') && /with|continue/i.test(el.closest('button').innerText || '')) return;
      const src = (el.getAttribute('src') || '').split('/').pop();
      logos += ' ' + [el.getAttribute('alt'), el.getAttribute('aria-label'), el.getAttribute('title'), src,
        el.tagName === 'svg' ? (el.querySelector('title') || {}).textContent : '', el.className && el.className.baseVal === undefined ? (el.innerText || '').slice(0, 60) : ''].filter(Boolean).join(' ');
    });
    logos = logos.replace(/[_-]+/g, ' ');

    let best = null;
    for (const [name, re, domains, strict] of IMP_BRANDS) {
      if (onDomain(domains)) continue;
      const src = re.source;
      const phrase = new RegExp('(sign|log)\\s?(in|on)\\s+(to\\s+)?(your\\s+)?(' + src + ')|(' + src + ')\\s*(account|login|log in|sign in|online banking|online account|my account|customer login|online services|webmail|billing)', re.flags.includes('i') ? 'i' : '');
      let score = 0;
      if (re.test(title)) score += 3;
      if (re.test(logos)) score += 2;
      if (phrase.test(body) || phrase.test(title)) score += 3;
      if (!strict && re.test(areaText)) score += 2;
      if (score >= 5 && (!best || score > best.score)) best = { name, score, url: 'https://' + domains[0] + '/' };
    }
    if (!best) return;
    impDone = true;
    host.scam();
    showImpersonation(best);
  }

  function holdButton(btn, label, done) {
    let t = null;
    let start = 0;
    const fill = btn.querySelector('i');
    const stop = () => { clearInterval(t); t = null; fill.style.width = '0'; btn.querySelector('span').textContent = label; };
    const go = (e) => {
      e.preventDefault();
      start = Date.now();
      btn.querySelector('span').textContent = 'Keep holding…';
      t = setInterval(() => {
        const p = Math.min(1, (Date.now() - start) / 4000);
        fill.style.width = (p * 100) + '%';
        if (p >= 1) { stop(); done(); }
      }, 40);
    };
    btn.addEventListener('pointerdown', go);
    ['pointerup', 'pointerleave', 'pointercancel'].forEach((ev) => btn.addEventListener(ev, () => { if (t) stop(); }));
  }

  function showImpersonation(b) {
    const wrap = document.createElement('div');
    wrap.style.cssText = 'position:fixed;inset:0;z-index:2147483647';
    const sh = wrap.attachShadow({ mode: 'closed' });
    sh.innerHTML = `<style>
      .bg{position:fixed;inset:0;background:rgba(40,4,10,.72);backdrop-filter:blur(9px);-webkit-backdrop-filter:blur(9px);display:grid;place-items:center;padding:18px;font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
      .box{max-width:470px;width:100%;background:#2a0d10;border:1px solid rgba(239,68,68,.7);border-radius:22px;padding:26px 24px 20px;color:#fee2e2;box-shadow:0 30px 80px rgba(0,0,0,.6);text-align:center}
      .i{width:62px;height:62px;border-radius:50%;margin:0 auto 14px;background:#ef4444;display:grid;place-items:center;color:#fff;font:800 34px system-ui;box-shadow:0 0 0 10px rgba(239,68,68,.2)}
      h1{margin:0 0 8px;font-size:21px;color:#fff;line-height:1.25}
      .host{display:inline-block;margin:6px 0 12px;padding:4px 10px;border-radius:8px;background:rgba(0,0,0,.35);font:600 13px ui-monospace,Consolas,monospace;color:#fecaca;word-break:break-all}
      p{margin:0 0 16px;color:#fecaca}
      button{display:block;width:100%;margin-top:9px;padding:13px;border-radius:13px;border:0;font:700 15px system-ui;cursor:pointer;position:relative;overflow:hidden}
      .real{background:#fff;color:#991b1b}.close{background:#ef4444;color:#fff}
      .hold{background:transparent;color:#fca5a5;border:1px solid rgba(252,165,165,.35);font-weight:600;font-size:13px}
      .hold i{position:absolute;left:0;top:0;bottom:0;width:0;background:rgba(239,68,68,.35)}.hold span{position:relative}</style>
      <div class="bg"><div class="box"><div class="i">!</div>
      <h1>This may be a fake ${esc(b.name)} page</h1>
      <div class="host">${esc(IMP_HOST)}</div>
      <p>It looks like ${esc(b.name)} and asks for your password or card details, but it isn't on ${esc(b.name)}'s real website.
      Scammers copy real pages to steal logins and money. <b>Don't type anything here.</b></p>
      <button class="real">Take me to the real ${esc(b.name)}</button>
      <button class="close">Close this tab</button>
      <button class="hold"><i></i><span>Hold to say I trust this site</span></button></div></div>`;
    sh.querySelector('.real').onclick = () => { location.href = b.url; };
    sh.querySelector('.close').onclick = () => host.closeTab();
    holdButton(sh.querySelector('.hold'), 'Hold to say I trust this site', () => { host.trust(); wrap.remove(); });
    try { document.activeElement && document.activeElement.blur(); } catch (e) { /* ignore */ }
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    document.documentElement.appendChild(wrap);
    // keep it on top if the page tries to remove it
    new MutationObserver(() => { if (!wrap.isConnected) document.documentElement.appendChild(wrap); }).observe(document.documentElement, { childList: true });
  }

  function checkNewSite() {
    if (ageAsked || !cfg || !cfg.newSite || cfg.trusted || !/^https?:$/.test(location.protocol) || window !== window.top) return;
    if (!sensitiveInput()) return;
    ageAsked = true;
    host.domainAge((days) => {
      if (impDone || days < 0 || days >= 30) return;
      showNewSite(days);
    });
  }

  function showNewSite(days) {
    if (ageBanner) return;
    ageBanner = document.createElement('div');
    ageBanner.style.cssText = 'position:fixed;left:0;right:0;top:0;z-index:2147483646;display:flex;justify-content:center;pointer-events:none';
    const sh = ageBanner.attachShadow({ mode: 'closed' });
    const when = days === 0 ? 'today' : days === 1 ? 'yesterday' : `${days} days ago`;
    sh.innerHTML = `<style>
      .w{pointer-events:auto;margin:10px;max-width:580px;display:flex;gap:12px;align-items:flex-start;padding:14px 14px 14px 16px;border-radius:16px;
        background:#2a0d10;border:1px solid rgba(239,68,68,.6);color:#fee2e2;font:14px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;box-shadow:0 18px 50px rgba(0,0,0,.5)}
      .i{flex:none;width:30px;height:30px;border-radius:50%;background:#ef4444;color:#fff;display:grid;place-items:center;font:800 17px system-ui}
      b{color:#fff;display:block;margin-bottom:2px;font-size:15px}
      .r{display:flex;gap:8px;margin-top:10px;flex-wrap:wrap}
      button{padding:8px 13px;border:0;border-radius:10px;font:700 13px system-ui;cursor:pointer;position:relative;overflow:hidden}
      .c{background:#ef4444;color:#fff}.k{background:#fff;color:#991b1b}
      .h{background:transparent;color:#fca5a5;border:1px solid rgba(252,165,165,.35)}.h i{position:absolute;left:0;top:0;bottom:0;width:0;background:rgba(239,68,68,.35)}.h span{position:relative}</style>
      <div class="w"><div class="i">!</div><div><b>Careful — this website is brand new</b>
      ${esc(IMP_HOST)} was set up ${when}. Real companies' sites are years old; most scam sites are less than a month old.
      Don't enter passwords or card details unless you're sure it's genuine.
      <div class="r"><button class="c">Close this tab</button><button class="k">OK</button><button class="h"><i></i><span>Hold to trust this site</span></button></div></div></div>`;
    sh.querySelector('.c').onclick = () => host.closeTab();
    sh.querySelector('.k').onclick = () => { ageBanner.remove(); };
    holdButton(sh.querySelector('.h'), 'Hold to trust this site', () => { host.trust(); ageBanner.remove(); });
    document.documentElement.appendChild(ageBanner);
  }

  function guardForms() { checkImpersonation(); checkNewSite(); }
  let guardLooks = 0;
  const guardTimer = setInterval(() => { if (++guardLooks > 12) clearInterval(guardTimer); guardForms(); }, 1500);
  document.addEventListener('focusin', (e) => { if (e.target && e.target.tagName === 'INPUT') guardForms(); }, true);

  // ------------------------------------------------------------ breached password check
  // The password never leaves this page: it's turned into a SHA-1 fingerprint here, and only
  // the first 5 characters of that are sent to Have I Been Pwned (k-anonymity).
  const pwChecked = new Set();
  let pwBar = null;
  async function sha1(text) {
    const buf = await crypto.subtle.digest('SHA-1', new TextEncoder().encode(text));
    return Array.from(new Uint8Array(buf)).map((x) => x.toString(16).padStart(2, '0')).join('').toUpperCase();
  }
  async function checkPassword(input) {
    if (!cfg || !cfg.breachCheck || !window.crypto || !crypto.subtle || !host.pwned) return;
    const v = input.value;
    if (!v || v.length < 4 || v.length > 256) return;
    let hash;
    try { hash = await sha1(v); } catch (e) { return; }
    if (pwChecked.has(hash)) return;
    pwChecked.add(hash);
    host.pwned(hash, (count) => { if (count > 0 && input.value === v) showBreachWarning(input, count); });
  }
  function showBreachWarning(input, count) {
    if (pwBar) pwBar.remove();
    pwBar = document.createElement('div');
    pwBar.style.cssText = 'position:fixed;left:0;right:0;top:0;z-index:2147483646;display:flex;justify-content:center;pointer-events:none';
    const sh = pwBar.attachShadow({ mode: 'open' });
    const times = count >= 1000 ? Math.round(count / 1000).toLocaleString() + ',000+' : count.toLocaleString();
    sh.innerHTML = `<style>
      .w{pointer-events:auto;margin:10px;max-width:560px;display:flex;gap:12px;align-items:flex-start;padding:14px 14px 14px 16px;border-radius:16px;
        background:#2a0d10;border:1px solid rgba(239,68,68,.6);color:#fee2e2;font:14px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;
        box-shadow:0 18px 50px rgba(0,0,0,.5);animation:d .25s ease}
      @keyframes d{from{transform:translateY(-20px);opacity:0}}
      .i{flex:none;width:30px;height:30px;border-radius:50%;background:#ef4444;color:#fff;display:grid;place-items:center;font:800 17px system-ui}
      b{color:#fff;display:block;margin-bottom:2px;font-size:15px}
      button{margin-top:10px;padding:8px 14px;border:0;border-radius:10px;background:#fff;color:#991b1b;font:700 13px system-ui;cursor:pointer}</style>
      <div class="w"><div class="i">!</div><div><b>This password has been leaked</b>
      It has turned up ${times} time${count === 1 ? '' : 's'} in known data breaches, so criminals try it first.
      Change it for this site — Latchkey can make you a strong new one.<br><button>OK</button></div></div>`;
    sh.querySelector('button').onclick = () => { pwBar.remove(); pwBar = null; };
    document.documentElement.appendChild(pwBar);
    setTimeout(() => { if (pwBar) { pwBar.remove(); pwBar = null; } }, 30000);
  }
  const isPw = (t) => t && t.tagName === 'INPUT' && (t.type === 'password' || t.dataset.swPw === '1');
  document.addEventListener('change', (e) => { if (isPw(e.target)) checkPassword(e.target); }, true);
  document.addEventListener('focusout', (e) => { if (isPw(e.target)) checkPassword(e.target); }, true);
  document.addEventListener('submit', (e) => {
    try { e.target.querySelectorAll('input[type=password]').forEach(checkPassword); } catch (er) { /* ignore */ }
  }, true);
  // autofill (Latchkey, or the browser) can fill without a change event — look a few times after load
  let pwLooks = 0;
  const pwTimer = setInterval(() => {
    if (++pwLooks > 10) clearInterval(pwTimer);
    document.querySelectorAll('input[type=password]').forEach((i) => { if (i.value) checkPassword(i); });
  }, 1500);

  // ------------------------------------------------------------ start / refresh
  function start() {
    load();
    setTimeout(offerTranslate, 1200);
    setTimeout(checkScam, 1500);
    setTimeout(checkScam, 5000);
    adBlockPage();
    if (!cfg || !cfg.active) return;
    injectStyle();
    document.addEventListener('click', onReveal, true);
    scan(document);
    observer = new MutationObserver(queueScan);
    observer.observe(document.documentElement, { childList: true, subtree: true, characterData: true });
  }
  // YouTube & others update titles in place on SPA navigation
  window.addEventListener('yt-navigate-finish', () => queueScan());

  function refresh() {
    unhideAll();
    if (observer) { observer.disconnect(); observer = null; }
    document.removeEventListener('click', onReveal, true);
    seen = new WeakMap();
    start();
  }
  host.onRefresh(refresh);

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, { once: true });
  else start();
}
// ==== FILTER CORE END ====
