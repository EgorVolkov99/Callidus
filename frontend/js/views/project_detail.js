import { $, $$, esc, fmtDate, ICONS } from '../core/utils.js';
import { state, TASK_STATUS_LABELS, TASK_TYPE_LABELS } from '../core/state.js';
import { api } from '../core/api/index.js';
import { refreshTrashBadge } from '../core/bootstrap.js';
import { toast } from '../components/toast.js';
import { openCascadeDeleteModal } from '../components/modal.js';
import { mountGliders, activateTrackButton } from '../components/seg_glider.js';
import { renderDataTable } from '../components/data_table.js';
import { renderDriftBadge } from '../components/ssot_modals.js';
import { openQueueDrawer } from '../components/queue_drawer.js';
import { renderProjectGraph } from '../components/project_graph.js';
import {
  showSystemModal,
  showAddProjectEquipmentModal,
  showEditProjectEquipmentModal,
} from '../components/project_modals.js';
import { showProjectModal } from './projects_list.js';
import { showImportEquipmentPackageModal } from './equipment_modal.js';
import { showCreateTaskModal } from './tasks_list.js';

export { showSystemModal, showAddProjectEquipmentModal };

function isDocOutdatedMutable(d) {
  const v = d.current_version;
  if (!v) return false;
  const isImm = ['approved', 'superseded', 'annulled'].includes(v.status);
  if (isImm) return false;
  return v.drift_status === 'drifted' || Boolean(d.needs_rebuild);
}

