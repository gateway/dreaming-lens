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

Choose exactly one platform branch using the OS where commands execute, then
continue with Shared checks and connection rules. A remote Linux backend uses
the macOS/Linux branch even when the chat app runs on Windows.

## Windows 11 x64

On **Windows 11 x64**, use 64-bit Windows PowerShell 5.1. Discover
`$env:LOCALAPPDATA\DreamingComputers\DreamingLens\bin\dreaming-lens.ps1`
or a previous returned launcher. For an explicitly requested install/refresh,
resolve this skill's `scripts/setup.ps1` and run it with
`powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "<resolved-script-path>"`.
Git Bash/MSYS `sh setup.sh` delegates to that same native installer. Optional
`--home` must name a dedicated absolute directory inside the user's profile,
outside plugin/cache directories. Setup checks private user ACLs and rejects
reparse points. It needs no admin rights, global Python/uv, PATH changes or restart.
`RemoteSigned` applies only to the launched process and respects Group Policy;
Setup never changes permanent policy. If machine policy or an Internet-zone
signature requirement blocks the script, stop and explain the policy restriction;
do not bypass policy or unblock files automatically.

Git Bash on native Windows uses this Windows branch, the PowerShell launcher and
Credential Manager; it does not use the macOS/Linux credential instructions.

Invoke the returned `.ps1` path with `powershell.exe -NoProfile -ExecutionPolicy
RemoteSigned -File "<returned-launcher>" --version`, `--help`, `doctor`, and
`image generate --prompt "A richly painted night market" --output-dir
"<absolute-artwork-directory>" --dry-run`. Installed launchers survive plugin
removal and preserve explicit state overrides. Windows includes keyless diagnostics,
image dry runs, local credentials, connection checks, direct images, jobs, sessions
and accounting. Setup itself makes no provider request.
For an explicitly requested credential setup, give the human the fully resolved
launcher command with `keys select windows`, then `keys set` to run themselves
in their local console. Entry is hidden and refuses echo fallback. Windows always
uses its one native Credential Manager backend for the current user on this machine;
selection writes no settings file, reads no key and migrates nothing. There is no
Windows plaintext credential file or fallback; `keys select file` and `keychain`
are refused. `OPENAI_API_KEY` from a secure launcher retains precedence. Never
request, read, paste or automate key contents. Optional local `keys status` reports
presence only; `keys remove` removes only the Dreaming Lens Windows target.
Dreaming Lens owns that credential target; Codex, Claude and portable Hermes do
not store this key in their host login or profile. Explain before credential
commands that Windows may require local OS interaction; never promise a prompt-free
store. An existing `OPENAI_API_KEY` needs no `keys set` or storage selection.

Windows preflight accepts local paths within the user profile, rejects reparse
points, device/stream names, hardlinked files and unsafe ACLs before reading inputs.
Private state/prompt paths must exclude access by other ordinary users. Doctor
remains keyless and leaves `stored_key: not_checked`. New state directories have
private inheritable ACLs; existing unsafe permissions are refused without repair.
Use the returned PowerShell launcher for subsequent commands, with native absolute
user-profile paths. Detached workers keep their committed dispatch marker through
interruption; inspect retained jobs before a new request. Cancellation stops local
work only and does not establish remote cancellation or zero charges.
Native Windows acceptance remains unverified
unless separately recorded; installation or key presence proves no provider access
or credit.

## macOS and Linux

Use this branch only when commands execute on macOS or supported Linux.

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
   Preserve an explicitly chosen standalone virtual environment: use its absolute
   executable instead of switching to a managed launcher or installing over its
   packages. The standalone CLI can also use the managed launcher directly;
   it needs no second installation merely because the host changes.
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
4. If the user needs a stored key, give the human one fully resolved, shell-quoted terminal command: the selected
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
   Dreaming Lens owns this file and storage selection, independently of Codex,
   Claude and portable Hermes host logins/profiles. On macOS, optional OS storage
   uses Keychain; on Linux it requires an available, unlocked Secret Service.
   Explain before use that these stores can ask for permission or unlock; Linux
   secure-storage acceptance remains unverified. Never probe them to discover
   whether a key exists. An existing `OPENAI_API_KEY` from the user's secure
   launcher takes precedence and needs no `keys set` or storage selection.

## Shared checks and connection rules

Use only the launcher and credential storage from your selected platform branch.
Keep keys outside chat and tool calls; never read credential files, clipboard or
OS key storage, and never automate key entry. A configured key needs no replacement.
Before any credential access, explain that `keys status` reads selected storage
even when an environment key is present; it is not a keyless discovery command.
OS-backed `keys set`, `keys status`, `keys remove`, `keys check` and image execution
can access the OS store and may prompt. For `keys check` and images, an existing
`OPENAI_API_KEY` avoids that store read; `keys select` never reads an OS key.
Give this notice before the first such operation, including reuse of a previously
selected OS store. Leave local presence checks to the human; use keyless `doctor`
for discovery. Never dismiss a denied prompt by silently changing storage.

1. Summarize readiness in plain language as Dreaming Lens, Setup and Create.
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
2. Point to `create` and invite a natural-language image request within
   agreed spend. Reuse existing image authorization within its scope; a connection
   check neither authorizes image spending nor requires repeating that approval.

Refresh installs a new content-addressed environment and changes the managed
launcher; old environments stay available to active workers. Keep old environments
until their workers finish. Setup refuses an unowned/modified launcher or partial
runtime instead of overwriting it. Plugin uninstall leaves the runtime, original
files, histories and shared OS key intact. Runtime/data/key removal are separate,
deliberate actions. No app restart or login change is part of this workflow.

Codex, Claude and standalone terminal use can reuse the same managed installation
home for the same OS user on the same machine. Identical bundled wheel and locked
requirements reuse the completed runtime without downloading or reinstalling its
packages. A changed bundle gets a separate runtime even if its version is unchanged;
an explicitly requested rollback to a retained bundle reuses that older runtime.
Use the same dedicated home for this reuse (the Windows and POSIX defaults differ).
Do not share installation homes, credentials, state or sessions across OS accounts.
Reuse does not migrate histories or change explicit state and credential choices.
