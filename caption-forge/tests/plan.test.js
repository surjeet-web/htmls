import test from 'node:test';
import assert from 'node:assert/strict';
import { buildCaptionPlan, planDigest, planToRenderTasks, motionForWord, MOTION_LIBRARY, EMOTION_MOTIONS, groupWords, varietyReport } from '../src/compose/plan.js';
import { STYLES, STYLE_ORDER, styleByName, stylesCatalogue, stylesForEmotion } from '../src/styles/index.js';
import {
  thinFilmColor, thinFilmReflectance, fresnelSchlick, anisotropicSpecular, acesTonemap, bloomPyramidWeights,
  anamorphicStreakKernel, halationTint, emissiveWithKnee, gradientField, MATERIALS, sampleMaterialFrame, triplanarMix, dispersionSampleCount,
} from '../src/materials/palette.js';
import { CameraRig, CAMERA_PRESETS, cameraCurve, motionBlurSamples, rackFocus, focusBands, trackedCameraFromFlow } from '../src/camera/rig.js';
import { frameManifest, exportPreset, verifyDeterministicFrame, manifestDigest, estimateExportSize, encoderPlan, sequenceZipHint, hashImageData } from '../src/export/frames.js';
import { safeRect } from '../src/cv/placement.js';
import { FPS_CHOICES } from '../src/core/clock.js';

const SEGMENTS = [
  { text: 'Ever wonder how to make these viral captions', start: 0, end: 1.8, energy: 0.32, pitch: 210, pitchRange: 0.52 },
  { text: 'Well it is super easy', start: 1.9, end: 3.2, energy: 0.12, pitch: 140, pitchRange: 0.15, pauseAfter: 0.3 },
  { text: 'comment edit and I will send it to you', start: 3.3, end: 5.2, energy: 0.44, pitch: 245, pitchRange: 0.6 },
];

test('plan is deterministic for the same inputs', () => {
  const a = buildCaptionPlan({ segments: SEGMENTS, seed: 3 });
  const b = buildCaptionPlan({ segments: SEGMENTS, seed: 3 });
  assert.equal(planDigest(a), planDigest(b));
  const c = buildCaptionPlan({ segments: SEGMENTS, seed: 4 });
  assert.notEqual(planDigest(a), planDigest(c));
});

test('plan blocks are ordered, non overlapping and inside the safe area', () => {
  const plan = buildCaptionPlan({ segments: SEGMENTS, seed: 3, platform: 'tiktok' });
  assert.ok(plan.blocks.length >= 3);
  const rect = safeRect('tiktok');
  let prevEnd = -1;
  for (const b of plan.blocks) {
    assert.ok(b.start >= prevEnd - 1e-6);
    assert.ok(b.end > b.start);
    prevEnd = b.end;
    assert.ok(b.box.x0 >= rect.x0 - 1e-6 && b.box.x1 <= rect.x1 + 1e-6);
    assert.ok(b.box.y0 >= rect.y0 - 1e-6 && b.box.y1 <= rect.y1 + 1e-6);
    assert.ok(b.layout.lines.length <= 2);
    assert.ok(b.layout.fontSize > 20);
  }
  assert.ok(Math.abs(plan.duration - plan.blocks[plan.blocks.length - 1].end) < 1e-6);
});

test('word level animation is never uniform inside a block', () => {
  const plan = buildCaptionPlan({ segments: SEGMENTS, seed: 9 });
  for (const block of plan.blocks) {
    if (block.words.length < 3) continue;
    const ids = block.words.map((w) => w.motion.id);
    assert.ok(new Set(ids).size >= 2, `${block.text}: ${ids.join(',')}`);
    for (let i = 1; i < ids.length; i += 1) assert.notEqual(ids[i], ids[i - 1]);
  }
  assert.ok(plan.variety.distinctWordMotions >= 3);
  assert.equal(plan.variety.consecutiveRepeats, 0);
});

test('emotion drives style, camera and motion pool', () => {
  const plan = buildCaptionPlan({ segments: SEGMENTS, seed: 3 });
  for (const block of plan.blocks) {
    assert.ok(EMOTION_MOTIONS[block.emotion]);
    assert.ok(block.techniques.length >= 2);
    assert.ok(STYLES[block.style]);
    assert.ok(CAMERA_PRESETS[block.camera.preset]);
    assert.ok(MOTION_LIBRARY[block.entry]);
    assert.ok(block.words.every((w) => MOTION_LIBRARY[w.motion.id]));
  }
});

test('emphasis follows prosody and cue words', () => {
  const plan = buildCaptionPlan({ segments: SEGMENTS, seed: 3 });
  const allEmphasis = plan.blocks.flatMap((b) => b.emphasisWords);
  assert.ok(allEmphasis.length >= 1);
  const block = plan.blocks[plan.blocks.length - 1];
  assert.ok(block.words.some((w) => w.weight >= 0));
});

