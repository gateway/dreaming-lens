# Security and privacy

Report suspected vulnerabilities privately to
[info@DreamingComputers.com](mailto:info@DreamingComputers.com). Include the affected
version/source revision, operating system, host version, expected behavior and
sanitized reproduction steps. No response-time or supported-release policy has
been established for this local development candidate.

Do not send API keys, credential-store exports, private prompts, user media, raw
provider responses, accounting databases or unredacted manifests/logs. Describe
the issue with synthetic files and portable paths. Ask before sending sensitive
material; ordinary email should not be treated as a secret-transfer mechanism.

## Keys and local access

Use hidden local terminal input with `openai-tools keys set`, or supply
`OPENAI_API_KEY` through a secure process launcher. Never pass keys as command
arguments, place them in plugin files or paste them into an agent conversation.
The runtime does not automatically load credential files. The
[key guide](packaging/PYPI.md#api-keys) describes precedence and storage limits.

OS storage protects a local user boundary; it does not isolate hostile code sharing
your user or interpreter. Environment variables and process memory remain
accessible to sufficiently privileged local processes. Workers inherit the selected
key when launched. Replacement/removal does not revoke a running worker's copy;
revoke a compromised key with the provider and stop affected work deliberately.

All installations share the same application OS-store entry. `keys remove` deletes
that entry, not environment overrides or provider-side credentials. Removing a host
plugin does not remove the separate CLI, key, original media, histories or ledger.

## Provider requests and retained files

Authorized image work sends prompts and selected inputs to OpenAI. Consult the
provider's applicable terms and data controls before submitting sensitive content.
This project's local storage controls do not establish provider retention rules.

Keep output, request snapshots, job/session history and accounting outside plugin
caches and public folders. Snapshots preserve inputs for execution/recovery;
manifests and receipts can expose filenames, lineage and local paths. Review every
file you share. Removing snapshots or moving stores can break recovery and
continuation; there is no automatic relocation/merge or complete erasure command.

Help, dry runs, local inspection and job/session reattachment need no provider key.
`doctor` does not query OS key storage; `keys status` reports presence only and may
require OS permission. Neither validates account access or credit. Keep unknown
outcomes visible and inspect existing records before retrying a paid request.
