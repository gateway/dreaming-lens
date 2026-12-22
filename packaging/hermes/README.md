# Dreaming Lens for Hermes — testing preview

Ask naturally for an image or revision with Create; its shared creative guidance
shapes the brief before the existing request and approval flow. Use **Prompt** for
text alone: “Draft a poster prompt for a midnight greenhouse concert.” Prompt makes
no image API call or charge; host chat usage may still apply. Packaged skills
include the guidance inline. Host installation and credential rules still apply.

Create and edit images using your own OpenAI API key and image API credits.
Hermes chat/model billing is separate. This portable skills package includes
Setup, Create and the same bundled runtime used by the other hosts. It does not
register Hermes's native `image_generate` provider; ask for Dreaming Lens Create.

**Local candidate for the next preview tag `v0.2.0-hermes.3` (not published).**
The package's `plugin.json` display version is `0.2.0-hermes.3`, matching that
preview tag without the `v` prefix. The shared
runtime/CLI `dreaming-lens --version` and Codex/Claude manifests are now
`0.2.1`; the portable transfer preview retains its separate historical tag.
Keep the ZIP's SHA256 too: a version does not establish byte identity.

Historical previews `v0.2.0-hermes.1` and `v0.2.0-hermes.2` displayed the same
`0.2.0` despite different packages. Their published releases and ZIPs are unchanged;
the historical install examples below select `.2`, not this local `.3` candidate.
Preview `.1` predates the Windows runtime; `.2` is the earlier Windows x64 preview.
Request Setup again when upgrading runtime bytes.

This is a Windows x64 testing preview. Automated
Windows installation and offline acceptance are gated by the preview branch CI.
Check its green result before testing. Real Hermes acceptance remains pending. Discovery, setup inside Hermes, backend persistence, delivery
and paid generation/editing need acceptance on your machine. Provider access and
credit balance remain unknown.

## Quick start on your other machine

1. For this local candidate, verify and copy the privately supplied ZIP. To test
   historical `.2` instead, use its pinned GitHub or release ZIP instructions below.
2. Explicitly enable `dreaming-lens`. Start a new chat.
3. Ask: “Use Dreaming Lens Setup from this package. Make no provider calls.”
4. Enter your API key privately in your own terminal, or reuse your configured key.
5. Ask: “Use Dreaming Lens Create to preflight my image. No paid call yet.”
6. Authorize one image when ready, then check the original download and usage.

The stable Codex/Claude release is unchanged. Start with the local terminal backend. This package uses Hermes's
documented portable Agent Plugins v1 adapter, not native `plugin.yaml` or a native
image provider. Runtime compatibility still needs the acceptance checks below.

## Historical public preview: install `.2` from GitHub