export async function viewProjectDetail(root, projectId, initialTab = 'systems') {
  let currentTab = initialTab;
  const [proj, systems, peList, tasks, docs] = await Promise.all([
    api.getProject(projectId),
    api.listProjectSystems(projectId),
    api.listProjectEquipment(projectId),
    api.listTasks({ project_id: projectId }),
    api.listDocs({ project_id: projectId }),
  ]);

  const sysMap = Object.fromEntries(systems.map((s) => [s.id, s]));
  const issuer = state.organizations.find((o) => o.id === proj.issuing_org_id);
  const selectedPe = new Set();
  const selectedSys = new Set();
  const outdatedMutableCount = docs.filter(isDocOutdatedMutable).length;

  root.innerHTML = `
    <div class="page-head">
      <div>
        <div class="breadcrumbs"><a href="#projects">Проекты</a><span>/</span><span>${esc(proj.code)}</span></div>
        <h1 class="page-title">${esc(proj.name)}</h1>
        <p class="page-sub">
          ${esc(proj.plant_name_rus || 'Объект не указан')} · Шаблон: <span class="mono">${esc(proj.master_title || 'не задан')}</span> · Язык: <span class="mono">${esc(proj.language || 'не задан')}</span>
          ${issuer ? ` · Выпускающая: <strong>${esc(issuer.short_name_rus || issuer.full_name_rus)}</strong>` : ''}
        </p>
      </div>
      <div class="actions-row">
        <button type="button" class="btn btn-ghost" id="pEditProj" title="Изменить проект">${ICONS.EDIT} Проект</button>
        <button type="button" class="btn btn-pine" id="pAddEq" title="Добавить оборудование">${ICONS.ADD} Оборудование</button>
        <button type="button" class="btn btn-ghost" id="pImpEqPkg">↑ Импорт комплекта</button>
        <button type="button" class="btn btn-ember" id="pNewTask" title="Новая задача">${ICONS.ADD} Задача</button>
      </div>
    </div>

    <div class="seg-track sub-tabs" id="projTabs">
      <span class="seg-glider"></span>
      <button type="button" class="${currentTab === 'systems' ? 'is-active' : ''}" data-tab="systems">Системы (${systems.length})</button>
      <button type="button" class="${currentTab === 'equipment' ? 'is-active' : ''}" data-tab="equipment">Оборудование (${peList.length})</button>
      <button type="button" class="${currentTab === 'tasks' ? 'is-active' : ''}" data-tab="tasks">Задачи (${tasks.length})</button>
      <button type="button" class="${currentTab === 'docs' ? 'is-active' : ''}" data-tab="docs">Документы (${docs.length})</button>
      <button type="button" class="${currentTab === 'structure' ? 'is-active' : ''}" data-tab="structure">Структура</button>
    </div>

    <div id="projTabContent"></div>`;

  mountGliders(root);

  const reloadTab = (tab = currentTab) => viewProjectDetail(root, projectId, tab);

  const renderTab = async (tab) => {
    currentTab = tab;
    const box = $('#projTabContent', root);

    if (tab === 'structure') {
      box.innerHTML = `<div class="empty-state">Загрузка графа структуры проекта...</div>`;
      try {
        const graphData = await api.getProjectStructureGraph(projectId);
        renderProjectGraph(box, graphData, {
          onAddSystem: (parentId) => showSystemModal(projectId, null, parentId, () => reloadTab('structure')),
          onEditSystem: (sysId) => {
            const s = systems.find((x) => x.id === sysId);
            if (s) showSystemModal(projectId, s, s.parent_id, () => reloadTab('structure'));
          },
          onDeleteSystem: (sysId) => openCascadeDeleteModal({
            entityType: 'system',
            ids: [sysId],
            title: 'Удалить систему',
            async onConfirm(cascade) {
              await api.deleteProjectSystem(projectId, sysId, cascade);
              await refreshTrashBadge();
              toast('Система перемещена в корзину');
              reloadTab('structure');
            },
          }),
          onAddEquipment: (sysId) => showAddProjectEquipmentModal(
            projectId,
            systems,
            sysId,
            () => reloadTab('structure'),
            sysId === null,
          ),
          onOpenEquipment: (eqId) => { location.hash = `#equipment/${eqId}`; },
          onDeleteProjectEquipment: (peIds) => openCascadeDeleteModal({
            entityType: 'project_equipment',
            ids: peIds,
            title: peIds.length > 1 ? `Удалить позиции оборудования (${peIds.length})` : 'Удалить позицию оборудования',
            async onConfirm(cascade) {
              if (peIds.length === 1) await api.removeProjectEquipment(projectId, peIds[0], cascade);
              else await api.bulkDeleteProjectEquipment(projectId, peIds, cascade);
              await refreshTrashBadge();
              toast(`Позиций перемещено в корзину: ${peIds.length}`);
              reloadTab('structure');
            },
          }),
        });
      } catch (err) {
        box.innerHTML = `<div class="empty-state">${esc(err.message)}</div>`;
      }
      return;
    }

    if (tab === 'equipment') {
      renderDataTable(box, {
        rows: peList,
        selectable: true,
        selectedIds: selectedPe,
        toolbarLeftHtml: `<span class="micro-tag">ПОЗИЦИЙ В ПРОЕКТЕ: ${peList.length}</span>`,
        bulkActions: [{
          id: 'del',
          label: `${ICONS.DEL} В корзину`,
          cls: 'btn-danger',
          onClick: (ids) => openCascadeDeleteModal({
            entityType: 'project_equipment',
            ids,
            title: `Удалить позиции оборудования (${ids.length})`,
            async onConfirm(cascade) {
              await api.bulkDeleteProjectEquipment(projectId, ids, cascade);
              await refreshTrashBadge();
              toast(`Перемещено в корзину: ${ids.length}`);
              reloadTab('equipment');
            },
          }),
        }],
        createRow: {
          label: 'Добавить оборудование в проект (на корень или в систему)',
          onClick: () => showAddProjectEquipmentModal(projectId, systems, null, () => reloadTab('equipment')),
        },
        emptyText: 'В проекте нет оборудования.',
        columns: [
          {
            label: 'KKS / Зав. №', cls: 'mono', render: (pe) => `
              <div style="font-weight:600;color:var(--brand-ember-text);">${esc(pe.kks_code || '—')}</div>
              ${pe.serial_number ? `<div class="muted" style="font-size:11px;">Зав. № ${esc(pe.serial_number)}</div>` : ''}`,
          },
          {
            label: 'Система / Подсистема', cls: 'mono', render: (pe) => {
              const sys = sysMap[pe.system_id];
              const par = sys && sys.parent_id ? sysMap[sys.parent_id] : null;
              return esc(par ? `${par.code} / ${sys.code}` : (sys ? sys.code : 'Верхний уровень проекта'));
            },
          },
          {
            label: 'Изделие / Обозначение', render: (pe) => `
              <a class="row-link" href="#equipment/${pe.equipment_id}">${esc(pe.equipment?.name_rus || '')}</a>
              <div class="muted" style="font-size:12px;">${esc([pe.equipment?.kd_designation, pe.equipment?.brand, pe.equipment?.model].filter(Boolean).join(' · '))}</div>`,
          },
          { label: 'Класс / Сейсм. / ПНАЭ', cls: 'mono muted', render: (pe) => `<span style="font-size:12px;">${esc([pe.safety_class, pe.seismic_category, pe.pnae_group].filter(Boolean).join(' / ') || '—')}</span>` },
          {
            label: '', cls: 'cell-actions', render: (pe) => `
              <div class="actions-row">
                <button type="button" class="btn btn-sm btn-ghost btn-sym" data-edit-pe="${pe.id}" title="Изменить позицию">${ICONS.EDIT}</button>
                <button type="button" class="btn btn-sm btn-danger btn-sym" data-rm-pe="${pe.id}" title="В корзину">${ICONS.DEL}</button>
              </div>`,
          },
        ],
        onAfterRender(wrap) {
          $$('[data-edit-pe]', wrap).forEach((btn) => btn.addEventListener('click', () => {
            const pe = peList.find((x) => x.id === Number(btn.dataset.editPe));
            showEditProjectEquipmentModal(projectId, pe, systems, () => reloadTab('equipment'));
          }));
          $$('[data-rm-pe]', wrap).forEach((btn) => btn.addEventListener('click', () => {
            const id = Number(btn.dataset.rmPe);
            openCascadeDeleteModal({
              entityType: 'project_equipment',
              ids: [id],
              title: 'Удалить позицию оборудования',
              async onConfirm(cascade) {
                await api.removeProjectEquipment(projectId, id, cascade);
                await refreshTrashBadge();
                toast('Позиция перемещена в корзину');
                reloadTab('equipment');
              },
            });
          }));
        },
      });
    } else if (tab === 'systems') {
      const byParent = {};
      systems.forEach((s) => { (byParent[s.parent_id ?? 'root'] ||= []).push(s); });
      const flatNodes = [];
      const walk = (pk, depth = 0) => (byParent[pk] || []).forEach((node) => { flatNodes.push({ ...node, _depth: depth }); walk(node.id, depth + 1); });
      walk('root');

      let sysFilter = '';
      const drawSys = () => {
        const needle = sysFilter.trim().toLowerCase();
        const filtered = needle
          ? flatNodes.filter((s) => `${s.code} ${s.name_rus} ${s.name_eng} ${s.building_rus}`.toLowerCase().includes(needle))
          : flatNodes;

        renderDataTable(box, {
          rows: filtered,
          selectable: true,
          selectedIds: selectedSys,
          toolbarLeftHtml: `<input class="input" id="sysFilterInp" type="search" value="${esc(sysFilter)}" placeholder="Фильтр по KKS, названию, зданию..." style="min-width:250px;" /><span class="mono muted" style="font-size:12px;">Узлов: ${filtered.length}</span>`,
          toolbarRightHtml: `
            <a class="btn btn-sm btn-ghost" href="/api/projects/${projectId}/export-package">↓ Экспорт .json</a>
            <label class="btn btn-sm btn-pine" style="cursor:pointer;">↑ Импорт систем<input type="file" id="inpSysMergeFile" accept=".json" hidden /></label>`,
          bulkActions: [{
            id: 'del',
            label: `${ICONS.DEL} В корзину`,
            cls: 'btn-danger',
            onClick: (ids) => openCascadeDeleteModal({
              entityType: 'system',
              ids,
              title: `Удалить системы (${ids.length})`,
              async onConfirm(cascade) {
                await api.bulkDeleteProjectSystems(projectId, ids, cascade);
                await refreshTrashBadge();
                toast(`Систем перемещено в корзину: ${ids.length}`);
                reloadTab('systems');
              },
            }),
          }],
          createRow: { label: 'Новая система верхнего уровня', onClick: () => showSystemModal(projectId, null, null, () => reloadTab('systems')) },
          emptyText: 'Системы не найдены.',
          columns: [
            {
              label: 'Код KKS', cls: 'mono', render: (s) => `
                <span style="font-weight:${s._depth === 0 ? 700 : 600};padding-left:${s._depth * 20}px;${s._depth >= 2 ? 'color:var(--brand-ember-text);' : ''}">
                  ${s._depth > 0 ? '↳ ' : ''}${esc(s.code)}
                </span>`,
            },
            { label: 'Наименование (РУС / ENG)', render: (s) => `<strong>${esc(s.name_rus)}</strong><div class="muted" style="font-size:12px;">${esc(s.name_eng)}</div>` },
            { label: 'Здание / Блок', render: (s) => `<span style="font-size:12.5px;">${esc(s.building_rus || '—')}</span><div class="muted" style="font-size:11.5px;">${esc(s.building_eng)}</div>` },
            {
              label: '', cls: 'cell-actions', render: (s) => `
                <div class="actions-row">
                  <button type="button" class="btn btn-sm btn-pine" data-add-sub="${s.id}" title="Добавить подсистему">${ICONS.ADD} Подсистема</button>
                  <button type="button" class="btn btn-sm btn-ghost" data-add-eq-sys="${s.id}" title="Добавить оборудование в систему">${ICONS.ADD} Обор.</button>
                  <button type="button" class="btn btn-sm btn-ghost btn-sym" data-edit-sys="${s.id}" title="Изменить">${ICONS.EDIT}</button>
                  <button type="button" class="btn btn-sm btn-danger btn-sym" data-del-sys="${s.id}" title="В корзину">${ICONS.DEL}</button>
                </div>`,
            },
          ],
          onAfterRender(wrap) {
            const inp = $('#sysFilterInp', wrap);
            inp?.addEventListener('input', (e) => { sysFilter = e.target.value; drawSys(); $('#sysFilterInp', box)?.focus(); });
            $('#inpSysMergeFile', wrap)?.addEventListener('change', async (e) => {
              const f = e.target.files?.[0];
              if (!f) return;
              try {
                const obj = JSON.parse(await f.text());
                const sysList = Array.isArray(obj) ? obj : (obj.systems || []);
                const res = await api.importProjectSystems(projectId, { systems: sysList, update_existing: true });
                toast(`Систем создано: ${res.systems_created}, обновлено: ${res.systems_updated}`);
                reloadTab('systems');
              } catch (err) { toast(err.message, 'err'); }
            });
            $$('[data-add-sub]', wrap).forEach((b) => b.addEventListener('click', () =>
              showSystemModal(projectId, null, Number(b.dataset.addSub), () => reloadTab('systems'))
            ));
            $$('[data-add-eq-sys]', wrap).forEach((b) => b.addEventListener('click', () =>
              showAddProjectEquipmentModal(projectId, systems, Number(b.dataset.addEqSys), () => reloadTab('equipment'))
            ));
            $$('[data-edit-sys]', wrap).forEach((b) => b.addEventListener('click', () => {
              const s = systems.find((x) => x.id === Number(b.dataset.editSys));
              showSystemModal(projectId, s, s.parent_id, () => reloadTab('systems'));
            }));
            $$('[data-del-sys]', wrap).forEach((b) => b.addEventListener('click', () => {
              const sid = Number(b.dataset.delSys);
              openCascadeDeleteModal({
                entityType: 'system',
                ids: [sid],
                title: 'Удалить систему',
                async onConfirm(cascade) {
                  await api.deleteProjectSystem(projectId, sid, cascade);
                  await refreshTrashBadge();
                  toast('Система перемещена в корзину');
                  reloadTab('systems');
                },
              });
            }));
          },
        });
      };
      drawSys();
    } else if (tab === 'tasks') {
      renderDataTable(box, {
        rows: tasks,
        toolbarLeftHtml: `<span class="micro-tag">ЗАДАЧ ПО ПРОЕКТУ: ${tasks.length}</span>`,
        createRow: { label: 'Новая задача по проекту', onClick: () => showCreateTaskModal(projectId, () => reloadTab('tasks')) },
        emptyText: 'Задач по проекту пока нет.',
        columns: [
          { label: 'Задача', render: (t) => `<a class="row-link" href="#task/${t.id}">${esc(t.title)}</a>` },
          { label: 'Тип', cls: 'mono muted', render: (t) => `<span style="font-size:12px;">${esc(TASK_TYPE_LABELS[t.task_type] || t.task_type)}</span>` },
          { label: 'Статус', render: (t) => `<span class="badge ${t.status === 'done' ? 'badge-ok' : 'badge-info'}">${esc(TASK_STATUS_LABELS[t.status] || t.status)}</span>` },
          { label: 'Срок', cls: 'mono muted', render: (t) => fmtDate(t.due_date) },
          { label: '', cls: 'cell-actions', render: (t) => `<a class="btn btn-sm btn-pine" href="#task/${t.id}">Матрица →</a>` },
        ],
      });
    } else {
      renderDataTable(box, {
        rows: docs,
        toolbarLeftHtml: `<span class="micro-tag">ДОКУМЕНТОВ В ПРОЕКТЕ: ${docs.length}</span>`,
        toolbarRightHtml: `
          <button type="button" class="btn btn-sm btn-ember" id="btnProjRebuildOutdated" ${outdatedMutableCount ? '' : 'disabled'}
            title="Поставить в очередь только устаревшие черновики (утверждённые версии по ГОСТ 2.051 не затрагиваются)">
            ▶ Пересобрать устаревшие (${outdatedMutableCount})
          </button>`,
        emptyText: 'Документов в проекте пока нет.',
        columns: [
          { label: 'Шифр', cls: 'mono', render: (d) => `<a class="row-link" href="#document/${d.id}">${esc(d.designation || `Документ #${d.id}`)}</a>` },
          { label: 'Тип', render: (d) => `<span class="badge">${esc(d.doc_type)}</span>` },
          { label: 'Наименование', render: (d) => esc(d.title_rus) },
          { label: 'KKS', cls: 'mono muted', render: (d) => `<span style="font-size:12px;">${esc(d.kks_list.join(', ') || d.document_kks || '—')}</span>` },
          { label: 'Версия', cls: 'mono', render: (d) => `v${d.current_version?.version_num || 1}` },
          {
            label: 'Актуальность', render: (d) => {
              const v = d.current_version;
              const isImm = Boolean(v && ['approved', 'superseded', 'annulled'].includes(v.status));
              const dStatus = v?.drift_status && v.drift_status !== 'synced'
                ? v.drift_status
                : (d.needs_rebuild ? 'drifted' : 'synced');
              return renderDriftBadge(dStatus, isImm);
            },
          },
        ],
        onAfterRender(wrap) {
          $('#btnProjRebuildOutdated', wrap)?.addEventListener('click', async () => {
            try {
              const r = await api.rebuildDriftedDocs({
                project_id: projectId,
                only_drifted: true,
                exclude_immutable: true,
              });
              if (r.job_id) {
                const imm = r.skipped_immutable_doc_ids?.length
                  ? ` · Пропущено утверждённых: ${r.skipped_immutable_doc_ids.length}` : '';
                const inc = r.skipped_incomplete_doc_ids?.length
                  ? ` · Без шаблона/языка: ${r.skipped_incomplete_doc_ids.length}` : '';
                toast(`Поставлено в пересборку: ${r.queued_count} (JOB #${r.job_id})${imm}${inc}`);
                openQueueDrawer(r.job_id);
              } else {
                toast('Нет устаревших черновиков с заполненным шаблоном и языком', 'warn');
              }
            } catch (err) { toast(err.message, 'err'); }
          });
        },
      });
    }
  };

  $$('[data-tab]', root).forEach((b) => b.addEventListener('click', () => {
    activateTrackButton($('#projTabs', root), b);
    renderTab(b.dataset.tab);
  }));
  $('#pEditProj', root).addEventListener('click', () => showProjectModal(proj, () => reloadTab(currentTab)));
  $('#pAddEq', root).addEventListener('click', () => showAddProjectEquipmentModal(projectId, systems, null, () => reloadTab('equipment')));
  $('#pNewTask', root).addEventListener('click', () => showCreateTaskModal(projectId, () => reloadTab('tasks')));
  $('#pImpEqPkg', root).addEventListener('click', () => showImportEquipmentPackageModal(projectId, () => reloadTab('equipment')));

  renderTab(currentTab);
}
