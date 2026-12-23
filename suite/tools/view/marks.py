"""The footage side of quick.py: tracked points, the camera solve, surface pictures and the check of a round.

    python tools/view/marks.py prep|solve|check work/<scene>/quick.json
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

for _name in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ.setdefault(_name, '2')  # several solves run side by side

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / 'skills' / 'blender-anything' / 'scripts'))
FONT = cv2.FONT_HERSHEY_SIMPLEX
GRAIN = 1.5  # a surface's picture is filtered twice, once laid flat and once rendered: this gives the grain back what that takes
PER_SURFACE = 9  # tracked marks a frame gets on one surface: more only slows the solve


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding='utf-8'))


def frame(work: Path, k: int) -> np.ndarray:
    return cv2.imread(str(work / 'frames' / f'f_{k:03d}.jpg'))


# ---------------------------------------------------------------- prep
def dense_frames(video: str, fps: float, size: tuple[int, int], limit: int = 900) -> tuple[list[np.ndarray], int, float]:
    """The clip in grey at a multiple of the extracted rate, so extracted frame k is dense frame (k - 1) * every."""
    info = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=avg_frame_rate:format=duration', '-of', 'json', video], capture_output=True, text=True, check=True).stdout)
    num, den = (float(v) for v in info['streams'][0]['avg_frame_rate'].split('/'))
    source, seconds = num / max(den, 1), float(info['format']['duration'])
    every = max(1, int(min(source, 30, limit / max(seconds, .1)) // fps))
    scale = min(1.0, 1280 / max(size))
    w, h = int(size[0] * scale) // 2 * 2, int(size[1] * scale) // 2 * 2
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', video, '-vf', f'fps={fps * every}:round=up,scale={w}:{h}', '-pix_fmt', 'gray', '-f', 'rawvideo', '-'], capture_output=True, check=True).stdout
    grey = np.frombuffer(raw, np.uint8).reshape(-1, h, w)
    clahe = cv2.createCLAHE(2.5, (8, 8))
    return [clahe.apply(g) for g in grey], every, w / size[0]


def follow(G: list[np.ndarray], start: np.ndarray, at: int, step: int) -> dict[int, np.ndarray]:
    lk = dict(winSize=(17, 17), maxLevel=4, criteria=(3, 40, .005))
    h, w = G[0].shape
    out, ok, p, i = {at: start.copy()}, np.ones(len(start), bool), start.copy(), at
    while 0 <= i + step < len(G) and ok.any():
        q, s, _ = cv2.calcOpticalFlowPyrLK(G[i], G[i + step], p.astype('f4')[:, None], None, **lk)
        b, _, _ = cv2.calcOpticalFlowPyrLK(G[i + step], G[i], q, None, **lk)
        q, b = q[:, 0], b[:, 0]
        ok &= (s[:, 0] == 1) & (np.linalg.norm(b - p, axis=1) < .4) & (q[:, 0] > 6) & (q[:, 0] < w - 6) & (q[:, 1] > 6) & (q[:, 1] < h - 6)
        i += step
        p = np.where(ok[:, None], q, p)
        seen = p.copy()
        seen[~ok] = np.nan
        out[i] = seen
    return out


def prep(O: dict) -> None:
    """Follows every clear corner through the clip, and draws the key frames with a pixel grid to label surfaces on."""
    work, skill = Path(O['work']), ROOT / 'skills' / 'blender-anything' / 'scripts' / 'frames.py'
    seconds = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', O['video']], capture_output=True, text=True, check=True).stdout)
    fps = O['fps'] or (4 if seconds <= 12 else max(1, round(48 / seconds, 1)))
    for old in (work / 'frames').glob('f_*.jpg'):
        old.unlink()
    subprocess.run([sys.executable, str(skill), 'extract', O['video'], str(work / 'frames'), '--fps', str(fps)], check=True)
    n = len(list((work / 'frames').glob('f_*.jpg')))
    subprocess.run([sys.executable, str(skill), 'sheet', str(work / 'frames'), str(work / 'sheet.jpg'), '--every', str(max(1, round(n / 18))), '--cols', '9', '--width', '200'], check=True, stdout=subprocess.DEVNULL)
    first = frame(work, 1)
    H, W = first.shape[:2]
    G, every, scale = dense_frames(O['video'], fps, (W, H))
    n = min(n, (len(G) - 1) // every + 1)
    sharp = {k: cv2.Laplacian(cv2.cvtColor(frame(work, k), cv2.COLOR_BGR2GRAY), cv2.CV_64F).var() for k in range(1, n + 1)}
    parts = np.array_split(np.arange(1, n + 1), min(9, n))
    keys = [int(max(part[len(part) // 4:len(part) - len(part) // 4], key=lambda k: sharp[int(k)])) for part in parts if len(part)]
    gap = max(8, round(max(G[0].shape) * .024))
    tracks: list[dict[int, list[float]]] = []
    for k in keys:
        at = (k - 1) * every
        free = np.full(G[0].shape, 255, np.uint8)
        for t in tracks:
            if k in t:
                cv2.circle(free, (int(t[k][0] * scale), int(t[k][1] * scale)), gap, 0, -1)
        found = cv2.goodFeaturesToTrack(G[at], 220, .012, gap, mask=free, blockSize=7)
        if found is None:
            continue
        found = cv2.cornerSubPix(G[at], found, (5, 5), (-1, -1), (3, 30, .01))[:, 0]
        ahead, back = follow(G, found, at, 1), follow(G, found, at, -1)
        for j in range(len(found)):
            t = {}
            for path in (ahead, back):
                for i, p in path.items():
                    if i % every == 0 and i // every < n and not np.isnan(p[j, 0]):
                        t[i // every + 1] = [round(float(p[j, 0] / scale), 2), round(float(p[j, 1] / scale), 2)]
            if len(t) >= 3:
                tracks.append(t)
    (work / 'tracks.json').write_text(json.dumps({'keys': keys, 'size': [W, H], 'fps': fps, 'tracks': {f't{i:04d}': {str(k): v for k, v in sorted(t.items())} for i, t in enumerate(tracks)}}))
    # Key frames, three to a picture, with a labelled 50 px grid and a dot on every tracked corner.
    panels = []
    for k in keys:
        im = frame(work, k)
        big = 1 if W >= 700 else 2 if W < 420 else 1.5
        im = cv2.resize(im, None, fx=big, fy=big, interpolation=cv2.INTER_CUBIC)
        lines = im.copy()
        for x in range(0, W, 50):
            cv2.line(lines, (int(x * big), 0), (int(x * big), im.shape[0]), (255, 255, 0), 1)
        for y in range(0, H, 50):
            cv2.line(lines, (0, int(y * big)), (im.shape[1], int(y * big)), (255, 255, 0), 1)
        im = cv2.addWeighted(im, .7, lines, .3, 0)
        for t in tracks:
            if k in t:
                cv2.circle(im, (int(t[k][0] * big), int(t[k][1] * big)), 3, (60, 60, 255), -1)
        for x in range(100, W, 100):
            cv2.putText(im, str(x), (int(x * big) + 2, 14), FONT, .45, (0, 255, 255), 1, cv2.LINE_AA)
        for y in range(100, H, 100):
            cv2.putText(im, str(y), (2, int(y * big) - 3), FONT, .45, (0, 255, 255), 1, cv2.LINE_AA)
        cv2.rectangle(im, (0, 0), (70, 22), (0, 0, 0), -1)
        cv2.putText(im, f'#{k}', (6, 17), FONT, .6, (255, 255, 255), 1, cv2.LINE_AA)
        panels.append(im)
    for old in work.glob('keys_*.jpg'):
        old.unlink()
    for i in range(0, len(panels), 3):
        cv2.imwrite(str(work / f'keys_{i // 3 + 1}.jpg'), np.hstack([np.pad(p, ((0, 0), (0, 8), (0, 0))) for p in panels[i:i + 3]]), [cv2.IMWRITE_JPEG_QUALITY, 88])
    print(f'{n} frames at {fps:g} a second, {W}x{H}. Key frames {keys}. {len(tracks)} corners followed, {np.mean([len(t) for t in tracks]):.0f} frames each.')
    print('Look at:', ' '.join(p.as_posix() for p in [work / 'sheet.jpg', *sorted(work.glob('keys_*.jpg'))]))


# ---------------------------------------------------------------- solve
def polygons(shape: list) -> list[np.ndarray]:
    """One polygon, or a list of them."""
    many = shape if isinstance(shape[0][0], (list, tuple)) else [shape]
    return [np.array(p, np.float32) for p in many]


def label(marks: dict, tracks: dict) -> dict[str, dict]:
    """A tracked corner belongs to a surface when it lies in that surface's outline in every labelled frame that says so."""
    votes: dict[str, set] = defaultdict(set)
    for k, regions in marks.get('regions', {}).items():
        for surface, shape in regions.items():
            for poly in polygons(shape):
                for name, obs in tracks.items():
                    if k in obs and cv2.pointPolygonTest(poly, tuple(obs[k]), True) > 2:
                        votes[name].add(surface)
    skip = set(marks.get('ignore', []))
    return {name: {'on': next(iter(on)), 'obs': tracks[name]} for name, on in votes.items() if len(on) == 1 and name not in skip}


