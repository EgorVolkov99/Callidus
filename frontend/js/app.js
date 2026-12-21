import {api} from './api.js';
import {
    $, $$, esc, fmtDate, toast, openModal, closeModal,
    syncGlider, syncAllGliders, sortRows, sortTh, bindSortHeaders,
    buildSystemOptions, renderReadablePreviewHtml, openGenerateModal,
} from './ui.js';
import {viewQuality, showDocumentLintModal, showTaskLintModal} from './quality_views.js';

const THEME_KEY = 'callidus-theme';
const EQ_VIEW_KEY = 'callidus-eq-view';
const PROJ_VIEW_KEY = 'callidus-proj-view';

const TASK_STATUS_LABELS = {
    open: 'Открыта', in_progress: 'В работе', in_review: 'На проверке', done: 'Завершена', archived: 'Архив',
};
const TASK_TYPE_LABELS = {
    initial_release: 'Первичный выпуск', remark_fix: 'Замечания заказчика', revision: 'Изменение (ИИ)',
};
const VER_STATUS_LABELS = {
    draft: 'Черновик',
    in_review: 'На согласовании',
    approved: 'Утверждён',
    superseded: 'Заменён',
    annulled: 'Аннулирован',
};
const SIGNER_ROLES = {
    designer: 'Разработал',
    inspector: 'Проверил',
    approver: 'Утвердил',
    norm_control: 'Нормоконтроль',
    metrologist: 'Метролог',
};

const state = {
    docTypes: [],
    templates: {masters: ['base', 'nikimt'], languages: ['rus-eng', 'rus', 'eng'], signatures: []},
    organizations: [],
    activeJobsCount: 0,
    pollTimer: null,
    projView: (() => {
        try {
            return localStorage.getItem(PROJ_VIEW_KEY) || 'tiles';
        } catch {
            return 'tiles';
        }
    })(),
    eqView: (() => {
        try {
            return localStorage.getItem(EQ_VIEW_KEY) || 'tiles';
        } catch {
            return 'tiles';
        }
    })(),
    sortProj: {key: 'updated', dir: 'desc'},
    sortEq: {key: 'name', dir: 'asc'},
    sortTasks: {key: 'updated', dir: 'desc'},
    sortDocs: {key: 'designation', dir: 'asc'},
    showAllMatrixCols: false,
    selectedMatrixRows: new Set(),
    selectedMatrixDocs: new Set(),
    matrixGroupMode: 'kd', // 'kd' (по типоразмерам КД) | 'kks' (по единицам KKS)
    matrixGroupFilter: '',
};

const getIssuers = () => state.organizations.filter((o) => o.is_issuer);
const getManufacturers = () => state.organizations.filter((o) => o.is_manufacturer);
const getSuppliers = () => state.organizations.filter((o) => o.is_supplier);

// Мгновенно выставляет положение овала при первом рендере без прыжка от левого края,
// а дальнейшие переключения плавно скользят через syncGlider().
function mountGliders(root = document) {
    $$('.seg-track', root).forEach((track) => {
        const glider = track.querySelector(':scope > .seg-glider');
        if (!glider) return;
        glider.style.transition = 'none';
        syncGlider(track);
        void glider.offsetWidth;
        glider.style.transition = '';
    });
}

function activateTrackButton(track, btn) {
    if (!track || !btn) return;
    $$(':scope > button, :scope > a', track).forEach((el) => el.classList.toggle('is-active', el === btn));
    syncGlider(track);
}

async function reloadReferenceData() {
    const [docTypes, templates, orgs] = await Promise.all([
        api.getDocTypes(),
        api.getTemplates(),
        api.listOrganizations(),
    ]);
    state.docTypes = docTypes;
    state.templates = templates;
    state.organizations = orgs;
}

async function refreshTrashBadge() {
    try {
        const dash = await api.getDashboard();
        $('#trashCount').textContent = String(dash.counts.trash_docs || 0);
    } catch (_) {
    }
}

// ============================================================================
// Тема с перетекающим овалом
// ============================================================================
function applyTheme(theme, instant = false) {
    const mode = theme === 'light' ? 'light' : 'dark';
    document.documentElement.dataset.theme = mode;
    try {
        localStorage.setItem(THEME_KEY, mode);
    } catch (_) {
    }
    $$('[data-theme-set]').forEach((b) => b.classList.toggle('is-active', b.dataset.themeSet === mode));
    const seg = $('#themeSeg');
    if (instant && seg) {
        const g = seg.querySelector(':scope > .seg-glider');
        if (g) g.style.transition = 'none';
        syncGlider(seg);
        if (g) {
            void g.offsetWidth;
            g.style.transition = '';
        }
    } else {
        syncGlider(seg);
    }
}

// ============================================================================
// Очередь генерации с прямыми ссылками на проект / задачу / документы / оборудование
// ============================================================================
async function refreshQueue(expandJobId = null) {
    try {
        const jobs = await api.listJobs(20);
        const active = jobs.filter((j) => j.status === 'queued' || j.status === 'processing');
        const prevActive = state.activeJobsCount;
        state.activeJobsCount = active.length;

        const pill = $('#btnOpenQueue');
        pill.classList.toggle('is-busy', active.length > 0);
        $('#queueLabel').textContent = active.length > 0 ? `В работе: ${active.length}` : `Очередь: ${jobs.length}`;

        if (!$('#queueDrawer').hidden) await renderQueueDrawer(jobs, expandJobId);
        if (prevActive > 0 && active.length === 0) {
            toast('Генерация пакета завершена');
            route();
        }

        if (active.length > 0 && !state.pollTimer) {
            state.pollTimer = setInterval(() => refreshQueue(), 2500);
        } else if (active.length === 0 && state.pollTimer) {
            clearInterval(state.pollTimer);
            state.pollTimer = null;
        }
    } catch (_) {
        $('#footStatus').textContent = 'API: ошибка соединения';
    }
}

async function renderQueueDrawer(jobs, expandJobId = null) {
    const body = $('#queueDrawerBody');
    if (!jobs.length) {
        body.innerHTML = `<div class="empty-state">Очередь генерации пуста.</div>`;
        return;
    }

    let detail = null;
    if (expandJobId) {
        try {
            detail = await api.getJob(expandJobId);
        } catch (_) {
        }
    }

    body.innerHTML = jobs.map((j) => {
        const pct = j.total_items ? Math.round(((j.completed_items + j.error_items) / j.total_items) * 100) : 0;
        const badgeCls = j.status === 'completed' ? 'badge-ok'
            : (j.status === 'failed' || j.status === 'interrupted') ? 'badge-err' : 'badge-warn';
        const isOpen = detail && detail.id === j.id;

        const navChips = [
            j.project_id ? `<a class="badge badge-info" style="text-decoration:none;" href="#project/${j.project_id}" data-close-drawer>Проект: ${esc(j.project_code || `#${j.project_id}`)}</a>` : '',
            j.task_id ? `<a class="badge" style="text-decoration:none;" href="#task/${j.task_id}" data-close-drawer>Задача: ${esc(j.task_title || `#${j.task_id}`)}</a>` : '',
        ].filter(Boolean).join('');

        const itemsHtml = isOpen
            ? `<div style="margin-top:10px;display:flex;flex-direction:column;gap:7px;">
          ${detail.items.map((it) => `
            <div style="padding:8px 10px;border-radius:10px;background:var(--bg-surface);border:1px solid var(--border-subtle);font-size:12px;">
              <div style="display:flex;justify-content:space-between;gap:8px;align-items:center;">
                ${it.document_id
                ? `<a class="row-link" href="#document/${it.document_id}" data-close-drawer>${esc(it.doc_designation || it.display_name || `Документ #${it.document_id}`)}</a>`
                : `<strong>${esc(it.display_name)}</strong>`}
                <span class="mono muted">${esc(it.stage)}</span>
              </div>
              ${it.equipment_refs?.length ? `
                <div class="actions-row" style="margin-top:5px;">
                  ${it.equipment_refs.map((eq) => `
                    <a class="badge" style="text-decoration:none;font-size:10.5px;" href="#equipment" data-close-drawer title="${esc(eq.name_rus)}">
                      ${esc(eq.kks_code || eq.name_rus)}
                    </a>`).join('')}
                </div>` : ''}
              ${it.error_message ? `<div style="color:var(--brand-ember-text);margin-top:4px;font-family:var(--font-mono);font-size:11px;">${esc(it.error_message)}</div>` : ''}
            </div>`).join('')}
        </div>` : '';

        return `
      <div class="card-well" style="padding:13px 15px;">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px;">
          <span class="mono" style="font-weight:600;">JOB #${j.id} · ${esc(j.batch_uuid.slice(0, 8))}</span>
          <span class="badge ${badgeCls}">${esc(j.status)}</span>
        </div>
        ${navChips ? `<div class="actions-row" style="margin-bottom:8px;">${navChips}</div>` : ''}
        <div class="progress-track" style="margin-bottom:7px;"><div class="progress-fill" style="width:${pct}%"></div></div>
        <div class="muted" style="font-size:12px;margin-bottom:8px;">${esc(j.global_log)} (${j.completed_items}/${j.total_items}${j.error_items ? `, ошибок: ${j.error_items}` : ''})</div>
        <div class="actions-row">
          <button type="button" class="btn btn-sm btn-ghost" data-expand-job="${j.id}">${isOpen ? 'Скрыть состав' : 'Состав и ссылки'}</button>
          ${j.has_archive ? `<a class="btn btn-sm btn-pine" href="/api/jobs/${j.id}/archive">Скачать ZIP</a>` : ''}
        </div>
        ${itemsHtml}
      </div>`;
    }).join('');

    $$('[data-expand-job]', body).forEach((btn) => {
        btn.addEventListener('click', () => {
            const id = Number(btn.dataset.expandJob);
            refreshQueue(detail && detail.id === id ? null : id);
        });
    });
    $$('[data-close-drawer]', body).forEach((a) => a.addEventListener('click', closeQueueDrawer));
}

function openQueueDrawer(jobId = null) {
    $('#queueDrawerBackdrop').hidden = false;
    $('#queueDrawer').hidden = false;
    refreshQueue(jobId);
}

function closeQueueDrawer() {
    $('#queueDrawerBackdrop').hidden = true;
    $('#queueDrawer').hidden = true;
}

// ============================================================================
// ЭКРАН 1: Главная (Dashboard)
// ============================================================================
async function viewDashboard(root) {
    const [dash, jobs] = await Promise.all([api.getDashboard(), api.listJobs(6)]);
    const c = dash.counts;
    $('#trashCount').textContent = String(c.trash_docs || 0);

    root.innerHTML = `
    <div class="page-head">
      <div>
        <div class="micro-tag">● CALLIDUS PDM · ПАНЕЛЬ УПРАВЛЕНИЯ ДОКУМЕНТАЦИЕЙ</div>
        <h1 class="page-title">Рабочее пространство инженера</h1>
        <p class="page-sub">Проекты, каталог изделий, задачи выпуска, версии документации и справочники ЕСКД</p>
      </div>
      <div class="actions-row">
        <button type="button" class="btn btn-primary" id="dashNewProject">+ Новый проект</button>
        <button type="button" class="btn btn-ember" id="dashNewTask">+ Новая задача</button>
      </div>
    </div>

    <section class="nav-tiles">
      <a class="nav-tile" href="#projects">
        <div class="stamp-tile"><span>01</span></div>
        <div class="nav-tile-body">
          <div class="micro-tag">РАЗДЕЛ 01</div>
          <div class="nav-tile-title">Проекты</div>
          <div class="muted" style="font-size:12px;">Системы, подсистемы, АЭС</div>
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
      <div class="kpi-box ${c.trash_docs > 0 ? 'err' : ''}"><div class="kpi-lbl">Документов в корзине</div><div class="kpi-num">${c.trash_docs}</div></div>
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
              <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;padding:9px 12px;border-radius:11px;background:var(--bg-surface);border:1px solid var(--border-subtle);">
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
          </div>` : `<div class="empty-state">Ещё не выполнено ни одной пакетной генерации.</div>`}
      </section>
    </div>`;

    $('#dashNewProject').addEventListener('click', () => showProjectModal(null, () => route()));
    $('#dashNewTask').addEventListener('click', () => showCreateTaskModal(null, () => route()));
    $('#dashOpenQueue').addEventListener('click', () => openQueueDrawer());
    $$('[data-open-job]', root).forEach((b) => b.addEventListener('click', () => openQueueDrawer(Number(b.dataset.openJob))));
}

// ============================================================================
// ЭКРАН 2: Проекты (Плитки .media-tile с обложкой + Список с сортировкой)
// ============================================================================
async function viewProjects(root) {
    let rawProjects = await api.listProjects();
    const orgMap = Object.fromEntries(state.organizations.map((o) => [o.id, o]));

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
        <button type="button" class="btn btn-pine" id="btnImportProjPkg">↑ Импорт пакета</button>
        <button type="button" class="btn btn-primary" id="btnNewProj">+ Создать проект</button>
      </div>
    </div>
    <div id="projBody"></div>`;

    mountGliders(root);

    const renderBody = () => {
        const box = $('#projBody', root);
        const projects = sortRows(rawProjects, state.sortProj, {
            code: (p) => p.code,
            name: (p) => p.name,
            plant: (p) => p.plant_name_rus || '',
            updated: (p) => p.updated_at || '',
        });

        if (!projects.length) {
            box.innerHTML = `<div class="empty-state">Проектов пока нет. Нажмите «+ Создать проект».</div>`;
            return;
        }

        if (state.projView === 'tiles') {
            box.innerHTML = `
        <div class="cards-grid">
          ${projects.map((p, idx) => {
                const cover = p.extra_config?.cover_path;
                const org = orgMap[p.issuing_org_id];
                return `
              <article class="media-tile ${cover ? 'has-photo' : ''}" data-open-proj="${p.id}">
                ${cover ? `<img class="media-tile-bg" src="/api/projects/${p.id}/cover?t=${Date.now()}" alt="${esc(p.name)}" />` : ''}
                <div class="media-tile-top">
                  ${cover
                    ? `<span class="badge badge-ok">${esc(p.code)}</span>`
                    : `<div class="stamp-tile stamp-sm"><span>${String(idx + 1).padStart(2, '0')}</span></div>`}
                  <span class="badge">${esc(p.master_title)} · ${esc(p.language)}</span>
                </div>
                <div class="media-tile-bottom">
                  <div class="micro-tag">${esc(p.code)}${org ? ` · ${esc(org.short_name_rus || org.full_name_rus)}` : ''}</div>
                  <h2 class="media-tile-title">${esc(p.name)}</h2>
                  <div class="media-tile-sub">${esc(p.plant_name_rus || p.description || 'Без описания объекта')}</div>
                </div>
                <div class="tile-hover-actions" onclick="event.stopPropagation()">
                  <a class="tile-act-btn" href="#project/${p.id}" title="Открыть проект">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/></svg>
                  </a>
                  <label class="tile-act-btn" title="Загрузить обложку">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/></svg>
                    <input type="file" data-proj-cover="${p.id}" accept="image/png,image/jpeg,image/webp" hidden />
                  </label>
                  <button type="button" class="tile-act-btn" data-edit-proj="${p.id}" title="Редактировать">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 20h9"/><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/></svg>
                  </button>
                  <button type="button" class="tile-act-btn is-danger" data-del-proj="${p.id}" title="Удалить">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/></svg>
                  </button>
                </div>
              </article>`;
            }).join('')}
        </div>`;
        } else {
            box.innerHTML = `
        <section class="card-well has-hud">
          <span class="hud-tl"></span><span class="hud-br"></span>
          <div class="table-wrap"><table class="data-table">
            <thead><tr>
              ${sortTh('Код', 'code', state.sortProj)}
              ${sortTh('Наименование', 'name', state.sortProj)}
              ${sortTh('Объект / АЭС', 'plant', state.sortProj)}
              <th>Шаблон / Язык</th>
              ${sortTh('Обновлён', 'updated', state.sortProj)}
              <th></th>
            </tr></thead>
            <tbody>
              ${projects.map((p) => `
                <tr>
                  <td class="mono"><a class="row-link" href="#project/${p.id}">${esc(p.code)}</a></td>
                  <td><strong>${esc(p.name)}</strong></td>
                  <td class="muted">${esc(p.plant_name_rus || '—')}</td>
                  <td class="mono muted" style="font-size:12px;">${esc(p.master_title)} · ${esc(p.language)}</td>
                  <td class="mono muted">${fmtDate(p.updated_at)}</td>
                  <td class="cell-actions">
                    <div class="actions-row">
                      <a class="btn btn-sm btn-pine" href="#project/${p.id}">Открыть</a>
                      <button type="button" class="btn btn-sm btn-ghost" data-edit-proj="${p.id}">Изменить</button>
                      <button type="button" class="btn btn-sm btn-danger" data-del-proj="${p.id}">✕</button>
                    </div>
                  </td>
                </tr>`).join('')}
            </tbody>
          </table></div>
        </section>`;
            bindSortHeaders(box, state.sortProj, renderBody);
        }

        $$('[data-open-proj]', box).forEach((el) => el.addEventListener('click', () => {
            location.hash = `#project/${el.dataset.openProj}`;
        }));
        $$('[data-proj-cover]', box).forEach((inp) => inp.addEventListener('change', async (e) => {
            const f = e.target.files?.[0];
            if (!f) return;
            try {
                await api.uploadProjectCover(Number(inp.dataset.projCover), f);
                toast('Обложка проекта обновлена');
                rawProjects = await api.listProjects();
                renderBody();
            } catch (err) {
                toast(err.message, 'err');
            }
        }));
        $$('[data-edit-proj]', box).forEach((b) => b.addEventListener('click', () => {
            const p = rawProjects.find((x) => x.id === Number(b.dataset.editProj));
            showProjectModal(p, async () => {
                rawProjects = await api.listProjects();
                renderBody();
            });
        }));
        $$('[data-del-proj]', box).forEach((btn) => btn.addEventListener('click', async () => {
            if (!confirm('Удалить проект вместе со всеми его задачами и документами?')) return;
            try {
                await api.deleteProject(btn.dataset.delProj);
                toast('Проект удалён');
                rawProjects = await api.listProjects();
                renderBody();
            } catch (e) {
                toast(e.message, 'err');
            }
        }));
    };

    $$('[data-proj-view]', root).forEach((b) => b.addEventListener('click', () => {
        state.projView = b.dataset.projView;
        try {
            localStorage.setItem(PROJ_VIEW_KEY, state.projView);
        } catch (_) {
        }
        activateTrackButton($('#projViewSeg', root), b);
        renderBody();
    }));

    $('#btnNewProj', root).addEventListener('click', () =>
        showProjectModal(null, async () => {
            rawProjects = await api.listProjects();
            renderBody();
        })
    );

    $('#btnImportProjPkg', root).addEventListener('click', () =>
        showImportProjectPackageModal(async () => {
            rawProjects = await api.listProjects();
            renderBody();
        })
    );

    renderBody();
}

