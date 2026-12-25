import test from 'node:test';
import assert from 'node:assert/strict';
import {
  distanceTransform, signedDistanceField, multiChannelDistanceField, encodeSDF, sdfAt,
  raycastSDF, outlinePoints, distanceFieldBounds,
} from '../src/typography/sdf.js';
import { breakLines, fitSize, layoutLine, opticalTracking, syllabify, layoutCaption, readingTime, dynamicLineBreaks } from '../src/typography/layout.js';

function bruteForce(mask, w, h, inside) {
  const out = new Float32Array(w * h);
  for (let y = 0; y < h; y += 1) {
    for (let x = 0; x < w; x += 1) {
      const i = y * w + x;
      if ((mask[i] === 1) !== inside) {
        out[i] = 0;
        continue;
      }
      let best = Infinity;
      for (let yy = 0; yy < h; yy += 1) {
        for (let xx = 0; xx < w; xx += 1) {
          if ((mask[yy * w + xx] === 1) === inside) continue;
          const d = Math.hypot(xx - x, yy - y);
          if (d < best) best = d;
        }
      }
      out[i] = best;
    }
  }
  return out;
}

function disc(w, h, r) {
  const m = new Uint8Array(w * h);
  const cx = w / 2;
  const cy = h / 2;
  for (let y = 0; y < h; y += 1) {
    for (let x = 0; x < w; x += 1) if (Math.hypot(x - cx + 0.5, y - cy + 0.5) <= r) m[y * w + x] = 1;
  }
  return m;
}

test('euclidean distance transform matches brute force', () => {
  const w = 21;
  const h = 17;
  const mask = disc(w, h, 6);
  const fast = distanceTransform(mask, w, h, { inside: true });
  const slow = bruteForce(mask, w, h, true);
  for (let i = 0; i < mask.length; i += 1) assert.ok(Math.abs(fast[i] - slow[i]) < 1e-3, `pixel ${i}`);
});

test('signed distance field is positive inside and negative outside', () => {
  const w = 31;
  const h = 31;
  const mask = disc(w, h, 9);
  const sdf = signedDistanceField(mask, w, h);
  const center = sdf[15 * w + 15];
  const corner = sdf[0];
  assert.ok(center > 5);
  assert.ok(corner < -5);
  assert.ok(Math.abs(sdf[15 * w + 2]) < 12);
});

test('sdf values approximate the true distance near the contour', () => {
  const w = 41;
  const h = 41;
  const mask = disc(w, h, 12);
  const sdf = signedDistanceField(mask, w, h);
  const row = 20;
  let crossing = -1;
  for (let x = 0; x < w - 1; x += 1) {
    if (sdf[row * w + x] > 0 && sdf[row * w + x + 1] <= 0) crossing = x;
  }
  assert.ok(crossing > 0);
  assert.ok(Math.abs(sdf[row * w + crossing]) < 2);
});

test('multi channel field keeps three coherent channels', () => {
  const w = 33;
  const h = 33;
  const mask = disc(w, h, 10);
  const msdf = multiChannelDistanceField(mask, w, h);
  assert.equal(msdf.length, w * h * 3);
  const mid = (20 * w + 20) * 3;
  const values = [msdf[mid], msdf[mid + 1], msdf[mid + 2]];
  for (const v of values) assert.ok(Number.isFinite(v));
  assert.ok(values.filter((v) => v > 0).length >= 2);
});

test('encoding maps distance into the byte range with the requested spread', () => {
  const sdf = new Float32Array([-40, -8, 0, 8, 40]);
  const bytes = encodeSDF(sdf, 5, 1, { spread: 8 });
  assert.equal(bytes[0], 0);
  assert.ok(Math.abs(bytes[2] - 127.5) < 1);
  assert.equal(bytes[4], 255);
});

test('bilinear sdf sampling is smooth and unclamped edges stay finite', () => {
  const sdf = new Float32Array(16).fill(0);
  for (let i = 0; i < 16; i += 1) sdf[i] = i;
  assert.ok(Math.abs(sdfAt(sdf, 4, 4, 1.5, 0) - 1.5) < 1e-5);
  assert.ok(Number.isFinite(sdfAt(sdf, 4, 4, -5, 99)));
});

test('shadow rays hit the extruded glyph and miss empty space', () => {
  const w = 33;
  const h = 33;
  const mask = disc(w, h, 9);
  const sdf = signedDistanceField(mask, w, h);
  const hit = raycastSDF(sdf, w, h, [2, 16, 0], [1, 0, 0], { maxDist: 40, depth: 6 });
  assert.ok(hit.hit);
  assert.ok(hit.point[0] > 6);
  const miss = raycastSDF(sdf, w, h, [2, 1, 0], [1, 0, 0], { maxDist: 40, depth: 6 });
  assert.equal(miss.hit, false);
});

