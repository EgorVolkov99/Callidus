import { esc } from '../core/utils.js';

/**
 * Рендер читаемого двуязычного предпросмотра (U10):
 * - заголовки разделов и пунктов выравнены по левому краю в обеих колонках (РУС | ENG).
 */
export function renderReadablePreviewHtml(data) {
  const meta = data.metadata || {};
  const comp = data.company || {};
  const unit = data.unit || {};
  const sections = data.sections || [];

  const renderTable = (rows) => {
    if (!rows || !rows.length) return '';
    const [head, ...body] = rows;
    return `
      <div class="table-wrap" style="margin:6px 0;max-height:none;">
        <table class="data-table">
          <thead><tr>${(Array.isArray(head) ? head : [head]).map((c) => `<th>${esc(c)}</th>`).join('')}</tr></thead>
          <tbody>
            ${body.map((r) => `<tr>${(Array.isArray(r) ? r : [r]).map((c) => `<td>${esc(c)}</td>`).join('')}</tr>`).join('')}
          </tbody>
        </table>
      </div>`;
  };

  const renderClauseHead = (b) => {
    const lblRus = b.label_rus || b.label || '';
    const lblEng = b.label_eng || b.label || '';
    if (!lblRus && !lblEng) return '';
    return `
      <div class="bi-clause-head">
        <div class="micro-tag">${esc(lblRus)}</div>
        <div class="micro-tag">${esc(lblEng)}</div>
      </div>`;
  };

  const renderBlock = (b) => {
    const head = renderClauseHead(b);
    if (b.kind === 'text_bilingual') {
      return `${head}<div class="bi-row">
        <div style="white-space:pre-wrap;">${esc(b.rus || '—')}</div>
        <div class="muted" style="white-space:pre-wrap;">${esc(b.eng || '—')}</div>
      </div>`;
    }
    if (b.kind === 'list_bilingual') {
      const renderList = (arr) => arr?.length
        ? `<ul style="margin:0;padding-left:18px;">${arr.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>`
        : '<span class="muted">—</span>';
      return `${head}<div class="bi-row"><div>${renderList(b.rus)}</div><div class="muted">${renderList(b.eng)}</div></div>`;
    }
    if (b.kind === 'table_bilingual') {
      return `${head}
        ${b.rus?.length ? `<div class="micro-tag" style="color:var(--brand-signal);margin-top:4px;">РУС</div>${renderTable(b.rus)}` : ''}
        ${b.eng?.length ? `<div class="micro-tag" style="color:var(--viz-1);margin-top:6px;">ENG</div>${renderTable(b.eng)}` : ''}`;
    }
    if (b.kind === 'kv_bilingual') {
      const keys = Array.from(new Set([...Object.keys(b.rus || {}), ...Object.keys(b.eng || {})]));
      return `${head}${keys.map((k) => `<div class="bi-row">
        <div><strong>${esc(k)}:</strong> ${esc(typeof b.rus?.[k] === 'object' ? JSON.stringify(b.rus[k]) : (b.rus?.[k] ?? '—'))}</div>
        <div class="muted"><strong>${esc(k)}:</strong> ${esc(typeof b.eng?.[k] === 'object' ? JSON.stringify(b.eng[k]) : (b.eng?.[k] ?? '—'))}</div>
      </div>`).join('')}`;
    }
    if (b.kind === 'table_single') return `${head}${renderTable(b.rows)}`;
    if (b.kind === 'list_single') {
      return `${head}<ul style="margin:0;padding-left:18px;">${(b.items || []).map((x) => `<li>${esc(x)}</li>`).join('')}</ul>`;
    }
    return `${head}<div style="white-space:pre-wrap;padding:4px 0;">${esc(b.text || '')}</div>`;
  };

  return `
    <div class="readable-doc">
      <div class="readable-title-card">
        <div class="micro-tag" style="margin-bottom:6px;">
          ${esc(comp.company_full_name_rus || 'Организация не указана')} · Шаблон: ${esc(meta.master_title || 'не задан')} · Язык: ${esc(meta.language || 'не задан')}
        </div>
        <div style="font:800 19px/1.2 var(--font-display);color:var(--ink-heading);margin-bottom:4px;">
          ${esc(meta.document_name_rus || 'Документ')} · <span class="mono" style="color:var(--brand-ember-text);">${esc(meta.document_designation || 'Без шифра')}</span>
        </div>
        <div class="muted" style="font-size:13px;margin-bottom:10px;">${esc(meta.document_name_eng || '')}</div>
        <div class="bi-row" style="border-top:1px solid var(--border-subtle);padding-top:8px;">
          <div>
            <div><strong>Изделие:</strong> ${esc([unit.product_name_rus, unit.product_brand, unit.product_model].filter(Boolean).join(' · ') || '—')}</div>
            <div><strong>Система:</strong> ${esc(unit.product_system_rus || '—')}</div>
            <div><strong>KKS:</strong> <span class="mono">${esc((unit.kks_code || []).join(', ') || meta.document_kks || '—')}</span></div>
          </div>
          <div class="muted">
            <div><strong>Equipment:</strong> ${esc([unit.product_name_eng, unit.product_brand, unit.product_model].filter(Boolean).join(' · ') || '—')}</div>
            <div><strong>System:</strong> ${esc(unit.product_system_eng || '—')}</div>
            <div><strong>Подписанты:</strong> ${esc([comp.designer_rus, comp.inspector_rus, comp.approver_rus].filter(Boolean).join(' / ') || '—')}</div>
          </div>
        </div>
      </div>

      ${sections.length ? sections.map((sec) => `
        <div class="readable-section">
          <div class="readable-sec-head">
            <span>${esc(sec.title_rus)}</span>
            <span class="sec-eng">${esc(sec.title_eng || '')}</span>
          </div>
          ${sec.blocks.map(renderBlock).join('')}
        </div>`).join('') : `
        <div class="empty-state">Контент разделов пока пуст. Перейдите на вкладку «JSON (исходник)» и заполните разделы.</div>`}
    </div>`;
}
