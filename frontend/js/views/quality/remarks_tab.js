import { $, $$, esc, ICONS } from '../../core/utils.js';
import { api } from '../../core/api/index.js';
import { toast } from '../../components/toast.js';
import { openModal, closeModal } from '../../components/modal.js';
import { renderDataTable } from '../../components/data_table.js';

const REMARK_STATUSES = {
  new: 'Новое',
  in_progress: 'В работе',
  fixed: 'Устранено',
  question: 'На уточнении',
  rejected: 'Отклонено',
};

let statusFilter = '';

export async function renderRemarksTab(box, projectId) {
  const [remarks, docs, tasks] = await Promise.all([
    api.listRemarks({ project_id: projectId, status: statusFilter }),
    api.listDocs({ project_id: projectId }),
    api.listTasks({ project_id: projectId }),
  ]);

  renderDataTable(box, {
    rows: remarks,
    toolbarLeftHtml: `
      <select class="select" id="remStatusFilter">
        <option value="">Все статусы (${remarks.length})</option>
        ${Object.entries(REMARK_STATUSES).map(([k, v]) => `<option value="${k}" ${statusFilter === k ? 'selected' : ''}>${v}</option>`).join('')}
      </select>
      <button type="button" class="btn btn-sm btn-primary" id="btnImportRem">↑ Импорт .docx / .xlsx</button>`,
    toolbarRightHtml: `<a class="btn btn-sm btn-ember" href="/api/remarks/export?project_id=${projectId}">↓ Сводка ответов .docx</a>`,
    createRow: { label: 'Добавить замечание вручную', onClick: () => showRemarkModal(projectId, null, docs, () => renderRemarksTab(box, projectId)) },
    emptyText: 'Замечаний по этому проекту нет. Загрузите файл заказчика или добавьте вручную.',
    columns: [
      { label: '№', width: '44px', cls: 'mono muted', render: (r) => esc(r.row_index || r.id) },
      {
        label: 'Документ(ы)', render: (r) => `
          <div class="actions-row">
            ${r.documents.length
              ? r.documents.map((d) => `<a class="badge badge-info" style="text-decoration:none;" href="#document/${d.id}">${esc(d.designation || `#${d.id}`)}</a>`).join('')
              : `<span class="mono muted" style="font-size:12px;">${esc(r.raw_doc_ref || 'Не привязан')}</span>`}
          </div>`,
      },
      { label: 'Содержание замечания', render: (r) => `<div style="max-width:340px;white-space:pre-wrap;">${esc(r.remark_text)}</div>` },
      {
        label: 'Статус', width: '160px', render: (r) => `
          <select class="select" style="padding:5px 8px;font-size:12px;" data-rem-status="${r.id}">
            ${Object.entries(REMARK_STATUSES).map(([k, v]) => `<option value="${k}" ${r.status === k ? 'selected' : ''}>${v}</option>`).join('')}
          </select>`,
      },
      { label: 'Ответ разработчика', cls: 'muted', render: (r) => `<div style="max-width:260px;white-space:pre-wrap;font-size:12.5px;">${esc(r.response_text || '—')}</div>` },
      {
        label: '', cls: 'cell-actions', render: (r) => `
          <div class="actions-row">
            <button type="button" class="btn btn-sm btn-ghost btn-sym" data-edit-rem="${r.id}" title="Ответ и связи">${ICONS.EDIT}</button>
            <button type="button" class="btn btn-sm btn-danger btn-sym" data-del-rem="${r.id}" title="Удалить">${ICONS.DEL}</button>
          </div>`,
      },
    ],
    onAfterRender(wrap) {
      $('#remStatusFilter', wrap)?.addEventListener('change', (e) => {
        statusFilter = e.target.value;
        renderRemarksTab(box, projectId);
      });
      $$('[data-rem-status]', wrap).forEach((sel) => sel.addEventListener('change', async () => {
        try { await api.updateRemark(Number(sel.dataset.remStatus), { status: sel.value }); toast('Статус замечания обновлён'); }
        catch (err) { toast(err.message, 'err'); }
      }));
      $('#btnImportRem', wrap)?.addEventListener('click', () => openImportRemarksModal(projectId, tasks, () => renderRemarksTab(box, projectId)));
      $$('[data-edit-rem]', wrap).forEach((b) => b.addEventListener('click', () => {
        const rem = remarks.find((x) => x.id === Number(b.dataset.editRem));
        showRemarkModal(projectId, rem, docs, () => renderRemarksTab(box, projectId));
      }));
      $$('[data-del-rem]', wrap).forEach((b) => b.addEventListener('click', async () => {
        if (!confirm('Удалить замечание?')) return;
        try { await api.deleteRemark(Number(b.dataset.delRem)); toast('Удалено'); renderRemarksTab(box, projectId); }
        catch (err) { toast(err.message, 'err'); }
      }));
    },
  });
}

