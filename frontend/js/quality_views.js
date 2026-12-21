import { api } from './api.js';
import {
  $, $$, esc, fmtDate, toast, openModal, closeModal, syncGlider,
} from './ui.js';

const REMARK_STATUSES = {
  new: 'Новое',
  in_progress: 'В работе',
  fixed: 'Устранено',
  question: 'На уточнении',
  rejected: 'Отклонено',
};

const ORDER_TYPES = {
  ii: 'ИИ (Извещение)',
  journal: 'Журнал изменений',
  pi: 'ПИ (Предварительное)',
};

const qState = {
  projectId: '',
  remarkStatus: '',
  patchMode: 'replace_text',
  patchSelectedDocs: new Set(),
  lastPatchResult: null,
};

function mountLocalGliders(root) {
  $$('.seg-track', root).forEach((track) => {
    const g = track.querySelector(':scope > .seg-glider');
    if (!g) return;
    g.style.transition = 'none';
    syncGlider(track);
    void g.offsetWidth;
    g.style.transition = '';
  });
}

function moveGlider(track, btn) {
  if (!track || !btn) return;
  $$(':scope > button, :scope > a', track).forEach((el) => el.classList.toggle('is-active', el === btn));
  syncGlider(track);
}

// ============================================================================
// 1. МОДАЛКИ PRE-FLIGHT ЛИНТЕРА (для документа и для задачи)
// ============================================================================
function renderIssuesList(issues) {
  if (!issues || !issues.length) {
    return `<div class="kpi-box" style="margin-top:8px;">Замечаний не обнаружено — документ готов к сборке DOCX / PDF.</div>`;
  }
  return `
    <div style="display:flex;flex-direction:column;gap:7px;margin-top:8px;">
      ${issues.map((it) => {
        const cls = it.level === 'error' ? 'is-err' : (it.level === 'warning' ? 'is-warn' : 'is-info');
        const bdg = it.level === 'error' ? 'badge-err' : (it.level === 'warning' ? 'badge-warn' : 'badge-info');
        const lbl = it.level === 'error' ? 'ОШИБКА' : (it.level === 'warning' ? 'ПРЕДУПРЕЖД.' : 'ИНФО');
        return `
          <div class="lint-item ${cls}">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:3px;flex-wrap:wrap;">
              <span class="badge ${bdg}">${lbl} · ${esc(it.code)}</span>
              ${it.path ? `<span class="mono muted" style="font-size:11px;">${esc(it.path)}</span>` : ''}
            </div>
            <div style="font-size:13px;color:var(--ink-heading);">${esc(it.message)}</div>
          </div>`;
      }).join('')}
    </div>`;
}

export async function showDocumentLintModal(docId, versionId = null, onDone = null) {
  try {
    const res = await api.lintDocument(docId, versionId);
    openModal({
      eyebrow: `PRE-FLIGHT ЛИНТЕР · ДОКУМЕНТ #${docId} (v${res.version_num})`,
      title: `${res.designation || `Документ #${docId}`} — ${res.passed ? 'Проверка пройдена' : 'Найдены ошибки'}`,
      html: `
        <div class="kpi-strip" style="grid-template-columns:repeat(3,minmax(0,1fr));margin-bottom:14px;">
          <div class="kpi-box ${res.passed ? '' : 'err'}">
            <div class="kpi-lbl">Статус</div>
            <div class="kpi-num" style="font-size:16px;">${res.passed ? 'ГОТОВ' : 'ОШИБКИ'}</div>
          </div>
          <div class="kpi-box ${res.errors_count ? 'err' : ''}">
            <div class="kpi-lbl">Ошибок</div>
            <div class="kpi-num">${res.errors_count}</div>
          </div>
          <div class="kpi-box ${res.warnings_count ? 'warn' : ''}">
            <div class="kpi-lbl">Предупреждений</div>
            <div class="kpi-num">${res.warnings_count}</div>
          </div>
        </div>
        ${renderIssuesList(res.issues)}
        <div class="modal-foot">
          <button type="button" class="btn btn-primary" id="btnCloseLint">Закрыть</button>
        </div>`,
      onMount(m) {
        $('#btnCloseLint', m).addEventListener('click', closeModal);
      },
    });
    onDone?.(res);
  } catch (err) {
    toast(err.message, 'err');
  }
}

