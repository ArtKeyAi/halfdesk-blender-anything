import { Button, Dialog, DialogContent, DialogDescription, DialogTitle, Field, fileUrl, importDropped, importFiles, Input, LoadingButton, Notice, startRun, Textarea, UploadIcon } from '@halfdesk/dashboard';
import { useState, type DragEvent, type ReactNode } from 'react';
import { Quality, type QualityChoice } from './Quality';

const ACCEPT = ['mp4', 'mov'];
const KNOWN = ['Door 2.04 m', 'A4 sheet 29.7 cm', 'Floor tiles 60 cm', 'Laptop keys 18.8 mm'];
const HINTS: Record<QualityChoice, string> = {
  Faster: 'The place, the main things and the light. Around 15 minutes for a short clip, and Refine takes it further.',
  'Higher quality': 'Small things, every material and a second check on the scale. Around 40 minutes for a short clip.',
};
const say = (e: unknown) => (e instanceof Error ? e.message : String(e));

/** Takes a video by drop or by dialog, then asks the one thing a rebuild needs: something of known size. */
export function NewScene({ children, className, big = false }: { children?: ReactNode; className?: string; big?: boolean }) {
  const [over, setOver] = useState(false);
  const [video, setVideo] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const take = async (bring: () => Promise<Array<{ path: string }>>) => {
    setError(null);
    try {
      const [first] = await bring();
      if (first) setVideo(first.path);
    } catch (e) {
      setError(say(e));
    }
  };
  const drop = (event: DragEvent<HTMLElement>) => {
    event.preventDefault();
    setOver(false);
    const files = event.dataTransfer.files;
    if (![...files].every((file) => /\.(mp4|mov)$/i.test(file.name))) return setError('That isn’t a video. Drop an .mp4 or .mov file.');
    void take(() => importDropped(files, { accept: ACCEPT }));
  };
  return (
    <>
      <div
        className={className}
        onDragOver={(event) => {
          event.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={drop}
      >
        <button
          type="button"
          onClick={() => void take(() => importFiles({ accept: ACCEPT, multiple: false, title: 'Choose a phone video' }))}
          className="flex w-full items-center justify-center gap-4 rounded-md text-left hover:bg-bg-muted transition-colors duration-120"
          style={{ border: `1.5px dashed ${over ? 'var(--fg, #171717)' : 'var(--border-strong, #d4d4d4)'}`, background: over ? 'var(--bg-muted)' : undefined, minHeight: big ? 148 : 84, padding: 20 }}
        >
          <span aria-hidden className="flex size-10 shrink-0 items-center justify-center rounded-full bg-bg-emphasis">
            <UploadIcon />
          </span>
          <span className="min-w-0">
            <span className="block text-title-sm">{over ? 'Let go to add it' : 'Drop a phone video'}</span>
            <span className="block text-body text-fg-secondary">Or click to choose one. 10 to 60 seconds, walking slowly, is plenty.</span>
          </span>
          {children}
        </button>
      </div>
      {error && <Notice tone="failed">{error}</Notice>}
      {video && <RebuildDialog video={video} onClose={() => setVideo(null)} />}
    </>
  );
}

export function RebuildDialog({ video, onClose }: { video: string; onClose: () => void }) {
  const [known, setKnown] = useState('');
  const [notes, setNotes] = useState('');
  const [quality, setQuality] = useState<QualityChoice>('Faster');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const start = async () => {
    setBusy(true);
    setError(null);
    try {
      await startRun({ workflow: 'rebuild-scene', inputs: { video, quality, ...(known ? { known_size: known } : {}), ...(notes ? { request: notes } : {}) } });
      onClose();
    } catch (e) {
      setError(say(e));
      setBusy(false);
    }
  };
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent style={{ width: 'min(720px, calc(100vw - 48px))', maxWidth: 'none', padding: 24 }}>
        <DialogTitle>New scene</DialogTitle>
        <DialogDescription>{video.replace(/^inbox\//, '')}</DialogDescription>
        <div className="flex gap-5 pt-4">
          <video src={fileUrl(video)} muted loop autoPlay playsInline className="shrink-0 rounded-md object-cover" style={{ width: 272, height: 299, background: '#141414', objectPosition: 'center bottom' }} />
          <div className="flex min-w-0 flex-1 flex-col gap-4">
            <Field id="known-size" label="Something of known size in the video" hint="This sets the scale. Without one, the suite looks for a standard size itself.">
              <Input id="known-size" value={known} onChange={(event) => setKnown(event.target.value)} placeholder="The desk is 120 cm wide" autoFocus />
            </Field>
            <div className="flex flex-wrap gap-2">
              {KNOWN.map((item) => (
                <button key={item} type="button" onClick={() => setKnown(item)} className="rounded-full border border-border-strong px-3 py-1 text-label hover:bg-bg-muted" style={known === item ? { background: 'var(--inverse-bg, #171717)', color: 'var(--inverse-fg, #fff)' } : undefined}>
                  {item}
                </button>
              ))}
            </div>
            <Field id="notes" label="Anything to know" hint="Optional: what matters most, or a floor plan or scan in this folder.">
              <Textarea id="notes" value={notes} onChange={(event) => setNotes(event.target.value)} rows={3} placeholder="Leave the shelf empty" />
            </Field>
            <Quality value={quality} onChange={setQuality} hints={HINTS} />
            {error && <Notice tone="failed">{error}</Notice>}
            <div className="mt-auto flex justify-end gap-2">
              <Button variant="ghost" onClick={onClose}>
                Not now
              </Button>
              <LoadingButton variant="primary" loading={busy} onClick={() => void start()}>
                Rebuild scene
              </LoadingButton>
            </div>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
