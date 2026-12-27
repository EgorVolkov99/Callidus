import { $, $$, esc, fmtDate, sortRows, ICONS } from '../core/utils.js';
import { state, PROJ_VIEW_KEY, writeStorage, getIssuers } from '../core/state.js';
import { api } from '../core/api/index.js';
import { refreshTrashBadge } from '../core/bootstrap.js';
import { toast } from '../components/toast.js';
import { openModal, closeModal, openCascadeDeleteModal } from '../components/modal.js';
import { mountGliders, activateTrackButton } from '../components/seg_glider.js';
import { renderDataTable } from '../components/data_table.js';
import { renderMediaTile, renderCreateTile } from '../components/media_tile.js';

function countPackageNodes(nodes) {
  let total = 0;
  for (const n of nodes || []) total += 1 + countPackageNodes(n.children);
  return total;
}

export async function viewProjects(root) {
  let rawProjects = await api.listProjects();
  const orgMap = Object.fromEntries(state.organizations.map((o) => [o.id, o]));
  const selectedIds = new Set();
  let selectMode = false;
  let lastPickedIdx = null;

  root.innerHTML = `
    <div class="page-head">
      <div>
        <div class="micro-tag">01 · РЕЕСТР ПРОЕКТОВ</div>
        <h1 class="page-title">Проекты</h1>
        <p class="page-sub">Группировка систем, подсистем, оборудования, задач и комплектов документации</p>
      </div>
      <div class="actions-row">
        <div class="seg-track" id="projViewSeg">
          <span class="seg-glider"></span>
          <button type="button" class="${state.projView === 'tiles' ? 'is-active' : ''}" data-proj-view="tiles">Плитки</button>
          <button type="button" class="${state.projView === 'list' ? 'is-active' : ''}" data-proj-view="list">Список</button>
        </div>
        <button type="button" class="btn btn-ghost btn-select-mode" id="btnToggleProjSelect" title="Режим выделения плиток (или Ctrl+клик)">☑ Выбрать</button>
        <button type="button" class="btn btn-pine" id="btnImportProjPkg" title="Импорт JSON-пакета проекта">↑ Импорт пакета</button>
      </div>
    </div>
    <div id="projTileBulkBar" class="dt-bulk-bar glass-panel" style="border-radius:14px;margin-bottom:14px;" hidden>
      <span class="mono" id="projTileSelCount" style="font-weight:600;">Выбрано: 0 · Клик по плитке выбирает, Shift — диапазон</span>
      <div class="actions-row">
        <button type="button" class="btn btn-sm btn-danger" id="btnBulkDelProjTiles">${ICONS.DEL} В корзину</button>
        <button type="button" class="btn btn-sm btn-ghost" id="btnSelectAllProjTiles">Выбрать все</button>
        <button type="button" class="btn btn-sm btn-ghost" id="btnClearProjTiles">Снять выделение</button>
        <button type="button" class="btn btn-sm btn-pine" id="btnDoneProjSelect">Готово</button>
      </div>
    </div>
    <div id="projBody"></div>`;

  mountGliders(root);

  const reload = async () => {
    rawProjects = await api.listProjects();
    selectedIds.clear();
    selectMode = false;
    lastPickedIdx = null;
    await refreshTrashBadge();
    renderBody();
  };

  const triggerDelete = (ids) => {
    openCascadeDeleteModal({
      entityType: 'project',
      ids,
      title: ids.length > 1 ? `Удалить проекты (${ids.length} шт.)` : 'Удалить проект',
      async onConfirm(cascade) {
        if (ids.length === 1) await api.deleteProject(ids[0], cascade);
        else await api.bulkDeleteProjects(ids, cascade);
        toast(`Проектов перемещено в корзину: ${ids.length}`);
        await reload();
      },
    });
  };

  const syncTileBulkBar = () => {
    const bar = $('#projTileBulkBar', root);
    const toggleBtn = $('#btnToggleProjSelect', root);
    if (toggleBtn) {
      toggleBtn.hidden = state.projView !== 'tiles';
      toggleBtn.classList.toggle('is-active', selectMode);
      toggleBtn.textContent = selectMode ? '✓ Выбор активен' : '☑ Выбрать';
    }
    if (!bar) return;
    bar.hidden = state.projView !== 'tiles' || (!selectMode && selectedIds.size === 0);
    $('#projTileSelCount', root).textContent = selectedIds.size
      ? `Выбрано: ${selectedIds.size}`
      : 'Режим выделения — кликните по нужным плиткам (Shift для диапазона)';
    const delBtn = $('#btnBulkDelProjTiles', root);
    if (delBtn) delBtn.disabled = selectedIds.size === 0;
  };

  const renderBody = () => {
    const box = $('#projBody', root);
    const sortGetters = {
      code: (p) => p.code,
      name: (p) => p.name,
      plant: (p) => p.plant_name_rus || '',
      updated: (p) => p.updated_at || '',
    };
    const projects = sortRows(rawProjects, state.sortProj, sortGetters);
    syncTileBulkBar();

    if (state.projView === 'tiles') {
      box.innerHTML = `
        <div class="cards-grid ${selectMode ? 'is-selecting' : ''}" id="projCardsGrid">
          ${renderCreateTile({ id: 'btnTileNewProj', label: 'Новый проект' })}
          ${projects.map((p, idx) => {
            const cover = p.extra_config?.cover_path;
            const hash = p.extra_config?.cover_hash || Date.now();
            const org = orgMap[p.issuing_org_id];
            const tplLabel = [p.master_title || 'без шаблона', p.language || 'без языка'].join(' · ');
            return renderMediaTile({
              seed: `proj_${p.id}_${p.code}`,
              id: p.id,
              idx,
              openAttr: 'data-open-proj',
              photoUrl: cover ? `/api/projects/${p.id}/cover?v=${hash}` : '',
              stampNumber: String(idx + 1).padStart(2, '0'),
              topRightHtml: `<span class="badge">${esc(tplLabel)}</span>`,
              microTag: `${p.code}${org ? ` · ${org.short_name_rus || org.full_name_rus}` : ''}`,
              title: p.name,
              subtitle: p.plant_name_rus || p.description || 'Без описания объекта',
              selectable: true,
              selected: selectedIds.has(p.id),
              actionsHtml: `
                <label class="tile-act-btn" title="Загрузить обложку">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/></svg>
                  <input type="file" data-proj-cover="${p.id}" accept="image/png,image/jpeg,image/webp" hidden />
                </label>
                <button type="button" class="tile-act-btn" data-edit-proj="${p.id}" title="Изменить">${ICONS.EDIT}</button>
                <button type="button" class="tile-act-btn is-danger" data-del-proj="${p.id}" title="В корзину">${ICONS.DEL}</button>`,
            });
          }).join('')}
        </div>`;

      $('#btnTileNewProj', box)?.addEventListener('click', () => showProjectModal(null, reload));
      const toggleTileSelection = (id, idx, shiftKey = false) => {
        if (!selectMode) selectMode = true;
        if (shiftKey && lastPickedIdx !== null && lastPickedIdx !== idx) {
          const lo = Math.min(lastPickedIdx, idx);
          const hi = Math.max(lastPickedIdx, idx);
          for (let i = lo; i <= hi; i += 1) {
            if (projects[i]) selectedIds.add(projects[i].id);
          }
        } else {
          if (selectedIds.has(id)) selectedIds.delete(id);
          else selectedIds.add(id);
        }
        lastPickedIdx = idx;
        $('#projCardsGrid', box)?.classList.toggle('is-selecting', selectMode);
        $$('.media-tile[data-tile-id]', box).forEach((tile) => {
          tile.classList.toggle('is-selected', selectedIds.has(Number(tile.dataset.tileId)));
        });
        syncTileBulkBar();
      };

      $$('[data-tile-pick]', box).forEach((btn) => btn.addEventListener('click', (e) => {
        e.stopPropagation();
        toggleTileSelection(Number(btn.dataset.tilePick), Number(btn.dataset.tileIdx), e.shiftKey);
      }));
      $$('[data-open-proj]', box).forEach((el) => el.addEventListener('click', (e) => {
        const id = Number(el.dataset.openProj);
        const idx = Number(el.dataset.tileIdx);
        if (selectMode || e.ctrlKey || e.metaKey || e.shiftKey) {
          e.preventDefault();
          toggleTileSelection(id, idx, e.shiftKey);
          return;
        }
        location.hash = `#project/${id}`;
      }));
      $$('[data-proj-cover]', box).forEach((inp) => inp.addEventListener('change', async (e) => {
        const f = e.target.files?.[0];
        if (!f) return;
        try {
          await api.uploadProjectCover(Number(inp.dataset.projCover), f);
          toast('Обложка проекта обновлена');
          await reload();
        } catch (err) { toast(err.message, 'err'); }
      }));
      $$('[data-edit-proj]', box).forEach((b) => b.addEventListener('click', () => {
        const p = rawProjects.find((x) => x.id === Number(b.dataset.editProj));
        showProjectModal(p, reload);
      }));
      $$('[data-del-proj]', box).forEach((b) => b.addEventListener('click', () => triggerDelete([Number(b.dataset.delProj)])));
    } else {
      renderDataTable(box, {
        rows: rawProjects,
        sortState: state.sortProj,
        sortGetters,
        selectable: true,
        selectedIds,
        toolbarLeftHtml: `<span class="micro-tag">ПРОЕКТОВ: ${rawProjects.length}</span>`,
        bulkActions: [{ id: 'del', label: `${ICONS.DEL} В корзину`, cls: 'btn-danger', onClick: (ids) => triggerDelete(ids) }],
        createRow: { label: 'Новый проект', onClick: () => showProjectModal(null, reload) },
        emptyText: 'Проектов пока нет.',
        columns: [
          { label: 'Код', sortKey: 'code', cls: 'mono', render: (p) => `<a class="row-link" href="#project/${p.id}">${esc(p.code)}</a>` },
          { label: 'Наименование', sortKey: 'name', render: (p) => `<strong>${esc(p.name)}</strong>` },
          { label: 'Объект / АЭС', sortKey: 'plant', cls: 'muted', render: (p) => esc(p.plant_name_rus || '—') },
          { label: 'Шаблон / Язык', cls: 'mono muted', render: (p) => `<span style="font-size:12px;">${esc(p.master_title || '—')} · ${esc(p.language || '—')}</span>` },
          { label: 'Обновлён', sortKey: 'updated', cls: 'mono muted', render: (p) => fmtDate(p.updated_at) },
          {
            label: '', cls: 'cell-actions', render: (p) => `
              <div class="actions-row">
                <a class="btn btn-sm btn-pine" href="#project/${p.id}">Открыть</a>
                <button type="button" class="btn btn-sm btn-ghost btn-sym" data-edit-proj="${p.id}" title="Изменить">${ICONS.EDIT}</button>
                <button type="button" class="btn btn-sm btn-danger btn-sym" data-del-proj="${p.id}" title="В корзину">${ICONS.DEL}</button>
              </div>`,
          },
        ],
        onRerender: renderBody,
        onAfterRender(wrap) {
          $$('[data-edit-proj]', wrap).forEach((b) => b.addEventListener('click', () => {
            const p = rawProjects.find((x) => x.id === Number(b.dataset.editProj));
            showProjectModal(p, reload);
          }));
          $$('[data-del-proj]', wrap).forEach((b) => b.addEventListener('click', () => triggerDelete([Number(b.dataset.delProj)])));
        },
      });
    }
  };

  $$('[data-proj-view]', root).forEach((b) => b.addEventListener('click', () => {
    state.projView = b.dataset.projView;
    writeStorage(PROJ_VIEW_KEY, state.projView);
    activateTrackButton($('#projViewSeg', root), b);
    renderBody();
  }));
  $('#btnBulkDelProjTiles', root).addEventListener('click', () => triggerDelete(Array.from(selectedIds)));
  $('#btnSelectAllProjTiles', root).addEventListener('click', () => { rawProjects.forEach((p) => selectedIds.add(p.id)); renderBody(); });
  $('#btnToggleProjSelect', root).addEventListener('click', () => {
    selectMode = !selectMode;
    if (!selectMode) { selectedIds.clear(); lastPickedIdx = null; }
    renderBody();
  });
  $('#btnClearProjTiles', root).addEventListener('click', () => { selectedIds.clear(); lastPickedIdx = null; renderBody(); });
  $('#btnDoneProjSelect', root).addEventListener('click', () => { selectMode = false; selectedIds.clear(); lastPickedIdx = null; renderBody(); });
  $('#btnImportProjPkg', root).addEventListener('click', () => showImportProjectPackageModal(reload));

  renderBody();
}

