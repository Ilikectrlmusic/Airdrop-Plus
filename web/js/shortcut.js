// Fills in the iOS Shortcut. iOS lets no page write into a Shortcut, so each value goes there with one tap and a paste.

import { $, copyText, h, icon } from './dom.js';
import { t } from './mobile-text.js';

const SHORTCUT = 'https://www.icloud.com/shortcuts/87c14547b1de4195b903ce1d18495c2f';
const EDITOR = `shortcuts://open-shortcut?name=${encodeURIComponent('AirDrop Plus')}`;
const PRESET = { Port: '53843' }; // what the Shortcut comes with

/** @param {Record<string, string>} values by the name they have in the Shortcut */
export function openSetup(values) {
  const dialog = $('#setup');
  const finish = h('button', { class: 'btn', onclick: () => dialog.close() }, t('done'));
  const missing = Object.entries(values).filter(([name, value]) => PRESET[name] !== value);
  const tasks = [
    h('a', { class: 'btn', href: SHORTCUT, target: '_blank', rel: 'noopener noreferrer' }, t('addShortcut')),
    ...missing.map(([name, value]) => h('a', { class: 'btn', href: EDITOR, 'aria-label': `${t('copy')} ${name}`, onclick: () => copyText(value) }, t('copy'))),
    finish,
  ];
  // The next thing to do is always the dark button.
  const mark = (next) => tasks.forEach((task, i) => task.classList.toggle('primary', i === next));
  tasks.slice(0, -1).forEach((task, i) => task.addEventListener('click', () => {
    task.classList.add('done');
    task.replaceChildren(icon('check'), i ? t('copied') : t('addShortcut'));
    mark(tasks.findIndex((other) => !other.classList.contains('done')));
  }));
  mark(0);

  const step = (n, title, note, ...more) => h('li', { style: { '--i': n } }, h('span', { class: 'mono' }, String(n)),
    h('div', {}, h('h3', {}, t(title)), h('p', {}, t(note)), ...more));
  dialog.replaceChildren(
    h('h2', { id: 'setup-title', tabindex: -1, autofocus: true }, t('setupTitle')),
    h('ol', {},
      step(1, 'setupAdd', 'setupAddNote', tasks[0]),
      step(2, 'setupFill', 'setupFillNote', missing.map(([name, value], i) => h('div', { class: 'value' },
        h('span', {}, name, h('b', { class: 'mono' }, value)), tasks[i + 1]))),
      step(3, 'setupUse', 'setupUseNote', finish)));
  dialog.showModal();
}
