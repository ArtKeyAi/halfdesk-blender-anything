import { Segmented } from '@halfdesk/dashboard';

export type QualityChoice = 'Faster' | 'Higher quality';

/** Asked wherever a run starts. Faster is the default; the line under it says what the choice means there. */
export function Quality({ value, onChange, hints }: { value: QualityChoice; onChange: (value: QualityChoice) => void; hints: Record<QualityChoice, string> }) {
  return (
    <div className="flex flex-col gap-2">
      <span className="text-label">Speed or quality</span>
      <div className="flex">
        <Segmented<QualityChoice> aria-label="Speed or quality" value={value} onValueChange={onChange} options={[{ value: 'Faster', label: 'Faster' }, { value: 'Higher quality', label: 'Higher quality' }]} />
      </div>
      <span className="text-caption text-pretty text-fg-secondary">{hints[value]}</span>
    </div>
  );
}
