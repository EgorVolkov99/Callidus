import { $, $$, esc } from '../../core/utils.js';
import { api } from '../../core/api/index.js';
import { toast } from '../../components/toast.js';
import { openModal, closeModal } from '../../components/modal.js';

function renderIssuesList(issues) {
  if (!issues || !issues.length) {
    return `<div class="kpi-box" style="margin-top:8px;">Замечаний не обнаружено — документ готов к сборке DOCX / PDF.</div>`;
  }
  return `
    <div style="display:flex;flex-direction:column;gap:7px;margin-top:8px;">
      ${issues.map((it) => {
        const cls = it.level === 'error' ? 'is-err' : (it.level === 'warning' ? 'is-warn' : 'is-info');
        const bdg = it.level === 'error' ? 'badge-err' : (it.level === 'warning' ? 'badge-warn' : 'badge-info');
        const lbl = it.level === 'error' ? 'ОШИБКА' : (it.level === 'warning' ? 'ПРЕДУПРЕЖД.' : 'ИНФО');
        return `
          <div class="lint-item ${cls}">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:3px;flex-wrap:wrap;">
              <span class="badge ${bdg}">${lbl} · ${esc(it.code)}</span>
              ${it.path ? `<span class="mono muted" style="font-size:11px;">${esc(it.path)}</span>` : ''}
            </div>
            <div style="font-size:13px;color:var(--ink-heading);">${esc(it.message)}</div>
          </div>`;
      }).join('')}
    </div>`;
}

export async function showDocumentLintModal(docId, versionId = null, onDone = null) {
  try {
    const res = await api.lintDocument(docId, versionId);
    openModal({
      eyebrow: `PRE-FLIGHT ЛИНТЕР · ДОКУМЕНТ #${docId} (v${res.version_num})`,
      title: `${res.designation || `Документ #${docId}`} — ${res.passed ? 'Проверка пройдена' : 'Найдены ошибки'}`,
      html: `
        <div class="kpi-strip" style="grid-template-columns:repeat(3,minmax(0,1fr));margin-bottom:14px;">
          <div class="kpi-box ${res.passed ? '' : 'err'}">
            <div class="kpi-lbl">Статус</div>
            <div class="kpi-num" style="font-size:16px;">${res.passed ? 'ГОТОВ' : 'ОШИБКИ'}</div>
          </div>
          <div class="kpi-box ${res.errors_count ? 'err' : ''}">
            <div class="kpi-lbl">Ошибок</div>
            <div class="kpi-num">${res.errors_count}</div>
          </div>
          <div class="kpi-box ${res.warnings_count ? 'warn' : ''}">
            <div class="kpi-lbl">Предупреждений</div>
            <div class="kpi-num">${res.warnings_count}</div>
          </div>
        </div>
        ${renderIssuesList(res.issues)}
        <div class="modal-foot">
          <button type="button" class="btn btn-primary" id="btnCloseLint">Закрыть</button>
        </div>`,
      onMount(m) {
        $('#btnCloseLint', m).addEventListener('click', closeModal);
      },
    });
    onDone?.(res);
  } catch (err) {
    toast(err.message, 'err');
  }
}

export async function showTaskLintModal(taskId, onDone = null) {
  try {
    const res = await api.lintTask(taskId);
    openModal({
      eyebrow: `PRE-FLIGHT ЛИНТЕР КОМПЛЕКТА · ЗАДАЧА #${taskId}`,
      title: res.task_title,
      html: `
        <div class="kpi-strip" style="grid-template-columns:repeat(4,minmax(0,1fr));margin-bottom:14px;">
          <div class="kpi-box ${res.all_passed ? '' : 'err'}">
            <div class="kpi-lbl">Пройдено док.</div>
            <div class="kpi-num">${res.passed_documents}/${res.total_documents}</div>
          </div>
          <div class="kpi-box ${res.total_errors ? 'err' : ''}">
            <div class="kpi-lbl">Ошибок</div>
            <div class="kpi-num">${res.total_errors}</div>
          </div>
          <div class="kpi-box ${res.total_warnings ? 'warn' : ''}">
            <div class="kpi-lbl">Предупреждений</div>
            <div class="kpi-num">${res.total_warnings}</div>
          </div>
          <div class="kpi-box info">
            <div class="kpi-lbl">Вердикт</div>
            <div class="kpi-num" style="font-size:15px;">${res.all_passed ? 'ГОТОВ' : 'ДОРАБОТАТЬ'}</div>
          </div>
        </div>
        ${res.results.length ? `
          <div style="display:flex;flex-direction:column;gap:12px;">
            ${res.results.map((r) => `
              <div class="glass-subpanel" style="padding:12px 14px;">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
                  <a class="row-link mono" href="#document/${r.document_id}" data-close-lint-mod>
                    ${esc(r.designation || `Документ #${r.document_id}`)} · ${esc(r.doc_type)} (v${r.version_num})
                  </a>
                  <span class="badge ${r.passed ? 'badge-ok' : 'badge-err'}">
                    ${r.passed ? 'OK' : `Ошибок: ${r.errors_count}`}${r.warnings_count ? ` · Предупр.: ${r.warnings_count}` : ''}
                  </span>
                </div>
                ${r.issues.length ? renderIssuesList(r.issues) : ''}
              </div>`).join('')}
          </div>` : `<div class="empty-state">В задаче нет активных документов для проверки.</div>`}
        <div class="modal-foot">
          <button type="button" class="btn btn-primary" id="btnCloseTaskLint">Закрыть</button>
        </div>`,
      onMount(m) {
        $('#btnCloseTaskLint', m).addEventListener('click', closeModal);
        $$('[data-close-lint-mod]', m).forEach((a) => a.addEventListener('click', closeModal));
      },
    });
    onDone?.(res);
  } catch (err) {
    toast(err.message, 'err');
  }
}
