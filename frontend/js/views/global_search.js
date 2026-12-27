import { $, $$, esc, fmtDate } from '../core/utils.js';
import { state } from '../core/state.js';
import { api } from '../core/api/index.js';
import { toast } from '../components/toast.js';

const gsState = {
  projectId: '',
  taskId: '',
  kdGroup: '',
  docTypes: new Set(),
  query: '',
  replaceWith: '',
  caseSensitive: false,
  wholeWord: false,
  isRegex: false,
  keyFilter: '',
  langFilter: 'all',
  approvedPolicy: 'branch',
  lastPreview: null,
  selectedPathsByDoc: new Map(), // docId -> Set<path>
  collapsedDocs: new Set(),
};

function buildHighlightRegex() {
  if (!gsState.query) return null;
  try {
    let raw = gsState.isRegex
      ? gsState.query
      : gsState.query.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    if (gsState.wholeWord) raw = `\\b(?:${raw})\\b`;
    return new RegExp(raw, gsState.caseSensitive ? 'g' : 'gi');
  } catch {
    return null;
  }
}

function highlightText(text) {
  const src = String(text ?? '');
  const rx = buildHighlightRegex();
  if (!rx) return esc(src);
  let out = '';
  let lastIdx = 0;
  let m;
  let guard = 0;
  while ((m = rx.exec(src)) !== null && guard < 200) {
    guard += 1;
    if (m.index > lastIdx) out += esc(src.slice(lastIdx, m.index));
    const hit = m[0];
    out += `<mark class="gs-hl">${esc(hit)}</mark>`;
    lastIdx = m.index + hit.length;
    if (!hit.length) rx.lastIndex += 1;
  }
  if (lastIdx < src.length) out += esc(src.slice(lastIdx));
  return out;
}

function countSelectedMatches() {
  let total = 0;
  for (const s of gsState.selectedPathsByDoc.values()) total += s.size;
  return total;
}

export async function viewGlobalSearch(root) {
  root.innerHTML = `
    <div class="page-head">
      <div>
        <div class="micro-tag">PYCHARM-СТИЛЬ · CTRL+SHIFT+F · ГОСТ 2.051</div>
        <h1 class="page-title">Глобальный поиск и замена JSON</h1>
        <p class="page-sub">Поиск и массовая замена по исходникам всех документов с фильтрацией, предпросмотром diff и откатом (Undo)</p>
      </div>
    </div>
    <div id="gsPanelHost"></div>`;

  await renderGlobalSearchPanel($('#gsPanelHost', root), { autoFocus: true });
}

