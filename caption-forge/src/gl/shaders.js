export const GLSL_NOISE = `
float hash11(float p) { p = fract(p * 0.1031); p *= p + 33.33; p *= p + p; return fract(p); }
float hash21(vec2 p) { vec3 p3 = fract(vec3(p.xyx) * 0.1031); p3 += dot(p3, p3.yzx + 33.33); return fract((p3.x + p3.y) * p3.z); }
vec2 hash22(vec2 p) { vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973)); p3 += dot(p3, p3.yzx + 33.33); return fract((p3.xx + p3.yz) * p3.zy); }
float vnoise(vec2 p) {
  vec2 i = floor(p); vec2 f = fract(p); vec2 u = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash21(i), hash21(i + vec2(1.0, 0.0)), u.x), mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), u.x), u.y);
}
float fbm(vec2 p) { float s = 0.0; float a = 0.5; for (int i = 0; i < 5; i++) { s += vnoise(p) * a; p *= 2.03; a *= 0.5; } return s; }
float cell(vec2 p, out vec2 id) { vec2 i = floor(p); vec2 f = fract(p); float d = 8.0; id = i; for (int y = -1; y <= 1; y++) { for (int x = -1; x <= 1; x++) { vec2 g = vec2(float(x), float(y)); vec2 o = hash22(i + g); float l = length(g + o - f); if (l < d) { d = l; id = i + g; } } } return d; }
`;

export const VS_FULLSCREEN = `#version 300 es
out vec2 vUv;
out vec2 vScreen;
void main() {
  vec2 p = vec2((gl_VertexID == 0) ? -1.0 : (gl_VertexID == 1) ? 3.0 : -1.0, (gl_VertexID == 2) ? 3.0 : -1.0);
  vUv = p * 0.5 + 0.5;
  vScreen = p;
  gl_Position = vec4(p, 0.0, 1.0);
}`;

export const VS_GLYPH = `#version 300 es
precision highp float;
layout(location = 0) in vec2 aCorner;
layout(location = 1) in vec4 aCell;
layout(location = 2) in vec4 aQuad;
layout(location = 3) in vec4 aPos;
layout(location = 4) in vec4 aShape;
layout(location = 5) in vec4 aTint;
uniform vec2 uResolution;
out vec2 vTex;
out vec2 vLocal;
out vec3 vTint;
out vec3 vTint2;
out float vOpacity;
out float vSeed;
out float vDepth;
void main() {
  vec2 corner = aCorner * 0.5 + 0.5;
  vTex = mix(aCell.xy, aCell.zw, corner);
  vec2 local = vec2(corner.x - 0.5, 0.5 - corner.y) * aQuad.zw;
  local *= vec2(aShape.x, aShape.y);
  float c = cos(aPos.w);
  float s = sin(aPos.w);
  vec2 rotated = vec2(c * local.x - s * local.y, s * local.x + c * local.y);
  vec2 pos = aPos.xy + aQuad.xy + rotated;
  vLocal = local;
  vTint = aTint.rgb;
  vTint2 = aTint.rgb * 0.45 + vec3(0.25, 0.18, 0.12);
  vOpacity = aShape.z;
  vSeed = aShape.w;
  vDepth = aPos.z;
  float persp = 1.0 - aPos.z / 2200.0;
  gl_Position = vec4(
    (pos.x / uResolution.x * 2.0 - 1.0) * persp,
    (1.0 - pos.y / uResolution.y * 2.0) * persp,
    clamp(aPos.z / 2000.0, -0.9, 0.9),
    persp
  );
}`;

