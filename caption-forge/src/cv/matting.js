import { boxBlur2d } from '../core/fft.js';

export function guidedFilter(guide, src, w, h, { radius = 8, eps = 1e-3 } = {}) {
  const n = w * h;
  const meanI = boxBlur2d(guide, w, h, radius, 1);
  const meanP = boxBlur2d(src, w, h, radius, 1);
  const corrI = new Float32Array(n);
  const corrIP = new Float32Array(n);
  for (let i = 0; i < n; i += 1) {
    corrI[i] = guide[i] * guide[i];
    corrIP[i] = guide[i] * src[i];
  }
  const meanII = boxBlur2d(corrI, w, h, radius, 1);
  const meanIP = boxBlur2d(corrIP, w, h, radius, 1);
  const a = new Float32Array(n);
  const b = new Float32Array(n);
  for (let i = 0; i < n; i += 1) {
    const varI = meanII[i] - meanI[i] * meanI[i];
    const covIP = meanIP[i] - meanI[i] * meanP[i];
    a[i] = covIP / (varI + eps);
    b[i] = meanP[i] - a[i] * meanI[i];
  }
  const meanA = boxBlur2d(a, w, h, radius, 1);
  const meanB = boxBlur2d(b, w, h, radius, 1);
  const out = new Float32Array(n);
  for (let i = 0; i < n; i += 1) out[i] = Math.max(0, Math.min(1, meanA[i] * guide[i] + meanB[i]));
  return out;
}

export function refineMatte(mask, guide, w, h, { radius = 6, eps = 5e-3, sharpen = 0.35, threshold = 0.5 } = {}) {
  const refined = guidedFilter(guide, mask, w, h, { radius, eps });
  const out = new Float32Array(w * h);
  for (let i = 0; i < out.length; i += 1) {
    const v = refined[i];
    const s = v + (v - threshold) * sharpen;
    out[i] = Math.max(0, Math.min(1, s));
  }
  return out;
}

export function temporalMatteSmooth(prev, next, { keep = 0.72 } = {}) {
  if (!prev || prev.length !== next.length) return next;
  const out = new Float32Array(next.length);
  for (let i = 0; i < next.length; i += 1) out[i] = prev[i] * keep + next[i] * (1 - keep);
  return out;
}

export function matteFromSegmentation(rgbaOrGray, w, h, { invert = false } = {}) {
  const out = new Float32Array(w * h);
  const isRgba = rgbaOrGray.length === w * h * 4;
  for (let i = 0; i < w * h; i += 1) {
    const v = isRgba ? rgbaOrGray[i * 4] / 255 : rgbaOrGray[i];
    out[i] = invert ? 1 - v : v;
  }
  return out;
}

export function matteBounds(mask, w, h, threshold = 0.5) {
  let minX = w;
  let minY = h;
  let maxX = 0;
  let maxY = 0;
  let area = 0;
  for (let y = 0; y < h; y += 1) {
    for (let x = 0; x < w; x += 1) {
      if (mask[y * w + x] < threshold) continue;
      area += 1;
      if (x < minX) minX = x;
      if (y < minY) minY = y;
      if (x > maxX) maxX = x;
      if (y > maxY) maxY = y;
    }
  }
  if (!area) return { x: 0.5, y: 0.5, width: 0, height: 0, area: 0, empty: true };
  return {
    x: (minX + maxX) / 2 / w,
    y: (minY + maxY) / 2 / h,
    width: (maxX - minX + 1) / w,
    height: (maxY - minY + 1) / h,
    area: area / (w * h),
    empty: false,
  };
}

export function matteAt(mask, w, h, x, y) {
  const xi = Math.max(0, Math.min(w - 1, Math.round(x)));
  const yi = Math.max(0, Math.min(h - 1, Math.round(y)));
  return mask[yi * w + xi];
}

export function erodeMask(mask, w, h, radius = 1) {
  const inv = new Float32Array(w * h);
  for (let i = 0; i < inv.length; i += 1) inv[i] = 1 - mask[i];
  const blurred = boxBlur2d(inv, w, h, radius, 1);
  const out = new Float32Array(w * h);
  for (let i = 0; i < out.length; i += 1) out[i] = Math.max(0, Math.min(1, 1 - blurred[i] * 2.2));
  return out;
}
