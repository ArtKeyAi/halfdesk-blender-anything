#!/usr/bin/env python3
"""Build one of the repository's sample scenes, start to finish, with no AI: the marks come with the sample.

    python tools/sample_scene.py night-room|courtyard

frames -> solve -> build -> light -> compare, then the viewer. The scene lands in out/<sample>/ and in Scenes. It runs
on this device or on Google Colab, whichever Settings says; a Colab runtime is shut down at the end.
"""

from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
sys.dont_write_bytecode = True
from blender_run import engine, run_steps, stop_runtime  # noqa: E402

SKILL = 'skills/blender-anything/scripts'
SAMPLES = {
    'night-room': {'title': 'Night room (sample)', 'scale': '0.45 m floor tiles', 'method': 'floor tiles of known size, solved as a grid', 'sheet': ['2', '9', '17', '22']},
    'courtyard': {'title': 'Courtyard (sample)', 'scale': '0.80 x 0.50 m paving slabs', 'method': 'paving slabs of known size, solved as a grid', 'sheet': ['1', '9', '14', '21']},
}


def sizes(sol: dict) -> list[dict]:
    """Every solved box of the sample, by its marked corners (0-3 round the bottom, 4-7 above them). Of the four edges
    that show one size, the best solved one; a size the clip can't pin down (over a tenth off) is left out."""
    P, E, out = sol['points'], sol['stderr'], []
    edges = {'width': ((0, 1), (3, 2), (4, 5), (7, 6)), 'depth': ((1, 2), (0, 3), (5, 6), (4, 7)), 'height': ((0, 4), (1, 5), (2, 6), (3, 7))}
    for name in sorted({k.split('.')[0] for k in P if '.' in k}):
        for word, pairs in edges.items():
            found = []
            for i, j in pairs:
                a, b = f'{name}.{i}', f'{name}.{j}'
                if a in P and b in P and a in E and b in E:
                    found.append((math.hypot(*E[a], *E[b]), math.dist(P[a], P[b])))
            if found and min(found)[0] < .1 * min(found)[1]:
                error, metres = min(found)
                out.append({'name': f'{name} {word}', 'metres': round(metres, 3), 'error_cm': round(error * 100, 1), 'basis': 'measured'})
    return out


def main() -> None:
    name = (sys.argv[1] if len(sys.argv) > 1 else 'night-room').strip()
    if name not in SAMPLES:
        sys.exit(f'No sample called {name}. There are: {", ".join(SAMPLES)}.')
    spec, began = SAMPLES[name], time.time()
    work, out = Path('work/samples') / name, Path('out') / name
    (ROOT / work).mkdir(parents=True, exist_ok=True)
    (ROOT / out).mkdir(parents=True, exist_ok=True)
    w, o = work.as_posix(), out.as_posix()
    py, build = '.venv/bin/python', ['blender', '-b', '-P', 'examples/rebuild_example.py', '--', name, f'{w}/solution.json', f'{o}/{name}.blend']
    say = lambda text: print(f'{text} ({time.time() - began:.0f} s)', flush=True)
    views = lambda folder, *more: ['blender', '-b', f'{o}/{name}.blend', '-P', f'{SKILL}/blender/render_views.py', '--', f'{w}/{folder}', *more, '--samples', '48']
    stages = [
        ('Pulling frames from the sample clip', [[py, f'{SKILL}/frames.py', 'extract', f'examples/{name}/clip.mp4', f'{w}/frames', '--fps', '4']]),
        ('Solving where the camera was', [[py, f'{SKILL}/solve_scene.py', f'examples/{name}/scene.json', f'{w}/solution.json']]),
        ('Building the scene in Blender', [build]),
        ('Matching the light and the exposure', [views('raw', '--scale', '0.25', '--raw'), [py, f'{SKILL}/fit_look.py', f'{w}/raw', f'{w}/frames', f'{w}/look.json'], [*build, f'{w}/look.json']]),
        ('Holding it against the film', [views('renders', '--scale', '0.5', '--frames', ','.join(spec['sheet'])), [py, f'{SKILL}/compare.py', 'sheet', f'{w}/renders', f'{w}/frames', f'{o}/compare.jpg', *spec['sheet']]]),
    ]
    if engine() == 'colab':
        stages = [('Building the sample on Google Colab', [step for _, steps in stages for step in steps])]
    for title, steps in stages:
        say(title)
        code = run_steps(steps, f'{w}/steps.sh', [f'{w}/raw'], [w, o])
        if code:
            sys.exit(code)
    sol = json.loads((ROOT / work / 'solution.json').read_text(encoding='utf-8'))
    (ROOT / out / 'solution.json').write_text(json.dumps(sol), encoding='utf-8')
    evidence = (ROOT / out / f'{name}-evidence.md').read_text(encoding='utf-8')
    summary = {
        'scene': name, 'title': spec['title'], 'sample': True, 'video': f'examples/{name}/clip.mp4',
        'scale': {'method': spec['method'], 'value': spec['scale'], 'guess': False},
        'sizes': sizes(sol),
        'counts': {k: evidence.count(f'| {k} |') for k in ('measured', 'estimated', 'guessed')},
        'files': {'blend': f'{o}/{name}.blend', 'overview': f'{o}/view/overview.jpg', 'comparison': f'{o}/compare.jpg', 'evidence': f'{o}/{name}-evidence.md'},
    }
    (ROOT / out / 'summary.json').write_text(json.dumps(summary, indent=1), encoding='utf-8')
    say('Making the viewer')
    res = subprocess.run([sys.executable, 'tools/make_view.py', name, '--fps', '4', '--bake-samples', '48'], cwd=ROOT)
    if res.returncode:
        sys.exit(res.returncode)
    records = os.environ.get('HALFDESK_RECORDS_OUT')
    if records:
        row = {'name': name, 'video': summary['video'], 'known_size': spec['scale'], 'blend': summary['files']['blend'], 'status': 'matched', 'notes': 'A sample clip from the repository, rebuilt without AI.'}
        with open(records, 'a', encoding='utf-8') as f:
            f.write(json.dumps({'collection': 'scenes', 'op': 'upsert', 'id': name, 'fields': row}) + '\n')
    say('Ready in Scenes')
    print(f"RESULT: {spec['title']} is ready: {len(sol['cameras'])} cameras solved, {sol['median_px']:.1f} px off at the median.")


if __name__ == '__main__':
    try:
        main()  # make_view.py shuts a Colab runtime down at its end
    except BaseException:
        stop_runtime()
        raise
