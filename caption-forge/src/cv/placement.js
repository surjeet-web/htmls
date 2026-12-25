import { clamp, contrastRatio, luminance } from '../core/math.js';
import { saliencyIntegral } from './saliency.js';

export const SAFE_ZONES = {
  reels: { top: 0.13, bottom: 0.2, left: 0.05, right: 0.17 },
  tiktok: { top: 0.11, bottom: 0.25, left: 0.06, right: 0.18 },
  shorts: { top: 0.1, bottom: 0.19, left: 0.05, right: 0.16 },
  feed: { top: 0.07, bottom: 0.12, left: 0.06, right: 0.06 },
  youtube: { top: 0.05, bottom: 0.09, left: 0.05, right: 0.05 },
};

export function safeRect(platform = 'reels', aspect = 9 / 16) {
  const z = SAFE_ZONES[platform] ?? SAFE_ZONES.reels;
  const insets = aspect < 1 ? z : { top: z.top * 0.6, bottom: z.bottom * 0.6, left: z.left, right: z.right };
  return { x0: insets.left, y0: insets.top, x1: 1 - insets.right, y1: 1 - insets.bottom };
}

export function candidateBoxes(platform = 'reels', { rows = 5, cols = 3 } = {}) {
  const rect = safeRect(platform);
  const boxes = [];
  for (let r = 0; r < rows; r += 1) {
    for (let c = 0; c < cols; c += 1) {
      const width = 0.66;
      const height = 0.15;
      const cx = rect.x0 + ((c + 0.5) / cols) * (rect.x1 - rect.x0);
      const cy = rect.y0 + ((r + 0.5) / rows) * (rect.y1 - rect.y0);
      boxes.push({
        x0: clamp(cx - width / 2, rect.x0, rect.x1),
        y0: clamp(cy - height / 2, rect.y0, rect.y1),
        x1: clamp(cx + width / 2, rect.x0, rect.x1),
        y1: clamp(cy + height / 2, rect.y0, rect.y1),
      });
    }
  }
  return boxes;
}

export function scoreBox(box, { saliency, subject, prev, eyeLine = 0.46, preference } = {}) {
  let score = 0;
  if (saliency) {
    const s = saliencyIntegral(saliency.map, saliency.width, saliency.height);
    const mean = s.mean(
      box.x0 * saliency.width,
      box.y0 * saliency.height,
      box.x1 * saliency.width,
      box.y1 * saliency.height,
    );
    score -= mean * 3.2;
  }
  if (subject && !subject.empty) {
    const overlapX = Math.max(0, Math.min(box.x1, subject.x + subject.width / 2) - Math.max(box.x0, subject.x - subject.width / 2));
    const overlapY = Math.max(0, Math.min(box.y1, subject.y + subject.height / 2) - Math.max(box.y0, subject.y - subject.height / 2));
    const cx = (box.x0 + box.x1) / 2;
    const headClearance = Math.abs((box.y0 + box.y1) / 2 - (subject.y - subject.height / 2));
    score -= overlapX * overlapY * 4;
    score += clamp(headClearance) * 0.6;
    score -= Math.abs(cx - subject.x) * 0.4;
  }
  const cy = (box.y0 + box.y1) / 2;
  score -= Math.abs(cy - preference) * 2.4;
  if (prev) {
    const dx = Math.abs((box.x0 + box.x1) / 2 - (prev.x0 + prev.x1) / 2);
    const dy = Math.abs(cy - (prev.y0 + prev.y1) / 2);
    score -= (dx + dy) * 2.0;
  }
  score += Math.abs(cy - eyeLine) * 0.6;
  return score;
}

export function choosePlacement({ platform = 'reels', saliency, subject, prev, preference = 0.72, rows = 6, cols = 3 } = {}) {
  const boxes = candidateBoxes(platform, { rows, cols });
  let best = boxes[0];
  let bestScore = -Infinity;
  for (const box of boxes) {
    const s = scoreBox(box, { saliency, subject, prev, preference });
    if (s > bestScore) {
      bestScore = s;
      best = box;
    }
  }
  return { box: best, score: bestScore };
}

export function backgroundLuma(gray, w, h, box) {
  const x0 = Math.max(0, Math.floor(box.x0 * w));
  const x1 = Math.min(w, Math.ceil(box.x1 * w));
  const y0 = Math.max(0, Math.floor(box.y0 * h));
  const y1 = Math.min(h, Math.ceil(box.y1 * h));
  let sum = 0;
  let sumSq = 0;
  let count = 0;
  const samples = [];
  for (let y = y0; y < y1; y += 2) {
    for (let x = x0; x < x1; x += 2) {
      const v = gray[y * w + x];
      sum += v;
      sumSq += v * v;
      count += 1;
      if (samples.length < 512) samples.push(v);
    }
  }
  if (!count) return { luma: 0.5, variance: 0, p90: 0.5 };
  samples.sort((a, b) => a - b);
  return {
    luma: sum / count,
    variance: Math.max(0, sumSq / count - (sum / count) ** 2),
    p90: samples[Math.floor(samples.length * 0.9)] ?? 0.5,
  };
}

export function adaptiveTextStyle({ luma = 0.5, variance = 0.02 } = {}, accent = [1, 1, 1]) {
  const dark = luma > 0.55;
  const fill = dark ? [0.06, 0.06, 0.08] : [1, 1, 1];
  const halo = dark ? [1, 1, 1] : [0, 0, 0];
  const contrast = contrastRatio(fill, [luma, luma, luma]);
  return {
    fill,
    halo,
    stroke: variance > 0.03,
    strokeWidth: clamp(0.03 + variance * 0.5, 0.02, 0.09),
    backdrop: contrast < 4.2,
    backdropOpacity: clamp((4.2 - contrast) / 6, 0, 0.55),
    shadow: { offset: [0.02, 0.03], blur: 0.09, opacity: 0.55 },
    accent,
    contrast,
  };
}

export function eyeLineTarget(subject) {
  if (!subject || subject.empty) return 0.44;
  return clamp(subject.y - subject.height * 0.18, 0.25, 0.6);
}

export function layoutSequence(boxes, { maxJumpsPerSecond = 1.2, fps = 60 } = {}) {
  const out = [];
  for (let i = 0; i < boxes.length; i += 1) {
    if (!i) {
      out.push(boxes[0]);
      continue;
    }
    const prev = out[i - 1];
    const candidate = boxes[i];
    const distance = Math.hypot(
      (candidate.x0 + candidate.x1) / 2 - (prev.x0 + prev.x1) / 2,
      (candidate.y0 + candidate.y1) / 2 - (prev.y0 + prev.y1) / 2,
    );
    out.push(distance > maxJumpsPerSecond / fps ? prev : candidate);
  }
  return out;
}

export function visibleLuminanceBand(luma) {
  return luma > 0.5
    ? { preferred: [0, 0, 0], fallback: [1, 1, 1] }
    : { preferred: [1, 1, 1], fallback: [0, 0, 0] };
}

export function luminanceSafeFill(bg, preferred) {
  const ratio = contrastRatio(preferred, bg);
  return ratio >= 3 ? preferred : luminance(preferred) > 0.5 ? [0, 0, 0] : [1, 1, 1];
}
