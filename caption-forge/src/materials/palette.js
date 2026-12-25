import { clamp, lerp, catmullRomColorSample, hexToRgb, luminance } from '../core/math.js';

export const SPECTRAL_SAMPLES = [
  { lambda: 611, rgb: [1, 0.03, 0.02] },
  { lambda: 549, rgb: [0.03, 1, 0.05] },
  { lambda: 464, rgb: [0.02, 0.05, 1] },
];

export function thinFilmReflectance(thicknessNm, cosTheta = 0.6, ior = 1.42) {
  const out = [0, 0, 0];
  const t = Math.max(80, thicknessNm);
  for (let i = 0; i < SPECTRAL_SAMPLES.length; i += 1) {
    const s = SPECTRAL_SAMPLES[i];
    const path = 2 * ior * t * Math.sqrt(Math.max(0.04, 1 - (1 - cosTheta * cosTheta) / (ior * ior)));
    const phase = (4 * Math.PI * path) / s.lambda;
    const value = 0.5 + 0.5 * Math.cos(phase);
    for (let c = 0; c < 3; c += 1) out[c] += value * s.rgb[c];
  }
  return out.map((v) => clamp(v));
}

export function thinFilmColor(thicknessNm, { cosTheta = 0.7, ior = 1.42, saturation = 1 } = {}) {
  const rgb = thinFilmReflectance(thicknessNm, cosTheta, ior);
  const l = luminance(rgb);
  return rgb.map((v) => clamp(lerp(l, v, saturation)));
}

export function fresnelSchlick(cosTheta, f0 = 0.04) {
  const c = clamp(1 - cosTheta);
  return f0 + (1 - f0) * Math.pow(c, 5);
}

export function anisotropicSpecular({ ndoth = 0.5, ndotl = 0.6, ndotv = 0.6, tdoth = 0.4, roughness = 0.35, anisotropy = 0.6 }) {
  const a = Math.max(1e-3, roughness * roughness);
  const ax = Math.max(1e-3, a * (1 + anisotropy));
  const ay = Math.max(1e-3, a * (1 - anisotropy));
  const ndoth2 = ndoth * ndoth;
  const tdoth2 = (tdoth * tdoth) / (ax * ax);
  const btoth2 = (1 - tdoth * tdoth) / (ay * ay);
  const denom = Math.max(1e-4, ndoth2 + tdoth2 + btoth2);
  const d = 1 / (Math.PI * ax * ay * denom * denom);
  const g = clamp(Math.min(1, (2 * ndoth * ndotv) / Math.max(1e-3, ndotv)), 0, 1);
  return clamp((d * g) / Math.max(1e-3, 4 * ndotv));
}

export function subsurfaceTransmission(depth, color = [1, 0.75, 0.62], { density = 3.2 } = {}) {
  const t = Math.exp(-Math.max(0, depth) * density);
  return color.map((c) => clamp(lerp(c * 0.35, c, t)));
}

export function emissiveWithKnee(color, { threshold = 0.82, knee = 0.28, strength = 1 } = {}) {
  const l = luminance(color);
  const under = clamp((l - threshold + knee) / Math.max(1e-4, 2 * knee));
  const soft = under * under * knee;
  const weight = Math.max(l - threshold + soft, 0) / Math.max(l, 1e-4);
  return color.map((c) => c * weight * strength);
}

export function acesTonemap(x) {
  const v = Math.max(0, x);
  return clamp((v * (2.51 * v + 0.03)) / (v * (2.43 * v + 0.59) + 0.14));
}

export function halationTint(color, { warm = [1, 0.42, 0.28], amount = 0.55 } = {}) {
  const l = luminance(color);
  const glow = Math.pow(clamp(l), 0.8) * amount;
  return [lerp(color[0], warm[0] * l, glow), lerp(color[1], warm[1] * l, glow), lerp(color[2], warm[2] * l, glow)];
}

export function bloomPyramidWeights(levels = 6, { base = 1, falloff = 0.72, halationLevel = 5 } = {}) {
  const weights = [];
  for (let i = 0; i < levels; i += 1) weights.push(base * Math.pow(falloff, i));
  const halation = Array.from({ length: levels }, (_, i) => (i === levels - 1 ? 0.55 : i >= halationLevel ? 0.3 : 0));
  const sum = weights.reduce((s, v) => s + v, 0) || 1;
  return { bloom: weights.map((w) => w / sum), halation, radii: weights.map((_, i) => 2 ** (i + 1)) };
}

