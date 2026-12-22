'use strict';

const REFRESH_MS = 5000;
const PAGE_SIZE  = 50;

// ── State ─────────────────────────────────────────────────────────────────────
let _allMessages = [];
let _currentPage = 1;
let _totalPages  = 1;
let _totalCount  = 0;
let _dirFilter   = '';
let _searchQuery = '';

// ── Tab routing ───────────────────────────────────────────────────────────────
document.querySelectorAll('.tab-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.tab-pane').forEach(p => p.classList.remove('active'));
    btn.classList.add('active');
    document.getElementById('tab-' + btn.dataset.tab).classList.add('active');
  });
});

// ── Helpers ───────────────────────────────────────────────────────────────────
async function fetchJSON(url, opts) {
  const res = await fetch(url, opts);
  if (!res.ok) { const t = await res.text().catch(() => res.statusText); throw new Error(t); }
  return res.json();
}

function esc(s) {
  return String(s ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

function fmt(ts) { return ts ? ts.replace('T', ' ') : ''; }

function showAlert(elId, msg, isError) {
  const el = document.getElementById(elId);
  el.textContent = msg;
  el.className = 'alert ' + (isError ? 'error' : 'success');
  clearTimeout(el._t);
  el._t = setTimeout(() => { el.className = 'alert hidden'; }, 4000);
}

// ── Status ────────────────────────────────────────────────────────────────────
async function refreshStatus() {
  try {
    const d = await fetchJSON('/api/status');
    document.getElementById('stat-uptime').textContent   = d.uptime;
    document.getElementById('stat-sessions').textContent = d.sessions;
    document.getElementById('stat-smpp').textContent     = 'Running';
    const cnt = d.message_count ?? _totalCount;
    document.getElementById('stat-messages').textContent = cnt;
    document.getElementById('nav-msg-badge').textContent = cnt;
  } catch {
    document.getElementById('stat-smpp').textContent = 'Error';
    document.getElementById('server-badge').className = 'badge badge-err';
  }
}

// ── Sessions ──────────────────────────────────────────────────────────────────
async function refreshSessions() {
  let sessions = [];
  try { sessions = await fetchJSON('/api/sessions'); } catch { return; }

  const tbody  = document.getElementById('sessions-body');
  const select = document.getElementById('send-session');
  const prev   = select.value;

  if (!sessions.length) {
    tbody.innerHTML  = '<tr><td colspan="5" class="empty">No active sessions</td></tr>';
    select.innerHTML = '<option value="">— no sessions —</option>';
    return;
  }

  tbody.innerHTML = sessions.map(s => `
    <tr>
      <td>${esc(s.session_id)}</td>
      <td>${esc(s.system_id)}</td>
      <td>${esc(s.client_ip)}</td>
      <td><span class="dir-${s.bind_type === 'TX' ? 'mo' : 'mt'}">${esc(s.bind_type)}</span></td>
      <td>${esc(fmt(s.connected_since))}</td>
    </tr>`).join('');

  select.innerHTML = '<option value="">— select session —</option>' +
    sessions.map(s =>
      `<option value="${s.session_id}">${s.session_id} · ${esc(s.system_id)} (${s.bind_type})</option>`
    ).join('');

  if (prev && sessions.some(s => String(s.session_id) === prev)) select.value = prev;
}

// ── Messages ──────────────────────────────────────────────────────────────────
async function fetchMessages() {
  try {
    const params = new URLSearchParams({ page: _currentPage, page_size: PAGE_SIZE });
    if (_dirFilter) params.set('direction', _dirFilter);
    const data   = await fetchJSON(`/api/messages?${params}`);
    _totalCount  = data.total;
    _totalPages  = data.pages;
    _allMessages = data.messages;
    renderMessages();
    renderPagination();
    document.getElementById('stat-messages').textContent = _totalCount;
    document.getElementById('msg-count-badge').textContent = _totalCount;
    document.getElementById('nav-msg-badge').textContent   = _totalCount;
  } catch { /* silent */ }
}

function renderMessages() {
  const q = _searchQuery.toLowerCase();
  const msgs = q
    ? _allMessages.filter(m =>
        (m.system_id   || '').toLowerCase().includes(q) ||
        (m.source      || '').toLowerCase().includes(q) ||
        (m.destination || '').toLowerCase().includes(q) ||
        (m.text        || '').toLowerCase().includes(q) ||
        (m.message_id  || '').toLowerCase().includes(q) ||
        (m.timestamp   || '').toLowerCase().includes(q))
    : _allMessages;

  const tbody = document.getElementById('messages-body');
  if (!msgs.length) {
    tbody.innerHTML = `<tr><td colspan="7" class="empty">${q ? 'No matches' : 'No messages yet'}</td></tr>`;
    return;
  }

  tbody.innerHTML = msgs.map(m => {
    const dir = m.direction === 'MT' ? 'MT' : 'MO';
    const cls = m.direction === 'MT' ? 'dir-mt' : 'dir-mo';
    return `<tr>
      <td><span class="${cls}">${dir}</span></td>
      <td>${esc(fmt(m.timestamp))}</td>
      <td>${esc(m.system_id || '—')}</td>
      <td>${esc(m.source)}</td>
      <td>${esc(m.destination)}</td>
      <td style="white-space:normal;max-width:300px">${esc(m.text)}</td>
      <td>${esc(m.message_id)}</td>
    </tr>`;
  }).join('');
}

function renderPagination() {
  document.getElementById('pg-info').textContent = `Page ${_currentPage} of ${_totalPages}`;
  document.getElementById('pg-prev').disabled = _currentPage <= 1;
  document.getElementById('pg-next').disabled = _currentPage >= _totalPages;
}

document.getElementById('pg-prev').addEventListener('click', () => {
  if (_currentPage > 1) { _currentPage--; fetchMessages(); }
});
document.getElementById('pg-next').addEventListener('click', () => {
  if (_currentPage < _totalPages) { _currentPage++; fetchMessages(); }
});

document.querySelectorAll('.filter-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    _dirFilter   = btn.dataset.dir;
    _currentPage = 1;
    fetchMessages();
  });
});

