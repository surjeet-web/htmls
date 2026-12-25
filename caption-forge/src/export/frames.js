import { frameCount, subframeTimes } from '../core/clock.js';

export const EXPORT_PRESETS = {
  '1080x1920@30': { width: 1080, height: 1920, fps: 30 },
  '1080x1920@60': { width: 1080, height: 1920, fps: 60 },
  '1080x1920@120': { width: 1080, height: 1920, fps: 120 },
  '720x1280@60': { width: 720, height: 1280, fps: 60 },
  '2160x3840@60': { width: 2160, height: 3840, fps: 60 },
  '1080x1350@60': { width: 1080, height: 1350, fps: 60 },
  '1920x1080@60': { width: 1920, height: 1080, fps: 60 },
};

export function exportPreset(name) {
  return EXPORT_PRESETS[name] ?? EXPORT_PRESETS['1080x1920@60'];
}

export function frameManifest({ duration, fps, subframes = 1, shutter = 180, seed = 0 }) {
  const total = frameCount(duration, fps);
  const frames = new Array(total);
  for (let i = 0; i < total; i += 1) {
    const time = i / fps;
    frames[i] = {
      index: i,
      time,
      name: `frame_${String(i).padStart(5, '0')}.png`,
      subframes: subframeTimes(time, { subframes, shutter, fps }),
      hash: frameSignature(seed, i, time),
    };
  }
  return { total, fps, duration, subframes, frames, digest: manifestDigest(frames) };
}

export function frameSignature(seed, index, time) {
  let h = (seed ^ 0x811c9dc5) >>> 0;
  h = Math.imul(h ^ index, 16777619) >>> 0;
  h = Math.imul(h ^ Math.round(time * 1e6), 16777619) >>> 0;
  return (h >>> 0).toString(16).padStart(8, '0');
}

export function manifestDigest(frames) {
  let h = 2166136261 >>> 0;
  for (const f of frames) {
    for (const ch of `${f.index}:${f.hash};`) {
      h ^= ch.charCodeAt(0);
      h = Math.imul(h, 16777619);
    }
  }
  return (h >>> 0).toString(16).padStart(8, '0');
}

export class FrameHasher {
  constructor(seed = 0) {
    this.seed = seed;
    this.h = 2166136261 >>> 0;
  }

  feedBytes(bytes) {
    for (let i = 0; i < bytes.length; i += 1) {
      this.h ^= bytes[i];
      this.h = Math.imul(this.h, 16777619);
    }
    return this;
  }

  get digest() {
    return (this.h >>> 0).toString(16).padStart(8, '0');
  }
}

export function hashImageData(data) {
  return new FrameHasher().feedBytes(data).digest;
}

export function bytesEqual(a, b) {
  if (a.length !== b.length) return false;
  for (let i = 0; i < a.length; i += 1) if (a[i] !== b[i]) return false;
  return true;
}

export function verifyDeterministicFrame(render, { frame = 0, times = 2 } = {}) {
  const results = [];
  for (let i = 0; i < times; i += 1) results.push(render(frame));
  const hashes = results.map((r) => (typeof r === 'string' ? r : hashImageData(r.data ?? r)));
  return {
    identical: hashes.every((h) => h === hashes[0]),
    hashes,
    frame,
  };
}

export function estimateExportSize({ frames, width, height, bytesPerPixel = 3 }) {
  const raw = frames * width * height * bytesPerPixel;
  const png = Math.round(raw * 0.42);
  return { rawBytes: raw, estimatedPngBytes: png, megabytes: Number((png / 1048576).toFixed(2)) };
}

export function encoderPlan({ supportsWebCodecs = false, supportsMediaRecorder = false } = {}) {
  if (supportsWebCodecs) return { kind: 'webcodecs', mimeType: 'video/mp4;codecs=avc1.640028', deterministic: true };
  if (supportsMediaRecorder) return { kind: 'mediarecorder', mimeType: 'video/webm;codecs=vp9', deterministic: false };
  return { kind: 'png-sequence', mimeType: 'image/png', deterministic: true };
}

export function sequenceZipHint(frames) {
  return {
    count: frames,
    pattern: 'frame_%05d.png',
    first: 'frame_00000.png',
    last: `frame_${String(frames - 1).padStart(5, '0')}.png`,
  };
}

export function scaleForExport(designWidth, targetWidth) {
  return targetWidth / designWidth;
}