def config(marks: dict, tracks: dict, size: list[int], fps: float, leave: set[str]) -> dict:
    filled: Counter = Counter()
    points = {}
    for name, p in sorted(label(marks, tracks).items(), key=lambda item: -len(item[1]['obs'])):
        if name in leave:
            continue
        needed = [k for k in p['obs'] if filled[k, p['on']] < PER_SURFACE]
        if len(needed) < max(2, len(p['obs']) * .34):
            continue
        filled.update((k, p['on']) for k in p['obs'])
        points[name] = {'on': p['on'], 'obs': p['obs']}
    points.update(marks.get('points', {}))
    missing = sorted({p for r in marks.get('relations', []) for p in r.get('points', []) if p not in points})
    if missing:
        sys.exit(f'"relations" names points that aren\'t in "points": {", ".join(missing)}.')
    keep = {k: marks[k] for k in ('surfaces', 'room', 'grids', 'relations', 'cameras', 'focal_guess', 'scale_hint') if k in marks}
    return {'image_size': size, 'extract_fps': fps, **keep, 'points': points}


def first_places(cfg: dict, focal: float) -> dict:
    """Where each point roughly is, from the camera guesses: the ray through its mark, met with the surface as it was guessed.
    With most points placed, the solver starts near the answer in place of looking for it."""
    from solve_scene import Surfaces, cam_R, ray
    S = Surfaces(cfg, float(cfg.get('scale_hint', 1.0)))
    N, D = S.planes(S.x0)
    points = {}
    for name, p in cfg['points'].items():
        on = [o.strip() for o in p.get('on', '').split('+') if o.strip()] if isinstance(p.get('on', ''), str) else p['on']
        if 'init' not in p and on:
            i = S.index(on[0])
            for k, c in cfg.get('cameras', {}).items():
                if k in p['obs']:
                    R = cam_R(np.radians([*c[3:5], c[5] if len(c) > 5 else 0]))
                    o, d = ray(focal, 0.0, cfg['image_size'], np.array(c[:3], float), R, p['obs'][k])
                    t = (D[i] - N[i] @ o) / (N[i] @ d) if abs(N[i] @ d) > .08 else -1
                    if .05 < t < 8 * float(cfg.get('scale_hint', 1.0)):
                        p = {**p, 'init': [float(v) for v in o + t * d]}
                        break
        points[name] = p
    return {**cfg, 'points': points}


