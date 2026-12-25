import { Timeline } from '../core/timeline.js';
import { clamp, hash32, hexToRgb } from '../core/math.js';
import { layoutLine } from '../typography/layout.js';
import { MOTION_LIBRARY, TRANSITIONS } from '../compose/plan.js';
import { styleByName } from '../styles/index.js';
import { materialById } from '../materials/palette.js';

export const DEFAULT_STYLE_STATE = {
  x: 360,
  y: 700,
  s: 1,
  sx: 1,
  sy: 1,
  rot: 0,
  opacity: 1,
  blur: 0,
  depth: 0,
  extrude: 0,
  bevel: 0.02,
  tracking: 0,
};

export function buildLines(plan, { atlas = null, measure = null, width = 720, height = 1280 } = {}) {
  const meas = measure ?? (atlas ? atlas.measurer() : null);
  if (!meas) throw new Error('buildLines needs an atlas or a measure function');
  const lines = [];
  for (const block of plan.blocks) {
    const style = styleByName(block.style);
    const fontSize = block.layout.fontSize;
    const boxCx = ((block.box.x0 + block.box.x1) / 2) * width;
    const boxCy = ((block.box.y0 + block.box.y1) / 2) * height;
    const tracking = style.typography.tracking ?? 0;
    let wordCursor = 0;
    block.layout.lines.forEach((layoutLineInfo, li) => {
      const text = layoutLineInfo.text;
      const placed = layoutLine(text, meas, { size: fontSize, tracking, optical: style.typography.optical !== false });
      const lineY = boxCy + (layoutLineInfo.y ?? 0);
      const words = text.split(' ');
      const glyphs = [];
      const wordIndexForGlyph = [];
      let wi = 0;
      placed.glyphs.forEach((g) => {
        if (g.ch === ' ') {
          wi += 1;
          return;
        }
        const word = block.words[wordCursor + wi] ?? null;
        const motion = word?.motion ?? null;
        glyphs.push({
          ch: g.ch,
          px: g.x - placed.width / 2,
          py: 0,
          w: fontSize * 0.86,
          h: fontSize * 1.02,
          advance: g.advance,
          cell: atlas ? atlas.cell(g.ch) : null,
          seed: hash32(glyphs.length + 1, block.index + 1, li + 3),
          sx: 1,
          sy: 1,
          dx: 0,
          dy: 0,
          rot: 0,
          opacity: 1,
          emphasis: word?.emphasis ?? false,
          motionId: motion?.id ?? block.entry,
        });
        wordIndexForGlyph.push(wi);
      });
      const lineWords = words.map((w, index) => {
        const meta = block.words[wordCursor + index] ?? {};
        return {
          word: w,
          index,
          start: meta.start ?? block.start,
          end: meta.end ?? block.end,
          emphasis: !!meta.emphasis,
          motion: meta.motion ?? { id: block.entry, ...(MOTION_LIBRARY[block.entry] ?? MOTION_LIBRARY.stableRise) },
        };
      });
      lines.push({
        id: `${block.index}:${li}`,
        blockIndex: block.index,
        text,
        start: block.start,
        end: block.end,
        style: block.style,
        material: style.material,
        materialId: materialById(style.material).id,
        fontSize,
        width: placed.width,
        glyphs,
        wordIndexForGlyph,
        words: lineWords,
        emphasis: block.emphasisWords,
        depth: block.compositing?.depthSplit ?? 0.55,
        occlusion: !!block.compositing?.occlusion,
        typography: style.typography,
        materialUniforms: style.materialUniforms ?? {},
        compositing: block.compositing ?? {},
        entry: block.entry,
        exit: block.exit,
        particlesMode: style.motion === 'particleAssemble',
        raymarchMode: style.material === 'chrome',
        state: {
          ...DEFAULT_STYLE_STATE,
          x: boxCx,
          y: lineY,
          depth: block.compositing?.depthSplit ?? 0.55,
          extrude: style.typography.extrude ?? 0,
          bevel: style.typography.bevel ?? 0.02,
          tracking,
        },
        tint: block.textStyle?.fill ? block.textStyle.fill : [1, 1, 1],
        accent: hexToRgb('#ff2f6d'),
        u: {
          goo: 0,
          shatter: 0,
          fold: 0,
          particles: 0,
          shards: 0,
          dispersion: block.compositing?.dispersion ?? 0,
          glow: clamp(block.compositing?.glow ?? 0.2),
          blur: 0,
          extrude: style.typography.extrude ?? 0,
          bevel: style.typography.bevel ?? 0.02,
          style: materialById(style.material).id,
        },
      });
      wordCursor += words.length;
    });
  }
  return lines;
}

export function glyphsForWord(line, wordIndex) {
  const out = [];
  for (let i = 0; i < line.glyphs.length; i += 1) {
    if (line.wordIndexForGlyph[i] === wordIndex) out.push(line.glyphs[i]);
  }
  return out;
}

