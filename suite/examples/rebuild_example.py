"""Rebuild an example scene from its solution alone. This is what a scene script for a real video looks like.

    blender -b -P examples/rebuild_example.py -- night-room work/night-room/solution.json work/night-room/scene.blend [look.json]
"""
import math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'skills', 'blender-anything', 'scripts', 'blender'))
from kit import *

which, sol, blend, *look = sys.argv[sys.argv.index('--') + 1:]; sol, look = load_json(sol), load_json(look[0] if look else ''); reset()
if which == 'night-room':
    g = sol['grids'][0]; shell(sol, {'north': mat('Ochre paint', srgb(196, 150, 96), .65), 'west': mat('Cream paint', srgb(226, 216, 186), .65), 'south': mat('Cream paint', srgb(226, 216, 186), .65), 'east': mat('Cream paint', srgb(226, 216, 186), .65)}, tiles('Tiles', g['pitch'], g['origin'], g['angle'], (176, 168, 150), (84, 74, 62), gap=.006))
    collection('Furniture')
    for n, c, r in (('desk', (112, 74, 48), .45), ('bed', (24, 84, 88), .8), ('crate', (150, 60, 48), .6), ('cabinet', (58, 44, 40), .55)): box_from(sol, n, mat(n, srgb(*c), r))
    collection('Lights'); w = Surface(sol, 'north'); x0 = w.uv((-3.9, 0, 0))[0]
    evidence(tube('LED strip', [w.at(x0 + s * d, z, .02) for s in [1 if w.uv((-2, 0, 0))[0] > x0 else -1] for d, z in ((0, 1.9), (.5, 1.45), (1.0, 1.35), (1.5, 1.5), (1.9, 1.95))], .005, strip_light('LED', (1, .95, .86, 1), 320, w.n)), 'estimated', 'traced on the wall in one view')
else:
    collection('Ground and buildings'); G, s, d, r = (Surface(sol, n) for n in ('ground', 'shop', 'side', 'roof')); brick = mat('Brick', srgb(160, 92, 70), .85, var=.1, var_scale=5)
    evidence(G.panel('Paving', -6, 14, -8, 9, mat('Paving', srgb(168, 160, 146), .8, var=.12, var_scale=2), -.001), 'measured', 'ground plane'); g = sol['grids'][0]; j = mat('Joint', srgb(86, 80, 72))
    for k in range(-3, 14): evidence(box('joint', G.at(g['origin'][0] + k * g['pitch'][0], 1.5, .001), (.012, 9, .002), j, g['angle'], bevel=0), 'measured', 'paving joints')
    for k in range(-6, 12): evidence(box('joint', G.at(4, g['origin'][1] + k * g['pitch'][1], .001), (14, .012, .002), j, g['angle'], bevel=0), 'measured', 'paving joints')
    for q, n, ends, top, m in ((s, 'Shop front', ((0, 6, 0), (7.5, 6, 0)), 3.6, brick), (d, 'Side wall', ((7.5, 6, 0), (10.5, .8, 0)), 4.6, mat('Render', srgb(214, 206, 186), .8))): u = sorted(q.uv(e)[0] for e in ends); evidence(q.panel(n, *u, 0, top, m), 'measured', 'solved plane; edges read from frames')
    c = [r.uv(p) for p in ((-.3, 5.7, 3.45), (7.8, 8.7, 5.55))]; evidence(r.panel('Roof', *sorted((c[0][0], c[1][0])), *sorted((c[0][1], c[1][1])), mat('Slate', srgb(92, 94, 104), .6)), 'measured', 'solved plane; edges read from frames'); collection('Objects')
    for n, c, k in (('door', (40, 78, 72), .5), ('planter', (186, 184, 176), .9), ('bench', (172, 124, 76), .6), ('kiosk', (196, 150, 52), .6)): box_from(sol, n, mat(n, srgb(*c), k))
    evidence(daylight(38, -62, 4.2), 'measured', 'direction from a shadow')
add_cameras(sol, look); add_haze(look); write_evidence(os.path.splitext(os.path.abspath(blend))[0] + '-evidence.md'); save(blend)
