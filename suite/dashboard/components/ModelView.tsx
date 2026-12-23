import { cn, Notice, readFile, Spinner, UndoIcon } from '@halfdesk/dashboard';
import { useCallback, useEffect, useMemo, useRef, useState, type PointerEvent } from 'react';
import { add, cross, ease, lookOf, mix, SceneGL, size, sub, unit, type Hit, type Look, type Vec } from '../lib/gl';
import { length, margin, type Basis, type Units, type View } from '../lib/scenes';
import { PathIcon, RulerIcon, ShieldIcon, STAGE, Tool } from './Stage';

/** How sure the scene is of a thing. Measured and estimated are states with a colour; a guess stays grey. */
export const BASIS: Record<Basis, { word: string; color: [number, number, number]; css: string }> = {
  measured: { word: 'Measured', color: [96, 200, 122], css: 'var(--status-running, #15803d)' },
  estimated: { word: 'Estimated', color: [232, 178, 76], css: 'var(--status-waiting, #b45309)' },
  guessed: { word: 'Guessed', color: [150, 150, 150], css: 'var(--status-idle, #737373)' },
  untagged: { word: 'No evidence', color: [110, 110, 110], css: 'var(--status-idle, #737373)' },
};

type Flight = { from: Look; to: Look; start: number; ms: number } | { path: true; start: number; ms: number; back: Look } | null;

const HOME_FOV = 0.72;

/** The view that shows the whole thing the phone looked at, from above and in front. */
function homeLook(view: View): Look {
  const near = view.objects.filter((o) => !o.panel);
  const center = view.model!.center as Vec;
  const eyes = view.path.map((pose) => pose.pos as Vec);
  const mean = eyes.reduce<Vec>((sum, eye) => add(sum, eye, 1 / eyes.length), [0, 0, 0]);
  // A thing on a table is framed by its own size; a room the phone walked through, by how far it walked.
  const walked = size([0, 1, 2].map((i) => Math.max(...eyes.map((e) => e[i]!)) - Math.min(...eyes.map((e) => e[i]!))) as Vec);
  const around = near.filter((o) => Math.max(...[...o.max, ...o.min].map((v, i) => Math.abs(v - center[i % 3]!))) < 2.5);
  const reach = Math.max(0.5, walked * 0.62, ...around.map((o) => size(sub(o.max, o.min)) / 2));
  const away = unit([mean[0] - center[0], mean[1] - center[1], 0]);
  const side: Vec = [away[1], -away[0], 0];
  const target: Vec = [center[0], center[1], center[2] - reach * 0.06];
  const eye = add(add(add(target, away, reach * 2.05), side, reach * 0.95), [0, 0, 1], reach * 1.35);
  return { eye, target, up: [0, 0, 1], fov: HOME_FOV };
}

