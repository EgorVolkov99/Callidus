import { $, $$, esc, ICONS } from '../core/utils.js';
import { deepClone, setByPath } from '../core/json_path_ops.js';
import {
  renderIdentityModule,
  renderTechnicalDataModule,
  renderMaterialsModule,
  renderDictListModule,
} from './equipment_blocks_render.js';

function autoGrow(ta) {
  ta.style.height = 'auto';
  ta.style.height = `${Math.max(36, ta.scrollHeight + 2)}px`;
}

function renameKeyInPlace(obj, oldKey, newKey) {
  if (!obj || typeof obj !== 'object' || !newKey || oldKey === newKey) return false;
  if (Object.prototype.hasOwnProperty.call(obj, newKey)) return false;
  const entries = Object.entries(obj).map(([k, v]) => [k === oldKey ? newKey : k, v]);
  Object.keys(obj).forEach((k) => { delete obj[k]; });
  entries.forEach(([k, v]) => { obj[k] = v; });
  return true;
}

function getGroupAt(tdObj, side, gIdx) {
  const sideMap = (tdObj?.[side] && typeof tdObj[side] === 'object') ? tdObj[side] : null;
  if (!sideMap) return null;
  const key = Object.keys(sideMap)[gIdx];
  return key !== undefined ? { sideMap, key, params: sideMap[key] } : null;
}

/**
 * Визуальный двуязычный редактор 6 общих (кросс-документных) модулей карточки изделия.
 * Повторяет паттерны preview_editor.js: inline-правки, ✚ добавление стандартных блоков,
 * групп, строк и колонок контроля с мгновенной синхронизацией с Monaco JSON.
 */
