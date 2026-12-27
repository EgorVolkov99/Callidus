import { $, $$, esc, ICONS } from '../core/utils.js';
import { state, VER_STATUS_LABELS, getIssuers, setDirtyGuard, clearDirtyGuard } from '../core/state.js';
import { api } from '../core/api/index.js';
import { refreshTrashBadge } from '../core/bootstrap.js';
import { deepClone } from '../core/json_path_ops.js';
import { toast } from '../components/toast.js';
import { openModal, closeModal } from '../components/modal.js';
import { mountGliders, activateTrackButton } from '../components/seg_glider.js';
import { mountMonacoJsonEditor } from '../components/monaco_editor.js';
import { renderInteractivePreview } from '../components/preview_editor.js';
import { openGenerateModal } from '../components/generate_modal.js';
import { openQueueDrawer } from '../components/queue_drawer.js';
import { showEquipmentDetailModal } from './equipment_modal.js';
import { showDocumentLintModal } from '../quality_views.js';

function toIsoDate(val) {
  if (!val) return '';
  const s = String(val).trim();
  if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return s;
  const m = s.match(/^(\d{2})\.(\d{2})\.(\d{2,4})$/);
  if (m) {
    const yy = m[3].length === 2 ? `20${m[3]}` : m[3];
    return `${yy}-${m[2]}-${m[1]}`;
  }
  return '';
}

function fmtShortStampDate(iso) {
  if (!iso || !/^\d{4}-\d{2}-\d{2}$/.test(iso)) return '—';
  return `${iso.slice(8, 10)}.${iso.slice(5, 7)}.${iso.slice(2, 4)}`;
}

