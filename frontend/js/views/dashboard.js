import { $, $$, esc, fmtDate, ICONS } from '../core/utils.js';
import { TASK_STATUS_LABELS, TASK_TYPE_LABELS } from '../core/state.js';
import { api } from '../core/api/index.js';
import { openQueueDrawer } from '../components/queue_drawer.js';
import { showProjectModal } from './projects_list.js';
import { showCreateTaskModal } from './tasks_list.js';
import { navigateCurrent } from '../core/router.js';

export async function viewDashboard(root) {
  const [dash, jobs] = await Promise.all([api.getDashboard(), api.listJobs(6)]);
  const c = dash.counts;
  const trashEl = $('#trashCount');
  if (trashEl) trashEl.textContent = String(c.trash_total ?? c.trash_docs ?? 0);

  root.innerHTML = `
    <div class="page-head">
      <div>
        <div class="micro-tag">● CALLIDUS PDM · ПАНЕЛЬ УПРАВЛЕНИЯ ДОКУМЕНТАЦИЕЙ</div>
        <h1 class="page-title">Рабочее пространство инженера</h1>
        <p class="page-sub">Проекты, каталог изделий, задачи выпуска, версии документации и справочники ЕСКД</p>
      </div>
      <div class="actions-row">
        <button type="button" class="btn btn-primary" id="dashNewProject" title="Новый проект">${ICONS.ADD} Проект</button>
        <button type="button" class="btn btn-ember" id="dashNewTask" title="Новая задача">${ICONS.ADD} Задача</button>
      </div>
    </div>

    <section class="nav-tiles">
      <a class="nav-tile" href="#projects">
        <div class="stamp-tile"><span>01</span></div>
        <div class="nav-tile-body">
          <div class="micro-tag">РАЗДЕЛ 01</div>
          <div class="nav-tile-title">Проекты</div>
          <div class="muted" style="font-size:12px;">Системы, граф, АЭС</div>
        </div>
        <div class="nav-tile-count">${c.projects}</div>
      </a>
      <a class="nav-tile" href="#equipment">
        <div class="stamp-tile"><span>02</span></div>
        <div class="nav-tile-body">
          <div class="micro-tag">РАЗДЕЛ 02</div>
          <div class="nav-tile-title">Оборудование</div>
          <div class="muted" style="font-size:12px;">Плитки, фото, применяемость</div>
        </div>
        <div class="nav-tile-count">${c.equipment}</div>
      </a>
      <a class="nav-tile" href="#tasks">
        <div class="stamp-tile"><span>03</span></div>
        <div class="nav-tile-body">
          <div class="micro-tag">РАЗДЕЛ 03</div>
          <div class="nav-tile-title">Задачи</div>
          <div class="muted" style="font-size:12px;">Матрицы и серии ПС</div>
        </div>
        <div class="nav-tile-count">${c.tasks_open}</div>
      </a>
      <a class="nav-tile" href="#documents">
        <div class="stamp-tile"><span>04</span></div>
        <div class="nav-tile-body">
          <div class="micro-tag">РАЗДЕЛ 04</div>
          <div class="nav-tile-title">Документы</div>
          <div class="muted" style="font-size:12px;">Версии, превью, PDF</div>
        </div>
        <div class="nav-tile-count">${c.documents}</div>
      </a>
    </section>

    <section class="kpi-strip">
      <div class="kpi-box"><div class="kpi-lbl">Активных задач</div><div class="kpi-num">${c.tasks_open}</div></div>
      <div class="kpi-box ${c.documents_need_rebuild > 0 ? 'warn' : ''}"><div class="kpi-lbl">Требуют пересборки</div><div class="kpi-num">${c.documents_need_rebuild}</div></div>
      <div class="kpi-box ${(c.trash_total ?? c.trash_docs) > 0 ? 'err' : ''}"><div class="kpi-lbl">Объектов в корзине</div><div class="kpi-num">${c.trash_total ?? c.trash_docs ?? 0}</div></div>
      <div class="kpi-box info"><div class="kpi-lbl">Заданий в очереди COM</div><div class="kpi-num">${dash.active_jobs.length}</div></div>
    </section>

    <div class="grid-2">
      <section class="card-well has-hud">
        <span class="hud-tl"></span><span class="hud-br"></span>
        <div class="card-head">
          <h2 class="card-title">Последние задачи</h2>
          <a class="btn btn-sm btn-ghost" href="#tasks">Все задачи →</a>
        </div>
        ${dash.recent_tasks.length ? `
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Задача</th><th>Тип</th><th>Статус</th><th>Срок</th></tr></thead>
            <tbody>
              ${dash.recent_tasks.map((t) => `
                <tr>
                  <td><a class="row-link" href="#task/${t.id}">${esc(t.title)}</a></td>
                  <td class="mono muted" style="font-size:12px;">${esc(TASK_TYPE_LABELS[t.task_type] || t.task_type)}</td>
                  <td><span class="badge ${t.status === 'done' ? 'badge-ok' : 'badge-info'}">${esc(TASK_STATUS_LABELS[t.status] || t.status)}</span></td>
                  <td class="mono muted">${fmtDate(t.due_date)}</td>
                </tr>`).join('')}
            </tbody>
          </table></div>` : `<div class="empty-state">Задач пока нет.</div>`}
      </section>

      <section class="card-well has-hud">
        <span class="hud-tl"></span><span class="hud-br"></span>
        <div class="card-head">
          <h2 class="card-title">Недавние сборки DOCX / PDF</h2>
          <button type="button" class="btn btn-sm btn-ghost" id="dashOpenQueue">Вся очередь</button>
        </div>
        ${jobs.length ? `
          <div style="display:flex;flex-direction:column;gap:9px;">
            ${jobs.map((j) => `
              <div class="glass-subpanel" style="display:flex;justify-content:space-between;align-items:center;gap:10px;padding:9px 12px;">
                <div style="min-width:0;">
                  <div class="mono" style="font-size:12px;font-weight:600;">
                    JOB #${j.id} · ${j.completed_items}/${j.total_items}
                    ${j.project_code ? ` · <a class="row-link" href="#project/${j.project_id}">${esc(j.project_code)}</a>` : ''}
                  </div>
                  <div class="muted" style="font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(j.global_log)}</div>
                </div>
                <div class="actions-row">
                  <button type="button" class="btn btn-sm btn-ghost" data-open-job="${j.id}">Детали</button>
                  ${j.has_archive ? `<a class="btn btn-sm btn-pine" href="/api/jobs/${j.id}/archive">ZIP</a>` : ''}
                </div>
              </div>`).join('')}
          </div>` : `<div class="empty-state">Очередь пуста.</div>`}
      </section>
    </div>`;

  $('#dashNewProject', root).addEventListener('click', () => showProjectModal(null, navigateCurrent));
  $('#dashNewTask', root).addEventListener('click', () => showCreateTaskModal(null, navigateCurrent));
  $('#dashOpenQueue', root).addEventListener('click', () => openQueueDrawer());
  $$('[data-open-job]', root).forEach((b) =>
    b.addEventListener('click', () => openQueueDrawer(Number(b.dataset.openJob)))
  );
}
