// Headlines are as soft as the rest: letters come and go one by one, get out of the way of what flies past,
// and a wave runs through them when something lands.
import { clamp, onFrame, reduced, Spring, wake } from './motion.js';
import { flying } from './tiles.js';

const BOLD = 800;
const THIN = 300;
const RISE = 96; // pixels that a letter comes from below or leaves above
const NEXT_LETTER = 0.02; // seconds

const pointer = { x: -9999, y: -9999 };
let headings = [];
let current = 0;

function makeLetter(text, index) {
  const node = document.createElement('i');
  node.textContent = text;
  return {
    node,
    x: new Spring(0, 160, 11), y: new Spring(0, 160, 11), turn: new Spring(0, 140, 10), weight: new Spring(BOLD, 90, 13),
    shown: new Spring(0, 150, 16), side: 1, lean: ((index * 37) % 5) - 2, hold: 0, left: 0, top: 0,
  };
}

/** Words stay whole at the end of a line, so every word gets a box of its own around its letters. */
function split(heading) {
  const letters = [];
  const texts = document.createTreeWalker(heading, NodeFilter.SHOW_TEXT);
  const found = [];
  while (texts.nextNode()) found.push(texts.currentNode);
  heading.setAttribute('aria-label', heading.textContent.trim());
  heading.classList.add('split');
  for (const text of found) {
    text.replaceWith(...text.data.split(/( )/).filter(Boolean).map((part) => {
      if (part === ' ') return part;
      const word = document.createElement('span');
      word.className = 'word';
      word.setAttribute('aria-hidden', 'true');
      const own = [...part].map((letter, i) => makeLetter(letter, letters.length + i));
      letters.push(...own);
      word.append(...own.map(({ node }) => node));
      return word;
    }));
  }
  return { node: heading, letters };
}

/**
 * Every letter keeps the room of its bold shape, so lines never move or break anew when the weight changes.
 * The middles at rest are measured here too, as asking on every frame is slow.
 */
export function measure() {
  if (!headings.length) return;
  const { fontFamily, fontSize, letterSpacing } = getComputedStyle(headings[0].node);
  const ruler = document.createElement('canvas').getContext('2d');
  ruler.font = `${BOLD} 100px ${fontFamily}`;
  const spacing = parseFloat(letterSpacing) / parseFloat(fontSize);
  const all = headings.flatMap(({ letters }) => letters);
  for (const { node } of all) node.style.width = `${ruler.measureText(node.textContent).width / 100 + spacing}em`;
  for (const letter of all) {
    letter.left = letter.node.offsetLeft + letter.node.offsetWidth / 2;
    letter.top = letter.node.offsetTop + letter.node.offsetHeight / 2;
  }
}

function dodge(letter, x, y, tiles, seconds) {
  for (const tile of tiles) {
    const [dx, dy] = [x - tile.x, y - tile.y];
    const distance = Math.hypot(dx, dy) || 1;
    const force = clamp(1 - distance / (tile.size * 1.15), 0, 1) * 9000 * seconds;
    letter.x.speed += (dx / distance) * force;
    letter.y.speed += (dy / distance) * force;
    letter.turn.speed += Math.sign(dx) * force * 0.5;
    letter.weight.speed -= force * 6;
  }
  letter.weight.target = BOLD - (BOLD - THIN) * Math.exp(-((Math.hypot(x - pointer.x, y - pointer.y) / 150) ** 2));
}

function draw({ node, x, y, turn, weight, shown, side, lean }) {
  const away = 1 - shown.value;
  node.style.opacity = clamp(shown.value * 1.3, 0, 1);
  node.style.transform = `translate(${x.value}px, ${y.value + away * side * RISE}px) rotate(${turn.value + away * lean * 16}deg)`;
  node.style.fontWeight = clamp(Math.round(weight.value - away * (BOLD - THIN)), THIN, 900);
}

function step(seconds) {
  const tiles = flying();
  return headings.map(({ node, letters }, index) => {
    if (index !== current && letters.every(({ shown }) => shown.value < 0.01 && shown.target === 0)) return false;
    const { left, top } = node.getBoundingClientRect();
    return letters.map((letter) => {
      if (letter.hold > 0) {
        letter.hold -= seconds;
        return true;
      }
      if (index === current) dodge(letter, left + letter.left, top + letter.top, tiles, seconds);
      const moving = [letter.x, letter.y, letter.turn, letter.weight, letter.shown].map((spring) => spring.step(seconds)).some(Boolean);
      draw(letter);
      return moving;
    }).some(Boolean);
  }).some(Boolean);
}

/** Lets the headline of a scene in and the others out, upwards or downwards, as the page scrolls. */
export function show(scene) {
  current = scene;
  headings.forEach(({ letters }, index) => letters.forEach((letter, i) => {
    if (index !== scene) Object.assign(letter, { side: Math.sign(index - scene), hold: 0 });
    else if (letter.shown.target === 0) letter.hold = i * NEXT_LETTER;
    letter.shown.target = index === scene ? 1 : 0;
  }));
  wake();
}

/** A wave through the headline that starts where something landed. */
export function shake(from) {
  if (!headings.length) return;
  const { node, letters } = headings[current];
  const { left, top } = node.getBoundingClientRect();
  for (const letter of letters) {
    const distance = Math.hypot(left + letter.left - from.x, top + letter.top - from.y);
    setTimeout(() => {
      const power = Math.exp(-distance / 1400);
      letter.y.speed -= 420 * power;
      letter.weight.speed -= 5200 * power;
      wake();
    }, distance * 0.55);
  }
}

export function start() {
  if (reduced.matches) return; // whole headlines, which the style sheet shows and hides
  // The style sheet has begun to swell the first one. The letters go on from there.
  const weight = Number(getComputedStyle(document.querySelector('h1')).fontWeight);
  headings = [...document.querySelectorAll('.scene h1, .scene h2')].map(split);
  for (const letter of headings[0].letters) {
    letter.shown.jump(1);
    letter.weight.value = weight;
  }
  headings.flatMap(({ letters }) => letters).forEach(draw);
  onFrame(step);
  addEventListener('pointermove', (event) => {
    if (event.pointerType !== 'mouse') return;
    Object.assign(pointer, { x: event.clientX, y: event.clientY });
    wake();
  }, { passive: true });
}
