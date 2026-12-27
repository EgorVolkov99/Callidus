import { $, $$, esc, fmtDate, ICONS } from '../core/utils.js';
import { state, TASK_STATUS_LABELS, TASK_TYPE_LABELS, getIssuers } from '../core/state.js';
import { api } from '../core/api/index.js';
import { refreshTrashBadge } from '../core/bootstrap.js';
import { toast } from '../components/toast.js';
import { openModal, closeModal, openCascadeDeleteModal } from '../components/modal.js';
import { renderDataTable } from '../components/data_table.js';

export async function viewTasks(root) {
  const [projects, rawTasks] = await Promise.all([api.listProjects(), api.listTasks()]);
  const projMap = Object.fromEntries(projects.map((p) => [p.id, p]));
  const selectedIds = new Set();

  root.innerHTML = `
    <div class="page-head">
      <div>
        <div class="micro-tag">03 · РАБОЧИЕ ЗАДАЧИ</div>
        <h1 class="page-title">Задачи</h1>
        <p class="page-sub">Управление комплектами документации на проект и выбранное оборудование</p>
      </div>
    </div>
    <div id="tasksBody"></div>`;

  const triggerDelete = (ids) => {
    openCascadeDeleteModal({
      entityType: 'task',
      ids,
      title: ids.length > 1 ? `Удалить задачи (${ids.length} шт.)` : 'Удалить задачу',
      async onConfirm(cascade) {
        if (ids.length === 1) await api.deleteTask(ids[0], cascade);
        else await api.bulkDeleteTasks(ids, cascade);
        await refreshTrashBadge();
        toast(`Задач перемещено в корзину: ${ids.length}`);
        viewTasks(root);
      },
    });
  };

  const renderTable = () => {
    renderDataTable($('#tasksBody', root), {
      rows: rawTasks,
      sortState: state.sortTasks,
      sortGetters: {
        title: (t) => t.title,
        project: (t) => projMap[t.project_id]?.code || '',
        type: (t) => t.task_type,
        status: (t) => t.status,
        due: (t) => t.due_date || '9999-12-31',
        updated: (t) => t.updated_at || '',
      },
      selectable: true,
      selectedIds,
      toolbarLeftHtml: `<span class="micro-tag">ЗАДАЧ: ${rawTasks.length}</span>`,
      bulkActions: [{ id: 'del', label: `${ICONS.DEL} В корзину`, cls: 'btn-danger', onClick: (ids) => triggerDelete(ids) }],
      createRow: { label: 'Новая задача на проект', onClick: () => showCreateTaskModal(null, () => viewTasks(root)) },
      emptyText: 'Задач пока нет.',
      columns: [
        { label: 'Наименование задачи', sortKey: 'title', render: (t) => `<a class="row-link" href="#task/${t.id}">${esc(t.title)}</a>` },
        {
          label: 'Проект', sortKey: 'project', cls: 'mono', render: (t) => {
            const pr = projMap[t.project_id];
            return pr ? `<a class="row-link" href="#project/${pr.id}">${esc(pr.code)}</a>` : `#${t.project_id}`;
          },
        },
        { label: 'Тип', sortKey: 'type', cls: 'mono muted', render: (t) => `<span style="font-size:12px;">${esc(TASK_TYPE_LABELS[t.task_type] || t.task_type)}</span>` },
        { label: 'Статус', sortKey: 'status', render: (t) => `<span class="badge ${t.status === 'done' ? 'badge-ok' : 'badge-info'}">${esc(TASK_STATUS_LABELS[t.status] || t.status)}</span>` },
        { label: 'Срок', sortKey: 'due', cls: 'mono muted', render: (t) => fmtDate(t.due_date) },
        {
          label: '', cls: 'cell-actions', render: (t) => `
            <div class="actions-row">
              <a class="btn btn-sm btn-pine" href="#task/${t.id}">Матрица</a>
              <button type="button" class="btn btn-sm btn-danger btn-sym" data-del-task="${t.id}" title="В корзину">${ICONS.DEL}</button>
            </div>`,
        },
      ],
      onRerender: renderTable,
      onAfterRender(wrap) {
        $$('[data-del-task]', wrap).forEach((b) =>
          b.addEventListener('click', () => triggerDelete([Number(b.dataset.delTask)]))
        );
      },
    });
  };

  renderTable();
}

