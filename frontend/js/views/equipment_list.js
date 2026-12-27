import { $, $$, esc, sortRows, ICONS } from '../core/utils.js';
import { state, EQ_VIEW_KEY, writeStorage } from '../core/state.js';
import { api } from '../core/api/index.js';
import { refreshTrashBadge } from '../core/bootstrap.js';
import { toast } from '../components/toast.js';
import { openCascadeDeleteModal } from '../components/modal.js';
import { mountGliders, activateTrackButton } from '../components/seg_glider.js';
import { renderDataTable } from '../components/data_table.js';
import { renderMediaTile, renderCreateTile } from '../components/media_tile.js';
import {
  showEquipmentDetailModal,
  showEquipmentModal,
  showImportEquipmentPackageModal,
} from './equipment_modal.js';

export async function viewEquipment(root, initialQuery = '') {
  let currentQuery = initialQuery;
  let rawList = await api.listEquipment(currentQuery);
  const selectedIds = new Set();
  let selectMode = false;
  let lastPickedIdx = null;

  root.innerHTML = `
    <div class="page-head">
      <div>
        <div class="micro-tag">02 · ГЛОБАЛЬНЫЙ КАТАЛОГ ИЗДЕЛИЙ</div>
        <h1 class="page-title">Оборудование</h1>
        <p class="page-sub">Единый справочник изделий, фото, обозначения КД и применяемость по ГОСТ 2.501</p>
      </div>
      <div class="actions-row">
        <div class="seg-track" id="eqViewSeg">
          <span class="seg-glider"></span>
          <button type="button" class="${state.eqView === 'tiles' ? 'is-active' : ''}" data-eq-view="tiles">Плитки</button>
          <button type="button" class="${state.eqView === 'list' ? 'is-active' : ''}" data-eq-view="list">Список</button>
        </div>
        <button type="button" class="btn btn-ghost btn-select-mode" id="btnToggleEqSelect" title="Режим выделения плиток (или Ctrl+клик)">☑ Выбрать</button>
        <button type="button" class="btn btn-pine" id="btnImpEqPkg">↑ Импорт комплекта</button>
      </div>
    </div>

    <div id="eqTileToolbar" class="toolbar">
      <div class="toolbar-left">
        <input class="input" id="eqSearch" type="search" value="${esc(currentQuery)}" placeholder="Поиск по названию, обозначению, модели..." style="min-width:260px;" />
        <button type="button" class="btn btn-sm btn-ghost" id="btnEqSearch">Найти</button>
      </div>
      <span class="mono muted" id="eqCountLbl" style="font-size:12px;">Изделий: ${rawList.length}</span>
    </div>

    <div id="eqTileBulkBar" class="dt-bulk-bar glass-panel" style="border-radius:14px;margin-bottom:14px;" hidden>
      <span class="mono" id="eqTileSelCount" style="font-weight:600;">Выбрано: 0</span>
      <div class="actions-row">
        <button type="button" class="btn btn-sm btn-danger" id="btnBulkDelEqTiles">${ICONS.DEL} В корзину</button>
        <button type="button" class="btn btn-sm btn-ghost" id="btnSelectAllEqTiles">Выбрать все</button>
        <button type="button" class="btn btn-sm btn-ghost" id="btnClearEqTiles">Снять выделение</button>
        <button type="button" class="btn btn-sm btn-pine" id="btnDoneEqSelect">Готово</button>
      </div>
    </div>

    <div id="eqBody"></div>`;

  mountGliders(root);

  const reloadAndRender = async () => {
    rawList = await api.listEquipment(currentQuery);
    selectedIds.clear();
    selectMode = false;
    lastPickedIdx = null;
    $('#eqCountLbl', root).textContent = `Изделий: ${rawList.length}`;
    await refreshTrashBadge();
    renderBody();
  };

  const triggerDelete = (ids) => {
    openCascadeDeleteModal({
      entityType: 'equipment',
      ids,
      title: ids.length > 1 ? `Удалить изделия (${ids.length} шт.)` : 'Удалить изделие',
      async onConfirm(cascade) {
        if (ids.length === 1) await api.deleteEquipment(ids[0], cascade);
        else await api.bulkDeleteEquipment(ids, cascade);
        toast(`Изделий перемещено в корзину: ${ids.length}`);
        await reloadAndRender();
      },
    });
  };

  const syncTileBulkBar = () => {
    const bar = $('#eqTileBulkBar', root);
    const toggleBtn = $('#btnToggleEqSelect', root);
    if (toggleBtn) {
      toggleBtn.hidden = state.eqView !== 'tiles';
      toggleBtn.classList.toggle('is-active', selectMode);
      toggleBtn.textContent = selectMode ? '✓ Выбор активен' : '☑ Выбрать';
    }
    if (!bar) return;
    bar.hidden = state.eqView !== 'tiles' || (!selectMode && selectedIds.size === 0);
    $('#eqTileSelCount', root).textContent = selectedIds.size
      ? `Выбрано: ${selectedIds.size}`
      : 'Режим выделения — кликните по нужным плиткам (Shift для диапазона)';
    const delBtn = $('#btnBulkDelEqTiles', root);
    if (delBtn) delBtn.disabled = selectedIds.size === 0;
  };

  const renderBody = () => {
    const box = $('#eqBody', root);
    const sortGetters = {
      name: (x) => x.name_rus,
      brand: (x) => x.brand || x.manufacturer?.short_name_rus || '',
      model: (x) => x.model,
      kd: (x) => x.kd_designation || x.okpd_code || '',
    };
    const list = sortRows(rawList, state.sortEq, sortGetters);
    syncTileBulkBar();

    if (state.eqView === 'tiles') {
      box.innerHTML = `
        <div class="cards-grid ${selectMode ? 'is-selecting' : ''}" id="eqCardsGrid">
          ${renderCreateTile({ id: 'btnTileNewEq', label: 'Новое изделие' })}
          ${list.map((eq, idx) => renderMediaTile({
            seed: `eq_${eq.id}_${eq.kd_designation || eq.name_rus}`,
            id: eq.id,
            idx,
            openAttr: 'data-open-eq',
            photoUrl: eq.image_path ? `/api/equipment/${eq.id}/image?t=${Date.now()}` : '',
            stampNumber: String(idx + 1).padStart(2, '0'),
            topRightHtml: eq.kd_designation ? `<span class="badge" title="${esc(eq.kd_designation)}">${esc(eq.kd_designation)}</span>` : '',
            microTag: `${eq.brand || eq.manufacturer?.short_name_rus || 'ОБОРУДОВАНИЕ'} · ${eq.model || '—'}`,
            title: eq.name_rus,
            subtitle: eq.name_eng || (eq.supplier ? `Поставщик: ${eq.supplier.short_name_rus || eq.supplier.full_name_rus}` : ''),
            selectable: true,
            selected: selectedIds.has(eq.id),
            actionsHtml: `
              <label class="tile-act-btn" title="Загрузить фото">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/></svg>
                <input type="file" data-eq-photo="${eq.id}" accept="image/png,image/jpeg,image/webp" hidden />
              </label>
              <button type="button" class="tile-act-btn" data-eq-edit="${eq.id}" title="Изменить">${ICONS.EDIT}</button>
              <button type="button" class="tile-act-btn is-danger" data-eq-del="${eq.id}" title="В корзину">${ICONS.DEL}</button>`,
          })).join('')}
        </div>`;

      $('#btnTileNewEq', box)?.addEventListener('click', () => showEquipmentModal(null, reloadAndRender));
      const toggleTileSelection = (id, idx, shiftKey = false) => {
        if (!selectMode) selectMode = true;
        if (shiftKey && lastPickedIdx !== null && lastPickedIdx !== idx) {
          const lo = Math.min(lastPickedIdx, idx);
          const hi = Math.max(lastPickedIdx, idx);
          for (let i = lo; i <= hi; i += 1) {
            if (list[i]) selectedIds.add(list[i].id);
          }
        } else {
          if (selectedIds.has(id)) selectedIds.delete(id);
          else selectedIds.add(id);
        }
        lastPickedIdx = idx;
        $('#eqCardsGrid', box)?.classList.toggle('is-selecting', selectMode);
        $$('.media-tile[data-tile-id]', box).forEach((tile) => {
          tile.classList.toggle('is-selected', selectedIds.has(Number(tile.dataset.tileId)));
        });
        syncTileBulkBar();
      };

      $$('[data-tile-pick]', box).forEach((btn) => btn.addEventListener('click', (e) => {
        e.stopPropagation();
        toggleTileSelection(Number(btn.dataset.tilePick), Number(btn.dataset.tileIdx), e.shiftKey);
      }));
      $$('[data-open-eq]', box).forEach((el) => el.addEventListener('click', (e) => {
        const id = Number(el.dataset.openEq);
        const idx = Number(el.dataset.tileIdx);
        if (selectMode || e.ctrlKey || e.metaKey || e.shiftKey) {
          e.preventDefault();
          toggleTileSelection(id, idx, e.shiftKey);
          return;
        }
        showEquipmentDetailModal(id, reloadAndRender);
      }));
      $$('[data-eq-photo]', box).forEach((inp) => inp.addEventListener('change', async (e) => {
        const f = e.target.files?.[0];
        if (!f) return;
        try {
          await api.uploadEquipmentImage(Number(inp.dataset.eqPhoto), f);
          toast('Фото изделия обновлено');
          await reloadAndRender();
        } catch (err) { toast(err.message, 'err'); }
      }));
      $$('[data-eq-edit]', box).forEach((b) => b.addEventListener('click', () => {
        const item = rawList.find((x) => x.id === Number(b.dataset.eqEdit));
        showEquipmentModal(item, reloadAndRender);
      }));
      $$('[data-eq-del]', box).forEach((b) => b.addEventListener('click', () => triggerDelete([Number(b.dataset.eqDel)])));
    } else {
      renderDataTable(box, {
        rows: rawList,
        sortState: state.sortEq,
        sortGetters,
        selectable: true,
        selectedIds,
        toolbarLeftHtml: `<span class="micro-tag">ИЗДЕЛИЙ: ${rawList.length}</span>`,
        bulkActions: [{ id: 'del', label: `${ICONS.DEL} В корзину`, cls: 'btn-danger', onClick: (ids) => triggerDelete(ids) }],
        createRow: { label: 'Новое изделие', onClick: () => showEquipmentModal(null, reloadAndRender) },
        emptyText: 'Изделия не найдены.',
        columns: [
          {
            label: 'Наименование (РУС / ENG)', sortKey: 'name', render: (eq) => `
              <a href="javascript:void(0)" class="row-link" data-open-eq="${eq.id}">${esc(eq.name_rus)}</a>
              ${eq.name_eng ? `<div class="muted" style="font-size:12px;">${esc(eq.name_eng)}</div>` : ''}`,
          },
          { label: 'Бренд / Изготовитель', sortKey: 'brand', render: (eq) => esc(eq.brand || eq.manufacturer?.short_name_rus || '—') },
          { label: 'Модель', sortKey: 'model', cls: 'mono', render: (eq) => esc(eq.model || '—') },
          { label: 'Обозначение', sortKey: 'kd', cls: 'mono', render: (eq) => esc(eq.kd_designation || '—') },
          {
            label: '', cls: 'cell-actions', render: (eq) => `
              <div class="actions-row">
                <button type="button" class="btn btn-sm btn-pine" data-open-eq="${eq.id}">Карточка</button>
                <button type="button" class="btn btn-sm btn-ghost btn-sym" data-eq-edit="${eq.id}" title="Изменить">${ICONS.EDIT}</button>
                <button type="button" class="btn btn-sm btn-danger btn-sym" data-eq-del="${eq.id}" title="В корзину">${ICONS.DEL}</button>
              </div>`,
          },
        ],
        onRerender: renderBody,
        onAfterRender(wrap) {
          $$('[data-open-eq]', wrap).forEach((el) => el.addEventListener('click', () =>
            showEquipmentDetailModal(Number(el.dataset.openEq), reloadAndRender)
          ));
          $$('[data-eq-edit]', wrap).forEach((b) => b.addEventListener('click', () => {
            const item = rawList.find((x) => x.id === Number(b.dataset.eqEdit));
            showEquipmentModal(item, reloadAndRender);
          }));
          $$('[data-eq-del]', wrap).forEach((b) => b.addEventListener('click', () => triggerDelete([Number(b.dataset.eqDel)])));
        },
      });
    }
  };

  $$('[data-eq-view]', root).forEach((b) => b.addEventListener('click', () => {
    state.eqView = b.dataset.eqView;
    writeStorage(EQ_VIEW_KEY, state.eqView);
    activateTrackButton($('#eqViewSeg', root), b);
    renderBody();
  }));
  const doSearch = () => { currentQuery = $('#eqSearch', root).value.trim(); reloadAndRender(); };
  $('#btnEqSearch', root).addEventListener('click', doSearch);
  $('#eqSearch', root).addEventListener('keydown', (e) => { if (e.key === 'Enter') doSearch(); });
  $('#btnBulkDelEqTiles', root).addEventListener('click', () => triggerDelete(Array.from(selectedIds)));
  $('#btnSelectAllEqTiles', root).addEventListener('click', () => { rawList.forEach((eq) => selectedIds.add(eq.id)); renderBody(); });
  $('#btnToggleEqSelect', root).addEventListener('click', () => {
    selectMode = !selectMode;
    if (!selectMode) { selectedIds.clear(); lastPickedIdx = null; }
    renderBody();
  });
  $('#btnClearEqTiles', root).addEventListener('click', () => { selectedIds.clear(); lastPickedIdx = null; renderBody(); });
  $('#btnDoneEqSelect', root).addEventListener('click', () => { selectMode = false; selectedIds.clear(); lastPickedIdx = null; renderBody(); });
  $('#btnImpEqPkg', root).addEventListener('click', () => showImportEquipmentPackageModal(null, reloadAndRender));

  renderBody();
}
