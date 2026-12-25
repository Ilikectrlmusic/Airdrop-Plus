// What happens in the scenes: the code gets read, words get copied, files stream, both sheets meet.
import * as card from './card.js';
import { pc, phone } from './glass.js';
import { reduced, wait } from './motion.js';
import { clearAir, fly, makeTile, splash } from './tiles.js';

const TO_PC = ['photo', '.mov', 'photo', '.heic', 'See you at 8', 'photo', '.m4a'];
const TO_PHONE = ['.pdf', '.zip', '.docx', 'photo', '.xlsx', '.mp3'];
const STREAM_MS = 430;
const READING_MS = 2500;
const PAIRED_MS = 4200;

const stage = document.querySelector('#stage');
const paste = document.querySelector('.paste');
const middle = (sheet) => ({ x: sheet.at.x.value, y: sheet.at.y.value });
let playing = 0;

/** Every scene gets `stay`, which waits and tells whether the visitor is still there. */
const ACTS = { 1: read, 2: sendWords, 3: stream, 5: meet };

export function play(scene, view) {
  playing += 1;
  const mine = playing;
  clearAir();
  stage.classList.remove('paired');
  paste.classList.remove('pasted');
  ACTS[scene]?.(view, async (ms) => { await wait(ms); return playing === mine; });
}

async function read(view, stay) {
  while (!reduced.matches && await stay(READING_MS)) {
    stage.classList.add('paired');
    splash(middle(phone), 'to-phone', phone.size.h * 2.4);
    pc.push({ y: -160, ry: -150 });
    phone.push({ y: 220, ry: 230, rz: 40 });
    if (!await stay(PAIRED_MS)) return;
    stage.classList.remove('paired');
  }
}

async function sendWords(view, stay) {
  if (!await stay(700)) return;
  const words = card.ITEMS[1];
  const [from, to] = [middle(phone), middle(pc)];
  const size = view.tall ? 84 : 130;
  const tile = makeTile(words.what, size);
  const via = { x: (from.x + to.x) / 2 - view.width * 0.06, y: Math.min(from.y, to.y) - view.height * 0.2 };
  await fly(tile, size, { from, via, to, colour: 'to-pc', pop: true, duration: 820 });
  tile.remove();
  if (!await stay(0)) return;
  pc.push({ y: -260, rx: 110, ry: -60 });
  const { w, h } = pc.size;
  const s = pc.at.s.target;
  card.show(words, view.tall ? { x: view.width / 2 + Math.min(182, view.width / 2 - 14), y: to.y + (h * s) / 2 + 40 } : { x: to.x + (w * s) / 2 + 18, y: to.y + (h * s) / 2 + 26 });
  if (!await stay(1700)) return;
  await card.pressCopy();
  if (await stay(700)) paste.classList.add('pasted');
}

function launch(view, what, [from, to], colour, side, stay) {
  const size = view.tall ? 60 : 92;
  const tile = makeTile(what, size);
  const spread = (Math.random() - 0.5) * 0.2;
  const via = view.tall
    ? { x: view.width * (0.5 + side * (0.9 + spread)), y: view.height * 0.5 }
    : { x: view.width * 0.5, y: view.height * (0.52 + side * (0.7 + spread)) };
  fly(tile, size, { from, via, to, colour, pop: true, duration: 1900, spin: side * 40 }).then(async () => {
    tile.remove();
    if (!await stay(0)) return;
    const [target, way] = colour === 'to-pc' ? [pc, 1] : [phone, -1];
    target.push(view.tall ? { y: way * -90 } : { x: way * 110, ry: 40 });
  });
}

async function stream(view, stay) {
  for (let i = 0; !reduced.matches && await stay(STREAM_MS); i += 1) {
    if (document.hidden) continue;
    const ends = [middle(phone), middle(pc)];
    if (i % 2) launch(view, TO_PHONE[(i >> 1) % TO_PHONE.length], ends.reverse(), 'to-phone', 1, stay);
    else launch(view, TO_PC[(i >> 1) % TO_PC.length], ends, 'to-pc', -1, stay);
  }
}

async function meet(view, stay) {
  if (!await stay(420)) return;
  splash(middle(pc), 'to-pc', view.width * 1.1);
  splash(middle(phone), 'to-phone', view.width * 0.8);
}

/** The setup file goes where browsers show their downloads. On a phone it goes to the PC. */
export async function saveFile(view, scene, { left, top, width }) {
  const size = 84;
  const tile = makeTile('.exe', size);
  const from = { x: left + width / 2, y: top - size / 2, s: 0.4 };
  const to = view.tall && scene === 0 ? { ...middle(pc), s: 0.3 } : { x: view.width - 110, y: -size, s: 0.7 };
  await fly(tile, size, { from, via: { x: from.x, y: view.height * -0.1 }, to, colour: 'to-pc', spin: 200, duration: 1000 });
  tile.remove();
}
