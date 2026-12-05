/* Stillwater browser UI */
(() => {
  const NEWTAB = 'stillwater://app/newtab.html';
  const HISTORY = 'stillwater://app/history.html';
  const BOOKMARKS = 'stillwater://app/bookmarks.html';
  const REPORT = 'stillwater://app/report.html';
  const TODAY = 'stillwater://app/today.html';
  const EXTENSIONS = 'stillwater://app/extensions.html';
  const params = new URLSearchParams(location.search);
  const INCOGNITO = params.get('incognito') === '1';
  const HOME = INCOGNITO ? NEWTAB + '?incognito=1' : NEWTAB;
  const GROUP_COLORS = {
    violet: '#8b5cf6', blue: '#3b82f6', teal: '#14b8a6', green: '#22c55e',
    amber: '#f59e0b', rose: '#f43f5e', pink: '#ec4899', grey: '#94a3b8',
  };
  let groups = [];      // { id, name, color, collapsed }
  let nextGroup = 1;
  const ZOOMS = [0.33, 0.5, 0.67, 0.75, 0.8, 0.9, 1, 1.1, 1.25, 1.5, 1.75, 2, 2.5, 3];

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  let state = null;
  let tabs = [];
  let activeId = null;
  let nextId = 1;
  const closed = [];
  const downloads = new Map();
  let favCache = {};
  try { favCache = JSON.parse(localStorage.getItem('favCache') || '{}'); } catch { favCache = {}; }

  // ------------------------------------------------------------ helpers
  const hostOf = (u) => { try { return new URL(u).hostname.replace(/^www\./, ''); } catch { return ''; } };
  const isInternal = (u) => /^stillwater:/i.test(u || '');
  const active = () => tabs.find((t) => t.id === activeId);

  function favFor(url) {
    const h = hostOf(url);
    return h && favCache[h] ? `<img src="${esc(favCache[h])}" alt="">` : icon('globe');
  }
  function fixBrokenImages(root) {
    root.querySelectorAll('img').forEach((img) => {
      img.onerror = () => { const s = document.createElement('span'); s.innerHTML = icon('globe'); img.replaceWith(s.firstChild); };
    });
  }

  function toast(msg) {
    const t = $('#toast');
    t.textContent = msg;
    t.classList.add('show');
    clearTimeout(toast.timer);
    toast.timer = setTimeout(() => t.classList.remove('show'), 2600);
  }

  function prettyUrl(url) {
    if (!url || url.startsWith(NEWTAB)) return '';
    if (url.startsWith('stillwater://app/blocked.html')) {
      try { return new URL(url).searchParams.get('u') || url; } catch { return url; }
    }
    if (url.startsWith(HISTORY)) return 'stillwater://history';
    if (url.startsWith(BOOKMARKS)) return 'stillwater://bookmarks';
    if (url.startsWith(REPORT)) return 'stillwater://weekly-report';
    if (url.startsWith(TODAY)) return 'stillwater://blocked-today';
    if (url.startsWith(EXTENSIONS)) return 'stillwater://extensions';
    return url.replace(/^https:\/\//, '').replace(/^www\./, '').replace(/\/$/, '');
  }

  function directUrl(text) {
    const t = text.trim();
    if (!t) return null;
    if (/^(https?|stillwater|about):/i.test(t)) return t;
    if (/^localhost(:\d+)?(\/|$)/i.test(t) || /^\d{1,3}(\.\d{1,3}){3}(:\d+)?(\/|$)/.test(t)) return 'http://' + t;
    if (!/\s/.test(t) && /^[^\s/]+\.[a-z]{2,}(:\d+)?([/?#].*)?$/i.test(t)) return 'https://' + t;
    return null;
  }
  async function toUrl(text) {
    if (!text || !text.trim()) return null;
    return directUrl(text) || sw.searchUrl(text.trim());
  }

  // ------------------------------------------------------------ tabs
  function createTab(url = HOME, { background = false, index = null, group = null } = {}) {
    const id = nextId++;
    const wv = document.createElement('webview');
    wv.setAttribute('partition', INCOGNITO ? 'stillwater-incognito' : 'persist:stillwater');
    wv.setAttribute('allowpopups', '');
    wv.setAttribute('webpreferences', 'contextIsolation=yes, spellcheck=yes');
    wv.setAttribute('src', url);
    const el = document.createElement('div');
    el.className = 'tab';
    el.draggable = true;
    el.dataset.id = id;
    el.innerHTML = `<span class="fav"></span><span class="title"></span><span class="audio" hidden></span><button class="close" title="Close tab (Ctrl+W)">${icon('x')}</button>`;
    const tab = { id, wv, el, url, title: url.startsWith(NEWTAB) ? 'New tab' : prettyUrl(url), favicon: null, loading: true, ready: false, hidden: 0, zoom: 1, wcId: null, audible: false, muted: false, group };
    if (index === null || index > tabs.length) tabs.push(tab); else tabs.splice(index, 0, tab);
    $('#views').appendChild(wv);
    bindTab(tab);
    renderTab(tab);
    renderStrip();
    if (!background || !activeId) selectTab(id);
    saveSession();
    return tab;
  }

  function bindTab(tab) {
    const { wv, el } = tab;
    el.addEventListener('mousedown', (e) => {
      if (e.button === 1) { e.preventDefault(); closeTab(tab.id); }
      else if (e.button === 0 && !e.target.closest('.close, .audio')) selectTab(tab.id);
    });
    el.querySelector('.close').addEventListener('click', (e) => { e.stopPropagation(); closeTab(tab.id); });
    el.querySelector('.audio').addEventListener('click', (e) => {
      e.stopPropagation();
      tab.muted = !tab.muted;
      if (tab.ready) wv.setAudioMuted(tab.muted);
      renderTab(tab);
    });
    el.addEventListener('dblclick', (e) => e.stopPropagation());
    el.addEventListener('contextmenu', (e) => { e.preventDefault(); openTabMenu(tab, e.clientX, e.clientY); });
    // drag to reorder
    el.addEventListener('dragstart', (e) => { e.dataTransfer.setData('text/sw-tab', String(tab.id)); el.classList.add('dragging'); });
    el.addEventListener('dragend', () => { el.classList.remove('dragging'); $$('.tab.drop-before').forEach((t) => t.classList.remove('drop-before')); });
    el.addEventListener('dragover', (e) => { if (e.dataTransfer.types.includes('text/sw-tab')) { e.preventDefault(); el.classList.add('drop-before'); } });
    el.addEventListener('dragleave', () => el.classList.remove('drop-before'));
    el.addEventListener('drop', (e) => {
      e.preventDefault();
      el.classList.remove('drop-before');
      const from = tabs.findIndex((t) => t.id === Number(e.dataTransfer.getData('text/sw-tab')));
      if (from < 0) return;
      const [moved] = tabs.splice(from, 1);
      const to = tabs.indexOf(tab);
      tabs.splice(to, 0, moved);
      moved.group = tab.group; // dropping next to a grouped tab joins its group
      renderStrip();
      saveSession();
    });

    wv.addEventListener('did-attach', () => {
      try { tab.wcId = wv.getWebContentsId(); } catch { /* later */ }
      if (tab.wcId && tab.id === activeId && !INCOGNITO) sw.ext.tabActive(tab.wcId);
    });
    wv.addEventListener('dom-ready', () => {
      if (!tab.ready) {
        tab.ready = true;
        try { tab.wcId = wv.getWebContentsId(); } catch { /* ignore */ }
        if (tab.muted) wv.setAudioMuted(true);
      }
      if (tab.zoom !== 1) wv.setZoomFactor(tab.zoom);
      if (tab.id === activeId) updateNav();
    });
    wv.addEventListener('did-start-loading', () => {
      tab.loading = true;
      renderTab(tab);
      if (tab.id === activeId) { startProgress(); updateNav(); }
    });
    wv.addEventListener('did-stop-loading', () => {
      tab.loading = false;
      renderTab(tab);
      if (tab.id === activeId) { endProgress(); updateNav(); }
    });
    wv.addEventListener('did-navigate', (e) => {
      tab.url = e.url;
      tab.hidden = 0;
      if (!isInternal(e.url)) tab.favicon = favCache[hostOf(e.url)] || null;
      if (/^https?:/i.test(e.url) && !INCOGNITO) sw.addHistory(e.url, tab.title);
      if (e.url.startsWith('stillwater://app/blocked.html')) tab.title = 'Kept away';
      renderTab(tab);
      if (tab.id === activeId) updateNav();
      saveSession();
    });
    wv.addEventListener('did-navigate-in-page', (e) => {
      if (!e.isMainFrame) return;
      tab.url = e.url;
      if (/^https?:/i.test(e.url) && !INCOGNITO) sw.addHistory(e.url, tab.title);
      if (tab.id === activeId) updateNav();
      saveSession();
    });
    wv.addEventListener('page-title-updated', (e) => {
      tab.title = e.title || prettyUrl(tab.url);
      if (/^https?:/i.test(tab.url) && !INCOGNITO) sw.setHistoryTitle(tab.url, tab.title);
      renderTab(tab);
      if (tab.id === activeId) document.title = `${tab.title} — Stillwater`;
      saveSession();
    });
    wv.addEventListener('page-favicon-updated', (e) => {
      const f = (e.favicons || [])[0];
      if (!f || isInternal(tab.url)) return;
      tab.favicon = f;
      const h = hostOf(tab.url);
      if (h && favCache[h] !== f) {
        favCache[h] = f;
        const keys = Object.keys(favCache);
        if (keys.length > 400) delete favCache[keys[0]];
        try { localStorage.setItem('favCache', JSON.stringify(favCache)); } catch { /* ignore */ }
        renderBookmarksBar();
      }
      renderTab(tab);
    });
    wv.addEventListener('did-fail-load', (e) => {
      if (!e.isMainFrame || e.errorCode === -3 || e.errorCode === -20) return;
      tab.title = 'Couldn’t load page';
      renderTab(tab);
    });
    wv.addEventListener('found-in-page', (e) => {
      if (tab.id !== activeId) return;
      const r = e.result;
      $('#findCount').textContent = `${r.matches ? r.activeMatchOrdinal : 0}/${r.matches}`;
    });
    wv.addEventListener('media-started-playing', () => { tab.audible = true; renderTab(tab); });
    wv.addEventListener('media-paused', () => { tab.audible = false; renderTab(tab); });
    wv.addEventListener('enter-html-full-screen', () => document.body.classList.add('html-fs'));
    wv.addEventListener('leave-html-full-screen', () => document.body.classList.remove('html-fs'));
    wv.addEventListener('close', () => closeTab(tab.id));
    wv.addEventListener('focus', () => closePopovers());
  }

  function renderTab(tab) {
    const { el } = tab;
    el.classList.toggle('active', tab.id === activeId);
    el.classList.toggle('loading', tab.loading);
    const title = tab.title || 'New tab';
    el.title = title;
    el.querySelector('.title').textContent = title;
    const fav = el.querySelector('.fav');
    let favHtml;
    if (tab.url.startsWith(NEWTAB)) favHtml = icon('tab');
    else if (tab.url.startsWith(HISTORY)) favHtml = icon('clock');
    else if (tab.url.startsWith(BOOKMARKS)) favHtml = icon('star');
    else if (isInternal(tab.url)) favHtml = icon('shield');
    else if (tab.favicon) favHtml = `<img src="${esc(tab.favicon)}" alt="">`;
    else favHtml = icon('globe');
    if (fav.dataset.html !== favHtml) {
      fav.dataset.html = favHtml;
      fav.innerHTML = favHtml;
      const img = fav.querySelector('img');
      if (img) img.onerror = () => { fav.innerHTML = icon('globe'); };
    }
    const g = groupOf(tab);
    el.classList.toggle('grouped', !!g);
    el.style.setProperty('--g', g ? GROUP_COLORS[g.color] || GROUP_COLORS.violet : 'transparent');
    const audio = el.querySelector('.audio');
    audio.hidden = !(tab.audible || tab.muted);
    audio.innerHTML = icon(tab.muted ? 'mute' : 'speaker');
    audio.title = tab.muted ? 'Unmute tab' : 'Mute tab';
  }

  function layoutTabs() {
    const bar = $('#titlebar');
    const chips = $$('#tabs .gchip').reduce((a, c) => a + c.offsetWidth + 4, 0);
    const visible = tabs.filter((t) => !t.el.classList.contains('collapsed'));
    const avail = bar.clientWidth - 44 - 40 - (window.sw && window.sw.platform !== 'win32' && window.sw.platform !== 'darwin' ? 20 : 170) - (INCOGNITO ? 110 : 0) - chips;
    const per = Math.max(44, Math.min(220, Math.floor(avail / Math.max(1, visible.length))));
    for (const t of tabs) {
      t.el.style.width = per + 'px';
      t.el.style.flexBasis = per + 'px';
      t.el.classList.toggle('narrow', per < 84);
    }
  }
  window.addEventListener('resize', layoutTabs);

  function selectTab(id) {
    const tab = tabs.find((t) => t.id === id);
    if (!tab) return;
    activeId = id;
    const g = groupOf(tab);
    if (g && g.collapsed) { g.collapsed = false; renderStrip(); }
    for (const t of tabs) {
      t.wv.classList.toggle('active', t.id === id);
      renderTab(t);
    }
    tab.el.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    document.title = `${tab.title} — Stillwater`;
    if (tab.wcId && !INCOGNITO) { sw.ext.tabActive(tab.wcId); renderExtensions(); }
    if (!$('#findbar').hidden) closeFind();
    updateNav();
    if (tab.url.startsWith(NEWTAB)) setTimeout(() => focusAddress(), 30);
    else setTimeout(() => tab.wv.focus(), 0);
    saveSession();
  }

  function closeTab(id) {
    const i = tabs.findIndex((t) => t.id === id);
    if (i < 0) return;
    const tab = tabs[i];
    if (!tab.url.startsWith(NEWTAB)) closed.push({ url: tab.url, index: i });
    if (closed.length > 25) closed.shift();
    tabs.splice(i, 1);
    tab.el.style.transition = 'opacity .15s, max-width .2s';
    tab.el.style.opacity = '0';
    setTimeout(() => tab.el.remove(), 150);
    tab.wv.remove();
    pruneGroups();
    if (!tabs.length) { activeId = null; createTab(HOME); return; }
    if (activeId === id) {
      // prefer a neighbour that isn't hidden inside a collapsed group
      const pick = [tabs[i], tabs[i - 1], ...tabs].find((t) => t && !t.el.classList.contains('collapsed')) || tabs[0];
      selectTab(pick.id);
    }
    renderStrip();
    saveSession();
  }

  // ------------------------------------------------------------ tab groups
  function groupOf(tab) { return tab && tab.group ? groups.find((g) => g.id === tab.group) : null; }
  function pruneGroups() {
    groups = groups.filter((g) => tabs.some((t) => t.group === g.id));
  }

  /** Rebuild the tab strip order: group chips sit in front of their tabs. */
  function renderStrip() {
    const strip = $('#tabs');
    const frag = document.createDocumentFragment();
    let last = null;
    for (const t of tabs) {
      const g = groupOf(t);
      if (g && last !== g.id) frag.appendChild(groupChip(g));
      last = g ? g.id : null;
      t.el.classList.toggle('collapsed', !!(g && g.collapsed));
      frag.appendChild(t.el);
      renderTab(t);
    }
    strip.querySelectorAll('.gchip').forEach((c) => c.remove());
    strip.appendChild(frag);
    layoutTabs();
  }

  function groupChip(g) {
    const c = document.createElement('button');
    c.className = 'gchip' + (g.collapsed ? ' is-collapsed' : '');
    c.dataset.g = g.id;
    c.style.setProperty('--g', GROUP_COLORS[g.color] || GROUP_COLORS.violet);
    const count = tabs.filter((t) => t.group === g.id).length;
    c.innerHTML = `<span>${esc(g.name || ' ')}</span>${g.collapsed ? `<b>${count}</b>` : ''}`;
    c.title = `${g.name || 'Group'} — click to ${g.collapsed ? 'expand' : 'collapse'}, right-click for options`;
    c.addEventListener('click', () => {
      g.collapsed = !g.collapsed;
      const a = active();
      if (g.collapsed && a && a.group === g.id) {
        const other = tabs.find((t) => t.group !== g.id && !groupOf(t)?.collapsed);
        if (other) selectTab(other.id); else g.collapsed = false;
      }
      renderStrip();
      saveSession();
    });
    c.addEventListener('contextmenu', (e) => { e.preventDefault(); openGroupMenu(g, c); });
    return c;
  }

  function moveIntoGroup(tab, gid) {
    tab.group = gid;
    const members = tabs.filter((t) => t.group === gid && t !== tab);
    if (members.length) {
      tabs.splice(tabs.indexOf(tab), 1);
      const lastIdx = tabs.indexOf(members[members.length - 1]);
      tabs.splice(lastIdx + 1, 0, tab);
    }
  }

  function newGroup(tab, name = '') {
    const used = new Set(groups.map((g) => g.color));
    const color = Object.keys(GROUP_COLORS).find((c) => !used.has(c)) || 'violet';
    const g = { id: 'g' + Date.now().toString(36) + (nextGroup++), name, color, collapsed: false };
    groups.push(g);
    moveIntoGroup(tab, g.id);
    renderStrip();
    saveSession();
    // let them name it straight away
    setTimeout(() => {
      const chip = $(`#tabs .gchip[data-g="${g.id}"]`);
      if (chip) openGroupMenu(g, chip, true);
    }, 60);
    return g;
  }

  function hidePops() { $$('.pop.floating').forEach((p) => { p.hidden = true; }); }

  function placePop(pop, x, y) {
    pop.hidden = false;
    const w = pop.offsetWidth;
    const h = pop.offsetHeight;
    pop.style.left = Math.max(8, Math.min(window.innerWidth - w - 8, x)) + 'px';
    pop.style.top = Math.max(8, Math.min(window.innerHeight - h - 8, y)) + 'px';
  }

  function openTabMenu(tab, x, y) {
    hidePops();
    const pop = $('#tabMenu');
    const others = groups.filter((g) => g.id !== tab.group);
    pop.innerHTML = `
      <button data-a="newRight">New tab to the right</button>
      <button data-a="reload">Reload</button>
      <button data-a="dup">Duplicate</button>
      <button data-a="mute">${tab.muted ? 'Unmute tab' : 'Mute tab'}</button>
      <hr>
      <button data-a="newGroup">${icon('group')}Add to new group</button>
      ${others.map((g) => `<button data-a="toGroup" data-g="${g.id}"><i class="gdot" style="--g:${GROUP_COLORS[g.color]}"></i>Add to “${esc(g.name || 'Unnamed group')}”</button>`).join('')}
      ${tab.group ? '<button data-a="ungroup">Remove from group</button>' : ''}
      <hr>
      <button data-a="close">Close tab</button>
      <button data-a="closeOthers">Close other tabs</button>
      <button data-a="closeRight">Close tabs to the right</button>`;
    pop.onclick = (e) => {
      const b = e.target.closest('[data-a]');
      if (!b) return;
      pop.hidden = true;
      const i = tabs.indexOf(tab);
      switch (b.dataset.a) {
        case 'newRight': createTab(HOME, { index: i + 1, group: tab.group }); break;
        case 'reload': if (tab.ready) tab.wv.reload(); break;
        case 'dup': createTab(tab.url, { index: i + 1, group: tab.group }); break;
        case 'mute': tab.muted = !tab.muted; if (tab.ready) tab.wv.setAudioMuted(tab.muted); renderTab(tab); break;
        case 'newGroup': newGroup(tab); break;
        case 'toGroup': moveIntoGroup(tab, b.dataset.g); pruneGroups(); renderStrip(); saveSession(); break;
        case 'ungroup': tab.group = null; pruneGroups(); renderStrip(); saveSession(); break;
        case 'close': closeTab(tab.id); break;
        case 'closeOthers': tabs.filter((t) => t !== tab).forEach((t) => closeTab(t.id)); break;
        case 'closeRight': tabs.slice(i + 1).forEach((t) => closeTab(t.id)); break;
      }
    };
    placePop(pop, x, y);
  }

  function openGroupMenu(g, chip, focusName = false) {
    hidePops();
    const pop = $('#groupMenu');
    pop.innerHTML = `
      <input id="gName" placeholder="Name this group" maxlength="30" value="${esc(g.name)}">
      <div class="gcolors">${Object.entries(GROUP_COLORS).map(([k, v]) => `<button data-c="${k}" class="${g.color === k ? 'on' : ''}" style="--g:${v}" title="${k}"></button>`).join('')}</div>
      <hr>
      <button data-a="newTab">New tab in group</button>
      <button data-a="toggle">${g.collapsed ? 'Expand group' : 'Collapse group'}</button>
      <button data-a="ungroup">Ungroup</button>
      <button data-a="closeGroup">Close group</button>`;
    const name = $('#gName', pop);
    name.addEventListener('input', () => {
      g.name = name.value.trim();
      const span = chip.querySelector('span');
      if (span) span.textContent = g.name || ' ';
      layoutTabs();
      saveSession();
    });
    name.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === 'Escape') pop.hidden = true; });
    pop.onclick = (e) => {
      const c = e.target.closest('[data-c]');
      if (c) { g.color = c.dataset.c; renderStrip(); saveSession(); $$('.gcolors button', pop).forEach((x) => x.classList.toggle('on', x === c)); return; }
      const b = e.target.closest('[data-a]');
      if (!b) return;
      pop.hidden = true;
      const members = tabs.filter((t) => t.group === g.id);
      switch (b.dataset.a) {
        case 'newTab': createTab(HOME, { index: tabs.indexOf(members[members.length - 1]) + 1, group: g.id }); break;
        case 'toggle': chip.click(); break;
        case 'ungroup': members.forEach((t) => { t.group = null; }); pruneGroups(); renderStrip(); saveSession(); break;
        case 'closeGroup': members.forEach((t) => closeTab(t.id)); break;
      }
    };
    const r = chip.getBoundingClientRect();
    placePop(pop, r.left, r.bottom + 6);
    if (focusName) { name.focus(); name.select(); }
  }

  document.addEventListener('mousedown', (e) => {
    if (!e.target.closest('.pop.floating, .gchip')) hidePops();
  });

  function reopenTab() {
    const c = closed.pop();
    if (c) createTab(c.url, { index: c.index });
  }

  let sessionTimer = null;
  function saveSession() {
    if (INCOGNITO) return; // incognito windows leave no trace
    clearTimeout(sessionTimer);
    sessionTimer = setTimeout(() => sw.saveSession({
      tabs: tabs.map((t) => ({ url: t.url, title: t.title, group: t.group })),
      groups,
    }), 500);
  }

  async function navigate(text, tab = active()) {
    const url = await toUrl(text);
    if (!url || !tab) return;
    tab.url = url;
    if (tab.ready) tab.wv.loadURL(url).catch(() => {});
    else tab.wv.setAttribute('src', url);
    tab.wv.focus();
    updateNav();
  }

  // ------------------------------------------------------------ toolbar state
  function updateNav() {
    const tab = active();
    if (!tab) return;
    const ready = tab.ready;
    $('#backBtn').disabled = !ready || !tab.wv.canGoBack();
    $('#fwdBtn').disabled = !ready || !tab.wv.canGoForward();
    const rb = $('#reloadBtn');
    rb.dataset.icon = tab.loading ? 'stop' : 'reload';
    rb.title = tab.loading ? 'Stop' : 'Reload (Ctrl+R)';
    paintIcons(rb.parentElement);
    const addr = $('#address');
    if (document.activeElement !== addr) addr.value = prettyUrl(tab.url);
    const badge = $('#siteBadge');
    const ico = tab.url.startsWith('https:') ? 'lock' : tab.url.startsWith('http:') ? 'warn' : isInternal(tab.url) && !tab.url.startsWith(NEWTAB) ? 'shield' : 'search';
    badge.dataset.icon = ico;
    badge.className = ico === 'lock' ? 'secure' : ico === 'warn' ? 'insecure' : '';
    badge.title = ico === 'lock' ? 'Secure connection — site information' : ico === 'warn' ? 'Not secure — site information' : 'Site information';
    if (!$('#siteInfo').hidden && $('#siteInfo').dataset.wc !== String(tab.wcId)) $('#siteInfo').hidden = true;
    paintIcons(badge.parentElement);
    const isBm = state.bookmarks.some((b) => b.url === tab.url);
    $('#starBtn').classList.toggle('on', isBm);
    $('#starBtn').hidden = !/^https?:/.test(tab.url);
    $('#readerBtn').hidden = !/^https?:/.test(tab.url);
    $('#zoomVal').textContent = Math.round(tab.zoom * 100) + '%';
    updateShieldBtn();
  }

  function updateShieldBtn() {
    const tab = active();
    const btn = $('#shieldBtn');
    const on = state.shieldActive;
    btn.classList.toggle('off', !on);
    $('#shieldCount').textContent = on ? String(tab ? tab.hidden : 0) : 'Paused';
    btn.title = on ? `${tab ? tab.hidden : 0} headlines hidden on this page — News Shield (Ctrl+Shift+S)` : 'Shield paused';
  }

  let progTimer;
  function startProgress() {
    const p = $('#progress');
    clearTimeout(progTimer);
    p.className = '';
    void p.offsetWidth;
    p.className = 'run';
  }
  function endProgress() {
    const p = $('#progress');
    p.className = 'done';
    progTimer = setTimeout(() => { p.className = ''; }, 800);
  }

  // ------------------------------------------------------------ omnibox
  const addr = $('#address');
  const sugBox = $('#suggest');
  let sugItems = [];
  let sugSel = 0;

  function focusAddress() {
    closePopovers();
    addr.focus();
    addr.select();
  }

  addr.addEventListener('focus', () => {
    $('#omnibox').classList.add('focus');
    const t = active();
    if (t && /^https?:/.test(t.url)) addr.value = t.url;
    addr.select();
    justFocused = true;
  });
  let justFocused = false;
  addr.addEventListener('mouseup', (e) => {
    if (justFocused && addr.selectionStart === addr.selectionEnd) { e.preventDefault(); addr.select(); }
    justFocused = false;
  });
  addr.addEventListener('blur', () => {
    $('#omnibox').classList.remove('focus');
    setTimeout(() => { sugBox.hidden = true; updateNav(); }, 120);
  });
  let sugTimer;
  addr.addEventListener('input', () => { clearTimeout(sugTimer); sugTimer = setTimeout(showSuggestions, 50); });
  addr.addEventListener('keydown', async (e) => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      if (sugBox.hidden) return;
      e.preventDefault();
      sugSel = (sugSel + (e.key === 'ArrowDown' ? 1 : -1) + sugItems.length) % sugItems.length;
      paintSuggestions();
    } else if (e.key === 'Enter') {
      e.preventDefault();
      const pick = !sugBox.hidden && sugItems[sugSel];
      sugBox.hidden = true;
      if (pick && pick.url) navigate(pick.url);
      else navigate(addr.value);
    } else if (e.key === 'Escape') {
      sugBox.hidden = true;
      addr.value = prettyUrl(active()?.url);
      active()?.wv.focus();
    }
  });

  async function showSuggestions() {
    const q = addr.value.trim();
    if (!q) { sugBox.hidden = true; return; }
    const direct = directUrl(q);
    const typedIsUrl = !!direct;
    const first = direct || await sw.searchUrl(q);
    const blocked = typedIsUrl ? await sw.check(first) : null;
    const items = [{
      type: typedIsUrl ? 'go' : 'search',
      title: typedIsUrl ? q : `${q}`,
      url: first,
      sub: blocked ? 'On your News Shield — this will be kept away' : typedIsUrl ? 'Go to site' : `Search with ${engineName()}`,
      blocked: !!blocked,
    }];
    const res = await sw.suggest(q);
    for (const r of res) if (r.url !== first) items.push({ type: r.type, title: r.title, url: r.url, sub: prettyUrl(r.url) });
    if (addr.value.trim() !== q) return;
    sugItems = items;
    sugSel = 0;
    paintSuggestions();
    sugBox.hidden = false;
  }

  function engineName() {
    return { duckduckgo: 'DuckDuckGo', google: 'Google', bing: 'Bing', brave: 'Brave', ecosia: 'Ecosia' }[state.settings.searchEngine] || 'DuckDuckGo';
  }

  function paintSuggestions() {
    const ic = { search: 'search', go: 'globe', bookmark: 'star', history: 'clock' };
    sugBox.innerHTML = sugItems.map((s, i) => `
      <div class="sg ${i === sugSel ? 'sel' : ''} ${s.blocked ? 'blocked' : ''}" data-i="${i}">
        ${icon(s.blocked ? 'shield' : ic[s.type] || 'globe')}<span class="t">${esc(s.title)}</span><span class="u">${esc(s.sub || '')}</span>
      </div>`).join('');
  }
  sugBox.addEventListener('mousedown', (e) => {
    const row = e.target.closest('.sg');
    if (!row) return;
    e.preventDefault();
    const s = sugItems[Number(row.dataset.i)];
    sugBox.hidden = true;
    navigate(s.url);
  });

  // ------------------------------------------------------------ toolbar buttons
  $('#backBtn').onclick = () => active()?.wv.goBack();
  $('#fwdBtn').onclick = () => active()?.wv.goForward();
  $('#reloadBtn').onclick = () => { const t = active(); if (!t) return; t.loading ? t.wv.stop() : t.wv.reload(); };
  $('#homeBtn').onclick = () => navigate(HOME);
  $('#newTabBtn').onclick = () => createTab();
  $('#starBtn').onclick = () => toggleBookmark();
  $('#readerBtn').onclick = () => runCmd('reader');
  $('#shieldBtn').onclick = () => togglePanel('shield');
  $('#dlBtn').onclick = () => togglePanel('downloads');
  $('#paletteBtn').onclick = () => openPalette();
  $('#menuBtn').onclick = (e) => { e.stopPropagation(); const m = $('#menu'); m.hidden = !m.hidden; };
  $('#titlebar').addEventListener('dblclick', (e) => { if (e.target.id === 'tabs') createTab(); });

  $('#menu').addEventListener('click', (e) => {
    const b = e.target.closest('[data-cmd]');
    if (!b) return;
    runCmd(b.dataset.cmd);
    if (!['zoomIn', 'zoomOut'].includes(b.dataset.cmd)) $('#menu').hidden = true;
  });
  document.addEventListener('mousedown', (e) => {
    if (!e.target.closest('#menu, #menuBtn')) $('#menu').hidden = true;
  });

  function closePopovers() {
    $('#menu').hidden = true;
    sugBox.hidden = true;
    hidePops();
  }

  // ------------------------------------------------------------ zoom / find
  function zoom(dir) {
    const t = active();
    if (!t || !t.ready) return;
    let i = ZOOMS.findIndex((z) => Math.abs(z - t.zoom) < 0.01);
    if (i < 0) i = ZOOMS.indexOf(1);
    t.zoom = dir === 0 ? 1 : ZOOMS[Math.max(0, Math.min(ZOOMS.length - 1, i + dir))];
    t.wv.setZoomFactor(t.zoom);
    $('#zoomVal').textContent = Math.round(t.zoom * 100) + '%';
    toast(`Zoom ${Math.round(t.zoom * 100)}%`);
  }

  function openFind() {
    const fb = $('#findbar');
    fb.hidden = false;
    fb.style.top = ($('#body').getBoundingClientRect().top + 10) + 'px';
    const inp = $('#findInput');
    inp.focus();
    inp.select();
    if (inp.value) doFind(true);
  }
  function closeFind() {
    $('#findbar').hidden = true;
    const t = active();
    if (t && t.ready) t.wv.stopFindInPage('clearSelection');
    $('#findCount').textContent = '0/0';
  }
  function doFind(forward, next = false) {
    const t = active();
    const q = $('#findInput').value;
    if (!t || !t.ready) return;
    if (!q) { t.wv.stopFindInPage('clearSelection'); $('#findCount').textContent = '0/0'; return; }
    t.wv.findInPage(q, { forward, findNext: !next });
  }
  $('#findInput').addEventListener('input', () => doFind(true));
  $('#findInput').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') doFind(!e.shiftKey, true);
    if (e.key === 'Escape') closeFind();
  });
  $('#findNext').onclick = () => doFind(true, true);
  $('#findPrev').onclick = () => doFind(false, true);
  $('#findClose').onclick = closeFind;

  // ------------------------------------------------------------ commands
  function runCmd(cmd) {
    const t = active();
    const r = t && t.ready;
    switch (cmd) {
      case 'newTab': createTab(); break;
      case 'closeTab': if (t) closeTab(t.id); break;
      case 'reopenTab': reopenTab(); break;
      case 'duplicateTab': if (t) createTab(t.url, { index: tabs.indexOf(t) + 1 }); break;
      case 'nextTab': case 'prevTab': {
        if (!t) break;
        const i = tabs.indexOf(t);
        const n = (i + (cmd === 'nextTab' ? 1 : -1) + tabs.length) % tabs.length;
        selectTab(tabs[n].id);
        break;
      }
      case 'focusAddress': focusAddress(); break;
      case 'reload': if (r) t.wv.reload(); break;
      case 'hardReload': if (r) t.wv.reloadIgnoringCache(); break;
      case 'back': if (r && t.wv.canGoBack()) t.wv.goBack(); break;
      case 'forward': if (r && t.wv.canGoForward()) t.wv.goForward(); break;
      case 'home': navigate(HOME); break;
      case 'newWindow': sw.newWindow({ incognito: false }); break;
      case 'incognitoWindow': sw.newWindow({ incognito: true }); break;
      case 'bookmarkManager': createTab(BOOKMARKS); break;
      case 'report': createTab(REPORT); break;
      case 'today': createTab(TODAY); break;
      case 'extensions': createTab(EXTENSIONS); break;
      case 'clipPage': if (r && /^https?:/.test(t.url)) sw.clipPage(t.wcId); break;
      case 'translate': if (r && /^https?:/.test(t.url)) sw.translatePage(t.wcId); break;
      case 'reader': toggleReader(); break;
      case 'groupTab': if (t) { if (t.group) { t.group = null; pruneGroups(); renderStrip(); saveSession(); } else newGroup(t); } break;
      case 'find': openFind(); break;
      case 'bookmark': toggleBookmark(); break;
      case 'history': createTab(HISTORY); break;
      case 'downloads': openPanel('downloads'); break;
      case 'bookmarksPanel': openPanel('bookmarks'); break;
      case 'shieldPanel': togglePanel('shield'); break;
      case 'settings': openPanel('settings'); break;
      case 'palette': openPalette(); break;
      case 'print': if (r) t.wv.print(); break;
      case 'zoomIn': zoom(1); break;
      case 'zoomOut': zoom(-1); break;
      case 'zoomReset': zoom(0); break;
      case 'fullscreen': sw.fullscreen(); break;
      case 'devtools': if (r) (t.wv.isDevToolsOpened() ? t.wv.closeDevTools() : t.wv.openDevTools()); break;
      case 'toggleBookmarksBar': setSetting({ showBookmarksBar: !state.settings.showBookmarksBar }); break;
      case 'zenMode': document.body.classList.toggle('zen'); $('#zenExit').hidden = !document.body.classList.contains('zen'); break;
      case 'mute': if (t) { t.muted = !t.muted; if (r) t.wv.setAudioMuted(t.muted); renderTab(t); } break;
      case 'blockSite': if (t && /^https?:/.test(t.url)) { sw.addBlock(hostOf(t.url)).then(() => r && t.wv.reload()); } break;
      case 'clearData': openPanel('settings'); break;
      case 'escape':
        if (!$('#palette').hidden) closePalette();
        else if (!$('#confirm').hidden) $('#confirmCancel').click();
        else if (!$('#findbar').hidden) closeFind();
        else if (!$('#menu').hidden) $('#menu').hidden = true;
        else if (!$('#bmPop').hidden || !$('#folderPop').hidden || !$('#tabMenu').hidden || !$('#groupMenu').hidden) hidePops();
        break;
      default:
        if (/^tab[1-9]$/.test(cmd)) {
          const n = Number(cmd.slice(3));
          const target = n === 9 ? tabs[tabs.length - 1] : tabs[n - 1];
          if (target) selectTab(target.id);
        }
    }
  }
  sw.onCmd(runCmd);
  sw.onCloseWc(({ wcId }) => { const t = tabs.find((x) => x.wcId === wcId); if (t) closeTab(t.id); });

  // ------------------------------------------------------------ reading mode
  let readerSrc = null;
  async function toggleReader() {
    const t = active();
    if (!t || !t.ready || !/^https?:/.test(t.url)) return;
    try {
      readerSrc = readerSrc || await sw.readerSource();
      const r = await t.wv.executeJavaScript(readerSrc, true);
      if (r === 'none') toast('This page doesn’t have an article to read');
      t.reading = r === 'opened';
      $('#readerBtn').classList.toggle('on', !!t.reading);
    } catch { toast('Reading mode isn’t available on this page'); }
  }
  sw.onOpenTab(({ url, background }) => {
    const t = active();
    createTab(url, { background, index: t ? tabs.indexOf(t) + 1 : null });
  });
  sw.onToast(toast);
  sw.onFullscreen((fs) => document.body.classList.toggle('fullscreen', fs));
  sw.onHidden(({ wcId, n }) => {
    const t = tabs.find((x) => x.wcId === wcId);
    if (!t) return;
    t.hidden += n;
    if (t.id === activeId) {
      updateShieldBtn();
      const b = $('#shieldBtn');
      b.classList.remove('bump');
      void b.offsetWidth;
      b.classList.add('bump');
    }
  });

  // ------------------------------------------------------------ bookmarks
  async function saveBookmarks(list, folders = state.bookmarkFolders) {
    state = { ...state, ...(await sw.setBookmarks(list, folders)) };
    applyState();
  }

  /** Star button / Ctrl+D: bookmark the page, then show the edit popover (name + folder). */
  async function toggleBookmark() {
    const t = active();
    if (!t || !/^https?:/.test(t.url)) return;
    let i = state.bookmarks.findIndex((b) => b.url === t.url);
    if (i < 0) {
      await saveBookmarks(state.bookmarks.concat({ title: t.title || hostOf(t.url), url: t.url, folder: '' }));
      i = state.bookmarks.findIndex((b) => b.url === t.url);
    }
    openBookmarkPop(i);
  }

  function openBookmarkPop(i) {
    hidePops();
    const b = state.bookmarks[i];
    if (!b) return;
    const pop = $('#bmPop');
    const folders = state.bookmarkFolders || [];
    pop.innerHTML = `
      <h4>${icon('star')}Bookmarked</h4>
      <label>Name<input id="bmName" value="${esc(b.title)}"></label>
      <label>Folder<select id="bmFolder">
        <option value="">Bookmarks bar</option>
        ${folders.map((f) => `<option value="${esc(f)}" ${f === b.folder ? 'selected' : ''}>${esc(f)}</option>`).join('')}
        <option value="__new">+ New folder…</option>
      </select></label>
      <input id="bmNewFolder" placeholder="New folder name" maxlength="40" hidden>
      <div class="row"><button class="btn ghost" data-a="remove">Remove</button><button class="btn ghost" data-a="manage">Manage…</button><button class="btn primary" data-a="done">Done</button></div>`;
    const sel = $('#bmFolder', pop);
    const nf = $('#bmNewFolder', pop);
    sel.addEventListener('change', () => { nf.hidden = sel.value !== '__new'; if (!nf.hidden) nf.focus(); });
    const done = async () => {
      let folder = sel.value;
      let fl = folders.slice();
      if (folder === '__new') {
        folder = nf.value.trim().slice(0, 40);
        if (folder && !fl.includes(folder)) fl.push(folder);
      }
      const list = state.bookmarks.slice();
      const idx = list.findIndex((x) => x.url === b.url);
      if (idx >= 0) list[idx] = { ...list[idx], title: $('#bmName', pop).value.trim() || b.title, folder: folder || '' };
      pop.hidden = true;
      await saveBookmarks(list, fl);
    };
    pop.onkeydown = (e) => { if (e.key === 'Enter') done(); };
    pop.onclick = async (e) => {
      const a = e.target.closest('[data-a]');
      if (!a) return;
      if (a.dataset.a === 'done') done();
      if (a.dataset.a === 'manage') { pop.hidden = true; createTab(BOOKMARKS); }
      if (a.dataset.a === 'remove') {
        pop.hidden = true;
        await saveBookmarks(state.bookmarks.filter((x) => x.url !== b.url));
        toast('Bookmark removed');
      }
    };
    const r = $('#starBtn').getBoundingClientRect();
    placePop(pop, r.right - 300, r.bottom + 8);
    $('#bmName', pop).select();
  }

  function renderBookmarksBar() {
    const bar = $('#bookmarksBar');
    bar.classList.toggle('off', !state.settings.showBookmarksBar);
    const root = state.bookmarks.map((b, i) => ({ b, i })).filter(({ b }) => !b.folder);
    const folders = state.bookmarkFolders || [];
    bar.innerHTML = folders.map((f) => `<button class="bm folder" data-f="${esc(f)}" title="${esc(f)}">${icon('folder')}<span>${esc(f)}</span></button>`).join('') +
      root.map(({ b, i }) => `<button class="bm" data-i="${i}" title="${esc(b.title)}\n${esc(b.url)}">${favFor(b.url)}<span>${esc(b.title)}</span></button>`).join('') +
      `<button class="bm manage" data-manage title="Bookmark manager (Ctrl+Shift+O)">${icon('star')}<span>All bookmarks</span></button>`;
    // side panel: grouped by folder
    const sections = [['', 'Bookmarks bar'], ...folders.map((f) => [f, f])];
    $('#bmList').innerHTML = state.bookmarks.length ? sections.map(([key, label]) => {
      const items = state.bookmarks.map((b, i) => ({ b, i })).filter(({ b }) => (b.folder || '') === key);
      if (!items.length) return '';
      return `<div class="bmhead">${icon(key ? 'folder' : 'star')}${esc(label)}<span>${items.length}</span></div>` + items.map(({ b, i }) => `
      <div class="bmrow" data-i="${i}">${favFor(b.url)}<div class="meta"><div>${esc(b.title)}</div><small>${esc(prettyUrl(b.url))}</small></div>
      <button class="icon-btn small" data-del="${i}" title="Remove">${icon('trash')}</button></div>`).join('');
    }).join('') : '<p class="empty">No bookmarks yet. Press Ctrl+D on any page.</p>';
    fixBrokenImages(bar);
    fixBrokenImages($('#bmList'));
  }
  function openBookmark(i, e) {
    const b = state.bookmarks[i];
    if (!b) return;
    if (e && (e.ctrlKey || e.button === 1)) createTab(b.url, { background: true });
    else navigate(b.url);
  }
  function openFolderPop(folder, btn) {
    hidePops();
    const pop = $('#folderPop');
    const items = state.bookmarks.map((b, i) => ({ b, i })).filter(({ b }) => b.folder === folder);
    pop.innerHTML = (items.length ? items.map(({ b, i }) => `<button class="fitem" data-i="${i}">${favFor(b.url)}<span>${esc(b.title)}</span></button>`).join('')
      : '<p class="empty" style="padding:14px">This folder is empty</p>') +
      (items.length > 1 ? `<hr><button class="fitem" data-all>${icon('tab')}<span>Open all (${items.length})</span></button>` : '');
    fixBrokenImages(pop);
    pop.onclick = (e) => {
      const it = e.target.closest('[data-i]');
      if (it) { pop.hidden = true; openBookmark(Number(it.dataset.i), e); return; }
      if (e.target.closest('[data-all]')) { pop.hidden = true; items.forEach(({ b }) => createTab(b.url, { background: true })); }
    };
    pop.onauxclick = (e) => { const it = e.target.closest('[data-i]'); if (it && e.button === 1) createTab(state.bookmarks[Number(it.dataset.i)].url, { background: true }); };
    const r = btn.getBoundingClientRect();
    placePop(pop, r.left, r.bottom + 4);
  }
  $('#bookmarksBar').addEventListener('click', (e) => {
    const f = e.target.closest('[data-f]');
    if (f) { const pop = $('#folderPop'); if (!pop.hidden && pop.dataset.f === f.dataset.f) { pop.hidden = true; return; } $('#folderPop').dataset.f = f.dataset.f; openFolderPop(f.dataset.f, f); return; }
    if (e.target.closest('[data-manage]')) { createTab(BOOKMARKS); return; }
    const b = e.target.closest('.bm[data-i]');
    if (b) openBookmark(Number(b.dataset.i), e);
  });
  $('#bookmarksBar').addEventListener('auxclick', (e) => { const b = e.target.closest('.bm[data-i]'); if (b && e.button === 1) openBookmark(Number(b.dataset.i), e); });
  $('#bookmarksBar').addEventListener('contextmenu', (e) => {
    const b = e.target.closest('.bm[data-i]');
    if (!b) return;
    e.preventDefault();
    openBookmarkPopAt(Number(b.dataset.i), b);
  });
  function openBookmarkPopAt(i, el) {
    openBookmarkPop(i);
    const r = el.getBoundingClientRect();
    placePop($('#bmPop'), r.left, r.bottom + 6);
  }
  $('#bmList').addEventListener('click', (e) => {
    const del = e.target.closest('[data-del]');
    if (del) {
      const list = state.bookmarks.slice();
      list.splice(Number(del.dataset.del), 1);
      saveBookmarks(list);
      return;
    }
    const row = e.target.closest('.bmrow');
    if (row) openBookmark(Number(row.dataset.i), e);
  });
  $('#openHistory').onclick = () => createTab(HISTORY);
  $('#openManager').onclick = () => createTab(BOOKMARKS);

  // ------------------------------------------------------------ panel
  function openPanel(name) {
    const p = $('#panel');
    p.classList.add('open');
    p.setAttribute('aria-hidden', 'false');
    $$('.panel-tabs [data-panel]').forEach((b) => b.classList.toggle('active', b.dataset.panel === name));
    $$('.panel-page').forEach((s) => { s.hidden = s.id !== 'p-' + name; });
    p.dataset.page = name;
    if (name === 'shield') sw.getState().then((fresh) => { if (fresh) { state = { ...state, ...fresh }; renderShield(); } });
  }
  function closePanel() {
    $('#panel').classList.remove('open');
    $('#panel').setAttribute('aria-hidden', 'true');
    $('#panel').dataset.page = '';
  }
  function togglePanel(name) {
    const p = $('#panel');
    if (p.classList.contains('open') && p.dataset.page === name) closePanel(); else openPanel(name);
  }
  $$('.panel-tabs [data-panel]').forEach((b) => { b.onclick = () => openPanel(b.dataset.panel); });
  $('#panelClose').onclick = closePanel;

  // ------------------------------------------------------------ hold-to-confirm
  function setupHold(btn, onDone, label) {
    let timer;
    const ms = Number(btn.dataset.hold) || 4000;
    const lab = btn.querySelector('.hold-label');
    btn.style.setProperty('--hold', ms + 'ms');
    const cancel = () => {
      clearTimeout(timer);
      btn.classList.remove('holding');
      lab.textContent = btn.dataset.label || label || lab.textContent;
    };
    btn.addEventListener('pointerdown', (e) => {
      if (e.button !== 0) return;
      btn.dataset.label = btn.dataset.label || lab.textContent;
      btn.classList.add('holding');
      lab.textContent = 'Keep holding… take a breath';
      timer = setTimeout(() => { cancel(); onDone(); }, ms);
    });
    ['pointerup', 'pointerleave', 'pointercancel'].forEach((ev) => btn.addEventListener(ev, cancel));
  }

  let confirmResolve = null;
  function confirmHold(title, text) {
    $('#confirmTitle').textContent = title;
    $('#confirmText').textContent = text;
    $('#confirm').hidden = false;
    return new Promise((res) => { confirmResolve = res; });
  }
  setupHold($('#confirmHold'), () => { $('#confirm').hidden = true; confirmResolve?.(true); confirmResolve = null; }, 'Hold to confirm');
  $('#confirmCancel').onclick = () => { $('#confirm').hidden = true; confirmResolve?.(false); confirmResolve = null; };

  // ------------------------------------------------------------ shield panel
  async function setSetting(patch) {
    state = { ...state, ...(await sw.setSettings(patch)) };
    applyState();
  }
  async function setList(key, value) {
    state = { ...state, ...(await sw.setList(key, value)) };
    applyState();
  }

  setupHold($('#pauseHold'), async () => {
    state = { ...state, ...(await sw.pause(15)) };
    applyState();
    toast('Shield paused for 15 minutes. It switches itself back on.');
  });
  $('#resumeBtn').onclick = async () => {
    state = { ...state, ...(await sw.resume()) };
    applyState();
    toast('Shield back on. Calm restored.');
    const t = active();
    if (t && t.ready && /^https?:/.test(t.url)) t.wv.reload();
  };

  $('#topicList').addEventListener('click', async (e) => {
    const row = e.target.closest('.topic');
    if (!row) return;
    e.preventDefault();
    const key = row.dataset.key;
    const on = state.settings.categories[key];
    if (on) {
      const ok = await confirmHold(`Show ${state.topics[key].label.toLowerCase()} again?`,
        'Headlines on this topic will start appearing across the web again. You can switch it back on any time.');
      if (!ok) return;
    }
    setSetting({ categories: { [key]: !on } });
  });

  $('#modeSeg').addEventListener('click', (e) => {
    const b = e.target.closest('[data-mode]');
    if (b) setSetting({ filterMode: b.dataset.mode });
  });
  $('#adToggle').addEventListener('change', (e) => setSetting({ adblock: e.target.checked }));
  $('#adCosmetic').addEventListener('change', (e) => setSetting({ adCosmetic: e.target.checked }));
  $('#ytAds').addEventListener('change', (e) => setSetting({ ytAds: e.target.checked }));
  $$('[data-guard]').forEach((box) => box.addEventListener('change', async (e) => {
    const k = e.target.dataset.guard;
    if (!e.target.checked) {
      e.target.checked = true;
      const ok = await confirmHold('Turn off this protection?', 'Guardian protects you from scams and harmful downloads. You can switch it back on any time.');
      if (!ok) return;
      return setSetting({ guardian: { ...state.settings.guardian, [k]: false } });
    }
    setSetting({ guardian: { ...state.settings.guardian, [k]: true } });
  }));
  $$('[data-priv]').forEach((box) => box.addEventListener('change', async (e) => {
    const k = e.target.dataset.priv;
    if (!e.target.checked) {
      e.target.checked = true;
      const ok = await confirmHold('Turn off this privacy protection?', 'It keeps what you do online private. You can switch it back on any time.');
      if (!ok) return;
      return setSetting({ [k]: false });
    }
    setSetting({ [k]: true });
  }));
  $('#dnsSel').addEventListener('change', async (e) => {
    const v = e.target.value;
    if (v === 'off') {
      e.target.value = state.settings.dns;
      const ok = await confirmHold('Turn off private DNS?', 'Your Wi-Fi and internet provider will be able to see every site you visit.');
      if (!ok) return;
      e.target.value = 'off';
    }
    setSetting({ dns: v });
    toast(v === 'off' ? 'Private DNS off' : `Private DNS: ${(state.dnsProviders[v] || {}).name || v}`);
  });
  $('#trustClear').onclick = () => { setSetting({ trustedSites: [] }); toast('Forgot your trusted sites'); };
  $('#gRefresh').onclick = async () => {
    $('#gRefresh').textContent = 'Updating…';
    const st = await sw.refreshGuardian();
    if (st) { state = { ...state, ...st }; applyState(); }
    $('#gRefresh').textContent = 'Update protection lists now';
    toast('Protection lists updated');
  };

  // ------------------------------------------------------------ Chrome extensions (PC)
  let extState = { actions: [] };
  const activeWcId = () => { const t = tabs.find((x) => x.id === activeId); return t ? t.wcId : -1; };
  async function renderExtensions() {
    if (INCOGNITO) return;
    try { extState = (await sw.ext.getState()) || { actions: [] }; } catch { extState = { actions: [] }; }
    const bar = $('#extBar');
    const acts = extState.actions || [];
    $('#extBtn').hidden = false;
    bar.hidden = !acts.length;
    const tabId = activeWcId();
    bar.innerHTML = acts.slice(0, 6).map((a) => {
      const t = (a.tabs && a.tabs[tabId]) || {};
      const badge = t.text ?? a.text ?? '';
      const colour = t.color || a.color || '#ef4444';
      const q = new URLSearchParams({ tabId: String(tabId), partition: 'persist:stillwater' });
      if (t.iconModified || a.iconModified) q.append('t', t.iconModified || a.iconModified);
      return `<button class="ext-btn" data-ext="${esc(a.id)}" title="${esc(t.title || a.title || '')}">
        <img src="crx://extension-icon/${esc(a.id)}/32/2?${q}" alt="">${badge ? `<i style="background:${esc(colour)}">${esc(badge)}</i>` : ''}</button>`;
    }).join('');
  }
  if (!INCOGNITO) {
    sw.ext.observe(() => renderExtensions());
    sw.ext.onReady(() => renderExtensions());
    sw.ext.onChanged(() => renderExtensions());
    setTimeout(renderExtensions, 2500);
    $('#extBar').addEventListener('click', (e) => extActivate(e, 'click'));
    $('#extBar').addEventListener('contextmenu', (e) => { e.preventDefault(); extActivate(e, 'contextmenu'); });
    $('#extBtn').onclick = () => createTab(EXTENSIONS);
    sw.ext.onCreateTab(({ req, url, active }) => {
      const t = createTab(url, { background: !active });
      const wait = setInterval(() => { if (t && t.wcId) { clearInterval(wait); sw.ext.tabCreated(req, t.wcId); } }, 50);
      setTimeout(() => clearInterval(wait), 14000);
    });
    sw.ext.onSelectTab(({ wcId }) => { const t = tabs.find((x) => x.wcId === wcId); if (t) selectTab(t.id); });
  }
  function extActivate(e, eventType) {
    const b = e.target.closest('[data-ext]');
    if (!b) return;
    const r = b.getBoundingClientRect();
    sw.ext.activate({
      eventType, extensionId: b.dataset.ext, tabId: activeWcId(),
      anchorRect: { x: Math.round(r.left), y: Math.round(r.top), width: Math.round(r.width), height: Math.round(r.height) },
      alignment: 'bottom left',
    }).catch(() => {});
  }

  // ------------------------------------------------------------ site info padlock
  const PERM_LABEL = { camera: 'Camera', microphone: 'Microphone', location: 'Location' };
  const PERM_ICON = { camera: '📷', microphone: '🎙️', location: '📍' };
  function fmtDate(t) { return new Date(t).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }); }
  async function openSiteInfo() {
    const tab = active();
    const box = $('#siteInfo');
    if (!box.hidden) { box.hidden = true; return; }
    if (!tab || !tab.wcId) return;
    box.innerHTML = '<div class="si-load">Checking this site…</div>';
    box.hidden = false;
    const i = await sw.siteInfo(tab.wcId);
    if (!i) { box.hidden = true; return; }
    if (!i.web) {
      box.innerHTML = `<div class="si-head ok"><span>${icon('shield')}</span><div><b>Stillwater page</b><small>This is one of Stillwater's own pages.</small></div></div>`;
      return;
    }
    const c = i.cert;
    const conn = !i.secure
      ? `<div class="si-head bad"><span>${icon('warn')}</span><div><b>Not secure</b><small>Anyone on your network could see or change this page. Don't enter passwords or card details.</small></div></div>`
      : c && !c.valid
        ? `<div class="si-head bad"><span>${icon('warn')}</span><div><b>Certificate problem</b><small>${esc(c.error || 'The certificate could not be checked.')}</small></div></div>`
        : `<div class="si-head ok"><span>${icon('lock')}</span><div><b>Connection is secure</b><small>Information you send to ${esc(i.host)} is private while it travels.</small></div></div>`;
    const cert = c ? `<div class="si-row si-cert"><span>Certificate</span><b>${esc(c.owner || c.subject)}</b><small>Issued by ${esc(c.issuer || 'unknown')} · valid until ${fmtDate(c.to)}</small></div>` : '';
    const b = i.blocked || {};
    const blockedTxt = (b.ad || b.tracker)
      ? `${(b.ad || 0).toLocaleString()} ads and ${(b.tracker || 0).toLocaleString()} trackers from ${b.companies} companies blocked here today`
      : 'No ads or trackers blocked on this site yet today';
    const perms = ['camera', 'microphone', 'location'].map((k) => `
      <div class="si-perm"><span>${PERM_ICON[k]} ${PERM_LABEL[k]}</span>
        <select data-perm="${k}">${['ask', 'allow', 'block'].map((v) => `<option value="${v}" ${i.perms[k] === v ? 'selected' : ''}>${v === 'ask' ? 'Ask' : v === 'allow' ? 'Allow' : 'Block'}</option>`).join('')}</select></div>`).join('');
    box.innerHTML = `
      <div class="si-site">${esc(i.host)}</div>
      ${conn}${cert}
      <div class="si-sec">Permissions</div>${perms}
      <div class="si-perm"><span>🔔 Notifications</span><em>Always blocked</em></div>
      <div class="si-sec">Privacy</div>
      <div class="si-row"><span>${icon('shield')}</span><small>${esc(blockedTxt)}</small></div>
      <div class="si-row"><span>🍪</span><small>${i.cookies ? `${i.cookies} cookie${i.cookies === 1 ? '' : 's'} stored for ${esc(i.reg)}` : 'No cookies stored for this site'}</small></div>
      ${i.trusted ? `<div class="si-row"><span>✅</span><small>You marked this site as trusted · <a data-si="untrust">Stop trusting</a></small></div>` : ''}
      <div class="si-acts"><button class="btn ghost" data-si="clear">Clear cookies &amp; site data</button><button class="btn ghost" data-si="reset">Reset permissions</button></div>`;
    paintIcons(box);
    box.dataset.host = i.host;
    box.dataset.wc = tab.wcId;
  }
  $('#siteBadge').addEventListener('click', (e) => { e.stopPropagation(); openSiteInfo(); });
  $('#siteInfo').addEventListener('click', async (e) => {
    e.stopPropagation();
    const a = e.target.closest('[data-si]');
    if (!a) return;
    const box = $('#siteInfo');
    if (a.dataset.si === 'clear') {
      a.textContent = 'Clearing…';
      await sw.clearSite(Number(box.dataset.wc));
      box.hidden = true;
      toast(`Cleared cookies and data for ${box.dataset.host}`);
    } else if (a.dataset.si === 'reset') {
      for (const k of ['camera', 'microphone', 'location']) await sw.setSitePerm(box.dataset.host, k, 'ask');
      box.hidden = true;
      toast('Permissions reset — the site will ask again');
    } else if (a.dataset.si === 'untrust') {
      await sw.untrustSite(box.dataset.host);
      box.hidden = true;
      toast('Stillwater will check this site again');
    }
  });
  $('#siteInfo').addEventListener('change', async (e) => {
    const k = e.target.dataset.perm;
    if (!k) return;
    await sw.setSitePerm($('#siteInfo').dataset.host, k, e.target.value);
    toast(`${PERM_LABEL[k]}: ${e.target.selectedOptions[0].textContent} for ${$('#siteInfo').dataset.host}`);
  });
  document.addEventListener('click', () => { $('#siteInfo').hidden = true; });

  // a site wants the camera, microphone or location
  const permQueue = [];
  function showPermAsk() {
    const box = $('#permAsk');
    const p = permQueue[0];
    if (!p) { box.hidden = true; return; }
    const what = p.kinds.map((k) => PERM_LABEL[k].toLowerCase()).join(' and ');
    box.innerHTML = `<div class="pa-ico">${p.kinds.map((k) => PERM_ICON[k]).join('')}</div>
      <div class="pa-txt"><b>${esc(p.host)}</b> wants to use your ${esc(what)}</div>
      <button class="btn ghost" data-pa="block">Block</button><button class="btn primary" data-pa="allow">Allow</button>`;
    box.hidden = false;
  }
  sw.onPermAsk((p) => { permQueue.push(p); showPermAsk(); const t = tabs.find((x) => x.wcId === p.wcId); if (t && t.id !== activeId) selectTab(t.id); });
  $('#permAsk').addEventListener('click', (e) => {
    const b = e.target.closest('[data-pa]');
    if (!b) return;
    const p = permQueue.shift();
    if (p) sw.permAnswer(p.id, b.dataset.pa === 'allow', true);
    showPermAsk();
  });

  // ------------------------------------------------------------ download guard
  const dlQueue = [];
  function showDlConfirm() {
    const box = $('#dlConfirm');
    const d = dlQueue[0];
    if (!d) { box.hidden = true; return; }
    const size = d.size ? ` · ${fmtBytes(d.size)}` : '';
    const reason = d.unasked && d.risky
      ? `<b>${esc(d.host)}</b> tried to download a program file without you clicking anything.`
      : d.unasked ? `<b>${esc(d.host)}</b> tried to start a download without you clicking anything.`
        : `This is a program file. Only open it if you trust <b>${esc(d.host)}</b> and meant to download it.`;
    box.className = d.unasked ? 'danger' : 'warn';
    box.innerHTML = `<div class="dlc-ico">${icon('shield')}</div><div class="dlc-txt"><b class="dlc-file">${esc(d.file)}${size}</b><span>${reason}</span></div>
      <button class="btn ghost" data-a="block">Block</button><button class="btn ${d.unasked ? 'ghost' : 'primary'}" data-a="allow">Download anyway</button>`;
    box.hidden = false;
  }
  sw.onDlConfirm((d) => { dlQueue.push(d); showDlConfirm(); });
  $('#dlConfirm').addEventListener('click', (e) => {
    const b = e.target.closest('[data-a]');
    if (!b) return;
    const d = dlQueue.shift();
    if (d) {
      sw.dlDecide(d.id, b.dataset.a === 'allow');
      toast(b.dataset.a === 'allow' ? `Downloading ${d.file}` : `Blocked ${d.file}`);
    }
    showDlConfirm();
  });

  const getList = (key) => (key === 'calmTopics' ? state.settings.calmTopics || [] : state[key] || []);
  const putList = (key, v) => (key === 'calmTopics' ? setSetting({ calmTopics: [...new Set(v.map((x) => x.trim()).filter(Boolean))].slice(0, 30) }) : setList(key, v));
  function setupChips(boxId, key, { confirmAdd = null } = {}) {
    const box = $('#' + boxId);
    const input = box.querySelector('input');
    box.addEventListener('click', (e) => {
      const x = e.target.closest('[data-rm]');
      if (x) {
        const list = getList(key).slice();
        list.splice(Number(x.dataset.rm), 1);
        putList(key, list);
      } else input.focus();
    });
    input.addEventListener('keydown', async (e) => {
      if (e.key === 'Backspace' && !input.value && getList(key).length && !confirmAdd) {
        putList(key, getList(key).slice(0, -1));
        return;
      }
      if (e.key !== 'Enter' && e.key !== ',') return;
      e.preventDefault();
      const vals = input.value.split(',').map((v) => v.trim()).filter(Boolean);
      if (!vals.length) return;
      if (confirmAdd && !(await confirmAdd(vals))) return;
      input.value = '';
      putList(key, getList(key).concat(vals));
    });
  }
  function paintChips(boxId, key) {
    const box = $('#' + boxId);
    const input = box.querySelector('input');
    box.querySelectorAll('.chip').forEach((c) => c.remove());
    const frag = document.createDocumentFragment();
    getList(key).forEach((v, i) => {
      const c = document.createElement('span');
      c.className = 'chip';
      c.innerHTML = `${esc(v)}<button data-rm="${i}" title="Remove">${icon('x')}</button>`;
      frag.appendChild(c);
    });
    box.insertBefore(frag, input);
  }
  setupChips('kwInput', 'customKeywords');
  setupChips('calmInput', 'calmTopics');
  $('#ccToggle').addEventListener('change', (e) => setSetting({ commentCalm: e.target.checked }));
  $('#guardSel').addEventListener('change', (e) => setSetting({ guardMinutes: Number(e.target.value) }));

  // ------------------------------------------------------------ modes
  const DAYS = ['S', 'M', 'T', 'W', 'T', 'F', 'S'];
  const DAY_ORDER = [1, 2, 3, 4, 5, 6, 0];
  const MODE_LABEL = { swap: 'calm swaps', hide: 'remove', blur: 'blur' };
  const openModes = new Set();
  function describeDays(days) {
    const d = [...days].sort().join(',');
    if (d === '0,1,2,3,4,5,6') return 'Every day';
    if (d === '1,2,3,4,5') return 'Weekdays';
    if (d === '0,6') return 'Weekends';
    return DAY_ORDER.filter((x) => days.includes(x)).map((x) => ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][x]).join(', ') || 'No days';
  }
  function renderModes() {
    const live = state.activeProfile && state.activeProfile.id;
    $('#modeNow').innerHTML = live
      ? `<span class="dot"></span><span><b>${esc(state.activeProfile.name)} mode</b> is on until ${esc(state.activeProfile.end === '24:00' ? 'midnight' : state.activeProfile.end)}</span>`
      : '<span>Using your normal shield settings</span>';
    $('#modeList').innerHTML = (state.profiles || []).map((p) => {
      const open = openModes.has(p.id);
      return `<div class="mode-card ${live === p.id ? 'live' : ''}" data-id="${p.id}">
        <div class="mhead" data-toggle-open>
          <div class="meta"><b>${esc(p.name)} ${live === p.id ? '<span class="live-tag">ON NOW</span>' : ''}</b>
          <small>${describeDays(p.days)} · ${esc(p.start)}–${esc(p.end === '24:00' ? '24:00' : p.end)} · ${MODE_LABEL[p.mode] || p.mode}${p.commentCalm ? ' · comment calm' : ''}${p.guardMinutes ? ' · nudge ' + p.guardMinutes + 'm' : ''}</small></div>
          <label data-stop><input type="checkbox" data-k="enabled" ${p.enabled ? 'checked' : ''}><i></i></label>
        </div>
        ${open ? `<div class="mbody">
          <div class="row"><span>Days</span><span class="days">${DAY_ORDER.map((d) => `<button data-day="${d}" class="${p.days.includes(d) ? 'on' : ''}">${DAYS[d]}</button>`).join('')}</span></div>
          <div class="row"><span>From</span><input type="time" data-k="start" value="${esc(p.start)}"> to <input type="time" data-k="end" value="${esc(p.end === '24:00' ? '23:59' : p.end)}"></div>
          <div class="row"><span>Filtering</span><select data-k="mode">${['swap', 'hide', 'blur'].map((m) => `<option value="${m}" ${p.mode === m ? 'selected' : ''}>${{ swap: 'Swap for something calm', hide: 'Remove completely', blur: 'Blur' }[m]}</option>`).join('')}</select></div>
          <div class="row"><span>Topics</span><span class="tchips">${Object.entries(state.topics).map(([k, t]) => `<button data-topic="${k}" class="${p.categories[k] !== false ? 'on' : ''}">${esc(t.label)}</button>`).join('')}</span></div>
          <div class="row"><span>Comments</span><label class="mini-switch"><input type="checkbox" data-k="commentCalm" ${p.commentCalm ? 'checked' : ''}> Hide comment sections</label></div>
          <div class="row"><span>Nudge after</span><select data-k="guardMinutes">${[0, 10, 15, 20, 30, 45, 60].map((m) => `<option value="${m}" ${Number(p.guardMinutes) === m ? 'selected' : ''}>${m ? m + ' min' : 'Off'}</option>`).join('')}</select></div>
        </div>` : ''}
      </div>`;
    }).join('');
  }
  async function saveModes(list) {
    state = { ...state, ...(await sw.setProfiles(list)) };
    applyState();
  }
  function modeById(id) { return structuredClone((state.profiles || []).find((p) => p.id === id)); }
  $('#modeList').addEventListener('click', async (e) => {
    const card = e.target.closest('.mode-card');
    if (!card) return;
    const id = card.dataset.id;
    if (e.target.closest('[data-stop]')) return; // handled by change
    const p = modeById(id);
    const dayBtn = e.target.closest('[data-day]');
    const topicBtn = e.target.closest('[data-topic]');
    if (dayBtn) {
      const d = Number(dayBtn.dataset.day);
      p.days = p.days.includes(d) ? p.days.filter((x) => x !== d) : p.days.concat(d);
      return saveModes(state.profiles.map((x) => (x.id === id ? p : x)));
    }
    if (topicBtn) {
      const k = topicBtn.dataset.topic;
      p.categories = { ...p.categories, [k]: p.categories[k] === false };
      return saveModes(state.profiles.map((x) => (x.id === id ? p : x)));
    }
    if (e.target.closest('[data-toggle-open]')) {
      if (openModes.has(id)) openModes.delete(id); else openModes.add(id);
      renderModes();
    }
  });
  $('#modeList').addEventListener('change', (e) => {
    const card = e.target.closest('.mode-card');
    const k = e.target.dataset.k;
    if (!card || !k) return;
    const p = modeById(card.dataset.id);
    let v = e.target.type === 'checkbox' ? e.target.checked : e.target.value;
    if (k === 'guardMinutes') v = Number(v);
    if (k === 'end' && v === '23:59') v = '24:00';
    p[k] = v;
    saveModes(state.profiles.map((x) => (x.id === p.id ? p : x)));
  });

  function fmtDur(secs) {
    const m = Math.round(secs / 60);
    if (m < 1) return '<1m';
    const h = Math.floor(m / 60);
    return h ? `${h}h ${m % 60}m` : `${m}m`;
  }
  function renderDay(st) {
    const d = st && st.day;
    if (!d || !d.total) { $('#dayBox').innerHTML = '<p class="hint">Time you spend on sites today shows up here. Incognito isn’t counted.</p>'; return; }
    const max = Math.max(...d.sites.map((x) => x.secs), 1);
    $('#dayBox').innerHTML = `<div class="day-total"><b>${fmtDur(d.total)}</b><span>browsing today${d.nudges ? ` · ${d.nudges} scroll nudge${d.nudges > 1 ? 's' : ''}` : ''}</span></div>` +
      d.sites.map((x) => `<div class="day-row"><span>${esc(x.host)}</span><span class="t">${fmtDur(x.secs)}</span><div class="bar"><i style="width:${Math.max(3, Math.round((x.secs / max) * 100))}%"></i></div></div>`).join('');
  }
  setupChips('exInput', 'exceptions');
  setupChips('blockInput', 'customBlock');
  setupChips('allowInput', 'allow', {
    confirmAdd: (vals) => confirmHold('Let this through?', `${vals.join(', ')} will be completely ignored by the shield — no blocking, no headline filtering.`),
  });

  function renderShield() {
    const s = state;
    const on = s.shieldActive;
    $('#shieldHero').classList.toggle('off', !on);
    $('#shieldTitle').textContent = on ? 'Shield is on' : 'Shield paused';
    if (on) $('#shieldSub').textContent = 'News sites and bad-news headlines are kept off your screen.';
    else if (s.pauseUntil > Date.now()) $('#shieldSub').textContent = `Switches back on by itself at ${new Date(s.pauseUntil).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}.`;
    else $('#shieldSub').textContent = 'Protection is off.';
    $('#pauseBox').hidden = !on;
    $('#resumeBtn').hidden = on;

    $('#topicList').innerHTML = Object.entries(s.topics).map(([k, t]) => `
      <div class="topic" data-key="${k}"><div class="meta"><b>${esc(t.label)}</b><small>${esc(t.desc)} · ${t.count} words</small></div>
      <input type="checkbox" ${s.settings.categories[k] ? 'checked' : ''}><i></i></div>`).join('');
    $$('#modeSeg button').forEach((b) => b.classList.toggle('on', b.dataset.mode === s.settings.filterMode));
    $('#adToggle').checked = !!s.settings.adblock;
    $('#adCosmetic').checked = s.settings.adCosmetic !== false;
    $('#ytAds').checked = s.settings.ytAds !== false;
    $$('[data-guard]').forEach((b) => { b.checked = (s.settings.guardian || {})[b.dataset.guard] !== false; });
    $$('[data-priv]').forEach((b) => { b.checked = s.settings[b.dataset.priv] !== false; });
    const ts = s.settings.trustedSites || [];
    $('#trustInfo').textContent = ts.length ? ts.join(', ') : 'None yet. Sites you trust from a warning appear here.';
    $('#trustClear').hidden = !ts.length;
    $('#dnsSel').value = s.settings.dns || 'cloudflare';
    const dp = (s.dnsProviders || {})[s.settings.dns];
    $('#dnsInfo').textContent = dp ? `${dp.note}. Hides which sites you visit from your Wi-Fi and internet provider.` : 'Off: your Wi-Fi and internet provider can see which sites you visit.';
    const tl = (s.stats && s.stats.today && s.stats.today.links) || 0;
    $('#linksInfo').textContent = 'Removes tracking codes like utm_ and fbclid from links you open or copy' + (tl ? ` · ${tl} cleaned today` : '');
    const gi = s.guardianInfo || {};
    const allOn = Object.values(s.settings.guardian || {}).every(Boolean);
    $('#gTitle').textContent = allOn ? 'Guardian is watching' : 'Guardian is partly off';
    $('#gInfo').textContent = gi.updated
      ? `${(gi.phishing + gi.malware).toLocaleString()} dangerous sites known · ${((s.stats && s.stats.today.threats) || 0)} blocked today · lists updated ${ago(gi.updated)}`
      : 'Downloading protection lists… lookalike detection already works.';
    $('#adInfo').textContent = gi.adRules ? `${gi.adRules.toLocaleString()} ad & tracker networks (EasyList + EasyPrivacy)` : 'Built-in list · full lists download shortly';
    $('#ccToggle').checked = !!s.settings.commentCalm;
    $('#guardSel').value = String(s.settings.guardMinutes ?? 0);
    paintChips('calmInput', 'calmTopics');
    renderModes();
    paintChips('kwInput', 'customKeywords');
    paintChips('exInput', 'exceptions');
    paintChips('blockInput', 'customBlock');
    paintChips('allowInput', 'allow');
    if (s.listCounts) {
      $('#listInfo').textContent = `Built in: ${s.listCounts.domains} news sites, ${s.listCounts.paths} news sections (BBC News, Reddit r/news, YouTube news channels…), search-engine News tabs, and ${s.listCounts.ads} ad & tracker networks.`;
    }
    renderStats(s.stats);
  }

  function ago(t) {
    const m = Math.round((Date.now() - t) / 60000);
    if (m < 1) return 'just now';
    if (m < 60) return `${m} min ago`;
    const h = Math.round(m / 60);
    return h < 48 ? `${h} hour${h > 1 ? 's' : ''} ago` : `${Math.round(h / 24)} days ago`;
  }
  function renderStats(st) {
    if (!st) return;
    state.stats = st;
    renderDay(st);
    $('#stSites').textContent = st.today.sites;
    $('#stHead').textContent = st.today.headlines;
    $('#stAds').textContent = st.today.ads;
    const max = Math.max(1, ...st.week.map((d) => d.sites + d.headlines));
    $('#weekChart').innerHTML = st.week.map((d, i) => {
      const v = d.sites + d.headlines;
      const day = new Date(d.date + 'T12:00').toLocaleDateString([], { weekday: 'narrow' });
      return `<div class="bar ${i === 6 ? 'today' : ''}" title="${d.date}: ${d.sites} sites, ${d.headlines} headlines"><i style="height:${Math.round((v / max) * 52) + 3}px"></i><span>${day}</span></div>`;
    }).join('');
  }
  sw.onStats(renderStats);

  // ------------------------------------------------------------ settings panel
  $('#setName').addEventListener('change', (e) => setSetting({ name: e.target.value.trim() }));
  $('#setEngine').addEventListener('change', (e) => setSetting({ searchEngine: e.target.value }));
  $('#setBmBar').addEventListener('change', (e) => setSetting({ showBookmarksBar: e.target.checked }));
  $('#setRestore').addEventListener('change', (e) => setSetting({ restoreTabs: e.target.checked }));
  $('#setGoodNews').addEventListener('change', (e) => setSetting({ goodNews: e.target.checked }));
  $('#setTranslate').addEventListener('change', (e) => setSetting({ translate: e.target.checked }));
  $('#folioPick').onclick = async () => { const st = await sw.pickFolio(); if (st) { state = { ...state, ...st }; applyState(); } };
  $('#folioOpen').onclick = () => sw.openFolio();
  $('#openReport').onclick = () => createTab(REPORT);
  $('#openToday').onclick = () => createTab(TODAY);
  $('#swatches').addEventListener('click', (e) => { const b = e.target.closest('[data-accent]'); if (b) setSetting({ accent: b.dataset.accent }); });
  $$('[data-clear]').forEach((b) => {
    b.onclick = async () => {
      await sw.clearData(b.dataset.clear.split(','));
      toast(b.dataset.clear === 'history' ? 'History cleared' : b.dataset.clear === 'cache' ? 'Cache cleared' : 'Cookies & site data cleared');
    };
  });

  function renderSettings() {
    const s = state.settings;
    const name = $('#setName');
    if (document.activeElement !== name) name.value = s.name || '';
    $('#setEngine').value = s.searchEngine;
    $('#setBmBar').checked = s.showBookmarksBar;
    $('#setRestore').checked = s.restoreTabs;
    $('#setGoodNews').checked = !!s.goodNews;
    $('#setTranslate').checked = s.translate !== false;
    $('#folioPath').textContent = s.folioInbox || 'Documents\\Folio\\Inbox (default)';
    $('#folioPath').title = s.folioInbox || '';
    $$('#swatches button').forEach((b) => b.classList.toggle('on', b.dataset.accent === s.accent));
    document.body.dataset.accent = s.accent;
  }

  // ------------------------------------------------------------ downloads
  sw.onDownload((d) => {
    downloads.set(d.id, d);
    renderDownloads();
    if (d.state === 'completed') toast(`Downloaded ${d.file}`);
  });
  function fmtBytes(n) {
    if (!n) return '0 B';
    const u = ['B', 'KB', 'MB', 'GB'];
    const i = Math.min(u.length - 1, Math.floor(Math.log(n) / Math.log(1024)));
    return (n / 1024 ** i).toFixed(i ? 1 : 0) + ' ' + u[i];
  }
  function renderDownloads() {
    const list = [...downloads.values()].reverse();
    $('.dl-dot').hidden = !list.some((d) => d.state === 'progressing');
    $('#dlList').innerHTML = list.length ? list.map((d) => {
      const pct = d.total ? Math.round((d.received / d.total) * 100) : 0;
      const sub = d.state === 'completed' ? fmtBytes(d.received) + ' · Done'
        : d.state === 'cancelled' ? 'Cancelled' : d.state === 'interrupted' ? 'Failed'
          : `${fmtBytes(d.received)}${d.total ? ' of ' + fmtBytes(d.total) : ''}`;
      return `<div class="dl">${icon('file')}<div class="meta"><div class="name" data-open="${d.id}">${esc(d.file)}</div><div class="sub">${sub}</div>
        ${d.state === 'progressing' ? `<div class="track"><i style="width:${pct}%"></i></div>` : ''}</div>
        ${d.state === 'progressing' ? `<button class="icon-btn small" data-cancel="${d.id}" title="Cancel">${icon('x')}</button>` : d.state === 'completed' ? `<button class="icon-btn small" data-show="${d.id}" title="Show in folder">${icon('folder')}</button>` : ''}
      </div>`;
    }).join('') : '<p class="empty">Nothing downloaded yet.</p>';
  }
  $('#dlList').addEventListener('click', (e) => {
    const o = e.target.closest('[data-open]');
    const s = e.target.closest('[data-show]');
    const c = e.target.closest('[data-cancel]');
    if (o) { const d = downloads.get(Number(o.dataset.open)); if (d && d.state === 'completed') sw.dlOpen(d.path); }
    if (s) sw.dlShow(downloads.get(Number(s.dataset.show)).path);
    if (c) sw.dlCancel(Number(c.dataset.cancel));
  });
  $('#openDlFolder').onclick = () => sw.dlFolder();

  // ------------------------------------------------------------ command palette
  const COMMANDS = [
    ['New tab', 'newTab', 'plus'], ['New window', 'newWindow', 'tab'], ['New incognito window', 'incognitoWindow', 'mask'],
    ['Reading mode', 'reader', 'book'], ['Translate page to English', 'translate', 'globe'], ['Clip page to Folio', 'clipPage', 'file'],
    ['Weekly calm report', 'report', 'shield'], ['Bookmark manager', 'bookmarkManager', 'star'], ['Add tab to new group / ungroup', 'groupTab', 'group'],
    ['Reopen closed tab', 'reopenTab', 'reload'], ['Close tab', 'closeTab', 'x'],
    ['Duplicate tab', 'duplicateTab', 'tab'], ['Mute / unmute tab', 'mute', 'speaker'],
    ['History', 'history', 'clock'], ['Downloads', 'downloads', 'download'], ['Bookmarks', 'bookmarksPanel', 'star'],
    ['Bookmark this page', 'bookmark', 'star'], ['News Shield', 'shieldPanel', 'shield'],
    ['Block this site forever', 'blockSite', 'shield'], ['Settings', 'settings', 'gear'],
    ['Zen mode', 'zenMode', 'expand'], ['Full screen', 'fullscreen', 'expand'], ['Toggle bookmarks bar', 'toggleBookmarksBar', 'star'],
    ['Find in page', 'find', 'search'], ['Zoom in', 'zoomIn', 'plus'], ['Zoom out', 'zoomOut', 'search'], ['Reset zoom', 'zoomReset', 'search'],
    ['Print', 'print', 'file'], ['Hard reload', 'hardReload', 'reload'], ['Developer tools', 'devtools', 'bolt'],
  ];
  let palItems = [];
  let palSel = 0;
  function openPalette() {
    closePopovers();
    $('#palette').hidden = false;
    const inp = $('#paletteInput');
    inp.value = '';
    inp.focus();
    buildPalette('');
  }
  function closePalette() {
    $('#palette').hidden = true;
    active()?.wv.focus();
  }
  async function buildPalette(q) {
    const s = q.toLowerCase().trim();
    const match = (txt) => !s || txt.toLowerCase().includes(s);
    const items = [];
    for (const t of tabs) if (match(t.title + ' ' + t.url)) items.push({ k: 'Tab', t: t.title, ico: 'tab', run: () => selectTab(t.id) });
    for (const [label, cmd, ic] of COMMANDS) if (match(label)) items.push({ k: 'Command', t: label, ico: ic, run: () => runCmd(cmd) });
    for (const b of state.bookmarks) if (s && match(b.title + ' ' + b.url)) items.push({ k: 'Bookmark', t: b.title, ico: 'star', run: () => navigate(b.url) });
    if (s) {
      const hist = await sw.suggest(s);
      if ($('#paletteInput').value.toLowerCase().trim() !== s) return;
      for (const h of hist) if (h.type === 'history') items.push({ k: 'History', t: h.title, ico: 'clock', run: () => navigate(h.url) });
      items.push({ k: 'Search', t: `Search the web for “${q}”`, ico: 'search', run: () => createTab_search(q) });
    }
    palItems = items.slice(0, 40);
    palSel = 0;
    paintPalette();
  }
  async function createTab_search(q) {
    createTab(await toUrl(q));
  }
  function paintPalette() {
    $('#paletteList').innerHTML = palItems.map((p, i) => `<div class="pl ${i === palSel ? 'sel' : ''}" data-i="${i}">${icon(p.ico)}<span class="t">${esc(p.t)}</span><span class="k">${p.k}</span></div>`).join('')
      || '<p class="empty">Nothing found</p>';
    $('#paletteList .sel')?.scrollIntoView({ block: 'nearest' });
  }
  $('#paletteInput').addEventListener('input', (e) => buildPalette(e.target.value));
  $('#paletteInput').addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      if (!palItems.length) return;
      palSel = (palSel + (e.key === 'ArrowDown' ? 1 : -1) + palItems.length) % palItems.length;
      paintPalette();
    } else if (e.key === 'Enter') {
      const p = palItems[palSel];
      closePalette();
      p?.run();
    } else if (e.key === 'Escape') closePalette();
  });
  $('#paletteList').addEventListener('click', (e) => {
    const row = e.target.closest('.pl');
    if (!row) return;
    const p = palItems[Number(row.dataset.i)];
    closePalette();
    p?.run();
  });
  $('#palette').addEventListener('mousedown', (e) => { if (e.target.id === 'palette') closePalette(); });

  // ------------------------------------------------------------ state
  function applyState() {
    renderSettings();
    renderShield();
    renderBookmarksBar();
    updateNav();
  }
  sw.onState((s) => { state = { ...state, ...s }; applyState(); });

  // keep the paused countdown honest
  setInterval(() => {
    if (state && !state.shieldActive && state.pauseUntil && Date.now() > state.pauseUntil) {
      state.shieldActive = state.settings.shield;
      applyState();
    }
  }, 5000);

  // ------------------------------------------------------------ boot
  (async function boot() {
    paintIcons();
    state = await sw.getState();
    if (INCOGNITO) {
      document.body.classList.add('incognito');
      document.title = 'Stillwater — Incognito';
    }
    applyState();
    const sess = state.session || { tabs: [], groups: [] };
    const restore = !INCOGNITO && params.get('fresh') !== '1' && state.settings.restoreTabs && sess.tabs && sess.tabs.length;
    if (restore) {
      groups = (sess.groups || []).map((g) => ({ ...g }));
      sess.tabs.forEach((t, i) => {
        const tab = createTab(t.url, { background: i > 0, group: groups.some((g) => g.id === t.group) ? t.group : null });
        if (t.title) { tab.title = t.title; renderTab(tab); }
      });
      pruneGroups();
      renderStrip();
    }
    const open = params.get('open');
    if (open) createTab(open);
    if (!tabs.length) createTab(HOME);
    selectTab((open ? tabs[tabs.length - 1] : tabs[0]).id);
    layoutTabs();
    // Sunday: your weekly calm report opens once
    if (!INCOGNITO) sw.reportDue().then((due) => { if (due) createTab(REPORT); }).catch(() => {});
  })();
})();
