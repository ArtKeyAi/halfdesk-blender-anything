import { Button, Notice, Page, runAction, saveParameters, Section, Segmented, Select, SelectContent, SelectItem, SelectTrigger, SelectValue, Skeleton, StatusDot, Switch, useJob, useParameters } from '@halfdesk/dashboard';
import { useState, type ReactNode } from 'react';
import { Choice } from '../components/Choice';
import { useTools, type ToolState } from '../components/Tools';

const DEVICE = 'This device';
const COLAB = 'Google Colab';
const say = (e: unknown) => (e instanceof Error ? e.message : String(e));

/** Every setting, saved the moment it changes. The first is the one setup asks; the same value, in both places. */
export function Settings() {
  const parameters = useParameters();
  const job = useJob();
  const tools = useTools();
  const [chosen, setChosen] = useState<Record<string, string | boolean>>({});
  const [error, setError] = useState<string | null>(null);
  const saved = parameters.data;
  if (parameters.error) return <Page title="Settings"><Notice tone="failed">{parameters.error}</Notice></Page>;
  if (!saved) return <Page title="Settings"><Skeleton className="h-64 w-full" /></Page>;
  const values = { ...saved.values, ...chosen };
  const busy = job?.status === 'working';
  const set = (id: string, value: string | boolean) => {
    const before = chosen;
    setError(null);
    setChosen({ ...chosen, [id]: value });
    saveParameters({ values: { ...saved.values, ...chosen, [id]: value } })
      .then(() => id === 'engine' && setTimeout(tools.check, 400))
      .catch((e: unknown) => {
        setChosen(before);
        setError(say(e));
      });
  };
  const options = (id: string) => saved.fields.find((field) => field.id === id)?.options ?? [];
  const engine = String(values.engine ?? DEVICE);
  return (
    <Page title="Settings" description="Changes save by themselves and apply from the next run.">
      {error && <Notice tone="failed">{error}</Notice>}
      <Section title="Where Blender renders">
        <div role="radiogroup" aria-label="Where Blender renders" className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <Choice on={engine === DEVICE} disabled={busy} title={DEVICE} text="Your own Blender and graphics card." onPick={() => set('engine', DEVICE)}>
            <DeviceState state={tools.state} error={tools.error} />
          </Choice>
          <Choice on={engine === COLAB} disabled={busy} title={COLAB} text="A GPU runtime on your Google account, for a device without Blender or a good graphics card. It takes an L4 when one is free, or else the smaller T4. The video is sent there and removed after." onPick={() => set('engine', COLAB)}>
            <ColabState state={tools.state} picked={engine === COLAB} onCheck={tools.check} />
          </Choice>
        </div>
      </Section>
      <Section title="Scenes">
        <div className="divide-y divide-border rounded-md border border-border">
          <Row label="What you film most" hint="What a rebuild looks for first.">
            <Select value={String(values.subject)} onValueChange={(value) => set('subject', value)}>
              <SelectTrigger aria-label="What you film most" className="w-48">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {options('subject').map((option) => (
                  <SelectItem key={String(option)} value={String(option)}>
                    {String(option)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Row>
          <Row label="Units" hint="For every size, here and in reports.">
            <Segmented<string> aria-label="Units" value={String(values.units)} onValueChange={(value) => set('units', value)} options={options('units').map((option) => ({ value: String(option), label: String(option) }))} />
          </Row>
          <Row label="Render quality" hint="For the viewer’s pictures. A Higher quality run always uses High.">
            <Segmented<string> aria-label="Render quality" value={String(values.render_quality)} onValueChange={(value) => set('render_quality', value)} options={options('render_quality').map((option) => ({ value: String(option), label: String(option) }))} />
          </Row>
          <Row label="Flag weak measurements" hint="Say which sizes rest on weak depth.">
            <Switch aria-label="Flag weak measurements" checked={values.flag_weak_depth !== false} onCheckedChange={(value) => set('flag_weak_depth', value)} />
          </Row>
        </div>
      </Section>
    </Page>
  );
}

function Row({ label, hint, children }: { label: string; hint: string; children: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-4 px-4 py-3">
      <div className="min-w-0">
        <p className="text-body font-medium">{label}</p>
        <p className="text-caption text-fg-secondary">{hint}</p>
      </div>
      <div className="shrink-0">{children}</div>
    </div>
  );
}

const Line = ({ tone, children }: { tone: 'running' | 'waiting' | 'idle'; children: ReactNode }) => (
  <span className="flex items-start gap-2">
    <span className="inline-flex shrink-0 items-center" style={{ height: 16 }}>
      <StatusDot tone={tone} />
    </span>
    <span className="min-w-0 text-pretty">{children}</span>
  </span>
);

function DeviceState({ state, error }: { state: ToolState | null; error: string | null }) {
  if (error) return <Line tone="waiting">{error}</Line>;
  if (!state) return <Skeleton className="h-4 w-40" />;
  if (!state.blender) return <Line tone="waiting">Blender isn’t on this device yet. Install Blender 5 from blender.org.</Line>;
  if (state.blender_too_old) return <Line tone="waiting">{`Blender ${state.blender} is here, and this needs Blender 5. Install it from blender.org.`}</Line>;
  if (!state.ffmpeg) return <Line tone="waiting">Blender {state.blender} is here, ffmpeg isn’t. Install ffmpeg too.</Line>;
  return <Line tone="running">{`Ready: Blender ${state.blender}, ${state.gpu ?? 'no graphics card, so renders take longer'}`}</Line>;
}

function ColabState({ state, picked, onCheck }: { state: ToolState | null; picked: boolean; onCheck: () => void }) {
  const [stopping, setStopping] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  if (!state) return <Skeleton className="h-4 w-40" />;
  const colab = state.colab;
  if (!colab.installed)
    return (
      <Line tone={picked ? 'waiting' : 'idle'}>
        Needs the Google Colab CLI. Install it with <code className="font-mono">uv tool install google-colab-cli</code>, then run <code className="font-mono">colab sessions</code> once to sign in. Google supports it on macOS and Linux, not on Windows yet.
      </Line>
    );
  if (!picked) return <Line tone="idle">The Colab CLI is on this device.</Line>;
  if (state.engine !== 'colab') return <Line tone="idle">Checking your Colab sign-in…</Line>;
  if (!colab.signed_in) return <Line tone="waiting">Not signed in. Run <code className="font-mono">colab sessions</code> in a terminal and follow the link.</Line>;
  const stop = () => {
    setStopping(true);
    runAction('stop-colab', {})
      .then((result) => setNote(result.kind === 'quick' ? (result.summary ?? result.error ?? null) : null))
      .catch((e: unknown) => setNote(say(e)))
      .finally(() => {
        setStopping(false);
        onCheck();
      });
  };
  return (
    <>
      <Line tone="running">{colab.running ? 'Signed in. A runtime is on now.' : 'Signed in. A runtime starts with a run and shuts down after it.'}</Line>
      {colab.running && (
        <span>
          <Button size="sm" disabled={stopping} onClick={stop}>
            {stopping ? 'Stopping…' : 'Stop the runtime'}
          </Button>
        </span>
      )}
      {note && <span>{note}</span>}
    </>
  );
}
