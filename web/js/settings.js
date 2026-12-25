// The settings live on the screen of the PC that is drawn on the stage: opening them dives into it.
// Every tile shows what its setting does, and its picture moves along when it changes.

import { $, h, icon, sketch } from './dom.js';
import { closeButton, copyButton } from './desktop-dialogs.js';
import { folderField, toggle } from './desktop.js';
import { t } from './desktop-text.js';
import { openGuide } from './guide.js';

const THEMES = ['system', 'light', 'dark'];
const LETTERS = 'abcdefghjkmnpqrstuvwxyz23456789';
const MAX_FLAPS = 12;
const RAYS = Array.from({ length: 16 }, (_, i) => {
  const x = Math.cos((i * Math.PI) / 8), y = Math.sin((i * Math.PI) / 8);
  return `M${x * 64} ${y * 64}L${x * 77} ${y * 77}`;
}).join('');
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const root = document.documentElement;

/** Change the page between two pictures of it. `x` and `y` say where the change starts. */
function transition(type, x, y, update) {
  if (reduced.matches || document.hidden || !document.startViewTransition) return update();
  root.style.setProperty('--x', `${x}px`);
  root.style.setProperty('--y', `${y}px`);
  return document.startViewTransition({ update, types: [type] }).updateCallbackDone;
}

const middle = (node) => {
  const { x, y, width, height } = node.getBoundingClientRect();
  return [x + width / 2, y + height / 2];
};

export function openSettings(app, { askKey = false } = {}) {
  const dialog = $('#settings');
  const close = () => transition('dive', ...middle($('#pc')), () => dialog.close());
  dialog.scrollTop = 0;
  dialog.oncancel = (e) => { e.preventDefault(); close(); }; // Escape
  dialog.onclick = (e) => { if (e.target === dialog) close(); };
  dialog.replaceChildren(
    h('header', { class: 'settings-head' },
      h('h2', { id: 'settings-title', tabindex: -1, autofocus: true }, t('settings')),
      h('span', { class: 'muted' }, t('version', { v: app.version })),
      h('button', { class: 'link', onclick: () => app.api.open_github() }, 'GitHub'),
      closeButton(close)),
    h('div', { class: 'tiles' }, [
      themeTile(app), keyTile(app, askKey), folderTile(), startTile(app), helloTile(app), networkTile(app), shortcutTile(app),
    ].map((tile, i) => { tile.style.setProperty('--i', i); return tile; })));
  transition('dive', ...middle($('#pc')), () => dialog.showModal());
}

// ---- tiles -----------------------------------------------------------------

const art = (name, ...parts) => h('div', { class: `art ${name}`, 'aria-hidden': 'true' }, ...parts);
const tool = (name, label, onclick) => h('button', { class: 'tool', 'aria-label': t(label), title: t(label), onclick }, icon(name));

/** A tile that can put a question in front of its content. */
function askingTile(name, ...content) {
  const inside = h('div', { class: 'inside' }, ...content);
  const tile = h('section', { class: `tile ${name}` }, inside);
  const answer = () => { $('.asking', tile)?.remove(); inside.inert = false; };
  const ask = (text, ...buttons) => {
    answer();
    inside.inert = true;
    tile.append(h('div', { class: 'asking', role: 'alert' }, h('p', {}, text), h('div', {}, ...buttons)));
  };
  const tell = (text) => ask(text, h('button', { class: 'btn', onclick: answer }, t('ok')));
  return { tile, ask, answer, tell };
}

function themeTile(app) {
  const options = THEMES.map((theme) => {
    const input = h('input', { type: 'radio', name: 'theme', value: theme, checked: app.settings.theme === theme });
    const label = h('label', {}, input, icon(theme), t(theme));
    input.addEventListener('change', () => transition('theme', ...middle(label), () => app.save({ theme })));
    return label;
  });
  return h('section', { class: 'tile theme' },
    art('sky', Array.from({ length: 14 }, () => h('i', { class: 'star' })),
      h('div', { class: 'wheel' }, h('i', { class: 'sun' }, sketch('-80 -80 160 160', RAYS)), h('i', { class: 'moon' })),
      h('div', { class: 'land' }, h('i', { class: 'little-pc' }), sketch('0 0 100 40', 'M0 6Q50 56 100 14'), h('i', { class: 'little-phone' }))),
    h('h3', { id: 'theme-title' }, t('theme')),
    h('div', { class: 'choice', role: 'radiogroup', 'aria-labelledby': 'theme-title' }, options, h('i', { class: 'pill' })));
}