These links and commands select historical `v0.2.0-hermes.2`. For its frozen ZIP
instead, use the [`.2` ZIP](https://github.com/gateway/dreaming-lens/releases/download/v0.2.0-hermes.2/dreaming-lens-hermes.zip)
and matching [`.2` SHA256 sidecar](https://github.com/gateway/dreaming-lens/releases/download/v0.2.0-hermes.2/dreaming-lens-hermes.zip.sha256).
The ZIP verification/copy procedure below also applies to those matching `.2` files.

Use a current Hermes release supporting portable Agent Plugins v1. Record
`hermes --version`, OS/architecture, active agent/profile, terminal backend
(local, Docker, SSH, Modal, etc.) and persistent storage locations first.

Review the [preview release](https://github.com/gateway/dreaming-lens/releases/tag/v0.2.0-hermes.2)
and this guide first. With Git available, resolve that preview tag to its exact
commit, then install only the plugin subdirectory, initially disabled:

```sh
lens_revision=$(git ls-remote --exit-code https://github.com/gateway/dreaming-lens.git refs/tags/v0.2.0-hermes.2 | cut -f1) &&
  test "${#lens_revision}" -eq 40 &&
  hermes plugins install 'https://github.com/gateway/dreaming-lens.git#plugins/dreaming-lens' --ref "$lens_revision" --no-enable
```

On Windows PowerShell, resolve and install the same pinned preview with:

```powershell
$lensRef = git ls-remote --exit-code https://github.com/gateway/dreaming-lens.git refs/tags/v0.2.0-hermes.2
if ($LASTEXITCODE -ne 0) { throw 'Preview tag lookup failed' }
$lensRevision = ($lensRef -split '\s+')[0]
if ($lensRevision -notmatch '^[a-f0-9]{40}$') { throw 'Invalid preview commit' }
hermes plugins install 'https://github.com/gateway/dreaming-lens.git#plugins/dreaming-lens' --ref $lensRevision --no-enable
if ($LASTEXITCODE -ne 0) { throw 'Plugin installation failed' }
```

Compare the resolved commit with the release's recorded source commit. Stop on
failure or mismatch; do not enable. The `#plugins/dreaming-lens` part selects the
package; `--ref` requires a full commit SHA, not a branch or tag name. A plain
`hermes plugins install gateway/dreaming-lens` selects stable repository contents
and does not select this preview. This source is not in the Hermes catalog: review
the displayed source/security warnings. These commands are verified against
official source, **not executed in Hermes**. If your release lacks these options,
use the ZIP route or update Hermes deliberately. Continue only after a successful
install, using the active agent/profile consistently:

```sh
hermes plugins list
hermes plugins enable dreaming-lens
hermes plugins list --enabled
```

Start a new chat and follow Setup below. If a same-name plugin already exists,
stop and read Update before replacing it.

## Install the private `.3` ZIP

Obtain the privately supplied `dreaming-lens-hermes.zip` and its matching
`dreaming-lens-hermes.zip.sha256` in the same folder. Keep them separate from any
historical downloads with the same filenames. Verify with either:

```sh
sha256sum -c dreaming-lens-hermes.zip.sha256
# macOS alternative:
shasum -a 256 -c dreaming-lens-hermes.zip.sha256
```

Windows PowerShell can verify and extract the ZIP without Unix tools:

```powershell
$lensExpected = ((Get-Content dreaming-lens-hermes.zip.sha256) -split '\s+')[0]
if ((Get-FileHash dreaming-lens-hermes.zip -Algorithm SHA256).Hash -ne $lensExpected) { throw 'Checksum mismatch' }
if (Test-Path lens-transfer) { throw 'Use a fresh extraction folder' }
Expand-Archive dreaming-lens-hermes.zip lens-transfer
```

Compare with the digest supplied through your trusted source too; a sidecar detects
corruption, not authenticity. Extract into a new empty staging folder:

```sh
mkdir lens-transfer
unzip dreaming-lens-hermes.zip -d lens-transfer
```

The extracted `dreaming-lens/` contains `plugin.json`, `skills/setup`,
`skills/create`, `runtime`, `LICENSE` and this guide. Check `plugin.json` for
`"version": "0.2.0-hermes.3"` when testing this candidate. Review before enabling.
The current Hermes `plugins install` command accepts catalog/Git sources, not a
plain ZIP or directory. Use supported user-plugin directory discovery for this
ZIP installation. For the default agent only, with no existing same-name plugin:

```sh
mkdir -p "$HOME/.hermes/plugins"
test ! -e "$HOME/.hermes/plugins/dreaming-lens" && \
  test ! -L "$HOME/.hermes/plugins/dreaming-lens" && \
  cp -R lens-transfer/dreaming-lens "$HOME/.hermes/plugins/dreaming-lens"
```

In Windows PowerShell, the equivalent default-agent copy is:

```powershell
$lensPlugins = Join-Path $env:USERPROFILE '.hermes/plugins'
New-Item -ItemType Directory -Force $lensPlugins | Out-Null
if (Test-Path (Join-Path $lensPlugins 'dreaming-lens')) { throw 'Read Update before replacing an existing plugin' }
Copy-Item lens-transfer/dreaming-lens $lensPlugins -Recurse -ErrorAction Stop
```

Continue only if copying succeeded. Then:

```sh
hermes plugins list
hermes plugins enable dreaming-lens
hermes plugins list --enabled
```

If the target exists, stop and follow Update below. A named agent/custom
`HERMES_HOME` has its own `plugins/`: use its actual home and the same profile
selection on every Hermes command. The default path is not a profile switch.
Manual copying bypasses the install command's source/security scan; independently
review the trusted package and do not bypass Hermes warnings. Portable packages
remain inactive until explicitly enabled. Use a new chat after enabling; no app
restart is requested.

Ask: “List available skills and load `dreaming-lens:setup`. Read the plugin README's
backend and credential notes first. Do not install anything until I request Setup.”
Expect `dreaming-lens:setup` and `dreaming-lens:create` through `skills_list` /
`skill_view`. Namespaced slash availability may vary; use natural language with
the exact qualified names.

## Choose the execution backend before Setup

The **local backend** is the simplest first acceptance target. Explicit Setup
uses `skills/setup/scripts/setup.sh` to bootstrap pinned uv, managed Python 3.11
and hash-pinned dependencies outside the plugin cache. No preinstalled Python/uv
is needed. Supported: macOS or glibc Linux, Intel/ARM 64-bit, with standard shell,
curl, tar/gzip, SHA256 tools and internet to GitHub/PyPI. The Windows 11 x64
PowerShell runtime includes local Credential Manager, direct images, detached jobs,
sessions, accounting and connection checks; follow the Windows branch in Setup/Create.
There is no Windows plaintext credential fallback. CI targets Windows Server 2025
x64 using Windows PowerShell 5.1 and Git Bash; your Windows 11 machine, Hermes
backend and media delivery still need acceptance. ARM64 is outside this preview.
Installation makes no provider call. Musl Linux
Setup is unsupported; choose a supported backend. The ZIP bundles the app
wheel and dependency pins, not offline copies of dependencies/Python/uv.

For **Docker/remote** terminals, confirm where commands actually run. The complete
skills/runtime package must be readable there; transfer/mount it if necessary.
Run Setup in that backend with a dedicated persistent private home. Host
executables, credential files and Keychain do not automatically exist remotely.
Keep runtime, state, input snapshots, outputs and selected credentials on protected
persistent storage across terminal calls and new chats. Detached workers can die
with ephemeral sandboxes: test process lifetime before relying on background
completion. Do not promise recovery until it passes. Use Hermes's supported media
transfer/delivery mechanism; a remote file path is not a local download link.

## Setup and credentials

Ask: “Run Dreaming Lens Setup using this package, preserve existing data paths,
and make no provider calls.” Use its resolved absolute launcher consistently.
The standard launcher is `$HOME/.local/share/dreaming-lens/bin/dreaming-lens` in
the execution backend; a custom Setup home changes that. Doctor/help are keyless.
On Windows, Setup uses `setup.ps1` (Git Bash delegates to it) and returns
`dreaming-lens.ps1` under `%LOCALAPPDATA%/DreamingComputers/DreamingLens/bin`.
Use that returned path; it is outside the plugin cache. No admin, global install,
profile edit or restart is required. Private data paths must be local beneath your
user profile, with safe ACLs and no junctions/hardlinks. Policy restrictions stop
Setup; do not change machine execution policy to bypass them.
Setup, discovery and doctor verify neither image access nor funds.

Dreaming Lens owns its file/storage selection and OS credential target,
independently of the Hermes login/profile. Keep an existing `OPENAI_API_KEY` from
your secure launcher; it needs no key entry or storage selection. These portable
instructions do not configure the separate native Hermes plugin's profile settings.

Choose **one** route; never paste keys into chat:

- **Windows Credential Manager:** on Windows, run the returned launcher with
  `keys set` privately in your own terminal; hidden entry uses the dedicated
  Dreaming Lens target. `keys status` checks presence, `keys remove` removes only
  that target. No file fallback or migration. `keys select windows` is the fixed
  Windows selection. Never enter the key in Hermes chat.
- **Selected file (macOS/Linux default):** run the resolved launcher's `keys set` yourself in
  a terminal in the same backend. Entry is hidden. The unencrypted, user-protected
  file is `$HOME/.config/dreaming-lens/credentials.json`, outside the plugin cache;
  same-user programs can read it. Existing configuration needs no replacement or
  Hermes prompt. `keys select file` selects file storage. Optional `keys select
keychain` explicitly selects OS storage and may prompt; no automatic Keychain
  lookup or migration is needed.
- **Host-managed environment:** securely configure `OPENAI_API_KEY` outside model
  context through your Hermes release's local credential/environment interface
  or secure process launcher. Never put its value in arguments, chat, manifests
  or diagnostics. For sandboxes add this non-secret declaration to the active
  agent's Hermes `config.yaml`, preserving other passthrough entries:

  ```yaml
  terminal:
    env_passthrough:
      - OPENAI_API_KEY
  ```

  Verify only environment **presence** with Dreaming Lens doctor in the actual
  backend. Environment takes precedence over selected storage; avoid an old env
  key masking a file. Hermes supports `required_environment_variables` for secure
  local prompts and automatic passthrough. This package leaves that metadata
  absent so `OPENAI_API_KEY` is not mandatory and file users are not prompted twice.
  Gateway/chat secrets must never be collected in-band.

Optional OS storage means macOS Keychain or an available, unlocked Linux Secret
Service; Linux secure-storage acceptance remains unverified. Before the first
OS-store access, including reuse of an earlier selection, the agent should explain
possible permission/unlock prompts. `keys set`, `keys status` and `keys remove`
access selected storage; `keys status` does so even with an environment key.
Connection checks and images read selected storage only when no environment key
exists. Setup, help, doctor and dry runs never read stored keys; `keys select`
reads no OS key. Never probe OS storage during discovery or silently switch
storage after a denied prompt.

Never ask the agent to read credential files, `.env`, clipboard or Keychain.
Doctor leaves stored keys `not_checked`; `keys status` is an optional local human
presence check. Only on explicit connection-verification request, `keys check`
makes one models-list GET, with no images/inference. Success proves model listing
only; image access remains unverified and balance unknown. It authorizes no spend.

## Other-machine acceptance checklist

Record results privately and redact paths/IDs before sharing. These are pending
tests, not claims of compatibility already verified here.

1. **Discovery/setup:** record version/OS/backend, disabled-before-enable and
   enabled status, both qualified skills, Setup result and runtime version.
   Check `keys select --help` too; older same-version runtimes need explicit Setup
   refresh. If feasible, test a supported backend without Python/uv preinstalled.
   Confirm no global package or login changes.
2. **Keyless preflight:** ask Create to run doctor and dry-run one image with
   explicit model, dimensions, quality, format and persistent output/jobs/ledger
   paths. Record resolved dimensions; cost is unknown and access is unverified.
   Example: “Use Dreaming Lens Create. Preflight only, no paid call: a richly
   detailed night market built on a tidal observatory, indigo clouds, copper
   telescopes, lantern reflections, tiny astronomers and hand-lettered stalls
   reading NIGHT TIDE; cinematic depth, warm/cool light and balanced foreground
   detail. Flare, 1536x1024, medium quality, PNG, one image.”
3. **Optional paid image:** only after separately authorizing spend on that machine,
   submit the exact preflight once: “I authorize one image with those settings.
   Submit once, watch the job and deliver the original.” Keep job ID and absolute
   store paths immediately. No automatic retries/variants. Keyless preflight
   cannot guarantee a monetary ceiling.
4. **Optional paid edit:** separately authorize one targeted edit: “Keep composition,
   NIGHT TIDE lettering and people; change the copper observatory dome to oxidized
   turquoise. Preserve model, 1536x1024, medium quality and PNG. Preflight, then
   submit once within my one-edit authorization.” Verify ordered references,
   parent lineage, unchanged original and new receipt.
5. **Delivery/usage:** inspect actual files, dimensions, encoding, composition and
   edit fidelity. Verify preview plus working original download, manifest, job
   results, raw usage and dated local cost estimate. Balance remains unknown
   without a separate observation. Remote paths and watch exit codes alone do not
   prove delivery/success. Use bundled Create references for exact commands.
6. **New chat/keyless recovery:** retain job ID and absolute jobs/ledger/output
   paths. In a new chat request `jobs status`, `jobs watch`, `jobs results` only,
   without dispatch/replay. These require no key; when testing absent credentials,
   remove only the test process's environment exposure, retaining stored keys.
   Verify the same original/usage and no new provider request. Repeat across
   backend lifecycle boundaries if remote persistence matters. Missing state is
   unavailable evidence, not proof of no charge. Inspect uncertainty before retry.
7. **Optional SVG/GIF/4K:** extra paid tests require separate scope; read Create's
   formats reference first. SVG/GIF may add model work/charges; each 4K generation
   or edit is another request. Local inspection/dry-run adds no provider spend.
   Verify actual formats/dimensions and retained originals.
8. **Update/removal:** after workers finish, test below and confirm originals,
   history, accounting and credentials survive. Keyless results should still work
   through the persistent launcher. Record host-specific failures.

## Update, remove and diagnose

**Pinned Git install:** `hermes plugins update dreaming-lens` keeps the exact pin;
it does not advance to a new preview. Review a later release and use its full
commit SHA with the same subdirectory source and `hermes plugins install` command,
adding `--force --ref <full-commit-SHA> --no-enable` after workers finish and after
disabling the old plugin. Review warnings; enable only after success. Request an
explicit Dreaming Lens Setup refresh when runtime bytes change. Keep prior
environments for existing workers and retain artwork/state outside the plugin.

**Manual ZIP install:** there is no catalog/Git update provenance;
`hermes plugins update dreaming-lens` cannot fetch a new ZIP.
Verify/extract/review a new package in a
fresh staging folder. Let workers finish; run `hermes plugins disable
dreaming-lens`, move the old plugin folder to a private backup **outside** scanned
`plugins/`, copy the new complete folder, enable, and use a new chat. Request
explicit Dreaming Lens Setup refresh if runtime bytes changed; copying a plugin
does not update the persistent launcher. Retain old environments for workers.

`hermes plugins remove dreaming-lens` removes the user-plugin folder; read its
confirmation/warnings. It does not intentionally remove Dreaming Lens's separate
runtime, originals, jobs, accounting or selected credentials. Keep artwork/state
outside plugin folders. Existing sessions may retain loaded instructions until a
new session; follow Hermes's displayed activation status. Runtime/data/key
deletion is a separate deliberate action.

Share only OS/backend/version, ZIP digest, discovery, safe doctor categories, job
phase and sanitized errors. Redact usernames, private paths, prompts, media,
sensitive request/job IDs and provider payloads. Never share raw env/config/key
files, ledgers or complete manifests as diagnostics. Retain evidence for recovery.

## Sources and package ownership

Statically verified 2026-12-09 against official
[portable packages/directory discovery](https://hermesagent.com/docs/developer-guide/plugins#portable-agent-plugins-v1-packages),
[skill credentials/passthrough](https://hermesagent.com/docs/developer-guide/creating-skills),
[skill usage](https://hermesagent.com/docs/user-guide/features/skills) and
[native image providers](https://hermesagent.com/docs/developer-guide/image-gen-provider-plugin).
Installer/parser/discovery details were read in source
[7c3dac90](https://github.com/NousResearch/hermes-agent/tree/7c3dac90ba6c48696de0a508ea75f8e1ef3798e4/hermes_cli)
(`subcommands/plugins.py`, `plugins_cmd_install.py`, `plugins_discovery.py`,
`agent_plugins.py`). Recheck for your release; no minimum version is experimentally
established.

The Hermes package reuses canonical Setup/Create skills and the shared runtime,
with its own preview display version and no divergent frontmatter or image
implementation. MIT licensed. [Dreaming Computers](https://DreamingComputers.com) ·
[@dreamingcomputers](https://www.instagram.com/dreamingcomputers/) ·
[info@DreamingComputers.com](mailto:info@DreamingComputers.com).
