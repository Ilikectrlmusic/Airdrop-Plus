// The string tied between the PC and the phone.
//
// It is a real wave simulation: 48 nodes displaced sideways from the line between two
// elements. Slack means disconnected, taut means connected. Packets ride along it, and
// a packet's position is the transfer's actual progress.

const NODES = 48;
const STEP = 1 / 480;
const WAVE = 250; // nodes a wave crosses per second; must stay below 1 / STEP
const DAMPING = 2.4;
const SMOOTHING = 40; // kills jagged high frequencies before the low ones
const MAX_SPEED = 1.5; // packet lengths per second
const reduced = matchMedia('(prefers-reduced-motion: reduce)');

const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

export class Thread {
  /**
   * @param canvas covers the stage
   * @param ends () => [{x, y}, {x, y}] in viewport pixels, PC first
   * @param sag  how far the string hangs when slack, in pixels
   * @param reach how far it can be pulled sideways, in pixels
   * @param curl true for an S-curve (vertical string) instead of a hanging arc
   */
  constructor(canvas, ends, { sag = 70, curl = false, reach = 90 } = {}) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.ends = ends;
    this.sag = sag;
    this.curl = curl;
    this.reach = reach;
    this.z = new Float32Array(NODES + 1);
    this.v = new Float32Array(NODES + 1);
    this.slack = 1;
    this.slackTarget = 1;
    this.slackSpeed = 0;
    this.packets = new Map();
    this.trails = [];
    this.pull = null;
    this.humming = false;
    this.awakeUntil = 0;
    this.time = 0;

