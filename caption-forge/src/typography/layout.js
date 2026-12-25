import { clamp, lerp } from '../core/math.js';

export const KERN_PAIRS = {
  AV: -0.07, AW: -0.06, AY: -0.08, AT: -0.05, AP: -0.04,
  VA: -0.07, VV: -0.03, VY: -0.05, Wa: -0.04, We: -0.03,
  To: -0.07, Ta: -0.06, Te: -0.05, Tu: -0.04, Ty: -0.06,
  Ly: -0.07, Ld: -0.05, Lk: -0.04, La: -0.04,
  Pa: -0.05, Pe: -0.05, Po: -0.05, Pr: -0.03,
  Fa: -0.03, Fe: -0.03, Fo: -0.04,
  Yo: -0.05, Ya: -0.05,
  rj: -0.02, ry: -0.03, ev: -0.02,
  '.,': -0.04, '..': -0.03,
};

const PUNCT_BREAK_BOOST = {
  ',': 0.55, '.': 0.7, '!': 0.7, '?': 0.7, ';': 0.6, ':': 0.55, '—': 0.5, '–': 0.5, ')': 0.3, '"': 0.2,
};

export function kernAmount(a, b, size) {
  const pair = `${a}${b}`;
  if (KERN_PAIRS[pair] !== undefined) return KERN_PAIRS[pair] * size;
  return 0;
}

export function measureWord(word, measure, size) {
  const glyphs = [...word].map((ch) => {
    const m = measure(ch, size);
    return { ch, advance: m.advance, lsb: m.lsb ?? 0, rsb: m.rsb ?? 0 };
  });
  let width = 0;
  for (let i = 0; i < glyphs.length; i += 1) {
    width += glyphs[i].advance;
    if (i < glyphs.length - 1) width += kernAmount(glyphs[i].ch, glyphs[i + 1].ch, size);
  }
  return { word, glyphs, width };
}

export function opticalTracking(glyphs, { size, target = 0.085, min = -0.09, max = 0.16 } = {}) {
  const gaps = [];
  for (let i = 0; i < glyphs.length - 1; i += 1) {
    const a = glyphs[i];
    const b = glyphs[i + 1];
    const current = a.rsb + b.lsb;
    const desired = target * size;
    const adjustment = clamp((desired - current) / size, min, max) * size;
    gaps.push(adjustment + kernAmount(a.ch, b.ch, size));
  }
  return gaps;
}

export function layoutLine(text, measure, { size = 100, tracking = 0, optical = true, startX = 0 } = {}) {
  const word = measureWord(text, measure, size);
  const gaps = optical ? opticalTracking(word.glyphs, { size }) : word.glyphs.slice(1).map(() => 0);
  const placed = [];
  let x = startX;
  word.glyphs.forEach((g, i) => {
    placed.push({ ch: g.ch, x, advance: g.advance, lsb: g.lsb, rsb: g.rsb, size });
    x += g.advance;
    if (i < word.glyphs.length - 1) x += gaps[i] + tracking * size;
  });
  return { glyphs: placed, width: x - startX };
}

export function breakLines(words, measure, { maxWidth = 600, size = 100, tracking = 0, balance = true, pauseBefore = [], hyphenPenalty = 0.35 } = {}) {
  const n = words.length;
  if (!n) return { lines: [] };
  const widths = words.map((w) => measureWord(w, measure, size).width + tracking * size * Math.max(0, w.length - 1));
  const spaceWidth = measure(' ', size).advance;
  const prefix = [0];
  for (let i = 0; i < n; i += 1) prefix.push(prefix[i] + widths[i]);
  const lineWidth = (i, j) => prefix[j] - prefix[i] + spaceWidth * (j - i - 1);
  const target = maxWidth * (balance ? 0.94 : 1);
  const cost = new Map();
  const solve = (i, depth) => {
    if (i >= n) return { cost: 0, breaks: [n] };
    if (depth > 12) return { cost: Infinity, breaks: [] };
    const key = `${i}:${depth}`;
    if (cost.has(key)) return cost.get(key);
    let best = { cost: Infinity, breaks: [] };
    for (let j = i + 1; j <= n; j += 1) {
      const w = lineWidth(i, j);
      if (w > maxWidth && j > i + 1) break;
      const slack = Math.max(0, target - w) / target;
      const overflow = w > maxWidth ? (w - maxWidth) / maxWidth : 0;
      let lineCost = slack * slack * 1.6 + overflow * 12;
      if (j < n) {
        const lastWord = words[j - 1];
        const next = words[j];
        const punct = PUNCT_BREAK_BOOST[lastWord.slice(-1)] ?? 0;
        lineCost -= punct * 0.35;
        if (pauseBefore[j]) lineCost -= 0.45 * clamp(pauseBefore[j]);
        if (next.length <= 3 && j === n - 1) lineCost += 1.4;
        const sub = solve(j, depth + 1);
        if (sub.cost === Infinity) continue;
        const total = lineCost + sub.cost + (words.length && j - i === 1 ? 0.25 : 0) + hyphenPenalty * 0;
        if (total < best.cost) best = { cost: total, breaks: [j, ...sub.breaks] };
      } else {
        const total = lineCost * 0.5;
        if (total < best.cost) best = { cost: total, breaks: [j] };
      }
    }
    cost.set(key, best);
    return best;
  };
  const { cost: total, breaks } = solve(0, 0);
  const lines = [];
  let start = 0;
  for (const end of breaks) {
    if (end > start) {
      lines.push({ start, end, words: words.slice(start, end), width: lineWidth(start, end) });
      start = end;
    }
  }
  return { lines, cost: total };
}

