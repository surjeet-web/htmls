import test from 'node:test';
import assert from 'node:assert/strict';
import { readdir } from 'node:fs/promises';
import { join, relative } from 'node:path';

const ROOT = new URL('..', import.meta.url);
const REPO = new URL('../', import.meta.url);
const DOM_ONLY = new Set(['src/app/main.js', 'src/cv/segmenter.js', 'src/render/atlas.js']);

async function moduleFiles(dir, found = []) {
  for (const entry of await readdir(new URL(dir, ROOT), { withFileTypes: true })) {
    const path = join(dir.replace(/\/$/, ''), entry.name);
    if (entry.isDirectory()) await moduleFiles(`${path}/`, found);
    else if (entry.name.endsWith('.js')) found.push(path);
  }
  return found;
}

test('every engine module imports cleanly outside the browser', async () => {
  const files = await moduleFiles('src/');
  assert.ok(files.length >= 20, `only found ${files.length} modules`);
  const results = [];
  for (const file of files) {
    if (DOM_ONLY.has(file)) continue;
    const mod = await import(new URL(file, ROOT).href);
    const names = Object.keys(mod);
    assert.ok(names.length > 0, `${file} exports nothing`);
    for (const name of names) assert.notEqual(mod[name], undefined, `${file} exports undefined ${name}`);
    results.push({ file, exports: names.length });
  }
  assert.ok(results.length >= 18);
});

test('public entry points expose the expected API surface', async () => {
  const { CaptionRenderer } = await import('../src/render/renderer.js');
  assert.equal(typeof CaptionRenderer, 'function');
  const { GLCore } = await import('../src/gl/context.js');
  assert.equal(typeof GLCore, 'function');
  const { SHADERS, UNIFORM_CONTRACTS } = await import('../src/gl/shaders.js');
  assert.ok(Object.keys(SHADERS).length >= 9);
  assert.ok(Object.keys(UNIFORM_CONTRACTS).length >= 7);
  const { buildCaptionPlan, MOTION_LIBRARY } = await import('../src/compose/plan.js');
  assert.equal(typeof buildCaptionPlan, 'function');
  assert.ok(Object.keys(MOTION_LIBRARY).length >= 20);
  const { Timeline } = await import('../src/core/timeline.js');
  assert.equal(typeof Timeline, 'function');
  const { STYLES, STYLE_ORDER } = await import('../src/styles/index.js');
  assert.equal(STYLE_ORDER.length, 12);
  assert.equal(Object.keys(STYLES).length, 12);
});

test('package scripts point at files that exist', async () => {
  const { readFile } = await import('node:fs/promises');
  const pkg = JSON.parse(await readFile(new URL('package.json', REPO), 'utf8'));
  assert.equal(pkg.type, 'module');
  for (const [name, command] of Object.entries(pkg.scripts)) {
    assert.ok(command.length > 0, name);
    if (command.startsWith('node ')) {
      const target = command.split(' ')[1];
      if (target.endsWith('.js')) {
        const info = await readFile(new URL(target, REPO), 'utf8').catch(() => null);
        assert.ok(info, `script ${name} points at a missing file: ${target}`);
      }
    }
  }
});
