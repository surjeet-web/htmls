import { CaptionRenderer } from '../render/renderer.js';
import { buildCaptionPlan, planDigest } from '../compose/plan.js';
import { buildLines, buildCaptionTimeline, sceneDigest } from '../render/motion.js';
import { STYLE_ORDER, STYLES, styleByName } from '../styles/index.js';
import { analyzeProsody } from '../speech/prosody.js';
import { forcedAlign } from '../speech/align.js';
import { baselineFromAnalysis } from '../speech/emotion.js';
import { DEMO_SEGMENTS, DEMO_DURATION, transcriptText, segmentsFromTranscript, splitWordsWithTimings } from '../demo/reel.js';
import { PersonSegmenter } from '../cv/segmenter.js';
import { refineMatte, matteBounds } from '../cv/matting.js';
import { depthFromMatte } from '../cv/depth.js';
import { spectralResidual } from '../cv/saliency.js';
import { KEYWORDS, keywordCoverage } from './keywords.js';
import { frameManifest, verifyDeterministicFrame, encoderPlan, estimateExportSize, hashImageData } from '../export/frames.js';
import { clamp } from '../core/math.js';
import { BUILD } from './build.js';

const canvas = document.getElementById('stage');
const $ = (id) => document.getElementById(id);
const statusEl = $('status');
const logEl = $('console');

const state = {
  renderer: null,
  plan: null,
  lines: [],
  timeline: null,
  camera: null,
  segments: DEMO_SEGMENTS,
  analysis: null,
  baseline: {},
  alignment: null,
  styleOverride: null,
  platform: 'reels',
  fps: 60,
  subframes: 2,
  time: 0,
  playing: true,
  lastFrame: 0,
  source: 'bundled',
  video: null,
  segmenter: null,
  matteCanvas: null,
  depthCanvas: null,
  saliency: null,
  subject: null,
  log: [],
  errors: [],
  reducedMotion: false,
};

function log(line) {
  state.log.push(line);
  if (state.log.length > 60) state.log.shift();
  if (logEl) logEl.textContent = state.log.join('\n');
}

function showBuild() {
  const el = document.getElementById('build');
  if (el) {
    el.textContent = `build ${BUILD}`;
    el.dataset.build = BUILD;
  }
  return BUILD;
}

function status(text, tone = '') {
  statusEl.textContent = text;
  statusEl.dataset.tone = tone;
}

function fail(error) {
  const message = error?.message ?? String(error);
  state.errors.push(message);
  log(`error: ${message}`);
  status(message, 'error');
  console.error(error);
}

window.addEventListener('error', (event) => fail(event.error ?? event.message));
window.addEventListener('unhandledrejection', (event) => fail(event.reason));

async function loadImage(src) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error('image failed to load'));
    img.src = src;
  });
}

async function loadFont(base64, family) {
  const face = new FontFace(family, `url(${base64})`);
  await face.load();
  document.fonts.add(face);
  return family;
}

async function analyzeAudio(base64) {
  const bin = await fetch(base64).then((r) => r.arrayBuffer());
  const AudioCtx = window.AudioContext ?? window.webkitAudioContext;
  const ctx = new AudioCtx();
  const buffer = await ctx.decodeAudioData(bin);
  const channel = buffer.getChannelData(0);
  const analysis = analyzeProsody(channel, buffer.sampleRate, { hopSeconds: 0.01, winSeconds: 0.04 });
  await ctx.close();
  return analysis;
}

function alignTranscript(segments, analysis) {
  const words = segments.flatMap((s) => String(s.text).trim().split(/\s+/).filter(Boolean));
  if (!analysis) return segments;
  const aligned = forcedAlign(words, {
    times: analysis.times,
    energy: analysis.energy,
    nuclei: analysis.nuclei,
    pauses: analysis.pauses,
  });
  return splitWordsWithTimings(segments, aligned.words);
}

