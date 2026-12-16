---
name: setup
description: Configure Dreaming Lens through Hermes private plugin settings and optionally check the connection.
---

Configure the active Hermes profile using Settings → Plugins → Dreaming Lens →
OpenAI API key. The field is masked. In a local terminal, use
`hermes plugins config dreaming-lens` for the same masked editor. The operator
enters the dedicated key there; never ask for a key in chat or a tool argument.
Never display, copy, export or migrate credentials. OpenAI API billing is separate
from Hermes, Codex and ChatGPT subscriptions. Do not use an admin billing key.

Installing, enabling and saving settings authorize no provider calls. Only when
the user explicitly asks to check the connection, invoke
`dreaming_lens_connection_check` with `confirm: one_non_generating_request`.
This makes one GET /v1/models request, with no inference or image generation and
no retries. Discovery success verifies neither image access nor available credit.

If scope or credentials are unavailable, stop and direct the operator back to
the active profile's plugin settings. Do not inspect credential files, shell
variables, other profiles, key stores or terminal output to recover a key.

For image generation and editing, use Create to prepare an offline preview. Only
a fresh same-session `/lens approve ID` choice permits one billed request. Saving
a key or completing discovery never authorizes spending.

This is native development preview `0.3.0-dev.9`, not a catalog release or a
verified OS/host support claim. Do not direct users to an older portable preview
as if it were this package. Each intended profile needs deliberate installation,
enablement and configuration. Sessions in one profile share its key/billing;
separate profiles using the same OpenAI key still share provider billing.

Before approval, explain that cancelling after dispatch does not automatically
refund credits; work may still be billable and completed work remains billable.
Final charges come from provider billing, not local usage estimates. There are
no detached jobs in this preview. Do not promise zero charges after a timeout,
provider error or cancellation, and do not infer a charge from an unknown outcome.
