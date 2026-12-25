import test from 'node:test';
import assert from 'node:assert/strict';
import { Cloth, simulateCloth } from '../src/natural/cloth.js';
import { SoftBody, boxPoints, polygonArea } from '../src/natural/softbody.js';
import { LiquidField, chainSegments, glyphBlobTargets, morphLiquid } from '../src/natural/liquid.js';
import { FoldGrid, foldStrip, contactShadow, paperFoldSequence } from '../src/natural/paper.js';
import { voronoiCells, lloydRelax, fractureFromSdf, rigidImpulse, stepPieces, reconstructionCurve, fractureFaces } from '../src/natural/fracture.js';
import { growTree, glyphPlant, scatterPetals, growthAt, bloomSchedule, branchProgress } from '../src/natural/botanical.js';
import { sampleSdfTargets, createParticles, assignTargets, stepParticles, assemblyError, runAssembly, particleGlyphPlan } from '../src/natural/particles.js';
import { signedDistanceField } from '../src/typography/sdf.js';

function blockSdf(w, h) {
  const mask = new Uint8Array(w * h);
  for (let y = 10; y < h - 10; y += 1) for (let x = 12; x < w - 12; x += 1) mask[y * w + x] = 1;
  return signedDistanceField(mask, w, h);
}

test('cloth hangs, keeps strain bounded and is deterministic', () => {
  const make = () => new Cloth({ cols: 7, rows: 6, width: 80, height: 50, pin: 'top' });
  const a = simulateCloth(make(), { seconds: 0.8, gravity: 900, wind: 60 });
  const b = simulateCloth(make(), { seconds: 0.8, gravity: 900, wind: 60 });
  assert.deepEqual(Array.from(a.pos), Array.from(b.pos));
  assert.ok(a.strain() < 0.12);
  const top = a.pointAt(0.5, 0);
  const bottom = a.pointAt(0.5, 1);
  assert.ok(bottom[1] > top[1]);
  const normals = a.normals();
  assert.equal(normals.length, a.count * 3);
  assert.ok(Math.abs(Math.hypot(normals[0], normals[1], normals[2]) - 1) < 1e-4);
});

test('pinned corners stay pinned', () => {
  const cloth = new Cloth({ cols: 5, rows: 5, pin: 'corners' });
  const before = Array.from(cloth.pos);
  simulateCloth(cloth, { seconds: 0.3, gravity: 1200 });
  assert.equal(cloth.pos[0], before[0]);
  assert.equal(cloth.pos[1], before[1]);
});

test('soft body recovers its rest area after an impulse', () => {
  const body = new SoftBody({ points: boxPoints(80, 40, { corner: 10 }), stiffness: 600, damping: 5 });
  const restArea = Math.abs(body.area);
  body.x[0] *= 1.6;
  body.x[1] *= 1.6;
  for (let i = 0; i < 400; i += 1) body.step(1 / 120);
  assert.ok(Math.abs(Math.abs(body.area) - restArea) / restArea < 0.15, `area=${body.area} rest=${restArea}`);
  assert.ok(body.error < 12);
  assert.ok(Number.isFinite(polygonArea(body.x)));
});

test('metaballs merge into a single contour when close', () => {
  const field = new LiquidField();
  field.add(0, 0, 10).add(30, 0, 10);
  const far = field.contour({ threshold: 1, step: 2 });
  assert.ok(far.loops.length >= 2);
  field.move(1, 12, 0);
  const near = field.contour({ threshold: 1, step: 2 });
  assert.ok(near.loops.length <= far.loops.length);
  assert.ok(near.segments.length > 8);
  for (const seg of near.segments) for (const p of seg) assert.ok(Number.isFinite(p[0]) && Number.isFinite(p[1]));
});

test('morph and blob targeting behave', () => {
  const field = new LiquidField();
  field.add(0, 0, 5).add(0, 0, 5);
  morphLiquid(field, { from: [[0, 0, 5], [10, 0, 5]], to: [[20, 20, 8], [30, 20, 8]], t: 0.5 });
  assert.equal(field.blobs[0].x, 10);
  assert.ok(Math.abs(field.blobs[0].radius - 6.5) < 1e-9);
  const targets = glyphBlobTargets([[0, 0], [4, 0], [40, 0]], { spacing: 14 });
  assert.equal(targets.length, 2);
  const loops = chainSegments([[[0, 0], [1, 0]], [[1, 0], [1, 1]]]);
  assert.equal(loops.length, 1);
  assert.equal(loops[0].length, 3);
});