export const FS_GLYPH = `#version 300 es
precision highp float;
in vec2 vTex;
in vec2 vLocal;
in vec3 vTint;
in vec3 vTint2;
in float vOpacity;
in float vSeed;
in float vDepth;
out vec4 outColor;
uniform sampler2D uAtlas;
uniform sampler2D uBackdrop;
uniform sampler2D uMatte;
uniform sampler2D uDepthMap;
uniform vec2 uResolution;
uniform float uTime;
uniform float uStyle;
uniform float uExtrude;
uniform float uBevel;
uniform float uOpacity;
uniform float uDepthSplit;
uniform float uOcclude;
uniform float uGoo;
uniform float uShatter;
uniform float uFold;
uniform float uParticles;
uniform float uShards;
uniform float uDispersion;
uniform float uIor;
uniform float uThickness;
uniform float uGlow;
uniform float uBlur;
uniform float uTracking;
uniform vec4 uBox;
uniform vec3 uAccent;
uniform float uSeed;
${GLSL_NOISE}
float median3(float r, float g, float b) { return max(min(r, g), min(max(r, g), b)); }

float msdf(vec2 uv, float spread) {
  float s = median3(texture(uAtlas, uv).r, texture(uAtlas, uv).g, texture(uAtlas, uv).b);
  return s - 0.5;
}

float coverage(vec2 uv, float aa) {
  float d = msdf(uv, 1.0) * 2.0;
  return clamp(0.5 + d / max(aa, 0.0001), 0.0, 1.0);
}

vec3 backdropAt(vec2 uv) {
  return texture(uBackdrop, vec2(uv.x, 1.0 - uv.y)).rgb;
}

vec3 spectral(float t, float phase) {
  float r = 0.5 + 0.5 * sin(6.2831 * (t + phase));
  float g = 0.5 + 0.5 * sin(6.2831 * (t + phase + 0.3333));
  float b = 0.5 + 0.5 * sin(6.2831 * (t + phase + 0.6666));
  return vec3(r, g, b);
}

vec3 thinFilm(float thickness, float cosTheta) {
  vec3 lambda = vec3(611.0, 549.0, 464.0);
  float path = 2.0 * uIor * thickness * sqrt(max(0.04, 1.0 - (1.0 - cosTheta * cosTheta) / (uIor * uIor)));
  vec3 phase = 4.0 * 3.14159 * path / lambda;
  return 0.5 + 0.5 * cos(phase);
}

vec3 materialColor(vec2 local, vec2 uv) {
  int style = int(uStyle + 0.5);
  vec2 q = local / max(1.0, uBevel * 40.0 + 24.0);
  float t = uTime + vSeed;
  if (style == 1) {
    vec3 grad = mix(vTint, vTint2, 0.5 + 0.5 * sin(t * 1.6 + local.x * 0.01));
    return grad * (1.0 + 0.6 * uGlow);
  }
  if (style == 2) {
    vec2 refracted = uv + normalize(local + 0.001) * 0.012 * uDispersion;
    vec3 bg = backdropAt(refracted);
    vec3 tinted = mix(bg, vTint, 0.18);
    float fres = pow(1.0 - abs(dot(normalize(vec3(local, 40.0)), vec3(0.0, 0.0, 1.0))), 2.0);
    return mix(tinted, thinFilm(uThickness, 0.7), fres * 0.6);
  }
  if (style == 3) {
    float brushed = fbm(vec2(local.x * 0.6, local.y * 0.02) + 4.0);
    vec3 base = mix(vTint * 0.55, vTint, brushed);
    return base * (0.7 + 0.6 * pow(1.0 - abs(q.y), 1.5));
  }
  if (style == 4) {
    float foil = fbm(q * 3.0 + vec2(t * 0.2, 0.0));
    vec3 gold = mix(vec3(0.55, 0.34, 0.05), vec3(1.0, 0.86, 0.42), foil);
    float sweep = smoothstep(0.35, 0.5, abs(fract(local.x * 0.002 - t * 0.25) - 0.5));
    return gold + sweep * 0.35;
  }
  if (style == 7) {
    float lines = step(0.5, fract(local.y * 0.5));
    float flick = 0.75 + 0.25 * sin(t * 47.0 + uSeed);
    return mix(vTint, vTint2, lines) * flick * 1.4;
  }
  if (style == 8) {
    float wob = fbm(q * 2.0 + t * 0.4);
    vec3 env = backdropAt(uv + vec2(0.0, (wob - 0.5) * 0.04));
    return mix(env * 1.3, vTint, 0.35);
  }
  if (style == 9) {
    return thinFilm(uThickness * (0.8 + 0.25 * sin(t * 1.2)), clamp(q.y * 0.5 + 0.5, 0.0, 1.0));
  }
  if (style == 10) {
    float fibre = fbm(vec2(local.x * 0.35, local.y * 1.6));
    return mix(vTint, vTint2, fibre) * (0.9 + 0.15 * fibre);
  }
  if (style == 11) {
    vec2 w = fract(local / 7.0);
    float weave = step(w.x, 0.5) * step(0.5, w.y) + step(0.5, w.x) * step(w.y, 0.5);
    return mix(vTint, vTint2, weave * 0.35) * (0.85 + 0.25 * fbm(q * 6.0));
  }
  if (style == 12) {
    float veins = smoothstep(0.46, 0.5, abs(fbm(q * 5.0 + t * 0.1) - 0.5));
    return mix(vTint, vTint2, veins) * (1.0 + 0.2 * sin(t + local.y * 0.02));
  }
  if (style == 13) {
    vec2 id;
    float d = cell(local / 9.0 + uSeed, id);
    float edge = smoothstep(0.0, 0.06, d);
    vec3 shard = mix(vTint, vTint2, hash21(id));
    return mix(shard, vec3(1.0), (1.0 - edge) * 0.6);
  }
  return vTint;
}

void main() {
  float aa = fwidth(vTex.x) * 2.0 + 0.0008;
  float alpha = coverage(vTex, aa);
  if (uGoo > 0.01) {
    float blur = uGoo * 0.045;
    float acc = 0.0;
    for (int i = 0; i < 8; i++) {
      float a = float(i) * 0.785;
      acc += coverage(vTex + vec2(cos(a), sin(a)) * blur, aa + blur * 2.0);
    }
    alpha = smoothstep(0.42, 0.58, (acc / 8.0) * 0.7 + alpha * 0.5);
  }
  if (uShatter > 0.01) {
    vec2 id;
    float d = cell(vLocal / 11.0 + uSeed * 3.1, id);
    float dir = hash21(id);
    vec2 offset = (hash22(id) - 0.5) * uShatter * 26.0;
    alpha *= coverage(vTex + offset / max(1.0, length(vLocal) + 8.0), aa);
    float dissolve = smoothstep(0.0, 0.3, d * 3.0 - uShatter);
    alpha *= dissolve;
  }
  if (uFold > 0.01) {
    float fold = smoothstep(0.0, 1.0, vLocal.y * 0.01 + 0.5);
    alpha *= mix(1.0, fold, uFold);
  }
  if (uParticles > 0.01) {
    float grain = hash21(vLocal * 0.9 + uSeed + uTime);
    alpha *= smoothstep(0.35, 0.65, grain * 0.8 + alpha * 0.5) * (1.0 - uParticles * 0.6) + alpha * uParticles * 0.4;
  }
  if (uShards > 0.01) {
    float m = smoothstep(0.2, 0.9, hash21(floor(vLocal / 6.0) + uSeed));
    alpha *= mix(1.0, m, uShards);
  }
  if (alpha < 0.008) discard;

  vec3 color = materialColor(vLocal, vTex);
  float fres = pow(1.0 - clamp(abs(vLocal.y) / max(1.0, uBox.w), 0.0, 1.0), 3.0);
  color += fres * uGlow * 0.35;

  if (uOcclude > 0.5) {
    float matte = texture(uMatte, vec2(gl_FragCoord.x / uResolution.x, 1.0 - gl_FragCoord.y / uResolution.y)).r;
    float subjectDepth = texture(uDepthMap, vec2(gl_FragCoord.x / uResolution.x, 1.0 - gl_FragCoord.y / uResolution.y)).r;
    float hidden = (1.0 - step(uDepthSplit, subjectDepth)) * matte;
    alpha *= (1.0 - hidden * 0.96);
  }

  if (uBlur > 0.01) {
    float acc = 0.0;
    for (int i = 0; i < 6; i++) {
      float a = float(i) * 1.047;
      acc += coverage(vTex + vec2(cos(a), sin(a)) * uBlur * 0.004, aa + uBlur * 0.01);
    }
    alpha = (acc / 6.0) * 0.6 + alpha * 0.55;
  }

  outColor = vec4(color * uOpacity * vOpacity, alpha * uOpacity * vOpacity);
}`;

