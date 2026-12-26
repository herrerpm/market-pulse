// ---- AI Semantic Search ----
async function runAiSearch() {
  const q = document.getElementById('aiSearch').value.trim();
  if (!q) return;
  const box = document.getElementById('aiSearchResults');
  box.classList.remove('hidden');
  box.innerHTML = '<div class="text-xs text-slate-400 flex items-center gap-2"><span class="spinner"></span> Buscando en ~225,000 negocios...</div>';

  try {
    const res = await fetch('/api/semantic-search', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query: q, top_k: 80 }),
    });
    const data = await res.json();
    if (data.error) { box.innerHTML = `<div class="text-xs text-red-400">${data.error}</div>`; return; }
    if (!data.results || data.results.length === 0) {
      box.innerHTML = '<div class="text-xs text-amber-400">Sin resultados. Prueba con otras palabras.</div>';
      return;
    }

    // Aggregate by SCIAN code
    const byScian = {};
    data.results.forEach(r => {
      const c = String(r.codigo_act || '').trim();
      if (!c) return;
      if (!byScian[c]) byScian[c] = { scian: c, activity: r.nombre_act || '', count: 0, samples: [] };
      byScian[c].count++;
      if (byScian[c].samples.length < 3 && r.nom_estab) byScian[c].samples.push(r.nom_estab);
    });
    const agg = Object.values(byScian).sort((a,b) => b.count - a.count).slice(0, 8);
    const scianCodes = agg.map(a => a.scian);
    const keywords = q.split(/[,\s]+/).map(k => k.toLowerCase().trim()).filter(k => k.length >= 3);
    lastAiMatch = { query: q, scian: scianCodes, keywords };

    box.innerHTML = `
      <div class="space-y-1.5 mb-3">
        <p class="text-[11px] text-slate-400">Giros similares a "<span class="text-white font-medium">${q}</span>" · ${data.count} negocios encontrados:</p>
        ${agg.map(a => `
          <div class="scian-row flex items-center gap-2 p-2 rounded border border-border-dark bg-surface-darker/60 transition-colors">
            <div class="flex-1 min-w-0">
              <p class="text-xs text-white truncate">${a.activity}</p>
              <p class="text-[10px] text-slate-500 truncate">${a.samples.join(' · ')}</p>
            </div>
            <span class="pill blue">${a.count}</span>
          </div>
        `).join('')}
      </div>
      <button onclick="confirmAiBusiness()" class="w-full px-4 py-2.5 rounded-lg bg-primary hover:bg-primary/90 text-white text-sm font-bold flex items-center justify-center gap-1 transition-colors">
        <span class="material-symbols-outlined" style="font-size:16px">check_circle</span>
        Usar esta búsqueda
      </button>
    `;
  } catch (e) {
    box.innerHTML = `<div class="text-xs text-red-400">${e.message}</div>`;
  }
}

function confirmAiBusiness() {
  if (!lastAiMatch) return;
  state.businessType = '__ai_custom__';
  state.customLabel = lastAiMatch.query;
  state.customScian = lastAiMatch.scian;
  state.customKeywords = lastAiMatch.keywords;
  // Deselect any catalog card
  document.querySelectorAll('.type-card').forEach(c => c.classList.remove('selected'));
  updateNextButton();
  const box = document.getElementById('aiSearchResults');
  box.insertAdjacentHTML('beforeend',
    `<div class="mt-3 p-2 rounded bg-emerald-500/10 border border-emerald-500/30 text-[11px] text-emerald-400 flex items-center gap-1">
      <span class="material-symbols-outlined" style="font-size:14px">check_circle</span>
      Negocio configurado: <strong>${state.customLabel}</strong>. Haz clic en Continuar.
    </div>`);
}
