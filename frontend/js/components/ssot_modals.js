import { $, $$, esc, ICONS } from '../core/utils.js';
import { api } from '../core/api/index.js';
import { toast } from './toast.js';
import { openModal, closeModal } from './modal.js';

const OVERRIDABLE_PATH_PRESETS = [
  { path: 'unit.technical_data', label: 'Технические характеристики (unit.technical_data)' },
  { path: 'unit.materials', label: 'Составные части и материалы (unit.materials)' },
  { path: 'unit.spare_parts', label: 'Запасные части ЗИП (unit.spare_parts)' },
  { path: 'unit.repair_materials', label: 'Расходные материалы (unit.repair_materials)' },
  { path: 'unit.tools', label: 'Инструмент и СИ (unit.tools)' },
  { path: 'company.designer_rus', label: 'Разработал (РУС)' },
  { path: 'company.inspector_rus', label: 'Проверил (РУС)' },
  { path: 'company.norm_control_rus', label: 'Н. контр. (РУС)' },
  { path: 'company.approver_rus', label: 'Утвердил (РУС)' },
];

export function renderDriftBadge(driftStatus, isImmutable = false) {
  const st = String(driftStatus || 'synced').toLowerCase();
  if (st === 'drifted') {
    const lbl = isImmutable ? 'Устарело · ГОСТ 2.051' : 'Обновлён эталон';
    return `<span class="badge badge-err" title="Эталонные данные изделия или справочников изменились после последней сборки">${lbl}</span>`;
  }
  if (st === 'soft_drift') {
    return `<span class="badge badge-warn" title="Изменились локальные или ссылочные данные документа">Есть уточнения</span>`;
  }
  return `<span class="badge badge-ok" title="Документ синхронизирован с карточкой изделия и справочниками">Актуально</span>`;
}

export function renderScopeBadge(scope) {
  if (scope === 'ssot_locked') return `<span class="badge badge-info">Эталон</span>`;
  if (scope === 'inherited_overridable') return `<span class="badge badge-warn">Локальная правка</span>`;
  return `<span class="badge">Документ</span>`;
}

function fmtVal(val) {
  if (val === null || val === undefined || val === '') return '—';
  if (typeof val === 'string') return val;
  try { return JSON.stringify(val, null, 0); } catch { return String(val); }
}

