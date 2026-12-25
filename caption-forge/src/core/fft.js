export function nextPow2(n) {
  let p = 1;
  while (p < n) p <<= 1;
  return p;
}

export function fft(re, im) {
  const n = re.length;
  for (let i = 1, j = 0; i < n; i += 1) {
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) {
      let t = re[i];
      re[i] = re[j];
      re[j] = t;
      t = im[i];
      im[i] = im[j];
      im[j] = t;
    }
  }
  for (let len = 2; len <= n; len <<= 1) {
    const ang = (-2 * Math.PI) / len;
    const wr = Math.cos(ang);
    const wi = Math.sin(ang);
    const half = len >> 1;
    for (let i = 0; i < n; i += len) {
      let cr = 1;
      let ci = 0;
      for (let k = 0; k < half; k += 1) {
        const ur = re[i + k];
        const ui = im[i + k];
        const vr = re[i + k + half] * cr - im[i + k + half] * ci;
        const vi = re[i + k + half] * ci + im[i + k + half] * cr;
        re[i + k] = ur + vr;
        im[i + k] = ui + vi;
        re[i + k + half] = ur - vr;
        im[i + k + half] = ui - vi;
        const ncr = cr * wr - ci * wi;
        ci = cr * wi + ci * wr;
        cr = ncr;
      }
    }
  }
  return { re, im };
}

export function ifft(re, im) {
  const n = re.length;
  for (let i = 0; i < n; i += 1) im[i] = -im[i];
  fft(re, im);
  for (let i = 0; i < n; i += 1) {
    re[i] /= n;
    im[i] = -im[i] / n;
  }
  return { re, im };
}

export function fft2(re, im, w, h) {
  const rowR = new Float64Array(w);
  const rowI = new Float64Array(w);
  for (let y = 0; y < h; y += 1) {
    for (let x = 0; x < w; x += 1) {
      rowR[x] = re[y * w + x];
      rowI[x] = im[y * w + x];
    }
    fft(rowR, rowI);
    for (let x = 0; x < w; x += 1) {
      re[y * w + x] = rowR[x];
      im[y * w + x] = rowI[x];
    }
  }
  const colR = new Float64Array(h);
  const colI = new Float64Array(h);
  for (let x = 0; x < w; x += 1) {
    for (let y = 0; y < h; y += 1) {
      colR[y] = re[y * w + x];
      colI[y] = im[y * w + x];
    }
    fft(colR, colI);
    for (let y = 0; y < h; y += 1) {
      re[y * w + x] = colR[y];
      im[y * w + x] = colI[y];
    }
  }
  return { re, im };
}

export function ifft2(re, im, w, h) {
  const rowR = new Float64Array(w);
  const rowI = new Float64Array(w);
  for (let y = 0; y < h; y += 1) {
    for (let x = 0; x < w; x += 1) {
      rowR[x] = re[y * w + x];
      rowI[x] = im[y * w + x];
    }
    ifft(rowR, rowI);
    for (let x = 0; x < w; x += 1) {
      re[y * w + x] = rowR[x];
      im[y * w + x] = rowI[x];
    }
  }
  const colR = new Float64Array(h);
  const colI = new Float64Array(h);
  for (let x = 0; x < w; x += 1) {
    for (let y = 0; y < h; y += 1) {
      colR[y] = re[y * w + x];
      colI[y] = im[y * w + x];
    }
    ifft(colR, colI);
    for (let y = 0; y < h; y += 1) {
      re[y * w + x] = colR[y];
      im[y * w + x] = colI[y];
    }
  }
  return { re, im };
}

