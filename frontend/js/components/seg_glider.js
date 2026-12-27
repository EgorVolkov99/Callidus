import { $$ } from '../core/utils.js';

const observedTracks = new WeakSet();

export function syncGlider(trackEl) {
  if (!trackEl) return;
  const glider = trackEl.querySelector(':scope > .seg-glider');
  if (!glider) return;
  const active = trackEl.querySelector(':scope > .is-active');
  if (!active) {
    glider.style.opacity = '0';
    return;
  }
  glider.style.width = `${active.offsetWidth}px`;
  glider.style.transform = `translateX(${active.offsetLeft}px)`;
  glider.style.opacity = '1';

  if (!observedTracks.has(trackEl) && typeof ResizeObserver !== 'undefined') {
    observedTracks.add(trackEl);
    const ro = new ResizeObserver(() => {
      const cur = trackEl.querySelector(':scope > .is-active');
      if (cur && glider) {
        glider.style.width = `${cur.offsetWidth}px`;
        glider.style.transform = `translateX(${cur.offsetLeft}px)`;
      }
    });
    ro.observe(trackEl);
  }
}

export function syncAllGliders(root = document) {
  $$('.seg-track', root).forEach((t) => requestAnimationFrame(() => syncGlider(t)));
}

export function mountGliders(root = document) {
  $$('.seg-track', root).forEach((track) => {
    const glider = track.querySelector(':scope > .seg-glider');
    if (!glider) return;
    glider.style.transition = 'none';
    syncGlider(track);
    void glider.offsetWidth;
    glider.style.transition = '';
  });
}

export function activateTrackButton(track, btn) {
  if (!track || !btn) return;
  $$(':scope > button, :scope > a', track).forEach((el) => el.classList.toggle('is-active', el === btn));
  syncGlider(track);
}
