// The Cinematic background: the scene photo moves by depth (near things more, far things less), with soft
// light rays and a little film grain. Drawn by the graphics chip, always BEHIND the product.
import {useLayoutEffect, useRef, type FC} from 'react';
import {random} from 'remotion';
import {camera} from './product';
import {usePicture} from './ready';
import type {Scene} from './types';

const W = 1080;
const H = 1920;

const VERTEX = `#version 300 es
in vec2 corner; out vec2 at;
void main() { at = vec2(corner.x * 0.5 + 0.5, 0.5 - corner.y * 0.5) * vec2(${W}., ${H}.); gl_Position = vec4(corner, 0., 1.); }`;

const PIXEL = `#version 300 es
precision highp float;
in vec2 at; out vec4 colour;
uniform sampler2D photo, travelMap;
uniform vec3 glow;
uniform float zoom, pan, base, edge, side, time;

// 0..2, smooth: the map stores fine steps in two channels, so it is blended by hand.
float cell(ivec2 p) { vec4 c = texelFetch(travelMap, clamp(p, ivec2(0), textureSize(travelMap, 0) - 1), 0); return (c.r * 65280. + c.g * 255.) / 65535. * 2.; }
float travel(vec2 q) {
  vec2 p = (q + edge) / (vec2(${W}., ${H}.) + 2. * edge) * vec2(textureSize(travelMap, 0)) - 0.5;
  ivec2 i = ivec2(floor(p)); vec2 f = fract(p);
  return mix(mix(cell(i), cell(i + ivec2(1, 0)), f.x), mix(cell(i + ivec2(0, 1)), cell(i + ivec2(1, 1)), f.x), f.y);
}
float hash(vec2 p) { vec3 q = fract(vec3(p.xyx) * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }

void main() {
  // Which point of the scene is seen here? Its movement depends on its own depth, so home in on it.
  vec2 pivot = vec2(540., base), q = at;
  for (int i = 0; i < 6; i++) { float g = travel(q); q = pivot + (at - pivot - vec2(pan * g, 0.)) / (1. + (zoom - 1.) * g); }
  vec3 c = texture(photo, (q + edge) / (vec2(${W}., ${H}.) + 2. * edge)).rgb;

  // Light rays fanning out from a window high up on the light side.
  vec2 d = at - vec2(side < 0. ? -260. : ${W + 260}., -220.);
  float a = atan(d.y, abs(d.x)), r = length(d) / 2000.;
  float beams = sin(a * 17. + time * 0.16) + 0.7 * sin(a * 29. - time * 0.11 + 1.7) + 0.45 * sin(a * 53. + time * 0.07 + 4.);
  float ray = pow(clamp(0.5 + 0.27 * beams, 0., 1.), 2.4) * exp(-1.7 * r) * smoothstep(0.12, 0.45, a) * (1. - smoothstep(1.15, 1.45, a));
  c = 1. - (1. - c) * (1. - glow * ray * 0.34);

  c += (hash(at + 17. * mod(time * 30., 97.)) + hash(at * 1.3 + 5. + 31. * mod(time * 30., 89.)) - 1.) * 0.016;    // grain
  colour = vec4(c, 1.);
}`;

const setUp = (canvas: HTMLCanvasElement, photo: HTMLImageElement, travel: HTMLImageElement) => {
  const gl = canvas.getContext('webgl2', {preserveDrawingBuffer: true, antialias: false, alpha: false});
  if (!gl) throw new Error('This Chrome cannot draw the moving background (WebGL 2 is missing)');
  const program = gl.createProgram()!;
  for (const [kind, code] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, PIXEL]] as const) {
    const s = gl.createShader(kind)!;
    gl.shaderSource(s, code);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(`Background: ${gl.getShaderInfoLog(s)}`);
    gl.attachShader(program, s);
  }
  gl.bindAttribLocation(program, 0, 'corner');
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(`Background: ${gl.getProgramInfoLog(program)}`);
  gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0);
  gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE);
  [photo, travel].forEach((im, i) => {
    gl.activeTexture(gl.TEXTURE0 + i);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, im);
    const filter = i ? gl.NEAREST : gl.LINEAR;
    for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, filter], [gl.TEXTURE_MAG_FILTER, filter], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
  });
  gl.uniform1i(gl.getUniformLocation(program, 'photo'), 0);
  gl.uniform1i(gl.getUniformLocation(program, 'travelMap'), 1);
  return {gl, set: (name: string, ...v: number[]) => gl.uniform1f(gl.getUniformLocation(program, name), v[0]), program};
};

export const DeepScene: FC<{scene: Scene; frame: number}> = ({scene, frame}) => {
  const ref = useRef<HTMLCanvasElement>(null);
  const tools = useRef<ReturnType<typeof setUp> | null>(null);
  const [photo, travel] = [usePicture(scene.src), usePicture(scene.travel)];
  useLayoutEffect(() => {
    tools.current = setUp(ref.current!, photo, travel);
  }, [photo, travel]);
  useLayoutEffect(() => {
    const {gl, set, program} = tools.current!;
    const c = camera(frame);
    set('zoom', c.zoom);
    set('pan', c.pan);
    set('base', scene.baseY);
    set('edge', scene.edge);
    set('side', scene.light);
    set('time', frame / 30);
    gl.uniform3f(gl.getUniformLocation(program, 'glow'), ...([1, 3, 5].map((i) => parseInt(scene.glow.slice(i, i + 2), 16) / 255) as [number, number, number]));
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.finish();
  }, [frame, scene, photo, travel]);
  return <canvas ref={ref} width={W} height={H} style={{position: 'absolute', inset: 0}} />;
};

/** Slow dust in the light. Behind the product. */
export const Dust: FC<{scene: Scene; frame: number}> = ({scene, frame}) => (
  <>
    {Array.from({length: 38}, (_, i) => {
      const near = random(`dn${i}`);
      const x = random(`dx${i}`) * 1200 - 60 + 40 * Math.sin(frame / (70 + 50 * random(`da${i}`)) + i) - scene.light * frame * (0.15 + 0.5 * near);
      const y = random(`dy${i}`) * 1500 + frame * (0.12 + 0.35 * near) + 14 * Math.sin(frame / 47 + i * 2);
      const size = 4 + 13 * near ** 3;
      const lit = Math.max(0, 1 - Math.hypot(x - (scene.light < 0 ? 200 : 880), y - 500) / 1300);
      return <div key={i} style={{position: 'absolute', left: x, top: y, width: size, height: size, borderRadius: '50%',
        opacity: lit * (0.35 + 0.35 * Math.sin(frame / 23 + i * 1.7)) + 0.08, background: `radial-gradient(closest-side, ${scene.glow}, transparent)`}} />;
    })}
  </>
);