function openImportRemarksModal(projectId, tasks, onDone) {
  openModal({
    eyebrow: 'ПАРСЕР РЕЕСТРА ЗАМЕЧАНИЙ',
    title: 'Импорт замечаний из .docx или .xlsx',
    html: `
      <form id="frmImpRem" class="form-grid">
        <div class="field span-2"><label>Привязать к задаче (опц.)</label>
          <select class="select" name="task_id">
            <option value="">— Без привязки —</option>
            ${tasks.map((t) => `<option value="${t.id}">${esc(t.title)}</option>`).join('')}
          </select>
        </div>
        <div class="field span-2"><label>Файл таблицы (.docx / .xlsx) *</label>
          <input class="input" type="file" name="file" accept=".docx,.xlsx,.xlsm" required />
        </div>
        <div class="modal-foot span-2"><button type="button" class="btn btn-ghost" id="cImp">Отмена</button><button type="submit" class="btn btn-primary">Импортировать</button></div>
      </form>`,
    onMount(m) {
      $('#cImp', m).addEventListener('click', closeModal);
      $('#frmImpRem', m).addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        try {
          const res = await api.importRemarks(projectId, fd.get('file'), fd.get('task_id') ? Number(fd.get('task_id')) : null);
          closeModal();
          toast(`Импортировано: ${res.imported_remarks} (связей: ${res.matched_document_links})`);
          onDone?.();
        } catch (err) { toast(err.message, 'err'); }
      });
    },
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
        <div class="field"><label>Ссылка на документ</label><input class="input mono" name="raw_doc_ref" value="${esc(r.raw_doc_ref || '')}" /></div>
        <div class="field"><label>Статус</label>
          <select class="select" name="status">${Object.entries(REMARK_STATUSES).map(([k, v]) => `<option value="${k}" ${r.status === k ? 'selected' : ''}>${v}</option>`).join('')}</select>
        </div>
        <div class="field span-2"><label>Текст замечания *</label><textarea class="textarea" name="remark_text" required>${esc(r.remark_text || '')}</textarea></div>
        <div class="field span-2"><label>Ответ разработчика</label><textarea class="textarea" name="response_text">${esc(r.response_text || '')}</textarea></div>
        <div class="field span-2"><label>Связанные документы</label>
          <div class="glass-subpanel" style="max-height:150px;overflow-y:auto;padding:8px;display:flex;flex-direction:column;gap:5px;">
            ${docs.length ? docs.map((d) => `
              <label style="display:flex;align-items:center;gap:8px;text-transform:none;font:400 13px var(--font-sans);color:var(--ink-primary);cursor:pointer;">
                <input type="checkbox" name="doc_ids" value="${d.id}" ${linkedIds.has(d.id) ? 'checked' : ''} />
                <span class="mono">${esc(d.designation || `#${d.id}`)}</span>
                <span class="muted">(${esc(d.doc_type)})</span>
              </label>`).join('') : `<span class="muted" style="font-size:12px;">В проекте нет документов.</span>`}
          </div>
        </div>
        <div class="modal-foot span-2"><button type="button" class="btn btn-ghost" id="cRem">Отмена</button><button type="submit" class="btn btn-primary">Сохранить</button></div>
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
              raw_doc_ref: fd.get('raw_doc_ref') || '', status: fd.get('status'),
              remark_text: fd.get('remark_text'), response_text: fd.get('response_text') || '', document_ids: docIds,
            });
          } else {
            await api.createRemark({
              project_id: projectId, raw_doc_ref: fd.get('raw_doc_ref') || '',
              remark_text: fd.get('remark_text'), response_text: fd.get('response_text') || '', document_ids: docIds,
            });
          }
          closeModal(); toast('Замечание сохранено'); onDone?.();
        } catch (err) { toast(err.message, 'err'); }
      });
    },
  });
}
