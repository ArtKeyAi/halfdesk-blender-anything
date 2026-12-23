# Security policy

## Reporting a problem

Please report security problems privately through
[GitHub's vulnerability reporting](https://github.com/ArtKeyAi/halfdesk-blender-anything/security/advisories/new), not in a
public issue, discussion or pull request.

Include what you can:

- what the problem is and what an attacker could do with it;
- the steps to reproduce it, or a proof of concept;
- the suite's version, the Halfdesk version and your operating system;
- where Blender rendered: this device or Google Colab.

We'll confirm we received it, keep you posted while we fix it, and credit you in the advisory unless you'd rather not
be named.

## What's in scope

- The suite in this repository: its dashboard, its scripts in `suite/tools/` and its settings.
- What the suite sends to Google Colab when you pick it, and how it shuts the runtime down.

A problem in the Halfdesk app belongs in [its own policy](https://github.com/ArtKeyAi/halfdesk/blob/main/SECURITY.md).
A problem in the skill's own scripts (`suite/skills/blender-anything/`) belongs with
[TiElixir/blender-anything](https://github.com/TiElixir/blender-anything). Blender, ffmpeg, Google Colab and your AI provider have
their own policies too. Tell us as well if this suite makes the problem worse.

## Supported versions

Security fixes go into the latest version on the [suite's page](https://halfdesk.io/suites/blender-anything).
