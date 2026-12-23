"""Film a made-up scene whose every dimension is known, so the whole pipeline can be checked.

    blender -b -P examples/make_example.py -- night-room work/night-room
    blender -b -P examples/make_example.py -- courtyard  work/courtyard

Writes frames/f_001.jpg ..., scene.json (marks with hand-sized error, rough guesses) and truth.json.
Nothing here is copied from a real place.
"""
import json, math, os, random, sys
import bpy
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'skills', 'blender-anything', 'scripts', 'blender'))
from kit import *

which, out = sys.argv[sys.argv.index('--') + 1:][:2]; out = os.path.abspath(out); os.makedirs(out + '/frames', exist_ok=True); rnd = random.Random(7); W, H, F = 540, 960, 640.0
S = reset(48, (W, H)); print('device', use_gpu()); pts, on = {}, {}


def thing(name, c, size, m, rz=0):
    o = box(name, c, size, m, rz, bevel=0); x, y, z = (v / 2 for v in size)
    for i, (a, b, d) in enumerate([(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z), (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)]): pts[f'{name}.{i}'] = o.matrix_world @ V((a, b, d)); on[f'{name}.{i}'] = 'ground' if abs(pts[f'{name}.{i}'].z) < 1e-4 else ''
    return o


def spots(surface, P, name):                                          # small stickers: the light switches and scuffs of a real wall
    for i, (p, n) in enumerate(P): s = V(p); lump(f'spot {name} {i}', s, (.012,) * 3, mat('Spot', srgb(40, 36, 34)), amp=0); pts[f'{name} spot {i}'] = s; on[f'{name} spot {i}'] = surface


if which == 'night-room':
    C = [(0, 0), (-4.6, 0), (-4.6, -3.1), (0, -4.0)]; H_ = 2.75; names = ['north', 'west', 'south', 'east']; pitch, org = .45, (-.17, -.21)
    quad('floor', [(*c, 0) for c in C], tiles('Tiles', pitch, org, 0, (176, 168, 150), (84, 74, 62), gap=.006)); quad('ceiling', [(*c, H_) for c in C][::-1], mat('Ceiling', srgb(226, 222, 212), .8))
    for i, n in enumerate(names):
        a, b = V((*C[i], 0)), V((*C[(i + 1) % 4], 0)); quad(n, [a, b, b + V((0, 0, H_)), a + V((0, 0, H_))], mat('Paint ' + n, srgb(*[(196, 150, 96), (226, 216, 186), (226, 216, 186), (222, 214, 190)][i]), .65)); spots(n, [(a.lerp(b, rnd.uniform(.08, .92)) + V((0, 0, rnd.uniform(.4, 2.5))), 0) for _ in range(34)], n)
        pts[f'corner {i} top'] = a + V((0, 0, H_)); on[f'corner {i} top'] = f'{names[i - 1]}+{n}+ceiling'; pts[f'corner {i} low'] = a; on[f'corner {i} low'] = f'{names[i - 1]}+{n}+floor'
    thing('desk', (-3.3, -.36, .36), (1.4, .6, .72), mat('Walnut', srgb(112, 74, 48), .45)); thing('bed', (-.95, -1.1, .24), (1.7, 1.5, .48), mat('Teal', srgb(24, 84, 88), .8)); thing('crate', (-3.9, -2.2, .25), (.5, .5, .5), mat('Crate', srgb(150, 60, 48), .6), .4); thing('cabinet', (-.5, -3.2, .55), (.6, .45, 1.1), mat('Dark cabinet', srgb(58, 44, 40), .55), -.2)
    tube('strip', [(-3.9, -.02, 1.9), (-3.4, -.02, 1.45), (-2.9, -.02, 1.35), (-2.4, -.02, 1.5), (-2.0, -.02, 1.95)], .005, strip_light('LED', (1, .95, .86, 1), 320, (0, -1, 0)))
    path = [((-2.35 - 1.25 * math.cos(.27 * k + 1.2), -1.75 - 1.0 * math.sin(.27 * k + 1.2), 1.5 + .08 * math.sin(k)), (-2.35 + 4 * math.cos(.27 * k + 1.2), -1.75 + 4 * math.sin(.27 * k + 1.2), .75 + .45 * math.sin(k * .8))) for k in range(24)]
    cfg = {'room': {'corners': [[0, 0], [-4.2, 0], [-4.2, -3.4], [0, -3.7]], 'names': names, 'height': 2.5}, 'grids': [{'surface': 'floor', 'pitch': pitch, 'origin': [-.1, -.15]}]}; haze = [{'sigma': .044, 'rgb': [.010, .013, .015]}, {'sigma': .14, 'rgb': [.030, .034, .036]}]; truth = {'room': {'corners': C, 'height': H_}, 'sun': None}; joints = [(i, j, V((org[0] + i * pitch, org[1] + j * pitch, 0))) for i in range(-10, 1) for j in range(-9, 1)]
