import test from 'node:test';
import assert from 'node:assert/strict';
import { fft, ifft, fft2, ifft2, boxBlur2d, gaussianBlur2d, resampleBilinear, nextPow2 } from '../src/core/fft.js';
import { spectralResidual, saliencyIntegral, topSalientRegions, toGray, lumaBands } from '../src/cv/saliency.js';
import { pyramidFlow, flowAt, flowMagnitude, medianFlow, trackPoint } from '../src/cv/flow.js';
import { guidedFilter, refineMatte, matteBounds, temporalMatteSmooth, matteAt } from '../src/cv/matting.js';
import { depthFromMatte, depthFromCues, combineDepth, circleOfConfusion, depthAt, depthStats } from '../src/cv/depth.js';
import { safeRect, candidateBoxes, scoreBox, choosePlacement, backgroundLuma, adaptiveTextStyle, layoutSequence, eyeLineTarget } from '../src/cv/placement.js';

function scene(w, h, blobs = []) {
  const gray = new Float32Array(w * h).fill(0.1);
  for (const b of blobs) {
    for (let y = 0; y < h; y += 1) {
      for (let x = 0; x < w; x += 1) {
        const d = Math.hypot(x - b.x, y - b.y);
        if (d < b.r) gray[y * w + x] = Math.max(gray[y * w + x], b.v ?? 0.95);
      }
    }
  }
  return gray;
}

test('fft round trip recovers the signal', () => {
  const n = 64;
  const re = Float64Array.from({ length: n }, (_, i) => Math.sin(i * 0.3) + (i % 7));
  const orig = Float64Array.from(re);
  const im = new Float64Array(n);
  fft(re, im);
  ifft(re, im);
  for (let i = 0; i < n; i += 1) assert.ok(Math.abs(re[i] - orig[i]) < 1e-9);
});

test('2d fft round trip and impulse spectrum', () => {
  const w = 8;
  const h = 8;
  const re = new Float64Array(w * h);
  const im = new Float64Array(w * h);
  re[0] = 1;
  fft2(re, im, w, h);
  for (let i = 0; i < w * h; i += 1) assert.ok(Math.abs(re[i] - 1) < 1e-9);
  ifft2(re, im, w, h);
  assert.ok(Math.abs(re[0] - 1) < 1e-9);
  for (let i = 1; i < w * h; i += 1) assert.ok(Math.abs(re[i]) < 1e-9);
});

test('blur kernels preserve mean and smooth impulse', () => {
  const w = 9;
  const h = 9;
  const src = new Float32Array(w * h);
  src[4 * w + 4] = 1;
  const box = boxBlur2d(src, w, h, 2, 1);
  const gauss = gaussianBlur2d(src, w, h, 1.5);
  for (const map of [box, gauss]) {
    const sum = Array.from(map).reduce((s, v) => s + v, 0);
    assert.ok(Math.abs(sum - 1) < 0.05, `sum=${sum}`);
    assert.ok(map[4 * w + 4] < 1);
  }
});

test('bilinear resample preserves constant fields', () => {
  const src = new Float32Array(16 * 16).fill(0.4);
  const out = resampleBilinear(src, 16, 16, 7, 5);
  for (const v of out) assert.ok(Math.abs(v - 0.4) < 1e-6);
  assert.equal(nextPow2(33), 64);
});

test('spectral residual marks the bright blob', () => {
  const w = 64;
  const h = 64;
  const gray = scene(w, h, [{ x: 44, y: 20, r: 6 }]);
  const sal = spectralResidual(gray, w, h, { size: 64 });
  const regions = topSalientRegions(sal.map, sal.width, sal.height, { count: 3, radius: 6 });
  assert.ok(regions.length > 0);
  const hit = regions.some((r) => Math.abs(r.x - 44 / 64) < 0.2 && Math.abs(r.y - 20 / 64) < 0.25);
  assert.ok(hit, JSON.stringify(regions));
  const integral = saliencyIntegral(sal.map, sal.width, sal.height);
  const around = integral.mean(38, 14, 50, 26);
  const corner = integral.mean(0, 50, 12, 62);
  assert.ok(around > corner);
});

