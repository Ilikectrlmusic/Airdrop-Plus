import { $, bump, collapse, extension, formatSize, formatTime, h, hitsControl, icon, shortLink, swap } from './dom.js';
import { t } from './desktop-text.js';
import { openSettings } from './desktop-dialogs.js';
import { openGuide } from './guide.js';
import { QrCanvas } from './qr.js';
import { Thread } from './thread.js';

const POLL_MS = 400;
const MAX_FLYING = 5;

const app = {
  api: null,
  pc: '',
  version: '',
  settings: null,
  mode: 'pair', // welcome, setup, pair, home
  link: 'none', // none, offline, live
  phone: null,
  network: null,
  useIp: false,
  rev: 0,
  items: [],
  incoming: null,
  notice: '',
  dragging: false,
};

const body = document.body;
const stage = $('#stage');
const qr = new QrCanvas($('#qr'));
const thread = new Thread($('#thread'), threadEnds, { sag: 78, reach: 54 });
const thumbs = new Map();

function threadEnds() {
  const pc = $('#pc').getBoundingClientRect();
  const phone = $('#phone').getBoundingClientRect();
  return [{ x: pc.right + 5, y: pc.top + pc.height / 2 }, { x: phone.left - 5, y: phone.top + phone.height / 2 }];
}

const phoneName = () => app.phone?.name || t('phone');

// ---- modes ---------------------------------------------------------------

function setMode(mode) {
  app.mode = mode;
  body.dataset.mode = mode;
  thread.sag = mode === 'home' ? 46 : 78; // at home the headline sits right under the string
  thread.wake(1200); // the devices slide to new places
  if (mode === 'pair') showQr();
  else qr.hide();
  renderCopy();
  renderTags();
}

async function showQr() {
  const pairing = await app.api.pairing(app.useIp);
  if (app.mode !== 'pair') return;
  qr.show(pairing.qr);
  $('#qr-note').textContent = pairing.address.replace('http://', '');
}

function heading(text) {
  return h('h1', {}, text);
}

function button(label, onclick, primary = false) {
  return h('button', { class: primary ? 'btn primary' : 'btn', onclick }, label);
}

const link = (label, onclick) => h('button', { class: 'link', onclick }, label);

const COPY = {
  welcome: () => [
    heading(t('welcomeTitle')),
    h('p', {}, t('welcomeBody')),
    h('div', { class: 'actions' }, button(t('start'), () => setMode('setup'), true)),
  ],
  setup: () => [
    heading(t('setupTitle')),
    folderField(),
    toggle(t('autoStart'), app.settings.auto_start, (on) => save({ auto_start: on })),
    h('p', {}, t('setupNote')),
    h('div', { class: 'actions' }, button(t('continue'), finishSetup, true)),
    h('p', { class: 'error', id: 'setup-error', role: 'alert' }),
  ],
  pair: () => [
    heading(t('pairTitle')),
    h('p', {}, app.notice || t('pairBody')),
    h('div', { class: 'actions' },
      link(t(app.useIp ? 'useName' : 'useIp'), () => { app.useIp = !app.useIp; showQr(); renderCopy(); }),
      link(t('useShortcut'), () => openGuide(app))),
    app.phone && button(t('back'), () => setMode('home')),
  ],
  home: () => [
    heading(homeTitle()),
    h('div', { class: 'actions' },
      button(t('chooseFiles'), () => app.api.pick_files(), true),
      button(t('sendClipboard'), sendClipboard)),
    h('p', { hidden: !app.notice }, app.notice),
  ],
};

function homeTitle() {
  if (app.dragging) return t('dropTitle');
  const { incoming } = app;
  return incoming ? t('receivingTitle', { n: incoming.done + 1, total: incoming.total }) : t('homeTitle');
}

/** Change only the words that changed. The buttons stay put, under the pointer and focused. */
function updateHome() {
  const title = $('#copy h1'), note = $('#copy p');
  if (title.textContent !== homeTitle()) {
    title.textContent = homeTitle();
    title.animate([{ opacity: 0, translate: '0 8px' }, { opacity: 1, translate: '0 0' }], { duration: 260, easing: 'cubic-bezier(.2, .8, .2, 1)' });
  }
  note.textContent = app.notice;
  note.hidden = !app.notice;
}

let shownCopy = '';
function renderCopy() {
  const { mode } = app;
  const key = JSON.stringify([mode, mode === 'pair' && [app.notice, app.useIp, !!app.phone]]);
  if (key !== shownCopy) swap($('#copy'), COPY[mode]());
  else if (mode === 'home') updateHome();
  shownCopy = key;
}

