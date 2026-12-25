import { GLCore } from '../gl/context.js';
import { SHADERS } from '../gl/shaders.js';
import { GlyphAtlas } from './atlas.js';
import { packInstances, columnsFor, visibilitySplit } from './motion.js';
import { subframeTimes } from '../core/clock.js';
import { bloomPyramidWeights } from '../materials/palette.js';

export const GLYPH_ATTRIBUTES = [
  { name: 'aCell', location: 1, size: 4 },
  { name: 'aQuad', location: 2, size: 4 },
  { name: 'aPos', location: 3, size: 4 },
  { name: 'aShape', location: 4, size: 4 },
  { name: 'aTint', location: 5, size: 4 },
];

export class CaptionRenderer {
  constructor(canvas, { width = 720, height = 1280, bloomLevels = 6 } = {}) {
    this.core = new GLCore(canvas, { width, height });
    this.width = width;
    this.height = height;
    this.bloomLevels = bloomLevels;
    this.atlas = null;
    this.lines = [];
    this.camera = null;
    this.plate = { texture: null, matte: null, depth: null, hasMatte: false };
    this.metrics = { frames: 0, drawCalls: 0, lastMs: 0 };
  }

  async init({ fontFamily = 'Outfit', weight = 900, size = 96, charset } = {}) {
    const core = this.core;
    const gl = core.gl;
    this.programs = {
      glyph: core.program('glyph', SHADERS.glyphVertex, SHADERS.glyph),
      plate: core.program('plate', SHADERS.fullscreen, SHADERS.plate),
      down: core.program('down', SHADERS.fullscreen, SHADERS.down),
      up: core.program('up', SHADERS.fullscreen, SHADERS.up),
      streak: core.program('streak', SHADERS.fullscreen, SHADERS.streak),
      post: core.program('post', SHADERS.fullscreen, SHADERS.post),
      raymarch: core.program('raymarch', SHADERS.fullscreen, SHADERS.raymarch),
      particles: core.program('particles', SHADERS.fullscreen, SHADERS.particles),
      mix: core.program('mix', SHADERS.fullscreen, SHADERS.mix),
    };
    this.atlas = new GlyphAtlas(gl, { fontFamily, weight, size, charset });
    this.atlas.build();
    this.atlasTexture = this.atlas.upload(core, { flipY: true });
    this.sceneTarget = core.target(this.width, this.height);
    this.postTarget = core.target(this.width, this.height);
    this.accumTarget = core.target(this.width, this.height);
    this.accumTargetB = core.target(this.width, this.height);
    this.levels = [];
    let w = Math.max(2, Math.round(this.width / 2));
    let h = Math.max(2, Math.round(this.height / 2));
    for (let i = 0; i < this.bloomLevels; i += 1) {
      this.levels.push({ down: core.target(w, h), up: core.target(w, h), width: w, height: h });
      w = Math.max(2, Math.round(w / 2));
      h = Math.max(2, Math.round(h / 2));
    }
    this.streakTarget = core.target(Math.max(2, Math.round(this.width / 4)), Math.max(2, Math.round(this.height / 4)));
    this.streakTargetB = core.target(this.streakTarget.width, this.streakTarget.height);
    this.instances = core.createInstanceBuffer(GLYPH_ATTRIBUTES);
    this.emptyTexture = core.texture({ width: 1, height: 1, data: new Uint8Array([0, 0, 0, 255]) });
    this.whiteTexture = core.texture({ width: 1, height: 1, data: new Uint8Array([255, 255, 255, 255]) });
    gl.disable(gl.DEPTH_TEST);
    gl.enable(gl.BLEND);
    return this;
  }

  setPlate({ image = null, video = null, matte = null, depth = null } = {}) {
    const core = this.core;
    this.plate.texture = this.plate.texture ?? core.texture({ width: 2, height: 2 });
    this.plate.matte = this.plate.matte ?? core.texture({ width: 2, height: 2 });
    this.plate.depth = this.plate.depth ?? core.texture({ width: 2, height: 2 });
    if (image || video) {
      core.upload(this.plate.texture, image ?? video);
      this.plate.width = (image ?? video).width ?? (image ?? video).videoWidth;
      this.plate.height = (image ?? video).height ?? (image ?? video).videoHeight;
    }
    if (matte) core.upload(this.plate.matte, matte);
    if (depth) core.upload(this.plate.depth, depth);
    this.plate.hasMatte = !!matte;
    return this;
  }

  setScene(lines, camera) {
    this.lines = lines;
    this.camera = camera;
    return this;
  }

  uploadMatte(canvas) {
    if (!canvas) return;
    this.plate.matte = this.plate.matte ?? this.core.texture({ width: 1, height: 1 });
    this.core.upload(this.plate.matte, canvas);
    this.plate.hasMatte = true;
  }

