"""The footage side of make_view.py: corners, the frame-by-frame camera, and packing. Runs in the suite's .venv.

    python tools/view/track.py corners|follow|pack work/view/<scene>/options.json
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.optimize import least_squares

step, opt_path = sys.argv[1:3]
O = json.loads(Path(opt_path).read_text(encoding='utf-8'))
WORK, VIEW, FOLDER = Path(O['work']), Path(O['view']), Path(O['folder'])
SOL = json.loads((FOLDER / 'solution.json').read_text(encoding='utf-8'))
SUMMARY = json.loads((FOLDER / 'summary.json').read_text(encoding='utf-8')) if (FOLDER / 'summary.json').exists() else {}
W, H = SOL['image_size']
F, K1 = SOL['f'], SOL['k1']
K = np.array([[F, 0, W / 2], [0, F, H / 2], [0, 0, 1.0]])
DIST = np.array([K1, 0, 0, 0.0])
FPS = float(O['fps'])
SOLVE_FPS = float(SOL.get('extract_fps') or 4)
CROP = int(round(H * O['crop_top'] / 2) * 2)


def frame_files() -> list[Path]:
    return sorted((WORK / 'frames').glob('f_*.png'))


def grab(video: str) -> list[Path]:
    """Every frame of the comparison, at FPS, with the solver's own timing (frame k is the one at (k - 1) / fps)."""
    out = WORK / 'frames'
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', video, '-vf', f'fps={FPS}:round=up,scale={W}:{H}', str(out / 'f_%04d.png')], check=True)
    return frame_files()


def at_solved(k: int) -> int:
    """The comparison frame nearest to solved frame k."""
    return int(round((k - 1) / SOLVE_FPS * FPS))


def grey(path: Path) -> np.ndarray:
    return cv2.createCLAHE(2.0, (8, 8)).apply(cv2.cvtColor(cv2.imread(str(path)), cv2.COLOR_BGR2GRAY))


def corners() -> None:
    files = grab(SUMMARY.get('video') or O.get('video') or '')
    if not files:
        sys.exit('No frames came out of the footage.')
    last, out = len(files) - 1, {}
    for k in sorted(map(int, SOL['cameras'])):
        i = min(at_solved(k), last)
        img = grey(files[i])
        mask = np.zeros_like(img)
        mask[CROP:, :] = 255  # what the comparison leaves out never steers the camera
        pts = cv2.goodFeaturesToTrack(img, 500, 0.006, 9, mask=mask, blockSize=5)
        if pts is None:
            continue
        flat = cv2.undistortPoints(pts, K, DIST).reshape(-1, 2)
        out[str(k)] = {'frame': i, 'px': pts.reshape(-1, 2).tolist(), 'ray': flat.tolist()}
    (WORK / 'corners.json').write_text(json.dumps(out))
    print(f"{len(files)} frames, corners in {len(out)} solved ones")


def cam_of(entry: dict) -> tuple[np.ndarray, np.ndarray]:
    R = np.array(entry['R'])  # world to camera, x right, y down, z forward
    return cv2.Rodrigues(R)[0].ravel(), -R @ np.array(entry['pos'])


