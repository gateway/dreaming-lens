---
name: create
description: Prepare an image, review one paid request and recover or revise its original.
---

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

Read `dreaming_lens_status` or `dreaming_lens_accounting` with the returned `id`.
They reveal only this session's status, lineage and filtered usage estimate,
never an original path or prompt. The user can recover the original file path
and SHA-256 through `/lens status ID`. Paths belong only in that local command's
reply, never copy them into a model tool or use a thumbnail as an edit reference.
Local file recovery is verified offline; Hermes rendering is unverified.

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
