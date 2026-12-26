# Third-party code and text in Blender Anything

This suite has two parts, under two licences.

| Part | Files | Licence | Copyright |
|---|---|---|---|
| The skill: solving the cameras, measuring, building and matching the light | `skills/blender-anything/`, `examples/`, `docs/assets/examples.jpg`, `requirements.txt`, `.gitignore` | MIT, in `third_party/blender-anything/LICENSE` | Copyright (c) 2026 BLENDER-ANYTHING contributors |
| The desktop app around it | everything else: `dashboard/`, `tools/`, `suite.yaml`, `AGENTS.md`, `icon.png` | Apache-2.0, in `LICENSE` | ArtKey AI |

## TiElixir/blender-anything

- **Source:** <https://github.com/TiElixir/blender-anything>, by Yashvardhan Rai and its contributors.
- **Commit:** `60cdfb2c` (2026-12-21).
- **What changed:** short wording edits in `SKILL.md`, `references/scans.md` and `references/light-and-materials.md`. The
  other files listed above are copied as they are. The repository's README, its plugin files and
  its tests aren't included.
- **`AGENTS.md`** quotes the skill's description and refers to its steps. The scripts in `tools/` run the skill's scripts
  and import from them.

Blender, ffmpeg, Python, numpy, scipy, Pillow, OpenCV and the Google Colab CLI aren't included. They're installed on their
own, each under its own licence.
