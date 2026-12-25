const C = {
  TEXTURE_2D: 3553, RGBA: 6408, RGBA8: 32856, UNSIGNED_BYTE: 5121, R8: 33321, RED: 6403,
  RGBA16F: 34842, RGBA32F: 34836, HALF_FLOAT: 5131,
  TEXTURE_MIN_FILTER: 10241, TEXTURE_MAG_FILTER: 10240, LINEAR: 9729, NEAREST: 9728,
  CLAMP_TO_EDGE: 33071, REPEAT: 10497, LINEAR_MIPMAP_LINEAR: 9987,
  ARRAY_BUFFER: 34962, STATIC_DRAW: 35044, DYNAMIC_DRAW: 35048, FLOAT: 5126,
  TRIANGLE_STRIP: 5, TRIANGLES: 4, FRAMEBUFFER: 36160, COLOR_ATTACHMENT0: 36064,
  FRAMEBUFFER_COMPLETE: 36053, ACTIVE_UNIFORMS: 35718, LINK_STATUS: 35714, COMPILE_STATUS: 35713,
  VERTEX_SHADER: 35633, FRAGMENT_SHADER: 35632, BLEND: 3042, DEPTH_TEST: 2929,
  ONE: 1, ZERO: 0, ONE_MINUS_SRC_ALPHA: 771, COLOR_BUFFER_BIT: 16384,
  MAX_TEXTURE_SIZE: 3379, TEXTURE0: 33984, UNPACK_FLIP_Y_WEBGL: 37440, UNPACK_PREMULTIPLY_ALPHA_WEBGL: 37441,
};

const NOOP = () => {};

function makeGL(readPixelsHook) {
  const gl = { ...C };
  const calls = { drawArrays: 0, drawArraysInstanced: 0, texImage2D: 0, useProgram: 0, blendFunc: 0 };
  const handle = (name) => {
    switch (name) {
      case 'getShaderParameter':
      case 'getProgramParameter':
        return (target, param) => (param === C.ACTIVE_UNIFORMS ? 0 : true);
      case 'getShaderInfoLog':
      case 'getProgramInfoLog':
        return () => '';
      case 'getUniformLocation':
        return () => ({});
      case 'getAttribLocation':
        return () => -1;
      case 'checkFramebufferStatus':
        return () => C.FRAMEBUFFER_COMPLETE;
      case 'getParameter':
        return (param) => (param === C.MAX_TEXTURE_SIZE ? 8192 : 0);
      case 'getExtension':
        return () => null;
      case 'readPixels':
        return readPixelsHook;
      default:
        return (...args) => {
          if (name in calls) calls[name] += 1;
          void args;
          return name.startsWith('create') ? { id: `${name}_${Math.random().toString(36).slice(2, 8)}` } : undefined;
        };
    }
  };
  return new Proxy(gl, {
    get(target, prop) {
      if (prop in target) return target[prop];
      if (typeof prop !== 'string') return undefined;
      const fn = handle(prop);
      target[prop] = fn;
      return fn;
    },
  });
}

function makeCtx2D() {
  const state = { font: '900 88px sans-serif', fontSize: 88 };
  const ctx = {
    canvas: null,
    fillStyle: '#fff',
    textBaseline: 'alphabetic',
    globalCompositeOperation: 'source-over',
    filter: 'none',
    save: NOOP,
    restore: NOOP,
    clearRect: NOOP,
    fillRect: NOOP,
    drawImage: NOOP,
    fillText: NOOP,
    measureText(text) {
      const size = Number(/(\d+(?:\.\d+)?)px/.exec(this.font)?.[1] ?? 88);
      return {
        width: text.length * size * 0.55,
        actualBoundingBoxLeft: size * 0.05,
        actualBoundingBoxRight: text.length * size * 0.5,
        actualBoundingBoxAscent: size * 0.72,
        actualBoundingBoxDescent: size * 0.18,
      };
    },
    createImageData(w, h) {
      return { width: w, height: h, data: new Uint8ClampedArray(w * h * 4) };
    },
    getImageData(x, y, w, h) {
      const data = new Uint8ClampedArray(w * h * 4);
      for (let yy = 0; yy < h; yy += 1) {
        for (let xx = 0; xx < w; xx += 1) {
          const i = (yy * w + xx) * 4;
          const nx = (xx / w - 0.5) * 2;
          const ny = (yy / h - 0.5) * 2;
          const inside = nx * nx * 1.6 + ny * ny < 0.55;
          data[i] = inside ? 255 : 0;
          data[i + 1] = inside ? 255 : 0;
          data[i + 2] = inside ? 255 : 0;
          data[i + 3] = inside ? 255 : 0;
        }
      }
      return { width: w, height: h, data };
    },
    putImageData: NOOP,
  };
  Object.defineProperty(ctx, 'font', {
    get: () => state.font,
    set: (value) => {
      state.font = value;
    },
  });
  return ctx;
}

