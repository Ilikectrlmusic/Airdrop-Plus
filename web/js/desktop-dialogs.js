import { h, icon } from './dom.js';
import { t } from './desktop-text.js';

/** Flip a button to a tick for a moment. */
function confirmTick(node, name) {
  node.replaceChildren(icon('check'));
  setTimeout(() => node.replaceChildren(icon(name)), 1400);
}

export const closeButton = (close) =>
  h('button', { class: 'tool close', 'aria-label': t('close'), title: t('close'), onclick: close }, icon('close'));

export function copyButton(text) {
  const node = h('button', { class: 'tool', 'aria-label': t('copy'), title: t('copy') }, icon('copy'));
  // The window is served from 127.0.0.1, a secure context, so the clipboard API is available.
  node.addEventListener('click', () => navigator.clipboard.writeText(text()).then(() => confirmTick(node, 'copy')));
  return node;
}
