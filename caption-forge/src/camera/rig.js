import { clamp, lerp, smoothstep, TAU } from '../core/math.js';
import { circleOfConfusion } from '../cv/depth.js';

export const CAMERA_PRESETS = {
  hold: { dolly: 0, orbit: 0, roll: 0, focus: 0.42, aperture: 2.8 },
  pushIn: { dolly: 0.14, orbit: 0, roll: 0, focus: 0.38, aperture: 2.0 },
  slowPush: { dolly: 0.07, orbit: 0, roll: 0, focus: 0.45, aperture: 3.2 },
  orbit: { dolly: 0.05, orbit: 0.55, roll: 0, focus: 0.4, aperture: 2.2 },
  orbitSlow: { dolly: 0.03, orbit: 0.22, roll: 0.02, focus: 0.44, aperture: 3.5 },
  whip: { dolly: 0.2, orbit: 0.9, roll: 0.25, focus: 0.35, aperture: 1.8 },
  snap: { dolly: 0.24, orbit: 0, roll: 0.02, focus: 0.4, aperture: 1.6 },
  impact: { dolly: 0.3, orbit: 0, roll: 0.04, focus: 0.36, aperture: 1.4 },
  creep: { dolly: 0.03, orbit: 0.08, roll: 0, focus: 0.5, aperture: 4.0 },
  handheld: { dolly: 0.02, orbit: 0.04, roll: 0.05, focus: 0.4, aperture: 2.4 },
  float: { dolly: 0.06, orbit: 0.18, roll: 0.03, focus: 0.42, aperture: 2.6 },
};

export class CameraRig {
  constructor({ preset = 'hold', duration = 4, seed = 5 } = {}) {
    this.duration = duration;
    this.seed = seed;
    this.preset = CAMERA_PRESETS[preset] ? preset : 'hold';
    this.keys = { dolly: [], orbit: [], roll: [], focus: [], aperture: [] };
    this.state = { dolly: 0, orbit: 0, roll: 0, focus: 0.42, aperture: 2.8, x: 0, y: 0, z: 0, target: [0, 0, 0], fov: 32 };
    this.base = CAMERA_PRESETS[this.preset];
  }

  key(prop, time, value) {
    this.keys[prop].push({ t: time, v: value });
    this.keys[prop].sort((a, b) => a.t - b.t);
    return this;
  }

  static sampleTrack(track, time, fallback = 0) {
    if (!track.length) return fallback;
    if (time <= track[0].t) return track[0].v;
    if (time >= track[track.length - 1].t) return track[track.length - 1].v;
    for (let i = 1; i < track.length; i += 1) {
      if (track[i].t >= time) {
        const a = track[i - 1];
        const b = track[i];
        const u = (time - a.t) / Math.max(1e-6, b.t - a.t);
        return lerp(a.v, b.v, u * u * (3 - 2 * u));
      }
    }
    return track[track.length - 1].v;
  }

  sample(t, { handheld = 0 } = {}) {
    const u = clamp(t / Math.max(1e-4, this.duration));
    const base = this.base;
    const dolly = CameraRig.sampleTrack(this.keys.dolly, t, base.dolly) * u;
    const orbit = CameraRig.sampleTrack(this.keys.orbit, t, base.orbit) * u;
    const roll = CameraRig.sampleTrack(this.keys.roll, t, base.roll) * u;
    const shake = Math.sin(t * 21.7 + this.seed) * 0.004 * handheld + Math.sin(t * 37.3) * 0.002 * handheld;
    const s = this.state;
    s.dolly = dolly;
    s.orbit = orbit * TAU;
    s.roll = roll + shake;
    s.focus = CameraRig.sampleTrack(this.keys.focus, t, base.focus);
    s.aperture = CameraRig.sampleTrack(this.keys.aperture, t, base.aperture);
    s.x = Math.sin(orbit * TAU) * 60;
    s.z = 900 - dolly * 520;
    s.y = shake * 90;
    s.fov = 32 - dolly * 38;
    return s;
  }