export const FS_PLATE = `#version 300 es
precision highp float;
in vec2 vUv;
out vec4 outColor;
uniform sampler2D uPlate;
uniform sampler2D uMatte;
uniform sampler2D uDepthMap;
uniform float uSaturation;
uniform float uExposure;
uniform float uFocus;
uniform float uAperture;
uniform float uHasMatte;
uniform float uSubject;
uniform float uTime;
uniform vec2 uResolution;
uniform float uVignette;
uniform float uGrain;
uniform vec2 uZoom;
uniform float uRotate;
uniform float uPanX;
uniform float uPanY;
${GLSL_NOISE}
vec2 transform(vec2 uv) {
  vec2 p = uv - 0.5;
  float c = cos(uRotate); float s = sin(uRotate);
  p = mat2(c, -s, s, c) * p;
  p /= max(vec2(0.0001), uZoom);
  return clamp(p + 0.5 + vec2(uPanX, uPanY), 0.0, 1.0);
}
vec3 grade(vec3 c) {
  float l = dot(c, vec3(0.299, 0.587, 0.114));
  c = mix(vec3(l), c, uSaturation);
  c = c * (1.0 + uExposure) + uExposure * 0.08;
  c = pow(max(c, 0.0), vec3(0.98, 1.0, 1.03));
  return c;
}
void main() {
  vec2 uv = transform(vec2(vUv.x, 1.0 - vUv.y));
  vec2 texel = 1.0 / uResolution;
  float blur = abs(uFocus) * 3.5 / max(0.2, uAperture);
  vec3 c = vec3(0.0);
  if (blur > 0.15) {
    float total = 0.0;
    for (int i = -2; i <= 2; i++) {
      for (int j = -2; j <= 2; j++) {
        float w = exp(-float(i * i + j * j) / 4.0);
        c += texture(uPlate, uv + vec2(float(i), float(j)) * texel * blur).rgb * w;
        total += w;
      }
    }
    c /= total;
  } else {
    c = texture(uPlate, uv).rgb;
  }
  c = grade(c);
  if (uHasMatte > 0.5) {
    float subjectNear = texture(uDepthMap, uv).r;
    if (subjectNear < 0.55) {
      vec2 ca = normalize(uv - 0.5 + 0.0001) * blur * texel * 6.0;
      c.r = texture(uPlate, uv + ca).r;
      c.b = texture(uPlate, uv - ca).b;
    }
  }
  vec2 v = uv - 0.5;
  c *= 1.0 - uVignette * dot(v, v) * 0.9;
  c += (hash21(uv * 512.0 + uTime) - 0.5) * uGrain;
  float matte = texture(uMatte, uv).r;
  if (uSubject > 0.5) {
    outColor = vec4(max(c, 0.0) * matte, matte);
    return;
  }
  outColor = vec4(max(c, 0.0), 1.0);
}`;

