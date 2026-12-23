import type { ReactNode } from 'react';

/** One card of a radio group: what it is, one line on it, and anything live under that. */
export function Choice({ on, disabled = false, title, text, onPick, children }: { on: boolean; disabled?: boolean; title: string; text: string; onPick: () => void; children?: ReactNode }) {
  return (
    <div className="flex flex-col rounded-md" style={{ border: `1px solid ${on ? 'var(--fg)' : 'var(--border)'}`, boxShadow: on ? 'inset 0 0 0 1px var(--fg)' : undefined }}>
      <button type="button" role="radio" aria-checked={on} aria-label={title} disabled={disabled} onClick={() => !on && onPick()} className="flex w-full items-start gap-3 rounded-md p-4 text-left">
        <span aria-hidden className="mt-0.5 flex shrink-0 items-center justify-center rounded-full" style={{ width: 16, height: 16, border: `1.5px solid ${on ? 'var(--fg)' : 'var(--border-strong)'}` }}>
          {on && <span className="rounded-full" style={{ width: 8, height: 8, background: 'var(--fg)' }} />}
        </span>
        <span className="min-w-0">
          <span className="block text-body font-medium">{title}</span>
          <span className="mt-1 block text-body text-pretty text-fg-secondary">{text}</span>
        </span>
      </button>
      {children && (
        <div className="mt-auto flex flex-col gap-2 px-4 pb-4 text-caption text-fg-secondary" style={{ paddingLeft: 44 }}>
          {children}
        </div>
      )}
    </div>
  );
}