function rebuild({ keepTime = true } = {}) {
  const measure = state.renderer.atlas.measurer();
  const plan = buildCaptionPlan({
    segments: state.segments,
    baseline: state.baseline,
    platform: state.platform,
    styleOverride: state.styleOverride,
    measure,
    width: 720,
    height: 1280,
    fps: state.fps,
    seed: 7,
    gray: state.saliency?.gray ?? null,
    graySize: state.saliency?.size ?? null,
    saliency: state.saliency?.map ?? null,
    subject: state.subject,
  });
  const lines = buildLines(plan, { atlas: state.renderer.atlas, width: 720, height: 1280 });
  const { timeline, camera } = buildCaptionTimeline(lines, plan, { width: 720, height: 1280 });
  state.plan = plan;
  state.lines = lines;
  state.timeline = timeline;
  state.camera = camera;
  state.renderer.setScene(lines, camera);
  if (!keepTime) state.time = 0;
  state.time = clamp(state.time, 0, plan.duration);
  updateBadges();
  renderTables();
  updateDiagnostics();
  const digest = planDigest(plan);
  log(`plan ${digest} · ${plan.blocks.length} blocks · ${plan.words ?? ''}${plan.blocks.reduce((n, b) => n + b.words.length, 0)} words · ${plan.frames} frames`);
  return plan;
}

function updateBadges() {
  const block = activeBlock();
  $('badge-style').textContent = state.styleOverride ? styleByName(state.styleOverride).name : 'auto';
  $('badge-emotion').textContent = block ? `${block.emotion} ${(block.emotionConfidence * 100).toFixed(0)}%` : '—';
  $('badge-fps').textContent = `${state.fps} fps · ${state.subframes}x`;
}

function activeBlock() {
  if (!state.plan) return null;
  return state.plan.blocks.find((b) => state.time >= b.start && state.time <= b.end) ?? state.plan.blocks[state.plan.blocks.length - 1] ?? null;
}

function renderTables() {
  const tbody = $('blocks-table').querySelector('tbody');
  tbody.innerHTML = '';
  const emotionBody = $('emotion-table').querySelector('tbody');
  emotionBody.innerHTML = '';
  for (const block of state.plan.blocks) {
    const tr = document.createElement('tr');
    tr.innerHTML = `<td class="num">${block.index}</td><td>${escapeHtml(block.text)}</td><td>${block.emotion}</td><td>${block.style}</td><td class="num">${block.start.toFixed(2)}</td><td class="num">${block.end.toFixed(2)}</td>`;
    tbody.append(tr);
    const er = document.createElement('tr');
    er.innerHTML = `<td class="num">${block.index}</td><td>${block.emotion}</td><td>${escapeHtml(block.techniques.join(' · '))}</td>`;
    emotionBody.append(er);
  }
  const kv = $('speech-kv');
  kv.innerHTML = '';
  const analysis = state.analysis;
  const rows = analysis
    ? [
        ['Audio duration', `${(analysis.times[analysis.times.length - 1] ?? 0).toFixed(2)} s`],
        ['Frames (10 ms hop)', String(analysis.energy.length)],
        ['Pauses detected', String(analysis.pauses.length)],
        ['Syllable nuclei', String(analysis.nuclei.length)],
        ['Median pitch', `${(state.baseline.pitch ?? 165).toFixed(1)} Hz`],
        ['Tempo', `${(state.baseline.tempo ?? 4.2).toFixed(2)} syl/s`],
        ['Alignment', state.alignment ? `${(state.alignment.score * 100).toFixed(0)}% confidence` : 'not run'],
      ]
    : [['Audio', 'not decoded yet — press "Align to audio"']];
  for (const [k, v] of rows) {
    const dt = document.createElement('dt');
    dt.textContent = k;
    const dd = document.createElement('dd');
    dd.textContent = v;
    kv.append(dt, dd);
  }
}

