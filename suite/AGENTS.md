# Blender Anything

Rebuild a real scene in Blender from a video: true scale, matched camera path, matched light.

## How to work

Do what the run asks, using what this suite brings. Every run has a `quality`: Faster unless it says Higher quality.

Skills (read a skill's SKILL.md when the work needs it):
- blender-anything: skills/blender-anything/SKILL.md (Rebuild a real scene in Blender from a phone video, at true scale, with the camera path, lighting and exposure matched to the footage. Works for rooms, shops, streets, facades, courtyards and single objects. Use this whenever someone has a video or a set of overlapping photos of a place or thing and wants it in Blender, wants a 3D model, floor plan, digital twin or set "from this video", wants measurements taken from footage, or wants a render or CG element to line up with or be lit like a real clip, even if they never say "reconstruct" or "camera solve". Also use it to fix a Blender scene whose scale, camera match or lighting does not agree with its reference video, and whenever a LiDAR scan, point cloud, or RealityScan or Polycam model of a place comes into it.)

## The SOP

You (the orchestrator) do every stage yourself: the stages feed one loop that needs the same eyes on the frames throughout, so there are no subagents. The person is waiting: work out loud as little as you can, and go straight to the next command.

Running commands: run each skill command from the suite folder as `python tools/blender_run.py` followed by the same command with relative paths, for example `python tools/blender_run.py .venv/bin/python skills/blender-anything/scripts/frames.py extract inbox/clip.mp4 work/frames --fps 4`, or `python tools/blender_run.py blender -b -P work/build_scene.py -- ...`. It runs on This device (its Blender and ffmpeg, and a private Python in ~/.blender-anything, made on first use, which `.venv/bin/python` stands for, so skip SKILL.md's "Set up Python") or on the person's Google Colab, whichever they picked in Settings. Never pick for them, and never install anything yourself. End a run, even a failed one, with `python tools/blender_run.py --stop`. Scripts under `skills/blender-anything/scripts/blender/` run inside Blender: `python tools/blender_run.py blender -b [file.blend] -P <script> -- <args>`.

Run inputs: the video (or folder of overlapping photos), a known size, and optionally a floor plan or robot-vacuum map, a 3D scan, an existing .blend to fix, and the output folder (default `out/`). If no known size is given and none can be found in the frames, say early that sizes will be relative.

### Faster (the default)

A first scene in about a quarter of an hour. The tools do what is the same for every clip, so don't write your own trackers, solvers, variant studies, comparison sheets or overview renders, and don't read the skill's scripts: everything you need to know about them is here. Name the scene in one or two words, such as `room-desk`. All its working files are in `work/<scene>/`.

1. `python tools/quick.py prep <scene> <video>`: pulls frames, follows every clear corner through the clip, and draws key frames with a pixel grid. Look at `sheet.jpg` and the `keys_*.jpg` it names. Add the scene's row to the collection (status rebuilding).
2. Write `work/<scene>/marks.json`:
```
{"focal_guess": 620,                                     // about 0.72 x the long side for a phone's main camera
 "surfaces": {"wall": {"type": "vertical", "from": [2, 1.5], "to": [-1, 1.5]},          // metres; floor plan x, y; z up
              "desk": {"type": "level", "z": 0.75},                                     // "ground" (z = 0) always exists
              "screen": {"type": "plane", "points": [[0, .5, .8], [.3, .5, .8], [.3, .55, 1]]}},
 "regions": {"2": {"desk": [[5, 335], [50, 320], [438, 608]], "ground": [[...], [...]]}, "9": {...}},
 "points": {"desk FL": {"on": "desk+front", "obs": {"2": [441, 610]}}},
 "grids": [], "relations": [], "cameras": {"2": [0, 0, 1.5, 50, -26]}}
```
   - `regions` do the work: per key frame, the outline of each flat surface in pixels (one polygon, or a list of them), **leaving out** whatever stands on it, hands and people. Corners inside an outline are solved on that surface, and its picture is taken from there. Use every key frame, every large flat thing: floor, walls, table tops, a laptop's keyboard and screen, a counter front.
   - A vertical surface's front is on the left of `from` to `to`. Rough numbers are fine: the solve moves them.
   - `cameras`: `[x, y, z, yaw, pitch]` in degrees for the first, a middle and the last key frame. Yaw 0 looks along +x, 90 along +y; pitch is negative looking down.
   - `points`: 5 to 15 corners you will need for building (a table's corners, where a wall ends), each `on` the surfaces it lies on, read off a key frame.
   - Scale: one real size, as a grid (`{"surface": "deck", "pitch": 0.0188, "origin": [0, .3], "obs": [{"frame": 9, "i": 0, "j": 0, "px": [57, 536]}, ...]}`) or a relation (`{"type": "distance", "points": ["door top", "door foot"], "value": 2.04}`, or type `z` for a known height). Mark a grid's joints both along and across, spread as wide as you can, in two or three frames: one short row leaves the other direction loose. With none known, use a typical size and say it is a guess.
   - More fields: skills/blender-anything/references/scene-config.md, only if you need one.
3. `python tools/quick.py solve <scene>` (about a minute). Look at `solve.jpg`: grid lines must lie flat on their surfaces. 3 px at the median or better is good: go on. If it isn't, fix the marks it names, and solve at most twice more.
4. It wrote `work/<scene>/build_scene.py`, with every filmed surface in place under its own picture from the footage. Add to it, in one go: the lamps (where the shadows and reflections say they are), then thickness, legs and bodies for what so far are flat pictures (`box`, `tube`, `lathe`, `lump`, `quad`, `curtain` from kit.py), then the 15 to 40 objects a person would notice first. Give a surface's edges with `GROW`, and screens `emit='tex'`. Tag each object with `evidence(obj, 'measured' | 'estimated' | 'guessed', 'how you know')`. Leave people out. kit.py's signatures: `box(name, centre, size, material, rz=0, bevel=.003)`, `tube(name, points, radius, material)`, `lathe(name, [(r, z), ...], centre, material)`, `lump(name, centre, radii, material, seed)`, `quad(name, 4 points, material)`, `mat(name, srgb(r, g, b), rough, metal=0, tex=None, emit=None, strength=0)`.
5. `python tools/quick.py round <scene> --light` builds, fits the phone's exposure, renders six frames and says how far off they are. Look at `round.jpg`. It also names the places that are furthest off. A frame more than 2 px off as a whole comes first: something in it is in the wrong place. Then the three to five things that stand out most, all in one edit, and `quick.py round <scene>` again. **Three rounds in all**, then stop: what is left is what Refine is for. The colour lines compare render with footage: 0.8 to 1.25 is close enough.
6. Write `out/<scene>/summary.json` with only `{"scale": {"method": "...", "value": "...", "guess": false}, "sizes": [{"name": "...", "metres": 0.0, "error_cm": 0.0, "basis": "measured|estimated|guessed"}]}`: five to ten sizes, taken from the solve. Then `python tools/make_view.py <scene>`, which fills in the rest and makes the overview, the comparison and the viewer (`--crop-top 0.38` leaves out the top of the picture, for clips with people in it).
7. Set the scene's row to matched, or to needs fix with a note, and say in a few sentences how scale was set, the main sizes with their errors, and what is guessed.

### Higher quality

When the run says `quality: Higher quality`. The person has chosen to wait, so take the time the scene needs. Steps 1 to 3 are the same as in Faster: the tools place the cameras better than hand-made marks do. Then:

- Read skills/blender-anything/SKILL.md from its step 4 on, and references/light-and-materials.md.
- Give scale two witnesses: a grid marked both ways in three frames, and a second size to check it by. Say how far they agree.
- Measure what isn't marked with `measure.py` (a library: import `Scene` from a small script run through `python tools/blender_run.py .venv/bin/python`, `sys.path` pointing at skills/blender-anything/scripts). Believe WEAK DEPTH warnings.
- Model everything a person could point at in the footage, 100 objects or more in a filled room: edges with their thickness and rounding, legs, cables, what stands on shelves, prints and labels (made up, not readable). Give each surface its own material: grain, wear, how it shines.
- Go on with `quick.py round <scene> --samples 48`, up to eight rounds, until every frame is within 1.5 px, no surface's colour is outside 0.9 to 1.1, light and colour is under 6, and the sheet shows no difference a person would notice. Stop earlier when a round brings nothing.
- Steps 6 and 7, with ten to twenty sizes, and `python tools/make_view.py <scene> --quality High`.

With a scan, read skills/blender-anything/references/scans.md and use `scan.py prepare/align/feed/cameras` (and `realityscan.py` on Windows with RealityScan installed). If the scene is mostly foliage, terrain, water or crowds, say early that the method fits badly.

### Refining

First `python tools/keep.py keep <scene>`: it copies the scene as it is, so the person can take the change back. The scene's script is `work/<scene>/build_scene.py`: edit it, never the .blend, then `quick.py round <scene>`, with `--frames` naming the frames where the change shows. A scene from before version 0.4 has its script and solve straight in `work/` or in a folder there: copy that script to `work/<scene>/build_scene.py` before the `keep`, change only the copy, and run it the way it was run (`blender_run.py blender -b -P`, then the skill's `render_views.py`). Always end with `make_view.py <scene>` (with the same `--crop-top` as before: it remembers it). With Higher quality: up to six rounds with `--samples 48`, the ten most visible things in place of five, and `make_view.py <scene> --quality High`.

Never call a guess a measurement. Sizes are in metres with the error in cm; error_cm is null when it is not known. `guess` is true when scale is a guess.

Video in: footage lands in `inbox/` (mp4 or mov, added on Scenes). A run started there gets the path `inbox/<file>` as its video.

Before replacing someone's .blend, snapshot theirs and your last version with skills/blender-anything/scripts/blender/snapshot.py (`python tools/blender_run.py blender -b theirs.blend -P skills/blender-anything/scripts/blender/snapshot.py -- work/theirs.json`), compare the two with its `diff`, carry their changes over and keep a copy of theirs.

Privacy: leave people out, replace readable screens, letters, photos and number plates with neutral stand-ins, and never publish the footage, scans or renders. The tools send the footage nowhere, unless the person picked Google Colab over This device: then it goes only to their own runtime and is gone when the run ends with `--stop`.

<!-- halfdesk:generated -->
## This suite, from suite.yaml
Halfdesk writes this section from `suite.yaml` and rewrites it when the suite changes: change `suite.yaml`, not this section.

### Where files go
- **Other outputs**: `out/**`, `work/**`.

### Collections
Read and write rows with the `records_*` tools, never by editing the files under `data/`.
- `scenes` (Scenes), keyed by `name`: name, video, known_size, blend, status, notes.

### Actions
- `check-tools` (Check tools): quick. Finds Blender, ffmpeg, Python and the graphics card on this computer.
- `stop-colab` (Stop the Colab runtime): quick. Shuts down the Google Colab runtime this suite started, if one is still on.
- `sample-scene` (Build the sample scene): tracked. Solves the camera of a short sample clip and builds its scene in Blender. No AI, a few minutes.
- `make-view` (Refresh viewer): tracked. Renders the scene along the phone's own path beside the footage, and bakes the 3D view, from the scene's .blend.
- `scene-back` (Take back the last change): quick. Swaps a scene with the copy from before its last change. Doing it again swaps them back.

### Workflows
- `rebuild-scene` (Rebuild scene): Rebuilds a place or object in Blender from a video, at true scale with camera path and light matched, and tracks it in the scenes collection.
- `refine-scene` (Refine scene): Works on a finished scene: closer to the footage by itself, or the change you ask for.
- `fix-scene` (Fix scene): Corrects a Blender scene whose scale, camera match or lighting does not agree with its reference video.
- `scan-to-scene` (Align scan): Brings a LiDAR scan, point cloud or RealityScan or Polycam model into a scene at true scale.
<!-- /halfdesk:generated -->

Also follow rules.md and preferences.md in this folder.
