import { $, bump, copyText, extension, formatSize, formatTime, h, hitsControl, icon, shortLink } from './dom.js';
import { t } from './mobile-text.js';
import { allowSleep, prepareAwake, stayAwake } from './awake.js';
import { drawStartPicture, openingTimes } from './opening.js';
import { openSetup } from './shortcut.js';
import { Thread } from './thread.js';
import { forget, pause, timeLeft, upload } from './upload.js';

const POLL_MS = 2000;
const TIMEOUT_MS = 4000;
const PULL_TO_PICK = 64;
const RESUMES = 5; // in a row, without any piece arriving in between
const PATIENCE_MS = 3000;
const KEY_STORE = 'airdrop-key';
const PC_STORE = 'airdrop-pc'; // its name and addresses

const app = {
  key: '',
  link: 'connecting', // connecting, live, offline
  send: 'idle', // idle, sending, failed
  pc: t('yourPc'),
  name: '', // the address of the PC that stays the same in every network
  rev: '',
  hosts: '',
  outside: '',
  items: null,
  misses: 0,
  heard: false, // from the PC, since the page was opened
  opened: null, // how long that took, until the PC knows
  queue: [],
  total: 0,
  sentCount: 0,
  abort: new AbortController(),
  resumes: 0,
  arrived: 0,
};

const puck = $('#puck');
const thread = new Thread($('#thread'), () => {
  const pc = $('#pc').getBoundingClientRect();
  const end = puck.getBoundingClientRect();
  return [{ x: pc.left + pc.width / 2, y: pc.bottom + 5 }, { x: end.left + end.width / 2, y: end.top - 5 }];
}, { sag: 26, curl: true });

// ---- talking to the PC -----------------------------------------------------

function headers(key = app.key) {
  // The server asks Shortcuts which app version they need. This page ships with the app.
  return { Authorization: key, ShortcutVersion: '1.5' };
}

function request(path, options = {}, key) {
  return fetch(path, { ...options, headers: { ...headers(key), ...options.headers }, signal: AbortSignal.timeout(TIMEOUT_MS) });
}

function setLink(link) {
  if (app.link === link) return;
  app.link = link;
  document.body.dataset.link = link;
  $('#pc-note').textContent = t(link === 'live' ? 'connected' : link);
  $('#pc-screen').replaceChildren(...(link === 'offline' ? [icon('wifi')] : []));
  thread.setTaut(link === 'live');
  if (app.send === 'idle') idleHint();
}

/** On the home screen a download takes the place of the page, with no way back. But iOS opens pages of another host
    in a Safari sheet with a button to close it, and the PC has two: its number and its name. */
const installed = navigator.standalone === true;
const isApple = 'standalone' in navigator;
const at = (host) => `http://${host}:${location.port}`;
const answers = (host) => fetch(`${at(host)}/device/info`, { mode: 'no-cors', signal: AbortSignal.timeout(TIMEOUT_MS) }).then(() => true, () => false);
async function findOutside([number, name]) {
  if (location.hostname !== number) return at(number);
  // Some networks do not pass on names, which is why this page uses the number.
  return (await answers(name)) ? at(name) : '';
}

/** On another network, such as the hotspot of the phone, the PC has another number. Its name stays. */
async function findMoved() {
  const { name } = app;
  const here = Boolean(name) && name !== location.hostname && await answers(name);
  if (app.link !== 'offline' || app.send !== 'idle' || here === !$('#away-go').hidden) return;
  $('#away-go').href = `${at(name)}/app#k=${encodeURIComponent(app.key)}`;
  $('#away-go').hidden = !here;
  $('#away-ways').hidden = $('#away-note').hidden = here;
  idleHint();
}

/** The phone kept this page, so it may be older than the app on the PC. Loading it again gets the new one. */
const isOutdated = (build) => !import.meta.url.includes(`/${build}/`) && app.send === 'idle' && !$('dialog[open]');

/** Opened, or opened again: maybe far from the PC by now. Say so soon, and not only after a few missed answers. */
let patience;
function expectPc() {
  app.heard = false;
  clearTimeout(patience);
  patience = setTimeout(() => { if (!app.heard && app.send !== 'sending') setLink('offline'); }, PATIENCE_MS);
}

