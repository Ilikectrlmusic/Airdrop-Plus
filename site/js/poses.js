// Where the two sheets of glass are in each scene. One screen of scrolling is one scene.

// The icon: sizes and middles of both sheets, and of the whole drawing.
const PC = { w: 668, h: 472, x: 452, y: 448 };
const PHONE = { w: 360, h: 556, x: 726, y: 618 };
const ICON = { w: 788, h: 684, x: 512, y: 554 };
const BAR = 62; // the links at the top

export const isTall = (width, height) => width < 768 || width < height;

/**
 * The screen, and both sheets at scale 1, the largest they get, so they stay sharp.
 * @param {{top: number, bottom: number}[]} words where the words of each scene are
 */
export function measure(width, height, words) {
  const tall = isTall(width, height);
  const pcWidth = tall ? Math.min(width * 0.84, height * 0.5) : Math.min(width * 0.44, height * 0.8, 1000);
  const unit = pcWidth / PC.w;
  return {
    width, height, tall, unit, words,
    pc: { w: pcWidth, h: PC.h * unit },
    phone: { w: PHONE.w * unit, h: PHONE.h * unit },
  };
}

/** Both sheets put together as the icon, `size` pixels wide. */
export function icon({ unit }, x, y, size) {
  const scale = size / ICON.w;
  const place = (sheet) => ({ x: x + (sheet.x - ICON.x) * scale, y: y + (sheet.y - ICON.y) * scale, s: scale / unit });
  return { pc: place(PC), phone: place(PHONE) };
}

/** A sheet so large that it is the screen itself: the page is the device you hold. */
const screen = ({ width, height }, sheet) => ({
  x: width / 2, y: height / 2, s: 1.3 * Math.max(width / sheet.w, height / sheet.h), o: 0,
});

export const scenes = (view) => (view.tall ? tall(view) : wide(view));

/** Words on the left, glass on the right. */
function wide(view) {
  const { width: w, height: h, pc, phone, words } = view;
  const room = words[5].top - BAR; // above the last words
  const upright = Math.min(1, (h * 0.64) / phone.h);
  return [
    { pc: screen(view, pc), phone: { x: w * 0.765, y: h * 0.52, s: upright, rx: 7, ry: -17, rz: 7 } },
    { pc: { x: w * 0.7, y: h * 0.48, s: 0.96, rx: 7, ry: -15, rz: 2 }, phone: { x: w * 0.715, y: h * 0.54, s: 0.76, rx: 4, ry: 14, rz: -7 } },
    { pc: { x: w * 0.72, y: h * 0.45, s: 0.96, rx: 8, ry: -14, rz: 2 }, phone: { x: w * 0.51, y: h * 0.83, s: 0.42, rx: 8, ry: 22, rz: -11 } },
    { pc: { x: w * 0.845, y: h * 0.5, s: 0.56, rx: 5, ry: -27, rz: 3 }, phone: { x: w * 0.135, y: h * 0.5, s: 0.74, rx: 5, ry: 26, rz: -5 } },
    icon(view, w * 0.72, h * 0.52, Math.min(w * 0.16, h * 0.26)),
    icon(view, w * 0.5, BAR + room / 2, Math.min(w * 0.3, (room * 0.86 * ICON.w) / ICON.h)),
  ];
}

/** Glass above the words, as large as the room there allows. */
function tall(view) {
  const { width: w, height: h, pc, phone, words } = view;
  const room = words.map(({ top }) => top - BAR);
  const middle = words.map(({ top }) => (top + BAR) / 2);
  const fit = (sheet, height, most) => Math.min(most, height / sheet.h);
  const reading = fit(pc, room[1] * 0.78, 0.94);
  const copying = fit(pc, room[2] * 0.58, 0.94);
  const holding = 0.86;
  return [
    { pc: { x: w * 0.5, y: middle[0] - 10, s: fit(pc, room[0] - 34, 0.72), rx: 14, ry: -16, rz: -4 }, phone: screen(view, phone) },
    { pc: { x: w * 0.5, y: middle[1] - room[1] * 0.06, s: reading, rx: 8, ry: -10, rz: -2 }, phone: { x: w * 0.5, y: middle[1] + room[1] * 0.05, s: reading * 0.88, rx: 4, ry: 14, rz: 8 } },
    { pc: { x: w * 0.5, y: BAR + (pc.h * copying) / 2 + 6, s: copying, rx: 10, ry: 12, rz: 2 }, phone: { x: w * 0.15, y: words[2].top - room[2] * 0.15, s: fit(phone, room[2] * 0.24, 0.42), rx: 8, ry: 20, rz: -12 } },
    { pc: { x: w * 0.5, y: middle[3], s: fit(pc, room[3] * 0.94, 0.6), rx: 24, ry: -8, rz: 3 }, phone: { x: w * 0.5, y: words[3].bottom + 24 + (phone.h * holding) / 2, s: holding, rx: -22, ry: 8, rz: -4 } },
    icon(view, w * 0.5, middle[4], Math.min(w * 0.27, room[4] * 0.36)),
    icon(view, w * 0.5, middle[5], Math.min(w * 0.6, (room[5] * 0.84 * ICON.w) / ICON.h)),
  ];
}

/** The walls around both sheets in the scene about privacy. */
export function walls(view, { pc, phone }) {
  const size = view.tall ? Math.min(view.width * 0.94, view.words[4].top - BAR) : Math.min(view.width * 0.46, view.height * 0.82);
  return { size, x: (pc.x + phone.x) / 2 - size / 2, y: (pc.y + phone.y) / 2 - size / 2 };
}
