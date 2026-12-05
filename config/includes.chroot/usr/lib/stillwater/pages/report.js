(async () => {
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  try { const a = await window.sw.accent(); if (a) document.documentElement.dataset.accent = a; } catch { /* ignore */ }

  let r = null;
  try { r = await window.sw.weekReport(); } catch { r = null; }
  if (!r || !r.days) { $('#lead').textContent = 'No report yet — browse for a few days and check back on Sunday.'; return; }

  const fmt = (secs) => {
    const m = Math.round(secs / 60);
    if (m < 1) return '0m';
    const h = Math.floor(m / 60);
    return h ? `${h}h ${m % 60}m` : `${m}m`;
  };
  const sum = (k) => r.days.reduce((a, d) => a + (d[k] || 0), 0);
  const secs = sum('secs');
  const headlines = sum('headlines');
  const sites = sum('sites');
  const ads = sum('ads');
  const nudges = sum('nudges');
  const dayName = (k, long) => new Date(k + 'T12:00').toLocaleDateString('en-GB', { weekday: long ? 'long' : 'short' });

  const first = new Date(r.days[0].date + 'T12:00');
  const last = new Date(r.days[r.days.length - 1].date + 'T12:00');
  const opts = { day: 'numeric', month: 'short' };
  $('#range').textContent = `Your week · ${first.toLocaleDateString('en-GB', opts)} – ${last.toLocaleDateString('en-GB', opts)}`;
  $('#title').innerHTML = `<b>${(sites + headlines).toLocaleString()}</b> pieces of bad news kept away`;

  const avg = secs / 7;
  let lead = `You spent ${fmt(secs)} online this week — about ${fmt(avg)} a day.`;
  if (r.prev && r.prev.secs) {
    const diff = secs - r.prev.secs;
    const pct = Math.round((Math.abs(diff) / r.prev.secs) * 100);
    if (pct >= 5) lead += diff < 0 ? ` That's ${pct}% less than last week. Lovely.` : ` That's ${pct}% more than last week.`;
    else lead += ' About the same as last week.';
  }
  $('#lead').textContent = lead;

  const tile = (v, label, note, i) => `<div class="tile card" style="animation-delay:${0.12 + i * 0.05}s"><b>${v}</b><span>${label}</span>${note ? `<i>${note}</i>` : ''}</div>`;
  $('#tiles').innerHTML = [
    tile(sites, 'news sites stopped', '', 0),
    tile(headlines.toLocaleString(), 'headlines hidden', '', 1),
    tile(ads.toLocaleString(), 'ads & trackers', '', 2),
    tile(nudges, 'scroll nudges', nudges ? 'you took a breather' : 'no doomscrolling', 3),
  ].join('');

  // calmest day = least time online, among days you actually browsed
  const used = r.days.filter((d) => d.secs > 60);
  const best = used.length ? used.reduce((a, d) => (d.secs < a.secs ? d : a)) : null;
  $('#best').innerHTML = best
    ? `<div class="orb"></div><p>Your calmest day was <b>${dayName(best.date, true)}</b>, with just ${fmt(best.secs)} online${best.headlines ? ` and ${best.headlines} headlines kept away` : ''}.</p>`
    : '<div class="orb"></div><p>A quiet week — barely any browsing at all.</p>';

  const max = Math.max(...r.days.map((d) => d.secs), 1);
  $('#chart').innerHTML = r.days.map((d) => `<div class="col ${best && d.date === best.date ? 'best' : ''}">
      <em>${d.secs > 60 ? fmt(d.secs) : ''}</em><div class="bar" style="height:0"></div><small>${dayName(d.date)}</small></div>`).join('');
  requestAnimationFrame(() => setTimeout(() => {
    document.querySelectorAll('.col .bar').forEach((b, i) => { b.style.height = Math.max(4, Math.round((r.days[i].secs / max) * 120)) + 'px'; });
  }, 80));

  const topMax = Math.max(...(r.top || []).map((t) => t.secs), 1);
  $('#sites').innerHTML = (r.top || []).length
    ? r.top.map((t) => `<div class="site"><span>${esc(t.host)}</span><span class="t">${fmt(t.secs)}</span><div class="b"><i style="width:${Math.max(2, Math.round((t.secs / topMax) * 100))}%"></i></div></div>`).join('')
    : '<p style="color:var(--tx3);margin:0">No sites recorded this week.</p>';
})();