export function showProjectModal(existing, onDone) {
  const p = existing || {};
  const issuers = getIssuers();
  openModal({
    eyebrow: existing ? `РЕДАКТИРОВАНИЕ ПРОЕКТА ${p.code}` : 'НОВЫЙ ПРОЕКТ',
    title: existing ? 'Изменить реквизиты проекта' : 'Создание проекта',
    html: `
      <form id="frmProject" class="form-grid">
        <div class="field"><label>Код проекта *</label><input class="input mono" name="code" value="${esc(p.code || '')}" ${existing ? 'disabled' : 'required'} placeholder="AKKUYU_KPG" /></div>
        <div class="field"><label>Наименование *</label><input class="input" name="name" value="${esc(p.name || '')}" required placeholder="АЭС Аккую — Система 00KPG" /></div>
        <div class="field"><label>Шаблон оформления (опционально)</label>
          <select class="select" name="master_title">
            <option value="" ${!p.master_title ? 'selected' : ''}>— Не задан (назначать вручную) —</option>
            ${state.templates.masters.map((m) => `<option value="${esc(m)}" ${p.master_title === m ? 'selected' : ''}>${esc(m)}</option>`).join('')}
          </select>
        </div>
        <div class="field"><label>Язык документов (опционально)</label>
          <select class="select" name="language">
            <option value="" ${!p.language ? 'selected' : ''}>— Не задан (назначать вручную) —</option>
            ${state.templates.languages.map((l) => `<option value="${esc(l)}" ${p.language === l ? 'selected' : ''}>${esc(l)}</option>`).join('')}
          </select>
        </div>
        <div class="field span-2"><label>Выпускающая организация (штампы и подписанты)</label>
          <select class="select" name="issuing_org_id">
            <option value="">— По умолчанию из справочника —</option>
            ${issuers.map((o) => `<option value="${o.id}" ${String(p.issuing_org_id) === String(o.id) ? 'selected' : ''}>${esc(o.short_name_rus || o.full_name_rus)}</option>`).join('')}
          </select>
        </div>
        <div class="field"><label>Объект / АЭС (РУС)</label><input class="input" name="plant_name_rus" value="${esc(p.plant_name_rus || '')}" placeholder="АЭС «АККУЮ» (здания 1–4)" /></div>
        <div class="field"><label>Объект / АЭС (ENG)</label><input class="input" name="plant_name_eng" value="${esc(p.plant_name_eng || '')}" placeholder="AKKUYU NPP (buildings 1–4)" /></div>
        <div class="field span-2"><label>Описание</label><textarea class="textarea" name="description">${esc(p.description || '')}</textarea></div>
        <div class="modal-foot span-2">
          <button type="button" class="btn btn-ghost" id="cancelMod">Отмена</button>
          <button type="submit" class="btn btn-primary">${existing ? `${ICONS.EDIT} Сохранить` : `${ICONS.ADD} Создать`}</button>
        </div>
      </form>`,
    onMount(box) {
      $('#cancelMod', box).addEventListener('click', closeModal);
      $('#frmProject', box).addEventListener('submit', async (e) => {
        e.preventDefault();
        const raw = Object.fromEntries(new FormData(e.target).entries());
        raw.master_title = raw.master_title || null;
        raw.language = raw.language || null;
        raw.issuing_org_id = raw.issuing_org_id ? Number(raw.issuing_org_id) : null;
        try {
          if (existing) await api.updateProject(existing.id, raw);
          else await api.createProject(raw);
          closeModal();
          toast(existing ? 'Проект обновлён' : 'Проект создан');
          onDone?.();
        } catch (err) { toast(err.message, 'err'); }
      });
    },
  });
}

