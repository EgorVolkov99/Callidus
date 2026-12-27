import { $, esc } from '../core/utils.js';
import { openModal, closeModal } from './modal.js';
import { toast } from './toast.js';

export function openGenerateModal({
  title,
  eyebrow,
  templates,
  issuers,
  defaultZip = true,
  missingFields = [],
  onSubmit,
}) {
  const needTemplate = missingFields.includes('master_title');
  const needLang = missingFields.includes('language');

  openModal({
    eyebrow,
    title,
    html: `
      <form id="frmGenOpt" class="form-grid">
        ${(needTemplate || needLang) ? `
          <div class="kpi-box warn span-2" style="font-size:12.5px;">
            У проекта/документа не заданы базовые параметры (${esc(missingFields.join(', '))}). Выберите их вручную перед запуском генерации.
          </div>` : ''}
        <div class="field">
          <label>Шаблон оформления ${needTemplate ? '*' : ''}</label>
          <select class="select" name="master_title" ${needTemplate ? 'required' : ''}>
            <option value="">${needTemplate ? '— Выберите шаблон —' : 'По настройкам документа / проекта'}</option>
            ${(templates.masters || ['base', 'nikimt']).map((m) => `<option value="${esc(m)}">${esc(m)}</option>`).join('')}
          </select>
        </div>
        <div class="field">
          <label>Язык генерации ${needLang ? '*' : ''}</label>
          <select class="select" name="language" ${needLang ? 'required' : ''}>
            <option value="">${needLang ? '— Выберите язык —' : 'По настройкам документа / проекта'}</option>
            ${(templates.languages || ['rus-eng', 'rus', 'eng']).map((l) => `<option value="${esc(l)}">${esc(l)}</option>`).join('')}
          </select>
        </div>
        <div class="field span-2">
          <label>Выпускающая организация (штампы и подписанты)</label>
          <select class="select" name="issuing_org_id">
            <option value="">По настройкам документа / проекта</option>
            ${issuers.map((o) => `<option value="${o.id}">${esc(o.short_name_rus || o.full_name_rus)}${o.is_default_issuer ? ' (по умолч.)' : ''}</option>`).join('')}
          </select>
        </div>
        <div class="field span-2" style="gap:8px;margin-top:4px;">
          <label>Выходные форматы</label>
          <label style="display:flex;align-items:center;gap:8px;text-transform:none;letter-spacing:0;font:500 13.5px var(--font-sans);color:var(--ink-heading);cursor:pointer;">
            <input type="checkbox" name="need_docx" checked /> Microsoft Word (.docx)
          </label>
          <label style="display:flex;align-items:center;gap:8px;text-transform:none;letter-spacing:0;font:500 13.5px var(--font-sans);color:var(--ink-heading);cursor:pointer;">
            <input type="checkbox" name="need_pdf" checked /> PDF (.pdf) через MS Word COM + SHA-256
          </label>
          <label style="display:flex;align-items:center;gap:8px;text-transform:none;letter-spacing:0;font:500 13.5px var(--font-sans);color:var(--ink-heading);cursor:pointer;">
            <input type="checkbox" name="need_zip" ${defaultZip ? 'checked' : ''} /> Упаковать комплект в ZIP-архив
          </label>
        </div>
        <div class="modal-foot span-2">
          <button type="button" class="btn btn-ghost" id="cGenOpt">Отмена</button>
          <button type="submit" class="btn btn-ember">▶ Поставить в очередь</button>
        </div>
      </form>`,
    onMount(m) {
      $('#cGenOpt', m).addEventListener('click', closeModal);
      $('#frmGenOpt', m).addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        const opts = {
          master_title: fd.get('master_title') || null,
          language: fd.get('language') || null,
          issuing_org_id: fd.get('issuing_org_id') ? Number(fd.get('issuing_org_id')) : null,
          need_docx: fd.has('need_docx'),
          need_pdf: fd.has('need_pdf'),
          need_zip: fd.has('need_zip'),
        };
        try {
          await onSubmit(opts);
          closeModal();
        } catch (err) { toast(err.message, 'err'); }
      });
    },
  });
}
