import { $, $$, esc, ICONS } from '../core/utils.js';
import { state, getIssuers } from '../core/state.js';
import { api } from '../core/api/index.js';
import { refreshTrashBadge } from '../core/bootstrap.js';
import { toast } from '../components/toast.js';
import { openCascadeDeleteModal } from '../components/modal.js';
import { renderDataTable } from '../components/data_table.js';
import { openGenerateModal } from '../components/generate_modal.js';
import { openQueueDrawer } from '../components/queue_drawer.js';

export async function viewDocuments(root, filters = {}) {
  const [projects, rawDocs] = await Promise.all([api.listProjects(), api.listDocs(filters)]);
  const selectedIds = new Set();

  root.innerHTML = `
    <div class="page-head">
      <div>
        <div class="micro-tag">04 · СКВОЗНОЙ РЕЕСТР ДОКУМЕНТАЦИИ</div>
        <h1 class="page-title">Документы</h1>
        <p class="page-sub">Сортируемый реестр ЭД и РД, массовое удаление в корзину и пакетная генерация</p>
      </div>
    </div>
    <div id="docsTableHost"></div>`;

  const triggerBulkDelete = (ids) => {
    if (!ids.length) return;
    openCascadeDeleteModal({
      entityType: 'document',
      ids,
      title: ids.length > 1 ? `Переместить документы в корзину (${ids.length} шт.)` : 'Переместить документ в корзину',
      async onConfirm() {
        await api.bulkDeleteDocs(ids);
        await refreshTrashBadge();
        toast(`Документов перемещено в корзину: ${ids.length}`);
        viewDocuments(root, filters);
      },
    });
  };

  const triggerGenerate = (ids) => {
    if (!ids.length) { toast('Выберите хотя бы один документ', 'warn'); return; }
    openGenerateModal({
      eyebrow: 'ГЕНЕРАЦИЯ ИЗ РЕЕСТРА',
      title: `Сгенерировать документы (${ids.length} шт.)`,
      templates: state.templates,
      issuers: getIssuers(),
      defaultZip: ids.length > 1,
      async onSubmit(opts) {
        const res = await api.generateDocs({ document_ids: ids, ...opts });
        toast(`Поставлено в очередь: JOB #${res.job_id}`);
        openQueueDrawer(res.job_id);
      },
    });
  };

  const renderTable = () => {
    renderDataTable($('#docsTableHost', root), {
      rows: rawDocs,
      sortState: state.sortDocs,
      sortGetters: {
        designation: (d) => d.designation || `#${d.id}`,
        project: (d) => d.project_code,
        type: (d) => d.doc_type,
        kks: (d) => d.kks_list.join(', ') || d.document_kks || '',
        ver: (d) => d.current_version?.version_num || 0,
      },
      selectable: true,
      selectedIds,
      toolbarLeftHtml: `
        <input class="input" id="docQ" type="search" value="${esc(filters.q || '')}" placeholder="Шифр, KKS или название..." />
        <select class="select" id="docProj">
          <option value="">Все проекты</option>
          ${projects.map((p) => `<option value="${p.id}" ${String(filters.project_id) === String(p.id) ? 'selected' : ''}>${esc(p.code)}</option>`).join('')}
        </select>
        <select class="select" id="docType">
          <option value="">Все типы</option>
          ${state.docTypes.map((dt) => `<option value="${dt.code}" ${filters.doc_type === dt.code ? 'selected' : ''}>${esc(dt.short_label)}</option>`).join('')}
        </select>
        <button type="button" class="btn btn-sm btn-ghost" id="btnDocFilter">Применить</button>`,
      toolbarRightHtml: `<span class="mono muted" style="font-size:12px;">Найдено: ${rawDocs.length}</span>`,
      bulkActions: [
        { id: 'gen', label: '▶ Сгенерировать', cls: 'btn-ember', onClick: (ids) => triggerGenerate(ids) },
        { id: 'del', label: `${ICONS.DEL} В корзину`, cls: 'btn-danger', onClick: (ids) => triggerBulkDelete(ids) },
      ],
      emptyText: 'Документы не найдены.',
      columns: [
        {
          label: 'Шифр / Наименование', sortKey: 'designation', render: (d) => `
            <a class="row-link mono" href="#document/${d.id}">${esc(d.designation || `Документ #${d.id}`)}</a>
            <div class="muted" style="font-size:12px;">${esc(d.title_rus)}</div>`,
        },
        {
          label: 'Проект', sortKey: 'project', cls: 'mono', render: (d) => `
            <a class="row-link" href="#project/${d.project_id}">${esc(d.project_code)}</a>
            ${d.project_deleted ? '<span class="badge badge-err" style="margin-left:4px;">в корзине</span>' : ''}`,
        },
        { label: 'Тип', sortKey: 'type', render: (d) => `<span class="badge">${esc(d.doc_type)}</span>` },
        { label: 'KKS', sortKey: 'kks', cls: 'mono muted', render: (d) => `<span style="font-size:12px;">${esc(d.kks_list.join(', ') || d.document_kks || '—')}</span>` },
        { label: 'Версия', sortKey: 'ver', render: (d) => `<span class="badge ${d.needs_rebuild ? 'badge-warn' : 'badge-ok'}">v${d.current_version?.version_num || 1}${d.needs_rebuild ? ' ▲' : ''}</span>` },
        {
          label: 'Артефакты', cls: 'cell-actions', render: (d) => {
            const v = d.current_version;
            return `
              <div class="actions-row">
                ${v?.docx_path ? `<a class="btn btn-sm btn-ghost" href="/api/docs/versions/${v.id}/download/docx">DOCX</a>` : ''}
                ${v?.pdf_path ? `<a class="btn btn-sm btn-pine" href="/api/docs/versions/${v.id}/download/pdf">PDF (${v.page_count || '?'} с.)</a>` : ''}
                <button type="button" class="btn btn-sm btn-danger btn-sym" data-del-doc="${d.id}" title="В корзину">${ICONS.DEL}</button>
              </div>`;
          },
        },
      ],
      onRerender: renderTable,
      onAfterRender(wrap) {
        const applyF = () => viewDocuments(root, {
          q: $('#docQ', wrap).value.trim(),
          project_id: $('#docProj', wrap).value,
          doc_type: $('#docType', wrap).value,
        });
        $('#btnDocFilter', wrap)?.addEventListener('click', applyF);
        $('#docQ', wrap)?.addEventListener('keydown', (e) => { if (e.key === 'Enter') applyF(); });
        $$('[data-del-doc]', wrap).forEach((b) =>
          b.addEventListener('click', () => triggerBulkDelete([Number(b.dataset.delDoc)]))
        );
      },
    });
  };

  renderTable();
}
