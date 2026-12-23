"""The Blender side of make_view.py. Never saves the .blend it opens.

    blender -b out/<scene>/<scene>.blend -P tools/view/scene.py -- raycast|render|bake work/view/<scene>/options.json

raycast  finds where each tracked corner sits on the model, in metres.
render   renders the scene from every camera of path.json, and one overview from a new angle.
bake     bakes the light of the whole scene into one picture on one light mesh, for the dashboard's 3D view.
"""
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix as M, Vector as V

sys.path.insert(0, os.path.join(os.getcwd(), 'skills', 'blender-anything', 'scripts', 'blender'))
from kit import scale_haze, use_gpu

mode, opt_path = sys.argv[sys.argv.index('--') + 1:][:2]
O = json.load(open(opt_path, encoding='utf-8'))
WORK = os.path.abspath(O['work'])
SOL = json.load(open(os.path.join(O['folder'], 'solution.json'), encoding='utf-8'))
S = bpy.context.scene
W, H = SOL['image_size']


def world_of(c):
    R = c['R']
    return M.Translation(V(c['pos'])) @ M((R[0], [-v for v in R[1]], [-v for v in R[2]])).transposed().to_4x4()


def shown(o):
    return o.type in ('MESH', 'CURVE', 'SURFACE', 'FONT', 'META') and not o.hide_render and not o.name.startswith('_')


def raycast():
    corners = json.load(open(os.path.join(WORK, 'corners.json')))
    for o in bpy.data.objects:
        if not shown(o) and o.type not in ('CAMERA', 'LIGHT', 'EMPTY'):
            o.hide_viewport = True
    dg = bpy.context.evaluated_depsgraph_get()
    out = {}
    for k, c in corners.items():
        cam = SOL['cameras'][k]
        R, pos = np.array(cam['R']), V(cam['pos'])
        d = np.column_stack([np.array(c['ray']), np.ones(len(c['ray']))]) @ R
        row = []
        for v in d:
            hit, at, _, _, _, _ = S.ray_cast(dg, pos, V(v).normalized())
            row.append([round(x, 5) for x in at] if hit else None)
        out[k] = row
    json.dump(out, open(os.path.join(WORK, 'hits.json'), 'w'))
    print('corners placed on the model:', sum(h is not None for r in out.values() for h in r), 'of', sum(len(r) for r in out.values()))


def exposure_at(t, keyed):
    if not keyed:
        return S.view_settings.exposure
    return float(np.interp(t, [k[0] for k in keyed], [k[1] for k in keyed]))


def denoise_on_the_card():
    """Cleaning noise up on the processor takes longer than the render itself on most cards."""
    S.cycles.use_denoising = True
    if S.cycles.device == 'GPU':
        S.cycles.denoiser = 'OPENIMAGEDENOISE'
        S.cycles.denoising_use_gpu = True


def render_path():
    path = json.load(open(os.path.join(WORK, 'path.json')))
    out = os.path.join(WORK, 'renders')
    os.makedirs(out, exist_ok=True)
    fps0 = float(SOL.get('extract_fps') or 4)
    keyed = sorted(((o['frame'] - 1) / fps0, o.get('exposure', 0.0)) for o in bpy.data.objects if o.type == 'CAMERA' and 'frame' in o.keys())
    S.animation_data_clear()
    for m in S.timeline_markers:
        m.camera = None
    d = bpy.data.cameras.new('_view')
    d.sensor_fit, d.sensor_height, d.lens, d.clip_start = 'VERTICAL', 24, SOL['f'] / H * 24, .02
    cam = bpy.data.objects.new('_view', d)
    S.collection.objects.link(cam)
    S.camera = cam
    r = S.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = W, H, 100
    r.use_persistent_data = True
    if O['crop_top'] > 0:  # only what the comparison shows
        r.use_border, r.use_crop_to_border = True, False
        r.border_min_x, r.border_max_x, r.border_min_y, r.border_max_y = 0, 1, 0, min(1, 1 - O['crop_top'] + .01)
    S.cycles.samples = O['samples']
    denoise_on_the_card()
    r.image_settings.file_format = 'PNG'
    r.image_settings.color_mode = 'RGB'
    scale_haze(H)
    n = len(path['cameras'])
    for i, c in enumerate(path['cameras']):
        cam.matrix_world = world_of(c)
        S.view_settings.exposure = exposure_at(i / path['fps'], keyed)
        r.filepath = os.path.join(out, f'r_{i:04d}')
        bpy.ops.render.render(write_still=True)
        if i % 10 == 0 or i == n - 1:
            print(f'rendered {i + 1} of {n}', flush=True)
    r.use_border = False
    bpy.data.objects.remove(cam)


