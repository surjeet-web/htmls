import test from 'node:test';
import assert from 'node:assert/strict';
import { installBrowserShim } from './support/browser-shim.js';

const shim = installBrowserShim();
const statusEl = shim.document.getElementById('status');

async function bootStudio() {
  await import('../src/app/main.js');
  for (let i = 0; i < 400; i += 1) {
    if (shim.window.__forge?.ready) return shim.window.__forge;
    await new Promise((resolve) => setTimeout(resolve, 5));
  }
  return shim.window.__forge ?? null;
}

const forge = await bootStudio();

test('studio module boots end to end against the browser shim', () => {
  assert.ok(forge, `window.__forge missing; status="${statusEl.textContent}"`);
  assert.equal(forge.ready, true);
  assert.deepEqual(forge.state.errors, [], `runtime errors: ${forge.state.errors.join(' | ')}`);
  assert.notEqual(statusEl.dataset.tone, 'error', `status reported an error: ${statusEl.textContent}`);
});

test('boot builds a caption plan with blocks and a finite duration', () => {
  const plan = forge.plan();
  assert.ok(plan, 'no plan');
  assert.ok(plan.blocks.length >= 3, `only ${plan.blocks.length} blocks`);
  assert.ok(plan.duration > 1);
  assert.ok(plan.frames > 30);
  for (const block of plan.blocks) {
    assert.ok(block.text.length > 0);
    assert.ok(block.words.length > 0);
    assert.ok(block.entry);
  }
  assert.ok(plan.variety.distinctWordMotions >= 2);
});

test('the scene renders at several times without throwing', () => {
  for (const t of [0, 0.35, 1.2, 3.1, 6.4]) {
    assert.doesNotThrow(() => forge.drawAt(Math.min(t, forge.plan().duration)), `drawAt ${t}`);
  }
  assert.equal(forge.state.renderer.metrics.frames > 0, true);
});

test('digests are stable across a rebuild and determinism check passes twice', () => {
  const first = forge.digest();
  forge.rebuild();
  assert.equal(forge.digest(), first, 'plan digest changed after an identical rebuild');
  const check = forge.verifyDeterminism();
  assert.equal(check.identical, true, `frame hashes differ: ${check.hashes.join(' / ')}`);
  const again = forge.verifyDeterminism();
  assert.equal(again.identical, true);
  assert.deepEqual(forge.state.errors, []);
});

test('style overrides and platform switches survive a rebuild', () => {
  assert.doesNotThrow(() => {
    forge.state.styleOverride = 'particleAssembly';
    forge.rebuild();
  });
  assert.equal(forge.plan().style, 'particleAssembly');
  assert.ok(forge.plan().blocks.every((b) => b.style === 'particleAssembly'));
  forge.state.styleOverride = 'liquidChrome';
  forge.rebuild();
  forge.drawAt(0.9);
  assert.deepEqual(forge.state.errors, []);
});

test('speech intelligence path produced prosody and aligned segments', () => {
  const state = forge.state;
  assert.ok(state.analysis, 'no audio analysis');
  assert.ok(state.analysis.energy.length > 10);
  assert.ok(state.analysis.times.length === state.analysis.energy.length);
  assert.ok(state.baseline.pitch > 40);
  assert.ok(state.segments.length >= 3);
  assert.ok(state.segments.some((s) => Array.isArray(s.wordTimes) && s.wordTimes.length > 0));
});
