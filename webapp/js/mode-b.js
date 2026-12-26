// ======================================================================
// MODE B: Best Business for a Location
// ======================================================================
const BIZ_AGENT_CACHE = {};
let currentBizGiro = null;

function resetWizardB() {
  state.mode = null;
  state.bMuni = null;
  state.bColonia = null;
  state.bizResults = null;
  state.step = 0;
  updateWizardUI();
}

function updateBWeight(el) {
  const val = parseInt(el.value);
  if (el.id === 'bwIsc') state.bWIsc = val;
  if (el.id === 'bwIad') state.bWIad = val;
  if (el.id === 'bwInc') state.bWInc = val;
  document.getElementById('bwIscVal').textContent = WEIGHT_LABELS[state.bWIsc];
  document.getElementById('bwIadVal').textContent = WEIGHT_LABELS[state.bWIad];
  document.getElementById('bwIncVal').textContent = WEIGHT_LABELS[state.bWInc];
}

function updateRadius(el) {
  state.bRadius = parseInt(el.value) / 10;
  document.getElementById('radiusDisplay').textContent = state.bRadius.toFixed(1);
}

function populateBizMunis() {
  const grid = document.getElementById('bizMuniGrid');
  grid.innerHTML = '';
  (state.muniList || []).forEach(m => {
    const div = document.createElement('div');
    div.className = 'mode-card-full sector-card cursor-pointer border border-border-dark rounded-xl p-6 bg-surface-dark' + (state.bMuni === m.name ? ' selected' : '');
    div.dataset.muni = m.name;
    div.onclick = function() { selectBizMuni(this); };
    div.innerHTML = `
      <div class="flex items-start justify-between gap-2">
        <div>
          <h3 class="font-bold text-white mb-1">${m.name}</h3>
          <p class="text-xs text-slate-500">${m.businesses.toLocaleString()} negocios</p>
        </div>
        <div class="mode-indicator flex-shrink-0">
          <span class="material-symbols-outlined mode-check">check</span>
        </div>
      </div>
    `;
    grid.appendChild(div);
  });
}

function selectBizMuni(el) {
  document.querySelectorAll('#bizMuniGrid .sector-card').forEach(c => c.classList.remove('selected'));
  el.classList.add('selected');
  state.bMuni = el.dataset.muni;
  state.bColonia = null;
  updateNextButton();
}

async function populateBizColonias() {
  state.bColonia = null;
  const list = document.getElementById('coloniaList');
  list.innerHTML = '<div class="col-span-3 text-xs text-slate-400 flex items-center gap-2 p-2"><span class="spinner"></span> Cargando colonias...</div>';
  document.getElementById('coloniaSearch').value = '';
  try {
    const res = await fetch('/api/zones?muni=' + encodeURIComponent(state.bMuni) + '&limit=500');
    state.bZoneList = await res.json();
    state.bFilteredZones = [...state.bZoneList];
    renderColoniaList(state.bFilteredZones);
  } catch (e) {
    list.innerHTML = '<div class="col-span-3 text-xs text-red-400 p-2">Error al cargar colonias: ' + e.message + '</div>';
  }
}

function renderColoniaList(zones) {
  const list = document.getElementById('coloniaList');
  if (!zones || zones.length === 0) {
    list.innerHTML = '<div class="col-span-3 text-xs text-slate-400 p-2">Sin resultados</div>';
    return;
  }
  list.innerHTML = zones.slice(0, 120).map(z => `
    <div class="colonia-card sector-card card-shadow cursor-pointer border border-border-dark rounded-lg p-4 bg-surface-dark ${state.bColonia === z.colonia ? 'selected' : ''}"
         data-colonia="${z.colonia}" data-muni="${z.muni}" data-cp="${z.cod_postal}" data-biz="${z.total_businesses}"
         onclick="selectColonia(this)">
      <div class="flex items-start justify-between gap-2">
        <div class="min-w-0">
          <p class="text-sm font-medium text-white truncate">${z.colonia}</p>
          <p class="text-xs text-slate-500 mt-0.5">CP ${z.cod_postal} · ${z.total_businesses} negocios</p>
        </div>
        <div class="mode-indicator flex-shrink-0">
          <span class="material-symbols-outlined mode-check">check</span>
        </div>
      </div>
    </div>
  `).join('');
}

