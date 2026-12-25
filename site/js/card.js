// The notification of the app. Its buttons do on this page what they do on the PC.
import { reduced, wait } from './motion.js';
import { drawIcon, linkIcon } from './tiles.js';

const CHECK = 'M5 12.5l4.5 4.5L19 7.5';
const OPEN = 'M14 4h6v6M20 4l-9 9M18 14v6H4V6h6';
const LINES = 'M5 6h14M5 11h14M5 16h8';
const REPOSITORY = 'https://github.com/vinitgirdhar/Airdrop';
const PHOTO_SIZE = 800;

const $ = (id) => document.getElementById(id);
const [corner, card, picture, title, note, tools, cursor] = ['corner', 'card', 'picture', 'card-title', 'card-note', 'card-tools', 'cursor'].map($);

const photo = () => Object.assign(new Image(), { src: 'photo.svg', alt: '' });

/** The clipboard takes no drawing, only a PNG. */
async function photoAsPng() {
  const image = photo();
  await image.decode();
  const canvas = Object.assign(document.createElement('canvas'), { width: PHOTO_SIZE, height: PHOTO_SIZE });
  canvas.getContext('2d').drawImage(image, 0, 0, PHOTO_SIZE, PHOTO_SIZE);
  return new Promise((resolve) => { canvas.toBlob(resolve, 'image/png'); });
}

export const ITEMS = [
  {
    what: 'photo', title: 'IMG_2041.png', note: '1.2 MB in Downloads', picture: photo, open: 'photo.svg',
    copy: () => navigator.clipboard.write([new ClipboardItem({ 'image/png': photoAsPng() })]),
  },
  {
    what: 'Meet me at platform 4', title: 'Meet me at platform 4', note: 'From iPhone, ready to paste', picture: () => drawIcon(LINES),
    copy: () => navigator.clipboard.writeText('Meet me at platform 4'),
  },
  {
    what: 'link', title: 'github.com', note: 'Link from iPhone', picture: linkIcon, open: REPOSITORY,
    copy: () => navigator.clipboard.writeText(REPOSITORY),
  },
];

function button(item) {
  const node = Object.assign(document.createElement('button'), { className: 'copy', textContent: 'Copy' });
  node.addEventListener('click', async () => {
    try {
      await item.copy();
      confirmCopy(node);
    } catch {
      note.textContent = 'Your browser did not allow it';
    }
  });
  return node;
}

function opener({ open }) {
  const node = Object.assign(document.createElement('a'), { className: 'tool', href: open, target: '_blank', rel: 'noopener', title: 'Open' });
  node.setAttribute('aria-label', 'Open');
  node.append(drawIcon(OPEN));
  return node;
}

/** Shows what arrived. The lower right corner of the card goes to x, y. Only what the visitor threw gets read out. */
export function show(item, { x, y }, byHand = false) {
  card.ariaLive = byHand ? 'polite' : 'off';
  corner.style.translate = `${x}px ${y}px`;
  card.className = 'card';
  title.textContent = item.title;
  note.textContent = item.note;
  picture.replaceChildren(document.createElement('span'));
  picture.firstChild.append(item.picture());
  if (item.what === 'photo') picture.replaceChildren(item.picture());
  tools.replaceChildren(...[item.open && opener(item), button(item)].filter(Boolean));
  [title, note, ...tools.children].forEach((node, i) => node.style.setProperty('--i', i));
  void card.offsetWidth; // so that a second card arrives like the first one
  card.classList.add('in');
}

export function hide() {
  if (card.classList.contains('in')) card.className = 'card out';
  cursor.getAnimations().forEach((animation) => animation.cancel());
}

function confirmCopy(copy) {
  if (!copy.isConnected) return; // the next card is there already
  copy.classList.add('done');
  copy.replaceChildren(drawIcon(CHECK));
  copy.setAttribute('aria-label', 'Copied');
  note.textContent = 'Copied, ready to paste';
}

/** A pointer comes along and presses Copy. For show: only a real click reaches the clipboard. */
export async function pressCopy() {
  const copy = tools.querySelector('.copy');
  const [from, to] = [{ translate: '40px 150px', opacity: 0 }, { translate: '-46px -46px', opacity: 1 }];
  if (!reduced.matches) {
    cursor.animate([from, to], { duration: 900, easing: 'cubic-bezier(.3, .9, .3, 1)', fill: 'forwards' });
    await wait(960);
    copy.classList.add('pressed');
    await wait(120);
    copy.classList.remove('pressed');
    if (!copy.isConnected || !card.classList.contains('in')) return; // the visitor went on
  }
  if (!copy.classList.contains('done')) confirmCopy(copy);
  cursor.animate([to, { ...from, translate: '30px 90px' }], { duration: 700, delay: 500, easing: 'ease-in', fill: 'forwards' });
}
