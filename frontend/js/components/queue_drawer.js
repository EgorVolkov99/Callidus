import { $, $$, esc } from '../core/utils.js';
import { state } from '../core/state.js';
import { api } from '../core/api/index.js';
import { toast } from './toast.js';

let onBatchCompleteCallback = null;

export function initQueueDrawer({ onBatchComplete }) {
  onBatchCompleteCallback = onBatchComplete;
  $('#btnOpenQueue')?.addEventListener('click', () => openQueueDrawer());
  $('#btnCloseQueue')?.addEventListener('click', closeQueueDrawer);
  $('#queueDrawerBackdrop')?.addEventListener('click', closeQueueDrawer);
  $('#btnClearQueue')?.addEventListener('click', async () => {
    try {
      const res = await api.clearJobs(true);
      const tail = res.remaining_active ? ` (в работе: ${res.remaining_active})` : '';
      toast(`Очередь очищена: удалено ${res.deleted_count}${tail}`);
      await refreshQueue();
    } catch (err) {
      toast(err.message, 'err');
    }
  });
}

export function openQueueDrawer(jobId = null) {
  $('#queueDrawerBackdrop').hidden = false;
  $('#queueDrawer').hidden = false;
  refreshQueue(jobId);
}

export function closeQueueDrawer() {
  $('#queueDrawerBackdrop').hidden = true;
  $('#queueDrawer').hidden = true;
}

export async function refreshQueue(expandJobId = null) {
  try {
    const jobs = await api.listJobs(20);
    const active = jobs.filter((j) => j.status === 'queued' || j.status === 'processing');
    const prevActive = state.activeJobsCount;
    state.activeJobsCount = active.length;

    const pill = $('#btnOpenQueue');
    pill?.classList.toggle('is-busy', active.length > 0);
    const lbl = $('#queueLabel');
    if (lbl) lbl.textContent = active.length > 0 ? `В работе: ${active.length}` : `Очередь: ${jobs.length}`;

    if (!$('#queueDrawer').hidden) await renderQueueDrawerBody(jobs, expandJobId);
    if (prevActive > 0 && active.length === 0) {
      toast('Генерация пакета завершена');
      onBatchCompleteCallback?.();
    }

    if (active.length > 0 && !state.pollTimer) {
      state.pollTimer = setInterval(() => refreshQueue(), 2500);
    } else if (active.length === 0 && state.pollTimer) {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
  } catch (_) {
    const fs = $('#footStatus');
    if (fs) fs.textContent = 'API: ошибка соединения';
  }
}

async function renderQueueDrawerBody(jobs, expandJobId = null) {
  const body = $('#queueDrawerBody');
  if (!jobs.length) {
    body.innerHTML = `<div class="empty-state">Очередь генерации пуста.</div>`;
    return;
  }

  let detail = null;
  if (expandJobId) {
    try { detail = await api.getJob(expandJobId); } catch (_) {}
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

    const itemsHtml = isOpen ? `
      <div style="margin-top:10px;display:flex;flex-direction:column;gap:7px;">
        ${detail.items.map((it) => `
          <div class="glass-subpanel" style="padding:8px 10px;font-size:12px;">
            <div style="display:flex;justify-content:space-between;gap:8px;align-items:center;">
              ${it.document_id
                ? `<a class="row-link" href="#document/${it.document_id}" data-close-drawer>${esc(it.doc_designation || it.display_name || `Документ #${it.document_id}`)}</a>`
                : `<strong>${esc(it.display_name)}</strong>`}
              <span class="mono muted">${esc(it.stage)}</span>
            </div>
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