function showProjectModal(existing, onDone) {
    const p = existing || {};
    const issuers = getIssuers();
    openModal({
        eyebrow: existing ? `РЕДАКТИРОВАНИЕ ПРОЕКТА ${p.code}` : 'НОВЫЙ ПРОЕКТ',
        title: existing ? 'Изменить реквизиты проекта' : 'Создание проекта',
        html: `
      <form id="frmProject" class="form-grid">
        <div class="field"><label>Код проекта *</label><input class="input mono" name="code" value="${esc(p.code || '')}" ${existing ? 'disabled' : 'required'} placeholder="AKKUYU_KPG" /></div>
        <div class="field"><label>Наименование *</label><input class="input" name="name" value="${esc(p.name || '')}" required placeholder="АЭС Аккую — Система 00KPG" /></div>
        <div class="field"><label>Шаблон оформления</label>
          <select class="select" name="master_title">
            ${state.templates.masters.map((m) => `<option value="${esc(m)}" ${(p.master_title || 'nikimt') === m ? 'selected' : ''}>${esc(m)}</option>`).join('')}
          </select>
        </div>
        <div class="field"><label>Язык документов</label>
          <select class="select" name="language">
            ${state.templates.languages.map((l) => `<option value="${esc(l)}" ${(p.language || 'rus-eng') === l ? 'selected' : ''}>${esc(l)}</option>`).join('')}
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
          <button type="submit" class="btn btn-primary">${existing ? 'Сохранить' : 'Создать проект'}</button>
        </div>
      </form>`,
        onMount(box) {
            $('#cancelMod', box).addEventListener('click', closeModal);
            $('#frmProject', box).addEventListener('submit', async (e) => {
                e.preventDefault();
                const raw = Object.fromEntries(new FormData(e.target).entries());
                raw.issuing_org_id = raw.issuing_org_id ? Number(raw.issuing_org_id) : null;
                try {
                    if (existing) await api.updateProject(existing.id, raw);
                    else await api.createProject(raw);
                    closeModal();
                    toast(existing ? 'Проект обновлён' : 'Проект создан');
                    onDone?.();
                } catch (err) {
                    toast(err.message, 'err');
                }
            });
        },
    });
}

function countPackageNodes(nodes) {
    let total = 0;
    for (const n of nodes || []) {
        total += 1 + countPackageNodes(n.children);
    }
    return total;
}

function showImportProjectPackageModal(onDone) {
    let parsedPkg = null;
    openModal({
        eyebrow: 'ПАКЕТНАЯ РЕГИСТРАЦИЯ ПРОЕКТА (.JSON)',
        title: 'Импорт пакета проекта и систем',
        html: `
      <form id="frmImpPkg" class="form-grid">
        <div class="field span-2">
          <label>Файл пакета проекта (.json) *</label>
          <input class="input" type="file" id="inpPkgFile" accept=".json,application/json" required />
        </div>
        <div class="field span-2" id="pkgPreviewBox" hidden></div>
        <div class="field span-2">
          <label>Если проект с таким кодом уже существует</label>
          <select class="select" name="on_exists">
            <option value="merge">Дополнить / обновить существующий (Merge, без потери оборудования)</option>
            <option value="error">Отменить с ошибкой (только новый проект)</option>
          </select>
        </div>
        <div class="modal-foot span-2">
          <button type="button" class="btn btn-ghost" id="cImpPkg">Отмена</button>
          <button type="submit" class="btn btn-primary" id="btnRunImpPkg" disabled>Импортировать пакет</button>
        </div>
      </form>`,
        onMount(m) {
            $('#cImpPkg', m).addEventListener('click', closeModal);
            $('#inpPkgFile', m).addEventListener('change', async (e) => {
                const f = e.target.files?.[0];
                const prev = $('#pkgPreviewBox', m);
                const btn = $('#btnRunImpPkg', m);
                if (!f) {
                    parsedPkg = null;
                    prev.hidden = true;
                    btn.disabled = true;
                    return;
                }
                try {
                    const obj = JSON.parse(await f.text());
                    if (!obj?.project?.code || !obj?.project?.name) {
                        throw new Error('В JSON отсутствует блок project.code / project.name');
                    }
                    parsedPkg = obj;
                    const totalSys = countPackageNodes(obj.systems || []);
                    const buildingsCount = obj.project?.extra_config?.buildings?.length || 0;
                    prev.hidden = false;
                    prev.innerHTML = `
            <div class="kpi-box" style="font-size:13px;">
              <div><strong>${esc(obj.project.name)}</strong> <span class="badge badge-ok">${esc(obj.project.code)}</span></div>
              <div class="muted" style="margin-top:4px;">
                Классов верхнего уровня: <strong class="mono">${(obj.systems || []).length}</strong> ·
                Всего систем и подсистем: <strong class="mono">${totalSys}</strong> ·
                Зданий (U) в справочнике: <strong class="mono">${buildingsCount}</strong>
              </div>
            </div>`;
                    btn.disabled = false;
                } catch (err) {
                    parsedPkg = null;
                    prev.hidden = true;
                    btn.disabled = true;
                    toast(`Ошибка чтения пакета: ${err.message}`, 'err');
                }
            });

            $('#frmImpPkg', m).addEventListener('submit', async (e) => {
                e.preventDefault();
                if (!parsedPkg) return;
                const onExists = new FormData(e.target).get('on_exists');
                try {
                    const res = await api.importProjectPackage(parsedPkg, onExists);
                    closeModal();
                    toast(`Проект ${res.project_code}: создано систем ${res.systems_created}, обновлено ${res.systems_updated}`);
                    onDone?.(res);
                } catch (err) {
                    toast(err.message, 'err');
                }
            });
        },
    });
}

async function viewProjectDetail(root, projectId, initialTab = 'equipment') {
    let currentTab = initialTab;
    const [proj, systems, peList, tasks, docs] = await Promise.all([
        api.getProject(projectId),
        api.listProjectSystems(projectId),
        api.listProjectEquipment(projectId),
        api.listTasks({project_id: projectId}),
        api.listDocs({project_id: projectId}),
    ]);

    const sysMap = Object.fromEntries(systems.map((s) => [s.id, s]));
    const issuer = state.organizations.find((o) => o.id === proj.issuing_org_id);

    root.innerHTML = `
    <div class="page-head">
      <div>
        <div class="breadcrumbs"><a href="#projects">Проекты</a><span>/</span><span>${esc(proj.code)}</span></div>
        <h1 class="page-title">${esc(proj.name)}</h1>
        <p class="page-sub">
          ${esc(proj.plant_name_rus || 'Объект не указан')} · Шаблон: <span class="mono">${esc(proj.master_title)}</span> · Язык: <span class="mono">${esc(proj.language)}</span>
          ${issuer ? ` · Выпускающая: <strong>${esc(issuer.short_name_rus || issuer.full_name_rus)}</strong>` : ''}
        </p>
      </div>
      <div class="actions-row">
        <button type="button" class="btn btn-ghost" id="pEditProj">Изменить проект</button>
        <button type="button" class="btn btn-pine" id="pAddEq">+ Добавить оборудование</button>
        <button type="button" class="btn btn-ghost" id="pImpEqPkg">↑ Импорт комплекта</button>
        <button type="button" class="btn btn-ember" id="pNewTask">+ Новая задача</button>
      </div>
    </div>

    <div class="seg-track sub-tabs" id="projTabs">
      <span class="seg-glider"></span>
      <button type="button" class="${currentTab === 'equipment' ? 'is-active' : ''}" data-tab="equipment">Оборудование (${peList.length})</button>
      <button type="button" class="${currentTab === 'systems' ? 'is-active' : ''}" data-tab="systems">Системы и подсистемы (${systems.length})</button>
      <button type="button" class="${currentTab === 'tasks' ? 'is-active' : ''}" data-tab="tasks">Задачи (${tasks.length})</button>
      <button type="button" class="${currentTab === 'docs' ? 'is-active' : ''}" data-tab="docs">Документы (${docs.length})</button>
    </div>

    <section class="card-well has-hud">
      <span class="hud-tl"></span><span class="hud-br"></span>
      <div id="projTabContent"></div>
    </section>`;

    mountGliders(root);

    const renderTab = (tab) => {
        currentTab = tab;
        const box = $('#projTabContent', root);

        if (tab === 'equipment') {
            box.innerHTML = peList.length ? `
        <div class="table-wrap"><table class="data-table">
          <thead><tr><th>KKS</th><th>Система / Подсистема</th><th>Изделие / Модель</th><th>Класс / Сейсм. / ПНАЭ</th><th></th></tr></thead>
          <tbody>
            ${peList.map((pe) => {
                const sys = sysMap[pe.system_id];
                const par = sys && sys.parent_id ? sysMap[sys.parent_id] : null;
                const sysLabel = par ? `${par.code} / ${sys.code}` : (sys ? sys.code : 'Общий уровень');
                return `
                <tr>
                  <td class="mono" style="font-weight:600;color:var(--brand-ember-text);">${esc(pe.kks_code || '—')}</td>
                  <td class="mono">${esc(sysLabel)}</td>
                  <td>
                    <strong>${esc(pe.equipment?.name_rus || '')}</strong>
                    <div class="muted" style="font-size:12px;">${esc([pe.equipment?.brand, pe.equipment?.model].filter(Boolean).join(' · '))}</div>
                  </td>
                  <td class="mono muted" style="font-size:12px;">${esc([pe.safety_class, pe.seismic_category, pe.pnae_group].filter(Boolean).join(' / ') || '—')}</td>
                  <td class="cell-actions">
                    <div class="actions-row">
                      <button type="button" class="btn btn-sm btn-ghost" data-edit-pe="${pe.id}">Изменить</button>
                      <button type="button" class="btn btn-sm btn-danger" data-rm-pe="${pe.id}">✕</button>
                    </div>
                  </td>
                </tr>`;
            }).join('')}
          </tbody>
        </table></div>` : `<div class="empty-state">В проекте нет оборудования. Нажмите «+ Добавить оборудование» (можно указать сразу список KKS).</div>`;

            $$('[data-edit-pe]', box).forEach((btn) => btn.addEventListener('click', () => {
                const pe = peList.find((x) => x.id === Number(btn.dataset.editPe));
                showEditProjectEquipmentModal(projectId, pe, systems, () => viewProjectDetail(root, projectId, 'equipment'));
            }));
            $$('[data-rm-pe]', box).forEach((btn) => btn.addEventListener('click', async () => {
                if (!confirm('Убрать позицию оборудования из проекта?')) return;
                try {
                    await api.removeProjectEquipment(projectId, btn.dataset.rmPe);
                    toast('Позиция удалена');
                    viewProjectDetail(root, projectId, 'equipment');
                } catch (e) {
                    toast(e.message, 'err');
                }
            }));
        } else if (tab === 'systems') {
            const byParent = {};
            systems.forEach((s) => {
                const key = s.parent_id ?? 'root';
                (byParent[key] ||= []).push(s);
            });

            const buildFlatTree = (parentKey, depth = 0, out = []) => {
                (byParent[parentKey] || []).forEach((node) => {
                    out.push({node, depth});
                    buildFlatTree(node.id, depth + 1, out);
                });
                return out;
            };
            const flatNodes = buildFlatTree('root');

            box.innerHTML = `
        <div class="toolbar">
          <div class="toolbar-left">
            <input class="input" id="sysFilterInp" type="search" placeholder="Фильтр по коду KKS, названию, зданию..." style="min-width:270px;" />
            <span class="mono muted" id="sysCountLbl" style="font-size:12px;">Узлов: ${flatNodes.length}</span>
          </div>
          <div class="actions-row">
            <a class="btn btn-sm btn-ghost" href="/api/projects/${projectId}/export-package">↓ Экспорт .json</a>
            <label class="btn btn-sm btn-pine" style="cursor:pointer;">
              ↑ Импорт систем <input type="file" id="inpSysMergeFile" accept=".json" hidden />
            </label>
            <button type="button" class="btn btn-sm btn-primary" id="btnAddSys">+ Добавить систему</button>
          </div>
        </div>
        <div id="sysTreeWrap"></div>`;

            const renderSysTable = (q = '') => {
                const needle = q.trim().toLowerCase();
                const filtered = needle
                    ? flatNodes.filter(({node: s}) =>
                        `${s.code} ${s.name_rus} ${s.name_eng} ${s.building_rus}`.toLowerCase().includes(needle)
                    )
                    : flatNodes;
                $('#sysCountLbl', box).textContent = `Узлов: ${filtered.length} / ${flatNodes.length}`;
                const wrap = $('#sysTreeWrap', box);
                if (!filtered.length) {
                    wrap.innerHTML = `<div class="empty-state">Системы не найдены.</div>`;
                    return;
                }
                wrap.innerHTML = `
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Код KKS</th><th>Наименование (РУС / ENG)</th><th>Здание / Блок</th><th></th></tr></thead>
            <tbody>
              ${filtered.map(({node: s, depth}) => `
                <tr>
                  <td class="mono" style="font-weight:${depth === 0 ? 700 : 600};padding-left:${11 + depth * 22}px;${depth >= 2 ? 'color:var(--brand-ember-text);' : ''}">
                    ${depth > 0 ? '↳ ' : ''}${esc(s.code)}
                  </td>
                  <td><strong>${esc(s.name_rus)}</strong><div class="muted" style="font-size:12px;">${esc(s.name_eng)}</div></td>
                  <td style="font-size:12.5px;">${esc(s.building_rus || '—')}<div class="muted" style="font-size:11.5px;">${esc(s.building_eng)}</div></td>
                  <td class="cell-actions">
                    <div class="actions-row">
                      <button type="button" class="btn btn-sm btn-pine" data-add-sub="${s.id}">+ Подсистема</button>
                      <button type="button" class="btn btn-sm btn-ghost" data-edit-sys="${s.id}">Изменить</button>
                      <button type="button" class="btn btn-sm btn-danger" data-del-sys="${s.id}">✕</button>
                    </div>
                  </td>
                </tr>`).join('')}
            </tbody>
          </table></div>`;

                $$('[data-add-sub]', wrap).forEach((b) => b.addEventListener('click', () =>
                    showSystemModal(projectId, null, Number(b.dataset.addSub), () => viewProjectDetail(root, projectId, 'systems'))
                ));
                $$('[data-edit-sys]', wrap).forEach((b) => b.addEventListener('click', () => {
                    const s = systems.find((x) => x.id === Number(b.dataset.editSys));
                    showSystemModal(projectId, s, s.parent_id, () => viewProjectDetail(root, projectId, 'systems'));
                }));
                $$('[data-del-sys]', wrap).forEach((b) => b.addEventListener('click', async () => {
                    if (!confirm('Удалить систему и все её подсистемы?')) return;
                    try {
                        await api.deleteProjectSystem(projectId, b.dataset.delSys);
                        toast('Удалено');
                        viewProjectDetail(root, projectId, 'systems');
                    } catch (e) {
                        toast(e.message, 'err');
                    }
                }));
            };

            $('#sysFilterInp', box).addEventListener('input', (e) => renderSysTable(e.target.value));
            $('#btnAddSys', box).addEventListener('click', () => showSystemModal(projectId, null, null, () => viewProjectDetail(root, projectId, 'systems')));
            $('#inpSysMergeFile', box).addEventListener('change', async (e) => {
                const f = e.target.files?.[0];
                if (!f) return;
                try {
                    const obj = JSON.parse(await f.text());
                    const sysList = Array.isArray(obj) ? obj : (obj.systems || []);
                    const res = await api.importProjectSystems(projectId, {systems: sysList, update_existing: true});
                    toast(`Импорт систем: создано ${res.systems_created}, обновлено ${res.systems_updated}`);
                    viewProjectDetail(root, projectId, 'systems');
                } catch (err) {
                    toast(err.message, 'err');
                }
            });

            renderSysTable();
        } else if (tab === 'tasks') {
            box.innerHTML = tasks.length ? `
        <div class="table-wrap"><table class="data-table">
          <thead><tr><th>Задача</th><th>Тип</th><th>Статус</th><th>Срок</th><th></th></tr></thead>
          <tbody>
            ${tasks.map((t) => `
              <tr>
                <td><a class="row-link" href="#task/${t.id}">${esc(t.title)}</a></td>
                <td class="mono muted" style="font-size:12px;">${esc(TASK_TYPE_LABELS[t.task_type] || t.task_type)}</td>
                <td><span class="badge ${t.status === 'done' ? 'badge-ok' : 'badge-info'}">${esc(TASK_STATUS_LABELS[t.status] || t.status)}</span></td>
                <td class="mono muted">${fmtDate(t.due_date)}</td>
                <td class="cell-actions"><div class="actions-row"><a class="btn btn-sm btn-pine" href="#task/${t.id}">Матрица →</a></div></td>
              </tr>`).join('')}
          </tbody>
        </table></div>` : `<div class="empty-state">Задач по проекту пока нет.</div>`;
        } else if (tab === 'docs') {
            box.innerHTML = docs.length ? `
        <div class="table-wrap"><table class="data-table">
          <thead><tr><th>Шифр</th><th>Тип</th><th>Наименование</th><th>KKS</th><th>Версия</th><th>Статус</th></tr></thead>
          <tbody>
            ${docs.map((d) => `
              <tr>
                <td class="mono"><a class="row-link" href="#document/${d.id}">${esc(d.designation || `Документ #${d.id}`)}</a></td>
                <td><span class="badge">${esc(d.doc_type)}</span></td>
                <td>${esc(d.title_rus)}</td>
                <td class="mono muted" style="font-size:12px;">${esc(d.kks_list.join(', ') || d.document_kks || '—')}</td>
                <td class="mono">v${d.current_version?.version_num || 1}</td>
                <td>${d.needs_rebuild ? `<span class="badge badge-warn">Пересобрать</span>` : `<span class="badge badge-ok">Актуален</span>`}</td>
              </tr>`).join('')}
          </tbody>
        </table></div>` : `<div class="empty-state">Документов в проекте пока нет.</div>`;
        }
    };

    $$('[data-tab]', root).forEach((b) => b.addEventListener('click', () => {
        activateTrackButton($('#projTabs', root), b);
        renderTab(b.dataset.tab);
    }));
    $('#pEditProj').addEventListener('click', () => showProjectModal(proj, () => viewProjectDetail(root, projectId, currentTab)));
    $('#pAddEq').addEventListener('click', () => showAddProjectEquipmentModal(projectId, systems, () => viewProjectDetail(root, projectId, 'equipment')));
    $('#pNewTask').addEventListener('click', () => showCreateTaskModal(projectId, () => viewProjectDetail(root, projectId, 'tasks')));
    $('#pImpEqPkg', root).addEventListener('click', () => showImportEquipmentPackageModal(projectId, () => viewProjectDetail(root, projectId, 'equipment')));

    renderTab(currentTab);
}

function showSystemModal(projectId, existing, parentId, onDone) {
    const s = existing || {};
    openModal({
        eyebrow: parentId ? 'ПОДСИСТЕМА' : 'СИСТЕМА ПРОЕКТА',
        title: existing ? `Изменить ${s.code}` : (parentId ? 'Новая подсистема' : 'Новая система'),
        html: `
      <form id="frmSys" class="form-grid">
        <div class="field"><label>Код *</label><input class="input mono" name="code" required value="${esc(s.code || '')}" placeholder="${parentId ? '00KPG73' : '00KPG'}" /></div>
        <div class="field"><label>Здание (РУС)</label><input class="input" name="building_rus" value="${esc(s.building_rus || '')}" /></div>
        <div class="field span-2"><label>Наименование (РУС) *</label><input class="input" name="name_rus" required value="${esc(s.name_rus || '')}" /></div>
        <div class="field span-2"><label>Наименование (ENG)</label><input class="input" name="name_eng" value="${esc(s.name_eng || '')}" /></div>
        <div class="field span-2"><label>Здание (ENG)</label><input class="input" name="building_eng" value="${esc(s.building_eng || '')}" /></div>
        <div class="modal-foot span-2">
          <button type="button" class="btn btn-ghost" id="cSys">Отмена</button>
          <button type="submit" class="btn btn-primary">Сохранить</button>
        </div>
      </form>`,
        onMount(m) {
            $('#cSys', m).addEventListener('click', closeModal);
            $('#frmSys', m).addEventListener('submit', async (e) => {
                e.preventDefault();
                const body = Object.fromEntries(new FormData(e.target).entries());
                body.parent_id = parentId || null;
                try {
                    if (existing) await api.updateProjectSystem(projectId, existing.id, body);
                    else await api.createProjectSystem(projectId, body);
                    closeModal();
                    toast('Сохранено');
                    onDone?.();
                } catch (err) {
                    toast(err.message, 'err');
                }
            });
        },
    });
}

