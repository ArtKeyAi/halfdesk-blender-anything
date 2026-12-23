import { fileUrl, Skeleton, StatusDot } from '@halfdesk/dashboard';
import { useRef } from 'react';
import { fit, pretty, useScene } from '../lib/scenes';

const STATUS: Record<string, { tone: 'running' | 'waiting' | 'idle'; word: string }> = {
  matched: { tone: 'running', word: 'Matched' },
  'needs fix': { tone: 'waiting', word: 'Needs a fix' },
  rebuilding: { tone: 'idle', word: 'In progress' },
};

/** One rebuilt scene: half footage, half Blender. Pointing at it plays the pair. */
export function SceneCard({ name, onOpen }: { name: string; onOpen: () => void }) {
  const { summary, view, status, pictured } = useScene(name);
  const video = useRef<HTMLVideoElement>(null);
  const s = summary.data;
  const v = view.data;
  const state = STATUS[status];
  const match = v?.match;
  return (
    <button
      type="button"
      onClick={onOpen}
      onPointerEnter={() => void video.current?.play().catch(() => undefined)}
      onPointerLeave={() => video.current?.pause()}
      className="flex w-full min-w-0 flex-col overflow-hidden rounded-md border border-border text-left hover:bg-bg-subtle transition-colors duration-120"
    >
      <span className="relative block w-full overflow-hidden" style={{ aspectRatio: '16 / 10', background: '#141414' }}>
        {match ? (
          // The pair is one wide picture: footage on the left, the render on the right.
          <video ref={video} src={`${fileUrl(`out/${name}/view/${match.file}`)}#t=1`} muted loop playsInline preload="metadata" className="h-full w-full object-cover" />
        ) : s && pictured ? (
          <img src={fileUrl(s.files.overview)} alt="" className="h-full w-full object-cover" />
        ) : (
          <Skeleton className="h-full w-full" />
        )}
        {match && <span aria-hidden className="absolute top-0 bottom-0" style={{ left: '50%', width: 2, marginLeft: -1, background: '#fff' }} />}
      </span>
      <span className="flex w-full flex-col gap-1 p-4">
        <span className="flex items-center justify-between gap-3">
          <span className="truncate text-title-sm">{s?.title ?? pretty(name)}</span>
          {state && (
            <span className="inline-flex shrink-0 items-center gap-1.5 text-caption text-fg-secondary">
              <StatusDot tone={state.tone} /> {state.word}
            </span>
          )}
        </span>
        <span className="truncate text-body text-fg-secondary">
          {(v ? [fit(v) && `Camera within ${fit(v)}`, `${v.objects.length} objects`] : [s && `${s.sizes.length} sizes`]).filter(Boolean).join(', ') || ' '}
        </span>
      </span>
    </button>
  );
}
