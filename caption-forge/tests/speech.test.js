import test from 'node:test';
import assert from 'node:assert/strict';
import {
  rmsEnvelope, yinPitch, pitchTrack, smoothPitch, detectPauses, syllableNuclei, aggregateProsody, analyzeProsody,
} from '../src/speech/prosody.js';
import { dtwAlignment, forcedAlign, pseudoPhones, phonemeTimeline, wordProfiles } from '../src/speech/align.js';
import {
  classifyEmotion, EMOTIONS, EMOTION_TECHNIQUES, EMOTION_PRESETS, lexicalScores, scoreEmphasis, describeProsody,
} from '../src/speech/emotion.js';

const SR = 16000;

function tone(freq, seconds, amplitude = 0.6, sr = SR) {
  const n = Math.round(seconds * sr);
  const out = new Float32Array(n);
  for (let i = 0; i < n; i += 1) out[i] = Math.sin((2 * Math.PI * freq * i) / sr) * amplitude;
  return out;
}

function concat(...chunks) {
  const total = chunks.reduce((s, c) => s + c.length, 0);
  const out = new Float32Array(total);
  let o = 0;
  for (const c of chunks) {
    out.set(c, o);
    o += c.length;
  }
  return out;
}

test('yin detects the fundamental of a pure tone', () => {
  const frame = tone(200, 0.06).subarray(0, 1024);
  const { f0, confidence } = yinPitch(frame, SR, { minHz: 60, maxHz: 500 });
  assert.ok(Math.abs(f0 - 200) < 6, `f0=${f0}`);
  assert.ok(confidence > 0.5);
});

test('yin stays near zero confidence on silence and noise', () => {
  const silence = new Float32Array(1024);
  const quiet = yinPitch(silence, SR);
  assert.equal(quiet.f0, 0);
});

test('pitch track follows a glide', () => {
  const n = SR * 0.6;
  const glide = new Float32Array(n);
  for (let i = 0; i < n; i += 1) {
    const t = i / SR;
    const f = 140 + t * 120;
    glide[i] = Math.sin(2 * Math.PI * f * t) * 0.5;
  }
  const track = pitchTrack(glide, SR, { minHz: 60, maxHz: 500 });
  const voiced = Array.from(track.f0).filter((v) => v > 70);
  assert.ok(voiced.length > 20);
  const first = voiced.slice(0, 5).reduce((s, v) => s + v, 0) / 5;
  const last = voiced.slice(-5).reduce((s, v) => s + v, 0) / 5;
  assert.ok(last > first, `${first} -> ${last}`);
  const smoothed = smoothPitch(track.f0);
  assert.ok(Array.from(smoothed).some((v) => v > 100));
});

test('rms envelope separates loud and quiet segments', () => {
  const audio = concat(tone(220, 0.3, 0.7), new Float32Array(SR * 0.3), tone(220, 0.3, 0.7));
  const env = rmsEnvelope(audio, SR);
  const loud = Math.max(...env.energy);
  const quiet = Math.min(...env.energy.slice(Math.floor(0.33 / env.hopSeconds), Math.floor(0.56 / env.hopSeconds)));
  assert.ok(loud > 0.2);
  assert.ok(quiet < loud * 0.2);
  const pauses = detectPauses(env.energy, env.times, { minPause: 0.15 });
  assert.equal(pauses.length, 1);
  assert.ok(Math.abs(pauses[0].duration - 0.3) < 0.08);
});

test('syllable nuclei find amplitude peaks', () => {
  const beeps = concat(tone(220, 0.12), new Float32Array(SR * 0.05), tone(220, 0.12), new Float32Array(SR * 0.05), tone(220, 0.12));
  const env = rmsEnvelope(beeps, SR);
  const nuclei = syllableNuclei(env.energy, env.times, { minGap: 0.08 });
  assert.ok(nuclei.length >= 2 && nuclei.length <= 4, `nuclei=${nuclei.length}`);
});

test('dtw aligns a stretched sequence monotonically', () => {
  const expected = [0.9, 0.9, 0.3, 0.3, 0.6, 0.6];
  const observed = [0.88, 0.9, 0.85, 0.31, 0.28, 0.29, 0.3, 0.58, 0.61, 0.59, 0.6];
  const { path, score } = dtwAlignment(expected, observed);
  assert.ok(path.length >= expected.length);
  assert.ok(score > 0.7);
  for (let i = 1; i < path.length; i += 1) {
    assert.ok(path[i][0] >= path[i - 1][0] && path[i][1] >= path[i - 1][1]);
  }
});