export const FS_DOWN = `#version 300 es
precision highp float;
in vec2 vUv;
out vec4 outColor;
uniform sampler2D uTex;
uniform vec2 uTexel;
uniform float uThreshold;
uniform float uKnee;
uniform float uPrefilter;
${GLSL_NOISE}
vec3 prefilter(vec3 c) {
  float br = max(c.r, max(c.g, c.b));
  float soft = clamp(br - uThreshold + uKnee, 0.0, 2.0 * uKnee);
  soft = soft * soft / (4.0 * uKnee + 0.0001);
  float contrib = max(soft, br - uThreshold) / max(br, 0.0001);
  return c * contrib;
}
void main() {
  vec2 t = uTexel;
  vec3 a = texture(uTex, vUv + t * vec2(-1.0, -1.0)).rgb;
  vec3 b = texture(uTex, vUv + t * vec2(1.0, -1.0)).rgb;
  vec3 c = texture(uTex, vUv + t * vec2(-1.0, 1.0)).rgb;
  vec3 d = texture(uTex, vUv + t * vec2(1.0, 1.0)).rgb;
  vec3 e = texture(uTex, vUv).rgb;
  vec3 f = texture(uTex, vUv + t * vec2(-2.0, 0.0)).rgb;
  vec3 g = texture(uTex, vUv + t * vec2(2.0, 0.0)).rgb;
  vec3 h = texture(uTex, vUv + t * vec2(0.0, -2.0)).rgb;
  vec3 i = texture(uTex, vUv + t * vec2(0.0, 2.0)).rgb;
  vec3 col = e * 0.25 + (a + b + c + d) * 0.125 + (f + g + h + i) * 0.0625;
  if (uPrefilter > 0.5) col = prefilter(col);
  outColor = vec4(col, 1.0);
}`;