async function showAddProjectEquipmentModal(projectId, systems, onDone) {
    const catalog = await api.listEquipment();
    openModal({
        eyebrow: 'ПРИВЯЗКА ИЗДЕЛИЯ К ПРОЕКТУ (ПОДДЕРЖКА СПИСКА KKS)',
        title: 'Добавить оборудование в проект',
        html: catalog.length ? `
      <form id="frmAddPE" class="form-grid">
        <div class="field span-2"><label>Изделие из каталога *</label>
          <select class="select" name="equipment_id" required>
            ${catalog.map((eq) => `<option value="${eq.id}">${esc(eq.name_rus)} · ${esc(eq.brand)} ${esc(eq.model)}</option>`).join('')}
          </select>
        </div>
        <div class="field span-2"><label>Система / Подсистема</label>
          <select class="select" name="system_id">${buildSystemOptions(systems)}</select>
        </div>
        <div class="field span-2">
          <label>Код(ы) KKS (можно через запятую, слэш или диапазон)</label>
          <textarea class="textarea mono" name="kks_raw" style="min-height:66px;" placeholder="00KPG73AP011/012/021 или 10-40KPK50CF001"></textarea>
        </div>
        <div class="field"><label>Класс безопасности</label><input class="input mono" name="safety_class" placeholder="3Н" /></div>
        <div class="field"><label>Сейсмостойкость</label><input class="input mono" name="seismic_category" placeholder="II" /></div>
        <div class="field"><label>Группа ПНАЭ Г-7-010-89</label><input class="input mono" name="pnae_group" placeholder="C" /></div>
        <div class="field"><label>Климатическое исполнение</label><input class="input" name="climate_execution" placeholder="УХЛ4" /></div>
        <div class="modal-foot span-2">
          <button type="button" class="btn btn-ghost" id="cPE">Отмена</button>
          <button type="submit" class="btn btn-primary">Добавить позиции</button>
        </div>
      </form>` : `<div class="empty-state">Каталог пуст. Сначала создайте изделие в разделе <a class="row-link" href="#equipment" id="goEq">«Оборудование»</a>.</div>`,
        onMount(m) {
            $('#goEq', m)?.addEventListener('click', closeModal);
            $('#cPE', m)?.addEventListener('click', closeModal);
            $('#frmAddPE', m)?.addEventListener('submit', async (e) => {
                e.preventDefault();
                const raw = Object.fromEntries(new FormData(e.target).entries());
                try {
                    const added = await api.addProjectEquipmentBatch(projectId, {
                        ...raw,
                        equipment_id: Number(raw.equipment_id),
                        system_id: raw.system_id ? Number(raw.system_id) : null,
                    });
                    closeModal();
                    toast(`Добавлено позиций в проект: ${added.length}`);
                    onDone?.();
                } catch (err) {
                    toast(err.message, 'err');
                }
            });
        },
    });
}

function showEditProjectEquipmentModal(projectId, pe, systems, onDone) {
    openModal({
        eyebrow: `ПОЗИЦИЯ #${pe.id}`,
        title: `Изменить позицию ${pe.kks_code || ''}`,
        html: `
      <form id="frmEditPE" class="form-grid">
        <div class="field"><label>Код KKS</label><input class="input mono" name="kks_code" value="${esc(pe.kks_code)}" /></div>
        <div class="field"><label>Система / Подсистема</label><select class="select" name="system_id">${buildSystemOptions(systems, pe.system_id)}</select></div>
        <div class="field"><label>Класс безопасности</label><input class="input mono" name="safety_class" value="${esc(pe.safety_class)}" /></div>
        <div class="field"><label>Сейсмостойкость</label><input class="input mono" name="seismic_category" value="${esc(pe.seismic_category)}" /></div>
        <div class="field"><label>Группа ПНАЭ</label><input class="input mono" name="pnae_group" value="${esc(pe.pnae_group)}" /></div>
        <div class="field"><label>Климатическое исполнение</label><input class="input" name="climate_execution" value="${esc(pe.climate_execution)}" /></div>
        <div class="modal-foot span-2">
          <button type="button" class="btn btn-ghost" id="cEPE">Отмена</button>
          <button type="submit" class="btn btn-primary">Сохранить</button>
        </div>
      </form>`,
        onMount(m) {
            $('#cEPE', m).addEventListener('click', closeModal);
            $('#frmEditPE', m).addEventListener('submit', async (e) => {
                e.preventDefault();
                const raw = Object.fromEntries(new FormData(e.target).entries());
                raw.system_id = raw.system_id ? Number(raw.system_id) : null;
                try {
                    await api.updateProjectEquipment(projectId, pe.id, raw);
                    closeModal();
                    toast('Позиция обновлена');
                    onDone?.();
                } catch (err) {
                    toast(err.message, 'err');
                }
            });
        },
    });
}

// ============================================================================
// ЭКРАН 3: Оборудование (Плитки .media-tile + Сортируемый список)
// ============================================================================
async function viewEquipment(root, initialQuery = '') {
    let currentQuery = initialQuery;
    let rawList = await api.listEquipment(currentQuery);

    root.innerHTML = `
    <div class="page-head">
      <div>
        <div class="micro-tag">02 · ГЛОБАЛЬНЫЙ КАТАЛОГ ИЗДЕЛИЙ</div>
        <h1 class="page-title">Оборудование</h1>
        <p class="page-sub">Единый справочник изделий, фото, изготовители, поставщики и применяемость по ГОСТ 2.501</p>
      </div>
      <div class="actions-row">
        <div class="seg-track" id="eqViewSeg">
          <span class="seg-glider"></span>
          <button type="button" class="${state.eqView === 'tiles' ? 'is-active' : ''}" data-eq-view="tiles">Плитки</button>
          <button type="button" class="${state.eqView === 'list' ? 'is-active' : ''}" data-eq-view="list">Список</button>
        </div>
        <button type="button" class="btn btn-primary" id="btnNewEq">+ Новое изделие</button>
        <button type="button" class="btn btn-pine" id="btnImpEqPkg">↑ Импорт комплекта</button>
      </div>
    </div>

    <div class="toolbar">
      <div class="toolbar-left">
        <input class="input" id="eqSearch" type="search" value="${esc(currentQuery)}" placeholder="Поиск по названию, бренду, модели..." style="min-width:280px;" />
        <button type="button" class="btn btn-sm btn-ghost" id="btnEqSearch">Найти</button>
      </div>
      <span class="mono muted" id="eqCountLbl" style="font-size:12px;">Изделий: ${rawList.length}</span>
    </div>

    <div id="eqBody"></div>`;

    mountGliders(root);

    const reloadAndRender = async () => {
        rawList = await api.listEquipment(currentQuery);
        $('#eqCountLbl', root).textContent = `Изделий: ${rawList.length}`;
        renderBody();
    };

    const renderBody = () => {
        const box = $('#eqBody', root);
        const list = sortRows(rawList, state.sortEq, {
            name: (x) => x.name_rus,
            brand: (x) => x.brand || x.manufacturer?.short_name_rus || '',
            model: (x) => x.model,
            okpd: (x) => x.okpd_code,
        });

        if (!list.length) {
            box.innerHTML = `<div class="empty-state">Изделия не найдены. Создайте первую запись.</div>`;
            return;
        }

        if (state.eqView === 'tiles') {
            box.innerHTML = `
        <div class="cards-grid">
          ${list.map((eq, idx) => `
            <article class="media-tile ${eq.image_path ? 'has-photo' : ''}" data-open-eq="${eq.id}">
              ${eq.image_path ? `<img class="media-tile-bg" src="/api/equipment/${eq.id}/image?t=${Date.now()}" alt="${esc(eq.name_rus)}" />` : ''}
              <div class="media-tile-top">
                ${eq.image_path
                ? `<span class="badge badge-ok">${esc(eq.model || 'ИЗДЕЛИЕ')}</span>`
                : `<div class="stamp-tile stamp-sm"><span>${String(idx + 1).padStart(2, '0')}</span></div>`}
                ${eq.okpd_code ? `<span class="badge">${esc(eq.okpd_code)}</span>` : ''}
              </div>
              <div class="media-tile-bottom">
                <div class="micro-tag">${esc(eq.brand || eq.manufacturer?.short_name_rus || 'ОБОРУДОВАНИЕ')} · ${esc(eq.model || '—')}</div>
                <h2 class="media-tile-title">${esc(eq.name_rus)}</h2>
                <div class="media-tile-sub">${esc(eq.name_eng || (eq.supplier ? `Поставщик: ${eq.supplier.short_name_rus || eq.supplier.full_name_rus}` : ''))}</div>
              </div>
              <div class="tile-hover-actions" onclick="event.stopPropagation()">
                <button type="button" class="tile-act-btn" data-open-eq="${eq.id}" title="Карточка и применяемость">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
                </button>
                <label class="tile-act-btn" title="Загрузить фото">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/></svg>
                  <input type="file" data-eq-photo="${eq.id}" accept="image/png,image/jpeg,image/webp" hidden />
                </label>
                <button type="button" class="tile-act-btn" data-eq-edit="${eq.id}" title="Редактировать">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 20h9"/><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/></svg>
                </button>
                <button type="button" class="tile-act-btn is-danger" data-eq-del="${eq.id}" title="Удалить">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/></svg>
                </button>
              </div>
            </article>`).join('')}
        </div>`;
        } else {
            box.innerHTML = `
        <section class="card-well has-hud">
          <span class="hud-tl"></span><span class="hud-br"></span>
          <div class="table-wrap"><table class="data-table">
            <thead><tr>
              ${sortTh('Наименование (РУС / ENG)', 'name', state.sortEq)}
              ${sortTh('Бренд / Изготовитель', 'brand', state.sortEq)}
              ${sortTh('Модель', 'model', state.sortEq)}
              ${sortTh('ОКПД2 / КД', 'okpd', state.sortEq)}
              <th></th>
            </tr></thead>
            <tbody>
              ${list.map((eq) => `
                <tr>
                  <td>
                    <a href="javascript:void(0)" class="row-link" data-open-eq="${eq.id}">${esc(eq.name_rus)}</a>
                    ${eq.name_eng ? `<div class="muted" style="font-size:12px;">${esc(eq.name_eng)}</div>` : ''}
                  </td>
                  <td>${esc(eq.brand || eq.manufacturer?.short_name_rus || '—')}</td>
                  <td class="mono">${esc(eq.model || '—')}</td>
                  <td class="mono muted" style="font-size:12px;">${esc([eq.okpd_code, eq.kd_designation].filter(Boolean).join(' · ') || '—')}</td>
                  <td class="cell-actions">
                    <div class="actions-row">
                      <button type="button" class="btn btn-sm btn-pine" data-open-eq="${eq.id}">Карточка</button>
                      <button type="button" class="btn btn-sm btn-ghost" data-eq-edit="${eq.id}">Изменить</button>
                      <button type="button" class="btn btn-sm btn-danger" data-eq-del="${eq.id}">✕</button>
                    </div>
                  </td>
                </tr>`).join('')}
            </tbody>
          </table></div>
        </section>`;
            bindSortHeaders(box, state.sortEq, renderBody);
        }

        $$('[data-open-eq]', box).forEach((el) => el.addEventListener('click', () =>
            showEquipmentDetailModal(Number(el.dataset.openEq), reloadAndRender)
        ));
        $$('[data-eq-photo]', box).forEach((inp) => inp.addEventListener('change', async (e) => {
            const f = e.target.files?.[0];
            if (!f) return;
            try {
                await api.uploadEquipmentImage(Number(inp.dataset.eqPhoto), f);
                toast('Фото изделия обновлено');
                await reloadAndRender();
            } catch (err) {
                toast(err.message, 'err');
            }
        }));
        $$('[data-eq-edit]', box).forEach((b) => b.addEventListener('click', (e) => {
            e.stopPropagation();
            const item = rawList.find((x) => x.id === Number(b.dataset.eqEdit));
            showEquipmentModal(item, reloadAndRender);
        }));
        $$('[data-eq-del]', box).forEach((b) => b.addEventListener('click', async (e) => {
            e.stopPropagation();
            if (!confirm('Удалить изделие из справочника?')) return;
            try {
                await api.deleteEquipment(b.dataset.eqDel);
                toast('Изделие удалено');
                await reloadAndRender();
            } catch (err) {
                toast(err.message, 'err');
            }
        }));
    };

    $$('[data-eq-view]', root).forEach((b) => b.addEventListener('click', () => {
        state.eqView = b.dataset.eqView;
        try {
            localStorage.setItem(EQ_VIEW_KEY, state.eqView);
        } catch (_) {
        }
        activateTrackButton($('#eqViewSeg', root), b);
        renderBody();
    }));

    const doSearch = () => {
        currentQuery = $('#eqSearch', root).value.trim();
        reloadAndRender();
    };
    $('#btnEqSearch', root).addEventListener('click', doSearch);
    $('#eqSearch', root).addEventListener('keydown', (e) => {
        if (e.key === 'Enter') doSearch();
    });
    $('#btnNewEq', root).addEventListener('click', () => showEquipmentModal(null, reloadAndRender));
    $('#btnImpEqPkg', root).addEventListener('click', () => showImportEquipmentPackageModal(null, reloadAndRender));

    renderBody();
}

async function showEquipmentDetailModal(equipmentId, onChanged) {
    const res = await api.getEquipmentUsage(equipmentId);
    const eq = res.equipment;
    openModal({
        eyebrow: `КАРТОЧКА ИЗДЕЛИЯ #${eq.id} · ГОСТ 2.501`,
        title: eq.name_rus,
        html: `
      <div style="display:grid;grid-template-columns:220px minmax(0,1fr);gap:16px;margin-bottom:16px;">
        <div>
          <div class="eq-tile-media" style="border-radius:14px;border:1px solid var(--border-strong);height:170px;">
            ${eq.image_path
            ? `<img id="eqModalImg" src="/api/equipment/${eq.id}/image?t=${Date.now()}" alt="${esc(eq.name_rus)}" />`
            : `<div class="eq-tile-placeholder"><span>Нет фото</span></div>`}
          </div>
          <label class="btn btn-sm btn-ghost" style="width:100%;margin-top:8px;cursor:pointer;">
            Загрузить фото <input type="file" id="inpEqPhoto" accept="image/png,image/jpeg,image/webp" hidden />
          </label>
        </div>
        <div style="display:flex;flex-direction:column;gap:6px;font-size:13px;">
          <div><span class="muted">ENG:</span> ${esc(eq.name_eng || '—')}</div>
          <div><span class="muted">Бренд:</span> <strong>${esc(eq.brand || '—')}</strong> · <span class="muted">Модель:</span> <span class="mono">${esc(eq.model || '—')}</span></div>
          <div><span class="muted">Изготовитель:</span> ${esc(eq.manufacturer?.full_name_rus || '—')}</div>
          <div><span class="muted">Поставщик:</span> ${esc(eq.supplier?.full_name_rus || '—')}</div>
          <div><span class="muted">ОКПД2:</span> <span class="mono">${esc(eq.okpd_code || '—')}</span> · <span class="muted">КД:</span> <span class="mono">${esc(eq.kd_designation || '—')}</span></div>
          ${eq.notes ? `<div class="muted" style="margin-top:4px;">${esc(eq.notes)}</div>` : ''}
          <div class="actions-row" style="margin-top:auto;padding-top:8px;">
            <button type="button" class="btn btn-sm btn-pine" id="btnEqDetEdit">Редактировать</button>
            <button type="button" class="btn btn-sm btn-danger" id="btnEqDetDel">Удалить</button>
          </div>
        </div>
      </div>

      <div class="micro-tag" style="margin-bottom:8px;">ПРИМЕНЯЕМОСТЬ В ПРОЕКТАХ (${res.usages.length})</div>
      ${res.usages.length ? `
        <div style="display:flex;flex-direction:column;gap:8px;">
          ${res.usages.map((u) => `
            <div style="padding:10px 12px;border-radius:10px;background:var(--bg-surface);border:1px solid var(--border-subtle);">
              <div style="display:flex;justify-content:space-between;gap:8px;margin-bottom:5px;">
                <a class="row-link" href="#project/${u.project_id}" data-close-mod>${esc(u.project_code)} — ${esc(u.project_name)}</a>
                <span class="mono" style="color:var(--brand-ember-text);">${esc(u.kks_code || 'Без KKS')}${u.system_code ? ` · ${esc(u.system_code)}` : ''}</span>
              </div>
              <div class="actions-row">
                ${u.documents.length
            ? u.documents.map((d) => `<a class="badge badge-info" style="text-decoration:none;" href="#document/${d.id}" data-close-mod>${esc(d.doc_type)} · ${esc(d.designation || `#${d.id}`)}</a>`).join('')
            : `<span class="muted" style="font-size:12px;">Документы не привязаны</span>`}
              </div>
            </div>`).join('')}
        </div>` : `<div class="empty-state" style="padding:18px;">Пока не привязано ни к одному проекту.</div>`}`,
        onMount(m) {
            $$('[data-close-mod]', m).forEach((a) => a.addEventListener('click', closeModal));
            $('#inpEqPhoto', m).addEventListener('change', async (e) => {
                const f = e.target.files?.[0];
                if (!f) return;
                try {
                    await api.uploadEquipmentImage(eq.id, f);
                    toast('Фото изделия обновлено');
                    showEquipmentDetailModal(eq.id, onChanged);
                    onChanged?.();
                } catch (err) {
                    toast(err.message, 'err');
                }
            });
            $('#btnEqDetEdit', m).addEventListener('click', () => showEquipmentModal(eq, onChanged));
            $('#btnEqDetDel', m).addEventListener('click', async () => {
                if (!confirm('Удалить изделие?')) return;
                try {
                    await api.deleteEquipment(eq.id);
                    closeModal();
                    toast('Изделие удалено');
                    onChanged?.();
                } catch (err) {
                    toast(err.message, 'err');
                }
            });
        },
    });
}

