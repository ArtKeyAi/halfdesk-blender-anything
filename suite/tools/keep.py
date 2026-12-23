#!/usr/bin/env python3
"""A copy of a scene from before its last change, and the way back to it.

    python tools/keep.py keep <scene>    before changing a scene: copies it to work/keep/<scene>/
    python tools/keep.py back <scene>    swaps the scene with that copy; the same command again swaps them back

The app's own undo leaves out .blend files, videos and work/, so it can't bring a scene back whole. This does.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKING = ('build_scene.py', 'look.json', 'marks.json', 'solution.json', 'surfaces.json')  # in work/<scene>/: what the next change starts from


def parts(scene: str) -> list[Path]:
    """The scene's files, from the suite folder: everything in out/<scene>/, and the few in work/<scene>/ that make it."""
    out = [p.relative_to(ROOT) for p in (ROOT / 'out' / scene).rglob('*') if p.is_file() and not p.name.endswith(('.part', '.blend1'))]
    return out + [Path('work') / scene / name for name in WORKING if (ROOT / 'work' / scene / name).is_file()]


def copy(files: list[Path], source: Path, target: Path) -> None:
    for f in files:
        (target / f).parent.mkdir(parents=True, exist_ok=True)
        part = (target / f).with_name(f.name + '.part')
        shutil.copy2(source / f, part)
        os.replace(part, target / f)


def main() -> None:
    if len(sys.argv) != 3 or sys.argv[1] not in ('keep', 'back'):
        sys.exit(__doc__)
    what, scene = sys.argv[1], sys.argv[2].strip()
    if not scene or Path(scene).name != scene or not (ROOT / 'out' / scene).is_dir():
        sys.exit(f'No scene called "{scene}" in out/.')
    kept = ROOT / 'work' / 'keep' / scene
    note = kept / 'kept.json'
    now = parts(scene)
    if what == 'keep':
        copy(now, ROOT, kept)
        note.write_text(json.dumps({'scene': scene, 'at': int(time.time() * 1000), 'files': [f.as_posix() for f in now], 'back': False}, indent=1), encoding='utf-8')
        print(f'Kept {len(now)} files of {scene} in work/keep/{scene}.')
        return
    if not note.exists():
        sys.exit(f'There is no earlier copy of {scene}.')
    old = json.loads(note.read_text(encoding='utf-8'))
    before = [Path(f) for f in old['files']]
    swap = ROOT / 'work' / 'keep' / f'{scene}.swap'
    copy(now, ROOT, swap)        # today's version, out of the way first
    copy(before, kept, ROOT)     # the earlier one back in place
    copy(now, swap, kept)        # and today's where the earlier one was
    note.write_text(json.dumps({**old, 'files': [f.as_posix() for f in now], 'back': not old.get('back')}, indent=1), encoding='utf-8')
    # The pages list scenes by when their summary changed.
    (ROOT / 'out' / scene / 'summary.json').touch()
    print(f"RESULT: {scene} is {'as it was before its last change' if not old.get('back') else 'back to its latest version'}.")


if __name__ == '__main__':
    main()