  uploadDepth(canvas) {
    if (!canvas) return;
    this.plate.depth = this.plate.depth ?? this.core.texture({ width: 1, height: 1 });
    this.core.upload(this.plate.depth, canvas);
  }

  drawPlate({ subject = false, time = 0 } = {}) {
    const core = this.core;
    const gl = core.gl;
    const cam = this.camera ?? {};
    const p = core.use(this.programs.plate);
    core.bindTexture(0, this.plate.texture ?? this.emptyTexture);
    core.bindTexture(1, this.plate.matte ?? this.emptyTexture);
    core.bindTexture(2, this.plate.depth ?? this.emptyTexture);
    core.setAll(p, {
      uPlate: 0,
      uMatte: 1,
      uDepthMap: 2,
      uSaturation: cam.saturation ?? 1,
      uExposure: cam.exposure ?? 0,
      uFocus: cam.focus ?? 0.2,
      uAperture: cam.aperture ?? 2.8,
      uHasMatte: this.plate.hasMatte ? 1 : 0,
      uSubject: subject ? 1 : 0,
      uTime: time,
      uResolution: [this.width, this.height],
      uVignette: subject ? 0 : cam.vignette ?? 0.3,
      uGrain: subject ? 0 : cam.grain ?? 0.02,
      uZoom: [cam.zoom ?? 1, cam.zoom ?? 1],
      uRotate: cam.rotate ?? 0,
      uPanX: cam.panX ?? 0,
      uPanY: cam.panY ?? 0,
    });
    if (subject) gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    else gl.blendFunc(gl.ONE, gl.ZERO);
    core.drawFullscreen(p);
    this.metrics.drawCalls += 1;
  }

