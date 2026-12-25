const COMPONENTS = { float: 1, int: 1, bool: 1, vec2: 2, vec3: 3, vec4: 4, ivec2: 2, ivec3: 3, ivec4: 4, bvec2: 2, bvec3: 3, bvec4: 4, mat2: 3, mat3: 4, mat4: 5, sampler2D: 0 };
const SCALARS = new Set(['float', 'int', 'bool']);
const VECTORS = new Set(['vec2', 'vec3', 'vec4']);

const ANY = 'any';
const GEN = 'gen';

const SIGNATURES = {
  max: [
    { args: [GEN, GEN], rule: 'same' },
    { args: [GEN, 'float'], rule: 'genfloat' },
  ],
  min: [
    { args: [GEN, GEN], rule: 'same' },
    { args: [GEN, 'float'], rule: 'genfloat' },
  ],
  clamp: [
    { args: [GEN, GEN, GEN], rule: 'same' },
    { args: [GEN, 'float', 'float'], rule: 'genfloat' },
  ],
  mix: [
    { args: [GEN, GEN, 'float'], rule: 'same' },
    { args: [GEN, GEN, GEN], rule: 'same' },
  ],
  step: [
    { args: ['float', GEN], rule: 'genfloat' },
    { args: [GEN, GEN], rule: 'same' },
  ],
  smoothstep: [
    { args: ['float', 'float', GEN], rule: 'genfloat' },
    { args: [GEN, GEN, GEN], rule: 'same' },
  ],
  pow: [{ args: [GEN, GEN], rule: 'same' }],
  mod: [
    { args: [GEN, 'float'], rule: 'genfloat' },
    { args: [GEN, GEN], rule: 'same' },
  ],
  dot: [{ args: [GEN, GEN], rule: 'same' }],
  cross: [{ args: ['vec3', 'vec3'], rule: 'exact' }],
  distance: [{ args: [GEN, GEN], rule: 'same' }],
  reflect: [{ args: [GEN, GEN], rule: 'same' }],
  reflect2: [],
  normalize: [{ args: [GEN], rule: 'genfloat' }],
  length: [{ args: [GEN], rule: 'genfloat' }],
  texture: [{ args: ['sampler2D', 'vec2'], rule: 'exact' }],
  textureLod: [{ args: ['sampler2D', 'vec2', 'float'], rule: 'exact' }],
  abs: [{ args: [ANY], rule: 'loose' }],
  floor: [{ args: [ANY], rule: 'loose' }],
  fract: [{ args: [ANY], rule: 'loose' }],
  exp: [{ args: [ANY], rule: 'loose' }],
  cos: [{ args: [ANY], rule: 'loose' }],
  sin: [{ args: [ANY], rule: 'loose' }],
  sqrt: [{ args: [ANY], rule: 'loose' }],
  atan: [{ args: [ANY], rule: 'loose' }],
  atan2: [{ args: [ANY, ANY], rule: 'loose' }],
  sign: [{ args: [ANY], rule: 'loose' }],
  ceil: [{ args: [ANY], rule: 'loose' }],
  round: [{ args: [ANY], rule: 'loose' }],
  exp2: [{ args: [ANY], rule: 'loose' }],
  log2: [{ args: [ANY], rule: 'loose' }],
  tan: [{ args: [ANY], rule: 'loose' }],
  asin: [{ args: [ANY], rule: 'loose' }],
  acos: [{ args: [ANY], rule: 'loose' }],
  radians: [{ args: [ANY], rule: 'loose' }],
  degrees: [{ args: [ANY], rule: 'loose' }],
  inversesqrt: [{ args: [ANY], rule: 'loose' }],
};

