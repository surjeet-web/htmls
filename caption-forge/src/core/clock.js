export const FPS_CHOICES = [24, 25, 30, 50, 60, 90, 120];

export function frameCount(duration, fps) {
  return Math.max(1, Math.round(duration * fps));
}

export function timeOfFrame(index, fps) {
  return index / fps;
}

export function subframeTimes(frameTime, { subframes = 1, shutter = 180, fps = 60 } = {}) {
  const n = Math.max(1, Math.round(subframes));
  const window = (shutter / 360) / fps;
  const out = new Array(n);
  for (let i = 0; i < n; i += 1) {
    out[i] = frameTime + ((i + 0.5) / n - 0.5) * window;
  }
  return out;
}

export class FrameClock {
  constructor({ fps = 60, duration = 14.7, subframes = 1, shutter = 180 } = {}) {
    this.fps = fps;
    this.duration = duration;
    this.subframes = subframes;
    this.shutter = shutter;
  }

  get frames() {
    return frameCount(this.duration, this.fps);
  }

  timeOf(index) {
    return Math.min(this.duration, timeOfFrame(index, this.fps));
  }

  timesFor(index) {
    return subframeTimes(this.timeOf(index), { subframes: this.subframes, shutter: this.shutter, fps: this.fps });
  }

  name(index) {
    return `frame_${String(index).padStart(5, '0')}.png`;
  }

  *[Symbol.iterator]() {
    for (let i = 0; i < this.frames; i += 1) yield { index: i, time: this.timeOf(i) };
  }
}

export class Playback {
  constructor({ duration = 14.7, timeScale = 1, loop = true, time = 0 } = {}) {
    this.duration = duration;
    this.timeScale = timeScale;
    this.loop = loop;
    this.time = time;
    this.playing = true;
    this.frames = 0;
  }

  play() {
    this.playing = true;
    return this;
  }

  pause() {
    this.playing = false;
    return this;
  }

  toggle() {
    this.playing = !this.playing;
    return this.playing;
  }

  seek(t) {
    this.time = Math.min(this.duration, Math.max(0, t));
    return this.time;
  }

  advance(deltaSeconds) {
    if (!this.playing) return this.time;
    let next = this.time + deltaSeconds * this.timeScale;
    if (next >= this.duration) {
      if (this.loop) next = this.duration > 0 ? next % this.duration : 0;
      else {
        next = this.duration;
        this.playing = false;
      }
      this.frames += 1;
    } else if (next < 0 && this.loop) {
      next = ((next % this.duration) + this.duration) % this.duration;
    }
    this.time = Math.max(0, Math.min(this.duration, next));
    return this.time;
  }
}

export function quantizeToGrid(time, fps) {
  return Math.round(time * fps) / fps;
}

export function frameHash(seed, index) {
  let h = (seed ^ 0x9e3779b9) >>> 0;
  h = Math.imul(h ^ index, 0x85ebca6b) >>> 0;
  h = (h ^ (h >>> 13)) >>> 0;
  return h.toString(16).padStart(8, '0');
}
