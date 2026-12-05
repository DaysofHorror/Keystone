(async () => {
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  try { const a = await window.sw.accent(); if (a) document.documentElement.dataset.accent = a; } catch (e) { /* ignore */ }

  const KINDS = {
    ad: { label: 'Ads', one: 'Ad', colour: '#f59e0b' },
    tracker: { label: 'Trackers', one: 'Tracker', colour: '#a78bfa' },
    news: { label: 'News sites', one: 'News', colour: '#38bdf8' },
    danger: { label: 'Dangerous', one: 'Danger', colour: '#ef4444' },
    link: { label: 'Links cleaned', one: 'Link', colour: '#22c55e' },
  };
  let data = { items: [], totals: {} };
  let filter = 'all';
  let shown = 100;

  async function load() {
    try { data = (await window.sw.blockLog()) || data; } catch (e) { /* keep */ }
    render();
  }

  function render() {
    const t = data.totals || {};
    const total = Object.values(t).reduce((a, b) => a + b, 0);
    const d = data.day ? new Date(data.day + 'T12:00') : new Date();
    $('#day').textContent = d.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' });
    $('#title').innerHTML = total ? `<b>${total.toLocaleString()}</b> things blocked today` : 'Nothing blocked yet today';
    const sites = new Set();
    data.items.forEach((i) => i.pages.forEach((p) => sites.add(p)));
    $('#lead').textContent = total
      ? `${(t.ad || 0).toLocaleString()} ads and ${(t.tracker || 0).toLocaleString()} trackers stopped, from ${data.items.filter((i) => i.kind === 'ad' || i.kind === 'tracker').length.toLocaleString()} different companies across ${sites.size.toLocaleString()} sites you visited.`
      : 'Browse as normal — everything Stillwater stops will appear here.';

    const tiles = [['all', 'Everything', total, 'var(--a1)'], ['ad', 'Ads', t.ad || 0, KINDS.ad.colour], ['tracker', 'Trackers', t.tracker || 0, KINDS.tracker.colour]];
    const other = (t.news || 0) + (t.danger || 0) + (t.link || 0);
    tiles.push(['other', 'News, danger & links', other, KINDS.news.colour]);
    $('#tiles').innerHTML = tiles.map(([k, label, n, c]) =>
      `<div class="card tile ${filter === k ? 'on' : ''}" data-k="${k}"><b>${n.toLocaleString()}</b><span><i class="dot" style="background:${c}"></i>${label}</span></div>`).join('');

    const q = $('#q').value.trim().toLowerCase();
    const list = data.items.filter((i) => {
      if (filter === 'other' ? !['news', 'danger', 'link'].includes(i.kind) : filter !== 'all' && i.kind !== filter) return false;
      return !q || i.host.includes(q) || i.pages.some((p) => p.includes(q));
    });
    if (!list.length) {
      $('#list').innerHTML = `<div class="empty">${data.items.length ? 'Nothing matches.' : 'Nothing yet today.'}</div>`;
      $('#more').hidden = true;
      return;
    }
    $('#list').innerHTML = list.slice(0, shown).map((i) => {
      const k = KINDS[i.kind] || KINDS.ad;
      const time = new Date(i.last).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
      const where = i.pages.length ? `on ${i.pages.slice(0, 4).join(', ')}${i.pages.length > 4 ? ` +${i.pages.length - 4} more` : ''}` : '';
      return `<div class="row"><i class="dot" style="background:${k.colour}"></i><div class="h">${esc(i.host)}</div><div class="n">${i.count.toLocaleString()}×</div>
        <div class="p"><span class="k" style="color:${k.colour}">${k.one}</span>${esc(where)}${where ? ' · ' : ''}last ${time}</div></div>`;
    }).join('');
    $('#more').hidden = list.length <= shown;
  }

  $('#tiles').addEventListener('click', (e) => {
    const t = e.target.closest('[data-k]');
    if (!t) return;
    filter = t.dataset.k;
    shown = 100;
    render();
  });
  $('#q').addEventListener('input', () => { shown = 100; render(); });
  $('#more').onclick = () => { shown += 200; render(); };
  $('#refresh').onclick = load;
  document.addEventListener('visibilitychange', () => { if (!document.hidden) load(); });
  load();
})();