const RETURNS = {
  dot: 'float', length: 'float', distance: 'float', texture: 'vec4', textureLod: 'vec4',
  float: 'float', int: 'int', vec2: 'vec2', vec3: 'vec3', vec4: 'vec4',
  mat2: 'mat2', mat3: 'mat3', mat4: 'mat4', clamp: GEN, mix: GEN, max: GEN, min: GEN,
  step: GEN, smoothstep: GEN, pow: GEN, mod: GEN, normalize: GEN, abs: GEN, floor: GEN,
  fract: GEN, sin: GEN, cos: GEN, tan: GEN, exp: GEN, log: GEN, sqrt: GEN, sign: GEN,
  ceil: GEN, round: GEN, reflect: GEN, cross: 'vec3',
};

function strip(source) {
  return source
    .replace(/\/\*[\s\S]*?\*\//g, ' ')
    .replace(/\/\/[^\n]*/g, ' ')
    .replace(/#version[^\n]*\n/, '\n')
    .replace(/#[a-z]+[^\n]*\n/g, '\n');
}

function splitArgs(text) {
  const args = [];
  let depth = 0;
  let current = '';
  for (const ch of text) {
    if (ch === '(' || ch === '[') depth += 1;
    if (ch === ')' || ch === ']') depth -= 1;
    if (ch === ',' && depth === 0) {
      args.push(current.trim());
      current = '';
    } else {
      current += ch;
    }
  }
  if (current.trim()) args.push(current.trim());
  return args;
}

function swizzleType(base, swizzle) {
  const set = 'xyzwrgba'.includes(swizzle[0]) ? 'xyzwrgba' : null;
  if (!set) return null;
  const len = swizzle.length;
  if (len === 1) return 'float';
  if (len >= 2 && len <= 4) return `vec${len}`;
  return null;
}

export function buildTypeTable(source) {
  const types = new Map();
  const functions = new Map();
  const body = strip(source);
  const declRe = /\b(uniform|in|out|const|highp|mediump|lowp)?\s*\b(float|int|bool|vec2|vec3|vec4|ivec2|ivec3|ivec4|mat2|mat3|mat4|sampler2D)\s+([A-Za-z_]\w*)\s*(?:\[[^\]]*\])?\s*([=;,){])/g;
  let m;
  while ((m = declRe.exec(body))) {
    types.set(m[3], m[2]);
  }
  const fnRe = /\b(float|int|bool|void|vec2|vec3|vec4|mat2|mat3|mat4)\s+([A-Za-z_]\w*)\s*\(([^)]*)\)\s*\{/g;
  while ((m = fnRe.exec(body))) {
    const params = splitArgs(m[3])
      .map((p) => {
        const parts = p.replace(/\b(out|in|inout|const)\b/g, '').trim().split(/\s+/);
        return parts.length >= 2 ? parts[parts.length - 2] : parts[0];
      })
      .filter(Boolean);
    functions.set(m[2], { ret: m[1], params });
  }
  return { types, functions };
}

export function inferType(expr, env, depth = 0) {
  if (depth > 8) return 'unknown';
  let e = expr.trim();
  while (e.startsWith('(') && e.endsWith(')')) {
    const inner = e.slice(1, -1);
    if (splitArgs(inner).length === 1) e = inner.trim();
    else break;
  }
  if (!e) return 'unknown';
  if (/^-?\d*\.\d+(e-?\d+)?$/i.test(e) || /^-?\d+\.$/.test(e)) return 'float';
  if (/^-?\d+$/.test(e) || /^0x[0-9a-f]+$/i.test(e)) return 'int';
  if (e === 'true' || e === 'false') return 'bool';
  const swizzle = /\.([xyzwrgba]{1,4})$/.exec(e);
  if (swizzle) {
    const base = inferType(e.slice(0, e.length - swizzle[0].length), env, depth + 1);
    const t = swizzleType(base, swizzle[1]);
    if (t) return t;
  }
  const call = /^([A-Za-z_]\w*)\s*\(([\s\S]*)\)$/.exec(e);
  if (call) {
    const name = call[1];
    const args = splitArgs(call[2]);
    if (COMPONENTS[name] !== undefined && VECTORS.has(name)) {
      if (args.length === 1) {
        const inner = inferType(args[0], env, depth + 1);
        if (!inner || inner === 'unknown') return name;
        const hasSwizzle = /^[a-z]+\d/i;
        void hasSwizzle;
        return name;
      }
      return name;
    }
    if (name.startsWith('mat')) return name;
    if (name === 'float' || name === 'int' || name === 'bool') return name;
    const ret = RETURNS[name];
    if (ret && ret !== GEN) return ret;
    if (ret === GEN) {
      for (const a of args) {
        const t = inferType(a, env, depth + 1);
        if (VECTORS.has(t)) return t;
      }
      return 'float';
    }
    const fn = env.functions.get(name);
    if (fn) return fn.ret;
    return 'unknown';
  }
  if (e.startsWith('-') || e.startsWith('+') || e.startsWith('!')) return inferType(e.slice(1), env, depth + 1);
  const id = /^([A-Za-z_]\w*)$/.exec(e);
  if (id) return env.types.get(id[1]) ?? 'unknown';
  const matVec = /(\w+)\s*\*\s*([A-Za-z_]\w*)/.exec(e);
  if (matVec) {
    const a = inferType(matVec[1], env, depth + 1);
    const b = inferType(matVec[2], env, depth + 1);
    if (a.startsWith('mat') && VECTORS.has(b)) return b;
    if (VECTORS.has(a)) return a;
    if (a !== 'unknown' && b !== 'unknown') return COMPONENTS[a] >= COMPONENTS[b] ? a : b;
  }
  const tokens = e.split(/[+\-*/]/).map((s) => s.trim()).filter(Boolean);
  let widest = 'unknown';
  for (const token of tokens) {
    const t = inferType(token, env, depth + 1);
    if (!t || t === 'unknown') continue;
    if (widest === 'unknown' || (COMPONENTS[t] ?? 0) > (COMPONENTS[widest] ?? 0)) widest = t;
  }
  return widest;
}

function compatible(expected, actual) {
  if (expected === ANY) return true;
  if (actual === 'unknown') return true;
  if (expected === GEN) return SCALARS.has(actual) ? actual === 'float' || actual === 'int' : true;
  if (expected === 'float') return actual === 'float' || actual === 'int';
  if (expected === 'vec2') return actual === 'vec2';
  return expected === actual;
}

export function checkShaderTypes(source, name = 'shader') {
  const problems = [];
  const env = buildTypeTable(source);
  const body = strip(source);
  const callRe = /\b([A-Za-z_]\w*)\s*\(/g;
  let m;
  while ((m = callRe.exec(body))) {
    const fn = m[1];
    if (fn === 'if' || fn === 'for' || fn === 'while' || fn === 'switch' || fn === 'return') continue;
    const sigs = SIGNATURES[fn];
    if (!sigs) continue;
    const open = m.index + m[0].length - 1;
    let depth = 0;
    let end = open;
    for (let i = open; i < body.length; i += 1) {
      if (body[i] === '(') depth += 1;
      if (body[i] === ')') {
        depth -= 1;
        if (depth === 0) {
          end = i;
          break;
        }
      }
    }
    const argText = body.slice(open + 1, end);
    const args = splitArgs(argText);
    const argTypes = args.map((a) => inferType(a, env));
    const ok = sigs.some((sig) => {
      if (sig.args.length !== args.length) return false;
      if (!sig.args.every((want, i) => compatible(want, argTypes[i]))) return false;
      if (sig.rule === 'same') {
        const genSizes = argTypes
          .map((t, i) => (sig.args[i] === GEN && t && t !== 'unknown' ? COMPONENTS[t] ?? -1 : null))
          .filter((v) => v !== null);
        if (new Set(genSizes).size > 1) return false;
      }
      return true;
    });
    if (!ok) {
      const context = body.slice(Math.max(0, m.index - 40), Math.min(body.length, end + 2)).replace(/\s+/g, ' ').trim();
      problems.push({ shader: name, call: fn, argTypes, snippet: context });
    }
  }
  return problems;
}

export function checkAllShaders(shaders) {
  const problems = [];
  for (const [name, source] of Object.entries(shaders)) problems.push(...checkShaderTypes(source, name));
  return problems;
}
