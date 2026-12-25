import { readFile } from 'node:fs/promises';
import { checkAllShaders } from './check-glsl-types.js';
import { SHADERS, UNIFORM_CONTRACTS } from '../src/gl/shaders.js';

const LEGACY = ['texture2D', 'gl_FragColor', 'gl_FragData', 'varying ', 'attribute ', 'textureCube'];

function braceBalance(source) {
  let depth = 0;
  for (const ch of source) {
    if (ch === '{') depth += 1;
    if (ch === '}') depth -= 1;
    if (depth < 0) return false;
  }
  return depth === 0;
}

function declared(source, kind) {
  const out = new Set();
  const re = new RegExp(`\\b${kind}\\s+(?:highp\\s+|mediump\\s+|lowp\\s+)?(?:\\w+\\s+)?(\\w+)\\s*;`, 'g');
  let m;
  while ((m = re.exec(source))) out.add(m[1]);
  const reArr = new RegExp(`\\b${kind}\\s+(?:highp\\s+)?(\\w+)\\s+\\w+\\s*\\[`, 'g');
  while ((m = reArr.exec(source))) out.add(m[1]);
  return out;
}

function used(source, prefix) {
  const out = new Set();
  const re = new RegExp(`\\b(${prefix}\\w+)\\b`, 'g');
  let m;
  while ((m = re.exec(source))) out.add(m[1]);
  return out;
}

const problems = [];
const report = [];

for (const [name, source] of Object.entries(SHADERS)) {
  if (!source.startsWith('#version 300 es')) problems.push(`${name}: missing #version 300 es`);
  if (!braceBalance(source)) problems.push(`${name}: unbalanced braces`);
  for (const legacy of LEGACY) {
    if (source.includes(legacy)) problems.push(`${name}: legacy GLSL token "${legacy}"`);
  }
  const uniforms = declared(source, 'uniform');
  const contract = UNIFORM_CONTRACTS[name];
  if (contract) {
    for (const u of contract) if (!uniforms.has(u)) problems.push(`${name}: declared contract uniform ${u} is missing`);
    for (const u of uniforms) if (!contract.includes(u)) problems.push(`${name}: uniform ${u} is not in the contract`);
  }
  const floatUniforms = new Set();
  const re = /uniform\s+(?:highp\s+)?float\s+(\w+)/g;
  let m;
  while ((m = re.exec(source))) floatUniforms.add(m[1]);
  report.push({
    name,
    lines: source.split('\n').length,
    uniforms: uniforms.size,
    floatUniforms: floatUniforms.size,
  });
}

const vs = SHADERS.glyphVertex;
const fs = SHADERS.glyph;
const vsOuts = [...used(vs, 'v')].filter((v) => new RegExp(`out\\s+\\w+\\s+${v}\\s*;`).test(vs));
const fsIns = [...used(fs, 'v')].filter((v) => new RegExp(`in\\s+\\w+\\s+${v}\\s*;`).test(fs));
for (const v of fsIns) {
  if (!vsOuts.includes(v)) problems.push(`glyph stage: fragment input ${v} has no vertex output`);
}
for (const v of vsOuts) {
  if (!fsIns.includes(v)) problems.push(`glyph stage: vertex output ${v} is unused by the fragment stage`);
}

const typeProblems = checkAllShaders(SHADERS);
for (const p of typeProblems) {
  problems.push(`${p.shader}: ${p.call}(${p.argTypes.join(', ')}) has no matching GLSL ES 3.00 overload -> ${p.snippet}`);
}

if (problems.length) {
  console.error(`shader check failed with ${problems.length} problem(s):`);
  for (const p of problems) console.error(` - ${p}`);
  process.exit(1);
}

console.log(`shader check ok: ${report.length} shaders`);
for (const r of report) console.log(`  ${r.name.padEnd(12)} ${String(r.lines).padStart(4)} lines  ${r.uniforms} uniforms`);

const rendererSource = await readFile(new URL('../src/render/renderer.js', import.meta.url), 'utf8');
const setKeys = new Set([...rendererSource.matchAll(/\b(u[A-Z][A-Za-z0-9]*)\s*:/g)].map((m) => m[1]));
const declaredAnywhere = new Set();
for (const source of Object.values(SHADERS)) {
  for (const u of declared(source, 'uniform')) declaredAnywhere.add(u);
}
const ghosts = [...setKeys].filter((key) => !declaredAnywhere.has(key));
if (ghosts.length) {
  console.error(`renderer sets uniforms no shader declares: ${ghosts.join(', ')}`);
  process.exit(1);
}

const samplers = new Set();
for (const source of Object.values(SHADERS)) {
  for (const m of source.matchAll(/uniform\s+sampler2D\s+(\w+)/g)) samplers.add(m[1]);
}
const unbound = [...samplers].filter((name) => !new RegExp(`\\b${name}\\s*:`).test(rendererSource));
if (unbound.length) {
  console.error(`texture samplers never bound by the renderer: ${unbound.join(', ')}`);
  process.exit(1);
}

const numeric = new Set();
for (const source of Object.values(SHADERS)) {
  for (const m of source.matchAll(/uniform\s+(?:highp\s+)?(?:float|vec2|vec3|vec4)\s+(\w+)/g)) numeric.add(m[1]);
}
const unset = [...numeric].filter((name) => !setKeys.has(name));
console.log(`builtin type audit ok: 0 mismatched overloads`);
console.log(`uniform audit ok: ${setKeys.size} uniforms wired, ${samplers.size} samplers bound, ${unset.length} declared defaults`);
if (unset.length) console.log(`  defaults in shader: ${unset.join(', ')}`);
