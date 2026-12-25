export const TAU = Math.PI * 2;
export const DEG = Math.PI / 180;
export const clamp = (v, a = 0, b = 1) => (v < a ? a : v > b ? b : v);
export const lerp = (a, b, t) => a + (b - a) * t;
export const smoothstep = (e0, e1, v) => {
  const t = clamp((v - e0) / (e1 - e0 || 1e-9));
  return t * t * (3 - 2 * t);
};
export const smootherstep = (e0, e1, v) => {
  const t = clamp((v - e0) / (e1 - e0 || 1e-9));
  return t * t * t * (t * (t * 6 - 15) + 10);
};
export const mix = lerp;
export const median3 = (r, g, b) => Math.max(Math.min(r, g), Math.min(Math.max(r, g), b));
export const avg = (a) => a.reduce((s, v) => s + v, 0) / (a.length || 1);
export const variance = (a) => {
  const m = avg(a);
  return a.reduce((s, v) => s + (v - m) * (v - m), 0) / (a.length || 1);
};
export const stdev = (a) => Math.sqrt(variance(a));
export const normalize = (a) => {
  let lo = Infinity;
  let hi = -Infinity;
  for (const v of a) {
    if (v < lo) lo = v;
    if (v > hi) hi = v;
  }
  const span = hi - lo || 1;
  return a.map((v) => (v - lo) / span);
};

export function cubicBezierEase(x1, y1, x2, y2) {
  const cx = 3 * x1;
  const bx = 3 * (x2 - x1) - cx;
  const ax = 1 - cx - bx;
  const cy = 3 * y1;
  const by = 3 * (y2 - y1) - cy;
  const ay = 1 - cy - by;
  const sampleX = (t) => ((ax * t + bx) * t + cx) * t;
  const sampleY = (t) => ((ay * t + by) * t + cy) * t;
  const slopeX = (t) => (3 * ax * t + 2 * bx) * t + cx;
  return (x) => {
    if (x <= 0) return 0;
    if (x >= 1) return 1;
    let t = x;
    for (let i = 0; i < 8; i += 1) {
      const xv = sampleX(t) - x;
      if (Math.abs(xv) < 1e-6) return sampleY(t);
      const d = slopeX(t);
      if (Math.abs(d) < 1e-6) break;
      t -= xv / d;
    }
    let lo = 0;
    let hi = 1;
    t = x;
    for (let i = 0; i < 24; i += 1) {
      const xv = sampleX(t);
      if (Math.abs(xv - x) < 1e-6) break;
      if (xv < x) lo = t;
      else hi = t;
      t = (lo + hi) / 2;
    }
    return sampleY(t);
  };
}

export const easeIn = (p) => (t) => Math.pow(t, p);
export const easeOut = (p) => (t) => 1 - Math.pow(1 - t, p);
export const easeInOut = (p) => (t) =>
  t < 0.5 ? Math.pow(t * 2, p) / 2 : 1 - Math.pow(2 - t * 2, p) / 2;

const bounceOutFn = (t) => {
  const n = 7.5625;
  const d = 2.75;
  if (t < 1 / d) return n * t * t;
  if (t < 2 / d) {
    const u = t - 1.5 / d;
    return n * u * u + 0.75;
  }
  if (t < 2.5 / d) {
    const u = t - 2.25 / d;
    return n * u * u + 0.9375;
  }
  const u = t - 2.625 / d;
  return n * u * u + 0.984375;
};

