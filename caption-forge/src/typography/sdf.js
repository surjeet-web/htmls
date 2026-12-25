const INF = 1e20;

export function edt1d(f, n, out, v, z) {
  v[0] = 0;
  z[0] = -INF;
  z[1] = INF;
  let k = 0;
  for (let q = 1; q < n; q += 1) {
    let s = (f[q] + q * q - (f[v[k]] + v[k] * v[k])) / (2 * q - 2 * v[k]);
    while (s <= z[k]) {
      k -= 1;
      s = (f[q] + q * q - (f[v[k]] + v[k] * v[k])) / (2 * q - 2 * v[k]);
    }
    k += 1;
    v[k] = q;
    z[k] = s;
    z[k + 1] = INF;
  }
  k = 0;
  for (let q = 0; q < n; q += 1) {
    while (z[k + 1] < q) k += 1;
    const dq = q - v[k];
    out[q] = dq * dq + f[v[k]];
  }
  return out;
}

export function edt2d(squared, w, h) {
  const n = Math.max(w, h);
  const f = new Float64Array(n);
  const d = new Float64Array(n);
  const v = new Int32Array(n);
  const z = new Float64Array(n + 1);
  const grid = new Float64Array(w * h);
  for (let i = 0; i < grid.length; i += 1) grid[i] = squared[i];
  for (let x = 0; x < w; x += 1) {
    for (let y = 0; y < h; y += 1) f[y] = grid[y * w + x];
    edt1d(f, h, d, v, z);
    for (let y = 0; y < h; y += 1) grid[y * w + x] = d[y];
  }
  for (let y = 0; y < h; y += 1) {
    for (let x = 0; x < w; x += 1) f[x] = grid[y * w + x];
    edt1d(f, w, d, v, z);
    for (let x = 0; x < w; x += 1) grid[y * w + x] = d[x];
  }
  return grid;
}

export function distanceTransform(mask, w, h, { inside = true } = {}) {
  const sq = new Float64Array(w * h);
  const seed = inside ? 0 : 1;
  for (let i = 0; i < sq.length; i += 1) sq[i] = mask[i] === seed ? 0 : INF;
  return Float32Array.from(edt2d(sq, w, h), Math.sqrt);
}

export function signedDistanceField(mask, w, h) {
  const inward = distanceTransform(mask, w, h, { inside: true });
  const outward = distanceTransform(mask, w, h, { inside: false });
  const out = new Float32Array(w * h);
  for (let i = 0; i < out.length; i += 1) {
    out[i] = mask[i] ? Math.max(0, inward[i] - 0.5) : -Math.max(0, outward[i] - 0.5);
  }
  return out;
}

function edgeNormals(mask, w, h) {
  const nx = new Float32Array(w * h);
  const ny = new Float32Array(w * h);
  for (let y = 0; y < h; y += 1) {
    for (let x = 0; x < w; x += 1) {
      const i = y * w + x;
      const l = mask[y * w + Math.max(0, x - 1)];
      const r = mask[y * w + Math.min(w - 1, x + 1)];
      const u = mask[Math.max(0, y - 1) * w + x];
      const d = mask[Math.min(h - 1, y + 1) * w + x];
      nx[i] = (l ? 1 : 0) - (r ? 1 : 0);
      ny[i] = (u ? 1 : 0) - (d ? 1 : 0);
    }
  }
  return { nx, ny };
}

function isBoundary(mask, w, h, x, y) {
  const c = mask[y * w + x];
  if (x === 0 || y === 0 || x === w - 1 || y === h - 1) return true;
  return (
    mask[y * w + x - 1] !== c ||
    mask[y * w + x + 1] !== c ||
    mask[(y - 1) * w + x] !== c ||
    mask[(y + 1) * w + x] !== c
  );
}

export function multiChannelDistanceField(mask, w, h) {
  const groupMask = [new Uint8Array(w * h), new Uint8Array(w * h), new Uint8Array(w * h)];
  const counts = [0, 0, 0];
  const { nx, ny } = edgeNormals(mask, w, h);
  for (let y = 0; y < h; y += 1) {
    for (let x = 0; x < w; x += 1) {
      if (!isBoundary(mask, w, h, x, y)) continue;
      const i = y * w + x;
      const angle = Math.atan2(ny[i], nx[i]) + Math.PI;
      const bucket = Math.floor((angle / (Math.PI * 2)) * 3) % 3;
      groupMask[bucket][i] = 1;
      counts[bucket] += 1;
    }
  }
  const channels = groupMask.map((g, c) => (counts[c] > 1 ? distanceTransform(g, w, h, { inside: false }) : null));
  const full = signedDistanceField(mask, w, h);
  const out = new Float32Array(w * h * 3);
  for (let i = 0; i < w * h; i += 1) {
    const sign = full[i] >= 0 ? 1 : -1;
    for (let c = 0; c < 3; c += 1) {
      out[i * 3 + c] = sign * (channels[c] ? channels[c][i] : Math.abs(full[i]));
    }
  }
  return out;
}

