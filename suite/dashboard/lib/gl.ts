import type { Pose, View } from './scenes';

/**
 * The 3D view: the scene as one mesh with its light baked into a picture, drawn with plain WebGL. Walls, floor and
 * ceiling show from inside only, so the scene opens like a dollhouse from any side. World axes are Blender's, z up.
 */

export type Vec = [number, number, number];
export type Look = { eye: Vec; target: Vec; up: Vec; fov: number };
export type Hit = { at: Vec; object: number; distance: number };

export const sub = (a: Vec, b: Vec): Vec => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
export const add = (a: Vec, b: Vec, k = 1): Vec => [a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k];
export const dot = (a: Vec, b: Vec) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
export const cross = (a: Vec, b: Vec): Vec => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
export const size = (a: Vec) => Math.hypot(a[0], a[1], a[2]);
export const unit = (a: Vec): Vec => {
  const n = size(a) || 1;
  return [a[0] / n, a[1] / n, a[2] / n];
};
export const mix = (a: Vec, b: Vec, k: number): Vec => [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k];
export const ease = (k: number) => (k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2);

/** Where the phone stood for one frame, as a look. */
export function lookOf(pose: Pose, lens: View['lens'], reach: number): Look {
  const eye = pose.pos as Vec;
  const down = pose.R[1] as Vec;
  const forward = pose.R[2] as Vec;
  return { eye, target: add(eye, forward, reach), up: [-down[0], -down[1], -down[2]], fov: 2 * Math.atan(lens.height / 2 / lens.f) };
}

const VERTEX = `#version 300 es
in vec3 a_pos; in vec2 a_uv; in float a_oid;
uniform mat4 u_mvp; uniform vec3 u_min, u_span;
out vec2 v_uv; flat out int v_oid;
void main() { v_uv = a_uv; v_oid = int(a_oid + 0.5); gl_Position = u_mvp * vec4(u_min + a_pos * u_span, 1.0); }`;
const FRAGMENT = `#version 300 es
precision highp float; precision highp sampler2D;
in vec2 v_uv; flat in int v_oid;
uniform sampler2D u_light; uniform sampler2D u_state;
out vec4 color;
void main() {
  vec3 c = texture(u_light, v_uv).rgb;
  vec4 s = texelFetch(u_state, ivec2(v_oid % 256, v_oid / 256), 0);
  float l = dot(c, vec3(0.299, 0.587, 0.114));
  vec3 tinted = s.rgb * (0.25 + l * 1.15);
  c = mix(c, tinted, floor(s.a * 255.0 / 2.0) / 127.0 * 0.82);
  float lit = mod(s.a * 255.0 + 0.5, 2.0) >= 1.0 ? 1.0 : 0.0;
  color = vec4(c + lit * (0.10 + 0.10 * l), 1.0);
}`;
const LINE_VERTEX = `#version 300 es
in vec3 a_pos; uniform mat4 u_mvp; void main() { gl_Position = u_mvp * vec4(a_pos, 1.0); }`;
const LINE_FRAGMENT = `#version 300 es
precision mediump float; uniform vec4 u_color; out vec4 color; void main() { color = u_color; }`;

function program(gl: WebGL2RenderingContext, vertex: string, fragment: string) {
  const made = gl.createProgram();
  if (!made) throw new Error('This computer’s graphics driver refused the 3D view.');
  for (const [type, source] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]] as const) {
    const shader = gl.createShader(type);
    if (!shader) throw new Error('This computer’s graphics driver refused the 3D view.');
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader) ?? 'Shader error');
    gl.attachShader(made, shader);
  }
  gl.linkProgram(made);
  return made;
}

/** Column-major projection * view. */
function matrix(look: Look, aspect: number): Float32Array<ArrayBuffer> {
  const near = 0.03;
  const far = 80;
  const z = unit(sub(look.eye, look.target));
  const x = unit(cross(look.up, z));
  const y = cross(z, x);
  const f = 1 / Math.tan(look.fov / 2);
  const view = [x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, -dot(x, look.eye), -dot(y, look.eye), -dot(z, look.eye), 1];
  const p = [f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) / (near - far), -1, 0, 0, (2 * far * near) / (near - far), 0];
  const out = new Float32Array(16);
  for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) for (let k = 0; k < 4; k++) out[c * 4 + r]! += p[k * 4 + r]! * view[c * 4 + k]!;
  return out;
}

