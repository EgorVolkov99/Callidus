import { $, $$, esc, ICONS } from '../core/utils.js';
import { state, VER_STATUS_LABELS, clearDirtyGuard } from '../core/state.js';
import { api } from '../core/api/index.js';
import { refreshTrashBadge } from '../core/bootstrap.js';
import { toast } from './toast.js';
import { renderDriftBadge, openDriftDiffModal, openOverridesModal } from './ssot_modals.js';
import { openSpreadEquipmentModal } from './doc_spread_modal.js';

function toIsoDate(val) {
  if (!val) return '';
  const s = String(val).trim();
  if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return s;
  const m = s.match(/^(\d{2})\.(\d{2})\.(\d{2,4})$/);
  if (m) {
    const yy = m[3].length === 2 ? `20${m[3]}` : m[3];
    return `${yy}-${m[2]}-${m[1]}`;
  }
  return '';
}

function fmtShortStampDate(iso) {
  if (!iso || !/^\d{4}-\d{2}-\d{2}$/.test(iso)) return '—';
  return `${iso.slice(8, 10)}.${iso.slice(5, 7)}.${iso.slice(2, 4)}`;
}

export function renderDocMetaSidebar(asideEl, {
  doc,
  verDetail,
  eff,
  issuers,
  isReadonly,
  resolutionReport,
  driftDiff,
  overrides,
  isDirtyFn,
  onReload,
  onCreateVersion,
  onTriggerGenerate,
}) {
  const sDates = verDetail.signing_dates || {};
  const activeOverrides = (overrides || []).filter((o) => o.is_active);
  const driftStatus = driftDiff?.drift_status || verDetail.drift_status || 'synced';
  const isImmutable = Boolean(driftDiff?.is_immutable ?? (verDetail.status === 'approved'));
  const diffCount = driftDiff?.items?.length || 0;
  const blockedList = resolutionReport?.blocked_overrides || [];
  const builderLabel = `${verDetail.rendered_builder_backend || 'python_docx'} ${verDetail.rendered_builder_version || '2.2.0'}`;

  const eqGroups = new Map();
  (doc.equipment || []).forEach((item) => {
    const key = item.equipment_id || `${item.name_rus}_${item.model}`;
    if (!eqGroups.has(key)) {
      eqGroups.set(key, {
        equipment_id: item.equipment_id,
        name_rus: item.name_rus,
        kd_designation: item.kd_designation || '',
        brand: item.brand,
        model: item.model,
        kks_items: [],
      });
    }
    eqGroups.get(key).kks_items.push(item.kks_code || `Поз. #${item.project_equipment_id}`);
  });

  asideEl.innerHTML = `
    <section class="card-well">
      <div class="card-head">
        <h2 class="card-title">Эталон и локальные правки</h2>
        ${renderDriftBadge(driftStatus, isImmutable)}
      </div>
      <div style="display:flex;flex-direction:column;gap:8px;font-size:12px;">
        <div style="display:flex;justify-content:space-between;gap:6px;flex-wrap:wrap;">
          <span class="muted">Сборщик: <strong class="mono">${esc(builderLabel)}</strong></span>
          <span class="mono muted" title="Контрольный хэш данных документа">
            #${esc((resolutionReport?.context_hash || doc.current_context_hash || '').slice(0, 10) || '—')}
          </span>
        </div>
        <div class="actions-row">
          <span class="badge badge-info" title="Источник характеристик изделия">Эталон: ${esc(resolutionReport?.sources_used?.unit || 'документ')}</span>
          ${activeOverrides.length
            ? `<span class="badge badge-warn">Локальных правок: ${activeOverrides.length}</span>`
            : `<span class="badge">Локальных правок: 0</span>`}
        </div>
        ${blockedList.length ? `
          <div class="kpi-box err" style="padding:7px 9px;font-size:11.5px;">
            Проигнорированы правки эталона (${blockedList.length}): <span class="mono">${esc(blockedList.join(', '))}</span>
          </div>` : ''}
        <div class="actions-row" style="padding-top:2px;">
          <button type="button" class="btn btn-sm btn-ghost" id="btnSideDiff">Что изменилось (${diffCount})</button>
          <button type="button" class="btn btn-sm btn-ghost" id="btnSideOverrides">Правки (${activeOverrides.length})</button>
          ${driftStatus !== 'synced' && !isImmutable
            ? `<button type="button" class="btn btn-sm btn-ember" id="btnSideRebuild">↻ Пересобрать</button>` : ''}
          ${driftStatus !== 'synced' && isImmutable
            ? `<button type="button" class="btn btn-sm btn-pine" id="btnSideBranchVer">${ICONS.ADD} Новая v${verDetail.version_num + 1}</button>` : ''}
        </div>
      </div>
    </section>

    <section class="card-well">
      <div class="card-head">
        <h2 class="card-title">Версии (ГОСТ 2.051)</h2>
        <span class="micro-tag">${doc.versions.length} ШТ.</span>
      </div>
      <div style="display:flex;flex-direction:column;gap:8px;">
        ${[...doc.versions].reverse().map((v) => `
          <div class="ver-card ${v.id === verDetail.id ? 'is-selected' : ''}" data-switch-ver="${v.id}">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;gap:6px;flex-wrap:wrap;">
              <span class="mono" style="font-weight:700;">v${v.version_num} (Изм. ${v.revision_num}) ${v.id === doc.current_version_id ? '★' : ''}</span>
              <div class="actions-row">
                ${v.drift_status && v.drift_status !== 'synced'
                  ? `<span class="badge ${v.drift_status === 'drifted' ? 'badge-err' : 'badge-warn'}">${v.drift_status === 'drifted' ? 'Устарело' : 'Уточн.'}</span>`
                  : ''}
                <span class="badge ${v.status === 'approved' ? 'badge-ok' : 'badge-info'}">${esc(VER_STATUS_LABELS[v.status] || v.status)}</span>
              </div>
            </div>
            <div class="mono muted" style="font-size:11px;margin-bottom:7px;">
              ${v.page_count ? `Стр.: ${v.page_count} · ` : ''}${v.pdf_sha256 ? `SHA256: ${v.pdf_sha256.slice(0, 10)}…` : 'Не собран'}
            </div>
            <div class="actions-row" onclick="event.stopPropagation()">
              ${v.docx_path ? `<a class="btn btn-sm btn-ghost" href="/api/docs/versions/${v.id}/download/docx">DOCX</a>` : ''}
              ${v.pdf_path ? `<a class="btn btn-sm btn-pine" href="/api/docs/versions/${v.id}/download/pdf">PDF</a>` : ''}
              ${doc.versions.length > 1 ? `<button type="button" class="btn btn-sm btn-danger btn-sym" data-del-ver="${v.id}" title="Удалить версию в корзину">${ICONS.DEL}</button>` : ''}
            </div>
          </div>`).join('')}
      </div>
    </section>

    <section class="card-well">
      <div class="card-head"><h2 class="card-title">Реквизиты и шаблон</h2></div>
      <form id="frmDocMeta" style="display:flex;flex-direction:column;gap:9px;">
        <div class="field"><label>Шифр (обозначение)</label><input class="input mono" name="designation" value="${esc(doc.designation)}" /></div>
        <div class="field"><label>Код KKS документа</label><input class="input mono" name="document_kks" value="${esc(doc.document_kks)}" /></div>
        <div class="field"><label>Инвентарный №</label><input class="input mono" name="inv_num" value="${esc(doc.inv_num || '')}" /></div>
        <div class="field"><label>Наименование (РУС)</label><input class="input" name="title_rus" value="${esc(doc.title_rus)}" /></div>
        <div class="field">
          <label>Шаблон документа ${doc.master_title_override ? '<span class="badge badge-warn">Локально</span>' : '<span class="badge badge-info">Эталон</span>'}</label>
          <select class="select" name="master_title_override">
            <option value="">По задаче / проекту (${esc(eff.master_title_source === 'document' ? 'переопределён' : (eff.master_title || 'не задан'))})</option>
            ${state.templates.masters.map((m) => `<option value="${esc(m)}" ${doc.master_title_override === m ? 'selected' : ''}>${esc(m)}</option>`).join('')}
          </select>
        </div>
        <div class="field">
          <label>Язык ${doc.language_override ? '<span class="badge badge-warn">Локально</span>' : '<span class="badge badge-info">Эталон</span>'}</label>
          <select class="select" name="language_override">
            <option value="">По задаче / проекту (${esc(eff.language_source === 'document' ? 'переопределён' : (eff.language || 'не задан'))})</option>
            ${state.templates.languages.map((l) => `<option value="${esc(l)}" ${doc.language_override === l ? 'selected' : ''}>${esc(l)}</option>`).join('')}
          </select>
        </div>
        <div class="field">
          <label>Выпускающая организация ${doc.issuing_org_override_id ? '<span class="badge badge-warn">Локально</span>' : '<span class="badge badge-info">Эталон</span>'}</label>
          <select class="select" name="issuing_org_override_id">
            <option value="">По задаче / проекту</option>
            ${issuers.map((o) => `<option value="${o.id}" ${String(doc.issuing_org_override_id) === String(o.id) ? 'selected' : ''}>${esc(o.short_name_rus || o.full_name_rus)}</option>`).join('')}
          </select>
        </div>
        <div class="field"><label>Системы на титульнике (РУС, опц.)</label><input class="input" name="system_display_override_rus" value="${esc(doc.system_display_override_rus || '')}" placeholder="Автоупрощение при ≥3 системах" /></div>
        <div class="field"><label>Systems on title (ENG, opt.)</label><input class="input" name="system_display_override_eng" value="${esc(doc.system_display_override_eng || '')}" placeholder="Auto-simplified for ≥3 systems" /></div>

        <div class="glass-subpanel" style="padding:10px 11px;display:flex;flex-direction:column;gap:8px;margin-top:4px;">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;">
            <span class="micro-tag">ДАТЫ ПОДПИСАНИЯ (v${verDetail.version_num})</span>
            ${!isReadonly ? `
              <div class="actions-row">
                <button type="button" class="btn btn-sm btn-ghost" id="btnDatesToday" style="padding:3px 7px;font-size:11px;">Сегодня всем</button>
                <button type="button" class="btn btn-sm btn-ghost" id="btnDatesClear" style="padding:3px 7px;font-size:11px;">Очистить</button>
              </div>` : ''}
          </div>
          <div class="form-grid" style="gap:7px;">
            <div class="field">
              <label>Разработал <span class="mono muted" data-date-preview="design_date">${esc(fmtShortStampDate(toIsoDate(sDates.design_date)))}</span></label>
              <input class="input mono" type="date" name="design_date" value="${esc(toIsoDate(sDates.design_date))}" ${isReadonly ? 'disabled' : ''} />
            </div>
            <div class="field">
              <label>Проверил / Н.контр. <span class="mono muted" data-date-preview="inspection_date">${esc(fmtShortStampDate(toIsoDate(sDates.inspection_date)))}</span></label>
              <input class="input mono" type="date" name="inspection_date" value="${esc(toIsoDate(sDates.inspection_date))}" ${isReadonly ? 'disabled' : ''} />
            </div>
            <div class="field">
              <label>Утвердил <span class="mono muted" data-date-preview="approve_date">${esc(fmtShortStampDate(toIsoDate(sDates.approve_date)))}</span></label>
              <input class="input mono" type="date" name="approve_date" value="${esc(toIsoDate(sDates.approve_date))}" ${isReadonly ? 'disabled' : ''} />
            </div>
            <div class="field">
              <label>Регистрация / Инв. <span class="mono muted" data-date-preview="registration_date">${esc(fmtShortStampDate(toIsoDate(sDates.registration_date)))}</span></label>
              <input class="input mono" type="date" name="registration_date" value="${esc(toIsoDate(sDates.registration_date))}" ${isReadonly ? 'disabled' : ''} />
            </div>
          </div>
          <div class="muted" style="font-size:11px;">В штамп Word подставляется в формате <span class="mono">ДД.ММ.ГГ</span> (например, <span class="mono">24.12.26</span>).</div>
        </div>

        <button type="submit" class="btn btn-sm btn-pine">Сохранить реквизиты</button>
      </form>
    </section>

    <section class="card-well">
      <div class="card-head">
        <div class="actions-row">
          <h2 class="card-title">Оборудование (${doc.equipment.length})</h2>
          <span class="badge badge-info">Эталон</span>
        </div>
        <button type="button" class="btn btn-sm btn-pine btn-sym" id="btnSpreadEq" title="Распространить документ на другие изделия">${ICONS.ADD}</button>
      </div>
      ${eqGroups.size ? `
        <div style="display:flex;flex-direction:column;gap:8px;">
          ${Array.from(eqGroups.values()).map((grp) => `
            <div class="eq-group-card">
              <div class="eq-group-head" data-open-eq-card="${grp.equipment_id || ''}">
                <span>${esc(grp.name_rus)}</span>
                <span class="badge badge-info">${grp.kks_items.length}</span>
              </div>
              ${(grp.kd_designation || grp.model) ? `<div class="mono muted" style="font-size:11.5px;">${esc([grp.kd_designation, grp.brand, grp.model].filter(Boolean).join(' · '))}</div>` : ''}
              <div class="eq-kks-chips">
                ${grp.kks_items.map((kks) => `<span class="badge mono" style="cursor:pointer;" data-open-eq-card="${grp.equipment_id || ''}">${esc(kks)}</span>`).join('')}
              </div>
            </div>`).join('')}
        </div>` : `<div class="muted" style="font-size:12.5px;">Оборудование не привязано</div>`}
    </section>`;

  $('#btnSideDiff', asideEl)?.addEventListener('click', () => openDriftDiffModal({
    docId: doc.id,
    versionId: verDetail.id,
    designation: doc.designation,
    onCreateVersion,
    onRebuild: onTriggerGenerate,
  }));
  $('#btnSideOverrides', asideEl)?.addEventListener('click', () => openOverridesModal({
    docId: doc.id,
    versionId: verDetail.id,
    versionNum: verDetail.version_num,
    isReadonly,
    onChanged: () => onReload(verDetail.id),
  }));
  $('#btnSideRebuild', asideEl)?.addEventListener('click', onTriggerGenerate);
  $('#btnSideBranchVer', asideEl)?.addEventListener('click', onCreateVersion);

  $$('[data-switch-ver]', asideEl).forEach((card) => card.addEventListener('click', () => {
    if (isDirtyFn() && !confirm('Есть несохранённые правки. Переключить версию без сохранения?')) return;
    clearDirtyGuard();
    onReload(Number(card.dataset.switchVer));
  }));
  $$('[data-del-ver]', asideEl).forEach((btn) => btn.addEventListener('click', async () => {
    const vid = Number(btn.dataset.delVer);
    if (!confirm('Переместить эту версию документа в корзину?')) return;
    try {
      const res = await api.deleteDocVersion(doc.id, vid);
      await refreshTrashBadge();
      clearDirtyGuard();
      toast('Версия перемещена в корзину');
      onReload(res.current_version_id);
    } catch (err) { toast(err.message, 'err'); }
  }));

  $$('[data-open-eq-card]', asideEl).forEach((el) => el.addEventListener('click', () => {
    const eqId = Number(el.dataset.openEqCard);
    if (eqId) location.hash = `#equipment/${eqId}`;
  }));
  $('#btnSpreadEq', asideEl)?.addEventListener('click', () =>
    openSpreadEquipmentModal(doc.id, () => onReload(verDetail.id))
  );

  const dateKeys = ['design_date', 'inspection_date', 'approve_date', 'registration_date'];
  const syncDatePreviews = () => {
    dateKeys.forEach((k) => {
      const inp = $(`#frmDocMeta input[name="${k}"]`, asideEl);
      const pv = $(`[data-date-preview="${k}"]`, asideEl);
      if (inp && pv) pv.textContent = fmtShortStampDate(inp.value);
    });
  };
  dateKeys.forEach((k) => $(`#frmDocMeta input[name="${k}"]`, asideEl)?.addEventListener('change', syncDatePreviews));
  $('#btnDatesToday', asideEl)?.addEventListener('click', () => {
    const now = new Date();
    const todayIso = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
    dateKeys.forEach((k) => {
      const inp = $(`#frmDocMeta input[name="${k}"]`, asideEl);
      if (inp) inp.value = todayIso;
    });
    syncDatePreviews();
  });
  $('#btnDatesClear', asideEl)?.addEventListener('click', () => {
    dateKeys.forEach((k) => {
      const inp = $(`#frmDocMeta input[name="${k}"]`, asideEl);
      if (inp) inp.value = '';
    });
    syncDatePreviews();
  });

  $('#frmDocMeta', asideEl).addEventListener('submit', async (e) => {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.target).entries());
    const signingDates = {};
    dateKeys.forEach((k) => { signingDates[k] = body[k] || ''; delete body[k]; });
    body.master_title_override = body.master_title_override || null;
    body.language_override = body.language_override || null;
    body.issuing_org_override_id = body.issuing_org_override_id ? Number(body.issuing_org_override_id) : null;
    body.system_display_override_rus = body.system_display_override_rus || null;
    body.system_display_override_eng = body.system_display_override_eng || null;
    if (!isReadonly) {
      body.signing_dates = signingDates;
      body.version_id = verDetail.id;
    }
    try {
      await api.updateDoc(doc.id, body);
      clearDirtyGuard();
      toast('Реквизиты и даты обновлены');
      onReload(verDetail.id);
    } catch (err) { toast(err.message, 'err'); }
  });
}
