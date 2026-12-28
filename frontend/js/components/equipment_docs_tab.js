import { $, $$, esc } from '../core/utils.js';
import { VER_STATUS_LABELS } from '../core/state.js';
import { api } from '../core/api/index.js';
import { toast } from './toast.js';
import { renderDriftBadge, openDriftDiffModal } from './ssot_modals.js';
import { openQueueDrawer } from './queue_drawer.js';

export function renderEquipmentDocsTab(tabBox, {
  impact,
  usageRes,
  mutableOutdatedCount,
  onRebuildDrifted,
  onReload,
}) {
  const impactItems = impact?.items || [];
  const usages = usageRes?.usages || [];

  tabBox.innerHTML = `
    <div style="display:flex;flex-direction:column;gap:14px;">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
        <div class="actions-row">
          <span class="micro-tag">СВЯЗАННЫЕ ДОКУМЕНТЫ И АКТУАЛЬНОСТЬ (${impactItems.length})</span>
          ${impact?.drifted_count
            ? `<span class="badge badge-err">Устарело: ${impact.drifted_count}</span>`
            : '<span class="badge badge-ok">Все актуальны</span>'}
        </div>
        <button type="button" class="btn btn-sm btn-ember" id="btnTabRebuildDrifted" ${mutableOutdatedCount ? '' : 'disabled'}>
          ▶ Пересобрать устаревшие (${mutableOutdatedCount})
        </button>
      </div>

      ${impactItems.length ? `
        <div style="display:flex;flex-direction:column;gap:7px;">
          ${impactItems.map((it) => `
            <div class="glass-subpanel" style="padding:9px 11px;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
              <div style="display:flex;align-items:center;gap:7px;flex-wrap:wrap;">
                <a class="row-link mono" href="#document/${it.document_id}" style="font-weight:600;">
                  ${esc(it.designation || `#${it.document_id}`)}
                </a>
                <span class="badge mono">${esc(it.doc_type)}</span>
                <span class="mono muted" style="font-size:11.5px;">v${it.version_num || 1}</span>
                <span class="badge ${it.is_immutable ? 'badge-ok' : 'badge-info'}">${esc(VER_STATUS_LABELS[it.status] || it.status)}</span>
                ${renderDriftBadge(it.drift_status, it.is_immutable)}
              </div>
              <div class="actions-row">
                ${it.rendered_context_hash
                  ? `<span class="mono muted" style="font-size:11px;">#${esc(it.rendered_context_hash.slice(0, 8))}</span>`
                  : `<span class="muted" style="font-size:11px;">не собран</span>`}
                ${it.version_id ? `
                  <button type="button" class="btn btn-sm btn-ghost" data-doc-diff="${it.document_id}" data-ver-diff="${it.version_id}" data-des-diff="${esc(it.designation)}">
                    Что изменилось
                  </button>` : ''}
              </div>
            </div>`).join('')}
        </div>` : `<div class="empty-state" style="padding:20px;">К этому изделию пока не привязано ни одного документа.</div>`}

      <div class="micro-tag" style="margin-top:4px;">ПРИМЕНЯЕМОСТЬ В ПРОЕКТАХ ПО ГОСТ 2.501 (${usages.length})</div>
      ${usages.length ? `
        <div style="display:flex;flex-direction:column;gap:8px;">
          ${usages.map((u) => `
            <div class="glass-subpanel" style="padding:10px 12px;">
              <div style="display:flex;justify-content:space-between;gap:8px;margin-bottom:5px;flex-wrap:wrap;">
                <a class="row-link" href="#project/${u.project_id}">
                  ${esc(u.project_code)} — ${esc(u.project_name)}
                  ${u.project_deleted ? '<span class="badge badge-err">в корзине</span>' : ''}
                </a>
                <span class="mono" style="color:var(--brand-ember-text);">
                  ${esc(u.kks_code || 'Без KKS')}${u.system_code ? ` · ${esc(u.system_code)}` : ''}
                </span>
              </div>
              <div class="actions-row">
                ${u.documents.length
                  ? u.documents.map((d) => `<a class="badge badge-info" style="text-decoration:none;" href="#document/${d.id}">${esc(d.doc_type)} · ${esc(d.designation || `#${d.id}`)}</a>`).join('')
                  : `<span class="muted" style="font-size:12px;">Документы не привязаны</span>`}
              </div>
            </div>`).join('')}
        </div>` : `<div class="empty-state" style="padding:18px;">Пока не привязано ни к одному проекту.</div>`}
    </div>`;

  $('#btnTabRebuildDrifted', tabBox)?.addEventListener('click', onRebuildDrifted);
  $$('[data-doc-diff]', tabBox).forEach((btn) => btn.addEventListener('click', () => {
    const dId = Number(btn.dataset.docDiff);
    const vId = Number(btn.dataset.verDiff);
    openDriftDiffModal({
      docId: dId,
      versionId: vId,
      designation: btn.dataset.desDiff || '',
      async onCreateVersion() {
        const v = await api.createDocVersion(dId);
        toast(`Создана новая версия v${v.version_num} (Черновик)`);
        onReload('docs');
      },
      async onRebuild() {
        const r = await api.rebuildDriftedDocs({
          document_ids: [dId],
          only_drifted: false,
          exclude_immutable: true,
        });
        if (r.job_id) {
          toast(`Пересборка запущена: JOB #${r.job_id}`);
          openQueueDrawer(r.job_id);
        } else {
          toast('Документ пропущен (проверьте шаблон/язык или статус версии)', 'warn');
        }
      },
    });
  }));
}
