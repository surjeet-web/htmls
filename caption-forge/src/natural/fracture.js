import { mulberry32, clamp } from '../core/math.js';

export function voronoiCells(sites, w, h) {
  const labels = new Int32Array(w * h).fill(-1);
  const cells = sites.map((s) => ({ site: s, area: 0, sx: 0, sy: 0, centroid: [0, 0], bbox: [w, h, 0, 0] }));
  for (let y = 0; y < h; y += 1) {
    for (let x = 0; x < w; x += 1) {
      let best = Infinity;
      let bi = 0;
      for (let i = 0; i < sites.length; i += 1) {
        const d = (x - sites[i][0]) ** 2 + (y - sites[i][1]) ** 2;
        if (d < best) {
          best = d;
          bi = i;
        }
      }
      labels[y * w + x] = bi;
      const c = cells[bi];
      c.area += 1;
      c.sx += x;
      c.sy += y;
      if (x < c.bbox[0]) c.bbox[0] = x;
      if (y < c.bbox[1]) c.bbox[1] = y;
      if (x > c.bbox[2]) c.bbox[2] = x;
      if (y > c.bbox[3]) c.bbox[3] = y;
    }
  }
  for (const c of cells) {
    if (c.area) c.centroid = [c.sx / c.area, c.sy / c.area];
    c.site = c.centroid.map((v) => v);
  }
  return { labels, cells };
}

export function lloydRelax(sites, w, h, iterations = 2) {
  let current = sites.map((s) => [...s]);
  for (let i = 0; i < iterations; i += 1) {
    const { cells } = voronoiCells(current, w, h);
    current = cells.map((c, idx) => (c.area ? c.centroid : current[idx]));
  }
  return current;
}

export function fractureFromSdf(sdf, w, h, { count = 12, seed = 7, relax = 2 } = {}) {
  const rnd = mulberry32(seed);
  const inside = [];
  for (let y = 0; y < h; y += 4) {
    for (let x = 0; x < w; x += 4) {
      if (sdf[y * w + x] > 1) inside.push([x, y]);
    }
  }
  if (!inside.length) return { sites: [], pieces: [], labels: new Int32Array(w * h).fill(-1) };
  const sites = [];
  for (let i = 0; i < count; i += 1) {
    const p = inside[Math.floor(rnd() * inside.length)];
    sites.push([p[0], p[1]]);
  }
  const relaxed = lloydRelax(sites, w, h, relax);
  const { labels, cells } = voronoiCells(relaxed, w, h);
  const pieces = cells
    .map((c, i) => ({ index: i, area: c.area, centroid: c.centroid, bbox: c.bbox }))
    .filter((p) => p.area > 2);
  return { sites: relaxed, pieces, labels };
}

export function rigidImpulse(pieces, { origin, strength = 1, spin = 0.6, upBias = 0.25 } = {}) {
  return pieces.map((p) => {
    const dx = p.centroid[0] - origin[0];
    const dy = p.centroid[1] - origin[1];
    const dist = Math.hypot(dx, dy) || 1;
    const falloff = 1 / (1 + dist * 0.05);
    return {
      index: p.index,
      vx: (dx / dist) * strength * falloff,
      vy: (dy / dist - upBias) * strength * falloff,
      omega: (dx / dist) * spin,
      delay: clamp(dist / 200) * 0.12,
    };
  });
}

export function stepPieces(pieces, velocities, t, { gravity = 900, damping = 0.9 } = {}) {
  return pieces.map((p, i) => {
    const v = velocities[i] ?? { vx: 0, vy: 0, omega: 0, delay: 0 };
    const local = Math.max(0, t - v.delay);
    return {
      x: p.centroid[0] + v.vx * local * 120,
      y: p.centroid[1] + v.vy * local * 120 + 0.5 * gravity * local * local * 0.5,
      angle: v.omega * local * 3,
      alpha: Math.pow(damping, local * 20),
    };
  });
}

export function reconstructionCurve(t, { stagger = 0.35 } = {}) {
  const u = clamp((t - stagger) / Math.max(1e-4, 1 - stagger));
  return 1 - u * u * (3 - 2 * u);
}

export function fractureFaces(labels, w, h, pieceIndex) {
  const edges = [];
  for (let y = 0; y < h - 1; y += 1) {
    for (let x = 0; x < w - 1; x += 1) {
      const v = labels[y * w + x];
      if (v !== pieceIndex) continue;
      if (labels[y * w + x + 1] !== pieceIndex) edges.push([[x, y], [x, y + 1]]);
      if (labels[(y + 1) * w + x] !== pieceIndex) edges.push([[x, y], [x + 1, y]]);
    }
  }
  return edges;
}