test('gray conversion and luma bands are consistent', () => {
  const w = 4;
  const h = 4;
  const rgba = new Uint8ClampedArray(w * h * 4);
  for (let i = 0; i < w * h; i += 1) {
    rgba[i * 4] = 0;
    rgba[i * 4 + 1] = 255;
    rgba[i * 4 + 2] = 0;
    rgba[i * 4 + 3] = 255;
  }
  const gray = toGray(rgba, w, h);
  assert.ok(Math.abs(gray[0] - 0.7152) < 1e-3);
  const bands = lumaBands(gray, w, h, 4);
  assert.equal(bands.length, 4);
  assert.ok(bands.every((v) => Math.abs(v - 0.7152) < 1e-3));
});

test('pyramidal lucas kanade recovers a known translation', () => {
  const w = 64;
  const h = 64;
  const prev = new Float32Array(w * h);
  for (let y = 0; y < h; y += 1) {
    for (let x = 0; x < w; x += 1) {
      prev[y * w + x] = 0.5 + 0.25 * Math.sin(x * 0.35) + 0.25 * Math.cos(y * 0.27);
    }
  }
  const shift = 2;
  const next = new Float32Array(w * h);
  for (let y = 0; y < h; y += 1) {
    for (let x = 0; x < w; x += 1) {
      const sx = Math.max(0, Math.min(w - 1, x - shift));
      next[y * w + x] = prev[y * w + sx];
    }
  }
  const flow = pyramidFlow(prev, next, w, h, { levels: 3, win: 5, iterations: 2 });
  const [mu, mv] = medianFlow(flow, { x0: 0.2, y0: 0.2, x1: 0.8, y1: 0.8 });
  assert.ok(Math.abs(mu) > 0.6, `u=${mu}`);
  assert.ok(Math.abs(mv) < 1.2, `v=${mv}`);
  const mag = flowMagnitude(flow);
  assert.ok(Math.max(...mag) > 0.5);
  const tracked = trackPoint(flow, [0.5, 0.5], { damp: 1 });
  assert.ok(tracked[0] > 0.5);
});

test('guided filter keeps edges while smoothing flat regions', () => {
  const w = 32;
  const h = 32;
  const guide = new Float32Array(w * h);
  const src = new Float32Array(w * h);
  for (let y = 0; y < h; y += 1) {
    for (let x = 0; x < w; x += 1) {
      const left = x < 16;
      guide[y * w + x] = left ? 0.1 : 0.9;
      src[y * w + x] = (left ? 0.15 : 0.85) + ((x * 7 + y * 3) % 5) * 0.01;
    }
  }
  const out = guidedFilter(guide, src, w, h, { radius: 4, eps: 1e-3 });
  assert.ok(out[16 * w + 4] < 0.3);
  assert.ok(out[16 * w + 27] > 0.7);
  const refined = refineMatte(src, guide, w, h);
  assert.ok(matteAt(refined, w, h, 4, 16) < matteAt(refined, w, h, 27, 16));
});

test('matte bounds and temporal smoothing behave', () => {
  const w = 20;
  const h = 20;
  const mask = new Float32Array(w * h);
  for (let y = 5; y < 15; y += 1) for (let x = 6; x < 14; x += 1) mask[y * w + x] = 1;
  const bounds = matteBounds(mask, w, h);
  assert.ok(!bounds.empty);
  assert.ok(Math.abs(bounds.width - 8 / 20) < 1e-6);
  assert.ok(Math.abs(bounds.x - 0.5) < 0.06);
  const flick = Float32Array.from(mask, (v, i) => (i % 3 === 0 ? 1 - v : v));
  const smoothed = temporalMatteSmooth(mask, flick, { keep: 0.8 });
  let closerToOriginal = 0;
  for (let i = 0; i < mask.length; i += 1) if (Math.abs(smoothed[i] - mask[i]) < Math.abs(flick[i] - mask[i])) closerToOriginal += 1;
  assert.ok(closerToOriginal > mask.length * 0.25);
});

