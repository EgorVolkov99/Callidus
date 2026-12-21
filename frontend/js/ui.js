export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

export function esc(val) {
  return String(val ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

export function fmtDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return d.toLocaleDateString('ru-RU');
}

export function toast(msg, kind = 'ok') {
  const stack = $('#toastStack');
  const el = document.createElement('div');
  el.className = `toast${kind === 'err' ? ' is-err' : (kind === 'warn' ? ' is-warn' : '')}`;
  el.textContent = msg;
  stack.appendChild(el);
  setTimeout(() => el.remove(), 3800);
}

export function openModal({ eyebrow = '', title = '', html = '', onMount = null }) {
  $('#modalEyebrow').textContent = eyebrow;
  $('#modalTitle').textContent = title;
  $('#modalBody').innerHTML = html;
  $('#modalBackdrop').hidden = false;
  if (typeof onMount === 'function') onMount($('#modalBody'));
}

export function closeModal() {
  $('#modalBackdrop').hidden = true;
  $('#modalBody').innerHTML = '';
}

// ============================================================================
// Плавное перетекание активного овала (.seg-glider) + адаптация к масштабу
// ============================================================================
const observedTracks = new WeakSet();

export function syncGlider(trackEl) {
  if (!trackEl) return;
  const glider = trackEl.querySelector(':scope > .seg-glider');
  if (!glider) return;
  const active = trackEl.querySelector(':scope > .is-active');
  if (!active) {
    glider.style.opacity = '0';
    return;
  }
  glider.style.width = `${active.offsetWidth}px`;
  glider.style.transform = `translateX(${active.offsetLeft}px)`;
  glider.style.opacity = '1';

  if (!observedTracks.has(trackEl) && typeof ResizeObserver !== 'undefined') {
    observedTracks.add(trackEl);
    const ro = new ResizeObserver(() => {
      const cur = trackEl.querySelector(':scope > .is-active');
      if (cur && glider) {
        glider.style.width = `${cur.offsetWidth}px`;
        glider.style.transform = `translateX(${cur.offsetLeft}px)`;
      }
    });
    ro.observe(trackEl);
  }
}

export function syncAllGliders(root = document) {
  $$('.seg-track', root).forEach((t) => requestAnimationFrame(() => syncGlider(t)));
}

// ============================================================================
// Универсальная сортировка списков для таблиц
// ============================================================================
export function sortRows(rows, sortState, getters) {
  const { key, dir } = sortState;
  const getter = getters[key];
  if (!getter) return rows;
  const mult = dir === 'asc' ? 1 : -1;
  return [...rows].sort((a, b) => {
    const va = getter(a);
    const vb = getter(b);
    if (typeof va === 'number' && typeof vb === 'number') return (va - vb) * mult;
    return String(va ?? '').localeCompare(String(vb ?? ''), 'ru', { numeric: true, sensitivity: 'base' }) * mult;
  });
}

export function sortTh(label, key, sortState) {
  const active = sortState.key === key;
  const ind = active ? (sortState.dir === 'asc' ? '▲' : '▼') : '';
  return `<th class="sortable" data-sort="${key}">${esc(label)}<span class="sort-ind">${ind}</span></th>`;
}

export function bindSortHeaders(root, sortState, onSort) {
  $$('th[data-sort]', root).forEach((th) => {
    th.addEventListener('click', () => {
      const key = th.dataset.sort;
      if (sortState.key === key) {
        sortState.dir = sortState.dir === 'asc' ? 'desc' : 'asc';
      } else {
        sortState.key = key;
        sortState.dir = 'asc';
      }
      onSort();
    });
  });
}

// ============================================================================
// Форматирование иерархии систем и подсистем для выпадающих списков
// ============================================================================
export function buildSystemOptions(systems, selectedId = null) {
  const byParent = {};
  systems.forEach((s) => {
    const key = s.parent_id ?? 'root';
    (byParent[key] ||= []).push(s);
  });

  const opts = [`<option value="">— Автоопределение по KKS / Общий уровень —</option>`];
  const walk = (parentKey, depth) => {
    (byParent[parentKey] || []).forEach((node) => {
      const pad = depth > 0 ? `${'\u00A0'.repeat(depth * 3)}↳ ` : '';
      const sel = String(selectedId) === String(node.id) ? 'selected' : '';
      opts.push(`<option value="${node.id}" ${sel}>${pad}${esc(node.code)} — ${esc(node.name_rus)}</option>`);
      walk(node.id, depth + 1);
    });
  };
  walk('root', 0);
  return opts.join('');
}

// ============================================================================
// Рендер читаемого предпросмотра документа (РУС | ENG без JSON-разметки)
// ============================================================================
export function renderReadablePreviewHtml(data) {
  const meta = data.metadata || {};
  const comp = data.company || {};
  const unit = data.unit || {};
  const sections = data.sections || [];

  const renderTable = (rows) => {
    if (!rows || !rows.length) return '';
    return `<div class="table-wrap" style="margin:6px 0;"><table class="data-table"><tbody>
      ${rows.map((r) => `<tr>${(Array.isArray(r) ? r : [r]).map((c) => `<td>${esc(c)}</td>`).join('')}</tr>`).join('')}
    </tbody></table></div>`;
  };

  const renderBlock = (b) => {
    const lbl = b.label ? `<div class="micro-tag" style="margin:6px 0 4px;">${esc(b.label)}</div>` : '';
    if (b.kind === 'text_bilingual') {
      return `${lbl}<div class="bi-row">
        <div style="white-space:pre-wrap;">${esc(b.rus || '—')}</div>
        <div class="muted" style="white-space:pre-wrap;">${esc(b.eng || '—')}</div>
      </div>`;
    }
    if (b.kind === 'list_bilingual') {
      const renderList = (arr) => arr.length
        ? `<ul style="margin:0;padding-left:18px;">${arr.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>`
        : '<span class="muted">—</span>';
      return `${lbl}<div class="bi-row"><div>${renderList(b.rus)}</div><div class="muted">${renderList(b.eng)}</div></div>`;
    }
    if (b.kind === 'table_bilingual') {
      return `${lbl}
        ${b.rus?.length ? `<div class="micro-tag" style="color:var(--brand-signal);">РУС</div>${renderTable(b.rus)}` : ''}
        ${b.eng?.length ? `<div class="micro-tag" style="color:var(--viz-1);margin-top:6px;">ENG</div>${renderTable(b.eng)}` : ''}`;
    }
    if (b.kind === 'kv_bilingual') {
      const keys = Array.from(new Set([...Object.keys(b.rus || {}), ...Object.keys(b.eng || {})]));
      return `${lbl}${keys.map((k) => `<div class="bi-row">
        <div><strong>${esc(k)}:</strong> ${esc(typeof b.rus?.[k] === 'object' ? JSON.stringify(b.rus[k]) : (b.rus?.[k] ?? '—'))}</div>
        <div class="muted"><strong>${esc(k)}:</strong> ${esc(typeof b.eng?.[k] === 'object' ? JSON.stringify(b.eng[k]) : (b.eng?.[k] ?? '—'))}</div>
      </div>`).join('')}`;
    }
    if (b.kind === 'table_single') return `${lbl}${renderTable(b.rows)}`;
    if (b.kind === 'list_single') {
      return `${lbl}<ul style="margin:0;padding-left:18px;">${(b.items || []).map((x) => `<li>${esc(x)}</li>`).join('')}</ul>`;
    }
    return `${lbl}<div style="white-space:pre-wrap;padding:4px 0;">${esc(b.text || '')}</div>`;
  };

  return `
    <div class="readable-doc">
      <div class="readable-title-card">
        <div class="micro-tag" style="margin-bottom:6px;">
          ${esc(comp.company_full_name_rus || 'Организация не указана')} · Шаблон: ${esc(meta.master_title || 'base')} · Язык: ${esc(meta.language || 'rus-eng')}
        </div>
        <div style="font:800 19px/1.2 var(--font-display);color:var(--ink-heading);margin-bottom:4px;">
          ${esc(meta.document_name_rus || 'Документ')} · <span class="mono" style="color:var(--brand-ember-text);">${esc(meta.document_designation || 'Без шифра')}</span>
        </div>
        <div class="muted" style="font-size:13px;margin-bottom:10px;">${esc(meta.document_name_eng || '')}</div>
        <div class="bi-row" style="border-top:1px solid var(--border-subtle);padding-top:8px;">
          <div>
            <div><strong>Изделие:</strong> ${esc([unit.product_name_rus, unit.product_brand, unit.product_model].filter(Boolean).join(' · ') || '—')}</div>
            <div><strong>Система:</strong> ${esc(unit.product_system_rus || '—')}${unit.product_subsystem_rus ? ` / ${esc(unit.product_subsystem_rus)}` : ''}</div>
            <div><strong>KKS:</strong> <span class="mono">${esc((unit.kks_code || []).join(', ') || meta.document_kks || '—')}</span></div>
          </div>
          <div class="muted">
            <div><strong>Equipment:</strong> ${esc([unit.product_name_eng, unit.product_brand, unit.product_model].filter(Boolean).join(' · ') || '—')}</div>
            <div><strong>System:</strong> ${esc(unit.product_system_eng || '—')}${unit.product_subsystem_eng ? ` / ${esc(unit.product_subsystem_eng)}` : ''}</div>
            <div><strong>Подписанты:</strong> ${esc([comp.designer_rus, comp.inspector_rus, comp.approver_rus].filter(Boolean).join(' / ') || '—')}</div>
          </div>
        </div>
      </div>

      ${sections.length ? sections.map((sec) => `
        <div class="readable-section">
          <div class="readable-sec-head">
            <span>${esc(sec.title_rus)}</span>
            <span class="muted" style="font-weight:500;">${esc(sec.title_eng)}</span>
          </div>
          ${sec.blocks.map(renderBlock).join('')}
        </div>`).join('') : `
        <div class="empty-state">Контент разделов пока пуст. Перейдите на вкладку «JSON (исходник)» и загрузите или введите данные разделов.</div>`}
    </div>`;
}

// ============================================================================
// Универсальная модалка запуска генерации (Шаблон + Язык + Организация)
// ============================================================================
export function openGenerateModal({ title, eyebrow, templates, issuers, defaultZip = true, onSubmit }) {
  openModal({
    eyebrow,
    title,
    html: `
      <form id="frmGenOpt" class="form-grid">
        <div class="field">
          <label>Шаблон оформления</label>
          <select class="select" name="master_title">
            <option value="">По настройкам документа / проекта</option>
            ${(templates.masters || ['base', 'nikimt']).map((m) => `<option value="${esc(m)}">${esc(m)}</option>`).join('')}
          </select>
        </div>
        <div class="field">
          <label>Язык генерации</label>
          <select class="select" name="language">
            <option value="">По настройкам документа / проекта</option>
            ${(templates.languages || ['rus-eng', 'rus', 'eng']).map((l) => `<option value="${esc(l)}">${esc(l)}</option>`).join('')}
          </select>
        </div>
        <div class="field span-2">
          <label>Выпускающая организация (штампы и подписанты)</label>
          <select class="select" name="issuing_org_id">
            <option value="">По настройкам документа / проекта</option>
            ${issuers.map((o) => `<option value="${o.id}">${esc(o.short_name_rus || o.full_name_rus)}${o.is_default_issuer ? ' (по умолч.)' : ''}</option>`).join('')}
          </select>
        </div>
        <div class="field span-2" style="gap:8px;margin-top:4px;">
          <label>Выходные форматы</label>
          <label style="display:flex;align-items:center;gap:8px;text-transform:none;letter-spacing:0;font:500 13.5px var(--font-sans);color:var(--ink-heading);cursor:pointer;">
            <input type="checkbox" name="need_docx" checked /> Microsoft Word (.docx) с обновлёнными полями и оглавлением
          </label>
          <label style="display:flex;align-items:center;gap:8px;text-transform:none;letter-spacing:0;font:500 13.5px var(--font-sans);color:var(--ink-heading);cursor:pointer;">
            <input type="checkbox" name="need_pdf" checked /> PDF (.pdf) через MS Word COM + расчёт SHA-256
          </label>
          <label style="display:flex;align-items:center;gap:8px;text-transform:none;letter-spacing:0;font:500 13.5px var(--font-sans);color:var(--ink-heading);cursor:pointer;">
            <input type="checkbox" name="need_zip" ${defaultZip ? 'checked' : ''} /> Упаковать комплект в ZIP-архив
          </label>
        </div>
        <div class="modal-foot span-2">
          <button type="button" class="btn btn-ghost" id="cGenOpt">Отмена</button>
          <button type="submit" class="btn btn-ember">▶ Поставить в очередь</button>
        </div>
      </form>`,
    onMount(m) {
      $('#cGenOpt', m).addEventListener('click', closeModal);
      $('#frmGenOpt', m).addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        const opts = {
          master_title: fd.get('master_title') || null,
          language: fd.get('language') || null,
          issuing_org_id: fd.get('issuing_org_id') ? Number(fd.get('issuing_org_id')) : null,
          need_docx: fd.has('need_docx'),
          need_pdf: fd.has('need_pdf'),
          need_zip: fd.has('need_zip'),
        };
        try {
          await onSubmit(opts);
          closeModal();
        } catch (err) { toast(err.message, 'err'); }
      });
    },
  });
}