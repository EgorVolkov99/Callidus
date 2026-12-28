import { esc, ICONS } from '../core/utils.js';

export function renderIdentityModule(modData, spec) {
  const data = modData || {};
  return `
    <div style="display:flex;flex-direction:column;gap:8px;">
      ${(spec.fields || []).map((f) => {
        if (f.kind === 'scalar') {
          return `
            <div class="bi-clause-head">
              <div class="micro-tag">${esc(f.label_rus)}</div>
              <div class="micro-tag">${esc(f.label_eng)}</div>
            </div>
            <div style="margin-bottom:4px;">
              <input class="pv-line-inp mono" data-eq-id-scalar="${esc(f.key)}" value="${esc(data[f.key] || '')}" placeholder="${esc(f.label_rus)}..." />
            </div>`;
        }
        const pair = (data[f.key] && typeof data[f.key] === 'object') ? data[f.key] : { rus: '', eng: '' };
        const isArea = f.kind === 'bi_textarea';
        return `
          <div class="bi-clause-head">
            <div class="micro-tag">${esc(f.label_rus)}</div>
            <div class="micro-tag">${esc(f.label_eng)}</div>
          </div>
          <div class="bi-row">
            <div>
              ${isArea
                ? `<textarea class="pv-text-inp" data-eq-id-bi="${esc(f.key)}" data-side="rus" placeholder="${esc(f.label_rus)}...">${esc(pair.rus || '')}</textarea>`
                : `<input class="pv-line-inp" data-eq-id-bi="${esc(f.key)}" data-side="rus" value="${esc(pair.rus || '')}" placeholder="${esc(f.label_rus)}..." />`}
            </div>
            <div>
              ${isArea
                ? `<textarea class="pv-text-inp is-eng" data-eq-id-bi="${esc(f.key)}" data-side="eng" placeholder="${esc(f.label_eng)}...">${esc(pair.eng || '')}</textarea>`
                : `<input class="pv-line-inp is-eng" data-eq-id-bi="${esc(f.key)}" data-side="eng" value="${esc(pair.eng || '')}" placeholder="${esc(f.label_eng)}..." />`}
            </div>
          </div>`;
      }).join('')}
    </div>`;
}

