import { ActionButton, Button, EmptyState, fileUrl, formatAgo, formatDuration, LayersIcon, LoadingButton, Notice, Page, Section, Skeleton, startRun, StatusDot, Textarea, useFiles, useJsonFile, usePages, useRuns, type RunInfo, type StatusTone } from '@halfdesk/dashboard';
import { useState } from 'react';
import { Choice } from '../components/Choice';
import { Quality, type QualityChoice } from '../components/Quality';
import { Progress } from '../components/Progress';
import { ScenePicker } from '../components/ScenePicker';
import { isGoing, pretty, useScene, useSceneRuns, useScenes } from '../lib/scenes';

const MATCH = 'Better match';
const CHANGE = 'My request';
const IDEAS = ['Make the light warmer', 'Add a plant', 'Clear the desk', 'Turn the screen off'];
const HINTS: Record<string, Record<QualityChoice, string>> = {
  [MATCH]: { Faster: 'The five things that stand out most, in around 10 minutes.', 'Higher quality': 'Ten things, more rounds and the finest renders. Takes longer.' },
  [CHANGE]: { Faster: 'Around 5 minutes for a simple change.', 'Higher quality': 'More care on the change, and the finest renders. Takes longer.' },
};
const say = (e: unknown) => (e instanceof Error ? e.message : String(e));

/** Work on a scene again: closer to its footage, or the change you type. */
export function Refine({ chosen, onChoose }: { chosen: string | null; onChoose: (name: string) => void }) {
  const { scenes, loading } = useScenes();
  const pages = usePages();
  const name = chosen && scenes.some((scene) => scene.name === chosen) ? chosen : (scenes[0]?.name ?? null);
  if (loading) return <Page title="Refine"><Skeleton className="h-64 w-full" /></Page>;
  if (!name)
    return (
      <Page title="Refine">
        <EmptyState icon={LayersIcon} title="No scene to refine yet" action={<Button variant="primary" onClick={() => pages.go('scenes')}>Add a video</Button>}>
          Once a scene is rebuilt, bring it closer to the footage here, or ask for a change.
        </EmptyState>
      </Page>
    );
  return <Form key={name} name={name} names={scenes.map((scene) => scene.name)} onChoose={onChoose} />;
}

