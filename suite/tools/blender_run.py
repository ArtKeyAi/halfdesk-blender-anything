#!/usr/bin/env python3
"""Run one command of the blender-anything skill, on this computer or on a Colab runtime, from the suite folder.

    python tools/blender_run.py .venv/bin/python skills/blender-anything/scripts/frames.py extract inbox/clip.mp4 work/frames --fps 4
    python tools/blender_run.py blender -b -P work/build_scene.py -- work/solution.json out/room/room.blend
    python tools/blender_run.py --status      what is ready, as JSON
    python tools/blender_run.py --stop        end of a run (shuts a Colab runtime down; does nothing on this computer)

"Where Blender renders" in the suite's Settings decides. On "This device", `blender` is the Blender found here and
`.venv/bin/python` stands for a private Python in ~/.blender-anything, made on first use with numpy, scipy, pillow and
opencv. On "Google Colab" the same command goes to tools/colab_run.py, which starts the person's own runtime; it is
never started unless they picked it. The exit code is the command's own; 3 means something is missing.

    python tools/blender_run.py --stop-colab  shuts the suite's Colab runtime down, whatever the setting says
"""

from __future__ import annotations

import glob
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WIN = os.name == 'nt'
# Outside the suite folder, so the suite can still be exported, and shared by every copy of it.
VENV = Path.home() / '.blender-anything' / 'venv'
VENV_PY = VENV / ('Scripts/python.exe' if WIN else 'bin/python')
PACKAGES = ['numpy>=1.24', 'scipy>=1.10', 'pillow>=10', 'opencv-python-headless>=4.8']
CONNECTION_LOST = 75  # what colab_run.py answers when Colab drops the line: the same command can simply run again
QUIET = {'creationflags': subprocess.CREATE_NO_WINDOW} if WIN else {}


def version_of(path: str) -> tuple[int, ...]:
    found = re.findall(r'(\d+)\.(\d+)(?:\.(\d+))?', path)
    return tuple(int(n or 0) for n in found[-1]) if found else (0,)


def find_blender() -> str | None:
    """BLENDER, then PATH, then the usual folders, newest version first."""
    named = os.environ.get('BLENDER')
    if named and Path(named).exists():
        return named
    on_path = shutil.which('blender')
    if on_path:
        return on_path
    home = Path.home()
    if WIN:
        spots = [r'C:\Program Files\Blender Foundation\*\blender.exe', str(home / 'Blender' / '*' / 'blender.exe')]
    elif sys.platform == 'darwin':
        spots = ['/Applications/Blender*.app/Contents/MacOS/Blender']
    else:
        spots = [str(home / 'blender*' / 'blender'), '/opt/blender*/blender']
    found = [path for spot in spots for path in glob.glob(spot)]
    return max(found, key=version_of) if found else None


def blender_version(path: str | None) -> str | None:
    """"5.3.1" for a Blender that starts, else None."""
    line = (out_of(path, '--version').splitlines() or [''])[0] if path else ''
    return line.replace('Blender', '').strip().split(' ')[0] or None


def too_old(version: str | None) -> bool:
    """The skill builds with Blender 5; an earlier one stops halfway through a rebuild."""
    return bool(version) and version_of(version) < (5,)


def engine() -> str:
    """Where commands run: the "engine" preference, which is this computer unless the person picked Colab."""
    asked = os.environ.get('BLENDER_ANYTHING_ENGINE', '').lower()
    if asked in ('local', 'colab'):
        return asked
    return 'colab' if 'colab' in preference('engine').lower() else 'local'


def preference(name: str) -> str:
    """A setting from preferences.md, or nothing when it was never changed."""
    prefs = ROOT / 'preferences.md'
    found = re.search(rf'^{name}:[ \t]*(.*)$', prefs.read_text(encoding='utf-8'), re.M) if prefs.exists() else None
    return found.group(1).strip().strip('"\'') if found else ''


def out_of(*cmd: str) -> str:
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60, **QUIET)
        return res.stdout.strip() if res.returncode == 0 else ''
    except (OSError, subprocess.TimeoutExpired):
        return ''


