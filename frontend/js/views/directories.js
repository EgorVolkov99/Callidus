import { $, $$, esc, ICONS } from '../core/utils.js';
import { state, SIGNER_ROLES, getIssuers } from '../core/state.js';
import { api } from '../core/api/index.js';
import { reloadReferenceData } from '../core/bootstrap.js';
import { toast } from '../components/toast.js';
import { openModal, closeModal } from '../components/modal.js';
import { mountGliders, activateTrackButton } from '../components/seg_glider.js';
import { renderDataTable } from '../components/data_table.js';

export async function viewDirectories(root, initialTab = 'orgs') {
  let currentTab = initialTab;
  await reloadReferenceData();
  const signers = await api.listSigners();
  const orgMap = Object.fromEntries(state.organizations.map((o) => [o.id, o]));

  root.innerHTML = `
    <div class="page-head">
      <div>
        <div class="micro-tag">06 · СПРАВОЧНИКИ СИСТЕМЫ</div>
        <h1 class="page-title">Справочники</h1>
        <p class="page-sub">Выпускающие организации, изготовители, поставщики, подписанты штампов и стандарты</p>
      </div>
    </div>

    <div class="seg-track sub-tabs" id="dirTabs">
      <span class="seg-glider"></span>
      <button type="button" class="${currentTab === 'orgs' ? 'is-active' : ''}" data-dirtab="orgs">Организации (${state.organizations.length})</button>
      <button type="button" class="${currentTab === 'signers' ? 'is-active' : ''}" data-dirtab="signers">Подписанты (${signers.length})</button>
      <button type="button" class="${currentTab === 'types' ? 'is-active' : ''}" data-dirtab="types">Типы и шаблоны</button>
    </div>

    <div id="dirContent"></div>`;

  mountGliders(root);

  const renderDirTab = (tab) => {
    currentTab = tab;
    const box = $('#dirContent', root);
    if (tab === 'orgs') {
      renderDataTable(box, {
        rows: state.organizations,
        toolbarLeftHtml: `<span class="micro-tag">ОРГАНИЗАЦИИ (${state.organizations.length})</span>`,
        createRow: { label: 'Новая организация', onClick: () => showOrgModal(null, () => viewDirectories(root, 'orgs')) },
        emptyText: 'Справочник организаций пуст.',
        columns: [
          { label: 'Наименование (РУС / ENG)', render: (o) => `<strong>${esc(o.short_name_rus || o.full_name_rus)}</strong><div class="muted" style="font-size:12px;">${esc(o.full_name_rus)}</div>` },
          { label: 'Код', cls: 'mono muted', render: (o) => esc(o.org_code || '—') },
          {
            label: 'Роли', render: (o) => `<div class="actions-row">
              ${o.is_issuer ? `<span class="badge ${o.is_default_issuer ? 'badge-ok' : 'badge-info'}">Выпускающая${o.is_default_issuer ? ' ★' : ''}</span>` : ''}
              ${o.is_manufacturer ? `<span class="badge">Изготовитель</span>` : ''}
              ${o.is_supplier ? `<span class="badge badge-warn">Поставщик</span>` : ''}
            </div>`,
          },
          {
            label: '', cls: 'cell-actions', render: (o) => `<div class="actions-row">
              <button type="button" class="btn btn-sm btn-ghost btn-sym" data-edit-org="${o.id}" title="Изменить">${ICONS.EDIT}</button>
              <button type="button" class="btn btn-sm btn-danger btn-sym" data-del-org="${o.id}" title="Удалить">${ICONS.DEL}</button>
            </div>`,
          },
        ],
        onAfterRender(wrap) {
          $$('[data-edit-org]', wrap).forEach((b) => b.addEventListener('click', () => showOrgModal(state.organizations.find((x) => x.id === Number(b.dataset.editOrg)), () => viewDirectories(root, 'orgs'))));
          $$('[data-del-org]', wrap).forEach((b) => b.addEventListener('click', async () => {
            if (!confirm('Удалить организацию?')) return;
            try { await api.deleteOrganization(b.dataset.delOrg); toast('Удалено'); viewDirectories(root, 'orgs'); }
            catch (e) { toast(e.message, 'err'); }
          }));
        },
      });
    } else if (tab === 'signers') {
      renderDataTable(box, {
        rows: signers,
        toolbarLeftHtml: `<span class="micro-tag">ПОДПИСАНТЫ (${signers.length})</span>`,
        createRow: { label: 'Новый подписант', onClick: () => showSignerModal(null, () => viewDirectories(root, 'signers')) },
        emptyText: 'Подписантов пока нет.',
        columns: [
          { label: 'Организация', render: (s) => orgMap[s.organization_id] ? esc(orgMap[s.organization_id].short_name_rus || orgMap[s.organization_id].full_name_rus) : '<span class="muted">Общий</span>' },
          { label: 'Роль', render: (s) => `<span class="badge ${s.is_default_for_role ? 'badge-ok' : ''}">${esc(SIGNER_ROLES[s.role] || s.role)}${s.is_default_for_role ? ' ★' : ''}</span>` },
          { label: 'Фамилия (РУС / ENG)', render: (s) => `<strong>${esc(s.last_name_rus)} ${esc(s.initials_rus)}</strong><div class="muted" style="font-size:12px;">${esc(s.last_name_eng)} ${esc(s.initials_eng)}</div>` },
          { label: 'PNG-подпись', cls: 'mono muted', render: (s) => `<span style="font-size:12px;">${esc(s.signature_filename || '—')}</span>` },
          {
            label: '', cls: 'cell-actions', render: (s) => `<div class="actions-row">
              <button type="button" class="btn btn-sm btn-ghost btn-sym" data-edit-sig="${s.id}" title="Изменить">${ICONS.EDIT}</button>
              <button type="button" class="btn btn-sm btn-danger btn-sym" data-del-sig="${s.id}" title="Удалить">${ICONS.DEL}</button>
            </div>`,
          },
        ],
        onAfterRender(wrap) {
          $$('[data-edit-sig]', wrap).forEach((b) => b.addEventListener('click', () => showSignerModal(signers.find((x) => x.id === Number(b.dataset.editSig)), () => viewDirectories(root, 'signers'))));
          $$('[data-del-sig]', wrap).forEach((b) => b.addEventListener('click', async () => {
            if (!confirm('Удалить подписанта?')) return;
            try { await api.deleteSigner(b.dataset.delSig); toast('Удалено'); viewDirectories(root, 'signers'); }
            catch (e) { toast(e.message, 'err'); }
          }));
        },
      });
    } else {
      renderDataTable(box, {
        rows: state.docTypes,
        toolbarLeftHtml: `<span class="micro-tag">ШАБЛОНЫ:</span> ${state.templates.masters.map((m) => `<span class="badge badge-ok">${esc(m)}</span>`).join('')} <span class="micro-tag">ЯЗЫКИ:</span> ${state.templates.languages.map((l) => `<span class="badge badge-info">${esc(l)}</span>`).join('')}`,
        columns: [
          { label: 'Код', cls: 'mono', render: (dt) => `<strong>${esc(dt.code)}</strong>` },
          { label: 'Метка', render: (dt) => `<span class="badge badge-info">${esc(dt.short_label)}</span>` },
          { label: 'Наименование', render: (dt) => esc(dt.default_name_rus) },
          { label: 'Стандарт', cls: 'mono muted', render: (dt) => `<span style="font-size:12px;">${esc(dt.standard)}</span>` },
          { label: 'Групповой', cls: 'mono', render: (dt) => dt.is_group_supported ? 'Да' : 'Нет' },
        ],
      });
    }
  };

  $$('[data-dirtab]', root).forEach((b) => b.addEventListener('click', () => { activateTrackButton($('#dirTabs', root), b); renderDirTab(b.dataset.dirtab); }));
  renderDirTab(currentTab);
}

