import { resolveEase, clamp } from './math.js';

const ids = new WeakMap();
let nextId = 1;

function idOf(obj) {
  if (typeof obj !== 'object' || obj === null) return 'p';
  let id = ids.get(obj);
  if (!id) {
    id = nextId++;
    ids.set(obj, id);
  }
  return id;
}

const isNumArray = (v) => Array.isArray(v) && v.every((n) => typeof n === 'number');

function readPath(target, path) {
  if (!path.includes('.')) return target[path];
  let o = target;
  for (const part of path.split('.')) o = o[part];
  return o;
}

function writePath(target, path, value) {
  if (!path.includes('.')) {
    target[path] = value;
    return;
  }
  const parts = path.split('.');
  let o = target;
  for (let i = 0; i < parts.length - 1; i += 1) o = o[parts[i]];
  o[parts[parts.length - 1]] = value;
}

function interpolate(from, to, e) {
  if (typeof from === 'number' && typeof to === 'number') return from + (to - from) * e;
  if (isNumArray(from) && isNumArray(to)) {
    const out = new Array(from.length);
    for (let i = 0; i < from.length; i += 1) out[i] = from[i] + ((to[i] ?? from[i]) - from[i]) * e;
    return out;
  }
  return e < 1 ? from : to;
}

function resolveValue(current, value, index) {
  let v = typeof value === 'function' ? value(index) : value;
  if (typeof v === 'string') {
    const rel = /^([+-])=\s*(-?[\d.]+)$/.exec(v.trim());
    if (rel) {
      const base = typeof current === 'number' ? current : 0;
      return base + (rel[1] === '-' ? -1 : 1) * Number(rel[2]);
    }
    const num = Number(v);
    if (!Number.isNaN(num)) return num;
    throw new Error(`unsupported tween value: ${v}`);
  }
  return v;
}

function orderFor(count, stagger, from) {
  const each = typeof stagger === 'number' ? stagger : stagger?.each ?? 0;
  const mode = typeof stagger === 'object' ? stagger.from ?? 'start' : from ?? 'start';
  const offsets = new Array(count);
  for (let i = 0; i < count; i += 1) {
    switch (mode) {
      case 'center':
        offsets[i] = Math.abs(i - (count - 1) / 2) * each;
        break;
      case 'edges':
        offsets[i] = Math.min(i, count - 1 - i) * each;
        break;
      case 'end':
        offsets[i] = (count - 1 - i) * each;
        break;
      case 'random':
        offsets[i] = ((Math.sin(i * 127.1 + count * 311.7) * 43758.5453) % 1 + 1) % 1 * each * count;
        break;
      default:
        offsets[i] = i * each;
    }
  }
  return offsets;
}

export class Timeline {
  constructor({ fps = 60 } = {}) {
    this.tracks = new Map();
    this.localIds = new Map();
    this.localSeq = 0;
    this.events = [];
    this.duration = 0;
    this.fps = fps;
    this.revision = 0;
  }

  targetList(targets) {
    return Array.isArray(targets) ? targets : [targets];
  }

  localId(target) {
    let id = this.localIds.get(target);
    if (id === undefined) {
      this.localSeq += 1;
      id = this.localSeq;
      this.localIds.set(target, id);
    }
    return id;
  }

  track(target, prop) {
    const key = `${this.localId(target)}:${prop}`;
    let tr = this.tracks.get(key);
    if (!tr) {
      tr = { key, target, prop, kfs: [] };
      this.tracks.set(key, tr);
    }
    return tr;
  }

  keyframe(target, prop, time, value, ease) {
    const tr = this.track(target, prop);
    const t = Math.max(0, time);
    const kf = { t, v: value, e: resolveEase(ease ?? 'none') };
    const at = tr.kfs.findIndex((k) => Math.abs(k.t - t) < 1e-9);
    if (at >= 0) tr.kfs[at] = kf;
    else {
      tr.kfs.push(kf);
      tr.kfs.sort((a, b) => a.t - b.t);
    }
    this.duration = Math.max(this.duration, t);
    this.revision += 1;
    return kf;
  }

  set(targets, props, time = 0) {
    for (const target of this.targetList(targets)) {
      for (const [prop, value] of Object.entries(props)) {
        this.keyframe(target, prop, time, resolveValue(readPath(target, prop), value, 0), 'none');
      }
    }
    return this;
  }