def quick_cross(a, b, *_, **__):
    """np.cross for plain 3-vectors, which is all the solver uses, without its axis bookkeeping."""
    a, b = np.asarray(a), np.asarray(b)
    return np.stack([a[..., 1] * b[..., 2] - a[..., 2] * b[..., 1], a[..., 2] * b[..., 0] - a[..., 0] * b[..., 2], a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]], -1)


def one_solve(job: tuple[dict, float, dict | None]) -> tuple[float, dict | None, list[str], dict | None]:
    """One run of the skill's solver, from the camera guesses or, with `warm`, from where an earlier run ended."""
    import solve_scene
    np.cross = quick_cross  # in this worker process only
    cfg, focal, warm = job
    said: list[str] = []
    try:
        s = solve_scene.Solver({**first_places(cfg, focal), 'focal_guess': focal}, said.append)
        # The solver holds the world still by its first guesses. A few do that; all of them would tie every point to
        # every other and make each step a hundred times slower.
        s.guessed = set(sorted(s.guessed, key=lambda i: -len(cfg['points'][s.pn[i]]['obs']))[:3])
        if warm:
            s.sx, s.f, s.k1, s.gx, s.cam = warm['sx'], warm['f'], warm['k1'], warm['gx'], dict(warm['cam'])
            for i, name in enumerate(s.pn):
                if name in warm['Y']:
                    s.Y[i] = warm['Y'][name]
            s.place()
            s.bundle(6, 40)
            s.enrol()
            out = s.result(*s.bundle(3, 120, .005, True))
        else:
            out = s.run()
    except (Exception, SystemExit) as e:  # one bad start shouldn't cost the others
        return focal, None, [f'{type(e).__name__}: {e}'], None
    return focal, out, said, {'sx': s.sx, 'f': s.f, 'k1': s.k1, 'gx': s.gx, 'cam': s.cam, 'Y': {n: s.Y[i] for i, n in enumerate(s.pn) if not np.isnan(s.Y[i, 0])}}