export async function openDriftDiffModal({
  docId,
  versionId,
  designation = '',
  onCreateVersion = null,
  onRebuild = null,
}) {
  let diff;
  try {
    diff = await api.getDriftDiff(docId, versionId);
  } catch (err) {
    toast(err.message, 'err');
    return;
  }

  const items = diff.items || [];
  const hashOld = diff.rendered_context_hash ? `${diff.rendered_context_hash.slice(0, 12)}…` : 'нет сборки';
  const hashNew = diff.current_context_hash ? `${diff.current_context_hash.slice(0, 12)}…` : '—';

  openModal({
    eyebrow: `СРАВНЕНИЕ С ЭТАЛОНОМ · #${docId} · v${diff.version_num}`,
    title: `Что изменилось: ${designation || `Документ #${docId}`}`,
    html: `
      <div style="display:flex;flex-direction:column;gap:12px;">
        <div class="glass-subpanel" style="padding:10px 12px;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
          <div class="actions-row">
            ${renderDriftBadge(diff.drift_status, diff.is_immutable)}
            <span class="badge mono">Обязательных: ${diff.blocking_count}</span>
            <span class="badge mono">Информ.: ${diff.warning_count}</span>
            ${diff.builder_changed ? '<span class="badge badge-warn">Обновлён сборщик</span>' : ''}
          </div>
          <div class="mono muted" style="font-size:11.5px;">
            Сборка: ${esc(hashOld)} → Текущий: ${esc(hashNew)}
          </div>
        </div>

        ${diff.is_immutable && diff.drift_status !== 'synced' ? `
          <div class="kpi-box warn" style="font-size:12.5px;">
            Версия <strong>v${diff.version_num}</strong> (${esc(diff.status)}) защищена по ГОСТ 2.051 и не перезаписывается на месте.
            Чтобы применить обновлённые данные изделия, создайте новую версию <strong>v${diff.version_num + 1}</strong> в статусе Черновик.
          </div>` : ''}

        ${!diff.has_baseline ? `
          <div class="kpi-box" style="font-size:12.5px;">
            Для этой версии ещё не выполнялась сборка DOCX/PDF. После первой генерации здесь появятся точные отличия по полям.
          </div>` : ''}

        ${diff.blocked_overrides?.length ? `
          <div class="kpi-box err" style="font-size:12.5px;">
            В JSON документа проигнорированы правки базовых полей эталона:
            <span class="mono">${esc(diff.blocked_overrides.join(', '))}</span>
          </div>` : ''}

        ${items.length ? `
          <div style="max-height:360px;overflow-y:auto;display:flex;flex-direction:column;gap:8px;padding-right:2px;">
            ${items.map((it) => `
              <div class="lint-item ${it.severity === 'blocking' ? 'is-err' : ''}" style="padding:9px 11px;">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:5px;">
                  <div class="actions-row">
                    ${renderScopeBadge(it.scope)}
                    <span class="mono" style="font-weight:700;font-size:12.5px;color:var(--ink-heading);">${esc(it.field_path)}</span>
                  </div>
                  <span class="mono muted" style="font-size:11px;">Источник: ${esc(it.source)}</span>
                </div>
                <div style="display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:8px;font-size:12px;">
                  <div class="glass-subpanel" style="padding:6px 8px;">
                    <div class="micro-tag" style="margin-bottom:2px;">БЫЛО В ДОКУМЕНТЕ</div>
                    <div class="mono" style="word-break:break-word;opacity:0.85;">${esc(fmtVal(it.old_value))}</div>
                  </div>
                  <div class="glass-subpanel" style="padding:6px 8px;border-color:var(--sem-ok-border);">
                    <div class="micro-tag" style="margin-bottom:2px;">СТАЛО В ЭТАЛОНЕ</div>
                    <div class="mono" style="word-break:break-word;color:var(--ink-heading);">${esc(fmtVal(it.new_value))}</div>
                  </div>
                </div>
              </div>`).join('')}
          </div>` : `
          <div class="empty-state" style="padding:20px;">
            Отличий относительно последней сборки документа не обнаружено.
          </div>`}

        <div class="modal-foot">
          <button type="button" class="btn btn-ghost" id="btnCloseDiff">Закрыть</button>
          ${diff.is_immutable && onCreateVersion ? `
            <button type="button" class="btn btn-pine" id="btnDiffNewVer">${ICONS.ADD} Создать v${diff.version_num + 1} (Черновик)</button>` : ''}
          ${!diff.is_immutable && onRebuild ? `
            <button type="button" class="btn btn-ember" id="btnDiffRebuild">▶ Пересобрать</button>` : ''}
        </div>
      </div>`,
    onMount(m) {
      $('#btnCloseDiff', m).addEventListener('click', closeModal);
      $('#btnDiffNewVer', m)?.addEventListener('click', async () => { closeModal(); await onCreateVersion(); });
      $('#btnDiffRebuild', m)?.addEventListener('click', async () => { closeModal(); await onRebuild(); });
    },
  });
}

function parseOverrideInputValue(raw) {
  const s = String(raw ?? '').trim();
  if (!s) return '';
  if (
    (s.startsWith('{') && s.endsWith('}'))
    || (s.startsWith('[') && s.endsWith(']'))
    || s === 'true' || s === 'false' || s === 'null'
    || /^-?\d+(\.\d+)?$/.test(s)
  ) {
    try { return JSON.parse(s); } catch { return s; }
  }
  return s;
}