export function fitSize(words, measure, { maxWidth = 600, minSize = 28, maxSize = 260, maxLines = 2, balance = true } = {}) {
  let lo = minSize;
  let hi = maxSize;
  let best = minSize;
  for (let i = 0; i < 22; i += 1) {
    const mid = (lo + hi) / 2;
    const { lines } = breakLines(words, measure, { maxWidth, size: mid, balance });
    const widest = lines.reduce((m, l) => Math.max(m, l.width), 0);
    if (lines.length <= maxLines && widest <= maxWidth * 1.001) {
      best = mid;
      lo = mid;
    } else {
      hi = mid;
    }
  }
  return best;
}

const DIGRAPHS = ['th', 'ch', 'sh', 'ph', 'wh', 'ck', 'ng', 'qu', 'gh'];

function splitClusters(word) {
  const units = [];
  const lower = word.toLowerCase();
  let i = 0;
  while (i < lower.length) {
    const pair = lower.slice(i, i + 2);
    if (DIGRAPHS.includes(pair)) {
      units.push({ text: word.slice(i, i + 2), vowel: false });
      i += 2;
      continue;
    }
    const ch = lower[i];
    units.push({ text: word[i], vowel: 'aeiouy'.includes(ch) });
    i += 1;
  }
  return units;
}

export function syllabify(word) {
  const units = splitClusters(word);
  const groups = [];
  let current = null;
  units.forEach((u, i) => {
    if (u.vowel) {
      if (current && current.end === i - 1 && current.vowelRun) {
        current.end = i;
        current.vowelRun += 1;
      } else {
        current = { start: i, end: i, vowelRun: 1 };
        groups.push(current);
      }
    }
  });
  if (!groups.length) return [word];
  if (groups.length === 1 && word.length > 3 && /e$/i.test(word) && groups[0].end === units.length - 1) {
    return [word];
  }
  const boundaries = [];
  for (let g = 0; g < groups.length - 1; g += 1) {
    const from = groups[g].end + 1;
    const to = groups[g + 1].start;
    const cluster = to - from;
    if (cluster <= 0) boundaries.push(to);
    else if (cluster === 1) boundaries.push(from);
    else boundaries.push(from + 1);
  }
  const pieces = [];
  let startUnit = 0;
  for (const b of boundaries) {
    if (b > startUnit) {
      pieces.push(units.slice(startUnit, b).map((u) => u.text).join(''));
      startUnit = b;
    }
  }
  pieces.push(units.slice(startUnit).map((u) => u.text).join(''));
  let cleaned = pieces.filter((p) => p.length);
  if (cleaned.length > 1) {
    const last = cleaned[cleaned.length - 1];
    if (/^[bcdfgklmnprstvz]?le$/i.test(last)) {
      const prev = cleaned[cleaned.length - 2];
      if (/[bcdfgklmnprstvz]$/i.test(prev) && prev.length > 1) {
        cleaned[cleaned.length - 2] = prev.slice(0, -1);
        cleaned[cleaned.length - 1] = prev.slice(-1) + last;
      }
    } else if (/^[^aeiouy]*e[sd]?$/i.test(last)) {
      const tail = cleaned.pop();
      cleaned[cleaned.length - 1] += tail;
    }
  }
  return cleaned.length ? cleaned : [word];
}

export function readingTime(text, { wpm = 180, minSeconds = 0.7 } = {}) {
  const words = text.trim().split(/\s+/).filter(Boolean).length;
  return Math.max(minSeconds, (words / wpm) * 60);
}

export function layoutCaption(text, measure, opts = {}) {
  const {
    maxWidth = 600,
    maxLines = 2,
    size,
    minSize = 30,
    maxSize = 220,
    lineGap = 1.06,
    balance = true,
    pauseBefore = [],
  } = opts;
  const words = text.trim().split(/\s+/).filter(Boolean);
  const fontSize = size ?? fitSize(words, measure, { maxWidth, minSize, maxSize, maxLines, balance });
  const { lines } = breakLines(words, measure, { maxWidth, size: fontSize, balance, pauseBefore });
  const lineHeight = fontSize * lineGap;
  const totalHeight = lineHeight * lines.length;
  const laid = lines.map((line, i) => {
    const text2 = line.words.join(' ');
    const measured = layoutLine(text2, measure, { size: fontSize, optical: true });
    return {
      index: i,
      text: text2,
      width: measured.width,
      glyphs: measured.glyphs,
      y: i * lineHeight - (totalHeight - lineHeight) / 2,
      startWord: line.start,
      endWord: line.end,
    };
  });
  const widest = laid.reduce((m, l) => Math.max(m, l.width), 0);
  return { fontSize, lines: laid, width: widest, height: totalHeight, lineHeight, maxLines };
}

export function dynamicLineBreaks(words, widthAt, { maxWidth, minWords = 1, maxWords = 4 } = {}) {
  const out = [];
  let current = [];
  for (const w of words) {
    const candidate = [...current, w];
    const fits = widthAt(candidate.join(' ')) <= maxWidth && candidate.length <= maxWords;
    if (!fits && current.length >= minWords) {
      out.push(current.join(' '));
      current = [w];
    } else {
      current = candidate;
    }
  }
  if (current.length) out.push(current.join(' '));
  return out;
}

export function adaptiveSizeForSafeArea({ safeWidth, safeHeight, letterCount, maxLines = 2, capHeightRatio = 0.72 }) {
  const perLine = Math.ceil(letterCount / maxLines);
  const byWidth = safeWidth / Math.max(1, perLine * 0.52);
  const byHeight = safeHeight / Math.max(1, maxLines * capHeightRatio * 1.06);
  return Math.min(byWidth, byHeight);
}

export const lerpTracking = (from, to, t) => lerp(from, to, clamp(t));