  to(targets, props, { at = 0, duration = 0.5, ease = 'power2Out', stagger } = {}) {
    const list = this.targetList(targets);
    const offsets = stagger ? orderFor(list.length, stagger) : list.map(() => 0);
    for (const [prop, value] of Object.entries(props)) {
      list.forEach((target, i) => {
        const current = readPath(target, prop);
        const raw = typeof value === 'function' ? value(i, target) : value;
        if (raw === undefined) return;
        const from = current === undefined ? resolveValue(undefined, raw, i) : current;
        const to = resolveValue(from, raw, i);
        const start = at + offsets[i];
        this.keyframe(target, prop, start, from, 'none');
        this.keyframe(target, prop, start + duration, to, ease);
      });
    }
    return this;
  }

  fromTo(targets, fromProps, toProps, { at = 0, duration = 0.5, ease = 'power2Out', stagger } = {}) {
    const list = this.targetList(targets);
    const props = new Set([...Object.keys(fromProps), ...Object.keys(toProps)]);
    const offsets = stagger ? orderFor(list.length, stagger) : list.map(() => 0);
    for (const prop of props) {
      list.forEach((target, i) => {
        const start = at + offsets[i];
        const fromRaw = fromProps[prop];
        const from = typeof fromRaw === 'function' ? fromRaw(i, target) : fromRaw ?? readPath(target, prop);
        const toRaw = toProps[prop];
        const to = typeof toRaw === 'function' ? toRaw(i, target) : toRaw ?? readPath(target, prop);
        this.keyframe(target, prop, start, resolveValue(undefined, from, i), 'none');
        this.keyframe(target, prop, start + duration, resolveValue(undefined, to, i), ease);
      });
    }
    return this;
  }

  at(time, fn) {
    this.events.push({ t: Math.max(0, time), fn });
    this.events.sort((a, b) => a.t - b.t);
    this.duration = Math.max(this.duration, time);
    return this;
  }

  sampleValue(tr, time) {
    const kfs = tr.kfs;
    if (!kfs.length) return undefined;
    if (time <= kfs[0].t) return kfs[0].v;
    const last = kfs[kfs.length - 1];
    if (time >= last.t) return last.v;
    let lo = 0;
    let hi = kfs.length - 1;
    while (lo < hi - 1) {
      const mid = (lo + hi) >> 1;
      if (kfs[mid].t <= time) lo = mid;
      else hi = mid;
    }
    const a = kfs[lo];
    const b = kfs[hi];
    const span = b.t - a.t;
    if (span <= 1e-9) return b.v;
    return interpolate(a.v, b.v, a.e((time - a.t) / span));
  }

  sample(time, { events = false } = {}) {
    const t = Math.max(0, time);
    let active = 0;
    for (const tr of this.tracks.values()) {
      const kfs = tr.kfs;
      if (!kfs.length) continue;
      const value = this.sampleValue(tr, t);
      if (value !== undefined) writePath(tr.target, tr.prop, value);
      if (kfs[0].t <= t && t <= kfs[kfs.length - 1].t) active += 1;
    }
    if (events) for (const ev of this.events) ev.fn(t, ev.t);
    return active;
  }

  snapshot() {
    const out = {};
    for (const tr of this.tracks.values()) {
      const v = readPath(tr.target, tr.prop);
      out[tr.key] = Array.isArray(v) ? v.map((n) => Math.round(n * 1e4) / 1e4) : Math.round(v * 1e4) / 1e4;
    }
    return out;
  }

  digest() {
    const snap = this.snapshot();
    const keys = Object.keys(snap).sort();
    let h = 2166136261 >>> 0;
    const feed = (s) => {
      for (let i = 0; i < s.length; i += 1) {
        h ^= s.charCodeAt(i);
        h = Math.imul(h, 16777619);
      }
    };
    for (const k of keys) feed(`${k}=${JSON.stringify(snap[k])};`);
    return (h >>> 0).toString(16).padStart(8, '0');
  }

  get keyframeCount() {
    let n = 0;
    for (const tr of this.tracks.values()) n += tr.kfs.length;
    return n;
  }

  get trackCount() {
    return this.tracks.size;
  }

  get end() {
    let end = this.duration;
    for (const tr of this.tracks.values()) {
      const k = tr.kfs[tr.kfs.length - 1];
      if (k) end = Math.max(end, k.t);
    }
    return end;
  }

  clampTime(t) {
    return clamp(t, 0, this.end);
  }
}

export function makeRecorder() {
  const store = new Map();
  return {
    key(obj, prop) {
      return `${idOf(obj)}:${prop}`;
    },
    put(obj, prop, time, value) {
      const k = this.key(obj, prop);
      let arr = store.get(k);
      if (!arr) {
        arr = [];
        store.set(k, arr);
      }
      arr.push({ t: time, v: value, target: obj, prop });
      return this;
    },
    bake(timeline) {
      for (const arr of store.values()) {
        for (const s of arr) timeline.keyframe(s.target, s.prop, s.t, s.v, 'none');
      }
      return timeline;
    },
  };
}