export function renderTechnicalDataModule(modData, spec) {
  const rusGroups = (modData?.rus && typeof modData.rus === 'object') ? modData.rus : {};
  const engGroups = (modData?.eng && typeof modData.eng === 'object') ? modData.eng : {};
  const rGroupKeys = Object.keys(rusGroups);
  const eGroupKeys = Object.keys(engGroups);
  const gCount = Math.max(rGroupKeys.length, eGroupKeys.length);

  const existingRusSet = new Set(rGroupKeys.map((k) => k.trim().toLowerCase()));
  const availPresets = (spec.group_presets || []).filter(
    (p) => !existingRusSet.has(p.rus.trim().toLowerCase())
  );

  const groupsHtml = Array.from({ length: gCount }, (_, gIdx) => {
    const rName = rGroupKeys[gIdx] ?? `Группа ${gIdx + 1}`;
    const eName = eGroupKeys[gIdx] ?? `Group ${gIdx + 1}`;
    const rParams = (rusGroups[rName] && typeof rusGroups[rName] === 'object') ? rusGroups[rName] : {};
    const eParams = (engGroups[eName] && typeof engGroups[eName] === 'object') ? engGroups[eName] : {};
    const rPKeys = Object.keys(rParams);
    const ePKeys = Object.keys(eParams);
    const pCount = Math.max(rPKeys.length, ePKeys.length);

    return `
      <div class="glass-subpanel" style="padding:10px 12px;margin-bottom:10px;">
        <div class="bi-row" style="padding:0 0 8px 0;border-bottom:1px solid var(--border-subtle);margin-bottom:8px;align-items:center;">
          <input class="pv-line-inp" style="font-weight:700;" data-td-gname="${gIdx}" data-side="rus" data-orig="${esc(rName)}" value="${esc(rName)}" placeholder="Название группы (РУС)" />
          <div style="display:flex;gap:6px;align-items:center;">
            <input class="pv-line-inp is-eng" style="font-weight:700;" data-td-gname="${gIdx}" data-side="eng" data-orig="${esc(eName)}" value="${esc(eName)}" placeholder="Group title (ENG)" />
            <button type="button" class="pv-del-mini" data-td-del-group="${gIdx}" title="Удалить группу">${ICONS.DEL}</button>
          </div>
        </div>
        <div style="display:flex;flex-direction:column;gap:6px;">
          ${Array.from({ length: pCount }, (_, pIdx) => {
            const rk = rPKeys[pIdx] ?? '';
            const ek = ePKeys[pIdx] ?? '';
            const rv = rk ? (rParams[rk] ?? '') : '';
            const ev = ek ? (eParams[ek] ?? '') : '';
            return `
              <div class="bi-row" style="padding:2px 0;border:none;align-items:center;">
                <div style="display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:6px;">
                  <input class="pv-line-inp" data-td-pkey="${gIdx}" data-pidx="${pIdx}" data-side="rus" data-orig="${esc(rk)}" value="${esc(rk)}" placeholder="Параметр (РУС)" />
                  <input class="pv-line-inp" data-td-pval="${gIdx}" data-pidx="${pIdx}" data-side="rus" value="${esc(rv)}" placeholder="Значение" />
                </div>
                <div style="display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr) 26px;gap:6px;align-items:center;">
                  <input class="pv-line-inp is-eng" data-td-pkey="${gIdx}" data-pidx="${pIdx}" data-side="eng" data-orig="${esc(ek)}" value="${esc(ek)}" placeholder="Parameter (ENG)" />
                  <input class="pv-line-inp is-eng" data-td-pval="${gIdx}" data-pidx="${pIdx}" data-side="eng" value="${esc(ev)}" placeholder="Value" />
                  <button type="button" class="icon-btn is-danger" style="width:24px;height:24px;font-size:11px;" data-td-del-param="${gIdx}" data-pidx="${pIdx}" title="Удалить параметр">${ICONS.DEL}</button>
                </div>
              </div>`;
          }).join('')}
        </div>
        <div style="margin-top:8px;">
          <button type="button" class="btn btn-sm btn-ghost" data-td-add-param="${gIdx}">${ICONS.ADD} Параметр</button>
        </div>
      </div>`;
  }).join('');

  return `
    ${groupsHtml || `<div class="muted" style="font-size:12.5px;margin-bottom:8px;">Группы характеристик не добавлены.</div>`}
    <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-top:4px;">
      ${availPresets.length ? `
        <select class="select" id="selTdGroupPreset" style="width:auto;min-width:240px;font-size:12.5px;">
          ${availPresets.map((p, idx) => `<option value="${idx}">${esc(p.rus)}</option>`).join('')}
        </select>
        <button type="button" class="btn btn-sm btn-pine" data-td-add-preset>${ICONS.ADD} Стандартная группа</button>` : ''}
      <button type="button" class="btn btn-sm btn-ghost" data-td-add-custom-group>${ICONS.ADD} Своя группа</button>
    </div>`;
}

function renderColumnarTableSide(colsObj, side, rowCount) {
  const colKeys = Object.keys(colsObj || {});
  if (!colKeys.length) return `<div class="muted" style="font-size:12px;">Колонки не заданы</div>`;
  return `
    <div class="table-wrap" style="margin:6px 0;max-height:none;">
      <table class="data-table pv-edit-table">
        <thead>
          <tr>
            ${colKeys.map((ck, cIdx) => `
              <th>
                <div style="display:flex;align-items:center;justify-content:space-between;gap:4px;">
                  <span>${esc(ck)}</span>
                  ${cIdx >= 4 ? `<button type="button" class="pv-del-mini" data-mat-del-col="${cIdx}" title="Удалить колонку контроля">${ICONS.DEL}</button>` : ''}
                </div>
              </th>`).join('')}
            <th style="width:34px;"></th>
          </tr>
        </thead>
        <tbody>
          ${Array.from({ length: rowCount }, (_, rIdx) => `
            <tr>
              ${colKeys.map((ck, cIdx) => `
                <td style="padding:4px 6px;">
                  <textarea class="pv-cell-inp" rows="1"
                    data-mat-cell="${side}" data-cidx="${cIdx}" data-ridx="${rIdx}">${esc(colsObj[ck]?.[rIdx] ?? '')}</textarea>
                </td>`).join('')}
              <td style="padding:4px;text-align:center;">
                <button type="button" class="icon-btn is-danger" style="width:24px;height:24px;font-size:11px;"
                  data-mat-del-row="${rIdx}" title="Удалить деталь (РУС и ENG)">${ICONS.DEL}</button>
              </td>
            </tr>`).join('')}
        </tbody>
      </table>
    </div>`;
}

