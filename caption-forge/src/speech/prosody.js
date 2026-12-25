import { clamp, avg, stdev } from '../core/math.js';

export function rmsEnvelope(samples, sampleRate, { hopSeconds = 0.01, winSeconds = 0.04 } = {}) {
  const hop = Math.max(1, Math.round(hopSeconds * sampleRate));
  const win = Math.max(hop, Math.round(winSeconds * sampleRate));
  const frames = Math.floor(samples.length / hop);
  const energy = new Float32Array(frames);
  const times = new Float32Array(frames);
  for (let f = 0; f < frames; f += 1) {
    const start = Math.max(0, f * hop - (win >> 1));
    const end = Math.min(samples.length, start + win);
    let sum = 0;
    for (let i = start; i < end; i += 1) sum += samples[i] * samples[i];
    energy[f] = Math.sqrt(sum / Math.max(1, end - start));
    times[f] = (f * hop + win / 2) / sampleRate;
  }
  return { times, energy, hopSeconds, winSeconds };
}

export function dbCurve(energy) {
  const out = new Float32Array(energy.length);
  for (let i = 0; i < energy.length; i += 1) out[i] = 20 * Math.log10(Math.max(1e-6, energy[i]));
  return out;
}

export function yinPitch(frame, sampleRate, { minHz = 60, maxHz = 480, threshold = 0.15, maxLag } = {}) {
  const tauMin = Math.max(2, Math.floor(sampleRate / maxHz));
  const tauMax = Math.min(maxLag ?? Math.floor(sampleRate / minHz), Math.floor(frame.length / 2));
  if (tauMax <= tauMin + 2) return { f0: 0, confidence: 0 };
  const diff = new Float32Array(tauMax + 1);
  for (let tau = tauMin; tau <= tauMax; tau += 1) {
    let sum = 0;
    const limit = frame.length - tau;
    for (let i = 0; i < limit; i += 1) {
      const d = frame[i] - frame[i + tau];
      sum += d * d;
    }
    diff[tau] = sum;
  }
  let running = 0;
  const cmnd = new Float32Array(tauMax + 1);
  for (let tau = tauMin; tau <= tauMax; tau += 1) {
    running += diff[tau];
    cmnd[tau] = running === 0 ? 1 : (diff[tau] * (tau - tauMin + 1)) / running;
  }
  let best = -1;
  for (let tau = tauMin + 1; tau < tauMax; tau += 1) {
    if (cmnd[tau] < threshold) {
      while (tau + 1 < tauMax && cmnd[tau + 1] < cmnd[tau]) tau += 1;
      best = tau;
      break;
    }
  }
  if (best < 0) {
    let min = Infinity;
    for (let tau = tauMin + 1; tau < tauMax; tau += 1) {
      if (cmnd[tau] < min) {
        min = cmnd[tau];
        best = tau;
      }
    }
    if (best < 0 || min > 0.6) return { f0: 0, confidence: 0 };
  }
  const a = cmnd[best - 1] ?? cmnd[best];
  const b = cmnd[best];
  const c = cmnd[best + 1] ?? cmnd[best];
  const denom = a - 2 * b + c;
  const shift = Math.abs(denom) < 1e-9 ? 0 : (0.5 * (a - c)) / denom;
  const tau = best + clamp(shift, -0.5, 0.5);
  return { f0: sampleRate / tau, confidence: clamp(1 - (b ?? 1)) };
}

export function pitchTrack(samples, sampleRate, { frameSeconds = 0.04, hopSeconds = 0.01, ...opts } = {}) {
  const frame = Math.round(frameSeconds * sampleRate);
  const hop = Math.round(hopSeconds * sampleRate);
  const frames = Math.max(0, Math.floor((samples.length - frame) / hop));
  const f0 = new Float32Array(frames);
  const conf = new Float32Array(frames);
  for (let f = 0; f < frames; f += 1) {
    const slice = samples.subarray(f * hop, f * hop + frame);
    const { f0: hz, confidence } = yinPitch(slice, sampleRate, opts);
    f0[f] = hz;
    conf[f] = confidence;
  }
  return { f0, confidence: conf, hop: hop / sampleRate, offset: frame / 2 / sampleRate };
}

