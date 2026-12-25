import { $, bump, extension, formatSize, h, icon } from './dom.js';
import { t } from './desktop-text.js';

const STAY_AFTER_COPY_MS = 1100;
const FOLLOW_MS = 150;
// The last card of a transfer follows right after its last file. Silence for longer means the phone stopped.
const STOPPED_MS = 1500;

const card = $('#card');
const api = () => window.pywebview.api;

let shown = null; // the card on screen, or the one about to be
let timer = 0;

// ---- what each kind of card says and does ----------------------------------

const KINDS = {
  message: (c) => ({
    title: c.title,
    note: c.text,
    pictures: [h('img', { class: 'app', src: '/static/icon.svg', alt: '' })],
    main: openApp,
  }),
  receiving: (c) => ({ ...progressWords(c, { done: 0, part: 0 }), main: openApp }),
  text: (c) => ({ title: c.text, note: t('pasteNow', c), pictures: [h('span', {}, icon('text'))], copy: true, main: copy }),
  link: (c) => ({
    title: new URL(c.link).host.replace(/^www\./, ''),
    note: t('linkFrom', c),
    pictures: [h('span', {}, icon('link'))],
    copy: true,
    open: 'open',
  }),
  files: (c) => ({
    title: c.ids.length > 1 ? t(c.photos ? 'photos' : 'files', { n: c.ids.length }) : c.name,
    note: t('sizeAndFolder', { size: formatSize(c.size), folder: c.folder }),
    pictures: c.thumbs.length ? c.thumbs.map((src) => h('img', { src, alt: '' })) : [h('span', { class: 'ext' }, extension(c.name) || icon('file'))],
    copy: true,
    open: c.openable ? 'open' : 'reveal',
  }),
};

function progressWords(c, { done, part }) {
  const percent = Math.floor(((done + part) / c.total) * 100);
  return c.total > 1
    ? { title: t('receivingTitle', { n: Math.min(done + 1, c.total), total: c.total }), note: `${percent}%` }
    : { title: c.name, note: t('receivingOne', { percent }) };
}

// ---- drawing ---------------------------------------------------------------

const inOrder = (nodes) => nodes.map((node, i) => { node.style.setProperty('--i', i); return node; });

function say(title, note) {
  $('#main').replaceChildren(...inOrder([h('strong', { dir: 'auto' }, title), h('span', {}, note)]));
}

function draw(c) {
  const kind = URL.canParse(c.link) ? 'link' : c.kind;
  const { title, note, pictures = [], copy: copies, open, main = () => visit(open) } = KINDS[kind](c);
  card.dataset.kind = kind;
  say(title, note);
  $('#main').onclick = main;
  $('#pictures').replaceChildren(...pictures);
  $('#tools').replaceChildren(...inOrder([
    open && h('button', { class: 'tool', title: t(open), 'aria-label': t(open), onclick: main }, icon(open === 'open' ? 'open' : 'folder')),
    copies && h('button', { class: 'btn primary', id: 'copy', onclick: copy }, t('copy')),
  ].filter(Boolean)));
}

/** Resolves once the window is on screen and drawing, which takes a moment after it was hidden. */
const drawing = () => new Promise((resolve) => { requestAnimationFrame(() => requestAnimationFrame(resolve)); });

/** Python calls this for every new card. The newest one always wins. */
window.showCard = async (c) => {
  const open = shown && card.classList.contains('in');
  shown = c;
  clearTimeout(timer);
  c.thumbs = (await Promise.all((c.images ?? []).map((id) => api().thumb(id)))).filter(Boolean);
  if (shown !== c) return;
  card.style.setProperty('--wait', open ? '0s' : '.5s');
  card.style.setProperty('--progress', c.kind === 'receiving' ? 0 : 1);
  if (!open) card.className = 'card';
  draw(c);
  if (open) bump(card, 0, -10);
  else {
    await drawing();
    if (shown !== c) return;
    card.classList.add('in');
  }
  if (c.kind === 'receiving') follow(c, { done: 0, part: 0 }, performance.now());
  else stay();
};

function stay(ms = shown.stay * 1000) {
  clearTimeout(timer);
  timer = setTimeout(() => (card.matches(':hover') ? stay(1500) : leave()), ms);
}

async function leave() {
  const c = shown;
  clearTimeout(timer);
  card.classList.replace('in', 'out');
  await Promise.all(card.getAnimations({ subtree: true }).map((a) => a.finished.catch(() => {})));
  if (shown !== c) return;
  shown = null;
  card.className = 'card';
  api().hide_card(c.serial);
}

/** Keep the ring in step with the bytes that arrive. */
async function follow(c, last, seen) {
  const now = await api().incoming();
  if (shown !== c) return;
  if (now) {
    card.style.setProperty('--progress', (now.done + now.part) / now.total);
    const { title, note } = progressWords(c, now);
    const [strong, span] = $('#main').children;
    if (strong.textContent !== title) strong.textContent = title;
    if (span.textContent !== note) span.textContent = note;
  } else if (performance.now() - seen > STOPPED_MS) {
    say(t('stopped'), t('stoppedNote', { done: last.done, total: c.total }));
    return stay();
  }
  timer = setTimeout(() => follow(c, now ?? last, now ? performance.now() : seen), FOLLOW_MS);
}

// ---- actions ---------------------------------------------------------------

/** Answer a click in the second line. */
function answer(text, ms) {
  $('#main span').replaceWith(h('span', {}, text));
  stay(ms);
}

async function copy() {
  if (!(await api().copy_item(...shown.ids))) return answer(t('copyFailed'));
  $('#copy').classList.add('done');
  $('#copy').replaceChildren(icon('check'));
  answer(t('copied'), STAY_AFTER_COPY_MS);
}

/** 'open' starts the default app, 'reveal' shows the file in its folder. */
async function visit(how) {
  if (await api()[`${how}_item`](shown.ids.at(-1))) leave();
  else answer(t('missing'));
}

function openApp() {
  api().open_app();
  leave();
}

$('#packet').append(icon('down'));
$('#close').append(icon('close'));
$('#close').setAttribute('aria-label', t('close'));
$('#close').addEventListener('click', leave);
