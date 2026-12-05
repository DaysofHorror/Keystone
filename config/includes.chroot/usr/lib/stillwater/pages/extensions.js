(async () => {
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  try { const a = await window.sw.accent(); if (a) document.documentElement.dataset.accent = a; } catch (e) { /* ignore */ }
  let data = null;

  function render() {
    if (!data) return;
    $('#master').checked = !!data.on;
    const n = data.items.filter((i) => i.enabled).length;
    $('#title').innerHTML = data.items.length ? `<b>${data.items.length}</b> extension${data.items.length === 1 ? '' : 's'}` : 'Extensions';
    if (data.failed) $('#msg').innerHTML = `<div class="card note warn">${esc(data.failed)}</div>`;
    else if (!data.on) $('#msg').innerHTML = '<div class="card note">Extensions are switched off.</div>';
    else if (!data.ready) $('#msg').innerHTML = '<div class="card note">Extensions are starting…</div>';
    else $('#msg').innerHTML = '';
    if (!data.items.length) {
      $('#list').innerHTML = data.on && data.ready ? `<div class="card empty">No extensions yet.<br>Open the Chrome Web Store, find one you like and click <b>Add to Chrome</b>.</div>` : '';
      return;
    }
    $('#list').innerHTML = data.items.map((i) => `
      <div class="card ext ${i.enabled ? '' : 'off'}" data-id="${esc(i.id)}">
        ${i.icon ? `<img src="${esc(i.icon)}" alt="">` : '<div class="ph">🧩</div>'}
        <div><h3>${esc(i.name)}<small>${esc(i.version || '')}</small></h3><p>${esc(i.description)}</p>
          <div class="acts">${i.options && i.enabled ? '<a data-a="options">Options</a>' : ''}<a data-a="store">Details</a><a class="rm" data-a="remove">Remove</a></div></div>
        <label class="sw" title="${i.enabled ? 'Switch off' : 'Switch on'}"><input type="checkbox" data-a="toggle" ${i.enabled ? 'checked' : ''}><i></i></label>
      </div>`).join('');
    void n;
  }
  async function load() {
    try { data = await window.sw.extList(); } catch (e) { data = null; }
    render();
  }
  $('#store').onclick = () => { location.href = 'https://chromewebstore.google.com/category/extensions'; };
  $('#master').onchange = async (e) => {
    await window.sw.extSetEnabled(e.target.checked);
    data.on = e.target.checked;
    $('#msg').innerHTML = '<div class="card note">Restart Stillwater to finish switching extensions ' + (e.target.checked ? 'on' : 'off') + '.</div>';
  };
  $('#list').addEventListener('change', async (e) => {
    if (e.target.dataset.a !== 'toggle') return;
    const id = e.target.closest('[data-id]').dataset.id;
    data = await window.sw.extToggle(id, e.target.checked);
    render();
  });
  $('#list').addEventListener('click', async (e) => {
    const a = e.target.closest('[data-a]');
    if (!a || a.dataset.a === 'toggle') return;
    const row = a.closest('[data-id]');
    const item = data.items.find((i) => i.id === row.dataset.id);
    if (a.dataset.a === 'options') location.href = item.options;
    if (a.dataset.a === 'store') location.href = 'https://chromewebstore.google.com/detail/' + item.id;
    if (a.dataset.a === 'remove') {
      if (!confirm(`Remove ${item.name}?`)) return;
      data = await window.sw.extRemove(item.id);
      render();
    }
  });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) load(); });
  load();
  setTimeout(load, 3000);
})();