def follow() -> None:
    files = frame_files()
    grey_of = [grey(f) for f in files]
    corner = json.loads((WORK / 'corners.json').read_text())
    hits = json.loads((WORK / 'hits.json').read_text())
    seen: list[list[tuple[np.ndarray, np.ndarray, float]]] = [[] for _ in files]  # per frame: 3D points, pixels, weight
    lk = dict(winSize=(21, 21), maxLevel=4, criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 40, 0.01))
    solved = sorted(int(k) for k in corner)
    where = {k: corner[str(k)]['frame'] for k in solved}
    for n, k in enumerate(solved):
        ok = np.array([h is not None for h in hits[str(k)]])
        if ok.sum() < 8:
            continue
        px0 = np.array(corner[str(k)]['px'], np.float32)[ok]
        X = np.array([h for h in hits[str(k)] if h is not None])
        # A corner in a solved frame is off by the solve's own miss there. Refit that against the solved camera, so
        # the tracks start from where the model says each corner is.
        lo = where[solved[n - 1]] if n else 0
        hi = where[solved[n + 1]] if n + 1 < len(solved) else len(files) - 1
        for end in (lo, hi):
            step_ = -1 if end < where[k] else 1
            pts, keep, base = px0.reshape(-1, 1, 2), np.arange(len(px0)), where[k]
            if step_ == 1:
                seen[base].append((X, px0.astype(float), 1.0))
            for i in range(base + step_, end + step_, step_):
                new, st, _ = cv2.calcOpticalFlowPyrLK(grey_of[i - step_], grey_of[i], pts, None, **lk)
                back, st2, _ = cv2.calcOpticalFlowPyrLK(grey_of[i], grey_of[i - step_], new, None, **lk)
                good = (st.ravel() == 1) & (st2.ravel() == 1) & (np.linalg.norm(back - pts, axis=2).ravel() < 0.8)
                good &= (new[:, 0, 0] > 2) & (new[:, 0, 0] < W - 3) & (new[:, 0, 1] > max(2, CROP)) & (new[:, 0, 1] < H - 3)
                pts, keep = new[good], keep[good]
                if len(keep) < 6:
                    break
                w = 1 - abs(i - base) / (abs(end - base) + 1)
                seen[i].append((X[keep], pts.reshape(-1, 2).astype(float), w))
    # Start from the solved cameras, blended in time; then fit each frame to its tracked points.
    t = np.array([where[k] for k in solved], float)
    poses = np.array([np.concatenate(cam_of(SOL['cameras'][str(k)])) for k in solved])
    start = np.array([[np.interp(i, t, poses[:, c]) for c in range(6)] for i in range(len(files))])
    fit, miss = start.copy(), np.full(len(files), np.nan)
    for i, groups in enumerate(seen):
        if not groups or sum(len(g[0]) for g in groups) < 12:
            continue
        X = np.concatenate([g[0] for g in groups])
        px = np.concatenate([g[1] for g in groups])
        w = np.sqrt(np.concatenate([np.full(len(g[0]), g[2]) for g in groups]))
        s0 = start[i]

        def res(v: np.ndarray) -> np.ndarray:
            q = cv2.projectPoints(X, v[:3], v[3:], K, DIST)[0].reshape(-1, 2)
            # A light pull to the solved path keeps a frame with few or one-sided tracks from drifting.
            return np.concatenate([((q - px) * w[:, None]).ravel() / 2.0, (v[:3] - s0[:3]) * 60, (v[3:] - s0[3:]) * 60])

        r = least_squares(res, s0, loss='soft_l1', method='trf', max_nfev=60)
        fit[i] = r.x
        q = cv2.projectPoints(X, r.x[:3], r.x[3:], K, DIST)[0].reshape(-1, 2)
        miss[i] = np.median(np.linalg.norm(q - px, axis=1))
    fit = gaussian_filter1d(fit, 0.8, axis=0, mode='nearest')  # tracking noise, not the hand
    out = []
    for v in fit:
        R = cv2.Rodrigues(v[:3])[0]
        out.append({'R': R.tolist(), 'pos': (-R.T @ v[3:]).tolist()})
    (WORK / 'path.json').write_text(json.dumps({'fps': FPS, 'cameras': out}))
    print(f'camera followed through {len(files)} frames, {np.nanmedian(miss):.2f} px median between model and footage')