export async function openOverridesModal({
  docId,
  versionId,
  versionNum = 1,
  isReadonly = false,
  onChanged = null,
}) {
  let overrides = [];
  let report = null;
  try {
    [overrides, report] = await Promise.all([
      api.listVersionOverrides(docId, versionId),
      api.getResolutionReport(docId, versionId).catch(() => null),
    ]);
  } catch (err) {
    toast(err.message, 'err');
    return;
  }

  const activeList = overrides.filter((o) => o.is_active);
  openModal({
    eyebrow: `ЛОКАЛЬНЫЕ ПРАВКИ ВЕРСИИ · #${docId} · v${versionNum}`,
    title: 'Локальные уточнения поверх эталона',
    html: `
      <div style="display:flex;flex-direction:column;gap:12px;">
        <div class="muted" style="font-size:12.5px;">
          Базовые поля <span class="badge badge-info">Эталон</span> (KKS, наименование, обозначение, организация) меняются только в карточке изделия или справочниках.
          Для наследуемых характеристик и подписантов допускается <span class="badge badge-warn">Локальная правка</span> с указанием причины и автора.
        </div>

        ${report?.blocked_overrides?.length ? `
          <div class="kpi-box err" style="font-size:12px;">
            Проигнорированы правки базового эталона в JSON: <strong class="mono">${esc(report.blocked_overrides.join(', '))}</strong>
          </div>` : ''}

        <div class="micro-tag">АКТИВНЫЕ ЛОКАЛЬНЫЕ ПРАВКИ (${activeList.length})</div>
        ${overrides.length ? `
          <div style="max-height:220px;overflow-y:auto;display:flex;flex-direction:column;gap:7px;">
            ${overrides.map((ov) => `
              <div class="glass-subpanel" style="padding:9px 11px;display:flex;justify-content:space-between;align-items:flex-start;gap:10px;">
                <div style="min-width:0;display:flex;flex-direction:column;gap:3px;">
                  <div class="actions-row">
                    <span class="badge badge-warn">Локальная правка</span>
                    <span class="mono" style="font-weight:700;font-size:12.5px;color:var(--ink-heading);">${esc(ov.field_path)}</span>
                  </div>
                  <div class="mono" style="font-size:12px;word-break:break-word;">Значение: ${esc(fmtVal(ov.value_json))}</div>
                  <div class="muted" style="font-size:11.5px;">Причина: ${esc(ov.reason || '—')} · Автор: <strong>${esc(ov.author || '—')}</strong></div>
                </div>
                ${!isReadonly ? `
                  <button type="button" class="btn btn-sm btn-danger" data-del-ov="${ov.id}" title="Удалить правку и вернуть значение из карточки изделия">
                    ↺ Вернуть эталон
                  </button>` : ''}
              </div>`).join('')}
          </div>` : `<div class="empty-state" style="padding:16px;">Локальных правок нет — все данные берутся напрямую из карточки изделия и справочников.</div>`}

        ${!isReadonly ? `
          <form id="frmAddOv" class="form-grid glass-subpanel" style="padding:11px 12px;">
            <div class="micro-tag span-2">ДОБАВИТЬ / ОБНОВИТЬ ЛОКАЛЬНУЮ ПРАВКУ</div>
            <div class="field span-2">
              <label>Быстрый выбор наследуемого параметра</label>
              <select class="select" id="selOvPreset">
                <option value="">— Выберите параметр или введите путь вручную —</option>
                ${OVERRIDABLE_PATH_PRESETS.map((p) => `<option value="${esc(p.path)}">${esc(p.label)}</option>`).join('')}
              </select>
            </div>
            <div class="field span-2">
              <label>Путь параметра *</label>
              <input class="input mono" name="field_path" id="inpOvPath" required placeholder="unit.technical_data.rus..." />
            </div>
            <div class="field span-2">
              <label>Значение (текст или JSON) *</label>
              <textarea class="textarea mono" name="value" required style="min-height:64px;" placeholder='20 МПа или {"pressure": "20 МПа"}'></textarea>
            </div>
            <div class="field"><label>Причина *</label><input class="input" name="reason" required placeholder="Уточнение по договору" /></div>
            <div class="field"><label>Автор *</label><input class="input" name="author" required placeholder="Волков Е.А." /></div>
            <div class="modal-foot span-2" style="margin-top:4px;">
              <button type="button" class="btn btn-ghost" id="btnCloseOv">Закрыть</button>
              <button type="submit" class="btn btn-primary">${ICONS.ADD} Сохранить правку</button>
            </div>
          </form>` : `
          <div class="modal-foot"><button type="button" class="btn btn-ghost" id="btnCloseOv">Закрыть</button></div>`}
      </div>`,
    onMount(m) {
      $('#btnCloseOv', m).addEventListener('click', closeModal);
      $('#selOvPreset', m)?.addEventListener('change', (e) => {
        if (e.target.value) $('#inpOvPath', m).value = e.target.value;
      });
      $$('[data-del-ov]', m).forEach((btn) => btn.addEventListener('click', async () => {
        try {
          await api.deleteVersionOverride(docId, versionId, Number(btn.dataset.delOv));
          toast('Параметр возвращён к эталонному значению');
          await onChanged?.();
          openOverridesModal({ docId, versionId, versionNum, isReadonly, onChanged });
        } catch (err) { toast(err.message, 'err'); }
      }));
      $('#frmAddOv', m)?.addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = Object.fromEntries(new FormData(e.target).entries());
        try {
          await api.upsertVersionOverride(docId, versionId, {
            field_path: fd.field_path.trim(),
            value: parseOverrideInputValue(fd.value),
            reason: fd.reason.trim(),
            author: fd.author.trim(),
            is_active: true,
          });
          toast('Локальная правка сохранена');
          await onChanged?.();
          openOverridesModal({ docId, versionId, versionNum, isReadonly, onChanged });
        } catch (err) { toast(err.message, 'err'); }
      });
    },
  });
}
