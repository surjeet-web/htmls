import test from 'node:test';
import assert from 'node:assert/strict';
import {
  clamp, lerp, smoothstep, cubicBezierEase, easing, steps as stepS, springEase, Spring, mulberry32,
  valueNoise2, fbm2, mat4, hexToRgb, rgbToHsl, hslToRgb, contrastRatio, catmullRomSample, median3,
} from '../src/core/math.js';

test('easing curves hit their endpoints and stay finite', () => {
  for (const [name, fn] of Object.entries(easing)) {
    assert.ok(Math.abs(fn(0)) < 1e-9, `${name}(0)`);
    assert.ok(Math.abs(fn(1) - 1) < 1e-9, `${name}(1)`);
    for (let i = 0; i <= 20; i += 1) assert.ok(Number.isFinite(fn(i / 20)), `${name} finite`);
  }
});

test('monotone easings stay monotone', () => {
  for (const name of ['sineOut', 'power2Out', 'expoOut', 'cubicInOut', 'quadIn']) {
    let prev = -Infinity;
    for (let i = 0; i <= 64; i += 1) {
      const v = easing[name](i / 64);
      assert.ok(v >= prev - 1e-9, `${name} monotone at ${i}`);
      prev = v;
    }
  }
});

test('cubic bezier ease in-out is symmetric and parametric', () => {
  const f = cubicBezierEase(0.42, 0, 0.58, 1);
  assert.ok(Math.abs(f(0.5) - 0.5) < 0.02);
  assert.equal(f(-1), 0);
  assert.equal(f(2), 1);
  assert.ok(f(0.25) < 0.3);
});

test('step easing quantizes', () => {
  const s = stepS(4);
  assert.equal(s(0.1), 0);
  assert.equal(s(0.3), 0.25);
  assert.equal(s(0.99), 0.75);
});

test('spring integrator converges to target without exploding', () => {
  const spring = new Spring({ stiffness: 180, damping: 20 });
  spring.reset(0);
  for (let i = 0; i < 600; i += 1) spring.step(1 / 120, 1);
  assert.ok(Math.abs(spring.x - 1) < 0.01);
  assert.ok(Math.abs(spring.v) < 0.05);
  assert.ok(spring.settled);
});

test('spring ease table is deterministic and ends at 1', () => {
  const a = springEase({ stiffness: 200, damping: 18 });
  const b = springEase({ stiffness: 200, damping: 18 });
  assert.equal(a(0.37), b(0.37));
  assert.ok(Math.abs(a(1) - 1) < 0.02);
});

test('seeded random is reproducible', () => {
  const r1 = mulberry32(42);
  const r2 = mulberry32(42);
  for (let i = 0; i < 8; i += 1) assert.equal(r1(), r2());
  assert.notEqual(mulberry32(1)(), mulberry32(2)());
});

test('noise and fbm stay inside the unit range', () => {
  for (let i = 0; i < 200; i += 1) {
    const v = valueNoise2(i * 0.37, i * 0.11);
    const f = fbm2(i * 0.37, i * 0.11, 5);
    assert.ok(v >= 0 && v <= 1);
    assert.ok(f >= 0 && f <= 1);
  }
});

test('mat4 compose applies rotation then translation', () => {
  const m = mat4.compose({ x: 100, y: 50, rz: Math.PI / 2, sx: 2, sy: 1 });
  const p = mat4.transformPoint(m, 1, 0);
  assert.ok(Math.abs(p[0] - 100) < 1e-4);
  assert.ok(Math.abs(p[1] - 52) < 1e-4);
});

test('colour conversions round trip', () => {
  for (const hex of ['#e0142e', '#0aa2ff', '#ffffff', '#123456']) {
    const rgb = hexToRgb(hex);
    const back = hslToRgb(rgbToHsl(rgb));
    for (let i = 0; i < 3; i += 1) assert.ok(Math.abs(back[i] - rgb[i]) < 1e-3, hex);
  }
});

test('contrast ratio matches WCAG reference values', () => {
  assert.ok(Math.abs(contrastRatio([1, 1, 1], [0, 0, 0]) - 21) < 0.1);
  assert.ok(Math.abs(contrastRatio([1, 1, 1], [1, 1, 1]) - 1) < 1e-9);
});

test('utility helpers behave', () => {
  assert.equal(clamp(5, 0, 1), 1);
  assert.equal(lerp(0, 10, 0.5), 5);
  assert.equal(smoothstep(0, 1, 2), 1);
  assert.equal(median3(5, 1, 3), 3);
  assert.ok(Number.isFinite(catmullRomSample([0, 1, 0, 1], 0.42)));
});