let pollTimer;
async function poll() {
  clearTimeout(pollTimer);
  try {
    const response = await request(`/api/state?rev=${app.rev}${app.opened ?? ''}`);
    if (response.status === 401) return showPairing(t('wrongKey'));
    const { data } = await response.json();
    if (isOutdated(data.build)) return location.reload();
    app.misses = 0;
    app.heard = true;
    app.opened = app.opened === null ? `&opened=${openingTimes()}` : ''; // goes along once, with the next question
    app.rev = data.rev;
    if (installed && String(data.hosts) !== app.hosts) {
      app.hosts = String(data.hosts);
      findOutside(data.hosts).then((outside) => {
        app.outside = outside;
        if (!outside) app.hosts = ''; // ask again next time
      });
    }
    if (data.pc) {
      $('#pc-name').textContent = app.pc = data.pc;
      app.name = data.hosts[1];
      writeStore(PC_STORE, JSON.stringify({ pc: app.pc, name: app.name }));
    }
    setLink('live');
    if (data.items) applyItems(data.items);
    showSetup();
    // The phone was locked or lost the Wi-Fi. The PC is back, so go on without asking.
    if (app.send === 'failed' && app.resumes > 0) {
      app.resumes -= 1;
      sendQueue();
    }
  } catch {
    // One slow answer is normal on Wi-Fi, two in a row is an outage. Uploads can hog the line.
    app.misses += 1;
    if (app.misses > 1 && app.send !== 'sending') setLink('offline');
    if (app.link === 'offline') findMoved();
  }
  pollTimer = setTimeout(poll, POLL_MS);
}

document.addEventListener('visibilitychange', () => {
  if (document.hidden) return;
  if (app.send === 'sending') stayAwake(); // iOS stops the video when the page is out of sight
  if (!app.key) return;
  expectPc();
  poll();
});

// ---- pairing ---------------------------------------------------------------

const readStore = (name) => { try { return localStorage.getItem(name); } catch { return null; } };
const writeStore = (name, value) => { try { localStorage.setItem(name, value); } catch { /* private browsing: ask again next time */ } };
Object.assign(app, JSON.parse(readStore(PC_STORE) ?? '{}'));

/** Returns the HTTP status for a key, or 0 when the PC does not answer. */
async function tryKey(key) {
  try { return (await request('/api/state', {}, key)).status; } catch { return 0; }
}

function connect(key) {
  app.key = key;
  writeStore(KEY_STORE, key);
  $('#pair').hidden = true;
  poll();
}

function showPairing(error = '') {
  clearTimeout(pollTimer);
  app.key = '';
  $('#pair').hidden = false;
  $('#pair-error').textContent = error;
}

async function start() {
  // The scanned link carries the key after '#', which browsers never send over the network.
  // It stays in the address on purpose: Add to Home Screen keeps the address but not the storage.
  const scanned = new URLSearchParams(location.hash.slice(1)).get('k');
  const keys = [...new Set([scanned, readStore(KEY_STORE)].filter(Boolean))];
  let unreachable = false;
  for (const key of keys) {
    const status = await tryKey(key);
    if (status === 200) return connect(key);
    if (status === 0) { unreachable = true; break; }
  }
  if (unreachable) return connect(keys[0]); // shows the offline state and keeps trying
  showPairing(keys.length ? t('wrongKey') : '');
}

$('#pair-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const key = $('#pair-key').value.trim();
  if (!key) return $('#pair-key').focus();
  $('#pair-go').disabled = true;
  const status = await tryKey(key);
  $('#pair-go').disabled = false;
  if (status !== 200) { $('#pair-error').textContent = t(status ? 'wrongKey' : 'noAnswer'); return; }
  history.replaceState(null, '', `#k=${encodeURIComponent(key)}`);
  document.activeElement?.blur();
  connect(key);
});

window.addEventListener('hashchange', start);

/** The code in the guide on the PC asks for this. The address does too until it is done, as iOS may
    drop the page while the Shortcuts app is in front. */
