import { clamp, avg, stdev } from '../core/math.js';

export const EMOTIONS = [
  'shock', 'curiosity', 'authority', 'anger', 'sadness', 'happiness',
  'fear', 'suspense', 'urgency', 'luxury', 'excitement', 'trust',
];

export const EMOTION_TECHNIQUES = {
  shock: ['impulse motion', 'rapid scale', 'glyph fragmentation'],
  curiosity: ['progressive reveal', 'masked typography', 'rack focus'],
  authority: ['stable dimensional typography', 'controlled deceleration'],
  anger: ['torsional deformation', 'sharp acceleration', 'impact motion'],
  sadness: ['gravity-driven movement', 'desaturation', 'slow settling'],
  happiness: ['elastic motion', 'organic growth', 'playful staggering'],
  fear: ['micro-oscillation', 'spatial instability', 'selective shadows'],
  suspense: ['temporal stretching', 'gradual tracking expansion'],
  urgency: ['compressed timing', 'velocity-driven movement'],
  luxury: ['restrained motion', 'optical kerning', 'refined materials'],
  excitement: ['momentum transfer', 'rhythmic stagger', 'particle bursts'],
  trust: ['stable alignment', 'smooth easing', 'consistent typography'],
};

const PROTOTYPES = {
  shock: { intensity: 1.0, tempo: 0.6, variability: 1.0, pitchHeight: 0.5, drift: 0.0, pause: 0.0, brightness: 0.4, tremor: 0.5 },
  curiosity: { intensity: 0.1, tempo: -0.1, variability: 0.3, pitchHeight: 0.3, drift: 0.7, pause: 0.2, brightness: 0.1, tremor: 0.0 },
  authority: { intensity: 0.4, tempo: -0.4, variability: -0.8, pitchHeight: -0.2, drift: -0.3, pause: 0.3, brightness: -0.2, tremor: -0.6 },
  anger: { intensity: 1.0, tempo: 0.5, variability: 0.6, pitchHeight: 0.1, drift: -0.2, pause: -0.4, brightness: 0.6, tremor: 0.4 },
  sadness: { intensity: -0.7, tempo: -0.7, variability: -0.3, pitchHeight: -0.6, drift: -0.6, pause: 0.6, brightness: -0.7, tremor: -0.3 },
  happiness: { intensity: 0.5, tempo: 0.6, variability: 0.5, pitchHeight: 0.5, drift: 0.3, pause: -0.1, brightness: 0.5, tremor: 0.1 },
  fear: { intensity: -0.2, tempo: 0.4, variability: 0.9, pitchHeight: 0.6, drift: -0.3, pause: 0.2, brightness: 0.3, tremor: 0.9 },
  suspense: { intensity: -0.4, tempo: -0.6, variability: 0.1, pitchHeight: -0.1, drift: 0.4, pause: 0.5, brightness: -0.3, tremor: 0.2 },
  urgency: { intensity: 0.6, tempo: 1.0, variability: 0.2, pitchHeight: 0.2, drift: 0.0, pause: -0.7, brightness: 0.3, tremor: 0.2 },
  luxury: { intensity: -0.5, tempo: -0.6, variability: -0.5, pitchHeight: -0.2, drift: 0.0, pause: 0.4, brightness: 0.3, tremor: -0.5 },
  excitement: { intensity: 0.9, tempo: 0.8, variability: 0.8, pitchHeight: 0.6, drift: 0.2, pause: -0.3, brightness: 0.5, tremor: 0.3 },
  trust: { intensity: 0.0, tempo: -0.1, variability: -0.4, pitchHeight: -0.1, drift: 0.1, pause: 0.2, brightness: 0.0, tremor: -0.4 },
};

const LEXICON = {
  shock: ['wow', 'unbelievable', 'stop', 'what', 'no way', 'insane', 'shocking'],
  curiosity: ['how', 'why', 'wondering', 'secret', 'reveal', 'behind', 'learn'],
  authority: ['proven', 'exactly', 'system', 'method', 'fact', 'always', 'never'],
  anger: ['hate', 'worst', 'never again', 'stupid', 'angry', 'furious', 'enough'],
  sadness: ['lost', 'alone', 'sorry', 'miss', 'gone', 'empty', 'tired'],
  happiness: ['love', 'happy', 'great', 'beautiful', 'yes', 'thank', 'smile'],
  fear: ['afraid', 'scared', 'danger', 'warning', 'risk', 'careful', 'terrifying'],
  suspense: ['wait', 'until', 'suddenly', 'quiet', 'almost', 'then'],
  urgency: ['now', 'hurry', 'fast', 'quick', 'today', 'last', 'limited'],
  luxury: ['crafted', 'premium', 'elegant', 'exclusive', 'refined', 'quiet luxury'],
  excitement: ['amazing', 'incredible', 'let us go', 'boom', 'fire', 'huge'],
  trust: ['honest', 'clear', 'simple', 'safe', 'reliable', 'guarantee'],
};