export class SceneGL {
  private gl: WebGL2RenderingContext;
  private main: WebGLProgram;
  private line: WebGLProgram;
  private solid: WebGLVertexArrayObject;
  private pathArray: WebGLVertexArrayObject;
  private frustums: WebGLVertexArrayObject;
  private frustumCount: number;
  private state: WebGLTexture;
  private stateData: Uint8Array;
  private points: Float32Array;
  private oid: Uint16Array;
  private index: Uint32Array;
  private mvp: Float32Array<ArrayBuffer> = new Float32Array(16);

  constructor(private canvas: HTMLCanvasElement, private view: View, bytes: Uint8Array, light: ImageBitmap | HTMLImageElement) {
    const model = view.model;
    const gl = canvas.getContext('webgl2', { antialias: true, alpha: true, premultipliedAlpha: false });
    if (!gl || !model) throw new Error('The 3D view needs WebGL 2, which this computer’s graphics driver doesn’t offer.');
    this.gl = gl;
    this.main = program(gl, VERTEX, FRAGMENT);
    this.line = program(gl, LINE_VERTEX, LINE_FRAGMENT);
    const n = model.verts;
    const buffer = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength) as ArrayBuffer;
    const pos = new Uint16Array(buffer, 0, n * 3);
    const uv = new Uint16Array(buffer, n * 6, n * 2);
    this.oid = new Uint16Array(buffer, n * 10, n);
    this.index = new Uint32Array(buffer, Math.ceil((n * 12) / 4) * 4, model.tris * 3);
    const span = model.max.map((v, i) => v - model.min[i]!);
    this.points = new Float32Array(n * 3);
    for (let i = 0; i < n * 3; i++) this.points[i] = model.min[i % 3]! + (pos[i]! / 65535) * span[i % 3]!;

