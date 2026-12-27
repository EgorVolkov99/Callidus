import { esc, tileAuraStyle, ICONS } from '../core/utils.js';

export function renderCreateTile({ id = 'btnTileCreate', label = 'Создать' }) {
  return `
    <button type="button" class="create-tile" id="${esc(id)}" title="${esc(label)}" aria-label="${esc(label)}">
      <span class="create-tile-plus">${ICONS.ADD}</span>
      <span class="create-tile-label">${esc(label)}</span>
    </button>`;
}

export function renderMediaTile({
  seed,
  id,
  idx = 0,
  openAttr,
  photoUrl = '',
  stampNumber = '',
  topLeftHtml = '',
  topRightHtml = '',
  microTag = '',
  title = '',
  subtitle = '',
  actionsHtml = '',
  selectable = false,
  selected = false,
}) {
  const aura = photoUrl ? '' : ` style="${tileAuraStyle(seed)}"`;
  const leftBlock = stampNumber !== ''
    ? `<div class="stamp-tile stamp-sm"><span>${esc(stampNumber)}</span></div>`
    : topLeftHtml;

  const hoverPickBtn = selectable
    ? `<button type="button" class="tile-act-btn" data-tile-pick="${esc(id)}" data-tile-idx="${idx}" title="Выбрать (Ctrl+клик)">✓</button>`
    : '';

  return `
    <article class="media-tile ${photoUrl ? 'has-photo' : ''} ${selected ? 'is-selected' : ''}"
             ${openAttr}="${esc(id)}" data-tile-id="${esc(id)}" data-tile-idx="${idx}"${aura}>
      ${photoUrl ? `<img class="media-tile-bg" src="${esc(photoUrl)}" alt="${esc(title)}" />` : ''}
      <div class="media-tile-top">
        ${leftBlock}
        <div class="media-tile-top-right">
          ${topRightHtml}
          ${selectable ? `<span class="tile-select-dot" aria-hidden="true">✓</span>` : ''}
        </div>
      </div>
      <div class="media-tile-bottom">
        <div class="micro-tag">${esc(microTag)}</div>
        <h2 class="media-tile-title">${esc(title)}</h2>
        <div class="media-tile-sub">${esc(subtitle)}</div>
      </div>
      <div class="tile-hover-actions" onclick="event.stopPropagation()">
        ${hoverPickBtn}
        ${actionsHtml}
      </div>
    </article>`;
}