export const FS_UP = `#version 300 es
precision highp float;
in vec2 vUv;
out vec4 outColor;
uniform sampler2D uTex;
uniform vec2 uTexel;
uniform float uWeight;
void main() {
  vec2 t = uTexel;
  vec3 a = texture(uTex, vUv + t * vec2(-1.0, 1.0)).rgb;
  vec3 b = texture(uTex, vUv + t * vec2(0.0, 1.0)).rgb;
  vec3 c = texture(uTex, vUv + t * vec2(1.0, 1.0)).rgb;
  vec3 d = texture(uTex, vUv + t * vec2(-1.0, 0.0)).rgb;
  vec3 e = texture(uTex, vUv).rgb;
  vec3 f = texture(uTex, vUv + t * vec2(1.0, 0.0)).rgb;
  vec3 g = texture(uTex, vUv + t * vec2(-1.0, -1.0)).rgb;
  vec3 h = texture(uTex, vUv + t * vec2(0.0, -1.0)).rgb;
  vec3 i = texture(uTex, vUv + t * vec2(1.0, -1.0)).rgb;
  vec3 col = e * 4.0 + (b + d + f + h) * 2.0 + (a + c + g + i);
  outColor = vec4(col / 16.0 * uWeight, 1.0);
}`;

export const FS_STREAK = `#version 300 es
precision highp float;
in vec2 vUv;
out vec4 outColor;
uniform sampler2D uTex;
uniform vec2 uTexel;
uniform float uLength;
uniform float uFalloff;
void main() {
  vec3 sum = vec3(0.0);
  float weight = 0.0;
  for (int i = 1; i <= 12; i++) {
    float f = float(i);
    if (f > uLength) break;
    float w = pow(uFalloff, f);
    sum += texture(uTex, vUv + vec2(uTexel.x * f * 1.5, 0.0)).rgb * w;
    sum += texture(uTex, vUv - vec2(uTexel.x * f * 1.5, 0.0)).rgb * w;
    weight += w * 2.0;
  }
  outColor = vec4(sum / max(weight, 0.0001), 1.0);
}`;

export const FS_POST = `#version 300 es
precision highp float;
in vec2 vUv;
out vec4 outColor;
uniform sampler2D uScene;
uniform sampler2D uBloom;
uniform sampler2D uStreak;
uniform vec2 uResolution;
uniform float uTime;
uniform float uBloomStrength;
uniform float uHalation;
uniform float uStreakStrength;
uniform float uDispersion;
uniform float uGrain;
uniform float uVignette;
uniform float uExposure;
uniform float uSaturation;
uniform float uMotionBlur;
uniform float uSeed;
${GLSL_NOISE}
vec3 aces(vec3 x) {
  float a = 2.51; float b = 0.03; float c = 2.43; float d = 0.59; float e = 0.14;
  return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}
void main() {
  vec2 uv = vUv;
  vec2 dir = (vec2(0.5) - uv) * (uMotionBlur * 0.06);
  vec3 c = vec3(0.0);
  float total = 0.0;
  for (int i = 0; i < 8; i++) {
    float f = float(i) / 7.0;
    float w = 1.0 - f * 0.6;
    vec2 suv = uv + dir * f;
    c += texture(uScene, suv).rgb * w;
    total += w;
  }
  c /= total;
  if (uDispersion > 0.001) {
    vec2 off = normalize(uv - 0.5) * uDispersion * 0.004;
    c.r = texture(uScene, uv + off).r;
    c.b = texture(uScene, uv - off).b;
  }
  vec3 bloom = texture(uBloom, uv).rgb;
  vec3 streak = texture(uStreak, uv).rgb;
  c += bloom * uBloomStrength;
  c += streak * uStreakStrength;
  vec3 hal = bloom * vec3(1.0, 0.45, 0.32);
  c += hal * uHalation * 0.6;
  c *= uExposure;
  c = aces(c);
  float l = dot(c, vec3(0.299, 0.587, 0.114));
  c = mix(vec3(l), c, uSaturation);
  vec2 v = uv - 0.5;
  c *= 1.0 - uVignette * dot(v, v) * 1.1;
  c += (hash21(uv * 1024.0 + uTime + uSeed) - 0.5) * uGrain;
  outColor = vec4(c, 1.0);
}`;