def overview():
    """One picture from an angle the phone never had: back, up and to the side, through the walls that would be in the way."""
    cams = np.array([c['pos'] for c in SOL['cameras'].values()])
    center = np.median(np.array(list(SOL['points'].values())), axis=0)
    away = cams.mean(0) - center
    away[2] = 0
    away /= max(1e-6, np.linalg.norm(away))
    # A thing on a table is framed by its own size; a room the phone walked through, by how far it walked.
    reach, hidden = max(.5, .62 * float(np.linalg.norm(np.ptp(cams, axis=0)))), []
    for o in (o for o in bpy.data.objects if shown(o)):
        box = np.array([o.matrix_world @ V(c) for c in o.bound_box])
        lo, hi = box.min(0), box.max(0)
        if o.type == 'MESH' and len(o.data.polygons) <= 4 and max(hi - lo) > 1:
            hidden.append((o, (lo + hi) / 2))
        elif np.max(np.abs(np.concatenate([lo, hi]) - np.tile(center, 2))) < 2.5:
            reach = max(reach, float(np.linalg.norm(hi - lo)) / 2)
    side = np.array([away[1], -away[0], 0])
    target = center - np.array([0, 0, reach * .1])
    eye = target + away * reach * 2.1 + side * reach * .95 + np.array([0, 0, reach * 1.45])
    d = bpy.data.cameras.new('_overview')
    d.lens, d.clip_start = 40, .02
    cam = bpy.data.objects.new('_overview', d)
    S.collection.objects.link(cam)
    cam.location = eye
    cam.rotation_euler = (V(target) - V(eye)).to_track_quat('-Z', 'Y').to_euler()
    before = []
    for o, middle in hidden:  # a wall between the camera and the scene still lights it, but isn't seen
        n = np.array(o.matrix_world.to_3x3() @ o.data.polygons[0].normal)
        if np.dot(n, eye - middle) * np.dot(n, cams.mean(0) - middle) < 0:
            before.append(o)
            o.visible_camera = False
    S.camera = cam
    r = S.render
    r.use_border = False
    r.resolution_x, r.resolution_y, r.resolution_percentage = 1280, 860, 100
    r.image_settings.file_format, r.image_settings.quality = 'JPEG', 92
    S.cycles.samples = max(48, O['samples'])
    denoise_on_the_card()
    exposures = [o.get('exposure', 0.0) for o in bpy.data.objects if o.type == 'CAMERA' and 'frame' in o.keys()]
    S.view_settings.exposure = float(np.median(exposures)) if exposures else S.view_settings.exposure
    scale_haze(860)
    r.filepath = os.path.abspath(os.path.join(O['view'], 'overview.jpg'))
    bpy.ops.render.render(write_still=True)
    for o in before:
        o.visible_camera = True
    bpy.data.objects.remove(cam)
    print('overview rendered', flush=True)


