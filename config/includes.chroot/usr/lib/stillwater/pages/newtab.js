(async () => {
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  const THOUGHTS = [
    'Most of what happens today will be ordinary and kind. That is just as true as anything on a front page.',
    'You don\'t have to carry the whole world. Just the next small, good thing.',
    'Somewhere right now, someone is finishing a project they started on a quiet evening. Maybe it\'s you.',
    'Rest is part of the work, not a break from it.',
    'Make something today, even something small. Making things is a quiet kind of hope.',
    'The kettle, a window, ten slow breaths. Good afternoons are built from little pieces.',
    'A bad headline is loud. A good day is quiet. Both are real — choose where you look.',
    'Curiosity beats worry. Go and learn something useless and wonderful.',
    'Your attention is the most valuable thing you own. Spend it on purpose.',
    'Walk somewhere without headphones once this week. Notice three things you\'ve never noticed.',
    'Progress is rarely dramatic. It looks like showing up again tomorrow.',
    'There are more people fixing things than breaking them. They just don\'t make the news.',
    'Text someone you haven\'t spoken to in a while. It takes ten seconds and lasts all day.',
    'You are allowed to not have an opinion about everything.',
    'Finish one thing today. The satisfaction is better than any feed.',
    'Old stone buildings have outlasted every crisis ever printed. Things endure.',
    'Calm is a skill, and every time you choose it you get a little better at it.',
    'The best stories are the ones you make, not the ones you scroll past.',
  ];

  let data = null;
  try { data = await window.sw.home(); } catch { data = null; }
  if (data && data.accent) document.documentElement.dataset.accent = data.accent;

  const incognito = new URLSearchParams(location.search).get('incognito') === '1';
  if (incognito) {
    document.documentElement.classList.add('incognito');
    document.title = 'Incognito tab';
    const card = document.createElement('div');
    card.className = 'card incog-card';
    card.innerHTML = '<div class="mask"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 11h18"/><path d="M6 11l1.5-5h9L18 11"/><circle cx="7.5" cy="16" r="2.6"/><circle cx="16.5" cy="16" r="2.6"/><path d="M10.1 16h3.8"/></svg></div>' +
      '<div><h3>You\u2019re incognito</h3><p>Pages you visit in this window aren\u2019t saved to your history, and their cookies and logins are wiped when you close the last incognito tab. Downloads and bookmarks you make are still kept.</p>' +
      '<p class="still">The News Shield still protects you here.</p></div>';
    document.querySelector('.wrap').insertBefore(card, document.getElementById('tiles'));
  }

  function tick() {
    const d = new Date();
    $('#clock').textContent = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    const h = d.getHours();
    const part = h < 5 ? 'Still up' : h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : h < 22 ? 'Good evening' : 'Good night';
    const name = data && data.name ? `, <b>${esc(data.name)}</b>` : '';
    $('#greet').innerHTML = incognito ? `${part}${name}. Browsing quietly.` : `${part}${name}. The water’s calm today.`;
  }
  tick();
  setInterval(tick, 10_000);

  const dayIndex = Math.floor(Date.now() / 864e5);
  let ti = dayIndex % THOUGHTS.length;
  $('#thought').textContent = THOUGHTS[ti];
  $('#thought').parentElement.addEventListener('click', () => {
    ti = (ti + 1) % THOUGHTS.length;
    $('#thought').textContent = THOUGHTS[ti];
  });

  $('#search').addEventListener('submit', async (e) => {
    e.preventDefault();
    const q = $('#q').value.trim();
    if (!q) return;
    if (/^[^\s/]+\.[a-z]{2,}(\/.*)?$/i.test(q)) { location.href = 'https://' + q; return; }
    if (/^https?:\/\//i.test(q)) { location.href = q; return; }
    location.href = await window.sw.searchUrl(q);
  });

  if (data) {
    const seen = new Set();
    const tiles = [];
    for (const b of data.bookmarks) { if (!seen.has(b.url)) { seen.add(b.url); tiles.push({ title: b.title, url: b.url }); } }
    for (const t of data.top) {
      if (tiles.length >= 10) break;
      if (![...seen].some((u) => u.includes(t.host))) { seen.add(t.url); tiles.push({ title: t.host, url: t.url }); }
    }
    $('#tiles').innerHTML = tiles.slice(0, 10).map((t) => {
      let host = '';
      try { host = new URL(t.url).hostname.replace(/^www\./, ''); } catch { /* ignore */ }
      const letter = esc((t.title || host || '?').trim()[0].toUpperCase());
      const hue = [...host].reduce((a, c) => a + c.charCodeAt(0), 0) % 360;
      return `<a class="tile" href="${esc(t.url)}"><div class="ic" style="background:linear-gradient(135deg,hsl(${hue} 55% 42%),hsl(${(hue + 40) % 360} 60% 32%))">${letter}</div><span>${esc(t.title)}</span></a>`;
    }).join('');

    const week = data.stats.week.reduce((a, d) => ({ s: a.s + d.sites, h: a.h + d.headlines }), { s: 0, h: 0 });
    $('#wSites').textContent = week.s;
    $('#wHead').textContent = week.h;
    if (data.stats.total.headlines + data.stats.total.sites > 0) {
      $('#wSub').textContent = `${(data.stats.total.sites + data.stats.total.headlines).toLocaleString()} pieces of bad news kept away since you started.`;
    }
    if (data.day && data.day.total >= 60) {
      const fmt = (secs) => { const m = Math.round(secs / 60); const h = Math.floor(m / 60); return h ? `${h}h ${m % 60}m` : `${m}m`; };
      const top = data.day.sites[0];
      const line = document.createElement('div');
      line.className = 'dayline';
      line.textContent = `Today: ${fmt(data.day.total)} online` + (top ? ` · most on ${top.host} (${fmt(top.secs)})` : '');
      $('#wSub').after(line);
    }
    if (data.profile) {
      const chip = document.createElement('div');
      chip.className = 'modechip';
      chip.textContent = `${data.profile.name} mode is on`;
      $('#greet').after(chip);
    }
    if (!data.shieldActive) {
      $('#paused').hidden = false;
      $('#paused').textContent = data.pauseUntil > Date.now()
        ? `Shield is paused — back on at ${new Date(data.pauseUntil).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}.`
        : 'Shield is off.';
    }
  }

  // ------------------------------------------------------------ good news
  function escapeWord(w) {
    const star = w.endsWith('*');
    let core = w.replace(/\*$/, '').trim();
    core = core.replace(/[.+?^${}()|[\]\\]/g, '\\$&').replace(/\s+/g, '\\s+');
    const startB = /^[a-z0-9]/i.test(w) ? '\\b' : '';
    const endB = star ? "[\\w'’-]*" : (/[a-z0-9]$/i.test(core) ? '\\b' : '');
    return startB + core + endB;
  }
  function buildRe(words, flags) {
    const clean = [...new Set((words || []).map((w) => String(w).trim().toLowerCase()).filter(Boolean))].sort((a, b) => b.length - a.length);
    return clean.length ? new RegExp(clean.map(escapeWord).join('|'), flags) : null;
  }
  const gn = document.getElementById('goodNews');
  async function showGoodNews() {
    if (!window.sw.goodNews || !data) { gn.remove(); return; }
    if (!data.goodNews) {
      gn.innerHTML = '<button class="gn-on" id="gnOn">Show good news here — uplifting stories, science and wonder</button>';
      document.getElementById('gnOn').onclick = async () => { await window.sw.setGoodNews(true); location.reload(); };
      return;
    }
    gn.innerHTML = '<div class="gn-head"><h4>Good news</h4><span class="gn-sub">Filtered by your shield too</span><button id="gnOff">Hide</button></div><div class="gn-grid" id="gnGrid"><p class="gn-wait">Gathering something nice…</p></div><button class="gn-more" id="gnMore" hidden>More good news</button>';
    document.getElementById('gnOff').onclick = async () => { await window.sw.setGoodNews(false); location.reload(); };
    let res = null;
    for (let i = 0; i < 12 && (!res || !res.items || !res.items.length); i++) {
      try { res = await window.sw.goodNews(); } catch (e) { res = null; }
      if (!res || !res.items || !res.items.length) await new Promise((r) => setTimeout(r, 1500));
    }
    const grid = document.getElementById('gnGrid');
    if (!res || !res.items || !res.items.length) { grid.innerHTML = '<p class="gn-wait">Couldn’t reach the good news sources just now.</p>'; return; }
    const re = buildRe(res.words, 'i');
    const ex = buildRe(res.exceptions, 'gi');
    const ok = (it) => !re || !re.test(((it.title || '') + ' ' + (it.desc || '')).replace(ex || /$^/, ' '));
    // mix sources so one site doesn't fill the page
    const bySource = new Map();
    res.items.filter(ok).forEach((it) => { if (!bySource.has(it.source)) bySource.set(it.source, []); bySource.get(it.source).push(it); });
    const mixed = [];
    for (let r = 0; mixed.length < 60 && [...bySource.values()].some((l) => l.length > r); r++) {
      bySource.forEach((l) => { if (l[r]) mixed.push(l[r]); });
    }
    let shown = 0;
    const more = document.getElementById('gnMore');
    const render = () => {
      const next = mixed.slice(shown, shown + 6);
      shown += next.length;
      if (shown === next.length) grid.innerHTML = '';
      next.forEach((it) => {
        const a = document.createElement('a');
        a.className = 'gn-card';
        a.href = it.link;
        const img = it.image ? `<div class="gn-img" style="background-image:url('${esc(it.image).replace(/'/g, '%27')}')"></div>` : '<div class="gn-img gn-noimg">~</div>';
        a.innerHTML = `${img}<div class="gn-txt"><small>${esc(it.source)}</small><b>${esc(it.title)}</b></div>`;
        grid.appendChild(a);
      });
      more.hidden = shown >= mixed.length;
    };
    more.onclick = render;
    if (!mixed.length) { grid.innerHTML = '<p class="gn-wait">Nothing calm enough today. Check back later.</p>'; return; }
    render();
  }
  showGoodNews();

  // one-minute breathing: 4s in, 2s hold, 6s out — five rounds
  let breathing = false;
  $('#breathe').addEventListener('click', () => {
    if (breathing) return;
    breathing = true;
    const card = $('#breathe');
    const text = $('#breatheText');
    card.classList.add('breathing');
    const steps = [['Breathe in…', 4000], ['Hold…', 2000], ['And out, slowly…', 6000]];
    let round = 0;
    let i = 0;
    const next = () => {
      if (round >= 5) {
        card.classList.remove('breathing');
        text.textContent = 'Lovely. Carry on.';
        breathing = false;
        return;
      }
      text.textContent = steps[i][0];
      setTimeout(() => { i++; if (i === steps.length) { i = 0; round++; } next(); }, steps[i][1]);
    };
    next();
  });
})();
