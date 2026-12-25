export class LiquidField {
  constructor({ resolution = 1 } = {}) {
    this.blobs = [];
    this.resolution = resolution;
  }

  add(x, y, radius, weight = 1) {
    this.blobs.push({ x, y, radius, weight });
    return this;
  }

  move(index, x, y, radius) {
    const b = this.blobs[index];
    if (!b) return this;
    b.x = x;
    b.y = y;
    if (radius !== undefined) b.radius = radius;
    return this;
  }

  at(x, y) {
    let sum = 0;
    for (const b of this.blobs) {
      const d2 = (x - b.x) ** 2 + (y - b.y) ** 2;
      sum += (b.weight * b.radius * b.radius) / (d2 + 1e-4);
    }
    return sum;
  }

  clear() {
    this.blobs.length = 0;
    return this;
  }

  contour({ threshold = 1, step = 2, bounds } = {}) {
    let minX = bounds?.x0 ?? Infinity;
    let minY = bounds?.y0 ?? Infinity;
    let maxX = bounds?.x1 ?? -Infinity;
    let maxY = bounds?.y1 ?? -Infinity;
    if (!bounds) {
      for (const b of this.blobs) {
        minX = Math.min(minX, b.x - b.radius * 2);
        minY = Math.min(minY, b.y - b.radius * 2);
        maxX = Math.max(maxX, b.x + b.radius * 2);
        maxY = Math.max(maxY, b.y + b.radius * 2);
      }
    }
    if (!Number.isFinite(minX)) return { segments: [], loops: [] };
    const cols = Math.max(2, Math.ceil((maxX - minX) / step) + 1);
    const rows = Math.max(2, Math.ceil((maxY - minY) / step) + 1);
    const grid = new Float32Array(cols * rows);
    for (let r = 0; r < rows; r += 1) {
      for (let c = 0; c < cols; c += 1) {
        grid[r * cols + c] = this.at(minX + c * step, minY + r * step) - threshold;
      }
    }
    const segments = [];
    for (let r = 0; r < rows - 1; r += 1) {
      for (let c = 0; c < cols - 1; c += 1) {
        const x0 = minX + c * step;
        const y0 = minY + r * step;
        const v0 = grid[r * cols + c];
        const v1 = grid[r * cols + c + 1];
        const v2 = grid[(r + 1) * cols + c + 1];
        const v3 = grid[(r + 1) * cols + c];
        const idx = (v0 > 0 ? 8 : 0) | (v1 > 0 ? 4 : 0) | (v2 > 0 ? 2 : 0) | (v3 > 0 ? 1 : 0);
        if (idx === 0 || idx === 15) continue;
        const top = () => [x0 + (step * v0) / (v0 - v1), y0];
        const right = () => [x0 + step, y0 + (step * v1) / (v1 - v2)];
        const bottom = () => [x0 + (step * v3) / (v3 - v2), y0 + step];
        const left = () => [x0, y0 + (step * v0) / (v0 - v3)];
        const table = {
          1: [left, bottom], 2: [bottom, right], 3: [left, right], 4: [top, right],
          5: [left, top, bottom, right], 6: [top, bottom], 7: [left, top], 8: [top, left],
          9: [top, bottom], 10: [top, right, bottom, left], 11: [top, right], 12: [left, right],
          13: [bottom, right], 14: [left, bottom], 15: [],
        };
        const pairs = table[idx] ?? [];
        for (let i = 0; i < pairs.length; i += 2) segments.push([pairs[i](), pairs[i + 1]()]);
      }
    }
    return { segments, loops: chainSegments(segments) };
  }

  area({ threshold = 1, step = 2 } = {}) {
    let inside = 0;
    let total = 0;
    const { bounds } = this;
    void bounds;
    for (const b of this.blobs) {
      const r = b.radius * Math.sqrt(b.weight / threshold);
      inside += Math.PI * r * r;
    }
    total = inside / (step * step) * (step * step);
    return total;
  }
}

export function chainSegments(segments, epsilon = 1) {
  const loops = [];
  const used = new Array(segments.length).fill(false);
  const near = (a, b) => Math.abs(a[0] - b[0]) < epsilon && Math.abs(a[1] - b[1]) < epsilon;
  for (let i = 0; i < segments.length; i += 1) {
    if (used[i]) continue;
    used[i] = true;
    const loop = [segments[i][0], segments[i][1]];
    let advanced = true;
    while (advanced) {
      advanced = false;
      for (let j = 0; j < segments.length; j += 1) {
        if (used[j]) continue;
        const [a, b] = segments[j];
        const tail = loop[loop.length - 1];
        if (near(tail, a)) {
          loop.push(b);
          used[j] = true;
          advanced = true;
        } else if (near(tail, b)) {
          loop.push(a);
          used[j] = true;
          advanced = true;
        }
      }
    }
    if (loop.length > 2) loops.push(loop);
  }
  return loops;
}

export function morphLiquid(field, { from, to, t }) {
  const n = Math.min(from.length, to.length);
  for (let i = 0; i < n; i += 1) {
    const a = from[i];
    const b = to[i];
    field.blobs[i] = {
      x: a[0] + (b[0] - a[0]) * t,
      y: a[1] + (b[1] - a[1]) * t,
      radius: a[2] + (b[2] - a[2]) * t,
      weight: 1,
    };
  }
  return field;
}

export function glyphBlobTargets(points, { spacing = 14 } = {}) {
  const blobs = [];
  for (const p of points) {
    const tooClose = blobs.some((b) => Math.hypot(b[0] - p[0], b[1] - p[1]) < spacing);
    if (!tooClose) blobs.push([p[0], p[1], spacing * 0.85]);
  }
  return blobs;
}