export function lexicalScores(text) {
  const t = ` ${text.toLowerCase()} `;
  const scores = {};
  for (const [emotion, words] of Object.entries(LEXICON)) {
    let hits = 0;
    for (const w of words) if (t.includes(` ${w}`)) hits += 1;
    scores[emotion] = clamp(hits / 2);
  }
  return scores;
}

export function describeProsody(features, baseline = {}) {
  const energyRef = baseline.energy ?? Math.max(0.02, features.energy ?? 0.2);
  const pitchRef = baseline.pitch ?? features.pitch ?? 160;
  const tempoRef = baseline.tempo ?? 4.2;
  const centroidRef = baseline.centroid ?? 2200;
  return {
    intensity: clamp(((features.energy ?? 0) - energyRef) / (energyRef * 1.2 || 1), -1, 1),
    tempo: clamp((((features.syllablesPerSecond ?? tempoRef) - tempoRef) / tempoRef) * 1.4, -1, 1),
    variability: clamp((features.pitchRange ?? 0) / 0.55 - 0.4, -1, 1),
    pitchHeight: clamp(Math.log2((features.pitch ?? pitchRef) / (pitchRef || 1)), -1, 1),
    drift: clamp((features.pitchDrift ?? 0) / 0.5, -1, 1),
    pause: clamp(((features.pauseRatio ?? 0) - 0.15) / 0.35, -1, 1),
    brightness: clamp(((features.centroid ?? centroidRef) / (centroidRef || 1) - 1) * 1.2, -1, 1),
    tremor: clamp((features.energyStdev ?? 0) / 0.28 - 0.3, -1, 1),
  };
}

export function scoreEmotions(descriptor, text = '') {
  const lex = lexicalScores(text);
  const keys = Object.keys(PROTOTYPES);
  const raw = {};
  for (const e of keys) {
    const p = PROTOTYPES[e];
    let dot = 0;
    let na = 0;
    let nb = 0;
    for (const k of Object.keys(p)) {
      dot += p[k] * descriptor[k];
      na += p[k] * p[k];
      nb += descriptor[k] * descriptor[k];
    }
    const cos = dot / (Math.sqrt(na * nb) || 1);
    raw[e] = cos * 2.4 + lex[e] * 1.1;
  }
  const vals = Object.values(raw);
  const max = Math.max(...vals);
  const exps = vals.map((v) => Math.exp((v - max) * 2.6));
  const sum = exps.reduce((s, v) => s + v, 0) || 1;
  const probs = {};
  keys.forEach((k, i) => {
    probs[k] = exps[i] / sum;
  });
  const ranked = keys.slice().sort((a, b) => probs[b] - probs[a]);
  return { probs, ranked, top: ranked[0], confidence: probs[ranked[0]], margin: probs[ranked[0]] - (probs[ranked[1]] ?? 0) };
}

