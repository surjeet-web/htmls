import { clamp, hash32, mulberry32 } from '../core/math.js';
import { classifyEmotion, scoreEmphasis, EMOTION_PRESETS } from '../speech/emotion.js';
import { layoutCaption, readingTime } from '../typography/layout.js';
import { choosePlacement, safeRect, backgroundLuma, adaptiveTextStyle, layoutSequence, eyeLineTarget } from '../cv/placement.js';
import { styleByName } from '../styles/index.js';

export const MOTION_LIBRARY = {
  stableRise: { ease: 'power2Out', duration: 0.66, stagger: 0.016, from: { dy: 0.05, scale: 0.97, opacity: 0, blur: 6, track: 0.02 }, to: { dy: 0, scale: 1, opacity: 1, blur: 0, track: 0 } },
  stableFade: { ease: 'sineOut', duration: 0.5, stagger: 0.012, from: { dy: 0.02, scale: 1, opacity: 0, blur: 3, track: 0 }, to: { dy: 0, scale: 1, opacity: 1, blur: 0, track: 0 } },
  fragmentImpulse: { ease: 'expoOut', duration: 0.34, stagger: 0.009, from: { scale: 1.24, opacity: 0, blur: 14, rotate: 0.08, dy: 0 }, to: { scale: 1, opacity: 1, blur: 0, rotate: 0, dy: 0 } },
  fragmentScatter: { ease: 'power3Out', duration: 0.42, stagger: 0.014, from: { dx: 0.12, dy: -0.08, scale: 0.6, opacity: 0, rotate: 0.35 }, to: { dx: 0, dy: 0, scale: 1, opacity: 1, rotate: 0 } },
  maskReveal: { ease: 'power3Out', duration: 0.62, stagger: 0.03, from: { dx: -0.06, dy: 0, scale: 1, opacity: 0, blur: 10, clip: 0 }, to: { dx: 0, dy: 0, scale: 1, opacity: 1, blur: 0, clip: 1 } },
  rackFocus: { ease: 'power1InOut', duration: 0.7, stagger: 0.02, from: { dy: 0, scale: 1, opacity: 0, blur: 22, focus: 0.2 }, to: { dy: 0, scale: 1, opacity: 1, blur: 0, focus: 0.42 } },
  dimensionalSettle: { ease: 'power2Out', duration: 0.74, stagger: 0.02, from: { rx: 0.55, ry: -0.5, scale: 1.08, opacity: 0, depth: 0 }, to: { rx: 0, ry: 0, scale: 1, opacity: 1, depth: 0.6 } },
  torsionImpact: { ease: 'power4In', duration: 0.27, stagger: 0.008, from: { rz: 0.3, scale: 1.18, opacity: 0, blur: 16, dy: -0.06 }, to: { rz: 0, scale: 1, opacity: 1, blur: 0, dy: 0 } },
  gravitySettle: { ease: 'sineOut', duration: 1.05, stagger: 0.05, from: { dy: -0.14, scale: 1, opacity: 0, blur: 9, desat: 0.7 }, to: { dy: 0, scale: 1, opacity: 1, blur: 0, desat: 0.35 } },
  elasticPop: { ease: 'elasticOut', duration: 0.8, stagger: 0.045, from: { scale: 0.42, opacity: 0, dy: 0.05, skew: 0.25 }, to: { scale: 1, opacity: 1, dy: 0, skew: 0 } },
  organicGrow: { ease: 'power2Out', duration: 0.92, stagger: 0.05, from: { scale: 0.2, opacity: 0, rotate: -0.2, growth: 0 }, to: { scale: 1, opacity: 1, rotate: 0, growth: 1 } },
  microOscillate: { ease: 'steps(9)', duration: 0.52, stagger: 0.018, from: { dx: 0.004, dy: 0, jitter: 1, opacity: 0, blur: 6 }, to: { dx: 0, dy: 0, jitter: 0.2, opacity: 1, blur: 0 } },
  temporalStretch: { ease: 'power1InOut', duration: 1.4, stagger: 0.08, from: { track: -0.06, scale: 0.94, opacity: 0, blur: 12 }, to: { track: 0.06, scale: 1, opacity: 1, blur: 0 } },
  compressedSlide: { ease: 'expoOut', duration: 0.22, stagger: 0.007, from: { dx: 0.18, scale: 1.06, opacity: 0, blur: 20 }, to: { dx: 0, scale: 1, opacity: 1, blur: 0 } },
  restrainedRise: { ease: 'power3Out', duration: 0.98, stagger: 0.028, from: { dy: 0.03, scale: 0.99, opacity: 0, blur: 4, track: 0.05 }, to: { dy: 0, scale: 1, opacity: 1, blur: 0, track: 0 } },
  momentumBurst: { ease: 'backOut', duration: 0.44, stagger: 0.022, from: { dx: -0.1, dy: 0.05, scale: 0.7, opacity: 0, rotate: 0.12 }, to: { dx: 0, dy: 0, scale: 1, opacity: 1, rotate: 0 } },
  particleAssemble: { ease: 'power2Out', duration: 0.9, stagger: 0.012, from: { scale: 0.9, opacity: 0, particles: 1, blur: 8 }, to: { scale: 1, opacity: 1, particles: 0, blur: 0 } },
  foldUnfold: { ease: 'backOut', duration: 0.85, stagger: 0.03, from: { rx: -1.1, dy: 0.08, opacity: 0, fold: 1 }, to: { rx: 0, dy: 0, opacity: 1, fold: 0 } },
  clothSettle: { ease: 'elasticOut', duration: 1.1, stagger: 0.035, from: { sy: 1.35, sx: 0.8, opacity: 0, wind: 1 }, to: { sy: 1, sx: 1, opacity: 1, wind: 0 } },
  liquidMerge: { ease: 'power2InOut', duration: 0.95, stagger: 0.03, from: { scale: 0.7, opacity: 0, goo: 1, blur: 18 }, to: { scale: 1, opacity: 1, goo: 0, blur: 0 } },
  cameraPlunge: { ease: 'expoOut', duration: 0.7, stagger: 0.02, from: { scale: 1.9, depth: 1, opacity: 0, blur: 24 }, to: { scale: 1, depth: 0.5, opacity: 1, blur: 0 } },
  jellySquash: { ease: 'elasticOut', duration: 1.0, stagger: 0.03, from: { sx: 1.55, sy: 0.45, opacity: 0, volume: 0.6 }, to: { sx: 1, sy: 1, opacity: 1, volume: 1 } },
  shatterReassemble: { ease: 'expoOut', duration: 1.05, stagger: 0.016, from: { shards: 1, opacity: 0, scale: 1.15, dispersion: 0.8 }, to: { shards: 0, opacity: 1, scale: 1, dispersion: 0 } },
  editorialSlide: { ease: 'power3Out', duration: 0.58, stagger: 0.024, from: { dx: -0.09, dy: 0.01, opacity: 0, blur: 5, weight: -240 }, to: { dx: 0, dy: 0, opacity: 1, blur: 0, weight: 0 } },
};

