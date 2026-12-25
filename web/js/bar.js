// The title bar of the window. Windows itself moves, sizes and snaps the window wherever the styles say `app-region: drag`.

import { $, h, icon } from './dom.js';
import { t } from './desktop-text.js';

const name = (node, key) => { node.title = t(key); node.setAttribute('aria-label', t(key)); };

function frameButton(key, onclick, ...icons) {
  const node = h('button', { class: `tool ${key}`, onclick }, ...icons.map(icon));
  name(node, key);
  return node;
}

export function drawBar(api) {
  const size = frameButton('maximize', () => api.toggle_maximized(), 'maximize', 'restore');
  $('#frame-buttons').replaceChildren(
    frameButton('minimize', () => api.minimize(), 'minimize'), size, frameButton('close', () => api.hide(), 'close'));
  addEventListener('maximized', ({ detail }) => {
    document.body.toggleAttribute('data-maximized', detail);
    name(size, detail ? 'restore' : 'maximize');
  });
  addEventListener('focus', () => document.body.removeAttribute('data-away'));
  addEventListener('blur', () => document.body.setAttribute('data-away', ''));
}
