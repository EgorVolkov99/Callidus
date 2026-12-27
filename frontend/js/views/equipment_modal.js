import { $, $$, esc, ICONS } from '../core/utils.js';
import { getManufacturers, getSuppliers } from '../core/state.js';
import { api } from '../core/api/index.js';
import { toast } from '../components/toast.js';
import { openModal, closeModal, openCascadeDeleteModal } from '../components/modal.js';

export async function showEquipmentDetailModal(equipmentId, onChanged) {
  const res = await api.getEquipmentUsage(equipmentId);
  const eq = res.equipment;
  openModal({
    eyebrow: `КАРТОЧКА ИЗДЕЛИЯ #${eq.id} · ГОСТ 2.501`,
    title: eq.name_rus,
    html: `
      <div class="eq-detail-grid">
        <div>
          <div class="eq-tile-media" style="border-radius:14px;border:1px solid var(--border-strong);height:170px;">
            ${eq.image_path
              ? `<img id="eqModalImg" src="/api/equipment/${eq.id}/image?t=${Date.now()}" alt="${esc(eq.name_rus)}" />`
              : `<div class="eq-tile-placeholder"><span>Нет фото</span></div>`}
          </div>
          <label class="btn btn-sm btn-ghost" style="width:100%;margin-top:8px;cursor:pointer;">
            Загрузить фото <input type="file" id="inpEqPhoto" accept="image/png,image/jpeg,image/webp" hidden />
          </label>
        </div>
        <div style="display:flex;flex-direction:column;gap:6px;font-size:13px;">
          <div><span class="muted">ENG:</span> ${esc(eq.name_eng || '—')}</div>
          <div><span class="muted">Бренд:</span> <strong>${esc(eq.brand || '—')}</strong> · <span class="muted">Модель:</span> <span class="mono">${esc(eq.model || '—')}</span></div>
          <div><span class="muted">Изготовитель:</span> ${esc(eq.manufacturer?.full_name_rus || '—')}</div>
          <div><span class="muted">Поставщик:</span> ${esc(eq.supplier?.full_name_rus || '—')}</div>
          <div><span class="muted">Обозначение:</span> <span class="mono">${esc(eq.kd_designation || '—')}</span> · <span class="muted">ОКПД2:</span> <span class="mono">${esc(eq.okpd_code || '—')}</span></div>
          ${eq.notes ? `<div class="muted" style="margin-top:4px;">${esc(eq.notes)}</div>` : ''}
          <div class="actions-row" style="margin-top:auto;padding-top:8px;">
            <button type="button" class="btn btn-sm btn-pine" id="btnEqDetEdit" title="Изменить">${ICONS.EDIT} Изменить</button>
            <button type="button" class="btn btn-sm btn-danger" id="btnEqDetDel" title="В корзину">${ICONS.DEL} В корзину</button>
          </div>
        </div>
      </div>

      <div class="micro-tag" style="margin-bottom:8px;">ПРИМЕНЯЕМОСТЬ В ПРОЕКТАХ (${res.usages.length})</div>
      ${res.usages.length ? `
        <div style="display:flex;flex-direction:column;gap:8px;">
          ${res.usages.map((u) => `
            <div class="glass-subpanel" style="padding:10px 12px;">
              <div style="display:flex;justify-content:space-between;gap:8px;margin-bottom:5px;flex-wrap:wrap;">
                <a class="row-link" href="#project/${u.project_id}" data-close-mod>
                  ${esc(u.project_code)} — ${esc(u.project_name)}
                  ${u.project_deleted ? '<span class="badge badge-err">в корзине</span>' : ''}
                </a>
                <span class="mono" style="color:var(--brand-ember-text);">
                  ${esc(u.kks_code || 'Без KKS')}${u.system_code ? ` · ${esc(u.system_code)}` : ''}
                </span>
              </div>
              <div class="actions-row">
                ${u.documents.length
                  ? u.documents.map((d) => `<a class="badge badge-info" style="text-decoration:none;" href="#document/${d.id}" data-close-mod>${esc(d.doc_type)} · ${esc(d.designation || `#${d.id}`)}</a>`).join('')
                  : `<span class="muted" style="font-size:12px;">Документы не привязаны</span>`}
              </div>
            </div>`).join('')}
        </div>` : `<div class="empty-state" style="padding:18px;">Пока не привязано ни к одному проекту.</div>`}`,
    onMount(m) {
      $$('[data-close-mod]', m).forEach((a) => a.addEventListener('click', closeModal));
      $('#inpEqPhoto', m).addEventListener('change', async (e) => {
        const f = e.target.files?.[0];
        if (!f) return;
        try {
          await api.uploadEquipmentImage(eq.id, f);
          toast('Фото изделия обновлено');
          showEquipmentDetailModal(eq.id, onChanged);
          onChanged?.();
        } catch (err) { toast(err.message, 'err'); }
      });
      $('#btnEqDetEdit', m).addEventListener('click', () => showEquipmentModal(eq, onChanged));
      $('#btnEqDetDel', m).addEventListener('click', () => {
        openCascadeDeleteModal({
          entityType: 'equipment',
          ids: [eq.id],
          title: `Удалить изделие «${eq.name_rus}»`,
          async onConfirm(cascade) {
            await api.deleteEquipment(eq.id, cascade);
            toast('Изделие перемещено в корзину');
            onChanged?.();
          },
        });
      });
    },
  });
}

