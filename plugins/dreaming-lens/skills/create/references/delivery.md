# Inspect and show the completed image

Read `jobs results` and the saved manifest. Use `receipt.images` for final artifacts, not a preview path. Preserve original bytes, format, compression and transparency; supply the full-quality original download without recompression, flattening, resizing or a screenshot substitute. Local derivative previews are inspection aids.

For raster stills, run keyless:

```sh
dreaming-lens image inspect /absolute/artwork/run/001.png \
  --output-dir /absolute/artwork/inspection-new
dreaming-lens image compare /absolute/before/001.png /absolute/after/001.png \
  --reference /absolute/reference.png --output-dir /absolute/artwork/comparison-new
```

`inspect` accepts ordered paths; `compare` orders Before, After, then repeated references. Each report needs a new directory. They leave originals intact and record hashes, encoded/oriented dimensions and any adjacent manifest lineage. Open the returned preview files with the host's image inspection tool; for edits inspect Before, After and references in order. Assess the requested visible changes as met, missed or uncertain. If actual inspection is unavailable, creative acceptance is unverified. API completion and report creation alone prove neither visual success nor native rendering.

## Image-led final reply

For every generation, edit or recovered result, display the completed `receipt.images` originals using the host's supported native media/attachment mechanism. Where final-reply absolute-path Markdown is supported, embed each image in the final reply even if an earlier tool result or file card already contains it. End with the images and descriptive original links, for example:

```markdown
![Artwork result](/absolute/artwork/result/001.png)
[Open original — artwork result](/absolute/artwork/result/001.png)
```

By default, use at most two or three short sentences before the images: the visible result and actual dimensions, `accounting.estimate.estimated_usd` as a per-run **local USD estimate** with pricing date/version (or **cost unknown** with its reason), and any material setting, inspection or delivery limitation. Give multiple outputs distinct descriptive labels rather than bare filenames or shortened paths. Keep the images and original links as the final elements, with no technical footer. Retain detailed accounting and execution evidence for an explicitly requested report.

An original outside the host chat's permitted folders or on a remote execution machine may be inaccessible despite a valid filesystem path. Use the host's supported attachment/download transfer or a byte-identical delivery copy in an already permitted folder; verify its hash/size when possible and link that delivered file. Keep the source original, manifest and parent lineage unchanged, and retain the source-to-delivery mapping privately. Work within existing access rather than expanding folder permissions or uploading publicly for a link. If supported delivery is unavailable, report the inaccessible path and limitation without claiming a usable download or rendering. Use [formats](formats.md) for conditional SVG/GIF display and metadata; a separately rendered preview does not replace the original.

File existence, an inspection-tool read and emitting Markdown do not establish that the user saw an image. Claim native rendering/playback only with tool or UI evidence; otherwise describe what was attached or linked and qualify unverified display when relevant. Host capabilities and scroll position remain outside the skill's control. If a saved image was missed or is inaccessible, recover and present that existing original through a supported mechanism. Report that recovery made no new image-provider request; host usage may still be billable, so avoid blanket free-of-charge claims.

## Retain detailed evidence

Keep job ID and absolute jobs directory, manifest/report and parent links available for follow-up. Sessions also need session ID and both models. Preserve originals, parent links and old manifests. Update an existing user-facing output index when that project uses one; an index is not required in an unrelated directory.

- Retain requested aspect/resolution/pixels, preflight resolved pixels and each artifact's `actual_dimensions`; `auto` stays unresolved until output arrives. Preserve model, quality, format, compression and background evidence.
- Retain provider `usage` with modality detail, or **usage unavailable**, and the estimate or unknown-cost reason. Sessions separate mainline/tool components, turn costs and session known subtotal/unknown components. Missing usage is never zero/free; retained context is billable.
- Receipt `accounting.before` → `after` describes local cumulative totals around recording this run (`finished_at` when known), not the remote billing instant. A null total with `known_estimated_usd` is only a known subtotal; retain `unknown_runs`. If persistence failed or snapshots are absent, report that limitation and preserve `persistence_error`.
- Run `accounting status --accounting-db ORIGINAL_LEDGER` again for a current after observation. Retain before/after status by local ledger path and `as_of`; concurrent work may contribute. A missing before observation stays unavailable rather than being reconstructed later.

Share manifests/reports deliberately when requested: they may disclose local names, paths and lineage, and older manifests may contain revised prompts. Private prompts, snapshots, credentials and full provider bodies stay private. Supply requested accounting detail with the qualifications below rather than appending it to every creative reply.

## Credit and account scope

Available credit before/after remains **unknown** without a scoped dated observation. A ledger path, API key presence or declared account label does not authenticate the key's organization. Subscription grants fund only the linked organization and can be followed by purchased-credit consumption; a grant does not mean future work is free. Billing configuration changes are a separate authorized task.

For `balance.last_observation`, include declared scope, source, `observed_at` and expiry/age; distinguish it from `projected_remaining_usd` at status time. External activity/grant changes are unaccounted for. Cached `accounting.observations_before` / `observations_after` provider Usage/Costs totals need organization/project scope, window, fetched time and age; aggregates cannot identify this job's debit. An explicit separate `accounting sync` may refresh them when configured; admin access is optional and never required for image work. Local estimates/manual baselines/projections are not invoices, authoritative account debits or current balances. Do not invent a hard cap from a local estimate, alert threshold or credit display.
