import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@halfdesk/dashboard';
import { pretty } from '../lib/scenes';

/** A page's title that is also the choice of scene. With one scene, just its name. */
export function ScenePicker({ name, names, title, onChoose }: { name: string; names: string[]; title?: string; onChoose: (name: string) => void }) {
  if (names.length < 2) return <>{title ?? pretty(name)}</>;
  return (
    <Select value={name} onValueChange={onChoose}>
      <SelectTrigger aria-label="Scene" className="text-title font-semibold" style={{ border: 'none', padding: 0, height: 28, width: 'auto', gap: 8, background: 'none' }}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {names.map((item) => (
          <SelectItem key={item} value={item}>
            {pretty(item)}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
