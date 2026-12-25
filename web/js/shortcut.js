// Sets up the iOS Shortcut. iOS lets no page write into a Shortcut, but a page may run one with a text.
// This one keeps the address it is run with and sends everything shared afterwards there.

import { $, h, icon } from './dom.js';
import { t } from './mobile-text.js';

const NAME = 'Send to PC';
const SHORTCUT = 'shortcuts://'; // TODO: its iCloud link, as soon as it is shared

/** @param {string} address where the PC takes files from a Shortcut, with the key */
export function openSetup(address) {
  const dialog = $('#setup');
  const run = `shortcuts://run-shortcut?name=${encodeURIComponent(NAME)}&input=text&text=${encodeURIComponent(address)}`;
  const tasks = [
    h('a', { class: 'btn', href: SHORTCUT }, t('addShortcut')),
    h('a', { class: 'btn', href: run }, t('connectShortcut')),
    h('button', { class: 'btn', onclick: () => dialog.close() }, t('done')),
  ];
  // The next thing to do is always the dark button.
  const mark = (next) => tasks.forEach((task, i) => task.classList.toggle('primary', i === next));
  tasks.slice(0, -1).forEach((task, i) => task.addEventListener('click', () => {
    if (!task.classList.contains('done')) task.prepend(icon('check'));
    task.classList.add('done');
    mark(i + 1);
  }));
  mark(0);

  dialog.replaceChildren(
    h('h2', { id: 'setup-title', tabindex: -1, autofocus: true }, t('setupTitle')),
    h('ol', {}, ['setupAdd', 'setupConnect', 'setupUse'].map((step, i) => h('li', { style: { '--i': i + 1 } },
      h('span', { class: 'mono' }, String(i + 1)),
      h('div', {}, h('h3', {}, t(step)), h('p', {}, t(`${step}Note`)), tasks[i])))));
  dialog.showModal();
}
