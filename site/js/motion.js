// Everything that moves is on a spring, so a new target never makes it jump or lose its speed.

const SLICE = 1 / 240;

export const reduced = matchMedia('(prefers-reduced-motion: reduce)');
export const wait = (ms) => new Promise((resolve) => { setTimeout(resolve, ms); });
export const mix = (a, b, t) => a + (b - a) * t;
export const clamp = (value, low, high) => Math.min(high, Math.max(low, value));

export class Spring {
  constructor(value, stiffness = 120, friction = 15) {
    Object.assign(this, { value, target: value, speed: 0, stiffness, friction });
  }

  /** Moves on by some seconds. Returns whether there is still something to see. */
  step(seconds) {
    if (reduced.matches) this.jump(this.target);
    for (let left = seconds; left > 0; left -= SLICE) {
      const time = Math.min(left, SLICE);
      this.speed += ((this.target - this.value) * this.stiffness - this.speed * this.friction) * time;
      this.value += this.speed * time;
    }
    return Math.abs(this.speed) > 0.01 || Math.abs(this.target - this.value) > 0.001;
  }

  jump(value) {
    Object.assign(this, { value, target: value, speed: 0 });
  }
}

// ---- one loop for the whole page, which sleeps while nothing moves ----------

const parts = new Set();
let running = false;
let last = 0;

/** @param {(seconds: number) => boolean} step draws one frame and tells whether it needs another one */
export function onFrame(step) {
  parts.add(step);
  wake();
}

/** Resolves after so many seconds on screen. By the clock it takes longer while the browser misses frames. */
export const played = (seconds) => new Promise((resolve) => {
  let left = seconds;
  const step = (passed) => {
    left -= passed;
    if (left > 0) return true;
    parts.delete(step);
    resolve();
    return false;
  };
  onFrame(step);
});

export function wake() {
  if (running) return;
  running = true;
  last = performance.now();
  requestAnimationFrame(frame);
}

function frame(now) {
  const seconds = clamp((now - last) / 1000, 0, 0.05);
  last = now;
  const moving = [...parts].map((step) => step(seconds)).some(Boolean);
  if (moving) requestAnimationFrame(frame);
  else running = false;
}