function Form({ name, names, onChoose }: { name: string; names: string[]; onChoose: (name: string) => void }) {
  const { summary, view } = useScene(name);
  const pages = usePages();
  const going = useSceneRuns();
  const [mode, setMode] = useState(MATCH);
  const [request, setRequest] = useState('');
  const [quality, setQuality] = useState<QualityChoice>('Faster');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const asked = request.trim();
  const start = async () => {
    setBusy(true);
    setError(null);
    try {
      await startRun({ workflow: 'refine-scene', inputs: { name, mode, quality, ...(asked ? { request: asked } : {}) } });
      setRequest('');
    } catch (e) {
      setError(say(e));
    }
    setBusy(false);
  };
  const s = summary.data;
  const match = view.data?.match;
  return (
    <Page title="Refine" description="Bring a finished scene closer to its footage, or ask for a change.">
      {going.map((run) => <Progress key={run.id} run={run} />)}
      <div className="grid gap-6" style={{ gridTemplateColumns: 'minmax(0, 1fr) minmax(0, 380px)' }}>
        <div className="flex min-w-0 flex-col gap-4">
          <div role="radiogroup" aria-label="What to do" className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <Choice on={mode === MATCH} title={MATCH} text="Compares the scene with your footage and fixes what stands out most." onPick={() => setMode(MATCH)} />
            <Choice on={mode === CHANGE} title="Ask for a change" text="Say what you want different, even something that wasn’t filmed." onPick={() => setMode(CHANGE)} />
          </div>
          <div className="flex flex-col gap-2">
            <label htmlFor="refine-request" className="text-label">
              {mode === CHANGE ? 'What should change?' : 'Where to look first (optional)'}
            </label>
            <Textarea
              key={mode}
              id="refine-request"
              rows={mode === CHANGE ? 5 : 2}
              value={request}
              onChange={(event) => setRequest(event.target.value)}
              placeholder={mode === CHANGE ? 'Make the desk darker and add a lamp in the left corner' : 'The keyboard looks flat'}
            />
            {mode === CHANGE && (
              <div className="flex flex-wrap gap-2">
                {IDEAS.map((idea) => (
                  <button key={idea} type="button" onClick={() => setRequest(asked ? `${asked.replace(/[.,;]$/, '')}. ${idea}` : idea)} className="rounded-full border border-border-strong px-3 py-1 text-label hover:bg-bg-muted">
                    {idea}
                  </button>
                ))}
              </div>
            )}
          </div>
          <Quality value={quality} onChange={setQuality} hints={HINTS[mode]!} />
          {error && <Notice tone="failed">{error}</Notice>}
          <div className="flex items-center gap-3">
            <LoadingButton variant="primary" loading={busy} disabled={going.length > 0 || (mode === CHANGE && !asked)} onClick={() => void start()}>
              {mode === CHANGE ? 'Make the change' : 'Refine scene'}
            </LoadingButton>
            <span className="text-caption text-fg-secondary">{going.length > 0 ? 'One scene at a time: this can start when the run above ends.' : 'The cameras and the measured sizes stay as they are.'}</span>
          </div>
        </div>
        <figure className="min-w-0">
          <div className="mb-2 flex items-center justify-between gap-3">
            <ScenePicker name={name} names={names} title={s?.title} onChoose={onChoose} />
            <Button size="sm" onClick={() => pages.go('viewer')}>Open viewer</Button>
          </div>
          <div className="overflow-hidden rounded-md border border-border" style={{ aspectRatio: match ? `${match.width * 2} / ${match.height}` : '16 / 10', background: '#141414' }}>
            {match ? <video src={`${fileUrl(`out/${name}/view/${match.file}`)}#t=1`} muted loop autoPlay playsInline className="h-full w-full object-cover" /> : s ? <img src={fileUrl(s.files.overview)} alt={pretty(name)} className="h-full w-full object-cover" /> : <Skeleton className="h-full w-full" />}
          </div>
          {match && <figcaption className="mt-2 text-caption text-fg-secondary">Your footage on the left, the scene on the right</figcaption>}
        </figure>
      </div>
      <Earlier name={name} />
    </Page>
  );
}

const TONE: Partial<Record<RunInfo['status'], StatusTone>> = { completed: 'running', failed: 'failed' };

type Kept = { at?: number; back?: boolean };

/** What was asked before, and what came of it. The last change can be taken back, and put back again. */
function Earlier({ name }: { name: string }) {
  const runs = useRuns({ limit: 100 }).data ?? [];
  const at = `work/keep/${name}/kept.json`;
  const kept = useJsonFile<Kept>((useFiles(at).data?.length ?? 0) > 0 ? at : null).data;
  const going = useSceneRuns().length > 0;
  const mine = runs.filter((run) => run.workflow === 'refine-scene' && run.inputs?.name === name && !isGoing(run));
  if (mine.length === 0 && (!kept || going)) return null;
  const line = (run: RunInfo) => run.steps.map((step) => step.error ?? step.summary).filter(Boolean).pop() ?? run.error ?? '';
  return (
    <Section
      title="Earlier changes"
      description={kept?.back ? 'You’re looking at the scene from before its last change.' : undefined}
      actions={
        kept && !going && (
          <ActionButton name="scene-back" inputs={{ name }} size="sm">
            {kept.back ? 'Bring the last change back' : 'Take back the last change'}
          </ActionButton>
        )
      }
    >
      {mine.length > 0 && (
        <ul className="divide-y divide-border rounded-md border border-border">
          {mine.slice(0, 12).map((run) => (
            <li key={run.id} className="flex items-start justify-between gap-4 px-4 py-3">
              <div className="min-w-0">
                <p className="flex items-center gap-2 text-body font-medium">
                  <StatusDot tone={TONE[run.status] ?? 'idle'} />
                  <span className="min-w-0 text-pretty">{String(run.inputs?.request ?? '') || MATCH}</span>
                </p>
                <p className="mt-1 text-body text-pretty text-fg-secondary">{line(run)}</p>
              </div>
              <span className="shrink-0 text-caption tabular-nums text-fg-secondary">{run.endedAt ? `${formatDuration(run.endedAt - run.startedAt)}, ${formatAgo(run.endedAt)}` : ''}</span>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}