export const easing = {
  linear: (t) => t,
  none: (t) => t,
  sineIn: (t) => 1 - Math.cos((t * Math.PI) / 2),
  sineOut: (t) => Math.sin((t * Math.PI) / 2),
  sineInOut: (t) => -(Math.cos(Math.PI * t) - 1) / 2,
  quadIn: easeIn(2),
  quadOut: easeOut(2),
  quadInOut: easeInOut(2),
  cubicIn: easeIn(3),
  cubicOut: easeOut(3),
  cubicInOut: easeInOut(3),
  power1In: easeIn(1.6),
  power1Out: easeOut(1.6),
  power1InOut: easeInOut(1.6),
  power2In: easeIn(2.4),
  power2Out: easeOut(2.4),
  power2InOut: easeInOut(2.4),
  power3In: easeIn(3.4),
  power3Out: easeOut(3.4),
  power3InOut: easeInOut(3.4),
  power4In: easeIn(4.5),
  power4Out: easeOut(4.5),
  power4InOut: easeInOut(4.5),
  expoIn: (t) => (t === 0 ? 0 : Math.pow(2, 10 * t - 10)),
  expoOut: (t) => (t === 1 ? 1 : 1 - Math.pow(2, -10 * t)),
  expoInOut: (t) =>
    t === 0 ? 0 : t === 1 ? 1 : t < 0.5 ? Math.pow(2, 20 * t - 10) / 2 : (2 - Math.pow(2, -20 * t + 10)) / 2,
  circIn: (t) => 1 - Math.sqrt(Math.max(0, 1 - t * t)),
  circOut: (t) => Math.sqrt(Math.max(0, 1 - (t - 1) * (t - 1))),
  circInOut: (t) =>
    t < 0.5
      ? (1 - Math.sqrt(Math.max(0, 1 - 4 * t * t))) / 2
      : (Math.sqrt(Math.max(0, 1 - Math.pow(-2 * t + 2, 2))) + 1) / 2,
  bounceIn: (t) => 1 - bounceOutFn(1 - t),
  bounceOut: bounceOutFn,
  bounceInOut: (t) =>
    t < 0.5 ? (1 - bounceOutFn(1 - 2 * t)) / 2 : (1 + bounceOutFn(2 * t - 1)) / 2,
  backIn: (t) => 2.70158 * t * t * t - 1.70158 * t * t,
  backOut: (t) => 1 + 2.70158 * Math.pow(t - 1, 3) + 1.70158 * Math.pow(t - 1, 2),
  backInOut: (t) =>
    t < 0.5
      ? (Math.pow(2 * t, 2) * ((2.5949095 + 1) * 2 * t - 2.5949095)) / 2
      : (Math.pow(2 * t - 2, 2) * ((2.5949095 + 1) * (t * 2 - 2) + 2.5949095) + 2) / 2,
  elasticOut: (t) =>
    t === 0 || t === 1 ? t : Math.pow(2, -10 * t) * Math.sin((t * 10 - 0.75) * ((2 * Math.PI) / 3)) + 1,
  elasticIn: (t) =>
    t === 0 || t === 1 ? t : -Math.pow(2, 10 * t - 10) * Math.sin((t * 10 - 10.75) * ((2 * Math.PI) / 3)),
  elasticInOut: (t) => {
    if (t === 0 || t === 1) return t;
    const c = (2 * Math.PI) / 4.5;
    return t < 0.5
      ? -(Math.pow(2, 20 * t - 10) * Math.sin((20 * t - 11.125) * c)) / 2
      : (Math.pow(2, -20 * t + 10) * Math.sin((20 * t - 11.125) * c)) / 2 + 1;
  },
};

export function steps(count = 8, mode = 'end') {
  return (t) => {
    const k = clamp(t) * count;
    return clamp(mode === 'start' ? Math.ceil(k) / count : Math.floor(k) / count);
  };
}

export function resolveEase(e) {
  if (typeof e === 'function') return e;
  if (typeof e === 'string') {
    if (easing[e]) return easing[e];
    const g = /^steps\((\d+)(?:\s*,\s*(start|end))?\)$/.exec(e.replace(/\s+/g, ''));
    if (g) return steps(Number(g[1]), g[2] || 'end');
    const cb = /^cubic-bezier\(([-\d.,\s]+)\)$/.exec(e);
    if (cb) {
      const n = cb[1].split(',').map(Number);
      return cubicBezierEase(n[0], n[1], n[2], n[3]);
    }
    const gs = /^(power|expo|sine|circ|back|bounce|elastic|quad|cubic)(\d?)(In|Out|InOut)?$/.exec(e);
    if (gs) {
      const suffix = gs[3] || 'Out';
      const key = `${gs[1]}${suffix === 'In' && gs[1] !== 'power' ? suffix : ''}${suffix}`;
      if (easing[key]) return easing[key];
      const alt = `${gs[1]}${gs[2]}${suffix}`;
      if (easing[alt]) return easing[alt];
    }
    throw new Error(`unknown easing: ${e}`);
  }
  if (e && typeof e === 'object' && e.spring) return springEase(e);
  throw new Error(`unknown easing: ${String(e)}`);
}