export const EMOTION_MOTIONS = {
  shock: ['fragmentImpulse', 'fragmentScatter', 'cameraPlunge'],
  curiosity: ['maskReveal', 'rackFocus', 'editorialSlide'],
  authority: ['dimensionalSettle', 'restrainedRise', 'stableFade'],
  anger: ['torsionImpact', 'fragmentScatter', 'compressedSlide'],
  sadness: ['gravitySettle', 'stableFade', 'restrainedRise'],
  happiness: ['elasticPop', 'organicGrow', 'momentumBurst'],
  fear: ['microOscillate', 'liquidMerge', 'fragmentScatter'],
  suspense: ['temporalStretch', 'rackFocus', 'stableFade'],
  urgency: ['compressedSlide', 'fragmentImpulse', 'momentumBurst'],
  luxury: ['restrainedRise', 'dimensionalSettle', 'rackFocus'],
  excitement: ['momentumBurst', 'particleAssemble', 'elasticPop'],
  trust: ['stableRise', 'stableFade', 'editorialSlide'],
};

export const TRANSITIONS = {
  cut: { duration: 0 },
  whipRight: { duration: 0.16, dx: 0.9, blur: 34 },
  whipLeft: { duration: 0.16, dx: -0.9, blur: 34 },
  swirlOut: { duration: 0.2, rotate: 1.1, scale: 0.1 },
  dissolve: { duration: 0.24, dissolve: 1 },
  none: { duration: 0 },
};

