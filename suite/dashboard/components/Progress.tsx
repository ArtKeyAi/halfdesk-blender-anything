import { CheckIcon, fileUrl, formatDuration, runTitle, Spinner, useFiles, useNow, type RunInfo } from '@halfdesk/dashboard';
import { pretty } from '../lib/scenes';

/** The loop every rebuild goes through, told by the files each stage leaves in work/. */
const STAGES: Array<{ id: string; title: string; now: string; made: RegExp }> = [
  { id: 'look', title: 'Look', now: 'Pulling sharp frames from the video', made: /^work\/([^/]+\/){0,2}frames\/f_\d+\.jpg$/ },
  { id: 'mark', title: 'Mark', now: 'Outlining the floor, the walls and the table tops', made: /^work\/([^/]+\/){0,2}(marks|scene)\.json$/ },
  { id: 'solve', title: 'Solve', now: 'Working out where the phone was, and how big things are', made: /^work\/([^/]+\/){0,2}solution\.json$/ },
  { id: 'build', title: 'Build', now: 'Building the scene in Blender', made: /^out\/[^/]+\/[^/]+\.blend$/ },
  { id: 'compare', title: 'Compare', now: 'Holding renders against the footage, and fixing what’s off', made: /^out\/[^/]+\/summary\.json$/ },
  { id: 'view', title: 'Viewer', now: 'Rendering the comparison and the 3D view', made: /^out\/[^/]+\/view\/view\.json$/ },
];

/** "Rebuilding room clip", from the video or the scene it was started with. */
function titleOf(run: RunInfo): string {
  if (run.action) return 'Building the sample scene';
  const from = String(run.inputs?.name ?? run.inputs?.video ?? '').split('/').pop()!.replace(/\.(mp4|mov)$/i, '');
  if (!from) return runTitle(run);
  const what = pretty(from);
  return `${run.workflow === 'refine-scene' ? 'Refining' : run.workflow === 'fix-scene' ? 'Fixing' : 'Rebuilding'} ${what.charAt(0).toLowerCase()}${what.slice(1)}`;
}

export function Progress({ run }: { run: RunInfo }) {
  const work = useFiles('work/**').data ?? [];
  const out = useFiles('out/**').data ?? [];
  const now = useNow(true);
  const since = run.startedAt;
  const fresh = [...work, ...out].filter((file) => Number(new Date(file.modifiedAt)) > since);
  const refining = run.workflow === 'refine-scene' || run.workflow === 'fix-scene';
  // A change to a finished scene starts at the build.
  const stages = refining ? STAGES.slice(3) : STAGES;
  const done = stages.map((stage) => fresh.some((file) => stage.made.test(file.path)));
  const last = done.lastIndexOf(true);
  const at = Math.min(stages.length - 1, last + 1);
  const asked = refining ? String(run.inputs?.request ?? '') : '';
  const picture = fresh
    .filter((file) => /^work\/([^/]+\/){0,2}renders\/[^/]*\.(png|jpg)$/i.test(file.path) || /^out\/.*(overview|still)\.jpg$/i.test(file.path))
    .sort((a, b) => Number(new Date(b.modifiedAt)) - Number(new Date(a.modifiedAt)))[0];
  // Until there's a render, the video it works from.
  const from = run.action ? `examples/${String(run.inputs?.sample ?? 'night-room')}/clip.mp4` : String(run.inputs?.video ?? '');
  const scene = refining && run.inputs?.name ? `out/${String(run.inputs.name)}/overview.jpg` : null;
  const shown = picture ? `${fileUrl(picture.path)}?v=${Number(new Date(picture.modifiedAt))}` : scene ? fileUrl(scene) : null;
  const video = /\.(mp4|mov)$/i.test(from) ? from : null;
  return (
    <section aria-label={titleOf(run)} className="flex flex-wrap items-stretch gap-5 rounded-md border border-border p-4">
      <div className="flex shrink-0 items-center justify-center overflow-hidden rounded-sm" style={{ width: 200, height: 132, background: '#141414', color: '#a3a3a3' }}>
        {shown ? <img src={shown} alt="The newest picture from this run" className="h-full w-full object-cover" /> : video ? <video src={fileUrl(video)} muted loop autoPlay playsInline className="h-full w-full object-cover" style={{ objectPosition: 'center bottom' }} /> : <Spinner />}
      </div>
      <div className="flex min-w-0 flex-1 flex-col justify-between gap-3">
        <div>
          <p className="flex items-baseline gap-2">
            <span className="text-title-sm">{titleOf(run)}</span>
            <span className="text-caption tabular-nums text-fg-secondary">{formatDuration(now - since)}{run.inputs?.quality === 'Higher quality' ? ' · Higher quality' : ''}</span>
          </p>
          {asked && <p className="mt-1 truncate text-body">“{asked}”</p>}
          <p className="mt-1 text-body text-fg-secondary">{refining && at === 0 ? 'Changing the scene in Blender' : stages[at]!.now}</p>
        </div>
        <ol className="flex gap-1.5">
          {stages.map((stage, i) => {
            const state = i < at ? 'done' : i === at ? 'now' : 'next';
            return (
              <li key={stage.id} className="min-w-0 flex-1" aria-current={state === 'now' ? 'step' : undefined}>
                <div aria-hidden className="rounded-full" style={{ height: 4, background: state === 'next' ? 'var(--bg-emphasis)' : state === 'now' ? 'var(--status-running)' : 'var(--fg)' }} />
                <span className={`mt-2 flex items-center gap-1 text-caption ${state === 'next' ? 'text-fg-tertiary' : 'text-fg'}`}>
                  {state === 'done' && <CheckIcon />}
                  <span className="truncate">{stage.title}</span>
                </span>
              </li>
            );
          })}
        </ol>
      </div>
    </section>
  );
}
