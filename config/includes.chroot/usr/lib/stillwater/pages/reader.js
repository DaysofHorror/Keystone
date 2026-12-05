// Stillwater reading mode — injected into a page to show its article as calm, clean text.
// Running it again closes reading mode. Shared by the PC and phone versions.
(function () {
  var old = document.getElementById('sw-reader');
  if (old) {
    old.remove();
    document.documentElement.style.overflow = '';
    return 'closed';
  }

  // ---------- find the article: give each paragraph's parent (and half to its grandparent) points
  var scores = new Map();
  var ps = document.querySelectorAll('p, pre, blockquote');
  function badBox(el) {
    var cls = ((typeof el.className === 'string' ? el.className : '') + ' ' + (el.id || '')).toLowerCase();
    return /comment|sidebar|footer|promo|related|share|cookie|advert|newsletter/.test(cls);
  }
  for (var i = 0; i < ps.length; i++) {
    var t = (ps[i].textContent || '').trim();
    if (t.length < 50) continue;
    var pts = Math.min(t.length, 700) + 100;
    var par = ps[i].parentElement;
    if (!par) continue;
    scores.set(par, (scores.get(par) || 0) + pts);
    if (par.parentElement) scores.set(par.parentElement, (scores.get(par.parentElement) || 0) + pts / 2);
  }
  var best = null, bestScore = 0;
  scores.forEach(function (sc, el) {
    if (badBox(el)) sc *= 0.2;
    if (sc > bestScore) { bestScore = sc; best = el; }
  });
  if (!best || bestScore < 500) return 'none';

  var title = (document.querySelector('meta[property="og:title"]') || {}).content ||
    ((document.querySelector('h1') || {}).textContent || document.title || '').trim();
  var site = (document.querySelector('meta[property="og:site_name"]') || {}).content || location.hostname.replace(/^www\./, '');

  // ---------- copy only the useful bits
  var out = document.createElement('div');
  var keep = 'P,H2,H3,H4,UL,OL,BLOCKQUOTE,PRE,FIGURE,IMG,TABLE';
  var seen = new Set();
  var walker = document.createTreeWalker(best, NodeFilter.SHOW_ELEMENT);
  var n;
  while ((n = walker.nextNode())) {
    if (keep.indexOf(n.tagName) === -1) continue;
    var skip = false;
    for (var p = n.parentElement; p && p !== best; p = p.parentElement) {
      if (seen.has(p)) { skip = true; break; }
    }
    if (skip) continue;
    if (n.closest('.sw-hidden, nav, aside, footer, form, [aria-hidden="true"]')) continue;
    var txt = (n.textContent || '').trim();
    if (n.tagName === 'P' && txt.length < 2) continue;
    if (n.tagName === 'IMG') {
      var src = n.currentSrc || n.src;
      if (!src || (n.naturalWidth && n.naturalWidth < 120)) continue;
      var img = document.createElement('img');
      img.src = src;
      img.alt = n.alt || '';
      out.appendChild(img);
      seen.add(n);
      continue;
    }
    if (n.tagName === 'FIGURE') {
      var fimg = n.querySelector('img');
      if (!fimg) continue;
      var fig = document.createElement('figure');
      var i2 = document.createElement('img');
      i2.src = fimg.currentSrc || fimg.src;
      fig.appendChild(i2);
      var cap = n.querySelector('figcaption');
      if (cap) { var c = document.createElement('figcaption'); c.textContent = cap.textContent.trim(); fig.appendChild(c); }
      out.appendChild(fig);
      seen.add(n);
      continue;
    }
    var clone = n.cloneNode(true);
    clone.querySelectorAll('script, style, button, svg, iframe, form, input').forEach(function (x) { x.remove(); });
    clone.querySelectorAll('*').forEach(function (x) {
      for (var a = x.attributes.length - 1; a >= 0; a--) {
        var name = x.attributes[a].name;
        if (name !== 'href' && name !== 'src' && name !== 'alt') x.removeAttribute(name);
      }
    });
    clone.removeAttribute('class');
    clone.removeAttribute('style');
    out.appendChild(clone);
    seen.add(n);
  }
  var words = (out.textContent || '').trim().split(/\s+/).length;
  if (words < 120) return 'none';
  var mins = Math.max(1, Math.round(words / 230));

  // ---------- build the reader
  var saved = {};
  try { saved = JSON.parse(localStorage.getItem('sw-reader') || '{}'); } catch (e) { saved = {}; }
  var theme = saved.theme || 'dusk';
  var size = saved.size || 20;

  var host = document.createElement('div');
  host.id = 'sw-reader';
  host.style.cssText = 'position:fixed;inset:0;z-index:2147483647;';
  var shadow = host.attachShadow({ mode: 'open' });
  shadow.innerHTML =
    '<style>' +
    ':host{all:initial}' +
    '.wrap{position:fixed;inset:0;overflow-y:auto;-webkit-overflow-scrolling:touch;transition:background .3s,color .3s}' +
    '.dusk{background:#14121f;color:#e4e1f0}.paper{background:#fbf8f1;color:#2b2a33}.sepia{background:#f1e7d0;color:#4a3b28}.night{background:#000;color:#bdbac9}' +
    '.bar{position:sticky;top:0;display:flex;gap:6px;align-items:center;justify-content:flex-end;padding:10px 14px;backdrop-filter:blur(12px);background:rgba(127,127,127,.08)}' +
    '.bar button{font:600 14px system-ui,sans-serif;border:1px solid rgba(127,127,127,.3);background:transparent;color:inherit;border-radius:10px;min-width:38px;height:36px;padding:0 10px;cursor:pointer}' +
    '.bar .sp{flex:1;font:600 12px system-ui,sans-serif;opacity:.55;letter-spacing:.06em;text-transform:uppercase;text-align:left}' +
    '.dot{width:22px;height:22px;border-radius:50%;padding:0!important;min-width:22px!important;height:22px!important}' +
    'article{max-width:680px;margin:0 auto;padding:26px 24px 120px;font-family:Georgia,"Iowan Old Style","Palatino Linotype",serif;line-height:1.7}' +
    'h1{font-size:1.75em;line-height:1.2;margin:.2em 0 .3em;font-weight:700}' +
    '.meta{font:13px system-ui,sans-serif;opacity:.6;margin-bottom:2em}' +
    'h2,h3,h4{line-height:1.3;margin:1.6em 0 .5em}' +
    'p{margin:0 0 1.1em}a{color:#8b7cf6}' +
    'img{max-width:100%;height:auto;border-radius:10px;display:block;margin:1.4em auto}' +
    'figure{margin:1.4em 0}figcaption{font:13px system-ui,sans-serif;opacity:.6;text-align:center;margin-top:-.6em}' +
    'blockquote{margin:1.4em 0;padding:.2em 1.2em;border-left:3px solid #8b5cf6;opacity:.9;font-style:italic}' +
    'pre{white-space:pre-wrap;font-size:.8em;background:rgba(127,127,127,.12);padding:14px;border-radius:10px}' +
    'table{border-collapse:collapse;font-size:.85em;width:100%}td,th{border:1px solid rgba(127,127,127,.3);padding:6px}' +
    '</style>' +
    '<div class="wrap ' + theme + '"><div class="bar"><span class="sp">Reading mode</span>' +
    '<button class="dot" data-t="dusk" style="background:#14121f"></button>' +
    '<button class="dot" data-t="paper" style="background:#fbf8f1"></button>' +
    '<button class="dot" data-t="sepia" style="background:#f1e7d0"></button>' +
    '<button class="dot" data-t="night" style="background:#000"></button>' +
    '<button data-s="-1">A−</button><button data-s="1">A+</button><button data-x>✕</button></div>' +
    '<article style="font-size:' + size + 'px"><h1></h1><div class="meta"></div><div class="body"></div></article></div>';
  shadow.querySelector('h1').textContent = title;
  shadow.querySelector('.meta').textContent = site + ' · ' + mins + ' min read';
  shadow.querySelector('.body').appendChild(out);

  var wrap = shadow.querySelector('.wrap');
  var art = shadow.querySelector('article');
  function persist() { try { localStorage.setItem('sw-reader', JSON.stringify({ theme: theme, size: size })); } catch (e) { /* ignore */ } }
  shadow.querySelector('.bar').addEventListener('click', function (e) {
    var b = e.target.closest('button');
    if (!b) return;
    if (b.dataset.t) { wrap.className = 'wrap ' + b.dataset.t; theme = b.dataset.t; persist(); }
    if (b.dataset.s) { size = Math.max(14, Math.min(30, size + 2 * Number(b.dataset.s))); art.style.fontSize = size + 'px'; persist(); }
    if (b.hasAttribute('data-x')) { host.remove(); document.documentElement.style.overflow = ''; }
  });
  document.documentElement.style.overflow = 'hidden';
  document.documentElement.appendChild(host);
  return 'opened';
})();
