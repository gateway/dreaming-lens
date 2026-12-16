# Direct generation and editing

Read `dreaming-lens image generate --help` or `image edit --help`. Use a UTF-8 `--prompt-file` for long prompts, saved privately. Resolve actual local attachments before dispatch. Use the same request flags in keyless `image generate/edit ... --dry-run` and authorized `jobs submit generate/edit ...`; output, jobs and ledger paths are deliberate absolute locations.

## Translate the request

Select `--model` explicitly when chosen by the user; the installed direct default is `gpt-image-2.6-flare`, with `gpt-image-2.6-sunburst` also accepted. A validation pass does not prove current model access. Surface rejection without substitution.

- Dimensions: choose `--size WIDTHxHEIGHT` or `--aspect W:H --resolution 1k|2k|4k` (also numeric long edge). These are alternatives; a preset is another local choice. `auto` resolves only after the response. Show `requested_dimensions` and `resolved_size`; actual output comes from `actual_dimensions`, never inference. For example 9:16/4K resolves to 2160×3840, while square 4K resolves to 2880×2880 within the pixel budget. The CLI owns bounds/rounding. If the resolved dimensions do not meet an exact requested canvas, resolve that discrepancy before paying.
- Quality: `--quality auto|low|medium|high|xhigh|max`, independent from `--complexity low|medium|high`. Omitted direct defaults are medium quality/high complexity.
- Raster: `--format png|jpeg|webp`; transparent output requires `--background transparent` with PNG/WebP. JPEG cannot preserve transparency. `--output-compression 0..100` is available only for JPEG/WebP; omission lets the provider choose. Preserve the user's value without postprocessing the original.
- `--count` defaults to one. Streaming and advanced formats have narrower controls; read [formats](formats.md) when requested. The shared CLI validates combinations before dispatch.

## Revisions, ordered references and overlays

Read the selected parent manifest and identify the exact artifact (`--parent-image` is one-based, default 1). For an ordinary revision explicitly carry its dimensions/aspect/resolution, quality, complexity, model, format, compression and background into preflight; `--parent-manifest` records lineage, **it does not inherit settings**. Keep `auto` labelled unresolved if preserving it. Preserve any user-requested changes to those settings. Sessions have separate inheritance rules.

Use repeated `--image PATH` in the user's intended upload order. “Image 1”, “Image 2”, etc. are numbers, not fixed person/background/style slots. Keep every user-defined role and relationship in the prompt and show the preflight `edit.references` number-to-file map. A saved parent can occupy any reference number; include its actual artifact among the references and pass `--parent-manifest PATH [--parent-image N]`. Other references retain their meanings.

Choose the first reference as the overlay target before writing numbered instructions. Use either:

- `--mask PATH`: PNG with alpha, matching the first reference's dimensions, under 4 MiB. Transparent pixels identify the editable region. Treat preservation outside the region as a visual requirement to inspect, not a pixel-equality guarantee.
- `--markup PATH`: transparent PNG with outlined annotations, matching the first reference's oriented dimensions. Explain what each outline requests in the prompt. The CLI validates dimensions and resource limits.

Masks and markup are mutually exclusive. Inputs are ordered still PNG/JPEG/WebP files; the CLI snapshots their original bytes privately. Originals and earlier manifests remain unchanged.

## Preflight to one submission

```sh
dreaming-lens image generate --prompt-file /absolute/prompts/demo.txt \
  --aspect 9:16 --resolution 4k --quality high --format png \
  --output-dir /absolute/artwork --dry-run
dreaming-lens accounting status --accounting-db /absolute/state/accounting.sqlite3
dreaming-lens jobs submit generate --prompt-file /absolute/prompts/demo.txt \
  --aspect 9:16 --resolution 4k --quality high --format png \
  --output-dir /absolute/artwork --jobs-dir /absolute/state/jobs \
  --accounting-db /absolute/state/accounting.sqlite3
```

Choose the existing ledger before status; retain its JSON and `as_of` as the before observation. Missing admin access is normal. A local accounting error is a limitation to report, not a reason to switch ledgers. Confirm paid scope is already agreed, then submit the identical request once without `--dry-run`. Keep returned job ID, absolute jobs directory and ledger. Submission only establishes a local job; continue with [lifecycle](lifecycle.md). If command output is lost after possible side effects, inspect existing records rather than submitting again to discover the result.