test('depth from matte puts the subject in front of the background', () => {
  const w = 32;
  const h = 32;
  const mask = new Float32Array(w * h);
  for (let y = 8; y < 24; y += 1) for (let x = 10; x < 22; x += 1) mask[y * w + x] = 1;
  const depth = depthFromMatte(mask, w, h);
  const subject = depthAt(depth, w, h, 16, 16);
  const background = depthAt(depth, w, h, 1, 1);
  assert.ok(subject < background, `${subject} < ${background}`);
  const stats = depthStats(depth);
  assert.ok(stats.min >= 0 && stats.max <= 1);
  const cues = depthFromCues(scene(w, h, [{ x: 16, y: 16, r: 5 }]), null, w, h);
  const combined = combineDepth(depth, cues, 0.6);
  assert.ok(combined.every((v) => v >= 0 && v <= 1));
});

test('circle of confusion grows away from the focal plane', () => {
  const onFocus = circleOfConfusion(0.4, { focus: 0.4 });
  const near = circleOfConfusion(0.2, { focus: 0.4 });
  const far = circleOfConfusion(0.9, { focus: 0.4 });
  assert.equal(onFocus, 0);
  assert.ok(near > 0 && far > 0);
  assert.ok(Number.isFinite(circleOfConfusion(0.5, { focus: 0.4, aperture: 1.4 })));
});

test('safe zones shrink the frame for vertical platforms', () => {
  const reels = safeRect('reels');
  const feed = safeRect('feed');
  assert.ok(reels.y0 > feed.y0);
  assert.ok(reels.y1 < feed.y1);
  assert.ok(reels.x1 < 1);
  const boxes = candidateBoxes('reels', { rows: 4, cols: 2 });
  assert.equal(boxes.length, 8);
  for (const b of boxes) {
    assert.ok(b.x0 >= reels.x0 - 1e-9 && b.x1 <= reels.x1 + 1e-9);
    assert.ok(b.y0 >= reels.y0 - 1e-9 && b.y1 <= reels.y1 + 1e-9);
  }
});

test('placement avoids salient regions and respects previous layout', () => {
  const w = 64;
  const h = 64;
  const gray = scene(w, h, [{ x: 32, y: 16, r: 8 }]);
  const sal = spectralResidual(gray, w, h, { size: 64 });
  const { box } = choosePlacement({ platform: 'reels', saliency: sal, preference: 0.7, rows: 6, cols: 3 });
  const insideBlob = box.y0 < 0.35 && box.y1 > 0.15 && box.x0 < 0.6 && box.x1 > 0.4;
  assert.equal(insideBlob, false);
  const a = scoreBox(box, { saliency: sal, preference: 0.7 });
  const bad = { x0: 0.25, y0: 0.15, x1: 0.75, y1: 0.3 };
  const b = scoreBox(bad, { saliency: sal, preference: 0.7 });
  assert.ok(a > b);
  const seq = layoutSequence([box, bad, box], { maxJumpsPerSecond: 1 });
  assert.equal(seq.length, 3);
});

test('adaptive text style keeps contrast against the plate', () => {
  const w = 32;
  const h = 32;
  const bright = new Float32Array(w * h).fill(0.9);
  const dark = new Float32Array(w * h).fill(0.08);
  const box = { x0: 0.2, y0: 0.2, x1: 0.8, y1: 0.8 };
  const onBright = adaptiveTextStyle(backgroundLuma(bright, w, h, box));
  const onDark = adaptiveTextStyle(backgroundLuma(dark, w, h, box));
  assert.ok(onBright.fill[0] < 0.2);
  assert.ok(onDark.fill[0] > 0.8);
  assert.ok(onBright.contrast > 3);
  assert.ok(eyeLineTarget({ y: 0.4, height: 0.5, empty: false }) < 0.4);
});