function showSetup() {
  if (installed || $('#setup').open || !new URLSearchParams(location.hash.slice(1)).has('shortcut')) return;
  openSetup({ DeviceID: app.name.replace('.local', ''), Key: app.key, Port: location.port });
}
$('#setup').addEventListener('close', () => history.replaceState(null, '', `#k=${encodeURIComponent(app.key)}`));

// ---- the puck ----------------------------------------------------------------

function setSend(state) {
  app.send = state;
  document.body.dataset.send = state;
  const [name, label] = { idle: ['plus', 'pick'], sending: ['close', 'stop'], failed: ['retry', 'retry'] }[state];
  $('#puck-face').replaceChildren(icon(name));
  puck.setAttribute('aria-label', t(label));
}

function hint(title, note = '') {
  $('#hint').replaceChildren(h('strong', {}, title), h('span', {}, note));
}

function idleHint() {
  if (app.link === 'offline') hint(t($('#away-go').hidden ? 'offlineTitle' : 'movedTitle'));
  else if (app.link === 'live') hint(t('pick'), t('pickNote'));
  else hint(t('connecting'));
}

let hintTimer;
function flashHint(title, note, ms = 4000) {
  hint(title, note);
  clearTimeout(hintTimer);
  hintTimer = setTimeout(() => { if (app.send === 'idle') idleHint(); }, ms);
}

function pressPuck() {
  prepareAwake();
  if (app.send === 'sending') app.abort.abort();
  else if (app.send === 'failed') retry();
  else if (app.link === 'live') $('#picker').click();
  else poll();
}

// Pull the puck down and the string stretches; let go and it snaps back and opens the picker.
let hold = null;
puck.addEventListener('pointerdown', (e) => {
  hold = { x: e.clientX, y: e.clientY, id: e.pointerId, pull: 0 };
  puck.setPointerCapture(e.pointerId);
});
puck.addEventListener('pointermove', (e) => {
  if (hold?.id !== e.pointerId) return;
  const distance = Math.max(0, e.clientY - hold.y);
  if (distance < 6 && !hold.pull) return;
  hold.pull = 150 * (1 - Math.exp(-distance / 150));
  hold.side = e.clientX - hold.x;
  puck.classList.add('held');
  puck.style.setProperty('--pull', `${hold.pull}px`);
  thread.wake(200);
});
function release(e) {
  if (hold?.id !== e.pointerId) return;
  const { pull, side } = hold;
  hold = null;
  if (!pull) return;
  puck.classList.remove('held');
  puck.style.setProperty('--pull', '0px');
  thread.wake(1000);
  thread.pluck(0.7, (side < 0 ? 1 : -1) * Math.min(34, pull * 0.45));
  suppressClick = true;
  setTimeout(() => { suppressClick = false; }, 60);
  if (e.type === 'pointerup' && pull > PULL_TO_PICK * 0.7) pressPuck();
}
let suppressClick = false;
puck.addEventListener('pointerup', release);
puck.addEventListener('pointercancel', release);
puck.addEventListener('click', () => { if (!suppressClick) pressPuck(); });

// ---- sending files -------------------------------------------------------------

$('#picker').addEventListener('change', (e) => {
  const files = [...e.target.files];
  e.target.value = '';
  if (!files.length) return;
  app.queue = files;
  app.total = files.length;
  app.sentCount = 0;
  app.arrived = 0;
  app.film = files.some((f) => f.type.startsWith('video/'));
  retry();
});

function retry() {
  app.resumes = RESUMES;
  sendQueue();
}

async function thumbnailOf(file) {
  if (!file.type.startsWith('image/')) return null;
  const image = new Image();
  image.src = URL.createObjectURL(file);
  await image.decode().catch(() => {});
  URL.revokeObjectURL(image.src);
  return image.naturalWidth ? image : null;
}