export const FS_MIX = `#version 300 es
precision highp float;
in vec2 vUv;
out vec4 outColor;
uniform sampler2D uA;
uniform sampler2D uB;
uniform float uWeight;
void main() {
  outColor = mix(texture(uA, vUv), texture(uB, vUv), uWeight);
}`;

export const FS_RAYMARCH = `#version 300 es
precision highp float;
in vec2 vUv;
out vec4 outColor;
uniform sampler2D uAtlas;
uniform sampler2D uBackdrop;
uniform vec2 uResolution;
uniform vec4 uCell;
uniform vec2 uGlyphSize;
uniform float uDepth;
uniform float uBevel;
uniform float uTime;
uniform vec3 uTint;
uniform vec3 uTint2;
uniform float uIor;
uniform float uThickness;
uniform float uSeed;
${GLSL_NOISE}
vec2 toGlyph(vec2 p) { return (p - uGlyphSize * 0.5) / max(1.0, min(uGlyphSize.x, uGlyphSize.y)) * 0.5 + 0.5; }
float glyphSdf(vec3 p) {
  vec2 uv = mix(uCell.xy, uCell.zw, toGlyph(p.xy));
  float s = max(min(texture(uAtlas, uv).r, texture(uAtlas, uv).g), min(max(texture(uAtlas, uv).r, texture(uAtlas, uv).g), texture(uAtlas, uv).b));
  float d2 = (0.5 - s) * min(uGlyphSize.x, uGlyphSize.y) * 0.5;
  float r = mix(0.0, min(uGlyphSize.x, uGlyphSize.y) * 0.18 * uBevel, step(0.001, uBevel));
  float extrude = abs(p.z) - uDepth - r;
  return max(d2 - r, extrude);
}
vec3 normalAt(vec3 p) {
  vec2 e = vec2(0.75, 0.0);
  return normalize(vec3(
    glyphSdf(p + e.xyy) - glyphSdf(p - e.xyy),
    glyphSdf(p + e.yyx) - glyphSdf(p - e.yyx),
    glyphSdf(p + e.yxy) - glyphSdf(p - e.yxy)
  ));
}
void main() {
  vec2 p = vec2(vUv.x, 1.0 - vUv.y) * uResolution;
  vec2 center = uResolution * 0.5 + vec2(sin(uTime * 0.4 + uSeed) * 12.0, 0.0);
  vec2 ro2 = p - center;
  vec3 ro = vec3(center, -uResolution.y * 1.2);
  vec3 target = vec3(center + ro2 * 0.02, 0.0);
  vec3 rd = normalize(target - ro);
  float t = 0.0;
  bool hit = false;
  vec3 pos = ro;
  for (int i = 0; i < 96; i++) {
    pos = ro + rd * t;
    vec2 q = vec2(pos.x, pos.y);
    if (q.x < 0.0 || q.y < 0.0 || q.x > uResolution.x || q.y > uResolution.y) break;
    float d = glyphSdf(vec3(q, pos.z));
    if (d < 0.6) { hit = true; break; }
    t += max(0.6, d * 0.7);
    if (t > uResolution.y * 3.0) break;
  }
  if (!hit) discard;
  vec3 n = normalAt(vec3(pos.xy, pos.z));
  vec3 v = normalize(ro - pos);
  float fres = pow(1.0 - max(0.0, dot(n, v)), 3.0);
  vec3 film = 0.5 + 0.5 * cos(4.0 * 3.14159 * 2.0 * uIor * uThickness * sqrt(max(0.04, 1.0 - (1.0 - pow(max(0.0, dot(n, v)), 2.0)) / (uIor * uIor))) / vec3(611.0, 549.0, 464.0));
  vec2 ruv = clamp(pos.xy / uResolution + n.xy * 0.05, 0.0, 1.0);
  vec3 bg = texture(uBackdrop, vec2(ruv.x, 1.0 - ruv.y)).rgb;
  vec3 base = mix(uTint, uTint2, 0.5 + 0.5 * n.z);
  vec3 col = mix(base, film, fres * 0.75);
  col += bg * 0.25 * fres;
  float spec = pow(max(0.0, dot(reflect(-v, n), normalize(vec3(0.4, -0.7, 0.6)))), 42.0);
  col += vec3(spec) * 0.9;
  float ao = clamp(0.55 + 0.45 * n.z, 0.0, 1.0);
  outColor = vec4(col * ao, 1.0);
}`;

