# Blender Anything for Halfdesk

Built on [TiElixir/blender-anything](https://github.com/TiElixir/blender-anything) by Yashvardhan Rai, the skill that does the
measuring and the rebuilding. This repo puts a desktop app around it.

<!-- demo video: drop blender-anything-suite.mp4 on the empty line below -->

![The Viewer: the sample clip on the left of a slider and its Blender render on the right](screenshots/2-compare.png)

Film a room, a desk or a shop front with your phone. You get it back as a Blender scene at real size, with your phone's camera
path and the light matched to the footage.

- **Drop a phone video** and name one thing of known size, such as a door or a floor tile.
- **Compare** the footage and the Blender render with a slider, along the whole clip.
- **Measure in 3D.** Every object says whether it was measured, estimated or guessed.
- **Refine** the scene: ask for a closer match, or type a change.
- **Open the `.blend`** in Blender. It's ordinary geometry that you can edit.

## Install

1. [Download Halfdesk](https://halfdesk.io/download). It's free and open source.
2. Open the [Blender Anything page](https://halfdesk.io/suites/blender-anything) and click **Add to Halfdesk**.

No video at hand? **Build the sample scene** makes one from a clip that comes with the suite, and uses no AI.

## What you need

- **Python 3.10 or newer.**
- **Somewhere to run Blender**, one of these:
  - your own computer, with [Blender 5](https://www.blender.org/download/) and [ffmpeg](https://ffmpeg.org/download.html). A graphics card
    makes it much faster;
  - your own Google Colab, through Google's [Colab CLI](https://github.com/googlecolab/google-colab-cli). See the limits below.
- **An AI that can look at pictures:** your own Claude Code, Antigravity, an OpenAI API key or a model on your own computer. A
  rebuild is hard work for a model, so pick a strong one. We've tested with Claude Code only.

### Google Colab on Windows

Google's Colab CLI supports macOS and Linux, [not Windows](https://github.com/googlecolab/google-colab-cli#readme). Halfdesk can't
install it for you there. On one Windows 11 PC that already had it, single steps ran on Colab (one round of building and rendering,
and the viewer). A whole rebuild started from the app with Colab picked hasn't been tested yet. On Windows, use your own Blender if
you can.

Colab runs use your compute units. The suite shuts the runtime down after each job, and Settings has a button to stop one that's
still on.

## What to expect

- **Time:** on a laptop with an RTX 3050, a 6-second clip took about 15 minutes on Faster and about 40 on Higher quality.
- **Scale** comes from the size you name. Without one, the suite looks for something of standard size and says it's a guess.
- **Works well:** rooms, shops, facades, furniture. **Works badly:** trees, water, crowds, mirrors and glass.
- **Tested on Windows 11.** macOS and Linux haven't been tried yet.

Videos and scenes stay in the suite's folder on your computer. Your AI provider gets the frames your agent looks at, under your
own account. If you pick Colab, the footage also goes to your own runtime there. Please film places you're allowed to film.

## Screenshots

| | |
|---|---|
| ![Scenes: the two sample scenes, and the place to drop a video](screenshots/1-scenes.png) | ![The 3D view: a door measured between two points, 2.09 m](screenshots/3-measure.png) |
| ![Refine: a better match, or a change in your own words](screenshots/4-refine.png) | ![Settings: where Blender renders](screenshots/5-settings.png) |

All of them show the skill's two made-up sample scenes.

## For developers

The whole suite is in [`suite/`](suite). To run your own copy, clone this repo, then use **Import** in Halfdesk (0.1.6 or newer) and
pick the folder. `npx halfdesk validate`, `dev` and `pack` need a newer `halfdesk` CLI than the 0.1.1 on npm. Until that's out, build it from
[the Halfdesk repo](https://github.com/ArtKeyAi/halfdesk/tree/main/packages/cli).

## Licence

- **The skill and its examples** (`suite/skills/blender-anything/`, `suite/examples/`): MIT, Copyright (c) 2026 BLENDER-ANYTHING
  contributors. The full text is in [`LICENSE-blender-anything`](LICENSE-blender-anything).
- **The app around it** (everything else): Apache-2.0, by ArtKey AI. The full text is in [`LICENSE`](LICENSE).

[`suite/THIRD_PARTY.md`](suite/THIRD_PARTY.md) lists every file that comes from TiElixir/blender-anything, and the commit. This project
isn't affiliated with or endorsed by the Blender Foundation or Google.
