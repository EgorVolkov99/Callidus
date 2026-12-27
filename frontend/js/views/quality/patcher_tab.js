import { $, $$, esc } from '../../core/utils.js';
import { api } from '../../core/api/index.js';
import { toast } from '../../components/toast.js';
import { mountGliders, activateTrackButton } from '../../components/seg_glider.js';

const pState = {
  mode: 'set_field',
  selectedDocs: new Set(),
};

export async function renderPatcherTab(box, projectId) {
  const docs = await api.listDocs({ project_id: projectId });
  if (!pState.selectedDocs.size && docs.length) {
    docs.forEach((d) => pState.selectedDocs.add(d.id));
  }

  box.innerHTML = `
    <div class="grid-2" style="align-items:start;">
      <section class="card-well">
        <div class="card-head" style="margin-bottom:10px;">
          <h3 class="card-title">1. Параметры массовой правки поля</h3>
          <div class="seg-track" id="patchModeSeg">
            <span class="seg-glider"></span>
            <button type="button" class="${pState.mode === 'set_field' ? 'is-active' : ''}" data-pmode="set_field">Поле JSON</button>
            <button type="button" class="${pState.mode === 'replace_text' ? 'is-active' : ''}" data-pmode="replace_text">Замена текста</button>
          </div>
        </div>

        <form id="frmPatch" class="form-grid">
          <div class="field span-2" id="pmFieldWrap" ${pState.mode === 'set_field' ? '' : 'hidden'}>
            <div class="form-grid">
              <div class="field span-2"><label>Путь к полю (через точку) *</label><input class="input mono" name="field_path" placeholder="warranties.warranty_period.rus" /></div>
              <div class="field span-2"><label>Новое значение *</label><textarea class="textarea mono" name="field_value" style="min-height:70px;" placeholder="24 месяца с даты ввода в эксплуатацию"></textarea></div>
              <div class="field span-2">
                <label style="display:flex;align-items:center;gap:7px;text-transform:none;font:400 13px var(--font-sans);color:var(--ink-primary);cursor:pointer;">
                  <input type="checkbox" name="parse_as_json" /> Разобрать значение как JSON
                </label>
              </div>
            </div>
          </div>

          <div class="field span-2" id="pmReplaceWrap" ${pState.mode === 'replace_text' ? '' : 'hidden'}>
            <div class="form-grid">
              <div class="field span-2"><label>Найти текст *</label><input class="input" name="find_text" /></div>
              <div class="field span-2"><label>Заменить на</label><input class="input" name="replace_with" /></div>
              <div class="field span-2"><label>Раздел (опц.)</label><input class="input mono" name="section_filter" placeholder="tk_introduction" /></div>
              <div class="field"><label style="display:flex;align-items:center;gap:7px;text-transform:none;font:400 13px var(--font-sans);"><input type="checkbox" name="case_sensitive" /> Регистр</label></div>
              <div class="field"><label style="display:flex;align-items:center;gap:7px;text-transform:none;font:400 13px var(--font-sans);"><input type="checkbox" name="use_regex" /> RegEx</label></div>
            </div>
          </div>

          <div class="field span-2">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;">
              <label>2. Документы проекта (${docs.length})</label>
              <button type="button" class="btn btn-sm btn-ghost" id="btnTogglePatchDocs">✓ Все / Снять</button>
            </div>
            <div class="glass-subpanel" style="max-height:220px;overflow-y:auto;padding:8px;display:flex;flex-direction:column;gap:5px;">
              ${docs.length ? docs.map((d) => `
                <label style="display:flex;align-items:center;gap:8px;text-transform:none;font:400 13px var(--font-sans);color:var(--ink-primary);cursor:pointer;">
                  <input type="checkbox" class="patch-doc-chk" value="${d.id}" ${pState.selectedDocs.has(d.id) ? 'checked' : ''} />
                  <span class="mono">${esc(d.designation || `#${d.id}`)}</span>
                  <span class="badge">${esc(d.doc_type)}</span>
                </label>`).join('') : `<span class="muted" style="font-size:12px;">В проекте нет документов.</span>`}
            </div>
          </div>

          <div class="actions-row span-2" style="margin-top:6px;">
            <button type="button" class="btn btn-pine" id="btnPatchPreview">Предпросмотр Diff</button>
            <button type="button" class="btn btn-ember" id="btnPatchApply">Применить правки</button>
          </div>
        </form>
      </section>

      <section class="card-well">
        <div class="card-head" style="margin-bottom:10px;"><h3 class="card-title">3. Предпросмотр изменений</h3></div>
        <div id="patchResultBox">
          <div class="empty-state">Нажмите «Предпросмотр Diff», чтобы увидеть список изменений до записи в БД.</div>
        </div>
      </section>
    </div>`;

  mountGliders(box);

  $$('[data-pmode]', box).forEach((b) => b.addEventListener('click', () => {
    pState.mode = b.dataset.pmode;
    activateTrackButton($('#patchModeSeg', box), b);
    $('#pmReplaceWrap', box).hidden = pState.mode !== 'replace_text';
    $('#pmFieldWrap', box).hidden = pState.mode !== 'set_field';
  }));
  $$('.patch-doc-chk', box).forEach((cb) => cb.addEventListener('change', () => {
    const id = Number(cb.value);
    if (cb.checked) pState.selectedDocs.add(id); else pState.selectedDocs.delete(id);
  }));
  $('#btnTogglePatchDocs', box).addEventListener('click', () => {
    const allChecked = pState.selectedDocs.size === docs.length && docs.length > 0;
    pState.selectedDocs.clear();
    $$('.patch-doc-chk', box).forEach((cb) => {
      cb.checked = !allChecked;
      if (!allChecked) pState.selectedDocs.add(Number(cb.value));
    });
  });

  const buildPayload = () => {
    const fd = new FormData($('#frmPatch', box));
    const docIds = $$('.patch-doc-chk:checked', box).map((cb) => Number(cb.value));
    let fieldVal = fd.get('field_value') || '';
    if (pState.mode === 'set_field' && fd.has('parse_as_json')) fieldVal = JSON.parse(fieldVal);
    return {
      document_ids: docIds, mode: pState.mode,
      find_text: fd.get('find_text') || '', replace_with: fd.get('replace_with') || '',
      section_filter: fd.get('section_filter') || '',
      case_sensitive: fd.has('case_sensitive'), use_regex: fd.has('use_regex'),
      field_path: fd.get('field_path') || '', field_value: fieldVal,
    };
  };

  const renderPatchReport = (res) => {
    const out = $('#patchResultBox', box);
    if (!res.items.length) {
      out.innerHTML = `<div class="empty-state">Изменений не требуется (проверено: ${res.checked_documents}).</div>`;
      return;
    }
    out.innerHTML = `
      <div class="kpi-box ${res.dry_run ? 'info' : ''}" style="margin-bottom:12px;font-size:13px;">
        <strong>${res.dry_run ? 'ПРЕДПРОСМОТР' : 'ПРИМЕНЕНО'}:</strong> док. <strong>${res.affected_documents}</strong>, замен <strong>${res.total_changes}</strong>.
      </div>
      <div style="display:flex;flex-direction:column;gap:10px;max-height:460px;overflow-y:auto;">
        ${res.items.map((item) => `
          <div class="glass-subpanel" style="padding:10px 12px;">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px;">
              <a class="row-link mono" href="#document/${item.document_id}">${esc(item.designation)}</a>
              <span class="badge badge-info">Замен: ${item.changes_count}</span>
            </div>
            ${item.changes.map((c) => `
              <div style="font-size:12px;margin-top:5px;">
                <div class="mono muted" style="font-size:10.5px;">${esc(c.path)}</div>
                <div class="diff-old">− ${esc(c.old)}</div>
                <div class="diff-new">+ ${esc(c.new)}</div>
              </div>`).join('')}
          </div>`).join('')}
      </div>`;
  };

  $('#btnPatchPreview', box).addEventListener('click', async () => {
    try { renderPatchReport(await api.patcherPreview(buildPayload())); }
    catch (err) { toast(err.message, 'err'); }
  });
  $('#btnPatchApply', box).addEventListener('click', async () => {
    try {
      const payload = buildPayload();
      if (!confirm(`Применить правку к ${payload.document_ids.length} документам?`)) return;
      const res = await api.patcherApply(payload);
      renderPatchReport(res);
      toast(`Применено замен: ${res.total_changes}`);
    } catch (err) { toast(err.message, 'err'); }
  });
}