export function renderEquipmentBlocksEditor(container, {
  schema,
  draftData,
  onMutate,
}) {
  const modules = schema?.modules || [];
  const activeModules = modules.filter((m) => Object.prototype.hasOwnProperty.call(draftData || {}, m.key));
  const missingModules = modules.filter((m) => !Object.prototype.hasOwnProperty.call(draftData || {}, m.key));

  const renderModBody = (m) => {
    const val = draftData[m.key];
    if (m.kind === 'identity_form') return renderIdentityModule(val, m);
    if (m.kind === 'grouped_kv_bi') return renderTechnicalDataModule(val, m);
    if (m.kind === 'columnar_bi') return renderMaterialsModule(val, m);
    if (m.kind === 'dict_list_bi') return renderDictListModule(m.key, val, m);
    return '';
  };

  container.innerHTML = `
    <div class="readable-doc">
      ${activeModules.length ? activeModules.map((m) => `
        <div class="readable-section" data-eq-mod="${esc(m.key)}">
          <div class="readable-sec-head">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <span>${esc(m.title_rus)}</span>
              <span class="badge badge-info" style="font-size:10.5px;">${esc((m.used_in || []).join(' · '))}</span>
            </div>
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
              <span class="sec-eng">${esc(m.title_eng)}</span>
              <button type="button" class="pv-del-mini" data-eq-del-mod="${esc(m.key)}" title="Удалить блок из карточки изделия">${ICONS.DEL}</button>
            </div>
          </div>
          <div class="muted" style="font-size:12px;margin-bottom:10px;">${esc(m.description || '')}</div>
          ${renderModBody(m)}
        </div>`).join('') : `
        <div class="empty-state" style="padding:26px;">
          <p style="margin-bottom:8px;">В карточке изделия пока нет заполненных общих блоков.</p>
          <p class="muted" style="font-size:12.5px;">Добавьте нужные блоки кнопками ниже или загрузите их из готового JSON (Паспорта, РЭ, ЗИК, МК) через «↑ Импорт JSON».</p>
        </div>`}

      ${missingModules.length ? `
        <div class="glass-subpanel" style="padding:12px 14px;display:flex;flex-direction:column;gap:9px;">
          <div class="micro-tag">ДОБАВИТЬ ОБЩИЙ БЛОК ДАННЫХ ИЗДЕЛИЯ</div>
          <div class="actions-row" style="gap:8px;flex-wrap:wrap;">
            ${missingModules.map((m) => `
              <button type="button" class="btn btn-sm btn-pine" data-eq-add-mod="${esc(m.key)}" title="${esc(m.description || '')}">
                ${ICONS.ADD} ${esc(m.title_rus)}
                <span class="mono" style="opacity:0.75;font-size:10.5px;margin-left:4px;">(${esc((m.used_in || []).slice(0, 3).join(', '))})</span>
              </button>`).join('')}
          </div>
        </div>` : ''}
    </div>`;

  $$('.pv-text-inp, .pv-cell-inp', container).forEach((ta) => {
    autoGrow(ta);
    ta.addEventListener('input', () => autoGrow(ta));
  });

  // --- Add / remove whole modules ---
  $$('[data-eq-add-mod]', container).forEach((btn) => btn.addEventListener('click', () => {
    const key = btn.dataset.eqAddMod;
    const spec = modules.find((m) => m.key === key);
    if (!spec) return;
    draftData[key] = deepClone(spec.empty_value || {});
    onMutate(true);
  }));
  $$('[data-eq-del-mod]', container).forEach((btn) => btn.addEventListener('click', () => {
    const key = btn.dataset.eqDelMod;
    const spec = modules.find((m) => m.key === key);
    if (!confirm(`Удалить общий блок «${spec?.title_rus || key}» из карточки изделия?`)) return;
    delete draftData[key];
    onMutate(true);
  }));

  // --- 1. Identity bindings ---
  $$('[data-eq-id-scalar]', container).forEach((inp) => inp.addEventListener('input', () => {
    setByPath(draftData, ['identity', inp.dataset.eqIdScalar], inp.value);
    onMutate(false);
  }));
  $$('[data-eq-id-bi]', container).forEach((inp) => inp.addEventListener('input', () => {
    setByPath(draftData, ['identity', inp.dataset.eqIdBi, inp.dataset.side], inp.value);
    onMutate(false);
  }));

  // --- 2. Technical data bindings ---
  const tdSpec = modules.find((m) => m.key === 'technical_data');
  $$('[data-td-gname]', container).forEach((inp) => inp.addEventListener('input', () => {
    const gIdx = Number(inp.dataset.tdGname);
    const info = getGroupAt(draftData.technical_data, inp.dataset.side, gIdx);
    const next = inp.value.trim();
    if (info && next && renameKeyInPlace(info.sideMap, inp.dataset.orig, next)) {
      inp.dataset.orig = next;
    }
    onMutate(false);
  }));
  $$('[data-td-pkey]', container).forEach((inp) => inp.addEventListener('input', () => {
    const gIdx = Number(inp.dataset.tdPkey);
    const info = getGroupAt(draftData.technical_data, inp.dataset.side, gIdx);
    const next = inp.value.trim();
    if (info?.params && next && renameKeyInPlace(info.params, inp.dataset.orig, next)) {
      inp.dataset.orig = next;
    }
    onMutate(false);
  }));
  $$('[data-td-pval]', container).forEach((inp) => inp.addEventListener('input', () => {
    const gIdx = Number(inp.dataset.tdPval);
    const pIdx = Number(inp.dataset.pidx);
    const info = getGroupAt(draftData.technical_data, inp.dataset.side, gIdx);
    if (!info?.params) return;
    const pKey = Object.keys(info.params)[pIdx];
    if (pKey !== undefined) {
      info.params[pKey] = inp.value;
      onMutate(false);
    }
  }));
  $$('[data-td-add-param]', container).forEach((btn) => btn.addEventListener('click', () => {
    const gIdx = Number(btn.dataset.tdAddParam);
    ['rus', 'eng'].forEach((side) => {
      const info = getGroupAt(draftData.technical_data, side, gIdx);
      if (!info?.params) return;
      let idx = Object.keys(info.params).length + 1;
      let k = side === 'rus' ? `Параметр ${idx}` : `Parameter ${idx}`;
      while (Object.prototype.hasOwnProperty.call(info.params, k)) {
        idx += 1;
        k = side === 'rus' ? `Параметр ${idx}` : `Parameter ${idx}`;
      }
      info.params[k] = '';
    });
    onMutate(true);
  }));
  $$('[data-td-del-param]', container).forEach((btn) => btn.addEventListener('click', () => {
    const gIdx = Number(btn.dataset.tdDelParam);
    const pIdx = Number(btn.dataset.pidx);
    ['rus', 'eng'].forEach((side) => {
      const info = getGroupAt(draftData.technical_data, side, gIdx);
      if (!info?.params) return;
      const pKey = Object.keys(info.params)[pIdx];
      if (pKey !== undefined) delete info.params[pKey];
    });
    onMutate(true);
  }));
  $$('[data-td-del-group]', container).forEach((btn) => btn.addEventListener('click', () => {
    const gIdx = Number(btn.dataset.tdDelGroup);
    ['rus', 'eng'].forEach((side) => {
      const info = getGroupAt(draftData.technical_data, side, gIdx);
      if (info) delete info.sideMap[info.key];
    });
    onMutate(true);
  }));
  $('[data-td-add-preset]', container)?.addEventListener('click', () => {
    const existingRusSet = new Set(Object.keys(draftData.technical_data?.rus || {}).map((k) => k.trim().toLowerCase()));
    const avail = (tdSpec?.group_presets || []).filter((p) => !existingRusSet.has(p.rus.trim().toLowerCase()));
    const idx = Number($('#selTdGroupPreset', container)?.value || 0);
    const preset = avail[idx];
    if (!preset) return;
    draftData.technical_data.rus = draftData.technical_data.rus || {};
    draftData.technical_data.eng = draftData.technical_data.eng || {};
    draftData.technical_data.rus[preset.rus] = Object.fromEntries(preset.params.map(([rk]) => [rk, '']));
    draftData.technical_data.eng[preset.eng] = Object.fromEntries(preset.params.map(([, ek]) => [ek, '']));
    onMutate(true);
  });
  $('[data-td-add-custom-group]', container)?.addEventListener('click', () => {
    draftData.technical_data.rus = draftData.technical_data.rus || {};
    draftData.technical_data.eng = draftData.technical_data.eng || {};
    const n = Object.keys(draftData.technical_data.rus).length + 1;
    draftData.technical_data.rus[`Новая группа ${n}`] = { 'Параметр 1': '' };
    draftData.technical_data.eng[`New group ${n}`] = { 'Parameter 1': '' };
    onMutate(true);
  });

  // --- 3. Materials columnar bindings ---
  const matSpec = modules.find((m) => m.key === 'materials');
  $$('[data-mat-cell]', container).forEach((ta) => ta.addEventListener('input', () => {
    const side = ta.dataset.matCell;
    const cIdx = Number(ta.dataset.cidx);
    const rIdx = Number(ta.dataset.ridx);
    const cols = draftData.materials?.[side];
    if (!cols) return;
    const cKey = Object.keys(cols)[cIdx];
    if (cKey && Array.isArray(cols[cKey])) {
      cols[cKey][rIdx] = ta.value;
      onMutate(false);
    }
  }));
  $('[data-mat-add-row]', container)?.addEventListener('click', () => {
    ['rus', 'eng'].forEach((side) => {
      const cols = draftData.materials?.[side] || {};
      Object.values(cols).forEach((arr) => { if (Array.isArray(arr)) arr.push(''); });
    });
    onMutate(true);
  });
  $$('[data-mat-del-row]', container).forEach((btn) => btn.addEventListener('click', () => {
    const rIdx = Number(btn.dataset.matDelRow);
    ['rus', 'eng'].forEach((side) => {
      const cols = draftData.materials?.[side] || {};
      Object.values(cols).forEach((arr) => { if (Array.isArray(arr)) arr.splice(rIdx, 1); });
    });
    onMutate(true);
  }));
  $$('[data-mat-del-col]', container).forEach((btn) => btn.addEventListener('click', () => {
    const cIdx = Number(btn.dataset.matDelCol);
    ['rus', 'eng'].forEach((side) => {
      const cols = draftData.materials?.[side] || {};
      const key = Object.keys(cols)[cIdx];
      if (key !== undefined) delete cols[key];
    });
    onMutate(true);
  }));
  $('[data-mat-add-ctrl-col]', container)?.addEventListener('click', () => {
    const existing = new Set(Object.keys(draftData.materials?.rus || {}).map((k) => k.trim().toLowerCase()));
    const avail = (matSpec?.control_column_presets || []).filter((c) => !existing.has(c.rus.trim().toLowerCase()));
    const preset = avail[Number($('#selMatCtrlCol', container)?.value || 0)];
    if (!preset) return;
    const rowsLen = Math.max(
      1,
      ...Object.values(draftData.materials?.rus || {}).map((a) => (Array.isArray(a) ? a.length : 0))
    );
    draftData.materials.rus[preset.rus] = Array(rowsLen).fill('');
    draftData.materials.eng[preset.eng] = Array(rowsLen).fill('');
    onMutate(true);
  });

  // --- 4. Dict-list bindings (spare_parts, repair_materials, tools) ---
  $$('[data-dl-cell]', container).forEach((ta) => ta.addEventListener('input', () => {
    const modKey = ta.dataset.dlCell;
    const side = ta.dataset.side;
    const rIdx = Number(ta.dataset.ridx);
    const colKey = ta.dataset.key;
    const arr = draftData[modKey]?.[side];
    if (Array.isArray(arr)) {
      while (arr.length <= rIdx) arr.push({});
      arr[rIdx][colKey] = ta.value;
      onMutate(false);
    }
  }));
  $$('[data-dl-add-row]', container).forEach((btn) => btn.addEventListener('click', () => {
    const modKey = btn.dataset.dlAddRow;
    const spec = modules.find((m) => m.key === modKey);
    const cols = spec?.columns || [];
    const makeRow = () => Object.fromEntries(cols.map((c) => [c.key, c.key === 'quantity' ? '1' : '']));
    ['rus', 'eng'].forEach((side) => {
      if (!Array.isArray(draftData[modKey][side])) draftData[modKey][side] = [];
      draftData[modKey][side].push(makeRow());
    });
    onMutate(true);
  }));
  $$('[data-dl-del-row]', container).forEach((btn) => btn.addEventListener('click', () => {
    const modKey = btn.dataset.dlDelRow;
    const rIdx = Number(btn.dataset.ridx);
    ['rus', 'eng'].forEach((side) => {
      if (Array.isArray(draftData[modKey]?.[side])) draftData[modKey][side].splice(rIdx, 1);
    });
    onMutate(true);
  }));
}