function showEquipmentModal(existing, onDone) {
    const eq = existing || {};
    const mfrs = getManufacturers();
    const sups = getSuppliers();
    openModal({
        eyebrow: existing ? `РЕДАКТИРОВАНИЕ #${eq.id}` : 'КАТАЛОГ ОБОРУДОВАНИЯ',
        title: existing ? 'Изменить изделие' : 'Новое изделие',
        html: `
      <form id="frmEq" class="form-grid">
        <div class="field"><label>Наименование (РУС) *</label><input class="input" name="name_rus" required value="${esc(eq.name_rus || '')}" placeholder="Насос циркуляционный" /></div>
        <div class="field"><label>Наименование (ENG)</label><input class="input" name="name_eng" value="${esc(eq.name_eng || '')}" placeholder="Circulation pump" /></div>
        <div class="field"><label>Бренд (текст)</label><input class="input" name="brand" value="${esc(eq.brand || '')}" placeholder="C.S.F. Inox S.p.A." /></div>
        <div class="field"><label>Модель / Типоразмер</label><input class="input mono" name="model" value="${esc(eq.model || '')}" placeholder="CS 80-260" /></div>
        <div class="field"><label>Изготовитель (из справочника)</label>
          <select class="select" name="manufacturer_id">
            <option value="">— Не выбран —</option>
            ${mfrs.map((o) => `<option value="${o.id}" ${String(eq.manufacturer_id) === String(o.id) ? 'selected' : ''}>${esc(o.short_name_rus || o.full_name_rus)}</option>`).join('')}
          </select>
        </div>
        <div class="field"><label>Поставщик (из справочника)</label>
          <select class="select" name="supplier_id">
            <option value="">— Не выбран —</option>
            ${sups.map((o) => `<option value="${o.id}" ${String(eq.supplier_id) === String(o.id) ? 'selected' : ''}>${esc(o.short_name_rus || o.full_name_rus)}</option>`).join('')}
          </select>
        </div>
        <div class="field"><label>Код ОКПД2</label><input class="input mono" name="okpd_code" value="${esc(eq.okpd_code || '')}" /></div>
        <div class="field"><label>Обозначение по КД</label><input class="input mono" name="kd_designation" value="${esc(eq.kd_designation || '')}" /></div>
        <div class="field span-2"><label>Примечания</label><textarea class="textarea" name="notes">${esc(eq.notes || '')}</textarea></div>
        <div class="modal-foot span-2">
          <button type="button" class="btn btn-ghost" id="cEq">Отмена</button>
          <button type="submit" class="btn btn-primary">Сохранить</button>
        </div>
      </form>`,
        onMount(m) {
            $('#cEq', m).addEventListener('click', closeModal);
            $('#frmEq', m).addEventListener('submit', async (e) => {
                e.preventDefault();
                const body = Object.fromEntries(new FormData(e.target).entries());
                body.manufacturer_id = body.manufacturer_id ? Number(body.manufacturer_id) : null;
                body.supplier_id = body.supplier_id ? Number(body.supplier_id) : null;
                try {
                    if (existing) await api.updateEquipment(existing.id, body);
                    else await api.createEquipment(body);
                    closeModal();
                    toast(existing ? 'Изделие обновлено' : 'Изделие добавлено');
                    onDone?.();
                } catch (err) {
                    toast(err.message, 'err');
                }
            });
        },
    });
}


async function showImportEquipmentPackageModal(presetProjectId, onDone) {
    const projects = await api.listProjects();
    if (!projects.length) {
        toast('Сначала создайте или импортируйте проект (например, AKKUYU_NPP)', 'warn');
        return;
    }
    const initialPid = presetProjectId || projects[0].id;
    let parsedPkg = null;

    openModal({
        eyebrow: 'ПАКЕТНАЯ РЕГИСТРАЦИЯ ОБОРУДОВАНИЯ И РД (.JSON)',
        title: 'Импорт комплекта оборудования',
        html: `
      <form id="frmImpEqPkg" class="form-grid">
        <div class="field span-2">
          <label>Целевой проект *</label>
          <select class="select" name="project_id" required>
            ${projects.map((p) => `<option value="${p.id}" ${p.id === initialPid ? 'selected' : ''}>${esc(p.code)} — ${esc(p.name)}</option>`).join('')}
          </select>
        </div>
        <div class="field span-2">
          <label>Файл пакета оборудования (.json) *</label>
          <input class="input" type="file" id="inpEqPkgFile" accept=".json,application/json" required />
        </div>
        <div class="field span-2" id="eqPkgPrev" hidden></div>
        <div class="field span-2">
          <label style="display:flex;align-items:center;gap:8px;text-transform:none;letter-spacing:0;font:500 13px var(--font-sans);color:var(--ink-heading);cursor:pointer;">
            <input type="checkbox" name="create_task" checked /> Создать задачу и зарегистрировать матрицу документов из task_plan
          </label>
        </div>
        <div class="modal-foot span-2">
          <button type="button" class="btn btn-ghost" id="cEqPkg">Отмена</button>
          <button type="submit" class="btn btn-primary" id="btnRunEqPkg" disabled>Импортировать комплект</button>
        </div>
      </form>`,
        onMount(m) {
            $('#cEqPkg', m).addEventListener('click', closeModal);
            $('#inpEqPkgFile', m).addEventListener('change', async (e) => {
                const f = e.target.files?.[0];
                const prev = $('#eqPkgPrev', m);
                const btn = $('#btnRunEqPkg', m);
                if (!f) {
                    parsedPkg = null;
                    prev.hidden = true;
                    btn.disabled = true;
                    return;
                }
                try {
                    const obj = JSON.parse(await f.text());
                    if (!Array.isArray(obj.equipment)) throw new Error('В JSON отсутствует массив equipment');
                    parsedPkg = obj;
                    const kksCnt = obj.equipment.reduce((acc, x) => acc + (x.instances?.length || 0), 0);
                    const docsCnt = obj.task_plan?.documents?.length || 0;
                    prev.hidden = false;
                    prev.innerHTML = `
            <div class="kpi-box" style="font-size:13px;">
              <div><strong>Типоразмеров: ${obj.equipment.length}</strong> · <strong>KKS-позиций: ${kksCnt}</strong></div>
              <div class="muted" style="margin-top:4px;">
                Организаций: ${obj.organizations?.length || 0} ·
                Долив систем: ${obj.systems_patch?.length || 0} ·
                Документов в task_plan: <strong class="mono">${docsCnt}</strong>
              </div>
            </div>`;
                    btn.disabled = false;
                } catch (err) {
                    parsedPkg = null;
                    prev.hidden = true;
                    btn.disabled = true;
                    toast(`Ошибка JSON: ${err.message}`, 'err');
                }
            });

            $('#frmImpEqPkg', m).addEventListener('submit', async (e) => {
                e.preventDefault();
                if (!parsedPkg) return;
                const fd = new FormData(e.target);
                const pid = Number(fd.get('project_id'));
                const createTask = fd.has('create_task');
                try {
                    const res = await api.importEquipmentPackage(pid, parsedPkg, createTask);
                    closeModal();
                    toast(`Импорт завершён: изделий +${res.equipment_created}, KKS +${res.instances_created}, документов +${res.docs_created}`);
                    if (res.task_id) {
                        location.hash = `#task/${res.task_id}`;
                    } else {
                        onDone?.(res);
                    }
                } catch (err) {
                    toast(err.message, 'err');
                }
            });
        },
    });
}