function filterColonias(q) {
  if (!q.trim()) { state.bFilteredZones = [...state.bZoneList]; }
  else {
    const ql = q.toLowerCase().trim();
    state.bFilteredZones = state.bZoneList.filter(z => z.colonia.toLowerCase().includes(ql));
  }
  renderColoniaList(state.bFilteredZones);
}

function selectColonia(el) {
  document.querySelectorAll('.colonia-card').forEach(c => c.classList.remove('selected'));
  el.classList.add('selected');
  state.bColonia = el.dataset.colonia;
  updateNextButton();
}

function countBizTypes() {
  return Object.values(state.businessTypes).reduce((sum, arr) => sum + arr.length, 0);
}

function populateBSummary() {
  document.getElementById('bSummaryColonia').textContent = state.bColonia;
  document.getElementById('bSummaryMuni').textContent = state.bMuni;
  document.getElementById('bSummaryRadius').textContent = state.bRadius.toFixed(1) + ' km';
  document.getElementById('bSummaryWeights').textContent =
    `Competencia: ${WEIGHT_LABELS[state.bWIsc]} · Perfil: ${WEIGHT_LABELS[state.bWIad]} · Poder adquisitivo: ${WEIGHT_LABELS[state.bWInc]}`;
  document.getElementById('bizTypeCountDisplay').textContent = countBizTypes() + ' tipos de negocio';
}