export function renderMaterialsModule(modData, spec) {
  const rus = (modData?.rus && typeof modData.rus === 'object') ? modData.rus : {};
  const eng = (modData?.eng && typeof modData.eng === 'object') ? modData.eng : {};
  const rKeys = Object.keys(rus);
  const eKeys = Object.keys(eng);
  const rowCount = Math.max(
    0,
    ...rKeys.map((k) => (Array.isArray(rus[k]) ? rus[k].length : 0)),
    ...eKeys.map((k) => (Array.isArray(eng[k]) ? eng[k].length : 0))
  );
  const existingCols = new Set(rKeys.map((k) => k.trim().toLowerCase()));
  const availCtrl = (spec.control_column_presets || []).filter(
    (c) => !existingCols.has(c.rus.trim().toLowerCase())
  );

  return `
    <div class="micro-tag" style="color:var(--brand-signal);margin-top:2px;">РУС</div>
    ${renderColumnarTableSide(rus, 'rus', rowCount)}
    <div class="micro-tag" style="color:var(--viz-1);margin-top:8px;">ENG</div>
    ${renderColumnarTableSide(eng, 'eng', rowCount)}
    <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-top:6px;">
      <button type="button" class="btn btn-sm btn-ghost" data-mat-add-row>${ICONS.ADD} Строка (деталь)</button>
      ${availCtrl.length ? `
        <select class="select" id="selMatCtrlCol" style="width:auto;min-width:220px;font-size:12.5px;">
          ${availCtrl.map((c, idx) => `<option value="${idx}">${esc(c.rus)}</option>`).join('')}
        </select>
        <button type="button" class="btn btn-sm btn-pine" data-mat-add-ctrl-col>${ICONS.ADD} Колонка контроля</button>` : ''}
    </div>`;
}

function renderDictListSide(rows, columns, modKey, side) {
  return `
    <div class="table-wrap" style="margin:6px 0;max-height:none;">
      <table class="data-table pv-edit-table">
        <thead>
          <tr>
            ${columns.map((col) => `<th>${esc(side === 'rus' ? col.label_rus : col.label_eng)}</th>`).join('')}
            <th style="width:34px;"></th>
          </tr>
        </thead>
        <tbody>
          ${rows.map((row, rIdx) => `
            <tr>
              ${columns.map((col) => `
                <td style="padding:4px 6px;">
                  <textarea class="pv-cell-inp" rows="1"
                    data-dl-cell="${esc(modKey)}" data-side="${side}" data-ridx="${rIdx}" data-key="${esc(col.key)}">${esc(row?.[col.key] ?? '')}</textarea>
                </td>`).join('')}
              <td style="padding:4px;text-align:center;">
                <button type="button" class="icon-btn is-danger" style="width:24px;height:24px;font-size:11px;"
                  data-dl-del-row="${esc(modKey)}" data-ridx="${rIdx}" title="Удалить строку (РУС и ENG)">${ICONS.DEL}</button>
              </td>
            </tr>`).join('')}
        </tbody>
      </table>
    </div>`;
}

export function renderDictListModule(modKey, modData, spec) {
  const columns = spec.columns || [];
  const rusRows = Array.isArray(modData?.rus) ? modData.rus : [];
  const engRows = Array.isArray(modData?.eng) ? modData.eng : [];
  const maxLen = Math.max(rusRows.length, engRows.length);
  const normRus = Array.from({ length: maxLen }, (_, i) => rusRows[i] || {});
  const normEng = Array.from({ length: maxLen }, (_, i) => engRows[i] || {});

  return `
    <div class="micro-tag" style="color:var(--brand-signal);margin-top:2px;">РУС</div>
    ${maxLen ? renderDictListSide(normRus, columns, modKey, 'rus') : `<div class="muted" style="font-size:12px;">Список пуст</div>`}
    <div class="micro-tag" style="color:var(--viz-1);margin-top:8px;">ENG</div>
    ${maxLen ? renderDictListSide(normEng, columns, modKey, 'eng') : `<div class="muted" style="font-size:12px;">Empty list</div>`}
    <div style="margin-top:6px;">
      <button type="button" class="btn btn-sm btn-ghost" data-dl-add-row="${esc(modKey)}">${ICONS.ADD} Строка</button>
    </div>`;
}