// ============================================================================
// ЭКРАН 4: Задачи (сортировка) + Матрица (добавление из каталога + Серия ПС)
// ============================================================================
async function viewTasks(root) {
    const [projects, rawTasks] = await Promise.all([api.listProjects(), api.listTasks()]);
    const projMap = Object.fromEntries(projects.map((p) => [p.id, p]));
    const tasks = sortRows(rawTasks, state.sortTasks, {
        title: (t) => t.title,
        project: (t) => projMap[t.project_id]?.code || '',
        type: (t) => t.task_type,
        status: (t) => t.status,
        due: (t) => t.due_date || '9999-12-31',
        updated: (t) => t.updated_at || '',
    });

    root.innerHTML = `
    <div class="page-head">
      <div>
        <div class="micro-tag">03 · РАБОЧИЕ ЗАДАЧИ</div>
        <h1 class="page-title">Задачи</h1>
        <p class="page-sub">Управление комплектами документации на проект и выбранное оборудование</p>
      </div>
      <button type="button" class="btn btn-ember" id="btnNewTask">+ Новая задача</button>
    </div>

    <section class="card-well has-hud">
      <span class="hud-tl"></span><span class="hud-br"></span>
      ${tasks.length ? `
        <div class="table-wrap"><table class="data-table">
          <thead><tr>
            ${sortTh('Наименование задачи', 'title', state.sortTasks)}
            ${sortTh('Проект', 'project', state.sortTasks)}
            ${sortTh('Тип', 'type', state.sortTasks)}
            ${sortTh('Статус', 'status', state.sortTasks)}
            ${sortTh('Срок', 'due', state.sortTasks)}
            <th></th>
          </tr></thead>
          <tbody>
            ${tasks.map((t) => {
        const pr = projMap[t.project_id];
        return `
                <tr>
                  <td><a class="row-link" href="#task/${t.id}">${esc(t.title)}</a></td>
                  <td class="mono">${pr ? `<a class="row-link" href="#project/${pr.id}">${esc(pr.code)}</a>` : `#${t.project_id}`}</td>
                  <td class="mono muted" style="font-size:12px;">${esc(TASK_TYPE_LABELS[t.task_type] || t.task_type)}</td>
                  <td><span class="badge ${t.status === 'done' ? 'badge-ok' : 'badge-info'}">${esc(TASK_STATUS_LABELS[t.status] || t.status)}</span></td>
                  <td class="mono muted">${fmtDate(t.due_date)}</td>
                  <td class="cell-actions">
                    <div class="actions-row">
                      <a class="btn btn-sm btn-pine" href="#task/${t.id}">Матрица</a>
                      <button type="button" class="btn btn-sm btn-danger" data-del-task="${t.id}">✕</button>
                    </div>
                  </td>
                </tr>`;
    }).join('')}
          </tbody>
        </table></div>` : `<div class="empty-state">Задач пока нет.</div>`}
    </section>`;

    bindSortHeaders(root, state.sortTasks, () => viewTasks(root));
    $('#btnNewTask').addEventListener('click', () => showCreateTaskModal(null, () => viewTasks(root)));
    $$('[data-del-task]', root).forEach((b) => {
        b.addEventListener('click', async () => {
            if (!confirm('Удалить задачу? Сами документы проекта сохранятся.')) return;
            try {
                await api.deleteTask(b.dataset.delTask);
                toast('Задача удалена');
                viewTasks(root);
            } catch (e) {
                toast(e.message, 'err');
            }
        });
    });
}

async function showCreateTaskModal(presetProjectId, onDone) {
    const projects = await api.listProjects();
    if (!projects.length) {
        toast('Сначала создайте проект', 'warn');
        return;
    }
    const initialPid = presetProjectId || projects[0].id;
    const peList = await api.listProjectEquipment(initialPid);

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
        <div class="field span-2"><label>Оборудование проекта</label>
          <div id="taskEqPick" style="max-height:160px;overflow-y:auto;padding:8px;border-radius:10px;background:var(--bg-surface);border:1px solid var(--border-subtle);display:flex;flex-direction:column;gap:5px;"></div>
        </div>
        <div class="field span-2"><label>Описание</label><textarea class="textarea" name="description"></textarea></div>
        <div class="modal-foot span-2">
          <button type="button" class="btn btn-ghost" id="cTask">Отмена</button>
          <button type="submit" class="btn btn-ember">Создать задачу</button>
        </div>
      </form>`,
        onMount(m) {
            const renderPe = (list) => {
                $('#taskEqPick', m).innerHTML = list.length
                    ? list.map((pe) => `
              <label style="display:flex;align-items:center;gap:8px;text-transform:none;letter-spacing:0;font:400 13px var(--font-sans);color:var(--ink-primary);cursor:pointer;">
                <input type="checkbox" name="pe_ids" value="${pe.id}" checked />
                <span class="mono" style="color:var(--brand-ember-text);">${esc(pe.kks_code || `#${pe.id}`)}</span>
                <span>${esc(pe.equipment?.name_rus || '')}</span>
              </label>`).join('')
                    : `<span class="muted" style="font-size:12px;">В проекте пока нет оборудования (можно добавить прямо из Матрицы).</span>`;
            };
            renderPe(peList);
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
                        description: fd.get('description') || '',
                        project_equipment_ids: fd.getAll('pe_ids').map(Number),
                    });
                    closeModal();
                    toast('Задача создана');
                    onDone?.();
                } catch (err) {
                    toast(err.message, 'err');
                }
            });
        },
    });
}

async function viewTaskMatrix(root, taskId) {
    const data = await api.getTaskMatrix(taskId);
    const {task, project, columns, rows, documents} = data;
    state.selectedMatrixRows.clear();
    state.selectedMatrixDocs.clear();

    const kdGroups = Array.from(new Set(rows.map((r) => r.group_code).filter(Boolean))).sort();
    // Если фильтр остался от другой задачи и такой группы здесь нет — сбрасываем
    if (state.matrixGroupFilter && !kdGroups.includes(state.matrixGroupFilter)) {
        state.matrixGroupFilter = '';
    }

    const mainCols = ['passport', 'manual', 'tk', 'toir', 'kttd', 'mk', 'zik', 'zk', 'vrk'];

    root.innerHTML = `
    <div class="page-head">
      <div>
        <div class="breadcrumbs">
          <a href="#projects">Проекты</a><span>/</span>
          <a href="#project/${project.id}">${esc(project.code)}</a><span>/</span>
          <a href="#tasks">Задачи</a><span>/</span><span>#${task.id}</span>
        </div>
        <h1 class="page-title">${esc(task.title)}</h1>
        <p class="page-sub">Матрица комплектности · KKS-позиций: <strong class="mono">${rows.length}</strong> · Документов: <strong class="mono">${documents.length}</strong></p>
      </div>
      <div class="actions-row">
        <select class="select" id="taskStatusSel" style="width:auto;">
          ${Object.entries(TASK_STATUS_LABELS).map(([k, v]) => `<option value="${k}" ${task.status === k ? 'selected' : ''}>${v}</option>`).join('')}
        </select>
        <button type="button" class="btn btn-pine" id="btnTaskAddEq">+ Оборудование</button>
        <button type="button" class="btn btn-ghost" id="btnFanoutPs">+ Серия ПС по KKS</button>
        <button type="button" class="btn btn-ghost" id="btnGroupDoc">+ Групповой док.</button>
        <button type="button" class="btn btn-ghost" id="btnLintTask">✓ Линтер</button>
        <button type="button" class="btn btn-ember" id="btnGenTask">▶ Сгенерировать</button>
      </div>
    </div>

    <section class="card-well has-hud">
      <span class="hud-tl"></span><span class="hud-br"></span>
      <div class="toolbar">
        <div class="toolbar-left">
          <div class="seg-track" id="mxModeSeg">
            <span class="seg-glider"></span>
            <button type="button" class="${state.matrixGroupMode === 'kd' ? 'is-active' : ''}" data-mx-mode="kd">По типоразмерам КД</button>
            <button type="button" class="${state.matrixGroupMode === 'kks' ? 'is-active' : ''}" data-mx-mode="kks">По KKS (${rows.length})</button>
          </div>
          ${kdGroups.length ? `
            <select class="select" id="mxGroupFilter" style="width:auto;min-width:190px;">
              <option value="">Все группы КД (${kdGroups.length})</option>
              ${kdGroups.map((g) => `<option value="${esc(g)}" ${state.matrixGroupFilter === g ? 'selected' : ''}>${esc(g)}</option>`).join('')}
            </select>` : ''}
          <span class="badge badge-ok">● Актуален</span>
          <span class="badge badge-warn">▲ Пересобрать</span>
          <span class="badge badge-info">○ Черновик</span>
        </div>
        <div class="actions-row">
          <button type="button" class="btn btn-sm btn-pine" id="btnBatchContentImp">↑ Пакет JSON (NotebookLM)</button>
          <label style="display:inline-flex;align-items:center;gap:6px;font-size:12px;color:var(--ink-muted);cursor:pointer;">
            <input type="checkbox" id="chkAllCols" ${state.showAllMatrixCols ? 'checked' : ''} /> Все 12 типов
          </label>
          <button type="button" class="btn btn-sm btn-ghost" id="btnSelectAllDocs">Выбрать видимые док.</button>
        </div>
      </div>

      <div id="mxTableWrap"></div>
    </section>`;

    mountGliders(root);

    const cellDocsForPeIds = (peIds, docType) => {
        const idSet = new Set(peIds);
        return documents.filter(
            (d) => d.doc_type === docType && d.project_equipment_ids.some((id) => idSet.has(id))
        );
    };

    const renderMatrixTable = () => {
        const wrap = $('#mxTableWrap', root);
        const visibleCols = state.showAllMatrixCols ? columns : columns.filter((c) => mainCols.includes(c.code));
        const filteredRows = state.matrixGroupFilter
            ? rows.filter((r) => r.group_code === state.matrixGroupFilter)
            : rows;

        if (!filteredRows.length) {
            wrap.innerHTML = `<div class="empty-state">Оборудование не найдено. Нажмите «+ Оборудование» или сбросьте фильтр группы КД.</div>`;
            return;
        }

        // Формируем строки таблицы в зависимости от выбранного режима ('kd' или 'kks')
        let displayRows = [];
        if (state.matrixGroupMode === 'kd') {
            const byEq = new Map();
            for (const r of filteredRows) {
                if (!byEq.has(r.equipment_id)) {
                    byEq.set(r.equipment_id, {
                        equipment_id: r.equipment_id,
                        kd_designation: r.kd_designation || '',
                        group_code: r.group_code || '',
                        equipment_name_rus: r.equipment_name_rus,
                        brand: r.brand,
                        model: r.model,
                        dn_mm: r.dn_mm || '',
                        body_material: r.body_material || '',
                        pe_ids: [],
                        kks_list: [],
                        systems: new Set(),
                    });
                }
                const entry = byEq.get(r.equipment_id);
                entry.pe_ids.push(r.project_equipment_id);
                if (r.kks_code) entry.kks_list.push(r.kks_code);
                const sp = [r.system_parent_code, r.system_code].filter(Boolean).join(' / ');
                if (sp) entry.systems.add(sp);
            }
            displayRows = Array.from(byEq.values());
        } else {
            displayRows = filteredRows.map((r) => {
                const sp = [r.system_parent_code, r.system_code].filter(Boolean).join(' / ');
                return {
                    equipment_id: r.equipment_id,
                    kd_designation: r.kd_designation || '',
                    group_code: r.group_code || '',
                    equipment_name_rus: r.equipment_name_rus,
                    brand: r.brand,
                    model: r.model,
                    dn_mm: r.dn_mm || '',
                    body_material: r.body_material || '',
                    pe_ids: [r.project_equipment_id],
                    kks_list: r.kks_code ? [r.kks_code] : [],
                    systems: new Set(sp ? [sp] : []),
                };
            });
        }

        wrap.innerHTML = `
        <div class="table-wrap"><table class="matrix-table">
          <thead><tr>
            <th class="sticky-col">
              <label style="display:inline-flex;align-items:center;gap:7px;cursor:pointer;">
                <input type="checkbox" id="chkAllRows" />
                ${state.matrixGroupMode === 'kd'
            ? `Типоразмер КД (${displayRows.length})`
            : `Оборудование KKS (${displayRows.length})`}
              </label>
            </th>
            ${visibleCols.map((c) => `<th title="${esc(c.default_name_rus)}">${esc(c.short_label)}</th>`).join('')}
          </tr></thead>
          <tbody>
            ${displayRows.map((item) => {
            const peIdsAttr = item.pe_ids.join(',');
            const sysArr = Array.from(item.systems);
            const kksPreview = item.kks_list.slice(0, 4).join(', ') + (item.kks_list.length > 4 ? ` … (+${item.kks_list.length - 4})` : '');
            const allRowSelected = item.pe_ids.every((id) => state.selectedMatrixRows.has(id));

            const titleHtml = state.matrixGroupMode === 'kd'
                ? `<div class="mono" style="font-weight:600;color:var(--brand-ember-text);">
                         ${esc(item.kd_designation || `Изделие #${item.equipment_id}`)}
                         <span class="badge badge-info" style="margin-left:5px;font-size:10px;" title="${esc(item.kks_list.join(', '))}">${item.kks_list.length} KKS</span>
                       </div>
                       <div style="font-weight:600;color:var(--ink-heading);">${esc(item.equipment_name_rus)}</div>
                       <div class="muted" style="font-size:11.5px;">${esc([item.model, sysArr.join(', ')].filter(Boolean).join(' · '))}</div>`
                : `<div class="mono" style="font-weight:600;color:var(--brand-ember-text);">
                         ${esc(item.kks_list[0] || `Поз. #${item.pe_ids[0]}`)}
                         ${sysArr.length ? `<span class="badge" style="margin-left:5px;font-size:10px;">${esc(sysArr[0])}</span>` : ''}
                       </div>
                       <div style="font-weight:600;color:var(--ink-heading);">${esc(item.equipment_name_rus)}</div>
                       <div class="muted" style="font-size:11.5px;">${esc([item.kd_designation, item.model].filter(Boolean).join(' · '))}</div>`;

            return `
                <tr>
                  <td class="sticky-col">
                    <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:8px;">
                      <label style="display:flex;align-items:flex-start;gap:8px;cursor:pointer;" title="${esc(kksPreview)}">
                        <input type="checkbox" class="row-chk" data-pe-ids="${peIdsAttr}" ${allRowSelected ? 'checked' : ''} style="margin-top:3px;" />
                        <div>${titleHtml}</div>
                      </label>
                      <button type="button" class="icon-btn" title="Убрать из задачи" data-rm-pe-ids="${peIdsAttr}">✕</button>
                    </div>
                  </td>
                  ${visibleCols.map((c) => {
                const list = cellDocsForPeIds(item.pe_ids, c.code);
                if (!list.length) {
                    return `<td class="mx-cell"><button type="button" class="mx-add" data-reg-pe-ids="${peIdsAttr}" data-reg-kks="${esc(item.kks_list.join(', '))}" data-reg-type="${c.code}" title="Создать ${esc(c.short_label)}">+</button></td>`;
                }
                return `<td class="mx-cell">${list.map((d) => {
                    const v = d.current_version;
                    const st = (d.needs_rebuild || d.template_outdated) ? 'st-warn'
                        : (v && (v.has_pdf || v.has_docx) ? 'st-ok' : 'st-draft');
                    const icon = st === 'st-ok' ? '✓' : (st === 'st-warn' ? '▲' : '○');
                    const checked = state.selectedMatrixDocs.has(d.document_id) ? 'checked' : '';
                    return `
                            <span style="display:inline-flex;align-items:center;gap:3px;">
                              <input type="checkbox" class="mx-doc-check" value="${d.document_id}" ${checked} />
                              <a class="mx-doc-pill ${st}" href="#document/${d.document_id}" title="${esc(d.designation || d.doc_type)}${d.document_kks ? ` · ${d.document_kks}` : ''}">
                                <span>v${v?.version_num || 1} ${icon}</span>
                                ${d.is_group ? `<span style="opacity:.75;">×${d.project_equipment_ids.length}</span>` : ''}
                              </a>
                            </span>`;
                }).join('')}</td>`;
            }).join('')}
                </tr>`;
        }).join('')}
          </tbody>
        </table></div>`;

        // Чекбоксы строк (поддерживают сразу 1 KKS или группу KKS в режиме типоразмеров)
        $('#chkAllRows', wrap)?.addEventListener('change', (e) => {
            $$('.row-chk', wrap).forEach((cb) => {
                cb.checked = e.target.checked;
                cb.dataset.peIds.split(',').map(Number).forEach((id) => {
                    if (cb.checked) state.selectedMatrixRows.add(id);
                    else state.selectedMatrixRows.delete(id);
                });
            });
        });

        $$('.row-chk', wrap).forEach((cb) => cb.addEventListener('change', () => {
            cb.dataset.peIds.split(',').map(Number).forEach((id) => {
                if (cb.checked) state.selectedMatrixRows.add(id);
                else state.selectedMatrixRows.delete(id);
            });
        }));

        // Чекбоксы документов (синхронизируются во всех строках для групповых документов)
        $$('.mx-doc-check', wrap).forEach((cb) => cb.addEventListener('change', () => {
            const id = Number(cb.value);
            $$(`.mx-doc-check[value="${id}"]`, wrap).forEach((el) => {
                el.checked = cb.checked;
            });
            if (cb.checked) state.selectedMatrixDocs.add(id);
            else state.selectedMatrixDocs.delete(id);
        }));

        // Удаление позиции(й) из задачи
        $$('[data-rm-pe-ids]', wrap).forEach((btn) => btn.addEventListener('click', async () => {
            const ids = btn.dataset.rmPeIds.split(',').map(Number);
            if (ids.length > 1 && !confirm(`Убрать все ${ids.length} позиций KKS этого типоразмера из задачи?`)) return;
            try {
                for (const id of ids) await api.removeTaskEquipment(taskId, id);
                toast(`Убрано позиций из задачи: ${ids.length}`);
                viewTaskMatrix(root, taskId);
            } catch (e) {
                toast(e.message, 'err');
            }
        }));

        // Регистрация документа по клику на "+"
        $$('[data-reg-pe-ids]', wrap).forEach((btn) => btn.addEventListener('click', () => {
            const ids = btn.dataset.regPeIds.split(',').map(Number);
            showRegisterDocModal(
                taskId,
                btn.dataset.regType,
                ids,
                ids.length === 1 ? (btn.dataset.regKks || '') : '',
                () => viewTaskMatrix(root, taskId),
                ids.length > 1
            );
        }));
    };

    // Переключатель режима группировки (с плавным перетеканием овала)
    $$('[data-mx-mode]', root).forEach((b) => b.addEventListener('click', () => {
        state.matrixGroupMode = b.dataset.mxMode;
        activateTrackButton($('#mxModeSeg', root), b);
        renderMatrixTable();
    }));

    $('#mxGroupFilter', root)?.addEventListener('change', (e) => {
        state.matrixGroupFilter = e.target.value;
        renderMatrixTable();
    });

    $('#taskStatusSel').addEventListener('change', async (e) => {
        try {
            await api.updateTask(taskId, {status: e.target.value});
            toast('Статус обновлён');
        } catch (err) {
            toast(err.message, 'err');
        }
    });

    $('#chkAllCols').addEventListener('change', (e) => {
        state.showAllMatrixCols = e.target.checked;
        renderMatrixTable();
    });

    $('#btnSelectAllDocs').addEventListener('click', () => {
        const visibleChecks = $$('.mx-doc-check', root);
        const visibleIds = Array.from(new Set(visibleChecks.map((cb) => Number(cb.value))));
        const allSelected = visibleIds.length > 0 && visibleIds.every((id) => state.selectedMatrixDocs.has(id));
        visibleIds.forEach((id) => {
            if (allSelected) state.selectedMatrixDocs.delete(id);
            else state.selectedMatrixDocs.add(id);
        });
        visibleChecks.forEach((cb) => {
            cb.checked = !allSelected;
        });
    });

    // Пакетная загрузка контента из NotebookLM
    $('#btnBatchContentImp').addEventListener('click', () => {
        let batchPayload = null;
        openModal({
            eyebrow: `ЗАДАЧА #${taskId} · NOTEBOOKLM → CALLIDUS`,
            title: 'Пакетная загрузка разделов JSON',
            html: `
              <form id="frmBatchJson" class="form-grid">
                <div class="field span-2">
                  <label>Файл пакетного ответа NotebookLM (.json) *</label>
                  <input class="input" type="file" id="inpBatchJson" accept=".json,application/json" required />
                  <div class="muted" style="font-size:12px;">
                    Ожидаемый формат: <span class="mono">{"items": [{"designation": "ТДГУ.491.03.10.00.000 ЗИК", "user_content_json": {...}}]}</span>
                  </div>
                </div>
                <div class="field span-2" id="batchJsonHint" hidden></div>
                <div class="modal-foot span-2">
                  <button type="button" class="btn btn-ghost" id="cBatchJson">Отмена</button>
                  <button type="submit" class="btn btn-primary" id="btnRunBatchJson" disabled>Загрузить в документы</button>
                </div>
              </form>`,
            onMount(m) {
                $('#cBatchJson', m).addEventListener('click', closeModal);
                $('#inpBatchJson', m).addEventListener('change', async (e) => {
                    const f = e.target.files?.[0];
                    const hint = $('#batchJsonHint', m);
                    const btn = $('#btnRunBatchJson', m);
                    if (!f) {
                        batchPayload = null;
                        hint.hidden = true;
                        btn.disabled = true;
                        return;
                    }
                    try {
                        const raw = JSON.parse(await f.text());
                        const items = Array.isArray(raw) ? raw : raw.items;
                        if (!Array.isArray(items) || !items.length) throw new Error('Нужен непустой массив items');
                        batchPayload = {items, create_new_version_if_approved: true};
                        hint.hidden = false;
                        hint.innerHTML = `<div class="kpi-box" style="font-size:13px;">Найдено документов для обновления: <strong class="mono">${items.length}</strong></div>`;
                        btn.disabled = false;
                    } catch (err) {
                        batchPayload = null;
                        hint.hidden = true;
                        btn.disabled = true;
                        toast(`Ошибка JSON: ${err.message}`, 'err');
                    }
                });
                $('#frmBatchJson', m).addEventListener('submit', async (e) => {
                    e.preventDefault();
                    if (!batchPayload) return;
                    try {
                        const res = await api.importTaskContentBatch(taskId, batchPayload);
                        closeModal();
                        const nf = res.not_found?.length ? ` (не найдено: ${res.not_found.length})` : '';
                        toast(`Обновлено документов: ${res.updated_documents}${nf}`);
                        viewTaskMatrix(root, taskId);
                    } catch (err) {
                        toast(err.message, 'err');
                    }
                });
            },
        });
    });


    $('#btnTaskAddEq').addEventListener('click', async () => {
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
          <button type="button" class="${!available.length ? 'is-active' : ''}" data-ae-tab="cat">Из глобального каталога (${catalog.length})</button>
        </div>
        <div id="aeTabProj" ${available.length ? '' : 'hidden'}>
          ${available.length ? `
            <form id="frmAddTE">
              <div style="max-height:260px;overflow-y:auto;display:flex;flex-direction:column;gap:6px;">
                ${available.map((pe) => `
                  <label style="display:flex;align-items:center;gap:8px;cursor:pointer;padding:7px 9px;border-radius:9px;background:var(--bg-surface);">
                    <input type="checkbox" name="pe_ids" value="${pe.id}" checked />
                    <span class="mono" style="color:var(--brand-ember-text);">${esc(pe.kks_code || `#${pe.id}`)}</span>
                    <span>${esc(pe.equipment?.name_rus || '')} · ${esc(pe.equipment?.model || '')}</span>
                  </label>`).join('')}
              </div>
              <div class="modal-foot"><button type="button" class="btn btn-ghost" data-cmod>Отмена</button><button type="submit" class="btn btn-primary">Добавить выбранные</button></div>
            </form>` : `<div class="empty-state">Все позиции проекта уже добавлены. Переключитесь на вкладку «Из глобального каталога».</div>`}
        </div>
        <div id="aeTabCat" ${!available.length ? '' : 'hidden'}>
          ${catalog.length ? `
            <form id="frmAddCatTE" class="form-grid">
              <div class="field span-2"><label>Изделие из каталога *</label>
                <select class="select" name="equipment_id" required>
                  ${catalog.map((eq) => `<option value="${eq.id}">${esc(eq.name_rus)} · ${esc(eq.brand)} ${esc(eq.model)}</option>`).join('')}
                </select>
              </div>
              <div class="field span-2"><label>Система / Подсистема проекта</label><select class="select" name="system_id">${buildSystemOptions(systems)}</select></div>
              <div class="field span-2"><label>Список KKS (через запятую, слэш или диапазон)</label>
                <textarea class="textarea mono" name="kks_raw" style="min-height:68px;" placeholder="00KPB21CF001/005/011 или 10-40KPK50CF001"></textarea>
              </div>
              <div class="field"><label>Класс безоп.</label><input class="input mono" name="safety_class" /></div>
              <div class="field"><label>Сейсмостойкость</label><input class="input mono" name="seismic_category" /></div>
              <div class="modal-foot span-2"><button type="button" class="btn btn-ghost" data-cmod>Отмена</button><button type="submit" class="btn btn-primary">Привязать к проекту и задаче</button></div>
            </form>` : `<div class="empty-state">Глобальный каталог пуст.</div>`}
        </div>`,
            onMount(m) {
                mountGliders(m);
                $$('[data-cmod]', m).forEach((b) => b.addEventListener('click', closeModal));
                $$('[data-ae-tab]', m).forEach((btn) => {
                    btn.addEventListener('click', () => {
                        activateTrackButton($('#addEqTabs', m), btn);
                        $('#aeTabProj', m).hidden = btn.dataset.aeTab !== 'proj';
                        $('#aeTabCat', m).hidden = btn.dataset.aeTab !== 'cat';
                    });
                });
                $('#frmAddTE', m)?.addEventListener('submit', async (e) => {
                    e.preventDefault();
                    const ids = new FormData(e.target).getAll('pe_ids').map(Number);
                    try {
                        await api.addTaskEquipment(taskId, ids);
                        closeModal();
                        toast(`Добавлено: ${ids.length}`);
                        viewTaskMatrix(root, taskId);
                    } catch (err) {
                        toast(err.message, 'err');
                    }
                });
                $('#frmAddCatTE', m)?.addEventListener('submit', async (e) => {
                    e.preventDefault();
                    const raw = Object.fromEntries(new FormData(e.target).entries());
                    try {
                        const res = await api.addTaskEquipmentFromCatalog(taskId, {
                            ...raw,
                            equipment_id: Number(raw.equipment_id),
                            system_id: raw.system_id ? Number(raw.system_id) : null,
                        });
                        closeModal();
                        toast(`Создано и добавлено позиций: ${res.count}`);
                        viewTaskMatrix(root, taskId);
                    } catch (err) {
                        toast(err.message, 'err');
                    }
                });
            },
        });
    });

    $('#btnFanoutPs').addEventListener('click', () => {
        const selected = Array.from(state.selectedMatrixRows);
        const targetIds = selected.length ? selected : rows.map((r) => r.project_equipment_id);
        if (!targetIds.length) {
            toast('Сначала добавьте оборудование в задачу', 'warn');
            return;
        }
        let baseJson = {};
        const issuers = getIssuers();
        openModal({
            eyebrow: `СЕРИЙНЫЙ ВЫПУСК ПАСПОРТОВ · ${targetIds.length} ПОЗ. KKS`,
            title: 'Создать серию ПС по KKS (с учётом систем)',
            html: `
        <form id="frmFanout" class="form-grid">
          <div class="field"><label>Маска шифра (опционально)</label><input class="input mono" name="designation_template" placeholder="СМ1622.00.00.00.01.{seq:03d}ПС" /></div>
          <div class="field"><label>Начальный № {seq}</label><input class="input mono" type="number" name="start_seq" value="1" min="1" /></div>
          <div class="field"><label>Шаблон</label>
            <select class="select" name="master_title_override">
              <option value="">По настройкам проекта</option>
              ${state.templates.masters.map((m) => `<option value="${esc(m)}">${esc(m)}</option>`).join('')}
            </select>
          </div>
          <div class="field"><label>Язык</label>
            <select class="select" name="language_override">
              <option value="">По настройкам проекта</option>
              ${state.templates.languages.map((l) => `<option value="${esc(l)}">${esc(l)}</option>`).join('')}
            </select>
          </div>
          <div class="field span-2"><label>Выпускающая организация</label>
            <select class="select" name="issuing_org_override_id">
              <option value="">По настройкам проекта</option>
              ${issuers.map((o) => `<option value="${o.id}">${esc(o.short_name_rus || o.full_name_rus)}</option>`).join('')}
            </select>
          </div>
          <div class="field span-2">
            <label>Эталонный JSON паспорта (общие разделы, KKS и система подставятся индивидуально)</label>
            <input class="input" type="file" id="inpFanoutJson" accept=".json" />
            <div id="fanoutHint" class="muted" style="font-size:12px;">Если не загружать файл — создадутся черновые ПС, готовые к заполнению.</div>
          </div>
          <div class="field span-2">
            <label style="display:flex;align-items:center;gap:8px;text-transform:none;letter-spacing:0;font:500 13px var(--font-sans);color:var(--ink-heading);cursor:pointer;">
              <input type="checkbox" name="overwrite_existing" /> Обновить контент уже существующих черновых ПС
            </label>
          </div>
          <div class="modal-foot span-2"><button type="button" class="btn btn-ghost" id="cFan">Отмена</button><button type="submit" class="btn btn-ember">Создать серию ПС (${targetIds.length})</button></div>
        </form>`,
            onMount(m) {
                $('#cFan', m).addEventListener('click', closeModal);
                $('#inpFanoutJson', m).addEventListener('change', async (e) => {
                    const f = e.target.files?.[0];
                    if (!f) return;
                    try {
                        baseJson = JSON.parse(await f.text());
                        $('#fanoutHint', m).textContent = `✓ Загружен эталон ${f.name} (разделов: ${Object.keys(baseJson).length})`;
                    } catch {
                        toast('Ошибка чтения JSON', 'err');
                        baseJson = {};
                    }
                });
                $('#frmFanout', m).addEventListener('submit', async (e) => {
                    e.preventDefault();
                    const fd = new FormData(e.target);
                    try {
                        const res = await api.fanoutPassports(taskId, {
                            project_equipment_ids: targetIds,
                            designation_template: fd.get('designation_template') || '',
                            start_seq: Number(fd.get('start_seq') || 1),
                            master_title_override: fd.get('master_title_override') || null,
                            language_override: fd.get('language_override') || null,
                            issuing_org_override_id: fd.get('issuing_org_override_id') ? Number(fd.get('issuing_org_override_id')) : null,
                            base_content_json: baseJson,
                            overwrite_existing: fd.has('overwrite_existing'),
                        });
                        closeModal();
                        toast(`Создано ПС: ${res.created_doc_ids.length}, обновлено: ${res.updated_doc_ids.length}`);
                        viewTaskMatrix(root, taskId);
                    } catch (err) {
                        toast(err.message, 'err');
                    }
                });
            },
        });
    });

    $('#btnGroupDoc').addEventListener('click', () => {
        const selected = Array.from(state.selectedMatrixRows);
        if (!selected.length) {
            toast('Отметьте чекбоксами строки оборудования', 'warn');
            return;
        }
        const kksPreview = rows.filter((r) => selected.includes(r.project_equipment_id)).map((r) => r.kks_code).filter(Boolean).join(', ');
        showRegisterDocModal(taskId, 'manual', selected, kksPreview, () => viewTaskMatrix(root, taskId), true);
    });

    $('#btnLintTask').addEventListener('click', () => showTaskLintModal(taskId, () => viewTaskMatrix(root, taskId)));

    $('#btnGenTask').addEventListener('click', () => {
        const chosenIds = Array.from(state.selectedMatrixDocs);
        openGenerateModal({
            eyebrow: `ГЕНЕРАЦИЯ ПАКЕТА · ЗАДАЧА #${taskId}`,
            title: chosenIds.length ? `Сгенерировать выбранные (${chosenIds.length} док.)` : `Сгенерировать все документы задачи (${documents.length})`,
            templates: state.templates,
            issuers: getIssuers(),
            defaultZip: true,
            async onSubmit(opts) {
                const res = await api.generateTask(taskId, {document_ids: chosenIds, ...opts});
                toast(`Поставлено в очередь: JOB #${res.job_id}`);
                openQueueDrawer(res.job_id);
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
        <div class="field"><label>Шифр (обозначение)</label><input class="input mono" name="designation" placeholder="СМ1619.10.00.00.00.301" /></div>
        <div class="field"><label>Шаблон</label>
          <select class="select" name="master_title_override">
            <option value="">По проекту</option>
            ${state.templates.masters.map((m) => `<option value="${esc(m)}">${esc(m)}</option>`).join('')}
          </select>
        </div>
        <div class="field"><label>Язык</label>
          <select class="select" name="language_override">
            <option value="">По проекту</option>
            ${state.templates.languages.map((l) => `<option value="${esc(l)}">${esc(l)}</option>`).join('')}
          </select>
        </div>
        <div class="field span-2"><label>Выпускающая организация</label>
          <select class="select" name="issuing_org_override_id">
            <option value="">По проекту</option>
            ${issuers.map((o) => `<option value="${o.id}">${esc(o.short_name_rus || o.full_name_rus)}</option>`).join('')}
          </select>
        </div>
        <div class="field span-2"><label>Код документа (KKS)</label><input class="input mono" name="document_kks" value="${esc(defaultKks)}" /></div>
        <div class="field span-2">
          <label>Импорт JSON-контента (опционально)</label>
          <input class="input" type="file" id="inpJsonFile" accept=".json" />
          <div id="jsonFileHint" class="muted" style="font-size:12px;">Можно загрузить готовый JSON сразу или позже в карточке.</div>
        </div>
        <div class="modal-foot span-2"><button type="button" class="btn btn-ghost" id="cReg">Отмена</button><button type="submit" class="btn btn-primary">Зарегистрировать</button></div>
      </form>`,
        onMount(m) {
            $('#cReg', m).addEventListener('click', closeModal);
            $('#inpJsonFile', m).addEventListener('change', async (e) => {
                const f = e.target.files?.[0];
                if (!f) return;
                try {
                    uploadedJson = JSON.parse(await f.text());
                    const meta = uploadedJson.metadata || {};
                    if (meta.document_designation && !$('[name="designation"]', m).value) $('[name="designation"]', m).value = meta.document_designation;
                    $('#jsonFileHint', m).textContent = `✓ Загружен ${f.name} (ключей: ${Object.keys(uploadedJson).length})`;
                } catch {
                    toast('Невалидный JSON', 'err');
                    uploadedJson = {};
                }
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
                    closeModal();
                    toast('Документ зарегистрирован');
                    onDone?.();
                } catch (err) {
                    toast(err.message, 'err');
                }
            });
        },
    });
}

// ============================================================================
// ЭКРАН 5: Документы (сортировка) + Карточка документа (3 плавные вкладки + Версии)
// ============================================================================
async function viewDocuments(root, filters = {}) {
    const [projects, rawDocs] = await Promise.all([api.listProjects(), api.listDocs(filters)]);
    const docs = sortRows(rawDocs, state.sortDocs, {
        designation: (d) => d.designation || `#${d.id}`,
        project: (d) => d.project_code,
        type: (d) => d.doc_type,
        kks: (d) => d.kks_list.join(', ') || d.document_kks || '',
        ver: (d) => d.current_version?.version_num || 0,
    });

    root.innerHTML = `
    <div class="page-head">
      <div>
        <div class="micro-tag">04 · СКВОЗНОЙ РЕЕСТР ДОКУМЕНТАЦИИ</div>
        <h1 class="page-title">Документы</h1>
        <p class="page-sub">Сортируемый реестр ЭД и РД, переключение версий и пакетная генерация</p>
      </div>
      <button type="button" class="btn btn-ember" id="btnGenSelectedDocs">▶ Сгенерировать выбранные</button>
    </div>

    <section class="card-well has-hud">
      <span class="hud-tl"></span><span class="hud-br"></span>
      <div class="toolbar">
        <div class="toolbar-left">
          <input class="input" id="docQ" type="search" value="${esc(filters.q || '')}" placeholder="Шифр, KKS или название..." />
          <select class="select" id="docProj">
            <option value="">Все проекты</option>
            ${projects.map((p) => `<option value="${p.id}" ${String(filters.project_id) === String(p.id) ? 'selected' : ''}>${esc(p.code)}</option>`).join('')}
          </select>
          <select class="select" id="docType">
            <option value="">Все типы</option>
            ${state.docTypes.map((dt) => `<option value="${dt.code}" ${filters.doc_type === dt.code ? 'selected' : ''}>${esc(dt.short_label)} (${dt.code})</option>`).join('')}
          </select>
          <button type="button" class="btn btn-sm btn-ghost" id="btnDocFilter">Применить</button>
        </div>
        <span class="mono muted" style="font-size:12px;">Найдено: ${docs.length}</span>
      </div>

      ${docs.length ? `
        <div class="table-wrap"><table class="data-table">
          <thead><tr>
            <th style="width:32px;"><input type="checkbox" id="chkAllDocsTbl" /></th>
            ${sortTh('Шифр / Наименование', 'designation', state.sortDocs)}
            ${sortTh('Проект', 'project', state.sortDocs)}
            ${sortTh('Тип', 'type', state.sortDocs)}
            ${sortTh('KKS', 'kks', state.sortDocs)}
            ${sortTh('Версия', 'ver', state.sortDocs)}
            <th>Артефакты</th>
          </tr></thead>
          <tbody>
            ${docs.map((d) => {
        const v = d.current_version;
        return `
                <tr>
                  <td><input type="checkbox" class="doc-row-chk" value="${d.id}" /></td>
                  <td>
                    <a class="row-link mono" href="#document/${d.id}">${esc(d.designation || `Документ #${d.id}`)}</a>
                    <div class="muted" style="font-size:12px;">${esc(d.title_rus)}</div>
                  </td>
                  <td class="mono"><a class="row-link" href="#project/${d.project_id}">${esc(d.project_code)}</a></td>
                  <td><span class="badge">${esc(d.doc_type)}</span></td>
                  <td class="mono muted" style="font-size:12px;">${esc(d.kks_list.join(', ') || d.document_kks || '—')}</td>
                  <td><span class="badge ${d.needs_rebuild ? 'badge-warn' : 'badge-ok'}">v${v?.version_num || 1}${d.needs_rebuild ? ' ▲' : ''}</span></td>
                  <td class="cell-actions">
                    <div class="actions-row">
                      ${v?.docx_path ? `<a class="btn btn-sm btn-ghost" href="/api/docs/versions/${v.id}/download/docx">DOCX</a>` : ''}
                      ${v?.pdf_path ? `<a class="btn btn-sm btn-pine" href="/api/docs/versions/${v.id}/download/pdf">PDF (${v.page_count || '?'} с.)</a>` : ''}
                      ${(!v?.docx_path && !v?.pdf_path) ? `<span class="muted" style="font-size:12px;">Не собран</span>` : ''}
                    </div>
                  </td>
                </tr>`;
    }).join('')}
          </tbody>
        </table></div>` : `<div class="empty-state">Документы не найдены.</div>`}
    </section>`;

    bindSortHeaders(root, state.sortDocs, () => viewDocuments(root, filters));
    const applyF = () => viewDocuments(root, {
        q: $('#docQ').value.trim(),
        project_id: $('#docProj').value,
        doc_type: $('#docType').value
    });
    $('#btnDocFilter').addEventListener('click', applyF);
    $('#docQ').addEventListener('keydown', (e) => {
        if (e.key === 'Enter') applyF();
    });
    $('#chkAllDocsTbl')?.addEventListener('change', (e) => $$('.doc-row-chk', root).forEach((cb) => {
        cb.checked = e.target.checked;
    }));

    $('#btnGenSelectedDocs').addEventListener('click', () => {
        const ids = $$('.doc-row-chk:checked', root).map((cb) => Number(cb.value));
        if (!ids.length) {
            toast('Выберите хотя бы один документ', 'warn');
            return;
        }
        openGenerateModal({
            eyebrow: `ГЕНЕРАЦИЯ ИЗ РЕЕСТРА`,
            title: `Сгенерировать документы (${ids.length} шт.)`,
            templates: state.templates,
            issuers: getIssuers(),
            defaultZip: ids.length > 1,
            async onSubmit(opts) {
                const res = await api.generateDocs({document_ids: ids, ...opts});
                toast(`Поставлено в очередь: JOB #${res.job_id}`);
                openQueueDrawer(res.job_id);
            },
        });
    });
}

async function viewDocumentDetail(root, docId, initialTab = 'preview', selectedVerId = null) {
    let currentTab = initialTab;
    const doc = await api.getDoc(docId);
    const targetVerId = selectedVerId || doc.current_version_id || doc.versions[doc.versions.length - 1]?.id;
    const [verDetail, previewRes] = await Promise.all([
        api.getDocVersion(docId, targetVerId),
        api.previewReadable(docId, targetVerId).catch((err) => ({
            valid: false,
            errors: [{path: 'root', code: 'API_ERROR', message: err.message, received: '', line: null, hint: ''}],
            preview: null,
        })),
    ]);

    const isCurrent = verDetail.id === doc.current_version_id;
    const isReadonly = verDetail.status === 'approved' || !isCurrent;
    const issuers = getIssuers();

    root.innerHTML = `
    <div class="page-head">
      <div>
        <div class="breadcrumbs">
          <a href="#projects">Проекты</a><span>/</span>
          <a href="#project/${doc.project_id}">${esc(doc.project_code)}</a><span>/</span>
          <a href="#documents">Документы</a><span>/</span><span>#${doc.id}</span>
        </div>
        <h1 class="page-title">${esc(doc.designation || `Документ #${doc.id}`)}</h1>
        <p class="page-sub">${esc(doc.title_rus)} · Тип: <span class="mono">${esc(doc.doc_type)}</span> · Просмотр: <strong class="mono">v${verDetail.version_num}</strong></p>
      </div>
      <div class="actions-row">
        <button type="button" class="btn btn-ghost" id="btnLintDoc">✓ Линтер</button>
        <button type="button" class="btn btn-pine" id="btnNewVer">+ Новая версия</button>
        <button type="button" class="btn btn-ember" id="btnGenOne">▶ Сгенерировать</button>
        ${(doc.doc_type === 'vrk' || doc.doc_type === 'vrs')
        ? `<button type="button" class="btn btn-pine" id="btnRefreshVrk">↻ Обновить состав ВРК</button>`
        : doc.doc_type === 've'
            ? `<button type="button" class="btn btn-pine" id="btnRefreshVe">↻ Обновить состав ВЭ</button>`
            : `<button type="button" class="btn btn-ghost" id="btnNbPrompt">Промпт NotebookLM</button>`}


      </div>
    </div>

    <div class="grid-doc-detail">
      <!-- Левая колонка: 3 плавные вкладки (Предпросмотр | PDF | JSON) -->
      <section class="card-well has-hud">
        <span class="hud-tl"></span><span class="hud-br"></span>
        <div class="card-head">
          <div class="seg-track" id="docViewTabs">
            <span class="seg-glider"></span>
            <button type="button" class="${currentTab === 'preview' ? 'is-active' : ''}" data-dtab="preview">Предпросмотр (РУС | ENG)</button>
            <button type="button" class="${currentTab === 'pdf' ? 'is-active' : ''}" data-dtab="pdf">PDF ${verDetail.pdf_path ? `(${verDetail.page_count || '?'} с.)` : ''}</button>
            <button type="button" class="${currentTab === 'json' ? 'is-active' : ''}" data-dtab="json">JSON (исходник)</button>
          </div>
          ${!isCurrent ? `<span class="badge badge-warn">Архивная версия v${verDetail.version_num}</span>` : `<span class="badge badge-ok">Актуальная v${verDetail.version_num}</span>`}
        </div>

        ${!isCurrent ? `
          <div class="kpi-box warn" style="margin-bottom:14px;display:flex;justify-content:space-between;align-items:center;gap:10px;font-size:12.5px;">
            <span>Вы просматриваете предыдущую версию <strong>v${verDetail.version_num}</strong> (только чтение).</span>
            <button type="button" class="btn btn-sm btn-ghost" id="btnBackToCurrent">К актуальной версии →</button>
          </div>` : ''}

        <div id="docTabContent"></div>
      </section>

      <!-- Правая колонка: кликабельные Версии, Реквизиты и Оборудование -->
      <aside style="display:flex;flex-direction:column;gap:14px;">
        <section class="card-well">
          <div class="card-head">
            <h2 class="card-title">Версии (ГОСТ 2.051)</h2>
            <span class="micro-tag">КЛИК — ПЕРЕКЛЮЧИТЬ</span>
          </div>
          <div style="display:flex;flex-direction:column;gap:8px;">
            ${[...doc.versions].reverse().map((v) => `
              <div class="ver-card ${v.id === verDetail.id ? 'is-selected' : ''}" data-switch-ver="${v.id}">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;">
                  <span class="mono" style="font-weight:700;">v${v.version_num} (Изм. ${v.revision_num}) ${v.id === doc.current_version_id ? '★' : ''}</span>
                  <span class="badge ${v.status === 'approved' ? 'badge-ok' : 'badge-info'}">${esc(VER_STATUS_LABELS[v.status] || v.status)}</span>
                </div>
                <div class="mono muted" style="font-size:11px;margin-bottom:7px;">
                  ${v.page_count ? `Стр.: ${v.page_count} · ` : ''}${v.pdf_sha256 ? `SHA256: ${v.pdf_sha256.slice(0, 12)}…` : 'Не собран'}
                </div>
                <div class="actions-row" onclick="event.stopPropagation()">
                  ${v.docx_path ? `<a class="btn btn-sm btn-ghost" href="/api/docs/versions/${v.id}/download/docx">DOCX</a>` : ''}
                  ${v.pdf_path ? `<a class="btn btn-sm btn-pine" href="/api/docs/versions/${v.id}/download/pdf">PDF</a>` : ''}
                </div>
              </div>`).join('')}
          </div>
        </section>

        <section class="card-well">
          <div class="card-head">
            <h2 class="card-title">Реквизиты и шаблон</h2>
            <button type="button" class="btn btn-sm btn-danger" id="btnDelDoc" title="Переместить в корзину (30 дней)">В корзину</button>
          </div>
          <form id="frmDocMeta" style="display:flex;flex-direction:column;gap:9px;">
            <div class="field"><label>Шифр (обозначение)</label><input class="input mono" name="designation" value="${esc(doc.designation)}" /></div>
            <div class="field"><label>Код KKS документа</label><input class="input mono" name="document_kks" value="${esc(doc.document_kks)}" /></div>
            <div class="field"><label>Инвентарный № (ГОСТ 2.501)</label><input class="input mono" name="inv_num" value="${esc(doc.inv_num || '')}" /></div>
            <div class="field"><label>Наименование (РУС)</label><input class="input" name="title_rus" value="${esc(doc.title_rus)}" /></div>
            <div class="field"><label>Шаблон документа</label>
              <select class="select" name="master_title_override">
                <option value="">По проекту</option>
                ${state.templates.masters.map((m) => `<option value="${esc(m)}" ${doc.master_title_override === m ? 'selected' : ''}>${esc(m)}</option>`).join('')}
              </select>
            </div>
            <div class="field"><label>Язык</label>
              <select class="select" name="language_override">
                <option value="">По проекту</option>
                ${state.templates.languages.map((l) => `<option value="${esc(l)}" ${doc.language_override === l ? 'selected' : ''}>${esc(l)}</option>`).join('')}
              </select>
            </div>
            <div class="field"><label>Выпускающая организация</label>
              <select class="select" name="issuing_org_override_id">
                <option value="">По проекту</option>
                ${issuers.map((o) => `<option value="${o.id}" ${String(doc.issuing_org_override_id) === String(o.id) ? 'selected' : ''}>${esc(o.short_name_rus || o.full_name_rus)}</option>`).join('')}
              </select>
            </div>
            <button type="submit" class="btn btn-sm btn-pine">Сохранить реквизиты</button>
          </form>
        </section>

        <section class="card-well">
          <div class="card-head"><h2 class="card-title">Привязанное оборудование (${doc.equipment.length})</h2></div>
          ${doc.equipment.length ? `
            <div style="display:flex;flex-direction:column;gap:6px;">
              ${doc.equipment.map((e) => `
                <div style="padding:7px 9px;border-radius:9px;background:var(--bg-surface);border:1px solid var(--border-subtle);font-size:12.5px;">
                  <div class="mono" style="color:var(--brand-ember-text);font-weight:600;">${esc(e.kks_code || 'Без KKS')}</div>
                  <div>${esc(e.name_rus)} · <span class="muted">${esc([e.brand, e.model].filter(Boolean).join(' '))}</span></div>
                </div>`).join('')}
            </div>` : `<div class="muted" style="font-size:12.5px;">Оборудование не привязано</div>`}
        </section>
      </aside>
    </div>`;

    mountGliders(root);

    const jumpToJsonLine = (lineNum) => {
        const jsonTabBtn = $('[data-dtab="json"]', root);
        activateTrackButton($('#docViewTabs', root), jsonTabBtn);
        renderDocTab('json');
        const ed = $('#docJsonEditor', root);
        if (!ed || !lineNum || lineNum < 1) return;
        const lines = ed.value.split('\n');
        const idx = Math.min(lineNum - 1, lines.length - 1);
        let start = 0;
        for (let i = 0; i < idx; i++) start += lines[i].length + 1;
        const end = start + lines[idx].length;
        ed.focus();
        ed.setSelectionRange(start, end);
        const lh = parseFloat(getComputedStyle(ed).lineHeight) || 19;
        ed.scrollTop = Math.max(0, idx * lh - ed.clientHeight / 3);
    };

    const renderDocTab = (tab) => {
        currentTab = tab;
        const tabBox = $('#docTabContent', root);
        if (tab === 'preview') {
            if (previewRes && previewRes.valid && previewRes.preview) {
                tabBox.innerHTML = renderReadablePreviewHtml(previewRes.preview);
            } else {
                const errs = previewRes?.errors || [];
                tabBox.innerHTML = `
                  <div class="kpi-box err" style="margin-bottom:14px;">
                    <div style="font:700 15px/1.2 var(--font-display);color:var(--ink-heading);margin-bottom:4px;">
                      Предпросмотр недоступен: найдены ошибки в структуре JSON (${errs.length})
                    </div>
                    <div class="muted" style="font-size:12.5px;">
                      Исправьте указанные поля на вкладке «JSON (исходник)» и сохраните версию.
                    </div>
                  </div>
                  <div style="display:flex;flex-direction:column;gap:9px;">
                    ${errs.map((err) => `
                      <div class="lint-item is-err">
                        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:5px;">
                          <div class="actions-row">
                            <span class="badge badge-err mono">${esc(err.path)}</span>
                            ${err.line ? `<span class="badge mono">Строка ${err.line}</span>` : ''}
                            ${err.code ? `<span class="mono muted" style="font-size:11px;">${esc(err.code)}</span>` : ''}
                          </div>
                          ${err.line ? `<button type="button" class="btn btn-sm btn-pine" data-jump-line="${err.line}">К строке ${err.line} в JSON →</button>` : `<button type="button" class="btn btn-sm btn-ghost" data-jump-line="1">Открыть JSON →</button>`}
                        </div>
                        <div style="font-size:13px;color:var(--ink-heading);font-weight:600;">${esc(err.message)}</div>
                        ${err.received ? `<div class="mono muted" style="font-size:11.5px;margin-top:3px;">Получено → ${esc(err.received)}</div>` : ''}
                        ${err.hint ? `<div style="font-size:12px;color:var(--viz-4);margin-top:5px;">${esc(err.hint)}</div>` : ''}
                      </div>`).join('')}
                  </div>`;

                $$('[data-jump-line]', tabBox).forEach((btn) =>
                    btn.addEventListener('click', () => jumpToJsonLine(Number(btn.dataset.jumpLine)))
                );
            }
        } else if (tab === 'pdf') {
            tabBox.innerHTML = verDetail.pdf_path
                ? `<iframe class="pdf-frame" src="/api/docs/versions/${verDetail.id}/view/pdf" title="PDF предпросмотр"></iframe>`
                : `<div class="empty-state">
            <p style="margin-bottom:12px;">PDF для версии <strong>v${verDetail.version_num}</strong> ещё не сгенерирован.</p>
            <button type="button" class="btn btn-ember" id="btnGenFromPdfTab">▶ Сгенерировать DOCX и PDF</button>
          </div>`;
            $('#btnGenFromPdfTab', tabBox)?.addEventListener('click', () => $('#btnGenOne', root).click());
        } else {
            tabBox.innerHTML = `
        <div class="toolbar">
          <div class="muted" style="font-size:12px;">Редактирование разделов JSON (шапка, организация и KKS подставляются автоматически)</div>
          <div class="actions-row">
            ${!isReadonly ? `<label class="btn btn-sm btn-ghost" style="cursor:pointer;">Импорт .json<input type="file" id="docJsonUpload" accept=".json" hidden /></label>` : ''}
            <button type="button" class="btn btn-sm btn-ghost" id="btnFormatJson" title="Расставляет аккуратные отступы в 2 пробела и проверяет синтаксис JSON">Выровнять JSON</button>
          </div>
        </div>
        <textarea class="textarea json-editor" id="docJsonEditor" ${isReadonly ? 'readonly' : ''}>${esc(JSON.stringify(verDetail.user_content_json || {}, null, 2))}</textarea>
        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;margin-top:12px;flex-wrap:wrap;">
          <div class="actions-row">
            <label class="micro-tag">СТАТУС ВЕРСИИ:</label>
            <select class="select" id="verStatusSel" style="width:auto;" ${isReadonly ? 'disabled' : ''}>
              ${Object.entries(VER_STATUS_LABELS).map(([k, v]) => `<option value="${k}" ${verDetail.status === k ? 'selected' : ''}>${v}</option>`).join('')}
            </select>
          </div>
          <button type="button" class="btn btn-primary" id="btnSaveContent" ${isReadonly ? 'disabled' : ''}>Сохранить контент</button>
        </div>`;

            $('#btnFormatJson', tabBox).addEventListener('click', () => {
                try {
                    $('#docJsonEditor', tabBox).value = JSON.stringify(JSON.parse($('#docJsonEditor', tabBox).value), null, 2);
                    toast('JSON выровнен и проверен');
                } catch (e) {
                    toast(`Синтаксическая ошибка JSON: ${e.message}`, 'err');
                }
            });
            $('#docJsonUpload', tabBox)?.addEventListener('change', async (e) => {
                const f = e.target.files?.[0];
                if (!f) return;
                try {
                    $('#docJsonEditor', tabBox).value = JSON.stringify(JSON.parse(await f.text()), null, 2);
                    toast(`Загружен ${f.name} — нажмите «Сохранить контент»`);
                } catch {
                    toast('Невалидный JSON', 'err');
                }
            });
            $('#btnSaveContent', tabBox).addEventListener('click', async () => {
                try {
                    const parsed = JSON.parse($('#docJsonEditor', tabBox).value);
                    await api.updateDocVersion(docId, verDetail.id, {
                        user_content_json: parsed,
                        status: $('#verStatusSel', tabBox).value
                    });
                    toast('Контент версии сохранён');
                    viewDocumentDetail(root, docId, 'json', verDetail.id);
                } catch (err) {
                    toast(err.message, 'err');
                }
            });
        }
    };

    $$('[data-dtab]', root).forEach((b) => b.addEventListener('click', () => {
        activateTrackButton($('#docViewTabs', root), b);
        renderDocTab(b.dataset.dtab);
    }));
    $$('[data-switch-ver]', root).forEach((card) => card.addEventListener('click', () =>
        viewDocumentDetail(root, docId, currentTab, Number(card.dataset.switchVer))
    ));
    $('#btnBackToCurrent')?.addEventListener('click', () => viewDocumentDetail(root, docId, currentTab, doc.current_version_id));

    $('#btnLintDoc').addEventListener('click', () => showDocumentLintModal(docId, verDetail.id));

    $('#btnNbPrompt', root)?.addEventListener('click', async () => {
        try {
            const res = await api.getNotebookPrompt(docId);
            openModal({
                eyebrow: `NOTEBOOKLM · ${res.designation || `ДОКУМЕНТ #${docId}`}`,
                title: 'Промпт и каркас JSON для генерации разделов',
                html: `
        <div class="muted" style="font-size:12.5px;margin-bottom:10px;">
          Скопируйте промпт в NotebookLM с загруженными ТЗ и КД. Ответ блокнота вставьте во вкладку «JSON (исходник)» — реквизиты, KKS и системы Callidus подставит сам.
        </div>
        <textarea class="textarea json-editor" id="nbPromptArea" readonly style="min-height:380px;">${esc(res.prompt_text)}</textarea>
        <div class="modal-foot">
          <button type="button" class="btn btn-ghost" id="cNb">Закрыть</button>
          <button type="button" class="btn btn-primary" id="btnCopyNb">Копировать промпт</button>
        </div>`,
                onMount(m) {
                    $('#cNb', m).addEventListener('click', closeModal);
                    $('#btnCopyNb', m).addEventListener('click', async () => {
                        await navigator.clipboard.writeText($('#nbPromptArea', m).value);
                        toast('Промпт скопирован в буфер обмена');
                    });
                },
            });
        } catch (err) {
            toast(err.message, 'err');
        }
    });

    $('#btnRefreshVrk', root)?.addEventListener('click', async () => {
        try {
            const info = await api.getVrkCandidates(docId);
            const cands = info.candidates || [];
            openModal({
                eyebrow: `АВТОСБОРКА ВРК (ГОСТ 2.602) · ${info.designation}`,
                title: 'Обновить состав ВРК по имеющимся документам',
                html: `
                  <form id="frmVrkRefresh" class="form-grid">
                    <div class="field span-2">
                      <label>Связанные документы по оборудованию (${cands.length})</label>
                      <div style="max-height:250px;overflow-y:auto;padding:8px;border-radius:10px;background:var(--bg-surface);border:1px solid var(--border-subtle);display:flex;flex-direction:column;gap:6px;">
                        ${cands.length ? cands.map((c) => `
                          <label style="display:flex;align-items:center;justify-content:space-between;gap:8px;text-transform:none;letter-spacing:0;font:400 13px var(--font-sans);color:var(--ink-primary);cursor:pointer;">
                            <span style="display:flex;align-items:center;gap:8px;min-width:0;">
                              <input type="checkbox" name="source_ids" value="${c.document_id}" ${c.checked_by_default ? 'checked' : ''} />
                              <span class="badge ${c.is_repair ? 'badge-info' : ''}">${esc(c.doc_type.toUpperCase())}</span>
                              <span class="mono" style="font-weight:600;">${esc(c.designation)}</span>
                              <span class="muted" style="font-size:12px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(c.title_rus)}</span>
                            </span>
                            <span class="mono muted" style="font-size:11.5px;flex-shrink:0;">${c.page_count ? `${c.page_count} л.` : 'нет PDF'}</span>
                          </label>`).join('')
                    : `<span class="muted" style="font-size:12.5px;">Для привязанного оборудования пока нет других документов в проекте.</span>`}
                      </div>
                    </div>
                    <div class="field span-2" style="gap:6px;">
                      <label style="display:flex;align-items:center;gap:8px;text-transform:none;letter-spacing:0;font:500 13px var(--font-sans);color:var(--ink-heading);cursor:pointer;">
                        <input type="checkbox" name="include_self_vrk" checked /> Включать саму ведомость ВРК первой строкой (ГОСТ 2.602)
                      </label>
                      <label style="display:flex;align-items:center;gap:8px;text-transform:none;letter-spacing:0;font:500 13px var(--font-sans);color:var(--ink-heading);cursor:pointer;">
                        <input type="checkbox" name="include_tz_pm_from_specs" /> Добавить ссылки на ТЗ и ПМ из карточки оборудования
                      </label>
                    </div>
                    <div class="modal-foot span-2">
                      <button type="button" class="btn btn-ghost" id="cVrkRef">Отмена</button>
                      <button type="submit" class="btn btn-primary">↻ Обновить структуру ВРК</button>
                    </div>
                  </form>`,
                onMount(m) {
                    $('#cVrkRef', m).addEventListener('click', closeModal);
                    $('#frmVrkRefresh', m).addEventListener('submit', async (e) => {
                        e.preventDefault();
                        const fd = new FormData(e.target);
                        const sourceIds = fd.getAll('source_ids').map(Number);
                        try {
                            const res = await api.refreshVrk(docId, {
                                source_doc_ids: sourceIds,
                                include_self_vrk: fd.has('include_self_vrk'),
                                include_tz_pm_from_specs: fd.has('include_tz_pm_from_specs'),
                                create_new_version_if_approved: true,
                            });
                            closeModal();
                            toast(`Состав ВРК обновлён (строк: ${res.rows_count}, v${res.version_num})`);
                            viewDocumentDetail(root, docId, currentTab, res.version_id);
                        } catch (err) {
                            toast(err.message, 'err');
                        }
                    });
                },
            });
        } catch (err) {
            toast(err.message, 'err');
        }
    });

        $('#btnRefreshVe', root)?.addEventListener('click', async () => {
        try {
            const info = await api.getVeCandidates(docId);
            const cands = info.candidates || [];
            openModal({
                eyebrow: `АВТОСБОРКА ВЭ (ГОСТ 2.601 / 2.610) · ${info.designation}`,
                title: 'Обновить состав ВЭ по имеющимся документам',
                html: `
                  <form id="frmVeRefresh" class="form-grid">
                    <div class="field span-2">
                      <label>Связанные документы по оборудованию (${cands.length})</label>
                      <div style="max-height:230px;overflow-y:auto;padding:8px;border-radius:10px;background:var(--bg-surface);border:1px solid var(--border-subtle);display:flex;flex-direction:column;gap:6px;">
                        ${cands.length ? cands.map((c) => `
                          <label style="display:flex;align-items:center;justify-content:space-between;gap:8px;text-transform:none;letter-spacing:0;font:400 13px var(--font-sans);color:var(--ink-primary);cursor:pointer;">
                            <span style="display:flex;align-items:center;gap:8px;min-width:0;">
                              <input type="checkbox" name="source_ids" value="${c.document_id}" ${c.checked_by_default ? 'checked' : ''} />
                              <span class="badge ${c.is_operational ? 'badge-info' : ''}">${esc(c.doc_type.toUpperCase())}</span>
                              <span class="mono" style="font-weight:600;">${esc(c.designation)}</span>
                              <span class="muted" style="font-size:12px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(c.title_rus)}</span>
                            </span>
                            <span class="mono muted" style="font-size:11.5px;flex-shrink:0;">${c.page_count ? `${c.page_count} л.` : 'нет PDF'}</span>
                          </label>`).join('')
                        : `<span class="muted" style="font-size:12.5px;">Для привязанного оборудования пока нет других документов в проекте.</span>`}
                      </div>
                    </div>
                    <div class="field">
                      <label>Местонахождение (РУС)</label>
                      <input class="input" name="default_location_rus" value="В комплекте поставки" />
                    </div>
                    <div class="field">
                      <label>Местонахождение (ENG)</label>
                      <input class="input" name="default_location_eng" value="In delivery set" />
                    </div>
                    <div class="field span-2" style="gap:6px;">
                      <label style="display:flex;align-items:center;gap:8px;text-transform:none;letter-spacing:0;font:500 13px var(--font-sans);color:var(--ink-heading);cursor:pointer;">
                        <input type="checkbox" name="include_self_ve" checked /> Включать саму ведомость ВЭ первой строкой (ГОСТ 2.601)
                      </label>
                      <label style="display:flex;align-items:center;gap:8px;text-transform:none;letter-spacing:0;font:500 13px var(--font-sans);color:var(--ink-heading);cursor:pointer;">
                        <input type="checkbox" name="include_tz_pm_sb_from_specs" /> Добавить СБ, ТЗ и ПМ из карточки оборудования
                      </label>
                      <label style="display:flex;align-items:center;gap:8px;text-transform:none;letter-spacing:0;font:500 13px var(--font-sans);color:var(--ink-heading);cursor:pointer;">
                        <input type="checkbox" name="include_folder_row" /> Добавить строку папки в раздел «Перечень папок и футляров»
                      </label>
                    </div>
                    <div class="modal-foot span-2">
                      <button type="button" class="btn btn-ghost" id="cVeRef">Отмена</button>
                      <button type="submit" class="btn btn-primary">↻ Обновить структуру ВЭ</button>
                    </div>
                  </form>`,
                onMount(m) {
                    $('#cVeRef', m).addEventListener('click', closeModal);
                    $('#frmVeRefresh', m).addEventListener('submit', async (e) => {
                        e.preventDefault();
                        const fd = new FormData(e.target);
                        const sourceIds = fd.getAll('source_ids').map(Number);
                        try {
                            const res = await api.refreshVe(docId, {
                                source_doc_ids: sourceIds,
                                include_self_ve: fd.has('include_self_ve'),
                                include_tz_pm_sb_from_specs: fd.has('include_tz_pm_sb_from_specs'),
                                include_folder_row: fd.has('include_folder_row'),
                                default_location_rus: String(fd.get('default_location_rus') || '').trim(),
                                default_location_eng: String(fd.get('default_location_eng') || '').trim(),
                                create_new_version_if_approved: true,
                            });
                            closeModal();
                            toast(`Состав ВЭ обновлён (строк: ${res.rows_count}, v${res.version_num})`);
                            viewDocumentDetail(root, docId, currentTab, res.version_id);
                        } catch (err) { toast(err.message, 'err'); }
                    });
                },
            });
        } catch (err) {
            toast(err.message, 'err');
        }
    });


    $('#btnNewVer').addEventListener('click', async () => {
        try {
            const v = await api.createDocVersion(docId);
            toast(`Создана версия v${v.version_num}`);
            viewDocumentDetail(root, docId, currentTab, v.id);
        } catch (err) {
            toast(err.message, 'err');
        }
    });

    $('#btnGenOne').addEventListener('click', () => {
        openGenerateModal({
            eyebrow: `ГЕНЕРАЦИЯ ДОКУМЕНТА #${docId}`,
            title: `Сгенерировать ${doc.designation || `документ #${docId}`}`,
            templates: state.templates,
            issuers,
            defaultZip: false,
            async onSubmit(opts) {
                const res = await api.generateDocs({document_ids: [docId], ...opts});
                toast(`Генерация запущена: JOB #${res.job_id}`);
                openQueueDrawer(res.job_id);
            },
        });
    });

    $('#frmDocMeta').addEventListener('submit', async (e) => {
        e.preventDefault();
        const body = Object.fromEntries(new FormData(e.target).entries());
        body.master_title_override = body.master_title_override || null;
        body.language_override = body.language_override || null;
        body.issuing_org_override_id = body.issuing_org_override_id ? Number(body.issuing_org_override_id) : null;
        try {
            await api.updateDoc(docId, body);
            toast('Реквизиты обновлены');
            viewDocumentDetail(root, docId, currentTab, verDetail.id);
        } catch (err) {
            toast(err.message, 'err');
        }
    });

    $('#btnDelDoc').addEventListener('click', async () => {
        if (!confirm('Переместить документ в корзину? Он будет храниться 30 дней с возможностью восстановления.')) return;
        try {
            await api.deleteDoc(docId);
            await refreshTrashBadge();
            toast('Документ перемещён в корзину (30 дней)');
            location.hash = '#documents';
        } catch (err) {
            toast(err.message, 'err');
        }
    });

    renderDocTab(currentTab);
}

// ============================================================================
// ЭКРАН 6: Справочники (Организации, Подписанты, Типы и Шаблоны — плавные вкладки)
// ============================================================================
async function viewDirectories(root, initialTab = 'orgs') {
    let currentTab = initialTab;
    await reloadReferenceData();
    const signers = await api.listSigners();
    const orgMap = Object.fromEntries(state.organizations.map((o) => [o.id, o]));

    root.innerHTML = `
    <div class="page-head">
      <div>
        <div class="micro-tag">05 · СПРАВОЧНИКИ СИСТЕМЫ</div>
        <h1 class="page-title">Справочники</h1>
        <p class="page-sub">Выпускающие организации, изготовители и поставщики оборудования, подписанты штампов и стандарты</p>
      </div>
    </div>

    <div class="seg-track sub-tabs" id="dirTabs">
      <span class="seg-glider"></span>
      <button type="button" class="${currentTab === 'orgs' ? 'is-active' : ''}" data-dirtab="orgs">Организации (${state.organizations.length})</button>
      <button type="button" class="${currentTab === 'signers' ? 'is-active' : ''}" data-dirtab="signers">Подписанты (${signers.length})</button>
      <button type="button" class="${currentTab === 'types' ? 'is-active' : ''}" data-dirtab="types">Типы документов и шаблоны</button>
    </div>

    <section class="card-well has-hud">
      <span class="hud-tl"></span><span class="hud-br"></span>
      <div id="dirContent"></div>
    </section>`;

    mountGliders(root);

    const renderDirTab = (tab) => {
        currentTab = tab;
        const box = $('#dirContent', root);

        if (tab === 'orgs') {
            box.innerHTML = `
        <div class="toolbar">
          <div class="micro-tag">ВЫПУСКАЮЩИЕ ОРГАНИЗАЦИИ · ИЗГОТОВИТЕЛИ · ПОСТАВЩИКИ</div>
          <button type="button" class="btn btn-sm btn-primary" id="btnAddOrg">+ Добавить организацию</button>
        </div>
        ${state.organizations.length ? `
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Наименование (РУС / ENG)</th><th>Код</th><th>Роли</th><th></th></tr></thead>
            <tbody>
              ${state.organizations.map((o) => `
                <tr>
                  <td>
                    <strong>${esc(o.short_name_rus || o.full_name_rus)}</strong>
                    <div class="muted" style="font-size:12px;">${esc(o.full_name_rus)}${o.full_name_eng ? ` · ${esc(o.full_name_eng)}` : ''}</div>
                  </td>
                  <td class="mono muted">${esc(o.org_code || '—')}</td>
                  <td>
                    <div class="actions-row">
                      ${o.is_issuer ? `<span class="badge ${o.is_default_issuer ? 'badge-ok' : 'badge-info'}">Выпускающая${o.is_default_issuer ? ' ★' : ''}</span>` : ''}
                      ${o.is_manufacturer ? `<span class="badge">Изготовитель</span>` : ''}
                      ${o.is_supplier ? `<span class="badge badge-warn">Поставщик</span>` : ''}
                    </div>
                  </td>
                  <td class="cell-actions">
                    <div class="actions-row">
                      <button type="button" class="btn btn-sm btn-ghost" data-edit-org="${o.id}">Изменить</button>
                      <button type="button" class="btn btn-sm btn-danger" data-del-org="${o.id}">✕</button>
                    </div>
                  </td>
                </tr>`).join('')}
            </tbody>
          </table></div>` : `<div class="empty-state">Справочник организаций пуст. Добавьте выпускающие компании (НИКИМТ, ТД-Групп), изготовителей и поставщиков.</div>`}`;

            $('#btnAddOrg', box).addEventListener('click', () => showOrgModal(null, () => viewDirectories(root, 'orgs')));
            $$('[data-edit-org]', box).forEach((b) => b.addEventListener('click', () => {
                const o = state.organizations.find((x) => x.id === Number(b.dataset.editOrg));
                showOrgModal(o, () => viewDirectories(root, 'orgs'));
            }));
            $$('[data-del-org]', box).forEach((b) => b.addEventListener('click', async () => {
                if (!confirm('Удалить организацию из справочника?')) return;
                try {
                    await api.deleteOrganization(b.dataset.delOrg);
                    toast('Удалено');
                    viewDirectories(root, 'orgs');
                } catch (e) {
                    toast(e.message, 'err');
                }
            }));
        } else if (tab === 'signers') {
            box.innerHTML = `
        <div class="toolbar">
          <div class="micro-tag">ПОДПИСАНТЫ ШТАМПОВ (С ПРИВЯЗКОЙ К ВЫПУСКАЮЩЕЙ ОРГАНИЗАЦИИ)</div>
          <button type="button" class="btn btn-sm btn-primary" id="btnAddSig">+ Добавить подписанта</button>
        </div>
        ${signers.length ? `
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Организация</th><th>Роль</th><th>Фамилия (РУС / ENG)</th><th>Должность</th><th>PNG-файл</th><th></th></tr></thead>
            <tbody>
              ${signers.map((s) => {
                const org = orgMap[s.organization_id];
                return `
                  <tr>
                    <td>${org ? esc(org.short_name_rus || org.full_name_rus) : '<span class="muted">Общий</span>'}</td>
                    <td><span class="badge ${s.is_default_for_role ? 'badge-ok' : ''}">${esc(SIGNER_ROLES[s.role] || s.role)}${s.is_default_for_role ? ' ★' : ''}</span></td>
                    <td><strong>${esc(s.last_name_rus)} ${esc(s.initials_rus)}</strong><div class="muted" style="font-size:12px;">${esc(s.last_name_eng)} ${esc(s.initials_eng)}</div></td>
                    <td class="muted" style="font-size:12px;">${esc(s.position_rus || '—')}</td>
                    <td class="mono muted" style="font-size:12px;">${esc(s.signature_filename || '—')}</td>
                    <td class="cell-actions">
                      <div class="actions-row">
                        <button type="button" class="btn btn-sm btn-ghost" data-edit-sig="${s.id}">Изменить</button>
                        <button type="button" class="btn btn-sm btn-danger" data-del-sig="${s.id}">✕</button>
                      </div>
                    </td>
                  </tr>`;
            }).join('')}
            </tbody>
          </table></div>` : `<div class="empty-state">Подписантов пока нет.</div>`}`;

            $('#btnAddSig', box).addEventListener('click', () => showSignerModal(null, () => viewDirectories(root, 'signers')));
            $$('[data-edit-sig]', box).forEach((b) => b.addEventListener('click', () => {
                const s = signers.find((x) => x.id === Number(b.dataset.editSig));
                showSignerModal(s, () => viewDirectories(root, 'signers'));
            }));
            $$('[data-del-sig]', box).forEach((b) => b.addEventListener('click', async () => {
                if (!confirm('Удалить подписанта?')) return;
                try {
                    await api.deleteSigner(b.dataset.delSig);
                    toast('Подписант удалён');
                    viewDirectories(root, 'signers');
                } catch (e) {
                    toast(e.message, 'err');
                }
            }));
        } else {
            box.innerHTML = `
        <div class="actions-row" style="margin-bottom:14px;">
          <span class="micro-tag">ШАБЛОНЫ:</span>
          ${state.templates.masters.map((m) => `<span class="badge badge-ok">${esc(m)}</span>`).join('')}
          <span class="micro-tag" style="margin-left:10px;">ЯЗЫКИ:</span>
          ${state.templates.languages.map((l) => `<span class="badge badge-info">${esc(l)}</span>`).join('')}
        </div>
        <div class="table-wrap"><table class="data-table">
          <thead><tr><th>Код</th><th>Метка</th><th>Наименование</th><th>Стандарт</th><th>Групповой</th></tr></thead>
          <tbody>
            ${state.docTypes.map((dt) => `
              <tr>
                <td class="mono" style="font-weight:600;">${esc(dt.code)}</td>
                <td><span class="badge badge-info">${esc(dt.short_label)}</span></td>
                <td>${esc(dt.default_name_rus)}</td>
                <td class="mono muted" style="font-size:12px;">${esc(dt.standard)}</td>
                <td class="mono">${dt.is_group_supported ? 'Да' : 'Нет'}</td>
              </tr>`).join('')}
          </tbody>
        </table></div>`;
        }
    };

    $$('[data-dirtab]', root).forEach((b) => b.addEventListener('click', () => {
        activateTrackButton($('#dirTabs', root), b);
        renderDirTab(b.dataset.dirtab);
    }));

    renderDirTab(currentTab);
}

function showOrgModal(existing, onDone) {
    const o = existing || {is_issuer: true};
    openModal({
        eyebrow: existing ? `РЕДАКТИРОВАНИЕ ОРГАНИЗАЦИИ #${o.id}` : 'СПРАВОЧНИК ОРГАНИЗАЦИЙ',
        title: existing ? 'Изменить организацию' : 'Новая организация',
        html: `
      <form id="frmOrg" class="form-grid">
        <div class="field span-2"><label>Полное наименование (РУС) *</label><input class="input" name="full_name_rus" required value="${esc(o.full_name_rus || '')}" placeholder="АО «НИКИМТ-Атомстрой» / ООО «ТД-Групп»" /></div>
        <div class="field span-2"><label>Полное наименование (ENG)</label><input class="input" name="full_name_eng" value="${esc(o.full_name_eng || '')}" /></div>
        <div class="field"><label>Краткое (РУС)</label><input class="input" name="short_name_rus" value="${esc(o.short_name_rus || '')}" /></div>
        <div class="field"><label>Краткое (ENG)</label><input class="input" name="short_name_eng" value="${esc(o.short_name_eng || '')}" /></div>
        <div class="field"><label>Код организации (ОКПО / ИИ)</label><input class="input mono" name="org_code" value="${esc(o.org_code || '')}" /></div>
        <div class="field"><label>Примечание</label><input class="input" name="notes" value="${esc(o.notes || '')}" /></div>
        <div class="field span-2" style="gap:7px;">
          <label>Роли организации</label>
          <label style="display:flex;align-items:center;gap:8px;text-transform:none;letter-spacing:0;font:500 13px var(--font-sans);color:var(--ink-heading);cursor:pointer;">
            <input type="checkbox" name="is_issuer" ${o.is_issuer ? 'checked' : ''} /> Выпускающая организация (разработчик документации)
          </label>
          <label style="display:flex;align-items:center;gap:8px;text-transform:none;letter-spacing:0;font:500 13px var(--font-sans);color:var(--ink-heading);cursor:pointer;">
            <input type="checkbox" name="is_default_issuer" ${o.is_default_issuer ? 'checked' : ''} /> Выпускающая по умолчанию
          </label>
          <label style="display:flex;align-items:center;gap:8px;text-transform:none;letter-spacing:0;font:500 13px var(--font-sans);color:var(--ink-heading);cursor:pointer;">
            <input type="checkbox" name="is_manufacturer" ${o.is_manufacturer ? 'checked' : ''} /> Изготовитель оборудования
          </label>
          <label style="display:flex;align-items:center;gap:8px;text-transform:none;letter-spacing:0;font:500 13px var(--font-sans);color:var(--ink-heading);cursor:pointer;">
            <input type="checkbox" name="is_supplier" ${o.is_supplier ? 'checked' : ''} /> Поставщик оборудования
          </label>
        </div>
        <div class="modal-foot span-2"><button type="button" class="btn btn-ghost" id="cOrg">Отмена</button><button type="submit" class="btn btn-primary">Сохранить</button></div>
      </form>`,
        onMount(m) {
            $('#cOrg', m).addEventListener('click', closeModal);
            $('#frmOrg', m).addEventListener('submit', async (e) => {
                e.preventDefault();
                const fd = new FormData(e.target);
                const body = {
                    full_name_rus: fd.get('full_name_rus'),
                    full_name_eng: fd.get('full_name_eng') || '',
                    short_name_rus: fd.get('short_name_rus') || '',
                    short_name_eng: fd.get('short_name_eng') || '',
                    org_code: fd.get('org_code') || '',
                    notes: fd.get('notes') || '',
                    is_issuer: fd.has('is_issuer'),
                    is_default_issuer: fd.has('is_default_issuer'),
                    is_manufacturer: fd.has('is_manufacturer'),
                    is_supplier: fd.has('is_supplier'),
                };
                try {
                    if (existing) await api.updateOrganization(existing.id, body);
                    else await api.createOrganization(body);
                    closeModal();
                    toast('Организация сохранена');
                    onDone?.();
                } catch (err) {
                    toast(err.message, 'err');
                }
            });
        },
    });
}

function showSignerModal(existing, onDone) {
    const s = existing || {role: 'designer', is_default_for_role: true};
    const issuers = getIssuers();
    openModal({
        eyebrow: existing ? `РЕДАКТИРОВАНИЕ ПОДПИСАНТА #${s.id}` : 'СПРАВОЧНИК ПОДПИСАНТОВ',
        title: existing ? 'Изменить данные подписанта' : 'Новый подписант',
        html: `
      <form id="frmSig" class="form-grid">
        <div class="field span-2"><label>Выпускающая организация</label>
          <select class="select" name="organization_id">
            <option value="">— Общий (для всех) —</option>
            ${issuers.map((o) => `<option value="${o.id}" ${String(s.organization_id) === String(o.id) ? 'selected' : ''}>${esc(o.short_name_rus || o.full_name_rus)}</option>`).join('')}
          </select>
        </div>
        <div class="field"><label>Фамилия (РУС) *</label><input class="input" name="last_name_rus" required value="${esc(s.last_name_rus || '')}" /></div>
        <div class="field"><label>Фамилия (ENG)</label><input class="input" name="last_name_eng" value="${esc(s.last_name_eng || '')}" /></div>
        <div class="field"><label>Инициалы (РУС)</label><input class="input" name="initials_rus" value="${esc(s.initials_rus || '')}" placeholder="Е.А." /></div>
        <div class="field"><label>Инициалы (ENG)</label><input class="input" name="initials_eng" value="${esc(s.initials_eng || '')}" placeholder="E.A." /></div>
        <div class="field"><label>Должность (РУС)</label><input class="input" name="position_rus" value="${esc(s.position_rus || '')}" /></div>
        <div class="field"><label>Роль</label>
          <select class="select" name="role">
            ${Object.entries(SIGNER_ROLES).map(([k, v]) => `<option value="${k}" ${s.role === k ? 'selected' : ''}>${v}</option>`).join('')}
          </select>
        </div>
        <div class="field span-2"><label>Файл подписи (.png из templates/ms_word/signatures)</label>
          <select class="select mono" name="signature_filename">
            <option value="">— Без изображения подписи —</option>
            ${state.templates.signatures.map((fn) => `<option value="${esc(fn)}" ${s.signature_filename === fn ? 'selected' : ''}>${esc(fn)}</option>`).join('')}
          </select>
        </div>
        <div class="field span-2">
          <label style="display:flex;align-items:center;gap:8px;text-transform:none;letter-spacing:0;font:500 13px var(--font-sans);color:var(--ink-heading);cursor:pointer;">
            <input type="checkbox" name="is_default_for_role" ${s.is_default_for_role ? 'checked' : ''} /> Использовать по умолчанию для этой роли в организации
          </label>
        </div>
        <div class="modal-foot span-2"><button type="button" class="btn btn-ghost" id="cSig">Отмена</button><button type="submit" class="btn btn-primary">Сохранить</button></div>
      </form>`,
        onMount(m) {
            $('#cSig', m).addEventListener('click', closeModal);
            $('#frmSig', m).addEventListener('submit', async (e) => {
                e.preventDefault();
                const fd = new FormData(e.target);
                const body = {
                    organization_id: fd.get('organization_id') ? Number(fd.get('organization_id')) : null,
                    last_name_rus: fd.get('last_name_rus'),
                    last_name_eng: fd.get('last_name_eng') || '',
                    initials_rus: fd.get('initials_rus') || '',
                    initials_eng: fd.get('initials_eng') || '',
                    position_rus: fd.get('position_rus') || '',
                    role: fd.get('role'),
                    signature_filename: fd.get('signature_filename') || null,
                    is_default_for_role: fd.has('is_default_for_role'),
                };
                try {
                    if (existing) await api.updateSigner(existing.id, body);
                    else await api.createSigner(body);
                    closeModal();
                    toast('Подписант сохранён');
                    onDone?.();
                } catch (err) {
                    toast(err.message, 'err');
                }
            });
        },
    });
}

// ============================================================================
// ЭКРАН 7: Корзина (30 дней) и ЭКРАН 8: Настройки программы
// ============================================================================
async function viewTrash(root) {
    const items = await api.listTrash();
    $('#trashCount').textContent = String(items.length);

    root.innerHTML = `
    <div class="page-head">
      <div>
        <div class="micro-tag">ХРАНЕНИЕ 30 ДНЕЙ · ВОССТАНОВЛЕНИЕ JSON / DOCX / PDF</div>
        <h1 class="page-title">Корзина</h1>
        <p class="page-sub">Удалённые документы и их файлы хранятся 30 дней, после чего автоматически удаляются с диска</p>
      </div>
      ${items.length ? `<button type="button" class="btn btn-danger" id="btnEmptyTrash">Очистить корзину</button>` : ''}
    </div>

    <section class="card-well has-hud">
      <span class="hud-tl"></span><span class="hud-br"></span>
      ${items.length ? `
        <div class="table-wrap"><table class="data-table">
          <thead><tr><th>Шифр / Наименование</th><th>Проект</th><th>Тип</th><th>Версий</th><th>Осталось дней</th><th></th></tr></thead>
          <tbody>
            ${items.map((d) => `
              <tr>
                <td><strong class="mono">${esc(d.designation || `Документ #${d.id}`)}</strong><div class="muted" style="font-size:12px;">${esc(d.title_rus)}</div></td>
                <td class="mono">${esc(d.project_code)}</td>
                <td><span class="badge">${esc(d.doc_type)}</span></td>
                <td class="mono">${d.versions_count}</td>
                <td><span class="badge ${d.days_left <= 5 ? 'badge-err' : 'badge-warn'}">${d.days_left} дн.</span></td>
                <td class="cell-actions">
                  <div class="actions-row">
                    <button type="button" class="btn btn-sm btn-pine" data-restore="${d.id}">Восстановить</button>
                    <button type="button" class="btn btn-sm btn-danger" data-hard-del="${d.id}">Удалить навсегда</button>
                  </div>
                </td>
              </tr>`).join('')}
          </tbody>
        </table></div>` : `<div class="empty-state">Корзина пуста.</div>`}
    </section>`;

    $('#btnEmptyTrash')?.addEventListener('click', async () => {
        if (!confirm('Окончательно удалить все документы из корзины и их файлы с диска?')) return;
        await api.emptyTrash();
        toast('Корзина очищена');
        viewTrash(root);
    });
    $$('[data-restore]', root).forEach((b) => b.addEventListener('click', async () => {
        await api.restoreDoc(b.dataset.restore);
        toast('Документ восстановлен');
        viewTrash(root);
    }));
    $$('[data-hard-del]', root).forEach((b) => b.addEventListener('click', async () => {
        if (!confirm('Удалить документ и все его файлы навсегда?')) return;
        await api.hardDeleteDoc(b.dataset.hardDel);
        toast('Удалено навсегда');
        viewTrash(root);
    }));
}

async function viewAppSettings(root) {
    const cfg = await api.getAppSettings();
    root.innerHTML = `
    <div class="page-head">
      <div>
        <div class="micro-tag">КОНФИГУРАЦИЯ СЕРВЕРА И ХРАНИЛИЩА</div>
        <h1 class="page-title">Настройки программы</h1>
        <p class="page-sub">Системные параметры Callidus PDM (справочники организаций и подписантов перенесены в раздел «Справочники»)</p>
      </div>
    </div>
    <section class="card-well has-hud">
      <span class="hud-tl"></span><span class="hud-br"></span>
      <div class="table-wrap"><table class="data-table">
        <tbody>
          <tr><td class="muted">Версия приложения</td><td class="mono">${esc(cfg.app_name)} v${esc(cfg.app_version)}</td></tr>
          <tr><td class="muted">Адрес сервера</td><td class="mono">http://${esc(cfg.host)}:${esc(cfg.port)}</td></tr>
          <tr><td class="muted">Перезапуск WINWORD.EXE (COM)</td><td class="mono">каждые ${esc(cfg.com_restart_every)} документов</td></tr>
          <tr><td class="muted">База данных SQLite (WAL)</td><td class="mono">${esc(cfg.db_path)}</td></tr>
          <tr><td class="muted">Хранилище версий (Vault)</td><td class="mono">${esc(cfg.vault_dir)}</td></tr>
          <tr><td class="muted">Каталог шаблонов</td><td class="mono">${esc(cfg.templates_dir)}</td></tr>
        </tbody>
      </table></div>
    </section>`;
}

// ============================================================================
// Маршрутизатор (Hash SPA) и инициализация
// ============================================================================
function setActiveNav(section) {
    $$('#mainNav a').forEach((a) => a.classList.toggle('is-active', a.dataset.nav === section));
    $('#btnTrashNav').classList.toggle('is-active', section === 'trash');
    $('[data-nav="app-settings"]').classList.toggle('is-active', section === 'app-settings');
    syncGlider($('#mainNav'));
}

async function route() {
    const root = $('#appView');
    const raw = (location.hash || '#dashboard').replace(/^#/, '');
    const [seg, idStr] = raw.split('/');
    const id = Number(idStr);

    try {
        if (seg === 'projects') {
            setActiveNav('projects');
            await viewProjects(root);
        } else if (seg === 'project' && id) {
            setActiveNav('projects');
            await viewProjectDetail(root, id);
        } else if (seg === 'equipment') {
            setActiveNav('equipment');
            await viewEquipment(root);
        } else if (seg === 'tasks') {
            setActiveNav('tasks');
            await viewTasks(root);
        } else if (seg === 'task' && id) {
            setActiveNav('tasks');
            await viewTaskMatrix(root, id);
        } else if (seg === 'documents') {
            setActiveNav('documents');
            await viewDocuments(root);
        } else if (seg === 'document' && id) {
            setActiveNav('documents');
            await viewDocumentDetail(root, id);
        } else if (seg === 'quality') {
            setActiveNav('quality');
            await viewQuality(root);
        } else if (seg === 'directories') {
            setActiveNav('directories');
            await viewDirectories(root);
        } else if (seg === 'trash') {
            setActiveNav('trash');
            await viewTrash(root);
        } else if (seg === 'app-settings') {
            setActiveNav('app-settings');
            await viewAppSettings(root);
        } else {
            setActiveNav('dashboard');
            await viewDashboard(root);
        }
    } catch (err) {
        root.innerHTML = `<div class="card-well"><h2 class="card-title" style="color:var(--brand-ember-text);">Ошибка загрузки экрана</h2><p class="mono muted">${esc(err.message)}</p></div>`;
    }
}

async function init() {
    let savedTheme = 'dark';
    try {
        savedTheme = localStorage.getItem(THEME_KEY) || 'dark';
    } catch (_) {
    }
    applyTheme(savedTheme, true);

    $$('[data-theme-set]').forEach((b) => b.addEventListener('click', () => applyTheme(b.dataset.themeSet)));
    $('#btnOpenQueue').addEventListener('click', () => openQueueDrawer());
    $('#btnCloseQueue').addEventListener('click', closeQueueDrawer);
    $('#queueDrawerBackdrop').addEventListener('click', closeQueueDrawer);
    $('#modalCloseBtn').addEventListener('click', closeModal);
    $('#modalBackdrop').addEventListener('click', (e) => {
        if (e.target.id === 'modalBackdrop') closeModal();
    });
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
            closeModal();
            closeQueueDrawer();
        }
    });

    try {
        await reloadReferenceData();
        $('#footStatus').textContent = `API: подключён (${state.docTypes.length} типов док.)`;
    } catch (_) {
        $('#footStatus').textContent = 'API: недоступен';
    }

    window.addEventListener('hashchange', route);
    window.addEventListener('resize', () => syncAllGliders());
    await route();
    await refreshQueue();
    await refreshTrashBadge();
}

init();