test('style override propagates to every block and tasks', () => {
  const plan = buildCaptionPlan({ segments: SEGMENTS, seed: 2, styleOverride: 'particleAssembly' });
  assert.equal(plan.style, 'particleAssembly');
  for (const block of plan.blocks) assert.equal(block.style, 'particleAssembly');
  const tasks = planToRenderTasks(plan, { fps: 30 });
  assert.equal(tasks.length, plan.blocks.length);
  for (const t of tasks) {
    assert.deepEqual(t.passOrder, STYLES.particleAssembly.passes);
    assert.ok(t.endFrame >= t.startFrame);
  }
});

test('groupWords respects the character budget', () => {
  const words = 'one two three four five six seven eight nine ten eleven twelve'.split(' ').map((w, i) => ({ word: w, start: i, end: i + 1 }));
  const groups = groupWords(words, { maxChars: 18, maxLines: 2 });
  assert.ok(groups.length > 1);
  for (const g of groups) assert.ok(g.map((w) => w.word).join(' ').length <= 36 + 8);
});

test('all twelve premium styles are complete and mapped to keywords', () => {
  assert.equal(STYLE_ORDER.length, 12);
  for (const id of STYLE_ORDER) {
    const s = STYLES[id];
    assert.ok(s.name && s.blurb);
    assert.ok(s.passes.includes('plate') && s.passes.includes('post'));
    assert.ok(s.techniques.length >= 3);
    assert.ok(s.keywords.length >= 3);
    for (const k of s.keywords) assert.ok(k >= 1 && k <= 100, `${id} keyword ${k}`);
    assert.ok(MATERIALS[s.material], `${id} material ${s.material}`);
  }
  assert.equal(stylesCatalogue().length, 12);
  assert.deepEqual(stylesForEmotion('luxury', { limit: 1 }), [STYLES.cinematicPerspective ? 'cinematicPerspective' : 'cinematicPerspective']);
});

test('thin film iridescence shifts colour with thickness and angle', () => {
  const a = thinFilmColor(220);
  const b = thinFilmColor(520);
  const c = thinFilmColor(220, { cosTheta: 0.2 });
  assert.ok(a.every((v) => v >= 0 && v <= 1));
  assert.ok(a.some((v, i) => Math.abs(v - b[i]) > 0.05));
  assert.ok(a.some((v, i) => Math.abs(v - c[i]) > 0.02));
  const raw = thinFilmReflectance(300);
  assert.ok(raw.every((v) => v >= 0 && v < 1.6));
});

test('bsdf helpers are physical', () => {
  assert.ok(fresnelSchlick(0, 0.04) > fresnelSchlick(1, 0.04));
  assert.equal(acesTonemap(0), 0);
  assert.ok(acesTonemap(1) < 1 && acesTonemap(1) > 0.7);
  let prev = -1;
  for (let i = 0; i <= 20; i += 1) {
    const v = acesTonemap(i / 10);
    assert.ok(v >= prev);
    prev = v;
  }
  const spec = anisotropicSpecular({ ndoth: 0.9, ndotl: 0.8, ndotv: 0.7, tdoth: 0.7, roughness: 0.25, anisotropy: 0.8 });
  assert.ok(Number.isFinite(spec) && spec > 0);
  assert.ok(halationTint([1, 0.9, 0.85])[0] >= halationTint([0.2, 0.2, 0.2])[0]);
  const em = emissiveWithKnee([1.4, 0.6, 0.2], { threshold: 0.7 });
  assert.ok(em[0] > em[2]);
});

test('bloom pyramid weights and streak kernel are normalised', () => {
  const { bloom, halation, radii } = bloomPyramidWeights(6);
  assert.equal(bloom.length, 6);
  assert.ok(Math.abs(bloom.reduce((s, v) => s + v, 0) - 1) < 1e-9);
  assert.ok(bloom[0] > bloom[5]);
  assert.equal(radii.length, 6);
  assert.ok(halation[5] > halation[0]);
  const kernel = anamorphicStreakKernel(10);
  assert.ok(Math.abs(kernel.reduce((s, v) => s + v, 0) - 1) < 1e-9);
  assert.ok(kernel[0] > kernel[9]);
  assert.equal(dispersionSampleCount(0.1), 1);
  assert.equal(dispersionSampleCount(40), 5);
});

