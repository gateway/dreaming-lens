---
name: setup
description: Configure Dreaming Lens through Hermes private plugin settings and optionally check the connection.
---

Start with install, configure once, prepare and cancel. Use the reviewed native
source package in Hermes plugin controls. Before retrying installation, run
`hermes plugins list` and check for an existing disabled copy. Verify its source/version before enabling
it; preserve its data.
Use `hermes plugins enable dreaming-lens` explicitly after reviewing that copy.
On the externally tested installer, Enter skips the key prompt, then No defers
configuration. Prompts can vary; local installer acceptance remains unverified.

In a local terminal, use `hermes plugins config dreaming-lens` for the active
profile's masked OpenAI API key editor. Desktop navigation and end-to-end refresh
depend on the build and remain unverified; use supported host plugin controls. The operator
enters the dedicated key there; never ask for a key in chat or a tool argument.
Blank preserves an existing key. For an unmanaged active profile, remove the
dedicated key with `hermes config unset DREAMING_LENS_OPENAI_API_KEY`; use host
credential controls for managed profiles. Hermes manages the profile `.env` and
may scrub mirrors of the same value. Never inspect or edit it through the agent.
Live gateway refresh after removal is unverified; confirm host scope updates.
Removal does not delete originals, receipts or charges.
Never display, copy, export or migrate credentials. OpenAI API billing is separate
from Hermes, Codex and ChatGPT subscriptions. Do not use an admin billing key.

Native Dreaming Lens reuses Hermes-managed OpenAI SDK and Pillow packages; it
has no bootstrap or separate Python runtime. Profiles separate keys and private
data, not interpreter packages. Do not run pip, install a standalone CLI or QA
tools, modify Hermes core or replace host packages to set up Desktop. Review the
host's dependency plan and stop if it would replace incompatible host packages.
For `runtime_unavailable`, stop paid work and ask the operator to restore compatible
host-managed packages from the reviewed plugin requirements, then reload through
host controls. Preserve private state and inspect existing request IDs. Status,
original recovery and cancellation remain available without SDK/Pillow; never
resubmit uncertain work automatically. A version check is not host acceptance.

Installing, enabling and saving settings authorize no provider calls. Only when
the user explicitly asks to check the connection, invoke
`dreaming_lens_connection_check` with `confirm: one_non_generating_request`.
This makes one GET /v1/models request, with no inference or image generation and
no retries. Discovery success verifies neither image access nor available credit.

If scope or credentials are unavailable, stop and direct the operator back to
the active profile's plugin settings. Do not inspect credential files, shell
variables, other profiles, key stores or terminal output to recover a key.

Use Create to prepare an offline preview: it shows resolved settings, not an
image. To exercise setup without spending, run `/lens cancel ID` before approval.
Stop after cancellation; only an uncancelled or newly prepared preview can be
approved. Slash commands use the returned `id`, not the preparation `request_id`.
Preparation and cancellation require no key or network. Storage readiness is
checked by the existing journal/platform safeguards; a connection check does
not verify it. On failure, follow the fixed diagnostic guidance: POSIX current
user ownership and 0700/0600 modes, or Windows local current-user home and private
ACLs; never bypass alias/symlink/reparse checks or impose Windows paths on other
hosts. Check write access, free space and filesystem availability. Do not delete
private data or weaken protections. Repair storage, then use `/lens status ID`
for a returned ID. If preparation returned no ID, repeat preparation with the same
`request_id` and unchanged content; never automatically resubmit uncertain work. A failed
cancellation is not confirmation that work stopped.

For image generation and editing, only
a fresh same-session `/lens approve ID` choice permits one billed request. Saving
a key or completing discovery never authorizes spending.

This is native development preview `0.3.0-dev.13`, not a catalog release or a
verified OS/host support claim. Do not direct users to an older portable preview
as if it were this package. Each intended profile needs deliberate installation,
enablement and configuration. Sessions in one profile share its key/billing;
separate profiles using the same OpenAI key still share provider billing.

Before approval, explain that cancelling after dispatch does not automatically
refund credits; work may still be billable and completed work remains billable.
Final charges come from provider billing, not local usage estimates. There are
no detached jobs in this preview. Do not promise zero charges after a timeout,
provider error or cancellation, and do not infer a charge from an unknown outcome.
