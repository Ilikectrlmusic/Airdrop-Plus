// The first screen: something lies on the phone, and it wants to be thrown.
// On a computer the page is the PC, so it lands in its corner. On a phone it goes up, into the PC.
import * as card from './card.js';
import { pc, phone } from './glass.js';
import { shake } from './letters.js';
import { clamp, onFrame, reduced, Spring, wait, wake } from './motion.js';
import { fill, fly, makeTile, pose, splash } from './tiles.js';

const EDGE = 16; // from the card to the corner of the screen
const BALL = 60; // the packet that the card unrolls from
const TRACE_MS = 90;
const FAST = 420; // pixels a second. Slower than this, and close to the phone, it goes back.
const FAR = 130;
const FIRST_SHOW_MS = 2000;
const NEXT_SHOW_MS = 6500;
const SHOWS = 3;

const hint = document.querySelector('#hint');
const at = Object.fromEntries(['x', 'y', 's', 'rx', 'ry', 'rz'].map((key) => [key, new Spring(0, 420, 30)]));

let view;
let tile;
let size = 0;
let state = 'away'; // away, home, held or flying
let turn = 0; // which of the items lies on the phone
let throws = 0;
let shows = 0;
let timer = 0;
let grip = null;

const now = () => Object.fromEntries(Object.entries(at).map(([key, spring]) => [key, spring.value]));

function home() {
  if (view.tall) return { x: view.width - 40 - size / 2, y: view.height - 50 - size / 2, s: 1, rx: 0, ry: 0, rz: -6 };
  const { x, y, s, rx, ry, rz } = phone.at;
  return { x: x.value, y: y.value - phone.size.h * 0.05 * s.value, s: s.value, rx: rx.value, ry: ry.value, rz: rz.value };
}

function step(seconds) {
  if (state === 'home') for (const [key, value] of Object.entries(home())) at[key].target = value;
  const moving = Object.values(at).map((spring) => spring.step(seconds)).some(Boolean);
  if (state === 'home' || state === 'held') tile.style.transform = pose(size, now());
  return moving && state !== 'flying';
}

function land(item, byHand) {
  tile.style.opacity = 0; // not hidden, as that would take the focus away from it
  if (view.tall) {
    const { x, y, s } = pc.at;
    const spot = { x: x.value, y: y.value };
    splash(spot, 'to-pc', view.width * 1.5);
    shake(spot);
    pc.push({ y: -520, rx: 190, rz: 60 });
    card.show(item, { x: view.width / 2 + Math.min(182, view.width / 2 - 14), y: Math.min(y.target + (pc.size.h * s.target) / 2 + 34, view.words[0].top - 4) }, byHand);
  } else {
    const spot = { x: view.width - EDGE - BALL / 2, y: view.height - EDGE - BALL / 2 };
    splash(spot, 'to-pc', Math.hypot(view.width, view.height) * 1.7);
    shake(spot);
    phone.push({ x: 260, y: 160, rz: 50 });
    card.show(item, { x: view.width - EDGE, y: view.height - EDGE }, byHand);
  }
}

function route(from, speed) {
  const { width: w, height: h, tall } = view;
  const to = tall
    ? { x: pc.at.x.value, y: pc.at.y.value, s: 0.16 }
    : { x: w - EDGE - BALL / 2, y: h - EDGE - BALL / 2, s: BALL / size };
  if (speed) {
    const via = { x: clamp(from.x + speed.x * 0.3, w * -0.2, w * 1.2), y: clamp(from.y + speed.y * 0.3, h * -0.3, h * 1.1) };
    return { from, via, to, spin: clamp(speed.x * 0.12, -220, 220) };
  }
  // Without a speed of its own it takes the scenic route, over the headline.
  const via = tall ? { x: w * -0.55, y: h * 0.5 } : { x: w * -0.12, y: h * -0.1 };
  return { from, via, to, spin: -300, duration: 1150 };
}

