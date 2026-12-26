# Blender Anything

Film a room, a desk or a shop front with your phone and get it back as a Blender scene at real size, with your phone's
camera path and the light matched to the footage. An AI Suite for [Halfdesk](https://halfdesk.io).

The method is the [blender-anything](https://github.com/TiElixir/blender-anything) skill by Yashvardhan Rai (MIT). This suite
puts a desktop app around it.

## Pages

| Page | What you do there |
|---|---|
| **Scenes** | Drop an .mp4 or .mov, name one thing of known size, choose Faster or Higher quality, and follow the rebuild. Your finished scenes are here too. No video yet? Build the sample scene: it uses no AI. |
| **Viewer** | Slide between the footage and the Blender render, or turn the scene in 3D: sizes, measuring between two points, and what was measured, estimated or guessed. Open the `.blend` in Blender. |
| **Refine** | Ask for a closer match, or type a change ("make the desk darker"). Take back the last change if you don't like it. |
| **Files** | Everything a scene left behind: the `.blend`, the comparison, the evidence table. |
| **Settings** | Where Blender renders, what you film most, units and render quality. |

## What it needs

- **Python 3.10 or newer.** The packages it uses go in their own folder (`~/.blender-anything`) on first use.
- **To render on this device:** [Blender 5](https://www.blender.org/download/) and [ffmpeg](https://ffmpeg.org/download.html).
  A graphics card makes it much faster.
- **To render on Google Colab instead:** Google's [Colab CLI](https://github.com/googlecolab/google-colab-cli), signed in to
  your account. Google supports it on macOS and Linux, not on Windows yet. Runs use your Colab compute units.
- **An AI that can look at pictures**, connected in Halfdesk: Claude Code, Codex or Antigravity on the plan you already have, or
  a model on your own computer. A rebuild is hard work for a model, so pick a strong one.

## What to expect

- **Faster** takes about 15 minutes for a short clip, **Higher quality** about 40 (measured on one 6-second clip, on a laptop
  with an RTX 3050).
- Without a known size, the suite looks for something of standard size in the footage and says that the scale is a guess.
- It works well for rooms, shops, facades and furniture. Trees, water, crowds, mirrors and glass work badly.
- Anything the video never shows is a guess, and is labelled as one.

## Where your footage goes

Videos, scenes and `.blend` files stay in the suite's folder on your computer. Your AI provider gets the frames your agent
looks at, under your own account and its terms. If you pick Google Colab, the footage and the scene's files also go to your
own Colab runtime, which is shut down after the job. Film places you're allowed to film.

## Licence

Two parts, two licences: the skill and its examples are MIT, and the app around them is Apache-2.0. `THIRD_PARTY.md` says which
files are which.