export function smoothPitch(f0, { width = 5, voicedThreshold = 70 } = {}) {
  const out = new Float32Array(f0.length);
  for (let i = 0; i < f0.length; i += 1) {
    if (f0[i] < voicedThreshold) continue;
    const vals = [];
    for (let k = -width; k <= width; k += 1) {
      const v = f0[i + k];
      if (v && v >= voicedThreshold) vals.push(v);
    }
    out[i] = vals.length ? vals.reduce((s, v) => s + v, 0) / vals.length : f0[i];
  }
  return out;
}

export function pitchStats(f0) {
  const hz = [];
  for (let i = 0; i < f0.length; i += 1) if (f0[i] > 70) hz.push(f0[i]);
  if (!hz.length) return { median: 0, spread: 0, voiced: 0 };
  const sorted = [...hz].sort((a, b) => a - b);
  const median = sorted[Math.floor(sorted.length / 2)];
  return { median, spread: (sorted[sorted.length - 1] - sorted[0]) / median, voiced: hz.length / f0.length };
}

export function detectPauses(energy, times, { relThreshold = 0.14, minPause = 0.16, floorDb = -48 } = {}) {
  const ref = [...energy].sort((a, b) => a - b)[Math.floor(energy.length * 0.92)] || 1e-6;
  const thr = Math.max(ref * relThreshold, 10 ** (floorDb / 20));
  const pauses = [];
  let start = -1;
  for (let i = 0; i < energy.length; i += 1) {
    const quiet = energy[i] < thr;
    if (quiet && start < 0) start = i;
    if (!quiet && start >= 0) {
      const dur = times[i] - times[start];
      if (dur >= minPause) pauses.push({ start: times[start], end: times[i], duration: dur });
      start = -1;
    }
  }
  if (start >= 0 && times[times.length - 1] - times[start] >= minPause) {
    pauses.push({ start: times[start], end: times[times.length - 1], duration: times[times.length - 1] - times[start] });
  }
  return pauses;
}

export function syllableNuclei(energy, times, { minGap = 0.09, smooth = 3, relPeak = 0.22 } = {}) {
  const s = new Float32Array(energy.length);
  for (let i = 0; i < energy.length; i += 1) {
    let sum = 0;
    let n = 0;
    for (let k = -smooth; k <= smooth; k += 1) {
      const v = energy[i + k];
      if (v !== undefined) {
        sum += v;
        n += 1;
      }
    }
    s[i] = sum / Math.max(1, n);
  }
  const peak = Math.max(...s) || 1;
  const nuclei = [];
  for (let i = 1; i < s.length - 1; i += 1) {
    if (s[i] < peak * relPeak) continue;
    if (!(s[i] >= s[i - 1] && s[i] > s[i + 1])) continue;
    const last = nuclei[nuclei.length - 1];
    if (last && times[i] - last.time < minGap) {
      if (s[i] > last.strength) {
        last.time = times[i];
        last.strength = s[i] / peak;
      }
      continue;
    }
    nuclei.push({ time: times[i], strength: s[i] / peak });
  }
  return nuclei;
}

