import { mulberry32, clamp } from '../core/math.js';
import { sdfAt } from '../typography/sdf.js';

export function sampleSdfTargets(sdf, w, h, count, { seed = 19, channels = 1, band = 2.5 } = {}) {
  const rnd = mulberry32(seed);
  const edge = [];
  const fill = [];
  for (let y = 0; y < h; y += 2) {
    for (let x = 0; x < w; x += 2) {
      const v = sdfAt(sdf, w, h, x, y, channels);
      if (v > 0) {
        fill.push([x, y, v]);
        if (Math.abs(v) < band) edge.push([x, y, v]);
      }
    }
  }
  const pool = edge.length > count * 0.4 ? edge : fill;
  const out = [];
  if (!pool.length) return out;
  for (let i = 0; i < count; i += 1) {
    const p = pool[Math.floor(rnd() * pool.length)];
    out.push({ x: p[0] + (rnd() - 0.5) * 2, y: p[1] + (rnd() - 0.5) * 2, weight: clamp(p[2] / band) });
  }
  return out;
}

export function createParticles(count, { seed = 23, spread = 400, origin = [0, 0] } = {}) {
  const rnd = mulberry32(seed);
  const particles = [];
  for (let i = 0; i < count; i += 1) {
    const a = rnd() * Math.PI * 2;
    const r = spread * Math.sqrt(rnd());
    particles.push({
      x: origin[0] + Math.cos(a) * r,
      y: origin[1] + Math.sin(a) * r,
      vx: 0,
      vy: 0,
      tx: origin[0],
      ty: origin[1],
      delay: rnd() * 0.35,
      seed: rnd(),
    });
  }
  return particles;
}

export function assignTargets(particles, targets) {
  if (!targets.length) return particles;
  const used = new Uint8Array(targets.length);
  for (let i = 0; i < particles.length; i += 1) {
    const p = particles[i];
    let best = -1;
    let bestD = Infinity;
    for (let j = 0; j < targets.length; j += 1) {
      if (used[j]) continue;
      const d = (targets[j].x - p.x) ** 2 + (targets[j].y - p.y) ** 2;
      if (d < bestD) {
        bestD = d;
        best = j;
      }
    }
    if (best < 0) {
      const j = i % targets.length;
      p.tx = targets[j].x;
      p.ty = targets[j].y;
    } else {
      used[best] = 1;
      p.tx = targets[best].x;
      p.ty = targets[best].y;
    }
  }
  return particles;
}

export function stepParticles(particles, dt, { stiffness = 26, damping = 4.2, time = 0, burst = 0 } = {}) {
  for (const p of particles) {
    const local = time - p.delay;
    if (local < 0) continue;
    const dx = p.tx - p.x;
    const dy = p.ty - p.y;
    const jitter = burst > 0 ? Math.sin(time * 40 + p.seed * 40) * burst : 0;
    const ax = dx * stiffness - p.vx * damping + jitter;
    const ay = dy * stiffness - p.vy * damping + jitter * 0.6;
    p.vx += ax * dt;
    p.vy += ay * dt;
    p.x += p.vx * dt;
    p.y += p.vy * dt;
  }
  return particles;
}

export function assemblyError(particles) {
  if (!particles.length) return 0;
  let sum = 0;
  for (const p of particles) sum += Math.hypot(p.tx - p.x, p.ty - p.y);
  return sum / particles.length;
}

export function runAssembly(particles, { seconds = 2, fps = 60, ...opts } = {}) {
  const steps = Math.round(seconds * fps);
  for (let i = 0; i < steps; i += 1) stepParticles(particles, 1 / fps, { ...opts, time: i / fps });
  return particles;
}

export function particleGlyphPlan({ sdf, width, height, count = 900, seed = 31, originScale = 1.4 }) {
  const targets = sampleSdfTargets(sdf, width, height, count, { seed });
  const particles = createParticles(targets.length || count, {
    seed,
    spread: Math.max(width, height) * originScale,
    origin: [width / 2, height / 2],
  });
  assignTargets(particles, targets);
  return { particles, targets };
}