export async function viewDocumentDetail(root, docId, initialTab = 'preview', selectedVerId = null, initialLine = null) {
  clearDirtyGuard();
  let currentTab = initialTab;
  let monacoHandle = null;

  const doc = await api.getDoc(docId);
  const targetVerId = selectedVerId || doc.current_version_id || doc.versions[doc.versions.length - 1]?.id;
  const [verDetail, initialPreviewRes] = await Promise.all([
    api.getDocVersion(docId, targetVerId),
    api.previewReadable(docId, targetVerId).catch((err) => ({
      valid: false,
      errors: [{ path: 'root', code: 'API_ERROR', message: err.message, received: '', line: null, hint: '' }],
      preview: null,
    })),
  ]);

  const isCurrent = verDetail.id === doc.current_version_id;
  const isReadonly = verDetail.status === 'approved' || !isCurrent;
  const issuers = getIssuers();
  const eff = doc.effective_settings || { missing_fields: [] };
  const sDates = verDetail.signing_dates || {};

  // Единое in-memory состояние редактора документа (Предпросмотр <-> Monaco JSON <-> PDF)
  const editorState = {
    draftJson: deepClone(verDetail.user_content_json || {}),
    rawText: JSON.stringify(verDetail.user_content_json || {}, null, 2),
    jsonSyntaxError: null,
    isDirty: false,
    pdfInvalidated: Boolean(verDetail.pdf_stale),
    previewRes: initialPreviewRes,
    status: verDetail.status,
  };

  setDirtyGuard(() => editorState.isDirty);

  // Группировка привязанного оборудования по типоразмеру (U9)
  const eqGroups = new Map();
  (doc.equipment || []).forEach((item) => {
    const key = item.equipment_id || `${item.name_rus}_${item.model}`;
    if (!eqGroups.has(key)) {
      eqGroups.set(key, {
        equipment_id: item.equipment_id,
        name_rus: item.name_rus,
        kd_designation: item.kd_designation || '',
        brand: item.brand,
        model: item.model,
        kks_items: [],
      });
    }
    eqGroups.get(key).kks_items.push(item.kks_code || `Поз. #${item.project_equipment_id}`);
  });

  const secondaryAction = (doc.doc_type === 'vrk' || doc.doc_type === 'vrs')
    ? `<button type="button" class="btn btn-sm btn-pine" id="btnRefreshVrk">↻ Обновить ВРК</button>`
    : doc.doc_type === 've'
      ? `<button type="button" class="btn btn-sm btn-pine" id="btnRefreshVe">↻ Обновить ВЭ</button>`
      : `<button type="button" class="btn btn-sm btn-ghost" id="btnNbPrompt">Промпт NotebookLM</button>`;

  root.innerHTML = `
    <div class="page-head">
      <div>
        <div class="breadcrumbs">
          <a href="#projects">Проекты</a><span>/</span>
          <a href="#project/${doc.project_id}">${esc(doc.project_code)}</a><span>/</span>
          <a href="#documents">Документы</a><span>/</span><span>#${doc.id}</span>
        </div>
        <h1 class="page-title">${esc(doc.designation || `Документ #${doc.id}`)}</h1>
        <p class="page-sub">${esc(doc.title_rus)} · Тип: <span class="mono">${esc(doc.doc_type)}</span> · Версия: <strong class="mono">v${verDetail.version_num}</strong></p>
      </div>
      <div class="doc-action-bar">
        <button type="button" class="btn btn-sm btn-ghost" id="btnLintDoc">✓ Линтер</button>
        ${secondaryAction}
        <span class="doc-action-sep" aria-hidden="true"></span>
        <button type="button" class="btn btn-sm btn-pine" id="btnNewVer" title="Создать новую версию">${ICONS.ADD} Версия</button>
        <button type="button" class="btn btn-sm btn-ember" id="btnGenOne">▶ Сгенерировать</button>
        <span class="doc-action-sep" aria-hidden="true"></span>
        <button type="button" class="btn btn-sm btn-danger" id="btnDelDoc" title="Переместить в корзину (30 дней)">${ICONS.DEL} В корзину</button>
      </div>
    </div>

    ${eff.missing_fields?.length ? `
      <div class="kpi-box warn" style="margin-bottom:14px;font-size:13px;">
        Не заданы обязательные параметры оформления: <strong class="mono">${esc(eff.missing_fields.join(', '))}</strong>. Выберите шаблон и язык справа в блоке «Реквизиты» или в проекте/задаче.
      </div>` : ''}

    <div class="grid-doc-detail">
      <section class="card-well has-hud">
        <span class="hud-tl"></span><span class="hud-br"></span>
        <div class="card-head">
          <div class="seg-track" id="docViewTabs">
            <span class="seg-glider"></span>
            <button type="button" class="${currentTab === 'preview' ? 'is-active' : ''}" data-dtab="preview">Предпросмотр (РУС | ENG)</button>
            <button type="button" class="${currentTab === 'pdf' ? 'is-active' : ''}" data-dtab="pdf" id="tabPdfBtn">PDF</button>
            <button type="button" class="${currentTab === 'json' ? 'is-active' : ''}" data-dtab="json">JSON (исходник)</button>
          </div>
          <div class="actions-row">
            <span class="badge badge-warn" id="dirtyBadge" hidden>● Есть правки</span>
            ${!isCurrent ? `<span class="badge badge-warn">Архивная v${verDetail.version_num}</span>` : `<span class="badge badge-ok">Актуальная v${verDetail.version_num}</span>`}
          </div>
        </div>

        ${!isReadonly ? `
          <div class="doc-save-bar glass-subpanel" id="docSaveBar">
            <div class="actions-row">
              <label class="micro-tag">СТАТУС ВЕРСИИ:</label>
              <select class="select" id="verStatusSel" style="width:auto;padding:4px 8px;font-size:12px;">
                ${Object.entries(VER_STATUS_LABELS).map(([k, v]) => `<option value="${k}" ${verDetail.status === k ? 'selected' : ''}>${v}</option>`).join('')}
              </select>
              <span class="muted" id="saveHintLbl" style="font-size:12px;">Правки в Предпросмотре и JSON синхронизируются автоматически (Ctrl+S)</span>
            </div>
            <div class="actions-row">
              <button type="button" class="btn btn-sm btn-ghost" id="btnRevertDraft" hidden>Сбросить</button>
              <button type="button" class="btn btn-sm btn-primary" id="btnSaveDraft">Сохранить (Ctrl+S)</button>
            </div>
          </div>` : ''}

        <div id="docTabContent"></div>
      </section>

      <aside style="display:flex;flex-direction:column;gap:14px;">
        <section class="card-well">
          <div class="card-head">
            <h2 class="card-title">Версии (ГОСТ 2.051)</h2>
            <span class="micro-tag">${doc.versions.length} ШТ.</span>
          </div>
          <div style="display:flex;flex-direction:column;gap:8px;">
            ${[...doc.versions].reverse().map((v) => `
              <div class="ver-card ${v.id === verDetail.id ? 'is-selected' : ''}" data-switch-ver="${v.id}">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;gap:6px;">
                  <span class="mono" style="font-weight:700;">v${v.version_num} (Изм. ${v.revision_num}) ${v.id === doc.current_version_id ? '★' : ''}</span>
                  <span class="badge ${v.status === 'approved' ? 'badge-ok' : 'badge-info'}">${esc(VER_STATUS_LABELS[v.status] || v.status)}</span>
                </div>
                <div class="mono muted" style="font-size:11px;margin-bottom:7px;">
                  ${v.page_count ? `Стр.: ${v.page_count} · ` : ''}${v.pdf_sha256 ? `SHA256: ${v.pdf_sha256.slice(0, 10)}…` : 'Не собран'}
                </div>
                <div class="actions-row" onclick="event.stopPropagation()">
                  ${v.docx_path ? `<a class="btn btn-sm btn-ghost" href="/api/docs/versions/${v.id}/download/docx">DOCX</a>` : ''}
                  ${v.pdf_path ? `<a class="btn btn-sm btn-pine" href="/api/docs/versions/${v.id}/download/pdf">PDF</a>` : ''}
                  ${doc.versions.length > 1 ? `<button type="button" class="btn btn-sm btn-danger btn-sym" data-del-ver="${v.id}" title="Удалить версию в корзину">${ICONS.DEL}</button>` : ''}
                </div>
              </div>`).join('')}
          </div>
        </section>

        <section class="card-well">
          <div class="card-head"><h2 class="card-title">Реквизиты и шаблон</h2></div>
          <form id="frmDocMeta" style="display:flex;flex-direction:column;gap:9px;">
            <div class="field"><label>Шифр (обозначение)</label><input class="input mono" name="designation" value="${esc(doc.designation)}" /></div>
            <div class="field"><label>Код KKS документа</label><input class="input mono" name="document_kks" value="${esc(doc.document_kks)}" /></div>
            <div class="field"><label>Инвентарный №</label><input class="input mono" name="inv_num" value="${esc(doc.inv_num || '')}" /></div>
            <div class="field"><label>Наименование (РУС)</label><input class="input" name="title_rus" value="${esc(doc.title_rus)}" /></div>
            <div class="field"><label>Шаблон документа</label>
              <select class="select" name="master_title_override">
                <option value="">По задаче / проекту (${esc(eff.master_title_source === 'document' ? 'переопределён' : (eff.master_title || 'не задан'))})</option>
                ${state.templates.masters.map((m) => `<option value="${esc(m)}" ${doc.master_title_override === m ? 'selected' : ''}>${esc(m)}</option>`).join('')}
              </select>
            </div>
            <div class="field"><label>Язык</label>
              <select class="select" name="language_override">
                <option value="">По задаче / проекту (${esc(eff.language_source === 'document' ? 'переопределён' : (eff.language || 'не задан'))})</option>
                ${state.templates.languages.map((l) => `<option value="${esc(l)}" ${doc.language_override === l ? 'selected' : ''}>${esc(l)}</option>`).join('')}
              </select>
            </div>
            <div class="field"><label>Выпускающая организация</label>
              <select class="select" name="issuing_org_override_id">
                <option value="">По задаче / проекту</option>
                ${issuers.map((o) => `<option value="${o.id}" ${String(doc.issuing_org_override_id) === String(o.id) ? 'selected' : ''}>${esc(o.short_name_rus || o.full_name_rus)}</option>`).join('')}
              </select>
            </div>
            <div class="field"><label>Системы на титульнике (РУС, опц.)</label><input class="input" name="system_display_override_rus" value="${esc(doc.system_display_override_rus || '')}" placeholder="Автоупрощение при ≥3 системах" /></div>
            <div class="field"><label>Systems on title (ENG, opt.)</label><input class="input" name="system_display_override_eng" value="${esc(doc.system_display_override_eng || '')}" placeholder="Auto-simplified for ≥3 systems" /></div>

            <div class="glass-subpanel" style="padding:10px 11px;display:flex;flex-direction:column;gap:8px;margin-top:4px;">
              <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;">
                <span class="micro-tag">ДАТЫ ПОДПИСАНИЯ (v${verDetail.version_num})</span>
                ${!isReadonly ? `
                  <div class="actions-row">
                    <button type="button" class="btn btn-sm btn-ghost" id="btnDatesToday" style="padding:3px 7px;font-size:11px;" title="Подставить сегодняшнюю дату всем">Сегодня всем</button>
                    <button type="button" class="btn btn-sm btn-ghost" id="btnDatesClear" style="padding:3px 7px;font-size:11px;" title="Очистить даты">Очистить</button>
                  </div>` : ''}
              </div>
              <div class="form-grid" style="gap:7px;">
                <div class="field">
                  <label>Разработал <span class="mono muted" data-date-preview="design_date">${esc(fmtShortStampDate(toIsoDate(sDates.design_date)))}</span></label>
                  <input class="input mono" type="date" name="design_date" value="${esc(toIsoDate(sDates.design_date))}" ${isReadonly ? 'disabled' : ''} />
                </div>
                <div class="field">
                  <label>Проверил / Н.контр. <span class="mono muted" data-date-preview="inspection_date">${esc(fmtShortStampDate(toIsoDate(sDates.inspection_date)))}</span></label>
                  <input class="input mono" type="date" name="inspection_date" value="${esc(toIsoDate(sDates.inspection_date))}" ${isReadonly ? 'disabled' : ''} />
                </div>
                <div class="field">
                  <label>Утвердил <span class="mono muted" data-date-preview="approve_date">${esc(fmtShortStampDate(toIsoDate(sDates.approve_date)))}</span></label>
                  <input class="input mono" type="date" name="approve_date" value="${esc(toIsoDate(sDates.approve_date))}" ${isReadonly ? 'disabled' : ''} />
                </div>
                <div class="field">
                  <label>Регистрация / Инв. <span class="mono muted" data-date-preview="registration_date">${esc(fmtShortStampDate(toIsoDate(sDates.registration_date)))}</span></label>
                  <input class="input mono" type="date" name="registration_date" value="${esc(toIsoDate(sDates.registration_date))}" ${isReadonly ? 'disabled' : ''} />
                </div>
              </div>
              <div class="muted" style="font-size:11px;">В штамп Word подставляется в формате <span class="mono">ДД.ММ.ГГ</span> (например, <span class="mono">24.12.26</span>).</div>
            </div>

            <button type="submit" class="btn btn-sm btn-pine">Сохранить реквизиты</button>
          </form>
        </section>

        <section class="card-well">
          <div class="card-head">
            <h2 class="card-title">Оборудование (${doc.equipment.length})</h2>
            <button type="button" class="btn btn-sm btn-pine btn-sym" id="btnSpreadEq" title="Распространить документ на другие изделия">${ICONS.ADD}</button>
          </div>
          ${eqGroups.size ? `
            <div style="display:flex;flex-direction:column;gap:8px;">
              ${Array.from(eqGroups.values()).map((grp) => `
                <div class="eq-group-card">
                  <div class="eq-group-head" data-open-eq-card="${grp.equipment_id || ''}">
                    <span>${esc(grp.name_rus)}</span>
                    <span class="badge badge-info">${grp.kks_items.length}</span>
                  </div>
                  ${(grp.kd_designation || grp.model) ? `<div class="mono muted" style="font-size:11.5px;">${esc([grp.kd_designation, grp.brand, grp.model].filter(Boolean).join(' · '))}</div>` : ''}
                  <div class="eq-kks-chips">
                    ${grp.kks_items.map((kks) => `<span class="badge mono" style="cursor:pointer;" data-open-eq-card="${grp.equipment_id || ''}">${esc(kks)}</span>`).join('')}
                  </div>
                </div>`).join('')}
            </div>` : `<div class="muted" style="font-size:12.5px;">Оборудование не привязано</div>`}
        </section>
      </aside>
    </div>`;

  mountGliders(root);

  const syncHeaderIndicators = () => {
    const db = $('#dirtyBadge', root);
    const rv = $('#btnRevertDraft', root);
    const pdfBtn = $('#tabPdfBtn', root);
    if (db) db.hidden = !editorState.isDirty;
    if (rv) rv.hidden = !editorState.isDirty;
    if (pdfBtn) {
      if (editorState.pdfInvalidated) pdfBtn.textContent = 'PDF (недоступен)';
      else if (verDetail.pdf_path) pdfBtn.textContent = `PDF (${verDetail.page_count || '?'} с.)`;
      else pdfBtn.textContent = 'PDF';
    }
  };

  const markDirty = () => {
    editorState.isDirty = true;
    editorState.pdfInvalidated = true;
    syncHeaderIndicators();
  };

  const saveDraftToServer = async () => {
    if (isReadonly) return;
    if (editorState.jsonSyntaxError) {
      toast(`Нельзя сохранить: синтаксическая ошибка JSON (${editorState.jsonSyntaxError})`, 'err');
      return;
    }
    try {
      const statusSel = $('#verStatusSel', root);
      const nextStatus = statusSel ? statusSel.value : editorState.status;
      await api.updateDocVersion(docId, verDetail.id, {
        user_content_json: editorState.draftJson,
        status: nextStatus,
      });
      editorState.isDirty = false;
      clearDirtyGuard();
      toast('Контент версии сохранён (требуется перегенерация PDF)');
      viewDocumentDetail(root, docId, currentTab, verDetail.id);
    } catch (err) {
      toast(err.message, 'err');
    }
  };

  const refreshDraftPreviewFromServer = async () => {
    if (editorState.jsonSyntaxError) {
      editorState.previewRes = {
        valid: false,
        errors: [{ path: 'JSON', code: 'SYNTAX_ERROR', message: editorState.jsonSyntaxError, received: '', line: 1, hint: 'Исправьте синтаксис JSON на вкладке исходника.' }],
        preview: null,
      };
      return;
    }
    try {
      editorState.previewRes = await api.previewDraft(docId, editorState.draftJson, verDetail.id);
    } catch (err) {
      editorState.previewRes = {
        valid: false,
        errors: [{ path: 'root', code: 'API_ERROR', message: err.message, received: '', line: null, hint: '' }],
        preview: null,
      };
    }
  };

  const disposeMonaco = () => {
    if (monacoHandle) {
      monacoHandle.dispose();
      monacoHandle = null;
    }
  };

  const jumpToJsonLine = async (lineNum) => {
    const jsonBtn = $('[data-dtab="json"]', root);
    activateTrackButton($('#docViewTabs', root), jsonBtn);
    await renderDocTab('json');
    monacoHandle?.revealLine(lineNum);
  };

  const renderDocTab = async (tab) => {
    disposeMonaco();
    currentTab = tab;
    const tabBox = $('#docTabContent', root);
    syncHeaderIndicators();

    if (tab === 'preview') {
      if (editorState.isDirty) {
        tabBox.innerHTML = `<div class="empty-state">Обновление предпросмотра...</div>`;
        await refreshDraftPreviewFromServer();
      }

      if (editorState.previewRes?.valid && editorState.previewRes.preview) {
        renderInteractivePreview(tabBox, {
          previewData: editorState.previewRes.preview,
          draftJson: editorState.draftJson,
          readOnly: isReadonly,
          async onMutate(shouldRerender) {
            editorState.rawText = JSON.stringify(editorState.draftJson, null, 2);
            editorState.jsonSyntaxError = null;
            markDirty();
            if (shouldRerender) {
              await refreshDraftPreviewFromServer();
              await renderDocTab('preview');
            }
          },
        });
      } else {
        const errs = editorState.previewRes?.errors || [];
        tabBox.innerHTML = `
          <div class="kpi-box err" style="margin-bottom:14px;">
            <div style="font:700 15px/1.2 var(--font-display);color:var(--ink-heading);margin-bottom:4px;">
              Предпросмотр недоступен: найдены ошибки в структуре JSON (${errs.length})
            </div>
            <div class="muted" style="font-size:12.5px;">Исправьте указанные строки в Monaco Editor на вкладке «JSON (исходник)».</div>
          </div>
          <div style="display:flex;flex-direction:column;gap:8px;">
            ${errs.map((err) => `
              <div class="lint-item is-err">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:4px;">
                  <div class="actions-row">
                    <span class="badge badge-err mono">${esc(err.path)}</span>
                    ${err.line ? `<span class="badge mono">Строка ${err.line}</span>` : ''}
                  </div>
                  <button type="button" class="btn btn-sm btn-pine" data-jump-line="${err.line || 1}">Открыть в JSON →</button>
                </div>
                <div style="font-size:13px;color:var(--ink-heading);font-weight:600;">${esc(err.message)}</div>
                ${err.hint ? `<div style="font-size:12px;color:var(--viz-4);margin-top:4px;">${esc(err.hint)}</div>` : ''}
              </div>`).join('')}
          </div>`;
        $$('[data-jump-line]', tabBox).forEach((b) =>
          b.addEventListener('click', () => jumpToJsonLine(Number(b.dataset.jumpLine)))
        );
      }
    } else if (tab === 'pdf') {
      if (editorState.pdfInvalidated) {
        tabBox.innerHTML = `
          <div class="empty-state">
            <p style="margin-bottom:12px;">
              Документ был изменён (в Предпросмотре, JSON или реквизитах) — ранее сгенерированный PDF недоступен до повторной сборки.
            </p>
            <div class="actions-row" style="justify-content:center;">
              ${editorState.isDirty ? `<button type="button" class="btn btn-primary" id="btnSaveFromPdf">Сохранить правки</button>` : ''}
              <button type="button" class="btn btn-ember" id="btnGenFromPdfTab">▶ Перегенерировать DOCX и PDF</button>
            </div>
          </div>`;
        $('#btnSaveFromPdf', tabBox)?.addEventListener('click', saveDraftToServer);
      } else if (verDetail.pdf_path) {
        const h = encodeURIComponent(verDetail.pdf_sha256 || Date.now());
        tabBox.innerHTML = `<iframe class="pdf-frame" src="/api/docs/versions/${verDetail.id}/view/pdf?h=${h}" title="PDF предпросмотр"></iframe>`;
      } else {
        tabBox.innerHTML = `
          <div class="empty-state">
            <p style="margin-bottom:12px;">PDF для версии <strong>v${verDetail.version_num}</strong> ещё не сгенерирован.</p>
            <button type="button" class="btn btn-ember" id="btnGenFromPdfTab">▶ Сгенерировать DOCX и PDF</button>
          </div>`;
      }
      $('#btnGenFromPdfTab', tabBox)?.addEventListener('click', () => $('#btnGenOne', root).click());
    } else {
      tabBox.innerHTML = `
        <div class="toolbar" style="margin-bottom:10px;">
          <div class="actions-row">
            <button type="button" class="btn btn-sm btn-ghost" id="btnMonFind" title="Поиск (Ctrl+F)">Поиск</button>
            <button type="button" class="btn btn-sm btn-ghost" id="btnMonReplace" title="Замена (Ctrl+H)">Замена</button>
            <button type="button" class="btn btn-sm btn-ghost" id="btnFormatJson">Выровнять JSON</button>
            ${!isReadonly ? `<label class="btn btn-sm btn-ghost" style="cursor:pointer;">Импорт .json<input type="file" id="docJsonUpload" accept=".json" hidden /></label>` : ''}
          </div>
          <span class="mono muted" id="monSyntaxState" style="font-size:11.5px;">Колёсико мыши — колоночное выделение</span>
        </div>
        <div class="monaco-host" id="monacoHost"></div>`;

      monacoHandle = await mountMonacoJsonEditor($('#monacoHost', tabBox), {
        initialValue: editorState.rawText,
        readOnly: isReadonly,
        onSaveShortcut: saveDraftToServer,
        onChange(val) {
          editorState.rawText = val;
          const lbl = $('#monSyntaxState', tabBox);
          try {
            editorState.draftJson = JSON.parse(val);
            editorState.jsonSyntaxError = null;
            if (lbl) { lbl.textContent = '✓ Валидный JSON'; lbl.style.color = 'var(--brand-signal)'; }
          } catch (e) {
            editorState.jsonSyntaxError = e.message;
            if (lbl) { lbl.textContent = `Ошибка JSON: ${e.message}`; lbl.style.color = 'var(--brand-ember-text)'; }
          }
          markDirty();
        },
      });

      if (editorState.previewRes?.errors?.length) {
        monacoHandle.setValidationErrors(editorState.previewRes.errors);
      }

      $('#btnMonFind', tabBox).addEventListener('click', () => monacoHandle?.openFind());
      $('#btnMonReplace', tabBox).addEventListener('click', () => monacoHandle?.openReplace());
      $('#btnFormatJson', tabBox).addEventListener('click', () => {
        try {
          editorState.draftJson = monacoHandle.format();
          editorState.rawText = monacoHandle.getValue();
          editorState.jsonSyntaxError = null;
          toast('JSON отформатирован');
        } catch (e) { toast(`Синтаксическая ошибка: ${e.message}`, 'err'); }
      });
      $('#docJsonUpload', tabBox)?.addEventListener('change', async (e) => {
        const f = e.target.files?.[0];
        if (!f) return;
        try {
          const parsed = JSON.parse(await f.text());
          editorState.draftJson = parsed;
          editorState.rawText = JSON.stringify(parsed, null, 2);
          editorState.jsonSyntaxError = null;
          monacoHandle?.setValue(editorState.rawText);
          markDirty();
          toast(`Загружен ${f.name} — нажмите «Сохранить»`);
        } catch { toast('Невалидный JSON', 'err'); }
      });
    }
  };

  // Global Ctrl+S while on this view
  const onKeyDown = (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
      if (!document.body.contains(root) || !$('#docSaveBar', root)) {
        document.removeEventListener('keydown', onKeyDown);
        return;
      }
      e.preventDefault();
      saveDraftToServer();
    }
  };
  document.addEventListener('keydown', onKeyDown);

  $('#btnSaveDraft', root)?.addEventListener('click', saveDraftToServer);
  $('#btnRevertDraft', root)?.addEventListener('click', () => {
    if (!confirm('Отменить все несохранённые правки?')) return;
    clearDirtyGuard();
    viewDocumentDetail(root, docId, currentTab, verDetail.id);
  });
  $('#verStatusSel', root)?.addEventListener('change', (e) => {
    editorState.status = e.target.value;
    markDirty();
  });

  $$('[data-dtab]', root).forEach((b) => b.addEventListener('click', () => {
    activateTrackButton($('#docViewTabs', root), b);
    renderDocTab(b.dataset.dtab);
  }));
  $$('[data-switch-ver]', root).forEach((card) => card.addEventListener('click', () => {
    if (editorState.isDirty && !confirm('Есть несохранённые правки. Переключить версию без сохранения?')) return;
    clearDirtyGuard();
    viewDocumentDetail(root, docId, currentTab, Number(card.dataset.switchVer));
  }));
  $$('[data-del-ver]', root).forEach((btn) => btn.addEventListener('click', async () => {
    const vid = Number(btn.dataset.delVer);
    if (!confirm('Переместить эту версию документа в корзину?')) return;
    try {
      const res = await api.deleteDocVersion(docId, vid);
      await refreshTrashBadge();
      clearDirtyGuard();
      toast('Версия перемещена в корзину');
      viewDocumentDetail(root, docId, currentTab, res.current_version_id);
    } catch (err) { toast(err.message, 'err'); }
  }));
  $$('[data-open-eq-card]', root).forEach((el) => el.addEventListener('click', () => {
    const eqId = Number(el.dataset.openEqCard);
    if (eqId) showEquipmentDetailModal(eqId, () => viewDocumentDetail(root, docId, currentTab, verDetail.id));
  }));

  $('#btnSpreadEq', root)?.addEventListener('click', async () => {
    try {
      const data = await api.getSpreadCandidates(docId);
      const allItems = data.items || [];
      const selectedSet = new Set(data.linked_pe_ids || []);
      let sprQuery = '';
      let sprSort = 'selected_first';

      openModal({
        eyebrow: `РАСПРОСТРАНЕНИЕ ДОКУМЕНТА #${docId}`,
        title: 'Выбрать изделия проекта для документа',
        html: `
          <form id="frmSpreadEq" style="display:flex;flex-direction:column;gap:10px;">
            <div style="display:grid;grid-template-columns:minmax(0,1fr) 210px;gap:8px;">
              <input class="input" id="sprSearchInp" type="search" placeholder="Поиск по KKS, названию, обозначению, системе..." />
              <select class="select" id="sprSortSel" aria-label="Сортировка">
                <option value="selected_first">Сначала выбранные</option>
                <option value="kks_asc">По KKS (А → Я)</option>
                <option value="kks_desc">По KKS (Я → А)</option>
                <option value="name_asc">По наименованию (А → Я)</option>
                <option value="kd_asc">По обозначению КД</option>
                <option value="sys_asc">По системе (А → Я)</option>
              </select>
            </div>
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
              <div class="actions-row">
                <span class="badge badge-ok" id="sprSelBadge">Выбрано: ${selectedSet.size} из ${allItems.length}</span>
                <span class="mono muted" id="sprShownLbl" style="font-size:11.5px;"></span>
              </div>
              <div class="actions-row">
                <button type="button" class="btn btn-sm btn-ghost" id="btnSprSelectAll">Выделить все</button>
                <button type="button" class="btn btn-sm btn-ghost" id="btnSprClearAll">Снять всё выделение</button>
              </div>
            </div>
            <div id="sprListHost" style="max-height:340px;overflow-y:auto;display:flex;flex-direction:column;gap:6px;padding-right:2px;"></div>
            <div class="modal-foot" style="margin-top:6px;">
              <button type="button" class="btn btn-ghost" id="cSpr">Отмена</button>
              <button type="submit" class="btn btn-primary">Сохранить (<span id="sprSaveCnt">${selectedSet.size}</span>)</button>
            </div>
          </form>`,
        onMount(m) {
          const getVisibleItems = () => {
            const needle = sprQuery.trim().toLowerCase();
            let list = needle
              ? allItems.filter((it) =>
                  `${it.kks_code} ${it.equipment_name_rus} ${it.kd_designation} ${it.brand} ${it.model} ${it.system_code} ${it.system_name_rus}`
                    .toLowerCase()
                    .includes(needle)
                )
              : [...allItems];

            const cmp = (a, b) => String(a || '').localeCompare(String(b || ''), 'ru', { numeric: true, sensitivity: 'base' });
            list.sort((a, b) => {
              if (sprSort === 'selected_first') {
                const sa = selectedSet.has(a.project_equipment_id) ? 0 : 1;
                const sb = selectedSet.has(b.project_equipment_id) ? 0 : 1;
                if (sa !== sb) return sa - sb;
                return cmp(a.kks_code, b.kks_code);
              }
              if (sprSort === 'kks_desc') return cmp(b.kks_code, a.kks_code);
              if (sprSort === 'name_asc') return cmp(a.equipment_name_rus, b.equipment_name_rus) || cmp(a.kks_code, b.kks_code);
              if (sprSort === 'kd_asc') return cmp(a.kd_designation, b.kd_designation) || cmp(a.kks_code, b.kks_code);
              if (sprSort === 'sys_asc') return cmp(a.system_code || 'яяя', b.system_code || 'яяя') || cmp(a.kks_code, b.kks_code);
              return cmp(a.kks_code, b.kks_code);
            });
            return list;
          };

          const updateCounters = (visibleCount) => {
            $('#sprSelBadge', m).textContent = `Выбрано: ${selectedSet.size} из ${allItems.length}`;
            $('#sprSaveCnt', m).textContent = String(selectedSet.size);
            const shownLbl = $('#sprShownLbl', m);
            shownLbl.textContent = sprQuery.trim() ? `Показано: ${visibleCount}` : '';
            const btnAll = $('#btnSprSelectAll', m);
            btnAll.textContent = sprQuery.trim() ? `Выделить найденные (${visibleCount})` : 'Выделить все';
          };

          const renderList = () => {
            const visible = getVisibleItems();
            updateCounters(visible.length);
            const host = $('#sprListHost', m);
            if (!visible.length) {
              host.innerHTML = `<div class="empty-state" style="padding:20px;">По запросу ничего не найдено.</div>`;
              return;
            }
            host.innerHTML = visible.map((it) => {
              const checked = selectedSet.has(it.project_equipment_id);
              const metaSub = [it.kd_designation, it.model].filter(Boolean).join(' · ');
              return `
                <label class="glass-subpanel" style="display:flex;align-items:center;justify-content:space-between;gap:10px;padding:8px 10px;cursor:pointer;${checked ? 'border-color:var(--sem-ok-border);background:var(--sem-ok-bg);' : ''}">
                  <span style="display:flex;align-items:center;gap:9px;min-width:0;">
                    <input type="checkbox" class="spr-chk" value="${it.project_equipment_id}" ${checked ? 'checked' : ''} style="flex-shrink:0;" />
                    <span class="mono" style="color:var(--brand-ember-text);font-weight:600;white-space:nowrap;">${esc(it.kks_code || `#${it.project_equipment_id}`)}</span>
                    <span style="min-width:0;overflow:hidden;text-overflow:ellipsis;">
                      <span style="color:var(--ink-heading);">${esc(it.equipment_name_rus)}</span>
                      ${metaSub ? `<span class="mono muted" style="font-size:11px;margin-left:6px;">${esc(metaSub)}</span>` : ''}
                    </span>
                  </span>
                  <span class="mono muted" style="font-size:11.5px;white-space:nowrap;flex-shrink:0;">${esc(it.system_code || 'Корень')}</span>
                </label>`;
            }).join('');

            $$('.spr-chk', host).forEach((cb) => cb.addEventListener('change', () => {
              const id = Number(cb.value);
              if (cb.checked) selectedSet.add(id); else selectedSet.delete(id);
              const row = cb.closest('label');
              if (row) {
                row.style.borderColor = cb.checked ? 'var(--sem-ok-border)' : '';
                row.style.background = cb.checked ? 'var(--sem-ok-bg)' : '';
              }
              updateCounters(visible.length);
            }));
          };

          $('#sprSearchInp', m).addEventListener('input', (e) => { sprQuery = e.target.value; renderList(); });
          $('#sprSortSel', m).addEventListener('change', (e) => { sprSort = e.target.value; renderList(); });
          $('#btnSprSelectAll', m).addEventListener('click', () => {
            getVisibleItems().forEach((it) => selectedSet.add(it.project_equipment_id));
            renderList();
          });
          $('#btnSprClearAll', m).addEventListener('click', () => {
            selectedSet.clear();
            renderList();
          });
          $('#cSpr', m).addEventListener('click', closeModal);
          $('#frmSpreadEq', m).addEventListener('submit', async (e) => {
            e.preventDefault();
            try {
              const res = await api.spreadDocEquipment(docId, Array.from(selectedSet));
              closeModal();
              toast(`Привязано позиций: ${res.attached_count}`);
              viewDocumentDetail(root, docId, currentTab, verDetail.id);
            } catch (err) { toast(err.message, 'err'); }
          });

          renderList();
          setTimeout(() => $('#sprSearchInp', m)?.focus(), 30);
        },
      });
    } catch (err) { toast(err.message, 'err'); }
  });

  $('#btnLintDoc', root).addEventListener('click', () => showDocumentLintModal(docId, verDetail.id));
  $('#btnNewVer', root).addEventListener('click', async () => {
    try { const v = await api.createDocVersion(docId); clearDirtyGuard(); toast(`Создана версия v${v.version_num}`); viewDocumentDetail(root, docId, currentTab, v.id); }
    catch (err) { toast(err.message, 'err'); }
  });
  $('#btnGenOne', root).addEventListener('click', async () => {
    if (editorState.isDirty) {
      if (confirm('Есть несохранённые правки. Сохранить их перед генерацией?')) {
        await saveDraftToServer();
        return;
      }
    }
    openGenerateModal({
      eyebrow: `ГЕНЕРАЦИЯ ДОКУМЕНТА #${docId}`,
      title: `Сгенерировать ${doc.designation || `документ #${docId}`}`,
      templates: state.templates,
      issuers,
      defaultZip: false,
      missingFields: eff.missing_fields || [],
      async onSubmit(opts) {
        const res = await api.generateDocs({ document_ids: [docId], ...opts });
        toast(`Генерация запущена: JOB #${res.job_id}`);
        openQueueDrawer(res.job_id);
      },
    });
  });
  const syncDatePreviews = () => {
    ['design_date', 'inspection_date', 'approve_date', 'registration_date'].forEach((k) => {
      const inp = $(`#frmDocMeta input[name="${k}"]`, root);
      const pv = $(`[data-date-preview="${k}"]`, root);
      if (inp && pv) pv.textContent = fmtShortStampDate(inp.value);
    });
  };
  ['design_date', 'inspection_date', 'approve_date', 'registration_date'].forEach((k) => {
    $(`#frmDocMeta input[name="${k}"]`, root)?.addEventListener('change', syncDatePreviews);
  });
  $('#btnDatesToday', root)?.addEventListener('click', () => {
    const now = new Date();
    const todayIso = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
    ['design_date', 'inspection_date', 'approve_date', 'registration_date'].forEach((k) => {
      const inp = $(`#frmDocMeta input[name="${k}"]`, root);
      if (inp) inp.value = todayIso;
    });
    syncDatePreviews();
  });
  $('#btnDatesClear', root)?.addEventListener('click', () => {
    ['design_date', 'inspection_date', 'approve_date', 'registration_date'].forEach((k) => {
      const inp = $(`#frmDocMeta input[name="${k}"]`, root);
      if (inp) inp.value = '';
    });
    syncDatePreviews();
  });

  $('#frmDocMeta', root).addEventListener('submit', async (e) => {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.target).entries());
    const signingDates = {
      design_date: body.design_date || '',
      inspection_date: body.inspection_date || '',
      approve_date: body.approve_date || '',
      registration_date: body.registration_date || '',
    };
    delete body.design_date;
    delete body.inspection_date;
    delete body.approve_date;
    delete body.registration_date;

    body.master_title_override = body.master_title_override || null;
    body.language_override = body.language_override || null;
    body.issuing_org_override_id = body.issuing_org_override_id ? Number(body.issuing_org_override_id) : null;
    body.system_display_override_rus = body.system_display_override_rus || null;
    body.system_display_override_eng = body.system_display_override_eng || null;
    if (!isReadonly) {
      body.signing_dates = signingDates;
      body.version_id = verDetail.id;
    }
    try { await api.updateDoc(docId, body); clearDirtyGuard(); toast('Реквизиты и даты обновлены'); viewDocumentDetail(root, docId, currentTab, verDetail.id); }
    catch (err) { toast(err.message, 'err'); }
  });
  $('#btnDelDoc', root).addEventListener('click', async () => {
    if (!confirm('Переместить документ в корзину (30 дней)?')) return;
    try { await api.deleteDoc(docId); await refreshTrashBadge(); clearDirtyGuard(); toast('Документ перемещён в корзину'); location.hash = '#documents'; }
    catch (err) { toast(err.message, 'err'); }
  });
  $('#btnNbPrompt', root)?.addEventListener('click', async () => {
    try {
      const res = await api.getNotebookPrompt(docId);
      openModal({
        eyebrow: `NOTEBOOKLM · ${res.designation || `#${docId}`}`,
        title: 'Промпт и каркас JSON',
        html: `<textarea class="textarea json-editor" id="nbPromptArea" readonly style="min-height:360px;">${esc(res.prompt_text)}</textarea><div class="modal-foot"><button type="button" class="btn btn-ghost" id="cNb">Закрыть</button><button type="button" class="btn btn-primary" id="btnCopyNb">Копировать</button></div>`,
        onMount(m) {
          $('#cNb', m).addEventListener('click', closeModal);
          $('#btnCopyNb', m).addEventListener('click', async () => { await navigator.clipboard.writeText($('#nbPromptArea', m).value); toast('Скопировано'); });
        },
      });
    } catch (err) { toast(err.message, 'err'); }
  });
  $('#btnRefreshVrk', root)?.addEventListener('click', async () => {
    try { const res = await api.refreshVrk(docId, {}); clearDirtyGuard(); toast(`ВРК обновлён (строк: ${res.rows_count})`); viewDocumentDetail(root, docId, currentTab, res.version_id); }
    catch (err) { toast(err.message, 'err'); }
  });
  $('#btnRefreshVe', root)?.addEventListener('click', async () => {
    try { const res = await api.refreshVe(docId, {}); clearDirtyGuard(); toast(`ВЭ обновлена (строк: ${res.rows_count})`); viewDocumentDetail(root, docId, currentTab, res.version_id); }
    catch (err) { toast(err.message, 'err'); }
  });

  await renderDocTab(currentTab);
  if (currentTab === 'json' && initialLine && monacoHandle) {
    monacoHandle.revealLine(initialLine);
  }
}
