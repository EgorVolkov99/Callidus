import { $, esc, buildSystemOptions, ICONS } from '../core/utils.js';
import { api } from '../core/api/index.js';
import { toast } from './toast.js';
import { openModal, closeModal } from './modal.js';

export function showSystemModal(projectId, existing, parentId, onDone) {
  const s = existing || {};
  openModal({
    eyebrow: parentId ? 'ПОДСИСТЕМА' : 'СИСТЕМА ПРОЕКТА',
    title: existing ? `Изменить ${s.code}` : (parentId ? 'Новая подсистема' : 'Новая система'),
    html: `
      <form id="frmSys" class="form-grid">
        <div class="field"><label>Код *</label><input class="input mono" name="code" required value="${esc(s.code || '')}" placeholder="${parentId ? '00KPG73' : '00KPG'}" /></div>
        <div class="field"><label>Здание (РУС)</label><input class="input" name="building_rus" value="${esc(s.building_rus || '')}" /></div>
        <div class="field span-2"><label>Наименование (РУС) *</label><input class="input" name="name_rus" required value="${esc(s.name_rus || '')}" /></div>
        <div class="field span-2"><label>Наименование (ENG)</label><input class="input" name="name_eng" value="${esc(s.name_eng || '')}" /></div>
        <div class="field span-2"><label>Здание (ENG)</label><input class="input" name="building_eng" value="${esc(s.building_eng || '')}" /></div>
        <div class="modal-foot span-2"><button type="button" class="btn btn-ghost" id="cSys">Отмена</button><button type="submit" class="btn btn-primary">Сохранить</button></div>
      </form>`,
    onMount(m) {
      $('#cSys', m).addEventListener('click', closeModal);
      $('#frmSys', m).addEventListener('submit', async (e) => {
        e.preventDefault();
        const body = Object.fromEntries(new FormData(e.target).entries());
        body.parent_id = parentId || null;
        try {
          if (existing) await api.updateProjectSystem(projectId, existing.id, body);
          else await api.createProjectSystem(projectId, body);
          closeModal(); toast('Сохранено'); onDone?.();
        } catch (err) { toast(err.message, 'err'); }
      });
    },
  });
}

export async function showAddProjectEquipmentModal(projectId, systems, presetSystemId, onDone, forceRoot = false) {
  const catalog = await api.listEquipment();
  openModal({
    eyebrow: 'ПРИВЯЗКА ИЗДЕЛИЯ К ПРОЕКТУ (СПИСОК / ДИАПАЗОН KKS)',
    title: 'Добавить оборудование в проект',
    html: catalog.length ? `
      <form id="frmAddPE" class="form-grid">
        <div class="field span-2"><label>Изделие из каталога *</label>
          <select class="select" name="equipment_id" required>
            ${catalog.map((eq) => `<option value="${eq.id}">${esc(eq.name_rus)} · ${esc(eq.kd_designation || eq.model || eq.brand)}</option>`).join('')}
          </select>
        </div>
        <div class="field span-2"><label>Уровень размещения (верхний уровень проекта или система/подсистема)</label>
          <select class="select" name="system_id" id="selAddPeSys">${buildSystemOptions(systems, presetSystemId)}</select>
          <label style="display:flex;align-items:center;gap:7px;margin-top:4px;text-transform:none;letter-spacing:0;font:400 12.5px var(--font-sans);color:var(--ink-muted);cursor:pointer;">
            <input type="checkbox" name="auto_match_system" ${forceRoot ? '' : 'checked'} /> Автопривязка к системе по коду KKS (если выбран верхний уровень)
          </label>
        </div>
        <div class="field span-2"><label>Код(ы) KKS</label><textarea class="textarea mono" name="kks_raw" style="min-height:66px;" placeholder="00KPG73AP011/012/021"></textarea></div>
        <div class="field"><label>Класс безопасности</label><input class="input mono" name="safety_class" placeholder="2О" /></div>
        <div class="field"><label>Сейсмостойкость</label><input class="input mono" name="seismic_category" placeholder="I" /></div>
        <div class="field"><label>Группа ПНАЭ</label><input class="input mono" name="pnae_group" placeholder="B" /></div>
        <div class="field"><label>Климатическое исполнение</label><input class="input" name="climate_execution" placeholder="Кат. 4 / Атм. II" /></div>
        <div class="modal-foot span-2"><button type="button" class="btn btn-ghost" id="cPE">Отмена</button><button type="submit" class="btn btn-primary">${ICONS.ADD} Добавить</button></div>
      </form>` : `<div class="empty-state">Каталог пуст. Создайте изделие в разделе «Оборудование».</div>`,
    onMount(m) {
      $('#cPE', m)?.addEventListener('click', closeModal);
      $('#frmAddPE', m)?.addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        const raw = Object.fromEntries(fd.entries());
        try {
          const added = await api.addProjectEquipmentBatch(projectId, {
            ...raw,
            equipment_id: Number(raw.equipment_id),
            system_id: raw.system_id ? Number(raw.system_id) : null,
            auto_match_system: fd.has('auto_match_system'),
          });
          closeModal(); toast(`Добавлено позиций: ${added.length}`); onDone?.();
        } catch (err) { toast(err.message, 'err'); }
      });
    },
  });
}

export function showEditProjectEquipmentModal(projectId, pe, systems, onDone) {
  openModal({
    eyebrow: `ПОЗИЦИЯ #${pe.id}`,
    title: `Изменить позицию ${pe.kks_code || ''}`,
    html: `
      <form id="frmEditPE" class="form-grid">
        <div class="field"><label>Код KKS</label><input class="input mono" name="kks_code" value="${esc(pe.kks_code || '')}" /></div>
        <div class="field"><label>Заводской номер</label><input class="input mono" name="serial_number" value="${esc(pe.serial_number || '')}" placeholder="Например, SN-2026-001" /></div>
        <div class="field span-2"><label>Система / Подсистема</label><select class="select" name="system_id">${buildSystemOptions(systems, pe.system_id)}</select></div>
        <div class="field"><label>Класс безопасности</label><input class="input mono" name="safety_class" value="${esc(pe.safety_class || '')}" /></div>
        <div class="field"><label>Сейсмостойкость</label><input class="input mono" name="seismic_category" value="${esc(pe.seismic_category || '')}" /></div>
        <div class="field"><label>Группа ПНАЭ</label><input class="input mono" name="pnae_group" value="${esc(pe.pnae_group || '')}" /></div>
        <div class="field"><label>Климатическое исполнение</label><input class="input" name="climate_execution" value="${esc(pe.climate_execution || '')}" /></div>
        <div class="modal-foot span-2"><button type="button" class="btn btn-ghost" id="cEPE">Отмена</button><button type="submit" class="btn btn-primary">Сохранить</button></div>
      </form>`,
    onMount(m) {
      $('#cEPE', m).addEventListener('click', closeModal);
      $('#frmEditPE', m).addEventListener('submit', async (e) => {
        e.preventDefault();
        const raw = Object.fromEntries(new FormData(e.target).entries());
        raw.system_id = raw.system_id ? Number(raw.system_id) : null;
        try {
          await api.updateProjectEquipment(projectId, pe.id, raw);
          closeModal(); toast('Позиция обновлена'); onDone?.();
        } catch (err) { toast(err.message, 'err'); }
      });
    },
  });
}
