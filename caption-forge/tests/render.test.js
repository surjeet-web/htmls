import test from 'node:test';
import assert from 'node:assert/strict';
import { buildCaptionPlan } from '../src/compose/plan.js';
import {
  buildLines, buildCaptionTimeline, packInstances, columnsFor, visibilitySplit,
  sceneDigest, glyphsForWord, applyWordMotion, DEFAULT_STYLE_STATE,
} from '../src/render/motion.js';
import { GLYPH_ATTRIBUTES } from '../src/render/renderer.js';
import { SHADERS } from '../src/gl/shaders.js';
import { MOTION_LIBRARY } from '../src/compose/plan.js';
import { STYLES } from '../src/styles/index.js';

const atlas = {
  measurer: () => (ch, px) => ({ advance: px * (ch === ' ' ? 0.3 : 'iltj.,'.includes(ch) ? 0.34 : 0.56), lsb: px * 0.05, rsb: px * 0.05 }),
  cell: (ch) => ({ u0: 0.01, v0: 0.2, u1: 0.09, v1: 0.4, ch }),
};

const SEGMENTS = [
  { text: 'Ever wonder how to make these viral captions', start: 0, end: 1.8, energy: 0.32, pitch: 210, pitchRange: 0.52 },
  { text: 'Well it is super easy', start: 1.9, end: 3.2, energy: 0.12, pitch: 140, pitchRange: 0.15 },
  { text: 'comment edit and I will send it to you', start: 3.3, end: 5.2, energy: 0.44, pitch: 245, pitchRange: 0.6 },
];

const plan = buildCaptionPlan({ segments: SEGMENTS, seed: 3 });
const lines = buildLines(plan, { atlas });

test('glyph instances line up with the vertex attribute contract', () => {
  const vertex = SHADERS.glyphVertex;
  for (const spec of GLYPH_ATTRIBUTES) {
    const re = new RegExp(`layout\\(location = ${spec.location}\\) in vec${spec.size} ${spec.name};`);
    assert.ok(re.test(vertex), `${spec.name} missing at location ${spec.location}`);
  }
  assert.match(vertex, /layout\(location = 0\) in vec2 aCorner;/);
});

test('lines carry geometry, word mapping and material ids', () => {
  assert.ok(lines.length >= 3);
  for (const line of lines) {
    assert.ok(line.glyphs.length > 0);
    assert.equal(line.glyphs.length, line.wordIndexForGlyph.length);
    assert.ok(STYLES[line.style]);
    assert.ok(Number.isInteger(line.materialId));
    assert.ok(line.u.style === line.materialId);
    for (const g of line.glyphs) {
      assert.ok(g.cell && Number.isFinite(g.px) && Number.isFinite(g.py));
      assert.ok(line.words[line.wordIndexForGlyph[line.glyphs.indexOf(g)] ?? 0]);
    }
    const maxWord = Math.max(...line.wordIndexForGlyph);
    assert.equal(maxWord, line.words.length - 1);
  }
});

test('timeline entry ramps opacity, staggers glyphs and exits', () => {
  const { timeline, state } = buildCaptionTimeline(lines, plan);
  assert.ok(timeline.trackCount > 20);
  const line = lines[0];
  timeline.sample(0);
  assert.ok(line.state.opacity <= 0.01);
  timeline.sample(0.35);
  const mid = line.glyphs.map((g) => g.opacity);
  assert.ok(mid.some((v) => v > 0.1));
  timeline.sample(line.end + 0.5);
  assert.ok(line.state.opacity < 0.05);
  assert.ok(state.zoom > 0);
  const digestA = sceneDigest(lines, state);
  timeline.sample(0.35);
  assert.notEqual(sceneDigest(lines, state), digestA);
});

test('word motions are applied per word and stay distinct', () => {
  const { timeline } = buildCaptionTimeline(lines, plan);
  const line = lines[0];
  const motions = line.words.map((w) => w.motion.id);
  if (line.words.length > 1) assert.ok(new Set(motions).size >= 2);
  const group = glyphsForWord(line, 0);
  assert.ok(group.length >= 1);
  const fresh = { ...DEFAULT_STYLE_STATE };
  void fresh;
  const local = { ...line, glyphs: group.map((g) => ({ ...g, dx: 0, dy: 0, opacity: 0 })) };
  const tl2 = buildCaptionTimeline([local], plan).timeline;
  tl2.sample(0.2);
  assert.ok(local.glyphs.some((g) => g.opacity > 0));
  const single = { ...line, glyphs: group, wordIndexForGlyph: group.map(() => 0) };
  assert.doesNotThrow(() => applyWordMotion(timeline, single, line.words[0], line.start));
});

test('instance packing is dense, ordered and complete', () => {
  const { timeline } = buildCaptionTimeline(lines, plan);
  timeline.sample(1.0);
  const packed = packInstances(lines);
  const visible = visibilitySplit(lines);
  const expected = [...visible.behind, ...visible.front].reduce((n, l) => n + l.glyphs.length, 0);
  assert.equal(packed.count, expected);
  assert.equal(packed.data.length, packed.count * 24);
  const cols = columnsFor(packed.data, packed.stride);
  assert.equal(cols.count, packed.count);
  for (const key of ['aCell', 'aQuad', 'aPos', 'aShape', 'aTint']) {
    assert.equal(cols[key].length, packed.count * 4);
  }
  for (let i = 0; i < packed.data.length; i += 1) assert.ok(Number.isFinite(packed.data[i]), `index ${i}`);
});

test('visibility split partitions by caption depth', () => {
  const { timeline } = buildCaptionTimeline(lines, plan);
  timeline.sample(1.0);
  const { behind, front } = visibilitySplit(lines);
  for (const l of behind) assert.ok(l.state.depth < 0.5);
  for (const l of front) assert.ok(l.state.depth >= 0.5);
  assert.equal(behind.length + front.length, lines.filter((l) => l.state.opacity > 0.002).length);
});

test('scene digest is stable and reacts to motion params', () => {
  const linesA = buildLines(plan, { atlas });
  const a = buildCaptionTimeline(linesA, plan);
  a.timeline.sample(0.6);
  const linesB = buildLines(plan, { atlas });
  const b = buildCaptionTimeline(linesB, plan);
  b.timeline.sample(0.6);
  assert.equal(sceneDigest(linesA, a.state), sceneDigest(linesB, b.state));
  assert.notEqual(
    sceneDigest([{ id: 'x', state: { a: 1 }, u: {}, glyphs: [] }], a.state),
    sceneDigest([{ id: 'x', state: { a: 2 }, u: {}, glyphs: [] }], a.state),
  );
});

test('every motion recipe maps onto the runtime glyph fields', () => {
  for (const [id, recipe] of Object.entries(MOTION_LIBRARY)) {
    assert.ok(recipe.ease, id);
    assert.ok(recipe.duration > 0, id);
    assert.ok(recipe.from && recipe.to, id);
    const keys = new Set([...Object.keys(recipe.from), ...Object.keys(recipe.to)]);
    assert.ok(keys.size > 0, id);
  }
});
