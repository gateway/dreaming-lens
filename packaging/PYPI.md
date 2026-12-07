# Dreaming Lens

Direct OpenAI image workflows for Python and coding agents, published under
Dreaming Computers. Uses the official OpenAI Python SDK and a direct API key.

Images use your own OpenAI API key and OpenAI API credits. Host subscriptions and
credits, including Anthropic billing, are separate.

The Python import is `openai_tools`; the command is `dreaming-lens` (`openai-tools` remains a compatible alias). Run
`openai-tools --help` for commands. API requests may incur provider charges.

Dreaming Lens v0.2.0 is published by Dreaming Computers under the
[MIT License](https://github.com/gateway/dreaming-lens/blob/main/LICENSE),
copyright 2026 Dreaming Computers.
[Source and releases](https://github.com/gateway/dreaming-lens).

For agent use, install the [Claude Code](https://github.com/gateway/dreaming-lens/blob/main/packaging/claude/README.md)
or [Codex](https://github.com/gateway/dreaming-lens/blob/main/packaging/codex/README.md)
plugin, then invoke `setup` explicitly. Setup automatically downloads
pinned, checksum-verified private uv, managed Python 3.11 and hash-pinned
requirements, then installs the bundled runtime wheel in its own private folder.
First use needs internet access to GitHub and PyPI. Plugin users need no manual
tool installation, clone, build, Python environment or PATH changes.

Python users can install a release wheel into their chosen Python environment.
Python 3.11+ and POSIX process/file-lock support are required; Windows CLI is
unsupported. Choose an absolute private `OPENAI_TOOLS_HOME` outside that environment
or any plugin cache, then run `openai-tools --version` and keyless
`openai-tools doctor`. Preserve the same home and explicit output/jobs/accounting
paths across contexts and upgrades.

macOS arm64 offline workflows and native Claude rendering have been exercised.
Linux native secure storage and other interpreter/platform combinations remain
unverified. Release CI and exact public-install verification are pending. Host
previews, downloads and autonomous routing depend on host capabilities.

## API keys

Run `openai-tools keys set` yourself in a local interactive terminal. Input is
hidden; setup fails if hidden input is unavailable. Repeating the command replaces
the stored key. Use `openai-tools keys status` for presence only and
`openai-tools keys remove` to remove the stored key. These commands make no provider
call and cannot verify access, organization, quota or credit. Never send keys in
chat, command arguments, plugin files or version control. No clipboard is read.

To verify the connection explicitly after private key entry, run:

```sh
openai-tools keys check
```

This sends one `GET https://api.openai.com/v1/models` with a 10-second timeout and
no retries. It makes no image or inference request. The safe JSON report includes
`category`, `http_status`, `request_id`, `key_source` and `access_verified`.
Success verifies model discovery only: `image_access` remains `unverified` and
`balance` remains `unknown`. A 401/403 may reflect endpoint permissions, project
restrictions or IP policy; it does not establish a globally invalid key. Check the
selected credential and account policies privately before replacing a configured
key. Setup, discovery, `keys set`, `keys status` and `doctor` never run this check
automatically. Agents run it only on an explicit connection/authentication
verification request.

Storage uses the current user's macOS Keychain or Linux Secret Service, under
service `openai-tools`, account `OPENAI_API_KEY`. All installations share this
entry. Linux needs an available, unlocked Secret Service in the same D-Bus session;
Linux native behavior is unverified. OS access may prompt or fail when locked,
denied or restricted. Windows CLI support is unavailable. No plaintext fallback,
backend plugins, keyring configuration discovery or credential migration is used.
Backend/property environment overrides are rejected for storage operations.

For automation, supply `OPENAI_API_KEY` through your secure process launcher.
Direct Python callers' `ImageClient(api_key=...)` takes precedence, followed by the
environment, then OS storage. A defined empty or invalid higher-priority key fails
instead of falling back. Local validation checks token safety, not provider access.
No `.env` is automatically loaded. Administrative `OPENAI_ADMIN_KEY` is separate.

Workers inherit the selected key at launch, including a key resolved from OS
storage. Changing/removing a key does not revoke an already running worker's copy;
revoke compromised keys with the provider. Keys stay out of job files, snapshots,
receipts and manifests. Environment variables and Python memory are accessible to
sufficiently privileged local processes; OS storage does not isolate code sharing
your user/interpreter. On macOS, replacement can remove the old key before saving
the new one. Failure reports unknown state; check status before retrying.

`keys status` distinguishes absent from unavailable storage and reports whether an
environment override is defined. It exposes no key prefix, suffix or fingerprint.
`doctor` checks only environment presence and labels OS storage `not_checked`;
it never establishes that an OS-stored key is absent. Help, dry runs, inspection,
accounting history and job/session reattachment need no key or OS storage lookup.

Website: [DreamingComputers.com](https://DreamingComputers.com) · Instagram:
[@dreamingcomputers](https://www.instagram.com/dreamingcomputers/) · Contact:
[info@DreamingComputers.com](mailto:info@DreamingComputers.com)

## Outputs, costs and support

Preflight with `image generate/edit --dry-run` before agreeing paid scope. Direct
requests and opt-in `sessions` have different controls; sessions retain context
and add conversation-model costs. A dry run validates local options, not provider
access or actual cost. Compare requested and resolved pixels, then verify saved
original dimensions. A host preview or link is not proof of original delivery.

Local accounting estimates and dated observations are not current credit, invoices
or enforced spending caps. Missing usage and unobserved credit remain unknown.
Authorized provider work sends prompts and selected images to OpenAI. Local
snapshots/history remain in your selected locations; manifests may disclose paths.
Review files before sharing and preserve unknown outcomes rather than replaying.
See the [official image guide](https://developers.openai.com/api/docs/guides/image-generation)
for current provider behavior.

For upgrades, finish/stop workers before replacing their Python environment and
retain state/originals. Plugin uninstall leaves the runtime, key and private data.
Remove the shared stored key separately with `keys remove` if desired, clear any
environment override separately, and uninstall the runtime with its environment's
package manager. Data deletion is a separate deliberate action and can break
recovery/continuation.

Support and private security reports: [info@DreamingComputers.com](mailto:info@DreamingComputers.com).
Include versions and synthetic reproduction steps; omit secrets, private prompts,
media, raw provider responses, ledgers and unredacted manifests/logs. No
response-time commitment is established.