async function throwIt({ speed, byHand = false } = {}) {
  if (state === 'flying' || state === 'away') return;
  state = 'flying';
  throws += 1;
  const mine = throws;
  const stillMine = () => state === 'flying' && throws === mine; // and not scrolled away in the meantime
  clearTimeout(timer);
  const item = card.ITEMS[turn];
  if (!view.tall) phone.push({ x: 300, rz: 70, ry: 120 });
  card.hide();
  await fly(tile, size, { ...route(now(), speed), colour: 'to-pc' });
  if (!stillMine()) return;
  land(item, byHand);
  await wait(1100);
  if (!stillMine()) return;
  turn = (turn + 1) % card.ITEMS.length;
  fill(tile, card.ITEMS[turn].what);
  come();
}

function come() {
  tile.getAnimations().forEach((animation) => animation.cancel());
  tile.hidden = false;
  tile.style.opacity = '';
  for (const [key, value] of Object.entries(home())) at[key].jump(value);
  at.s.jump(0.1);
  state = 'home';
  wake();
  if (shows < SHOWS && !reduced.matches) timer = setTimeout(perform, shows ? NEXT_SHOW_MS : FIRST_SHOW_MS);
}

function perform() {
  if (state !== 'home') return;
  if (document.hidden) timer = setTimeout(perform, NEXT_SHOW_MS);
  else {
    shows += 1;
    throwIt();
  }
}

// ---- the hand of the visitor -----------------------------------------------

function grab(event) {
  if (state !== 'home') return;
  clearTimeout(timer);
  shows = SHOWS; // they know how it works
  tile.setPointerCapture(event.pointerId);
  state = 'held';
  grip = { x: event.clientX - at.x.value, y: event.clientY - at.y.value, start: { x: event.clientX, y: event.clientY }, trace: [] };
  at.s.target = at.s.value * 1.08;
  for (const key of ['rx', 'ry', 'rz']) at[key].target = 0;
  drag(event);
}

function drag(event) {
  if (state !== 'held') return;
  const time = performance.now();
  grip.trace = [...grip.trace.filter((point) => time - point.time < TRACE_MS), { x: event.clientX, y: event.clientY, time }];
  at.x.target = event.clientX - grip.x;
  at.y.target = event.clientY - grip.y;
  at.rz.target = clamp(speed().x * 0.018, -24, 24);
  wake();
}

function speed() {
  const [first, last] = [grip.trace[0], grip.trace.at(-1)];
  const seconds = Math.max(last.time - first.time, 8) / 1000;
  return { x: (last.x - first.x) / seconds, y: (last.y - first.y) / seconds };
}

function letGo(event) {
  if (state !== 'held') return;
  const moved = Math.hypot(event.clientX - grip.start.x, event.clientY - grip.start.y);
  const flick = speed();
  hint.classList.add('gone');
  if (moved < 6) throwIt({ byHand: true });
  else if (Math.hypot(flick.x, flick.y) > FAST || moved > FAR) throwIt({ speed: flick, byHand: true });
  else state = 'home';
  wake();
}

export function resize(next, { phone: sheet }) {
  view = next;
  size = view.tall ? clamp(view.height * 0.135, 64, 104) : Math.min(200, view.phone.w * 0.64);
  tile?.style.setProperty('--size', `${size}px`);
  hint.style.left = view.tall ? `${view.width - 40 - size / 2}px` : `${sheet.x}px`;
  hint.style.top = view.tall ? `${view.height - 34}px` : `${sheet.y - (view.phone.h * sheet.s) / 2 - 52}px`;
}

export function enter() {
  if (state !== 'away') return;
  card.hide(); // the one of another scene
  come();
}

export function leave() {
  clearTimeout(timer);
  state = 'away';
  tile.hidden = true;
  card.hide();
}

export function start() {
  tile = makeTile(card.ITEMS[turn].what, size, 'button');
  tile.classList.add('hot');
  tile.hidden = true;
  tile.setAttribute('aria-label', 'Throw it to the PC');
  tile.addEventListener('pointerdown', grab);
  tile.addEventListener('pointermove', drag);
  tile.addEventListener('pointerup', letGo);
  tile.addEventListener('pointercancel', () => { if (state === 'held') { state = 'home'; wake(); } });
  tile.addEventListener('click', ({ detail }) => { if (detail === 0) throwIt({ byHand: true }); }); // from the keyboard
  onFrame(step);
}
