import { downscale2, gaussianBlur2d } from '../core/fft.js';

export function buildPyramid(gray, w, h, levels = 3) {
  const pyr = [{ data: gray, width: w, height: h }];
  for (let i = 1; i < levels; i += 1) {
    const prev = pyr[i - 1];
    const smoothed = gaussianBlur2d(prev.data, prev.width, prev.height, 1.1);
    const d = downscale2(smoothed, prev.width, prev.height);
    if (d.width < 8 || d.height < 8) break;
    pyr.push({ data: d.data, width: d.width, height: d.height });
  }
  return pyr;
}

function sampleBilinear(data, w, h, x, y) {
  const xi = Math.max(0, Math.min(w - 1.001, x));
  const yi = Math.max(0, Math.min(h - 1.001, y));
  const x0 = Math.floor(xi);
  const y0 = Math.floor(yi);
  const x1 = Math.min(w - 1, x0 + 1);
  const y1 = Math.min(h - 1, y0 + 1);
  const fx = xi - x0;
  const fy = yi - y0;
  const a = data[y0 * w + x0];
  const b = data[y0 * w + x1];
  const c = data[y1 * w + x0];
  const d = data[y1 * w + x1];
  return a + (b - a) * fx + (c - a) * fy + (a - b - c + d) * fx * fy;
}

export function lucasKanadeLevel(prev, next, w, h, flow, { win = 7, iterations = 3 } = {}) {
  const n = w * h;
  const ix = new Float32Array(n);
  const iy = new Float32Array(n);
  const it = new Float32Array(n);
  for (let y = 1; y < h - 1; y += 1) {
    for (let x = 1; x < w - 1; x += 1) {
      const i = y * w + x;
      ix[i] = (prev[i + 1] + next[i + 1] - prev[i - 1] - next[i - 1]) * 0.25;
      iy[i] = (prev[i + w] + next[i + w] - prev[i - w] - next[i - w]) * 0.25;
      it[i] = next[i] - prev[i];
    }
  }
  for (let iter = 0; iter < iterations; iter += 1) {
    const u = Float32Array.from(flow.u);
    const v = Float32Array.from(flow.v);
    for (let y = 0; y < h; y += 1) {
      for (let x = 0; x < w; x += 1) {
        let gxx = 0;
        let gxy = 0;
        let gyy = 0;
        let gxt = 0;
        let gyt = 0;
        for (let dy = -win; dy <= win; dy += 1) {
          const yy = y + dy;
          if (yy < 1 || yy >= h - 1) continue;
          for (let dx = -win; dx <= win; dx += 1) {
            const xx = x + dx;
            if (xx < 1 || xx >= w - 1) continue;
            const i = yy * w + xx;
            const wx = ix[i];
            const wy = iy[i];
            const du = u[i];
            const dv = v[i];
            const moved = sampleBilinear(next, w, h, xx + du, yy + dv) - sampleBilinear(next, w, h, xx, yy);
            const wt = it[i] + moved;
            gxx += wx * wx;
            gxy += wx * wy;
            gyy += wy * wy;
            gxt += wx * wt;
            gyt += wy * wt;
          }
        }
        const det = gxx * gyy - gxy * gxy;
        const i = y * w + x;
        if (Math.abs(det) < 1e-6) {
          flow.u[i] *= 0.5;
          flow.v[i] *= 0.5;
          continue;
        }
        const du = (-gyy * gxt + gxy * gyt) / det;
        const dv = (gxy * gxt - gxx * gyt) / det;
        flow.u[i] = Math.max(-w / 3, Math.min(w / 3, u[i] + du));
        flow.v[i] = Math.max(-h / 3, Math.min(h / 3, v[i] + dv));
      }
    }
  }
  return flow;
}

export function pyramidFlow(prevGray, nextGray, w, h, { levels = 3, win = 7, iterations = 2 } = {}) {
  const pPyramid = buildPyramid(prevGray, w, h, levels);
  const nPyramid = buildPyramid(nextGray, w, h, levels);
  let flow = null;
  for (let l = pPyramid.length - 1; l >= 0; l -= 1) {
    const p = pPyramid[l];
    const q = nPyramid[l];
    if (!flow) {
      flow = { u: new Float32Array(p.width * p.height), v: new Float32Array(p.width * p.height) };
    } else {
      const upU = new Float32Array(p.width * p.height);
      const upV = new Float32Array(p.width * p.height);
      const fw = flow.width;
      const fh = flow.height;
      for (let y = 0; y < p.height; y += 1) {
        for (let x = 0; x < p.width; x += 1) {
          upU[y * p.width + x] = sampleBilinear(flow.u, fw, fh, (x + 0.5) * (fw / p.width) - 0.5, (y + 0.5) * (fh / p.height) - 0.5) * 2;
          upV[y * p.width + x] = sampleBilinear(flow.v, fw, fh, (x + 0.5) * (fw / p.width) - 0.5, (y + 0.5) * (fh / p.height) - 0.5) * 2;
        }
      }
      flow = { u: upU, v: upV, width: p.width, height: p.height };
    }
    flow = lucasKanadeLevel(p.data, q.data, p.width, p.height, flow, { win, iterations });
    flow.width = p.width;
    flow.height = p.height;
  }
  return flow;
}

export function flowMagnitude(flow) {
  const out = new Float32Array(flow.u.length);
  for (let i = 0; i < out.length; i += 1) out[i] = Math.hypot(flow.u[i], flow.v[i]);
  return out;
}

export function flowAt(flow, x, y) {
  const fx = Math.max(0, Math.min(flow.width - 1.001, x));
  const fy = Math.max(0, Math.min(flow.height - 1.001, y));
  return [
    sampleBilinear(flow.u, flow.width, flow.height, fx, fy),
    sampleBilinear(flow.v, flow.width, flow.height, fx, fy),
  ];
}

export function trackPoint(flow, point, { damp = 0.85 } = {}) {
  const [u, v] = flowAt(flow, point[0] * flow.width, point[1] * flow.height);
  return [point[0] + (u / flow.width) * damp, point[1] + (v / flow.height) * damp];
}

export function medianFlow(flow, { x0 = 0, y0 = 0, x1 = 1, y1 = 1 } = {}) {
  const ax = Math.max(0, Math.floor(x0 * flow.width));
  const bx = Math.min(flow.width, Math.ceil(x1 * flow.width));
  const ay = Math.max(0, Math.floor(y0 * flow.height));
  const by = Math.min(flow.height, Math.ceil(y1 * flow.height));
  const us = [];
  const vs = [];
  for (let y = ay; y < by; y += 1) {
    for (let x = ax; x < bx; x += 1) {
      us.push(flow.u[y * flow.width + x]);
      vs.push(flow.v[y * flow.width + x]);
    }
  }
  if (!us.length) return [0, 0];
  const mid = (arr) => {
    const s = arr.slice().sort((a, b) => a - b);
    return s[Math.floor(s.length / 2)];
  };
  return [mid(us), mid(vs)];
}
