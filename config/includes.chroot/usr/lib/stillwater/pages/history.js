(async () => {
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  try { const a = await window.sw.accent(); if (a) document.documentElement.dataset.accent = a; } catch { /* ignore */ }

  function dayLabel(t) {
    const d = new Date(t);
    const today = new Date(); today.setHours(0, 0, 0, 0);
    const diff = Math.round((today - new Date(d.getFullYear(), d.getMonth(), d.getDate())) / 864e5);
    if (diff === 0) return 'Today';
    if (diff === 1) return 'Yesterday';
    return d.toLocaleDateString([], { weekday: 'long', day: 'numeric', month: 'long', year: diff > 300 ? 'numeric' : undefined });
  }

  async function render() {
    const items = await window.sw.history($('#q').value);
    if (!items.length) { $('#list').innerHTML = '<div class="empty">Nothing here yet.</div>'; return; }
    const groups = new Map();
    for (const h of items) {
      const k = dayLabel(h.t);
      if (!groups.has(k)) groups.set(k, []);
      groups.get(k).push(h);
    }
    let i = 0;
    $('#list').innerHTML = [...groups].map(([day, list]) => `
      <div class="day card" style="animation-delay:${Math.min(i++, 8) * 40}ms"><h3>${esc(day)}</h3>
      ${list.map((h) => {
        let host = '';
        try { host = new URL(h.url).hostname.replace(/^www\./, ''); } catch { /* ignore */ }
        return `<div class="item"><time>${new Date(h.t).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</time>
          <a href="${esc(h.url)}" title="${esc(h.url)}"><span class="t">${esc(h.title)}</span><span class="h">${esc(host)}</span></a>
          <button data-t="${h.t}" title="Remove"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/></svg></button></div>`;
      }).join('')}</div>`).join('');
  }

  let timer;
  $('#q').addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(render, 120); });
  $('#list').addEventListener('click', async (e) => {
    const b = e.target.closest('[data-t]');
    if (!b) return;
    await window.sw.removeHistory(Number(b.dataset.t));
    b.closest('.item').remove();
  });
  $('#clear').addEventListener('click', async () => {
    if ($('#clear').dataset.sure !== '1') {
      $('#clear').dataset.sure = '1';
      $('#clear').textContent = 'Click again to clear';
      setTimeout(() => { $('#clear').dataset.sure = ''; $('#clear').textContent = 'Clear all'; }, 3000);
      return;
    }
    await window.sw.clearHistory();
    render();
  });
  render();
})();