async function sendQueue() {
  setSend('sending');
  app.abort = new AbortController();
  stayAwake();
  try {
    const form = new FormData();
    form.append('file_list', app.queue.map((f) => f.name).join('\n'));
    const opened = await request('/file/send/list', { method: 'POST', body: form });
    if (!opened.ok) throw Object.assign(new Error(String(opened.status)), { status: opened.status });
    const batch = app.queue.length;
    while (app.queue.length) await sendNext(batch);
    finishSending();
  } catch (error) {
    thread.dropPacket(`upload ${app.queue.length}`);
    sendingStopped(error);
    request('/api/upload/stopped', { method: 'POST' }).catch(() => {}); // unreachable PCs notice the silence instead
  } finally {
    allowSleep();
  }
}

function sendingStopped(error) {
  const left = app.queue.length;
  console.warn('Upload stopped:', error.message);
  if (app.abort.signal.aborted) {
    dropQueue();
    return flashHint(t('stopped'), t('stoppedNote', { left }));
  }
  if (error.status) app.resumes = 0; // the PC said no, and would say it again
  setSend('failed');
  if (error.status === 507) hint(t('noSpace', { pc: app.pc }), t('failedNote', { left }));
  else if (app.resumes) hint(t('paused'), t('pausedNote'));
  else hint(t('failed'), t('failedNote', { left }));
}

function dropQueue() {
  if (app.queue.length) forget(app.queue[0], headers());
  app.queue = [];
  setSend('idle');
  idleHint();
}
$('#discard').textContent = t('discard');
$('#discard').addEventListener('click', dropQueue);

async function sendNext(batch) {
  const file = app.queue[0];
  const packet = `upload ${app.queue.length}`; // one each, as the next file starts while this one still lands
  const n = app.total - app.queue.length + 1;
  const bytesLeft = app.queue.reduce((sum, f) => sum + f.size, 0);
  let from;
  const report = (bytes) => {
    from ??= { bytes, at: performance.now() }; // may go on in the middle of a file
    const left = timeLeft(from.at, from.bytes, bytes, bytesLeft);
    const percent = file.size ? Math.floor((bytes / file.size) * 100) : 100;
    hint(t('sending', { n, total: app.total }), t(left ? 'sendingLeft' : 'sendingNote', { percent, left }));
    thread.setProgress(packet, percent * 0.0096); // the last stretch waits for the PC to confirm
  };
  hint(t('sending', { n, total: app.total }), t('sendingNote', { percent: 0 }));
  const image = await thumbnailOf(file);
  let landed;
  const arrival = new Promise((resolve) => { landed = resolve; });
  thread.addPacket(packet, { toPhone: false, image, hold: 0, onArrive: () => { landPc(); landed(); } });
  await upload(file, {
    headers: headers(),
    signal: app.abort.signal,
    batch: app.queue.length === 1 ? batch : 0,
    onprogress: report,
    onarrived: (bytes) => {
      if (bytes > app.arrived) app.resumes = RESUMES;
      app.arrived = bytes;
    },
  });
  app.queue = app.queue.slice(1);
  app.arrived = 0;
  app.sentCount += 1;
  thread.setProgress(packet, 1);
  if (!app.queue.length) await Promise.race([arrival, pause(1200)]);
}

function landPc() {
  bump($('#pc'), 0, -10);
  $('#pc-screen').replaceChildren(icon('check'));
  clearTimeout(landPc.timer);
  landPc.timer = setTimeout(() => $('#pc-screen').replaceChildren(), 2600);
}

function finishSending() {
  setSend('idle');
  const count = app.sentCount === 1 ? t('sentOne') : t('sentMany', { n: app.sentCount });
  // iOS converts videos from the photo library before a web page gets them, and no page can ask it not to.
  if (app.film && isApple) flashHint(t('sent', { pc: app.pc }), t('sentFilm', { count }), 12000);
  else flashHint(t('sent', { pc: app.pc }), count);
}

// ---- sending text ----------------------------------------------------------------

