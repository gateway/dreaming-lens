# Dreaming Lens for Hermes · development preview

Create an image, then revise its original in the same local Hermes session.
Dreaming Lens by [Dreaming Computers](https://DreamingComputers.com) uses your
dedicated OpenAI API key. You review each image request before spending.

**Private development preview `0.3.0-dev.9`.** This is not a catalog release.
Installation, Hermes UI and live image delivery still need acceptance on a
separately authorized machine. Earlier portable previews are separate packages;
their Windows results do not establish support for this native preview.

## Install and configure

There is no catalog installation for this development version yet. Use only a
privately supplied, reviewed source package and its matching source receipt.
Install initially disabled through your Hermes version's plugin controls; review
its declarations before deliberately enabling `dreaming-lens`. If another
Dreaming Lens package is installed, preserve its data and follow the update
guidance below before replacing it. Do this in each intended Hermes profile.

For maintainers, Python 3.11+ builds the local package with
`make hermes-catalog-plugin`. Output defaults to
`dist/hermes-catalog/plugins/dreaming-lens`; `PLUGIN_PYTHON` selects an existing
interpreter. This source package has no installer, downloader, bundled wheel,
executable or bytecode. Hermes manages `openai>=2.54,<4` and `pillow>=12,<14`.
Dependency resolution may contact your configured Python package registry.
Standalone, portable Hermes and Claude/Codex packages keep their existing behavior.

In the active profile, open **Settings → Plugins → Dreaming Lens → OpenAI API
key**. Enter a dedicated OpenAI project key in the masked field. The local
terminal command `hermes plugins config dreaming-lens` opens the same editor.
Never enter a key in chat, tool arguments or normal settings. Blank fields
preserve an existing key; use Hermes credential controls to remove it.
Dreaming Lens reads only `DREAMING_LENS_OPENAI_API_KEY` from that profile's
Hermes secret scope. It does not migrate standalone keys or use environment
keys, credential files, OS key stores or another profile as a fallback.

API billing is separate from Hermes, Codex and ChatGPT subscriptions. Do not use
an admin billing key. Installing, enabling and saving settings make no provider
request. Ask for **Dreaming Lens Setup** if you need guidance. An optional,
explicitly requested connection check makes one non-generating GET to
`https://api.openai.com/v1/models`; success does not verify image access, quota or
credit balance. Neither setup nor this check authorizes an image request.

## Create, approve and recover

1. Ask: “Use Dreaming Lens Create to prepare an image. No paid call yet.” Include
   your prompt, model and desired shape or size. The agent prepares a private
   offline preview with resolved settings and a request ID. No key is read and
   no network request is made. Repeating that request ID with identical content
   returns the existing preview; changed content is refused.
2. Review the returned `/lens approve ID` command and run it yourself in the
   same local session. The fresh choice shows the exact prompt, model, dimensions,
   quality, complexity and any reference ID/hash. Cost and credit balance are
   unknown before dispatch. **Cancel** is first. Only **Approve this one paid
   request** permits one synchronous image request.
3. Read the result and usage receipt. To recover the original PNG path and SHA-256,
   run `/lens status ID` in the same session. Recovery uses saved bytes, without
   a key or another image request. Do not pass that private path to a model tool.
   Hermes rendering and download controls remain unverified.
4. To revise, ask Create for a new edit request using the completed request's ID
   as `reference_id`. Review and approve that edit separately. Dreaming Lens sends
   the exact saved original bytes, not a thumbnail or a reconstructed image.

An illustrative prompt pair you can adapt:

> Create a cinematic paper-cut illustration of a cliffside botanical observatory
> at blue hour. Layer terracotta domes, copper telescope rings and fern-filled
> glasshouses above an indigo sea. Put a small explorer in a saffron coat on the
> foreground bridge, with warm amber lanterns guiding the eye toward the dome.
> Wide 16:9 composition, rich tactile paper edges, no lettering.

> Edit that original: turn blue hour into a clear violet night, add a large
> ringed planet above the dome, and change the amber lanterns to turquoise.
> Preserve the architecture, explorer, camera angle and layered paper style.

These are illustrative instructions, not evidence of a generated image or an
actual edit. No gallery artwork is included or approved for publication. Real
artwork, screenshots and creative acceptance require separate approval and an
explicit spending scope. Do not publish user media or private session prompts.

## Models and controls

This preview exposes one PNG per generation or edit through the direct Image
API. It uses the project's dated December 1, 2026 capability profile:
`gpt-image-2.6-flare` by default, or explicitly `gpt-image-2.6-sunburst`.
Provider availability and your account's access remain unverified. The
[official image guide](https://developers.openai.com/api/docs/guides/image-generation)
describes the provider APIs; this plugin deliberately exposes a smaller workflow.

Ask for `aspect` (for example `16:9`) and `resolution` (`1k`, `2k`, `4k`), or an
explicit `size` such as `2048x1152`. Preview validates pixel limits and resolves
dimensions; requested aspect ratios can require approximation. Do not combine
size and resolution. `quality`, `complexity` and application presets `draft`,
`standard`, `final` are optional. The approval choice shows the resolved values.
Presets do not represent provider service tiers or fixed prices.

Arbitrary reference paths, URLs, other sessions' images, external imports, masks,
markup, streaming, SVG, GIF and conversational image sessions are unavailable
through this preview. A new request always needs its own approval.

## Cancellation and billing

Use `/lens cancel ID` to cancel a preview or a choice still awaiting approval.
The response identifies an unsent request. No image-provider request has been
made in that case.

**After dispatch, cancelling does not automatically refund credits. Work may
still be billable. Completed work remains billable.** Cancellation cannot
retract traffic or establish the provider's final charge. A completed request
keeps its original and receipt; cancelling does not delete them or reverse usage.

A timeout, provider error, invalid response or crash after the durable dispatch
claim leaves `unknown_outcome`. That is uncertainty, not confirmation of a
charge or a free request. Check provider billing; final charges remain unknown.
Never retry automatically. A deliberately new request ID needs fresh approval
and can duplicate a charge. If a crash leaves `approving`, cancel that approval;
it cannot be resumed. If a response was not persisted before a crash, its image
and usage cannot be recovered here.

Status and accounting tools read only a same-session request ID. They include
lineage, filtered numeric usage and a dated local USD estimate when possible.
Missing usage, cost or credit balance stays unknown. Estimates are not invoices,
actual provider charges or remaining credit. Status, recovery, cancellation and
key removal do not submit image requests.

## Privacy, network and profiles

Approved generation sends your prompt and controls to
`https://api.openai.com/v1/images/generations`. An approved edit also uploads its
saved reference bytes to `/v1/images/edits`. Clients use a fixed destination,
with no ambient proxy/CA trust, redirects or retries. SDK/HTTP debug logging is
refused. Outbound headers are rebuilt from verified body framing and the scoped
key. Raw provider errors, metadata and arbitrary usage strings are excluded from
responses and persistence. The plugin adds no telemetry service.

Private prompts, originals, lineage and receipts remain in the host-owned plugin
data directory under `requests-v8`. A private SQLite journal commits the dispatch
claim before network and serializes requests across threads/processes. Original
files are materialized in a private owner directory; conflicting files are
preserved. Request specs and receipts contain no key or filesystem-location
field. Model status tools reveal no original path or private prompt. Prompts
remain private user content; protect this data when backing up or removing a
profile. POSIX modes and Windows ACL/reparse checks protect storage; POSIX checks
assume the profile filesystem has no extra ACL grants to other users.

Two agents in one authenticated session share records and approvals. Different
sessions in one profile share its key and provider billing but cannot read or
approve one another's requests. Separate profiles need separate installation,
enablement, configuration and credentials; they do not share mutable plugin
state. Using the same upstream key still shares provider billing. Only reviewed
immutable runtime bytes may be shared. Use separate OS accounts or isolated
backends for hostile code running as the same OS user.

This preview requires an authenticated **local gateway session with one attached
viewer**, a bound session/route, stamped profile secret scope and host artifact
permission. Messaging, hosted backends, cron, delegated children, forks and
unknown host capabilities fail closed. It cannot prove a physical person is
present; authorized clients in that session share its trust. Another viewer is
refused. The connection-check tool records an explicit instruction, not proof of
human presence, and also refuses known background origins.

There are no detached jobs or workers. Image calls run synchronously. Lost
connections do not authorize another request; inspect status after reconnecting
to the same session. Key rotation affects future approved requests; saved results
remain recoverable without a key.

## Compatibility, updates and verification

The manifest's Hermes floor `>=1.0.4` is provisional, not a tested support range.
No Hermes runtime has been loaded on the development machine. Offline fixtures
exercise registrations, approval, real SDK JSON/multipart serialization, original
→ reference editing and recovery. They do not establish clean install, settings
UI, dependency installation, native Windows/macOS/Linux host support, live image
quality, rendering, delivery or billing. Native OS and host-version acceptance
must be recorded separately before release. On Windows, use a supported local
backend; Git Bash does not establish native Windows acceptance. macOS/Linux
local host behavior also remains unverified. Hosted and remote backends are
unavailable through this preview.

Keep the reviewed source receipt with each package. It binds exact files,
plugin/library versions, capability profile, Python/dependency requirements and
runtime identity. Compare the whole payload to a trusted build; an editable
receipt is not a signature or runtime integrity enforcement. Do not replace an
active plugin in the middle of a request. Preserve its private state when
upgrading or rolling back, then inspect existing IDs rather than resubmitting.
Version `dev.9` retains the `requests-v8` journal used by `dev.8`. Version `dev.7`
has no image journal support and cannot resume those requests. Downgrading is
never a retry path. Earlier released packages remain distinct.

Catalog admission, a clean exact public pin and real-host acceptance are still
open. Public submission, installation on a test host and paid image acceptance
each require their own authorization. Contact
[info@DreamingComputers.com](mailto:info@DreamingComputers.com) or
[@dreamingcomputers](https://x.com/dreamingcomputers).
