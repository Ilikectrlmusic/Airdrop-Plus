import { $, h, icon, swap } from './dom.js';
import { folderField, toggle } from './desktop.js';
import { t } from './desktop-text.js';
import { QrCanvas } from './qr.js';

function open(dialog, build) {
  dialog.replaceChildren(...build());
  if (!dialog.open) dialog.showModal();
  dialog.onclick = (e) => { if (e.target === dialog) dialog.close(); };
}

const closeButton = (dialog, extra = '') =>
  h('button', { class: `tool ${extra}`, 'aria-label': t('close'), title: t('close'), onclick: () => dialog.close() }, icon('close'));

/** Flip a button to a tick for a moment. */
function confirmTick(node, name) {
  node.replaceChildren(icon('check'));
  setTimeout(() => node.replaceChildren(icon(name)), 1400);
}

function copyButton(text) {
  const node = h('button', { class: 'tool', 'aria-label': t('copy'), title: t('copy') }, icon('copy'));
  // The window is served from 127.0.0.1, a secure context, so the clipboard API is available.
  node.addEventListener('click', () => navigator.clipboard.writeText(text()).then(() => confirmTick(node, 'copy')));
  return node;
}

// ---- settings --------------------------------------------------------------

export function openSettings(app, { askKey = false } = {}) {
  const dialog = $('#settings');
  open(dialog, () => [
    h('div', { class: 'dialog-head' }, h('h2', { id: 'settings-title' }, t('settings')), closeButton(dialog)),
    h('section', { class: 'group' },
      folderField(),
      toggle(t('autoStart'), app.settings.auto_start, (on) => app.save({ auto_start: on })),
      toggle(t('startupNotify'), app.settings.startup_notify, (on) => app.save({ startup_notify: on }))),
    h('section', { class: 'group' }, ...keyRows(app, askKey), deviceRow(app), ...portRows(app), networkRow(app)),
    h('section', { class: 'group' }, shortcutRow(app),
      h('div', { class: 'pair-row muted' }, h('span', {}, t('version', { v: app.version })),
        h('button', { class: 'link', onclick: () => app.api.open_github() }, 'GitHub'))),
  ]);
}

function keyRows(app, askNow) {
  const value = h('span', { class: 'mono' });
  const more = h('div', {});
  let shown = false;
  const paint = () => { value.textContent = shown ? app.settings.key : '•'.repeat(app.settings.key.length); };
  const eye = h('button', { class: 'tool', 'aria-label': t('show'), title: t('show'), 'aria-pressed': 'false' }, icon('eye'));
  eye.addEventListener('click', () => { shown = !shown; eye.setAttribute('aria-pressed', String(shown)); paint(); });

  const replace = async () => {
    const error = await app.newKey();
    if (error) more.replaceChildren(h('p', { class: 'error', role: 'alert' }, error));
    else { more.replaceChildren(); shown = true; paint(); }
  };
  const ask = () => more.replaceChildren(h('div', { class: 'confirm' }, h('p', {}, t('newKeyAsk')),
    h('div', {}, h('button', { class: 'btn primary', onclick: replace }, t('replaceKey')),
      h('button', { class: 'btn', onclick: () => more.replaceChildren() }, t('keepKey')))));

  paint();
  if (askNow) ask();
  const refresh = h('button', { class: 'tool', 'aria-label': t('newKey'), title: t('newKey'), onclick: ask }, icon('retry'));
  return [
    h('div', { class: 'pair-row' }, h('span', {}, t('key')),
      h('span', { class: 'end' }, value, eye, refresh, copyButton(() => app.settings.key))),
    more,
  ];
}

function deviceRow(app) {
  return h('div', { class: 'pair-row' }, h('span', {}, t('deviceId')),
    h('span', { class: 'end' }, h('span', { class: 'mono' }, app.settings.device_id), copyButton(() => app.settings.device_id)));
}

function portRows(app) {
  const input = h('input', { id: 'port', inputmode: 'numeric', maxlength: 5, value: app.settings.port, 'aria-label': t('port') });
  const more = h('div', {});
  const offerRestart = () => more.replaceChildren(h('div', { class: 'confirm' }, h('p', {}, t('restartAsk')),
    h('div', {}, h('button', { class: 'btn primary', onclick: () => app.api.restart() }, t('restart')))));
  input.addEventListener('change', async () => {
    const error = await app.save({ port: input.value });
    if (error) more.replaceChildren(h('p', { class: 'error', role: 'alert' }, error));
    else if (app.needsRestart) offerRestart();
    else more.replaceChildren();
  });
  if (app.needsRestart) offerRestart();
  return [h('div', { class: 'pair-row' }, h('span', {}, t('port')), input), more];
}

function networkRow(app) {
  const error = h('p', { class: 'error', role: 'alert' });
  const button = h('button', { class: 'btn' }, t('allow'));
  button.addEventListener('click', async () => {
    button.disabled = true;
    const result = await app.api.allow_network();
    button.disabled = result.ok;
    button.textContent = t(result.ok ? 'allowed' : 'allow');
    error.textContent = result.ok ? '' : result.detail;
  });
  return h('div', {}, h('div', { class: 'pair-row' }, h('span', {}, t('network')), button), error);
}

function shortcutRow(app) {
  const go = () => { $('#settings').close(); openGuide(app); };
  return h('div', { class: 'pair-row' }, h('span', {}, t('shortcutRow')), h('button', { class: 'btn', onclick: go }, t('setUp')));
}

// ---- iOS Shortcut guide ------------------------------------------------------

export function openGuide(app) {
  const dialog = $('#guide');
  const media = h('div', { class: 'guide-media' });
  const gif = (name) => () => [h('img', { src: `/static/${name}.GIF`, alt: '' })];
  const code = () => {
    const canvas = h('canvas', { class: 'qr', role: 'img', 'aria-label': t('step1') });
    app.api.shortcut().then((s) => new QrCanvas(canvas).show(s.qr));
    return [canvas];
  };
  const values = () => h('div', {}, [['DeviceID', 'device_id'], ['Key', 'key'], ['Port', 'port']].map(([label, field]) =>
    h('div', { class: 'pair-row' }, h('span', {}, label), h('span', { class: 'mono' }, String(app.settings[field])))));

  const steps = [
    { title: 'step1', body: 'step1Body', media: code },
    { title: 'step2', body: 'step2Body', media: gif('DeviceID'), extra: values },
    { title: 'step3', body: 'step3Body', media: gif('Home_screen') },
    { title: 'step4', body: 'step4Body', media: gif('Double_tap') },
  ];
  const buttons = steps.map((step, i) => h('button', { 'aria-expanded': 'false', onclick: () => select(i) },
    h('span', { class: 'mono' }, String(i + 1)), t(step.title)));

  function select(index) {
    buttons.forEach((b, i) => b.setAttribute('aria-expanded', String(i === index)));
    media.replaceChildren(h('div', { class: 'frame' }, ...steps[index].media()));
  }

  open(dialog, () => [
    h('div', { class: 'guide-steps' },
      h('h2', { id: 'guide-title' }, t('guideTitle')),
      h('p', { class: 'muted' }, t('guideBody')),
      h('ol', {}, steps.map((step, i) => h('li', { class: 'step' }, buttons[i],
        h('div', { class: 'step-body' }, h('div', {}, h('p', { class: 'muted' }, t(step.body)), step.extra?.())))))),
    media,
    closeButton(dialog, 'close'),
  ]);
  select(0);
}
