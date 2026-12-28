import { $, $$, esc } from '../core/utils.js';
import { toast } from './toast.js';
import { mountMonacoJsonEditor } from './monaco_editor.js';
import { renderInteractivePreview } from './preview_editor.js';

/**
 * Рендерит содержимое активной вкладки редактора документа (Preview | PDF | Monaco JSON)
 * с единым состоянием editorState и возвращает handle Monaco (если активна вкладка JSON).
 */
export async function renderDocEditorTab(tabBox, {
  tab,
  verDetail,
  editorState,
  isReadonly,
  onMarkDirty,
  onRefreshPreview,
  onSaveDraft,
  onTriggerGenerate,
  onJumpToLine,
}) {
  if (tab === 'preview') {
    if (editorState.isDirty) {
      tabBox.innerHTML = `<div class="empty-state">Обновление предпросмотра...</div>`;
      await onRefreshPreview();
    }

    if (editorState.previewRes?.valid && editorState.previewRes.preview) {
      renderInteractivePreview(tabBox, {
        previewData: editorState.previewRes.preview,
        draftJson: editorState.draftJson,
        readOnly: isReadonly,
        async onMutate(shouldRerender) {
          editorState.rawText = JSON.stringify(editorState.draftJson, null, 2);
          editorState.jsonSyntaxError = null;
          onMarkDirty();
          if (shouldRerender) {
            await onRefreshPreview();
            await renderDocEditorTab(tabBox, {
              tab: 'preview',
              verDetail,
              editorState,
              isReadonly,
              onMarkDirty,
              onRefreshPreview,
              onSaveDraft,
              onTriggerGenerate,
              onJumpToLine,
            });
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
        b.addEventListener('click', () => onJumpToLine(Number(b.dataset.jumpLine)))
      );
    }
    return null;
  }

  if (tab === 'pdf') {
    if (editorState.pdfInvalidated) {
      tabBox.innerHTML = `
        <div class="empty-state">
          <p style="margin-bottom:12px;">
            Документ был изменён (в Предпросмотре, JSON, реквизитах или карточке изделия) — ранее сгенерированный PDF недоступен до повторной сборки.
          </p>
          <div class="actions-row" style="justify-content:center;">
            ${editorState.isDirty ? `<button type="button" class="btn btn-primary" id="btnSaveFromPdf">Сохранить правки</button>` : ''}
            <button type="button" class="btn btn-ember" id="btnGenFromPdfTab">▶ Перегенерировать DOCX и PDF</button>
          </div>
        </div>`;
      $('#btnSaveFromPdf', tabBox)?.addEventListener('click', onSaveDraft);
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
    $('#btnGenFromPdfTab', tabBox)?.addEventListener('click', onTriggerGenerate);
    return null;
  }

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

  const monacoHandle = await mountMonacoJsonEditor($('#monacoHost', tabBox), {
    initialValue: editorState.rawText,
    readOnly: isReadonly,
    onSaveShortcut: onSaveDraft,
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
      onMarkDirty();
    },
  });

  if (editorState.previewRes?.errors?.length) monacoHandle.setValidationErrors(editorState.previewRes.errors);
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
      onMarkDirty();
      toast(`Загружен ${f.name} — нажмите «Сохранить»`);
    } catch { toast('Невалидный JSON', 'err'); }
  });

  return monacoHandle;
}