class FakeElement {
  constructor(tag, readPixelsHook) {
    this.tagName = String(tag).toUpperCase();
    this.children = [];
    this.style = {};
    this.dataset = {};
    this.attributes = new Map();
    this.value = '';
    this.textContent = '';
    this.innerHTML = '';
    this.width = 300;
    this.height = 150;
    this.classList = { add: NOOP, remove: NOOP, toggle: NOOP, contains: () => false };
    this._readPixels = readPixelsHook;
  }
  set src(value) {
    this._src = value;
    if (typeof this.onload === 'function') queueMicrotask(() => this.onload());
  }
  get src() {
    return this._src;
  }
  getContext(kind) {
    if (kind === '2d') return makeCtx2D();
    if (kind === 'webgl2') return makeGL(this._readPixels);
    return null;
  }
  append(...nodes) {
    this.children.push(...nodes);
  }
  appendChild(node) {
    this.children.push(node);
    return node;
  }
  addEventListener() {}
  removeEventListener() {}
  click() {}
  focus() {}
  setAttribute(key, value) {
    this.attributes.set(key, value);
    const m = /^data-([a-z-]+)$/.exec(key);
    if (m) this.dataset[m[1].replace(/-([a-z])/g, (_, c) => c.toUpperCase())] = value;
  }
  getAttribute(key) {
    return this.attributes.get(key) ?? null;
  }
  querySelector() {
    return new FakeElement('div', this._readPixels);
  }
  querySelectorAll(selector) {
    return layout.querySelectorAll(selector);
  }
  toBlob(callback) {
    callback({ size: 8, type: 'image/png' });
  }
}

const layout = {
  elements: new Map(),
  tabs: ['styles', 'sequence', 'intelligence', 'export', 'keywords', 'diagnostics'],
  byId(id, readPixelsHook) {
    if (!this.elements.has(id)) this.elements.set(id, new FakeElement('div', readPixelsHook));
    return this.elements.get(id);
  },
  querySelectorAll(selector) {
    if (selector === '[data-tab-btn]') {
      return this.tabs.map((tab) => {
        const el = new FakeElement('button');
        el.dataset.tabBtn = tab;
        return el;
      });
    }
    if (selector === 'section[data-tab]') {
      return this.tabs.map((tab) => {
        const el = new FakeElement('section');
        el.dataset.tab = tab;
        return el;
      });
    }
    return [];
  },
};

export function installBrowserShim({ readPixelsHook } = {}) {
  const pixels = readPixelsHook ?? ((x, y, w, h, fmt, type, out) => {
    for (let i = 0; i < out.length; i += 1) out[i] = (i * 37 + 11) % 251;
  });
  const documentObj = {
    fonts: { add: NOOP, ready: Promise.resolve() },
    head: new FakeElement('head', pixels),
    body: new FakeElement('body', pixels),
    documentElement: new FakeElement('html', pixels),
    createElement: (tag) => new FakeElement(tag, pixels),
    getElementById: (id) => layout.byId(id, pixels),
    querySelector: () => new FakeElement('div', pixels),
    querySelectorAll: (selector) => layout.querySelectorAll(selector),
    addEventListener: NOOP,
    removeEventListener: NOOP,
  };
  const windowObj = {
    document: documentObj,
    devicePixelRatio: 1,
    innerWidth: 1440,
    innerHeight: 1000,
    ASSETS: {
      font: 'data:font/woff2;base64,AAAA',
      warm: 'data:image/png;base64,AAAA',
      warmMatte: 'data:image/png;base64,AAAA',
      audio: 'data:audio/mpeg;base64,AAAA',
    },
    matchMedia: () => ({ matches: false, addEventListener: NOOP, removeEventListener: NOOP }),
    requestAnimationFrame: () => 0,
    cancelAnimationFrame: NOOP,
    setTimeout,
    clearTimeout,
    queueMicrotask,
    addEventListener: NOOP,
    removeEventListener: NOOP,
    Image: class FakeImage {
      constructor() {
        this.width = 720;
        this.height = 1280;
        this.naturalWidth = 720;
        this.naturalHeight = 1280;
      }
      set src(value) {
        this._src = value;
        queueMicrotask(() => this.onload?.());
      }
      get src() {
        return this._src;
      }
    },
    FontFace: class FakeFontFace {
      constructor(family) {
        this.family = family;
        this.status = 'loaded';
      }
      async load() {
        return this;
      }
    },
    AudioContext: class FakeAudioContext {
      constructor() {
        this.sampleRate = 44100;
      }
      async decodeAudioData() {
        const n = Math.round(this.sampleRate * 1.2);
        const data = new Float32Array(n);
        for (let i = 0; i < n; i += 1) {
          const t = i / this.sampleRate;
          const gate = Math.floor(t * 6) % 2 === 0 ? 1 : 0;
          data[i] = Math.sin(2 * Math.PI * (150 + 60 * Math.sin(t * 3)) * t) * 0.4 * gate;
        }
        return { sampleRate: this.sampleRate, duration: 1.2, numberOfChannels: 1, getChannelData: () => data };
      }
      async close() {}
    },
    performance: { now: () => 0 },
    URL: { createObjectURL: () => 'blob:stub', revokeObjectURL: NOOP },
    console,
  };
  windowObj.window = windowObj;
  windowObj.self = windowObj;
  globalThis.window = windowObj;
  globalThis.document = documentObj;
  globalThis.Image = windowObj.Image;
  globalThis.FontFace = windowObj.FontFace;
  globalThis.AudioContext = windowObj.AudioContext;
  globalThis.requestAnimationFrame = windowObj.requestAnimationFrame;
  globalThis.matchMedia = windowObj.matchMedia;
  return { window: windowObj, document: documentObj, layout };
}