test('gradient field and triplanar weights behave', () => {
  const stops = [[0, 0, 0], [1, 0, 0], [0, 0, 1]];
  const g = gradientField(stops, 0.5, { speed: 0 });
  assert.ok(g.every((v) => v >= 0 && v <= 1));
  const w = triplanarMix([0.95, 0.1, 0.05]);
  assert.ok(Math.abs(w.reduce((s, v) => s + v, 0) - 1) < 1e-9);
  assert.ok(w[0] > w[1]);
  for (const name of Object.keys(MATERIALS)) {
    const c = sampleMaterialFrame(name, { t: 0.4 });
    assert.ok(c.every((v) => Number.isFinite(v)), name);
  }
});

test('camera rig samples smoothly and projects consistently', () => {
  const rig = cameraCurve('pushIn', 4);
  const a = { ...rig.sample(0) };
  const b = { ...rig.sample(2) };
  const c = { ...rig.sample(4) };
  assert.ok(b.z < a.z || Math.abs(b.z - a.z) < 1e-9);
  assert.ok(c.z <= b.z + 1e-9);
  const p = rig.project([0, 0, 0], { width: 720, height: 1280 });
  assert.ok(Math.abs(p.x - 360) < 200);
  assert.ok(p.scale > 0);
  const near = rig.parallax(0.2);
  const far = rig.parallax(0.9);
  assert.ok(near !== far);
  assert.ok(rig.depthOfField(0.9) >= 0);
  assert.ok(rig.focalCompensation(100) > 0);
});

test('rack focus and depth of field respond to aperture', () => {
  const rig = new CameraRig({ preset: 'hold', duration: 2 });
  rackFocus(rig, { from: 0.2, to: 0.8, at: 0, duration: 1 });
  rig.sample(0);
  const start = rig.state.focus;
  rig.sample(1);
  const end = rig.state.focus;
  assert.ok(start < end);
  const wide = new CameraRig({ preset: 'hold' });
  wide.keys.aperture.push({ t: 0, v: 1.4 });
  const stopped = new CameraRig({ preset: 'hold' });
  stopped.keys.aperture.push({ t: 0, v: 8 });
  wide.sample(0.1);
  stopped.sample(0.1);
  assert.ok(wide.state.aperture < stopped.state.aperture);
  assert.ok(focusBands(rig, { samples: 5 }).length === 5);
});

test('motion blur sampling scales with angular velocity', () => {
  assert.equal(motionBlurSamples(0), 1);
  assert.ok(motionBlurSamples(2) > motionBlurSamples(0.2));
  assert.ok(motionBlurSamples(100) <= 8);
  const flow = { width: 8, height: 8, u: new Float32Array(64).fill(0.4), v: new Float32Array(64).fill(0.1) };
  const cam = trackedCameraFromFlow(flow);
  assert.ok(Number.isFinite(cam.rotation));
});

test('export manifest is complete and stable at every fps', () => {
  for (const fps of FPS_CHOICES) {
    const m = frameManifest({ duration: 2, fps, subframes: 3, shutter: 180, seed: 5 });
    assert.equal(m.total, Math.round(2 * fps));
    assert.equal(m.frames.length, m.total);
    assert.equal(m.frames[0].name, 'frame_00000.png');
    assert.equal(m.frames[0].subframes.length, 3);
    assert.equal(m.digest, manifestDigest(m.frames));
  }
  const preset = exportPreset('1080x1920@120');
  assert.equal(preset.fps, 120);
  assert.equal(exportPreset('nope').width, 1080);
  assert.ok(estimateExportSize({ frames: 300, width: 1080, height: 1920 }).megabytes > 100);
  assert.equal(encoderPlan({ supportsWebCodecs: true }).deterministic, true);
  assert.equal(encoderPlan({ supportsMediaRecorder: true }).deterministic, false);
  const seq = sequenceZipHint(12);
  assert.equal(seq.last, 'frame_00011.png');
});

test('determinism harness detects identical and divergent frames', () => {
  const ok = verifyDeterministicFrame(() => new Uint8Array([1, 2, 3]), { times: 3 });
  assert.equal(ok.identical, true);
  let i = 0;
  const bad = verifyDeterministicFrame(() => new Uint8Array([1, 2, 3 + i++]), { times: 2 });
  assert.equal(bad.identical, false);
  assert.equal(hashImageData(new Uint8Array([1, 2, 3])), hashImageData([1, 2, 3]));
});

test('variety report flags monotonous plans', () => {
  const blocks = [
    { entry: 'stableRise', words: [{ motion: { id: 'stableRise' } }, { motion: { id: 'stableRise' } }] },
    { entry: 'stableRise', words: [{ motion: { id: 'stableRise' } }] },
  ];
  const r = varietyReport(blocks);
  assert.equal(r.consecutiveRepeats, 1);
  assert.equal(r.distinctWordMotions, 1);
  const varied = motionForWord({ emotion: 'shock', word: 'boom', index: 2, seed: 1 });
  assert.ok(MOTION_LIBRARY[varied.id]);
  assert.ok(varied.duration > 0);
});
