// ======================================================================
// AUTH — User session management
// ======================================================================

// Intercept all /api/ fetches to inject the auth token automatically
const _origFetch = window.fetch.bind(window);
window.fetch = function(input, init) {
  init = init || {};
  const url = typeof input === 'string' ? input : (input && input.url ? input.url : String(input));
  if (url.startsWith('/api/') && !url.startsWith('/api/auth/')) {
    const token = localStorage.getItem('mp_token');
    if (token) {
      init.headers = Object.assign({}, init.headers, { 'Authorization': 'Bearer ' + token });
    }
  }
  return _origFetch(input, init).then(function(res) {
    if (res.status === 401 && url.startsWith('/api/') && !url.startsWith('/api/auth/')) {
      handleLogout();
    }
    return res;
  });
};

// ---- Init ----
async function init() {
  try {
    const [typesRes, muniRes] = await Promise.all([
      fetch('/api/business-types'),
      fetch('/api/municipalities'),
    ]);
    state.businessTypes = await typesRes.json();
    state.muniList = await muniRes.json();
  } catch (e) {
    console.error('Failed to load initial data:', e);
  }
  updateWizardUI();
}

init();

// ---- Auth UI ----
function initAuth() {
  const raw = localStorage.getItem('mp_user');
  if (!raw) { handleLogout(); return; }
  let user;
  try { user = JSON.parse(raw); } catch { handleLogout(); return; }

  const initials = (user.name || '?').split(' ').map(w => w[0]).join('').toUpperCase().slice(0, 2);
  const section = document.getElementById('headerUserSection');
  section.innerHTML = `
    <div class="relative">
      <button id="userMenuBtn" onclick="toggleUserMenu()" class="flex items-center gap-2.5 pl-3 pr-2 py-1.5 rounded-full bg-surface-dark border border-border-dark hover:border-primary/40 transition-colors group">
        <div class="size-7 rounded-full bg-primary/20 text-primary text-xs font-black flex items-center justify-center">${initials}</div>
        <span class="text-sm font-medium text-slate-300 group-hover:text-slate-900 dark:group-hover:text-white transition-colors max-w-[120px] truncate hidden sm:block">${user.name}</span>
        <span class="material-symbols-outlined text-slate-500 group-hover:text-slate-600 dark:group-hover:text-slate-300 transition-colors" style="font-size:16px">expand_more</span>
      </button>
      <div id="userDropdown" class="hidden absolute right-0 top-full mt-2 w-56 bg-surface-darker border border-border-dark rounded-xl shadow-2xl shadow-black/50 py-1.5 z-[9998]">
        <div class="px-4 py-2.5 border-b border-border-dark">
          <p class="text-sm font-bold text-white truncate">${user.name}</p>
          <p class="text-xs text-slate-500 truncate">${user.email}</p>
        </div>
        <button onclick="openProfileModal()" class="w-full flex items-center gap-2.5 px-4 py-2.5 text-sm text-slate-300 hover:text-slate-900 dark:hover:text-white hover:bg-black/5 dark:hover:bg-white/5 transition-colors text-left">
          <span class="material-symbols-outlined" style="font-size:18px">manage_accounts</span> Mi perfil
        </button>
        <div class="border-t border-border-dark mt-1 pt-1">
          <button onclick="handleLogout()" class="w-full flex items-center gap-2.5 px-4 py-2.5 text-sm text-slate-300 hover:text-red-700 dark:hover:text-red-400 hover:bg-red-500/8 transition-colors text-left">
            <span class="material-symbols-outlined" style="font-size:18px">logout</span> Cerrar sesión
          </button>
        </div>
      </div>
    </div>`;

  document.addEventListener('click', function(e) {
    const btn = document.getElementById('userMenuBtn');
    const dd = document.getElementById('userDropdown');
    if (dd && btn && !btn.contains(e.target) && !dd.contains(e.target)) {
      dd.classList.add('hidden');
    }
  });
}

function toggleUserMenu() {
  const dd = document.getElementById('userDropdown');
  if (dd) dd.classList.toggle('hidden');
}

function handleLogout() {
  localStorage.removeItem('mp_token');
  localStorage.removeItem('mp_user');
  window.location.replace('/login');
}

// ---- Profile modal ----
function openProfileModal() {
  const dd = document.getElementById('userDropdown');
  if (dd) dd.classList.add('hidden');
  const raw = localStorage.getItem('mp_user');
  if (!raw) return;
  const user = JSON.parse(raw);
  const initials = (user.name || '?').split(' ').map(w => w[0]).join('').toUpperCase().slice(0, 2);
  document.getElementById('profileAvatar').textContent = initials;
  document.getElementById('profileName').textContent = user.name;
  document.getElementById('profileEmail').textContent = user.email;
  const since = user.created_at ? new Date(user.created_at).toLocaleDateString('es-MX', { year: 'numeric', month: 'long' }) : '';
  document.getElementById('profileSince').textContent = since ? 'Miembro desde ' + since : '';
  document.getElementById('editName').value = user.name;
  document.getElementById('currentPw').value = '';
  document.getElementById('newPw').value = '';
  document.getElementById('profileMsg').classList.add('hidden');
  document.getElementById('userProfileModal').classList.remove('hidden');
  document.body.style.overflow = 'hidden';
}

function closeProfileModal() {
  document.getElementById('userProfileModal').classList.add('hidden');
  document.body.style.overflow = '';
}

function closeProfileIfOutside(e) {
  if (e.target === document.getElementById('userProfileModal')) closeProfileModal();
}

function showProfileMsg(type, msg) {
  const el = document.getElementById('profileMsg');
  el.classList.remove('hidden');
  const isSuccess = type === 'success';
  el.innerHTML = `<div class="flex items-center gap-2 p-3 rounded-lg ${isSuccess ? 'bg-emerald-500/10 border border-emerald-500/25 text-emerald-400' : 'bg-red-500/10 border border-red-500/25 text-red-400'} text-sm">
    <span class="material-symbols-outlined flex-shrink-0" style="font-size:16px">${isSuccess ? 'check_circle' : 'error'}</span>${msg}</div>`;
}

async function saveProfile() {
  const btn = document.getElementById('saveProfileBtn');
  const name = document.getElementById('editName').value.trim();
  const currentPw = document.getElementById('currentPw').value;
  const newPw = document.getElementById('newPw').value;
  document.getElementById('profileMsg').classList.add('hidden');

  if (!name || name.length < 2) { showProfileMsg('error', 'El nombre debe tener al menos 2 caracteres'); return; }

  const body = { name };
  if (newPw) { body.current_password = currentPw; body.new_password = newPw; }

  const orig = btn.innerHTML;
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner" style="border-color:rgba(255,255,255,.25);border-top-color:white"></span>';

  try {
    const res = await fetch('/api/auth/update', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok) { showProfileMsg('error', data.error || 'Error al guardar'); return; }
    const cached = JSON.parse(localStorage.getItem('mp_user') || '{}');
    Object.assign(cached, { name: data.name });
    localStorage.setItem('mp_user', JSON.stringify(cached));
    showProfileMsg('success', 'Cambios guardados correctamente');
    initAuth();
    document.getElementById('currentPw').value = '';
    document.getElementById('newPw').value = '';
  } catch { showProfileMsg('error', 'Error de conexión'); }
  finally {
    btn.disabled = false;
    btn.innerHTML = orig;
  }
}

document.getElementById('themeIcon').textContent =
  document.documentElement.classList.contains('dark') ? 'dark_mode' : 'light_mode';

initAuth();