function showOrgModal(existing, onDone) {
  const o = existing || { is_issuer: true };
  openModal({
    eyebrow: existing ? `ОРГАНИЗАЦИЯ #${o.id}` : 'НОВАЯ ОРГАНИЗАЦИЯ',
    title: existing ? 'Изменить организацию' : 'Добавить организацию',
    html: `
      <form id="frmOrg" class="form-grid">
        <div class="field span-2"><label>Полное наименование (РУС) *</label><input class="input" name="full_name_rus" required value="${esc(o.full_name_rus || '')}" /></div>
        <div class="field span-2"><label>Полное наименование (ENG)</label><input class="input" name="full_name_eng" value="${esc(o.full_name_eng || '')}" /></div>
        <div class="field"><label>Краткое (РУС)</label><input class="input" name="short_name_rus" value="${esc(o.short_name_rus || '')}" /></div>
        <div class="field"><label>Краткое (ENG)</label><input class="input" name="short_name_eng" value="${esc(o.short_name_eng || '')}" /></div>
        <div class="field"><label>Код</label><input class="input mono" name="org_code" value="${esc(o.org_code || '')}" /></div>
        <div class="field"><label>Примечание</label><input class="input" name="notes" value="${esc(o.notes || '')}" /></div>
        <div class="field span-2" style="gap:6px;">
          <label style="display:flex;align-items:center;gap:8px;text-transform:none;font:500 13px var(--font-sans);color:var(--ink-heading);"><input type="checkbox" name="is_issuer" ${o.is_issuer ? 'checked' : ''} /> Выпускающая</label>
          <label style="display:flex;align-items:center;gap:8px;text-transform:none;font:500 13px var(--font-sans);color:var(--ink-heading);"><input type="checkbox" name="is_default_issuer" ${o.is_default_issuer ? 'checked' : ''} /> Выпускающая по умолчанию</label>
          <label style="display:flex;align-items:center;gap:8px;text-transform:none;font:500 13px var(--font-sans);color:var(--ink-heading);"><input type="checkbox" name="is_manufacturer" ${o.is_manufacturer ? 'checked' : ''} /> Изготовитель</label>
          <label style="display:flex;align-items:center;gap:8px;text-transform:none;font:500 13px var(--font-sans);color:var(--ink-heading);"><input type="checkbox" name="is_supplier" ${o.is_supplier ? 'checked' : ''} /> Поставщик</label>
        </div>
        <div class="modal-foot span-2"><button type="button" class="btn btn-ghost" id="cOrg">Отмена</button><button type="submit" class="btn btn-primary">Сохранить</button></div>
      </form>`,
    onMount(m) {
      $('#cOrg', m).addEventListener('click', closeModal);
      $('#frmOrg', m).addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        const body = {
          full_name_rus: fd.get('full_name_rus'), full_name_eng: fd.get('full_name_eng') || '',
          short_name_rus: fd.get('short_name_rus') || '', short_name_eng: fd.get('short_name_eng') || '',
          org_code: fd.get('org_code') || '', notes: fd.get('notes') || '',
          is_issuer: fd.has('is_issuer'), is_default_issuer: fd.has('is_default_issuer'),
          is_manufacturer: fd.has('is_manufacturer'), is_supplier: fd.has('is_supplier'),
        };
        try {
          if (existing) await api.updateOrganization(existing.id, body); else await api.createOrganization(body);
          closeModal(); toast('Сохранено'); onDone?.();
        } catch (err) { toast(err.message, 'err'); }
      });
    },
  });
}