const composer = $('#composer');
$('#write').addEventListener('click', () => {
  $('#composer-error').textContent = '';
  composer.classList.remove('sent');
  composer.showModal();
  $('#composer-text').focus();
});
$('#composer-cancel').addEventListener('click', () => composer.close());
$('#composer-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const text = $('#composer-text').value;
  if (!text.trim()) return $('#composer-text').focus();
  $('#composer-send').disabled = true;
  try {
    const response = await request('/clipboard/send', {
      method: 'POST', body: JSON.stringify({ clipboard: text }), headers: { 'Content-Type': 'application/json' },
    });
    if (!response.ok) throw new Error(String(response.status));
    $('#composer-text').value = '';
    composer.classList.add('sent');
    setTimeout(() => {
      composer.close();
      thread.addPacket('text', { toPhone: false, onArrive: landPc });
      flashHint(t('textSent', { pc: app.pc }));
    }, matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 320);
  } catch {
    $('#composer-error').textContent = t('sendFailed');
  } finally {
    $('#composer-send').disabled = false;
  }
});

$('#fetch').addEventListener('click', async () => {
  try {
    const response = await request('/api/clipboard', { method: 'POST' });
    if (response.status === 404) flashHint(t('clipboardEmpty'));
    else poll();
  } catch {
    poll();
  }
});

// ---- from the PC -------------------------------------------------------------------

const markSaved = (item) => request(`/api/items/${item.id}/saved`, { method: 'POST' }).catch(() => {});

/** Safari shows or plays these on the page itself, while they load. */
const plays = (item) => /\.(mov|mp4|m4v|mp3|m4a|aac|wav|flac)$/i.test(item.name);
const canView = (item) => item.media === 'image' || (item.kind === 'file' && plays(item));

function copyButton(item, small) {
  const done = item.status === 'saved' && !item.only_link;
  const button = small
    ? h('button', { class: 'btn small', 'aria-label': t('copy') }, icon('copy'))
    : h('button', { class: `btn${done ? ' done' : ''}` }, t(done ? 'copied' : 'copy'));
  button.addEventListener('click', async () => {
    if (!(await copyText(item.text))) return flashHint(t('copyFailed'));
    button.replaceChildren(small ? icon('check') : t('copied'));
    markSaved(item);
  });
  return button;
}

const openLink = (item, small) => h('a', {
  class: `btn${small ? ' small' : ''}`, href: item.link, target: installed ? null : '_blank', rel: 'noopener noreferrer',
  'aria-label': small ? t('open') : null, onclick: () => markSaved(item),
}, small ? icon('open') : t('open'));

/** The first one is also what a tap anywhere on the row does. */
function rowActions(item) {
  if (item.only_link) return [openLink(item), copyButton(item, true)];
  if (item.kind === 'text') return [copyButton(item), item.link && openLink(item, true)];
  return [saveLink(item)];
}

function saveLink(item) {
  const done = item.status === 'saved';
  const link = h('a', { class: `btn${done ? ' done' : ''}`, href: `/dl/${item.id}`, download: item.name, onclick: () => {
    if (!app.outside) return;
    link.href = `${app.outside}/get/${item.id}`;
    link.removeAttribute('download');
  } }, t(done ? 'saved' : 'save'));
  return link;
}

function buildRow(item) {
  const isText = item.kind === 'text';
  const opens = canView(item);
  const face = h(opens ? 'button' : 'div', { class: 'face', 'aria-label': opens ? t('view') : null, onclick: opens && (() => view(item)) },
    isText ? icon(item.only_link ? 'link' : 'text') : h('span', { class: 'ext' }, extension(item.name) || icon('file')));
  if (item.media) {
    const image = h('img', { src: `/dl/${item.id}/thumb`, alt: '' });
    image.addEventListener('load', () => {
      face.replaceChildren(image);
      face.classList.toggle('film', item.media === 'video');
    });
  }
  const time = formatTime(item.ts);
  const title = item.only_link ? shortLink(item.link) : isText ? item.text.trim().slice(0, 300) : item.name;
  const row = h('li', { class: `item${item.only_link ? ' address' : ''}`, 'data-id': item.id, 'data-status': item.status }, face,
    h('div', { class: 'item-text' }, h('strong', {}, title),
      h('span', {}, isText ? time : `${formatSize(item.size)}, ${time}`)),
    h('div', { class: 'item-actions' }, rowActions(item)));
  row.addEventListener('click', (e) => {
    if (hitsControl(e) || String(getSelection())) return;
    if (opens && item.kind !== 'image') view(item);
    else $('.item-actions > *', row).click();
  });
  return row;
}