export function applyWordMotion(timeline, line, word, at) {
  const recipe = MOTION_LIBRARY[word.motion?.id] ?? MOTION_LIBRARY.stableRise;
  const from = word.motion?.from ?? recipe.from;
  const to = word.motion?.to ?? recipe.to;
  const duration = word.motion?.duration ?? recipe.duration;
  const ease = word.motion?.ease ?? recipe.ease;
  const stagger = (word.motion?.stagger ?? recipe.stagger) * 0.6;
  const glyphs = glyphsForWord(line, word.index);
  if (!glyphs.length) return timeline;
  const scale = line.fontSize;
  const start = at;
  timeline.fromTo(
    glyphs,
    {
      sx: from.sx ?? from.scale ?? 1,
      sy: from.sy ?? from.scale ?? 1,
      dx: (from.dx ?? 0) * scale,
      dy: (from.dy ?? 0) * scale,
      rot: from.rotate ?? from.rot ?? from.rz ?? 0,
      opacity: from.opacity ?? 1,
    },
    {
      sx: to.sx ?? to.scale ?? 1,
      sy: to.sy ?? to.scale ?? 1,
      dx: (to.dx ?? 0) * scale,
      dy: (to.dy ?? 0) * scale,
      rot: to.rotate ?? to.rot ?? to.rz ?? 0,
      opacity: to.opacity ?? 1,
    },
    { at: start, duration, ease, stagger },
  );
  return timeline;
}

export function applyLineUniforms(timeline, line, at, blockDuration = 0.8) {
  const recipe = MOTION_LIBRARY[line.entry] ?? MOTION_LIBRARY.stableRise;
  const from = recipe.from;
  const to = recipe.to;
  const pairs = [
    ['blur', from.blur, to.blur],
    ['goo', from.goo, to.goo],
    ['shatter', from.shatter, to.shatter],
    ['fold', from.fold, to.fold],
    ['particles', from.particles, to.particles],
    ['shards', from.shards, to.shards],
    ['dispersion', from.dispersion, to.dispersion],
  ];
  for (const [prop, a, b] of pairs) {
    if (a === undefined && b === undefined) continue;
    timeline.fromTo(
      line.u,
      { [prop]: a ?? 0 },
      { [prop]: b ?? 0 },
      { at, duration: recipe.duration, ease: recipe.ease },
    );
  }
  if (from.track !== undefined || to.track !== undefined) {
    timeline.fromTo(
      line.state,
      { tracking: (from.track ?? 0) * line.fontSize },
      { tracking: (to.track ?? 0) * line.fontSize },
      { at, duration: recipe.duration, ease: recipe.ease },
    );
  }
  timeline.fromTo(
    line.state,
    { opacity: 0.001 },
    { opacity: 1 },
    { at: Math.max(0, at), duration: Math.min(0.12, blockDuration * 0.3), ease: 'linear' },
  );
  return timeline;
}

export function applyExit(timeline, line, at) {
  const t = TRANSITIONS[line.exit] ?? TRANSITIONS.cut;
  if (!t.duration) {
    timeline.set(line.state, { opacity: 0 }, at);
    return timeline;
  }
  timeline.to(line.state, { opacity: 0 }, { at, duration: t.duration, ease: 'power2In' });
  if (t.dx) {
    timeline.to(line.glyphs, { dx: t.dx * line.fontSize * 0.5 }, { at, duration: t.duration, ease: 'power3In', stagger: 0.004 });
    timeline.to(line.u, { blur: t.blur }, { at, duration: t.duration * 0.7, ease: 'power2In' });
  }
  if (t.rotate) {
    timeline.to(line.glyphs, { rot: t.rotate }, { at, duration: t.duration, ease: 'power2In' });
    timeline.to(line.state, { s: t.scale ?? 0.2 }, { at, duration: t.duration, ease: 'power2In' });
  }
  if (t.dissolve) timeline.to(line.u, { shatter: 1 }, { at, duration: t.duration, ease: 'power1In' });
  return timeline;
}

