(async () => {
  const params = new URLSearchParams(location.search);
  const u = params.get('u') || '';
  const rule = params.get('r') || '';
  let host = u;
  try { host = new URL(u).hostname.replace(/^www\./, ''); } catch { /* ignore */ }
  document.getElementById('site').textContent = host + (rule && rule !== host ? `  ·  rule: ${rule}` : '');
  if (/news search/.test(rule)) document.getElementById('line').textContent = 'That was a search engine’s News tab, so Stillwater skipped it.';
  else if (rule.includes('/')) document.getElementById('line').textContent = 'That’s the news section of a site, so Stillwater quietly turned it away.';
  document.getElementById('back').addEventListener('click', () => {
    if (history.length > 1) history.back(); else location.href = 'newtab.html';
  });
  try {
    const a = await window.sw.accent();
    if (a) document.documentElement.dataset.accent = a;
  } catch { /* ignore */ }
})();
