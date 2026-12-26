// ---- Shared SSE streaming helper ----
async function _streamFromEndpoint(endpoint, payload, { btn, thinking, thinkingText, brief }) {
  if (btn) { btn.disabled = true; }
  thinking.classList.remove('hidden');
  thinkingText.textContent = '';
  brief.innerHTML = '';

  let accumulated = '';
  let grounding = [];
  let extractedData = null;

  try {
    const resp = await fetch(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!resp.ok || !resp.body) throw new Error('Sin respuesta del agente (' + resp.status + ')');

    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop();
      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        let evt; try { evt = JSON.parse(line.slice(6)); } catch { continue; }
        if (evt.type === 'text') {
          accumulated += evt.text;
          thinkingText.textContent = accumulated;
          thinkingText.scrollTop = thinkingText.scrollHeight;
        } else if (evt.type === 'grounding') {
          grounding = evt.sources || [];
        } else if (evt.type === 'extracting') {
          thinkingText.textContent += '\n\n⟳ Estructurando resultados...';
          thinkingText.scrollTop = thinkingText.scrollHeight;
        } else if (evt.type === 'extracted') {
          extractedData = evt.data;
        } else if (evt.type === 'error') {
          thinking.classList.add('hidden');
          brief.innerHTML = _errorCard(evt.error);
        } else if (evt.type === 'done') {
          thinking.classList.add('hidden');
          renderAgentBrief(brief, extractedData || accumulated, grounding);
        }
      }
    }
  } catch (e) {
    thinking.classList.add('hidden');
    brief.innerHTML = _errorCard(e.message);
  } finally {
    if (btn) { btn.disabled = false; }
  }
}

// ---- Quick brief (dashboard) — non-streaming POST ----
async function fetchQuickBrief({ zone_name, municipio, sector_label, business_type, btn, brief }) {
  if (btn) btn.disabled = true;
  brief.innerHTML = `
    <div class="flex items-center gap-2 p-3 text-xs text-slate-400">
      <span class="spinner"></span> Investigando mercado…
    </div>`;

  try {
    const resp = await fetch('/api/quick-brief', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ zone_name, municipio, sector_label, business_type }),
    });
    const data = await resp.json();
    if (data.error) throw new Error(data.error);
    renderAgentBrief(brief, data, data.sources || []);
  } catch (e) {
    brief.innerHTML = _errorCard(e.message);
  } finally {
    if (btn) btn.disabled = false;
  }
}

// ---- Full research stream (zone detail) ----
async function streamQuickBrief({ zone_name, municipio, sector_label, business_type, btn, thinking, thinkingText, brief }) {
  await _streamFromEndpoint('/api/quick-brief-stream',
    { zone_name, municipio, sector_label, business_type },
    { btn, thinking, thinkingText, brief }
  );
}

// ---- Full research (zone detail) ----
async function streamAgent({ zone_name, municipio, sector_label, business_type, btn, thinking, thinkingText, brief }) {
  await _streamFromEndpoint('/api/research-stream',
    { zone_name, municipio, sector_label, business_type },
    { btn, thinking, thinkingText, brief }
  );
}

// ---- Rendering ----
function renderAgentBrief(container, rawTextOrParsed, groundingSources) {
  const parsed = (rawTextOrParsed && typeof rawTextOrParsed === 'object')
    ? rawTextOrParsed
    : _parseJson(rawTextOrParsed);

  if (!parsed || !parsed.summary) {
    const fallback = typeof rawTextOrParsed === 'string' ? rawTextOrParsed : JSON.stringify(rawTextOrParsed, null, 2);
    const html = (typeof marked !== 'undefined')
      ? marked.parse(fallback)
      : fallback.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/\n/g,'<br>');
    container.innerHTML = `
      <div class="prose-zone p-4 rounded-lg border border-border-dark bg-surface-dark text-xs text-slate-300 leading-relaxed">
        ${html}
      </div>
      ${_sourcesBlock(groundingSources)}`;
    return;
  }

  const sources = (parsed.sources && parsed.sources.length) ? parsed.sources : groundingSources;
  const confidence = parsed.confidence;
  const confColor = confidence === 'alta' ? 'text-emerald-400' : confidence === 'baja' ? 'text-rose-400' : 'text-yellow-400';

  container.innerHTML = `
    ${_summaryCard(parsed.summary, confidence, confColor)}
    ${_listSection('Oportunidades', parsed.opportunities, 'emerald-400', 'trending_up')}
    ${_listSection('Riesgos', parsed.risks, 'rose-400', 'warning')}
    ${parsed.trends && parsed.trends.length ? _listSection('Tendencias', parsed.trends, 'blue-400', 'insights') : ''}
    ${parsed.key_competitors && parsed.key_competitors.length ? _competitorsCard(parsed.key_competitors) : ''}
    ${_metricsRow(parsed)}
    ${parsed.regulations && parsed.regulations.length ? _listSection('Regulación', parsed.regulations, 'amber-400', 'gavel') : ''}
    ${parsed.recommended_actions && parsed.recommended_actions.length ? _listSection('Próximos pasos', parsed.recommended_actions, 'primary', 'checklist') : ''}
    ${_sourcesBlock(sources)}
  `;
}