let noticeTimer;
function notify(text) {
  app.notice = text;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => { app.notice = ''; renderCopy(); }, 6000);
  renderCopy();
}

function renderTags() {
  $('#pc-name').textContent = app.pc;
  const folder = app.settings.save_path.split(/[\\/]/).filter(Boolean).pop() || app.settings.save_path;
  $('#pc-note').textContent = t('savesTo', { folder });
  $('#phone-name').textContent = phoneName();
  const seen = app.phone?.ts ? t('lastSeen', { time: formatTime(app.phone.ts) }) : t('offline');
  $('#phone-note').textContent = app.link === 'live' ? t('connected') : seen;
}

function renderAlert() {
  const alert = $('#alert');
  const down = app.network?.server_error;
  // The setup asks for permission itself.
  const blocked = app.network?.blocked && !['welcome', 'setup'].includes(app.mode);
  const kind = down ? 'down' : blocked ? 'blocked' : app.settings.weak_key ? 'weak' : '';
  if (alert.dataset.kind === kind) return;
  alert.dataset.kind = kind;
  alert.hidden = !kind;
  if (down) alert.replaceChildren(t('serverDown', { port: app.network.port }), link(t('changePort'), () => openSettings(app)));
  else if (blocked) alert.replaceChildren(t('blocked'), link(t('allow'), letPhonesIn));
  else if (kind) alert.replaceChildren(t('weakKey'), link(t('replaceKey'), () => openSettings(app, { askKey: true })));
}

async function letPhonesIn({ currentTarget: allow }) {
  allow.disabled = true;
  const result = await app.api.allow_network();
  allow.disabled = false;
  notify(result.ok ? '' : result.detail);
}

function renderChrome() {
  for (const [id, name, label] of [['#open-pair', 'qr', 'connect'], ['#open-settings', 'gear', 'settings']]) {
    $(id).replaceChildren(icon(name), t(label));
  }
  $('#activity-title').textContent = t('recent');
  $('#clear').textContent = t('clear');
  $('#empty').textContent = t('empty');
  $('#qr').setAttribute('aria-label', t('qrLabel'));
}

// ---- settings shared with the dialogs --------------------------------------

/** Saves a partial change. Returns an error message, or '' on success. */
const save = async (changes) => applySettings(await app.api.save(changes));
const newKey = async () => applySettings(await app.api.new_key());

function applySettings(result) {
  if (result.error) return t(result.error, { detail: result.detail });
  app.settings = result.settings;
  app.needsRestart ||= result.restart;
  renderTags();
  renderAlert();
  if (app.mode === 'pair') showQr();
  return '';
}

export function toggle(label, on, onchange) {
  const node = h('button', { class: 'switch-row', role: 'switch', 'aria-checked': String(on) },
    label, h('span', { class: 'switch' }));
  node.addEventListener('click', async () => {
    const next = node.getAttribute('aria-checked') !== 'true';
    node.setAttribute('aria-checked', String(next));
    if (await onchange(next)) node.setAttribute('aria-checked', String(!next));
  });
  return node;
}

export function folderField() {
  const path = h('bdi', {}, app.settings.save_path);
  const error = h('p', { class: 'error', role: 'alert', hidden: true });
  const pick = async () => {
    const chosen = await app.api.choose_folder();
    if (!chosen) return;
    error.textContent = await save({ save_path: chosen });
    error.hidden = !error.textContent;
    path.textContent = app.settings.save_path;
  };
  return h('div', { class: 'field' }, h('span', {}, t('folder')),
    h('div', { class: 'folder' }, h('span', { class: 'path', title: app.settings.save_path }, path),
      h('button', { class: 'btn', onclick: pick }, t('change'))),
    error);
}

async function finishSetup(event) {
  const { currentTarget: proceed } = event;
  proceed.disabled = true;
  // Writes the defaults even if nothing was touched, including the startup entry.
  const error = await save({ auto_start: app.settings.auto_start });
  $('#setup-error').textContent = error;
  if (error) { proceed.disabled = false; return; }
  const access = await app.api.allow_network();
  await app.api.finish_setup();
  if (!access.ok) app.notice = t('firewallFailed');
  setMode('pair');
}

// ---- sending -------------------------------------------------------------

async function sendClipboard() {
  if (!(await app.api.send_clipboard())) notify(t('clipboardEmpty'));
}