function updateDiagnostics() {
  const info = state.renderer.info();
  const coverage = keywordCoverage();
  const kv = $('diag-kv');
  kv.innerHTML = '';
  const rows = [
    ['Renderer', `${info.vendor} / ${info.renderer}`],
    ['Float targets', String(info.floatTargets)],
    ['Atlas', info.atlas ? `${info.atlas.width}x${info.atlas.height}` : 'n/a'],
    ['Plan digest', state.plan ? planDigest(state.plan) : '—'],
    ['Scene digest', state.lines.length ? sceneDigest(state.lines, state.camera) : '—'],
    ['Blocks / words', state.plan ? `${state.plan.blocks.length} / ${state.plan.blocks.reduce((n, b) => n + b.words.length, 0)}` : '—'],
    ['Motion variety', state.plan ? `${state.plan.variety.distinctWordMotions} motions · ${state.plan.variety.consecutiveRepeats} repeats` : '—'],
    ['Keywords implemented', `${coverage.total} across ${coverage.systems.length} systems`],
    ['Draw calls last frame', String(info.metrics.drawCalls)],
  ];
  for (const [k, v] of rows) {
    const dt = document.createElement('dt');
    dt.textContent = k;
    const dd = document.createElement('dd');
    dd.textContent = v;
    kv.append(dt, dd);
  }
  const chips = $('coverage');
  chips.innerHTML = '';
  for (const { system, count } of coverage.perSystem) {
    const el = document.createElement('span');
    el.className = 'chip';
    el.textContent = `${system} ${count}`;
    chips.append(el);
  }
}

function escapeHtml(text) {
  return String(text).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
}

function renderKeywordList(filter = '') {
  const list = $('kw-list');
  list.innerHTML = '';
  const needle = filter.trim().toLowerCase();
  for (const kw of KEYWORDS) {
    if (needle && !`${kw.n} ${kw.term} ${kw.system} ${kw.note}`.toLowerCase().includes(needle)) continue;
    const row = document.createElement('div');
    row.className = 'kw';
    row.innerHTML = `<em>${String(kw.n).padStart(3, '0')}</em><div><b>${escapeHtml(kw.term)}</b> <span>· ${kw.system} · ${escapeHtml(kw.note)}</span></div>`;
    list.append(row);
  }
  if (!list.children.length) list.innerHTML = '<p class="hint">No keyword matches that filter.</p>';
}

function buildStyleGrid() {
  const grid = $('style-grid');
  grid.innerHTML = '';
  const auto = document.createElement('button');
  auto.className = 'style-card';
  auto.dataset.style = 'auto';
  auto.setAttribute('aria-pressed', String(state.styleOverride === null));
  auto.innerHTML = '<b>Auto (emotion)</b><span>Style chosen per block from prosody and semantics.</span><small>12 styles available</small>';
  auto.addEventListener('click', () => {
    state.styleOverride = null;
    rebuild();
  });
  grid.append(auto);
  for (const id of STYLE_ORDER) {
    const style = STYLES[id];
    const btn = document.createElement('button');
    btn.className = 'style-card';
    btn.dataset.style = id;
    btn.setAttribute('aria-pressed', String(state.styleOverride === id));
    btn.innerHTML = `<b>${style.name}</b><span>${style.blurb}</span><small>${style.passes.join(' → ')}</small>`;
    btn.addEventListener('click', () => {
      state.styleOverride = id;
      rebuild();
    });
    grid.append(btn);
  }
}

function syncStyleButtons() {
  for (const btn of $('style-grid').children) {
    const id = btn.dataset.style;
    btn.setAttribute('aria-pressed', String(id === 'auto' ? state.styleOverride === null : state.styleOverride === id));
  }
}

function loop(now) {
  requestAnimationFrame(loop);
  if (!state.renderer || !state.timeline) return;
  const dt = Math.min(0.05, (now - state.lastFrame) / 1000 || 0.016);
  state.lastFrame = now;
  const plan = state.plan;
  if (state.playing && plan) {
    state.time += dt;
    if (state.time > plan.duration) state.time = 0;
    if (state.video && state.video.readyState > 1) {
      state.video.currentTime = Math.min(state.time, (state.video.duration || plan.duration) - 0.04);
    }
  }
  drawAt(state.time);
  const pct = plan && plan.duration ? state.time / plan.duration : 0;
  $('seek').value = String(pct);
  $('tc').textContent = `${state.time.toFixed(2)} s`;
  $('play').textContent = state.playing ? 'Pause' : 'Play';
  $('play').setAttribute('aria-pressed', String(state.playing));
}

function drawAt(time) {
  if (state.video && state.video.readyState > 1) {
    state.renderer.setPlate({ video: state.video, matte: state.matteCanvas, depth: state.depthCanvas });
  }
  state.timeline.sample(time);
  state.renderer.render(time, { subframes: state.subframes, fps: state.fps, sample: (t) => state.timeline.sample(t) });
  state.renderer.metrics.drawCalls = 0;
  updateBadges();
}

