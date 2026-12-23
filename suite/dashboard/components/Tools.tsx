import { runAction } from '@halfdesk/dashboard';
import { useCallback, useEffect, useState } from 'react';

export type ToolState = { engine: 'local' | 'colab'; blender: string | null; blender_too_old: boolean; ffmpeg: string | null; python: string; packages: boolean; gpu: string | null; colab: { installed: boolean; signed_in: boolean | null; running: boolean | null } };

export function useTools() {
  const [state, setState] = useState<ToolState | null>(null);
  const [error, setError] = useState<string | null>(null);
  const check = useCallback(() => {
    setError(null);
    runAction('check-tools', {})
      .then((result) => {
        if (result.kind !== 'quick' || !result.ok) throw new Error(result.kind === 'quick' ? (result.error ?? 'The check didn’t finish.') : 'The check didn’t finish.');
        setState(result.output as ToolState);
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : String(e)));
  }, []);
  useEffect(check, [check]);
  return { state, error, check };
}
