// How to set up the iOS Shortcut. The phone beside the steps is drawn here and carries this
// PC's own values, so it can not go out of date the way a video does.

import { $, h, icon } from './dom.js';
import { closeButton } from './desktop-dialogs.js';
import { t } from './desktop-text.js';
import { QrCanvas } from './qr.js';

const SHORTCUT = 'AirDrop Plus'; // its name on iCloud
const RUNS = 3;
const EASE = 'cubic-bezier(.2, .8, .2, 1)';
const RISE = { opacity: 0, translate: '0 10px' };
const FADE = { opacity: 0 };
const SHEET = { translate: '0 100%' };
const TYPED = { clipPath: 'inset(0 100% 0 0)' };
const POP = { opacity: 0, scale: '.4' };
const REST = { opacity: 1, translate: '0 0', scale: '1', clipPath: 'inset(0 0 0 0)' };

/** All parts of a scene share one clock. Each says from when until when it is there, 0 to 1.
    The style sheet holds the last picture, which is also all there is without animations. */
function scene(ms) {
  const parts = [];
  const show = (node, from, to = 1, hidden = RISE) => {
    const seen = Object.fromEntries(Object.keys(hidden).map((key) => [key, REST[key]]));
    const leaves = to < 1 ? [{ ...seen, offset: to, easing: EASE }, { ...hidden, offset: to + .05 }, { ...hidden, offset: 1 }] : [];
    parts.push([node, [{ ...hidden, offset: 0 }, { ...hidden, offset: from, easing: EASE }, { ...seen, offset: from + .06 }, ...leaves]]);
    if (to < 1) node.classList.add('passing');
    return node;
  };
  const tap = (at) => {
    const node = h('i', { class: 'tap' });
    parts.push([node, [
      { opacity: 0, scale: 1.8, offset: 0 }, { opacity: 0, scale: 1.8, offset: at - .05, easing: EASE },
      { opacity: .9, scale: 1, offset: at }, { opacity: 0, scale: 1.5, offset: at + .06 }, { opacity: 0, scale: 1.5, offset: 1 },
    ]]);
    return node;
  };
  const play = () => {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    for (const [node, frames] of parts) node.animate(frames, { duration: ms, iterations: RUNS });
  };
  return { show, tap, play };
}

const tile = (extra = '') => h('span', { class: `tile ${extra}` }, icon('send'));
const line = (...content) => h('div', { class: 'line' }, ...content);

function installScene(app) {
  const canvas = h('canvas', { class: 'qr', role: 'img', 'aria-label': t('step1') });
  app.api.shortcut(app.useIp).then((s) => new QrCanvas(canvas).show(s.qr));
  return { nodes: [h('div', { class: 'scan' }, canvas)], play() {}, spoken: true };
}

function valuesScene(app) {
  const { show, tap, play } = scene(8000);
  const row = (label, example, field, at) => line(h('span', {}, label),
    h('span', { class: 'value' },
      show(h('s', {}, example), 0, at, FADE),
      show(h('b', { class: 'mono' }, String(app.settings[field])), at + .04, 1, TYPED)),
    tap(at));
  return {
    nodes: [
      h('div', { class: 'top' }, tile('small'), SHORTCUT, icon('arrow')),
      h('div', { class: 'card' }, h('strong', {}, 'Dictionary'),
        row('DeviceID', '', 'device_id', .12), row('Key', '123456', 'key', .36), row('Port', '53843', 'port', .6)),
      h('div', { class: 'card faint' }, line(), line(), line()),
    ],
    play,
  };
}

