import { $, $$, esc } from '../core/utils.js';
import { api } from '../core/api/index.js';
import { toast } from './toast.js';
import { openModal, closeModal } from './modal.js';

export async function openSpreadEquipmentModal(docId, onSaved) {
  let data;
  try {
    data = await api.getSpreadCandidates(docId);
  } catch (err) {
    toast(err.message, 'err');
    return;
  }

  const allItems = data.items || [];
  const selectedSet = new Set(data.linked_pe_ids || []);
  let sprQuery = '';
  let sprSort = 'selected_first';

  openModal({
    eyebrow: `РАСПРОСТРАНЕНИЕ ДОКУМЕНТА #${docId}`,
    title: 'Выбрать изделия проекта для документа',
    html: `
      <form id="frmSpreadEq" style="display:flex;flex-direction:column;gap:10px;">
        <div style="display:grid;grid-template-columns:minmax(0,1fr) 210px;gap:8px;">
          <input class="input" id="sprSearchInp" type="search" placeholder="Поиск по KKS, названию, обозначению, системе..." />
          <select class="select" id="sprSortSel" aria-label="Сортировка">
            <option value="selected_first">Сначала выбранные</option>
            <option value="kks_asc">По KKS (А → Я)</option>
            <option value="kks_desc">По KKS (Я → А)</option>
            <option value="name_asc">По наименованию (А → Я)</option>
            <option value="kd_asc">По обозначению КД</option>
            <option value="sys_asc">По системе (А → Я)</option>
          </select>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
          <div class="actions-row">
            <span class="badge badge-ok" id="sprSelBadge">Выбрано: ${selectedSet.size} из ${allItems.length}</span>
            <span class="mono muted" id="sprShownLbl" style="font-size:11.5px;"></span>
          </div>
          <div class="actions-row">
            <button type="button" class="btn btn-sm btn-ghost" id="btnSprSelectAll">Выделить все</button>
            <button type="button" class="btn btn-sm btn-ghost" id="btnSprClearAll">Снять всё выделение</button>
          </div>
        </div>
        <div id="sprListHost" style="max-height:340px;overflow-y:auto;display:flex;flex-direction:column;gap:6px;padding-right:2px;"></div>
        <div class="modal-foot" style="margin-top:6px;">
          <button type="button" class="btn btn-ghost" id="cSpr">Отмена</button>
          <button type="submit" class="btn btn-primary">Сохранить (<span id="sprSaveCnt">${selectedSet.size}</span>)</button>
        </div>
      </form>`,
    onMount(m) {
      const getVisibleItems = () => {
        const needle = sprQuery.trim().toLowerCase();
        const list = needle
          ? allItems.filter((it) =>
              `${it.kks_code} ${it.equipment_name_rus} ${it.kd_designation} ${it.brand} ${it.model} ${it.system_code} ${it.system_name_rus}`
                .toLowerCase()
                .includes(needle)
            )
          : [...allItems];

        const cmp = (a, b) => String(a || '').localeCompare(String(b || ''), 'ru', { numeric: true, sensitivity: 'base' });
        list.sort((a, b) => {
          if (sprSort === 'selected_first') {
            const sa = selectedSet.has(a.project_equipment_id) ? 0 : 1;
            const sb = selectedSet.has(b.project_equipment_id) ? 0 : 1;
            if (sa !== sb) return sa - sb;
            return cmp(a.kks_code, b.kks_code);
          }
          if (sprSort === 'kks_desc') return cmp(b.kks_code, a.kks_code);
          if (sprSort === 'name_asc') return cmp(a.equipment_name_rus, b.equipment_name_rus) || cmp(a.kks_code, b.kks_code);
          if (sprSort === 'kd_asc') return cmp(a.kd_designation, b.kd_designation) || cmp(a.kks_code, b.kks_code);
          if (sprSort === 'sys_asc') return cmp(a.system_code || 'яяя', b.system_code || 'яяя') || cmp(a.kks_code, b.kks_code);
          return cmp(a.kks_code, b.kks_code);
        });
        return list;
      };

      const updateCounters = (visibleCount) => {
        $('#sprSelBadge', m).textContent = `Выбрано: ${selectedSet.size} из ${allItems.length}`;
        $('#sprSaveCnt', m).textContent = String(selectedSet.size);
        const shownLbl = $('#sprShownLbl', m);
        shownLbl.textContent = sprQuery.trim() ? `Показано: ${visibleCount}` : '';
        const btnAll = $('#btnSprSelectAll', m);
        btnAll.textContent = sprQuery.trim() ? `Выделить найденные (${visibleCount})` : 'Выделить все';
      };

      const renderList = () => {
        const visible = getVisibleItems();
        updateCounters(visible.length);
        const host = $('#sprListHost', m);
        if (!visible.length) {
          host.innerHTML = `<div class="empty-state" style="padding:20px;">По запросу ничего не найдено.</div>`;
          return;
        }
        host.innerHTML = visible.map((it) => {
          const checked = selectedSet.has(it.project_equipment_id);
          const metaSub = [it.kd_designation, it.model].filter(Boolean).join(' · ');
          return `
            <label class="glass-subpanel" style="display:flex;align-items:center;justify-content:space-between;gap:10px;padding:8px 10px;cursor:pointer;${checked ? 'border-color:var(--sem-ok-border);background:var(--sem-ok-bg);' : ''}">
              <span style="display:flex;align-items:center;gap:9px;min-width:0;">
                <input type="checkbox" class="spr-chk" value="${it.project_equipment_id}" ${checked ? 'checked' : ''} style="flex-shrink:0;" />
                <span class="mono" style="color:var(--brand-ember-text);font-weight:600;white-space:nowrap;">${esc(it.kks_code || `#${it.project_equipment_id}`)}</span>
                <span style="min-width:0;overflow:hidden;text-overflow:ellipsis;">
                  <span style="color:var(--ink-heading);">${esc(it.equipment_name_rus)}</span>
                  ${metaSub ? `<span class="mono muted" style="font-size:11px;margin-left:6px;">${esc(metaSub)}</span>` : ''}
                </span>
              </span>
              <span class="mono muted" style="font-size:11.5px;white-space:nowrap;flex-shrink:0;">${esc(it.system_code || 'Корень')}</span>
            </label>`;
        }).join('');

        $$('.spr-chk', host).forEach((cb) => cb.addEventListener('change', () => {
          const id = Number(cb.value);
          if (cb.checked) selectedSet.add(id); else selectedSet.delete(id);
          const row = cb.closest('label');
          if (row) {
            row.style.borderColor = cb.checked ? 'var(--sem-ok-border)' : '';
            row.style.background = cb.checked ? 'var(--sem-ok-bg)' : '';
          }
          updateCounters(visible.length);
        }));
      };

      $('#sprSearchInp', m).addEventListener('input', (e) => { sprQuery = e.target.value; renderList(); });
      $('#sprSortSel', m).addEventListener('change', (e) => { sprSort = e.target.value; renderList(); });
      $('#btnSprSelectAll', m).addEventListener('click', () => {
        getVisibleItems().forEach((it) => selectedSet.add(it.project_equipment_id));
        renderList();
      });
      $('#btnSprClearAll', m).addEventListener('click', () => { selectedSet.clear(); renderList(); });
      $('#cSpr', m).addEventListener('click', closeModal);
      $('#frmSpreadEq', m).addEventListener('submit', async (e) => {
        e.preventDefault();
        try {
          const res = await api.spreadDocEquipment(docId, Array.from(selectedSet));
          closeModal();
          toast(`Привязано позиций: ${res.attached_count}`);
          await onSaved?.(res);
        } catch (err) { toast(err.message, 'err'); }
      });

      renderList();
      setTimeout(() => $('#sprSearchInp', m)?.focus(), 30);
    },
  });
}