  project(point, viewport = { width: 720, height: 1280 }) {
    const s = this.state;
    const dz = Math.max(1, s.z);
    const scale = (viewport.width * 0.5) / Math.tan((s.fov * Math.PI) / 360) / dz;
    const cx = viewport.width / 2;
    const cy = viewport.height / 2;
    const x = cx + (point[0] - s.target[0] + s.x) * scale;
    const y = cy + (point[1] - s.target[1] + s.y) * scale;
    return { x, y, scale, depth: dz };
  }

  depthOfField(depth, { maxBlur = 26 } = {}) {
    return circleOfConfusion(depth, { focus: this.state.focus, aperture: this.state.aperture, maxBlur });
  }

  parallax(depth, { strength = 1 } = {}) {
    const focus = this.state.focus || 1;
    return clamp(1 + ((depth - focus) / Math.max(0.1, focus)) * strength);
  }

  focalCompensation(baseSize, { referenceFov = 32 } = {}) {
    return baseSize * (Math.tan((referenceFov * Math.PI) / 360) / Math.tan((this.state.fov * Math.PI) / 360));
  }
}

export function rackFocus(rig, { from, to, at = 0, duration = 0.45 }) {
  rig.key('focus', at, from);
  rig.key('focus', at + duration, to);
  return rig;
}

export function motionBlurSamples(angularVelocity, { shutterAngle = 180, fps = 60, max = 8, pixelsPerSample = 5, screen = 720 } = {}) {
  const exposure = shutterAngle / 360 / fps;
  const travel = Math.abs(angularVelocity) * exposure * screen;
  if (travel < 0.5) return 1;
  return clamp(Math.ceil(travel / pixelsPerSample) + 1, 1, max);
}

export function screenSpaceMotion(from, to, screenSize = 720) {
  return (Math.hypot(to.x - from.x, to.y - from.y) / screenSize) * 0.5;
}

export function depthSortLayers(layers) {
  return [...layers].sort((a, b) => (b.depth ?? 0.5) - (a.depth ?? 0.5));
}

export function worldAnchor(worldPoint, rig, viewport) {
  const projected = rig.project(worldPoint, viewport);
  return { x: projected.x / viewport.width, y: projected.y / viewport.height, scale: projected.scale };
}

export function trackedCameraFromFlow(flow, { previous = { x: 0, y: 0, zoom: 0 } } = {}) {
  const width = flow.width;
  const height = flow.height;
  let sumX = 0;
  let sumY = 0;
  let count = 0;
  const cx = width / 2;
  const cy = height / 2;
  for (let y = 0; y < height; y += 2) {
    for (let x = 0; x < width; x += 2) {
      const i = y * width + x;
      const r = Math.hypot(x - cx, y - cy) || 1;
      sumX += flow.u[i] * ((y - cy) / r);
      sumY += flow.v[i] * ((x - cx) / r);
      count += 1;
    }
  }
  const rot = count ? (sumX - sumY) / count / Math.max(1, cx) : 0;
  return { x: previous.x, y: previous.y, zoom: previous.zoom, rotation: rot };
}

export function cameraCurve(preset, duration) {
  const p = CAMERA_PRESETS[preset] ?? CAMERA_PRESETS.hold;
  const rig = new CameraRig({ preset, duration });
  rig.key('dolly', 0, p.dolly * 0.15).key('dolly', duration * 0.7, p.dolly);
  if (p.orbit) rig.key('orbit', 0, 0).key('orbit', duration, p.orbit);
  return rig;
}

export function focusBands(rig, { samples = 12 } = {}) {
  return Array.from({ length: samples }, (_, i) => {
    const t = (i / (samples - 1)) * rig.duration;
    rig.sample(t);
    return { t, focus: rig.state.focus, fov: rig.state.fov, z: rig.state.z };
  });
}

export function smoothFocusTrack(points, { samples = 16 } = {}) {
  return Array.from({ length: samples }, (_, i) => {
    const u = i / (samples - 1);
    const idx = Math.min(points.length - 1, Math.floor(u * points.length));
    return smoothstep(0, 1, clamp(points[idx] ?? 0.4));
  });
}
