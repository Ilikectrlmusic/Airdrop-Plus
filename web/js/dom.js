// Small DOM helpers. File names and clipboard text come from other devices, so they only
// ever reach the page through textContent and attributes, never through innerHTML.

const SVG = 'http://www.w3.org/2000/svg';

const ICONS = {
  gear: 'M4 7h9M17 7h3M4 17h3M11 17h9M15 4.8v4.4M9 14.8v4.4',
  qr: 'M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h2.5v2.5M20 14v6M14 20h2.5',
  close: 'M6 6l12 12M18 6L6 18',
  back: 'M14.5 5l-7 7 7 7',
  minimize: 'M6 12h12',
  maximize: 'M8.5 6h7A2.5 2.5 0 0 1 18 8.5v7a2.5 2.5 0 0 1-2.5 2.5h-7A2.5 2.5 0 0 1 6 15.5v-7A2.5 2.5 0 0 1 8.5 6z',
  restore: 'M9 8.5V7.2A2.2 2.2 0 0 1 11.2 5h5.6A2.2 2.2 0 0 1 19 7.2v5.6a2.2 2.2 0 0 1-2.2 2.2h-1.3M7.2 8.5h5.6A2.2 2.2 0 0 1 15 10.7v6.1a2.2 2.2 0 0 1-2.2 2.2H7.2A2.2 2.2 0 0 1 5 16.8v-6.1a2.2 2.2 0 0 1 2.2-2.2z',
  up: 'M12 19V5M6 11l6-6 6 6',
  down: 'M12 5v14M6 13l6 6 6-6',
  file: 'M6 3h8l4 4v14H6zM14 3v4h4',
  text: 'M5 6h14M5 11h14M5 16h8',
  copy: 'M9 9h11v11H9zM5 15H4V4h11v1',
  folder: 'M3 6h6l2 2h10v11H3z',
  open: 'M14 4h6v6M20 4l-9 9M18 14v6H4V6h6',
  trash: 'M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13',
  check: 'M5 12.5l4.5 4.5L19 7.5',
  plus: 'M12 5v14M5 12h14',
  retry: 'M20 11a8 8 0 1 0-2.3 6.3M20 5v6h-6',
  eye: 'M2 12s3.5-6.5 10-6.5S22 12 22 12s-3.5 6.5-10 6.5S2 12 2 12zM12 9.2a2.8 2.8 0 1 0 0 5.6 2.8 2.8 0 0 0 0-5.6',
  clip: 'M8 5H5v16h14V5h-3M8 3h8v4H8z',
  send: 'M4 12h13M12 6.5l5.5 5.5-5.5 5.5M20.5 5v14',
  share: 'M12 15V3M8 6.5L12 3l4 3.5M7 10H5v11h14V10h-2',
  arrow: 'M6 9.5l6 6 6-6',
  wifi: 'M3 9.5a13 13 0 0 1 18 0M6.2 13a8.4 8.4 0 0 1 11.6 0M9.4 16.4a3.8 3.8 0 0 1 5.2 0M12 19.6v.01',
  system: 'M3 5h18v11H3zM9 20h6M12 16v4',
  light: 'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4',
  dark: 'M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z',
  link: 'M10 14a4 4 0 0 0 5.7 0l3.6-3.6a4 4 0 0 0-5.7-5.7L12 6.3M14 10a4 4 0 0 0-5.7 0l-3.6 3.6a4 4 0 0 0 5.7 5.7L12 17.7',
};

export const $ = (selector, root = document) => root.querySelector(selector);

export function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else if (key === 'style') for (const [k, v] of Object.entries(value)) node.style.setProperty(k, v);
    else node.setAttribute(key, value === true ? '' : value);
  }
  node.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

/** A line drawing. */
export function sketch(viewBox, d, className = '') {
  const svg = document.createElementNS(SVG, 'svg');
  svg.setAttribute('viewBox', viewBox);
  svg.setAttribute('class', className);
  svg.setAttribute('aria-hidden', 'true');
  const path = document.createElementNS(SVG, 'path');
  path.setAttribute('d', d);
  svg.append(path);
  return svg;
}

export const icon = (name) => sketch('0 0 24 24', ICONS[name], 'icon');

/** Replace a block of copy; its children rise in one after another. */
export function swap(node, ...children) {
  const list = children.flat().filter(Boolean);
  list.forEach((child, i) => child.style?.setProperty('--i', i));
  node.classList.remove('rise');
  node.replaceChildren(...list);
  void node.offsetWidth; // restart the animation
  node.classList.add('rise');
}

/** Whether a click landed on a control of its own. Asks for the way it took, as the icon it hit may be gone by now. */
export const hitsControl = (event) => event.composedPath().some((node) => node.matches?.('button, a'));

/** An address the way people read it. */
export const shortLink = (link) => link.replace(/^https?:\/\/(www\.)?/i, '');

/** Plain HTTP pages have no clipboard API, so fall back to copying a selection. An open dialog locks everything outside it. */
export function copyText(text) {
  if (navigator.clipboard) return navigator.clipboard.writeText(text).then(() => true, () => false);
  const area = h('textarea', { readonly: true, style: { position: 'fixed', opacity: '0', 'font-size': '16px' } });
  area.value = text;
  ($('dialog[open]') ?? document.body).append(area);
  area.select();
  area.setSelectionRange(0, text.length);
  const ok = document.execCommand('copy');
  area.remove();
  return Promise.resolve(ok);
}

/** Shrink a row to nothing, then remove it. */
export async function collapse(row) {
  row.style.overflow = 'hidden';
  await row.animate(
    [{ height: `${row.offsetHeight}px`, opacity: 1 }, { height: 0, paddingBlock: 0, opacity: 0 }],
    { duration: 260, easing: 'cubic-bezier(.4, 0, .2, 1)' },
  ).finished.catch(() => {});
  row.remove();
}

/** A quick push in the direction something just landed from. */
export function bump(node, x, y) {
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  node.animate(
    [{ translate: '0 0' }, { translate: `${x}px ${y}px`, offset: 0.2 }, { translate: '0 0' }],
    { duration: 620, easing: 'cubic-bezier(.3, 1.6, .4, 1)' },
  );
}

/** 'photo.HEIC' gives 'HEIC'. Empty when there is nothing short enough to show. */
export function extension(name) {
  const match = /[^.]\.([a-z0-9]{1,5})$/i.exec(name);
  return match ? match[1].toUpperCase() : '';
}

export function formatSize(bytes) {
  if (bytes < 1000) return `${bytes} B`;
  const units = ['KB', 'MB', 'GB', 'TB'];
  let value = bytes / 1000, unit = 0;
  while (value >= 999.5 && unit < units.length - 1) { value /= 1000; unit++; }
  return `${value < 10 ? value.toFixed(1) : Math.round(value)} ${units[unit]}`;
}

export const formatTime = (ts) => new Date(ts * 1000).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
