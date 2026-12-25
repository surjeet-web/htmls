export class GLCore {
  constructor(canvas, { width = 720, height = 1280, alpha = false, antialias = false } = {}) {
    this.canvas = canvas;
    canvas.width = width;
    canvas.height = height;
    this.width = width;
    this.height = height;
    const gl = canvas.getContext('webgl2', {
      alpha,
      antialias,
      premultipliedAlpha: false,
      preserveDrawingBuffer: true,
      powerPreference: 'high-performance',
      desynchronized: false,
    });
    if (!gl) throw new Error('WebGL2 is not available in this browser');
    this.gl = gl;
    this.programs = new Map();
    this.targets = [];
    this.flipped = false;
    this.quadBuffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, this.quadBuffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    this.ext = {
      float: !!gl.getExtension('EXT_color_buffer_float'),
      half: !!gl.getExtension('EXT_color_buffer_half_float'),
      linearFloat: !!gl.getExtension('OES_texture_float_linear'),
      aniso: gl.getExtension('EXT_texture_filter_anisotropic'),
    };
  }

  compile(type, source, label) {
    const gl = this.gl;
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
      const log = gl.getShaderInfoLog(shader) ?? '';
      const numbered = source
        .split('\n')
        .map((line, i) => `${String(i + 1).padStart(4, ' ')} | ${line}`)
        .join('\n');
      throw new Error(`shader compile failed (${label}):\n${log}\n${numbered}`);
    }
    return shader;
  }

  program(name, vertexSource, fragmentSource) {
    if (this.programs.has(name)) return this.programs.get(name);
    const gl = this.gl;
    const vertex = this.compile(gl.VERTEX_SHADER, vertexSource, `${name}.vert`);
    const fragment = this.compile(gl.FRAGMENT_SHADER, fragmentSource, `${name}.frag`);
    const program = gl.createProgram();
    gl.attachShader(program, vertex);
    gl.attachShader(program, fragment);
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
      throw new Error(`program link failed (${name}): ${gl.getProgramInfoLog(program)}`);
    }
    gl.deleteShader(vertex);
    gl.deleteShader(fragment);
    const uniforms = new Map();
    const count = gl.getProgramParameter(program, gl.ACTIVE_UNIFORMS);
    for (let i = 0; i < count; i += 1) {
      const info = gl.getActiveUniform(program, i);
      const bare = info.name.replace(/\[0\]$/, '');
      uniforms.set(bare, { type: info.type, size: info.size, location: gl.getUniformLocation(program, info.name) });
    }
    const entry = { name, program, uniforms };
    this.programs.set(name, entry);
    return entry;
  }

  use(entry) {
    this.gl.useProgram(entry.program);
    this.current = entry;
    return entry;
  }

  set(entry, name, value) {
    const gl = this.gl;
    const u = entry.uniforms.get(name);
    if (!u || u.location === null) return false;
    if (typeof value === 'number') gl.uniform1f(u.location, value);
    else if (typeof value === 'boolean') gl.uniform1f(u.location, value ? 1 : 0);
    else if (Array.isArray(value) || value instanceof Float32Array) {
      const v = value;
      if (v.length === 2) gl.uniform2f(u.location, v[0], v[1]);
      else if (v.length === 3) gl.uniform3f(u.location, v[0], v[1], v[2]);
      else if (v.length === 4) gl.uniform4f(u.location, v[0], v[1], v[2], v[3]);
      else if (v.length === 9) gl.uniformMatrix3fv(u.location, false, value);
      else if (v.length === 16) gl.uniformMatrix4fv(u.location, false, value);
    }
    return true;
  }

  setAll(entry, values) {
    for (const [key, value] of Object.entries(values)) this.set(entry, key, value);
  }

  texture({ width = 1, height = 1, data = null, format = 'rgba', filter = 'linear', wrap = 'clamp' } = {}) {
    const gl = this.gl;
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    const internal = format === 'r8' ? gl.R8 : format === 'rgba16f' ? gl.RGBA16F : format === 'rgba32f' ? gl.RGBA32F : gl.RGBA8;
    const fmt = format === 'r8' ? gl.RED : gl.RGBA;
    const type = format === 'rgba16f' || format === 'rgba32f' ? gl.HALF_FLOAT : gl.UNSIGNED_BYTE;
    gl.texImage2D(gl.TEXTURE_2D, 0, internal, width, height, 0, fmt, type, data);
    const minF = filter === 'nearest' ? gl.NEAREST : gl.LINEAR;
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, minF);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, minF);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, wrap === 'repeat' ? gl.REPEAT : gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, wrap === 'repeat' ? gl.REPEAT : gl.CLAMP_TO_EDGE);
    return { tex, width, height, format, gl };
  }

  upload(target, source, { flipY = false, mipmap = false } = {}) {
    const gl = this.gl;
    gl.bindTexture(gl.TEXTURE_2D, target.tex);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, flipY);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    const internal = target.format === 'r8' ? gl.R8 : target.format === 'rgba16f' ? gl.RGBA16F : gl.RGBA8;
    const fmt = target.format === 'r8' ? gl.RED : gl.RGBA;
    const isPixelData = ArrayBuffer.isView(source) || source instanceof ArrayBuffer;
    if (isPixelData) {
      gl.texImage2D(gl.TEXTURE_2D, 0, internal, target.width, target.height, 0, fmt, gl.UNSIGNED_BYTE, source);
    } else {
      gl.texImage2D(gl.TEXTURE_2D, 0, internal, fmt, gl.UNSIGNED_BYTE, source);
    }
    const w = source.naturalWidth || source.videoWidth || source.width || target.width;
    const h = source.naturalHeight || source.videoHeight || source.height || target.height;
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    if (mipmap) {
      gl.generateMipmap(gl.TEXTURE_2D);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      if (this.ext.aniso) {
        const a = gl.getParameter(this.ext.aniso.MAX_TEXTURE_MAX_ANISOTROPY_EXT);
        gl.texParameterf(gl.TEXTURE_2D, this.ext.aniso.TEXTURE_MAX_ANISOTROPY_EXT, Math.min(4, a));
      }
    }
    target.width = w;
    target.height = h;
    return target;
  }

  target(width, height, { format = 'rgba', linear = true } = {}) {
    const gl = this.gl;
    const color = this.texture({ width, height, format, filter: linear ? 'linear' : 'nearest' });
    const fbo = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, color.tex, 0);
    const status = gl.checkFramebufferStatus(gl.FRAMEBUFFER);
    if (status !== gl.FRAMEBUFFER_COMPLETE) throw new Error(`incomplete framebuffer: ${status}`);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    const target = { ...color, fbo, width, height };
    this.targets.push(target);
    return target;
  }

  bindTarget(target) {
    const gl = this.gl;
    gl.bindFramebuffer(gl.FRAMEBUFFER, target ? target.fbo : null);
    gl.viewport(0, 0, target ? target.width : this.width, target ? target.height : this.height);
  }

  bindTexture(unit, target) {
    const gl = this.gl;
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.bindTexture(gl.TEXTURE_2D, target ? target.tex : null);
    return unit;
  }

  drawFullscreen(entry) {
    const gl = this.gl;
    this.use(entry);
    const loc = gl.getAttribLocation(entry.program, 'p');
    if (loc >= 0) {
      gl.bindBuffer(gl.ARRAY_BUFFER, this.quadBuffer);
      gl.enableVertexAttribArray(loc);
      gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      gl.disableVertexAttribArray(loc);
      return;
    }
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }

  createInstanceBuffer(attributeSpecs) {
    const gl = this.gl;
    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    const corners = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, corners);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    const buffers = attributeSpecs.map((spec) => {
      const buffer = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
      gl.bufferData(gl.ARRAY_BUFFER, 16 * 4 * 4, gl.DYNAMIC_DRAW);
      gl.enableVertexAttribArray(spec.location);
      gl.vertexAttribPointer(spec.location, spec.size, gl.FLOAT, false, 0, 0);
      gl.vertexAttribDivisor(spec.location, 1);
      return buffer;
    });
    gl.bindVertexArray(null);
    return {
      vao,
      buffers,
      specs: attributeSpecs,
      upload(stride, columns) {
        for (let i = 0; i < buffers.length; i += 1) {
          const spec = attributeSpecs[i];
          gl.bindBuffer(gl.ARRAY_BUFFER, buffers[i]);
          gl.bufferData(gl.ARRAY_BUFFER, columns[spec.name], gl.DYNAMIC_DRAW);
        }
      },
      draw(count) {
        gl.bindVertexArray(vao);
        gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, count);
        gl.bindVertexArray(null);
      },
    };
  }

  clear(color = [0, 0, 0, 1]) {
    const gl = this.gl;
    gl.clearColor(color[0], color[1], color[2], color[3]);
    gl.clear(gl.COLOR_BUFFER_BIT);
  }

  info() {
    const gl = this.gl;
    const debug = gl.getExtension('WEBGL_debug_renderer_info');
    return {
      vendor: debug ? gl.getParameter(debug.UNMASKED_VENDOR_WEBGL) : 'unknown',
      renderer: debug ? gl.getParameter(debug.UNMASKED_RENDERER_WEBGL) : 'unknown',
      maxTexture: gl.getParameter(gl.MAX_TEXTURE_SIZE),
      floatTargets: this.ext.float,
      aniso: !!this.ext.aniso,
    };
  }

  dispose() {
    const gl = this.gl;
    for (const p of this.programs.values()) gl.deleteProgram(p.program);
    for (const t of this.targets) {
      gl.deleteTexture(t.tex);
      gl.deleteFramebuffer(t.fbo);
    }
    gl.deleteBuffer(this.quadBuffer);
    this.programs.clear();
    this.targets = [];
  }
}
