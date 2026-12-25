// The moment of opening from the home screen: what iOS shows until the page is there, and how long that took.

import { h } from './dom.js';

const PAPER = { light: '#f3f5f7', dark: '#101317' };
const ICON_SHARE = .3; // of the width

/** iOS shows this picture while the web app starts, and an empty screen without one. It takes it
    when the page is added to the home screen, and only in the exact size of the phone. */
export async function drawStartPicture() {
  const icon = Object.assign(new Image(), { src: '/static/icon.svg' });
  await icon.decode();
  const [width, height] = [screen.width, screen.height].sort((a, b) => a - b).map((side) => side * devicePixelRatio);
  const size = width * ICON_SHARE;
  for (const [scheme, paper] of Object.entries(PAPER)) {
    const canvas = h('canvas', { width, height });
    const pen = canvas.getContext('2d');
    pen.fillStyle = paper;
    pen.fillRect(0, 0, width, height);
    pen.drawImage(icon, (width - size) / 2, (height - size) / 2, size, size);
    document.head.append(h('link', {
      rel: 'apple-touch-startup-image', media: `(prefers-color-scheme: ${scheme}) and (orientation: portrait)`, href: canvas.toDataURL(),
    }));
  }
}

/** For the log on the PC, which knows what the numbers mean. All in milliseconds, except the bytes and the last one. */
export function openingTimes() {
  const [page] = performance.getEntriesByType('navigation');
  const [drawn] = performance.getEntriesByType('paint');
  const answer = performance.getEntriesByType('resource').find(({ name }) => name.includes('/api/state'));
  const lookup = (entry) => entry && entry.domainLookupEnd - entry.domainLookupStart;
  return [drawn?.startTime, page?.responseEnd, lookup(page), page?.transferSize, performance.now(), lookup(answer), page?.type === 'reload']
    .map((value) => Math.max(0, Math.round(Number(value ?? 0)))).join(',');
}