function _summaryCard(summary, confidence, confColor) {
  return `
    <div class="p-3 rounded-lg border border-border-dark bg-surface-dark mb-2">
      <div class="flex items-center justify-between mb-2">
        <span class="text-[10px] font-bold text-slate-400 uppercase tracking-wider">Resumen</span>
        ${confidence ? `<span class="text-[10px] font-bold ${confColor} uppercase">${confidence} confianza</span>` : ''}
      </div>
      <p class="text-xs text-slate-200 leading-relaxed">${_md(summary)}</p>
    </div>`;
}

function _listSection(title, items, colorClass, icon) {
  if (!items || !items.length) return '';
  return `
    <div class="p-3 rounded-lg border border-border-dark bg-surface-dark mb-2">
      <div class="flex items-center gap-1.5 mb-2">
        <span class="material-symbols-outlined text-${colorClass}" style="font-size:14px">${icon}</span>
        <span class="text-[10px] font-bold text-slate-400 uppercase tracking-wider">${title}</span>
      </div>
      <ul class="space-y-1.5">
        ${items.map(x => `
          <li class="flex items-start gap-2">
            <span class="text-${colorClass} mt-0.5 shrink-0" style="font-size:10px">●</span>
            <span class="text-xs text-slate-300 leading-relaxed">${_md(x)}</span>
          </li>`).join('')}
      </ul>
    </div>`;
}

function _competitorsCard(competitors) {
  return `
    <div class="p-3 rounded-lg border border-border-dark bg-surface-dark mb-2">
      <div class="flex items-center gap-1.5 mb-2">
        <span class="material-symbols-outlined text-slate-400" style="font-size:14px">groups</span>
        <span class="text-[10px] font-bold text-slate-400 uppercase tracking-wider">Competidores clave</span>
      </div>
      <div class="space-y-2">
        ${competitors.map(c => `
          <div class="flex items-start gap-2">
            <span class="material-symbols-outlined text-slate-500 shrink-0" style="font-size:12px">storefront</span>
            <div class="min-w-0">
              <span class="text-xs font-bold text-white">${_esc(c.name || '')}</span>
              ${c.type ? `<span class="ml-1.5 text-[10px] text-primary bg-primary/10 px-1.5 py-0.5 rounded">${_esc(c.type)}</span>` : ''}
              ${c.note ? `<p class="text-[11px] text-slate-400 mt-0.5">${_md(c.note)}</p>` : ''}
            </div>
          </div>`).join('')}
      </div>
    </div>`;
}

function _metricsRow(parsed) {
  const metrics = [
    { label: 'Ticket promedio', value: parsed.avg_ticket_mxn, icon: 'payments' },
    { label: 'Inversión inicial', value: parsed.investment_range_mxn, icon: 'savings' },
    { label: 'Ingreso mensual', value: parsed.monthly_revenue_potential_mxn, icon: 'trending_up' },
    { label: 'Payback', value: parsed.payback_months, icon: 'schedule' },
  ].filter(m => m.value);
  if (!metrics.length) return '';
  return `
    <div class="grid grid-cols-2 gap-2 mb-2">
      ${metrics.map(m => `
        <div class="p-2.5 rounded-lg border border-border-dark bg-surface-dark">
          <div class="flex items-center gap-1 mb-1">
            <span class="material-symbols-outlined text-primary" style="font-size:12px">${m.icon}</span>
            <span class="text-[9px] text-slate-500 uppercase tracking-wider">${m.label}</span>
          </div>
          <p class="text-xs font-bold text-white">${_esc(m.value)}</p>
        </div>`).join('')}
    </div>`;
}

function _sourcesBlock(sources) {
  if (!sources || !sources.length) return '';
  return `
    <div class="p-3 rounded-lg border border-border-dark bg-surface-dark mb-2">
      <div class="flex items-center gap-1.5 mb-2">
        <span class="material-symbols-outlined text-slate-400" style="font-size:14px">link</span>
        <span class="text-[10px] font-bold text-slate-400 uppercase tracking-wider">Fuentes</span>
      </div>
      <ul class="space-y-1">
        ${sources.map(s => `
          <li class="text-[11px] flex items-start gap-1.5">
            <span class="text-slate-600 mt-0.5 shrink-0">›</span>
            <a href="${_esc(s.url)}" target="_blank" rel="noopener" class="text-primary hover:underline leading-relaxed">${_esc(s.title || s.url)}</a>
            ${s.date ? `<span class="text-slate-600 shrink-0">· ${_esc(s.date)}</span>` : ''}
          </li>`).join('')}
      </ul>
    </div>`;
}

function _errorCard(msg) {
  return `<div class="p-3 rounded-lg border border-rose-500/30 bg-rose-500/10">
    <p class="text-xs text-rose-400">${_esc(msg)}</p>
  </div>`;
}

// ---- Utilities ----
function _esc(str) {
  return String(str || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function _md(str) {
  return _esc(str)
    .replace(/\*\*(.+?)\*\*/g, '<strong class="text-white">$1</strong>')
    .replace(/\*(.+?)\*/g, '<em>$1</em>');
}

function _parseJson(raw) {
  try {
    const s = raw.trim();
    const start = s.indexOf('{');
    const end = s.lastIndexOf('}');
    if (start === -1 || end <= start) return null;
    return JSON.parse(s.slice(start, end + 1));
  } catch {
    return null;
  }
}