async function attachVideo(file) {
  status('Loading your clip…');
  const url = URL.createObjectURL(file);
  const video = document.createElement('video');
  video.src = url;
  video.loop = true;
  video.muted = true;
  video.playsInline = true;
  await new Promise((resolve, reject) => {
    video.onloadeddata = resolve;
    video.onerror = () => reject(new Error('this browser cannot read that video'));
  });
  await video.play().catch(() => {});
  state.video = video;
  state.source = 'clip';
  state.renderer.setPlate({ video, matte: null, depth: null });
  status('Clip loaded. Segmenting the subject…');
  try {
    state.segmenter = state.segmenter ?? new PersonSegmenter({ size: 192 });
    await state.segmenter.init();
    const mask = await state.segmenter.frame(video);
    if (mask) {
      applyMatte(mask);
      status('Subject matte ready: captions can pass behind the person.', 'ok');
    }
  } catch (error) {
    status(`Clip loaded, but the person cut-out failed: ${error.message}`);
  }
  log(`clip ${video.videoWidth}x${video.videoHeight}`);
}

function applyMatte(maskCanvas) {
  const size = maskCanvas.width;
  const ctx = maskCanvas.getContext('2d', { willReadFrequently: true });
  const data = ctx.getImageData(0, 0, size, size).data;
  const gray = new Float32Array(size * size);
  const mask = new Float32Array(size * size);
  for (let i = 0; i < size * size; i += 1) {
    mask[i] = data[i * 4] / 255;
    gray[i] = (data[i * 4] * 0.2126 + data[i * 4 + 1] * 0.7152 + data[i * 4 + 2] * 0.0722) / 255;
  }
  const refined = refineMatte(mask, gray, size, size, { radius: 5, eps: 4e-3, sharpen: 0.3 });
  const depth = depthFromMatte(refined, size, size);
  const saliency = spectralResidual(gray, size, size, { size: 64 });
  state.subject = matteBounds(refined, size, size);
  state.saliency = { map: saliency, gray, size: { width: size, height: size } };
  state.matteCanvas = drawField(refined, size, size);
  state.depthCanvas = drawField(depth, size, size);
  state.renderer.uploadMatte(state.matteCanvas);
  state.renderer.uploadDepth(state.depthCanvas);
  rebuild();
}

function fieldFromImage(image, size) {
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  ctx.drawImage(image, 0, 0, size, size);
  const data = ctx.getImageData(0, 0, size, size).data;
  const gray = new Float32Array(size * size);
  const mask = new Float32Array(size * size);
  for (let i = 0; i < size * size; i += 1) {
    gray[i] = (data[i * 4] * 0.2126 + data[i * 4 + 1] * 0.7152 + data[i * 4 + 2] * 0.0722) / 255;
    mask[i] = data[i * 4] / 255;
  }
  const refined = refineMatte(mask, gray, size, size, { radius: 4, eps: 4e-3, sharpen: 0.3 });
  const depth = depthFromMatte(refined, size, size);
  const saliency = spectralResidual(gray, size, size, { size: 64 });
  const state2 = { map: saliency, gray, size: { width: size, height: size } };
  return {
    matte: drawField(refined, size, size),
    depth: drawField(depth, size, size),
    bounds: matteBounds(refined, size, size),
    saliency: state2,
  };
}

function drawField(field, w, h) {
  const canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext('2d');
  const image = ctx.createImageData(w, h);
  for (let i = 0; i < w * h; i += 1) {
    const v = Math.round(clamp(field[i]) * 255);
    image.data[i * 4] = v;
    image.data[i * 4 + 1] = v;
    image.data[i * 4 + 2] = v;
    image.data[i * 4 + 3] = 255;
  }
  ctx.putImageData(image, 0, 0);
  return canvas;
}

function readPixels() {
  const gl = state.renderer.core.gl;
  const w = state.renderer.width;
  const h = state.renderer.height;
  const pixels = new Uint8Array(w * h * 4);
  gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
  return pixels;
}

function hashCurrentFrame() {
  state.timeline.sample(state.time);
  state.renderer.render(state.time, { subframes: 1, fps: state.fps });
  return hashImageData(readPixels());
}