export function showEquipmentModal(existing, onDone) {
  const eq = existing || {};
  const mfrs = getManufacturers();
  const sups = getSuppliers();
  openModal({
    eyebrow: existing ? `РЕДАКТИРОВАНИЕ #${eq.id}` : 'КАТАЛОГ ОБОРУДОВАНИЯ',
    title: existing ? 'Изменить изделие' : 'Новое изделие',
    html: `
      <form id="frmEq" class="form-grid">
        <div class="field"><label>Наименование (РУС) *</label><input class="input" name="name_rus" required value="${esc(eq.name_rus || '')}" placeholder="Насос циркуляционный" /></div>
        <div class="field"><label>Наименование (ENG)</label><input class="input" name="name_eng" value="${esc(eq.name_eng || '')}" placeholder="Circulation pump" /></div>
        <div class="field"><label>Бренд (текст)</label><input class="input" name="brand" value="${esc(eq.brand || '')}" placeholder="C.S.F. Inox S.p.A." /></div>
        <div class="field"><label>Модель / Типоразмер</label><input class="input mono" name="model" value="${esc(eq.model || '')}" placeholder="CS 80-260" /></div>
        <div class="field"><label>Изготовитель</label>
          <select class="select" name="manufacturer_id">
            <option value="">— Не выбран —</option>
            ${mfrs.map((o) => `<option value="${o.id}" ${String(eq.manufacturer_id) === String(o.id) ? 'selected' : ''}>${esc(o.short_name_rus || o.full_name_rus)}</option>`).join('')}
          </select>
        </div>
        <div class="field"><label>Поставщик</label>
          <select class="select" name="supplier_id">
            <option value="">— Не выбран —</option>
            ${sups.map((o) => `<option value="${o.id}" ${String(eq.supplier_id) === String(o.id) ? 'selected' : ''}>${esc(o.short_name_rus || o.full_name_rus)}</option>`).join('')}
          </select>
        </div>
        <div class="field"><label>Обозначение (КД)</label><input class="input mono" name="kd_designation" value="${esc(eq.kd_designation || '')}" /></div>
        <div class="field"><label>Код ОКПД2</label><input class="input mono" name="okpd_code" value="${esc(eq.okpd_code || '')}" /></div>
        <div class="field span-2"><label>Примечания</label><textarea class="textarea" name="notes">${esc(eq.notes || '')}</textarea></div>
        <div class="modal-foot span-2">
          <button type="button" class="btn btn-ghost" id="cEq">Отмена</button>
          <button type="submit" class="btn btn-primary">${existing ? `${ICONS.EDIT} Сохранить` : `${ICONS.ADD} Создать`}</button>
        </div>
      </form>`,
    onMount(m) {
      $('#cEq', m).addEventListener('click', closeModal);
      $('#frmEq', m).addEventListener('submit', async (e) => {
        e.preventDefault();
        const body = Object.fromEntries(new FormData(e.target).entries());
        body.manufacturer_id = body.manufacturer_id ? Number(body.manufacturer_id) : null;
        body.supplier_id = body.supplier_id ? Number(body.supplier_id) : null;
        try {
          if (existing) await api.updateEquipment(existing.id, body);
          else await api.createEquipment(body);
          closeModal();
          toast(existing ? 'Изделие обновлено' : 'Изделие добавлено');
          onDone?.();
        } catch (err) { toast(err.message, 'err'); }
      });
    },
  });
}