else:
    sun = (38, -62); daylight(*sun, sun=4.2); pitch, org = (.8, .5), (.3, .2); quad('paving', [(-6, -8, 0), (14, -8, 0), (14, 9, 0), (-6, 9, 0)], mat('Paving', srgb(168, 160, 146), .8, var=.12, var_scale=2)); grout = mat('Joint', srgb(86, 80, 72))
    for i in range(-3, 14): box('joint', (org[0] + i * pitch[0], 1.5, .001), (.012, 9, .002), grout, bevel=0)
    for j in range(-6, 12): box('joint', (4, org[1] + j * pitch[1], .001), (14, .012, .002), grout, bevel=0)
    quad('shop', [(0, 6, 0), (7.5, 6, 0), (7.5, 6, 3.6), (0, 6, 3.6)], mat('Brick', srgb(160, 92, 70), .85, var=.1, var_scale=5)); quad('side', [(7.5, 6, 0), (10.5, .8, 0), (10.5, .8, 4.6), (7.5, 6, 4.6)], mat('Render', srgb(214, 206, 186), .8)); quad('roof', [(-.3, 5.7, 3.45), (7.8, 5.7, 3.45), (7.8, 8.7, 5.55), (-.3, 8.7, 5.55)], mat('Slate', srgb(92, 94, 104), .6))
    spots('shop', [((rnd.uniform(.2, 7.2), 6, rnd.uniform(.3, 3.4)), 0) for _ in range(16)], 'shop'); spots('side', [((7.5 + 3 * t, 6 - 5.2 * t, rnd.uniform(.3, 4.2)), 0) for t in [rnd.uniform(.05, .9) for _ in range(14)]], 'side'); spots('roof', [((rnd.uniform(0, 7.5), 5.7 + 3 * t, 3.45 + 2.1 * t), 0) for t in [rnd.uniform(.05, .5) for _ in range(12)]], 'roof')
    thing('door', (2.2, 5.97, 1.05), (.95, .06, 2.1), mat('Door', srgb(40, 78, 72), .5)); thing('planter', (4.8, 4.9, .3), (1.4, .6, .6), mat('Concrete', srgb(186, 184, 176), .9), .1); thing('bench', (1.5, 3.2, .22), (1.6, .42, .44), mat('Oak', srgb(172, 124, 76), .6), -.35); thing('kiosk', (6.1, 2.9, 1.1), (1.1, 1.0, 2.2), mat('Kiosk', srgb(196, 150, 52), .6), .5)
    path = [((-1.6 + .36 * k, -2.4 + .5 * math.sin(k * .45), 1.62 + .05 * math.sin(k)), (3.4 + .13 * k, 5.4, 1.5 + .7 * math.sin(k * .75))) for k in range(24)]
    cfg = {'scale_hint': 3, 'surfaces': {'shop': {'type': 'vertical', 'from': [0, 6], 'to': [7, 6]}, 'side': {'type': 'vertical', 'from': [7.4, 6], 'to': [10.9, 1.4]}, 'roof': {'type': 'plane', 'points': [[0, 5.7, 3.2], [7, 5.7, 3.2], [7, 8.7, 5.0]]}}, 'grids': [{'surface': 'ground', 'pitch': list(pitch), 'origin': [.2, .3]}]}; haze = []; truth = {'room': None, 'sun': sun}; joints = [(i, j, V((org[0] + i * pitch[0], org[1] + j * pitch[1], 0))) for i in range(-2, 12) for j in range(-5, 11)]

add_haze({'threshold': 6.0, 'clamp': 600.0, 'haze': haze}); cam = bpy.data.cameras.new('phone'); cam.sensor_fit = 'VERTICAL'; cam.sensor_height = 24; cam.lens = F / H * 24; cam.clip_start = .02; co = bpy.data.objects.new('phone', cam); S.collection.objects.link(co); S.camera = co
obs = {n: {} for n in pts}; grid_obs, cams = [], {}; dg = bpy.context.evaluated_depsgraph_get()


