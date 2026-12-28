import { $, $$, esc, ICONS } from '../core/utils.js';
import {
  getManufacturers,
  getSuppliers,
  setDirtyGuard,
  clearDirtyGuard,
} from '../core/state.js';
import { api } from '../core/api/index.js';
import { refreshTrashBadge } from '../core/bootstrap.js';
import { deepClone } from '../core/json_path_ops.js';
import { toast } from '../components/toast.js';
import { openModal, closeModal, openCascadeDeleteModal } from '../components/modal.js';
import { mountGliders, activateTrackButton } from '../components/seg_glider.js';
import { mountMonacoJsonEditor } from '../components/monaco_editor.js';
import { renderEquipmentBlocksEditor } from '../components/equipment_blocks_editor.js';
import { renderEquipmentDocsTab } from '../components/equipment_docs_tab.js';
import { openEquipmentImportModal } from '../components/equipment_import_modal.js';
import { openQueueDrawer } from '../components/queue_drawer.js';

export async function viewEquipmentDetail(root, equipmentId, initialTab = 'blocks') {
  clearDirtyGuard();
  let currentTab = initialTab;
  let monacoHandle = null;

  const [usageRes, impact, schema] = await Promise.all([
    api.getEquipmentUsage(equipmentId),
    api.getEquipmentImpact(equipmentId).catch(() => null),
    api.getEquipmentSchema(),
  ]);
  const eq = usageRes.equipment;
  const mfrs = getManufacturers();
  const sups = getSuppliers();
  const impactItems = impact?.items || [];
  const mutableOutdatedCount = impactItems.filter(
    (it) => !it.is_immutable && (it.drift_status === 'drifted' || it.needs_rebuild)
  ).length;

  const editorState = {
    draftMeta: {
      name_rus: eq.name_rus || '',
      name_eng: eq.name_eng || '',
      brand: eq.brand || '',
      model: eq.model || '',
      manufacturer_id: eq.manufacturer_id ?? null,
      supplier_id: eq.supplier_id ?? null,
      kd_designation: eq.kd_designation || '',
      okpd_code: eq.okpd_code || '',
      notes: eq.notes || '',
    },
    draftData: deepClone(eq.ssot_data || {}),
    rawText: JSON.stringify(eq.ssot_data || {}, null, 2),
    jsonSyntaxError: null,
    isDirty: false,
  };
  setDirtyGuard(() => editorState.isDirty);

  root.innerHTML = `
    <div class="page-head">
      <div>
        <div class="breadcrumbs">
          <a href="#equipment">Оборудование</a><span>/</span><span>#${eq.id}</span>
        </div>
        <h1 class="page-title">${esc(eq.name_rus)}</h1>
        <p class="page-sub">
          ${esc([eq.kd_designation, eq.brand, eq.model].filter(Boolean).join(' · ') || 'Карточка изделия · ГОСТ 2.501')}
        </p>
      </div>
      <div class="doc-action-bar">
        <button type="button" class="btn btn-sm btn-ghost" id="btnEqNbPrompt">Промпт NotebookLM</button>
        <button type="button" class="btn btn-sm btn-pine" id="btnEqSmartImp">↑ Импорт JSON</button>
        <button type="button" class="btn btn-sm btn-ghost" id="btnEqExportJson">↓ Экспорт JSON</button>
        <span class="doc-action-sep" aria-hidden="true"></span>
        <button type="button" class="btn btn-sm btn-primary" id="btnEqSaveAll">Сохранить (Ctrl+S)</button>
        <span class="doc-action-sep" aria-hidden="true"></span>
        <button type="button" class="btn btn-sm btn-danger" id="btnEqDelPage" title="Переместить в корзину">${ICONS.DEL} В корзину</button>
      </div>
    </div>

    <div class="grid-doc-detail">
      <section class="card-well has-hud">
        <span class="hud-tl"></span><span class="hud-br"></span>
        <div class="card-head">
          <div class="seg-track" id="eqDetailTabs">
            <span class="seg-glider"></span>
            <button type="button" class="${currentTab === 'blocks' ? 'is-active' : ''}" data-eqtab="blocks">Общие данные (РУС | ENG)</button>
            <button type="button" class="${currentTab === 'json' ? 'is-active' : ''}" data-eqtab="json">JSON (исходник)</button>
            <button type="button" class="${currentTab === 'docs' ? 'is-active' : ''}" data-eqtab="docs">Документы (${impact?.total_documents || 0})</button>
          </div>
          <div class="actions-row">
            <span class="badge badge-warn" id="eqDirtyBadge" hidden>● Есть правки</span>
            <button type="button" class="btn btn-sm btn-ghost" id="btnEqRevert" hidden>Сбросить</button>
          </div>
        </div>
        <div id="eqTabContent"></div>
      </section>

      <aside style="display:flex;flex-direction:column;gap:14px;">
        <section class="card-well">
          <div class="card-head"><h2 class="card-title">Изображение</h2></div>
          <div class="eq-tile-media" style="border-radius:14px;border:1px solid var(--border-strong);height:170px;">
            ${eq.image_path
              ? `<img src="/api/equipment/${eq.id}/image?t=${Date.now()}" alt="${esc(eq.name_rus)}" />`
              : `<div class="eq-tile-placeholder"><span>Нет фото</span></div>`}
          </div>
          <label class="btn btn-sm btn-ghost" style="width:100%;margin-top:8px;cursor:pointer;">
            Загрузить фото <input type="file" id="inpEqPagePhoto" accept="image/png,image/jpeg,image/webp" hidden />
          </label>
        </section>

        ${impact ? `
          <section class="card-well">
            <div class="card-head">
              <h2 class="card-title">Связанные документы</h2>
              <span class="badge ${impact.drifted_count ? 'badge-err' : 'badge-ok'}">
                ${impact.drifted_count ? `Устарело: ${impact.drifted_count}` : 'Все актуальны'}
              </span>
            </div>
            <div style="display:flex;flex-direction:column;gap:8px;font-size:12.5px;">
              <div class="actions-row">
                <span class="badge">Всего: ${impact.total_documents}</span>
                ${impact.soft_drifted_count ? `<span class="badge badge-warn">Уточнения: ${impact.soft_drifted_count}</span>` : ''}
                ${impact.immutable_drifted_count ? `<span class="badge badge-warn">Утвержд. (ГОСТ 2.051): ${impact.immutable_drifted_count}</span>` : ''}
              </div>
              <button type="button" class="btn btn-sm btn-ember" id="btnEqSideRebuild" ${mutableOutdatedCount ? '' : 'disabled'}>
                ▶ Пересобрать устаревшие (${mutableOutdatedCount})
              </button>
            </div>
          </section>` : ''}

        <section class="card-well">
          <div class="card-head"><h2 class="card-title">Базовые реквизиты</h2></div>
          <form id="frmEqMeta" style="display:flex;flex-direction:column;gap:8px;">
            <div class="field"><label>Наименование (РУС) *</label><input class="input" name="name_rus" required value="${esc(editorState.draftMeta.name_rus)}" /></div>
            <div class="field"><label>Наименование (ENG)</label><input class="input" name="name_eng" value="${esc(editorState.draftMeta.name_eng)}" /></div>
            <div class="field"><label>Бренд</label><input class="input" name="brand" value="${esc(editorState.draftMeta.brand)}" /></div>
            <div class="field"><label>Модель / Типоразмер</label><input class="input mono" name="model" value="${esc(editorState.draftMeta.model)}" /></div>
            <div class="field"><label>Обозначение (КД)</label><input class="input mono" name="kd_designation" value="${esc(editorState.draftMeta.kd_designation)}" /></div>
            <div class="field"><label>Код ОКПД2</label><input class="input mono" name="okpd_code" value="${esc(editorState.draftMeta.okpd_code)}" /></div>
            <div class="field"><label>Изготовитель</label>
              <select class="select" name="manufacturer_id">
                <option value="">— Не выбран —</option>
                ${mfrs.map((o) => `<option value="${o.id}" ${String(editorState.draftMeta.manufacturer_id) === String(o.id) ? 'selected' : ''}>${esc(o.short_name_rus || o.full_name_rus)}</option>`).join('')}
              </select>
            </div>
            <div class="field"><label>Поставщик</label>
              <select class="select" name="supplier_id">
                <option value="">— Не выбран —</option>
                ${sups.map((o) => `<option value="${o.id}" ${String(editorState.draftMeta.supplier_id) === String(o.id) ? 'selected' : ''}>${esc(o.short_name_rus || o.full_name_rus)}</option>`).join('')}
              </select>
            </div>
            <div class="field"><label>Примечания</label><textarea class="textarea" name="notes" style="min-height:60px;">${esc(editorState.draftMeta.notes)}</textarea></div>
            <button type="submit" class="btn btn-sm btn-pine">Сохранить карточку</button>
          </form>
        </section>
      </aside>
    </div>`;

  mountGliders(root);

  const reloadPage = (tab = currentTab) => viewEquipmentDetail(root, equipmentId, tab);

  const markDirty = () => {
    editorState.isDirty = true;
    const b = $('#eqDirtyBadge', root);
    const rv = $('#btnEqRevert', root);
    if (b) b.hidden = false;
    if (rv) rv.hidden = false;
  };

  const readMetaForm = () => {
    const fd = Object.fromEntries(new FormData($('#frmEqMeta', root)).entries());
    return {
      name_rus: (fd.name_rus || '').trim(),
      name_eng: fd.name_eng || '',
      brand: fd.brand || '',
      model: fd.model || '',
      kd_designation: fd.kd_designation || '',
      okpd_code: fd.okpd_code || '',
      notes: fd.notes || '',
      manufacturer_id: fd.manufacturer_id ? Number(fd.manufacturer_id) : null,
      supplier_id: fd.supplier_id ? Number(fd.supplier_id) : null,
    };
  };

  const saveAll = async () => {
    if (editorState.jsonSyntaxError) {
      toast(`Нельзя сохранить: ошибка JSON (${editorState.jsonSyntaxError})`, 'err');
      return;
    }
    const meta = readMetaForm();
    if (!meta.name_rus) {
      toast('Заполните наименование изделия (РУС)', 'err');
      return;
    }
    try {
      await api.updateEquipment(eq.id, { ...meta, ssot_data: editorState.draftData });
      editorState.isDirty = false;
      clearDirtyGuard();
      toast('Эталонные данные изделия сохранены — связанные документы обновлены');
      reloadPage(currentTab);
    } catch (err) { toast(err.message, 'err'); }
  };

  const triggerRebuildDrifted = async () => {
    try {
      const r = await api.rebuildDriftedDocs({
        equipment_id: eq.id,
        only_drifted: true,
        exclude_immutable: true,
      });
      if (r.job_id) {
        const imm = r.skipped_immutable_doc_ids?.length
          ? ` · Пропущено утверждённых: ${r.skipped_immutable_doc_ids.length}` : '';
        toast(`Поставлено в пересборку: ${r.queued_count} (JOB #${r.job_id})${imm}`);
        openQueueDrawer(r.job_id);
      } else {
        toast('Нет устаревших черновиков с заполненным шаблоном/языком', 'warn');
      }
    } catch (err) { toast(err.message, 'err'); }
  };

  const renderTab = async (tab) => {
    if (monacoHandle) { monacoHandle.dispose(); monacoHandle = null; }
    currentTab = tab;
    const tabBox = $('#eqTabContent', root);

    if (tab === 'blocks') {
      renderEquipmentBlocksEditor(tabBox, {
        schema,
        draftData: editorState.draftData,
        onMutate(shouldRerender) {
          editorState.rawText = JSON.stringify(editorState.draftData, null, 2);
          editorState.jsonSyntaxError = null;
          markDirty();
          if (shouldRerender) renderTab('blocks');
        },
      });
    } else if (tab === 'json') {
      tabBox.innerHTML = `
        <div class="toolbar" style="margin-bottom:10px;">
          <div class="actions-row">
            <button type="button" class="btn btn-sm btn-ghost" id="btnEqMonFind">Поиск</button>
            <button type="button" class="btn btn-sm btn-ghost" id="btnEqMonRepl">Замена</button>
            <button type="button" class="btn btn-sm btn-ghost" id="btnEqMonFmt">Выровнять JSON</button>
          </div>
          <span class="mono muted" id="eqMonStatus" style="font-size:11.5px;">Синхронизировано с визуальными блоками</span>
        </div>
        <div class="monaco-host" id="eqMonacoHost"></div>`;
      monacoHandle = await mountMonacoJsonEditor($('#eqMonacoHost', tabBox), {
        initialValue: editorState.rawText,
        readOnly: false,
        onSaveShortcut: saveAll,
        onChange(val) {
          editorState.rawText = val;
          const lbl = $('#eqMonStatus', tabBox);
          try {
            const parsed = JSON.parse(val);
            if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) throw new Error('Ожидается объект {}');
            editorState.draftData = parsed;
            editorState.jsonSyntaxError = null;
            if (lbl) { lbl.textContent = '✓ Валидный JSON'; lbl.style.color = 'var(--brand-signal)'; }
          } catch (e) {
            editorState.jsonSyntaxError = e.message;
            if (lbl) { lbl.textContent = `Ошибка JSON: ${e.message}`; lbl.style.color = 'var(--brand-ember-text)'; }
          }
          markDirty();
        },
      });
      $('#btnEqMonFind', tabBox).addEventListener('click', () => monacoHandle?.openFind());
      $('#btnEqMonRepl', tabBox).addEventListener('click', () => monacoHandle?.openReplace());
      $('#btnEqMonFmt', tabBox).addEventListener('click', () => {
        try {
          editorState.draftData = monacoHandle.format();
          editorState.rawText = monacoHandle.getValue();
          editorState.jsonSyntaxError = null;
          toast('JSON отформатирован');
        } catch (e) { toast(`Ошибка JSON: ${e.message}`, 'err'); }
      });
    } else {
      renderEquipmentDocsTab(tabBox, {
        impact,
        usageRes,
        mutableOutdatedCount,
        onRebuildDrifted: triggerRebuildDrifted,
        onReload: reloadPage,
      });
    }
  };

  const onKeyDown = (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
      if (!document.body.contains(root) || !$('#eqDetailTabs', root)) {
        document.removeEventListener('keydown', onKeyDown);
        return;
      }
      e.preventDefault();
      saveAll();
    }
  };
  document.addEventListener('keydown', onKeyDown);

  $$('[data-eqtab]', root).forEach((b) => b.addEventListener('click', () => {
    activateTrackButton($('#eqDetailTabs', root), b);
    renderTab(b.dataset.eqtab);
  }));
  $('#frmEqMeta', root).addEventListener('input', markDirty);
  $('#frmEqMeta', root).addEventListener('submit', (e) => { e.preventDefault(); saveAll(); });
  $('#btnEqSaveAll', root).addEventListener('click', saveAll);
  $('#btnEqRevert', root).addEventListener('click', () => {
    if (!confirm('Отменить все несохранённые правки карточки изделия?')) return;
    clearDirtyGuard();
    reloadPage(currentTab);
  });
  $('#btnEqSideRebuild', root)?.addEventListener('click', triggerRebuildDrifted);
  $('#btnEqSmartImp', root).addEventListener('click', () => openEquipmentImportModal(eq, () => {
    clearDirtyGuard();
    reloadPage('blocks');
  }));
  $('#btnEqExportJson', root).addEventListener('click', () => {
    const blob = new Blob([JSON.stringify(editorState.draftData, null, 2)], { type: 'application/json;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `equipment_${eq.id}_shared_data.json`;
    a.click();
    URL.revokeObjectURL(a.href);
  });
  $('#btnEqNbPrompt', root).addEventListener('click', async () => {
    try {
      const res = await api.getEquipmentNotebookPrompt(eq.id);
      openModal({
        eyebrow: `NOTEBOOKLM · ИЗДЕЛИЕ #${eq.id}`,
        title: 'Промпт для заполнения общих блоков изделия',
        html: `<textarea class="textarea json-editor" id="eqNbArea" readonly style="min-height:360px;">${esc(res.prompt_text)}</textarea>
          <div class="modal-foot">
            <button type="button" class="btn btn-ghost" id="cEqNb">Закрыть</button>
            <button type="button" class="btn btn-primary" id="btnCopyEqNb">Копировать</button>
          </div>`,
        onMount(m) {
          $('#cEqNb', m).addEventListener('click', closeModal);
          $('#btnCopyEqNb', m).addEventListener('click', async () => {
            await navigator.clipboard.writeText($('#eqNbArea', m).value);
            toast('Скопировано');
          });
        },
      });
    } catch (err) { toast(err.message, 'err'); }
  });
  $('#inpEqPagePhoto', root).addEventListener('change', async (e) => {
    const f = e.target.files?.[0];
    if (!f) return;
    try {
      await api.uploadEquipmentImage(eq.id, f);
      toast('Фото изделия обновлено');
      reloadPage(currentTab);
    } catch (err) { toast(err.message, 'err'); }
  });
  $('#btnEqDelPage', root).addEventListener('click', () => {
    openCascadeDeleteModal({
      entityType: 'equipment',
      ids: [eq.id],
      title: `Удалить изделие «${eq.name_rus}»`,
      async onConfirm(cascade) {
        await api.deleteEquipment(eq.id, cascade);
        await refreshTrashBadge();
        clearDirtyGuard();
        toast('Изделие перемещено в корзину');
        location.hash = '#equipment';
      },
    });
  });

  await renderTab(currentTab);
}