export function resampleBilinear(src, w, h, dw, dh) {
  const out = new Float32Array(dw * dh);
  for (let y = 0; y < dh; y += 1) {
    const sy = ((y + 0.5) * h) / dh - 0.5;
    const y0 = Math.max(0, Math.floor(sy));
    const y1 = Math.min(h - 1, y0 + 1);
    const fy = Math.max(0, sy - y0);
    for (let x = 0; x < dw; x += 1) {
      const sx = ((x + 0.5) * w) / dw - 0.5;
      const x0 = Math.max(0, Math.floor(sx));
      const x1 = Math.min(w - 1, x0 + 1);
      const fx = Math.max(0, sx - x0);
      const a = src[y0 * w + x0];
      const b = src[y0 * w + x1];
      const c = src[y1 * w + x0];
      const d = src[y1 * w + x1];
      out[y * dw + x] = (a + (b - a) * fx) + ((c + (d - c) * fx) - (a + (b - a) * fx)) * fy;
    }
  }
  return out;
}

export function boxBlur2d(src, w, h, radius = 1, passes = 1) {
  let a = Float32Array.from(src);
  let b = new Float32Array(w * h);
  const r = Math.max(0, Math.round(radius));
  for (let p = 0; p < passes; p += 1) {
    for (let y = 0; y < h; y += 1) {
      let sum = 0;
      for (let x = -r; x <= r; x += 1) sum += a[y * w + Math.min(w - 1, Math.max(0, x))];
      for (let x = 0; x < w; x += 1) {
        b[y * w + x] = sum / (2 * r + 1);
        const add = a[y * w + Math.min(w - 1, x + r + 1)];
        const sub = a[y * w + Math.max(0, x - r)];
        sum += add - sub;
      }
    }
    for (let x = 0; x < w; x += 1) {
      let sum = 0;
      for (let y = -r; y <= r; y += 1) sum += b[Math.min(h - 1, Math.max(0, y)) * w + x];
      for (let y = 0; y < h; y += 1) {
        a[y * w + x] = sum / (2 * r + 1);
        const add = b[Math.min(h - 1, y + r + 1) * w + x];
        const sub = b[Math.max(0, y - r) * w + x];
        sum += add - sub;
      }
    }
  }
  return a;
}

export function gaussianKernel(sigma) {
  const radius = Math.max(1, Math.ceil(sigma * 3));
  const k = new Float32Array(radius * 2 + 1);
  let sum = 0;
  for (let i = -radius; i <= radius; i += 1) {
    const v = Math.exp(-(i * i) / (2 * sigma * sigma));
    k[i + radius] = v;
    sum += v;
  }
  for (let i = 0; i < k.length; i += 1) k[i] /= sum;
  return { kernel: k, radius };
}

export function gaussianBlur2d(src, w, h, sigma = 2) {
  const { kernel, radius } = gaussianKernel(sigma);
  const tmp = new Float32Array(w * h);
  const out = new Float32Array(w * h);
  for (let y = 0; y < h; y += 1) {
    for (let x = 0; x < w; x += 1) {
      let s = 0;
      for (let k = -radius; k <= radius; k += 1) {
        const xx = Math.min(w - 1, Math.max(0, x + k));
        s += src[y * w + xx] * kernel[k + radius];
      }
      tmp[y * w + x] = s;
    }
  }
  for (let y = 0; y < h; y += 1) {
    for (let x = 0; x < w; x += 1) {
      let s = 0;
      for (let k = -radius; k <= radius; k += 1) {
        const yy = Math.min(h - 1, Math.max(0, y + k));
        s += tmp[yy * w + x] * kernel[k + radius];
      }
      out[y * w + x] = s;
    }
  }
  return out;
}

export function downscale2(src, w, h) {
  const dw = Math.max(1, w >> 1);
  const dh = Math.max(1, h >> 1);
  const out = new Float32Array(dw * dh);
  for (let y = 0; y < dh; y += 1) {
    for (let x = 0; x < dw; x += 1) {
      const x0 = Math.min(w - 1, x * 2);
      const y0 = Math.min(h - 1, y * 2);
      const x1 = Math.min(w - 1, x0 + 1);
      const y1 = Math.min(h - 1, y0 + 1);
      out[y * dw + x] = (src[y0 * w + x0] + src[y0 * w + x1] + src[y1 * w + x0] + src[y1 * w + x1]) / 4;
    }
  }
  return { data: out, width: dw, height: dh };
}
