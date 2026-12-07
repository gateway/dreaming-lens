# Dreaming Lens for Claude Code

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
claude plugin marketplace add gateway/dreaming-lens --scope user
claude plugin install project-images@openai-tools-local --scope user
```

Start a fresh Code session and confirm the Setup and Create skills are loaded.
Claude Desktop's **local Code** sessions can use Code plugins, subject to
host/version/policy. Ordinary Chat, Cowork, cloud and remote execution are outside
this supported setup.

## First use

Invoke the setup skill and send:

> /project-images:project-images-setup Set up Dreaming Lens, check the runtime and
> tell me the local secure-key step. Keep my existing history and output paths.

Your agent runs the bundled `scripts/setup.sh`. It automatically downloads a
pinned, checksum-verified private uv, managed Python 3.11 and hash-pinned
dependencies, then installs the bundled runtime outside plugin caches. First use
needs internet access to GitHub and PyPI. The agent resolves the launcher path
and checks the runtime; no software installs on discovery and no app restart is
needed.

Run the fully resolved local terminal command supplied by setup, ending in
`keys set`, yourself. Input is hidden and stored in macOS Keychain or Linux Secret
Service. Never paste keys into chat. Existing configured keys need no replacement.
A secure launcher can supply `OPENAI_API_KEY`; it overrides OS storage. Neither
setup nor doctor calls the provider; doctor leaves OS storage `not_checked`.
Presence proves neither access nor credit. Claude authentication is separate.

Then ask:

> /project-images:project-images Create a cinematic 3:2 observatory on a stormy
> cliff, with warm brass instruments and indigo clouds. Use 2K, high quality and
> PNG. Save the original and show it.

Setup supports macOS and glibc Linux on Intel/ARM64; Windows CLI is unsupported.
Linux execution and native key behavior remain unverified. The external managed launcher uses that installation's `state/` by
default. Preserve existing `OPENAI_TOOLS_HOME`, jobs and ledger overrides; setup
does not migrate prior project-relative history. Keep originals outside caches.
Read the bundled skills for request controls, sessions, recovery and delivery.

## Connection and billing details

Optionally, after private key entry, explicitly ask your agent: “Check my Dreaming Lens
connection with `keys check`; explain the safe result without exposing my key.
Do not generate an image.” The check sends one `GET https://api.openai.com/v1/models`
with a 10-second timeout and no retries, images or inference. Success verifies
model discovery only; image access remains unverified and balance unknown.
A 401/403 may reflect endpoint, project or IP restrictions rather than a globally
invalid key. Setup and discovery never run the check automatically.

Images use your own OpenAI API credits. Anthropic host billing is separate and
does not pay for OpenAI images.

### Replace a local preview

The release deliberately retains the preview's `project-images` plugin and
`openai-tools-local` marketplace IDs. Before running the GitHub install commands
above, remove the old plugin registration and marketplace source:

```sh
claude plugin uninstall project-images@openai-tools-local --scope user --keep-data
claude plugin marketplace remove openai-tools-local
```

This preserves the external runtime, originals, history and shared OS key. If you
installed the preview at project or local scope, use that scope for uninstall.
Then add GitHub using the commands above; do not rename or install a duplicate.

## Refresh and remove

Refresh the GitHub marketplace and installed plugin, then start a fresh context
and verify the loaded resources:

```sh
claude plugin marketplace update openai-tools-local
claude plugin update project-images@openai-tools-local --scope user
claude plugin list --json
```

Invoke Setup explicitly for the new bundled runtime. Updating the marketplace
alone does not establish that the installed plugin and runtime were refreshed.
Old runtime environments remain available to active workers. Uninstall deliberately:

```sh
claude plugin uninstall project-images@openai-tools-local --scope user --keep-data
claude plugin marketplace remove openai-tools-local
```

The external runtime, media, history, ledger and shared OS key remain. Their
removal is separate after workers finish.

Image-reading tool intake is separate from user-facing display. Terminal Markdown
is no original download. Report exact file path/format/dimensions/bytes/SHA-256;
on a remote machine use a real host transfer or report delivery unavailable.
Native Claude rendering has been exercised. Attachments, SVG/GIF display,
autonomous routing and live-provider creative quality still depend on the host
and workflow; offline fixtures do not establish them.

Dreaming Lens v0.1.1: [source and releases](https://github.com/gateway/dreaming-lens),
[MIT License](https://github.com/gateway/dreaming-lens/blob/main/LICENSE),
copyright 2026 Dreaming Computers. macOS arm64 offline workflows have been
exercised; release CI and exact public-install verification are pending.

[Official Code plugins](https://code.claude.com/docs/en/plugins/overview).
[DreamingComputers.com](https://DreamingComputers.com) ·
[@dreamingcomputers](https://www.instagram.com/dreamingcomputers/) ·
[info@DreamingComputers.com](mailto:info@DreamingComputers.com).
Send sanitized versions/reproduction steps for support, never keys/private media.
