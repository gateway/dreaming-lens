---
name: setup
description: Set up, repair or upgrade Dreaming Lens for image creation and editing with your own OpenAI API key and API credits.
disable-model-invocation: true
---

# Dreaming Lens Setup

Run this workflow only when the user requests setup, repair or upgrade. Discovery
alone authorizes no installation. Setup makes no provider call. Images use the
user’s own OpenAI API key and API credits; Anthropic or other host billing is
separate. Keep the user's host app running and retain existing plugins, keys,
media and state paths.

1. Discover `dreaming-lens` on PATH and the standard managed launcher
   `$HOME/.local/share/dreaming-lens/bin/dreaming-lens`. For upgrades also check
   the previous `openai-tools` launcher in that directory or on PATH. Keep an
   existing external installation and its state paths unless an upgrade is requested.
   For an existing executable,
   check `--version`, `image generate --help`, `sessions --help`, `keys --help`,
   `keys select --help` and keyless `doctor`. This bundle expects version 0.2.0 and those commands.
   Reuse a compatible installation when requested; preserve its reported state
   paths. Successful `keys select --help` is required even for 0.2.0; refresh an
   older same-version managed runtime with step 2. A version string alone does
   not establish capability or byte identity.
2. To install the bundled runtime, locate this skill's `scripts/setup.sh` in the
   installed plugin and run:

   ```sh
   sh "/absolute/installed-plugin/skills/setup/scripts/setup.sh"
   ```

   Resolve and quote that path yourself, including spaces. Setup automatically
   prepares pinned, checksum-verified official uv, managed Python 3.11 and
   hash-pinned dependencies in a private application directory. The user needs
   no uv/Python installation or PATH changes. First use needs internet to GitHub
   and PyPI. Supported systems are macOS and glibc Linux, on Intel/ARM 64-bit,
   with standard shell, curl, tar/gzip and a SHA-256 utility. Unsupported systems or
   failed downloads stop with a clear error; retain existing installations.
   Setup installs the bundled wheel and changes no global Python packages.
   `--home /absolute/lens-install` chooses another dedicated private directory.

3. Read the returned executable path and run its `--version`, help checks above
   and `doctor --output-dir /absolute/artwork`. Use that absolute launcher for
   image commands; it survives plugin cache removal. Its default state is the
   installation home's `state/`; existing `OPENAI_TOOLS_HOME` and explicit job/
   ledger overrides retain precedence. If earlier work used project-relative
   `.openai-tools`, recover and retain those paths before image work. Setup does
   not migrate or merge records. Keep originals outside plugin/runtime caches.
4. Give the human one fully resolved, shell-quoted terminal command: the selected
   executable followed by `keys set`. The human enters the key locally with
   hidden input. First explain the default: an **unencrypted** file protected by
   user permissions at `$HOME/.config/dreaming-lens/credentials.json`, outside the
   project/plugin cache. Other programs running as the same user can read it.
   Optional OS storage requires explicit `keys select keychain` before entry and
   may prompt for permission. Existing OS keys remain untouched: users upgrading
   from OS storage must select it explicitly to reuse it. `keys select file`
   returns to file storage; selection survives updates and preserves both records.
   Replacement/removal affects only selected storage. Keep key contents outside
   chat and tool calls: never request,
   read, copy, paste or automate them; never inspect credential files, clipboard
   or OS key storage. An existing configured key requires no replacement.
   `keys status` reports presence only if the user chooses to check locally.
5. Summarize readiness in plain language as Dreaming Lens, Setup and Create.
   Report technical paths only when needed for recovery or the private key step.
   Keep diagnostic details as evidence; tell the human whether Setup is ready
   and the private key step is still pending. Doctor reports `stored_key: not_checked` and
   performs no provider call. Presence proves neither access nor credit. After
   private key entry or an authentication failure, explain the connection
   check and invite an explicit request before the first paid image. Only on that
   request, run the selected executable's `keys check`: one
   `GET https://api.openai.com/v1/models`, a 10-second timeout, no retries, images
   or inference. Explain its safe category, HTTP status, request ID, key source
   and `access_verified`. Success verifies model discovery only; image access
   remains unverified and balance unknown. A 401/403 can reflect endpoint,
   project or IP restrictions and does not establish a globally invalid key.
   Keep the current configured key unless the user chooses replacement. Setup,
   discovery, `keys set`, `keys status` and `doctor` never trigger this check.
6. Point to `create` and invite a natural-language image request within
   agreed spend. Reuse existing image authorization within its scope; a connection
   check neither authorizes image spending nor requires repeating that approval.

Refresh installs a new content-addressed environment and changes the managed
launcher; old environments stay available to active workers. Keep old environments
until their workers finish. Setup refuses an unowned/modified launcher or partial
runtime instead of overwriting it. Plugin uninstall leaves the runtime, original
files, histories and shared OS key intact. Runtime/data/key removal are separate,
deliberate actions. No app restart or login change is part of this workflow.
