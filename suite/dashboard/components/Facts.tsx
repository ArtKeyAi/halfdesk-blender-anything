import { cn, Segmented, StatusDot } from '@halfdesk/dashboard';
import { useState } from 'react';
import { length, margin, pretty, type Basis, type Summary, type Units, type View } from '../lib/scenes';

const TONE: Record<string, 'running' | 'waiting' | 'idle'> = { measured: 'running', estimated: 'waiting', guessed: 'idle' };
const WORD: Record<string, string> = { measured: 'Measured', estimated: 'Estimated', guessed: 'Guessed' };
const ORDER: Record<string, number> = { measured: 0, estimated: 1, guessed: 2, untagged: 3 };

/** Beside the view: the sizes that matter with their margins, and every object with how it's known. */
export function Facts({ summary, view, units, picked, onPick, height }: { summary: Summary; view: View | undefined; units: Units; picked: number; onPick: (object: number) => void; height: number }) {
  const [tab, setTab] = useState<'sizes' | 'objects'>('sizes');
  const objects = (view?.objects ?? []).map((object, index) => ({ object, index })).sort((a, b) => ORDER[a.object.status]! - ORDER[b.object.status]! || a.object.name.localeCompare(b.object.name));
  return (
    <aside className="flex min-w-0 flex-col rounded-md border border-border" style={{ height }}>
      <div className="shrink-0 border-b border-border p-3">
        <Segmented<'sizes' | 'objects'>
          aria-label="What to list"
          value={tab}
          onValueChange={setTab}
          options={[{ value: 'sizes', label: 'Sizes' }, { value: 'objects', label: `Objects ${view ? view.objects.length : ''}`.trim() }]}
        />
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto">
        {tab === 'sizes' ? (
          <ul className="divide-y divide-border">
            {[...summary.sizes].sort((a, b) => (ORDER[a.basis] ?? 3) - (ORDER[b.basis] ?? 3)).map((item) => (
              <li key={item.name} className="flex items-start justify-between gap-3 px-4 py-2">
                <span className="min-w-0 text-body text-pretty">{pretty(item.name)}</span>
                <span className="shrink-0 text-right">
                  <span className="block text-body font-medium tabular-nums">{length(item.metres, units)}</span>
                  <span className="inline-flex items-center gap-1.5 text-caption tabular-nums text-fg-secondary">
                    <StatusDot tone={TONE[item.basis] ?? 'idle'} /> {margin(item.error_cm, units) || WORD[item.basis] || item.basis}
                  </span>
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <ul className="p-1.5">
            {objects.map(({ object, index }) => (
              <li key={index}>
                <button
                  type="button"
                  aria-pressed={picked === index}
                  title={object.basis}
                  onClick={() => onPick(picked === index ? -1 : index)}
                  className={cn('flex w-full items-center gap-2.5 rounded-sm px-2.5 py-1.5 text-left hover:bg-bg-muted', picked === index && 'bg-bg-emphasis')}
                >
                  <StatusDot tone={TONE[object.status as Basis] ?? 'idle'} />
                  <span className="min-w-0 flex-1 truncate text-body">{object.name}</span>
                  <span className="shrink-0 text-caption tabular-nums text-fg-secondary">{length(Math.max(...object.size), units)}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
      <p className="shrink-0 border-t border-border px-4 py-3 text-caption text-pretty text-fg-secondary">Scale from {summary.scale.value.replace(/\s*\(.*\)$/, '')}{summary.scale.guess ? ', a guess' : ''}.</p>
    </aside>
  );
}