export function encodeSDF(sdf, w, h, { spread = 8, channels = 1 } = {}) {
  const bytes = new Uint8Array(w * h * (channels === 3 ? 4 : 1));
  const scale = 127.5 / spread;
  for (let i = 0; i < w * h; i += 1) {
    if (channels === 3) {
      for (let c = 0; c < 3; c += 1) {
        bytes[i * 4 + c] = Math.max(0, Math.min(255, Math.round(127.5 + sdf[i * 3 + c] * scale)));
      }
      bytes[i * 4 + 3] = 255;
    } else {
      bytes[i] = Math.max(0, Math.min(255, Math.round(127.5 + sdf[i] * scale)));
    }
  }
  return bytes;
}

export function sdfAt(sdf, w, h, x, y, channels = 1) {
  const xi = Math.max(0, Math.min(w - 1, x));
  const yi = Math.max(0, Math.min(h - 1, y));
  const x0 = Math.floor(xi);
  const y0 = Math.floor(yi);
  const x1 = Math.min(w - 1, x0 + 1);
  const y1 = Math.min(h - 1, y0 + 1);
  const fx = xi - x0;
  const fy = yi - y0;
  const at = (px, py, c) => sdf[(py * w + px) * channels + c];
  const sampleChannel = (c) => {
    const a = at(x0, y0, c) + (at(x1, y0, c) - at(x0, y0, c)) * fx;
    const b = at(x0, y1, c) + (at(x1, y1, c) - at(x0, y1, c)) * fx;
    return a + (b - a) * fy;
  };
  if (channels === 1) return sampleChannel(0);
  const r = sampleChannel(0);
  const g = sampleChannel(1);
  const b = sampleChannel(2);
  return Math.max(Math.min(r, g), Math.min(Math.max(r, g), b));
}

export function sdfGradient(sdf, w, h, x, y, channels = 1) {
  const eps = 0.75;
  const dx = sdfAt(sdf, w, h, x + eps, y, channels) - sdfAt(sdf, w, h, x - eps, y, channels);
  const dy = sdfAt(sdf, w, h, x, y + eps, channels) - sdfAt(sdf, w, h, x, y - eps, channels);
  const len = Math.hypot(dx, dy) || 1;
  return [dx / len, dy / len];
}

export function raycastSDF(sdf, w, h, origin, dir, { steps = 64, maxDist = 512, channels = 1, depth = 8 } = {}) {
  const pxPerUnit = Math.min(w, h) / 2;
  let t = 0;
  for (let i = 0; i < steps; i += 1) {
    const x = origin[0] + dir[0] * t;
    const y = origin[1] + dir[1] * t;
    if (x < 0 || y < 0 || x >= w - 1 || y >= h - 1) break;
    const glyph = -sdfAt(sdf, w, h, x, y, channels) / pxPerUnit;
    const extrude = Math.abs((origin[2] ?? 0) + dir[2] * t) - depth;
    const d = Math.max(glyph, extrude);
    if (d < 1e-3) {
      const [gx, gy] = sdfGradient(sdf, w, h, x, y, channels);
      const nz = (origin[2] ?? 0) + dir[2] * t > 0 ? 1 : -1;
      const n = Math.hypot(gx, gy, nz) || 1;
      return { hit: true, t, point: [x, y, (origin[2] ?? 0) + dir[2] * t], normal: [-gx / n, -gy / n, nz / n], steps: i };
    }
    t += Math.max(0.35, Math.abs(d) * pxPerUnit * 0.8);
    if (t > maxDist) break;
  }
  return { hit: false, t, steps };
}

export function outlinePoints(sdf, w, h, { channels = 1, epsilon = 0.5 } = {}) {
  const pts = [];
  for (let y = 1; y < h - 1; y += 1) {
    for (let x = 1; x < w - 1; x += 1) {
      const v = sdfAt(sdf, w, h, x, y, channels);
      if (Math.abs(v) > epsilon) continue;
      pts.push([x, y, v]);
    }
  }
  return pts;
}

export function distanceFieldBounds(sdf, w, h, channels = 1, threshold = 0) {
  let minX = w;
  let minY = h;
  let maxX = 0;
  let maxY = 0;
  for (let y = 0; y < h; y += 1) {
    for (let x = 0; x < w; x += 1) {
      if (sdf[(y * w + x) * channels] <= threshold) continue;
      if (x < minX) minX = x;
      if (y < minY) minY = y;
      if (x > maxX) maxX = x;
      if (y > maxY) maxY = y;
    }
  }
  return { minX, minY, maxX, maxY };
}