def light_mesh():
    """Every shown object as one real mesh each, small ones joined, in world space, with the object's number on its faces."""
    dg = bpy.context.evaluated_depsgraph_get()
    cams = np.array([c['pos'] for c in SOL['cameras'].values()])
    sources = sorted((o for o in bpy.data.objects if shown(o)), key=lambda o: o.name)
    bag = bpy.data.collections.new('_view model')
    S.collection.children.link(bag)
    objects, made = [], []
    for o in sources:
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
        if not me or not me.polygons:
            continue
        oid = len(objects)
        world = np.array(o.matrix_world)
        co = np.empty(len(me.vertices) * 3, 'f')
        me.vertices.foreach_get('co', co)
        at = co.reshape(-1, 3) @ world[:3, :3].T + world[:3, 3]
        lo, hi = at.min(0), at.max(0)
        local = co.reshape(-1, 3)
        size = (local.max(0) - local.min(0)) * np.array(o.matrix_world.to_scale())
        big = float(max(hi - lo))
        flat = len(me.polygons) <= 4 and big > 1.0  # a wall, floor or ceiling: seen from inside only
        objects.append({'name': o.name, 'status': o.get('evidence', 'untagged'), 'basis': o.get('basis', ''), 'error': o.get('stderr_m'), 'panel': flat,
                        'min': [round(float(v), 4) for v in lo], 'max': [round(float(v), 4) for v in hi], 'size': [round(float(v), 4) for v in size]})
        for name, values in (('view_object', local), ('view_generated', (local - local.min(0)) / np.maximum(local.max(0) - local.min(0), 1e-9))):
            me.attributes.new(name, 'FLOAT_VECTOR', 'POINT').data.foreach_set('vector', values.astype('f').ravel())
        a = me.attributes.new('view_oid', 'INT', 'FACE')
        a.data.foreach_set('value', np.full(len(me.polygons), oid, 'i'))
        p = me.attributes.new('view_panel', 'INT', 'FACE')
        p.data.foreach_set('value', np.full(len(me.polygons), int(flat), 'i'))
        near = float(np.min(np.linalg.norm(np.clip(cams, lo, hi) - cams, axis=1)))
        n = bpy.data.objects.new(f'_v {o.name}', me)
        n.matrix_world = o.matrix_world
        n['near'], n['big'], n['flat'] = near, big, int(flat)
        bag.objects.link(n)
        if flat:  # face the inside of the scene, where the phone was
            inside = V(cams.mean(0)) - V((lo + hi) / 2)
            if (n.matrix_world.to_3x3() @ me.polygons[0].normal).dot(inside) < 0:
                me.flip_normals()
        if len(me.polygons) > 12000:
            m = n.modifiers.new('fewer', 'DECIMATE')
            m.ratio = 12000 / len(me.polygons)
        made.append(n)
        o.hide_render = True
    return objects, made


def activate(objs):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]


def keep_coordinates(m):
    """Point a material's Object and Generated coordinates at the ones stored on the mesh, so joining changes nothing."""
    t = m.node_tree
    for n in [n for n in t.nodes if n.type == 'TEX_COORD']:
        for out, name in (('Object', 'view_object'), ('Generated', 'view_generated')):
            links = list(n.outputs[out].links)
            if not links or (out == 'Object' and n.object):
                continue
            a = t.nodes.new('ShaderNodeAttribute')
            a.attribute_type, a.attribute_name = 'GEOMETRY', name
            for link in links:
                t.links.new(a.outputs['Vector'], link.to_socket)
    for n in [n for n in t.nodes if n.type.startswith('TEX_') and n.type not in ('TEX_COORD', 'TEX_IMAGE', 'TEX_ENVIRONMENT') and 'Vector' in n.inputs and not n.inputs['Vector'].is_linked]:
        a = t.nodes.new('ShaderNodeAttribute')  # an unlinked texture reads Generated
        a.attribute_type, a.attribute_name = 'GEOMETRY', 'view_generated'
        t.links.new(a.outputs['Vector'], n.inputs['Vector'])


