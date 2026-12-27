import { $, $$, esc, ICONS } from '../core/utils.js';
import {
  getByPath,
  setByPath,
  deleteByPath,
  deepClone,
  buildEmptySectionFromSchema,
} from '../core/json_path_ops.js';

function autoGrowTextarea(ta) {
  ta.style.height = 'auto';
  ta.style.height = `${Math.max(38, ta.scrollHeight + 2)}px`;
}

/**
 * Двусторонний интерактивный редактор Предпросмотра (А15, U10):
 * - Заголовки разделов и пунктов выровнены по левому краю в обеих колонках (РУС | ENG).
 * - Inline-редактирование текстов, списков, 2D/dict_list/columnar таблиц и KV-параметров.
 * - Добавление/удаление предусмотренных схемой разделов, пунктов и строк таблиц.
 * - Любая мутация сразу обновляет draftJson и вызывает onMutate(shouldRerender).
 */
export function renderInteractivePreview(container, {
  previewData,
  draftJson,
  readOnly = false,
  onMutate,
}) {
  const meta = previewData.metadata || {};
  const comp = previewData.company || {};
  const unit = previewData.unit || {};
  const sections = previewData.sections || [];
  const schema = previewData.schema || null;

  const existingSecKeys = new Set(Object.keys(draftJson || {}));
  const addableSections = (schema?.sections || []).filter((s) => !existingSecKeys.has(s.key));

  const schemaSectionMap = Object.fromEntries((schema?.sections || []).map((s) => [s.key, s]));

  const renderEditableTable = (rows, { path, format, dictKeys = [], colKeys = [], blockIdx, side }) => {
    if (!rows || !rows.length) {
      return readOnly
        ? `<div class="muted" style="font-size:12px;">Таблица пуста</div>`
        : `<div style="margin:4px 0;"><button type="button" class="btn btn-sm btn-ghost" data-add-row="${blockIdx}" data-side="${side}">${ICONS.ADD} Строка</button></div>`;
    }
    const [head, ...body] = rows;
    return `
      <div class="table-wrap" style="margin:6px 0;max-height:none;">
        <table class="data-table pv-edit-table">
          <thead>
            <tr>
              ${(Array.isArray(head) ? head : [head]).map((c) => `<th>${esc(c)}</th>`).join('')}
              ${!readOnly ? `<th style="width:34px;"></th>` : ''}
            </tr>
          </thead>
          <tbody>
            ${body.map((r, rIdx) => `
              <tr>
                ${(Array.isArray(r) ? r : [r]).map((cell, cIdx) => {
                  if (readOnly) return `<td>${esc(cell)}</td>`;
                  return `
                    <td style="padding:4px 6px;">
                      <textarea class="pv-cell-inp" rows="1"
                        data-tbl-cell="${blockIdx}" data-side="${side}"
                        data-r="${rIdx}" data-c="${cIdx}">${esc(cell)}</textarea>
                    </td>`;
                }).join('')}
                ${!readOnly ? `
                  <td style="padding:4px;text-align:center;">
                    <button type="button" class="icon-btn is-danger" style="width:24px;height:24px;font-size:11px;"
                      data-del-row="${blockIdx}" data-side="${side}" data-r="${rIdx}" title="Удалить строку">${ICONS.DEL}</button>
                  </td>` : ''}
              </tr>`).join('')}
          </tbody>
        </table>
      </div>
      ${!readOnly ? `<button type="button" class="btn btn-sm btn-ghost" data-add-row="${blockIdx}" data-side="${side}" style="margin-top:2px;">${ICONS.ADD} Строка</button>` : ''}`;
  };

  // Индексируем блоки для привязки DOM-событий
  const blockRegistry = [];

  const renderBlock = (sec, b) => {
    const bIdx = blockRegistry.length;
    blockRegistry.push({ sec, b });
    const canEditBlock = !readOnly && sec.editable && b.rus_path !== null;
    const lblRus = b.label_rus || b.label || '';
    const lblEng = b.label_eng || b.label || '';

    const clauseHead = (lblRus || lblEng || (canEditBlock && b.json_path?.length > 1)) ? `
      <div class="bi-clause-head">
        <div class="micro-tag">${esc(lblRus)}</div>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;">
          <span class="micro-tag">${esc(lblEng)}</span>
          ${(canEditBlock && b.json_path?.length > 1) ? `<button type="button" class="pv-del-mini" data-del-block="${bIdx}" title="Удалить пункт">${ICONS.DEL}</button>` : ''}
        </div>
      </div>` : '';

    if (b.kind === 'text_bilingual') {
      if (!canEditBlock) {
        return `${clauseHead}<div class="bi-row">
          <div style="white-space:pre-wrap;">${esc(b.rus || '—')}</div>
          <div class="muted" style="white-space:pre-wrap;">${esc(b.eng || '—')}</div>
        </div>`;
      }
      return `${clauseHead}<div class="bi-row">
        <div><textarea class="pv-text-inp" data-bi-text="${bIdx}" data-side="rus" placeholder="Текст (РУС)...">${esc(b.rus || '')}</textarea></div>
        <div><textarea class="pv-text-inp is-eng" data-bi-text="${bIdx}" data-side="eng" placeholder="Text (ENG)...">${esc(b.eng || '')}</textarea></div>
      </div>`;
    }

    if (b.kind === 'list_bilingual') {
      const rArr = b.rus || [];
      const eArr = b.eng || [];
      const maxLen = Math.max(rArr.length, eArr.length);
      if (!canEditBlock) {
        const ul = (arr) => arr.length ? `<ul style="margin:0;padding-left:18px;">${arr.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : '<span class="muted">—</span>';
        return `${clauseHead}<div class="bi-row"><div>${ul(rArr)}</div><div class="muted">${ul(eArr)}</div></div>`;
      }
      return `${clauseHead}
        <div style="display:flex;flex-direction:column;gap:6px;margin:4px 0;">
          ${Array.from({ length: maxLen }, (_, idx) => `
            <div class="bi-row" style="padding:3px 0;border:none;align-items:start;">
              <div style="display:flex;gap:6px;align-items:center;">
                <span class="mono muted" style="font-size:11px;">${idx + 1}.</span>
                <input class="pv-line-inp" data-list-item="${bIdx}" data-side="rus" data-idx="${idx}" value="${esc(rArr[idx] || '')}" placeholder="Пункт (РУС)" />
              </div>
              <div style="display:flex;gap:6px;align-items:center;">
                <input class="pv-line-inp is-eng" data-list-item="${bIdx}" data-side="eng" data-idx="${idx}" value="${esc(eArr[idx] || '')}" placeholder="Item (ENG)" />
                <button type="button" class="icon-btn is-danger" style="width:24px;height:24px;font-size:11px;flex-shrink:0;" data-del-list="${bIdx}" data-idx="${idx}" title="Удалить пункт списка">${ICONS.DEL}</button>
              </div>
            </div>`).join('')}
          <div><button type="button" class="btn btn-sm btn-ghost" data-add-list="${bIdx}">${ICONS.ADD} Пункт списка</button></div>
        </div>`;
    }

    if (b.kind === 'table_bilingual') {
      return `${clauseHead}
        <div class="micro-tag" style="color:var(--brand-signal);margin-top:4px;">РУС</div>
        ${renderEditableTable(b.rus, { path: b.rus_path, format: b.table_format, dictKeys: b.dict_keys_rus, colKeys: b.col_keys_rus, blockIdx: bIdx, side: 'rus' })}
        <div class="micro-tag" style="color:var(--viz-1);margin-top:8px;">ENG</div>
        ${renderEditableTable(b.eng, { path: b.eng_path, format: b.table_format, dictKeys: b.dict_keys_eng, colKeys: b.col_keys_eng, blockIdx: bIdx, side: 'eng' })}`;
    }

    if (b.kind === 'kv_bilingual') {
      const rObj = b.rus || {};
      const eObj = b.eng || {};
      const rKeys = Object.keys(rObj);
      const eKeys = Object.keys(eObj);
      const maxK = Math.max(rKeys.length, eKeys.length);
      return `${clauseHead}
        ${Array.from({ length: maxK }, (_, i) => {
          const rk = rKeys[i];
          const ek = eKeys[i];
          const rv = rk !== undefined ? rObj[rk] : '';
          const ev = ek !== undefined ? eObj[ek] : '';
          if (typeof rv === 'object' || typeof ev === 'object') {
            return `<div class="bi-row">
              <div><strong>${esc(rk || '')}:</strong> <span class="mono muted" style="font-size:11.5px;">${esc(JSON.stringify(rv))}</span></div>
              <div class="muted"><strong>${esc(ek || '')}:</strong> <span class="mono" style="font-size:11.5px;">${esc(JSON.stringify(ev))}</span></div>
            </div>`;
          }
          if (!canEditBlock) {
            return `<div class="bi-row"><div><strong>${esc(rk || '')}:</strong> ${esc(rv)}</div><div class="muted"><strong>${esc(ek || '')}:</strong> ${esc(ev)}</div></div>`;
          }
          return `<div class="bi-row">
            <div style="display:flex;gap:6px;align-items:center;">
              <strong style="white-space:nowrap;font-size:12.5px;">${esc(rk || '')}:</strong>
              ${rk !== undefined ? `<input class="pv-line-inp" data-kv-val="${bIdx}" data-side="rus" data-kv-key="${esc(rk)}" value="${esc(rv)}" />` : ''}
            </div>
            <div style="display:flex;gap:6px;align-items:center;">
              <strong class="muted" style="white-space:nowrap;font-size:12.5px;">${esc(ek || '')}:</strong>
              ${ek !== undefined ? `<input class="pv-line-inp is-eng" data-kv-val="${bIdx}" data-side="eng" data-kv-key="${esc(ek)}" value="${esc(ev)}" />` : ''}
            </div>
          </div>`;
        }).join('')}`;
    }

    if (b.kind === 'table_single') {
      return `${clauseHead}${renderEditableTable(b.rows, { path: b.json_path, format: b.table_format || '2d', dictKeys: b.dict_keys, blockIdx: bIdx, side: 'single' })}`;
    }

    if (b.kind === 'text_single') {
      if (!canEditBlock) return `${clauseHead}<div style="white-space:pre-wrap;padding:4px 0;">${esc(b.text || '')}</div>`;
      return `${clauseHead}<textarea class="pv-text-inp" data-single-text="${bIdx}">${esc(b.text || '')}</textarea>`;
    }

    return '';
  };

  container.innerHTML = `
    <div class="readable-doc">
      <div class="readable-title-card">
        <div class="micro-tag" style="margin-bottom:6px;">
          ${esc(comp.company_full_name_rus || 'Организация не указана')} · Шаблон: ${esc(meta.master_title || 'не задан')} · Язык: ${esc(meta.language || 'не задан')}
        </div>
        <div style="font:800 19px/1.2 var(--font-display);color:var(--ink-heading);margin-bottom:4px;">
          ${esc(meta.document_name_rus || 'Документ')} · <span class="mono" style="color:var(--brand-ember-text);">${esc(meta.document_designation || 'Без шифра')}</span>
        </div>
        <div class="muted" style="font-size:13px;margin-bottom:10px;">${esc(meta.document_name_eng || '')}</div>
        <div class="bi-row" style="border-top:1px solid var(--border-subtle);padding-top:8px;">
          <div>
            <div><strong>Изделие:</strong> ${esc([unit.product_name_rus, unit.product_brand, unit.product_model].filter(Boolean).join(' · ') || '—')}</div>
            <div><strong>Система:</strong> ${esc(unit.product_system_rus || '—')}</div>
            <div><strong>KKS:</strong> <span class="mono">${esc((unit.kks_code || []).join(', ') || meta.document_kks || '—')}</span></div>
          </div>
          <div class="muted">
            <div><strong>Equipment:</strong> ${esc([unit.product_name_eng, unit.product_brand, unit.product_model].filter(Boolean).join(' · ') || '—')}</div>
            <div><strong>System:</strong> ${esc(unit.product_system_eng || '—')}</div>
            <div><strong>Подписанты:</strong> ${esc([comp.designer_rus, comp.inspector_rus, comp.approver_rus].filter(Boolean).join(' / ') || '—')}</div>
          </div>
        </div>
      </div>

      ${sections.map((sec) => {
        const secSchema = schemaSectionMap[sec.key];
        const secData = draftJson?.[sec.key];
        const addableFields = (!readOnly && sec.editable && secSchema?.fields?.length && secData && typeof secData === 'object')
          ? secSchema.fields.filter((f) => !(f.key in secData))
          : [];

        return `
          <div class="readable-section" data-sec-key="${esc(sec.key)}">
            <div class="readable-sec-head">
              <span>${esc(sec.title_rus)}</span>
              <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
                <span class="sec-eng">${esc(sec.title_eng || '')}</span>
                ${(!readOnly && sec.editable) ? `
                  <div class="actions-row" style="flex-shrink:0;">
                    ${addableFields.length ? `
                      <select class="select pv-add-field-sel" data-add-field-sec="${esc(sec.key)}" style="width:auto;padding:3px 7px;font-size:11.5px;">
                        <option value="">${ICONS.ADD} Пункт...</option>
                        ${addableFields.map((f) => `<option value="${esc(f.key)}">${esc(f.title_rus)}</option>`).join('')}
                      </select>` : ''}
                    <button type="button" class="pv-del-mini" data-del-sec="${esc(sec.key)}" title="Удалить раздел">${ICONS.DEL}</button>
                  </div>` : ''}
              </div>
            </div>
            ${sec.blocks.map((b) => renderBlock(sec, b)).join('') || `<div class="muted" style="font-size:12.5px;">Раздел пуст — добавьте пункт или заполните в JSON.</div>`}
          </div>`;
      }).join('')}

      ${(!readOnly && addableSections.length) ? `
        <div class="glass-subpanel" style="padding:12px 14px;display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
          <span class="micro-tag">ДОБАВИТЬ ПРЕДУСМОТРЕННЫЙ СТАНДАРТОМ РАЗДЕЛ</span>
          <div class="actions-row">
            <select class="select" id="selAddSchemaSec" style="width:auto;min-width:220px;">
              ${addableSections.map((s) => `<option value="${esc(s.key)}">${esc(s.title_rus)}</option>`).join('')}
            </select>
            <button type="button" class="btn btn-sm btn-pine" id="btnAddSchemaSec">${ICONS.ADD} Добавить раздел</button>
          </div>
        </div>` : ''}
    </div>`;

  // Auto-size textareas
  $$('.pv-text-inp, .pv-cell-inp', container).forEach((ta) => {
    autoGrowTextarea(ta);
    ta.addEventListener('input', () => autoGrowTextarea(ta));
  });

  if (readOnly) return;

  // --- Bind inline text edits ---
  $$('[data-bi-text]', container).forEach((ta) => {
    ta.addEventListener('input', () => {
      const { b } = blockRegistry[Number(ta.dataset.biText)];
      const targetPath = ta.dataset.side === 'rus' ? b.rus_path : b.eng_path;
      setByPath(draftJson, targetPath, ta.value);
      onMutate(false);
    });
  });

  $$('[data-single-text]', container).forEach((ta) => {
    ta.addEventListener('input', () => {
      const { b } = blockRegistry[Number(ta.dataset.singleText)];
      setByPath(draftJson, b.json_path, ta.value);
      onMutate(false);
    });
  });

  // --- Bind bilingual list edits ---
  $$('[data-list-item]', container).forEach((inp) => {
    inp.addEventListener('input', () => {
      const { b } = blockRegistry[Number(inp.dataset.listItem)];
      const path = inp.dataset.side === 'rus' ? b.rus_path : b.eng_path;
      const arr = getByPath(draftJson, path);
      if (Array.isArray(arr)) {
        arr[Number(inp.dataset.idx)] = inp.value;
        onMutate(false);
      }
    });
  });

  $$('[data-add-list]', container).forEach((btn) => {
    btn.addEventListener('click', () => {
      const { b } = blockRegistry[Number(btn.dataset.addList)];
      const rArr = getByPath(draftJson, b.rus_path);
      const eArr = getByPath(draftJson, b.eng_path);
      if (Array.isArray(rArr)) rArr.push('');
      else setByPath(draftJson, b.rus_path, ['']);
      if (Array.isArray(eArr)) eArr.push('');
      else setByPath(draftJson, b.eng_path, ['']);
      onMutate(true);
    });
  });

  $$('[data-del-list]', container).forEach((btn) => {
    btn.addEventListener('click', () => {
      const { b } = blockRegistry[Number(btn.dataset.delList)];
      const idx = Number(btn.dataset.idx);
      const rArr = getByPath(draftJson, b.rus_path);
      const eArr = getByPath(draftJson, b.eng_path);
      if (Array.isArray(rArr)) rArr.splice(idx, 1);
      if (Array.isArray(eArr)) eArr.splice(idx, 1);
      onMutate(true);
    });
  });

  // --- Bind KV edits ---
  $$('[data-kv-val]', container).forEach((inp) => {
    inp.addEventListener('input', () => {
      const { b } = blockRegistry[Number(inp.dataset.kvVal)];
      const basePath = inp.dataset.side === 'rus' ? b.rus_path : b.eng_path;
      setByPath(draftJson, [...basePath, inp.dataset.kvKey], inp.value);
      onMutate(false);
    });
  });

  // --- Bind Table Cell Edits + Add/Delete Row ---
  const resolveTableTarget = (b, side) => {
    if (side === 'single') return { path: b.json_path, fmt: b.table_format || '2d', dictKeys: b.dict_keys || [], colKeys: [] };
    if (side === 'rus') return { path: b.rus_path, fmt: b.table_format, dictKeys: b.dict_keys_rus || [], colKeys: b.col_keys_rus || [] };
    return { path: b.eng_path, fmt: b.table_format, dictKeys: b.dict_keys_eng || [], colKeys: b.col_keys_eng || [] };
  };

  $$('[data-tbl-cell]', container).forEach((ta) => {
    ta.addEventListener('input', () => {
      const { b } = blockRegistry[Number(ta.dataset.tblCell)];
      const { path, fmt, dictKeys, colKeys } = resolveTableTarget(b, ta.dataset.side);
      const r = Number(ta.dataset.r);
      const c = Number(ta.dataset.c);
      const target = getByPath(draftJson, path);
      if (fmt === '2d' && Array.isArray(target) && Array.isArray(target[r + 1])) {
        target[r + 1][c] = ta.value;
      } else if (fmt === 'dict_list' && Array.isArray(target) && target[r] && dictKeys[c]) {
        target[r][dictKeys[c]] = ta.value;
      } else if (fmt === 'columnar' && target && colKeys[c] && Array.isArray(target[colKeys[c]])) {
        target[colKeys[c]][r] = ta.value;
      }
      onMutate(false);
    });
  });

  $$('[data-add-row]', container).forEach((btn) => {
    btn.addEventListener('click', () => {
      const { b } = blockRegistry[Number(btn.dataset.addRow)];
      const { path, fmt, dictKeys, colKeys } = resolveTableTarget(b, btn.dataset.side);
      const target = getByPath(draftJson, path);
      if (fmt === '2d' && Array.isArray(target)) {
        const cols = target[0]?.length || 2;
        target.push(Array(cols).fill(''));
      } else if (fmt === 'dict_list' && Array.isArray(target)) {
        const keys = dictKeys.length ? dictKeys : ['designation', 'name', 'note'];
        const row = {};
        keys.forEach((k) => { row[k] = ''; });
        target.push(row);
      } else if (fmt === 'columnar' && target && typeof target === 'object') {
        const keys = colKeys.length ? colKeys : Object.keys(target).filter((k) => Array.isArray(target[k]));
        keys.forEach((k) => { if (Array.isArray(target[k])) target[k].push(''); });
      }
      onMutate(true);
    });
  });

  $$('[data-del-row]', container).forEach((btn) => {
    btn.addEventListener('click', () => {
      const { b } = blockRegistry[Number(btn.dataset.delRow)];
      const { path, fmt, colKeys } = resolveTableTarget(b, btn.dataset.side);
      const r = Number(btn.dataset.r);
      const target = getByPath(draftJson, path);
      if (fmt === '2d' && Array.isArray(target)) {
        target.splice(r + 1, 1);
      } else if (fmt === 'dict_list' && Array.isArray(target)) {
        target.splice(r, 1);
      } else if (fmt === 'columnar' && target && typeof target === 'object') {
        const keys = colKeys.length ? colKeys : Object.keys(target).filter((k) => Array.isArray(target[k]));
        keys.forEach((k) => { if (Array.isArray(target[k])) target[k].splice(r, 1); });
      }
      onMutate(true);
    });
  });

  // --- Bind Add / Delete Sections & Clauses ---
  $$('[data-del-block]', container).forEach((btn) => {
    btn.addEventListener('click', () => {
      const { b } = blockRegistry[Number(btn.dataset.delBlock)];
      if (!confirm(`Удалить пункт «${b.label_rus || b.json_path.join('.')}»?`)) return;
      deleteByPath(draftJson, b.json_path);
      onMutate(true);
    });
  });

  $$('[data-del-sec]', container).forEach((btn) => {
    btn.addEventListener('click', () => {
      const key = btn.dataset.delSec;
      if (!confirm(`Удалить раздел «${key}» из документа?`)) return;
      delete draftJson[key];
      onMutate(true);
    });
  });

  $$('[data-add-field-sec]', container).forEach((sel) => {
    sel.addEventListener('change', () => {
      const secKey = sel.dataset.addFieldSec;
      const fKey = sel.value;
      if (!fKey) return;
      const fSpec = (schemaSectionMap[secKey]?.fields || []).find((f) => f.key === fKey);
      if (!draftJson[secKey] || typeof draftJson[secKey] !== 'object') draftJson[secKey] = {};
      draftJson[secKey][fKey] = deepClone(fSpec?.empty_value ?? { rus: '', eng: '' });
      onMutate(true);
    });
  });

  $('#btnAddSchemaSec', container)?.addEventListener('click', () => {
    const secKey = $('#selAddSchemaSec', container)?.value;
    if (!secKey) return;
    const secSpec = schemaSectionMap[secKey];
    draftJson[secKey] = buildEmptySectionFromSchema(secSpec);
    onMutate(true);
  });
}