export function groupWords(words, { maxChars = 28, maxLines = 2 } = {}) {
  const blocks = [];
  let current = [];
  let chars = 0;
  for (const w of words) {
    const add = w.word.length + 1;
    if (current.length && chars + add > maxChars * maxLines) {
      blocks.push(current);
      current = [];
      chars = 0;
    }
    current.push(w);
    chars += add;
  }
  if (current.length) blocks.push(current);
  return blocks;
}

export function motionForWord({ emotion, word, index, seed = 1, emphasis = false, last = null }) {
  const pool = EMOTION_MOTIONS[emotion] ?? EMOTION_MOTIONS.trust;
  const r = hash32(index + 1, seed, emotion.length);
  const span = emphasis ? Math.max(1, Math.ceil(pool.length / 2)) : pool.length;
  let pick = Math.floor(r * span) % pool.length;
  if (pool[pick] === last) pick = (pick + 1) % pool.length;
  const chosen = pool[pick] ?? pool[0];
  const recipe = MOTION_LIBRARY[chosen] ?? MOTION_LIBRARY.stableRise;
  const jitter = 0.86 + r * 0.28;
  return {
    id: chosen,
    ease: recipe.ease,
    duration: Number((recipe.duration * jitter).toFixed(4)),
    stagger: Number((recipe.stagger * (emphasis ? 0.7 : 1.15)).toFixed(4)),
    from: recipe.from,
    to: recipe.to,
    emphasis,
    word,
    index,
  };
}

export function pickTransition(index, seed) {
  const list = ['cut', 'whipRight', 'whipLeft', 'swirlOut', 'dissolve'];
  return list[Math.floor(hash32(index + 7, seed) * list.length)] ?? 'cut';
}

export function normalizeSegments(segments, transcript) {
  if (segments && segments.length) return segments;
  const words = String(transcript ?? '').trim().split(/\s+/).filter(Boolean);
  if (!words.length) return [];
  const per = 0.42;
  return words.map((w, i) => ({ text: w, start: i * per, end: (i + 1) * per, word: w }));
}