let dragDepth = 0;
function setDragging(on) {
  if (app.dragging === on) return;
  app.dragging = on;
  body.classList.toggle('dragging', on);
  if (!on) thread.pullTo(null);
  renderCopy();
}

const hasFiles = (e) => e.dataTransfer?.types.includes('Files');
const canDrop = () => app.mode === 'home' && !document.querySelector('dialog[open]');

document.addEventListener('dragenter', (e) => {
  e.preventDefault();
  dragDepth += 1;
  if (hasFiles(e) && canDrop()) setDragging(true);
});
document.addEventListener('dragleave', () => {
  dragDepth = Math.max(0, dragDepth - 1);
  if (!dragDepth) setDragging(false);
});
document.addEventListener('dragover', (e) => {
  e.preventDefault();
  e.dataTransfer.dropEffect = canDrop() ? 'copy' : 'none';
  if (app.dragging) thread.pullTo({ x: e.clientX, y: e.clientY });
});
// Python listens for the same drop event: only it can see full file paths.
document.addEventListener('drop', (e) => {
  e.preventDefault();
  dragDepth = 0;
  setDragging(false);
});

// ---- recent list ---------------------------------------------------------

function statusText(item) {
  if (item.dir === 'in') return t('received');
  return t(item.status, { phone: phoneName() });
}

function itemTitle(item) {
  if (item.only_link) return shortLink(item.link);
  return item.kind === 'text' ? item.text.trim().replace(/\s+/g, ' ').slice(0, 160) || t('text') : item.name;
}

function action(name, label, onclick) {
  return h('button', { class: 'tool', 'aria-label': t(label), title: t(label), onclick }, icon(name));
}

function buildRow(item) {
  const isText = item.kind === 'text';
  const fileAction = (method) => async () => { if (!(await app.api[method](item.id))) notify(t('missing')); };
  const copy = async (e) => {
    const node = e.currentTarget;
    if (!(await app.api.copy_item(item.id))) return;
    node.replaceChildren(icon('check'));
    setTimeout(() => node.replaceChildren(icon('copy')), 1400);
  };
  const open = () => action('open', 'open', fileAction('open_item'));
  // The first one is also what a click anywhere on the row does.
  const actions = isText
    ? [item.link && open(), action('copy', 'copy', copy)]
    : [open(), action('folder', 'reveal', fileAction('reveal_item'))];
  if (item.link && !item.only_link) actions.reverse();
  const row = h('li', { class: 'item', 'data-id': item.id },
    h('div', { class: 'face' },
      isText ? icon(item.only_link ? 'link' : 'text') : h('span', { class: 'ext' }, extension(item.name) || icon('file')),
      h('span', { class: item.dir === 'out' ? 'way out' : 'way' }, icon(item.dir === 'out' ? 'up' : 'down'))),
    h('div', { class: 'item-text' }, h('strong', { title: isText ? null : item.name }, itemTitle(item)), h('span', {})),
    h('span', { class: 'status' }),
    h('div', { class: 'item-actions' },
      actions,
      action('close', 'remove', () => app.api.remove_item(item.id))));
  row.addEventListener('click', (e) => {
    // Only the first click of a double click counts, and none that ends a text selection.
    if (e.detail > 1 || hitsControl(e) || String(getSelection())) return;
    $('.item-actions button', row).click();
  });
  loadThumb(item).then((src) => {
    if (!src) return;
    $('.face > .ext', row)?.replaceWith(h('img', { src, alt: '' }));
    $('.face', row).classList.toggle('film', item.media === 'video');
  });
  return row;
}

function loadThumb(item) {
  if (!item.media) return Promise.resolve(null);
  if (!thumbs.has(item.id)) thumbs.set(item.id, app.api.thumb(item.id));
  return thumbs.get(item.id);
}

function renderItems(fresh = new Set()) {
  const list = $('#items');
  const rows = new Map([...list.children].filter((r) => !r.dataset.leaving).map((r) => [r.dataset.id, r]));
  const ids = new Set(app.items.map((i) => i.id));
  for (const [id, row] of rows) {
    if (ids.has(id)) continue;
    row.dataset.leaving = '1';
    thumbs.delete(id);
    collapse(row);
  }
  for (const item of [...app.items].reverse()) {
    let row = rows.get(item.id);
    if (!row) {
      row = buildRow(item);
      list.prepend(row);
      if (fresh.has(item.id)) {
        row.classList.add('row-in');
        list.scrollTo({ top: 0, behavior: 'smooth' });
      }
    }
    const size = item.kind === 'text' ? '' : `${formatSize(item.size)}, `;
    $('.item-text span', row).textContent = size + formatTime(item.ts);
    $('.status', row).textContent = statusText(item);
  }
  $('#empty').hidden = app.items.length > 0;
  $('#clear').hidden = app.items.length === 0;
}

