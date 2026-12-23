import { fileUrl, PlayIcon, Tooltip, TooltipContent, TooltipTrigger } from '@halfdesk/dashboard';
import { useCallback, useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react';
import type { View } from '../lib/scenes';
import { Chip, PauseIcon, STAGE, Tool } from './Stage';

type Mode = 'slider' | 'side';

/**
 * The footage and the render from the same camera, frame for frame. One video holds both halves, so they can't drift
 * apart: each frame is drawn twice on a canvas, footage on the left of the divider and Blender on the right.
 */
export function MatchView({ folder, match, height }: { folder: string; match: NonNullable<View['match']>; height: number }) {
  const video = useRef<HTMLVideoElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const [mode, setMode] = useState<Mode>('slider');
  const [split, setSplit] = useState(0.5);
  const [playing, setPlaying] = useState(true);
  const [time, setTime] = useState(0);
  const [problem, setProblem] = useState(false);
  const [room, setRoom] = useState(0);
  const length = match.frames / match.fps;
  const live = useRef({ mode, split });
  live.current = { mode, split };

  const draw = useCallback(() => {
    const v = video.current;
    const c = canvas.current;
    const g = c?.getContext('2d');
    if (!v || !c || !g || v.readyState < 2) return;
    const { width: w, height: h } = match;
    const both = live.current.mode === 'side';
    if (c.width !== (both ? w * 2 : w)) c.width = both ? w * 2 : w;
    if (c.height !== h) c.height = h;
    if (both) {
      g.drawImage(v, 0, 0);
      return;
    }
    const at = Math.round(w * live.current.split);
    g.drawImage(v, w, 0, w, h, 0, 0, w, h);
    if (at > 0) g.drawImage(v, 0, 0, at, h, 0, 0, at, h);
  }, [match]);

  useEffect(() => {
    let frame = 0;
    const loop = () => {
      draw();
      const v = video.current;
      if (v) setTime((old) => (Math.abs(old - v.currentTime) > 0.02 ? v.currentTime : old));
      frame = requestAnimationFrame(loop);
    };
    frame = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(frame);
  }, [draw]);

  useEffect(() => {
    const v = video.current;
    if (!v) return;
    if (playing) v.play().catch(() => setPlaying(false));
    else v.pause();
  }, [playing]);

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const watch = new ResizeObserver(() => setRoom(el.clientWidth));
    watch.observe(el);
    return () => watch.disconnect();
  }, []);

  const shape = (mode === 'side' ? 2 : 1) * (match.width / match.height);
  const stage = height - 52;
  const w = Math.min(room || 1, stage * shape);
  const h = w / shape;

  const drag = (event: PointerEvent<HTMLDivElement>) => {
    if (mode !== 'slider' || (event.type === 'pointermove' && !(event.buttons & 1))) return;
    if (event.type === 'pointerdown') event.currentTarget.setPointerCapture(event.pointerId);
    const r = event.currentTarget.getBoundingClientRect();
    setSplit(Math.min(1, Math.max(0, (event.clientX - r.left) / r.width)));
  };
  const keys = (event: KeyboardEvent) => {
    if (event.key === 'ArrowLeft') setSplit((s) => Math.max(0, s - 0.02));
    else if (event.key === 'ArrowRight') setSplit((s) => Math.min(1, s + 0.02));
    else if (event.key === ' ') setPlaying((p) => !p);
    else return;
    event.preventDefault();
  };
  const seek = (value: number) => {
    setPlaying(false);
    setTime(value);
    if (video.current) video.current.currentTime = value;
  };

  return (
    <div className="flex flex-col overflow-hidden" style={{ ...STAGE, height }}>
      <div ref={box} className="flex min-h-0 flex-1 items-center justify-center">
        <div
          className="relative select-none"
          style={{ width: w, height: h, cursor: mode === 'slider' ? 'ew-resize' : 'default', touchAction: 'none' }}
          onPointerDown={drag}
          onPointerMove={drag}
          {...(mode === 'slider' ? { role: 'slider', tabIndex: 0, 'aria-label': 'How much footage shows over the render', 'aria-valuenow': Math.round(split * 100), 'aria-valuemin': 0, 'aria-valuemax': 100, onKeyDown: keys } : {})}
        >
          <canvas ref={canvas} style={{ width: '100%', height: '100%', display: 'block' }} />
          <video ref={video} src={fileUrl(`${folder}/${match.file}`)} muted loop playsInline autoPlay preload="auto" style={{ display: 'none' }} onLoadedData={draw} onSeeked={draw} onError={() => setProblem(true)} />
          <Chip style={{ left: 12, top: 12, opacity: mode === 'side' || split > 0.16 ? 1 : 0 }}>Your video</Chip>
          <Chip style={{ right: 12, top: 12, opacity: mode === 'side' || split < 0.84 ? 1 : 0 }}>Blender</Chip>
          {mode === 'slider' && (
            <div aria-hidden className="pointer-events-none absolute top-0 bottom-0" style={{ left: `${split * 100}%`, width: 2, marginLeft: -1, background: '#fff' }}>
              <div className="absolute flex items-center justify-center rounded-full" style={{ width: 36, height: 36, left: -17, top: '50%', marginTop: -18, background: '#fff', color: '#171717', boxShadow: '0 2px 8px rgb(0 0 0 / .35)' }}>
                <svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M7 5 3 9l4 4M11 5l4 4-4 4" />
                </svg>
              </div>
            </div>
          )}
          {problem && <p className="absolute inset-0 flex items-center justify-center text-body">The comparison video didn’t open. Refresh viewer makes it again.</p>}
        </div>
      </div>
      <div className="flex shrink-0 items-center gap-3 px-3" style={{ height: 52, borderTop: '1px solid #2a2a2a' }}>
        <Tooltip>
          <TooltipTrigger asChild>
            <button type="button" aria-label={playing ? 'Pause' : 'Play'} onClick={() => setPlaying((p) => !p)} className="flex shrink-0 items-center justify-center rounded-sm" style={{ width: 32, height: 32, color: '#fff' }}>
              {playing ? <PauseIcon /> : <PlayIcon />}
            </button>
          </TooltipTrigger>
          <TooltipContent>{playing ? 'Pause' : 'Play'}</TooltipContent>
        </Tooltip>
        <input type="range" aria-label="Time in the video" min={0} max={length} step={1 / match.fps} value={Math.min(time, length)} onChange={(event) => seek(Number(event.target.value))} className="flex-1" style={{ accentColor: '#fff', height: 4 }} />
        <span className="shrink-0 text-caption tabular-nums" style={{ color: '#a3a3a3', width: 76 }}>
          {Math.min(time, length).toFixed(1)} / {length.toFixed(1)} s
        </span>
        <Tool on={mode === 'slider'} label="Slider" hint="Drag across the picture to wipe between the two" onClick={() => setMode('slider')} />
        <Tool on={mode === 'side'} label="Side by side" hint="Both pictures whole" onClick={() => setMode('side')} />
      </div>
    </div>
  );
}

