(() => {
  const q = new URLSearchParams(location.search);
  const url = q.get('u') || '';
  let host = url;
  try { host = new URL(url).host; } catch (e) { /* keep */ }
  document.getElementById('site').textContent = host;
  if (q.get('w') === 'redirect') document.getElementById('lead').textContent = 'This site sends visitors to its insecure (http) version, so Stillwater stopped before loading it.';
  document.getElementById('back').addEventListener('click', () => {
    if (history.length > 1) history.go(-1); else location.replace('newtab.html');
  });
  document.getElementById('go').addEventListener('click', async () => {
    if (!/^http:\/\//.test(url)) return;
    try { await window.sw.allowHttp(url); } catch (e) { /* ignore */ }
    location.replace(url);
  });
})();
