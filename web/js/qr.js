// Draws a QR matrix whose modules grow in from the side the thread is tied to,
// and are pulled back out through it once the phone connects.

const reduced = matchMedia('(prefers-reduced-motion: reduce)');

export class QrCanvas {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.rows = [];
  }

  show(rows) {
    if (rows.join() === this.rows.join() && this.visible) return;
    this.rows = rows;
    this.visible = true;
    this.run(700, (t, delay) => ease((t - delay * 0.65) / 0.35));
  }

  hide() {
    if (!this.visible) return;
    this.visible = false;
    this.run(520, (t, delay) => 1 - ease((t - delay * 0.6) / 0.4));
  }

  run(duration, scaleAt) {
    cancelAnimationFrame(this.frame);
    const start = performance.now();
    const step = (now) => {
      const t = reduced.matches ? 1 : Math.min(1, (now - start) / duration);
      this.draw((delay) => scaleAt(t, delay));
      if (t < 1) this.frame = requestAnimationFrame(step);
    };
    this.frame = requestAnimationFrame(step);
  }

  draw(scaleOf) {
    const { ctx, canvas, rows } = this;
    const n = rows.length;
    if (!n) return;
    // Whole device pixels per module, or cameras see grey seams between them.
    const cell = Math.max(1, Math.floor((canvas.clientWidth * (devicePixelRatio || 1)) / n));
    if (canvas.width !== cell * n) canvas.width = canvas.height = cell * n;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = '#12161b';
    for (let y = 0; y < n; y++) {
      for (let x = 0; x < n; x++) {
        if (rows[y][x] !== '1') continue;
        const size = cell * scaleOf(Math.hypot(x, y - n / 2) / (n * 1.12));
        if (size > 0) ctx.fillRect(x * cell + (cell - size) / 2, y * cell + (cell - size) / 2, size, size);
      }
    }
  }
}

function ease(t) {
  const c = Math.min(1, Math.max(0, t));
  return 1 - (1 - c) ** 3;
}
