#!/usr/bin/env python3
"""Make what the Scene page shows, from a finished scene: the footage beside the render, and the 3D view.

    python tools/make_view.py <scene> [--crop-top 0.38] [--video inbox/clip.mp4] [--quality Draft|Standard|High] [--skip match|model]

Reads out/<scene>/<scene>.blend, summary.json (its scale and sizes) and solution.json (or work/<scene>/solution.json). Fills in
the rest of summary.json, makes out/<scene>/overview.jpg and compare.jpg, and writes out/<scene>/view/:
  match.mp4    the footage (left) and the render from the same camera (right), frame for frame
  model.bin    the scene as one light mesh, and atlas.webp, its light baked into one picture
  view.json    the cameras, the objects with their evidence, and how well the solve fits

The solver places a few frames a second. Between those, the camera is followed frame by frame: corners in a solved
frame get their 3D place from the .blend, are tracked through the footage, and give each frame its own camera.
Runs through tools/blender_run.py: on this device, or in one trip to Google Colab when Settings says so. A Colab runtime
is shut down at the end (--keep-runtime leaves it on for the next step of a run).
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
sys.dont_write_bytecode = True
from blender_run import engine, preference, run_steps, stop_runtime  # noqa: E402

# Render samples, bake samples. The light in the 3D view is smoothed afterwards, so it needs few.
QUALITY = {'draft': (10, 12), 'standard': (24, 24), 'high': (64, 96)}


def free_memory() -> float:
    """Gigabytes free on this device, or plenty when it can't be told."""
    try:
        if os.name == 'nt':
            class Status(ctypes.Structure):
                _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [(name, ctypes.c_ulonglong) for name in ('total', 'free', 'page', 'free_page', 'virtual', 'free_virtual', 'extra')]
            status = Status(length=ctypes.sizeof(Status))
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
            return min(status.free, status.free_page) / 1e9
        return next(int(line.split()[1]) for line in open('/proc/meminfo') if line.startswith('MemAvailable')) / 1e6
    except (OSError, StopIteration, AttributeError):
        return 64.0


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('scene')
    p.add_argument('--crop-top', type=float, default=None, help='share of the picture to leave out at the top, such as 0.38')
    p.add_argument('--fps', type=float, default=15, help='pictures a second, about: rounded to a multiple of the solved rate')
    p.add_argument('--quality', default='', help='by default the one chosen in Settings')
    p.add_argument('--samples', type=int, default=0)
    p.add_argument('--atlas', type=int, default=0, help='size of the light picture: 4096, or 2048 when memory is short')
    p.add_argument('--bake-samples', type=int, default=0)
    p.add_argument('--video', default='', help='the footage, when summary.json does not name it')
    p.add_argument('--keep-runtime', action='store_true')
    p.add_argument('--skip', choices=['match', 'model'], default='')
    a = p.parse_args()
    scene = a.scene.strip().replace('\\', '/').split('/')[-1]
    os.environ['BLENDER_ANYTHING_SCENE'] = scene  # Colab is sent this scene, not every one in the folder
    folder = ROOT / 'out' / scene
    blend = folder / f'{scene}.blend'
    if not blend.exists():
        sys.exit(f'No scene at out/{scene}/{scene}.blend. Rebuild scene makes one.')
    solved = ROOT / 'work' / scene / 'solution.json'
    if solved.exists():
        (folder / 'solution.json').write_bytes(solved.read_bytes())
    if not (folder / 'solution.json').exists():
        sys.exit(f'out/{scene}/solution.json is missing: copy the solve there (work/solution.json).')
    render, bake = QUALITY.get((a.quality or preference('render_quality') or 'standard').lower(), QUALITY['standard'])
    quick = ROOT / 'work' / scene / 'quick.json'
    video = a.video or (json.loads(quick.read_text(encoding='utf-8')).get('video', '') if quick.exists() else '')
    view = folder / 'view'
    view.mkdir(exist_ok=True)
    work = ROOT / 'work' / 'view' / scene
    work.mkdir(parents=True, exist_ok=True)
    old = json.loads((view / 'view.json').read_text(encoding='utf-8')) if (view / 'view.json').exists() else {}
    crop = a.crop_top if a.crop_top is not None else (old.get('match') or {}).get('crop_top', 0.0)
    began = time.time()
    rel = lambda path: path.relative_to(ROOT).as_posix()
    colab = engine() == 'colab'
    free = 64.0 if colab else free_memory()
    atlas = a.atlas or (4096 if free > 6 else 3072 if free > 4.5 else 2048)
    # A whole number of pictures for each solved frame, so a solved frame is one of them. At 15 to a solve of 4 most would
    # fall between two, and the render would swing against the footage by up to half a picture's movement.
    solved_at = float(json.loads((folder / 'solution.json').read_text(encoding='utf-8')).get('extract_fps') or 4)
    fps = solved_at * max(1, round(a.fps / solved_at))
    options = {'scene': scene, 'blend': rel(blend), 'folder': rel(folder), 'view': rel(view), 'work': rel(work), 'crop_top': crop,
               'fps': fps, 'samples': a.samples or render, 'atlas': atlas, 'bake_samples': a.bake_samples or bake, 'skip': a.skip, 'video': video}
    (work / 'options.json').write_text(json.dumps(options, indent=1), encoding='utf-8')
    opt = rel(work / 'options.json')
    py, bl = '.venv/bin/python', ['blender', '-b', rel(blend), '--python-exit-code', '1', '-P', 'tools/view/scene.py', '--']
    # Rendering and baking are two launches: render data kept from the first would leave the baked light black.
    stages = [
        ('Following the camera through the footage', [[py, 'tools/view/track.py', 'corners', opt], [*bl, 'raycast', opt], [py, 'tools/view/track.py', 'follow', opt]]),
        ('Rendering along the camera path', [] if a.skip == 'match' else [[*bl, 'render', opt]]),
        ('Baking the 3D view', [] if a.skip == 'model' else [[*bl, 'bake', opt]]),
        ('Putting the footage and the render together', [[py, 'tools/view/track.py', 'pack', opt]]),
    ]
    if colab:
        stages = [('Rendering the comparison and the 3D view on Google Colab', [step for _, steps in stages for step in steps])]
    scratch = [f'{rel(work)}/{name}' for name in ('frames', 'renders', 'pair', 'atlas.npy', 'tint.npy')]
    try:
        for title, steps in stages:
            if steps:
                print(title, flush=True)
                run = lambda: run_steps(steps, rel(work / 'steps.sh'), scratch, [rel(work), rel(view), rel(folder)])
                code = run()
                if code and not colab and steps[0][-2] in ('bake', 'pack') and options['atlas'] > 2048:
                    print('Not enough memory for the full light picture: making it at half the size', flush=True)
                    options['atlas'] = 2048
                    (work / 'options.json').write_text(json.dumps(options, indent=1), encoding='utf-8')
                    code = (run_steps([[*bl, 'bake', opt]], rel(work / 'steps.sh'), [], [rel(work)]) if steps[0][-2] == 'pack' else 0) or run()
                if code:
                    sys.exit(code)
    finally:
        if not a.keep_runtime:
            stop_runtime()
    print(f'View of {scene} is ready in out/{scene}/view ({time.time() - began:.0f} s).')


if __name__ == '__main__':
    main()
