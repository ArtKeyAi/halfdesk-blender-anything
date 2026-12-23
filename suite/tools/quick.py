#!/usr/bin/env python3
"""The three steps of a rebuild that are the same for every scene, one command each, from the suite folder.

    python tools/quick.py prep  <scene> <video> [--fps 4]     frames, key frames with a pixel grid, every corner followed
    python tools/quick.py solve <scene>                       work/<scene>/marks.json -> cameras, surfaces and their pictures
    python tools/quick.py round <scene> [--frames 1,9,17] [--samples 16] [--light]     build, render, hold it against the footage

Everything is in work/<scene>/. `solve` also writes a first build_scene.py there when there is none, with the filmed
surfaces already in place; the scene goes to out/<scene>/<scene>.blend. `--light` fits the phone's exposure first: use it
once the lamps are in. AGENTS.md says what goes in marks.json. Runs through tools/blender_run.py: the
rendering on this device or on Colab, the first two steps on this device whenever it has ffmpeg.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
sys.dont_write_bytecode = True
from blender_run import run_steps  # noqa: E402

SKILL = 'skills/blender-anything/scripts'
PY = '.venv/bin/python'
STARTER = '''"""{scene}: rebuilt from its solve. Run it with: python tools/quick.py round {scene}

The filmed surfaces are in place, each with its own picture from the footage. Add the lamps and the objects.
"""
import json, math, os, sys
sys.path.insert(0, os.path.abspath('{skill}/blender'))
from kit import *

WORK = 'work/{scene}'
sol, look = load_json(f'{{WORK}}/solution.json'), load_json(f'{{WORK}}/look.json')
reset()
bpy.context.scene.cycles.denoising_use_gpu = True
bpy.context.scene.cycles.filter_width = 1.0  # a phone's picture is crisper than Blender's default
P = {{k: V(p) for k, p in sol['points'].items()}}  # every solved point, in metres

# ---- Surfaces. F['desk'].at(u, v, out) is a place on one; F['desk'].uv(P['desk FL']) reads one back.
collection('Surfaces')
F = {{n: Surface(sol, n) for n in sol['surfaces']}}
GROW = {{}}  # metres to add past what was filmed, as (left, right, down, up): GROW['ground'] = (1, 1, 1, 1)
for n, s in json.load(open(f'{{WORK}}/surfaces.json')).items():
    (u0, u1), (v0, v1), (l, r, d, t) = s['u'], s['v'], GROW.get(n, (0, 0, 0, 0))
    w, h = u1 - u0, v1 - v0
    m = mat(f'{{n}} (footage)', tex=os.path.abspath(s['file']), rough=.6)
    p = [F[n].at(u0 - l, v0 - d), F[n].at(u1 + r, v0 - d), F[n].at(u1 + r, v1 + t), F[n].at(u0 - l, v1 + t)]
    evidence(quad(n.capitalize(), p, m, ((-l / w, -d / h), (1 + r / w, -d / h), (1 + r / w, 1 + t / h), (-l / w, 1 + t / h))), 'measured', 'solved plane, picture from the footage')

# ---- Lamps. One soft lamp overhead to begin with: put it where the shadows say, then fit the exposure with --light.
collection('Lamps')
def lamp(name, at, size, watts, color=(1, 1, 1), aim=None):
    d = bpy.data.lights.new(name, 'AREA'); d.size, d.energy, d.color = size, watts, color
    o = link(bpy.data.objects.new(name, d)); o.location = at
    o.rotation_euler = ((V(aim) if aim is not None else V(at) - V((0, 0, 1))) - V(at)).to_track_quat('-Z', 'Y').to_euler()
    return o
c = sum((V(k['pos']) for k in sol['cameras'].values()), V()) / len(sol['cameras'])
evidence(lamp('Ceiling lamp', (c.x, c.y, max(2.6, c.z + 1)), .5, 60), 'guessed', 'above the frame')
for n in bpy.context.scene.world.node_tree.nodes:  # light bounced off what wasn't filmed
    if n.type == 'BACKGROUND': n.inputs[0].default_value, n.inputs[1].default_value = (1, 1, 1, 1), .35

# ---- Objects


# ---- Cameras, evidence, file
add_cameras(sol, look); add_haze(look)
write_evidence('out/{scene}/{scene}-evidence.md'); save('out/{scene}/{scene}.blend')
'''


def here_if_light() -> None:
    """Following corners and solving need no graphics card: with Colab picked they still run here when they can, so a
    runtime starts only for the rendering."""
    if shutil.which('ffmpeg'):
        os.environ['BLENDER_ANYTHING_ENGINE'] = 'local'


def go(title: str, steps: list[list[str]], work: str, folders: list[str], tidy: list[str] | None = None) -> None:
    print(title, flush=True)
    code = run_steps(steps, f'{work}/steps.sh', tidy or [], folders)
    if code:
        sys.exit(code)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('step', choices=['prep', 'solve', 'round'])
    p.add_argument('scene')
    p.add_argument('video', nargs='?', default='')
    p.add_argument('--fps', type=float, default=0, help='frames a second to solve; by default 4, fewer for a long clip')
    p.add_argument('--frames', default='')
    p.add_argument('--samples', type=int, default=16)
    p.add_argument('--light', action='store_true')
    a = p.parse_args()
    os.environ['BLENDER_ANYTHING_SCENE'] = a.scene  # Colab is sent this scene, not every one in the folder
    began, work, out = time.time(), f'work/{a.scene}', f'out/{a.scene}'
    W = ROOT / work
    for folder in (W, ROOT / out):
        folder.mkdir(parents=True, exist_ok=True)
    state = json.loads((W / 'quick.json').read_text(encoding='utf-8')) if (W / 'quick.json').exists() else {}
    state |= {'scene': a.scene, 'work': work}
    save = lambda: (W / 'quick.json').write_text(json.dumps(state, indent=1), encoding='utf-8')
    marks = [PY, 'tools/view/marks.py']
    if a.step == 'prep':
        if not (ROOT / a.video).is_file():
            sys.exit(f'No video at "{a.video}". Give its path from the suite folder, such as inbox/clip.mp4.')
        state |= {'video': a.video, 'fps': a.fps}
        save()
        here_if_light()
        go('Pulling frames and following corners', [[*marks, 'prep', f'{work}/quick.json']], work, [work])
    elif a.step == 'solve':
        if not (W / 'marks.json').exists():
            sys.exit(f'Write {work}/marks.json first (AGENTS.md, Faster).')
        save()
        here_if_light()
        go('Solving the cameras', [[*marks, 'solve', f'{work}/quick.json']], work, [work])
        script = W / 'build_scene.py'
        if not script.exists():
            script.write_text(STARTER.format(scene=a.scene, skill=SKILL), encoding='utf-8', newline='\n')
            print(f'Wrote a first {work}/build_scene.py: add the lamps and objects to it.')
    else:
        sol = json.loads((W / 'solution.json').read_text(encoding='utf-8'))
        every = sorted(int(k) for k in sol['cameras'])
        frames = [int(k) for k in a.frames.split(',') if k.strip()] or [every[round(i * (len(every) - 1) / 5)] for i in range(6)]
        frames = sorted({k for k in frames if k in every})
        state['frames'] = frames
        save()
        for old in (W / 'renders').glob('r_*.png'):
            old.unlink()
        build = ['blender', '-b', '-P', f'{work}/build_scene.py']
        views = ['blender', '-b', f'{out}/{a.scene}.blend', '-P', f'{SKILL}/blender/render_views.py', '--']
        fit = [[*views, f'{work}/raw', '--scale', '0.25', '--samples', '32', '--raw'], [PY, f'{SKILL}/fit_look.py', f'{work}/raw', f'{work}/frames', f'{work}/look.json'], build]
        scale = '1' if max(sol['image_size']) < 1000 else '0.5'
        go('Building and rendering', [build, *(fit if a.light else []), [*views, f'{work}/renders', '--frames', ','.join(map(str, frames)), '--scale', scale, '--samples', str(a.samples)],
                                     [*marks, 'check', f'{work}/quick.json']], work, [work, out], [f'{work}/raw'])
    print(f'{a.step} took {time.time() - began:.0f} s')


if __name__ == '__main__':
    main()