function showImportProjectPackageModal(onDone) {
  let parsedPkg = null;
  openModal({
    eyebrow: 'ПАКЕТНАЯ РЕГИСТРАЦИЯ ПРОЕКТА (.JSON)',
    title: 'Импорт пакета проекта и систем',
    html: `
      <form id="frmImpPkg" class="form-grid">
        <div class="field span-2"><label>Файл пакета проекта (.json) *</label><input class="input" type="file" id="inpPkgFile" accept=".json,application/json" required /></div>
        <div class="field span-2" id="pkgPreviewBox" hidden></div>
        <div class="field span-2"><label>Если проект с таким кодом уже существует</label>
          <select class="select" name="on_exists">
            <option value="merge">Дополнить / обновить существующий (Merge)</option>
            <option value="error">Отменить с ошибкой</option>
          </select>
        </div>
        <div class="modal-foot span-2">
          <button type="button" class="btn btn-ghost" id="cImpPkg">Отмена</button>
          <button type="submit" class="btn btn-primary" id="btnRunImpPkg" disabled>Импортировать</button>
        </div>
      </form>`,
    onMount(m) {
      $('#cImpPkg', m).addEventListener('click', closeModal);
      $('#inpPkgFile', m).addEventListener('change', async (e) => {
        const f = e.target.files?.[0];
        const prev = $('#pkgPreviewBox', m);
        const btn = $('#btnRunImpPkg', m);
        if (!f) { parsedPkg = null; prev.hidden = true; btn.disabled = true; return; }
        try {
          const obj = JSON.parse(await f.text());
          if (!obj?.project?.code || !obj?.project?.name) throw new Error('Отсутствует project.code / project.name');
          parsedPkg = obj;
          prev.hidden = false;
          prev.innerHTML = `<div class="kpi-box" style="font-size:13px;"><strong>${esc(obj.project.name)}</strong> <span class="badge badge-ok">${esc(obj.project.code)}</span> · Систем: <strong class="mono">${countPackageNodes(obj.systems || [])}</strong></div>`;
          btn.disabled = false;
        } catch (err) { parsedPkg = null; prev.hidden = true; btn.disabled = true; toast(err.message, 'err'); }
      });
      $('#frmImpPkg', m).addEventListener('submit', async (e) => {
        e.preventDefault();
        if (!parsedPkg) return;
        try {
          const res = await api.importProjectPackage(parsedPkg, new FormData(e.target).get('on_exists'));
          closeModal();
          toast(`Проект ${res.project_code}: систем +${res.systems_created}, обновлено ${res.systems_updated}`);
          onDone?.(res);
        } catch (err) { toast(err.message, 'err'); }
      });
    },
  });
}