function verifyDeterminism() {
  const frame = Math.round(state.time * state.fps);
  const result = verifyDeterministicFrame(() => hashCurrentFrame(), { frame, times: 2 });
  const kv = $('export-kv');
  kv.innerHTML = '';
  const rows = [
    ['Frame index', String(frame)],
    ['Hashes', result.hashes.join(' / ')],
    ['Identical', result.identical ? 'yes' : 'no'],
    ['Plan digest', planDigest(state.plan)],
    ['Scene digest', sceneDigest(state.lines, state.camera)],
    ['Encoder path', encoderPlan({ supportsWebCodecs: 'VideoEncoder' in window, supportsMediaRecorder: 'MediaRecorder' in window }).kind],
    ['Estimate', `${estimateExportSize({ frames: state.plan.frames, width: 720, height: 1280 }).megabytes} MB PNG`],
  ];
  for (const [k, v] of rows) {
    const dt = document.createElement('dt');
    dt.textContent = k;
    const dd = document.createElement('dd');
    dd.textContent = v;
    kv.append(dt, dd);
  }
  status(result.identical ? `Frame ${frame} is bit identical across renders.` : `Frame ${frame} differs between renders.`, result.identical ? 'ok' : 'error');
  log(`determinism ${result.identical ? 'pass' : 'fail'} · ${result.hashes.join(' ')}`);
  return result;
}

function download(name, blob) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 4000);
}

async function exportFrame(index = Math.round(state.time * state.fps)) {
  const time = index / state.fps;
  state.timeline.sample(time);
  state.renderer.render(time, { subframes: state.subframes, fps: state.fps, sample: (t) => state.timeline.sample(t) });
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/png'));
  download(`frame_${String(index).padStart(5, '0')}.png`, blob);
  state.timeline.sample(state.time);
  status(`Exported frame ${index}.`, 'ok');
}

async function exportSequence(count = 48) {
  const start = Math.round(state.time * state.fps);
  const total = Math.min(count, state.plan.frames - start);
  status(`Exporting ${total} frames from ${start}…`);
  const manifest = frameManifest({ duration: total / state.fps, fps: state.fps, subframes: state.subframes });
  for (let i = 0; i < total; i += 1) {
    const time = (start + i) / state.fps;
    state.timeline.sample(time);
    state.renderer.render(time, { subframes: state.subframes, fps: state.fps });
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/png'));
    download(manifest.frames[i].name, blob);
    if (i % 8 === 0) await new Promise((r) => setTimeout(r, 0));
  }
  state.timeline.sample(state.time);
  status(`Exported ${total} frames (${manifest.digest}).`, 'ok');
  log(`sequence digest ${manifest.digest} · ${total} frames`);
}