document.getElementById('msg-search').addEventListener('input', e => {
  _searchQuery = e.target.value.trim();
  renderMessages();
});

document.getElementById('clear-msgs-btn').addEventListener('click', async () => {
  if (!confirm('Clear all messages? This cannot be undone.')) return;
  try {
    await fetchJSON('/api/messages', { method: 'DELETE' });
    _currentPage = 1;
    await fetchMessages();
  } catch (err) { alert('Failed: ' + err.message); }
});

// ── Send SMS ──────────────────────────────────────────────────────────────────
document.getElementById('send-form').addEventListener('submit', async e => {
  e.preventDefault();
  const session_id  = parseInt(document.getElementById('send-session').value, 10);
  const source      = document.getElementById('send-source').value.trim();
  const destination = document.getElementById('send-destination').value.trim();
  const message     = document.getElementById('send-message').value.trim();

  if (!session_id) { showAlert('send-result', 'Select a session first.', true); return; }

  try {
    await fetchJSON('/api/send', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session_id, source, destination, message }),
    });
    showAlert('send-result', 'SMS sent successfully.', false);
    fetchMessages();
  } catch (err) { showAlert('send-result', 'Failed: ' + err.message, true); }
});

document.getElementById('clear-btn').addEventListener('click', () => {
  ['send-source','send-destination','send-message'].forEach(id => {
    document.getElementById(id).value = '';
  });
  document.getElementById('send-result').className = 'alert hidden';
});

// ── Credentials ───────────────────────────────────────────────────────────────
async function refreshCredentials() {
  let creds = [];
  try { creds = await fetchJSON('/api/credentials'); } catch { return; }

  const tbody = document.getElementById('cred-body');
  if (!creds.length) {
    tbody.innerHTML = '<tr><td colspan="3" class="empty">No credentials</td></tr>';
    return;
  }

  tbody.innerHTML = creds.map(c => `
    <tr>
      <td>${esc(c.system_id)}</td>
      <td><span class="pw-mask">${esc(c.password)}</span></td>
      <td><button class="btn-danger btn-sm del-cred" data-id="${esc(c.system_id)}">Remove</button></td>
    </tr>`).join('');

  tbody.querySelectorAll('.del-cred').forEach(btn => {
    btn.addEventListener('click', async () => {
      const sid = btn.dataset.id;
      if (!confirm(`Remove credential "${sid}"?`)) return;
      try {
        await fetchJSON(`/api/credentials/${encodeURIComponent(sid)}`, { method: 'DELETE' });
        refreshCredentials();
      } catch (err) { alert('Failed: ' + err.message); }
    });
  });
}

document.getElementById('cred-form').addEventListener('submit', async e => {
  e.preventDefault();
  const system_id = document.getElementById('cred-sysid').value.trim();
  const password  = document.getElementById('cred-pass').value.trim();
  try {
    await fetchJSON('/api/credentials', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ system_id, password }),
    });
    document.getElementById('cred-sysid').value = '';
    document.getElementById('cred-pass').value  = '';
    showAlert('cred-result', `Credential "${system_id}" added.`, false);
    refreshCredentials();
  } catch (err) { showAlert('cred-result', 'Failed: ' + err.message, true); }
});

// ── Polling ───────────────────────────────────────────────────────────────────
async function refresh() {
  await Promise.all([refreshStatus(), refreshSessions(), fetchMessages(), refreshCredentials()]);
}

refresh();
setInterval(refresh, REFRESH_MS);
