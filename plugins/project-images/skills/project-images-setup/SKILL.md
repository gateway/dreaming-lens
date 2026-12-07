---
name: project-images-setup
description: Set up, repair or upgrade Dreaming Lens for image creation and editing with your own OpenAI API key and API credits.
disable-model-invocation: true
---

# Dreaming Lens Setup

Run this workflow only when the user requests setup, repair or upgrade. Discovery
alone authorizes no installation. Setup makes no provider call. Images use the
user’s own OpenAI API key and API credits; Anthropic or other host billing is
separate. Keep the user's host app running and retain existing plugins, keys,
media and state paths.

1. Discover `openai-tools` on PATH and the standard managed launcher
   `$HOME/.local/share/dreaming-lens/bin/openai-tools`. For an existing executable,
   check `--version`, `image generate --help`, `sessions --help`, `keys --help`
   and keyless `doctor`. This bundle expects version 0.1.0 and those commands.
   Reuse a compatible installation when requested; preserve its reported state
   paths. A version string alone does not establish capability or byte identity.
2. To install the bundled runtime, locate this skill's `scripts/setup.py` in the
   installed plugin and run:

   ```sh
   uv run --no-project --no-config --no-env-file --python 3.11 /absolute/installed-plugin/skills/project-images-setup/scripts/setup.py
   ```

   Resolve that path yourself from the loaded skill, including spaces; the user
   need not copy paths or edit PATH. If `uv` is missing, give the short supported
   [uv installation link](https://docs.astral.sh/uv/getting-started/installation/)
   and stop before installation. This explicit step may download Python 3.11 and
   hash-pinned dependencies from PyPI. It installs the bundled wheel rather than
   looking up a similarly named package. No global Python packages are changed.
   `--home /absolute/lens-install` chooses another dedicated installation home.

3. Read the returned executable path and run its `--version`, help checks above
   and `doctor --output-dir /absolute/artwork`. Use that absolute launcher for
   image commands; it survives plugin cache removal. Its default state is the
   installation home's `state/`; existing `OPENAI_TOOLS_HOME` and explicit job/
   ledger overrides retain precedence. If earlier work used project-relative
   `.openai-tools`, recover and retain those paths before image work. Setup does
   not migrate or merge records. Keep originals outside plugin/runtime caches.
4. Give the human one fully resolved, shell-quoted terminal command: the selected
   executable followed by `keys set`. The human enters the key locally with
   hidden input. Keep key contents outside chat and tool calls: never request,
   read, copy, paste or automate them; never inspect credential files, clipboard
   or OS key storage. An existing configured key requires no replacement.
   `keys status` reports presence only if the user chooses to check locally.
5. Report runtime/doctor results, selected state/output paths, and whether the
   human key step is still pending. Doctor leaves OS storage `not_checked` and
   performs no provider call. Presence proves neither access nor credit. After
   private key entry or an authentication failure, explain the optional connection
   check and invite an explicit request to verify authentication. Only on that
   request, run the selected executable's `keys check`: one
   `GET https://api.openai.com/v1/models`, a 10-second timeout, no retries, images
   or inference. Explain its safe category, HTTP status, request ID, key source
   and `access_verified`. Success verifies model discovery only; image access
   remains unverified and balance unknown. A 401/403 can reflect endpoint,
   project or IP restrictions and does not establish a globally invalid key.
   Keep the current configured key unless the user chooses replacement. Setup,
   discovery, `keys set`, `keys status` and `doctor` never trigger this check.
6. Point to `project-images` and invite a natural-language image request within
   agreed spend. Reuse existing image authorization within its scope; a connection
   check neither authorizes image spending nor requires repeating that approval.

Refresh installs a new content-addressed environment and changes the managed
launcher; old environments stay available to active workers. Keep old environments
until their workers finish. Setup refuses an unowned/modified launcher or partial
runtime instead of overwriting it. Plugin uninstall leaves the runtime, original
files, histories and shared OS key intact. Runtime/data/key removal are separate,
deliberate actions. No app restart or login change is part of this workflow.
