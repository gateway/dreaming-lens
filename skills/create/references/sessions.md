# Explicit Responses sessions

Use only after the user chooses retained conversational context or supplies a session ID. Name both models: mainline `gpt-6-luna` and image tool `gpt-image-2.6-flare` or explicitly chosen `gpt-image-2.6-sunburst`. Preserve choices without substitution. Retained context is billable in addition to image generation.

Read `sessions start --help` / `sessions edit --help`. The local adapter supports one PNG/JPEG/WebP still per turn; sizes `auto`, `1024x1024`, `1024x1536`, `1536x1024`; quality, background and JPEG/WebP compression. It rejects 4K/custom sizes, aspect/resolution/presets, masks, markup, SVG, GIF, previews and explicit complexity. The provider schema may be broader; only the installed adapter is usable. Reject unsupported controls before spending, then let the user choose a direct edit or a deliberately changed session request. Never reduce dimensions silently.

```sh
dreaming-lens sessions start --prompt-file /absolute/prompts/demo.txt \
  --conversation-model gpt-6-luna --model gpt-image-2.6-flare \
  --size 1024x1536 --quality medium --format png \
  --output-dir /absolute/artwork --jobs-dir /absolute/state/jobs \
  --accounting-db /absolute/state/accounting.sqlite3 --dry-run
```

Show both models, `effective_tool`, requested/resolved dimensions and ordered new-reference map. Obtain the same before-ledger observation and apply the existing spending scope. For authorized work issue the same command without `--dry-run` exactly once. Retain the actual returned **session ID, job ID and absolute jobs directory**; a start dry-run's proposed ID is not a created session. Follow [lifecycle](lifecycle.md) and [delivery](delivery.md).

For continuation, use the explicit session ID and inspect keyless `sessions show/history SESSION_ID --jobs-dir DIR` first. Run `sessions edit SESSION_ID --prompt-file PATH --jobs-dir DIR --dry-run`, then the identical command without dry-run for an authorized turn. Edits inherit the saved head's models, controls, output root and absolute ledger. The CLI does not expose setting overrides on continuation; if the user changes those settings, explain that a deliberate new session or direct edit is needed.

New attachments use repeated `--image PATH` in the user's order, with arbitrary roles. Label them “new reference Image 1”, etc.; the previous session image is identified separately by saved context and is not another numbered upload. Show the dry-run map; clarify only missing/ambiguous files or roles.

Later chats use keyless `sessions show`, `history` and `resume SESSION_ID --jobs-dir DIR`. Resume validates/repairs local evidence and the same ledger row; it never dispatches. Read current repaired job usage/costs if historical receipt snapshots differ. Keep partial recovery warnings and unknown outcomes visible. Never infer the session from the latest job or replay old unknown turns.

A failed pending turn must be inspected before any new request. `sessions release SESSION_ID --job-id JOB_ID --jobs-dir DIR` is an explicit local action only for terminal undispatched/definitively rejected turns; it preserves history and unknown charge evidence. Unknown remote outcomes cannot be released. Expired remote context needs a deliberate new session with saved references or a direct edit, within agreed paid scope.

Leaving the session means choosing ordinary `jobs submit generate/edit` again. There is no global session/exit command. Keep old session/history; an exit dry-run needs no paid call.
