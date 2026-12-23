import { ActionButton, ErrorBoundary, fileUrl, Notice, Page, Section, SetupChecklist, Skeleton, Table, useFiles, usePages, VideoIcon, type DashboardFile, formatBytes, Button } from '@halfdesk/dashboard';
import { useState } from 'react';
import { NewScene, RebuildDialog } from '../components/NewScene';
import { Progress } from '../components/Progress';
import { SceneCard } from '../components/SceneCard';
import { pretty, useScenes, useSceneRuns } from '../lib/scenes';

const STEPS = [
  { title: 'Film it', text: 'Walk slowly around a room, a desk or a shop front with your phone.' },
  { title: 'Name one size', text: 'A door, a floor tile, a sheet of paper. That sets the scale.' },
  { title: 'Open it in Blender', text: 'Real sizes, your phone’s camera path, and the same light.' },
];

/** The first screen anyone sees: what goes in, what comes out, and a sample that needs nothing. */
function Welcome() {
  return (
    <div className="flex flex-col gap-8">
      <div className="mx-auto flex w-full max-w-3xl flex-col items-center gap-2 pt-8 text-center">
        <h1 className="text-display text-balance">Film a place. Get it back in Blender.</h1>
        <p className="max-w-lg text-body text-pretty text-fg-secondary">At true scale, with your phone’s camera path and the light matched to the footage.</p>
      </div>
      <div className="mx-auto w-full max-w-3xl">
        <NewScene big />
        <div className="mt-3 flex items-center justify-center gap-2 text-body text-fg-secondary">
          No video at hand?
          <ActionButton name="sample-scene" inputs={{ sample: 'night-room' }} size="sm">
            Build the sample scene
          </ActionButton>
        </div>
      </div>
      <ol className="mx-auto grid w-full max-w-3xl grid-cols-3 gap-6 border-t border-border pt-6">
        {STEPS.map((step, i) => (
          <li key={step.title}>
            <p className="text-body font-medium">
              <span className="tabular-nums text-fg-tertiary">{i + 1}</span> {step.title}
            </p>
            <p className="mt-1 text-body text-pretty text-fg-secondary">{step.text}</p>
          </li>
        ))}
      </ol>
      <figure className="mx-auto w-full max-w-3xl">
        <img src={fileUrl('docs/assets/examples.jpg')} alt="Pairs of pictures: a frame of film on the left, the scene rebuilt in Blender on the right." className="w-full rounded-md border border-border" />
        <figcaption className="mt-2 text-caption text-fg-secondary">The two sample scenes. Film on the left of each pair, Blender on the right.</figcaption>
      </figure>
    </div>
  );
}

export function Scenes({ onOpen }: { onOpen: (name: string) => void }) {
  const { scenes, loading, error } = useScenes();
  const runs = useSceneRuns();
  const inbox = useFiles('inbox/*');
  const pages = usePages();
  const [video, setVideo] = useState<string | null>(null);
  const videos = (inbox.data ?? []).filter((file) => /\.(mp4|mov)$/i.test(file.path));
  // The next sample that isn't here yet.
  const sample = ['night-room', 'courtyard'].find((name) => !scenes.some((scene) => scene.name === name));
  const open = (name: string) => {
    onOpen(name);
    pages.go('viewer');
  };
  const yours = videos.length > 0 && (
    <Section title="Your videos">
      <Table<DashboardFile>
        rows={videos}
        rowKey={(file) => file.path}
        initialSort={{ key: 'added', direction: 'desc' }}
        empty="No videos yet."
        columns={[
          { key: 'video', title: 'Video', value: (file) => file.path, render: (file) => <span className="inline-flex items-center gap-2"><VideoIcon /> {file.path.replace(/^inbox\//, '')}</span> },
          { key: 'size', title: 'Size', numeric: true, width: '110px', value: (file) => file.size, render: (file) => formatBytes(file.size) },
          { key: 'added', title: 'Added', width: '130px', value: (file) => file.modifiedAt, render: (file) => new Date(file.modifiedAt).toLocaleDateString() },
          { key: 'actions', title: '', sortable: false, sticky: true, render: (file) => <Button size="sm" onClick={() => setVideo(file.path)}>Rebuild scene</Button> },
        ]}
      />
    </Section>
  );
  if (error) return <Page title="Scenes"><Notice tone="failed">{error}</Notice></Page>;
  if (loading) return <Page title="Scenes"><Skeleton className="h-64 w-full" /></Page>;
  if (scenes.length === 0)
    return (
      <Page>
        <SetupChecklist />
        {runs.map((run) => <Progress key={run.id} run={run} />)}
        {runs.length === 0 && yours}
        <Welcome />
        {video && <RebuildDialog video={video} onClose={() => setVideo(null)} />}
      </Page>
    );
  return (
    <Page title="Scenes" description="Places you filmed, rebuilt in Blender at true scale.">
      <SetupChecklist />
      {runs.map((run) => <Progress key={run.id} run={run} />)}
      <div className="grid grid-cols-1 gap-5 md:grid-cols-2 xl:grid-cols-3">
        {scenes.map((scene) => (
          <ErrorBoundary key={scene.name} title={`“${pretty(scene.name)}” can’t be shown`}>
            <SceneCard name={scene.name} onOpen={() => open(scene.name)} />
          </ErrorBoundary>
        ))}
      </div>
      <div>
        <NewScene />
        {sample && (
          <div className="mt-3 flex items-center gap-2 text-body text-fg-secondary">
            No video at hand?
            <ActionButton name="sample-scene" inputs={{ sample }} size="sm">
              Build a sample scene
            </ActionButton>
          </div>
        )}
      </div>
      {yours}
      {video && <RebuildDialog video={video} onClose={() => setVideo(null)} />}
    </Page>
  );
}
