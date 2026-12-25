export class Cloth {
  constructor({ cols = 8, rows = 6, width = 100, height = 60, pin = 'top', iterations = 4 } = {}) {
    this.cols = cols;
    this.rows = rows;
    this.count = cols * rows;
    this.iterations = iterations;
    this.pos = new Float32Array(this.count * 2);
    this.prev = new Float32Array(this.count * 2);
    this.pinned = new Float32Array(this.count);
    for (let r = 0; r < rows; r += 1) {
      for (let c = 0; c < cols; c += 1) {
        const i = r * cols + c;
        this.pos[i * 2] = (c / (cols - 1) - 0.5) * width;
        this.pos[i * 2 + 1] = (r / (rows - 1) - 0.5) * height;
        this.prev[i * 2] = this.pos[i * 2];
        this.prev[i * 2 + 1] = this.pos[i * 2 + 1];
        const isPin =
          pin === 'top' ? r === 0 : pin === 'corners' ? (r === 0 || r === rows - 1) && (c === 0 || c === cols - 1) : pin === 'edge' ? r === 0 || r === rows - 1 : false;
        this.pinned[i] = isPin ? 1 : 0;
      }
    }
    this.links = [];
    const link = (a, b, k) => {
      const dx = this.pos[a * 2] - this.pos[b * 2];
      const dy = this.pos[a * 2 + 1] - this.pos[b * 2 + 1];
      this.links.push({ a, b, rest: Math.hypot(dx, dy), k });
    };
    for (let r = 0; r < rows; r += 1) {
      for (let c = 0; c < cols; c += 1) {
        const i = r * cols + c;
        if (c < cols - 1) link(i, i + 1, 1);
        if (r < rows - 1) link(i, i + cols, 1);
        if (c < cols - 1 && r < rows - 1) {
          link(i, i + cols + 1, 0.35);
          link(i + 1, i + cols, 0.35);
        }
      }
    }
  }

  step(dt, { gravity = 900, wind = 0, damping = 0.985, windPhase = 0 } = {}) {
    for (let i = 0; i < this.count; i += 1) {
      if (this.pinned[i]) continue;
      const ix = i * 2;
      const vx = (this.pos[ix] - this.prev[ix]) * damping;
      const vy = (this.pos[ix + 1] - this.prev[ix + 1]) * damping;
      this.prev[ix] = this.pos[ix];
      this.prev[ix + 1] = this.pos[ix + 1];
      const flutter = Math.sin(windPhase + this.pos[ix] * 0.05 + this.pos[ix + 1] * 0.031);
      this.pos[ix] += vx + wind * flutter * dt * dt;
      this.pos[ix + 1] += vy + gravity * dt * dt;
    }
    for (let it = 0; it < this.iterations; it += 1) {
      for (const l of this.links) {
        const ax = this.pos[l.a * 2];
        const ay = this.pos[l.a * 2 + 1];
        const bx = this.pos[l.b * 2];
        const by = this.pos[l.b * 2 + 1];
        const dx = bx - ax;
        const dy = by - ay;
        const dist = Math.hypot(dx, dy) || 1e-6;
        const diff = ((dist - l.rest) / dist) * l.k;
        const ox = dx * diff;
        const oy = dy * diff;
        const wa = this.pinned[l.a] ? 0 : 1;
        const wb = this.pinned[l.b] ? 0 : 1;
        const wsum = wa + wb;
        if (!wsum) continue;
        this.pos[l.a * 2] += (ox * wa) / wsum;
        this.pos[l.a * 2 + 1] += (oy * wa) / wsum;
        this.pos[l.b * 2] -= (ox * wb) / wsum;
        this.pos[l.b * 2 + 1] -= (oy * wb) / wsum;
      }
    }
    return this;
  }

  strain() {
    let worst = 0;
    for (const l of this.links) {
      const dx = this.pos[l.b * 2] - this.pos[l.a * 2];
      const dy = this.pos[l.b * 2 + 1] - this.pos[l.a * 2 + 1];
      worst = Math.max(worst, Math.abs(Math.hypot(dx, dy) - l.rest) / (l.rest || 1));
    }
    return worst;
  }

  pointAt(u, v) {
    const c = Math.min(this.cols - 1, Math.max(0, u * (this.cols - 1)));
    const r = Math.min(this.rows - 1, Math.max(0, v * (this.rows - 1)));
    const c0 = Math.floor(c);
    const r0 = Math.floor(r);
    const c1 = Math.min(this.cols - 1, c0 + 1);
    const r1 = Math.min(this.rows - 1, r0 + 1);
    const fx = c - c0;
    const fy = r - r0;
    const at = (ci, ri) => [this.pos[(ri * this.cols + ci) * 2], this.pos[(ri * this.cols + ci) * 2 + 1]];
    const p00 = at(c0, r0);
    const p10 = at(c1, r0);
    const p01 = at(c0, r1);
    const p11 = at(c1, r1);
    return [
      (p00[0] * (1 - fx) + p10[0] * fx) * (1 - fy) + (p01[0] * (1 - fx) + p11[0] * fx) * fy,
      (p00[1] * (1 - fx) + p10[1] * fx) * (1 - fy) + (p01[1] * (1 - fx) + p11[1] * fx) * fy,
    ];
  }

  normals() {
    const out = new Float32Array(this.count * 3);
    for (let r = 0; r < this.rows; r += 1) {
      for (let c = 0; c < this.cols; c += 1) {
        const i = r * this.cols + c;
        const cl = Math.max(0, c - 1);
        const cr = Math.min(this.cols - 1, c + 1);
        const ru = Math.max(0, r - 1);
        const rd = Math.min(this.rows - 1, r + 1);
        const tx = this.pos[(r * this.cols + cr) * 2] - this.pos[(r * this.cols + cl) * 2];
        const ty = this.pos[(r * this.cols + cr) * 2 + 1] - this.pos[(r * this.cols + cl) * 2 + 1];
        const uy = this.pos[(rd * this.cols + c) * 2 + 1] - this.pos[(ru * this.cols + c) * 2 + 1];
        const tiltX = -tx * 0.02;
        const tiltY = -(ty + uy) * 0.012;
        const len = Math.hypot(tiltX, tiltY, 1) || 1;
        out[i * 3] = tiltX / len;
        out[i * 3 + 1] = tiltY / len;
        out[i * 3 + 2] = 1 / len;
      }
    }
    return out;
  }

  sheen(u, v, light = [0.3, -0.6]) {
    const n = this.normals();
    const c = Math.min(this.cols - 1, Math.round(u * (this.cols - 1)));
    const r = Math.min(this.rows - 1, Math.round(v * (this.rows - 1)));
    const i = r * this.cols + c;
    return Math.max(0, n[i * 3] * light[0] + n[i * 3 + 1] * light[1]);
  }
}

export function simulateCloth(cloth, { seconds = 1, fps = 60, ...opts } = {}) {
  const steps = Math.round(seconds * fps);
  for (let i = 0; i < steps; i += 1) cloth.step(1 / fps, { ...opts, windPhase: i * 0.1 });
  return cloth;
}
