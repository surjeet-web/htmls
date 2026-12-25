export function foldStrip(length, { segments = 6, hinges = [], t = 1 } = {}) {
  const seg = length / segments;
  const points = [[0, 0]];
  let angle = 0;
  let x = 0;
  let y = 0;
  const angles = [];
  for (let i = 0; i < segments; i += 1) {
    const hinge = hinges.find((h) => h.index === i);
    if (hinge) angle += hinge.angle * t;
    angles.push(angle);
    x += Math.cos(angle) * seg;
    y += Math.sin(angle) * seg;
    points.push([x, y]);
  }
  const extent = {
    width: Math.max(...points.map((p) => p[0])) - Math.min(...points.map((p) => p[0])),
    height: Math.max(...points.map((p) => p[1])) - Math.min(...points.map((p) => p[1])),
  };
  return { points, angles, extent };
}

export class FoldGrid {
  constructor({ cols = 6, rows = 4, width = 120, height = 80 } = {}) {
    this.cols = cols;
    this.rows = rows;
    this.width = width;
    this.height = height;
    this.hinges = new Map();
  }

  setHinge(row, angle) {
    this.hinges.set(row, angle);
    return this;
  }

  layout(t = 1) {
    const cellW = this.width / this.cols;
    const cellH = this.height / this.rows;
    const verts = [];
    const faces = [];
    for (let r = 0; r <= this.rows; r += 1) {
      let offsetY = 0;
      let offsetZ = 0;
      let accumulated = 0;
      for (let hr = 0; hr < r; hr += 1) {
        const a = (this.hinges.get(hr) ?? 0) * t;
        accumulated += a;
        offsetY += Math.cos(accumulated) * cellH;
        offsetZ += Math.sin(accumulated) * cellH;
      }
      for (let c = 0; c <= this.cols; c += 1) {
        verts.push([c * cellW, offsetY, offsetZ, accumulated]);
      }
    }
    const stride = this.cols + 1;
    for (let r = 0; r < this.rows; r += 1) {
      for (let c = 0; c < this.cols; c += 1) {
        const a = r * stride + c;
        faces.push([a, a + 1, a + stride + 1, a + stride]);
      }
    }
    return { verts, faces };
  }

  normal(cellIndex) {
    const { verts, faces } = this.layout(1);
    const f = faces[cellIndex % faces.length];
    const [p0, p1, p2] = [verts[f[0]], verts[f[1]], verts[f[2]]];
    const e1 = [p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]];
    const e2 = [p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]];
    const n = [e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0]];
    const len = Math.hypot(n[0], n[1], n[2]) || 1;
    return [n[0] / len, n[1] / len, n[2] / len];
  }
}

export function contactShadow(points, { light = [-0.4, -0.9], length = 26, samples = 3 } = {}) {
  const shadow = [];
  for (const p of points) {
    for (let i = 0; i < samples; i += 1) {
      const f = (i + 1) / samples;
      shadow.push([p[0] + light[0] * length * f, p[1] + light[1] * length * f, 1 - f]);
    }
  }
  return shadow;
}

export function paperFoldSequence({ folds = [30, -45, 20], duration = 1.2 } = {}) {
  const per = duration / Math.max(1, folds.length);
  return folds.map((angle, i) => ({ at: i * per, duration: per, angle }));
}

export function thinShellDepth(verts, { thickness = 2 } = {}) {
  return verts.map((v) => {
    const z = v[2];
    return [v[0], v[1] + Math.abs(z) * 0.05, z + thickness];
  });
}
