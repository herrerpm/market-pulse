// ---- Caches ----
const AGENT_CACHE = {};
const ZONE_DATA_CACHE = {};

function switchRightPanel(view) {
  const isMap = view === 'map';
  document.getElementById('rightPanelMap').classList.toggle('hidden', !isMap);
  document.getElementById('rightPanelResumen').classList.toggle('hidden', isMap);
  document.getElementById('agentZoneInfo').classList.toggle('hidden', isMap);
  const btnMap = document.getElementById('btnViewMap');
  const btnRes = document.getElementById('btnViewResumen');
  btnMap.className = `px-3 py-1.5 rounded-lg text-xs font-bold transition-colors ${isMap ? 'text-primary bg-primary/10' : 'text-slate-400 hover:text-slate-200'}`;
  btnRes.className = `px-3 py-1.5 rounded-lg text-xs font-bold transition-colors ${!isMap ? 'text-primary bg-primary/10' : 'text-slate-400 hover:text-slate-200'}`;
  if (isMap) setTimeout(() => mainMap && mainMap.invalidateSize(), 100);
}
let currentAgentZone = null;

// ---- Analysis launch (Mode A) ----
async function launchAnalysis() {
  showScreen('loading');
  const total = state.wIsc + state.wIad + state.wInc || 1;
  const body = {
    business_type: state.businessType === '__ai_custom__' ? 'Negocio Personalizado' : state.businessType,
    municipalities: state.municipalities,
    w_isc: state.wIsc / total,
    w_iad: state.wIad / total,
    w_income: state.wInc / total,
    top_n: 30,
  };
  if (state.businessType === '__ai_custom__') {
    body.custom_keywords = state.customKeywords || [];
    body.custom_scian = state.customScian && state.customScian.length > 0 ? state.customScian : null;
  }
  try {
    const res = await fetch('/api/analyze', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    state.results = await res.json();
    if (state.results.error) throw new Error(state.results.error);
    showScreen('dashboard');
    await new Promise(resolve => setTimeout(resolve, 50));
    updateNavState();
    renderDashboard();
  } catch (e) {
    alert('Error al analizar: ' + e.message);
    showScreen('wizard');
  }
}

// ---- Dashboard rendering ----
function renderDashboard() {
  const r = state.results;

  document.getElementById('kpiBusinesses').textContent = r.total_businesses.toLocaleString();
  document.getElementById('kpiCompetitors').textContent = r.total_competitors.toLocaleString();
  document.getElementById('kpiAvgScore').textContent = r.avg_score.toFixed(1);
  document.getElementById('kpiZones').textContent = r.total_zones.toLocaleString();
  document.getElementById('kpiType').textContent = getBusinessLabel();

  document.getElementById('agentCurrentZone').textContent = '—';
  document.getElementById('dashZoneKpis').innerHTML = '';
  document.getElementById('dashZoneSectors').innerHTML = '';
  document.getElementById('dashZoneActivities').innerHTML = '';
  document.getElementById('dashAgentSection').classList.add('hidden');
  document.getElementById('dashAgentBrief').innerHTML = '';
  currentAgentZone = null;
  switchRightPanel('map');

  renderMap(r);
  renderRanking(r.ranked_zones);
}

function renderMap(r) {
  if (mainMap) mainMap.remove();

  const targetBounds = r.heatmap && r.heatmap.length > 0
    ? L.latLngBounds(r.heatmap.map(p => [p[0], p[1]]))
    : null;

  mainMap = L.map('map', { zoomControl: true }).setView([20.6736, -103.3444], 12);
  L.tileLayer('https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png', {
    attribution: '&copy; CARTO',
    maxZoom: 18,
  }).addTo(mainMap);

  if (targetBounds) mainMap.fitBounds(targetBounds, { padding: [30, 30], maxZoom: 14 });

  if (r.heatmap && r.heatmap.length > 0) {
    const heatData = r.heatmap.map(p => [p[0], p[1], p[2] / 100]);
    L.heatLayer(heatData, { radius: 22, blur: 25, maxZoom: 15, gradient: { 0.2: '#3b82f6', 0.4: '#06b6d4', 0.6: '#22c55e', 0.8: '#eab308', 1.0: '#ef4444' } }).addTo(mainMap);
  }

  r.ranked_zones.forEach((z, i) => {
    const color = z.opportunity_score >= 80 ? '#22c55e' : z.opportunity_score >= 60 ? '#eab308' : '#ef4444';
    const marker = L.circleMarker([z.lat_center, z.lon_center], {
      radius: i < 5 ? 9 : 6, color, fillColor: color, fillOpacity: 0.8, weight: 2,
    }).addTo(mainMap);
    marker.bindPopup(`
      <div style="font-family:Inter;font-size:12px;min-width:160px">
        <strong>${z.colonia}</strong><br/>
        <span style="color:#888">${z.muni} · CP ${z.cod_postal}</span><br/>
        <span style="color:${color};font-weight:700">Score: ${z.opportunity_score.toFixed(1)}</span><br/>
        Competidores: ${z.n_competitors} · Negocios: ${z.total_businesses}
      </div>
    `, { closeButton: false });
    marker.on('mouseover', () => marker.openPopup());
    marker.on('mouseout', () => marker.closePopup());
  });

  r.competitors.forEach(c => {
    L.circleMarker([c[0], c[1]], {
      radius: 2.5, color: '#38bdf8', fillColor: '#38bdf8', fillOpacity: 0.35, weight: 0,
    }).addTo(mainMap).bindPopup(`<div style="font-family:Inter;font-size:11px"><strong>${c[2]}</strong><br/><span style="color:#888">${c[3]}</span></div>`);
  });

  setTimeout(() => {
    mainMap.invalidateSize();
    if (targetBounds) mainMap.fitBounds(targetBounds, { padding: [30, 30], maxZoom: 14 });
  }, 300);
}

function renderRanking(zones) {
  const list = document.getElementById('rankingList');
  list.innerHTML = '';
  const top5 = zones.slice(0, 5);

  top5.forEach((z, i) => {
    const score = z.opportunity_score;
    const color = score >= 80 ? 'text-emerald-400' : score >= 60 ? 'text-yellow-400' : 'text-red-400';
    const bgColor = score >= 80 ? 'bg-emerald-500' : score >= 60 ? 'bg-yellow-500' : 'bg-red-500';
    const div = document.createElement('div');
    div.className = 'rank-row flex items-center gap-3 p-3 rounded-lg border border-border-dark cursor-pointer transition-colors hover:border-primary/30 mb-2';
    div.innerHTML = `
      <div class="size-7 rounded-lg ${bgColor}/10 flex items-center justify-center shrink-0">
        <span class="text-xs font-black ${color}">${i + 1}</span>
      </div>
      <div class="flex-1 min-w-0">
        <p class="text-sm font-bold text-white truncate">${z.colonia}</p>
        <p class="text-xs text-slate-500 truncate">${z.muni}</p>
      </div>
      <div class="flex items-center gap-2 shrink-0">
        <p class="text-sm font-black ${color}">${score.toFixed(1)}</p>
        <button class="text-slate-500 hover:text-primary transition-colors p-0.5" title="Ver detalle">
          <span class="material-symbols-outlined" style="font-size:14px">open_in_new</span>
        </button>
      </div>
    `;
    div.addEventListener('click', (e) => {
      if (e.target.closest('button')) return;
      selectRankCard(div, z);
    });
    div.querySelector('button').addEventListener('click', (e) => {
      e.stopPropagation();
      openZoneDetail(z);
    });
    list.appendChild(div);
  });

  if (top5[0]) {
    const firstCard = list.querySelector('.rank-row');
    if (firstCard) firstCard.classList.add('border-primary/40', 'bg-primary/8');
    loadZoneResumen(top5[0]);
  }
}

function selectRankCard(cardEl, zone) {
  document.querySelectorAll('.rank-row').forEach(c => {
    c.classList.remove('border-primary/40', 'bg-primary/8');
  });
  cardEl.classList.add('border-primary/40', 'bg-primary/8');
  loadZoneResumen(zone);
}

async function loadZoneResumen(zone) {
  currentAgentZone = zone;
  document.getElementById('agentCurrentZone').textContent = zone.colonia;
  switchRightPanel('resumen');

  document.getElementById('dashAgentSection').classList.add('hidden');
  document.getElementById('dashAgentBrief').innerHTML = '';
  document.getElementById('dashAgentThinking').classList.add('hidden');
  document.getElementById('dashAgentThinkingText').textContent = '';
  document.getElementById('dashZoneKpis').innerHTML = [
    { label: 'Score', value: zone.opportunity_score.toFixed(1), icon: 'trending_up', color: 'primary' },
    { label: 'Competidores', value: zone.n_competitors, icon: 'groups', color: 'rose-500' },
  ].map(k => `
    <div class="border border-border-dark rounded-xl p-4 bg-surface-dark">
      <div class="flex items-center gap-2 mb-2">
        <span class="material-symbols-outlined text-${k.color}" style="font-size:18px">${k.icon}</span>
        <span class="text-xs text-slate-500 uppercase tracking-wider">${k.label}</span>
      </div>
      <p class="text-2xl font-black text-white">${k.value}</p>
    </div>
  `).join('');

  if (ZONE_DATA_CACHE[zone.colonia]) {
    renderZoneResumenData(ZONE_DATA_CACHE[zone.colonia]);
    return;
  }

  document.getElementById('dashZoneSectors').innerHTML = '<p class="text-xs text-slate-500">Cargando...</p>';
  document.getElementById('dashZoneActivities').innerHTML = '';

  try {
    const res = await fetch('/api/zone/' + encodeURIComponent(zone.colonia));
    const data = await res.json();
    ZONE_DATA_CACHE[zone.colonia] = data;
    renderZoneResumenData(data);
  } catch(e) {
    document.getElementById('dashZoneSectors').innerHTML = '<p class="text-xs text-rose-400">Error al cargar datos</p>';
  }
}

function renderZoneResumenData(data) {
  const sectorData = [
    { name: 'Comercio', val: data.n_retail, color: 'bg-emerald-500' },
    { name: 'Alimentos', val: data.n_food, color: 'bg-primary' },
    { name: 'Servicios', val: data.n_services, color: 'bg-purple-500' },
    { name: 'Salud', val: data.n_health, color: 'bg-rose-500' },
    { name: 'Educacion', val: data.n_education, color: 'bg-amber-500' },
    { name: 'Entretenimiento', val: data.n_entertainment, color: 'bg-cyan-500' },
    { name: 'Financiero', val: data.n_finance, color: 'bg-indigo-500' },
  ];
  const maxSec = Math.max(...sectorData.map(s => s.val), 1);
  document.getElementById('dashZoneSectors').innerHTML = sectorData.map(s => `
    <div>
      <div class="flex justify-between text-xs mb-1">
        <span class="text-slate-300">${s.name}</span>
        <span class="text-slate-400">${s.val}</span>
      </div>
      <div class="h-1.5 bg-slate-800 rounded-full">
        <div class="h-full ${s.color} rounded-full" style="width:${(s.val/maxSec*100).toFixed(0)}%"></div>
      </div>
    </div>
  `).join('');

  document.getElementById('dashZoneActivities').innerHTML = Object.entries(data.top_activities).slice(0, 8).map(([name, count]) => `
    <div class="flex justify-between items-center">
      <span class="text-xs text-slate-300 truncate flex-1 mr-2">${name}</span>
      <span class="text-xs font-bold text-primary">${count}</span>
    </div>
  `).join('');
}

function openCurrentZoneDetail() {
  if (currentAgentZone) openZoneDetail(currentAgentZone);
}

function downloadDashBriefPDF() {
  const brief = document.getElementById('dashAgentBrief');
  if (!brief.innerHTML.trim()) return;
  const zoneName = document.getElementById('agentCurrentZone').textContent;
  const wrapper = document.createElement('div');
  wrapper.style.cssText = 'font-family:Inter,sans-serif;padding:24px;background:#fff;color:#111;max-width:700px';
  wrapper.innerHTML = `
    <div style="margin-bottom:16px;padding-bottom:12px;border-bottom:2px solid #135bec">
      <div style="font-size:11px;color:#135bec;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;margin-bottom:4px">MarketPulse — Investigación de zona</div>
      <h1 style="font-size:22px;font-weight:900;margin:0">${zoneName}</h1>
    </div>
    ${brief.innerHTML}
  `;
  wrapper.querySelectorAll('[class]').forEach(el => { el.style.background = '#f8f9fa'; el.style.color = '#111'; el.style.borderColor = '#e2e8f0'; });
  wrapper.querySelectorAll('a').forEach(el => { el.style.color = '#135bec'; });
  wrapper.querySelectorAll('strong').forEach(el => { el.style.color = '#111'; });
  html2pdf().set({
    margin: [12, 12],
    filename: `MarketPulse - ${zoneName}.pdf`,
    html2canvas: { scale: 2, useCORS: true },
    jsPDF: { unit: 'mm', format: 'a4', orientation: 'portrait' },
    pagebreak: { mode: ['avoid-all', 'css', 'legacy'] },
  }).from(wrapper).save();
}

async function investigarDesdeResumen() {
  if (!currentAgentZone) return;
  const zone = currentAgentZone;
  const section = document.getElementById('dashAgentSection');
  const brief = document.getElementById('dashAgentBrief');
  const thinking = document.getElementById('dashAgentThinking');
  const thinkingText = document.getElementById('dashAgentThinkingText');
  const btn = document.querySelector('[onclick="investigarDesdeResumen()"]');

  section.classList.remove('hidden');

  if (AGENT_CACHE[zone.colonia]) {
    thinking.classList.add('hidden');
    brief.innerHTML = AGENT_CACHE[zone.colonia];
    return;
  }

  await streamAgent({
    zone_name: zone.colonia, municipio: zone.muni,
    sector_label: getBusinessLabel() || 'negocio local',
    business_type: getBusinessLabel(),
    btn, thinking, thinkingText, brief,
  });

  AGENT_CACHE[zone.colonia] = brief.innerHTML;
}

function downloadBriefPDF() {
  const brief = document.getElementById('zoneAgentBrief');
  const zoneName = document.getElementById('zoneTitle').textContent;
  const zoneSub = document.getElementById('zoneSubtitle').textContent;

  const wrapper = document.createElement('div');
  wrapper.style.cssText = 'font-family:Inter,sans-serif;padding:24px;background:#fff;color:#111;max-width:700px';
  wrapper.innerHTML = `
    <div style="margin-bottom:16px;padding-bottom:12px;border-bottom:2px solid #135bec">
      <div style="font-size:11px;color:#135bec;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;margin-bottom:4px">MarketPulse — Resumen de zona</div>
      <h1 style="font-size:22px;font-weight:900;margin:0">${zoneName}</h1>
      <p style="font-size:12px;color:#666;margin:2px 0 0">${zoneSub}</p>
    </div>
    ${brief.innerHTML}
  `;

  wrapper.querySelectorAll('[class]').forEach(el => {
    el.style.background = '#f8f9fa';
    el.style.color = '#111';
    el.style.borderColor = '#e2e8f0';
  });
  wrapper.querySelectorAll('a').forEach(el => { el.style.color = '#135bec'; });
  wrapper.querySelectorAll('strong').forEach(el => { el.style.color = '#111'; });

  html2pdf().set({
    margin: [12, 12],
    filename: `MarketPulse - ${zoneName}.pdf`,
    html2canvas: { scale: 2, useCORS: true },
    jsPDF: { unit: 'mm', format: 'a4', orientation: 'portrait' },
    pagebreak: { mode: ['avoid-all', 'css', 'legacy'] },
  }).from(wrapper).save();
}

// ---- Agent helpers ----
function getBusinessLabel() {
  return state.businessType === '__ai_custom__' ? state.customLabel : state.businessType;
}

async function runAgentForZone() {
  const zoneTitle = document.getElementById('zoneTitle').textContent;
  const zoneSub = document.getElementById('zoneSubtitle').textContent;
  const muni = (zoneSub.split('·')[0] || '').trim() || 'Guadalajara';
  const sector = getBusinessLabel() || 'negocio local';
  const btype = getBusinessLabel();
  const panel = document.getElementById('zoneAgentPanel');
  panel.classList.remove('hidden');
  const thinking = document.getElementById('zoneAgentThinking');
  const thinkingText = document.getElementById('zoneAgentThinkingText');
  const brief = document.getElementById('zoneAgentBrief');
  const btn = document.getElementById('zoneAgentBtn');
  await streamAgent({
    zone_name: zoneTitle, municipio: muni, sector_label: sector, business_type: btype,
    btn, thinking, thinkingText, brief,
  });
}

// ---- Zone detail ----
async function openZoneDetail(zone) {
  showScreen('zone');
  document.getElementById('zoneTitle').textContent = zone.colonia;
  document.getElementById('zoneSubtitle').textContent = `${zone.muni} · C.P. ${zone.cod_postal}`;

  document.getElementById('zoneAgentPanel').classList.add('hidden');
  document.getElementById('zoneAgentBrief').innerHTML = '';
  document.getElementById('zoneAgentThinkingText').textContent = '';
  document.getElementById('zoneAgentThinking').classList.add('hidden');

  const score = zone.opportunity_score;
  const badge = document.getElementById('zoneBadge');
  if (score >= 80) { badge.textContent = 'Alta Oportunidad'; badge.className = 'px-4 py-2 rounded-full text-sm font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20'; }
  else if (score >= 60) { badge.textContent = 'Oportunidad Media'; badge.className = 'px-4 py-2 rounded-full text-sm font-bold bg-yellow-500/10 text-yellow-400 border border-yellow-500/20'; }
  else { badge.textContent = 'Baja Oportunidad'; badge.className = 'px-4 py-2 rounded-full text-sm font-bold bg-red-500/10 text-red-400 border border-red-500/20'; }

  const kpis = document.getElementById('zoneKpis');
  kpis.innerHTML = [
    { label: 'Score', value: score.toFixed(1), icon: 'trending_up', color: 'primary' },
    { label: 'Competidores', value: zone.n_competitors, icon: 'groups', color: 'rose-500' },
  ].map(k => `
    <div class="border border-border-dark rounded-xl p-4 bg-surface-dark">
      <div class="flex items-center gap-2 mb-2">
        <span class="material-symbols-outlined text-${k.color}" style="font-size:18px">${k.icon}</span>
        <span class="text-xs text-slate-500 uppercase tracking-wider">${k.label}</span>
      </div>
      <p class="text-2xl font-black text-white">${k.value}</p>
    </div>
  `).join('');

  try {
    const res = await fetch('/api/zone/' + encodeURIComponent(zone.colonia));
    const data = await res.json();

    const sectors = document.getElementById('zoneSectors');
    const sectorData = [
      { name: 'Comercio', val: data.n_retail, color: 'bg-emerald-500' },
      { name: 'Alimentos', val: data.n_food, color: 'bg-primary' },
      { name: 'Servicios', val: data.n_services, color: 'bg-purple-500' },
      { name: 'Salud', val: data.n_health, color: 'bg-rose-500' },
      { name: 'Educacion', val: data.n_education, color: 'bg-amber-500' },
      { name: 'Entretenimiento', val: data.n_entertainment, color: 'bg-cyan-500' },
      { name: 'Financiero', val: data.n_finance, color: 'bg-indigo-500' },
    ];
    const maxSec = Math.max(...sectorData.map(s => s.val), 1);
    sectors.innerHTML = sectorData.map(s => `
      <div>
        <div class="flex justify-between text-xs mb-1">
          <span class="text-slate-300">${s.name}</span>
          <span class="text-slate-400">${s.val}</span>
        </div>
        <div class="h-1.5 bg-slate-800 rounded-full"><div class="h-full ${s.color} rounded-full" style="width:${(s.val / maxSec * 100).toFixed(0)}%"></div></div>
      </div>
    `).join('');

    const acts = document.getElementById('zoneActivities');
    const actEntries = Object.entries(data.top_activities).slice(0, 8);
    acts.innerHTML = actEntries.map(([name, count]) => `
      <div class="flex justify-between items-center">
        <span class="text-xs text-slate-300 truncate flex-1 mr-2">${name}</span>
        <span class="text-xs font-bold text-primary">${count}</span>
      </div>
    `).join('');

    if (zoneDetailMap) zoneDetailMap.remove();
    zoneDetailMap = L.map('zoneMap').setView([data.lat, data.lon], 15);
    L.tileLayer('https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png', { maxZoom: 18 }).addTo(zoneDetailMap);
    L.circleMarker([data.lat, data.lon], { radius: 12, color: '#135bec', fillColor: '#135bec', fillOpacity: 0.3, weight: 3 }).addTo(zoneDetailMap);
    setTimeout(() => zoneDetailMap.invalidateSize(), 200);
  } catch (e) {
    console.error('Zone detail error:', e);
  }
}
