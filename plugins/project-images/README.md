# Dreaming Lens for Codex

Turn your OpenAI API credits into cinematic artwork, product images, SVG vectors
and animated GIFs. Create, revise and keep the original PNG, JPEG, WebP, SVG or GIF
inside your agent. Published by **Dreaming Computers**. The plugin remains `project-images`,
marketplace `openai-tools-local`, CLI `openai-tools` and import `openai_tools`.

## Install

You need your host app and an OpenAI API key. Setup handles the runtime for you:
no manual uv or Python installation, PATH changes or app restart.
If you used a local preview, [replace it first](#replace-a-local-preview).

Run in your terminal:

```sh
codex plugin marketplace add gateway/dreaming-lens --json
codex plugin add project-images@openai-tools-local --json
```

Use a fresh context and confirm the Setup and Create skills are loaded. Codex
desktop marketplace discovery is subject to workspace trust and plugin policies.
CLI installation alone does not establish desktop discovery or rendering.

## First use

Invoke the setup skill and send:

> $project-images:project-images-setup Set up Dreaming Lens, check the runtime and
> tell me the local secure-key step. Keep my existing history and output paths.

Your agent runs the bundled `scripts/setup.sh`. It automatically downloads a
pinned, checksum-verified private uv, managed Python 3.11 and hash-pinned
dependencies, then installs the bundled runtime outside plugin caches. First use
needs internet access to GitHub and PyPI. The agent resolves the launcher path
and checks the runtime; no software installs on discovery and no app restart is
needed.

Run the fully resolved terminal command supplied by setup, ending in `keys set`,
yourself. Input is hidden and stored in macOS Keychain or Linux Secret Service.
Keep keys outside chat. Existing configured keys need no replacement. A secure
launcher can supply `OPENAI_API_KEY`; it overrides OS storage. Setup/doctor make
no provider call, and doctor leaves storage `not_checked`. Credential presence
proves neither account access nor remaining credit. A Codex login is separate.

Then ask:

> $project-images:project-images Create a cinematic 3:2 observatory on a stormy
> cliff, with warm brass instruments and indigo clouds. Use 2K, high quality and
> PNG. Save the original and show it.

Setup supports macOS and glibc Linux on Intel/ARM64; Windows CLI is unsupported.
Linux execution and native key behavior remain unverified. Setup uses a private content-addressed environment and a stable
launcher outside caches. Its default state is that installation's `state/`.
Preserve existing absolute `OPENAI_TOOLS_HOME`, jobs and ledger overrides; setup
does not migrate prior project-relative stores. Keep originals outside caches.
See the bundled skills for request controls, sessions, recovery and delivery.

## Connection and billing details

Optionally, after private key entry, explicitly ask your agent: “Check my Dreaming Lens
connection with `keys check`; explain the safe result without exposing my key.
Do not generate an image.” The check sends one `GET https://api.openai.com/v1/models`
with a 10-second timeout and no retries, images or inference. Success verifies
model discovery only; image access remains unverified and balance unknown.
A 401/403 may reflect endpoint, project or IP restrictions rather than a globally
invalid key. Setup and discovery never run the check automatically.

Images use your own OpenAI API credits. A Codex or ChatGPT subscription does
not supply those API credits.

### Replace a local preview

The release deliberately retains the preview's `project-images` plugin and
`openai-tools-local` marketplace IDs. Before running the GitHub install commands
above, remove the old plugin registration and marketplace source:

```sh
codex plugin remove project-images@openai-tools-local --json
codex plugin marketplace remove openai-tools-local --json
```

This preserves the external runtime, originals, history and shared OS key. Then
add GitHub using the commands above; do not rename or install a duplicate. Keeping
the local source registered can leave the preview selected instead of the release.

## Refresh and remove

Refresh the GitHub marketplace, then install from its updated snapshot:

```sh
codex plugin marketplace upgrade openai-tools-local --json
codex plugin add project-images@openai-tools-local --json
codex plugin list --marketplace openai-tools-local --json
```

Check the loaded resources in a fresh context. Invoke Setup explicitly for the new
bundled runtime. Old runtime environments remain available to active workers.
To uninstall:

```sh
codex plugin remove project-images@openai-tools-local --json
codex plugin marketplace remove openai-tools-local --json
```

Uninstall preserves the external runtime, media, histories, ledger and shared OS
key. Runtime/data/key removal are separate deliberate actions after workers finish.
Native display, attachment intake, autonomous routing and original download need
separate observations. A preview is not an original; a path/link proves no transfer.
Use actual host delivery support, preserve file hashes and report unavailable
rendering honestly. Fixtures establish no live-provider quality or credit.

Dreaming Lens v0.1.1: [source and releases](https://github.com/gateway/dreaming-lens),
[MIT License](https://github.com/gateway/dreaming-lens/blob/main/LICENSE),
copyright 2026 Dreaming Computers. macOS arm64 offline workflows have been
exercised; release CI and exact public-install verification are pending.

[Official packaging](https://developers.openai.com/plugins/build/plugins).
[DreamingComputers.com](https://DreamingComputers.com) ·
[@dreamingcomputers](https://www.instagram.com/dreamingcomputers/) ·
[info@DreamingComputers.com](mailto:info@DreamingComputers.com).
Send sanitized versions/reproduction steps for support, never keys/private media.
