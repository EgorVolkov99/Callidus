import { $, $$, esc, ICONS } from '../core/utils.js';
import { api } from '../core/api/index.js';
import { toast } from '../components/toast.js';
import { mountGliders, activateTrackButton } from '../components/seg_glider.js';
import { renderDataTable } from '../components/data_table.js';

const ENTITY_TABS = [
  { key: '', label: 'Все' },
  { key: 'document', label: 'Документы' },
  { key: 'version', label: 'Версии' },
  { key: 'task', label: 'Задачи' },
  { key: 'project', label: 'Проекты' },
  { key: 'system', label: 'Системы' },
  { key: 'equipment', label: 'Оборудование' },
  { key: 'project_equipment', label: 'KKS-позиции' },
];

const ENTITY_BADGE = {
  document: 'Документ',
  version: 'Версия',
  task: 'Задача',
  project: 'Проект',
  system: 'Система',
  equipment: 'Изделие',
  project_equipment: 'KKS',
};

export async function viewTrash(root, activeType = '') {
  const summary = await api.getTrashSummary(activeType);
  const { items, counts } = summary;
  const trashEl = $('#trashCount');
  if (trashEl) trashEl.textContent = String(counts.total || 0);

  root.innerHTML = `
    <div class="page-head">
      <div>
        <div class="micro-tag">ЕДИНАЯ КОРЗИНА · ХРАНЕНИЕ 30 ДНЕЙ</div>
        <h1 class="page-title">Корзина</h1>
        <p class="page-sub">Удалённые проекты, системы, оборудование, задачи, документы и версии с возможностью восстановления</p>
      </div>
      ${counts.total ? `<button type="button" class="btn btn-danger" id="btnEmptyTrash">${ICONS.DEL} Очистить корзину</button>` : ''}
    </div>

    <div class="seg-track sub-tabs" id="trashTabs" style="overflow-x:auto;max-width:100%;">
      <span class="seg-glider"></span>
      ${ENTITY_TABS.map((t) => {
        const cnt = t.key ? (counts[t.key] || 0) : (counts.total || 0);
        return `<button type="button" class="${activeType === t.key ? 'is-active' : ''}" data-ttab="${t.key}">${esc(t.label)} (${cnt})</button>`;
      }).join('')}
    </div>

    <div id="trashTableHost"></div>`;

  mountGliders(root);

  renderDataTable($('#trashTableHost', root), {
    rows: items,
    rowId: (it) => `${it.entity_type}_${it.id}`,
    toolbarLeftHtml: `<span class="micro-tag">ОБЪЕКТОВ В РАЗДЕЛЕ: ${items.length}</span>`,
    emptyText: 'Корзина пуста.',
    columns: [
      { label: 'Сущность', render: (it) => `<span class="badge badge-info">${esc(ENTITY_BADGE[it.entity_type] || it.entity_type)}</span>` },
      {
        label: 'Обозначение / Наименование', render: (it) => `
          <strong class="mono">${esc(it.designation)}</strong>
          <div class="muted" style="font-size:12px;">${esc(it.title_rus || it.subtitle || '')}</div>`,
      },
      { label: 'Проект', cls: 'mono muted', render: (it) => esc(it.project_code || '—') },
      { label: 'Осталось', render: (it) => `<span class="badge ${it.days_left <= 5 ? 'badge-err' : 'badge-warn'}">${it.days_left} дн.</span>` },
      {
        label: '', cls: 'cell-actions', render: (it) => `
          <div class="actions-row">
            <button type="button" class="btn btn-sm btn-pine" data-restore-type="${esc(it.entity_type)}" data-restore-id="${it.id}">Восстановить</button>
            ${it.delete_batch_id ? `<button type="button" class="btn btn-sm btn-ghost" data-restore-batch-type="${esc(it.entity_type)}" data-restore-batch-id="${it.id}" title="Восстановить весь каскадный пакет">Пакет</button>` : ''}
            <button type="button" class="btn btn-sm btn-danger btn-sym" data-hard-type="${esc(it.entity_type)}" data-hard-id="${it.id}" title="Удалить навсегда">${ICONS.DEL}</button>
          </div>`,
      },
    ],
    onAfterRender(wrap) {
      $$('[data-restore-id]', wrap).forEach((b) => b.addEventListener('click', async () => {
        try {
          await api.restoreEntity(b.dataset.restoreType, Number(b.dataset.restoreId), false);
          toast('Объект восстановлен');
          viewTrash(root, activeType);
        } catch (err) { toast(err.message, 'err'); }
      }));
      $$('[data-restore-batch-id]', wrap).forEach((b) => b.addEventListener('click', async () => {
        try {
          await api.restoreEntity(b.dataset.restoreBatchType, Number(b.dataset.restoreBatchId), true);
          toast('Весь пакет восстановлен');
          viewTrash(root, activeType);
        } catch (err) { toast(err.message, 'err'); }
      }));
      $$('[data-hard-id]', wrap).forEach((b) => b.addEventListener('click', async () => {
        if (!confirm('Окончательно удалить объект и связанные файлы с диска?')) return;
        try {
          await api.hardDeleteEntity(b.dataset.hardType, Number(b.dataset.hardId));
          toast('Удалено навсегда');
          viewTrash(root, activeType);
        } catch (err) { toast(err.message, 'err'); }
      }));
    },
  });

  $$('[data-ttab]', root).forEach((b) => b.addEventListener('click', () => {
    activateTrackButton($('#trashTabs', root), b);
    viewTrash(root, b.dataset.ttab);
  }));

  $('#btnEmptyTrash', root)?.addEventListener('click', async () => {
    if (!confirm('Окончательно очистить корзину? Объекты с активными ссылками будут сохранены.')) return;
    try {
      const res = await api.emptyTrash(activeType);
      const skip = res.skipped_active_refs ? ` (пропущено с живыми ссылками: ${res.skipped_active_refs})` : '';
      toast(`Удалено навсегда: ${res.deleted_count}${skip}`);
      viewTrash(root, activeType);
    } catch (err) { toast(err.message, 'err'); }
  });
}
