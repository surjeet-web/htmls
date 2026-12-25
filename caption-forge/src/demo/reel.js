export const DEMO_TRANSCRIPT = [
  { text: 'Ever wonder how to make these viral captions', at: 0.0 },
  { text: "Well it's super easy", at: 1.9 },
  { text: 'Well good news the Christmas captions are super easy', at: 4.6 },
  { text: 'but we got more good news for you', at: 7.6 },
  { text: 'We have a present for you', at: 9.1 },
  { text: "Want to know what's in the box?", at: 11.0 },
  { text: 'comment edit', at: 12.6 },
  { text: 'You heard him', at: 13.4 },
  { text: 'comment edit', at: 14.0 },
];

export const DEMO_SEGMENTS = DEMO_TRANSCRIPT.map((line, i) => {
  const next = DEMO_TRANSCRIPT[i + 1]?.at ?? 14.7;
  return {
    text: line.text,
    start: line.at,
    end: Math.min(next - 0.08, line.at + 2.4),
    energy: [0.22, 0.15, 0.28, 0.2, 0.34, 0.26, 0.3, 0.18, 0.32][i] ?? 0.24,
    pitch: [185, 150, 200, 172, 214, 196, 206, 158, 208][i] ?? 180,
    pitchRange: [0.42, 0.18, 0.5, 0.3, 0.58, 0.44, 0.46, 0.2, 0.52][i] ?? 0.3,
  };
});

export const DEMO_DURATION = 14.7;

export function transcriptText() {
  return DEMO_TRANSCRIPT.map((l) => l.text).join('\n');
}

export function segmentsFromTranscript(text, duration = DEMO_DURATION) {
  const lines = text
    .split(/\n+/)
    .map((l) => l.trim())
    .filter(Boolean);
  if (!lines.length) return [];
  const per = duration / lines.length;
  return lines.map((line, i) => ({
    text: line,
    start: i * per,
    end: Math.min(duration, (i + 1) * per - 0.06),
  }));
}

export function splitWordsWithTimings(segments, words) {
  const out = [];
  let cursor = 0;
  for (const seg of segments) {
    const tokens = String(seg.text).trim().split(/\s+/).filter(Boolean);
    const times = words.slice(cursor, cursor + tokens.length);
    out.push({
      ...seg,
      wordTimes: tokens.map((w, i) => ({
        word: w,
        start: times[i]?.start ?? seg.start,
        end: times[i]?.end ?? seg.end,
      })),
    });
    cursor += tokens.length;
  }
  return out;
}