def bake():
    objects, made = light_mesh()
    activate(made)
    bpy.ops.object.convert(target='MESH')
    # One mesh, one bake. The scene's own texture layer gets the same name on every object, so they line up.
    for o in made:
        layers = o.data.uv_layers
        if not layers:
            layers.new(name='UVMap')
        keep = next((l.name for l in layers if l.active_render), layers[0].name)
        for name in [l.name for l in layers if l.name != keep]:
            layers.remove(layers[name])
        layers[0].name = 'UVMap'
        weight = 1 / max(.25, o['near']) ** .9 if not o['flat'] else .55 / max(.6, o['near'])
        o.data.attributes.new('view_weight', 'FLOAT', 'FACE').data.foreach_set('value', np.full(len(o.data.polygons), weight, 'f'))
    plain = bpy.data.materials.new('_plain')
    plain.use_nodes = True
    for o in made:
        if not o.material_slots:
            o.data.materials.append(plain)
        for slot in o.material_slots:
            slot.material = slot.material or plain
    for m in {slot.material for o in made for slot in o.material_slots}:
        if m.node_tree:
            keep_coordinates(m)
    if len(made) > 1:
        activate(made)
        bpy.ops.object.join()
    whole = bpy.context.view_layer.objects.active
    made = [whole]
    me = whole.data
    me.uv_layers.new(name='_atlas')
    me.uv_layers.active = me.uv_layers['_atlas']
    me.uv_layers['UVMap'].active_render = True
    activate(made)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0)
    bpy.ops.uv.select_all(action='SELECT')
    bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode='OBJECT')
    # More of the picture for what the phone came close to.
    w = np.empty(len(me.polygons), 'f')
    me.attributes['view_weight'].data.foreach_get('value', w)
    counts = np.empty(len(me.polygons), 'i')
    me.polygons.foreach_get('loop_total', counts)
    uv = me.uv_layers['_atlas'].data
    a = np.empty(len(uv) * 2, 'f')
    uv.foreach_get('uv', a)
    uv.foreach_set('uv', (a.reshape(-1, 2) * np.repeat(w, counts)[:, None]).ravel())
    activate(made)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.select_all(action='SELECT')
    bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method='FRACTION', margin=.0008, shape_method='AABB')
    bpy.ops.object.mode_set(mode='OBJECT')
    print('unwrapped', len(me.polygons), 'faces', flush=True)

    size = O['atlas']
    im = bpy.data.images.new('_atlas', size, size, float_buffer=True, alpha=True)
    im.colorspace_settings.name = 'Linear Rec.709'
    im.pixels.foreach_set(np.zeros(size * size * 4, 'f'))
    for slot in whole.material_slots:
        t = slot.material.node_tree
        if '_atlas' not in t.nodes:
            n = t.nodes.new('ShaderNodeTexImage')
            n.name, n.image = '_atlas', im
        for n in t.nodes:
            n.select = False
        t.nodes['_atlas'].select = True
        t.nodes.active = t.nodes['_atlas']
    S.cycles.samples = O['bake_samples']
    S.cycles.use_denoising = False
    S.cycles.max_bounces, S.cycles.diffuse_bounces, S.cycles.glossy_bounces = 6, 5, 2  # plenty for a light picture that gets smoothed
    b = S.render.bake
    b.use_pass_direct = b.use_pass_indirect = b.use_pass_diffuse = b.use_pass_glossy = b.use_pass_emit = b.use_pass_transmission = True
    b.margin, b.margin_type = 6, 'EXTEND'
    activate(made)
    bpy.ops.object.bake(type='COMBINED', use_clear=False, target='IMAGE_TEXTURES')
    print('baked the light', flush=True)
    # The plain surface colours too (they have no noise): track.py smooths the light on its own and keeps the detail.
    tint = bpy.data.images.new('_tint', size, size, float_buffer=True, alpha=True)
    tint.colorspace_settings.name = 'Linear Rec.709'
    tint.pixels.foreach_set(np.zeros(size * size * 4, 'f'))
    for slot in whole.material_slots:
        slot.material.node_tree.nodes['_atlas'].image = tint
    S.cycles.samples = 4
    b.use_pass_direct = b.use_pass_indirect = False
    b.use_pass_color = True
    bpy.ops.object.bake(type='DIFFUSE', use_clear=False, target='IMAGE_TEXTURES')
    flat = np.empty(size * size * 4, 'f')
    tint.pixels.foreach_get(flat)
    np.save(os.path.join(WORK, 'tint.npy'), flat.reshape(size, size, 4).astype(np.float16))
    del flat
    bpy.data.images.remove(tint)
    px = np.empty(size * size * 4, 'f')
    im.pixels.foreach_get(px)
    np.save(os.path.join(WORK, 'atlas.npy'), px.reshape(size, size, 4)[:, :, :3].astype(np.float16))
    del px

    pos, uv, oid, panel = [], [], [], []
    for o in made:
        me = o.data
        me.calc_loop_triangles()
        n = len(me.loop_triangles)
        loops, verts, faces = np.empty(n * 3, 'i'), np.empty(n * 3, 'i'), np.empty(n, 'i')
        me.loop_triangles.foreach_get('loops', loops)
        me.loop_triangles.foreach_get('vertices', verts)
        me.loop_triangles.foreach_get('polygon_index', faces)
        co = np.empty(len(me.vertices) * 3, 'f')
        me.vertices.foreach_get('co', co)
        mw = np.array(o.matrix_world)
        pos.append((co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3])[verts])
        u = np.empty(len(me.loops) * 2, 'f')
        me.uv_layers['_atlas'].data.foreach_get('uv', u)
        uv.append(u.reshape(-1, 2)[loops])
        for name, into in (('view_oid', oid), ('view_panel', panel)):
            v = np.empty(len(me.polygons), 'i')
            me.attributes[name].data.foreach_get('value', v)
            into.append(np.repeat(v[faces], 3))
    pos, uv, oid, panel = np.concatenate(pos), np.concatenate(uv), np.concatenate(oid), np.concatenate(panel)
    order = np.argsort(panel.reshape(-1, 3)[:, 0], kind='stable')  # solids first, then the one-sided walls
    pick = (order[:, None] * 3 + np.arange(3)).ravel()
    pos, uv, oid, panel = pos[pick], uv[pick], oid[pick], panel[pick]
    lo, hi = pos.min(0), pos.max(0)
    q = np.round((pos - lo) / np.maximum(hi - lo, 1e-6) * 65535).astype(np.uint16)
    t = np.round(np.clip(uv, 0, 1) * 65535).astype(np.uint16)
    rows, index = np.unique(np.column_stack([q, t, oid.astype(np.uint16)]), axis=0, return_inverse=True)
    rows.astype('<u2')[:, :3].tofile(os.path.join(WORK, 'pos.bin'))
    rows.astype('<u2')[:, 3:5].tofile(os.path.join(WORK, 'uv.bin'))
    rows.astype('<u2')[:, 5].tofile(os.path.join(WORK, 'oid.bin'))
    index.astype('<u4').ravel().tofile(os.path.join(WORK, 'index.bin'))
    exposures = [o.get('exposure', 0.0) for o in bpy.data.objects if o.type == 'CAMERA' and 'frame' in o.keys()]
    meta = {'objects': objects, 'min': [float(v) for v in lo], 'max': [float(v) for v in hi], 'verts': len(rows), 'tris': len(index) // 3,
            'panels': int((panel == 0).sum()), 'center': [float(v) for v in near_center(objects)], 'exposure': float(np.median(exposures)) if exposures else float(S.view_settings.exposure)}
    json.dump(meta, open(os.path.join(WORK, 'mesh.json'), 'w', encoding='utf-8'))
    print('mesh:', len(rows), 'points', len(index) // 3, 'triangles', len(objects), 'objects')


def near_center(objects):
    """What the phone looked at: the middle of the solved points."""
    pts = np.array(list(SOL['points'].values()))
    return np.median(pts, axis=0)


print('device', use_gpu(), flush=True)
if mode == 'raycast':
    raycast()
elif mode == 'render':
    render_path()
    overview()
else:
    bake()
