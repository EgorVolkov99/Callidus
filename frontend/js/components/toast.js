import { $ } from '../core/utils.js';

export function toast(msg, kind = 'ok') {
  const stack = $('#toastStack');
  if (!stack) return;
  const el = document.createElement('div');
  el.className = `toast${kind === 'err' ? ' is-err' : (kind === 'warn' ? ' is-warn' : '')}`;
  el.textContent = msg;
  stack.appendChild(el);
  setTimeout(() => el.remove(), 3800);
}
