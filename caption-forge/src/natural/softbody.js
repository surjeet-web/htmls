export class SoftBody {
  constructor({ points, stiffness = 900, damping = 6, pressure = 0.35, mass = 1 } = {}) {
    this.rest = Float32Array.from(points);
    this.x = Float32Array.from(points);
    this.v = new Float32Array(points.length);
    this.stiffness = stiffness;
    this.damping = damping;
    this.pressure = pressure;
    this.mass = mass;
    this.restArea = Math.abs(polygonArea(this.rest));
    this.area = this.restArea;
  }

  get count() {
    return this.x.length / 2;
  }

  centroid(pts = this.x) {
    let cx = 0;
    let cy = 0;
    for (let i = 0; i < pts.length; i += 2) {
      cx += pts[i];
      cy += pts[i + 1];
    }
    return [cx / this.count, cy / this.count];
  }

  step(dt, target = null) {
    const n = this.count;
    const [cx, cy] = this.centroid(this.x);
    const [rx, ry] = this.centroid(this.rest);
    let sin = 0;
    let cos = 0;
    for (let i = 0; i < n; i += 1) {
      const px = this.x[i * 2] - cx;
      const py = this.x[i * 2 + 1] - cy;
      const qx = this.rest[i * 2] - rx;
      const qy = this.rest[i * 2 + 1] - ry;
      cos += px * qx + py * qy;
      sin += px * qy - py * qx;
    }
    const angle = Math.atan2(sin, cos);
    const ca = Math.cos(angle);
    const sa = Math.sin(angle);
    const goal = new Float32Array(n * 2);
    for (let i = 0; i < n; i += 1) {
      const qx = this.rest[i * 2] - rx;
      const qy = this.rest[i * 2 + 1] - ry;
      goal[i * 2] = cx + qx * ca - qy * sa + (target ? target[0] - cx : 0) * 0;
      goal[i * 2 + 1] = cy + qx * sa + qy * ca;
    }
    const area = Math.abs(polygonArea(this.x));
    const pressureScale = this.restArea > 0 ? Math.sqrt(this.restArea / Math.max(1e-4, area)) : 1;
    for (let i = 0; i < n; i += 1) {
      const toGoalX = goal[i * 2] - this.x[i * 2];
      const toGoalY = goal[i * 2 + 1] - this.x[i * 2 + 1];
      const px = cx + (this.x[i * 2] - cx) * (1 + (pressureScale - 1) * this.pressure);
      const py = cy + (this.x[i * 2 + 1] - cy) * (1 + (pressureScale - 1) * this.pressure);
      const ax = (toGoalX * this.stiffness) / this.mass - this.v[i * 2] * this.damping;
      const ay = (toGoalY * this.stiffness) / this.mass - this.v[i * 2 + 1] * this.damping;
      this.v[i * 2] += ax * dt;
      this.v[i * 2 + 1] += ay * dt;
      this.x[i * 2] = px + this.v[i * 2] * dt;
      this.x[i * 2 + 1] = py + this.v[i * 2 + 1] * dt;
    }
    this.area = Math.abs(polygonArea(this.x));
    return this;
  }

  deform(point, { scale = 1 } = {}) {
    const [cx, cy] = this.centroid(this.x);
    const [rx, ry] = this.centroid(this.rest);
    const dx = point[0] - rx;
    const dy = point[1] - ry;
    let sin = 0;
    let cos = 0;
    const n = this.count;
    for (let i = 0; i < n; i += 1) {
      const px = this.x[i * 2] - cx;
      const py = this.x[i * 2 + 1] - cy;
      const qx = this.rest[i * 2] - rx;
      const qy = this.rest[i * 2 + 1] - ry;
      cos += px * qx + py * qy;
      sin += px * qy - py * qx;
    }
    const a = Math.atan2(sin, cos);
    const ca = Math.cos(a);
    const sa = Math.sin(a);
    return [cx + (dx * ca - dy * sa) * scale, cy + (dx * sa + dy * ca) * scale];
  }

  get error() {
    let worst = 0;
    for (let i = 0; i < this.count; i += 1) {
      const d = Math.hypot(this.x[i * 2] - this.rest[i * 2], this.x[i * 2 + 1] - this.rest[i * 2 + 1]);
      worst = Math.max(worst, d);
    }
    return worst;
  }
}

export function polygonArea(points) {
  let area = 0;
  const n = points.length / 2;
  for (let i = 0; i < n; i += 1) {
    const x0 = points[i * 2];
    const y0 = points[i * 2 + 1];
    const x1 = points[((i + 1) % n) * 2];
    const y1 = points[((i + 1) % n) * 2 + 1];
    area += x0 * y1 - x1 * y0;
  }
  return area / 2;
}

export function boxPoints(width, height, { corner = 6 } = {}) {
  const pts = [];
  const w = width / 2;
  const h = height / 2;
  for (let i = 0; i < corner; i += 1) {
    const a = (i / corner) * Math.PI * 2;
    pts.push(Math.cos(a) * w, Math.sin(a) * h);
  }
  return pts;
}

export class JellyGlyph {
  constructor({ width = 100, height = 60, segments = 12 } = {}) {
    this.body = new SoftBody({ points: boxPoints(width, height, { corner: segments }) });
    this.squash = { x: 1, y: 1 };
  }

  impulse(sx, sy) {
    this.squash.x = sx;
    this.squash.y = sy;
    return this;
  }

  step(dt) {
    return this.body.step(dt);
  }

  transform(point) {
    return [point[0] * this.body.x[0] / this.body.rest[0], point[1] * this.body.x[1] / this.body.rest[1]];
  }
}
