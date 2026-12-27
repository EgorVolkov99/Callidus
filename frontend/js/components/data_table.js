import { $, $$, esc, sortRows, sortTh, bindSortHeaders, ICONS } from '../core/utils.js';

/**
 * Единый стандарт списков-таблиц Callidus PDM (U5, U12):
 * [Панель управления над таблицей] -> [Полоса массовых действий] -> [Sticky <thead>] -> [Строки + опц. строка создания ✚].
 */
export function renderDataTable(container, {
  rows = [],
  columns = [],
  rowId = (r) => r.id,
  sortState = null,
  sortGetters = {},
  selectable = false,
  selectedIds = new Set(),
  toolbarLeftHtml = '',
  toolbarRightHtml = '',
  bulkActions = [], // [{ id, label, cls, onClick(ids) }]
  createRow = null, // { label, onClick }
  emptyText = 'Записей пока нет.',
  onAfterRender = null,
  onRerender = null,
}) {
  const ordered = sortState ? sortRows(rows, sortState, sortGetters) : rows;
  const colSpan = columns.length + (selectable ? 1 : 0);

  const renderBulkBar = () => {
    const bar = $('.dt-bulk-bar', container);
    if (!bar) return;
    const cnt = selectedIds.size;
    bar.hidden = cnt === 0;
    const lbl = $('.dt-bulk-count', bar);
    if (lbl) lbl.textContent = `Выбрано: ${cnt}`;
  };

  container.innerHTML = `
    <div class="dt-shell">
      <span class="hud-tl"></span><span class="hud-br"></span>
      ${(toolbarLeftHtml || toolbarRightHtml) ? `
        <div class="dt-panel">
          <div class="dt-panel-left">${toolbarLeftHtml}</div>
          <div class="dt-panel-right">${toolbarRightHtml}</div>
        </div>` : ''}
      ${selectable && bulkActions.length ? `
        <div class="dt-bulk-bar" ${selectedIds.size ? '' : 'hidden'}>
          <span class="mono dt-bulk-count" style="font-weight:600;">Выбрано: ${selectedIds.size}</span>
          <div class="actions-row">
            ${bulkActions.map((a) => `<button type="button" class="btn btn-sm ${a.cls || 'btn-ghost'}" data-bulk-act="${esc(a.id)}">${a.label}</button>`).join('')}
            <button type="button" class="btn btn-sm btn-ghost" data-bulk-all>Выбрать все</button>
            <button type="button" class="btn btn-sm btn-ghost" data-bulk-clear>Снять выделение</button>
          </div>
        </div>` : ''}
      <div class="dt-scroll">
        <table class="data-table">
          <thead>
            <tr>
              ${selectable ? `<th style="width:36px;"><input type="checkbox" class="dt-chk-all" aria-label="Выбрать все" /></th>` : ''}
              ${columns.map((c) => {
                if (c.sortKey && sortState) return sortTh(c.label, c.sortKey, sortState);
                return `<th${c.width ? ` style="width:${c.width}"` : ''}>${esc(c.label)}</th>`;
              }).join('')}
            </tr>
          </thead>
          <tbody>
            ${createRow ? `
              <tr class="create-row" data-dt-create>
                <td colspan="${colSpan}">
                  <span style="display:inline-flex;align-items:center;gap:8px;">
                    <span style="font-size:15px;">${ICONS.ADD}</span>
                    <span>${esc(createRow.label)}</span>
                  </span>
                </td>
              </tr>` : ''}
            ${ordered.length ? ordered.map((row) => {
              const id = rowId(row);
              const isSel = selectedIds.has(id);
              return `
                <tr class="${isSel ? 'is-selected' : ''}" data-row-id="${esc(id)}">
                  ${selectable ? `<td><input type="checkbox" class="dt-row-chk" value="${esc(id)}" ${isSel ? 'checked' : ''} /></td>` : ''}
                  ${columns.map((c) => `<td class="${c.cls || ''}">${c.render(row)}</td>`).join('')}
                </tr>`;
            }).join('') : `
              <tr><td colspan="${colSpan}"><div class="empty-state" style="margin:10px 0;">${esc(emptyText)}</div></td></tr>`}
          </tbody>
        </table>
      </div>
    </div>`;

  if (sortState && onRerender) {
    bindSortHeaders(container, sortState, onRerender);
  }

  $('[data-dt-create]', container)?.addEventListener('click', () => createRow?.onClick?.());

  if (selectable) {
    const allChk = $('.dt-chk-all', container);
    const syncAllChk = () => {
      if (!allChk) return;
      allChk.checked = ordered.length > 0 && ordered.every((r) => selectedIds.has(rowId(r)));
    };
    syncAllChk();

    allChk?.addEventListener('change', (e) => {
      ordered.forEach((r) => {
        const id = rowId(r);
        if (e.target.checked) selectedIds.add(id);
        else selectedIds.delete(id);
      });
      $$('.dt-row-chk', container).forEach((cb) => {
        cb.checked = e.target.checked;
        cb.closest('tr')?.classList.toggle('is-selected', e.target.checked);
      });
      renderBulkBar();
    });

    $$('.dt-row-chk', container).forEach((cb) => {
      cb.addEventListener('change', () => {
        const id = Number(cb.value);
        if (cb.checked) selectedIds.add(id);
        else selectedIds.delete(id);
        cb.closest('tr')?.classList.toggle('is-selected', cb.checked);
        syncAllChk();
        renderBulkBar();
      });
    });

    $('[data-bulk-all]', container)?.addEventListener('click', () => {
      ordered.forEach((r) => selectedIds.add(rowId(r)));
      $$('.dt-row-chk', container).forEach((cb) => {
        cb.checked = true;
        cb.closest('tr')?.classList.add('is-selected');
      });
      syncAllChk();
      renderBulkBar();
    });

    $('[data-bulk-clear]', container)?.addEventListener('click', () => {
      selectedIds.clear();
      $$('.dt-row-chk', container).forEach((cb) => {
        cb.checked = false;
        cb.closest('tr')?.classList.remove('is-selected');
      });
      syncAllChk();
      renderBulkBar();
    });

    bulkActions.forEach((act) => {
      $(`[data-bulk-act="${act.id}"]`, container)?.addEventListener('click', () => {
        act.onClick(Array.from(selectedIds));
      });
    });
  }

  onAfterRender?.(container);
}
