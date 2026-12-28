import { $, $$, esc, ICONS } from '../core/utils.js';
import { api } from '../core/api/index.js';
import { toast } from './toast.js';
import { openModal, closeModal } from './modal.js';

/**
 * Умный импорт общих блоков изделия из файла или текста JSON
 * (автораспознавание карточки изделия, ПС, РЭ, ЗИК, МК, ЗК).
 */
export function openEquipmentImportModal(eq, onApplied) {
  let parsedPayload = null;
  let previewData = null;

  openModal({
    eyebrow: `ИМПОРТ ОБЩИХ ДАННЫХ · #${eq.id}`,
    title: `Загрузить данные в «${eq.name_rus}»`,
    html: `
      <form id="frmEqSmartImp" style="display:flex;flex-direction:column;gap:12px;">
        <div class="muted" style="font-size:12.5px;">
          Поддерживаются: экспорт карточки изделия, готовый JSON Паспорта (ПС), Руководства (РЭ), Ведомости ЗИП (ЗИК) и Норм расхода (МК/ЗК).
          Импортируются только <strong>общие блоки</strong>, используемые в нескольких документах.
        </div>

        <div class="field">
          <label>Загрузить файл (.json)</label>
          <input class="input" type="file" id="inpEqImpFile" accept=".json,.md,application/json" />
        </div>

        <div class="field">
          <label>Или вставьте JSON вручную</label>
          <textarea class="textarea mono" id="taEqImpJson" style="min-height:110px;" placeholder='{"technical_data": {...}, "materials": {...}}'></textarea>
        </div>

        <div class="actions-row">
          <button type="button" class="btn btn-sm btn-pine" id="btnEqImpAnalyze">Распознать блоки</button>
          <span class="mono muted" id="lblEqImpHint" style="font-size:11.5px;"></span>
        </div>

        <div id="eqImpPreviewBox" hidden style="display:flex;flex-direction:column;gap:10px;"></div>

        <div class="modal-foot">
          <button type="button" class="btn btn-ghost" id="btnEqImpCancel">Отмена</button>
          <button type="submit" class="btn btn-primary" id="btnEqImpApply" disabled>${ICONS.ADD} Импортировать выбранные</button>
        </div>
      </form>`,
    onMount(m) {
      const box = $('#eqImpPreviewBox', m);
      const applyBtn = $('#btnEqImpApply', m);
      const hintLbl = $('#lblEqImpHint', m);

      const runPreview = async (rawText) => {
        const clean = (rawText || '').trim();
        if (!clean) {
          parsedPayload = null;
          previewData = null;
          box.hidden = true;
          applyBtn.disabled = true;
          return;
        }
        try {
          parsedPayload = JSON.parse(clean);
        } catch (err) {
          parsedPayload = null;
          previewData = null;
          box.hidden = true;
          applyBtn.disabled = true;
          toast(`Невалидный JSON: ${err.message}`, 'err');
          return;
        }

        try {
          hintLbl.textContent = 'Анализ структуры...';
          previewData = await api.previewEquipmentImport(eq.id, parsedPayload);
          hintLbl.textContent = `Формат: ${previewData.detected_format_label}`;
          renderPreviewBox();
        } catch (err) {
          hintLbl.textContent = '';
          box.hidden = true;
          applyBtn.disabled = true;
          toast(err.message, 'err');
        }
      };

      const renderPreviewBox = () => {
        const mods = previewData?.modules || [];
        box.hidden = false;
        if (!mods.length) {
          applyBtn.disabled = true;
          box.innerHTML = `
            <div class="kpi-box warn" style="font-size:12.5px;">
              ${esc((previewData?.warnings || ['В файле не найдено общих блоков изделия.']).join(' '))}
            </div>`;
          return;
        }

        applyBtn.disabled = false;
        box.innerHTML = `
          <div class="glass-subpanel" style="padding:10px 12px;display:flex;flex-direction:column;gap:8px;">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
              <span class="micro-tag">НАЙДЕННЫЕ ОБЩИЕ БЛОКИ (${mods.length})</span>
              <span class="badge badge-info">${esc(previewData.detected_format_label)}</span>
            </div>

            ${mods.map((mod) => `
              <label style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:6px 8px;border-radius:10px;border:1px solid var(--border-subtle);cursor:pointer;">
                <span style="display:flex;align-items:center;gap:8px;">
                  <input type="checkbox" class="eq-imp-chk" value="${esc(mod.key)}" checked />
                  <strong>${esc(mod.title_rus)}</strong>
                  <span class="mono muted" style="font-size:11.5px;">(${mod.entries_count} зап.)</span>
                </span>
                <span class="actions-row">
                  <span class="badge" style="font-size:10.5px;">${esc((mod.used_in || []).join(' · '))}</span>
                  ${mod.already_filled
                    ? '<span class="badge badge-warn">Уже заполнен</span>'
                    : '<span class="badge badge-ok">Новый</span>'}
                </span>
              </label>`).join('')}

            <div style="display:flex;gap:14px;flex-wrap:wrap;padding-top:4px;font-size:12.5px;">
              <label style="display:flex;align-items:center;gap:6px;cursor:pointer;">
                <input type="radio" name="imp_mode" value="fill_empty" checked /> Заполнить только пустые блоки
              </label>
              <label style="display:flex;align-items:center;gap:6px;cursor:pointer;">
                <input type="radio" name="imp_mode" value="replace" /> Заменить выбранные блоки
              </label>
            </div>

            ${previewData.skipped_single_doc_sections?.length ? `
              <div class="muted" style="font-size:11.5px;">
                Разделы конкретного документа пропущены (остаются в документе): <span class="mono">${esc(previewData.skipped_single_doc_sections.join(', '))}</span>
              </div>` : ''}
          </div>`;
      };

      $('#btnEqImpCancel', m).addEventListener('click', closeModal);
      $('#inpEqImpFile', m).addEventListener('change', async (e) => {
        const f = e.target.files?.[0];
        if (!f) return;
        const text = await f.text();
        $('#taEqImpJson', m).value = text;
        await runPreview(text);
      });
      $('#btnEqImpAnalyze', m).addEventListener('click', () => runPreview($('#taEqImpJson', m).value));
      $('#frmEqSmartImp', m).addEventListener('submit', async (e) => {
        e.preventDefault();
        if (!parsedPayload) return;
        const selected = $$('.eq-imp-chk:checked', m).map((cb) => cb.value);
        if (!selected.length) { toast('Выберите хотя бы один блок для импорта', 'warn'); return; }
        const mode = m.querySelector('input[name="imp_mode"]:checked')?.value || 'fill_empty';
        try {
          const res = await api.applyEquipmentImport(eq.id, {
            payload: parsedPayload,
            selected_modules: selected,
            mode,
          });
          closeModal();
          const skipMsg = res.skipped_existing_modules?.length
            ? ` · Пропущено (уже заполнены): ${res.skipped_existing_modules.length}` : '';
          toast(`Импортировано блоков: ${res.applied_modules.length}${skipMsg}`);
          await onApplied?.(res);
        } catch (err) { toast(err.message, 'err'); }
      });
    },
  });
}
