import { $, $$, esc, fmtDate, ICONS } from '../../core/utils.js';
import { api } from '../../core/api/index.js';
import { toast } from '../../components/toast.js';
import { openModal, closeModal } from '../../components/modal.js';
import { renderDataTable } from '../../components/data_table.js';

const ORDER_TYPES = {
  ii: 'ИИ (Извещение)',
  journal: 'Журнал изменений',
  pi: 'ПИ (Предварительное)',
};

export async function renderChangesTab(box, projectId) {
  const [orders, docs, reasonCodes] = await Promise.all([
    api.listChangeOrders(projectId),
    api.listDocs({ project_id: projectId }),
    api.getReasonCodes(),
  ]);

  renderDataTable(box, {
    rows: orders,
    toolbarLeftHtml: `<span class="micro-tag">ГОСТ 2.503 (ИИ · ЛР · ЖУРНАЛ) · ГОСТ 2.051 (УЛ С SHA-256)</span>`,
    createRow: { label: 'Новое Извещение об изменении (ИИ / Журнал)', onClick: () => openNewChangeOrderModal(projectId, reasonCodes, () => renderChangesTab(box, projectId)) },
    emptyText: 'Извещений об изменении пока нет.',
    columns: [
      { label: 'Обозначение', cls: 'mono', render: (o) => `<strong>${esc(o.designation)}</strong>` },
      { label: 'Тип', render: (o) => `<span class="badge">${esc(ORDER_TYPES[o.order_type] || o.order_type)}</span>` },
      {
        label: 'Причина (Табл. Б.1)', render: (o) => `
          <span class="mono" style="color:var(--brand-ember-text);">Код ${esc(o.reason_code)}</span> · ${esc(o.reason_text)}
          <div class="muted" style="font-size:11.5px;">Задел: ${esc(o.stock_instruction)} · Срок: ${fmtDate(o.deadline)}</div>`,
      },
      {
        label: 'Документы / Изм.', render: (o) => `
          <div class="actions-row">
            ${o.documents.length
              ? o.documents.map((d) => `<a class="badge badge-info" style="text-decoration:none;" href="#document/${d.document_id}">${esc(d.designation)} (Изм.${esc(d.rev_label)})</a>`).join('')
              : `<span class="muted" style="font-size:12px;">Не выпущено</span>`}
          </div>`,
      },
      { label: 'Статус', render: (o) => `<span class="badge ${o.status === 'issued' ? 'badge-ok' : 'badge-warn'}">${o.status === 'issued' ? 'Выпущено' : 'Черновик'}</span>` },
      {
        label: 'Файлы ИИ / УЛ', cls: 'cell-actions', render: (o) => `
          <div class="actions-row">
            ${o.status !== 'issued' ? `<button type="button" class="btn btn-sm btn-primary" data-issue-co="${o.id}">▶ Выпустить</button>` : ''}
            ${o.has_ii_docx ? `<a class="btn btn-sm btn-ghost" href="/api/changes/${o.id}/download/ii_docx">ИИ.docx</a>` : ''}
            ${o.has_ii_pdf ? `<a class="btn btn-sm btn-pine" href="/api/changes/${o.id}/download/ii_pdf">ИИ.pdf</a>` : ''}
            ${o.has_ul_docx ? `<a class="btn btn-sm btn-ghost" href="/api/changes/${o.id}/download/ul_docx">УЛ.docx</a>` : ''}
            ${o.has_ul_pdf ? `<a class="btn btn-sm btn-pine" href="/api/changes/${o.id}/download/ul_pdf">УЛ.pdf</a>` : ''}
            <button type="button" class="btn btn-sm btn-danger btn-sym" data-del-co="${o.id}" title="Удалить">${ICONS.DEL}</button>
          </div>`,
      },
    ],
    onAfterRender(wrap) {
      $$('[data-issue-co]', wrap).forEach((btn) => btn.addEventListener('click', () => {
        const order = orders.find((x) => x.id === Number(btn.dataset.issueCo));
        openIssueModal(order, docs, () => renderChangesTab(box, projectId));
      }));
      $$('[data-del-co]', wrap).forEach((b) => b.addEventListener('click', async () => {
        if (!confirm('Удалить запись об извещении?')) return;
        try { await api.deleteChangeOrder(Number(b.dataset.delCo)); toast('Удалено'); renderChangesTab(box, projectId); }
        catch (err) { toast(err.message, 'err'); }
      }));
    },
  });
}