export function anamorphicStreakKernel(length = 15, { falloff = 0.82 } = {}) {
  const k = [];
  for (let i = 1; i <= length; i += 1) k.push(Math.pow(falloff, i));
  const sum = k.reduce((s, v) => s + v, 0) || 1;
  return k.map((v) => v / sum);
}

export function dispersionSampleCount(spreadPx, { max = 5 } = {}) {
  return clamp(Math.round(Math.abs(spreadPx) / 2), 1, max);
}

export function gradientField(stops, t, { speed = 1, phase = 0 } = {}) {
  const p = (t * speed + phase) % 1;
  return catmullRomColorSample(stops, p < 0 ? p + 1 : p);
}

export function multiStopGradient(stops, count = 5, { t = 0, speed = 0.35 } = {}) {
  return Array.from({ length: count }, (_, i) => gradientField(stops, t + i / (count * 2), { speed }));
}

export function triplanarMix(normal, { sharpness = 4 } = {}) {
  const w = [Math.abs(normal[0]), Math.abs(normal[1]), Math.abs(normal[2])].map((v) => Math.pow(v, sharpness));
  const sum = w[0] + w[1] + w[2] || 1;
  return w.map((v) => v / sum);
}

export const MATERIALS = {
  clean: { id: 0, label: 'Clean matte', needs: ['tint'] },
  spectralGlow: { id: 1, label: 'Spectral glow', needs: ['tint', 'gradient', 'bloom', 'halation'] },
  refractiveGlass: { id: 2, label: 'Refractive glass', needs: ['scene', 'fresnel', 'dispersion', 'bevel'] },
  metallic: { id: 3, label: 'Brushed metal', needs: ['tint', 'anisotropy', 'env'] },
  goldFoil: { id: 4, label: 'Gold foil', needs: ['tint', 'noise', 'specular', 'sweep'] },
  matte: { id: 5, label: 'Desaturated matte', needs: ['tint', 'grain'] },
  candy: { id: 6, label: 'Candy gloss', needs: ['tint', 'gradient', 'specular'] },
  holo: { id: 7, label: 'Hologram', needs: ['scanlines', 'fresnel', 'flicker'] },
  chrome: { id: 8, label: 'Liquid chrome', needs: ['env', 'anisotropy', 'reflection'] },
  iridescent: { id: 9, label: 'Thin-film iridescence', needs: ['thinFilm', 'fresnel'] },
  paper: { id: 10, label: 'Paper fibre', needs: ['tint', 'fibre', 'contactShadow'] },
  cloth: { id: 11, label: 'Fabric weave', needs: ['tint', 'weave', 'sheen'] },
  botanical: { id: 12, label: 'Botanical', needs: ['petals', 'veins', 'subsurface'] },
  fractured: { id: 13, label: 'Fractured glass', needs: ['voronoi', 'fresnel', 'dispersion'] },
};

export function materialById(idOrName) {
  if (typeof idOrName === 'number') return Object.values(MATERIALS).find((m) => m.id === idOrName) ?? MATERIALS.clean;
  return MATERIALS[idOrName] ?? MATERIALS.clean;
}

export function sampleMaterialFrame(materialName, { t = 0, thickness = 320, angle = 0.7, c1 = '#ffffff', c2 = '#e0142e' } = {}) {
  const m = materialById(materialName);
  const a = hexToRgb(c1);
  const b = hexToRgb(c2);
  switch (m.id) {
    case 1:
      return gradientField([a, b, a], t, { speed: 0.5 });
    case 2:
      return thinFilmColor(thickness, { cosTheta: angle });
    case 4:
      return gradientField([hexToRgb('#8a5a12'), hexToRgb('#ffd88a'), hexToRgb('#8a5a12')], t, { speed: 0.2 });
    case 7:
      return [0.2, 0.95, 1].map((c) => c * (0.6 + 0.4 * Math.sin(t * 40)));
    case 9:
      return thinFilmColor(thickness * (0.8 + 0.2 * Math.sin(t)), { cosTheta: angle });
    default:
      return a;
  }
}
