import { $, $$ } from './core/utils.js';
import { THEME_KEY, state, writeStorage } from './core/state.js';
import { reloadReferenceData, refreshTrashBadge } from './core/bootstrap.js';
import {
  registerRoutes,
  navigateCurrent,
  setActiveNav,
  openMobileNav,
  closeMobileNav,
} from './core/router.js';
import { syncGlider, syncAllGliders } from './components/seg_glider.js';
import { closeModal } from './components/modal.js';
import { initQueueDrawer, closeQueueDrawer, refreshQueue } from './components/queue_drawer.js';
import { viewDashboard } from './views/dashboard.js';
import { viewProjects } from './views/projects_list.js';
import { viewProjectDetail } from './views/project_detail.js';
import { viewEquipment } from './views/equipment_list.js';
import { viewEquipmentDetail } from './views/equipment_detail.js';
import { viewTasks } from './views/tasks_list.js';
import { viewTaskMatrix } from './views/task_matrix.js';
import { viewDocuments } from './views/documents_list.js';
import { viewDocumentDetail } from './views/document_detail.js';
import { viewDirectories } from './views/directories.js';
import { viewTrash } from './views/trash.js';
import { viewAppSettings } from './views/app_settings.js';
import { viewQuality } from './quality_views.js';
import { viewGlobalSearch } from './views/global_search.js';

function applyTheme(theme, instant = false) {
  const mode = theme === 'light' ? 'light' : 'dark';
  document.documentElement.dataset.theme = mode;
  writeStorage(THEME_KEY, mode);
  $$('[data-theme-set]').forEach((b) => b.classList.toggle('is-active', b.dataset.themeSet === mode));
  ['#themeSeg', '#mobileThemeSeg'].forEach((sel) => {
    const seg = $(sel);
    if (!seg) return;
    if (instant) {
      const g = seg.querySelector(':scope > .seg-glider');
      if (g) g.style.transition = 'none';
      syncGlider(seg);
      if (g) { void g.offsetWidth; g.style.transition = ''; }
    } else {
      syncGlider(seg);
    }
  });
}

registerRoutes(async (root, seg, id, rest = []) => {
  if (seg === 'projects') {
    setActiveNav('projects'); await viewProjects(root);
  } else if (seg === 'project' && id) {
    setActiveNav('projects'); await viewProjectDetail(root, id);
  } else if (seg === 'equipment' && id) {
    const tabArg = rest[0] && ['blocks', 'json', 'docs'].includes(rest[0]) ? rest[0] : 'blocks';
    setActiveNav('equipment'); await viewEquipmentDetail(root, id, tabArg);
  } else if (seg === 'equipment') {
    setActiveNav('equipment'); await viewEquipment(root);
  } else if (seg === 'tasks') {
    setActiveNav('tasks'); await viewTasks(root);
  } else if (seg === 'task' && id) {
    setActiveNav('tasks'); await viewTaskMatrix(root, id);
  } else if (seg === 'documents') {
    setActiveNav('documents'); await viewDocuments(root);
  } else if (seg === 'document' && id) {
    const tabArg = rest[0] && ['preview', 'pdf', 'json'].includes(rest[0]) ? rest[0] : 'preview';
    const lineArg = rest[1] ? Number(rest[1]) : null;
    setActiveNav('documents'); await viewDocumentDetail(root, id, tabArg, null, lineArg);
  } else if (seg === 'search') {
    setActiveNav('search'); await viewGlobalSearch(root);
  } else if (seg === 'quality') {
    setActiveNav('quality'); await viewQuality(root);
  } else if (seg === 'directories') {
    setActiveNav('directories'); await viewDirectories(root);
  } else if (seg === 'trash') {
    setActiveNav('trash'); await viewTrash(root);
  } else if (seg === 'app-settings') {
    setActiveNav('app-settings'); await viewAppSettings(root);
  } else {
    setActiveNav('dashboard'); await viewDashboard(root);
  }
});

async function init() {
  let savedTheme = 'dark';
  try { savedTheme = localStorage.getItem(THEME_KEY) || 'dark'; } catch (_) {}
  applyTheme(savedTheme, true);

  $$('[data-theme-set]').forEach((b) => b.addEventListener('click', () => applyTheme(b.dataset.themeSet)));
  initQueueDrawer({ onBatchComplete: () => navigateCurrent() });

  $('#btnMobileMenu')?.addEventListener('click', () => { openMobileNav(); requestAnimationFrame(() => syncGlider($('#mobileThemeSeg'))); });
  $('#btnCloseMobileNav')?.addEventListener('click', closeMobileNav);
  $('#mobileNavBackdrop')?.addEventListener('click', closeMobileNav);

  $('#modalCloseBtn')?.addEventListener('click', closeModal);
  $('#modalBackdrop')?.addEventListener('click', (e) => { if (e.target.id === 'modalBackdrop') closeModal(); });

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      closeModal();
      closeQueueDrawer();
      closeMobileNav();
    }
    // Глобальный поиск и замена JSON (PyCharm: Ctrl+Shift+F)
    if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === 'f') {
      e.preventDefault();
      if (location.hash === '#search') {
        $('#gsQueryInp')?.focus();
      } else {
        location.hash = '#search';
      }
    }
  });

  window.addEventListener('beforeunload', (e) => {
    if (typeof state.dirtyGuard === 'function' && state.dirtyGuard()) {
      e.preventDefault();
      e.returnValue = '';
    }
  });

  try {
    await reloadReferenceData();
    $('#footStatus').textContent = `API: подключён (${state.docTypes.length} типов док.)`;
  } catch (_) {
    $('#footStatus').textContent = 'API: недоступен';
  }

  window.addEventListener('hashchange', navigateCurrent);
  window.addEventListener('resize', () => syncAllGliders());
  await navigateCurrent();
  await refreshQueue();
  await refreshTrashBadge();
}

init();
