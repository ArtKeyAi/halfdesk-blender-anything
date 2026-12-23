#!/usr/bin/env python3
"""Run one command of the blender-anything skill on a Google Colab GPU runtime (through the Colab CLI), from this folder.

For a device with no Blender or graphics card: the skill's scripts and Blender run on the person's own Colab instead.
tools/blender_run.py sends commands here when "Where Blender renders" is Google Colab. Run it from the suite folder, with paths relative to that folder:

    python tools/colab_run.py .venv/bin/python skills/blender-anything/scripts/frames.py extract input/clip.mp4 work/frames --fps 4
    python tools/colab_run.py blender -b -P work/build_scene.py -- work/solution.json output/scene.blend
    python tools/colab_run.py --status
    python tools/colab_run.py --stop          shut the runtime down when the run is finished (always do this)

Before the command, every file in this folder that changed since the last call goes up to the runtime. After it,
every file the command made or changed comes back here, so the frames, sheets, solution, .blend and renders are
local as soon as the command ends. Hidden folders (.git, .colab and so on) are never sent.

On the runtime, `.venv/bin/python` (and `python`) is its Python 3, which comes with numpy, scipy and pillow, so
nothing is installed on this computer. `blender` is Blender 5.3 (linux x64, downloaded to the runtime on first
use); it renders on the runtime's GPU. ffmpeg and ffprobe are already on the runtime. The exit code is the command's own.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from fnmatch import fnmatch
from pathlib import Path

ROOT = Path.cwd()
STATE = ROOT / '.colab' / 'sync.json'
SESSION = os.environ.get('COLAB_RUN_SESSION', 'blender-anything')
GPUS = os.environ.get('COLAB_RUN_GPU', 'L4,T4,L4').split(',')  # tried in this order; empty for a CPU runtime
BLENDER_URL = 'https://download.blender.org/release/Blender5.3/blender-5.3.1-linux-x64.tar.xz'
MAX_FILE = 300 * 1024 * 1024
ENV = {**os.environ, 'PYTHONIOENCODING': 'utf-8', 'PYTHONUNBUFFERED': '1'}
CHUNK = 512 * 1024  # files move in parts this big, each retried, so a slow or flaky link doesn't time out


def say(msg: str) -> None:
    print(f'[colab-run] {msg}', flush=True)


def colab(*args: str, capture: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(['colab', *args], stdin=subprocess.DEVNULL, text=True, capture_output=capture, encoding='utf-8', errors='replace', env=ENV)


def transfer(*args: str, tries: int = 5) -> bool:
    """One `colab upload` or `colab download`, retried: the CLI times out on a slow link."""
    for n in range(1, tries + 1):
        res = colab(*args)
        out = (res.stdout + res.stderr).lower()
        if res.returncode == 0 and 'failed' not in out and 'error' not in out:
            return True
        if n == tries:
            print(res.stdout + res.stderr)
        time.sleep(3 * n)
    return False


def upload(local: Path, remote: str) -> bool:
    data = local.read_bytes()
    if len(data) <= CHUNK:
        return transfer('upload', '-s', SESSION, str(local), remote)
    with tempfile.TemporaryDirectory() as td:
        for i in range(0, len(data), CHUNK):
            part = Path(td) / f'part{i // CHUNK:04d}'
            part.write_bytes(data[i:i + CHUNK])
            if not transfer('upload', '-s', SESSION, str(part), f'{remote}.part{i // CHUNK:04d}'):
                return False
    return True


def download(remote: str, parts: int, local: Path) -> bool:
    with tempfile.TemporaryDirectory() as td, open(local, 'wb') as out:
        for i in range(parts):
            part = Path(td) / f'part{i:04d}'
            if not transfer('download', '-s', SESSION, f'{remote}.part{i:04d}', str(part)):
                return False
            out.write(part.read_bytes())
    return True


def load_state() -> dict:
    try:
        return json.loads(STATE.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def save_state(state: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=1), encoding='utf-8')


def session_alive() -> bool:
    res = colab('sessions')
    return any(SESSION in line for line in (res.stdout + res.stderr).splitlines())


def video_of(scene: str) -> str | None:
    """The footage a scene was made from, or None when nothing says."""
    for path in (ROOT / 'work' / scene / 'quick.json', ROOT / 'out' / scene / 'summary.json'):
        try:
            video = json.loads(path.read_text(encoding='utf-8')).get('video')
        except (OSError, ValueError, AttributeError):
            continue
        if video:
            return str(video).replace('\\', '/')
    return None


def needed(rel: str, scene: str, others: set[str], video: str | None) -> bool:
    """Whether the runtime can have a use for a file. An upload is slow, and grows with every scene and video here."""
    parts = rel.split('/')
    if parts[0] in ('docs', 'dashboard', 'data') or parts[:2] == ['work', 'keep'] or fnmatch(parts[-1], 'keys_*.jpg') or parts[-1] in ('sheet.jpg', 'solve.jpg', 'round.jpg') or rel.endswith(('.blend1', '.part')):
        return False
    if parts[:2] == ['work', 'view'] and parts[-1] not in ('options.json', 'steps.sh'):
        return False  # the viewer's scratch files, up to a gigabyte a scene, and made anew each time
    if not scene:
        return True
    if parts[0] == 'work' and scene not in (parts[1], parts[2] if parts[1] in ('view', 'samples') and len(parts) > 2 else ''):
        return False
    if parts[0] == 'out' and len(parts) > 2 and parts[1] in others:
        return False
    if parts[0] == 'out' and 'view' in parts[2:3] and parts[-1] != 'view.json':
        return False
    return not (video and rel != video and parts[0] in ('inbox', 'examples') and rel.lower().endswith(('.mp4', '.mov')))


def local_files() -> dict[str, list[float]]:
    out: dict[str, list[float]] = {}
    scene = os.environ.get('BLENDER_ANYTHING_SCENE', '')
    others = {d.name for d in (ROOT / 'out').iterdir() if d.is_dir() and d.name != scene} if scene and (ROOT / 'out').is_dir() else set()
    video = video_of(scene) if scene else None
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if not d.startswith('.') and d not in ('node_modules', '__pycache__')]
        for name in filenames:
            p = Path(dirpath) / name
            rel = p.relative_to(ROOT).as_posix()
            if not needed(rel, scene, others, video):
                continue
            try:
                st = p.stat()
            except OSError:
                continue
            if st.st_size > MAX_FILE:
                continue
            out[rel] = [st.st_size, round(st.st_mtime, 3)]
    return out


# Runs in the Colab kernel. A plain subprocess writes past the kernel, so every line is read and printed.
REMOTE = r'''
import json, os, shutil, subprocess, tarfile, threading, time
from pathlib import Path
proj = Path('/content/proj'); proj.mkdir(parents=True, exist_ok=True)
venv = proj / '.venv' / 'bin'
if not (venv / 'python').exists():
    venv.mkdir(parents=True, exist_ok=True); os.symlink(shutil.which('python3'), venv / 'python')
if not Path('/usr/local/bin/python').exists() and shutil.which('python') is None:
    os.symlink(shutil.which('python3'), '/usr/local/bin/python')
up = Path('/content/up.tar.gz')
parts = sorted(Path('/content').glob('up.tar.gz.part*'))
if parts:
    with open(up, 'wb') as joined:
        for q in parts: joined.write(q.read_bytes()); q.unlink()
if up.exists():
    with tarfile.open(up) as t:
        names = [m.name for m in t.getmembers() if m.isfile()]
        t.extractall(proj, filter='data')
    up.unlink()
    for n in names: os.utime(proj / n, (1, 1))  # sent from here: never sent back unless changed there
    print(f'[colab-run] {len(names)} file(s) synced up', flush=True)
CMD = __CMD__
if NEED_BLENDER and not Path('/content/blender/blender').exists():
    print('[colab-run] Setting up Blender 5.3 on the runtime (first use only)...', flush=True)
    env = {**os.environ, 'DEBIAN_FRONTEND': 'noninteractive'}
    subprocess.run(['apt-get', 'update', '-qq'], check=True, env=env, stdout=subprocess.DEVNULL)
    subprocess.run(['apt-get', 'install', '-y', '-qq', 'libxrender1', 'libxi6', 'libxxf86vm1', 'libxfixes3', 'libgl1', 'libxkbcommon0', 'libsm6', 'libx11-6', 'xz-utils'], check=True, env=env, stdout=subprocess.DEVNULL)
    subprocess.run(['wget', '-q', '-O', '/content/blender.tar.xz', BLENDER_URL], check=True)
    Path('/content/blender').mkdir(exist_ok=True)
    subprocess.run(['tar', '-xf', '/content/blender.tar.xz', '-C', '/content/blender', '--strip-components=1'], check=True)
    os.remove('/content/blender.tar.xz')
    if not Path('/usr/local/bin/blender').exists(): os.symlink('/content/blender/blender', '/usr/local/bin/blender')
    print('[colab-run]', subprocess.check_output(['/content/blender/blender', '--version'], text=True).splitlines()[0], flush=True)
start = time.time() - 1
mark = Path('/content/.last_sync')
since = start  # only what this command made or touched comes back (touch a background job's outputs to fetch them)
print('[colab-run] $ ' + ' '.join(CMD), flush=True)
proc = subprocess.Popen(CMD, cwd=proj, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace')
last = [time.time()]
def beat():
    while proc.poll() is None:
        time.sleep(20)
        if time.time() - last[0] > 120:
            print(f'[colab-run] still running ({int((time.time() - start) / 60)} min)', flush=True); last[0] = time.time()
threading.Thread(target=beat, daemon=True).start()
noise = ('Fra:', '| Remaining', 'Sample ', 'Synchronizing object', 'Updating ', 'Loading denoising', 'Compiling shader')
for line in proc.stdout:
    line = line.rstrip()
    if any(k in line for k in noise): continue
    print(line, flush=True); last[0] = time.time()
rc = proc.wait()
changed = []
for dirpath, dirnames, filenames in os.walk(proj):
    dirnames[:] = [d for d in dirnames if not d.startswith('.') and d != '__pycache__']
    for n in filenames:
        p = Path(dirpath) / n
        if p.stat().st_mtime >= since: changed.append(p.relative_to(proj).as_posix())
mark.write_text(str(start))
down = Path('/content/down.tar')
if down.exists(): down.unlink()
if changed:
    with tarfile.open(down, 'w') as t:
        for n in changed: t.add(proj / n, arcname=n)
for q in Path('/content').glob('down.tar.part*'): q.unlink()
nparts = 0
if changed:
    blob = down.read_bytes(); down.unlink()
    for i in range(0, len(blob), CHUNK):
        Path(f'/content/down.tar.part{i // CHUNK:04d}').write_bytes(blob[i:i + CHUNK]); nparts += 1
print(f'__COLAB_RUN__ {json.dumps({"rc": rc, "files": len(changed), "parts": nparts})}', flush=True)
'''


def run_exec(code: str, timeout: int) -> tuple[int, int, int] | None:
    with tempfile.NamedTemporaryFile('w', suffix='.py', delete=False, encoding='utf-8') as tf:
        tf.write(code)
        path = tf.name
    result = None
    lost = False
    try:
        proc = subprocess.Popen(['colab', 'exec', '-s', SESSION, '-f', path, '--timeout', str(timeout)], stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', env=ENV)
        killer = None

        def end() -> None:
            if proc.poll() is None:
                subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'] if os.name == 'nt' else ['kill', str(proc.pid)], capture_output=True)

        for line in proc.stdout:
            if line.startswith('__COLAB_RUN__ '):
                info = json.loads(line.split(' ', 1)[1])
                result = (info['rc'], info['files'], info.get('parts', 1))
                continue
            print(line, end='', flush=True)
            if 'Connection was lost' in line and killer is None:
                lost = True
                killer = threading.Timer(8, end)
                killer.start()
        proc.wait()
        if killer:
            killer.cancel()
    finally:
        os.unlink(path)
    if lost and result is None:
        say('The connection to Colab was lost. Run the same command again: files already made are kept.')
    return result


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, ValueError):
            pass
    args = sys.argv[1:]
    if not args or args[0] in ('-h', '--help'):
        print(__doc__)
        return 0
    if args[0] == '--status':
        print(colab('sessions').stdout.strip() or 'No Colab sessions.')
        return 0
    if args[0] == '--stop':
        res = colab('stop', '-s', SESSION)
        say((res.stdout + res.stderr).strip() or f'Stopped {SESSION}.')
        state = load_state()
        state.pop('files', None)
        save_state(state)
        print(colab('sessions').stdout.strip() or 'No Colab sessions running now.')
        return 0
    if args[0] == '--':
        args = args[1:]

    state = load_state()
    if not session_alive():
        for n, gpu in enumerate(GPUS):
            say(f"Starting a Colab {gpu or 'CPU'} runtime '{SESSION}'...")
            res = colab('new', '-s', SESSION, *(['--gpu', gpu] if gpu else []))
            text = res.stdout + res.stderr
            if res.returncode == 0 and session_alive():
                break
            if '503' in text and n + 1 < len(GPUS):
                say(f'Google has no {gpu} free right now. Trying ' + ('again' if GPUS[n + 1] == gpu else f'the smaller {GPUS[n + 1]}') + '.')
                time.sleep(5)
                continue
            print(text)
            say('Google has no GPU free right now. Try again in a while, or set Where Blender renders to This device.' if '503' in text else 'Could not start a Colab runtime.')
            return 1
        state = {'session': SESSION, 'files': {}}
    known = state.get('files', {})
    now = local_files()
    changed = [n for n, v in now.items() if known.get(n) != v]
    if changed:
        with tempfile.TemporaryDirectory() as td:
            tar_path = Path(td) / 'up.tar.gz'
            with tarfile.open(tar_path, 'w:gz') as t:
                for n in changed:
                    t.add(ROOT / n, arcname=n)
            mb = tar_path.stat().st_size / 1e6
            if mb > 1:
                say(f'Sending {len(changed)} file(s), {mb:.1f} MB...')
            if not upload(tar_path, '/content/up.tar.gz'):
                say('Upload to Colab failed after retries. Run the same command again.')
                return 1

    cmd = list(args)
    need_blender = Path(cmd[0]).name == 'blender' or (cmd[0] == 'bash' and len(cmd) > 1 and 'blender -b' in (ROOT / cmd[1]).read_text(encoding='utf-8'))
    code = REMOTE.replace('__CMD__', json.dumps(cmd)).replace('NEED_BLENDER', str(need_blender)).replace('BLENDER_URL', repr(BLENDER_URL)).replace('CHUNK', str(CHUNK))
    timeout = int(os.environ.get('COLAB_RUN_TIMEOUT', '5400'))
    result = run_exec(code, timeout)
    for n in changed:
        known[n] = now[n]
    state['files'] = known
    save_state(state)
    if result is None:
        return 75
    rc, nfiles, nparts = result
    if nfiles:
        with tempfile.TemporaryDirectory() as td:
            local_tar = Path(td) / 'down.tar'
            if not download('/content/down.tar', nparts, local_tar):
                say('Download from Colab failed after retries. Run the same command again.')
                return 1
            got = []
            with tarfile.open(local_tar) as t:
                for m in t.getmembers():
                    if not m.isfile():
                        continue
                    dest = (ROOT / m.name).resolve()
                    if ROOT.resolve() not in dest.parents:
                        continue
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    src = t.extractfile(m)
                    if src is None:
                        continue
                    dest.write_bytes(src.read())
                    got.append(dest.relative_to(ROOT.resolve()).as_posix())
            for n in got:
                st = (ROOT / n).stat()
                known[n] = [st.st_size, round(st.st_mtime, 3)]
            save_state(state)
            shown = ', '.join(got[:8]) + (f' and {len(got) - 8} more' if len(got) > 8 else '')
            say(f'{len(got)} file(s) back here: {shown}')
    if rc != 0:
        say(f'The command exited with {rc}.')
    return rc


if __name__ == '__main__':
    sys.exit(main())
