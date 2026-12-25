const BASE = 'vendor/cutout/';

function loadScript(src) {
  return new Promise((resolve, reject) => {
    const el = document.createElement('script');
    el.src = src;
    el.async = false;
    el.onload = () => resolve(src);
    el.onerror = () => reject(new Error(`could not load ${src}`));
    document.head.append(el);
  });
}

function bytesFromBase64(b64) {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i += 1) out[i] = bin.charCodeAt(i);
  return out;
}

export class PersonSegmenter {
  constructor({ size = 256 } = {}) {
    this.size = size;
    this.ready = false;
    this.busy = false;
    this.last = null;
  }

  patchFetch() {
    if (this.patched) return;
    this.patched = true;
    const original = window.fetch.bind(window);
    window.fetch = (input, init) => {
      const url = String(input && input.url ? input.url : input);
      const name = url.split('/').pop().split('?')[0];
      const blobs = window.CUTOUT ?? {};
      if (blobs[name]) {
        const type = name.endsWith('.wasm') ? 'application/wasm' : 'application/octet-stream';
        return Promise.resolve(new Response(bytesFromBase64(blobs[name]), { headers: { 'Content-Type': type } }));
      }
      return original(input, init);
    };
  }

  async init() {
    if (this.ready) return this;
    await loadScript(`${BASE}cutout-model.js`);
    this.patchFetch();
    await loadScript(`${BASE}selfie_segmentation.js`);
    if (typeof window.SelfieSegmentation !== 'function') throw new Error('SelfieSegmentation was not exposed');
    this.canvas = document.createElement('canvas');
    this.canvas.width = this.size;
    this.canvas.height = this.size;
    this.ctx = this.canvas.getContext('2d', { willReadFrequently: true });
    this.seg = new window.SelfieSegmentation({ locateFile: (file) => `${BASE}${file}` });
    this.seg.setOptions({ modelSelection: 0, selfieMode: false });
    this.seg.onResults((results) => {
      const ctx = this.ctx;
      ctx.globalCompositeOperation = 'source-over';
      ctx.clearRect(0, 0, this.size, this.size);
      ctx.filter = 'blur(1px)';
      ctx.drawImage(results.segmentationMask, 0, 0, this.size, this.size);
      ctx.filter = 'none';
      ctx.globalCompositeOperation = 'source-in';
      ctx.fillStyle = '#ffffff';
      ctx.fillRect(0, 0, this.size, this.size);
      ctx.globalCompositeOperation = 'destination-over';
      ctx.fillStyle = '#000000';
      ctx.fillRect(0, 0, this.size, this.size);
      ctx.globalCompositeOperation = 'source-over';
      this.last = this.canvas;
    });
    await this.seg.initialize();
    this.ready = true;
    return this;
  }

  async frame(video) {
    if (!this.ready || this.busy) return null;
    this.busy = true;
    try {
      await this.seg.send({ image: video });
    } finally {
      this.busy = false;
    }
    return this.last;
  }
}

export async function segmentVideoFrame(segmenter, video) {
  if (!segmenter) return null;
  await segmenter.init();
  return segmenter.frame(video);
}