export function buildCaptionTimeline(lines, plan, { width = 720, height = 1280, scene = null } = {}) {
  const timeline = new Timeline({ fps: plan.fps });
  const camera = {
    zoom: 1,
    rotate: 0,
    panX: 0,
    panY: 0,
    saturation: 1,
    exposure: 0,
    focus: 0.25,
    aperture: 2.8,
    motionBlur: 0,
    bloom: 0.9,
    halation: 0.4,
    streak: 0.25,
    vignette: 0.3,
    grain: 0.024,
    dispersion: 0.12,
    seed: plan.seed ?? 0,
  };
  const state = scene ?? camera;
  for (const line of lines) {
    const block = plan.blocks[line.blockIndex];
    if (!block) continue;
    const span = Math.max(0.24, line.end - line.start);
    applyLineUniforms(timeline, line, line.start, span);
    for (const word of line.words) {
      const wordAt = Math.max(line.start, Math.min(line.end - 0.04, word.start || line.start));
      applyWordMotion(timeline, line, word, wordAt);
    }
    applyExit(timeline, line, line.end);
    const preset = block.camera?.preset ?? 'hold';
    const zoomTo = preset === 'pushIn' || preset === 'slowPush' ? 1.08 : preset === 'whip' ? 1.12 : preset === 'impact' ? 1.14 : 1.02;
    timeline.to(state, { zoom: zoomTo }, { at: line.start, duration: span, ease: 'sineInOut' });
    timeline.to(state, { focus: block.compositing?.dof ? 0.55 : 0.26 }, { at: line.start, duration: Math.min(0.5, span), ease: 'sineOut' });
    timeline.to(state, { motionBlur: block.compositing?.motionBlur ? 0.55 : 0.05 }, { at: line.start, duration: 0.4, ease: 'power2Out' });
    timeline.to(state, { bloom: clamp((block.compositing?.glow ?? 0.6) * 0.9) }, { at: line.start, duration: 0.5, ease: 'sineOut' });
    timeline.to(state, { dispersion: block.compositing?.dispersion ?? 0.12 }, { at: line.start, duration: 0.5, ease: 'sineOut' });
    timeline.to(state, { saturation: block.compositing?.desaturate ? 1 - block.compositing.desaturate : 1 }, { at: line.start, duration: 0.6, ease: 'sineInOut' });
  }
  timeline.to(state, { zoom: 1 }, { at: plan.duration + 0.2, duration: 0.6, ease: 'sineOut' });
  return { timeline, camera, state };
}

export function packInstances(lines) {
  let count = 0;
  for (const line of lines) {
    if (line.state.opacity <= 0.002) continue;
    count += line.glyphs.length;
  }
  const stride = 24;
  const data = new Float32Array(count * stride);
  let o = 0;
  for (const line of lines) {
    const s = line.state;
    if (s.opacity <= 0.002) continue;
    for (const g of line.glyphs) {
      const cell = g.cell ?? { u0: 0, v0: 0, u1: 0, v1: 0 };
      const base = o * stride;
      data[base] = cell.u0;
      data[base + 1] = cell.v0;
      data[base + 2] = cell.u1;
      data[base + 3] = cell.v1;
      data[base + 4] = g.px + g.dx + (s.tracking ?? 0) * 0;
      data[base + 5] = g.py + g.dy;
      data[base + 6] = g.w;
      data[base + 7] = g.h;
      data[base + 8] = s.x;
      data[base + 9] = s.y;
      data[base + 10] = s.depth * 160 + g.seed * 2;
      data[base + 11] = s.rot + g.rot;
      data[base + 12] = s.s * s.sx * g.sx;
      data[base + 13] = s.s * s.sy * g.sy;
      data[base + 14] = (s.opacity ?? 1) * (g.opacity ?? 1);
      data[base + 15] = g.seed;
      data[base + 16] = line.tint[0];
      data[base + 17] = line.tint[1];
      data[base + 18] = line.tint[2];
      data[base + 19] = line.fontSize;
      data[base + 20] = line.materialId;
      data[base + 21] = line.u.extrude ?? 0;
      data[base + 22] = line.u.bevel ?? 0.02;
      data[base + 23] = 0;
      o += 1;
    }
  }
  return { data, count: o, stride };
}

export function columnsFor(data, stride) {
  const count = data.length / stride;
  const col = (offset) => {
    const out = new Float32Array(count * 4);
    for (let i = 0; i < count; i += 1) {
      out[i * 4] = data[i * stride + offset];
      out[i * 4 + 1] = data[i * stride + offset + 1];
      out[i * 4 + 2] = data[i * stride + offset + 2];
      out[i * 4 + 3] = data[i * stride + offset + 3];
    }
    return out;
  };
  return {
    aCell: col(0),
    aQuad: col(4),
    aPos: col(8),
    aShape: col(12),
    aTint: col(16),
    aExtra: col(20),
    count,
  };
}

export function visibilitySplit(lines) {
  const behind = [];
  const front = [];
  for (const line of lines) {
    if (line.state.opacity <= 0.002) continue;
    if ((line.state.depth ?? 0.5) < 0.5) behind.push(line);
    else front.push(line);
  }
  return { behind, front };
}

export function sceneDigest(lines, camera) {
  const payload = JSON.stringify({
    camera,
    lines: lines.map((l) => [l.id, l.state, l.u, l.glyphs.map((g) => [g.ch, g.dx, g.dy, g.sx, g.sy, g.rot, g.opacity])]),
  });
  let h = 2166136261 >>> 0;
  for (let i = 0; i < payload.length; i += 1) {
    h ^= payload.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return (h >>> 0).toString(16).padStart(8, '0');
}
