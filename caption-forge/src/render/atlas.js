import { multiChannelDistanceField, encodeSDF } from '../typography/sdf.js';

export const DEFAULT_CHARSET = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789.,!?\'"-–—:;()[]{}/&%$#@*+=$€£¥°©®™·…‘’“”';

export class GlyphAtlas {
  constructor(gl, { fontFamily = 'Outfit', weight = 900, size = 96, spread = 9, padding = 6, charset = DEFAULT_CHARSET, maxWidth = 2048 } = {}) {
    this.gl = gl;
    this.fontFamily = fontFamily;
    this.weight = weight;
    this.size = size;
    this.spread = spread;
    this.padding = padding;
    this.charset = [...charset];
    this.maxWidth = maxWidth;
    this.cells = new Map();
    this.metrics = new Map();
    this.atlas = null;
    this.ready = false;
  }

  fontString(px = this.size) {
    return `${this.weight} ${px}px "${this.fontFamily}", "Arial Black", system-ui, sans-serif`;
  }

  measure(ch, px = this.size) {
    if (!this.measureCtx) {
      const canvas = document.createElement('canvas');
      canvas.width = 8;
      canvas.height = 8;
      this.measureCtx = canvas.getContext('2d');
    }
    const ctx = this.measureCtx;
    ctx.font = this.fontString(px);
    const m = ctx.measureText(ch);
    return {
      advance: m.width,
      lsb: m.actualBoundingBoxLeft ?? 0,
      rsb: m.actualBoundingBoxRight ? Math.max(0, m.width - m.actualBoundingBoxRight) : 0,
      ascent: m.actualBoundingBoxAscent ?? px * 0.72,
      descent: m.actualBoundingBoxDescent ?? px * 0.2,
      width: (m.actualBoundingBoxLeft ?? 0) + (m.actualBoundingBoxRight ?? 0),
    };
  }

  measurer() {
    return (ch, px) => this.measure(ch, px);
  }

  glyphMask(ch) {
    const size = this.size;
    const tile = Math.ceil(size * 1.6);
    const canvas = document.createElement('canvas');
    canvas.width = tile;
    canvas.height = tile;
    const ctx = canvas.getContext('2d', { willReadFrequently: true });
    ctx.clearRect(0, 0, tile, tile);
    ctx.font = this.fontString(size);
    ctx.fillStyle = '#fff';
    ctx.textBaseline = 'alphabetic';
    const m = ctx.measureText(ch);
    const baseline = Math.round(tile * 0.5 + (m.actualBoundingBoxAscent ?? size * 0.5) * 0.5);
    ctx.fillText(ch, Math.round(tile * 0.18), baseline);
    const data = ctx.getImageData(0, 0, tile, tile).data;
    const mask = new Uint8Array(tile * tile);
    for (let i = 0; i < mask.length; i += 1) mask[i] = data[i * 4 + 3] > 127 ? 1 : 0;
    return { mask, tile, baseline };
  }

  build() {
    const tiles = [];
    let maxTile = 0;
    for (const ch of this.charset) {
      if (ch === ' ') {
        this.cells.set(ch, null);
        continue;
      }
      const { mask, tile, baseline } = this.glyphMask(ch);
      const msdf = multiChannelDistanceField(mask, tile, tile);
      const bytes = encodeSDF(msdf, tile, tile, { spread: this.spread, channels: 3 });
      tiles.push({ ch, bytes, tile, baseline });
      maxTile = Math.max(maxTile, tile);
    }
    const cols = Math.floor(this.maxWidth / (maxTile + this.padding));
    const rows = Math.ceil(tiles.length / cols);
    const width = cols * (maxTile + this.padding);
    const height = rows * (maxTile + this.padding);
    const canvas = document.createElement('canvas');
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext('2d');
    const image = ctx.createImageData(width, height);
    tiles.forEach((t, i) => {
      const cx = (i % cols) * (maxTile + this.padding);
      const cy = Math.floor(i / cols) * (maxTile + this.padding);
      for (let y = 0; y < t.tile; y += 1) {
        for (let x = 0; x < t.tile; x += 1) {
          const src = (y * t.tile + x) * 4;
          const dst = ((cy + y) * width + (cx + x)) * 4;
          image.data[dst] = t.bytes[src];
          image.data[dst + 1] = t.bytes[src + 1];
          image.data[dst + 2] = t.bytes[src + 2];
          image.data[dst + 3] = 255;
        }
      }
      this.cells.set(t.ch, {
        u0: cx / width,
        v0: 1 - (cy + t.tile) / height,
        u1: (cx + t.tile) / width,
        v1: 1 - cy / height,
        tile: t.tile,
        baseline: t.baseline,
        spread: this.spread,
      });
    });
    ctx.putImageData(image, 0, 0);
    this.atlas = canvas;
    this.ready = true;
    this.size2 = { width, height };
    return this;
  }

  upload(core, { flipY = true } = {}) {
    if (!this.ready) this.build();
    this.texture = this.texture ?? core.texture({ width: this.size2.width, height: this.size2.height });
    core.upload(this.texture, this.atlas, { flipY, mipmap: false });
    return this.texture;
  }

  cell(ch) {
    return this.cells.get(ch) ?? this.cells.get('?') ?? null;
  }
}

export function fallbackAtlas() {
  return {
    ready: false,
    texture: null,
    cell: () => null,
    measure: (ch, px) => ({ advance: px * 0.55, lsb: px * 0.05, rsb: px * 0.05, ascent: px * 0.7, descent: px * 0.18, width: px * 0.5 }),
    measurer: () => (ch, px) => ({ advance: px * 0.55, lsb: px * 0.05, rsb: px * 0.05 }),
  };
}
