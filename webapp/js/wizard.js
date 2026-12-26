// ---- Wizard logic ----
function updateWizardUI() {
  const s = state.step;
  const m = state.mode;

  // Progress bar
  document.getElementById('wizProgress').style.width = (s === 0 ? 0 : s * 25) + '%';
  const stepCounter = document.getElementById('wizStepCounter');
  if (s === 0) {
    stepCounter.textContent = '¡Empecemos!';
  } else {
    stepCounter.innerHTML = 'Paso <span id="wizStep">' + s + '</span> de 4';
  }

  if (s === 0) {
    document.getElementById('wizStepLabel').textContent = 'Modo de Análisis';
  } else if (m === 'location') {
    const labels = { 1: 'Sector del Negocio', 2: 'Tipo de Negocio', 3: 'Configuracion', 4: 'Confirmar' };
    document.getElementById('wizStepLabel').textContent = labels[s];
  } else {
    const labels = { 1: 'Municipio', 2: 'Colonia / Zona', 3: 'Parámetros', 4: 'Confirmar' };
    document.getElementById('wizStepLabel').textContent = labels[s];
  }

  // Show/hide panels
  document.querySelectorAll('.wiz-panel').forEach(p => p.classList.add('hidden'));
  let panelId;
  if (s === 0) { panelId = 'wiz-step-0'; }
  else if (m === 'location') { panelId = 'wiz-step-' + s; }
  else { panelId = 'wiz-b-step-' + s; }
  const panel = document.getElementById(panelId);
  if (panel) { panel.classList.remove('hidden'); panel.classList.add('fade-in'); }

  if (s === 2 && m === 'location') {
    setTimeout(() => { const ai = document.getElementById('aiSearch'); if (ai) ai.focus(); }, 150);
  }

  // Back button
  document.getElementById('wizBack').classList.toggle('hidden', s === 0);

  // Next button label
  if (s === 4) {
    document.getElementById('wizNextLabel').textContent = 'Lanzar Análisis';
    document.getElementById('wizNext').querySelector('.material-symbols-outlined').textContent = 'rocket_launch';
  } else {
    document.getElementById('wizNextLabel').textContent = s === 0 ? 'Selecciona un modo' : 'Continuar';
    document.getElementById('wizNext').querySelector('.material-symbols-outlined').textContent = 'arrow_forward';
  }

  // Populate step content
  if (m === 'business') {
    if (s === 1) populateBizMunis();
    if (s === 2) populateBizColonias();
    if (s === 4) populateBSummary();
  } else if (m === 'location') {
    if (s === 2) populateTypes();
    if (s === 3) populateMunis();
    if (s === 4) populateSummary();
  }

  updateNextButton();
}

function updateNextButton() {
  const btn = document.getElementById('wizNext');
  const s = state.step;
  const m = state.mode;
  if (s === 0) { btn.disabled = !state.mode; return; }
  if (m === 'location') {
    if (s === 1) btn.disabled = !state.sector;
    else if (s === 2) btn.disabled = !state.businessType;
    else if (s === 3) btn.disabled = state.municipalities.length === 0;
    else btn.disabled = false;
  } else {
    if (s === 1) btn.disabled = !state.bMuni;
    else if (s === 2) btn.disabled = !state.bColonia;
    else btn.disabled = false;
  }
}

function wizardNext() {
  if (state.step === 0) {
    if (!state.mode) return;
    state.step = 1;
    updateWizardUI();
    return;
  }
  if (state.step === 4) {
    if (state.mode === 'location') launchAnalysis();
    else launchLocationAnalysis();
    return;
  }
  state.step++;
  updateWizardUI();
}

function wizardBack() {
  if (state.step > 0) {
    state.step--;
    updateWizardUI();
  }
}

function selectMode(mode) {
  state.mode = mode;
  document.getElementById('mode-card-location').classList.remove('selected');
  document.getElementById('mode-card-business').classList.remove('selected');
  document.getElementById(mode === 'location' ? 'mode-card-location' : 'mode-card-business').classList.add('selected');
  updateNextButton();
}

function selectSector(el) {
  document.querySelectorAll('.sector-card').forEach(c => c.classList.remove('selected'));
  el.classList.add('selected');
  state.sector = el.dataset.sector;
  state.businessType = null;
  updateNextButton();
}

function selectType(el) {
  document.querySelectorAll('.type-card').forEach(c => c.classList.remove('selected'));
  el.classList.add('selected');
  state.businessType = el.dataset.type;
  state.customLabel = null;
  state.customScian = null;
  state.customKeywords = null;
  updateNextButton();
}