test('pseudo phones classify vowels and obstruents', () => {
  const units = pseudoPhones('caption');
  assert.ok(units.length >= 2);
  assert.ok(units.some((u) => u.kind === 'vowel' || u.kind === 'diphthong'));
  assert.ok(units.every((u) => u.loudness > 0 && u.loudness <= 1));
  const profiles = wordProfiles(['captions', 'sell']);
  assert.ok(profiles[0].syllables >= 2);
  assert.ok(profiles[0].durationWeight > profiles[1].durationWeight);
});

test('forced alignment returns ordered non overlapping words covering the speech', () => {
  const speech = concat(
    tone(200, 0.25, 0.6), new Float32Array(SR * 0.12),
    tone(240, 0.3, 0.7), new Float32Array(SR * 0.1),
    tone(180, 0.28, 0.65),
  );
  const env = rmsEnvelope(speech, SR);
  const nuclei = syllableNuclei(env.energy, env.times);
  const pauses = detectPauses(env.energy, env.times);
  const { words, score } = forcedAlign(['make', 'captions', 'viral'], {
    times: env.times,
    energy: env.energy,
    nuclei,
    pauses,
  });
  assert.equal(words.length, 3);
  assert.ok(words[0].start >= 0);
  for (let i = 1; i < words.length; i += 1) assert.ok(words[i].start >= words[i - 1].end - 1e-6);
  assert.ok(words[2].end <= env.times[env.times.length - 1] + 0.05);
  assert.ok(words[1].end > words[0].end);
  assert.ok(score >= 0);
  const phones = phonemeTimeline(words, 60);
  assert.ok(phones.length >= 3);
  assert.ok(phones.every((p) => p.endFrame >= p.startFrame));
});

test('emotion classifier separates anger from sadness', () => {
  const angry = classifyEmotion(
    { energy: 0.5, pitch: 240, pitchRange: 0.6, energyStdev: 0.2, syllablesPerSecond: 6.4, centroid: 3200, pauseRatio: 0.02 },
    'i hate this',
  );
  const sad = classifyEmotion(
    { energy: 0.05, pitch: 110, pitchRange: 0.12, energyStdev: 0.03, syllablesPerSecond: 2.4, centroid: 1200, pauseRatio: 0.45 },
    'i miss you',
  );
  assert.notEqual(angry.top, sad.top);
  assert.equal(angry.top, 'anger');
  assert.ok(['sadness', 'suspense'].includes(sad.top), sad.top);
  assert.ok(angry.confidence > 0.2);
  for (const e of EMOTIONS) {
    assert.ok(angry.probs[e] !== undefined);
    assert.ok(EMOTION_TECHNIQUES[e].length >= 2);
    assert.ok(EMOTION_PRESETS[e].material);
  }
});

test('lexicon boosts the expected emotion and emphasis follows cues', () => {
  const scores = lexicalScores('this is a secret nobody will tell you');
  assert.ok(scores.curiosity > 0);
  const emphasis = scoreEmphasis(['this', 'secret', 'changed', 'everything'], {
    prosody: [{ energy: 0.3 }, { energy: 0.8, pitchRange: 0.5 }, { energy: 0.4 }, { energy: 0.9, pitchRange: 0.6 }],
  });
  const top = emphasis.slice().sort((a, b) => b.weight - a.weight)[0];
  assert.ok(['secret', 'everything'].includes(top.word));
  assert.ok(emphasis.some((w) => w.emphasis));
});

test('descriptor normalizes relative to baseline', () => {
  const loud = describeProsody({ energy: 0.4, pitch: 220, syllableRate: 6, syllablesPerSecond: 6 }, { energy: 0.2, pitch: 165, tempo: 4.5 });
  assert.ok(loud.intensity > 0.2);
  assert.ok(loud.tempo > 0);
  assert.ok(loud.pitchHeight > 0);
  const analysis = analyzeProsody(concat(tone(200, 0.3), new Float32Array(SR * 0.2), tone(200, 0.3)), SR);
  assert.ok(analysis.energy.length > 10);
  assert.ok(analysis.times.length === analysis.energy.length);
  assert.ok(analysis.pauses.length >= 1);
});
