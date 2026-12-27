import { $, $$, esc } from '../../core/utils.js';
import { api } from '../../core/api/index.js';
import { mountGliders, activateTrackButton } from '../../components/seg_glider.js';
import { renderGlobalSearchPanel } from '../global_search.js';
import { renderRemarksTab } from './remarks_tab.js';
import { renderPatcherTab } from './patcher_tab.js';
import { renderChangesTab } from './changes_tab.js';

let selectedProjectId = '';

export async function viewQuality(root, initialTab = 'remarks') {
  let currentTab = initialTab;
  const projects = await api.listProjects();

  if (!selectedProjectId && projects.length) {
    selectedProjectId = String(projects[0].id);
  } else if (selectedProjectId && !projects.some((p) => String(p.id) === String(selectedProjectId))) {
    selectedProjectId = projects.length ? String(projects[0].id) : '';
  }

  root.innerHTML = `
    <div class="page-head">
      <div>
        <div class="micro-tag">05 · КОНТРОЛЬ КАЧЕСТВА И ВЫПУСК ЕСКД</div>
        <h1 class="page-title">Контроль и ЕСКД</h1>
        <p class="page-sub">Реестр замечаний, глобальный поиск и замена JSON, массовый патчер и выпуск ИИ / УЛ</p>
      </div>
      <div class="actions-row">
        <label class="micro-tag">ПРОЕКТ:</label>
        <select class="select" id="qProjSel" style="width:auto;min-width:210px;">
          ${projects.length
            ? projects.map((p) => `<option value="${p.id}" ${String(selectedProjectId) === String(p.id) ? 'selected' : ''}>${esc(p.code)} — ${esc(p.name)}</option>`).join('')
            : `<option value="">Нет проектов</option>`}
        </select>
      </div>
    </div>

    <div class="seg-track sub-tabs" id="qualityTabs">
      <span class="seg-glider"></span>
      <button type="button" class="${currentTab === 'remarks' ? 'is-active' : ''}" data-qtab="remarks">Замечания</button>
      <button type="button" class="${currentTab === 'search' ? 'is-active' : ''}" data-qtab="search">Поиск и замена JSON</button>
      <button type="button" class="${currentTab === 'patcher' ? 'is-active' : ''}" data-qtab="patcher">Поле JSON (Patcher)</button>
      <button type="button" class="${currentTab === 'changes' ? 'is-active' : ''}" data-qtab="changes">ИИ / Журнал / УЛ</button>
    </div>

    <div id="qualityBody"></div>`;

  mountGliders(root);

  const renderActiveTab = async () => {
    const body = $('#qualityBody', root);
    if (!selectedProjectId) {
      body.innerHTML = `<div class="empty-state">Сначала создайте хотя бы один проект в разделе «Проекты».</div>`;
      return;
    }
    const pid = Number(selectedProjectId);
    if (currentTab === 'remarks') await renderRemarksTab(body, pid);
    else if (currentTab === 'search') await renderGlobalSearchPanel(body, { presetProjectId: pid });
    else if (currentTab === 'patcher') await renderPatcherTab(body, pid);
    else await renderChangesTab(body, pid);
  };

  $$('[data-qtab]', root).forEach((btn) => btn.addEventListener('click', () => {
    currentTab = btn.dataset.qtab;
    activateTrackButton($('#qualityTabs', root), btn);
    renderActiveTab();
  }));

  $('#qProjSel', root).addEventListener('change', (e) => {
    selectedProjectId = e.target.value;
    renderActiveTab();
  });

  await renderActiveTab();
}