export function buildCaptionPlan({
  transcript = '',
  segments = [],
  baseline = {},
  saliency = null,
  gray = null,
  graySize = null,
  subject = null,
  platform = 'reels',
  styleOverride = null,
  measure = null,
  width = 720,
  height = 1280,
  fps = 60,
  maxLines = 2,
  maxChars = 28,
  seed = 11,
} = {}) {
  const segs = normalizeSegments(segments, transcript);
  const rect = safeRect(platform, width / height);
  const defaultMeasure = (ch, size) => ({
    advance: size * (ch === ' ' ? 0.28 : 'iltj.,'.includes(ch) ? 0.32 : 'mwMW'.includes(ch) ? 0.8 : 0.55),
    lsb: size * 0.05,
    rsb: size * 0.05,
  });
  const meas = measure ?? defaultMeasure;
  const blocks = [];
  let previousBox = null;
  let previousMotion = null;
  for (let si = 0; si < segs.length; si += 1) {
    const seg = segs[si];
    const words = String(seg.text ?? seg.word ?? '').trim().split(/\s+/).filter(Boolean);
    if (!words.length) continue;
    const emotion = classifyEmotion(
      {
        energy: seg.energy ?? baseline.energy ?? 0.16,
        pitch: seg.pitch ?? baseline.pitch ?? 165,
        pitchRange: seg.pitchRange ?? 0.3,
        energyStdev: seg.energyStdev ?? 0.08,
        syllablesPerSecond: seg.syllablesPerSecond ?? baseline.tempo ?? 4.2,
        pauseRatio: seg.pauseAfter ? clamp(seg.pauseAfter / Math.max(0.2, (seg.end ?? 1) - (seg.start ?? 0))) : 0.12,
        centroid: seg.centroid ?? baseline.centroid ?? 2200,
      },
      seg.text ?? seg.word ?? '',
      baseline,
    );
    const style = styleByName(styleOverride ?? defaultStyleFor(emotion.top));
    const wordTimes = seg.wordTimes ?? null;
    const groups = groupWords(
      words.map((w, i) => ({
        word: w,
        start: wordTimes ? wordTimes[i]?.start ?? seg.start ?? 0 : seg.start ?? 0,
        end: wordTimes ? wordTimes[i]?.end ?? seg.end ?? 0 : seg.end ?? 0,
      })),
      { maxChars, maxLines },
    );
    const emphasis = scoreEmphasis(words, { prosody: seg.prosody ?? words.map(() => ({ energy: seg.energy ?? 0.2 })) });
    let wordCursor = 0;
    for (let gi = 0; gi < groups.length; gi += 1) {
      const group = groups[gi];
      const text = group.map((w) => w.word).join(' ');
      const laid = layoutCaption(text, meas, { maxWidth: (rect.x1 - rect.x0) * width * 0.94, maxLines, minSize: 28, maxSize: 168 });
      const blockStart = group[0].start || (seg.start ?? 0);
      const blockEnd = Math.max(blockStart + 0.25, group[group.length - 1].end || (seg.end ?? blockStart + 0.4));
      const placement = choosePlacement({
        platform,
        saliency: saliency && saliency.width ? { ...saliency, map: saliency.map } : null,
        subject,
        prev: previousBox,
        preference: clamp(0.62 + gi * 0.04),
        rows: 6,
        cols: 3,
      });
      const box = layoutSequence([previousBox ?? placement.box, placement.box])[1];
      const bg = gray && graySize ? backgroundLuma(gray, graySize.width, graySize.height, box) : { luma: 0.4, variance: 0.02 };
      const textStyle = adaptiveTextStyle(bg);
      const motions = [];
      group.forEach((w, wi) => {
        const emph = emphasis[wordCursor + wi]?.emphasis ?? false;
        motions.push(
          motionForWord({
            emotion: emotion.top,
            word: w.word,
            index: si * 31 + gi * 7 + wi,
            seed,
            emphasis: emph,
            last: motions[wi - 1]?.id ?? null,
          }),
        );
      });
      const distinct = new Set(motions.map((m) => m.id));
      if (group.length > 2 && distinct.size < 2) {
        const second = EMOTION_MOTIONS[emotion.top][1] ?? 'stableFade';
        motions[motions.length - 1] = motionForWord({ emotion: emotion.top, word: group[group.length - 1].word, index: si + gi + 3, seed, emphasis: false });
        motions[motions.length - 1].id = second;
      }
      let entry = motions[0]?.id ?? 'stableRise';
      if (entry === previousMotion) {
        const pool = EMOTION_MOTIONS[emotion.top];
        entry = pool[(pool.indexOf(entry) + 1) % pool.length] ?? 'stableFade';
      }
      previousMotion = entry;
      previousBox = box;
      const wordsOut = group.map((w, wi) => ({
        word: w.word,
        start: w.start,
        end: w.end,
        emphasis: emphasis[wordCursor + wi]?.emphasis ?? false,
        weight: emphasis[wordCursor + wi]?.weight ?? 0.3,
        motion: motions[wi],
      }));
      const minDuration = readingTime(text, { wpm: 190 });
      const duration = Math.max(blockEnd - blockStart, Math.min(minDuration, 2.4));
      blocks.push({
        index: blocks.length,
        text,
        start: Number(blockStart.toFixed(4)),
        end: Number((blockStart + duration).toFixed(4)),
        emotion: emotion.top,
        emotionConfidence: Number(emotion.confidence.toFixed(4)),
        emotionDescriptor: emotion.descriptor,
        techniques: emotion.techniques,
        style: style.id,
        material: style.material,
        camera: { preset: emotion.preset?.camera ?? style.camera, rackFocus: emotion.preset?.rackFocus ?? 0 },
        compositing: style.compositing,
        typography: style.typography,
        layout: {
          fontSize: Number(laid.fontSize.toFixed(2)),
          lines: laid.lines.map((l) => ({ text: l.text, width: Number(l.width.toFixed(2)), y: Number(l.y.toFixed(2)) })),
          lineHeight: Number(laid.lineHeight.toFixed(2)),
        },
        box: {
          x0: Number(box.x0.toFixed(4)),
          y0: Number(box.y0.toFixed(4)),
          x1: Number(box.x1.toFixed(4)),
          y1: Number(box.y1.toFixed(4)),
        },
        textStyle,
        words: wordsOut,
        entry,
        exit: pickTransition(blocks.length, seed),
        emphasisWords: wordsOut.filter((w) => w.emphasis).map((w) => w.word),
        seed: hash32(blocks.length + 1, seed, 3),
      });
      wordCursor += group.length;
    }
  }
  for (let i = 0; i < blocks.length - 1; i += 1) {
    const next = blocks[i + 1].start;
    if (blocks[i].end > next) blocks[i].end = Number(Math.max(blocks[i].start + 0.15, next).toFixed(4));
  }
  const duration = blocks.reduce((m, b) => Math.max(m, b.end), 0);
  return {
    platform,
    style: styleOverride ?? blocks[0]?.style ?? 'subjectOcclusion',
    width,
    height,
    fps,
    duration: Number(duration.toFixed(4)),
    frames: Math.max(1, Math.round(duration * fps)),
    safeRect: rect,
    eyeLine: eyeLineTarget(subject),
    blocks,
    seed,
    variety: varietyReport(blocks),
  };
}