function keyTile(app, askNow) {
  const flaps = h('div', { class: 'flaps', role: 'img' });
  let shown = false;
  const paint = () => {
    flaps.setAttribute('aria-label', shown ? app.settings.key : t('keyHidden'));
    eye.setAttribute('aria-pressed', String(shown));
    turn(flaps, app.settings.key, shown);
  };
  const eye = tool('eye', 'show', () => { shown = !shown; paint(); });
  const { tile, ask, answer, tell } = askingTile('key',
    h('div', { class: 'tile-head' }, h('h3', {}, t('key')), eye, tool('retry', 'newKey', () => question()), copyButton(() => app.settings.key)),
    flaps);
  const replace = async () => {
    const error = await app.newKey();
    if (error) return tell(error);
    answer();
    shown = true;
    paint();
  };
  const question = () => ask(t('newKeyAsk'),
    h('button', { class: 'btn primary', onclick: replace }, t('replaceKey')),
    h('button', { class: 'btn', onclick: answer }, t('keepKey')));
  paint();
  if (askNow) question();
  return tile;
}

/** Turn the flaps to a text, like the board at a station. A long key gets a single wide one. */
function turn(flaps, text, open) {
  const signs = text.length <= MAX_FLAPS ? [...text] : [text];
  if (flaps.children.length !== signs.length) flaps.replaceChildren(...signs.map(() => h('span', { class: 'mono' })));
  signs.forEach((sign, i) => roll(flaps.children[i], open ? sign : '•'.repeat(sign.length), open && signs.length > 1 ? 4 + i : 0));
}

async function roll(flap, sign, turns) {
  const run = flap.run = (flap.run ?? 0) + 1;
  for (let left = turns; left >= 0; left--) {
    if (flap.run !== run) return; // turned again in the meantime
    flap.textContent = left ? LETTERS[Math.floor(Math.random() * LETTERS.length)] : sign;
    if (reduced.matches) continue;
    await flap.animate([{ transform: 'perspective(240px) rotateX(-88deg)' }, { transform: 'perspective(240px)' }],
      { duration: left ? 55 : 420, easing: left ? 'linear' : 'cubic-bezier(.3, 1.6, .4, 1)' }).finished.catch(() => {});
  }
}

const folderTile = () => h('section', { class: 'tile folder-tile' },
  art('folder-art', h('i', { class: 'back' }), h('i', { class: 'letter' }), h('i', { class: 'letter' }), h('i', { class: 'front' })),
  folderField());

function switchTile(label, setting, app, picture) {
  const node = toggle(t(label), app.settings[setting], (on) => app.save({ [setting]: on }));
  node.classList.add('tile');
  node.prepend(picture);
  return node;
}

const startTile = (app) => switchTile('autoStart', 'auto_start', app,
  art('screen', h('i', { class: 'glow' }), icon('send')));
const helloTile = (app) => switchTile('startupNotify', 'startup_notify', app,
  art('screen', h('i', { class: 'note' })));

function networkTile(app) {
  const port = h('input', { id: 'port', class: 'mono', inputmode: 'numeric', maxlength: 5, value: app.settings.port, 'aria-label': t('port') });
  const allow = h('button', { class: 'btn' }, t('allow'));
  const row = (label, title, ...end) => h('div', { class: 'pair-row', title }, h('span', {}, label), h('span', { class: 'end' }, ...end));
  const { tile, ask, answer, tell } = askingTile('network',
    row(t('deviceId'), null, h('span', { class: 'mono' }, app.settings.device_id), copyButton(() => app.settings.device_id)),
    row(t('port'), null, port),
    row(t('firewall'), t('network'), allow));
  const offerRestart = () => ask(t('restartAsk'), h('button', { class: 'btn primary', onclick: () => app.api.restart() }, t('restart')),
    h('button', { class: 'btn', onclick: answer }, t('later')));
  port.addEventListener('change', async () => {
    const error = await app.save({ port: port.value });
    if (error) { tell(error); port.value = app.settings.port; } else if (app.needsRestart) offerRestart();
  });
  allow.addEventListener('click', async () => {
    allow.disabled = true;
    const result = await app.api.allow_network();
    allow.disabled = result.ok;
    allow.textContent = t(result.ok ? 'allowed' : 'allow');
    if (!result.ok) tell(result.detail);
  });
  if (app.needsRestart) offerRestart();
  return tile;
}

const shortcutTile = (app) => h('button', { class: 'tile shortcut', onclick: () => openGuide(app) },
  art('share', h('i', { class: 'menu' }, h('i'), h('i'), h('i', { class: 'mine' }, icon('send')))),
  h('span', {}, t('shortcutRow')), h('span', { class: 'go' }, icon('qr')));
