import {
  ActionButton,
  Button,
  DocumentView,
  EmptyState,
  EyeIcon,
  fileUrl,
  LayersIcon,
  Notice,
  openFile,
  OpenIcon,
  Page,
  Section,
  Segmented,
  Sheet,
  Skeleton,
  usePages,
} from '@halfdesk/dashboard';
import { useEffect, useState } from 'react';
import { Facts } from '../components/Facts';
import { MatchView } from '../components/MatchView';
import { ModelView } from '../components/ModelView';
import { Progress } from '../components/Progress';
import { ScenePicker } from '../components/ScenePicker';
import { fit, pretty, useScene, useSceneRuns, useScenes, useUnits } from '../lib/scenes';

type Look = 'compare' | 'model';

function useRoom() {
  const measure = () => Math.min(820, Math.max(420, window.innerHeight - 178));
  const [height, setHeight] = useState(measure);
  useEffect(() => {
    const watch = () => setHeight(measure());
    window.addEventListener('resize', watch);
    return () => window.removeEventListener('resize', watch);
  }, []);
  return height;
}

export function Viewer({ chosen, onChoose }: { chosen: string | null; onChoose: (name: string) => void }) {
  const { scenes, loading } = useScenes();
  const pages = usePages();
  const name = chosen && scenes.some((scene) => scene.name === chosen) ? chosen : (scenes[0]?.name ?? null);
  if (loading) return <Page title="Viewer"><Skeleton className="h-64 w-full" /></Page>;
  if (!name)
    return (
      <Page title="Viewer">
        <EmptyState icon={LayersIcon} title="No scene to look at yet" action={<Button variant="primary" onClick={() => pages.go('scenes')}>Add a video</Button>}>
          A rebuilt scene opens here, beside the footage it came from.
        </EmptyState>
      </Page>
    );
  return <Scene key={name} name={name} names={scenes.map((scene) => scene.name)} onChoose={onChoose} />;
}

function Scene({ name, names, onChoose }: { name: string; names: string[]; onChoose: (name: string) => void }) {
  const { summary, view, pictured } = useScene(name);
  const pages = usePages();
  const units = useUnits();
  const height = useRoom();
  const run = useSceneRuns()[0];
  const [look, setLook] = useState<Look>('compare');
  const [picked, setPicked] = useState(-1);
  const [evidence, setEvidence] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const s = summary.data;
  const v = view.data;
  if (summary.error) return <Page title={pretty(name)}><Notice tone="failed">{summary.error}</Notice></Page>;
  if (!s || (view.loading && !v)) return <Page title={pretty(name)}><Skeleton className="h-64 w-full" /></Page>;
  const folder = `out/${name}/view`;
  const pick = (object: number) => {
    setPicked(object);
    if (object >= 0) setLook('model');
  };
  return (
    <Page
      title={<ScenePicker name={name} names={names} title={s.title} onChoose={onChoose} />}
      description={v?.solve ? `Camera solved in ${v.solve.cameras} frames${fit(v) ? `, ${fit(v)} off at the median` : ''}` : undefined}
      actions={
        <>
          <Segmented<Look> aria-label="View" value={look} onValueChange={setLook} options={[{ value: 'compare', label: 'Compare' }, { value: 'model', label: '3D model' }]} />
          <Button
            onClick={() => {
              onChoose(name);
              pages.go('refine');
            }}
          >
            Refine
          </Button>
          <Button variant="primary" onClick={() => openFile({ path: s.files.blend }).catch((e: unknown) => setProblem(e instanceof Error ? e.message : String(e)))}>
            <OpenIcon /> Open in Blender
          </Button>
        </>
      }
    >
      {problem && <Notice tone="failed">{problem}</Notice>}
      {run && <Progress run={run} />}
      <div className="grid gap-4" style={{ gridTemplateColumns: 'minmax(0, 1fr) 288px' }}>
        <div className="min-w-0">
          {!v || (look === 'compare' ? !v.match : !v.model) ? (
            <div className="flex items-center justify-center rounded-md border border-border" style={{ height }}>
              <EmptyState icon={EyeIcon} title="The viewer isn’t made yet" action={<ActionButton name="make-view" inputs={{ name }} variant="primary">Make viewer</ActionButton>}>
                It renders the scene along your phone’s path beside the footage, and a 3D view to turn. A few minutes, no AI.
              </EmptyState>
            </div>
          ) : look === 'compare' ? (
            <MatchView folder={folder} match={v.match!} height={height} />
          ) : (
            <ModelView folder={folder} view={v} units={units} height={height} picked={picked} onPick={setPicked} />
          )}
        </div>
        <Facts summary={s} view={v} units={units} picked={picked} onPick={pick} height={height} />
      </div>
      <Section title="More from this scene">
        <div className="flex flex-wrap items-start gap-2">
          <Button onClick={() => setEvidence(true)}>Evidence table</Button>
          <ActionButton name="make-view" inputs={{ name }}>Refresh viewer</ActionButton>
        </div>
        <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
          {pictured && (
            <figure>
              <img src={fileUrl(s.files.overview)} alt={`${pretty(name)}, rendered from a new angle`} className="w-full rounded-md border border-border" />
              <figcaption className="mt-2 text-caption text-fg-secondary">Rendered from an angle the phone never had</figcaption>
            </figure>
          )}
        </div>
      </Section>
      <Sheet open={evidence} onOpenChange={setEvidence} title="Evidence" description="How each thing in the scene is known, and by how much it could be off." size="lg">
        <DocumentView path={s.files.evidence} />
      </Sheet>
    </Page>
  );
}