export async function renderGlobalSearchPanel(container, { presetProjectId = null, autoFocus = false } = {}) {
  if (presetProjectId !== null && presetProjectId !== undefined) {
    gsState.projectId = String(presetProjectId);
  }

  const [projects, logs] = await Promise.all([
    api.listProjects(),
    api.jsonSearchLogs(10).catch(() => []),
  ]);

  let tasks = gsState.projectId
    ? await api.listTasks({ project_id: Number(gsState.projectId) }).catch(() => [])
    : [];

  let currentLogs = logs;

  container.innerHTML = `
    <div class="gs-grid">
      <!-- Левая панель: параметры поиска, область и журнал откатов -->
      <aside style="display:flex;flex-direction:column;gap:14px;">
        <section class="card-well has-hud">
          <span class="hud-tl"></span><span class="hud-br"></span>
          <form id="frmGlobalSearch" style="display:flex;flex-direction:column;gap:11px;">
            <div class="field">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
                <label>Найти *</label>
                <div class="gs-toggle-row">
                  <button type="button" class="gs-flag-btn ${gsState.caseSensitive ? 'is-on' : ''}" data-gs-flag="caseSensitive" title="Учитывать регистр (Aa)">Aa</button>
                  <button type="button" class="gs-flag-btn ${gsState.wholeWord ? 'is-on' : ''}" data-gs-flag="wholeWord" title="Только целое слово">\b</button>
                  <button type="button" class="gs-flag-btn ${gsState.isRegex ? 'is-on' : ''}" data-gs-flag="isRegex" title="Регулярное выражение (RegEx)">.*</button>
                </div>
              </div>
              <input class="input mono" id="gsQueryInp" name="query" value="${esc(gsState.query)}" required placeholder="Например: СТО 1.1.1.01 или DN 50" />
            </div>

            <div class="field">
              <label>Заменить на (для diff и замены)</label>
              <input class="input mono" id="gsReplaceInp" name="replace_with" value="${esc(gsState.replaceWith)}" placeholder="Новая строка (можно пусто)" />
            </div>

            <div class="field">
              <label>Проект</label>
              <select class="select" id="gsProjSel" name="project_id">
                <option value="">Все проекты (${projects.length})</option>
                ${projects.map((p) => `<option value="${p.id}" ${String(gsState.projectId) === String(p.id) ? 'selected' : ''}>${esc(p.code)} — ${esc(p.name)}</option>`).join('')}
              </select>
            </div>

            <div class="field">
              <label>Задача (опционально)</label>
              <select class="select" id="gsTaskSel" name="task_id">
                <option value="">Все задачи</option>
                ${tasks.map((t) => `<option value="${t.id}" ${String(gsState.taskId) === String(t.id) ? 'selected' : ''}>${esc(t.title)}</option>`).join('')}
              </select>
            </div>

            <div class="form-grid">
              <div class="field">
                <label>Группа КД / Шифр</label>
                <input class="input mono" name="kd_group" value="${esc(gsState.kdGroup)}" placeholder="491.03" />
              </div>
              <div class="field">
                <label>Язык поля</label>
                <select class="select" name="lang_filter">
                  <option value="all" ${gsState.langFilter === 'all' ? 'selected' : ''}>Все (РУС+ENG)</option>
                  <option value="rus" ${gsState.langFilter === 'rus' ? 'selected' : ''}>Только РУС</option>
                  <option value="eng" ${gsState.langFilter === 'eng' ? 'selected' : ''}>Только ENG</option>
                </select>
              </div>
            </div>

            <div class="field">
              <label>Фильтр по ключу / разделу JSON</label>
              <input class="input mono" name="key_filter" value="${esc(gsState.keyFilter)}" placeholder="warranty_period или tk_introduction" />
            </div>

            <div class="field">
              <label>Типы документов (пусто = все)</label>
              <div class="gs-doctype-chips" id="gsDocTypeChips">
                ${state.docTypes.map((dt) => `
                  <button type="button" class="gs-chip ${gsState.docTypes.has(dt.code) ? 'is-on' : ''}" data-gs-dt="${esc(dt.code)}" title="${esc(dt.default_name_rus)}">
                    ${esc(dt.short_label)}
                  </button>`).join('')}
              </div>
            </div>

            <div class="field">
              <label>Утверждённые версии (ГОСТ 2.051)</label>
              <select class="select" name="approved_policy">
                <option value="branch" ${gsState.approvedPolicy === 'branch' ? 'selected' : ''}>Создать новую версию v(N+1)</option>
                <option value="skip" ${gsState.approvedPolicy === 'skip' ? 'selected' : ''}>Пропускать утверждённые</option>
              </select>
            </div>

            <div class="actions-row" style="margin-top:4px;">
              <button type="submit" class="btn btn-pine" id="btnGsPreview" style="flex:1;">Найти / Diff</button>
              <button type="button" class="btn btn-ember" id="btnGsApply" style="flex:1;" disabled>Заменить выбранные</button>
            </div>
          </form>
        </section>

        <section class="card-well">
          <div class="card-head" style="margin-bottom:10px;">
            <h3 class="card-title">История замен (Undo)</h3>
            <span class="micro-tag">${currentLogs.length}</span>
          </div>
          <div id="gsLogsBox" style="display:flex;flex-direction:column;gap:7px;"></div>
        </section>
      </aside>

      <!-- Правая панель: дерево совпадений и Diff -->
      <section class="card-well has-hud" style="min-height:460px;">
        <span class="hud-tl"></span><span class="hud-br"></span>
        <div id="gsResultsHost"></div>
      </section>
    </div>`;

  const syncFormState = () => {
    const fd = new FormData($('#frmGlobalSearch', container));
    gsState.query = String(fd.get('query') || '');
    gsState.replaceWith = String(fd.get('replace_with') || '');
    gsState.projectId = String(fd.get('project_id') || '');
    gsState.taskId = String(fd.get('task_id') || '');
    gsState.kdGroup = String(fd.get('kd_group') || '');
    gsState.keyFilter = String(fd.get('key_filter') || '');
    gsState.langFilter = String(fd.get('lang_filter') || 'all');
    gsState.approvedPolicy = String(fd.get('approved_policy') || 'branch');
  };

  const buildRequestPayload = (forApply = false) => {
    syncFormState();
    const base = {
      project_id: gsState.projectId ? Number(gsState.projectId) : null,
      task_id: gsState.taskId ? Number(gsState.taskId) : null,
      kd_group: gsState.kdGroup.trim(),
      doc_types: Array.from(gsState.docTypes),
      query: gsState.query,
      replace_with: forApply ? gsState.replaceWith : (gsState.replaceWith !== '' ? gsState.replaceWith : null),
      is_regex: gsState.isRegex,
      case_sensitive: gsState.caseSensitive,
      whole_word: gsState.wholeWord,
      key_filter: gsState.keyFilter.trim(),
      lang_filter: gsState.langFilter,
    };
    if (forApply) {
      const selectedObj = {};
      for (const [docId, pathsSet] of gsState.selectedPathsByDoc.entries()) {
        if (pathsSet.size > 0) selectedObj[String(docId)] = Array.from(pathsSet);
      }
      base.approved_policy = gsState.approvedPolicy;
      base.selected_paths_by_doc = selectedObj;
    }
    return base;
  };

  const renderLogs = () => {
    const box = $('#gsLogsBox', container);
    if (!currentLogs.length) {
      box.innerHTML = `<div class="muted" style="font-size:12px;">Массовых замен ещё не выполнялось.</div>`;
      return;
    }
    box.innerHTML = currentLogs.map((lg) => {
      const qm = lg.query_meta || {};
      return `
        <div class="gs-log-item">
          <div style="min-width:0;flex:1;">
            <div class="mono" style="font-size:11.5px;font-weight:600;color:var(--ink-heading);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">
              #${lg.id}: «${esc(qm.query || '')}» → «${esc(qm.replace_with ?? '')}»
            </div>
            <div class="muted" style="font-size:11px;">
              ${fmtDate(lg.created_at)} · док.: ${lg.documents_count} · замен: ${qm.total_replacements || 0}
            </div>
          </div>
          ${lg.reverted_at
            ? `<span class="badge">Отменено</span>`
            : `<button type="button" class="btn btn-sm btn-ghost" data-undo-log="${lg.id}" title="Откатить эту массовую замену">↶ Откатить</button>`}
        </div>`;
    }).join('');

    $$('[data-undo-log]', box).forEach((btn) => btn.addEventListener('click', async () => {
      const logId = Number(btn.dataset.undoLog);
      if (!confirm(`Откатить массовую замену #${logId}? Изменённые документы вернутся в предыдущее состояние.`)) return;
      try {
        const res = await api.jsonSearchUndo(logId);
        toast(`Откат выполнен: восстановлено документов ${res.reverted_documents}`);
        currentLogs = await api.jsonSearchLogs(10);
        renderLogs();
        if (gsState.query) await runPreview();
      } catch (err) { toast(err.message, 'err'); }
    }));
  };

  const syncApplyButton = () => {
    const btn = $('#btnGsApply', container);
    if (!btn) return;
    const cnt = countSelectedMatches();
    btn.disabled = cnt === 0 || !gsState.lastPreview?.items?.length;
    btn.textContent = cnt > 0 ? `Заменить выбранные (${cnt})` : 'Заменить выбранные';
  };

  const renderResults = () => {
    const host = $('#gsResultsHost', container);
    const res = gsState.lastPreview;
    syncApplyButton();

    if (!res) {
      host.innerHTML = `
        <div class="empty-state" style="padding:56px 24px;">
          <div style="font:700 16px/1.2 var(--font-display);color:var(--ink-heading);margin-bottom:6px;">
            Введите строку поиска слева и нажмите «Найти / Diff»
          </div>
          <div class="muted" style="font-size:13px;">
            Клик по номеру строки откроет нужный документ сразу на этой строке в Monaco Editor.
          </div>
        </div>`;
      return;
    }

    if (!res.items.length) {
      host.innerHTML = `<div class="empty-state">Совпадений не найдено (проверено документов: ${res.checked_documents}).</div>`;
      return;
    }

    const totalSelected = countSelectedMatches();

    host.innerHTML = `
      <div class="toolbar" style="margin-bottom:12px;">
        <div class="toolbar-left">
          <span class="badge badge-info">Проверено: ${res.checked_documents}</span>
          <span class="badge badge-ok">Найдено док.: ${res.matched_documents}</span>
          <span class="badge">Совпадений: ${res.total_matches}</span>
          <span class="badge badge-warn">Выбрано: ${totalSelected}</span>
        </div>
        <div class="actions-row">
          <button type="button" class="btn btn-sm btn-ghost" id="btnGsSelectAll">Выбрать все</button>
          <button type="button" class="btn btn-sm btn-ghost" id="btnGsClearSel">Снять все</button>
        </div>
      </div>

      <div class="gs-results-list">
        ${res.items.map((docItem) => {
          const docSel = gsState.selectedPathsByDoc.get(docItem.document_id) || new Set();
          const allDocChecked = docItem.matches.length > 0 && docItem.matches.every((m) => docSel.has(m.path));
          const isCollapsed = gsState.collapsedDocs.has(docItem.document_id);

          return `
            <div class="gs-doc-card ${isCollapsed ? 'is-collapsed' : ''}">
              <div class="gs-doc-head">
                <div style="display:flex;align-items:center;gap:8px;min-width:0;flex-wrap:wrap;">
                  <input type="checkbox" class="gs-doc-chk" data-doc-id="${docItem.document_id}" ${allDocChecked ? 'checked' : ''} />
                  <button type="button" class="icon-btn" style="width:24px;height:24px;font-size:11px;" data-gs-collapse="${docItem.document_id}">${isCollapsed ? '▸' : '▾'}</button>
                  <a class="row-link mono" href="#document/${docItem.document_id}/json">${esc(docItem.designation)}</a>
                  <span class="badge">${esc(docItem.doc_type)}</span>
                  <span class="mono muted" style="font-size:11.5px;">${esc(docItem.project_code)}</span>
                </div>
                <div class="actions-row">
                  ${docItem.will_branch_new_version
                    ? `<span class="badge badge-warn" title="Утверждённая версия">v${docItem.version_num} → v${docItem.version_num + 1}</span>`
                    : `<span class="badge">v${docItem.version_num}</span>`}
                  <span class="badge badge-info">${docItem.matches_count}</span>
                </div>
              </div>
              ${!isCollapsed ? `
                <div class="gs-match-list">
                  ${docItem.matches.map((m) => {
                    const checked = docSel.has(m.path);
                    const lineHref = `#document/${docItem.document_id}/json/${m.line || 1}`;
                    return `
                      <div class="gs-match-row">
                        <input type="checkbox" class="gs-match-chk" data-doc-id="${docItem.document_id}" data-path="${esc(m.path)}" ${checked ? 'checked' : ''} style="margin-top:3px;" />
                        <div style="min-width:0;">
                          <div class="gs-match-meta">
                            <span class="mono muted" style="font-size:11px;word-break:break-all;">${esc(m.path)}</span>
                            <div class="actions-row">
                              ${m.lang !== 'neutral' ? `<span class="badge" style="font-size:10px;">${esc(m.lang.toUpperCase())}</span>` : ''}
                              <a class="btn btn-sm btn-ghost" style="padding:2px 7px;font-size:11px;" href="${lineHref}" title="Открыть в Monaco Editor на строке ${m.line || 1}">↗ Стр. ${m.line || 1}</a>
                            </div>
                          </div>
                          ${m.after !== null && m.after !== undefined
                            ? `<div class="diff-old">− ${highlightText(m.before)}</div><div class="diff-new">+ ${esc(m.after)}</div>`
                            : `<div class="gs-snippet">${highlightText(m.before)}</div>`}
                        </div>
                      </div>`;
                  }).join('')}
                </div>` : ''}
            </div>`;
        }).join('')}
      </div>`;

    $('#btnGsSelectAll', host)?.addEventListener('click', () => {
      res.items.forEach((d) => gsState.selectedPathsByDoc.set(d.document_id, new Set(d.matches.map((m) => m.path))));
      renderResults();
    });
    $('#btnGsClearSel', host)?.addEventListener('click', () => {
      gsState.selectedPathsByDoc.clear();
      renderResults();
    });
    $$('[data-gs-collapse]', host).forEach((b) => b.addEventListener('click', () => {
      const did = Number(b.dataset.gsCollapse);
      if (gsState.collapsedDocs.has(did)) gsState.collapsedDocs.delete(did);
      else gsState.collapsedDocs.add(did);
      renderResults();
    }));
    $$('.gs-doc-chk', host).forEach((cb) => cb.addEventListener('change', () => {
      const did = Number(cb.dataset.docId);
      const docItem = res.items.find((x) => x.document_id === did);
      if (!docItem) return;
      if (cb.checked) gsState.selectedPathsByDoc.set(did, new Set(docItem.matches.map((m) => m.path)));
      else gsState.selectedPathsByDoc.delete(did);
      renderResults();
    }));
    $$('.gs-match-chk', host).forEach((cb) => cb.addEventListener('change', () => {
      const did = Number(cb.dataset.docId);
      const path = cb.dataset.path;
      if (!gsState.selectedPathsByDoc.has(did)) gsState.selectedPathsByDoc.set(did, new Set());
      const set = gsState.selectedPathsByDoc.get(did);
      if (cb.checked) set.add(path); else set.delete(path);
      syncApplyButton();
      const warnBdg = $('.badge-warn', host);
      if (warnBdg && warnBdg.textContent.startsWith('Выбрано:')) {
        warnBdg.textContent = `Выбрано: ${countSelectedMatches()}`;
      }
    }));
  };

  const runPreview = async () => {
    try {
      const payload = buildRequestPayload(false);
      if (!payload.query) { toast('Введите текст для поиска', 'warn'); return; }
      const res = await api.jsonSearchPreview(payload);
      gsState.lastPreview = res;
      gsState.selectedPathsByDoc.clear();
      gsState.collapsedDocs.clear();
      res.items.forEach((d) => gsState.selectedPathsByDoc.set(d.document_id, new Set(d.matches.map((m) => m.path))));
      renderResults();
    } catch (err) { toast(err.message, 'err'); }
  };

  // Bind form & toggles
  $$('[data-gs-flag]', container).forEach((btn) => btn.addEventListener('click', () => {
    const key = btn.dataset.gsFlag;
    gsState[key] = !gsState[key];
    btn.classList.toggle('is-on', gsState[key]);
  }));

  $$('[data-gs-dt]', container).forEach((btn) => btn.addEventListener('click', () => {
    const code = btn.dataset.gsDt;
    if (gsState.docTypes.has(code)) gsState.docTypes.delete(code);
    else gsState.docTypes.add(code);
    btn.classList.toggle('is-on', gsState.docTypes.has(code));
  }));

  $('#gsProjSel', container).addEventListener('change', async (e) => {
    gsState.projectId = e.target.value;
    gsState.taskId = '';
    tasks = gsState.projectId ? await api.listTasks({ project_id: Number(gsState.projectId) }).catch(() => []) : [];
    $('#gsTaskSel', container).innerHTML = `
      <option value="">Все задачи</option>
      ${tasks.map((t) => `<option value="${t.id}">${esc(t.title)}</option>`).join('')}`;
  });

  $('#frmGlobalSearch', container).addEventListener('submit', async (e) => {
    e.preventDefault();
    await runPreview();
  });

  $('#btnGsApply', container).addEventListener('click', async () => {
    const cnt = countSelectedMatches();
    if (!cnt) { toast('Выберите хотя бы одно совпадение', 'warn'); return; }
    syncFormState();
    const msg = `Применить замену «${gsState.query}» → «${gsState.replaceWith}» для ${cnt} совпадений?`;
    if (!confirm(msg)) return;
    try {
      const res = await api.jsonSearchApply(buildRequestPayload(true));
      const br = res.branched_versions ? `, создано новых версий (ГОСТ 2.051): ${res.branched_versions}` : '';
      toast(`Заменено: ${res.total_replacements} в ${res.affected_documents} док.${br}`);
      currentLogs = await api.jsonSearchLogs(10);
      renderLogs();
      await runPreview();
    } catch (err) { toast(err.message, 'err'); }
  });

  renderLogs();
  renderResults();
  if (autoFocus) setTimeout(() => $('#gsQueryInp', container)?.focus(), 30);
}
