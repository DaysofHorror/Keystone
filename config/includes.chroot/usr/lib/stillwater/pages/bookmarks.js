(async () => {
  const $ = (s, r = document) => r.querySelector(s);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const mobile = document.documentElement.classList.contains('mobile');
  const ROOT_LABEL = mobile ? 'Main' : 'Bookmarks bar';
  const ALL = '__all';

  const I = {
    all: '<path d="M7 4h10v16l-5-3.5L7 20z"/>',
    folder: '<path d="M3.5 7.5a2 2 0 0 1 2-2h4l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/>',
    bar: '<rect x="3.5" y="5" width="17" height="14" rx="2"/><path d="M3.5 9h17"/>',
    edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/>',
    del: '<path d="M5 7h14M10 7V5h4v2M7 7l1 13h8l1-13"/>',
    up: '<path d="M6 15l6-6 6 6"/>',
    down: '<path d="M6 9l6 6 6-6"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
  };
  const svg = (k) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${I[k]}</svg>`;

  try { const a = await window.sw.accent(); if (a) document.documentElement.dataset.accent = a; } catch { /* ignore */ }

  let data = { bookmarks: [], folders: [] };
  try { data = (await window.sw.bookmarks()) || data; } catch { /* ignore */ }
  data.bookmarks = (data.bookmarks || []).map((b) => ({ title: b.title || b.url, url: b.url, folder: b.folder || '' }));
  data.folders = (data.folders || []).filter(Boolean);

  let current = ALL;
  let editing = -1;     // index being edited, -2 = new
  let renaming = false; // renaming current folder
  let creating = false; // creating a folder

  async function save() {
    try { await window.sw.saveBookmarks({ bookmarks: data.bookmarks, folders: data.folders }); } catch { /* ignore */ }
  }

  const hostOf = (u) => { try { return new URL(u).hostname.replace(/^www\./, ''); } catch { return u; } };
  const hue = (s) => [...s].reduce((a, c) => a + c.charCodeAt(0), 0) % 360;
  const folderName = (f) => (f === '' ? ROOT_LABEL : f);
  const count = (f) => data.bookmarks.filter((b) => b.folder === f).length;

  // ------------------------------------------------------------ folders
  function renderFolders() {
    const items = [[ALL, 'All bookmarks', 'all', data.bookmarks.length], ['', ROOT_LABEL, 'bar', count('')]]
      .concat(data.folders.map((f) => [f, f, 'folder', count(f)]));
    $('#side').innerHTML = items.map(([k, label, ic, n]) =>
      `<div class="folder ${k === current ? 'on' : ''}" data-f="${esc(k)}">${svg(ic)}<span>${esc(label)}</span><span class="n">${n}</span></div>`).join('') +
      '<hr>' + (creating
        ? '<div class="folder"><input class="field" id="newFolderInput" placeholder="Folder name" maxlength="40"></div>'
        : `<div class="folder newf" id="newFolder">${svg('plus')}<span>New folder</span></div>`);
    $('#mobFolders').innerHTML = items.map(([k, label]) => `<button class="${k === current ? 'on' : ''}" data-f="${esc(k)}">${esc(label)}</button>`).join('') +
      '<button id="newFolderMob">+ Folder</button>';
    const inp = $('#newFolderInput');
    if (inp) {
      inp.focus();
      inp.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') addFolder(inp.value);
        if (e.key === 'Escape') { creating = false; renderFolders(); }
      });
      inp.addEventListener('blur', () => { if (creating) addFolder(inp.value); });
    }
  }

  function addFolder(name) {
    const n = String(name || '').trim().slice(0, 40);
    creating = false;
    if (n && n !== ALL && !data.folders.includes(n)) {
      data.folders.push(n);
      current = n;
      save();
    }
    render();
  }

  function onFolderClick(e) {
    if (e.target.closest('#newFolder')) { creating = true; renderFolders(); return; }
    if (e.target.closest('#newFolderMob')) {
      current = current === ALL ? ALL : current;
      creating = true;
      renameOrCreateInline();
      return;
    }
    const f = e.target.closest('[data-f]');
    if (!f) return;
    current = f.dataset.f;
    editing = -1;
    renaming = false;
    render();
  }
  $('#side').addEventListener('click', onFolderClick);
  $('#mobFolders').addEventListener('click', onFolderClick);

  // phones have no sidebar, so new folders are named in the header area
  function renameOrCreateInline() {
    $('#folderActs').innerHTML = '';
    $('#folderTitle').innerHTML = '<input class="field" id="mobNewFolder" placeholder="New folder name" maxlength="40">';
    const inp = $('#mobNewFolder');
    inp.focus();
    const done = () => { if (creating) addFolder(inp.value); };
    inp.addEventListener('keydown', (e) => { if (e.key === 'Enter') done(); if (e.key === 'Escape') { creating = false; render(); } });
    inp.addEventListener('blur', done);
  }

  // drag a bookmark onto a folder to move it
  $('#side').addEventListener('dragover', (e) => {
    const f = e.target.closest('[data-f]');
    if (!f || f.dataset.f === ALL) return;
    e.preventDefault();
    document.querySelectorAll('.folder.drop').forEach((x) => x.classList.remove('drop'));
    f.classList.add('drop');
  });
  $('#side').addEventListener('dragleave', (e) => { const f = e.target.closest('[data-f]'); if (f) f.classList.remove('drop'); });
  $('#side').addEventListener('drop', (e) => {
    const f = e.target.closest('[data-f]');
    if (!f || f.dataset.f === ALL) return;
    e.preventDefault();
    const i = Number(e.dataTransfer.getData('text/sw-bm'));
    if (!Number.isNaN(i) && data.bookmarks[i]) {
      data.bookmarks[i].folder = f.dataset.f;
      save();
      render();
    }
  });

  // ------------------------------------------------------------ header (folder name + actions)
  function renderHeader() {
    const acts = $('#folderActs');
    if (renaming) {
      $('#folderTitle').innerHTML = `<input class="field" id="renameInput" value="${esc(current)}" maxlength="40">`;
      const inp = $('#renameInput');
      inp.focus();
      inp.select();
      const done = () => {
        if (!renaming) return;
        renaming = false;
        const n = inp.value.trim().slice(0, 40);
        if (n && n !== current && !data.folders.includes(n) && n !== ALL) {
          data.folders = data.folders.map((f) => (f === current ? n : f));
          data.bookmarks.forEach((b) => { if (b.folder === current) b.folder = n; });
          current = n;
          save();
        }
        render();
      };
      inp.addEventListener('keydown', (e) => { if (e.key === 'Enter') done(); if (e.key === 'Escape') { renaming = false; render(); } });
      inp.addEventListener('blur', done);
      acts.innerHTML = '';
      return;
    }
    $('#folderTitle').textContent = current === ALL ? 'All bookmarks' : folderName(current);
    acts.innerHTML = current !== ALL && current !== ''
      ? '<button id="renameFolder">Rename</button><button id="deleteFolder">Delete folder</button>' : '';
  }
  $('#folderActs').addEventListener('click', (e) => {
    if (e.target.id === 'renameFolder') { renaming = true; renderHeader(); }
    if (e.target.id === 'deleteFolder') {
      const b = e.target;
      if (b.dataset.sure !== '1') {
        b.dataset.sure = '1';
        b.textContent = 'Click again — bookmarks move to ' + ROOT_LABEL;
        setTimeout(() => { if (b.isConnected) { b.dataset.sure = ''; b.textContent = 'Delete folder'; } }, 3500);
        return;
      }
      data.bookmarks.forEach((x) => { if (x.folder === current) x.folder = ''; });
      data.folders = data.folders.filter((f) => f !== current);
      current = '';
      save();
      render();
    }
  });

  // ------------------------------------------------------------ list
  function folderOptions(sel) {
    return ['', ...data.folders].map((f) => `<option value="${esc(f)}" ${f === sel ? 'selected' : ''}>${esc(folderName(f))}</option>`).join('');
  }

  function editRow(b, i) {
    return `<div class="bm editing" data-i="${i}"><div class="edit">
      <input class="field" data-k="title" value="${esc(b.title)}" placeholder="Name">
      <input class="field" data-k="url" value="${esc(b.url)}" placeholder="https://…">
      <select class="field" data-k="folder">${folderOptions(b.folder)}</select>
      <span style="display:flex;gap:6px"><button class="btn primary" data-save>Save</button><button class="btn ghost" data-cancel>Cancel</button></span>
    </div></div>`;
  }

  function renderList() {
    const q = $('#q').value.trim().toLowerCase();
    const rows = data.bookmarks
      .map((b, i) => ({ b, i }))
      .filter(({ b }) => (current === ALL || b.folder === current) && (!q || (b.title + ' ' + b.url).toLowerCase().includes(q)));
    let html = '';
    if (editing === -2) html += editRow({ title: '', url: 'https://', folder: current === ALL ? '' : current }, -2);
    html += rows.map(({ b, i }) => {
      if (i === editing) return editRow(b, i);
      const h = hostOf(b.url);
      const hh = hue(h);
      return `<div class="bm" draggable="${mobile ? 'false' : 'true'}" data-i="${i}">
        <div class="ic" style="background:linear-gradient(135deg,hsl(${hh} 55% 42%),hsl(${(hh + 40) % 360} 60% 32%))">${esc((b.title || h || '?').trim()[0].toUpperCase())}</div>
        <div class="meta"><a href="${esc(b.url)}">${esc(b.title)}</a><small>${esc(h)}</small></div>
        ${current === ALL ? `<span class="tag">${esc(folderName(b.folder))}</span>` : ''}
        <div class="acts">
          ${mobile ? `<button data-up title="Move up">${svg('up')}</button><button data-down title="Move down">${svg('down')}</button>` : ''}
          <button data-edit title="Edit">${svg('edit')}</button><button data-del title="Delete">${svg('del')}</button>
        </div></div>`;
    }).join('');
    if (!rows.length && editing !== -2) html = `<div class="empty">${q ? 'No bookmarks match.' : 'Nothing here yet.'}</div>`;
    $('#list').innerHTML = html;
    const first = $('#list .editing input');
    if (first) first.focus();
  }

  $('#list').addEventListener('click', (e) => {
    const row = e.target.closest('.bm');
    if (!row) return;
    const i = Number(row.dataset.i);
    if (e.target.closest('[data-edit]')) { editing = i; renderList(); }
    else if (e.target.closest('[data-del]')) {
      const removed = data.bookmarks.splice(i, 1)[0];
      save();
      render();
      undo(removed, i);
    } else if (e.target.closest('[data-cancel]')) { editing = -1; renderList(); }
    else if (e.target.closest('[data-save]')) saveEdit(row, i);
    else if (e.target.closest('[data-up]') || e.target.closest('[data-down]')) {
      const dir = e.target.closest('[data-up]') ? -1 : 1;
      // swap with the next visible bookmark in this view
      const visible = [...document.querySelectorAll('#list .bm')].map((r) => Number(r.dataset.i));
      const pos = visible.indexOf(i);
      const j = visible[pos + dir];
      if (j === undefined) return;
      [data.bookmarks[i], data.bookmarks[j]] = [data.bookmarks[j], data.bookmarks[i]];
      save();
      renderList();
    }
  });
  $('#list').addEventListener('keydown', (e) => {
    const row = e.target.closest('.editing');
    if (!row) return;
    if (e.key === 'Enter') saveEdit(row, Number(row.dataset.i));
    if (e.key === 'Escape') { editing = -1; renderList(); }
  });

  function saveEdit(row, i) {
    const get = (k) => row.querySelector(`[data-k="${k}"]`).value.trim();
    let url = get('url');
    if (url && !/^[a-z]+:\/\//i.test(url)) url = 'https://' + url;
    if (!url || url === 'https://') { row.querySelector('[data-k="url"]').focus(); return; }
    const b = { title: get('title') || hostOf(url), url, folder: get('folder') };
    if (i === -2) data.bookmarks.push(b); else data.bookmarks[i] = b;
    editing = -1;
    save();
    render();
  }

  let undoTimer;
  function undo(b, i) {
    let bar = document.getElementById('undo');
    if (!bar) {
      bar = document.createElement('div');
      bar.id = 'undo';
      bar.className = 'card';
      bar.style.cssText = 'position:fixed;left:50%;bottom:24px;transform:translateX(-50%);padding:10px 12px 10px 16px;display:flex;gap:14px;align-items:center;z-index:9';
      document.body.appendChild(bar);
    }
    bar.innerHTML = `<span>Deleted “${esc(b.title)}”</span><button class="btn ghost" style="padding:7px 12px">Undo</button>`;
    bar.querySelector('button').onclick = () => {
      data.bookmarks.splice(i, 0, b);
      save();
      render();
      bar.remove();
    };
    clearTimeout(undoTimer);
    undoTimer = setTimeout(() => bar.remove(), 5000);
  }

  // drag to reorder (PC)
  let dragI = null;
  $('#list').addEventListener('dragstart', (e) => {
    const row = e.target.closest('.bm');
    if (!row) return;
    dragI = Number(row.dataset.i);
    e.dataTransfer.setData('text/sw-bm', String(dragI));
    row.classList.add('dragging');
  });
  $('#list').addEventListener('dragend', () => { dragI = null; document.querySelectorAll('.dragging,.over,.drop').forEach((x) => x.classList.remove('dragging', 'over', 'drop')); });
  $('#list').addEventListener('dragover', (e) => {
    const row = e.target.closest('.bm');
    if (!row || dragI === null) return;
    e.preventDefault();
    document.querySelectorAll('.over').forEach((x) => x.classList.remove('over'));
    row.classList.add('over');
  });
  $('#list').addEventListener('drop', (e) => {
    const row = e.target.closest('.bm');
    if (!row || dragI === null) return;
    e.preventDefault();
    const to = Number(row.dataset.i);
    if (to === dragI) return;
    const [m] = data.bookmarks.splice(dragI, 1);
    data.bookmarks.splice(to > dragI ? to - 1 : to, 0, m);
    if (current !== ALL) m.folder = current;
    save();
    render();
  });

  $('#addBtn').addEventListener('click', () => { editing = -2; renderList(); });
  $('#q').addEventListener('input', renderList);

  function render() {
    if (current !== ALL && current !== '' && !data.folders.includes(current)) current = ALL;
    renderFolders();
    renderHeader();
    renderList();
  }
  render();
})();