async function launchLocationAnalysis() {
  showScreen('loading');
  document.getElementById('loadingTitle').textContent = 'Evaluando oportunidades de negocio...';
  document.getElementById('loadingSubtitle').textContent = 'Analizando ' + countBizTypes() + ' giros para: ' + state.bColonia + ', ' + state.bMuni;

  const total = (state.bWIsc + state.bWIad + state.bWInc) || 1;
  const body = {
    zone_colonia: state.bColonia,
    zone_muni: state.bMuni,
    w_isc: state.bWIsc / total,
    w_iad: state.bWIad / total,
    w_income: state.bWInc / total,
    radius_km: state.bRadius,
  };

  try {
    const res = await fetch('/api/analyze-location', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    state.bizResults = await res.json();
    if (state.bizResults.error) throw new Error(state.bizResults.error);
    showScreen('bizresults');
    await new Promise(r => setTimeout(r, 50));
    updateNavState();
    renderBizDashboard();
  } catch (e) {
    alert('Error en análisis de ubicación: ' + e.message);
    showScreen('wizard');
    state.step = 4;
    updateWizardUI();
  }
}

// ---- BizResults rendering ----
function renderBizDashboard() {
  const r = state.bizResults;
  const zi = r.zone_info;
  const ranked = r.ranked_businesses;

  const avgScore = ranked.length
    ? (ranked.reduce((s, b) => s + b.opportunity_score, 0) / ranked.length).toFixed(1)
    : '—';

  document.getElementById('bkpiZoneBiz').textContent = zi.total_businesses.toLocaleString();
  document.getElementById('bkpiNearby').textContent = r.all_nearby_count.toLocaleString();
  document.getElementById('bkpiBestScore').textContent = avgScore;
  document.getElementById('bkpiTypes').textContent = ranked.length;
  document.getElementById('bkpiZoneLabel').textContent = zi.colonia + ', ' + zi.muni;

  currentBizGiro = null;
  document.getElementById('bizGiroInfo').classList.add('hidden');
  document.getElementById('bizCurrentGiro').textContent = '—';
  document.getElementById('bizResumenKpis').innerHTML = '';
  document.getElementById('bizAgentSection').classList.add('hidden');
  document.getElementById('bizAgentBrief').innerHTML = '';

  switchBizPanel('map');
  renderBizMap(zi);
  renderBizRanking(ranked);
  renderBizAnalysis(ranked);
  renderBizZone(zi, r.nearby_sector_distribution);
  populateBizAgentForm(ranked);
}

function switchBizPanel(panel) {
  const panels = { map: 'bzPanelMap', resumen: 'bzPanelResumen', zone: 'bzPanelZone', agent: 'bzPanelAgent' };
  const btns   = { map: 'bzBtnMap',   resumen: 'bzBtnResumen',   zone: 'bzBtnZone',   agent: 'bzBtnAgent'   };
  Object.keys(panels).forEach(key => {
    const isActive = key === panel;
    const p = document.getElementById(panels[key]);
    const b = document.getElementById(btns[key]);
    if (p) p.classList.toggle('hidden', !isActive);
    if (b) b.className = `px-3 py-1.5 rounded-lg text-xs font-bold transition-colors ${isActive ? 'text-primary bg-primary/10' : 'text-slate-400 hover:text-slate-200'}`;
  });
  if (panel === 'map') setTimeout(() => bizMap && bizMap.invalidateSize(), 100);
}

function loadGiroResumen(biz) {
  currentBizGiro = biz;
  document.getElementById('bizCurrentGiro').textContent = biz.business_type;
  document.getElementById('bizGiroInfo').classList.remove('hidden');
  switchBizPanel('resumen');
  document.getElementById('bizResumenKpis').innerHTML = [
    { label: 'Score',        value: biz.opportunity_score.toFixed(1), icon: 'trending_up', color: 'primary'   },
    { label: 'Competidores', value: biz.nearby_competitors,           icon: 'groups',      color: 'rose-500'  },
  ].map(k => `
    <div class="border border-border-dark rounded-xl p-4 bg-surface-dark">
      <div class="flex items-center gap-2 mb-2">
        <span class="material-symbols-outlined text-${k.color}" style="font-size:18px">${k.icon}</span>
        <span class="text-xs text-slate-500 uppercase tracking-wider">${k.label}</span>
      </div>
      <p class="text-2xl font-black text-white">${k.value}</p>
    </div>
  `).join('');
}

function investigarGiroDesdeResumen() {
  if (!currentBizGiro) return;
  const sel = document.getElementById('bizAgentType');
  for (let i = 0; i < sel.options.length; i++) {
    if (sel.options[i].value === currentBizGiro.business_type) { sel.selectedIndex = i; break; }
  }
  switchBizPanel('agent');
  runBizAgent();
}

function downloadBizBriefPDF() {
  const brief = document.getElementById('bizAgentBrief');
  if (!brief.innerHTML.trim()) return;
  const giroName = document.getElementById('bizAgentType').value || (currentBizGiro && currentBizGiro.business_type) || 'Giro';
  const zi = state.bizResults && state.bizResults.zone_info;
  const wrapper = document.createElement('div');
  wrapper.style.cssText = 'font-family:Inter,sans-serif;padding:24px;background:#fff;color:#111;max-width:700px';
  wrapper.innerHTML = `
    <div style="margin-bottom:16px;padding-bottom:12px;border-bottom:2px solid #135bec">
      <div style="font-size:11px;color:#135bec;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;margin-bottom:4px">MarketPulse — Investigación de giro</div>
      <h1 style="font-size:22px;font-weight:900;margin:0">${giroName}</h1>
      ${zi ? `<p style="font-size:12px;color:#666;margin:2px 0 0">${zi.colonia}, ${zi.muni}</p>` : ''}
    </div>
    ${brief.innerHTML}
  `;
  wrapper.querySelectorAll('[class]').forEach(el => { el.style.background = '#f8f9fa'; el.style.color = '#111'; el.style.borderColor = '#e2e8f0'; });
  wrapper.querySelectorAll('a').forEach(el => { el.style.color = '#135bec'; });
  wrapper.querySelectorAll('strong').forEach(el => { el.style.color = '#111'; });
  html2pdf().set({
    margin: [12, 12],
    filename: `MarketPulse - ${giroName}.pdf`,
    html2canvas: { scale: 2, useCORS: true },
    jsPDF: { unit: 'mm', format: 'a4', orientation: 'portrait' },
    pagebreak: { mode: ['avoid-all', 'css', 'legacy'] },
  }).from(wrapper).save();
}

function selectBizGiroCard(cardEl, biz) {
  document.querySelectorAll('#bizRankingList .rank-row').forEach(c => {
    c.classList.remove('border-primary/40', 'bg-primary/8');
  });
  cardEl.classList.add('border-primary/40', 'bg-primary/8');
  const sel = document.getElementById('bizAgentType');
  for (let i = 0; i < sel.options.length; i++) {
    if (sel.options[i].value === biz.business_type) { sel.selectedIndex = i; break; }
  }
  if (bizMap && state.bizResults) {
    const zi = state.bizResults.zone_info;
    bizMap.flyTo([zi.lat, zi.lon], 15, { duration: 0.6 });
  }
}

function renderBizMap(zi) {
  if (bizMap) { bizMap.remove(); bizMap = null; }
  bizMap = L.map('bizMap', { zoomControl: true }).setView([zi.lat, zi.lon], 15);
  L.tileLayer('https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png', {
    attribution: '&copy; CARTO', maxZoom: 18,
  }).addTo(bizMap);

  const starIcon = L.divIcon({
    className: '',
    html: `<div style="width:26px;height:26px;background:#ef4444;border-radius:50%;border:3px solid white;display:flex;align-items:center;justify-content:center;box-shadow:0 2px 8px rgba(0,0,0,.5)"><span style="color:white;font-size:11px;font-weight:900">★</span></div>`,
    iconSize: [26, 26], iconAnchor: [13, 13],
  });
  L.marker([zi.lat, zi.lon], { icon: starIcon })
    .addTo(bizMap)
    .bindPopup(`<div style="font-family:Inter;font-size:12px"><strong>${zi.colonia}</strong><br/>${zi.muni}<br/>${zi.total_businesses} negocios</div>`);

  L.circle([zi.lat, zi.lon], {
    radius: state.bRadius * 1000,
    color: '#135bec', weight: 2, dashArray: '6 4', fill: true, fillOpacity: 0.07,
  }).addTo(bizMap);

  fetch('/api/zone/' + encodeURIComponent(zi.colonia))
    .then(res => { if (!res.ok) throw new Error(res.status); return res.json(); })
    .then(data => {
      if (!bizMap || !Array.isArray(data.nearby_businesses)) return;
      data.nearby_businesses.forEach(b => {
        if (b[0] == null || b[1] == null) return;
        L.circleMarker([b[0], b[1]], {
          radius: 3, color: '#38bdf8', fillColor: '#38bdf8', fillOpacity: 0.6, weight: 0,
        }).addTo(bizMap).bindPopup(
          `<div style="font-family:Inter;font-size:11px"><strong>${b[2]}</strong><br/><span style="color:#888">${b[3]}</span></div>`
        );
      });
    })
    .catch(() => {});

  setTimeout(() => bizMap.invalidateSize(), 200);
}

function renderBizRanking(ranked) {
  const list = document.getElementById('bizRankingList');
  list.innerHTML = '';
  ranked.slice(0, 5).forEach((biz, i) => {
    const score = biz.opportunity_score;
    const color = score >= 80 ? 'text-emerald-400' : score >= 60 ? 'text-yellow-400' : 'text-red-400';
    const bgColor = score >= 80 ? 'bg-emerald-500' : score >= 60 ? 'bg-yellow-500' : 'bg-red-500';
    const sInfo = BIZ_SECTOR_COLORS[biz.sector_2d] || { label: 'General' };
    const div = document.createElement('div');
    div.className = 'rank-row flex items-center gap-3 p-3 rounded-lg border border-border-dark cursor-pointer transition-colors hover:border-primary/30 mb-2';
    div.innerHTML = `
      <div class="size-7 rounded-lg ${bgColor}/10 flex items-center justify-center shrink-0">
        <span class="text-xs font-black ${color}">${i + 1}</span>
      </div>
      <div class="flex-1 min-w-0">
        <p class="text-sm font-bold text-white truncate">${biz.business_type}</p>
        <p class="text-xs text-slate-500 truncate">${sInfo.label}</p>
      </div>
      <div class="flex items-center gap-2 shrink-0">
        <p class="text-sm font-black ${color}">${score.toFixed(1)}</p>
        <button class="text-slate-500 hover:text-primary transition-colors p-0.5" title="Investigar con IA">
          <span class="material-symbols-outlined" style="font-size:14px">open_in_new</span>
        </button>
      </div>
    `;
    div.addEventListener('click', (e) => {
      if (e.target.closest('button')) return;
      selectBizGiroCard(div, biz);
      loadGiroResumen(biz);
    });
    div.querySelector('button').addEventListener('click', (e) => {
      e.stopPropagation();
      selectBizGiroCard(div, biz);
      switchBizPanel('agent');
    });
    list.appendChild(div);
  });

  if (ranked[0]) {
    const firstCard = list.querySelector('.rank-row');
    if (firstCard) firstCard.classList.add('border-primary/40', 'bg-primary/8');
    loadGiroResumen(ranked[0]);
  }
}


function renderBizAnalysis(ranked) {
  const chart = document.getElementById('bizCompetitionChart');
  const maxComp = Math.max(...ranked.map(b => b.nearby_competitors), 1);
  chart.innerHTML = ranked.slice(0, 12).map(b => {
    const compPct = (b.nearby_competitors / maxComp * 100).toFixed(0);
    const complPct = (b.complementary_score * 100).toFixed(0);
    const score = b.opportunity_score;
    const scoreColor = score >= 80 ? 'text-emerald-400' : score >= 60 ? 'text-yellow-400' : 'text-red-400';
    return `
      <div class="p-2 rounded border border-border-dark bg-surface-dark">
        <div class="flex justify-between text-xs mb-1.5">
          <span class="text-white font-medium truncate flex-1 mr-2">${b.business_type}</span>
          <span class="font-black ${scoreColor} shrink-0">${score.toFixed(1)}</span>
        </div>
        <div class="space-y-1.5">
          <div>
            <div class="flex justify-between text-xs mb-0.5"><span class="text-slate-500">Competidores</span><span class="text-rose-400 font-bold">${b.nearby_competitors}</span></div>
            <div class="h-1.5 bg-slate-800 rounded-full"><div class="h-full bg-rose-500 rounded-full" style="width:${compPct}%"></div></div>
          </div>
          <div>
            <div class="flex justify-between text-xs mb-0.5"><span class="text-slate-500">Complementarios</span><span class="text-emerald-400 font-bold">${b.nearby_complementary}</span></div>
            <div class="h-1.5 bg-slate-800 rounded-full"><div class="h-full bg-emerald-500 rounded-full" style="width:${complPct}%"></div></div>
          </div>
        </div>
      </div>`;
  }).join('');

  const components = document.getElementById('bizScoreComponents');
  components.innerHTML = ranked.slice(0, 8).map(b => {
    const iscPct = ((1 - b.isc) * 100).toFixed(0);
    const iadPct = (b.iad * 100).toFixed(0);
    const incPct = (b.income_fit * 100).toFixed(0);
    return `
      <div class="p-2 rounded border border-border-dark bg-surface-dark">
        <p class="text-xs font-bold text-white truncate mb-1.5">${b.business_type}</p>
        <div class="grid grid-cols-3 gap-1 text-xs">
          <div class="text-center p-1.5 rounded bg-slate-800"><div class="text-primary font-black text-sm">${iscPct}%</div><div class="text-slate-500">Baja comp.</div></div>
          <div class="text-center p-1.5 rounded bg-slate-800"><div class="text-emerald-400 font-black text-sm">${iadPct}%</div><div class="text-slate-500">Afinidad</div></div>
          <div class="text-center p-1.5 rounded bg-slate-800"><div class="text-amber-400 font-black text-sm">${incPct}%</div><div class="text-slate-500">Ingreso</div></div>
        </div>
      </div>`;
  }).join('');
}

function renderBizZone(zi, sectorDist) {
  const stats = document.getElementById('bizZoneStats');
  stats.innerHTML = [
    { label: 'Negocios en la zona', value: zi.total_businesses.toLocaleString(), icon: 'store' },
    { label: 'Empleados promedio', value: zi.avg_employees.toFixed(1), icon: 'person' },
    { label: 'Actividad económica', value: (zi.economic_activity_score * 100).toFixed(0) + '%', icon: 'trending_up' },
    { label: 'Diversidad comercial', value: zi.business_diversity_index.toFixed(2), icon: 'category' },
    { label: 'Código postal', value: zi.cod_postal, icon: 'mail' },
  ].map(s => `
    <div class="flex items-center justify-between p-2 rounded border border-border-dark bg-surface-dark">
      <div class="flex items-center gap-2">
        <span class="material-symbols-outlined text-primary" style="font-size:16px">${s.icon}</span>
        <span class="text-xs text-slate-300">${s.label}</span>
      </div>
      <span class="text-xs font-bold text-white">${s.value}</span>
    </div>`).join('');

  const sectorDiv = document.getElementById('bizSectorDist');
  const entries = Object.entries(sectorDist || {}).sort((a, b) => b[1] - a[1]);
  const maxSec = entries.length > 0 ? entries[0][1] : 1;
  const sColors = ['bg-primary','bg-emerald-500','bg-purple-500','bg-rose-500','bg-amber-500','bg-cyan-500','bg-indigo-500','bg-orange-500'];
  sectorDiv.innerHTML = entries.slice(0, 8).map(([name, count], i) => `
    <div>
      <div class="flex justify-between text-xs mb-1"><span class="text-slate-300 truncate">${name}</span><span class="text-slate-400">${count}</span></div>
      <div class="h-1.5 bg-slate-800 rounded-full"><div class="h-full ${sColors[i % sColors.length]} rounded-full" style="width:${(count / maxSec * 100).toFixed(0)}%"></div></div>
    </div>`).join('');

  const actsDiv = document.getElementById('bizExistingActivities');
  actsDiv.innerHTML = Object.entries(zi.existing_activities || {}).slice(0, 10).map(([name, count]) => `
    <div class="flex justify-between items-center">
      <span class="text-xs text-slate-300 truncate flex-1 mr-2">${name}</span>
      <span class="text-xs font-bold text-primary">${count}</span>
    </div>`).join('');
}

function populateBizAgentForm(ranked) {
  const sel = document.getElementById('bizAgentType');
  sel.innerHTML = '';
  ranked.slice(0, 10).forEach((biz, i) => {
    const opt = document.createElement('option');
    opt.value = biz.business_type;
    opt.textContent = `${i + 1}. ${biz.business_type} (${biz.opportunity_score.toFixed(1)})`;
    sel.appendChild(opt);
  });
}

async function runBizAgent() {
  const biz = document.getElementById('bizAgentType').value;
  const zi = state.bizResults && state.bizResults.zone_info;
  if (!biz || !zi) return;

  const section = document.getElementById('bizAgentSection');
  const brief   = document.getElementById('bizAgentBrief');
  const thinking = document.getElementById('bizAgentThinking');
  section.classList.remove('hidden');

  if (BIZ_AGENT_CACHE[biz]) {
    thinking.classList.add('hidden');
    brief.innerHTML = BIZ_AGENT_CACHE[biz];
    return;
  }

  brief.innerHTML = '';
  await streamAgent({
    zone_name: zi.colonia,
    municipio: zi.muni,
    sector_label: biz,
    business_type: biz,
    btn: document.getElementById('bizAgentRunBtn'),
    thinking,
    thinkingText: document.getElementById('bizAgentThinkingText'),
    brief,
  });

  BIZ_AGENT_CACHE[biz] = brief.innerHTML;
}