function populateTypes() {
  const grid = document.getElementById('typeGrid');
  grid.innerHTML = '';
  const sectorMap = {
    'Gastronomia': 'Gastronomia',
    'Comercio': 'Comercio',
    'Servicios': 'Servicios',
    'Salud': ['Salud', 'Entretenimiento', 'Profesional'],
  };
  let targets = sectorMap[state.sector];
  if (!Array.isArray(targets)) targets = [targets];

  const icons = {
    'Tacos y Tortas': 'lunch_dining', 'Restaurante a la carta / Comida corrida': 'restaurant',
    'Antojitos Mexicanos': 'ramen_dining', 'Cafeteria / Neveria': 'local_cafe',
    'Mariscos y Pescados': 'set_meal', 'Pizza / Hamburguesas / Hot Dogs / Pollo': 'fastfood',
    'Restaurante de Sushi / Comida Japonesa': 'rice_bowl', 'Bar / Cantina': 'sports_bar',
    'Abarrotes / Miscelanea': 'store', 'Minisuper': 'shopping_cart',
    'Papeleria': 'edit_note', 'Ropa y Calzado': 'checkroom',
    'Ferreteria / Tlapaleria': 'hardware', 'Farmacia': 'medication',
    'Salon de Belleza / Peluqueria': 'content_cut', 'Consultorio Dental': 'dentistry',
    'Consultorio Medico': 'stethoscope', 'Gimnasio / Centro de Acondicionamiento': 'fitness_center',
    'Lavanderia / Tintoreria': 'local_laundry_service', 'Taller Mecanico': 'build',
    'Veterinaria': 'pets',
  };

  for (const sector of targets) {
    const types = state.businessTypes[sector] || [];
    types.forEach(t => {
      const icon = icons[t.name] || 'storefront';
      const div = document.createElement('div');
      div.className = 'mode-card-full type-card cursor-pointer border border-border-dark rounded-xl p-6 bg-surface-dark';
      div.dataset.type = t.name;
      div.onclick = function() { selectType(this); };
      div.innerHTML = `
        <div class="flex items-center justify-between mb-4">
          <div class="mode-icon-wrap"><span class="material-symbols-outlined mode-icon">${icon}</span></div>
          <div class="mode-indicator"><span class="material-symbols-outlined mode-check">check</span></div>
        </div>
        <h4 class="font-bold text-white text-sm">${t.name}</h4>
      `;
      grid.appendChild(div);
    });
  }

  if (state.businessType) {
    const sel = grid.querySelector(`[data-type="${state.businessType}"]`);
    if (sel) sel.classList.add('selected');
  }
}

function populateMunis() {
  const grid = document.getElementById('muniGrid');
  grid.innerHTML = '';
  state.muniList.forEach(m => {
    const checked = state.municipalities.includes(m.name) ? 'checked' : '';
    const div = document.createElement('label');
    div.className = 'flex items-center gap-2 p-3 rounded-lg border border-border-dark bg-surface-dark cursor-pointer hover:border-primary/50 transition-colors';
    div.innerHTML = `
      <input type="checkbox" class="size-4 rounded border-slate-600 text-primary focus:ring-primary bg-transparent" ${checked} onchange="toggleMuni('${m.name}', this.checked)"/>
      <div>
        <p class="text-sm font-medium text-white">${m.name}</p>
        <p class="text-[10px] text-slate-500">${m.businesses.toLocaleString()} negocios</p>
      </div>
    `;
    grid.appendChild(div);
  });
}

function toggleMuni(name, checked) {
  if (checked && !state.municipalities.includes(name)) state.municipalities.push(name);
  else state.municipalities = state.municipalities.filter(m => m !== name);
  updateNextButton();
}

function updateWeight(el) {
  const id = el.id;
  const val = parseInt(el.value);
  if (id === 'wIsc') state.wIsc = val;
  if (id === 'wIad') state.wIad = val;
  if (id === 'wInc') state.wInc = val;
  document.getElementById('wIscVal').textContent = WEIGHT_LABELS[state.wIsc];
  document.getElementById('wIadVal').textContent = WEIGHT_LABELS[state.wIad];
  document.getElementById('wIncVal').textContent = WEIGHT_LABELS[state.wInc];
}

function populateSummary() {
  document.getElementById('summaryType').textContent =
    state.businessType === '__ai_custom__' ? state.customLabel + ' (IA)' : state.businessType;
  document.getElementById('summaryMunis').textContent = state.municipalities.join(', ');
  document.getElementById('summaryWeights').textContent =
    `Competencia: ${WEIGHT_LABELS[state.wIsc]} · Perfil del vecindario: ${WEIGHT_LABELS[state.wIad]} · Poder adquisitivo: ${WEIGHT_LABELS[state.wInc]}`;
}
