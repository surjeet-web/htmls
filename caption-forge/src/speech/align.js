import { clamp } from '../core/math.js';
import { syllabify } from '../typography/layout.js';

const CLASS_LOUDNESS = {
  vowel: 0.92,
  diphthong: 0.88,
  nasal: 0.62,
  liquid: 0.58,
  fricative: 0.4,
  stop: 0.24,
  silence: 0.05,
};

const VOWELS = 'aeiouy';
const FRICATIVES = 'fsvhzxwj';
const STOPS = 'pbtdkgcq';
const NASALS = 'mn';
const LIQUIDS = 'lr';

export function classifyCluster(cluster) {
  const c = cluster.toLowerCase();
  const hasVowel = [...c].some((ch) => VOWELS.includes(ch));
  if (hasVowel) return c.length > 2 ? 'diphthong' : 'vowel';
  if ([...c].some((ch) => NASALS.includes(ch))) return 'nasal';
  if ([...c].some((ch) => LIQUIDS.includes(ch))) return 'liquid';
  if ([...c].some((ch) => FRICATIVES.includes(ch))) return 'fricative';
  if ([...c].some((ch) => STOPS.includes(ch))) return 'stop';
  return 'fricative';
}

export function pseudoPhones(word) {
  const syls = syllabify(word);
  const units = [];
  for (const syl of syls) {
    const clusters = syl.match(/[^aeiouy]*[aeiouy]+[^aeiouy]*/gi) ?? [syl];
    for (const cluster of clusters) {
      const kind = classifyCluster(cluster);
      units.push({
        kind,
        text: cluster,
        loudness: CLASS_LOUDNESS[kind] ?? 0.5,
        weight: kind === 'vowel' || kind === 'diphthong' ? 1.35 : 0.75,
      });
    }
  }
  if (!units.length) units.push({ kind: 'vowel', text: word, loudness: 0.9, weight: 1.2 });
  return units;
}

export function wordProfiles(words) {
  return words.map((word) => {
    const units = pseudoPhones(word);
    const total = units.reduce((s, u) => s + u.weight, 0) || 1;
    return {
      word,
      units,
      durationWeight: total,
      syllables: units.filter((u) => u.kind === 'vowel' || u.kind === 'diphthong').length || 1,
      profile: units.map((u) => u.loudness),
    };
  });
}

export function dtwAlignment(expected, observed, { band = 0.35, stepPenalty = 0.02 } = {}) {
  const n = expected.length;
  const m = observed.length;
  if (!n || !m) return { path: [], cost: Infinity, score: 0 };
  const width = Math.max(4, Math.ceil(Math.max(n, m) * band));
  const cost = Array.from({ length: n + 1 }, () => new Float64Array(m + 1).fill(Infinity));
  const back = Array.from({ length: n + 1 }, () => new Int8Array(m + 1).fill(-1));
  cost[0][0] = 0;
  for (let i = 1; i <= n; i += 1) {
    const jStart = Math.max(1, Math.floor((i / n) * m) - width);
    const jEnd = Math.min(m, Math.ceil((i / n) * m) + width);
    for (let j = jStart; j <= jEnd; j += 1) {
      const local = Math.abs(expected[i - 1] - observed[j - 1]);
      let best = Infinity;
      let from = -1;
      if (cost[i - 1][j - 1] + local < best) {
        best = cost[i - 1][j - 1] + local;
        from = 0;
      }
      if (cost[i - 1][j] + local + stepPenalty < best) {
        best = cost[i - 1][j] + local + stepPenalty;
        from = 1;
      }
      if (cost[i][j - 1] + local + stepPenalty < best) {
        best = cost[i][j - 1] + local + stepPenalty;
        from = 2;
      }
      cost[i][j] = best;
      back[i][j] = from;
    }
  }
  let i = n;
  let j = m;
  const path = [];
  let score = 0;
  while (i > 0 && j > 0) {
    const local = Math.abs(expected[i - 1] - observed[j - 1]);
    score += 1 - local;
    path.push([i - 1, j - 1]);
    const from = back[i][j];
    if (from === 0) {
      i -= 1;
      j -= 1;
    } else if (from === 1) {
      i -= 1;
    } else if (from === 2) {
      j -= 1;
    } else break;
  }
  path.reverse();
  return { path, cost: cost[n][m], score: path.length ? score / path.length : 0 };
}

function pairByMonotone(units, nuclei) {
  const mapping = new Array(units.length).fill(null);
  if (!nuclei.length) return mapping;
  const ratio = (nuclei.length - 1) / Math.max(1, units.length - 1);
  for (let u = 0; u < units.length; u += 1) {
    const idx = Math.round(u * ratio);
    mapping[u] = nuclei[Math.min(nuclei.length - 1, Math.max(0, idx))];
  }
  return mapping;
}