def smooth_light(light: np.ndarray, tint: np.ndarray) -> np.ndarray:
    """Takes the render noise out of the baked light. Light = surface colour x how lit it is: only the second is smoothed,
    so wood grain and print stay sharp. Shiny and glowing things, whose light isn't in their colour, are smoothed whole."""
    color, inside = tint[..., :3], tint[..., 3] > .5
    matt = color.max(-1, keepdims=True) > .03
    shade = np.where(matt, light / np.maximum(color, .02), light)
    span = np.log1p(np.clip(shade, 0, 64) * 8)
    span[~inside] = 0
    # An edge-aware pass, then the leftover speckle; both stay inside their own piece of the picture.
    calm = cv2.bilateralFilter(cv2.medianBlur(span, 5), 9, .35, 4)
    keep = cv2.erode(inside.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    calm = np.where(keep[..., None], calm, cv2.medianBlur(span, 3))
    shade = np.expm1(calm) / 8
    out = np.where(matt, shade * np.maximum(color, .02), shade)
    return np.where(inside[..., None], out, light)


def swap_in(path: Path, data: bytes) -> None:
    """Writes a file whole: the dashboard reads these while they are being made, and must never see half of one."""
    part = path.with_name(path.name + '.part')
    part.write_bytes(data)
    for _ in range(400):  # Windows can refuse the swap while someone has the old file open
        try:
            return os.replace(part, path)
        except PermissionError:
            time.sleep(.025)
    path.write_bytes(data)
    part.unlink(missing_ok=True)


def sheet(files: list[Path]) -> None:
    """compare.jpg: nine moments of the clip, footage left and render right."""
    pairs = [cv2.imread(str(WORK / 'pair' / f'p_{int(i):04d}.png')) for i in np.linspace(0, len(files) - 1, min(9, len(files)))]
    k = min(1.0, 640 / pairs[0].shape[1])
    pairs = [np.pad(cv2.resize(p, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), ((0, 12), (0, 12), (0, 0)), constant_values=255) for p in pairs]
    pairs += [np.full_like(pairs[0], 255)] * (-len(pairs) % 3)
    rows = np.vstack([np.hstack(pairs[i:i + 3]) for i in range(0, len(pairs), 3)])
    swap_in(FOLDER / 'compare.jpg', cv2.imencode('.jpg', rows, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes())


def summarise(objects: list[dict]) -> None:
    """summary.json: the run writes the scale and the sizes; what the files already say is filled in here."""
    name = O['scene']
    count = {k: sum(o.get('status') == k for o in objects) for k in ('measured', 'estimated', 'guessed')}
    files = {'blend': f'out/{name}/{name}.blend', 'overview': f'out/{name}/overview.jpg', 'comparison': f'out/{name}/compare.jpg', 'evidence': f'out/{name}/{name}-evidence.md'}
    scale = {'method': '', 'value': 'an unmeasured size', 'guess': True} | (SUMMARY.get('scale') or {})
    out = {**SUMMARY, 'scene': name, 'video': SUMMARY.get('video') or O.get('video') or '', 'scale': scale, 'sizes': SUMMARY.get('sizes') or [],
           'counts': count if objects else SUMMARY.get('counts') or count, 'files': files | (SUMMARY.get('files') or {})}
    swap_in(FOLDER / 'summary.json', json.dumps(out, indent=1, ensure_ascii=False).encode('utf-8'))


def pack() -> None:
    VIEW.mkdir(parents=True, exist_ok=True)
    old = json.loads((VIEW / 'view.json').read_text(encoding='utf-8')) if (VIEW / 'view.json').exists() else {}
    path = json.loads((WORK / 'path.json').read_text())
    match = old.get('match')
    if O['skip'] != 'match':
        pair = WORK / 'pair'
        if pair.exists():
            shutil.rmtree(pair)
        pair.mkdir()
        files = frame_files()
        h = (H - CROP) // 2 * 2
        w = W // 2 * 2
        for i, f in enumerate(files):
            left = cv2.undistort(cv2.imread(str(f)), K, DIST)[CROP:CROP + h, :w]
            right = cv2.imread(str(WORK / 'renders' / f'r_{i:04d}.png'))[CROP:CROP + h, :w]
            cv2.imwrite(str(pair / f'p_{i:04d}.png'), np.hstack([left, right]), [cv2.IMWRITE_PNG_COMPRESSION, 1])
        # A keyframe every 5 frames, so scrubbing the comparison is quick.
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-framerate', str(FPS), '-i', str(pair / 'p_%04d.png'), '-vf', 'scale=out_color_matrix=bt709,format=yuv420p',
                        '-c:v', 'libx264', '-crf', '16', '-preset', 'medium', '-g', '5', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
                        '-movflags', '+faststart', str(WORK / 'match.mp4')], check=True)
        swap_in(VIEW / 'match.mp4', (WORK / 'match.mp4').read_bytes())
        mid = len(files) // 3
        cv2.imwrite(str(VIEW / 'still.jpg'), cv2.imread(str(WORK / 'renders' / f'r_{mid:04d}.png'))[CROP:CROP + h, :w], [cv2.IMWRITE_JPEG_QUALITY, 90])
        if not SUMMARY.get('sample'):  # a sample keeps the sheet its own script made
            sheet(files)
            if (VIEW / 'overview.jpg').exists():
                swap_in(FOLDER / 'overview.jpg', (VIEW / 'overview.jpg').read_bytes())
        match = {'file': 'match.mp4', 'width': w, 'height': h, 'fps': FPS, 'frames': len(files), 'crop_top': O['crop_top']}
    objects = old.get('objects', [])
    model = old.get('model')
    if O['skip'] != 'model':
        meta = json.loads((WORK / 'mesh.json').read_text(encoding='utf-8'))
        objects = meta['objects']
        # One file: positions, picture coordinates and object numbers (16-bit), then the triangles (32-bit).
        head = b''.join((WORK / name).read_bytes() for name in ('pos.bin', 'uv.bin', 'oid.bin'))
        head += b'\0' * (-len(head) % 4)
        swap_in(VIEW / 'model.bin', head + (WORK / 'index.bin').read_bytes())
        # In strips: at 4096 px a whole float picture and its in-betweens would take gigabytes.
        light, tint = np.load(WORK / 'atlas.npy', mmap_mode='r'), np.load(WORK / 'tint.npy', mmap_mode='r')
        n, rim = light.shape[0], 16
        img = np.empty(light.shape, np.uint8)
        for y in range(0, n, 512):
            top, end = max(0, y - rim), min(n, y + 512 + rim)
            linear = smooth_light(light[top:end].astype(np.float32), tint[top:end].astype(np.float32)) * np.float32(2.0 ** meta['exposure'])
            srgb = np.where(linear <= .0031308, linear * 12.92, 1.055 * np.clip(linear, 0, None) ** (1 / 2.4) - .055)
            img[y:min(n, y + 512)] = (np.clip(srgb, 0, 1) * 255 + .5).astype(np.uint8)[y - top:y - top + min(512, n - y)]
        del light, tint
        for quality in (90, 84, 76, 66):  # a dashboard reads at most 5 MB of a file
            webp = cv2.imencode('.webp', img[::-1, :, ::-1], [cv2.IMWRITE_WEBP_QUALITY, quality])[1]
            if len(webp) < 4_800_000:
                break
        swap_in(VIEW / 'atlas.webp', webp.tobytes())
        model = {k: meta[k] for k in ('min', 'max', 'verts', 'tris', 'panels', 'center')} | {'file': 'model.bin', 'atlas': 'atlas.webp'}
        print(f"model: {meta['tris']} triangles, {len(objects)} objects, light picture {len(webp) / 1e6:.1f} MB")
    every = max(1, round(FPS / 15))
    rounded = lambda key: None if SOL.get(key) is None else round(float(SOL[key]), 2)  # cameras from a scan have no marks to miss
    out = {'version': 1, 'scene': O['scene'], 'made_at': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'match': match, 'model': model,
           'solve': {'cameras': len(SOL['cameras']), 'points': len(SOL['points']), 'median_px': rounded('median_px'), 'p90_px': rounded('p90_px')},
           'lens': {'f': F, 'width': W, 'height': H}, 'path': [{'R': [[round(v, 6) for v in r] for r in c['R']], 'pos': [round(v, 5) for v in c['pos']]} for c in path['cameras'][::every]],
           'objects': objects}
    swap_in(VIEW / 'view.json', json.dumps(out).encode('utf-8'))
    summarise(objects)


{'corners': corners, 'follow': follow, 'pack': pack}[step]()
