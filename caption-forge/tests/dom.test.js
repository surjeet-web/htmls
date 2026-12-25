import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { checkImports } from '../tools/check-imports.js';

const REPO = new URL('../', import.meta.url);
const read = (path) => readFile(new URL(path, REPO), 'utf8');

test('every relative import resolves to a module that exports the named binding', async () => {
  const report = await checkImports(new URL('.', REPO).pathname);
  if (report.problems.length) {
    const detail = report.problems.map((p) => `${p.file} -> ${p.specifier}: ${p.kind} ${p.name}`).join('\n');
    assert.fail(`${report.problems.length} broken import(s):\n${detail}`);
  }
  assert.ok(report.files >= 25, `only ${report.files} modules scanned`);
  assert.ok(report.edges >= 40, `only ${report.edges} import edges scanned`);
});

test('every element id used by the studio exists in index.html', async () => {
  const html = await read('index.html');
  const script = await read('src/app/main.js');
  const ids = new Set([...html.matchAll(/\bid="([^"]+)"/g)].map((m) => m[1]));
  const used = new Set([...script.matchAll(/\$\('([^']+)'\)/g)].map((m) => m[1]));
  const missing = [...used].filter((id) => !ids.has(id));
  assert.deepEqual(missing, [], `main.js references unknown ids: ${missing.join(', ')}`);
  assert.ok(used.size >= 20, `only ${used.size} ids referenced`);
});

test('studio tab buttons pair with their panels', async () => {
  const html = await read('index.html');
  const buttons = new Set([...html.matchAll(/data-tab-btn="([^"]+)"/g)].map((m) => m[1]));
  const panels = new Set([...html.matchAll(/data-tab="([^"]+)"/g)].map((m) => m[1]));
  assert.ok(buttons.size >= 5);
  assert.deepEqual([...buttons].sort(), [...panels].sort());
  const active = [...html.matchAll(/data-tab="([^"]+)"([^>]*)>/g)].filter((m) => m[2].includes('active')).map((m) => m[1]);
  assert.equal(active.length, 1, 'exactly one panel must start active');
});

test('shader contract audit passes', async () => {
  const { execFile } = await import('node:child_process');
  const run = () => new Promise((resolve, reject) => {
    execFile(process.execPath, [new URL('tools/check-shaders.js', REPO).pathname], (error, stdout) => {
      if (error) reject(new Error(stdout || error.message));
      else resolve(stdout);
    });
  });
  const output = await run();
  assert.match(output, /shader check ok/);
  assert.match(output, /uniform audit ok/);
});

test('the studio exposes a content-hashed build stamp', async () => {
  const { BUILD } = await import('../src/app/build.js');
  assert.match(BUILD, /^[0-9a-f]{8}$/);
  const html = await read('index.html');
  assert.ok(html.includes(`src="src/app/main.js?v=${BUILD}"`), 'index.html entry must carry the build stamp');
  assert.ok(html.includes('id="build"'), 'header must show the build id');
  const script = await read('src/app/main.js');
  assert.ok(script.includes('BUILD'), 'main.js must import and display the build id');
});