function shareScene(app) {
  const { show, tap, play } = scene(9000);
  return {
    nodes: [
      h('div', { class: 'photo' }, h('i', { class: 'share' }, icon('share'), tap(.1))),
      show(h('div', { class: 'sheet' },
        h('div', { class: 'apps' }, h('i'), h('i'), h('i'), h('i')),
        h('div', { class: 'card' }, line('Copy', icon('copy')), line('Save to Files', icon('folder')),
          line(h('strong', {}, SHORTCUT), tile('small'), tap(.38)))), .15, 1, SHEET),
      show(h('div', { class: 'ask' }, h('strong', {}, 'Allow access?'),
        h('span', {}, 'Allow Once'), h('span', { class: 'yes' }, 'Always Allow', tap(.62)), h('span', {}, 'Don’t Allow')), .44, .66, POP),
      show(h('div', { class: 'toast' }, icon('check'), `Sent to ${app.pc}`), .76),
    ],
    play,
  };
}

function homeScene() {
  const { show, tap, play } = scene(7000);
  const details = h('div', { class: 'cover' },
    h('div', { class: 'top' }, tile('small'), SHORTCUT, h('i', { class: 'spot' }, icon('arrow'), tap(.1))),
    show(h('div', { class: 'card' }, line('Rename'), line(h('strong', {}, 'Add to Home Screen'), tap(.4)), line('Duplicate')), .15));
  return {
    nodes: [
      h('div', { class: 'grid' }, Array.from({ length: 11 }, () => h('i')),
        h('span', { class: 'app' }, show(tile(), .6, 1, POP), show(h('small', {}, 'AirDrop'), .64, 1, FADE))),
      show(details, 0, .5, FADE),
    ],
    play,
  };
}

function tapScene() {
  const { show, tap, play } = scene(8000);
  const path = ['Accessibility', 'Touch', 'Back Tap', 'Double Tap', SHORTCUT];
  return {
    nodes: [
      h('div', { class: 'back' }, h('i', { class: 'lens' }), h('span', { class: 'spot' }, show(tile('big'), .84, 1, POP), tap(.72), tap(.8))),
      show(h('div', { class: 'cover' }, h('div', { class: 'top' }, 'Settings'),
        h('div', { class: 'card' }, path.map((name, i) => show(line(h('strong', {}, name), tap(.09 + i * .1)), i * .1)))), 0, .58, FADE),
    ],
    play,
  };
}

const values = (app) => h('div', {}, [['DeviceID', 'device_id'], ['Key', 'key'], ['Port', 'port']].map(([label, field]) =>
  h('div', { class: 'pair-row' }, h('span', {}, label), h('span', { class: 'mono' }, String(app.settings[field])))));

export function openGuide(app) {
  const dialog = $('#guide');
  const media = h('div', { class: 'guide-media' });
  const steps = [{ draw: installScene }, { draw: valuesScene, extra: values }, { draw: shareScene }, { draw: homeScene }, { draw: tapScene }];
  const buttons = steps.map((_, i) => h('button', { 'aria-expanded': 'false', onclick: () => select(i) },
    h('span', { class: 'mono' }, String(i + 1)), t(`step${i + 1}`)));

  function select(index) {
    buttons.forEach((b, i) => b.setAttribute('aria-expanded', String(i === index)));
    const { nodes, play, spoken } = steps[index].draw(app);
    // The steps say in words what the drawings show. Only the code is more than a drawing.
    media.replaceChildren(h('div', { class: 'frame', 'aria-hidden': spoken ? null : 'true' }, ...nodes));
    play();
  }

  dialog.onclick = (e) => { if (e.target === dialog) dialog.close(); };
  dialog.replaceChildren(
    h('div', { class: 'guide-steps' },
      h('h2', { id: 'guide-title' }, t('guideTitle')),
      h('p', { class: 'muted' }, t('guideBody')),
      h('ol', {}, steps.map(({ extra }, i) => h('li', { class: 'step' }, buttons[i],
        h('div', { class: 'step-body' }, h('div', {}, h('p', { class: 'muted' }, t(`step${i + 1}Body`)), extra?.(app))))))),
    media,
    closeButton(() => dialog.close()));
  dialog.showModal();
  select(0);
}