export async function showCreateTaskModal(presetProjectId, onDone) {
  const projects = await api.listProjects();
  if (!projects.length) { toast('Сначала создайте проект', 'warn'); return; }
  const initialPid = presetProjectId || projects[0].id;
  const peList = await api.listProjectEquipment(initialPid);
  const issuers = getIssuers();

  openModal({
    eyebrow: 'РЕГИСТРАЦИЯ ЗАДАЧИ',
    title: 'Новая задача на проект',
    html: `
      <form id="frmTask" class="form-grid">
        <div class="field span-2"><label>Проект *</label>
          <select class="select" name="project_id" id="selTaskProj" required>
            ${projects.map((p) => `<option value="${p.id}" ${p.id === initialPid ? 'selected' : ''}>${esc(p.code)} — ${esc(p.name)}</option>`).join('')}
          </select>
        </div>
        <div class="field span-2"><label>Название задачи *</label><input class="input" name="title" required placeholder="Первичный выпуск ЭД и РД на 00KPG" /></div>
        <div class="field"><label>Тип задачи</label>
          <select class="select" name="task_type">
            <option value="initial_release">Первичный выпуск</option>
            <option value="remark_fix">Отработка замечаний</option>
            <option value="revision">Внесение изменений (ИИ)</option>
          </select>
        </div>
        <div class="field"><label>Срок</label><input class="input mono" type="date" name="due_date" /></div>
        <div class="field"><label>Шаблон задачи (опц.)</label>
          <select class="select" name="master_title_override">
            <option value="">По настройкам проекта</option>
            ${state.templates.masters.map((m) => `<option value="${esc(m)}">${esc(m)}</option>`).join('')}
          </select>
        </div>
        <div class="field"><label>Язык задачи (опц.)</label>
          <select class="select" name="language_override">
            <option value="">По настройкам проекта</option>
            ${state.templates.languages.map((l) => `<option value="${esc(l)}">${esc(l)}</option>`).join('')}
          </select>
        </div>
        <div class="field span-2"><label>Выпускающая организация (опц.)</label>
          <select class="select" name="issuing_org_override_id">
            <option value="">По настройкам проекта</option>
            ${issuers.map((o) => `<option value="${o.id}">${esc(o.short_name_rus || o.full_name_rus)}</option>`).join('')}
          </select>
        </div>
        <div class="field span-2">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:2px;">
            <label>Оборудование проекта</label>
            <button type="button" class="btn btn-sm btn-ghost" id="btnTaskToggleAllEq">✓ Все</button>
          </div>
          <div id="taskEqPick" class="glass-subpanel" style="max-height:170px;overflow-y:auto;padding:8px;display:flex;flex-direction:column;gap:5px;"></div>
        </div>
        <div class="field span-2"><label>Описание</label><textarea class="textarea" name="description"></textarea></div>
        <div class="modal-foot span-2">
          <button type="button" class="btn btn-ghost" id="cTask">Отмена</button>
          <button type="submit" class="btn btn-ember">${ICONS.ADD} Создать</button>
        </div>
      </form>`,
    onMount(m) {
      const syncToggleBtn = () => {
        const boxes = $$('input[name="pe_ids"]', m);
        const allChecked = boxes.length > 0 && boxes.every((cb) => cb.checked);
        const btn = $('#btnTaskToggleAllEq', m);
        if (btn) btn.textContent = allChecked ? 'Снять все' : '✓ Все';
      };

      const renderPe = (list) => {
        // По умолчанию галочки НЕ ставятся (U14); выбор всех — кнопкой «✓ Все»
        $('#taskEqPick', m).innerHTML = list.length
          ? list.map((pe) => `
              <label style="display:flex;align-items:center;gap:8px;text-transform:none;letter-spacing:0;font:400 13px var(--font-sans);color:var(--ink-primary);cursor:pointer;">
                <input type="checkbox" name="pe_ids" value="${pe.id}" />
                <span class="mono" style="color:var(--brand-ember-text);">${esc(pe.kks_code || `#${pe.id}`)}</span>
                <span>${esc(pe.equipment?.name_rus || '')}</span>
              </label>`).join('')
          : `<span class="muted" style="font-size:12px;">В проекте пока нет оборудования.</span>`;
        $$('input[name="pe_ids"]', m).forEach((cb) => cb.addEventListener('change', syncToggleBtn));
        syncToggleBtn();
      };

      renderPe(peList);
      $('#btnTaskToggleAllEq', m).addEventListener('click', () => {
        const boxes = $$('input[name="pe_ids"]', m);
        const targetState = !boxes.every((cb) => cb.checked);
        boxes.forEach((cb) => { cb.checked = targetState; });
        syncToggleBtn();
      });
      $('#selTaskProj', m).addEventListener('change', async (e) => renderPe(await api.listProjectEquipment(Number(e.target.value))));
      $('#cTask', m).addEventListener('click', closeModal);
      $('#frmTask', m).addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        try {
          await api.createTask({
            project_id: Number(fd.get('project_id')),
            title: fd.get('title'),
            task_type: fd.get('task_type'),
            due_date: fd.get('due_date') || null,
            master_title_override: fd.get('master_title_override') || null,
            language_override: fd.get('language_override') || null,
            issuing_org_override_id: fd.get('issuing_org_override_id') ? Number(fd.get('issuing_org_override_id')) : null,
            description: fd.get('description') || '',
            project_equipment_ids: fd.getAll('pe_ids').map(Number),
          });
          closeModal(); toast('Задача создана'); onDone?.();
        } catch (err) { toast(err.message, 'err'); }
      });
    },
  });
}