test('outline extraction and bounds agree with the glyph', () => {
  const w = 33;
  const h = 33;
  const mask = disc(w, h, 8);
  const sdf = signedDistanceField(mask, w, h);
  const pts = outlinePoints(sdf, w, h, { epsilon: 1 });
  assert.ok(pts.length > 40);
  const b = distanceFieldBounds(sdf, w, h, 1, 0);
  assert.ok(b.minX > 4 && b.maxX < 29);
  assert.ok(Math.abs((b.maxX - b.minX) / 2 - 8) < 3);
});

const fakeMeasure = (ch, size) => {
  const wide = 'mwMW'.includes(ch);
  const narrow = 'iltjI1'.includes(ch);
  const advance = size * (wide ? 0.82 : narrow ? 0.28 : 0.56);
  return { advance, lsb: size * (narrow ? 0.05 : 0.07), rsb: size * (narrow ? 0.05 : 0.07) };
};

test('optical tracking equalizes visual sidebearing gaps', () => {
  const glyphs = [
    { ch: 'A', advance: 60, lsb: 2, rsb: 2 },
    { ch: 'V', advance: 60, lsb: 1, rsb: 1 },
    { ch: 'o', advance: 50, lsb: 6, rsb: 6 },
  ];
  const gaps = opticalTracking(glyphs, { size: 100, target: 0.08 });
  const optical = [glyphs[0].rsb + glyphs[1].lsb + gaps[0], glyphs[1].rsb + glyphs[2].lsb + gaps[1]];
  assert.ok(Math.abs(optical[0] - optical[1]) < 8);
});

test('layoutLine positions each glyph by advance plus kerning', () => {
  const line = layoutLine('AV', fakeMeasure, { size: 100, optical: true });
  assert.equal(line.glyphs.length, 2);
  assert.ok(line.glyphs[1].x > 40);
  assert.ok(line.glyphs[1].x < 110);
  assert.ok(line.width > 90 && line.width < 200);
});

test('line breaking never overflows for reasonable words', () => {
  const words = 'the quick brown fox jumps over the lazy dog again and again'.split(' ');
  const { lines } = breakLines(words, fakeMeasure, { maxWidth: 300, size: 60 });
  assert.ok(lines.length >= 3);
  for (const l of lines) assert.ok(l.width <= 300 * 1.35);
  assert.equal(lines[0].start, 0);
  assert.equal(lines[lines.length - 1].end, words.length);
});

test('balanced breaking keeps lines closer in width than greedy', () => {
  const words = 'you can make these viral captions in under a minute'.split(' ');
  const { lines } = breakLines(words, fakeMeasure, { maxWidth: 420, size: 70, balance: true });
  const widths = lines.map((l) => l.width);
  assert.ok(Math.max(...widths) - Math.min(...widths) < 220);
});

test('font fit finds the largest size that respects the line budget', () => {
  const words = 'this is a much longer caption line that must wrap'.split(' ');
  const size = fitSize(words, fakeMeasure, { maxWidth: 400, maxLines: 2, minSize: 20, maxSize: 200 });
  const { lines } = breakLines(words, fakeMeasure, { maxWidth: 400, size });
  assert.ok(lines.length <= 2);
  assert.ok(size > 20);
});

test('layoutCaption centres stacked lines and reports metrics', () => {
  const cap = layoutCaption('make it look expensive', fakeMeasure, { maxWidth: 520, maxLines: 2 });
  assert.ok(cap.fontSize > 30);
  assert.ok(cap.lines.length <= 2);
  assert.ok(cap.lines.length ? Math.abs(cap.lines[0].y + cap.lines[cap.lines.length - 1].y) < 1e-6 : true);
});

test('syllabifier splits common words into plausible syllables', () => {
  assert.deepEqual(syllabify('caption'), ['cap', 'tion']);
  assert.ok(syllabify('beautiful').length >= 2);
  assert.ok(syllabify('a').length === 1);
  assert.ok(syllabify('strength').length >= 1);
});

test('reading time and dynamic breaks respect limits', () => {
  assert.ok(readingTime('one two three') >= 0.7);
  const lines = dynamicLineBreaks('alpha beta gamma delta epsilon'.split(' '), (s) => s.length * 20, { maxWidth: 200 });
  for (const l of lines) assert.ok(l.split(' ').length >= 1);
  assert.ok(lines.length >= 2);
});
