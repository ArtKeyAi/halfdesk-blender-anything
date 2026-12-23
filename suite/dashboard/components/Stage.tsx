import { Tooltip, TooltipContent, TooltipTrigger } from '@halfdesk/dashboard';
import type { CSSProperties, ReactNode } from 'react';

/** The dark stage both views sit on, in either theme: pictures read best on it. */
export const STAGE: CSSProperties = { background: '#141414', color: '#ededed', borderRadius: 8 };

export function Chip({ children, style }: { children: ReactNode; style?: CSSProperties }) {
  return (
    <span className="pointer-events-none absolute rounded-xs text-caption font-medium" style={{ background: 'rgb(15 15 15 / .78)', color: '#fff', padding: '3px 8px', transition: 'opacity 180ms', ...style }}>
      {children}
    </span>
  );
}

const line = { width: 16, height: 16, viewBox: '0 0 16 16', fill: 'none', stroke: 'currentColor', strokeWidth: 1.5, strokeLinecap: 'round', strokeLinejoin: 'round' } as const;
export const PauseIcon = () => (
  <svg {...line}>
    <path d="M5.5 3.5v9M10.5 3.5v9" />
  </svg>
);
export const RulerIcon = () => (
  <svg {...line}>
    <path d="M1.8 10.6 10.6 1.8l3.6 3.6-8.8 8.8zM4.6 7.8l1.5 1.5M6.8 5.6l2 2M9 3.4l1.5 1.5" />
  </svg>
);
export const CubeIcon = () => (
  <svg {...line}>
    <path d="M8 1.8 13.6 5v6L8 14.2 2.4 11V5zM2.4 5 8 8.2 13.6 5M8 8.2v6" />
  </svg>
);
export const PathIcon = () => (
  <svg {...line}>
    <path d="M2 12.5c3 0 2.5-7 5.5-7S9 11 11 11" />
    <path d="M11 9.2v3.6l3-1.8z" />
  </svg>
);
export const ShieldIcon = () => (
  <svg {...line}>
    <circle cx="5" cy="5.5" r="2.7" />
    <circle cx="11" cy="5.5" r="2.7" />
    <circle cx="8" cy="10.7" r="2.7" />
  </svg>
);
export const CompareIcon = () => (
  <svg {...line}>
    <rect x="2" y="3" width="12" height="10" rx="1.5" />
    <path d="M8 1.5v13M8 10l5.5-5" />
  </svg>
);

/** A button on the stage's bar: white when it's on. */
export function Tool({ on, label, hint, onClick, children }: { on?: boolean; label: string; hint: string; onClick: () => void; children?: ReactNode }) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <button
          type="button"
          aria-pressed={on}
          onClick={onClick}
          className="inline-flex shrink-0 items-center gap-2 rounded-sm text-label"
          style={{ height: 32, padding: '0 10px', background: on ? '#fff' : 'transparent', color: on ? '#171717' : '#ededed', transition: 'background-color 120ms, color 120ms' }}
        >
          {children}
          {label}
        </button>
      </TooltipTrigger>
      <TooltipContent>{hint}</TooltipContent>
    </Tooltip>
  );
}