function showSignerModal(existing, onDone) {
  const s = existing || { role: 'designer', is_default_for_role: true };
  const issuers = getIssuers();
  openModal({
    eyebrow: existing ? `ПОДПИСАНТ #${s.id}` : 'НОВЫЙ ПОДПИСАНТ',
    title: existing ? 'Изменить подписанта' : 'Добавить подписанта',
    html: `
      <form id="frmSig" class="form-grid">
        <div class="field span-2"><label>Организация</label>
          <select class="select" name="organization_id">
            <option value="">— Общий —</option>
            ${issuers.map((o) => `<option value="${o.id}" ${String(s.organization_id) === String(o.id) ? 'selected' : ''}>${esc(o.short_name_rus || o.full_name_rus)}</option>`).join('')}
          </select>
        </div>
        <div class="field"><label>Фамилия (РУС) *</label><input class="input" name="last_name_rus" required value="${esc(s.last_name_rus || '')}" /></div>
        <div class="field"><label>Фамилия (ENG)</label><input class="input" name="last_name_eng" value="${esc(s.last_name_eng || '')}" /></div>
        <div class="field"><label>Инициалы (РУС)</label><input class="input" name="initials_rus" value="${esc(s.initials_rus || '')}" /></div>
        <div class="field"><label>Инициалы (ENG)</label><input class="input" name="initials_eng" value="${esc(s.initials_eng || '')}" /></div>
        <div class="field"><label>Роль</label>
          <select class="select" name="role">${Object.entries(SIGNER_ROLES).map(([k, v]) => `<option value="${k}" ${s.role === k ? 'selected' : ''}>${v}</option>`).join('')}</select>
        </div>
        <div class="field"><label>Файл подписи (.png)</label>
          <select class="select mono" name="signature_filename">
            <option value="">— Без PNG —</option>
            ${state.templates.signatures.map((fn) => `<option value="${esc(fn)}" ${s.signature_filename === fn ? 'selected' : ''}>${esc(fn)}</option>`).join('')}
          </select>
        </div>
        <div class="field span-2"><label style="display:flex;align-items:center;gap:8px;text-transform:none;font:500 13px var(--font-sans);color:var(--ink-heading);"><input type="checkbox" name="is_default_for_role" ${s.is_default_for_role ? 'checked' : ''} /> По умолчанию для роли</label></div>
        <div class="modal-foot span-2"><button type="button" class="btn btn-ghost" id="cSig">Отмена</button><button type="submit" class="btn btn-primary">Сохранить</button></div>
      </form>`,
    onMount(m) {
      $('#cSig', m).addEventListener('click', closeModal);
      $('#frmSig', m).addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        const body = {
          organization_id: fd.get('organization_id') ? Number(fd.get('organization_id')) : null,
          last_name_rus: fd.get('last_name_rus'), last_name_eng: fd.get('last_name_eng') || '',
          initials_rus: fd.get('initials_rus') || '', initials_eng: fd.get('initials_eng') || '',
          role: fd.get('role'), signature_filename: fd.get('signature_filename') || null,
          is_default_for_role: fd.has('is_default_for_role'),
        };
        try {
          if (existing) await api.updateSigner(existing.id, body); else await api.createSigner(body);
          closeModal(); toast('Подписант сохранён'); onDone?.();
        } catch (err) { toast(err.message, 'err'); }
      });
    },
  });
}