def colab_state(ask: bool) -> dict:
    """Whether the Colab CLI is here, signed in, and has this suite's runtime on. Asking takes a few seconds."""
    cli = shutil.which('colab')
    state = {'installed': bool(cli), 'signed_in': None, 'running': None}
    if cli and ask:
        try:
            res = subprocess.run([cli, 'sessions'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=40, stdin=subprocess.DEVNULL, **QUIET)
            text = res.stdout + res.stderr
            state['signed_in'] = res.returncode == 0 and 'authorize' not in text.lower() and 'sign in' not in text.lower()
            state['running'] = 'blender-anything' in text
        except (OSError, subprocess.TimeoutExpired):
            state['signed_in'] = False
    return state


def status() -> dict:
    blender = blender_version(find_blender())
    ffmpeg = out_of('ffmpeg', '-version').split(' ')[2:3]
    gpu = out_of('nvidia-smi', '--query-gpu=name', '--format=csv,noheader').splitlines()
    return {
        'engine': engine(),
        'blender': blender,
        'blender_too_old': too_old(blender),
        'ffmpeg': (ffmpeg[0].split('-')[0] if ffmpeg else None),
        'python': '.'.join(str(n) for n in sys.version_info[:3]),
        'packages': VENV_PY.exists(),
        'colab': colab_state(engine() == 'colab'),
        'gpu': gpu[0].replace('NVIDIA ', '').replace(' Laptop GPU', '') if gpu else None,
    }


def run_steps(steps: list[list[str]], script: str, tidy: list[str], folders: list[str]) -> int:
    """Several commands in a row. On this device, one by one. On Colab, as one script in one trip: only the results come
    back, because `tidy` (frames and other big scratch files) is removed on the runtime, never here. `folders` are made
    there first: an empty folder isn't sent."""
    if engine() != 'colab':
        for step in steps:
            code = subprocess.run([sys.executable, str(ROOT / 'tools' / 'blender_run.py'), *step], cwd=ROOT, stdout=sys.stdout, stderr=sys.stderr).returncode
            if code:
                return code
        return 0
    lines = ['set -e', 'mkdir -p ' + ' '.join(shlex.quote(path) for path in folders), *(shlex.join(step) for step in steps)]
    if tidy:
        lines.append('rm -rf ' + ' '.join(shlex.quote(path) for path in tidy))
    (ROOT / script).parent.mkdir(parents=True, exist_ok=True)
    (ROOT / script).write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
    for turn in range(2):
        code = subprocess.run([sys.executable, str(ROOT / 'tools' / 'blender_run.py'), 'bash', script], cwd=ROOT, stdout=sys.stdout, stderr=sys.stderr).returncode
        if code != CONNECTION_LOST or turn:
            break
        print('[blender-run] Trying once more', flush=True)
    return code


def stop_runtime() -> None:
    """After a job someone started with a button: a Colab runtime never stays on. Does nothing on this device."""
    if engine() == 'colab':
        print('Shutting the Colab runtime down', flush=True)
        subprocess.run([sys.executable, str(ROOT / 'tools' / 'colab_run.py'), '--stop'], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **QUIET)


def make_venv() -> None:
    if VENV_PY.exists():
        return
    print('[blender-run] making a private Python for this suite (first use only)', flush=True)
    VENV.parent.mkdir(parents=True, exist_ok=True)
    if shutil.which('uv'):
        subprocess.run(['uv', 'venv', '-q', '--python', '>=3.10', str(VENV)], check=True, **QUIET)
        subprocess.run(['uv', 'pip', 'install', '-q', '--python', str(VENV), *PACKAGES], check=True, **QUIET)
    else:
        subprocess.run([sys.executable, '-m', 'venv', str(VENV)], check=True, **QUIET)
        subprocess.run([str(VENV_PY), '-m', 'pip', 'install', '-q', *PACKAGES], check=True, **QUIET)


def main() -> int:
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 2
    if args == ['--status']:
        print(json.dumps(status()))
        return 0
    if args == ['--stop-colab']:
        if not shutil.which('colab'):
            print('RESULT: The Colab CLI is not on this device, so no runtime is on.')
            return 0
        subprocess.run([sys.executable, str(ROOT / 'tools' / 'colab_run.py'), '--stop'], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **QUIET)
        left = colab_state(True)['running']
        print('RESULT: ' + ('The runtime is still on. Stop it at colab.research.google.com.' if left else 'No Colab runtime is on.'))
        return 1 if left else 0
    if engine() == 'colab':
        if not shutil.which('colab'):
            print('[blender-run] The Google Colab CLI is not on this device. Install it (github.com/googlecolab/google-colab-cli) and '
                  'sign in with `colab sessions`, or set Where Blender renders to This device in Settings.', flush=True)
            return 3
        return subprocess.run([sys.executable, str(ROOT / 'tools' / 'colab_run.py'), *args], cwd=ROOT, stdout=sys.stdout, stderr=sys.stderr, **QUIET).returncode
    if args == ['--stop']:
        return 0
    head = args[0].replace('\\', '/')
    has_blender = head != 'blender' or (find_blender() and not too_old(blender_version(find_blender())))
    missing = [name for name, found in (('Blender 5', has_blender), ('ffmpeg', shutil.which('ffmpeg'))) if not found]
    if missing:
        print(f"[blender-run] {' and '.join(missing)} not found on this device. Install it (blender.org/download), or set "
              'Where Blender renders to Google Colab in Settings.', flush=True)
        return 3
    if head in ('.venv/bin/python', '.venv/Scripts/python', '.venv/Scripts/python.exe', 'python', 'python3'):
        make_venv()
        args[0] = str(VENV_PY)
    elif head == 'blender':
        args[0] = find_blender() or 'blender'
    env = {**os.environ, 'PYTHONIOENCODING': 'utf-8', 'PYTHONUNBUFFERED': '1'}
    # Named, not inherited: a child with no window of its own would lose its output on Windows.
    return subprocess.run(args, cwd=ROOT, env=env, stdout=sys.stdout, stderr=sys.stderr, **QUIET).returncode


if __name__ == '__main__':
    sys.exit(main())