export function aggregateProsody(segments, { times, energy, f0, pauses = [] }) {
  const frameRate = 1 / ((times[1] ?? 0.01) - (times[0] ?? 0));
  const overall = [...energy].sort((a, b) => a - b);
  const ref = overall[Math.floor(overall.length * 0.9)] || 1;
  return segments.map((seg) => {
    const i0 = Math.max(0, Math.floor(seg.start * frameRate));
    const i1 = Math.min(energy.length, Math.ceil(seg.end * frameRate));
    const e = Array.from(energy.slice(i0, i1));
    const p = f0 ? Array.from(f0.slice(i0, i1)).filter((v) => v > 70) : [];
    const pauseAfter = pauses.find((x) => Math.abs(x.start - seg.end) < 0.12 || (x.start >= seg.start && x.start <= seg.end + 0.12));
    return {
      ...seg,
      energy: e.length ? avg(e) / ref : 0,
      energyStdev: stdev(e) / ref,
      pitch: p.length ? p.reduce((s, v) => s + v, 0) / p.length : 0,
      pitchRange: p.length > 1 ? (Math.max(...p) - Math.min(...p)) / (p.reduce((s, v) => s + v, 0) / p.length) : 0,
      pitchDrift: p.length > 2 ? (p[p.length - 1] - p[0]) / (p.reduce((s, v) => s + v, 0) / p.length) : 0,
      rate: (seg.end - seg.start) > 0 ? 1 / (seg.end - seg.start) : 0,
      pauseAfter: pauseAfter ? pauseAfter.duration : 0,
    };
  });
}

export function spectralCentroid(samples, sampleRate, offset = 0, window = 1024) {
  const n = Math.min(window, samples.length - offset);
  if (n < 32) return 0;
  const re = new Float32Array(n);
  const im = new Float32Array(n);
  for (let i = 0; i < n; i += 1) re[i] = samples[offset + i] * (0.5 - 0.5 * Math.cos((2 * Math.PI * i) / (n - 1)));
  fftInPlace(re, im);
  let num = 0;
  let den = 0;
  for (let i = 1; i < n / 2; i += 1) {
    const mag = Math.hypot(re[i], im[i]);
    const freq = (i * sampleRate) / n;
    num += freq * mag;
    den += mag;
  }
  return den ? num / den : 0;
}

export function fftInPlace(re, im) {
  const n = re.length;
  for (let i = 1, j = 0; i < n; i += 1) {
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) {
      [re[i], re[j]] = [re[j], re[i]];
      [im[i], im[j]] = [im[j], im[i]];
    }
  }
  for (let len = 2; len <= n; len <<= 1) {
    const ang = (-2 * Math.PI) / len;
    const wr = Math.cos(ang);
    const wi = Math.sin(ang);
    for (let i = 0; i < n; i += len) {
      let cr = 1;
      let ci = 0;
      for (let k = 0; k < len / 2; k += 1) {
        const ur = re[i + k];
        const ui = im[i + k];
        const vr = re[i + k + len / 2] * cr - im[i + k + len / 2] * ci;
        const vi = re[i + k + len / 2] * ci + im[i + k + len / 2] * cr;
        re[i + k] = ur + vr;
        im[i + k] = ui + vi;
        re[i + k + len / 2] = ur - vr;
        im[i + k + len / 2] = ui - vi;
        const ncr = cr * wr - ci * wi;
        ci = cr * wi + ci * wr;
        cr = ncr;
      }
    }
  }
}

export function analyzeProsody(samples, sampleRate, opts = {}) {
  const env = rmsEnvelope(samples, sampleRate, opts);
  const pitch = pitchTrack(samples, sampleRate, opts);
  const f0 = smoothPitch(pitch.f0);
  const pauses = detectPauses(env.energy, env.times, opts);
  const nuclei = syllableNuclei(env.energy, env.times, opts);
  const loud = env.energy.reduce((m, v) => Math.max(m, v), 0) || 1;
  return {
    sampleRate,
    times: env.times,
    energy: env.energy,
    f0,
    pitchConfidence: pitch.confidence,
    pauses,
    nuclei,
    loudness: loud,
    centroidFrames: [0, 0.25, 0.5, 0.75].map((f) =>
      spectralCentroid(samples, sampleRate, Math.floor(f * (samples.length - 1024)), 1024),
    ),
  };
}
