import { $, esc } from '../core/utils.js';
import { api } from '../core/api/index.js';
import { toast } from './toast.js';

const IMPACT_LABELS = {
  systems: 'Системы и подсистемы',
  subsystems: 'Дочерние подсистемы',
  project_equipment: 'Позиции оборудования (KKS)',
  tasks: 'Задачи',
  documents: 'Документы',
  versions: 'Версии',
};

export function openModal({ eyebrow = '', title = '', html = '', onMount = null }) {
  $('#modalEyebrow').textContent = eyebrow;
  $('#modalTitle').textContent = title;
  $('#modalBody').innerHTML = html;
  $('#modalBackdrop').hidden = false;
  if (typeof onMount === 'function') onMount($('#modalBody'));
}

export function closeModal() {
  $('#modalBackdrop').hidden = true;
  $('#modalBody').innerHTML = '';
}

/**
 * Универсальный диалог удаления с оценкой связанных сущностей (А6а):
 * спрашивает пользователя, удалить ли связанные объекты каскадно или оставить их активными.
 */
export async function openCascadeDeleteModal({
  entityType,
  ids,
  title = 'Переместить в корзину',
  onConfirm,
}) {
  if (!ids || !ids.length) return;
  let impactRes = null;
  try {
    impactRes = await api.getDeleteImpact(entityType, ids);
  } catch (err) {
    toast(err.message, 'err');
    return;
  }

  if (impactRes.blocked_reason) {
    toast(impactRes.blocked_reason, 'warn');
    return;
  }

  const impactEntries = Object.entries(impactRes.impact || {}).filter(([, cnt]) => cnt > 0);
  const canCascade = Boolean(impactRes.can_cascade && impactEntries.length > 0);

  openModal({
    eyebrow: `УДАЛЕНИЕ В КОРЗИНУ (30 ДНЕЙ) · ВЫБРАНО: ${ids.length}`,
    title,
    html: `
      <div style="display:flex;flex-direction:column;gap:12px;">
        <div class="muted" style="font-size:13.5px;">
          Объекты будут перемещены в корзину с возможностью восстановления в течение 30 дней.
        </div>
        ${impactEntries.length ? `
          <div class="kpi-box warn" style="font-size:13px;">
            <div style="font-weight:700;color:var(--ink-heading);margin-bottom:6px;">Обнаружены связанные активные объекты:</div>
            <ul style="margin:0;padding-left:18px;">
              ${impactEntries.map(([k, v]) => `<li>${esc(IMPACT_LABELS[k] || k)}: <strong class="mono">${v}</strong></li>`).join('')}
            </ul>
          </div>` : ''}
        ${canCascade ? `
          <div style="display:flex;flex-direction:column;gap:8px;">
            <label class="glass-subpanel" style="padding:10px 12px;display:flex;gap:10px;align-items:flex-start;cursor:pointer;">
              <input type="radio" name="delCascade" value="false" checked style="margin-top:3px;" />
              <span>
                <strong style="color:var(--ink-heading);">Оставить связанные объекты</strong>
                <div class="muted" style="font-size:12px;">В корзину уйдёт только выбранный объект; связанные документы и задачи останутся активными с пометкой ссылки на удалённую сущность.</div>
              </span>
            </label>
            <label class="glass-subpanel" style="padding:10px 12px;display:flex;gap:10px;align-items:flex-start;cursor:pointer;">
              <input type="radio" name="delCascade" value="true" style="margin-top:3px;" />
              <span>
                <strong style="color:var(--brand-ember-text);">Удалить вместе со связанными (каскадно)</strong>
                <div class="muted" style="font-size:12px;">Все связанные объекты отправятся в корзину единым пакетом — их можно будет восстановить вместе одним кликом.</div>
              </span>
            </label>
          </div>` : ''}
      </div>
      <div class="modal-foot">
        <button type="button" class="btn btn-ghost" id="btnCancelDel">Отмена</button>
        <button type="button" class="btn btn-danger" id="btnConfirmDel">✖ Переместить в корзину</button>
      </div>`,
    onMount(m) {
      $('#btnCancelDel', m).addEventListener('click', closeModal);
      $('#btnConfirmDel', m).addEventListener('click', async () => {
        const sel = m.querySelector('input[name="delCascade"]:checked');
        const cascade = sel ? sel.value === 'true' : false;
        try {
          await onConfirm(cascade);
          closeModal();
        } catch (err) {
          toast(err.message, 'err');
        }
      });
    },
  });
}