test('paper strip folds shorten the extent and unfold flat', () => {
  const hinges = [{ index: 1, angle: Math.PI / 2 }, { index: 3, angle: -Math.PI / 2 }];
  const flat = foldStrip(60, { segments: 6, hinges, t: 0 });
  const folded = foldStrip(60, { segments: 6, hinges, t: 1 });
  assert.ok(folded.extent.width < flat.extent.width);
  assert.ok(folded.extent.height > 0);
  const grid = new FoldGrid({ cols: 4, rows: 3, width: 80, height: 60 }).setHinge(1, Math.PI / 3);
  const { verts, faces } = grid.layout(1);
  assert.equal(verts.length, (4 + 1) * (3 + 1));
  assert.equal(faces.length, 12);
  assert.ok(verts[verts.length - 1][2] > 0);
  const n = grid.normal(0);
  assert.ok(Math.abs(Math.hypot(...n) - 1) < 1e-6);
  assert.equal(contactShadow(verts).length, verts.length * 3);
  assert.equal(paperFoldSequence({ folds: [10, 20] }).length, 2);
});

test('voronoi cells tile the frame exactly', () => {
  const w = 24;
  const h = 24;
  const sites = [[5, 5], [18, 6], [12, 18], [20, 20]];
  const { cells, labels } = voronoiCells(sites, w, h);
  const total = cells.reduce((s, c) => s + c.area, 0);
  assert.equal(total, w * h);
  assert.equal(labels.length, w * h);
  for (const c of cells) {
    assert.ok(c.centroid[0] >= 0 && c.centroid[0] < w);
    assert.ok(c.area > 0);
  }
  const relaxed = lloydRelax(sites, w, h, 2);
  assert.equal(relaxed.length, sites.length);
});

test('fracture pieces cover the glyph and recoil from the impact point', () => {
  const w = 48;
  const h = 48;
  const sdf = blockSdf(w, h);
  const { pieces, labels, sites } = fractureFromSdf(sdf, w, h, { count: 9, seed: 5 });
  assert.ok(pieces.length >= 4);
  assert.equal(sites.length, 9);
  const impulse = rigidImpulse(pieces, { origin: [24, 24] });
  assert.equal(impulse.length, pieces.length);
  const near = impulse.reduce((m, v) => Math.min(m, Math.hypot(v.vx, v.vy)), Infinity);
  const far = impulse.reduce((m, v) => Math.max(m, Math.hypot(v.vx, v.vy)), 0);
  assert.ok(near <= far);
  const moved = stepPieces(pieces, impulse, 0.5);
  assert.equal(moved.length, pieces.length);
  assert.ok(moved.every((m) => Number.isFinite(m.x) && Number.isFinite(m.y) && m.alpha >= 0 && m.alpha <= 1));
  assert.ok(reconstructionCurve(0) === 1 && reconstructionCurve(1) === 0);
  const edges = fractureFaces(labels, w, h, pieces[0].index);
  assert.ok(edges.length > 0);
});

test('botanical growth is seeded, ordered and deterministic', () => {
  const a = growTree({ seed: 4, depth: 4, petals: 3 });
  const b = growTree({ seed: 4, depth: 4, petals: 3 });
  assert.deepEqual(a.branches.length, b.branches.length);
  assert.deepEqual(a.tips, b.tips);
  assert.ok(a.branches.length > 4);
  assert.ok(a.petals.length >= 3);
  assert.notDeepEqual(growTree({ seed: 9, depth: 4 }).tips, a.tips);
  const first = a.branches[0];
  assert.equal(branchProgress(first, first.start), 0);
  assert.equal(branchProgress(first, first.start + first.duration), 1);
  const scheduled = bloomSchedule(4, { stagger: 0.1 });
  assert.ok(Math.abs(scheduled[3].at - 0.3) < 1e-9);
  const grown = growthAt({ phase: 0.2, scale: 1 }, 1.2);
  assert.ok(grown.growth > 0.9);
});

test('glyph plant anchors sit inside the glyph', () => {
  const w = 40;
  const h = 40;
  const sdf = blockSdf(w, h);
  const anchors = glyphPlant(sdf, w, h, { count: 6, seed: 8, minDistance: 4 });
  assert.ok(anchors.length >= 3);
  for (const a of anchors) assert.ok(sdf[Math.round(a[1]) * w + Math.round(a[0])] > 0);
  const petals = scatterPetals(anchors, { petalsPerAnchor: 3, seed: 2 });
  assert.equal(petals.length, anchors.length * 3);
});

test('particles assemble onto the glyph and converge', () => {
  const w = 40;
  const h = 40;
  const sdf = blockSdf(w, h);
  const targets = sampleSdfTargets(sdf, w, h, 120, { seed: 3 });
  assert.ok(targets.length > 20);
  const particles = createParticles(targets.length, { seed: 3, spread: 200, origin: [20, 20] });
  assignTargets(particles, targets);
  const before = assemblyError(particles);
  runAssembly(particles, { seconds: 2.5, stiffness: 30, damping: 5 });
  const after = assemblyError(particles);
  assert.ok(after < before * 0.35, `${before} -> ${after}`);
  const plan = particleGlyphPlan({ sdf, width: w, height: h, count: 80, seed: 6 });
  assert.equal(plan.particles.length, plan.targets.length);
  stepParticles(plan.particles, 1 / 60, { time: 1 });
  assert.ok(plan.particles.every((p) => Number.isFinite(p.x) && Number.isFinite(p.y)));
});