    this.readColors();
    matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => { this.readColors(); this.wake(); });
    new ResizeObserver(() => this.resize()).observe(canvas);
    this.resize();
  }

  readColors() {
    const css = getComputedStyle(document.documentElement);
    const read = (name) => css.getPropertyValue(name).trim();
    this.colors = { ink: read('--ink'), idle: read('--ink-3'), sheet: read('--sheet'), pc: read('--to-pc'), phone: read('--to-phone') };
  }

  resize() {
    const { width, height } = this.canvas.getBoundingClientRect();
    const dpr = devicePixelRatio || 1;
    this.width = width;
    this.height = height;
    this.canvas.width = Math.round(width * dpr);
    this.canvas.height = Math.round(height * dpr);
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    this.wake(900);
  }

  // ---- controls ----------------------------------------------------------

  /** Keep drawing for `ms`, e.g. while the elements at the ends are moving. */
  wake(ms = 0) {
    this.awakeUntil = Math.max(this.awakeUntil, performance.now() + ms);
    if (this.frame) return;
    this.last = performance.now();
    this.frame = requestAnimationFrame((t) => this.tick(t));
  }

  setTaut(taut) {
    const target = taut ? 0 : 1;
    if (target === this.slackTarget) return;
    this.slackTarget = target;
    if (taut) this.pluck(0.5, 26);
    this.wake(1200);
  }

  setHum(on) {
    this.humming = on;
    this.wake();
  }

  pluck(at = 0.5, amount = 18) {
    if (reduced.matches) return;
    const peak = clamp(at, 0.04, 0.96) * NODES;
    for (let i = 1; i < NODES; i++) {
      const shape = i < peak ? i / peak : (NODES - i) / (NODES - peak);
      this.z[i] += amount * shape * shape;
    }
    this.wake(400);
  }

  /** Hold the string at a viewport point, like drawing a bow. null lets go. */
  pullTo(point) {
    this.pull = point;
    this.wake(400);
  }

  /** Put a packet on the string. toPhone sets its direction and colour. */
  addPacket(id, { toPhone, image = null, hold = null, onArrive = null }) {
    const packet = { toPhone, image, onArrive, progress: 0, target: hold ?? 1, scale: 0 };
    this.packets.set(id, packet);
    this.wake(400);
    return packet;
  }

  setProgress(id, target) {
    const packet = this.packets.get(id);
    if (!packet) return;
    packet.target = target;
    this.wake(400);
  }

  dropPacket(id) {
    this.packets.delete(id);
    this.wake(400);
  }

  // ---- simulation --------------------------------------------------------

  tick(now) {
    const dt = Math.min(0.05, (now - this.last) / 1000);
    this.last = now;
    this.time += dt;
    this.measure();
    this.moveSlack(dt);
    this.movePackets(dt);
    this.simulate(dt);
    this.draw();

    const busy = now < this.awakeUntil || this.pull || this.humming || this.packets.size || this.trails.length
      || (this.slack > 0.01 && !reduced.matches) || this.energy() > 0.03;
    this.frame = busy ? requestAnimationFrame((t) => this.tick(t)) : 0;
  }

  measure() {
    const box = this.canvas.getBoundingClientRect();
    const [a, b] = this.ends();
    this.origin = { x: box.left, y: box.top };
    this.a = { x: a.x - box.left, y: a.y - box.top };
    const dx = b.x - a.x, dy = b.y - a.y;
    this.length = Math.hypot(dx, dy) || 1;
    this.dir = { x: dx / this.length, y: dy / this.length };
  }

  moveSlack(dt) {
    const pull = (this.slackTarget - this.slack) * 90 - this.slackSpeed * 13;
    this.slackSpeed += pull * dt;
    this.slack += this.slackSpeed * dt;
  }

  movePackets(dt) {
    for (const [id, p] of this.packets) {
      p.scale += (1 - p.scale) * (1 - Math.exp(-dt * 14));
      p.progress += clamp((p.target - p.progress) * 7, -MAX_SPEED, MAX_SPEED) * dt;
      if (p.target < 1 || p.progress < 0.985) continue;
      this.packets.delete(id);
      this.trails.push({ toPhone: p.toPhone, life: 1 });
      this.pluck(p.toPhone ? 0.94 : 0.06, 22);
      p.onArrive?.();
    }
    this.trails = this.trails.map((t) => ({ ...t, life: t.life - dt * 1.8 })).filter((t) => t.life > 0);
  }

  simulate(dt) {
    const { z, v } = this;
    if (reduced.matches) { z.fill(0); return; }
    if (this.pull) return this.holdPull();

    const speed = WAVE * (1 - 0.55 * clamp(this.slack, 0, 1));
    const stiffness = speed * speed;
    if (this.humming) v[NODES - 4] += Math.sin(this.time * 34) * 90;

    for (let steps = Math.max(1, Math.round(dt / STEP)); steps > 0; steps--) {
      for (const p of this.packets.values()) {
        const node = clamp(Math.round(this.at(p) * NODES), 1, NODES - 1);
        v[node] += stiffness * (4 / NODES) * 7 * STEP; // sags about 7px under a packet
      }
      for (let i = 1; i < NODES; i++) {
        const bend = z[i - 1] + z[i + 1] - 2 * z[i];
        const shear = v[i - 1] + v[i + 1] - 2 * v[i];
        v[i] += (stiffness * bend + SMOOTHING * shear - DAMPING * v[i]) * STEP;
      }
      for (let i = 1; i < NODES; i++) z[i] += v[i] * STEP;
    }
  }

  holdPull() {
    const { z, v, dir } = this;
    const px = this.pull.x - this.origin.x - this.a.x;
    const py = this.pull.y - this.origin.y - this.a.y;
    const at = clamp((px * dir.x + py * dir.y) / this.length, 0.06, 0.94) * NODES;
    const raw = -px * dir.y + py * dir.x;
    const offset = Math.sign(raw) * this.reach * (1 - Math.exp(-Math.abs(raw) / this.reach));
    for (let i = 1; i < NODES; i++) {
      const shape = i < at ? i / at : (NODES - i) / (NODES - at);
      z[i] += (offset * shape - this.rest(i / NODES) - z[i]) * 0.3;
      v[i] = 0;
    }
  }

  energy() {
    let peak = 0;
    for (let i = 1; i < NODES; i++) peak = Math.max(peak, Math.abs(this.z[i]), Math.abs(this.v[i]) / 60);
    return peak;
  }

  rest(u) {
    const breath = reduced.matches ? 1 : 1 + 0.07 * Math.sin(this.time * 1.1);
    const shape = this.curl ? Math.sin(u * Math.PI * 2) : 4 * u * (1 - u);
    return this.slack * this.sag * breath * shape;
  }

  at(packet) {
    return packet.toPhone ? packet.progress : 1 - packet.progress;
  }

  point(u) {
    const i = clamp(u * NODES, 0, NODES);
    const lo = Math.floor(i), hi = Math.min(NODES, lo + 1);
    const offset = this.z[lo] + (this.z[hi] - this.z[lo]) * (i - lo) + this.rest(u);
    return {
      x: this.a.x + this.dir.x * u * this.length - this.dir.y * offset,
      y: this.a.y + this.dir.y * u * this.length + this.dir.x * offset,
    };
  }

  // ---- drawing -----------------------------------------------------------

  draw() {
    const { ctx, colors } = this;
    ctx.clearRect(0, 0, this.width, this.height);
    ctx.lineCap = ctx.lineJoin = 'round';

    this.stroke(0, 1, this.slackTarget ? colors.idle : colors.ink, 2, 1);
    for (const t of this.trails) this.stroke(0, 1, t.toPhone ? colors.phone : colors.pc, 3, t.life);
    for (const p of this.packets.values()) {
      const u = this.at(p);
      this.stroke(p.toPhone ? 0 : u, p.toPhone ? u : 1, p.toPhone ? colors.phone : colors.pc, 3, 1);
    }
    for (const u of [0, 1]) this.knot(this.point(u));
    for (const p of this.packets.values()) this.drawPacket(p);
  }

  stroke(from, to, color, width, alpha) {
    if (to - from < 0.002) return;
    const { ctx } = this;
    const count = Math.max(2, Math.ceil((to - from) * NODES));
    ctx.beginPath();
    let prev = this.point(from);
    ctx.moveTo(prev.x, prev.y);
    for (let i = 1; i <= count; i++) {
      const next = this.point(from + ((to - from) * i) / count);
      ctx.quadraticCurveTo(prev.x, prev.y, (prev.x + next.x) / 2, (prev.y + next.y) / 2);
      prev = next;
    }
    ctx.lineTo(prev.x, prev.y);
    ctx.globalAlpha = alpha;
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.stroke();
    ctx.globalAlpha = 1;
  }

  knot({ x, y }) {
    this.ctx.beginPath();
    this.ctx.arc(x, y, 4, 0, Math.PI * 2);
    this.ctx.fillStyle = this.slackTarget ? this.colors.idle : this.colors.ink;
    this.ctx.fill();
  }

  drawPacket(p) {
    const { ctx, colors } = this;
    const u = clamp(this.at(p), 0, 1);
    const here = this.point(u);
    const before = this.point(clamp(u - 0.03, 0, 1)), after = this.point(clamp(u + 0.03, 0, 1));
    const tilt = this.curl ? 0 : Math.atan2(after.y - before.y, after.x - before.x);
    const w = p.image ? 40 : 38, h = p.image ? 40 : 27;

    ctx.save();
    ctx.translate(here.x, here.y);
    ctx.rotate(clamp(tilt, -0.5, 0.5));
    ctx.scale(p.scale, p.scale);
    ctx.beginPath();
    ctx.roundRect(-w / 2, -h / 2, w, h, p.image ? 9 : 5);
    ctx.fillStyle = colors.sheet;
    ctx.fill();
    ctx.strokeStyle = p.toPhone ? colors.phone : colors.pc;
    ctx.lineWidth = 2.5;
    if (p.image) {
      ctx.save();
      ctx.clip();
      const side = Math.min(p.image.width, p.image.height);
      ctx.drawImage(p.image, (p.image.width - side) / 2, (p.image.height - side) / 2, side, side, -w / 2, -h / 2, w, h);
      ctx.restore();
      ctx.stroke();
    } else {
      // An envelope: the flap is all it needs.
      ctx.moveTo(-w / 2 + 2, -h / 2 + 2);
      ctx.lineTo(0, 3);
      ctx.lineTo(w / 2 - 2, -h / 2 + 2);
      ctx.stroke();
    }
    ctx.restore();
  }

  /** Let a mouse passing over the string strum it. */
  strum(target) {
    let side = 0;
    target.addEventListener('pointermove', (e) => {
      if (this.pull || !this.dir || e.pointerType !== 'mouse') return;
      this.measure();
      const px = e.clientX - this.origin.x - this.a.x, py = e.clientY - this.origin.y - this.a.y;
      const u = (px * this.dir.x + py * this.dir.y) / this.length;
      if (u < 0.02 || u > 0.98) { side = 0; return; }
      const gap = -px * this.dir.y + py * this.dir.x - this.rest(u);
      const now = Math.sign(gap);
      if (side && now && now !== side && Math.abs(gap) < 80) {
        this.pluck(u, clamp((e.movementY || now * 6) * 1.4, -20, 20));
      }
      side = now;
    });
  }
}