export async function showImportEquipmentPackageModal(presetProjectId, onDone) {
  const projects = await api.listProjects();
  if (!projects.length) { toast('Сначала создайте проект', 'warn'); return; }
  const initialPid = presetProjectId || projects[0].id;
  let parsedPkg = null;

  openModal({
    eyebrow: 'ПАКЕТНАЯ РЕГИСТРАЦИЯ ОБОРУДОВАНИЯ И РД (.JSON)',
    title: 'Импорт комплекта оборудования',
    html: `
      <form id="frmImpEqPkg" class="form-grid">
        <div class="field span-2"><label>Целевой проект *</label>
          <select class="select" name="project_id" required>
            ${projects.map((p) => `<option value="${p.id}" ${p.id === initialPid ? 'selected' : ''}>${esc(p.code)} — ${esc(p.name)}</option>`).join('')}
          </select>
        </div>
        <div class="field span-2"><label>Файл пакета (.json) *</label><input class="input" type="file" id="inpEqPkgFile" accept=".json,application/json" required /></div>
        <div class="field span-2" id="eqPkgPrev" hidden></div>
        <div class="field span-2">
          <label style="display:flex;align-items:center;gap:8px;text-transform:none;letter-spacing:0;font:500 13px var(--font-sans);color:var(--ink-heading);cursor:pointer;">
            <input type="checkbox" name="create_task" checked /> Создать задачу и зарегистрировать матрицу из task_plan
          </label>
        </div>
        <div class="modal-foot span-2">
          <button type="button" class="btn btn-ghost" id="cEqPkg">Отмена</button>
          <button type="submit" class="btn btn-primary" id="btnRunEqPkg" disabled>Импортировать</button>
        </div>
      </form>`,
    onMount(m) {
      $('#cEqPkg', m).addEventListener('click', closeModal);
      $('#inpEqPkgFile', m).addEventListener('change', async (e) => {
        const f = e.target.files?.[0];
        const prev = $('#eqPkgPrev', m);
        const btn = $('#btnRunEqPkg', m);
        if (!f) { parsedPkg = null; prev.hidden = true; btn.disabled = true; return; }
        try {
          const obj = JSON.parse(await f.text());
          if (!Array.isArray(obj.equipment)) throw new Error('Отсутствует массив equipment');
          parsedPkg = obj;
          const kksCnt = obj.equipment.reduce((acc, x) => acc + (x.instances?.length || 0), 0);
          prev.hidden = false;
          prev.innerHTML = `<div class="kpi-box" style="font-size:13px;">Типоразмеров: <strong>${obj.equipment.length}</strong> · KKS: <strong>${kksCnt}</strong> · Документов: <strong>${obj.task_plan?.documents?.length || 0}</strong></div>`;
          btn.disabled = false;
        } catch (err) { parsedPkg = null; prev.hidden = true; btn.disabled = true; toast(err.message, 'err'); }
      });
      $('#frmImpEqPkg', m).addEventListener('submit', async (e) => {
        e.preventDefault();
        if (!parsedPkg) return;
        const fd = new FormData(e.target);
        try {
          const res = await api.importEquipmentPackage(Number(fd.get('project_id')), parsedPkg, fd.has('create_task'));
          closeModal();
          toast(`Импорт: изделий +${res.equipment_created}, KKS +${res.instances_created}, док. +${res.docs_created}`);
          if (res.task_id) location.hash = `#task/${res.task_id}`;
          else onDone?.(res);
        } catch (err) { toast(err.message, 'err'); }
      });
    },
  });
}
