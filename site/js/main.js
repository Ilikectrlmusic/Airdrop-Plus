// One screen of scrolling is one scene. The words stay in place and change together with the glass.
import { play, saveFile } from './acts.js';
import * as glass from './glass.js';
import * as letters from './letters.js';
import { clamp, played, reduced } from './motion.js';
import * as poses from './poses.js';
import * as toss from './throw.js';

const root = document.documentElement;
const stage = document.querySelector('#stage');
const range = document.querySelector('#range');
const scenes = [...document.querySelectorAll('.scene')];
const says = scenes.map((scene) => scene.querySelector('.say'));

let view;
let places;
let current = -1;
let started = false; // the glass, which is not needed as long as the page is plain
let opened = false;

function enter(scene) {
  if (scene === current) return;
  current = scene;
  stage.dataset.scene = scene;
  root.classList.toggle('at-top', scene === 0);
  scenes.forEach((node, i) => {
    node.classList.toggle('past', i < scene);
    node.classList.toggle('next', i > scene);
  });
  letters.show(scene);
  glass.arrange(places[scene]);
  if (scene === 0) toss.enter();
  else toss.leave();
  play(scene, view);
}

function follow() {
  const place = clamp(scrollY / view.height, 0, scenes.length - 1);
  scenes.forEach((node, i) => node.style.setProperty('--drift', clamp(place - i, -1, 1)));
  root.classList.toggle('reading', scrollY > (scenes.length - 0.4) * view.height); // the questions pass below the links
  enter(Math.round(place));
}

// ---- layout ------------------------------------------------------------------

/** Words that do not fit on one screen, as with a very large font, become a plain page without the glass. */
function wordsFit() {
  root.classList.add('live');
  return says.every((say, i) => {
    const { paddingTop, paddingBottom } = getComputedStyle(scenes[i]);
    return say.offsetHeight + parseFloat(paddingTop) + parseFloat(paddingBottom) <= scenes[i].clientHeight;
  });
}

function layout() {
  root.classList.toggle('live', wordsFit());
  if (!root.classList.contains('live')) {
    root.classList.remove('at-top');
    if (current >= 0) {
      toss.leave();
      play(-1, view);
    }
    return;
  }
  view = poses.measure(innerWidth, stage.clientHeight, says.map((say) => ({ top: say.offsetTop, bottom: say.offsetTop + say.offsetHeight })));
  places = poses.scenes(view);
  glass.resize(view);
  toss.resize(view, places[0]);
  if (!started) {
    glass.start();
    toss.start();
    started = true;
  }
  letters.measure();
  const { size, x, y } = poses.walls(view, places[4]);
  Object.assign(range.style, { width: `${size}px`, height: `${size}px`, translate: `${x}px ${y}px` });
}

function relayout() {
  layout();
  current = -1;
  if (opened && root.classList.contains('live')) follow();
}

/** Both sheets meet as the icon. Then the one of the device you hold opens and becomes the page. */
async function open() {
  const { width: w, height: h } = view;
  glass.arrange({ pc: { x: w * -0.25, y: h * 0.1, s: 0.6, rz: -50 }, phone: { x: w * 1.25, y: h * 0.9, s: 0.6, rz: 50 } }, true);
  glass.arrange(poses.icon(view, w / 2, h / 2, Math.min(w * 0.62, h * 0.5)));
  await played(0.72);
}

// ---- buttons -----------------------------------------------------------------

const onTouch = matchMedia('(pointer: coarse)').matches;

function explain() {
  document.querySelector('#note').textContent = onTouch
    ? 'This file is for the PC. Send the page there and open it on Windows.'
    : 'Open AirDrop-Setup.exe when it is saved. If Windows does not know the publisher, choose More info, then Run anyway.';
}

async function sendPage({ currentTarget: button }) {
  const page = { title: 'AirDrop for Windows', url: document.querySelector('link[rel=canonical]').href };
  try {
    if (navigator.share) {
      await navigator.share(page);
      return;
    }
    await navigator.clipboard.writeText(page.url);
    button.textContent = 'Link copied';
  } catch (error) {
    if (error.name !== 'AbortError') button.textContent = page.url;
  }
}

function wireButtons() {
  for (const button of document.querySelectorAll('.get-file')) {
    button.addEventListener('click', () => {
      explain();
      if (view) saveFile(view, current, button.getBoundingClientRect());
    });
  }
  const send = document.querySelector('#send');
  send.hidden = !onTouch;
  send.addEventListener('click', sendPage);
}

// ---- start -------------------------------------------------------------------

wireButtons();
letters.start();
layout();
document.fonts.ready.then(relayout);
let width = innerWidth;
addEventListener('resize', () => {
  // The address bar of a phone changes the height all the time. Only a new width needs a new layout there.
  if (innerWidth === width && onTouch) return;
  width = innerWidth;
  relayout();
});
requestAnimationFrame(() => root.classList.add('moving')); // from now on changes are animated
if (view && scrollY < innerHeight / 2 && !reduced.matches) await open();
opened = true;
addEventListener('scroll', () => { if (root.classList.contains('live')) follow(); }, { passive: true });
// Links of the other scenes are there for the Tab key, and bring their scene along.
scenes.forEach((scene, i) => scene.addEventListener('focusin', () => {
  if (root.classList.contains('live') && i !== current) scrollTo(0, i * view.height);
}));
if (root.classList.contains('live')) follow();
