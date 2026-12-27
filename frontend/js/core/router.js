import { $, $$, esc } from './utils.js';
import { state, clearDirtyGuard } from './state.js';
import { syncGlider } from '../components/seg_glider.js';

let currentHash = location.hash || '#dashboard';
let routesMap = null;

export function setActiveNav(section) {
  $$('#mainNav a').forEach((a) => a.classList.toggle('is-active', a.dataset.nav === section));
  $$('#mobileNavBody a').forEach((a) => a.classList.toggle('is-active', a.dataset.nav === section));
  $('#btnTrashNav')?.classList.toggle('is-active', section === 'trash');
  $('[data-nav="app-settings"]')?.classList.toggle('is-active', section === 'app-settings');
  $('[data-nav="search"]')?.classList.toggle('is-active', section === 'search');
  syncGlider($('#mainNav'));
}

export function closeMobileNav() {
  const bd = $('#mobileNavBackdrop');
  const dr = $('#mobileNavDrawer');
  if (bd) bd.hidden = true;
  if (dr) dr.hidden = true;
}

export function openMobileNav() {
  const bd = $('#mobileNavBackdrop');
  const dr = $('#mobileNavDrawer');
  if (bd) bd.hidden = false;
  if (dr) dr.hidden = false;
}

export function registerRoutes(map) {
  routesMap = map;
}

export async function navigateCurrent() {
  if (!routesMap) return;
  const nextHash = location.hash || '#dashboard';

  // Проверка несохранённых изменений перед уходом со страницы
  if (nextHash !== currentHash && typeof state.dirtyGuard === 'function' && state.dirtyGuard()) {
    const ok = confirm('На странице есть несохранённые изменения. Уйти без сохранения?');
    if (!ok) {
      history.replaceState(null, '', currentHash);
      return;
    }
    clearDirtyGuard();
  }

  currentHash = nextHash;
  closeMobileNav();

  const root = $('#appView');
  const raw = nextHash.replace(/^#/, '');
  const [seg, idStr, ...rest] = raw.split('/');
  const id = Number(idStr);

  try {
    await routesMap(root, seg, id, rest);
  } catch (err) {
    root.innerHTML = `
      <div class="card-well">
        <h2 class="card-title" style="color:var(--brand-ember-text);">Ошибка загрузки экрана</h2>
        <p class="mono muted">${esc(err.message)}</p>
      </div>`;
  }
}
