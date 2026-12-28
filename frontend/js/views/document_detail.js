import { $, $$, esc, ICONS } from '../core/utils.js';
import { state, VER_STATUS_LABELS, getIssuers, setDirtyGuard, clearDirtyGuard } from '../core/state.js';
import { api } from '../core/api/index.js';
import { refreshTrashBadge } from '../core/bootstrap.js';
import { deepClone } from '../core/json_path_ops.js';
import { toast } from '../components/toast.js';
import { openModal, closeModal } from '../components/modal.js';
import { mountGliders, activateTrackButton } from '../components/seg_glider.js';
import { openGenerateModal } from '../components/generate_modal.js';
import { openQueueDrawer } from '../components/queue_drawer.js';
import { renderDriftBadge, openDriftDiffModal } from '../components/ssot_modals.js';
import { renderDocMetaSidebar } from '../components/doc_meta_sidebar.js';
import { renderDocEditorTab } from '../components/doc_editor_tabs.js';
import { showDocumentLintModal } from '../quality_views.js';

export async function viewDocumentDetail(root, docId, initialTab = 'preview', selectedVerId = null, initialLine = null) {
  clearDirtyGuard();
  let currentTab = initialTab;
  let monacoHandle = null;

  const doc = await api.getDoc(docId);
  const targetVerId = selectedVerId || doc.current_version_id || doc.versions[doc.versions.length - 1]?.id;
  const [verDetail, initialPreviewRes, resolutionReport, driftDiff, overrides] = await Promise.all([
    api.getDocVersion(docId, targetVerId),
    api.previewReadable(docId, targetVerId).catch((err) => ({
      valid: false,
      errors: [{ path: 'root', code: 'API_ERROR', message: err.message, received: '', line: null, hint: '' }],
      preview: null,
    })),
    api.getResolutionReport(docId, targetVerId).catch(() => null),
    api.getDriftDiff(docId, targetVerId).catch(() => null),
    api.listVersionOverrides(docId, targetVerId).catch(() => []),
  ]);

  const isCurrent = verDetail.id === doc.current_version_id;
  const isReadonly = verDetail.status === 'approved' || !isCurrent;
  const issuers = getIssuers();
  const eff = doc.effective_settings || { missing_fields: [] };
  const driftStatus = driftDiff?.drift_status || verDetail.drift_status || 'synced';
  const isImmutable = Boolean(driftDiff?.is_immutable ?? (verDetail.status === 'approved'));
  const showSsotBanner = driftStatus !== 'synced' || Boolean(resolutionReport?.blocked_overrides?.length);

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
      <div class="kpi-box warn" style="margin-bottom:12px;font-size:13px;">
        Не заданы обязательные параметры оформления: <strong class="mono">${esc(eff.missing_fields.join(', '))}</strong>. Выберите шаблон и язык справа в блоке «Реквизиты» или в проекте/задаче.
      </div>` : ''}

    ${showSsotBanner ? `
      <div class="kpi-box ${driftStatus === 'drifted' ? 'err' : 'warn'}" style="margin-bottom:14px;display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;font-size:13px;">
        <div class="actions-row">
          ${renderDriftBadge(driftStatus, isImmutable)}
          <span>
            ${driftStatus !== 'synced'
              ? `Обновлены эталонные данные (${driftDiff?.items?.length || 0} изм.)${isImmutable ? ' — утверждённая версия защищена ГОСТ 2.051.' : '.'}`
              : `В JSON проигнорированы правки базового эталона: ${esc((resolutionReport?.blocked_overrides || []).join(', '))}`}
          </span>
        </div>
        <div class="actions-row">
          <button type="button" class="btn btn-sm btn-ghost" id="btnBannerDiff">Что изменилось</button>
          ${isImmutable && driftStatus !== 'synced'
            ? `<button type="button" class="btn btn-sm btn-pine" id="btnBannerNewVer">${ICONS.ADD} Создать v${verDetail.version_num + 1} (Черновик)</button>` : ''}
        </div>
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

      <aside id="docMetaSidebar" style="display:flex;flex-direction:column;gap:14px;"></aside>
    </div>`;

  mountGliders(root);

  const reloadView = (nextVerId = verDetail.id) => viewDocumentDetail(root, docId, currentTab, nextVerId);

  const createNewVersion = async () => {
    try {
      const v = await api.createDocVersion(docId);
      clearDirtyGuard();
      toast(`Создана версия v${v.version_num}`);
      reloadView(v.id);
    } catch (err) { toast(err.message, 'err'); }
  };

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
      reloadView(verDetail.id);
    } catch (err) { toast(err.message, 'err'); }
  };

  const triggerGenerate = async () => {
    if (editorState.isDirty && confirm('Есть несохранённые правки. Сохранить их перед генерацией?')) {
      await saveDraftToServer();
      return;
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

  const renderDocTab = async (tab) => {
    if (monacoHandle) { monacoHandle.dispose(); monacoHandle = null; }
    currentTab = tab;
    syncHeaderIndicators();
    monacoHandle = await renderDocEditorTab($('#docTabContent', root), {
      tab,
      verDetail,
      editorState,
      isReadonly,
      onMarkDirty: markDirty,
      onRefreshPreview: refreshDraftPreviewFromServer,
      onSaveDraft: saveDraftToServer,
      onTriggerGenerate: triggerGenerate,
      async onJumpToLine(lineNum) {
        activateTrackButton($('#docViewTabs', root), $('[data-dtab="json"]', root));
        await renderDocTab('json');
        monacoHandle?.revealLine(lineNum);
      },
    });
  };

  renderDocMetaSidebar($('#docMetaSidebar', root), {
    doc,
    verDetail,
    eff,
    issuers,
    isReadonly,
    resolutionReport,
    driftDiff,
    overrides,
    isDirtyFn: () => editorState.isDirty,
    onReload: reloadView,
    onCreateVersion: createNewVersion,
    onTriggerGenerate: triggerGenerate,
  });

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

  $('#btnBannerDiff', root)?.addEventListener('click', () => openDriftDiffModal({
    docId,
    versionId: verDetail.id,
    designation: doc.designation,
    onCreateVersion: createNewVersion,
    onRebuild: triggerGenerate,
  }));
  $('#btnBannerNewVer', root)?.addEventListener('click', createNewVersion);
  $('#btnSaveDraft', root)?.addEventListener('click', saveDraftToServer);
  $('#btnRevertDraft', root)?.addEventListener('click', () => {
    if (!confirm('Отменить все несохранённые правки?')) return;
    clearDirtyGuard();
    reloadView(verDetail.id);
  });
  $('#verStatusSel', root)?.addEventListener('change', (e) => { editorState.status = e.target.value; markDirty(); });
  $$('[data-dtab]', root).forEach((b) => b.addEventListener('click', () => {
    activateTrackButton($('#docViewTabs', root), b);
    renderDocTab(b.dataset.dtab);
  }));
  $('#btnLintDoc', root).addEventListener('click', () => showDocumentLintModal(docId, verDetail.id));
  $('#btnNewVer', root).addEventListener('click', createNewVersion);
  $('#btnGenOne', root).addEventListener('click', triggerGenerate);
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
    try { const res = await api.refreshVrk(docId, {}); clearDirtyGuard(); toast(`ВРК обновлён (строк: ${res.rows_count})`); reloadView(res.version_id); }
    catch (err) { toast(err.message, 'err'); }
  });
  $('#btnRefreshVe', root)?.addEventListener('click', async () => {
    try { const res = await api.refreshVe(docId, {}); clearDirtyGuard(); toast(`ВЭ обновлена (строк: ${res.rows_count})`); reloadView(res.version_id); }
    catch (err) { toast(err.message, 'err'); }
  });

  await renderDocTab(currentTab);
  if (currentTab === 'json' && initialLine && monacoHandle) monacoHandle.revealLine(initialLine);
}
