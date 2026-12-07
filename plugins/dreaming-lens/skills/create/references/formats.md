# Conditional formats and previews

These modes use direct Images. Read installed `--help` and dry-run the actual request; the CLI owns validation. Do not automatically substitute a session or another model when a combination rejects.

## SVG

Use `--format svg` for one nonstreaming generation. Local SVG editing, transparency, compression and raster partials are unsupported. If the user explicitly chooses an SVG author, pass `--svg-model ID` to both preflight and submission; otherwise omit it. No guessed author or retry is supplied. A project may require author selection and reject omission; report that outcome without automatically paying again.

The named author **Luna** maps to the verified selector `gpt-6-luna`. Preserve
that explicit choice as `--svg-model gpt-6-luna`; it is separate from Flare or
Sunburst, which selects the image model.

Deliver the unchanged `.svg` plus manifest as downloads. Report `vector.preview_status`; no local renderer is bundled. Distinguish the SVG viewport from requested/resolved reference-raster dimensions and host rendering. Preserve `usage.svg_usage` when present and the dated combined local estimate or unknown-cost reason. A separately rendered preview does not replace the vector original.

## Animated GIF

Use `--format gif` with `auto` size (the GIF default), one output, `--frame-count 2..16` (default 9) and `--frame-duration-ms 20..2000` in exact 10 ms steps (default 200). Exact size/aspect/resolution/presets, transparency, compression, masks, markup and streaming are locally unsupported. Numeric provider GIF pixel budgets remain unverified. Still references retain arbitrary ordered roles; animated inputs are unsupported.

Deliver the intact original `.gif`, a download and manifest; use an absolute-path embed/native media display where supported. Report `animations` frame count, frame dimensions, encoded delays, duration and loop value. Loop 0 means infinite repeats, null means no loop extension, positive means finite repeats; encoded repetition does not establish a seamless visual loop. If native animation cannot be observed, say so and keep the original download. Never replace it with a flattened still.

## Opt-in raster partial previews

For requested streaming only, add `--partial-images N` (0..3) consistently to direct preflight/submission, with one output. Zero still opts into streaming with final only. SVG/GIF/session previews are unsupported. Actual partial delivery is not guaranteed.

On a new `previews` entry, inspect/display its absolute path labelled **Incomplete preview**, at most once per index and at most the requested count. Coalesce updates and retain preview opt-in through reattachment. On completion deliver `receipt.images` as originals. Preview token surcharges can leave total cost unknown; retain the estimate's reason. Actual partial delivery/native display remains unverified unless observed for that run.