function applyItems(items) {
  const known = new Set((app.items ?? items).map((i) => i.id));
  const rows = new Map([...$('#items').children].map((r) => [r.dataset.id, r]));
  $('#items').replaceChildren(...items.map((item) => {
    const old = rows.get(item.id);
    if (old?.dataset.status === item.status) return old;
    const row = buildRow(item);
    if (!known.has(item.id)) {
      row.classList.add('row-in');
      thread.addPacket(item.id, { toPhone: true, onArrive: () => bump(puck, 0, 12) });
    }
    return row;
  }));
  app.items = items;
  $('#inbox').hidden = items.length === 0;
  thread.wake(800); // the list pushes the puck up
}

const viewer = $('#viewer');
const large = (item) => `/dl/${item.id}/thumb?large=1`;

function view(item) {
  const media = item.media !== 'image';
  if (media) {
    $('#viewer-media').poster = large(item);
    $('#viewer-media').onerror = () => showPicture(item, large(item), 'cannotPlay');
    $('#viewer-media').src = `/dl/${item.id}?inline=1`;
    $('#viewer-media').hidden = false;
    $('#viewer-image').hidden = true;
    $('#viewer-hint').textContent = item.media === 'video' ? t('videoToPhotos') : '';
  } else {
    // Raw photos and the like only have the picture Windows makes of them.
    showPicture(item, item.kind === 'image' ? `/dl/${item.id}?inline=1` : large(item), item.kind === 'image' ? 'hold' : 'previewOnly');
    if (item.kind === 'image') markSaved(item);
  }
  $('#viewer-save').replaceChildren(saveLink(item));
  viewer.showModal();
}

function showPicture(item, src, note) {
  const image = $('#viewer-image');
  image.onerror = () => { image.onerror = null; image.src = large(item); };
  image.src = src;
  image.hidden = false;
  $('#viewer-media').hidden = true;
  $('#viewer-hint').textContent = t(note);
}

$('#viewer-close').addEventListener('click', () => viewer.close());
viewer.addEventListener('close', () => {
  $('#viewer-media').onerror = $('#viewer-image').onerror = null;
  $('#viewer-image').removeAttribute('src');
  $('#viewer-media').removeAttribute('src');
  $('#viewer-media').load(); // stops the sound and the download
});

// ---- boot --------------------------------------------------------------------------

// From iOS 27.2 on, the home screen puts a see-through icon on a light, dark or glass tile of its own.
// Older versions would fill it with black, so they keep the white tile.
if (parseFloat(navigator.userAgent.match(/Version\/(\d+\.\d+)/)?.[1]) >= 27.2) {
  $('link[rel=apple-touch-icon]').href = '/static/touch-icon-clear.png';
}

for (const [id, key] of [['#pc-note', 'connecting'], ['#away-go', 'open'], ['#away-note', 'awayNote'], ['#write', 'write'], ['#fetch', 'fetch'],
  ['#inbox-title', 'inbox'], ['#composer-cancel', 'cancel'], ['#composer-send', 'send'], 
  ['#pair-title', 'pairTitle'], ['#pair-body', 'pairBody'], ['#pair-label', 'key'], ['#pair-go', 'connect']]) {
  $(id).textContent = t(key);
}
$('#away-ways').append(...[['wifi', 'joinWifi'], ['link', 'useHotspot']].map(([name, key]) => h('li', {}, h('span', { class: 'face' }, icon(name)),
  h('div', { class: 'item-text' }, h('strong', {}, t(key)), h('span', {}, t(`${key}Note`))))));
$('#pc-name').textContent = app.pc;
$('#composer-text').placeholder = t('placeholder');
$('#composer-text').setAttribute('aria-label', t('write'));
$('#viewer-close').append(icon('close'));
$('#viewer-close').setAttribute('aria-label', t('close'));
setSend('idle');
idleHint();
expectPc();
start();
if (isApple && !installed) drawStartPicture().catch(() => {}); // without it iOS shows an empty screen for a moment, as ever
