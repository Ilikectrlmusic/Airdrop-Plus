import { h, icon } from './dom.js';
import { t } from './desktop-text.js';

/** Flip a button to a tick for a moment. */
function confirmTick(node, name) {
  node.replaceChildren(icon('check'));
  setTimeout(() => node.replaceChildren(icon(name)), 1400);
}

/** Open a dialog, but leave the title bar usable. A modal one would lock it, and the window could not be closed. */
export function openBelowBar(dialog) {
  const before = document.activeElement;
  const below = [...document.querySelectorAll('main, dialog[open]')].filter((node) => !node.inert);
  const outside = (e) => { if (e.target === document.body && !dialog.inert) dialog.requestClose(); };
  below.forEach((node) => { node.inert = true; });
  document.body.addEventListener('click', outside);
  dialog.addEventListener('close', () => {
    document.body.removeEventListener('click', outside);
    below.forEach((node) => { node.inert = false; });
    before?.focus();
  }, { once: true });
  dialog.show();
}

export const closeButton = (close) =>
  h('button', { class: 'tool close', 'aria-label': t('close'), title: t('close'), onclick: close }, icon('close'));

export function copyButton(text) {
  const node = h('button', { class: 'tool', 'aria-label': t('copy'), title: t('copy') }, icon('copy'));
  // The window is served from 127.0.0.1, a secure context, so the clipboard API is available.
  node.addEventListener('click', () => navigator.clipboard.writeText(text()).then(() => confirmTick(node, 'copy')));
  return node;
}