  drawGlyphsFor(list, time, { occlude = false } = {}) {
    const active = list.filter((line) => line.state.opacity > 0.002);
    if (!active.length) return;
    const core = this.core;
    const gl = core.gl;
    const packed = packInstances(active);
    if (!packed.count) return;
    const cols = columnsFor(packed.data, packed.stride);
    this.instances.upload(packed.stride, cols);
    const p = core.use(this.programs.glyph);
    core.bindTexture(0, this.atlasTexture);
    core.bindTexture(1, this.plate.texture ?? this.emptyTexture);
    core.bindTexture(2, this.plate.matte ?? this.emptyTexture);
    core.bindTexture(3, this.plate.depth ?? this.emptyTexture);
    core.setAll(p, {
      uAtlas: 0,
      uBackdrop: 1,
      uMatte: 2,
      uDepthMap: 3,
      uResolution: [this.width, this.height],
      uTime: time,
      uOpacity: 1,
      uDepthSplit: 0.5,
      uOcclude: occlude && this.plate.hasMatte ? 1 : 0,
      uSeed: (this.camera?.seed ?? 0) * 0.001,
    });
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    gl.bindVertexArray(this.instances.vao);
    let cursor = 0;
    for (const line of active) {
      const count = line.glyphs.length;
      if (!count) continue;
      core.setAll(p, {
        uStyle: line.materialId ?? 0,
        uExtrude: line.u.extrude ?? 0,
        uBevel: line.u.bevel ?? 0.02,
        uGlow: line.u.glow ?? 0.2,
        uBlur: line.u.blur ?? 0,
        uGoo: line.u.goo ?? 0,
        uShatter: line.u.shatter ?? 0,
        uFold: line.u.fold ?? 0,
        uParticles: line.u.particles ?? 0,
        uShards: line.u.shards ?? 0,
        uDispersion: line.u.dispersion ?? 0,
        uIor: line.materialUniforms?.ior ?? 1.45,
        uThickness: line.materialUniforms?.thickness ?? 320,
        uTracking: line.state.tracking ?? 0,
        uBox: [line.state.x, line.state.y, line.width / 2, line.fontSize / 2],
        uAccent: line.accent ?? [1, 0.2, 0.4],
      });
      gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, count);
      this.metrics.drawCalls += 1;
      cursor += count;
    }
    gl.bindVertexArray(null);
  }

  buildTargetTexture(line) {
    const core = this.core;
    const gl = core.gl;
    const data = new Uint8Array(64 * 4);
    const glyphs = line.glyphs;
    const cx = line.state.x;
    const cy = line.state.y;
    const halfW = Math.max(1, line.width / 2);
    for (let i = 0; i < 64; i += 1) {
      const g = glyphs[i % Math.max(1, glyphs.length)];
      const jitterX = (Math.sin(i * 12.9898) * 0.5) * (line.fontSize * 0.08);
      const jitterY = (Math.cos(i * 78.233) * 0.5) * (line.fontSize * 0.12);
      const x = g ? cx + (g.px + g.dx) + jitterX : cx + (i / 64 - 0.5) * line.width * 2;
      const y = g ? cy + (g.py + g.dy) + jitterY : cy;
      data[i * 4] = Math.max(0, Math.min(255, Math.round((x / this.width) * 255)));
      data[i * 4 + 1] = Math.max(0, Math.min(255, Math.round((y / this.height) * 255)));
      data[i * 4 + 2] = 0;
      data[i * 4 + 3] = 255;
      void halfW;
    }
    const target = core.texture({ width: 64, height: 1 });
    gl.bindTexture(gl.TEXTURE_2D, target.tex);
    gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, 64, 1, gl.RGBA, gl.UNSIGNED_BYTE, data);
    return target;
  }

  renderSpecialPasses(time) {
    const core = this.core;
    const gl = core.gl;
    const particleLine = this.lines.find((l) => l.particlesMode && l.state.opacity > 0.05 && (l.u.particles ?? 0) > 0.01);
    if (particleLine) {
      const targets = this.buildTargetTexture(particleLine);
      const p = core.use(this.programs.particles);
      core.bindTexture(0, targets);
      core.setAll(p, {
        uTargets: 0,
        uResolution: [this.width, this.height],
        uTime: time,
        uCount: 64,
        uAssembly: 1 - (particleLine.u.particles ?? 0),
        uTint: particleLine.tint,
        uSeed: (particleLine.state.x ?? 0) * 0.01,
      });
      gl.blendFunc(gl.ONE, gl.ONE);
      core.drawFullscreen(p);
      this.metrics.drawCalls += 1;
      gl.deleteTexture(targets.tex);
    }
    const liquid = this.lines.find((l) => l.raymarchMode && l.state.opacity > 0.05);
    if (liquid) {
      const p = core.use(this.programs.raymarch);
      core.bindTexture(0, this.atlasTexture);
      core.bindTexture(1, this.plate.texture ?? this.emptyTexture);
      const cell = liquid.glyphs[0]?.cell ?? { u0: 0, v0: 0, u1: 1, v1: 1 };
      core.setAll(p, {
        uAtlas: 0,
        uBackdrop: 1,
        uResolution: [this.width, this.height],
        uCell: [cell.u0, cell.v0, cell.u1, cell.v1],
        uGlyphSize: [liquid.width, liquid.fontSize * 1.4],
        uDepth: 14 + (liquid.u.extrude ?? 0),
        uBevel: liquid.u.bevel ?? 0.1,
        uTime: time,
        uTint: liquid.tint,
        uTint2: [0.4, 0.45, 0.55],
        uIor: liquid.materialUniforms?.ior ?? 1.5,
        uThickness: liquid.materialUniforms?.thickness ?? 320,
        uSeed: liquid.state.x * 0.01,
      });
      gl.blendFunc(gl.ONE, gl.ONE);
      core.drawFullscreen(p);
      this.metrics.drawCalls += 1;
    }
  }

  compositeFrame(time, target) {
    const gl = this.core.gl;
    const { behind, front } = visibilitySplit(this.lines);
    this.core.bindTarget(target);
    gl.blendFunc(gl.ONE, gl.ZERO);
    this.drawPlate({ time });
    this.drawGlyphsFor(behind, time, { occlude: true });
    if (behind.length && this.plate.hasMatte) this.drawPlate({ subject: true, time });
    this.drawGlyphsFor(front, time, { occlude: false });
    this.renderSpecialPasses(time);
  }

  mixInto(current, incoming, weight, target) {
    const core = this.core;
    const gl = core.gl;
    core.bindTarget(target ?? this.accumTarget);
    const p = core.use(this.programs.mix);
    core.bindTexture(0, current);
    core.bindTexture(1, incoming);
    core.setAll(p, { uA: 0, uB: 1, uWeight: weight });
    gl.blendFunc(gl.ONE, gl.ZERO);
    core.drawFullscreen(p);
    this.metrics.drawCalls += 1;
    return target ?? this.accumTarget;
  }

  bloom(time, sourceTarget = this.sceneTarget) {
    const core = this.core;
    const gl = core.gl;
    const weights = bloomPyramidWeights(this.bloomLevels);
    let source = sourceTarget;
    for (let i = 0; i < this.levels.length; i += 1) {
      const level = this.levels[i];
      core.bindTarget(level.down);
      const p = core.use(this.programs.down);
      core.bindTexture(0, source);
      core.setAll(p, {
        uTex: 0,
        uTexel: [1 / source.width, 1 / source.height],
        uThreshold: i === 0 ? 0.78 : 0,
        uKnee: 0.35,
        uPrefilter: i === 0 ? 1 : 0,
      });
      gl.blendFunc(gl.ONE, gl.ZERO);
      core.drawFullscreen(p);
      source = level.down;
      this.metrics.drawCalls += 1;
    }
    for (let i = this.levels.length - 1; i > 0; i -= 1) {
      const small = this.levels[i];
      const big = this.levels[i - 1];
      core.bindTarget(big.up);
      const p = core.use(this.programs.up);
      core.bindTexture(0, small.down);
      core.setAll(p, { uTex: 0, uTexel: [1 / small.width, 1 / small.height], uWeight: weights.bloom[i] ?? 0.6 });
      gl.blendFunc(gl.ONE, gl.ZERO);
      core.drawFullscreen(p);
      core.bindTarget(big.down);
      const add = core.use(this.programs.up);
      core.bindTexture(0, big.up);
      core.set(p, 'uTexel', [1 / big.width, 1 / big.height]);
      core.set(p, 'uWeight', 1);
      gl.blendFunc(gl.ONE, gl.ONE);
      core.drawFullscreen(add);
      this.metrics.drawCalls += 2;
    }
    gl.blendFunc(gl.ONE, gl.ZERO);
    const streak = core.use(this.programs.streak);
    core.bindTarget(this.streakTarget);
    core.bindTexture(0, this.levels[1]?.down ?? this.sceneTarget);
    core.setAll(streak, { uTex: 0, uTexel: [1 / this.width, 1 / this.height], uLength: 9, uFalloff: 0.82 });
    core.drawFullscreen(streak);
    core.bindTarget(this.streakTargetB);
    core.bindTexture(0, this.streakTarget);
    core.setAll(streak, { uTex: 0, uTexel: [1 / this.streakTarget.width, 1 / this.streakTarget.height], uLength: 6, uFalloff: 0.9 });
    core.drawFullscreen(streak);
    this.metrics.drawCalls += 2;
    return this.levels[0]?.down ?? this.sceneTarget;
  }

  post(time, sourceTarget = this.sceneTarget) {
    const core = this.core;
    const gl = core.gl;
    const cam = this.camera ?? {};
    core.bindTarget(null);
    const p = core.use(this.programs.post);
    core.bindTexture(0, sourceTarget);
    core.bindTexture(1, this.levels[0]?.down ?? this.emptyTexture);
    core.bindTexture(2, this.streakTargetB);
    core.setAll(p, {
      uScene: 0,
      uBloom: 1,
      uStreak: 2,
      uResolution: [this.width, this.height],
      uTime: time,
      uBloomStrength: cam.bloom ?? 0.9,
      uHalation: cam.halation ?? 0.4,
      uStreakStrength: cam.streak ?? 0.2,
      uDispersion: cam.dispersion ?? 0.1,
      uGrain: cam.grain ?? 0.02,
      uVignette: cam.vignette ?? 0.3,
      uExposure: 1 + (cam.exposure ?? 0),
      uSaturation: cam.saturation ?? 1,
      uMotionBlur: cam.motionBlur ?? 0,
      uSeed: cam.seed ?? 0,
    });
    gl.blendFunc(gl.ONE, gl.ZERO);
    core.drawFullscreen(p);
    this.metrics.drawCalls += 1;
  }

  render(time, { subframes = 1, shutter = 180, fps = 60, sample = null } = {}) {
    const started = performance.now();
    const times = subframeTimes(time, { subframes, shutter, fps });
    let result = this.sceneTarget;
    if (typeof sample === 'function') sample(times[0] ?? time);
    this.compositeFrame(times[0] ?? time, this.sceneTarget);
    if (times.length > 1 && typeof sample === 'function') {
      let destination = this.accumTarget;
      for (let i = 1; i < times.length; i += 1) {
        sample(times[i]);
        this.compositeFrame(times[i], this.postTarget);
        result = this.mixInto(result, this.postTarget, 1 / (i + 1), destination);
        destination = destination === this.accumTarget ? this.accumTargetB : this.accumTarget;
      }
      sample(time);
    }
    this.bloom(time, result);
    this.post(time, result);
    this.metrics.frames += 1;
    this.metrics.lastMs = performance.now() - started;
    this.metrics.lastSubframes = times.length;
    this.metrics.lastShutter = shutter;
    this.metrics.lastFps = fps;
    return { subframes: times.length, time, result: result === this.sceneTarget ? 'scene' : 'accum' };
  }

  renderFrame({ frame, fps = 60, subframes = 1, shutter = 180, sample = null }) {
    const time = frame / fps;
    return this.render(time, { subframes, shutter, fps, sample });
  }

  info() {
    return { ...this.core.info(), atlas: this.atlas?.size2 ?? null, metrics: { ...this.metrics } };
  }

  dispose() {
    this.core.dispose();
  }
}

export function createRenderer(canvas, options) {
  const renderer = new CaptionRenderer(canvas, options);
  return renderer;
}