export function springEase({ stiffness = 180, damping = 18, mass = 1, from = 0, to = 1, fps = 120 } = {}) {
  const dt = 1 / fps;
  const table = [0];
  let x = from;
  let v = 0;
  for (let i = 0; i < fps * 6; i += 1) {
    const a = (-stiffness * (x - to) - damping * v) / mass;
    v += a * dt;
    x += v * dt;
    table.push(x);
    if (Math.abs(x - to) < 1e-5 && Math.abs(v) < 1e-4) break;
  }
  const span = table.length - 1 || 1;
  return (t) => {
    const idx = clamp(t) * span;
    const i = Math.floor(idx);
    const f = idx - i;
    return lerp(table[i], table[Math.min(i + 1, table.length - 1)], f);
  };
}

export class Spring {
  constructor({ stiffness = 180, damping = 18, mass = 1, precision = 1e-4 } = {}) {
    this.k = stiffness;
    this.c = damping;
    this.m = mass;
    this.precision = precision;
    this.x = 0;
    this.v = 0;
    this.target = 0;
  }
  reset(x = this.target) {
    this.x = x;
    this.v = 0;
    return this;
  }
  step(dt, target = this.target) {
    this.target = target;
    const sub = Math.min(4, Math.max(1, Math.ceil(dt / (1 / 480))));
    const h = dt / sub;
    for (let i = 0; i < sub; i += 1) {
      const a = (-this.k * (this.x - this.target) - this.c * this.v) / this.m;
      this.v += a * h;
      this.x += this.v * h;
    }
    return this.x;
  }
  get settled() {
    return Math.abs(this.x - this.target) < this.precision && Math.abs(this.v) < this.precision;
  }
}

export function springState(states, { stiffness = 180, damping = 18, mass = 1 } = {}, dt, targets) {
  for (let i = 0; i < states.length; i += 1) {
    const s = states[i];
    const a = (-stiffness * (s.x - (targets ? targets[i] : 0)) - damping * s.v) / mass;
    s.v += a * dt;
    s.x += s.v * dt;
  }
  return states;
}

export function mulberry32(seed) {
  let a = seed >>> 0 || 1;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function hash32(a, b = 0, c = 0) {
  let h = Math.imul(a | 0, 374761393) ^ Math.imul(b | 0, 668265263) ^ Math.imul(c | 0, 2246822519);
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}

const fade = (t) => t * t * (3 - 2 * t);

export function valueNoise1(x) {
  const i = Math.floor(x);
  const f = x - i;
  return lerp(hash32(i), hash32(i + 1), fade(f));
}

export function valueNoise2(x, y) {
  const ix = Math.floor(x);
  const iy = Math.floor(y);
  const fx = fade(x - ix);
  const fy = fade(y - iy);
  const a = hash32(ix, iy);
  const b = hash32(ix + 1, iy);
  const c = hash32(ix, iy + 1);
  const d = hash32(ix + 1, iy + 1);
  return lerp(lerp(a, b, fx), lerp(c, d, fx), fy);
}

export function fbm2(x, y, octaves = 4, lacunarity = 2.03, gain = 0.5) {
  let sum = 0;
  let amp = 1;
  let norm = 0;
  let px = x;
  let py = y;
  for (let i = 0; i < octaves; i += 1) {
    sum += amp * valueNoise2(px, py);
    norm += amp;
    amp *= gain;
    px *= lacunarity;
    py *= lacunarity;
  }
  return sum / (norm || 1);
}

export function fbm1(x, octaves = 4, lacunarity = 2.03, gain = 0.5) {
  let sum = 0;
  let amp = 1;
  let norm = 0;
  let px = x;
  for (let i = 0; i < octaves; i += 1) {
    sum += amp * valueNoise1(px);
    norm += amp;
    amp *= gain;
    px *= lacunarity;
  }
  return sum / (norm || 1);
}

export const mat4 = {
  identity() {
    return new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
  },
  multiply(a, b) {
    const o = new Float32Array(16);
    for (let c = 0; c < 4; c += 1) {
      for (let r = 0; r < 4; r += 1) {
        let s = 0;
        for (let k = 0; k < 4; k += 1) s += a[k * 4 + r] * b[c * 4 + k];
        o[c * 4 + r] = s;
      }
    }
    return o;
  },
  translate(x, y, z = 0) {
    return new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1]);
  },
  scale(x, y, z = 1) {
    return new Float32Array([x, 0, 0, 0, 0, y, 0, 0, 0, 0, z, 0, 0, 0, 0, 1]);
  },
  rotateX(a) {
    const c = Math.cos(a);
    const s = Math.sin(a);
    return new Float32Array([1, 0, 0, 0, 0, c, s, 0, 0, -s, c, 0, 0, 0, 0, 1]);
  },
  rotateY(a) {
    const c = Math.cos(a);
    const s = Math.sin(a);
    return new Float32Array([c, 0, -s, 0, 0, 1, 0, 0, s, 0, c, 0, 0, 0, 0, 1]);
  },
  rotateZ(a) {
    const c = Math.cos(a);
    const s = Math.sin(a);
    return new Float32Array([c, s, 0, 0, -s, c, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
  },
  compose({ x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0, sx = 1, sy = 1, sz = 1 } = {}) {
    const r = mat4.multiply(mat4.rotateZ(rz), mat4.multiply(mat4.rotateY(ry), mat4.rotateX(rx)));
    return mat4.multiply(mat4.translate(x, y, z), mat4.multiply(r, mat4.scale(sx, sy, sz)));
  },
  transformPoint(m, x, y, z = 0) {
    return [
      m[0] * x + m[4] * y + m[8] * z + m[12],
      m[1] * x + m[5] * y + m[9] * z + m[13],
      m[2] * x + m[6] * y + m[10] * z + m[14],
      m[3] * x + m[7] * y + m[11] * z + m[15],
    ];
  },
  perspective(fovy, aspect, near, far) {
    const f = 1 / Math.tan(fovy / 2);
    const nf = 1 / (near - far);
    return new Float32Array([f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) * nf, -1, 0, 0, 2 * far * near * nf, 0]);
  },
};

