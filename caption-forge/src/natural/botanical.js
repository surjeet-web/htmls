import { mulberry32, clamp } from '../core/math.js';

export function growTree({
  seed = 3,
  depth = 5,
  length = 60,
  spread = 0.42,
  decay = 0.72,
  petals = 0,
  trunkWidth = 4,
} = {}) {
  const rnd = mulberry32(seed);
  const branches = [];
  const tips = [];
  const petalsOut = [];
  const walk = (x, y, angle, len, level) => {
    const x2 = x + Math.cos(angle) * len;
    const y2 = y + Math.sin(angle) * len;
    branches.push({ x0: x, y0: y, x1: x2, y1: y2, width: trunkWidth * Math.pow(decay, depth - level), depth: level, start: (depth - level) * 0.16, duration: 0.34 });
    if (level <= 0) {
      tips.push([x2, y2]);
      for (let p = 0; p < petals; p += 1) {
        petalsOut.push({
          x: x2 + (rnd() - 0.5) * len * 0.6,
          y: y2 + (rnd() - 0.5) * len * 0.6,
          angle: rnd() * Math.PI * 2,
          scale: 0.6 + rnd() * 0.6,
          phase: rnd(),
          hue: 0.86 + rnd() * 0.1,
        });
      }
      return;
    }
    const branchesNow = level > depth - 2 ? 2 : rnd() > 0.22 ? 2 : 1;
    for (let b = 0; b < branchesNow; b += 1) {
      const dir = branchesNow === 1 ? 0 : b === 0 ? -1 : 1;
      walk(x2, y2, angle + dir * spread * (0.7 + rnd() * 0.6), len * decay * (0.9 + rnd() * 0.2), level - 1);
    }
  };
  walk(0, 0, -Math.PI / 2, length, depth);
  return { branches, tips, petals: petalsOut };
}

export function glyphPlant(sdf, w, h, { seed = 11, count = 40, minDistance = 6 } = {}) {
  const rnd = mulberry32(seed);
  const anchors = [];
  for (let attempt = 0; attempt < count * 40 && anchors.length < count; attempt += 1) {
    const x = Math.floor(rnd() * w);
    const y = Math.floor(rnd() * h);
    if (sdf[y * w + x] < 2) continue;
    if (anchors.some((a) => Math.hypot(a[0] - x, a[1] - y) < minDistance)) continue;
    anchors.push([x, y, rnd()]);
  }
  return anchors;
}

export function scatterPetals(anchors, { seed = 5, petalsPerAnchor = 5, radius = 10 } = {}) {
  const rnd = mulberry32(seed);
  const petals = [];
  for (const a of anchors) {
    for (let i = 0; i < petalsPerAnchor; i += 1) {
      const angle = rnd() * Math.PI * 2;
      const dist = rnd() * radius;
      petals.push({
        x: a[0] + Math.cos(angle) * dist,
        y: a[1] + Math.sin(angle) * dist,
        angle: angle + (rnd() - 0.5),
        scale: 0.4 + rnd() * 0.7,
        phase: rnd(),
        growth: 0,
      });
    }
  }
  return petals;
}

export function growthAt(petal, t, { delay = 0.4, duration = 0.7 } = {}) {
  const local = clamp((t - petal.phase * delay) / duration);
  const e = 1 - Math.pow(1 - local, 3);
  return { ...petal, growth: e, scale: petal.scale * e };
}

export function bloomSchedule(count, { stagger = 0.045, start = 0 } = {}) {
  return Array.from({ length: count }, (_, i) => ({ index: i, at: start + i * stagger }));
}

export function branchProgress(branch, t) {
  const local = clamp((t - branch.start) / branch.duration);
  return 1 - Math.pow(1 - local, 2.2);
}

export function leafShape(scale = 1) {
  const pts = [];
  for (let i = 0; i <= 12; i += 1) {
    const u = i / 12;
    const width = Math.sin(u * Math.PI) * 0.42;
    pts.push([u * scale, width * scale]);
  }
  for (let i = 12; i >= 0; i -= 1) {
    const u = i / 12;
    const width = Math.sin(u * Math.PI) * 0.42;
    pts.push([u * scale, -width * scale]);
  }
  return pts;
}