    const solid = gl.createVertexArray()!;
    gl.bindVertexArray(solid);
    const attribute = (name: string, data: ArrayBufferView, count: number, normal: boolean) => {
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, data as BufferSource, gl.STATIC_DRAW);
      const at = gl.getAttribLocation(this.main, name);
      gl.enableVertexAttribArray(at);
      gl.vertexAttribPointer(at, count, gl.UNSIGNED_SHORT, normal, 0, 0);
    };
    attribute('a_pos', pos, 3, true);
    attribute('a_uv', uv, 2, true);
    attribute('a_oid', this.oid, 1, false);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, this.index, gl.STATIC_DRAW);
    this.solid = solid;
    gl.useProgram(this.main);
    gl.uniform3fv(gl.getUniformLocation(this.main, 'u_min'), model.min);
    gl.uniform3fv(gl.getUniformLocation(this.main, 'u_span'), span);

    const texture = gl.createTexture()!;
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB8, gl.RGB, gl.UNSIGNED_BYTE, light);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAX_LEVEL, 4); // further down, neighbours on the picture would bleed in
    const sharp = gl.getExtension('EXT_texture_filter_anisotropic');
    if (sharp) gl.texParameterf(gl.TEXTURE_2D, sharp.TEXTURE_MAX_ANISOTROPY_EXT, 8);
    this.stateData = new Uint8Array(256 * Math.ceil(Math.max(1, view.objects.length) / 256) * 4);
    this.state = gl.createTexture()!;
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, this.state);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.uniform1i(gl.getUniformLocation(this.main, 'u_light'), 0);
    gl.uniform1i(gl.getUniformLocation(this.main, 'u_state'), 1);

    const lines = (data: number[]) => {
      const array = gl.createVertexArray()!;
      gl.bindVertexArray(array);
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), gl.STATIC_DRAW);
      const at = gl.getAttribLocation(this.line, 'a_pos');
      gl.enableVertexAttribArray(at);
      gl.vertexAttribPointer(at, 3, gl.FLOAT, false, 0, 0);
      return array;
    };
    this.pathArray = lines(view.path.flatMap((pose) => pose.pos));
    const small: number[] = [];
    const step = Math.max(1, Math.round(view.path.length / 10));
    for (let i = 0; i < view.path.length; i += step) {
      const { R, pos: p } = view.path[i]!;
      const at = p as Vec;
      const corner = (sx: number, sy: number): Vec => {
        const w = (view.lens.width / view.lens.f / 2) * 0.035 * sx;
        const h = (view.lens.height / view.lens.f / 2) * 0.035 * sy;
        return add(add(add(at, R[2] as Vec, 0.035), R[0] as Vec, w), R[1] as Vec, h);
      };
      const c = [corner(-1, -1), corner(1, -1), corner(1, 1), corner(-1, 1)];
      for (let k = 0; k < 4; k++) small.push(...at, ...c[k]!, ...c[k]!, ...c[(k + 1) % 4]!);
    }
    this.frustums = lines(small);
    this.frustumCount = small.length / 3;
    this.paint(() => null, -1);
  }

  /** Each object's tint (null for its own look), and the one that's lit up. */
  paint(tint: (object: number) => [number, number, number] | null, lit: number) {
    const { gl, stateData } = this;
    this.view.objects.forEach((_, i) => {
      const t = tint(i);
      stateData.set(t ?? [0, 0, 0], i * 4);
      stateData[i * 4 + 3] = (t ? 254 : 0) + (i === lit ? 1 : 0);
    });
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, this.state);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, 256, stateData.length / 1024, 0, gl.RGBA, gl.UNSIGNED_BYTE, stateData);
  }

  resize(width: number, height: number) {
    const ratio = Math.min(2, window.devicePixelRatio || 1);
    const w = Math.round(width * ratio);
    const h = Math.round(height * ratio);
    if (this.canvas.width !== w || this.canvas.height !== h) {
      this.canvas.width = w;
      this.canvas.height = h;
    }
  }

  draw(look: Look, showPath: boolean) {
    const { gl, canvas } = this;
    const panels = this.view.model!.panels;
    this.mvp = matrix(look, canvas.width / Math.max(1, canvas.height));
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST);
    gl.useProgram(this.main);
    gl.uniformMatrix4fv(gl.getUniformLocation(this.main, 'u_mvp'), false, this.mvp);
    gl.bindVertexArray(this.solid);
    gl.disable(gl.CULL_FACE);
    if (panels > 0) gl.drawElements(gl.TRIANGLES, panels, gl.UNSIGNED_INT, 0);
    gl.enable(gl.CULL_FACE);
    gl.cullFace(gl.BACK);
    if (this.index.length > panels) gl.drawElements(gl.TRIANGLES, this.index.length - panels, gl.UNSIGNED_INT, panels * 4);
    gl.disable(gl.CULL_FACE);
    if (showPath) {
      gl.useProgram(this.line);
      gl.uniformMatrix4fv(gl.getUniformLocation(this.line, 'u_mvp'), false, this.mvp);
      gl.enable(gl.BLEND);
      gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE);
      gl.uniform4f(gl.getUniformLocation(this.line, 'u_color'), 1, 1, 1, 0.85);
      gl.bindVertexArray(this.pathArray);
      gl.drawArrays(gl.LINE_STRIP, 0, this.view.path.length);
      gl.bindVertexArray(this.frustums);
      gl.drawArrays(gl.LINES, 0, this.frustumCount);
      gl.disable(gl.BLEND);
    }
    gl.bindVertexArray(null);
  }

  /** A world point in the canvas's CSS pixels, or null behind the viewer. */
  project(p: Vec): [number, number] | null {
    const m = this.mvp;
    const w = m[3]! * p[0] + m[7]! * p[1] + m[11]! * p[2] + m[15]!;
    if (w <= 0.01) return null;
    const x = (m[0]! * p[0] + m[4]! * p[1] + m[8]! * p[2] + m[12]!) / w;
    const y = (m[1]! * p[0] + m[5]! * p[1] + m[9]! * p[2] + m[13]!) / w;
    return [((x + 1) / 2) * this.canvas.clientWidth, ((1 - y) / 2) * this.canvas.clientHeight];
  }

  /** The first surface under a point of the canvas. */
  pick(px: number, py: number, look: Look): Hit | null {
    const { points, index, oid } = this;
    const z = unit(sub(look.target, look.eye));
    const x = unit(cross(z, look.up));
    const y = cross(x, z);
    const t = Math.tan(look.fov / 2);
    const nx = ((px / this.canvas.clientWidth) * 2 - 1) * t * (this.canvas.clientWidth / this.canvas.clientHeight);
    const ny = (1 - (py / this.canvas.clientHeight) * 2) * t;
    const d = unit(add(add(z, x, nx), y, ny));
    const [ox, oy, oz] = look.eye;
    const panels = this.view.model!.panels;
    let best = Infinity;
    let object = -1;
    for (let i = 0; i < index.length; i += 3) {
      const a = index[i]! * 3;
      const b = index[i + 1]! * 3;
      const c = index[i + 2]! * 3;
      const ax = points[a]!, ay = points[a + 1]!, az = points[a + 2]!;
      const e1x = points[b]! - ax, e1y = points[b + 1]! - ay, e1z = points[b + 2]! - az;
      const e2x = points[c]! - ax, e2y = points[c + 1]! - ay, e2z = points[c + 2]! - az;
      const px_ = d[1] * e2z - d[2] * e2y, py_ = d[2] * e2x - d[0] * e2z, pz_ = d[0] * e2y - d[1] * e2x;
      const det = e1x * px_ + e1y * py_ + e1z * pz_;
      if (i >= panels ? det < 1e-9 : Math.abs(det) < 1e-12) continue;
      const inv = 1 / det;
      const tx = ox - ax, ty = oy - ay, tz = oz - az;
      const u = (tx * px_ + ty * py_ + tz * pz_) * inv;
      if (u < 0 || u > 1) continue;
      const qx = ty * e1z - tz * e1y, qy = tz * e1x - tx * e1z, qz = tx * e1y - ty * e1x;
      const v = (d[0] * qx + d[1] * qy + d[2] * qz) * inv;
      if (v < 0 || u + v > 1) continue;
      const k = (e2x * qx + e2y * qy + e2z * qz) * inv;
      if (k > 1e-4 && k < best) {
        best = k;
        object = oid[index[i]!]!;
      }
    }
    return object < 0 ? null : { at: add(look.eye, d, best), object, distance: best };
  }

  /** A hit pulled onto the nearest corner within a few pixels of it, so measuring from edge to edge is exact. */
  snap(px: number, py: number, look: Look, hit: Hit | null, reach = 12): Hit | null {
    const { points, oid, mvp: m } = this;
    const w = this.canvas.clientWidth;
    const h = this.canvas.clientHeight;
    const close: Array<{ i: number; off: number }> = [];
    for (let i = 0; i < oid.length; i++) {
      const x = points[i * 3]!, y = points[i * 3 + 1]!, z = points[i * 3 + 2]!;
      const q = m[3]! * x + m[7]! * y + m[11]! * z + m[15]!;
      if (q <= 0.01) continue;
      const sx = (((m[0]! * x + m[4]! * y + m[8]! * z + m[12]!) / q + 1) / 2) * w;
      const sy = ((1 - (m[1]! * x + m[5]! * y + m[9]! * z + m[13]!) / q) / 2) * h;
      const off = Math.hypot(sx - px, sy - py);
      if (off < reach) close.push({ i, off });
    }
    close.sort((a, b) => a.off - b.off);
    for (const { i } of close.slice(0, 24)) {
      const at: Vec = [points[i * 3]!, points[i * 3 + 1]!, points[i * 3 + 2]!];
      const distance = size(sub(at, look.eye));
      const seen = this.project(at);
      const front = seen ? this.pick(seen[0], seen[1], look) : null;
      if (!front || front.distance > distance - 0.012) return { at, object: oid[i]!, distance };
    }
    return hit;
  }

  dispose() {
    this.gl.getExtension('WEBGL_lose_context')?.loseContext();
  }
}