export function catmullRomSample(stops, t) {
  if (!stops.length) return 0;
  if (stops.length === 1) return stops[0];
  const x = clamp(t) * (stops.length - 1);
  const i = Math.min(stops.length - 2, Math.floor(x));
  const f = x - i;
  const p0 = stops[Math.max(0, i - 1)];
  const p1 = stops[i];
  const p2 = stops[i + 1];
  const p3 = stops[Math.min(stops.length - 1, i + 2)];
  const f2 = f * f;
  const f3 = f2 * f;
  return 0.5 * (2 * p1 + (-p0 + p2) * f + (2 * p0 - 5 * p1 + 4 * p2 - p3) * f2 + (-p0 + 3 * p1 - 3 * p2 + p3) * f3);
}

export function catmullRomColorSample(stops, t) {
  return [0, 1, 2].map((c) => clamp(catmullRomSample(stops.map((s) => s[c]), t)));
}

export function hexToRgb(hex) {
  const h = hex.replace('#', '');
  const n = h.length === 3 ? h.split('').map((c) => c + c).join('') : h;
  return [0, 2, 4].map((i) => parseInt(n.slice(i, i + 2), 16) / 255);
}

export function rgbToHex(rgb) {
  return `#${rgb.map((v) => Math.round(clamp(v) * 255).toString(16).padStart(2, '0')).join('')}`;
}

export function rgbToHsl([r, g, b]) {
  const max = Math.max(r, g, b);
  const min = Math.min(r, g, b);
  const l = (max + min) / 2;
  if (max === min) return [0, 0, l];
  const d = max - min;
  const s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
  let h;
  if (max === r) h = ((g - b) / d + (g < b ? 6 : 0)) / 6;
  else if (max === g) h = ((b - r) / d + 2) / 6;
  else h = ((r - g) / d + 4) / 6;
  return [h, s, l];
}

export function hslToRgb([h, s, l]) {
  if (s === 0) return [l, l, l];
  const q = l < 0.5 ? l * (1 + s) : l + s - l * s;
  const p = 2 * l - q;
  const hue = (t) => {
    const u = ((t % 1) + 1) % 1;
    if (u < 1 / 6) return p + (q - p) * 6 * u;
    if (u < 1 / 2) return q;
    if (u < 2 / 3) return p + (q - p) * (2 / 3 - u) * 6;
    return p;
  };
  return [hue(h + 1 / 3), hue(h), hue(h - 1 / 3)];
}

export const luminance = ([r, g, b]) => 0.2126 * r + 0.7152 * g + 0.0722 * b;

export function contrastRatio(a, b) {
  const la = luminance(a);
  const lb = luminance(b);
  const hi = Math.max(la, lb);
  const lo = Math.min(la, lb);
  return (hi + 0.05) / (lo + 0.05);
}
