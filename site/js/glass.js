// The two sheets of glass. Scroll, pointer and landing files push them, springs bring them back.
import { onFrame, reduced, Spring, wake } from './motion.js';

const FLAT = { rx: 0, ry: 0, rz: 0, o: 1 };
const LOOSE = [70, 11]; // stiffness and friction of what may swing
const FIRM = [120, 20];

class Sheet {
  constructor(node, reach) {
    this.node = node;
    this.reach = reach; // how much it follows the pointer and the scroll
    this.at = {
      x: new Spring(0, ...LOOSE), y: new Spring(0, ...LOOSE), s: new Spring(0, ...FIRM), o: new Spring(0, ...FIRM),
      rx: new Spring(0, ...LOOSE), ry: new Spring(0, ...LOOSE), rz: new Spring(0, ...LOOSE),
    };
    this.pose = FLAT;
  }

  resize({ w, h }) {
    this.size = { w, h };
    Object.assign(this.node.style, { width: `${w}px`, height: `${h}px` });
    this.node.style.setProperty('--w', `${w}px`);
  }

  aim(pose, jump = false) {
    this.pose = { ...FLAT, ...pose };
    for (const [key, spring] of Object.entries(this.at)) {
      if (jump) spring.jump(this.pose[key]);
      else spring.target = this.pose[key];
    }
  }

  /** The pointer is at -1 to 1 from the middle of the screen. */
  lean(x, y) {
    this.at.x.target = this.pose.x + x * this.reach * 22;
    this.at.y.target = this.pose.y + y * this.reach * 16;
    this.at.ry.target = this.pose.ry + x * 7;
    this.at.rx.target = this.pose.rx - y * 7;
  }

  push({ x = 0, y = 0, rx = 0, ry = 0, rz = 0 }) {
    for (const [key, speed] of Object.entries({ x, y, rx, ry, rz })) this.at[key].speed += speed;
  }

  step(seconds) {
    const moving = Object.values(this.at).map((spring) => spring.step(seconds)).some(Boolean);
    const { x, y, s, o, rx, ry, rz } = this.at;
    const { style } = this.node;
    style.visibility = o.value < 0.01 ? 'hidden' : '';
    style.opacity = o.value > 0.99 ? '' : Math.max(0, o.value);
    style.transform = `translate3d(${x.value - this.size.w / 2}px, ${y.value - this.size.h / 2}px, 0) `
      + `rotateX(${rx.value}deg) rotateY(${ry.value}deg) rotateZ(${rz.value}deg) scale(${s.value})`;
    this.sheen ??= this.node.querySelector('.sheen');
    this.sheen.style.setProperty('--glint', `${(ry.value + rx.value) * 0.7}%`);
    return moving;
  }
}

export const pc = new Sheet(document.querySelector('#pc'), 1);
export const phone = new Sheet(document.querySelector('#phone'), 1.7);

const pointer = { x: 0, y: 0 };

/** Sends both sheets to the places of a scene, at once or on their springs. */
export function arrange(scene, jump = false) {
  pc.aim(scene.pc, jump);
  phone.aim(scene.phone, jump);
  lean();
}

function lean() {
  for (const sheet of [pc, phone]) sheet.lean(pointer.x, pointer.y);
  wake();
}

/** Glass gives way where somebody presses it. */
function poke(sheet, { clientX, clientY }) {
  const { x, y } = sheet.at;
  sheet.push({ ry: (clientX - x.value) * 1.6, rx: (y.value - clientY) * 1.6, y: 120 });
  wake();
}

export function resize(view) {
  pc.resize(view.pc);
  phone.resize(view.phone);
}

export function start() {
  onFrame((seconds) => [pc, phone].map((sheet) => sheet.step(seconds)).some(Boolean));
  if (reduced.matches) return;
  for (const sheet of [pc, phone]) sheet.node.addEventListener('pointerdown', (event) => poke(sheet, event));
  addEventListener('pointermove', (event) => {
    if (event.pointerType !== 'mouse') return;
    pointer.x = (event.clientX / innerWidth) * 2 - 1;
    pointer.y = (event.clientY / innerHeight) * 2 - 1;
    lean();
  }, { passive: true });
  let before = scrollY;
  addEventListener('scroll', () => {
    const moved = scrollY - before;
    before = scrollY;
    if (Math.abs(moved) > innerHeight) return; // a jump to a link, not a scroll
    // The glass goes along with the page for a moment, then swings back.
    for (const sheet of [pc, phone]) sheet.push({ y: -moved * 2.2 * sheet.reach, rx: moved * 0.45 * sheet.reach });
    wake();
  }, { passive: true });
}
