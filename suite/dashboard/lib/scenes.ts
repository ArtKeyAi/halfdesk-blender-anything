import { useActiveRuns, useCollection, useFiles, useJsonFile, useParameters, type RunInfo } from '@halfdesk/dashboard';
import { useMemo } from 'react';

export type Basis = 'measured' | 'estimated' | 'guessed' | 'untagged';
export type Size = { name: string; metres: number; error_cm: number | null; basis: string };
export type Summary = {
  scene: string;
  title?: string;
  video: string;
  sample?: boolean;
  scale: { method: string; value: string; guess: boolean };
  sizes: Size[];
  counts: { measured: number; estimated: number; guessed: number };
  files: { blend: string; overview: string; comparison: string; evidence: string };
};
export type SceneObject = {
  name: string;
  status: Basis;
  basis: string;
  error: number | null;
  panel: boolean;
  min: [number, number, number];
  max: [number, number, number];
  size: [number, number, number];
};
export type Pose = { R: [number[], number[], number[]]; pos: number[] };
export type View = {
  scene: string;
  match: { file: string; width: number; height: number; fps: number; frames: number; crop_top: number } | null;
  model: { file: string; atlas: string; verts: number; tris: number; panels: number; min: number[]; max: number[]; center: number[] } | null;
  /** Null when the cameras came from a scan, or the file doesn't say. */
  solve: { cameras: number; points: number; median_px: number | null; p90_px: number | null } | null;
  lens: { f: number; width: number; height: number };
  path: Pose[];
  objects: SceneObject[];
};

type Loose = Record<string, unknown>;
const isObject = (value: unknown): value is Loose => typeof value === 'object' && value !== null && !Array.isArray(value);
const num = (value: unknown): number | null => (typeof value === 'number' && Number.isFinite(value) ? value : null);
const text = (value: unknown, or: string): string => (typeof value === 'string' && value ? value : or);

/**
 * Both files are written by scripts and by an agent, while the pages read them. So whatever is in them becomes the
 * shape the pages count on, or nothing: a missing number leaves out one line, and never takes a page down.
 */
export function asSummary(raw: unknown, name: string): Summary | undefined {
  if (!isObject(raw)) return undefined;
  const scale = isObject(raw.scale) ? raw.scale : {};
  const files = isObject(raw.files) ? raw.files : {};
  const counts = isObject(raw.counts) ? raw.counts : {};
  const at = `out/${name}`;
  return {
    scene: name,
    ...(typeof raw.title === 'string' && raw.title ? { title: raw.title } : {}),
    ...(raw.sample === true ? { sample: true } : {}),
    video: text(raw.video, ''),
    scale: { method: text(scale.method, ''), value: text(scale.value, 'an unmeasured size'), guess: scale.guess !== false },
    sizes: (Array.isArray(raw.sizes) ? raw.sizes : []).filter(isObject).flatMap((size) => {
      const metres = num(size.metres);
      return metres === null ? [] : [{ name: text(size.name, 'Size'), metres, error_cm: num(size.error_cm), basis: text(size.basis, 'estimated') }];
    }),
    counts: { measured: num(counts.measured) ?? 0, estimated: num(counts.estimated) ?? 0, guessed: num(counts.guessed) ?? 0 },
    files: {
      blend: text(files.blend, `${at}/${name}.blend`),
      overview: text(files.overview, `${at}/overview.jpg`),
      comparison: text(files.comparison, `${at}/compare.jpg`),
      evidence: text(files.evidence, `${at}/${name}-evidence.md`),
    },
  };
}

export function asView(raw: unknown): View | undefined {
  if (!isObject(raw)) return undefined;
  const solve = isObject(raw.solve) ? raw.solve : null;
  const lens = isObject(raw.lens) && num(raw.lens.f) !== null && num(raw.lens.height) !== null ? (raw.lens as View['lens']) : null;
  const match = isObject(raw.match) && typeof raw.match.file === 'string' && num(raw.match.width) !== null && num(raw.match.height) !== null ? (raw.match as NonNullable<View['match']>) : null;
  const model = isObject(raw.model) && typeof raw.model.file === 'string' && Array.isArray(raw.model.center) ? (raw.model as NonNullable<View['model']>) : null;
  const path = Array.isArray(raw.path) ? (raw.path as Pose[]) : [];
  return {
    scene: text(raw.scene, ''),
    match,
    // The 3D view starts from the phone's own cameras: without them there is nothing to stand on.
    model: lens && path.length > 0 ? model : null,
    solve: solve && num(solve.cameras) !== null ? { cameras: num(solve.cameras)!, points: num(solve.points) ?? 0, median_px: num(solve.median_px), p90_px: num(solve.p90_px) } : null,
    lens: lens ?? { f: 1, width: 1, height: 1 },
    path,
    objects: (Array.isArray(raw.objects) ? raw.objects : []).filter((item) => isObject(item) && [item.min, item.max, item.size].every(Array.isArray)) as SceneObject[],
  };
}

