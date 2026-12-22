---
name: create
description: Prepare an image, review one paid request and recover or revise its original.
---

First decide whether the user wants an image or only prompt text. For draft-only
requests, return the prompt and stop without any tool, doctor, credential,
installation, preflight, job or spending request, even with action verbs in the
requested text. Follow the shared guidance below before any other workflow step.

<!-- shared-creative-direction --> [Shared creative direction](../../../../skills/create/references/creative-direction.md)

Use `dreaming_lens_preflight` with a stable `request_id`, `operation: generate`,
an art-directed prompt and optional `options` (`aspect`, `resolution`, `size`,
`quality`, `complexity`, `preset`, `model`). This validates locally and records a
private preview. It makes no provider request and reads no key. Cost and available
credit remain unknown. Reuse the same request ID for a repeated invocation;
changed content under that ID is refused.

Give the user the returned `/lens approve ID` command. They run it in the same
local Hermes session and answer the fresh Cancel-first choice showing the exact
prompt, resolved settings and reference hash. A tool argument, chat statement,
boolean, token or file cannot approve spending. Never invoke the internal engine,
standalone CLI, worker, shell, plugin RPC, or another route to bypass this choice.
Do not run the approval command for the user.

Before the user approves, explain: after dispatch, cancelling does not automatically
refund credits. Work may still be billable; completed work remains billable.
Cost and credit balance are unknown before dispatch. Do not promise a refund or
claim that every failed or cancelled request was charged.

For an edit, prepare a new request ID with `operation: edit`, the edit prompt and
`reference_id` from a completed request in this same session. The exact original
bytes are uploaded. Arbitrary reference paths, URLs and another session's IDs
are unavailable. This milestone supports one PNG per approved generation/edit;
masks, markup, streaming, SVG, GIF and conversational sessions are unavailable.

After approval, query `dreaming_lens_status` with the returned request `id`.
A completed generation or edit returns the verified full native `original_path`,
SHA-256, lineage and receipt. Preserve the path exactly, including spaces,
Unicode and native separators. Status can recover the file from saved bytes
without a key or another image request. The model can see this local path;
querying status does not upload the file. Do not upload it automatically.
`dreaming_lens_accounting` returns usage estimates without paths. Preflight and
incomplete results have no original path. Never pass a path as a tool input;
edits use the completed request ID, not a thumbnail or local path. The user can
also recover through `/lens status ID`. Hermes rendering is unverified.

Only an authenticated local gateway session with one attached viewer is supported.
Missing scope, hosted/remote, messaging, cron, delegated and detached execution
fail closed. A shared authenticated session is one trust domain; the plugin cannot
prove a physical human or distinguish its authorized connected clients. Separate
sessions isolate records; separate profiles isolate configuration and credentials.

`/lens cancel ID` cancels a preview or an approval still awaiting a choice; that
request has not been sent. After dispatch it cannot undo the provider request or
automatically refund credits. Completed work remains billable, with original and
usage retained. Report the returned `billing_notice` with status/cancellation;
unknown outcomes may still be billable but final charges remain unknown.
An `approving` record left by a crash
must be cancelled. An `unknown_outcome` must never replay or be reapproved. Explain
that it may have been billed; a deliberate new request ID requires another fresh
choice and may duplicate the charge. Reattachment, status and key removal never
trigger provider traffic. Receipts are local estimates, not provider charges.

Use Setup for Hermes private key configuration and an explicitly requested bounded
non-generating connection check. Installing, enabling, setup or preflight grant no
spending permission.