export function defaultStyleFor(emotion) {
  const map = {
    shock: 'spectralGlow', curiosity: 'refractiveGlass', authority: 'cinematicPerspective',
    anger: 'fractured', sadness: 'subjectOcclusion', happiness: 'elastic',
    fear: 'fractured', suspense: 'subjectOcclusion', urgency: 'spectralGlow',
    luxury: 'cinematicPerspective', excitement: 'particleAssembly', trust: 'editorialKinetic',
  };
  return map[emotion] ?? 'subjectOcclusion';
}

export function varietyReport(blocks) {
  const entries = blocks.map((b) => b.entry);
  const counts = new Map();
  for (const e of entries) counts.set(e, (counts.get(e) ?? 0) + 1);
  let repeats = 0;
  for (let i = 1; i < entries.length; i += 1) if (entries[i] === entries[i - 1]) repeats += 1;
  const wordMotions = blocks.flatMap((b) => b.words.map((w) => w.motion.id));
  const distinctWordMotions = new Set(wordMotions).size;
  return {
    entryVariety: counts.size / Math.max(1, entries.length),
    consecutiveRepeats: repeats,
    distinctWordMotions,
    wordMotionCoverage: distinctWordMotions / Math.max(1, Math.min(8, wordMotions.length)),
  };
}

export function planDigest(plan) {
  const payload = JSON.stringify({
    platform: plan.platform,
    blocks: plan.blocks.map((b) => [b.text, b.start, b.end, b.style, b.entry, b.layout.fontSize, b.words.map((w) => [w.word, w.motion.id])]),
  });
  let h = 2166136261 >>> 0;
  for (let i = 0; i < payload.length; i += 1) {
    h ^= payload.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return (h >>> 0).toString(16).padStart(8, '0');
}

export function planToRenderTasks(plan, { fps = 60 } = {}) {
  const tasks = [];
  for (const block of plan.blocks) {
    tasks.push({
      block: block.index,
      style: block.style,
      material: block.material,
      passOrder: styleByName(block.style).passes,
      startFrame: Math.round(block.start * fps),
      endFrame: Math.round(block.end * fps),
      camera: block.camera,
    });
  }
  return tasks;
}

export function seededShuffle(list, seed) {
  const rnd = mulberry32(seed);
  const out = [...list];
  for (let i = out.length - 1; i > 0; i -= 1) {
    const j = Math.floor(rnd() * (i + 1));
    [out[i], out[j]] = [out[j], out[i]];
  }
  return out;
}

export function motionStyleTable() {
  return Object.entries(EMOTION_MOTIONS).map(([emotion, ids]) => ({
    emotion,
    motions: ids.map((id) => ({ id, ...MOTION_LIBRARY[id] })),
    preset: EMOTION_PRESETS[emotion],
  }));
}