def see(X, f, R, pos):
    d = X - pos; c = V((d.dot(R.col[0]), -d.dot(R.col[1]), -d.dot(R.col[2])))
    if c.z < .3: return None
    p = (W / 2 + F * c.x / c.z, H / 2 + F * c.y / c.z)
    if not (6 < p[0] < W - 6 and 6 < p[1] < H - 6): return None
    hit, loc, *_ = S.ray_cast(dg, pos, d.normalized(), distance=max(.01, d.length - .03)); return None if hit else p


for k, (pos, at) in enumerate(path):
    f = k + 1; pos = V(pos); co.matrix_world = M.Translation(pos) @ ((V(at) - pos).to_track_quat('-Z', 'Y').to_matrix() @ M.Rotation(rnd.gauss(0, .03), 3, 'Z')).to_4x4(); bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get(); R = co.matrix_world.to_3x3()
    for n, X in pts.items():
        p = see(X, f, R, pos)
        if p and rnd.random() < .8: obs[n][str(f)] = [round(p[0] + rnd.gauss(0, 1.2) + (rnd.gauss(0, 45) if rnd.random() < .015 else 0), 1), round(p[1] + rnd.gauss(0, 1.2), 1)]
    J = [(i, j, p) for i, j, X in joints if (X - pos).length < 5.5 and (p := see(X, f, R, pos))]
    for i, j, p in rnd.sample(J, min(5, len(J))): grid_obs.append({'frame': f, 'i': i, 'j': j, 'px': [round(p[0] + rnd.gauss(0, 1.2), 1), round(p[1] + rnd.gauss(0, 1.2), 1)]})
    # phone-style auto exposure from a quick look, then the real frame
    S.render.resolution_percentage = 12; S.cycles.samples = 16; S.render.use_compositing = False; S.render.image_settings.file_format = 'OPEN_EXR'; S.render.filepath = out + '/meter'; bpy.ops.render.render(write_still=True); im = bpy.data.images.load(out + '/meter.exr'); px = list(im.pixels); bpy.data.images.remove(im); lum = sorted(.2126 * px[i] + .7152 * px[i + 1] + .0722 * px[i + 2] for i in range(0, len(px), 4)); ev = round(math.log2(.30 / max(1e-4, lum[int(len(lum) * .6)])), 2)
    S.render.resolution_percentage = 100; S.cycles.samples = 64; S.render.use_compositing = True; S.view_settings.exposure = ev; S.render.image_settings.file_format = 'JPEG'; S.render.image_settings.quality = 93; S.render.filepath = f'{out}/frames/f_{f:03d}.jpg'; bpy.ops.render.render(write_still=True)
    cams[str(f)] = {'pos': list(pos), 'R': [list(R.col[0]), [-v for v in R.col[1]], [-v for v in R.col[2]]], 'exposure': ev}; print('FILMED', f, 'exposure', ev, flush=True)
os.remove(out + '/meter.exr'); g = {}
for f, (pos, at) in enumerate(path, 1):
    if f % 4 == 1: d = V(at) - V(pos); g[str(f)] = [round(pos[0] + rnd.gauss(0, .35), 2), round(pos[1] + rnd.gauss(0, .35), 2), 1.5, round(math.degrees(math.atan2(d.y, d.x)) + rnd.gauss(0, 10)), round(math.degrees(math.atan2(d.z, math.hypot(d.x, d.y))))]
P = {}
for i, n in enumerate(pts):
    if len(obs[n]) < 2: continue
    P[n] = {'on': on[n], 'obs': obs[n]}
    if i % 3 == 0: P[n]['init'] = [round(v + rnd.gauss(0, .3), 1) for v in pts[n]]
cfg['grids'][0]['obs'] = grid_obs; json.dump({'image_size': [W, H], 'extract_fps': 4, 'focal_guess': 700, **cfg, 'points': P, 'cameras': g}, open(out + '/scene.json', 'w'), indent=1)
json.dump({'points': {n: list(p) for n, p in pts.items()}, 'cameras': cams, 'focal': F, 'haze': haze, **truth}, open(out + '/truth.json', 'w'), indent=1); print('wrote', out, len(P), 'points', sum(len(p['obs']) for p in P.values()), 'marks')