def misses(sol: dict, points: dict) -> dict[str, float]:
    """How far each tracked corner is off, at the median, with the solved cameras."""
    from solve_scene import project
    out = {}
    for name, p in points.items():
        if name in sol['points']:
            X = np.array(sol['points'][name], float)
            e = []
            for k, px in p['obs'].items():
                if k in sol['cameras']:
                    c = sol['cameras'][k]
                    q = project(sol['f'], sol['k1'], sol['image_size'], np.array(c['pos']), np.array(c['R']), X)
                    e.append(float(np.linalg.norm(np.array(q).ravel()[:2] - np.array(px[:2]))))
            if e:
                out[name] = float(np.median(e))
    return out


def solve(O: dict) -> None:
    work = Path(O['work'])
    marks, found = read(work / 'marks.json'), read(work / 'tracks.json')
    size, tracks, leave = found['size'], found['tracks'], set()
    guess = marks.get('focal_guess', .72 * max(size))
    workers = max(1, min(4, (os.cpu_count() or 4) // 2))
    best, said, warm = None, [], None
    with ProcessPoolExecutor(workers) as pool:
        for turn in range(3):
            cfg = config(marks, tracks, size, found['fps'], leave)
            if len(cfg['points']) < 8:
                sys.exit('Fewer than 8 points: outline the surfaces on more key frames in "regions" (marks.json).')
            # First from a few focal lengths side by side, then on from the best one, without what slipped.
            tried = list(pool.map(one_solve, [(cfg, guess * m, None) for m in (1, 1.25, .8)] if warm is None else [(cfg, guess, warm)]))
            done = [r for r in tried if r[1]]
            if not done:
                sys.exit('No start gave a solution. Check the surfaces and the camera guesses in marks.json. The solver said: ' + ' / '.join(tried[0][2][-2:]))
            print(f'pass {turn + 1}: ' + ', '.join(f"focal {r[1]['f']:.0f}: {len(r[1]['cameras'])} cameras, {r[1]['median_px']:.1f} px median, {r[1]['p90_px']:.1f} p90" for r in done), flush=True)
            # Every camera first, then the fit of the worse marks: a median alone can hide a bent solution.
            focal, out, lines, state = min(done, key=lambda r: (-round(len(r[1]['cameras']) / 3), r[1]['p90_px'] + r[1]['median_px']))
            if best is None or out['p90_px'] <= best['p90_px'] * 1.02 or len(out['cameras']) > len(best['cameras']):
                best, said, warm, guess = out, lines, state, focal
                (work / 'scene.json').write_text(json.dumps(cfg), encoding='utf-8')
            bad = {k for k, v in misses(best, cfg['points']).items() if k in tracks and v > max(2.5, 3 * best['median_px'])} - leave
            if len(bad) < (1 if turn == 0 else 3):
                break
            leave |= bad
            print(f'left out {len(bad)} corners that slipped or sit off their surface')
    (work / 'solution.json').write_text(json.dumps(best, indent=1), encoding='utf-8')
    for line in said:
        print(line.strip())
    pictures(O, best, marks)


def on_surface(sol: dict, surface: str, k: str, px: np.ndarray) -> np.ndarray:
    """Pixels of a frame, dropped on a surface: (u, v) in metres along it, NaN where the ray misses or grazes."""
    from solve_scene import ray
    q = sol['surfaces']['ground' if surface == 'floor' else surface]
    c, n = sol['cameras'][k], np.array(q['normal'])
    out = []
    for p in px:
        o, d = ray(sol['f'], sol['k1'], sol['image_size'], np.array(c['pos']), np.array(c['R']), p)
        o, d = np.ravel(o), np.ravel(d)
        t = (q['d'] - n @ o) / (n @ d) if abs(n @ d) > .06 else -1
        X = o + t * d - np.array(q['origin'])
        out.append([X @ np.array(q['u']), X @ np.array(q['v'])] if 0 < t < 25 else [np.nan, np.nan])
    return np.array(out)


def blend(layers: list[tuple[np.ndarray, np.ndarray, np.ndarray]], h: int, w: int) -> tuple[np.ndarray, np.ndarray]:
    """One picture from several. Each is brought to the brightness of the ones before it (a phone changes exposure all
    the time). The slow light and colour fade from one to the next, so there are no seams; the fine grain comes from one
    frame at each spot, the one that saw it closest and sharpest, because grain averaged over frames turns to blur."""
    slow_sum, weight = np.zeros((h, w, 3), np.float32), np.zeros((h, w), np.float32)
    grain, best = np.zeros((h, w, 3), np.float32), np.zeros((h, w), np.float32)
    s = max(3.0, max(h, w) / 220)
    soft = lambda x: cv2.GaussianBlur(x, (0, 0), s)
    for a, inside, seen in sorted(layers, key=lambda layer: -layer[1].sum()):
        both = inside & (weight > 0)
        a = a.astype(np.float32)
        if both.sum() > 200:
            now = slow_sum[both] / weight[both][:, None]
            a = a * np.clip(np.median(now, axis=0) / np.maximum(np.median(a[both], axis=0), 1), .5, 2).astype(np.float32)
        cover = inside.astype(np.float32)
        slow = soft(a * cover[..., None]) / np.maximum(soft(cover), 1e-3)[..., None]
        away = cv2.distanceTransform(inside.astype(np.uint8), cv2.DIST_L2, 3) / max(h, w)
        m = np.where(inside, (away + .002) ** 3, 0).astype(np.float32)
        slow_sum += slow * m[..., None]
        weight += m
        pull = np.where(inside, seen * np.minimum(away / .02 + .05, 1), 0).astype(np.float32)
        take = pull > best
        grain[take] = (a - slow)[take]
        best[take] = pull[take]
    known = weight > 0
    return np.where(known[..., None], slow_sum / np.maximum(weight, 1e-20)[..., None] + grain * GRAIN, 0), known


def fill(a: np.ndarray, known: np.ndarray, mean: np.ndarray) -> np.ndarray:
    """What was never filmed (under a laptop, out of the picture) gets the same surface from as near as possible."""
    h, w = known.shape
    if known.mean() > .85:  # only a rim or a corner is missing: a keyboard mustn't grow more keys
        k = max(1.0, max(h, w) / 500)
        small = cv2.resize(np.clip(np.where(known[..., None], a, mean), 0, 255).astype(np.uint8), None, fx=1 / k, fy=1 / k, interpolation=cv2.INTER_AREA)
        gone = (cv2.resize((~known).astype(np.uint8) * 255, small.shape[1::-1], interpolation=cv2.INTER_AREA) > 10).astype(np.uint8) * 255
        return np.where(known[..., None], a, cv2.resize(cv2.inpaint(small, gone, 4, cv2.INPAINT_TELEA), (w, h), interpolation=cv2.INTER_CUBIC))
    solid = cv2.erode(known.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    out, have = np.where(solid[..., None], a, mean).astype(np.float32), solid.copy()
    shifts = sorted(((dy, dx) for dy in range(-7, 8) for dx in range(-7, 8) if dy or dx), key=lambda s: s[0] ** 2 + s[1] ** 2)
    for dy, dx in shifts:
        if have.all():
            break
        y, x = dy * h // 8, dx * w // 8
        ys, xs = slice(max(0, y), min(h, h + y)), slice(max(0, x), min(w, w + x))
        yt, xt = slice(max(0, -y), min(h, h - y)), slice(max(0, -x), min(w, w - x))
        take = solid[ys, xs] & ~have[yt, xt]
        out[yt, xt][take] = a[ys, xs][take]
        have[yt, xt] |= take
    # Soften the joins only.
    near = cv2.dilate(cv2.Canny((~solid).astype(np.uint8) * 255, 50, 150), np.ones((9, 9), np.uint8)) > 0
    return np.where(near[..., None], cv2.GaussianBlur(out, (0, 0), 2.5), out)


def pictures(O: dict, sol: dict, marks: dict) -> None:
    """Each labelled surface seen straight on, put together from the frames where it is outlined, with its light evened out.
    Its size on the plan comes with it, so a scene script can start from these."""
    from solve_scene import project
    work = Path(O['work'])
    (work / 'tex').mkdir(exist_ok=True)
    seen: dict[str, list[tuple[str, list[np.ndarray]]]] = defaultdict(list)
    for k, regions in marks.get('regions', {}).items():
        for surface, shape in regions.items():
            if k in sol['cameras'] and ('ground' if surface == 'floor' else surface) in sol['surfaces']:
                seen[surface].append((k, polygons(shape)))

    def one_surface(item: tuple[str, list]) -> tuple[str, dict] | None:
        surface, views = item
        spots = np.concatenate([on_surface(sol, surface, k, np.concatenate([cv2.approxPolyDP(p, 1, True)[:, 0] for p in polys])) for k, polys in views])
        spots = spots[~np.isnan(spots[:, 0])]
        if len(spots) < 3:
            return None
        (u0, v0), (u1, v1) = np.percentile(spots, 2, axis=0), np.percentile(spots, 98, axis=0)
        ppm = min(1900.0, 2400 / max(u1 - u0, v1 - v0, .05))
        w, h = max(8, int((u1 - u0) * ppm)), max(8, int((v1 - v0) * ppm))
        q = sol['surfaces']['ground' if surface == 'floor' else surface]
        uu, vv = np.meshgrid(np.linspace(u0, u1, w), np.linspace(v1, v0, h))
        X = np.array(q['origin']) + uu[..., None] * np.array(q['u']) + vv[..., None] * np.array(q['v'])
        layers = []
        for k, polys in views[:10]:
            c = sol['cameras'][k]
            pos, R = np.array(c['pos']), np.array(c['R'])
            flat = X.reshape(-1, 3)
            px = np.asarray(project(sol['f'], sol['k1'], sol['image_size'], pos, R, flat)).reshape(h, w, 2).astype(np.float32)
            front = ((flat - pos) @ R[2]).reshape(h, w) > .05
            mask = np.zeros(sol['image_size'][::-1], np.uint8)
            cv2.fillPoly(mask, [p.astype(np.int32) for p in polys], 255)
            a = cv2.remap(frame(work, int(k)).astype(np.float32), px[..., 0], px[..., 1], cv2.INTER_LINEAR, borderValue=0)
            inside = (cv2.remap(mask, px[..., 0], px[..., 1], cv2.INTER_NEAREST, borderValue=0) > 0) & front
            if inside.mean() > .005:
                near = np.abs(np.gradient(px[..., 0], axis=1) * np.gradient(px[..., 1], axis=0) - np.gradient(px[..., 0], axis=0) * np.gradient(px[..., 1], axis=1))
                crisp = cv2.Laplacian(cv2.cvtColor(frame(work, int(k)), cv2.COLOR_BGR2GRAY), cv2.CV_32F)[mask > 0].std()
                layers.append((a, inside, cv2.GaussianBlur(near.astype(np.float32), (0, 0), 9) * float(crisp)))
        one, known = blend(layers, h, w)
        if known.mean() < .02:
            return None
        mean = one[known].mean(0)
        full = np.where(known[..., None], one, mean).astype(np.float32)
        # The scene is lit again in Blender: take the slow light and shade out, keep the grain and the print.
        s = max(w, h) / 9
        weight = cv2.GaussianBlur(known.astype(np.float32), (0, 0), s)
        slow = cv2.GaussianBlur(np.where(known[..., None], full, 0), (0, 0), s) / np.maximum(weight, .02)[..., None]
        even = np.where(known[..., None], full * np.clip(mean.mean() / np.maximum(slow.mean(-1, keepdims=True), 4), .4, 2.5), 0).astype(np.float32)
        cv2.imwrite(str(work / 'tex' / f'{surface}.jpg'), np.clip(fill(even, known, mean), 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 94])
        return surface, {'file': f'{work.as_posix()}/tex/{surface}.jpg', 'u': [round(float(u0), 4), round(float(u1), 4)], 'v': [round(float(v0), 4), round(float(v1), 4)], 'filmed': round(float(known.mean()), 2), 'colour': [int(v) for v in mean[::-1]]}

    # Side by side: nearly all of it is OpenCV and numpy, which let other threads work meanwhile.
    with ThreadPoolExecutor(3) as pool:
        made = dict(done for done in pool.map(one_surface, seen.items()) if done)
    (work / 'surfaces.json').write_text(json.dumps(made, indent=1), encoding='utf-8')
    for name, m in made.items():
        print(f"{name}: {m['u'][1] - m['u'][0]:.2f} x {m['v'][1] - m['v'][0]:.2f} m seen, {m['filmed'] * 100:.0f}% of the picture filmed, colour {m['colour']}")
    # One picture to judge the solve by: a 10 cm grid laid on every surface, in three frames.
    keys = sorted((k for k in marks.get('regions', {}) if k in sol['cameras']), key=int)
    panels = []
    for k in [keys[i] for i in sorted({0, len(keys) // 2, len(keys) - 1})] if keys else []:
        im, c = frame(work, int(k)), sol['cameras'][k]
        pos, R = np.array(c['pos']), np.array(c['R'])
        for i, (surface, m) in enumerate(made.items()):
            if surface not in marks['regions'][k]:
                continue
            q = sol['surfaces']['ground' if surface == 'floor' else surface]
            step = .1 if max(m['u'][1] - m['u'][0], m['v'][1] - m['v'][0]) < 1.6 else .25
            color = [(80, 220, 80), (80, 80, 255), (255, 180, 60), (60, 220, 255), (255, 90, 220), (200, 200, 200)][i % 6]
            for a, b, first in ((m['u'], m['v'], True), (m['v'], m['u'], False)):
                for g in np.arange(np.ceil(a[0] / step) * step, a[1], step):
                    t = np.linspace(b[0], b[1], 60)
                    uv = np.column_stack([np.full(60, g), t] if first else [t, np.full(60, g)])
                    P = np.array(q['origin']) + uv[:, :1] * np.array(q['u']) + uv[:, 1:] * np.array(q['v'])
                    line = np.asarray(project(sol['f'], sol['k1'], sol['image_size'], pos, R, P)).reshape(-1, 2)
                    ok = ((P - pos) @ R[2] > .08) & (line > -20).all(1) & (line < np.array(sol['image_size']) + 20).all(1)
                    for j in np.flatnonzero(ok[:-1] & ok[1:]):  # piece by piece: a line may leave the picture and come back
                        cv2.line(im, tuple(int(v) for v in line[j]), tuple(int(v) for v in line[j + 1]), color, 1, cv2.LINE_AA)
        cv2.putText(im, f'#{k}', (8, 24), FONT, .8, (255, 255, 255), 2, cv2.LINE_AA)
        panels.append(im)
    if panels:
        cv2.imwrite(str(work / 'solve.jpg'), np.hstack(panels), [cv2.IMWRITE_JPEG_QUALITY, 88])
        print(f'Look at: {work.as_posix()}/solve.jpg (grid lines must lie flat on their surfaces), {work.as_posix()}/tex/*.jpg')


# ---------------------------------------------------------------- check
def edges(a: np.ndarray) -> np.ndarray:
    a = cv2.GaussianBlur(a.astype(np.float32), (0, 0), 1.2)
    g = np.hypot(cv2.Sobel(a, cv2.CV_32F, 1, 0), cv2.Sobel(a, cv2.CV_32F, 0, 1))
    return np.minimum(g / (cv2.GaussianBlur(g, (0, 0), 25) + 4), 4)


def offsets(film: np.ndarray, made: np.ndarray, s: float) -> np.ndarray:
    """Where blocks of the render are found in the frame: x offset, y offset, x, y, in frame pixels."""
    A, B = edges(cv2.cvtColor(film, cv2.COLOR_BGR2GRAY)), edges(cv2.cvtColor(made, cv2.COLOR_BGR2GRAY))
    h, w = A.shape
    b, r, out = 64, 24, []
    for y in range(r, h - b - r, 44):
        for x in range(r, w - b - r, 44):
            t = B[y:y + b, x:x + b]
            if t.std() < .45:
                continue
            m = cv2.matchTemplate(A[y - r:y + b + r, x - r:x + b + r], t, cv2.TM_CCOEFF_NORMED)
            _, top, _, (px, py) = cv2.minMaxLoc(m)
            m[max(0, py - 7):py + 8, max(0, px - 7):px + 8] = -1
            if top > .6 and top - m.max() > .12:
                out.append(((px - r) * s, (py - r) * s, (x + b / 2) * s, (y + b / 2) * s))
    return np.array(out).reshape(-1, 4)


def patches(film: np.ndarray, made: np.ndarray, s: float) -> list[tuple[float, int, int, str]]:
    """Where the render's light or colour differs most from the frame, block by block, in words."""
    A, B = (cv2.cvtColor(cv2.GaussianBlur(i, (0, 0), 4).astype(np.float32) / 255, cv2.COLOR_BGR2LAB) for i in (film, made))
    h, w = A.shape[:2]
    n = max(24, w // 8)
    out = []
    for y in range(0, h - n + 1, n):
        for x in range(0, w - n + 1, n):
            d = (B[y:y + n, x:x + n] - A[y:y + n, x:x + n]).reshape(-1, 3).mean(0)
            size = float(np.linalg.norm(d))
            words = [('brighter' if d[0] > 0 else 'darker', abs(d[0])), ('redder' if d[1] > 0 else 'greener', abs(d[1])), ('yellower' if d[2] > 0 else 'bluer', abs(d[2]))]
            out.append((size, int((x + n / 2) * s), int((y + n / 2) * s), ' and '.join(f'{word} by {v:.0f}' for word, v in sorted(words, key=lambda item: -item[1])[:2] if v > 3)))
    return out


def check(O: dict) -> None:
    """A round in numbers and one picture: footage left, render right, and per surface how the colour compares."""
    work, marks = Path(O['work']), read(Path(O['work']) / 'marks.json')
    rows, every, ratios, looks, far, loose = [], [], defaultdict(list), [], [], []
    linear = lambda a: np.where(a / 255 <= .04045, a / 255 / 12.92, ((a / 255 + .055) / 1.055) ** 2.4)
    for k in O['frames']:
        path = work / 'renders' / f'r_{k:03d}.png'
        if not path.exists():
            continue
        film, made = frame(work, k), cv2.imread(str(path))
        s = max(film.shape[:2]) / min(850, max(film.shape[:2]))
        film_s = cv2.resize(film, None, fx=1 / s, fy=1 / s, interpolation=cv2.INTER_AREA)
        made_s = cv2.resize(made, film_s.shape[1::-1], interpolation=cv2.INTER_AREA if made.shape[0] > film_s.shape[0] else cv2.INTER_CUBIC)
        rows.append(np.hstack([film_s, made_s, np.zeros((film_s.shape[0], 10, 3), np.uint8)]))
        cv2.putText(rows[-1], f'#{k}', (6, 22), FONT, .7, (255, 255, 255), 2, cv2.LINE_AA)
        off = offsets(film_s, made_s, s)
        seen = patches(film_s, made_s, s)
        looks.append(float(np.mean([p[0] for p in seen])))
        far += [(p[0], k, *p[1:]) for p in seen]
        if len(off) >= 3:
            size = np.hypot(off[:, 0], off[:, 1])
            every += list(size)
            worst = off[np.argsort(-size)[:3]]
            if np.median(size) > 2:
                loose.append(k)
            print(f"frame {k}: {np.median(size):.1f} px off at the median of {len(off)} places; worst " + ', '.join(f'({x:.0f},{y:.0f}) by {dx:+.0f},{dy:+.0f}' for dx, dy, x, y in worst))
        else:
            print(f'frame {k}: too few matching places, judge it by eye')
        for surface, shape in marks.get('regions', {}).get(str(k), {}).items():
            mask = np.zeros(film.shape[:2], np.uint8)
            cv2.fillPoly(mask, [p.astype(np.int32) for p in polygons(shape)], 255)
            mask = cv2.erode(cv2.resize(mask, film_s.shape[1::-1], interpolation=cv2.INTER_NEAREST), np.ones((9, 9), np.uint8)) > 0
            if mask.sum() > 300:
                a, b = linear(film_s[mask].astype(np.float32)).mean(0), linear(made_s[mask].astype(np.float32)).mean(0)
                ratios[surface].append((b / np.maximum(a, 1e-3))[::-1])
    if every:
        print(f'ALL FRAMES: {np.median(every):.1f} px off at the median, 80% within {np.percentile(every, 80):.1f} px')
    if loose:
        print(f'Frames {loose} are more than 2 px off as a whole: what fills them is in the wrong place or the wrong size. Fix that before any colour.')
    if looks:
        print(f'LIGHT AND COLOUR: {np.mean(looks):.1f} away on average (under 6 is close, over 10 shows at a glance). Furthest:')
        taken: list[tuple[int, int, int]] = []
        for size, k, x, y, words in sorted(far, reverse=True):
            if all(k != q[0] or np.hypot(x - q[1], y - q[2]) > 120 for q in taken):
                taken.append((k, x, y))
                print(f'  frame {k} at ({x},{y}): {words}')
            if len(taken) == 6:
                break
    for surface, r in ratios.items():
        m = np.exp(np.log(np.maximum(np.array(r), 1e-3)).mean(0))
        print(f'colour, render / footage (linear r g b): {surface} {m[0]:.2f} {m[1]:.2f} {m[2]:.2f}')
    if rows:
        per = 3 if rows[0].shape[0] > rows[0].shape[1] * .6 else 2
        blank = np.zeros_like(rows[0])
        lines = [np.hstack((rows[i:i + per] + [blank] * per)[:per]) for i in range(0, len(rows), per)]
        cv2.imwrite(str(work / 'round.jpg'), np.vstack(lines), [cv2.IMWRITE_JPEG_QUALITY, 86])
        print(f'Look at: {work.as_posix()}/round.jpg (footage left, render right)')


if __name__ == '__main__':
    {'prep': prep, 'solve': solve, 'check': check}[sys.argv[1]](read(Path(sys.argv[2])))