export const FS_PARTICLES = `#version 300 es
precision highp float;
in vec2 vScreen;
out vec4 outColor;
uniform sampler2D uTargets;
uniform vec2 uResolution;
uniform float uTime;
uniform float uCount;
uniform float uAssembly;
uniform vec3 uTint;
uniform float uSeed;
${GLSL_NOISE}
void main() {
  vec2 uv = vScreen * 0.5 + 0.5;
  vec3 acc = vec3(0.0);
  for (int i = 0; i < 64; i++) {
    float fi = float(i);
    if (fi >= uCount) break;
    vec2 seedv = vec2(hash21(vec2(fi, uSeed)), hash21(vec2(fi + 7.0, uSeed + 3.0)));
    vec4 tgt = texture(uTargets, vec2((fi + 0.5) / 64.0, 0.5));
    vec2 origin = vec2(hash21(seedv * 11.0), hash21(seedv * 17.0)) * uResolution;
    vec2 p = mix(origin, tgt.xy * uResolution, uAssembly);
    p += vec2(sin(uTime * 3.0 + fi), cos(uTime * 2.3 + fi)) * (1.0 - uAssembly) * 14.0;
    float d = length(uv * uResolution - p);
    acc += uTint * (0.0022 / (d * d + 0.4));
  }
  outColor = vec4(acc, 1.0);
}`;

export const SHADERS = {
  fullscreen: VS_FULLSCREEN,
  glyphVertex: VS_GLYPH,
  glyph: FS_GLYPH,
  plate: FS_PLATE,
  down: FS_DOWN,
  up: FS_UP,
  streak: FS_STREAK,
  post: FS_POST,
  raymarch: FS_RAYMARCH,
  particles: FS_PARTICLES,
  mix: FS_MIX,
};

export const UNIFORM_CONTRACTS = {
  glyph: ['uAtlas', 'uBackdrop', 'uMatte', 'uDepthMap', 'uResolution', 'uTime', 'uStyle', 'uExtrude', 'uBevel', 'uOpacity', 'uDepthSplit', 'uOcclude', 'uGoo', 'uShatter', 'uFold', 'uParticles', 'uShards', 'uDispersion', 'uIor', 'uThickness', 'uGlow', 'uBlur', 'uTracking', 'uBox', 'uAccent', 'uSeed'],
  plate: ['uPlate', 'uMatte', 'uDepthMap', 'uSaturation', 'uExposure', 'uFocus', 'uAperture', 'uHasMatte', 'uSubject', 'uTime', 'uResolution', 'uVignette', 'uGrain', 'uZoom', 'uRotate', 'uPanX', 'uPanY'],
  post: ['uScene', 'uBloom', 'uStreak', 'uResolution', 'uTime', 'uBloomStrength', 'uHalation', 'uStreakStrength', 'uDispersion', 'uGrain', 'uVignette', 'uExposure', 'uSaturation', 'uMotionBlur', 'uSeed'],
  down: ['uTex', 'uTexel', 'uThreshold', 'uKnee', 'uPrefilter'],
  up: ['uTex', 'uTexel', 'uWeight'],
  streak: ['uTex', 'uTexel', 'uLength', 'uFalloff'],
  raymarch: ['uAtlas', 'uBackdrop', 'uResolution', 'uCell', 'uGlyphSize', 'uDepth', 'uBevel', 'uTime', 'uTint', 'uTint2', 'uIor', 'uThickness', 'uSeed'],
  particles: ['uTargets', 'uResolution', 'uTime', 'uCount', 'uAssembly', 'uTint', 'uSeed'],
  mix: ['uA', 'uB', 'uWeight'],
};