// ---- live state ----------------------------------------------------------

async function toImage(src) {
  if (!src) return null;
  const image = new Image();
  image.src = src;
  await image.decode().catch(() => {});
  return image.naturalWidth ? image : null;
}

/** Put new items on the thread. Ones the phone has not picked up yet wait mid-string. */
async function fly(item, slot) {
  const toPhone = item.dir === 'out';
  const waiting = item.status === 'waiting';
  const src = await loadThumb(item);
  await new Promise((resolve) => { setTimeout(resolve, slot * 130); }); // one after another, not in a heap
  const packet = thread.addPacket(item.id, {
    toPhone,
    image: await toImage(src),
    hold: waiting ? 0.3 + (slot % MAX_FLYING) * 0.1 : null,
    onArrive: () => {
      if (toPhone) return bump($('#phone'), 10, 0);
      bump($('#pc'), -10, 0);
      if (src) $('#pc-thumb').replaceWith(h('img', { id: 'pc-thumb', src, alt: '' }));
    },
  });
  // The phone may have taken it while its thumbnail was loading.
  const now = app.items.find((i) => i.id === item.id);
  if (packet && now && now.status !== 'waiting') thread.setProgress(item.id, 1);
}

function applyItems(items, first) {
  const before = new Map(app.items.map((i) => [i.id, i]));
  const fresh = items.filter((i) => !before.has(i.id));
  app.items = items;
  for (const item of items) {
    if (before.get(item.id)?.status === 'waiting' && item.status !== 'waiting') thread.setProgress(item.id, 1);
  }
  for (const id of before.keys()) if (!items.some((i) => i.id === id)) thread.dropPacket(id);
  // Files already waiting when the window opens go back on the string; finished ones do not replay.
  fresh.filter((i) => !first || i.status === 'waiting').slice(0, MAX_FLYING).forEach(fly);
  renderItems(first ? new Set() : new Set(fresh.map((i) => i.id)));
}

function applyLink(phone) {
  const wasLive = app.link === 'live';
  app.phone = phone || null;
  app.link = !phone ? 'none' : phone.online ? 'live' : 'offline';
  body.dataset.link = app.link;
  thread.setTaut(app.link === 'live');
  if (app.link === 'live' && !wasLive && app.mode === 'pair') {
    app.notice = '';
    setMode('home');
  }
}

async function poll() {
  try {
    const first = app.rev === 0;
    const state = await app.api.state(app.rev);
    app.rev = state.rev;
    app.network = state.network;
    applyLink(state.phone);
    if (JSON.stringify(state.incoming) !== JSON.stringify(app.incoming)) {
      app.incoming = state.incoming;
      thread.setHum(!!state.incoming);
      renderCopy();
    }
    if (state.items) applyItems(state.items, first);
    if (state.skipped) notify(t('skipped'));
    renderTags();
    renderAlert();
  } catch (error) {
    console.error('Lost the bridge to the app', error);
  }
  setTimeout(poll, POLL_MS);
}

async function boot() {
  app.api = window.pywebview.api;
  const info = await app.api.boot();
  Object.assign(app, { pc: info.pc, version: info.version, settings: info.settings, save, newKey });
  const state = await app.api.state(0);
  applyLink(state.phone);
  app.network = state.network;
  renderChrome();

  const dark = matchMedia('(prefers-color-scheme: dark)');
  const paint = () => app.api.set_theme(dark.matches);
  dark.addEventListener('change', paint);
  paint();

  $('#open-settings').addEventListener('click', () => openSettings(app));
  $('#open-pair').addEventListener('click', () => setMode('pair'));
  $('#clear').addEventListener('click', () => app.api.clear_items());
  thread.strum(stage);

  setMode(info.first_run ? 'welcome' : app.phone ? 'home' : 'pair');
  void body.offsetWidth; // settle the layout before transitions switch on
  body.classList.remove('booting');
  poll();
}

if (window.pywebview?.api?.boot) boot();
else window.addEventListener('pywebviewready', boot, { once: true });
