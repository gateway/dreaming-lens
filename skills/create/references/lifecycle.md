# Watch, reattach and preserve uncertain outcomes

Start an existing run with `dreaming-lens jobs status JOB_ID --jobs-dir DIR`. Preserve its original absolute jobs/output/ledger paths. If identity/location is absent, inspect the known records or ask for the missing location; a replacement request cannot discover an old outcome.

Run `jobs watch JOB_ID --jobs-dir DIR --after SEQUENCE`, starting at 0 for a new delivery. Retain the last delivered event sequence across reattachment. Watch emits JSON lines only on actual changes and exits at terminal state; exit success does not mean image success. Use the command tool's background process/poll facility with short waits to keep chat responsive.

Give concise updates on real `queued`, `running`, `saving` and terminal transitions; coalesce repeated running/dispatch events. Event `elapsed_seconds` is measured at that event. Read `jobs status` for current elapsed time during quiet periods. Do not invent a percentage, ETA or progress from silence. For requested partials, follow [formats](formats.md).

While chat is active, watch to terminal and read `jobs results JOB_ID --jobs-dir DIR`. Status/watch/results are local and keyless, with no request dispatch. If chat closes, compute may continue; a later chat reattaches by ID. Promise no unsolicited notification and create no scheduled automation.

For `completed`, verify the receipt's saved files and manifest, then follow [delivery](delivery.md). For `failed`, `interrupted` or `unknown_outcome`, report that exact state and its message. Inspect `retained_files`, accounting, recovery and manifest evidence. Received usage or saved output can exist despite a failed state. A complete retained manifest can establish saved output while job state remains ambiguous; explain both observations. Link usable retained originals without claiming persistence is complete.

Missing storage is unavailable evidence, not proof of no charge. Preserve identifiers, originals, snapshots and the original ledger. Read the current accounting evidence; do not repair by silently creating another ledger. Session recovery follows [sessions](sessions.md).

For requested cancellation, run `jobs cancel JOB_ID --jobs-dir DIR`, then status/results. Cancellation stops local work only; remote work and charges may continue, with no guaranteed refund. Never automatically resubmit a timeout, crash, cancellation, creative miss or unknown outcome. Review retained evidence before a deliberate new paid request within the user's scope.
