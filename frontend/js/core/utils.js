export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

export const ICONS = {
  ADD: '✚',
  EDIT: '✎',
  DEL: '✖',
};

export function esc(val) {
  return String(val ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

export function fmtDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return d.toLocaleDateString('ru-RU');
}

export function sortRows(rows, sortState, getters) {
  const { key, dir } = sortState;
  const getter = getters[key];
  if (!getter) return rows;
  const mult = dir === 'asc' ? 1 : -1;
  return [...rows].sort((a, b) => {
    const va = getter(a);
    const vb = getter(b);
    if (typeof va === 'number' && typeof vb === 'number') return (va - vb) * mult;
    return String(va ?? '').localeCompare(String(vb ?? ''), 'ru', { numeric: true, sensitivity: 'base' }) * mult;
  });
}

export function sortTh(label, key, sortState) {
  const active = sortState.key === key;
  const ind = active ? (sortState.dir === 'asc' ? '▲' : '▼') : '';
  return `<th class="sortable" data-sort="${key}">${esc(label)}<span class="sort-ind">${ind}</span></th>`;
}

export function bindSortHeaders(root, sortState, onSort) {
  $$('th[data-sort]', root).forEach((th) => {
    th.addEventListener('click', () => {
      const key = th.dataset.sort;
      if (sortState.key === key) {
        sortState.dir = sortState.dir === 'asc' ? 'desc' : 'asc';
      } else {
        sortState.key = key;
        sortState.dir = 'asc';
      }
      onSort();
    });
  });
}

export function buildSystemOptions(systems, selectedId = null) {
  const byParent = {};
  systems.forEach((s) => {
    const key = s.parent_id ?? 'root';
    (byParent[key] ||= []).push(s);
  });

  const opts = [`<option value="">— Верхний уровень проекта / Авто по KKS —</option>`];
  const walk = (parentKey, depth) => {
    (byParent[parentKey] || []).forEach((node) => {
      const pad = depth > 0 ? `${' '.repeat(depth * 3)}↳ ` : '';
      const sel = String(selectedId) === String(node.id) ? 'selected' : '';
      opts.push(`<option value="${node.id}" ${sel}>${pad}${esc(node.code)} — ${esc(node.name_rus)}</option>`);
      walk(node.id, depth + 1);
    });
  };
  walk('root', 0);
  return opts.join('');
}

/**
 * Детерминированный генератор хаотичной ауры для плитки по ID сущности (U2).
 * Исключает одинаковый повторяющийся градиент и не «прыгает» при ререндере.
 */
export function tileAuraStyle(seedValue) {
  let h = 2166136261 >>> 0;
  const str = String(seedValue ?? 'tile');
  for (let i = 0; i < str.length; i += 1) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619) >>> 0;
  }
  const next = () => {
    h ^= h << 13; h >>>= 0;
    h ^= h >>> 17; h >>>= 0;
    h ^= h << 5; h >>>= 0;
    return (h % 1000) / 1000;
  };
  const x1 = Math.round(8 + next() * 84);
  const y1 = Math.round(4 + next() * 86);
  const x2 = Math.round(10 + next() * 82);
  const y2 = Math.round(10 + next() * 84);
  const x3 = Math.round(20 + next() * 60);
  const y3 = Math.round(20 + next() * 60);
  const r1 = Math.round(92 + next() * 50);
  const r2 = Math.round(88 + next() * 48);
  const a1 = (0.14 + next() * 0.16).toFixed(2);
  const a2 = (0.12 + next() * 0.14).toFixed(2);
  const a3 = (0.04 + next() * 0.08).toFixed(2);
  return `--aura-x1:${x1}%;--aura-y1:${y1}%;--aura-x2:${x2}%;--aura-y2:${y2}%;--aura-x3:${x3}%;--aura-y3:${y3}%;--aura-r1:${r1}%;--aura-r2:${r2}%;--aura-a1:${a1};--aura-a2:${a2};--aura-a3:${a3};`;
}