function openNewChangeOrderModal(projectId, reasonCodes, onDone) {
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
        <div class="field span-2"><label>Уточнение причины (опц.)</label><input class="input" name="reason_text" /></div>
        <div class="field"><label>Указание о заделе</label><input class="input" name="stock_instruction" value="Не отражается" /></div>
        <div class="field"><label>Указание о внедрении</label><input class="input" name="impl_instruction" value="-" /></div>
        <div class="field"><label>Срок внесения</label><input class="input mono" type="date" name="deadline" /></div>
        <div class="modal-foot span-2"><button type="button" class="btn btn-ghost" id="cCO">Отмена</button><button type="submit" class="btn btn-primary">${ICONS.ADD} Создать</button></div>
      </form>`,
    onMount(m) {
      $('#cCO', m).addEventListener('click', closeModal);
      $('#frmCO', m).addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        try {
          await api.createChangeOrder({
            project_id: projectId, designation: fd.get('designation'), order_type: fd.get('order_type'),
            reason_code: fd.get('reason_code'), reason_text: fd.get('reason_text') || '',
            stock_instruction: fd.get('stock_instruction') || 'Не отражается',
            impl_instruction: fd.get('impl_instruction') || '-', deadline: fd.get('deadline') || null,
          });
          closeModal(); toast('Черновик ИИ создан'); onDone?.();
        } catch (err) { toast(err.message, 'err'); }
      });
    },
  });
}

function openIssueModal(order, docs, onDone) {
  openModal({
    eyebrow: `ВЫПУСК ПО ГОСТ 2.503 И 2.051 · ${order.designation}`,
    title: 'Утвердить версии и сформировать ИИ + ЛР + УЛ',
    html: `
      <form id="frmIssueCO" class="form-grid">
        <div class="field span-2">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:2px;">
            <label>Документы проекта *</label>
            <button type="button" class="btn btn-sm btn-ghost" id="btnCoAllDocs">✓ Все</button>
          </div>
          <div class="glass-subpanel" style="max-height:220px;overflow-y:auto;padding:8px;display:flex;flex-direction:column;gap:5px;">
            ${docs.length ? docs.map((d) => `
              <label style="display:flex;align-items:center;gap:8px;text-transform:none;font:400 13px var(--font-sans);color:var(--ink-primary);cursor:pointer;">
                <input type="checkbox" name="doc_ids" value="${d.id}" checked />
                <span class="mono">${esc(d.designation || `#${d.id}`)}</span>
                <span class="badge">${esc(d.doc_type)}</span>
                <span class="muted" style="font-size:11.5px;">v${d.current_version?.version_num || 1}</span>
              </label>`).join('') : `<span class="muted">Нет документов в проекте.</span>`}
          </div>
        </div>
        <div class="field"><label>Заменённые листы (ЛР)</label><input class="input" name="sheets_replaced" value="Все" /></div>
        <div class="field" style="justify-content:flex-end;">
          <label style="display:flex;align-items:center;gap:8px;text-transform:none;font:500 13px var(--font-sans);color:var(--ink-heading);cursor:pointer;">
            <input type="checkbox" name="generate_pdf" /> Сконвертировать ИИ и УЛ в PDF
          </label>
        </div>
        <div class="modal-foot span-2"><button type="button" class="btn btn-ghost" id="cIss">Отмена</button><button type="submit" class="btn btn-ember">▶ Выпустить ИИ и УЛ</button></div>
      </form>`,
    onMount(m) {
      $('#cIss', m).addEventListener('click', closeModal);
      $('#btnCoAllDocs', m)?.addEventListener('click', () => {
        const boxes = $$('input[name="doc_ids"]', m);
        const next = !boxes.every((cb) => cb.checked);
        boxes.forEach((cb) => { cb.checked = next; });
      });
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
          closeModal(); toast(`ИИ ${order.designation} и УЛ выпущены`); onDone?.();
        } catch (err) { toast(err.message, 'err'); }
      });
    },
  });
}