export async function showTaskLintModal(taskId, onDone = null) {
  try {
    const res = await api.lintTask(taskId);
    openModal({
      eyebrow: `PRE-FLIGHT ЛИНТЕР КОМПЛЕКТА · ЗАДАЧА #${taskId}`,
      title: res.task_title,
      html: `
        <div class="kpi-strip" style="grid-template-columns:repeat(4,minmax(0,1fr));margin-bottom:14px;">
          <div class="kpi-box ${res.all_passed ? '' : 'err'}">
            <div class="kpi-lbl">Пройдено док.</div>
            <div class="kpi-num">${res.passed_documents}/${res.total_documents}</div>
          </div>
          <div class="kpi-box ${res.total_errors ? 'err' : ''}">
            <div class="kpi-lbl">Ошибок</div>
            <div class="kpi-num">${res.total_errors}</div>
          </div>
          <div class="kpi-box ${res.total_warnings ? 'warn' : ''}">
            <div class="kpi-lbl">Предупреждений</div>
            <div class="kpi-num">${res.total_warnings}</div>
          </div>
          <div class="kpi-box info">
            <div class="kpi-lbl">Вердикт</div>
            <div class="kpi-num" style="font-size:15px;">${res.all_passed ? 'ГОТОВ' : 'ДОРАБОТАТЬ'}</div>
          </div>
        </div>
        ${res.results.length ? `
          <div style="display:flex;flex-direction:column;gap:12px;">
            ${res.results.map((r) => `
              <div style="padding:12px 14px;border-radius:12px;background:var(--bg-surface);border:1px solid var(--border-subtle);">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
                  <a class="row-link mono" href="#document/${r.document_id}" data-close-lint-mod>
                    ${esc(r.designation || `Документ #${r.document_id}`)} · ${esc(r.doc_type)} (v${r.version_num})
                  </a>
                  <span class="badge ${r.passed ? 'badge-ok' : 'badge-err'}">
                    ${r.passed ? 'OK' : `Ошибок: ${r.errors_count}`}${r.warnings_count ? ` · Предупр.: ${r.warnings_count}` : ''}
                  </span>
                </div>
                ${r.issues.length ? renderIssuesList(r.issues) : ''}
              </div>`).join('')}
          </div>` : `<div class="empty-state">В задаче нет активных документов для проверки.</div>`}
        <div class="modal-foot">
          <button type="button" class="btn btn-primary" id="btnCloseTaskLint">Закрыть</button>
        </div>`,
      onMount(m) {
        $('#btnCloseTaskLint', m).addEventListener('click', closeModal);
        $$('[data-close-lint-mod]', m).forEach((a) => a.addEventListener('click', closeModal));
      },
    });
    onDone?.(res);
  } catch (err) {
    toast(err.message, 'err');
  }
}

// ============================================================================
// 2. ГЛАВНЫЙ ЭКРАН «КОНТРОЛЬ И ЕСКД» (#quality)
// ============================================================================
export async function viewQuality(root, initialTab = 'remarks') {
  let currentTab = initialTab;
  const projects = await api.listProjects();

  if (!qState.projectId && projects.length) {
    qState.projectId = String(projects[0].id);
  } else if (qState.projectId && !projects.some((p) => String(p.id) === String(qState.projectId))) {
    qState.projectId = projects.length ? String(projects[0].id) : '';
  }

  root.innerHTML = `
    <div class="page-head">
      <div>
        <div class="micro-tag">05 · КОНТРОЛЬ КАЧЕСТВА И ВЫПУСК ЕСКД</div>
        <h1 class="page-title">Контроль и ЕСКД</h1>
        <p class="page-sub">Реестр замечаний заказчика, массовый патчер JSON и выпуск ИИ / ЛР / УЛ по ГОСТ 2.503 и 2.051</p>
      </div>
      <div class="actions-row">
        <label class="micro-tag">ПРОЕКТ:</label>
        <select class="select" id="qProjSel" style="width:auto;min-width:220px;">
          ${projects.length
            ? projects.map((p) => `<option value="${p.id}" ${String(qState.projectId) === String(p.id) ? 'selected' : ''}>${esc(p.code)} — ${esc(p.name)}</option>`).join('')
            : `<option value="">Нет проектов</option>`}
        </select>
      </div>
    </div>

    <div class="seg-track sub-tabs" id="qualityTabs">
      <span class="seg-glider"></span>
      <button type="button" class="${currentTab === 'remarks' ? 'is-active' : ''}" data-qtab="remarks">Реестр замечаний</button>
      <button type="button" class="${currentTab === 'patcher' ? 'is-active' : ''}" data-qtab="patcher">Bulk Patcher (правки JSON)</button>
      <button type="button" class="${currentTab === 'changes' ? 'is-active' : ''}" data-qtab="changes">ИИ / Журнал / УЛ (ГОСТ)</button>
    </div>

    <section class="card-well has-hud">
      <span class="hud-tl"></span><span class="hud-br"></span>
      <div id="qualityBody"></div>
    </section>`;

  mountLocalGliders(root);

  const renderActiveTab = async () => {
    const body = $('#qualityBody', root);
    if (!qState.projectId) {
      body.innerHTML = `<div class="empty-state">Сначала создайте хотя бы один проект в разделе «Проекты».</div>`;
      return;
    }
    const pid = Number(qState.projectId);
    if (currentTab === 'remarks') await renderRemarksTab(body, pid);
    else if (currentTab === 'patcher') await renderPatcherTab(body, pid);
    else await renderChangesTab(body, pid);
  };

  $$('[data-qtab]', root).forEach((btn) => {
    btn.addEventListener('click', () => {
      currentTab = btn.dataset.qtab;
      moveGlider($('#qualityTabs', root), btn);
      renderActiveTab();
    });
  });

  $('#qProjSel', root).addEventListener('change', (e) => {
    qState.projectId = e.target.value;
    qState.patchSelectedDocs.clear();
    qState.lastPatchResult = null;
    renderActiveTab();
  });

  await renderActiveTab();
}

// ----------------------------------------------------------------------------
// ВКЛАДКА A: Реестр замечаний заказчика
// ----------------------------------------------------------------------------
async function renderRemarksTab(box, projectId) {
  const [remarks, docs, tasks] = await Promise.all([
    api.listRemarks({ project_id: projectId, status: qState.remarkStatus }),
    api.listDocs({ project_id: projectId }),
    api.listTasks({ project_id: projectId }),
  ]);

  box.innerHTML = `
    <div class="toolbar">
      <div class="toolbar-left">
        <select class="select" id="remStatusFilter">
          <option value="">Все статусы (${remarks.length})</option>
          ${Object.entries(REMARK_STATUSES).map(([k, v]) => `<option value="${k}" ${qState.remarkStatus === k ? 'selected' : ''}>${v}</option>`).join('')}
        </select>
        <button type="button" class="btn btn-sm btn-primary" id="btnImportRem">↑ Импорт .docx / .xlsx</button>
        <button type="button" class="btn btn-sm btn-pine" id="btnAddRem">+ Добавить вручную</button>
      </div>
      <div class="actions-row">
        <a class="btn btn-sm btn-ember" href="/api/remarks/export?project_id=${projectId}">↓ Сводка ответов .docx</a>
      </div>
    </div>

    ${remarks.length ? `
      <div class="table-wrap"><table class="data-table">
        <thead><tr>
          <th style="width:42px;">№</th>
          <th>Документ(ы)</th>
          <th>Содержание замечания</th>
          <th style="width:165px;">Статус</th>
          <th>Ответ разработчика</th>
          <th></th>
        </tr></thead>
        <tbody>
          ${remarks.map((r, i) => `
            <tr>
              <td class="mono muted">${r.row_index || (i + 1)}</td>
              <td>
                <div class="actions-row">
                  ${r.documents.length
                    ? r.documents.map((d) => `<a class="badge badge-info" style="text-decoration:none;" href="#document/${d.id}">${esc(d.designation || `#${d.id}`)}</a>`).join('')
                    : `<span class="mono muted" style="font-size:12px;">${esc(r.raw_doc_ref || 'Не привязан')}</span>`}
                </div>
              </td>
              <td style="max-width:340px;white-space:pre-wrap;">${esc(r.remark_text)}</td>
              <td>
                <select class="select" style="padding:5px 8px;font-size:12px;" data-rem-status="${r.id}">
                  ${Object.entries(REMARK_STATUSES).map(([k, v]) => `<option value="${k}" ${r.status === k ? 'selected' : ''}>${v}</option>`).join('')}
                </select>
              </td>
              <td style="max-width:260px;white-space:pre-wrap;font-size:12.5px;" class="muted">${esc(r.response_text || '—')}</td>
              <td class="cell-actions">
                <div class="actions-row">
                  <button type="button" class="btn btn-sm btn-ghost" data-edit-rem="${r.id}">Ответ / Связи</button>
                  <button type="button" class="btn btn-sm btn-danger" data-del-rem="${r.id}">✕</button>
                </div>
              </td>
            </tr>`).join('')}
        </tbody>
      </table></div>` : `<div class="empty-state">Замечаний по этому проекту нет. Загрузите таблицу замечаний заказчика (.docx или .xlsx) или добавьте вручную.</div>`}`;

  $('#remStatusFilter', box).addEventListener('change', (e) => {
    qState.remarkStatus = e.target.value;
    renderRemarksTab(box, projectId);
  });

  $$('[data-rem-status]', box).forEach((sel) => {
    sel.addEventListener('change', async () => {
      try {
        await api.updateRemark(Number(sel.dataset.remStatus), { status: sel.value });
        toast('Статус замечания обновлён');
      } catch (err) { toast(err.message, 'err'); }
    });
  });

  $('#btnImportRem', box).addEventListener('click', () => {
    openModal({
      eyebrow: 'ПАРСЕР РЕЕСТРА ЗАМЕЧАНИЙ',
      title: 'Импорт замечаний из .docx или .xlsx',
      html: `
        <form id="frmImpRem" class="form-grid">
          <div class="field span-2">
            <label>Привязать к задаче (опционально)</label>
            <select class="select" name="task_id">
              <option value="">— Без привязки к задаче —</option>
              ${tasks.map((t) => `<option value="${t.id}">${esc(t.title)}</option>`).join('')}
            </select>
          </div>
          <div class="field span-2">
            <label>Файл таблицы замечаний (.docx или .xlsx) *</label>
            <input class="input" type="file" name="file" accept=".docx,.xlsx,.xlsm" required />
            <div class="muted" style="font-size:12px;">Парсер автоматически определит колонки и привяжет замечания к документам проекта по шифру или KKS.</div>
          </div>
          <div class="modal-foot span-2">
            <button type="button" class="btn btn-ghost" id="cImp">Отмена</button>
            <button type="submit" class="btn btn-primary">Импортировать</button>
          </div>
        </form>`,
      onMount(m) {
        $('#cImp', m).addEventListener('click', closeModal);
        $('#frmImpRem', m).addEventListener('submit', async (e) => {
          e.preventDefault();
          const fd = new FormData(e.target);
          const file = fd.get('file');
          const tid = fd.get('task_id') ? Number(fd.get('task_id')) : null;
          try {
            const res = await api.importRemarks(projectId, file, tid);
            closeModal();
            toast(`Импортировано: ${res.imported_remarks} (автосвязей с док.: ${res.matched_document_links})`);
            renderRemarksTab(box, projectId);
          } catch (err) { toast(err.message, 'err'); }
        });
      },
    });
  });

  $('#btnAddRem', box).addEventListener('click', () => showRemarkModal(projectId, null, docs, () => renderRemarksTab(box, projectId)));
  $$('[data-edit-rem]', box).forEach((b) => {
    b.addEventListener('click', () => {
      const rem = remarks.find((x) => x.id === Number(b.dataset.editRem));
      showRemarkModal(projectId, rem, docs, () => renderRemarksTab(box, projectId));
    });
  });
  $$('[data-del-rem]', box).forEach((b) => {
    b.addEventListener('click', async () => {
      if (!confirm('Удалить замечание?')) return;
      try { await api.deleteRemark(Number(b.dataset.delRem)); toast('Удалено'); renderRemarksTab(box, projectId); }
      catch (err) { toast(err.message, 'err'); }
    });
  });
}

function showRemarkModal(projectId, existing, docs, onDone) {
  const r = existing || { status: 'new', documents: [] };
  const linkedIds = new Set((r.documents || []).map((d) => d.id));

  openModal({
    eyebrow: existing ? `ЗАМЕЧАНИЕ #${r.id}` : 'НОВОЕ ЗАМЕЧАНИЕ',
    title: existing ? 'Ответ и привязка документов' : 'Добавить замечание вручную',
    html: `
      <form id="frmRem" class="form-grid">
        <div class="field"><label>Ссылка на документ (текст)</label><input class="input mono" name="raw_doc_ref" value="${esc(r.raw_doc_ref || '')}" placeholder="Шифр или KKS" /></div>
        <div class="field"><label>Статус</label>
          <select class="select" name="status">
            ${Object.entries(REMARK_STATUSES).map(([k, v]) => `<option value="${k}" ${r.status === k ? 'selected' : ''}>${v}</option>`).join('')}
          </select>
        </div>
        <div class="field span-2"><label>Текст замечания *</label><textarea class="textarea" name="remark_text" required>${esc(r.remark_text || '')}</textarea></div>
        <div class="field span-2"><label>Ответ разработчика / принятые меры</label><textarea class="textarea" name="response_text" placeholder="Учтено в изм. 1, раздел 2.3...">${esc(r.response_text || '')}</textarea></div>
        <div class="field span-2">
          <label>Связанные документы проекта</label>
          <div style="max-height:150px;overflow-y:auto;padding:8px;border-radius:10px;background:var(--bg-surface);border:1px solid var(--border-subtle);display:flex;flex-direction:column;gap:5px;">
            ${docs.length ? docs.map((d) => `
              <label style="display:flex;align-items:center;gap:8px;text-transform:none;letter-spacing:0;font:400 13px var(--font-sans);color:var(--ink-primary);cursor:pointer;">
                <input type="checkbox" name="doc_ids" value="${d.id}" ${linkedIds.has(d.id) ? 'checked' : ''} />
                <span class="mono">${esc(d.designation || `#${d.id}`)}</span>
                <span class="muted">(${esc(d.doc_type)})</span>
              </label>`).join('') : `<span class="muted" style="font-size:12px;">В проекте нет документов.</span>`}
          </div>
        </div>
        <div class="modal-foot span-2">
          <button type="button" class="btn btn-ghost" id="cRem">Отмена</button>
          <button type="submit" class="btn btn-primary">Сохранить</button>
        </div>
      </form>`,
    onMount(m) {
      $('#cRem', m).addEventListener('click', closeModal);
      $('#frmRem', m).addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        const docIds = fd.getAll('doc_ids').map(Number);
        try {
          if (existing) {
            await api.updateRemark(existing.id, {
              raw_doc_ref: fd.get('raw_doc_ref') || '',
              status: fd.get('status'),
              remark_text: fd.get('remark_text'),
              response_text: fd.get('response_text') || '',
              document_ids: docIds,
            });
          } else {
            await api.createRemark({
              project_id: projectId,
              raw_doc_ref: fd.get('raw_doc_ref') || '',
              remark_text: fd.get('remark_text'),
              response_text: fd.get('response_text') || '',
              document_ids: docIds,
            });
          }
          closeModal();
          toast('Замечание сохранено');
          onDone?.();
        } catch (err) { toast(err.message, 'err'); }
      });
    },
  });
}

// ----------------------------------------------------------------------------
// ВКЛАДКА B: Bulk Patcher (массовые правки JSON с предпросмотром Diff)
// ----------------------------------------------------------------------------
async function renderPatcherTab(box, projectId) {
  const docs = await api.listDocs({ project_id: projectId });
  if (!qState.patchSelectedDocs.size && docs.length) {
    docs.forEach((d) => qState.patchSelectedDocs.add(d.id));
  }

  box.innerHTML = `
    <div class="grid-2" style="align-items:start;">
      <div>
        <div class="card-head" style="margin-bottom:10px;">
          <h3 class="card-title">1. Параметры массовой правки</h3>
          <div class="seg-track" id="patchModeSeg">
            <span class="seg-glider"></span>
            <button type="button" class="${qState.patchMode === 'replace_text' ? 'is-active' : ''}" data-pmode="replace_text">Замена текста</button>
            <button type="button" class="${qState.patchMode === 'set_field' ? 'is-active' : ''}" data-pmode="set_field">Поле JSON</button>
          </div>
        </div>

        <form id="frmPatch" class="form-grid">
          <div class="field span-2" id="pmReplaceWrap" ${qState.patchMode === 'replace_text' ? '' : 'hidden'}>
            <div class="form-grid">
              <div class="field span-2"><label>Найти текст *</label><input class="input" name="find_text" placeholder="Например: СТО 1.1.1.01.003.1075-2015" /></div>
              <div class="field span-2"><label>Заменить на</label><input class="input" name="replace_with" placeholder="Новая формулировка" /></div>
              <div class="field span-2"><label>Ограничить разделом (опционально)</label><input class="input mono" name="section_filter" placeholder="warranties или tk_introduction (пусто = весь документ)" /></div>
              <div class="field">
                <label style="display:flex;align-items:center;gap:7px;text-transform:none;letter-spacing:0;font:400 13px var(--font-sans);color:var(--ink-primary);cursor:pointer;">
                  <input type="checkbox" name="case_sensitive" /> Учитывать регистр
                </label>
              </div>
              <div class="field">
                <label style="display:flex;align-items:center;gap:7px;text-transform:none;letter-spacing:0;font:400 13px var(--font-sans);color:var(--ink-primary);cursor:pointer;">
                  <input type="checkbox" name="use_regex" /> Регулярное выражение (RegEx)
                </label>
              </div>
            </div>
          </div>

          <div class="field span-2" id="pmFieldWrap" ${qState.patchMode === 'set_field' ? '' : 'hidden'}>
            <div class="form-grid">
              <div class="field span-2"><label>Путь к полю (через точку) *</label><input class="input mono" name="field_path" placeholder="warranties.warranty_period.rus" /></div>
              <div class="field span-2"><label>Новое значение *</label><textarea class="textarea mono" name="field_value" style="min-height:70px;" placeholder="24 месяца с даты ввода в эксплуатацию"></textarea></div>
              <div class="field span-2">
                <label style="display:flex;align-items:center;gap:7px;text-transform:none;letter-spacing:0;font:400 13px var(--font-sans);color:var(--ink-primary);cursor:pointer;">
                  <input type="checkbox" name="parse_as_json" /> Разобрать значение как JSON (объект / список / число)
                </label>
              </div>
            </div>
          </div>

          <div class="field span-2">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;">
              <label>2. Документы проекта (${docs.length})</label>
              <button type="button" class="btn btn-sm btn-ghost" id="btnTogglePatchDocs">Выбрать / снять все</button>
            </div>
            <div style="max-height:220px;overflow-y:auto;padding:8px;border-radius:10px;background:var(--bg-surface);border:1px solid var(--border-subtle);display:flex;flex-direction:column;gap:5px;">
              ${docs.length ? docs.map((d) => `
                <label style="display:flex;align-items:center;gap:8px;text-transform:none;letter-spacing:0;font:400 13px var(--font-sans);color:var(--ink-primary);cursor:pointer;">
                  <input type="checkbox" class="patch-doc-chk" value="${d.id}" ${qState.patchSelectedDocs.has(d.id) ? 'checked' : ''} />
                  <span class="mono">${esc(d.designation || `#${d.id}`)}</span>
                  <span class="badge">${esc(d.doc_type)}</span>
                  <span class="muted" style="font-size:11.5px;">v${d.current_version?.version_num || 1}${d.current_version?.status === 'approved' ? ' (утв. → создаст v+1)' : ''}</span>
                </label>`).join('') : `<span class="muted" style="font-size:12px;">В проекте нет документов.</span>`}
            </div>
          </div>

          <div class="actions-row span-2" style="margin-top:6px;">
            <button type="button" class="btn btn-pine" id="btnPatchPreview">Предпросмотр Diff</button>
            <button type="button" class="btn btn-ember" id="btnPatchApply">Применить правки</button>
          </div>
        </form>
      </div>

      <div>
        <div class="card-head" style="margin-bottom:10px;">
          <h3 class="card-title">3. Предпросмотр изменений (Было / Стало)</h3>
        </div>
        <div id="patchResultBox">
          <div class="empty-state">Нажмите «Предпросмотр Diff», чтобы увидеть точный список замен до записи в базу данных.</div>
        </div>
      </div>
    </div>`;

  mountLocalGliders(box);

  $$('[data-pmode]', box).forEach((b) => {
    b.addEventListener('click', () => {
      qState.patchMode = b.dataset.pmode;
      moveGlider($('#patchModeSeg', box), b);
      $('#pmReplaceWrap', box).hidden = qState.patchMode !== 'replace_text';
      $('#pmFieldWrap', box).hidden = qState.patchMode !== 'set_field';
    });
  });

  $$('.patch-doc-chk', box).forEach((cb) => {
    cb.addEventListener('change', () => {
      const id = Number(cb.value);
      if (cb.checked) qState.patchSelectedDocs.add(id); else qState.patchSelectedDocs.delete(id);
    });
  });

  $('#btnTogglePatchDocs', box).addEventListener('click', () => {
    const allChecked = qState.patchSelectedDocs.size === docs.length && docs.length > 0;
    qState.patchSelectedDocs.clear();
    $$('.patch-doc-chk', box).forEach((cb) => {
      cb.checked = !allChecked;
      if (!allChecked) qState.patchSelectedDocs.add(Number(cb.value));
    });
  });

  const buildPayload = () => {
    const fd = new FormData($('#frmPatch', box));
    const docIds = $$('.patch-doc-chk:checked', box).map((cb) => Number(cb.value));
    let fieldVal = fd.get('field_value') || '';
    if (qState.patchMode === 'set_field' && fd.has('parse_as_json')) {
      fieldVal = JSON.parse(fieldVal);
    }
    return {
      document_ids: docIds,
      mode: qState.patchMode,
      find_text: fd.get('find_text') || '',
      replace_with: fd.get('replace_with') || '',
      section_filter: fd.get('section_filter') || '',
      case_sensitive: fd.has('case_sensitive'),
      use_regex: fd.has('use_regex'),
      field_path: fd.get('field_path') || '',
      field_value: fieldVal,
    };
  };

  const renderPatchReport = (res) => {
    const out = $('#patchResultBox', box);
    if (!res.items.length) {
      out.innerHTML = `<div class="empty-state">Совпадений не найдено (проверено документов: ${res.checked_documents}).</div>`;
      return;
    }
    out.innerHTML = `
      <div class="kpi-box ${res.dry_run ? 'info' : ''}" style="margin-bottom:12px;font-size:13px;">
        <strong>${res.dry_run ? 'ПРЕДПРОСМОТР (в БД не записано)' : 'ПРАВКИ ПРИМЕНЕНЫ'}:</strong>
        затронуто документов <strong>${res.affected_documents}</strong> из ${res.checked_documents},
        замен: <strong>${res.total_changes}</strong>${res.branched_versions ? `, создано новых версий по ГОСТ 2.051: <strong>${res.branched_versions}</strong>` : ''}.
      </div>
      <div style="display:flex;flex-direction:column;gap:10px;max-height:480px;overflow-y:auto;">
        ${res.items.map((item) => `
          <div style="padding:10px 12px;border-radius:12px;background:var(--bg-surface);border:1px solid var(--border-subtle);">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px;">
              <a class="row-link mono" href="#document/${item.document_id}">${esc(item.designation)}</a>
              <div class="actions-row">
                ${item.will_branch_new_version ? `<span class="badge badge-warn">Создаст v${item.version_num + 1}</span>` : `<span class="badge">v${item.version_num}</span>`}
                <span class="badge badge-info">Замен: ${item.changes_count}</span>
              </div>
            </div>
            ${item.changes.map((c) => `
              <div style="font-size:12px;margin-top:5px;padding-top:5px;border-top:1px dashed var(--border-subtle);">
                <div class="mono muted" style="font-size:10.5px;margin-bottom:3px;">${esc(c.path)}</div>
                <div class="diff-old">− ${esc(c.old)}</div>
                <div class="diff-new">+ ${esc(c.new)}</div>
              </div>`).join('')}
          </div>`).join('')}
      </div>`;
  };

  $('#btnPatchPreview', box).addEventListener('click', async () => {
    try {
      const res = await api.patcherPreview(buildPayload());
      qState.lastPatchResult = res;
      renderPatchReport(res);
    } catch (err) { toast(err.message, 'err'); }
  });

  $('#btnPatchApply', box).addEventListener('click', async () => {
    try {
      const payload = buildPayload();
      if (!confirm(`Применить массовую правку к выбранным документам (${payload.document_ids.length} шт.)? Утверждённые версии автоматически получат новую версию v(N+1).`)) return;
      const res = await api.patcherApply(payload);
      renderPatchReport(res);
      toast(`Применено замен: ${res.total_changes} в ${res.affected_documents} док.`);
    } catch (err) { toast(err.message, 'err'); }
  });
}

// ----------------------------------------------------------------------------
// ВКЛАДКА C: Извещения об изменении (ИИ), Журнал, ЛР и УЛ (ГОСТ 2.503 / 2.051)
// ----------------------------------------------------------------------------
async function renderChangesTab(box, projectId) {
  const [orders, docs, reasonCodes] = await Promise.all([
    api.listChangeOrders(projectId),
    api.listDocs({ project_id: projectId }),
    api.getReasonCodes(),
  ]);

  box.innerHTML = `
    <div class="toolbar">
      <div class="micro-tag">ГОСТ 2.503 (ИИ ФОРМА 1 · ЛР ФОРМА 2 · ЖУРНАЛ) · ГОСТ 2.051 (УЛ С SHA-256)</div>
      <button type="button" class="btn btn-sm btn-ember" id="btnNewCO">+ Создать ИИ / Журнал</button>
    </div>

    ${orders.length ? `
      <div class="table-wrap"><table class="data-table">
        <thead><tr>
          <th>Обозначение</th>
          <th>Тип</th>
          <th>Причина (Табл. Б.1)</th>
          <th>Документы / Изм.</th>
          <th>Статус</th>
          <th>Файлы ИИ / УЛ</th>
        </tr></thead>
        <tbody>
          ${orders.map((o) => `
            <tr>
              <td class="mono" style="font-weight:700;">${esc(o.designation)}</td>
              <td><span class="badge">${esc(ORDER_TYPES[o.order_type] || o.order_type)}</span></td>
              <td style="font-size:12.5px;">
                <span class="mono" style="color:var(--brand-ember-text);">Код ${esc(o.reason_code)}</span> · ${esc(o.reason_text)}
                <div class="muted" style="font-size:11.5px;">Задел: ${esc(o.stock_instruction)} · Срок: ${fmtDate(o.deadline)}</div>
              </td>
              <td>
                <div class="actions-row">
                  ${o.documents.length
                    ? o.documents.map((d) => `<a class="badge badge-info" style="text-decoration:none;" href="#document/${d.document_id}">${esc(d.designation)} (Изм.${esc(d.rev_label)})</a>`).join('')
                    : `<span class="muted" style="font-size:12px;">Не выпущено</span>`}
                </div>
              </td>
              <td><span class="badge ${o.status === 'issued' ? 'badge-ok' : 'badge-warn'}">${o.status === 'issued' ? 'Выпущено' : 'Черновик'}</span></td>
              <td class="cell-actions">
                <div class="actions-row">
                  ${o.status !== 'issued' ? `<button type="button" class="btn btn-sm btn-primary" data-issue-co="${o.id}">▶ Выпустить ИИ + УЛ</button>` : ''}
                  ${o.has_ii_docx ? `<a class="btn btn-sm btn-ghost" href="/api/changes/${o.id}/download/ii_docx">ИИ.docx</a>` : ''}
                  ${o.has_ii_pdf ? `<a class="btn btn-sm btn-pine" href="/api/changes/${o.id}/download/ii_pdf">ИИ.pdf</a>` : ''}
                  ${o.has_ul_docx ? `<a class="btn btn-sm btn-ghost" href="/api/changes/${o.id}/download/ul_docx">УЛ.docx</a>` : ''}
                  ${o.has_ul_pdf ? `<a class="btn btn-sm btn-pine" href="/api/changes/${o.id}/download/ul_pdf">УЛ.pdf</a>` : ''}
                  <button type="button" class="btn btn-sm btn-danger" data-del-co="${o.id}">✕</button>
                </div>
              </td>
            </tr>`).join('')}
        </tbody>
      </table></div>` : `<div class="empty-state">Извещений об изменении пока нет. Создайте ИИ или запись Журнала изменений для утверждения версий и выпуска УЛ с SHA-256.</div>`}`;

  $('#btnNewCO', box).addEventListener('click', () => {
    openModal({
      eyebrow: 'ГОСТ 2.503-2013 · ФОРМА 1 / ЖУРНАЛ',
      title: 'Новое Извещение об изменении (ИИ)',
      html: `
        <form id="frmCO" class="form-grid">
          <div class="field"><label>Обозначение ИИ *</label><input class="input mono" name="designation" required placeholder="ИИ-2026-001" /></div>
          <div class="field"><label>Тип документа</label>
            <select class="select" name="order_type">
              <option value="ii">ИИ (Извещение об изменении)</option>
              <option value="journal">Журнал изменений (1Ж, 2Ж...)</option>
              <option value="pi">ПИ (Предварительное извещение)</option>
            </select>
          </div>
          <div class="field span-2"><label>Код причины (ГОСТ 2.503 Табл. Б.1)</label>
            <select class="select" name="reason_code">
              ${reasonCodes.map((rc) => `<option value="${rc.code}" ${rc.code === '7' ? 'selected' : ''}>Код ${rc.code} — ${esc(rc.text)}</option>`).join('')}
            </select>
          </div>
          <div class="field span-2"><label>Уточнение причины (опционально)</label><input class="input" name="reason_text" placeholder="Оставьте пустым для стандартной формулировки по ГОСТ" /></div>
          <div class="field"><label>Указание о заделе (гр. 12)</label><input class="input" name="stock_instruction" value="Не отражается" /></div>
          <div class="field"><label>Указание о внедрении (гр. 13)</label><input class="input" name="impl_instruction" value="-" /></div>
          <div class="field"><label>Срок внесения изменений (гр. 7)</label><input class="input mono" type="date" name="deadline" /></div>
          <div class="modal-foot span-2">
            <button type="button" class="btn btn-ghost" id="cCO">Отмена</button>
            <button type="submit" class="btn btn-primary">Создать черновик</button>
          </div>
        </form>`,
      onMount(m) {
        $('#cCO', m).addEventListener('click', closeModal);
        $('#frmCO', m).addEventListener('submit', async (e) => {
          e.preventDefault();
          const fd = new FormData(e.target);
          try {
            await api.createChangeOrder({
              project_id: projectId,
              designation: fd.get('designation'),
              order_type: fd.get('order_type'),
              reason_code: fd.get('reason_code'),
              reason_text: fd.get('reason_text') || '',
              stock_instruction: fd.get('stock_instruction') || 'Не отражается',
              impl_instruction: fd.get('impl_instruction') || '-',
              deadline: fd.get('deadline') || null,
            });
            closeModal();
            toast('Черновик ИИ создан — теперь нажмите «Выпустить ИИ + УЛ»');
            renderChangesTab(box, projectId);
          } catch (err) { toast(err.message, 'err'); }
        });
      },
    });
  });

  $$('[data-issue-co]', box).forEach((btn) => {
    btn.addEventListener('click', () => {
      const order = orders.find((x) => x.id === Number(btn.dataset.issueCo));
      openModal({
        eyebrow: `ВЫПУСК ПО ГОСТ 2.503 И 2.051 · ${order.designation}`,
        title: 'Утвердить версии и сформировать ИИ + ЛР + УЛ',
        html: `
          <form id="frmIssueCO" class="form-grid">
            <div class="field span-2">
              <label>Документы проекта, включаемые в пакет выпуска *</label>
              <div style="max-height:220px;overflow-y:auto;padding:8px;border-radius:10px;background:var(--bg-surface);border:1px solid var(--border-subtle);display:flex;flex-direction:column;gap:5px;">
                ${docs.length ? docs.map((d) => `
                  <label style="display:flex;align-items:center;gap:8px;text-transform:none;letter-spacing:0;font:400 13px var(--font-sans);color:var(--ink-primary);cursor:pointer;">
                    <input type="checkbox" name="doc_ids" value="${d.id}" checked />
                    <span class="mono">${esc(d.designation || `#${d.id}`)}</span>
                    <span class="badge">${esc(d.doc_type)}</span>
                    <span class="muted" style="font-size:11.5px;">v${d.current_version?.version_num || 1} · ${d.current_version?.pdf_sha256 ? 'SHA256 готов' : 'нет PDF'}</span>
                  </label>`).join('') : `<span class="muted">Нет документов в проекте.</span>`}
              </div>
            </div>
            <div class="field"><label>Заменённые листы (для ЛР)</label><input class="input" name="sheets_replaced" value="Все" /></div>
            <div class="field" style="justify-content:flex-end;">
              <label style="display:flex;align-items:center;gap:8px;text-transform:none;letter-spacing:0;font:500 13px var(--font-sans);color:var(--ink-heading);cursor:pointer;">
                <input type="checkbox" name="generate_pdf" /> Сконвертировать ИИ и УЛ в PDF (MS Word)
              </label>
            </div>
            <div class="kpi-box warn span-2" style="font-size:12.5px;">
              Выбранные версии документов получат статус <strong>Утверждён</strong> (ГОСТ 2.051), в БД автоматически добавятся строки <strong>Листа регистрации изменений (ЛР)</strong> и сформируются файлы <strong>ИИ.docx</strong> и <strong>УЛ.docx</strong> с SHA-256.
            </div>
            <div class="modal-foot span-2">
              <button type="button" class="btn btn-ghost" id="cIss">Отмена</button>
              <button type="submit" class="btn btn-ember">▶ Выпустить ИИ и УЛ</button>
            </div>
          </form>`,
        onMount(m) {
          $('#cIss', m).addEventListener('click', closeModal);
          $('#frmIssueCO', m).addEventListener('submit', async (e) => {
            e.preventDefault();
            const fd = new FormData(e.target);
            const docIds = fd.getAll('doc_ids').map(Number);
            if (!docIds.length) { toast('Выберите хотя бы один документ', 'warn'); return; }
            try {
              await api.issueChangeOrder(order.id, {
                document_ids: docIds,
                sheets_replaced: fd.get('sheets_replaced') || 'Все',
                generate_pdf: fd.has('generate_pdf'),
              });
              closeModal();
              toast(`ИИ ${order.designation} и УЛ успешно выпущены`);
              renderChangesTab(box, projectId);
            } catch (err) { toast(err.message, 'err'); }
          });
        },
      });
    });
  });

  $$('[data-del-co]', box).forEach((b) => {
    b.addEventListener('click', async () => {
      if (!confirm('Удалить запись об извещении?')) return;
      try { await api.deleteChangeOrder(Number(b.dataset.delCo)); toast('Удалено'); renderChangesTab(box, projectId); }
      catch (err) { toast(err.message, 'err'); }
    });
  });
}