/** The scene as a model you can turn, with real sizes: hover for names, click a thing for its size, or measure anything. */
export function ModelView({ folder, view, units, height, picked, onPick }: { folder: string; view: View; units: Units; height: number; picked: number; onPick: (object: number) => void }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const over = useRef<HTMLCanvasElement>(null);
  const scene = useRef<SceneGL | null>(null);
  const home = useMemo(() => homeLook(view), [view]);
  const look = useRef<Look>(home);
  const flight = useRef<Flight>(null);
  const [ready, setReady] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [measuring, setMeasuring] = useState(false);
  const [sure, setSure] = useState(false);
  const [flying, setFlying] = useState(false);
  const [hover, setHover] = useState<{ x: number; y: number; object: number } | null>(null);
  const points = useRef<Hit[]>([]);
  const [count, setCount] = useState(0);
  const cursor = useRef<Hit | null>(null);
  const press = useRef<{ x: number; y: number; moved: boolean; button: number } | null>(null);
  const lastHover = useRef(0);
  const state = useRef({ picked, measuring, units, flying });
  state.current = { picked, measuring, units, flying };

  useEffect(() => {
    let gone = false;
    setReady(false);
    setProblem(null);
    (async () => {
      const [model, light] = await Promise.all([
        readFile({ path: `${folder}/${view.model!.file}`, as: 'bytes' }),
        readFile({ path: `${folder}/${view.model!.atlas}`, as: 'bytes' }),
      ]);
      if (model.truncated || light.truncated) throw new Error('The 3D view is too big to open. Refresh viewer makes a smaller one.');
      const picture = await createImageBitmap(new Blob([light.data as BlobPart], { type: 'image/webp' }), { imageOrientation: 'flipY', colorSpaceConversion: 'none' });
      if (gone || !canvas.current) return;
      scene.current = new SceneGL(canvas.current, view, model.data, picture);
      const first = view.path[Math.floor(view.path.length * 0.3)];
      if (first) {
        const start = lookOf(first, view.lens, size(sub(first.pos as Vec, home.target)));
        look.current = start;
        flight.current = { from: start, to: home, start: performance.now() + 500, ms: 2200 };
      }
      setReady(true);
    })().catch((e: unknown) => !gone && setProblem(e instanceof Error ? e.message : String(e)));
    return () => {
      gone = true;
      scene.current?.dispose();
      scene.current = null;
    };
  }, [folder, view, home]);

  useEffect(() => {
    scene.current?.paint((i) => (sure ? BASIS[view.objects[i]!.status]?.color ?? BASIS.untagged.color : null), picked >= 0 ? picked : (hover?.object ?? -1));
  }, [ready, sure, picked, hover?.object, view]);

  const overlay = useCallback(() => {
    const c = over.current;
    const s = scene.current;
    const g = c?.getContext('2d');
    if (!c || !s || !g) return;
    const ratio = Math.min(2, window.devicePixelRatio || 1);
    const [w, h] = [c.clientWidth, c.clientHeight];
    if (c.width !== Math.round(w * ratio)) c.width = Math.round(w * ratio);
    if (c.height !== Math.round(h * ratio)) c.height = Math.round(h * ratio);
    g.setTransform(ratio, 0, 0, ratio, 0, 0);
    g.clearRect(0, 0, w, h);
    const font = getComputedStyle(document.body).fontFamily;
    const segment = (a: Vec, b: Vec, color = '#fff', wide = 2) => {
      const p = s.project(a);
      const q = s.project(b);
      if (!p || !q) return null;
      g.lineCap = 'round';
      for (const [stroke, lineWidth] of [['rgb(0 0 0 / .55)', wide + 2.5], [color, wide]] as const) {
        g.strokeStyle = stroke;
        g.lineWidth = lineWidth;
        g.beginPath();
        g.moveTo(...p);
        g.lineTo(...q);
        g.stroke();
      }
      return [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2] as [number, number];
    };
    const tag = (at: [number, number] | null, text: string, small = '') => {
      if (!at) return;
      g.font = `600 14px ${font}`;
      const a = g.measureText(text).width;
      g.font = `400 12px ${font}`;
      const b = small ? g.measureText(small).width + 7 : 0;
      const [x, y] = [at[0] - (a + b) / 2 - 9, at[1] - 13];
      g.fillStyle = '#fff';
      g.beginPath();
      g.roundRect(x, y, a + b + 18, 26, 5);
      g.fill();
      g.fillStyle = '#171717';
      g.textBaseline = 'middle';
      g.font = `600 14px ${font}`;
      g.fillText(text, x + 9, y + 13.5);
      if (small) {
        g.fillStyle = '#525252';
        g.font = `400 12px ${font}`;
        g.fillText(small, x + 9 + a + 7, y + 13.5);
      }
    };
    const spot = (p: Vec) => {
      const at = s.project(p);
      if (!at) return;
      g.fillStyle = 'rgb(0 0 0 / .55)';
      g.beginPath();
      g.arc(at[0], at[1], 6.5, 0, 7);
      g.fill();
      g.fillStyle = '#fff';
      g.beginPath();
      g.arc(at[0], at[1], 4.5, 0, 7);
      g.fill();
    };
    const now = state.current;
    const object = now.picked >= 0 && !now.measuring && !now.flying ? view.objects[now.picked] : undefined;
    if (object) {
      const { min: lo, max: hi } = object;
      const eye = look.current.eye;
      // The edges nearest the viewer, along each axis.
      const x = eye[0] > (lo[0] + hi[0]) / 2 ? hi[0] : lo[0];
      const y = eye[1] > (lo[1] + hi[1]) / 2 ? hi[1] : lo[1];
      const fx = x === hi[0] ? lo[0] : hi[0];
      const top = hi[2];
      const span = [hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]];
      const big = Math.max(...span);
      const wide = segment([lo[0], y, top], [hi[0], y, top]);
      const deep = segment([x, lo[1], top], [x, hi[1], top]);
      const tall = span[2]! > big * 0.04 ? segment([fx, y, lo[2]], [fx, y, hi[2]]) : null;
      const label = (axis: number) => length(object.size[axis] && Math.abs(object.size[axis]! - span[axis]!) < 0.35 * span[axis]! ? object.size[axis]! : span[axis]!, now.units);
      if (span[0]! > big * 0.08) tag(wide, label(0));
      if (span[1]! > big * 0.08) tag(deep, label(1));
      if (tall && span[2]! > big * 0.12) tag(tall, label(2));
    }
    if (now.measuring) {
      const [a, b] = points.current;
      const end = b ?? cursor.current;
      if (a && end) {
        const middle = segment(a.at, end.at);
        const errors = [a, end].map((hit) => view.objects[hit.object]?.error ?? null);
        const known = errors.every((e): e is number => e !== null) && a.object !== end.object ? Math.hypot(...(errors as number[])) : (errors[0] ?? null);
        tag(middle, length(size(sub(a.at, end.at)), now.units), b && known !== null ? margin(known * 100, now.units) : '');
      }
      if (a) spot(a.at);
      if (end) spot(end.at);
    }
  }, [view]);

  useEffect(() => {
    if (!ready) return;
    let frame = 0;
    const loop = (now: number) => {
      const c = canvas.current;
      const f = flight.current;
      if (f && now >= f.start) {
        const k = Math.min(1, (now - f.start) / f.ms);
        if ('path' in f) {
          const at = k * (view.path.length - 1);
          const i = Math.floor(at);
          const a = lookOf(view.path[i]!, view.lens, 0.6);
          const b = lookOf(view.path[Math.min(view.path.length - 1, i + 1)]!, view.lens, 0.6);
          look.current = { eye: mix(a.eye, b.eye, at - i), target: mix(a.target, b.target, at - i), up: unit(mix(a.up, b.up, at - i)), fov: a.fov };
          if (k === 1) {
            flight.current = { from: look.current, to: f.back, start: now + 250, ms: 1500 };
            setFlying(false);
          }
        } else {
          const e = ease(k);
          look.current = { eye: mix(f.from.eye, f.to.eye, e), target: mix(f.from.target, f.to.target, e), up: unit(mix(f.from.up, f.to.up, e)), fov: f.from.fov + (f.to.fov - f.from.fov) * e };
          if (k === 1) flight.current = null;
        }
      }
      if (c && scene.current) {
        scene.current.resize(c.clientWidth, c.clientHeight);
        // While the view flies, the solved cameras would cross the lens.
        scene.current.draw(look.current, !(f && now >= f.start - 600) && !state.current.measuring && !state.current.flying);
        overlay();
      }
      frame = requestAnimationFrame(loop);
    };
    frame = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(frame);
  }, [ready, overlay, view]);

  const goTo = useCallback((to: Look, ms = 700) => {
    setFlying(false);
    flight.current = { from: look.current, to, start: performance.now(), ms };
  }, []);

  // A thing picked in the list beside the view comes to the middle.
  const shown = useRef(picked);
  useEffect(() => {
    if (!ready || picked === shown.current) return;
    shown.current = picked;
    const object = view.objects[picked];
    if (!object || object.panel) return;
    const target = mix(object.min, object.max, 0.5);
    const reach = Math.max(0.12, size(sub(object.max, object.min)) / 2);
    const back = unit(sub(home.eye, home.target));
    goTo({ eye: add(target, back, Math.max(0.35, reach * 3.4)), target, up: [0, 0, 1], fov: HOME_FOV }, 900);
  }, [picked, ready, view, home, goTo]);

  const at = (event: PointerEvent): [number, number] => {
    const r = canvas.current!.getBoundingClientRect();
    return [event.clientX - r.left, event.clientY - r.top];
  };
  const down = (event: PointerEvent<HTMLCanvasElement>) => {
    event.currentTarget.setPointerCapture(event.pointerId);
    press.current = { x: event.clientX, y: event.clientY, moved: false, button: event.button };
    if (flight.current && !('path' in flight.current)) flight.current = null;
  };
  const move = (event: PointerEvent<HTMLCanvasElement>) => {
    const p = press.current;
    if (p) {
      const dx = event.clientX - p.x;
      const dy = event.clientY - p.y;
      if (!p.moved && Math.hypot(dx, dy) < 4) return;
      p.moved = true;
      p.x = event.clientX;
      p.y = event.clientY;
      setHover(null);
      const l = look.current;
      const back = sub(l.eye, l.target);
      const far = size(back);
      if (p.button === 2 || event.shiftKey) {
        const z = unit(back);
        const x = unit(cross(l.up, z));
        const y = cross(z, x);
        const k = (2 * far * Math.tan(l.fov / 2)) / (canvas.current?.clientHeight ?? 1);
        const shift = add(add([0, 0, 0], x, -dx * k), y, dy * k);
        look.current = { ...l, eye: add(l.eye, shift), target: add(l.target, shift) };
      } else {
        const yaw = Math.atan2(back[1], back[0]) - dx * 0.0055;
        const pitch = Math.min(1.5, Math.max(-0.35, Math.asin(Math.max(-1, Math.min(1, back[2] / far))) + dy * 0.005));
        look.current = { ...l, up: [0, 0, 1], eye: add(l.target, [Math.cos(yaw) * Math.cos(pitch), Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch)], far) };
      }
      return;
    }
    if (event.timeStamp - lastHover.current < 45 || !scene.current || flying) return;
    lastHover.current = event.timeStamp;
    const [x, y] = at(event);
    const under = scene.current.pick(x, y, look.current);
    const hit = measuring ? scene.current.snap(x, y, look.current, under) : under;
    cursor.current = hit;
    setHover(hit && view.objects[hit.object] ? { x, y, object: hit.object } : null);
  };
  const up = (event: PointerEvent<HTMLCanvasElement>) => {
    const p = press.current;
    press.current = null;
    if (!p || p.moved || !scene.current) return;
    const [x, y] = at(event);
    const under = scene.current.pick(x, y, look.current);
    const hit = measuring ? scene.current.snap(x, y, look.current, under) : under;
    if (measuring) {
      if (!hit) return;
      points.current = points.current.length === 1 ? [points.current[0]!, hit] : [hit];
      setCount(points.current.length);
      return;
    }
    const object = hit ? hit.object : -1;
    shown.current = object === picked ? -1 : object;
    onPick(object === picked ? -1 : object);
  };
  useEffect(() => {
    const c = canvas.current;
    if (!c) return;
    const wheel = (event: globalThis.WheelEvent) => {
      event.preventDefault();
      setHover(null);
      lastHover.current = event.timeStamp + 250;
      if (flight.current && !('path' in flight.current)) flight.current = null;
      const l = look.current;
      const back = sub(l.eye, l.target);
      const far = Math.min(14, Math.max(0.12, size(back) * Math.exp(event.deltaY * 0.0012)));
      look.current = { ...l, eye: add(l.target, unit(back), far) };
    };
    c.addEventListener('wheel', wheel, { passive: false });
    return () => c.removeEventListener('wheel', wheel);
  }, []);

  const measure = () => {
    points.current = [];
    cursor.current = null;
    setCount(0);
    onPick(-1);
    shown.current = -1;
    setMeasuring((on) => !on);
  };
  const fly = () => {
    if (flying) return goTo(home);
    setMeasuring(false);
    onPick(-1);
    shown.current = -1;
    const start = lookOf(view.path[0]!, view.lens, 0.6);
    flight.current = { from: look.current, to: start, start: performance.now(), ms: 900 };
    setFlying(true);
    setTimeout(() => {
      if (state.current.flying) flight.current = { path: true, start: performance.now(), ms: Math.max(4000, (view.path.length / (view.match?.fps ?? 15)) * 1000), back: home };
    }, 950);
  };
  const named = hover ? view.objects[hover.object] : undefined;
  const hint = measuring ? (count === 0 ? 'Click where the measurement starts' : count === 1 ? 'Click where it ends' : 'Click to start another') : '';

  return (
    <div className="flex flex-col overflow-hidden" style={{ ...STAGE, height }}>
      <div className="relative min-h-0 flex-1">
        <canvas
          ref={canvas}
          aria-label={`3D model of ${view.scene}. Drag to turn it, scroll to zoom.`}
          className={cn('absolute inset-0 h-full w-full')}
          style={{ cursor: measuring ? 'crosshair' : hover ? 'pointer' : 'grab', touchAction: 'none' }}
          onPointerDown={down}
          onPointerMove={move}
          onPointerUp={up}
          onPointerLeave={() => setHover(null)}
          onContextMenu={(event) => event.preventDefault()}
          onDoubleClick={() => goTo(home)}
        />
        <canvas ref={over} aria-hidden className="pointer-events-none absolute inset-0 h-full w-full" />
        {!ready && !problem && (
          <div className="absolute inset-0 flex items-center justify-center gap-2 text-body" style={{ color: '#a3a3a3' }}>
            <Spinner /> Opening the scene
          </div>
        )}
        {problem && (
          <div className="absolute inset-0 flex items-center justify-center p-6">
            <Notice tone="failed">{problem}</Notice>
          </div>
        )}
        {named && hover && !measuring && (
          <div className="pointer-events-none absolute rounded-xs text-caption" style={{ left: Math.max(8, hover.x + 14), top: hover.y + 16, background: '#fff', color: '#171717', padding: '4px 8px', whiteSpace: 'nowrap', boxShadow: '0 4px 12px rgb(0 0 0 / .3)' }}>
            <span className="font-medium">{named.name}</span>
            <span style={{ color: '#525252' }}>
              {' '}
              · {BASIS[named.status]?.word ?? named.status}
              {named.error !== null ? ` ${margin(named.error * 100, units)}` : ''}
            </span>
          </div>
        )}
        {hint && (
          <div className="pointer-events-none absolute text-label" style={{ left: '50%', top: 14, transform: 'translateX(-50%)', background: 'rgb(15 15 15 / .78)', color: '#fff', padding: '5px 12px', borderRadius: 6 }}>
            {hint}
          </div>
        )}
        {sure && (
          <ul className="absolute flex flex-col gap-1.5 text-caption" style={{ left: 14, bottom: 12, background: 'rgb(15 15 15 / .78)', padding: '8px 12px', borderRadius: 6 }}>
            {(['measured', 'estimated', 'guessed'] as const).map((key) => (
              <li key={key} className="flex items-center gap-2">
                <span aria-hidden className="size-3 rounded-xs" style={{ background: `rgb(${BASIS[key].color.join(' ')})` }} />
                {BASIS[key].word}
                <span className="ml-auto pl-3 tabular-nums" style={{ color: '#a3a3a3' }}>
                  {view.objects.filter((o) => o.status === key).length}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
      <div className="flex shrink-0 items-center gap-1 px-2" style={{ height: 52, borderTop: '1px solid #2a2a2a' }}>
        <Tool on={measuring} label="Measure" hint="Click any two points for the distance between them" onClick={measure}>
          <RulerIcon />
        </Tool>
        <Tool on={sure} label="How sure" hint="Colour each thing by how it’s known" onClick={() => setSure((on) => !on)}>
          <ShieldIcon />
        </Tool>
        <Tool on={flying} label="Phone’s path" hint="Fly along the camera path solved from your video" onClick={fly}>
          <PathIcon />
        </Tool>
        <span className="ml-auto" />
        <Tool label="Reset view" hint="Or double-click the scene" onClick={() => goTo(home)}>
          <UndoIcon />
        </Tool>
      </div>
    </div>
  );
}