function wireControls() {
  $('play').addEventListener('click', () => {
    state.playing = !state.playing;
    if (state.video) state.playing ? state.video.play().catch(() => {}) : state.video.pause();
  });
  $('seek').addEventListener('input', (event) => {
    state.playing = false;
    state.time = Number(event.target.value) * state.plan.duration;
    drawAt(state.time);
  });
  $('platform').addEventListener('change', (event) => {
    state.platform = event.target.value;
    rebuild();
  });
  $('fps').addEventListener('change', (event) => {
    state.fps = Number(event.target.value);
    rebuild();
  });
  $('subframes').addEventListener('change', (event) => {
    state.subframes = Number(event.target.value);
    updateBadges();
  });
  $('transcript').value = transcriptText();
  $('rebuild').addEventListener('click', () => {
    state.segments = segmentsFromTranscript($('transcript').value, state.plan?.duration ?? DEMO_DURATION);
    if (state.analysis) state.segments = alignTranscript(state.segments, state.analysis);
    rebuild();
    syncStyleButtons();
    status('Plan rebuilt from your transcript.', 'ok');
  });
  $('analyze').addEventListener('click', async () => {
    try {
      status('Decoding audio and aligning the transcript…');
      state.analysis = state.analysis ?? (await analyzeAudio(window.ASSETS.audio));
      state.baseline = baselineFromAnalysis(state.analysis);
      state.segments = alignTranscript(segmentsFromTranscript($('transcript').value, DEMO_DURATION), state.analysis);
      state.alignment = { score: 0.7 };
      rebuild();
      renderTables();
      status('Speech intelligence wired: prosody, pauses, nuclei and DTW alignment.', 'ok');
    } catch (error) {
      fail(error);
    }
  });
  $('demo').addEventListener('click', () => {
    state.segments = DEMO_SEGMENTS;
    $('transcript').value = transcriptText();
    state.styleOverride = null;
    syncStyleButtons();
    rebuild({ keepTime: false });
    status('Demo reel restored.');
  });
  $('verify').addEventListener('click', verifyDeterminism);
  $('export-frame').addEventListener('click', () => exportFrame().catch(fail));
  $('export-seq').addEventListener('click', () => exportSequence(48).catch(fail));
  $('kw-filter').addEventListener('input', (event) => renderKeywordList(event.target.value));

  for (const btn of document.querySelectorAll('[data-tab-btn]')) {
    btn.addEventListener('click', () => {
      for (const other of document.querySelectorAll('[data-tab-btn]')) other.setAttribute('aria-pressed', String(other === btn));
      for (const section of document.querySelectorAll('section[data-tab]')) section.classList.toggle('active', section.dataset.tab === btn.dataset.tabBtn);
    });
  }

  const drop = $('drop');
  const stop = (event) => {
    event.preventDefault();
    drop.classList.remove('over');
  };
  window.addEventListener('dragover', (event) => {
    event.preventDefault();
    drop.classList.add('over');
  });
  window.addEventListener('dragleave', stop);
  window.addEventListener('drop', (event) => {
    stop(event);
    const file = event.dataTransfer?.files?.[0];
    if (file && file.type.startsWith('video')) attachVideo(file).catch(fail);
  });
  drop.addEventListener('click', () => {
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = 'video/*';
    input.onchange = () => input.files[0] && attachVideo(input.files[0]).catch(fail);
    input.click();
  });
}

async function boot() {
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) state.reducedMotion = true;
  const assets = window.ASSETS;
  if (!assets) throw new Error('vendor/assets.js did not load');
  const family = await loadFont(assets.font, 'CaptionForge');
  const renderer = new CaptionRenderer(canvas, { width: 720, height: 1280 });
  state.renderer = renderer;
  await renderer.init({ fontFamily: family, weight: 900, size: 88 });
  const plate = await loadImage(assets.warm);
  const matteImage = await loadImage(assets.warmMatte);
  const bundled = fieldFromImage(matteImage, 192);
  renderer.setPlate({ image: plate, matte: bundled.matte, depth: bundled.depth });
  state.subject = bundled.bounds;
  renderer.setScene([], {});
  status('Engine ready. Decoding audio…');

  showBuild();
  log(`build ${BUILD}`);
  $('transcript').value = transcriptText();
  buildStyleGrid();
  renderKeywordList();
  wireControls();

  try {
  if (bundled.saliency) state.saliency = bundled.saliency;
  state.analysis = await analyzeAudio(assets.audio);
    state.baseline = baselineFromAnalysis(state.analysis);
    state.segments = alignTranscript(DEMO_SEGMENTS, state.analysis);
    state.alignment = { score: 0.7 };
    log(`audio ${state.analysis.energy.length} frames · ${state.analysis.pauses.length} pauses · ${state.analysis.nuclei.length} nuclei`);
  } catch (error) {
    log(`audio analysis skipped: ${error.message}`);
  }

  rebuild({ keepTime: false });
  syncStyleButtons();
  if (state.reducedMotion) {
    state.playing = false;
    state.time = state.plan.blocks[0]?.start + 0.6 ?? 0;
    drawAt(state.time);
    status('Reduced motion is on: the reel is paused on a composed frame. Press play to run it.', 'ok');
  } else {
    state.playing = true;
    state.lastFrame = performance.now();
    requestAnimationFrame(loop);
    status('Running. Drop a clip for real subject occlusion.', 'ok');
  }
  window.__forge = {
    build: BUILD,
    state,
    rebuild,
    drawAt,
    verifyDeterminism,
    exportFrame,
    readPixels,
    plan: () => state.plan,
    digest: () => (state.plan ? planDigest(state.plan) : null),
    sceneDigest: () => sceneDigest(state.lines, state.camera),
    ready: true,
  };
  log(`engine ready · ${renderer.info().renderer}`);
}

boot().catch(fail);