const nameOf = (path: string) => path.split('/')[1] ?? path;

/** "night-room" as people read it: "Night room". */
export const pretty = (name: string) => {
  const words = name.replace(/[-_]+/g, ' ').trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
};

/** Every rebuilt scene, newest first: the folders under out/ with a summary.json. */
export function useScenes() {
  const summaries = useFiles('out/*/summary.json');
  const views = useFiles('out/*/view/view.json');
  const withView = new Set((views.data ?? []).map((file) => nameOf(file.path)));
  const scenes = [...(summaries.data ?? [])]
    .sort((a, b) => Number(new Date(b.modifiedAt)) - Number(new Date(a.modifiedAt)))
    .map((file) => ({ name: nameOf(file.path), path: file.path, modifiedAt: file.modifiedAt, hasView: withView.has(nameOf(file.path)) }));
  return { scenes, loading: summaries.loading && !summaries.data, error: summaries.error };
}

export function useScene(name: string) {
  const summaryFile = useJsonFile(`out/${name}/summary.json`);
  // Asked for only once it's there: a rebuild in progress has no viewer yet.
  const made = (useFiles(`out/${name}/view/view.json`).data?.length ?? 0) > 0;
  const viewFile = useJsonFile(made ? `out/${name}/view/view.json` : null);
  const summary = { ...summaryFile, data: useMemo(() => asSummary(summaryFile.data, name), [summaryFile.data, name]) };
  const view = { ...viewFile, data: useMemo(() => asView(viewFile.data), [viewFile.data]) };
  const row = (useCollection('scenes', { limit: 200 }).data ?? []).find((item) => item.fields.name === name);
  // The summary names its overview picture before the viewer step has made it.
  const pictured = (useFiles(summary.data?.files.overview ?? `out/${name}/overview.jpg`).data?.length ?? 0) > 0;
  return { summary, view, status: row ? String(row.fields.status ?? '') : '', pictured };
}

export const SCENE_WORK = new Set(['rebuild-scene', 'refine-scene', 'fix-scene', 'scan-to-scene', 'default']);
export const isSceneRun = (run: RunInfo) => (run.kind === 'suite' && SCENE_WORK.has(run.workflow ?? 'default')) || run.action?.name === 'sample-scene';
export const isGoing = (run: RunInfo) => run.status === 'running' || run.status === 'waiting';

/** The runs that are making or changing a scene right now. */
export function useSceneRuns() {
  return (useActiveRuns().data ?? []).filter((run) => isSceneRun(run) && isGoing(run));
}

/** "Camera within 0.4 px", or nothing when the solve doesn't say. */
export const fit = (view: View | undefined): string | null => (typeof view?.solve?.median_px === 'number' ? `${view.solve.median_px.toFixed(1)} px` : null);

export type Units = 'metric' | 'imperial';
export const useUnits = (): Units => (String(useParameters().data?.values.units ?? '').toLowerCase() === 'imperial' ? 'imperial' : 'metric');

/** A length as people say it: 59.4 cm, 1.06 m, 23.4 in, 3 ft 6 in. */
export function length(metres: number, units: Units): string {
  if (!Number.isFinite(metres)) return '–';
  if (units === 'imperial') {
    const inches = metres / 0.0254;
    if (inches < 36) return `${inches.toFixed(1)} in`;
    const feet = Math.floor(inches / 12);
    const rest = Math.round(inches - feet * 12);
    return rest === 12 ? `${feet + 1} ft` : rest === 0 ? `${feet} ft` : `${feet} ft ${rest} in`;
  }
  if (metres < 0.1) return `${(metres * 1000).toFixed(metres < 0.03 ? 1 : 0).replace(/\.0$/, '')} mm`;
  if (metres < 1) return `${(metres * 100).toFixed(1)} cm`;
  return `${metres.toFixed(2)} m`;
}

export function margin(errorCm: number | null | undefined, units: Units): string {
  if (typeof errorCm !== 'number') return '';
  if (units === 'imperial') return `± ${(errorCm / 2.54).toFixed(1)} in`;
  return errorCm < 1 ? `± ${(errorCm * 10).toFixed(errorCm < 0.1 ? 1 : 0)} mm` : `± ${errorCm.toFixed(1)} cm`;
}
