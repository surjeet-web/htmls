import test from 'node:test';
import assert from 'node:assert/strict';
import { SHADERS } from '../src/gl/shaders.js';
import { checkShaderTypes, checkAllShaders, inferType, buildTypeTable } from '../tools/check-glsl-types.js';

test('no shader calls a builtin with an overload GLSL ES 3.00 does not define', () => {
  const problems = checkAllShaders(SHADERS);
  const detail = problems.map((p) => `${p.shader}: ${p.call}(${p.argTypes.join(', ')}) — ${p.snippet}`).join('\n');
  assert.deepEqual(problems, [], `mismatched builtin overloads:\n${detail}`);
});

test('the type checker rejects scalar-first max against a vector', () => {
  const bad = `#version 300 es
precision highp float;
uniform vec2 uZoom;
void main() { vec2 p = vec2(1.0); p /= max(0.0001, uZoom); }`;
  const problems = checkShaderTypes(bad, 'bad');
  assert.equal(problems.length, 1);
  assert.equal(problems[0].call, 'max');
  assert.deepEqual(problems[0].argTypes, ['float', 'vec2']);
});

test('the type checker accepts the corrected forms', () => {
  const good = `#version 300 es
precision highp float;
uniform vec2 uZoom;
uniform float uWeight;
void main() {
  vec2 p = vec2(1.0) / max(vec2(0.0001), uZoom);
  vec3 c = mix(vec3(0.0), vec3(1.0), uWeight);
  float d = max(0.0, uWeight);
  vec3 s = mix(vec3(0.0), vec3(1.0), vec3(uWeight));
  float st = step(0.5, uWeight);
  float e = clamp(uWeight, 0.0, 1.0);
  vec2 q = clamp(p, vec2(0.0), vec2(1.0));
  gl_FragColorCheck(d, s, st, e, q);
}`;
  assert.deepEqual(checkShaderTypes(good, 'good'), []);
});

test('the type checker flags mixed vector widths in same-type slots', () => {
  const bad = `#version 300 es
precision highp float;
uniform vec3 a;
uniform vec2 b;
void main() { vec3 c = mix(a, b, 0.5); }`;
  const problems = checkShaderTypes(bad, 'mixed');
  assert.ok(problems.length >= 1);
});

test('inference understands constructors, swizzles and user functions', () => {
  const source = `#version 300 es
precision highp float;
uniform vec3 v;
float helper(vec2 p) { return p.x; }
void main() {
  vec3 a = vec3(1.0);
  vec2 b = vec2(0.5, 0.5);
  float c = helper(b);
  vec3 d = v.zyx;
  vec4 t = vec4(a, 1.0);
}`;
  const env = buildTypeTable(source);
  assert.equal(env.types.get('v'), 'vec3');
  assert.equal(inferType('v.zyx', env), 'vec3');
  assert.equal(inferType('v.x', env), 'float');
  assert.equal(inferType('vec4(1.0)', env), 'vec4');
  assert.equal(inferType('0.25 * b.x', env), 'float');
  assert.equal(inferType('helper(b)', env), 'float');
  assert.equal(inferType('a * 2.0', env), 'vec3');
});
