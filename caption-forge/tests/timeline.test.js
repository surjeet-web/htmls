import test from 'node:test';
import assert from 'node:assert/strict';
import { Timeline } from '../src/core/timeline.js';
import { FrameClock, Playback, subframeTimes, frameCount, quantizeToGrid } from '../src/core/clock.js';

test('timeline interpolates between keyframes with easing', () => {
  const tl = new Timeline();
  const box = { x: 0, y: 10 };
  tl.to(box, { x: 100 }, { at: 0, duration: 1, ease: 'linear' });
  tl.sample(0);
  assert.equal(box.x, 0);
  tl.sample(0.5);
  assert.ok(Math.abs(box.x - 50) < 1e-6);
  tl.sample(1);
  assert.equal(box.x, 100);
  tl.sample(5);
  assert.equal(box.x, 100);
});

test('timeline is time-absolute and order independent', () => {
  const a = { v: 0 };
  const b = { v: 0 };
  const tl = new Timeline();
  tl.to(a, { v: 10 }, { at: 0, duration: 2 });
  tl.set(b, { v: 10 }, 2);
  tl.sample(1);
  assert.ok(a.v > 0 && a.v < 10);
  tl.sample(2);
  assert.equal(a.v, 10);
  assert.equal(b.v, 10);
  tl.sample(0);
  assert.equal(a.v, 0);
});

test('timeline supports arrays, colours and numeric strings', () => {
  const target = { color: [0, 0, 0], x: 5 };
  const tl = new Timeline();
  tl.to(target, { color: [1, 0.5, 0], x: '+=15' }, { at: 0, duration: 1, ease: 'linear' });
  tl.sample(0.5);
  assert.ok(Math.abs(target.color[1] - 0.25) < 1e-6);
  assert.ok(Math.abs(target.x - 12.5) < 1e-6);
});

test('stagger offsets per target deterministically', () => {
  const letters = Array.from({ length: 4 }, () => ({ x: 0 }));
  const tl = new Timeline();
  tl.fromTo(letters, { x: -40 }, { x: 0 }, { at: 0, duration: 1, ease: 'linear', stagger: 0.1 });
  tl.sample(0.05);
  assert.ok(Math.abs(letters[0].x + 38) < 1e-6);
  assert.ok(letters[0].x >= letters[3].x);
  assert.equal(letters[3].x, -40);
  tl.sample(0);
  tl.sample(1.4);
  for (const l of letters) assert.equal(l.x, 0);
});

test('nested uniform paths tween and snapshot', () => {
  const line = { u: { glow: 0, wave: 0 } };
  const tl = new Timeline();
  tl.to(line, { 'u.glow': 2 }, { at: 0, duration: 1, ease: 'linear' });
  tl.sample(0.25);
  assert.ok(Math.abs(line.u.glow - 0.5) < 1e-6);
  const snap = tl.snapshot();
  assert.ok(Object.values(snap).some((v) => Math.abs(v - 0.5) < 1e-3));
});

test('digest is stable across identical builds and changes with values', () => {
  const build = (to) => {
    const tl = new Timeline();
    const o = { x: 0 };
    tl.to(o, { x: to }, { at: 0, duration: 1, ease: 'linear' });
    tl.sample(0.5);
    return tl.digest();
  };
  assert.equal(build(100), build(100));
  assert.notEqual(build(100), build(101));
});

test('timeline reports end and keyframe counts', () => {
  const tl = new Timeline();
  tl.to({ a: 0 }, { a: 1 }, { at: 1, duration: 2 });
  assert.ok(Math.abs(tl.end - 3) < 1e-9);
  assert.equal(tl.trackCount, 1);
  assert.equal(tl.keyframeCount, 2);
});

test('frame clock enumerates exact frames for every export fps', () => {
  for (const fps of [30, 60, 90, 120]) {
    const clock = new FrameClock({ fps, duration: 3 });
    assert.equal(clock.frames, frameCount(3, fps));
    assert.equal([...clock].length, frameCount(3, fps));
    assert.ok(Math.abs(clock.timeOf(clock.frames - 1) - (clock.frames - 1) / fps) < 1e-9);
    assert.equal(clock.name(7), 'frame_00007.png');
  }
});

test('subframe sampling window honours shutter angle', () => {
  const times = subframeTimes(1, { subframes: 4, shutter: 180, fps: 60 });
  assert.equal(times.length, 4);
  const window = 0.5 / 60;
  assert.ok(Math.abs(times[0] - (1 - window / 2 + window / 8)) < 1e-9);
  assert.ok(times[1] > times[0]);
  assert.ok(times[3] < 1 + window / 2);
});

test('playback advances, loops and clamps', () => {
  const pb = new Playback({ duration: 2, loop: true });
  pb.advance(1);
  assert.equal(pb.time, 1);
  pb.advance(1.5);
  assert.ok(pb.time < 0.6);
  pb.pause();
  const frozen = pb.time;
  pb.advance(1);
  assert.equal(pb.time, frozen);
  pb.play();
  pb.seek(10);
  assert.equal(pb.time, 2);
  assert.equal(quantizeToGrid(0.0166, 60), 0.016666666666666666);
});
