import { $, $$, esc, buildSystemOptions, ICONS } from '../core/utils.js';
import { state, TASK_STATUS_LABELS, TASK_TYPE_LABELS, getIssuers } from '../core/state.js';
import { api } from '../core/api/index.js';
import { toast } from '../components/toast.js';
import { openModal, closeModal } from '../components/modal.js';
import { mountGliders, activateTrackButton } from '../components/seg_glider.js';
import { openGenerateModal } from '../components/generate_modal.js';
import { openQueueDrawer } from '../components/queue_drawer.js';
import { showTaskLintModal } from '../quality_views.js';

const PRESETS = {
  base9: ['passport', 'manual', 'tk', 'toir', 'kttd', 'zik', 'zk', 'mk', 'vrk'],
  ed: ['passport', 'manual', 've'],
  rd: ['rk', 'tk', 'ts', 'toir', 'kttd', 'zik', 'zk', 'mk', 'vrk'],
  all12: null,
};

let matrixPreset = 'base9';
let matrixCompact = false;

export async function viewTaskMatrix(root, taskId) {
  const data = await api.getTaskMatrix(taskId);
  const { task, project, columns, rows, documents } = data;
  state.selectedMatrixRows.clear();
  state.selectedMatrixDocs.clear();

  if (state.showAllMatrixCols) matrixPreset = 'all12';

  const kdGroups = Array.from(new Set(rows.map((r) => r.group_code).filter(Boolean))).sort();
  if (state.matrixGroupFilter && !kdGroups.includes(state.matrixGroupFilter)) {
    state.matrixGroupFilter = '';
  }

  const taskMetaHint = [
    task.master_title_override ? `Шаблон: ${task.master_title_override}` : '',
    task.language_override ? `Язык: ${task.language_override}` : '',
  ].filter(Boolean).join(' · ');

  root.innerHTML = `
    <div class="page-head">
      <div>
        <div class="breadcrumbs">
          <a href="#projects">Проекты</a><span>/</span>
          <a href="#project/${project.id}">${esc(project.code)}</a><span>/</span>
          <a href="#tasks">Задачи</a><span>/</span><span>#${task.id}</span>
        </div>
        <h1 class="page-title">${esc(task.title)}</h1>
        <p class="page-sub">
          Матрица комплектности · KKS: <strong class="mono">${rows.length}</strong> · Документов: <strong class="mono">${documents.length}</strong>
          ${taskMetaHint ? ` · <span class="mono">${esc(taskMetaHint)}</span>` : ''}
        </p>
      </div>
      <div class="actions-row">
        <select class="select" id="taskStatusSel" style="width:auto;">
          ${Object.entries(TASK_STATUS_LABELS).map(([k, v]) => `<option value="${k}" ${task.status === k ? 'selected' : ''}>${v}</option>`).join('')}
        </select>
        <button type="button" class="btn btn-ghost btn-sym" id="btnEditTaskMeta" title="Настройки задачи (шаблон, язык, срок)">${ICONS.EDIT}</button>
        <button type="button" class="btn btn-pine" id="btnTaskAddEq">${ICONS.ADD} Оборудование</button>
        <button type="button" class="btn btn-ghost" id="btnFanoutPs">${ICONS.ADD} Серия ПС</button>
        <button type="button" class="btn btn-ghost" id="btnGroupDoc">${ICONS.ADD} Групповой док.</button>
        <button type="button" class="btn btn-ghost" id="btnLintTask">✓ Линтер</button>
        <button type="button" class="btn btn-ember" id="btnGenTask">▶ Сгенерировать</button>
      </div>
    </div>

    <section class="dt-shell">
      <span class="hud-tl"></span><span class="hud-br"></span>
      <div class="dt-panel">
        <div class="dt-panel-left">
          <div class="seg-track" id="mxModeSeg">
            <span class="seg-glider"></span>
            <button type="button" class="${state.matrixGroupMode === 'kd' ? 'is-active' : ''}" data-mx-mode="kd">По КД</button>
            <button type="button" class="${state.matrixGroupMode === 'kks' ? 'is-active' : ''}" data-mx-mode="kks">По KKS (${rows.length})</button>
          </div>

          <div class="seg-track" id="mxPresetSeg" title="Состав отображаемых колонок матрицы">
            <span class="seg-glider"></span>
            <button type="button" class="${matrixPreset === 'base9' ? 'is-active' : ''}" data-mx-preset="base9">Базовые 9</button>
            <button type="button" class="${matrixPreset === 'ed' ? 'is-active' : ''}" data-mx-preset="ed">ЭД</button>
            <button type="button" class="${matrixPreset === 'rd' ? 'is-active' : ''}" data-mx-preset="rd">РД</button>
            <button type="button" class="${matrixPreset === 'all12' ? 'is-active' : ''}" data-mx-preset="all12">Все 12</button>
          </div>

          ${kdGroups.length ? `
            <select class="select" id="mxGroupFilter" style="width:auto;min-width:155px;">
              <option value="">Все группы (${kdGroups.length})</option>
              ${kdGroups.map((g) => `<option value="${esc(g)}" ${state.matrixGroupFilter === g ? 'selected' : ''}>${esc(g)}</option>`).join('')}
            </select>` : ''}
        </div>
        <div class="dt-panel-right">
          <button type="button" class="btn btn-sm btn-pine" id="btnBatchContentImp">↑ Пакет JSON</button>
          <label style="display:inline-flex;align-items:center;gap:5px;font-size:12px;color:var(--ink-muted);cursor:pointer;">
            <input type="checkbox" id="chkAllCols" ${matrixPreset === 'all12' ? 'checked' : ''} /> Все 12 типов
          </label>
          <label style="display:inline-flex;align-items:center;gap:5px;font-size:12px;color:var(--ink-muted);cursor:pointer;">
            <input type="checkbox" id="chkCompactMx" ${matrixCompact ? 'checked' : ''} /> Компактно
          </label>
          <button type="button" class="btn btn-sm btn-ghost" id="btnSelectAllDocs">Выбрать док.</button>
        </div>
      </div>
      <div id="mxTableWrap" class="mx-scroll"></div>
    </section>`;

  mountGliders(root);

  const cellDocsForPeIds = (peIds, docType) => {
    const idSet = new Set(peIds);
    return documents.filter((d) => d.doc_type === docType && d.project_equipment_ids.some((id) => idSet.has(id)));
  };

  const renderMatrixTable = () => {
    const wrap = $('#mxTableWrap', root);
    const allowedCodes = PRESETS[matrixPreset];
    const visibleCols = allowedCodes ? columns.filter((c) => allowedCodes.includes(c.code)) : columns;
    const filteredRows = state.matrixGroupFilter ? rows.filter((r) => r.group_code === state.matrixGroupFilter) : rows;

    if (!filteredRows.length) {
      wrap.innerHTML = `<div class="empty-state" style="margin:14px;">Оборудование не найдено. Нажмите «${ICONS.ADD} Оборудование».</div>`;
      return;
    }

    let displayRows = [];
    if (state.matrixGroupMode === 'kd') {
      const byEq = new Map();
      for (const r of filteredRows) {
        if (!byEq.has(r.equipment_id)) {
          byEq.set(r.equipment_id, { ...r, pe_ids: [], kks_list: [], systems: new Set() });
        }
        const entry = byEq.get(r.equipment_id);
        entry.pe_ids.push(r.project_equipment_id);
        if (r.kks_code) entry.kks_list.push(r.kks_code);
        const sp = [r.system_parent_code, r.system_code].filter(Boolean).join(' / ');
        if (sp) entry.systems.add(sp);
      }
      displayRows = Array.from(byEq.values());
    } else {
      displayRows = filteredRows.map((r) => ({
        ...r,
        pe_ids: [r.project_equipment_id],
        kks_list: r.kks_code ? [r.kks_code] : [],
        systems: new Set([[r.system_parent_code, r.system_code].filter(Boolean).join(' / ')].filter(Boolean)),
      }));
    }

    wrap.innerHTML = `
      <table class="matrix-table ${matrixCompact ? 'is-compact' : ''}">
        <thead><tr>
          <th class="sticky-col">
            <label style="display:inline-flex;align-items:center;gap:7px;cursor:pointer;">
              <input type="checkbox" id="chkAllRows" />
              ${state.matrixGroupMode === 'kd' ? `Типоразмер КД (${displayRows.length})` : `Оборудование KKS (${displayRows.length})`}
            </label>
          </th>
          ${visibleCols.map((c) => `<th title="${esc(c.default_name_rus)}">${esc(c.short_label)}</th>`).join('')}
        </tr></thead>
        <tbody>
          ${displayRows.map((item) => {
            const peIdsAttr = item.pe_ids.join(',');
            const sysArr = Array.from(item.systems);
            const allRowSel = item.pe_ids.every((id) => state.selectedMatrixRows.has(id));
            const titleHtml = state.matrixGroupMode === 'kd'
              ? `<div class="mono" style="font-weight:600;color:var(--brand-ember-text);">${esc(item.kd_designation || `Изделие #${item.equipment_id}`)} <span class="badge badge-info" style="font-size:10px;">${item.kks_list.length} KKS</span></div>
                 <div style="font-weight:600;color:var(--ink-heading);">${esc(item.equipment_name_rus)}</div>`
              : `<div class="mono" style="font-weight:600;color:var(--brand-ember-text);">${esc(item.kks_list[0] || `Поз. #${item.pe_ids[0]}`)} ${sysArr[0] ? `<span class="badge" style="font-size:10px;">${esc(sysArr[0])}</span>` : ''}</div>
                 <div style="font-weight:600;color:var(--ink-heading);">${esc(item.equipment_name_rus)}</div>`;
            return `
              <tr>
                <td class="sticky-col">
                  <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:8px;">
                    <label style="display:flex;align-items:flex-start;gap:8px;cursor:pointer;">
                      <input type="checkbox" class="row-chk" data-pe-ids="${peIdsAttr}" ${allRowSel ? 'checked' : ''} style="margin-top:3px;" />
                      <div>${titleHtml}</div>
                    </label>
                    <button type="button" class="icon-btn is-danger" title="Убрать из задачи" data-rm-pe-ids="${peIdsAttr}">${ICONS.DEL}</button>
                  </div>
                </td>
                ${visibleCols.map((c) => {
                  const list = cellDocsForPeIds(item.pe_ids, c.code);
                  if (!list.length) {
                    return `<td class="mx-cell"><button type="button" class="mx-add" data-reg-pe-ids="${peIdsAttr}" data-reg-kks="${esc(item.kks_list[0] || '')}" data-reg-type="${c.code}" title="Создать ${esc(c.short_label)}">${ICONS.ADD}</button></td>`;
                  }
                  return `<td class="mx-cell">${list.map((d) => {
                    const v = d.current_version;
                    const st = (d.needs_rebuild || d.template_outdated) ? 'st-warn' : (v && (v.has_pdf || v.has_docx) ? 'st-ok' : 'st-draft');
                    const icon = st === 'st-ok' ? '✓' : (st === 'st-warn' ? '▲' : '○');
                    const checked = state.selectedMatrixDocs.has(d.document_id) ? 'checked' : '';
                    return `
                      <span style="display:inline-flex;align-items:center;gap:3px;">
                        <input type="checkbox" class="mx-doc-check" value="${d.document_id}" ${checked} />
                        <a class="mx-doc-pill ${st}" href="#document/${d.document_id}" title="${esc(d.designation || d.doc_type)}">
                          <span>v${v?.version_num || 1} ${icon}</span>
                          ${d.is_group ? `<span style="opacity:.75;">×${d.project_equipment_ids.length}</span>` : ''}
                        </a>
                      </span>`;
                  }).join('')}</td>`;
                }).join('')}
              </tr>`;
          }).join('')}
        </tbody>
      </table>`;

    $('#chkAllRows', wrap)?.addEventListener('change', (e) => {
      $$('.row-chk', wrap).forEach((cb) => {
        cb.checked = e.target.checked;
        cb.dataset.peIds.split(',').map(Number).forEach((id) => {
          if (cb.checked) state.selectedMatrixRows.add(id); else state.selectedMatrixRows.delete(id);
        });
      });
    });
    $$('.row-chk', wrap).forEach((cb) => cb.addEventListener('change', () => {
      cb.dataset.peIds.split(',').map(Number).forEach((id) => {
        if (cb.checked) state.selectedMatrixRows.add(id); else state.selectedMatrixRows.delete(id);
      });
    }));
    $$('.mx-doc-check', wrap).forEach((cb) => cb.addEventListener('change', () => {
      const id = Number(cb.value);
      $$(`.mx-doc-check[value="${id}"]`, wrap).forEach((el) => { el.checked = cb.checked; });
      if (cb.checked) state.selectedMatrixDocs.add(id); else state.selectedMatrixDocs.delete(id);
    }));
    $$('[data-rm-pe-ids]', wrap).forEach((btn) => btn.addEventListener('click', async () => {
      const ids = btn.dataset.rmPeIds.split(',').map(Number);
      if (ids.length > 1 && !confirm(`Убрать ${ids.length} позиций из задачи?`)) return;
      try {
        for (const id of ids) await api.removeTaskEquipment(taskId, id);
        toast(`Убрано из задачи: ${ids.length}`);
        viewTaskMatrix(root, taskId);
      } catch (e) { toast(e.message, 'err'); }
    }));
    $$('[data-reg-pe-ids]', wrap).forEach((btn) => btn.addEventListener('click', () => {
      const ids = btn.dataset.regPeIds.split(',').map(Number);
      const isGrp = ids.length > 1;
      showRegisterDocModal(taskId, btn.dataset.regType, ids, isGrp ? '' : (btn.dataset.regKks || ''), () => viewTaskMatrix(root, taskId), isGrp);
    }));
  };

  $$('[data-mx-mode]', root).forEach((b) => b.addEventListener('click', () => {
    state.matrixGroupMode = b.dataset.mxMode;
    activateTrackButton($('#mxModeSeg', root), b);
    renderMatrixTable();
  }));
  $$('[data-mx-preset]', root).forEach((b) => b.addEventListener('click', () => {
    matrixPreset = b.dataset.mxPreset;
    state.showAllMatrixCols = matrixPreset === 'all12';
    const chk = $('#chkAllCols', root);
    if (chk) chk.checked = state.showAllMatrixCols;
    activateTrackButton($('#mxPresetSeg', root), b);
    renderMatrixTable();
  }));
  $('#chkAllCols', root).addEventListener('change', (e) => {
    state.showAllMatrixCols = e.target.checked;
    matrixPreset = e.target.checked ? 'all12' : 'base9';
    const targetBtn = $(`[data-mx-preset="${matrixPreset}"]`, root);
    if (targetBtn) activateTrackButton($('#mxPresetSeg', root), targetBtn);
    renderMatrixTable();
  });
  $('#chkCompactMx', root).addEventListener('change', (e) => {
    matrixCompact = e.target.checked;
    renderMatrixTable();
  });
  $('#mxGroupFilter', root)?.addEventListener('change', (e) => { state.matrixGroupFilter = e.target.value; renderMatrixTable(); });
  $('#taskStatusSel', root).addEventListener('change', async (e) => {
    try { await api.updateTask(taskId, { status: e.target.value }); toast('Статус обновлён'); }
    catch (err) { toast(err.message, 'err'); }
  });
  $('#btnSelectAllDocs', root).addEventListener('click', () => {
    const visibleChecks = $$('.mx-doc-check', root);
    const visibleIds = Array.from(new Set(visibleChecks.map((cb) => Number(cb.value))));
    const allSel = visibleIds.length > 0 && visibleIds.every((id) => state.selectedMatrixDocs.has(id));
    visibleIds.forEach((id) => { if (allSel) state.selectedMatrixDocs.delete(id); else state.selectedMatrixDocs.add(id); });
    visibleChecks.forEach((cb) => { cb.checked = !allSel; });
  });

  // Редактирование параметров задачи (включая шаблон/язык/организацию задачи — А5)
  $('#btnEditTaskMeta', root).addEventListener('click', () => {
    const issuers = getIssuers();
    openModal({
      eyebrow: `ЗАДАЧА #${task.id}`,
      title: 'Настройки задачи',
      html: `
        <form id="frmEditTask" class="form-grid">
          <div class="field span-2"><label>Название *</label><input class="input" name="title" required value="${esc(task.title)}" /></div>
          <div class="field"><label>Тип</label>
            <select class="select" name="task_type">${Object.entries(TASK_TYPE_LABELS).map(([k, v]) => `<option value="${k}" ${task.task_type === k ? 'selected' : ''}>${v}</option>`).join('')}</select>
          </div>
          <div class="field"><label>Срок</label><input class="input mono" type="date" name="due_date" value="${esc(task.due_date || '')}" /></div>
          <div class="field"><label>Шаблон задачи</label>
            <select class="select" name="master_title_override">
              <option value="">По проекту</option>
              ${state.templates.masters.map((m) => `<option value="${esc(m)}" ${task.master_title_override === m ? 'selected' : ''}>${esc(m)}</option>`).join('')}
            </select>
          </div>
          <div class="field"><label>Язык задачи</label>
            <select class="select" name="language_override">
              <option value="">По проекту</option>
              ${state.templates.languages.map((l) => `<option value="${esc(l)}" ${task.language_override === l ? 'selected' : ''}>${esc(l)}</option>`).join('')}
            </select>
          </div>
          <div class="field span-2"><label>Выпускающая организация</label>
            <select class="select" name="issuing_org_override_id">
              <option value="">По проекту</option>
              ${issuers.map((o) => `<option value="${o.id}" ${String(task.issuing_org_override_id) === String(o.id) ? 'selected' : ''}>${esc(o.short_name_rus || o.full_name_rus)}</option>`).join('')}
            </select>
          </div>
          <div class="field span-2"><label>Описание</label><textarea class="textarea" name="description">${esc(task.description || '')}</textarea></div>
          <div class="modal-foot span-2"><button type="button" class="btn btn-ghost" id="cEdT">Отмена</button><button type="submit" class="btn btn-primary">Сохранить</button></div>
        </form>`,
      onMount(m) {
        $('#cEdT', m).addEventListener('click', closeModal);
        $('#frmEditTask', m).addEventListener('submit', async (e) => {
          e.preventDefault();
          const fd = new FormData(e.target);
          try {
            await api.updateTask(taskId, {
              title: fd.get('title'),
              task_type: fd.get('task_type'),
              due_date: fd.get('due_date') || null,
              master_title_override: fd.get('master_title_override') || null,
              language_override: fd.get('language_override') || null,
              issuing_org_override_id: fd.get('issuing_org_override_id') ? Number(fd.get('issuing_org_override_id')) : null,
              description: fd.get('description') || '',
            });
            closeModal(); toast('Задача обновлена'); viewTaskMatrix(root, taskId);
          } catch (err) { toast(err.message, 'err'); }
        });
      },
    });
  });

  // Пакетная загрузка JSON из NotebookLM
  $('#btnBatchContentImp', root).addEventListener('click', () => {
    let batchPayload = null;
    openModal({
      eyebrow: `ЗАДАЧА #${taskId} · NOTEBOOKLM → CALLIDUS`,
      title: 'Пакетная загрузка разделов JSON',
      html: `
        <form id="frmBatchJson" class="form-grid">
          <div class="field span-2">
            <label>Файл пакетного ответа NotebookLM (.json) *</label>
            <input class="input" type="file" id="inpBatchJson" accept=".json,application/json" required />
            <div class="muted" style="font-size:12px;">Формат: <span class="mono">{"items": [{"designation": "...", "user_content_json": {...}}]}</span></div>
          </div>
          <div class="field span-2" id="batchJsonHint" hidden></div>
          <div class="modal-foot span-2"><button type="button" class="btn btn-ghost" id="cBatchJson">Отмена</button><button type="submit" class="btn btn-primary" id="btnRunBatchJson" disabled>Загрузить</button></div>
        </form>`,
      onMount(m) {
        $('#cBatchJson', m).addEventListener('click', closeModal);
        $('#inpBatchJson', m).addEventListener('change', async (e) => {
          const f = e.target.files?.[0];
          const hint = $('#batchJsonHint', m);
          const btn = $('#btnRunBatchJson', m);
          if (!f) { batchPayload = null; hint.hidden = true; btn.disabled = true; return; }
          try {
            const raw = JSON.parse(await f.text());
            const items = Array.isArray(raw) ? raw : raw.items;
            if (!Array.isArray(items) || !items.length) throw new Error('Нужен непустой массив items');
            batchPayload = { items, create_new_version_if_approved: true };
            hint.hidden = false;
            hint.innerHTML = `<div class="kpi-box" style="font-size:13px;">Найдено документов: <strong class="mono">${items.length}</strong></div>`;
            btn.disabled = false;
          } catch (err) { batchPayload = null; hint.hidden = true; btn.disabled = true; toast(err.message, 'err'); }
        });
        $('#frmBatchJson', m).addEventListener('submit', async (e) => {
          e.preventDefault();
          if (!batchPayload) return;
          try {
            const res = await api.importTaskContentBatch(taskId, batchPayload);
            closeModal();
            toast(`Обновлено документов: ${res.updated_documents}`);
            viewTaskMatrix(root, taskId);
          } catch (err) { toast(err.message, 'err'); }
        });
      },
    });
  });

  // Групповой документ: поле document_kks НЕ заполняется KKS оборудования (U15)
  $('#btnGroupDoc', root).addEventListener('click', () => {
    const selected = Array.from(state.selectedMatrixRows);
    if (!selected.length) { toast('Отметьте чекбоксами строки оборудования', 'warn'); return; }
    showRegisterDocModal(taskId, 'manual', selected, '', () => viewTaskMatrix(root, taskId), true);
  });

  $('#btnLintTask', root).addEventListener('click', () => showTaskLintModal(taskId, () => viewTaskMatrix(root, taskId)));
  $('#btnGenTask', root).addEventListener('click', () => {
    const chosenIds = Array.from(state.selectedMatrixDocs);
    openGenerateModal({
      eyebrow: `ГЕНЕРАЦИЯ ПАКЕТА · ЗАДАЧА #${taskId}`,
      title: chosenIds.length ? `Сгенерировать выбранные (${chosenIds.length} док.)` : `Сгенерировать все документы задачи (${documents.length})`,
      templates: state.templates,
      issuers: getIssuers(),
      defaultZip: true,
      async onSubmit(opts) {
        const res = await api.generateTask(taskId, { document_ids: chosenIds, ...opts });
        toast(`Поставлено в очередь: JOB #${res.job_id}`);
        openQueueDrawer(res.job_id);
      },
    });
  });

  $('#btnTaskAddEq', root).addEventListener('click', async () => {
    const [allProjEq, catalog, systems] = await Promise.all([
      api.listProjectEquipment(project.id),
      api.listEquipment(),
      api.listProjectSystems(project.id),
    ]);
    const inTask = new Set(rows.map((r) => r.project_equipment_id));
    const available = allProjEq.filter((pe) => !inTask.has(pe.id));

    openModal({
      eyebrow: `ЗАДАЧА #${taskId} · ПРОЕКТ ${project.code}`,
      title: 'Добавить оборудование в задачу',
      html: `
        <div class="seg-track sub-tabs" id="addEqTabs">
          <span class="seg-glider"></span>
          <button type="button" class="${available.length ? 'is-active' : ''}" data-ae-tab="proj">Из проекта (${available.length})</button>
          <button type="button" class="${!available.length ? 'is-active' : ''}" data-ae-tab="cat">Из каталога (${catalog.length})</button>
        </div>
        <div id="aeTabProj" ${available.length ? '' : 'hidden'}>
          ${available.length ? `
            <form id="frmAddTE">
              <div style="max-height:240px;overflow-y:auto;display:flex;flex-direction:column;gap:6px;">
                ${available.map((pe) => `
                  <label class="glass-subpanel" style="display:flex;align-items:center;gap:8px;cursor:pointer;padding:7px 9px;">
                    <input type="checkbox" name="pe_ids" value="${pe.id}" checked />
                    <span class="mono" style="color:var(--brand-ember-text);">${esc(pe.kks_code || `#${pe.id}`)}</span>
                    <span>${esc(pe.equipment?.name_rus || '')}</span>
                  </label>`).join('')}
              </div>
              <div class="modal-foot"><button type="button" class="btn btn-ghost" data-cmod>Отмена</button><button type="submit" class="btn btn-primary">${ICONS.ADD} Добавить</button></div>
            </form>` : `<div class="empty-state">Все позиции проекта уже в задаче.</div>`}
        </div>
        <div id="aeTabCat" ${!available.length ? '' : 'hidden'}>
          <form id="frmAddCatTE" class="form-grid">
            <div class="field span-2"><label>Изделие *</label>
              <select class="select" name="equipment_id" required>
                ${catalog.map((eq) => `<option value="${eq.id}">${esc(eq.name_rus)} · ${esc(eq.kd_designation || eq.model)}</option>`).join('')}
              </select>
            </div>
            <div class="field span-2"><label>Система</label><select class="select" name="system_id">${buildSystemOptions(systems)}</select></div>
            <div class="field span-2"><label>KKS</label><textarea class="textarea mono" name="kks_raw" style="min-height:60px;"></textarea></div>
            <div class="modal-foot span-2"><button type="button" class="btn btn-ghost" data-cmod>Отмена</button><button type="submit" class="btn btn-primary">${ICONS.ADD} Привязать</button></div>
          </form>
        </div>`,
      onMount(m) {
        mountGliders(m);
        $$('[data-cmod]', m).forEach((b) => b.addEventListener('click', closeModal));
        $$('[data-ae-tab]', m).forEach((btn) => btn.addEventListener('click', () => {
          activateTrackButton($('#addEqTabs', m), btn);
          $('#aeTabProj', m).hidden = btn.dataset.aeTab !== 'proj';
          $('#aeTabCat', m).hidden = btn.dataset.aeTab !== 'cat';
        }));
        $('#frmAddTE', m)?.addEventListener('submit', async (e) => {
          e.preventDefault();
          const ids = new FormData(e.target).getAll('pe_ids').map(Number);
          try { await api.addTaskEquipment(taskId, ids); closeModal(); toast(`Добавлено: ${ids.length}`); viewTaskMatrix(root, taskId); }
          catch (err) { toast(err.message, 'err'); }
        });
        $('#frmAddCatTE', m)?.addEventListener('submit', async (e) => {
          e.preventDefault();
          const raw = Object.fromEntries(new FormData(e.target).entries());
          try {
            const res = await api.addTaskEquipmentFromCatalog(taskId, { ...raw, equipment_id: Number(raw.equipment_id), system_id: raw.system_id ? Number(raw.system_id) : null });
            closeModal(); toast(`Добавлено позиций: ${res.count}`); viewTaskMatrix(root, taskId);
          } catch (err) { toast(err.message, 'err'); }
        });
      },
    });
  });

  $('#btnFanoutPs', root).addEventListener('click', () => {
    const selected = Array.from(state.selectedMatrixRows);
    const targetIds = selected.length ? selected : rows.map((r) => r.project_equipment_id);
    if (!targetIds.length) { toast('Сначала добавьте оборудование в задачу', 'warn'); return; }
    let baseJson = {};
    openModal({
      eyebrow: `СЕРИЙНЫЙ ВЫПУСК ПС · ${targetIds.length} KKS`,
      title: 'Создать серию ПС по KKS',
      html: `
        <form id="frmFanout" class="form-grid">
          <div class="field"><label>Маска шифра</label><input class="input mono" name="designation_template" placeholder="ТДГУ.491.{seq:03d} ПС" /></div>
          <div class="field"><label>Начальный №</label><input class="input mono" type="number" name="start_seq" value="1" min="1" /></div>
          <div class="field span-2"><label>Эталонный JSON (опц.)</label><input class="input" type="file" id="inpFanoutJson" accept=".json" /></div>
          <div class="modal-foot span-2"><button type="button" class="btn btn-ghost" id="cFan">Отмена</button><button type="submit" class="btn btn-ember">${ICONS.ADD} Создать (${targetIds.length})</button></div>
        </form>`,
      onMount(m) {
        $('#cFan', m).addEventListener('click', closeModal);
        $('#inpFanoutJson', m).addEventListener('change', async (e) => {
          const f = e.target.files?.[0];
          if (!f) return;
          try { baseJson = JSON.parse(await f.text()); } catch { toast('Невалидный JSON', 'err'); baseJson = {}; }
        });
        $('#frmFanout', m).addEventListener('submit', async (e) => {
          e.preventDefault();
          const fd = new FormData(e.target);
          try {
            const res = await api.fanoutPassports(taskId, {
              project_equipment_ids: targetIds,
              designation_template: fd.get('designation_template') || '',
              start_seq: Number(fd.get('start_seq') || 1),
              base_content_json: baseJson,
            });
            closeModal(); toast(`Создано ПС: ${res.created_doc_ids.length}`); viewTaskMatrix(root, taskId);
          } catch (err) { toast(err.message, 'err'); }
        });
      },
    });
  });

  renderMatrixTable();
}

function showRegisterDocModal(taskId, defaultType, peIds, defaultKks, onDone, isGroup = false) {
  let uploadedJson = {};
  const issuers = getIssuers();
  openModal({
    eyebrow: isGroup ? `ГРУППОВОЙ ДОКУМЕНТ (${peIds.length} ПОЗ.)` : 'РЕГИСТРАЦИЯ ДОКУМЕНТА',
    title: isGroup ? 'Создать групповой документ' : 'Добавить документ в матрицу',
    html: `
      <form id="frmRegDoc" class="form-grid">
        <div class="field"><label>Тип документа *</label>
          <select class="select" name="doc_type">
            ${state.docTypes.map((dt) => `<option value="${dt.code}" ${dt.code === defaultType ? 'selected' : ''}>${esc(dt.short_label)} — ${esc(dt.default_name_rus)}</option>`).join('')}
          </select>
        </div>
        <div class="field"><label>Шифр (обозначение)</label><input class="input mono" name="designation" placeholder="ТДГУ.491.03.00.00.000 ТК" /></div>
        <div class="field"><label>Шаблон</label>
          <select class="select" name="master_title_override">
            <option value="">По задаче / проекту</option>
            ${state.templates.masters.map((m) => `<option value="${esc(m)}">${esc(m)}</option>`).join('')}
          </select>
        </div>
        <div class="field"><label>Язык</label>
          <select class="select" name="language_override">
            <option value="">По задаче / проекту</option>
            ${state.templates.languages.map((l) => `<option value="${esc(l)}">${esc(l)}</option>`).join('')}
          </select>
        </div>
        <div class="field span-2"><label>Выпускающая организация</label>
          <select class="select" name="issuing_org_override_id">
            <option value="">По задаче / проекту</option>
            ${issuers.map((o) => `<option value="${o.id}">${esc(o.short_name_rus || o.full_name_rus)}</option>`).join('')}
          </select>
        </div>
        <div class="field span-2"><label>Код документа (KKS)</label><input class="input mono" name="document_kks" value="${esc(isGroup ? '' : defaultKks)}" placeholder="${isGroup ? 'Оставьте пустым или укажите проектный шифр документа' : ''}" /></div>
        <div class="field span-2"><label>Импорт JSON (опц., иначе создастся пустой шаблон)</label><input class="input" type="file" id="inpJsonFile" accept=".json" /></div>
        <div class="modal-foot span-2"><button type="button" class="btn btn-ghost" id="cReg">Отмена</button><button type="submit" class="btn btn-primary">${ICONS.ADD} Создать</button></div>
      </form>`,
    onMount(m) {
      $('#cReg', m).addEventListener('click', closeModal);
      $('#inpJsonFile', m).addEventListener('change', async (e) => {
        const f = e.target.files?.[0];
        if (!f) return;
        try { uploadedJson = JSON.parse(await f.text()); } catch { toast('Невалидный JSON', 'err'); uploadedJson = {}; }
      });
      $('#frmRegDoc', m).addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        try {
          await api.registerTaskDocument(taskId, {
            doc_type: fd.get('doc_type'),
            designation: fd.get('designation') || '',
            document_kks: fd.get('document_kks') || '',
            master_title_override: fd.get('master_title_override') || null,
            language_override: fd.get('language_override') || null,
            issuing_org_override_id: fd.get('issuing_org_override_id') ? Number(fd.get('issuing_org_override_id')) : null,
            project_equipment_ids: peIds,
            is_group: isGroup || peIds.length > 1,
            user_content_json: uploadedJson,
          });
          closeModal(); toast('Документ зарегистрирован'); onDone?.();
        } catch (err) { toast(err.message, 'err'); }
      });
    },
  });
}
