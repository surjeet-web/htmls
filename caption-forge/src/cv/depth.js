import { clamp } from '../core/math.js';
import { distanceTransform, } from '../typography/sdf.js';
import { gaussianBlur2d, boxBlur2d } from '../core/fft.js';

export function depthFromMatte(mask, w, h, { near = 0.12, far = 0.94 } = {}) {
  const inside = distanceTransform(mask, w, h, { inside: true });
  const outside = distanceTransform(mask, w, h, { inside: false });
  let maxInside = 1;
  for (let i = 0; i < inside.length; i += 1) if (mask[i] && inside[i] > maxInside) maxInside = inside[i];
  let maxOutside = 1;
  for (let i = 0; i < outside.length; i += 1) if (outside[i] > maxOutside) maxOutside = outside[i];
  const out = new Float32Array(w * h);
  for (let i = 0; i < out.length; i += 1) {
    if (mask[i] > 0.5) {
      const t = clamp(inside[i] / maxInside);
      out[i] = near + (1 - t) * 0.28;
    } else {
      const t = clamp(outside[i] / maxOutside);
      out[i] = far - (1 - t) * 0.35;
    }
  }
  return gaussianBlur2d(out, w, h, 2.5);
}

export function detailMap(gray, w, h, radius = 3) {
  const mean = boxBlur2d(gray, w, h, radius, 1);
  const out = new Float32Array(w * h);
  for (let i = 0; i < gray.length; i += 1) {
    const d = Math.abs(gray[i] - mean[i]);
    out[i] = d;
  }
  let peak = 0;
  for (let i = 0; i < out.length; i += 1) if (out[i] > peak) peak = out[i];
  const scale = peak > 0 ? 1 / peak : 0;
  for (let i = 0; i < out.length; i += 1) out[i] *= scale;
  return out;
}

export function depthFromCues(gray, saliency, w, h) {
  const detail = detailMap(gray, w, h, 3);
  const sal = saliency && saliency.width === w ? saliency.map : null;
  const out = new Float32Array(w * h);
  for (let i = 0; i < out.length; i += 1) {
    const s = sal ? sal[i] : detail[i];
    out[i] = clamp(0.85 - (s * 0.55 + detail[i] * 0.45) * 0.7, 0.1, 0.95);
  }
  return gaussianBlur2d(out, w, h, 3);
}

export function combineDepth(primary, secondary, weight = 0.65) {
  const out = new Float32Array(primary.length);
  for (let i = 0; i < out.length; i += 1) out[i] = primary[i] * weight + secondary[i] * (1 - weight);
  return out;
}

export function depthAt(field, w, h, x, y) {
  const xi = clamp(Math.round(x ?? 0), 0, w - 1);
  const yi = clamp(Math.round(y ?? 0), 0, h - 1);
  return field[yi * w + xi] ?? 0.8;
}

export function circleOfConfusion(depth, { focus = 0.4, aperture = 2.8, focalLength = 50, maxBlur = 24 } = {}) {
  const d = depth - focus;
  const coc = (d * focalLength * focalLength) / (aperture * Math.max(0.05, focus * 2.2));
  return clamp(Math.abs(coc) * maxBlur, 0, maxBlur);
}

export function focusRamp(from, to, { at = 0, duration = 0.4 } = {}) {
  return (t) => {
    const u = clamp((t - at) / Math.max(1e-4, duration));
    const e = u * u * (3 - 2 * u);
    return from + (to - from) * e;
  };
}

export function depthStats(field) {
  let min = 1;
  let max = 0;
  let sum = 0;
  for (let i = 0; i < field.length; i += 1) {
    if (field[i] < min) min = field[i];
    if (field[i] > max) max = field[i];
    sum += field[i];
  }
  return { min, max, mean: sum / (field.length || 1) };
}

export class DepthProvider {
  constructor(name = 'heuristic') {
    this.name = name;
  }

  async analyze() {
    throw new Error('DepthProvider.analyze must be implemented by a provider');
  }
}

export function heuristicDepthFrame({ gray, saliency, matte, w, h }) {
  const cue = depthFromCues(gray, saliency, w, h);
  if (!matte) return cue;
  const matteDepth = depthFromMatte(matte, w, h);
  return combineDepth(matteDepth, cue, 0.7);
}
