// ---- Theme ----
function toggleTheme() {
  const isDark = document.documentElement.classList.toggle('dark');
  localStorage.setItem('mp_theme', isDark ? 'dark' : 'light');
  document.getElementById('themeIcon').textContent = isDark ? 'dark_mode' : 'light_mode';
}

// ---- Nav state ----
function updateNavState() {
  const btn = document.getElementById('editAnalysisBtn');
  if (!btn) return;
  btn.classList.toggle('hidden', !(state.results || state.bizResults));
}

// ---- Screen navigation ----
function showScreen(name) {
  document.querySelectorAll('.screen').forEach(s => s.classList.remove('active'));
  document.getElementById('screen-' + name).classList.add('active');
  if (name === 'dashboard' && mainMap) setTimeout(() => mainMap.invalidateSize(), 100);
}

function startFresh() {
  Object.assign(state, {
    step: 0, mode: null,
    sector: null, businessType: null, customLabel: null, customScian: null, customKeywords: null,
    municipalities: [],
    wIsc: 0, wIad: 0, wInc: 0, results: null,
    bMuni: null, bColonia: null, bWIsc: 0, bWIad: 0, bWInc: 0,
    bRadius: 1.5, bZoneList: [], bFilteredZones: [], bizResults: null,
  });
  lastAiMatch = null;
  Object.keys(AGENT_CACHE).forEach(k => delete AGENT_CACHE[k]);
  Object.keys(ZONE_DATA_CACHE).forEach(k => delete ZONE_DATA_CACHE[k]);
  currentAgentZone = null;
  document.querySelectorAll('.sector-card, .type-card').forEach(c => c.classList.remove('selected'));
  const aiSearch = document.getElementById('aiSearch');
  if (aiSearch) aiSearch.value = '';
  const aiResults = document.getElementById('aiSearchResults');
  if (aiResults) { aiResults.innerHTML = ''; aiResults.classList.add('hidden'); }
  const wIscEl = document.getElementById('wIsc');
  if (wIscEl) { wIscEl.value = 0; document.getElementById('wIscVal').textContent = WEIGHT_LABELS[0]; }
  const wIadEl = document.getElementById('wIad');
  if (wIadEl) { wIadEl.value = 0; document.getElementById('wIadVal').textContent = WEIGHT_LABELS[0]; }
  const wIncEl = document.getElementById('wInc');
  if (wIncEl) { wIncEl.value = 0; document.getElementById('wIncVal').textContent = WEIGHT_LABELS[0]; }
  updateNavState();
  showScreen('wizard');
  updateWizardUI();
}
