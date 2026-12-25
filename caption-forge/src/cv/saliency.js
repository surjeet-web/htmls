import { fft2, ifft2, boxBlur2d, resampleBilinear, nextPow2, gaussianBlur2d } from '../core/fft.js';

export function toGray(rgba, w, h) {
  const out = new Float32Array(w * h);
  for (let i = 0; i < w * h; i += 1) {
    out[i] = (0.2126 * rgba[i * 4] + 0.7152 * rgba[i * 4 + 1] + 0.0722 * rgba[i * 4 + 2]) / 255;
  }
  return out;
}

export function spectralResidual(gray, w, h, { size = 64, blurRadius = 3 } = {}) {
  const n = nextPow2(size);
  const small = resampleBilinear(gray, w, h, n, n);
  const re = Float64Array.from(small);
  const im = new Float64Array(n * n);
  fft2(re, im, n, n);
  const logAmp = new Float32Array(n * n);
  const phase = new Float32Array(n * n);
  for (let i = 0; i < n * n; i += 1) {
    const mag = Math.hypot(re[i], im[i]);
    logAmp[i] = Math.log(mag + 1e-6);
    phase[i] = Math.atan2(im[i], re[i]);
  }
  const blurred = boxBlur2d(logAmp, n, n, blurRadius, 1);
  const residual = new Float32Array(n * n);
  for (let i = 0; i < n * n; i += 1) residual[i] = logAmp[i] - blurred[i];
  const rr = new Float64Array(n * n);
  const ri = new Float64Array(n * n);
  for (let i = 0; i < n * n; i += 1) {
    const m = Math.exp(residual[i]);
    rr[i] = m * Math.cos(phase[i]);
    ri[i] = m * Math.sin(phase[i]);
  }
  ifft2(rr, ri, n, n);
  const sal = new Float32Array(n * n);
  let max = 0;
  for (let i = 0; i < n * n; i += 1) {
    const v = rr[i] * rr[i] + ri[i] * ri[i];
    sal[i] = v;
    if (v > max) max = v;
  }
  const norm = max > 0 ? 1 / max : 0;
  for (let i = 0; i < sal.length; i += 1) sal[i] *= norm;
  const smooth = gaussianBlur2d(sal, n, n, 2.2);
  let peak = 0;
  for (let i = 0; i < smooth.length; i += 1) if (smooth[i] > peak) peak = smooth[i];
  const scale = peak > 0 ? 1 / peak : 0;
  for (let i = 0; i < smooth.length; i += 1) smooth[i] *= scale;
  return { map: smooth, width: n, height: n };
}

export function saliencyIntegral(map, width, height) {
  const integral = new Float64Array((width + 1) * (height + 1));
  for (let y = 0; y < height; y += 1) {
    let rowSum = 0;
    for (let x = 0; x < width; x += 1) {
      rowSum += map[y * width + x];
      integral[(y + 1) * (width + 1) + x + 1] = integral[y * (width + 1) + x + 1] + rowSum;
    }
  }
  return {
    data: integral,
    width,
    height,
    mean(x0, y0, x1, y1) {
      const ax = Math.max(0, Math.min(width, Math.round(x0)));
      const ay = Math.max(0, Math.min(height, Math.round(y0)));
      const bx = Math.max(0, Math.min(width, Math.round(x1)));
      const by = Math.max(0, Math.min(height, Math.round(y1)));
      const area = Math.max(1, (bx - ax) * (by - ay));
      const s =
        integral[by * (width + 1) + bx] -
        integral[ay * (width + 1) + bx] -
        integral[by * (width + 1) + ax] +
        integral[ay * (width + 1) + ax];
      return s / area;
    },
  };
}

export function topSalientRegions(map, width, height, { count = 4, radius = 4 } = {}) {
  const regions = [];
  const taken = new Uint8Array(width * height);
  for (let k = 0; k < count; k += 1) {
    let best = -1;
    let bestI = 0;
    for (let i = 0; i < map.length; i += 1) {
      if (taken[i]) continue;
      if (map[i] > best) {
        best = map[i];
        bestI = i;
      }
    }
    if (best <= 0.02) break;
    const cx = bestI % width;
    const cy = Math.floor(bestI / width);
    for (let y = Math.max(0, cy - radius); y < Math.min(height, cy + radius); y += 1) {
      for (let x = Math.max(0, cx - radius); x < Math.min(width, cx + radius); x += 1) taken[y * width + x] = 1;
    }
    regions.push({ x: cx / width, y: cy / height, strength: best });
  }
  return regions.sort((a, b) => b.strength - a.strength);
}

export function lumaBands(gray, w, h, bands = 8) {
  const out = new Float32Array(bands);
  const counts = new Float32Array(bands);
  for (let y = 0; y < h; y += 1) {
    const band = Math.min(bands - 1, Math.floor((y / h) * bands));
    for (let x = 0; x < w; x += 1) {
      out[band] += gray[y * w + x];
      counts[band] += 1;
    }
  }
  for (let i = 0; i < bands; i += 1) out[i] /= Math.max(1, counts[i]);
  return out;
}
