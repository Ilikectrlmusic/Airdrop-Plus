// The things that get thrown, and their way through the air.
import { clamp, mix, onFrame, reduced } from './motion.js';

const SVG = 'http://www.w3.org/2000/svg';
const LINK = 'M10 14a4 4 0 0 0 5.7 0l3.6-3.6a4 4 0 0 0-5.7-5.7L12 6.3M14 10a4 4 0 0 0-5.7 0l-3.6 3.6a4 4 0 0 0 5.7 5.7L12 17.7';
const SAMPLES = 18;
const TAIL = 0.2; // part of the way that the line behind a tile covers

const air = document.querySelector('#air');
const trails = document.querySelector('#trails');
const flights = new Set();

export function drawIcon(path) {
  const svg = document.createElementNS(SVG, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('class', 'icon');
  svg.setAttribute('aria-hidden', 'true');
  svg.append(document.createElementNS(SVG, 'path'));
  svg.firstChild.setAttribute('d', path);
  return svg;
}

export const linkIcon = () => drawIcon(LINK);

/** @param {string} what 'photo', 'link', some words, or a file ending such as '.pdf' */
export function fill(node, what) {
  node.classList.toggle('text', !what.startsWith('.') && what !== 'photo' && what !== 'link');
  if (what === 'photo') node.replaceChildren(Object.assign(new Image(), { src: 'photo.svg', alt: '', draggable: false }));
  else if (what === 'link') node.replaceChildren(linkIcon());
  else node.replaceChildren(what.replace('.', ''));
}

export function makeTile(what, size, tag = 'span') {
  const node = document.createElement(tag);
  node.className = 'tile';
  node.style.setProperty('--size', `${size}px`);
  fill(node, what);
  air.append(node);
  return node;
}

export const pose = (size, { x, y, s = 1, rx = 0, ry = 0, rz = 0 }) => `translate3d(${x - size / 2}px, ${y - size / 2}px, 0) `
  + `rotateX(${rx}deg) rotateY(${ry}deg) rotateZ(${rz}deg) scale(${s})`;

const curve = (a, b, c, t) => mix(mix(a, b, t), mix(b, c, t), t);

/** A line that hangs on the tile and gets pulled in after it. */
function trail({ from, via, to, colour }, points, timing) {
  const far = points.slice(1).reduce((sums, { x, y }, i) => [...sums, sums.at(-1) + Math.hypot(x - points[i].x, y - points[i].y)], [0]);
  const path = document.createElementNS(SVG, 'path');
  path.setAttribute('d', `M${from.x} ${from.y}Q${via.x} ${via.y} ${to.x} ${to.y}`);
  path.setAttribute('pathLength', '1');
  path.setAttribute('class', colour);
  trails.append(path);
  path.animate(far.map((length) => ({ strokeDashoffset: TAIL - length / (far.at(-1) || 1) })), timing).finished
    .then(() => path.animate([{ strokeDashoffset: TAIL - 1 }, { strokeDashoffset: -1 }], { duration: 170, fill: 'forwards' }).finished)
    .catch(() => {}) // the scene ended first
    .finally(() => path.remove());
}

/**
 * Lets a tile fly on a bent line and resolves when it lands. The tile stays, so the caller decides what becomes of it.
 * @param {{from: object, via: object, to: object, colour: string, pop?: boolean, duration?: number, spin?: number}} way
 */
export async function fly(node, size, way) {
  if (reduced.matches) return;
  const { from, via, to, pop = false, spin = 0 } = way;
  const length = Math.hypot(via.x - from.x, via.y - from.y) + Math.hypot(to.x - via.x, to.y - via.y);
  const timing = { duration: way.duration ?? clamp(length * 0.85, 420, 1100), easing: 'cubic-bezier(.4, .1, .6, 1)', fill: 'forwards' };
  const place = (t) => ({
    x: curve(from.x, via.x, to.x, t),
    y: curve(from.y, via.y, to.y, t),
    // One that starts inside a device comes out of the glass and goes into the other one.
    s: pop ? Math.sin(Math.PI * clamp(t, 0.03, 0.97)) ** 0.6 : mix(from.s ?? 1, to.s ?? 1, t ** 1.6),
    rx: mix(from.rx ?? 0, 0, t),
    ry: mix(from.ry ?? 0, 0, t),
    rz: mix(from.rz ?? 0, 0, t) + spin * t,
  });
  const points = Array.from({ length: SAMPLES + 1 }, (_, i) => place(i / SAMPLES));
  trail(way, points, timing);
  const animation = node.animate(points.map((point) => ({ transform: pose(size, point) })), timing);
  const flight = { node, size, now: () => place(animation.effect.getComputedTiming().progress ?? 1) };
  flights.add(flight);
  onFrame(keepLooking);
  await animation.finished.catch(() => {}); // the scene ended first
  flights.delete(flight);
}

const keepLooking = () => flights.size > 0;

/** Where everything is that flies right now. */
export const flying = () => [...flights].filter(({ node }) => node.isConnected && !node.hidden).map(({ now, size }) => ({ ...now(), size }));

/** Whatever is still on its way dissolves, as the devices have moved on. */
export function clearAir() {
  for (const node of [...air.querySelectorAll('.tile:not(.hot)'), ...trails.children]) {
    node.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 160, fill: 'forwards' }).finished.then(() => node.remove(), () => {});
  }
}

/** Rings on the water, where something landed. */
export function splash({ x, y }, colour, width) {
  if (reduced.matches) return;
  for (const [delay, part] of [[0, 1], [110, 0.72], [230, 0.46]]) {
    const size = width * part;
    const ring = document.createElement('i');
    ring.className = `splash ${colour}`;
    Object.assign(ring.style, { width: `${size}px`, height: `${size}px`, translate: `${x - size / 2}px ${y - size / 2}px` });
    air.prepend(ring);
    ring.animate([{ scale: 0.02, opacity: 0.9 }, { scale: 1, opacity: 0 }], { duration: 1100, delay, easing: 'cubic-bezier(.1, .7, .3, 1)', fill: 'backwards' })
      .finished.finally(() => ring.remove());
  }
}
