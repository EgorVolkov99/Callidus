export const THEME_KEY = 'callidus-theme';
export const EQ_VIEW_KEY = 'callidus-eq-view';
export const PROJ_VIEW_KEY = 'callidus-proj-view';

export const TASK_STATUS_LABELS = {
  open: 'Открыта',
  in_progress: 'В работе',
  in_review: 'На проверке',
  done: 'Завершена',
  archived: 'Архив',
};

export const TASK_TYPE_LABELS = {
  initial_release: 'Первичный выпуск',
  remark_fix: 'Замечания заказчика',
  revision: 'Изменение (ИИ)',
};

export const VER_STATUS_LABELS = {
  draft: 'Черновик',
  in_review: 'На согласовании',
  approved: 'Утверждён',
  superseded: 'Заменён',
  annulled: 'Аннулирован',
};

export const SIGNER_ROLES = {
  designer: 'Разработал',
  inspector: 'Проверил',
  approver: 'Утвердил',
  norm_control: 'Нормоконтроль',
  metrologist: 'Метролог',
};

function readStorage(key, fallback) {
  try { return localStorage.getItem(key) || fallback; } catch { return fallback; }
}

export function writeStorage(key, value) {
  try { localStorage.setItem(key, value); } catch (_) {}
}

export const state = {
  docTypes: [],
  templates: { masters: ['base', 'nikimt'], languages: ['rus-eng', 'rus', 'eng'], signatures: [] },
  organizations: [],
  activeJobsCount: 0,
  pollTimer: null,
  projView: readStorage(PROJ_VIEW_KEY, 'tiles'),
  eqView: readStorage(EQ_VIEW_KEY, 'tiles'),
  sortProj: { key: 'updated', dir: 'desc' },
  sortEq: { key: 'name', dir: 'asc' },
  sortTasks: { key: 'updated', dir: 'desc' },
  sortDocs: { key: 'designation', dir: 'asc' },
  showAllMatrixCols: false,
  selectedMatrixRows: new Set(),
  selectedMatrixDocs: new Set(),
  matrixGroupMode: 'kd',
  matrixGroupFilter: '',
  dirtyGuard: null, // () => boolean — возвращает true, если есть несохранённые правки
};

export const getIssuers = () => state.organizations.filter((o) => o.is_issuer);
export const getManufacturers = () => state.organizations.filter((o) => o.is_manufacturer);
export const getSuppliers = () => state.organizations.filter((o) => o.is_supplier);

export function setDirtyGuard(fn) {
  state.dirtyGuard = typeof fn === 'function' ? fn : null;
}

export function clearDirtyGuard() {
  state.dirtyGuard = null;
}