export const EMOTION_PRESETS = {
  shock: { ease: 'expoOut', entry: 'fragmentImpulse', duration: 0.34, stagger: 0.012, scalePunch: 1.22, shake: 0.8, material: 'spectralGlow', camera: 'snap', desaturate: 0 },
  curiosity: { ease: 'power3Out', entry: 'maskReveal', duration: 0.62, stagger: 0.03, rackFocus: 1, material: 'refractiveGlass', camera: 'pushIn', desaturate: 0.1 },
  authority: { ease: 'power2Out', entry: 'dimensionalSettle', duration: 0.72, stagger: 0.02, extrude: 14, material: 'metallic', camera: 'slowPush', desaturate: 0.05 },
  anger: { ease: 'power4In', entry: 'torsionImpact', duration: 0.26, stagger: 0.01, twist: 18, shake: 1.0, material: 'spectralGlow', camera: 'impact', desaturate: 0 },
  sadness: { ease: 'sineOut', entry: 'gravitySettle', duration: 1.05, stagger: 0.05, gravity: 220, material: 'matte', camera: 'hold', desaturate: 0.55 },
  happiness: { ease: 'elasticOut', entry: 'elasticPop', duration: 0.78, stagger: 0.045, overshoot: 1.1, material: 'candy', camera: 'float', desaturate: 0 },
  fear: { ease: 'steps(11)', entry: 'microOscillation', duration: 0.5, stagger: 0.02, jitter: 1.0, material: 'holo', camera: 'handheld', desaturate: 0.2 },
  suspense: { ease: 'power1InOut', entry: 'temporalStretch', duration: 1.4, stagger: 0.08, trackingExpand: 0.14, material: 'matte', camera: 'creep', desaturate: 0.25 },
  urgency: { ease: 'expoOut', entry: 'compressedSlide', duration: 0.22, stagger: 0.008, speedLines: 1, material: 'spectralGlow', camera: 'whip', desaturate: 0 },
  luxury: { ease: 'power3Out', entry: 'restrainedRise', duration: 0.95, stagger: 0.028, optical: 1, material: 'goldFoil', camera: 'orbitSlow', desaturate: 0.08 },
  excitement: { ease: 'backOut', entry: 'momentumBurst', duration: 0.42, stagger: 0.022, particles: 1, material: 'chrome', camera: 'orbit', desaturate: 0 },
  trust: { ease: 'power2Out', entry: 'stableRise', duration: 0.66, stagger: 0.016, tracking: 0.02, material: 'clean', camera: 'hold', desaturate: 0 },
};

export function classifyEmotion(features, text = '', baseline = {}) {
  const descriptor = describeProsody(features, baseline);
  const scored = scoreEmotions(descriptor, text);
  return {
    ...scored,
    descriptor,
    preset: EMOTION_PRESETS[scored.top],
    techniques: EMOTION_TECHNIQUES[scored.top],
  };
}

const EMPHASIS_CUES = new Set([
  'never', 'always', 'every', 'only', 'best', 'worst', 'most', 'first', 'last',
  'free', 'secret', 'proven', 'exactly', 'stop', 'now', 'huge', 'insane',
]);

export function scoreEmphasis(words, { idf = {}, prosody = [], lexicon = true } = {}) {
  const counts = new Map();
  for (const w of words) {
    const k = w.toLowerCase().replace(/[^a-z']/g, '');
    counts.set(k, (counts.get(k) ?? 0) + 1);
  }
  const maxLen = Math.max(...words.map((w) => w.length), 1);
  return words.map((w, i) => {
    const key = w.toLowerCase().replace(/[^a-z']/g, '');
    const rarity = idf[key] ?? clamp((key.length - 3) / 8);
    const lengthBoost = w.length / maxLen;
    const cue = EMPHASIS_CUES.has(key) ? 0.45 : 0;
    const p = prosody[i] ?? {};
    const loud = clamp((p.energy ?? 0.4) * 1.2 - 0.2);
    const pitch = clamp((p.pitchRange ?? 0) * 1.5);
    const pauseBoost = clamp((p.pauseAfter ?? 0) * 0.8);
    const repetition = (counts.get(key) ?? 1) > 1 ? -0.15 : 0;
    const raw = rarity * (lexicon ? 1 : 0.4) + lengthBoost * 0.35 + cue + loud * 0.5 + pitch * 0.35 + pauseBoost + repetition;
    return { word: w, index: i, weight: clamp(raw / 2.1), emphasis: raw > 1.05 };
  });
}

export function readingSyllableRate(nuclei, times) {
  if (!nuclei || nuclei.length < 2) return 4.0;
  const span = nuclei[nuclei.length - 1].time - nuclei[0].time;
  return span > 0 ? (nuclei.length - 1) / span : 4.0;
}

export function baselineFromAnalysis(analysis) {
  const e = Array.from(analysis.energy ?? []).filter((v) => v > 0);
  const f = Array.from(analysis.f0 ?? []).filter((v) => v > 70);
  return {
    energy: e.length ? avg(e) : 0.15,
    pitch: f.length ? avg(f) : 165,
    tempo: readingSyllableRate(analysis.nuclei ?? [], analysis.times ?? []),
    centroid: avg(analysis.centroidFrames ?? [2200]) || 2200,
    energySpread: e.length ? stdev(e) : 0.05,
  };
}
