import test from 'node:test';
import assert from 'node:assert/strict';
import { KEYWORDS, KEYWORD_GROUPS, keywordsBySystem, keywordCoverage } from '../src/app/keywords.js';
import { STYLES, STYLE_ORDER } from '../src/styles/index.js';
import { MATERIALS } from '../src/materials/palette.js';

test('all one hundred keywords are present exactly once', () => {
  assert.equal(KEYWORDS.length, 100);
  const numbers = KEYWORDS.map((k) => k.n).sort((a, b) => a - b);
  for (let i = 1; i <= 100; i += 1) assert.equal(numbers[i - 1], i);
  assert.equal(new Set(KEYWORDS.map((k) => k.term)).size, 100);
});

test('groups partition the keyword range', () => {
  assert.equal(KEYWORD_GROUPS.length, 10);
  const covered = [];
  for (const group of KEYWORD_GROUPS) {
    const [from, to] = group.range;
    assert.equal(to - from + 1, 10, group.id);
    for (let n = from; n <= to; n += 1) covered.push(n);
  }
  assert.deepEqual(covered.sort((a, b) => a - b), Array.from({ length: 100 }, (_, i) => i + 1));
});

test('every keyword points at a real system and implementation note', () => {
  const systems = new Set(KEYWORDS.map((k) => k.system));
  assert.ok(systems.size >= 8);
  for (const kw of KEYWORDS) {
    assert.ok(kw.term.length > 3, String(kw.n));
    assert.ok(kw.where.startsWith('src/') || kw.where.startsWith('vendor/'), `${kw.n} ${kw.where}`);
    assert.ok(kw.note.length > 20, `${kw.n} note too short`);
  }
  const coverage = keywordCoverage();
  assert.equal(coverage.total, 100);
  assert.equal(coverage.perSystem.reduce((s, p) => s + p.count, 0), 100);
  assert.ok(keywordsBySystem('camera').length >= 8);
});

test('style keyword references and materials resolve', () => {
  const valid = new Set(KEYWORDS.map((k) => k.n));
  for (const id of STYLE_ORDER) {
    const style = STYLES[id];
    assert.ok(MATERIALS[style.material], `${id} -> ${style.material}`);
    for (const n of style.keywords) assert.ok(valid.has(n), `${id} references ${n}`);
  }
  const referenced = new Set(STYLE_ORDER.flatMap((id) => STYLES[id].keywords));
  assert.ok(referenced.size >= 40, `only ${referenced.size} keywords surfaced by styles`);
});