export function forcedAlign(words, { times, energy, nuclei = [], pauses = [], frameRate } = {}) {
  const rate = frameRate ?? 1 / ((times?.[1] ?? 0.01) - (times?.[0] ?? 0));
  const profiles = wordProfiles(words);
  if (!times || !energy || !energy.length) {
    const per = 0.32;
    let cursor = 0;
    return {
      words: profiles.map((p) => {
        const start = cursor;
        cursor += per * Math.max(1, p.syllables);
        return { word: p.word, start, end: cursor, confidence: 0 };
      }),
      score: 0,
    };
  }
  const maxE = Math.max(...energy) || 1;
  const norm = Array.from(energy, (v) => v / maxE);
  const frames = norm.map((v, i) => ({ t: times[i], v }));
  const onset = frames.findIndex((f) => f.v > 0.12);
  const offsetIdx = frames.length - 1 - [...frames].reverse().findIndex((f) => f.v > 0.12);
  const spanStart = onset >= 0 ? times[Math.max(0, onset)] : times[0];
  const spanEnd = times[Math.min(times.length - 1, Math.max(0, offsetIdx))];
  const totalUnits = profiles.reduce((s, p) => s + p.units.length, 0) || 1;
  const usableSpan = Math.max(0.2, spanEnd - spanStart);
  let cursor = spanStart;
  const result = [];
  for (const p of profiles) {
    const frac = p.units.length / totalUnits;
    const nominal = usableSpan * frac;
    const i0 = Math.max(0, Math.floor(cursor * rate));
    const i1 = Math.min(norm.length, Math.ceil((cursor + nominal) * rate));
    const observed = norm.slice(i0, i1);
    const expected = [];
    for (const u of p.units) {
      const k = Math.max(1, Math.round((u.weight / p.durationWeight) * observed.length));
      for (let x = 0; x < k; x += 1) expected.push(u.loudness);
    }
    const align = dtwAlignment(expected.slice(0, Math.max(1, observed.length + 2)), observed);
    result.push({ word: p.word, start: cursor, end: cursor + nominal, confidence: clamp(align.score), units: p.units.length });
    cursor += nominal;
  }
  const nucleiMap = [];
  if (nuclei.length >= profiles.reduce((s, p) => s + p.syllables, 0) * 0.6) {
    const expanded = [];
    for (const p of profiles) for (let s = 0; s < p.syllables; s += 1) expanded.push(p.word);
    const mapping = pairByMonotone(expanded, nuclei);
    for (let i = 0; i < expanded.length; i += 1) {
      const n = mapping[i];
      if (!n) continue;
      if (!nucleiMap.length || nucleiMap[nucleiMap.length - 1].word !== expanded[i]) {
        nucleiMap.push({ word: expanded[i], time: n.time });
      }
    }
  }
  for (let i = 0; i < result.length; i += 1) {
    const prevWord = nucleiMap.find((x) => x.word === result[i].word);
    if (prevWord) {
      const nextIdx = result[i + 1] ? nucleiMap.find((x) => x.word === result[i + 1].word) : null;
      const start = Math.max(result[i].start, prevWord.time - 0.12);
      const end = nextIdx ? nextIdx.time - 0.09 : Math.min(result[i].end + 0.2, spanEnd);
      if (end > start + 0.06) {
        result[i].start = start;
        result[i].end = end;
        result[i].confidence = Math.min(0.99, result[i].confidence + 0.12);
      }
    }
    const pause = pauses.find((x) => x.start > result[i].start && x.end < result[i].end + 0.05);
    if (pause) result[i].pauseAfter = pause.duration;
  }
  for (let i = 1; i < result.length; i += 1) {
    if (result[i].start < result[i - 1].end) {
      const mid = (result[i].start + result[i - 1].end) / 2;
      result[i - 1].end = mid;
      result[i].start = mid;
    }
  }
  return { words: result, score: result.reduce((s, w) => s + w.confidence, 0) / (result.length || 1) };
}

export function phonemeTimeline(wordTimings, frameRate) {
  const out = [];
  for (const w of wordTimings) {
    const units = pseudoPhones(w.word);
    const total = units.reduce((s, u) => s + u.weight, 0) || 1;
    let t = w.start;
    for (const u of units) {
      const d = ((w.end - w.start) * u.weight) / total;
      out.push({ kind: u.kind, text: u.text, start: t, end: t + d, word: w.word });
      t += d;
    }
  }
  return out.map((p) => ({ ...p, startFrame: Math.round(p.start * frameRate), endFrame: Math.round(p.end * frameRate) }));
}
