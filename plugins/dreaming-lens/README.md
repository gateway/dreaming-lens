# Dreaming Lens for Hermes · development preview

Ask naturally for an image or revision with Create; its shared creative guidance
shapes the brief before the existing request and approval flow. Use **Prompt** for
text alone: “Draft a poster prompt for a midnight greenhouse concert.” Prompt makes
no image API call or charge; host chat usage may still apply. Packaged skills
include the guidance inline. Host installation and credential rules still apply.

Create an image, then revise its original in the same local Hermes session.
Dreaming Lens by [Dreaming Computers](https://DreamingComputers.com) uses your
dedicated OpenAI API key. You review each image request before spending.

Native development preview `0.3.0-dev.13` includes Prompt, Create, Setup and current
profile handling. Catalog admission and real-host acceptance remain open. Start
with install, configure once, prepare, then cancel before approving any paid request.

## Install and configure once

For supervised evaluation of **`0.3.0-dev.13`**, copy its full 40-character public
Git commit SHA from the [release notes](https://github.com/gateway/dreaming-lens/releases).
Replace `FULL_DEV13_PUBLIC_SHA` below with that exact SHA before running the command
in a local terminal (POSIX or PowerShell) with your intended Hermes profile selected.
Do not use a private development SHA or the placeholder literally:

```sh
hermes plugins install 'https://github.com/gateway/dreaming-lens.git#plugins/dreaming-lens' --ref FULL_DEV13_PUBLIC_SHA --no-enable
```

Review Hermes's dependency consent/plan; the host may download its managed Python
and packages on first use. No manual Python setup is needed. Stop if the plan
would replace incompatible host packages. In the interactive installer, press
**Enter** at the key prompt, then **No** at `Edit these now? [y/N]:` to defer
configuration. The disabled copy is intentional. Next, in the same profile:

```sh
hermes plugins list
hermes plugins enable dreaming-lens
hermes plugins config dreaming-lens
```

Verify the list identifies the expected `dreaming-lens` source/version before
enabling. Check that `/lens`, four declared tools, Prompt, Setup and Create are
discovered after a fresh local session or supported host reload.
Ask for **Dreaming Lens Prompt** for text only; it needs no key
and makes no image API request. Host chat usage may still be billed.

If installation times out, run `hermes plugins list` before retrying: it may have
left a disabled copy. Verify that copy's source/version, then enable and configure
it rather than blindly reinstalling. If its identity is wrong or incomplete, keep
it disabled and use the reviewed replacement procedure below. `--yes-deps` and
`--no-enable` do not establish unattended credential-prompt behavior. No unattended
install guarantee is made. The interactive Enter/No flow was externally tested
on Windows 11 with Hermes 1.0.7; it is not proof for every OS or current SDK host.
Repeat installation, enablement and configuration for each intended profile.

The exact Git subdirectory is required. The repository's `main` tree and portable
package are not this native source package. `hermes plugins install dreaming-lens`
is reserved for a future merged catalog entry. The release-note SHA selects the
reviewed native `dev.13` package. Keep its source receipt and public SHA for updates
or rollback; a version alone does not establish byte identity.

Use an authenticated local gateway session with one attached viewer. Hosted,
remote and background sessions are unavailable. Each profile owns its key and
private storage; image API billing is separate from Hermes, Codex and ChatGPT
subscriptions. Preparation checks storage without reading a key or using network.

In the active profile, `hermes plugins config dreaming-lens` opens Hermes's masked
**OpenAI API key** field. Enter a dedicated OpenAI project key there. Desktop
Plugins/settings navigation depends on the build; its full save, replace, remove
and gateway-refresh workflow remains unverified. Use supported host controls.
Never enter a key in chat, tool/shell arguments or normal settings. Reopen the masked
editor to replace the key; a blank field preserves an existing key. For an unmanaged active profile, remove this dedicated
key with `hermes config unset DREAMING_LENS_OPENAI_API_KEY`; host-managed
credentials require the host's credential controls. Hermes owns the profile's
`.env` and may remove mirrors of the same key value, so use a dedicated key.
Never edit or print that file through the agent. Confirm presence only through
host controls, never by displaying the value. After replacement/removal, restart
or refresh through supported host controls and check the selected profile again.
Live gateway refresh after
removal is unverified; removal blocks future use once the host scope reflects
it and does not delete images, receipts or provider charges.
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

1. Ask: “Prepare a widescreen cinematic PNG, high quality. Don't spend yet.” Include
   your prompt, model and desired shape or size. The agent prepares a private
   offline preview with resolved settings and a request ID. No key is read and
   no network request is made. Repeating that request ID with identical content
   returns the existing preview; changed content is refused. **A preview shows
   settings, not a generated image.** To try setup without spending, run
   `/lens cancel ID` now. Cancellation before dispatch reads no key and sends
   no image request. You can prepare and cancel even before configuring a key.
   **Stop here after cancellation.** Approval below applies only to an uncancelled
   preview or a new, separately prepared request. Use the returned `id` for slash
   commands; `request_id` is the idempotent preparation label, not the command ID.
2. Review the returned `/lens approve ID` command and run it yourself in the
   same local session. The fresh choice shows the exact prompt, model, dimensions,
   quality, complexity and any reference ID/hash. Cost and credit balance are
   unknown before dispatch. **Cancel** is first. Only **Approve this one paid
   request** permits one synchronous image request.
3. Ask the agent to query `dreaming_lens_status` with the request ID after approval.
   A completed generation or edit returns its full native `original_path`, SHA-256
   and usage receipt. Recovery uses verified saved bytes, without a key or another
   image request. The model can see this local path; status does not upload the
   file. No automatic upload is authorized. You can also run `/lens status ID`.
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

## Storage readiness and repair

Preparation checks the active profile's host-owned private storage before any
key read or provider request. The same protections apply to status, approval,
cancellation and original recovery. Failures return fixed guidance without
private paths, keys or raw filesystem errors. Registration does not inspect keys
or create request storage. A connection check tests credentials, not storage.

On macOS, Linux and other POSIX hosts, check current-user ownership and private
modes (0700 directories, 0600 files), without symlinks, hardlink aliases or extra
ACL grants. On Windows, existing safeguards require a local profile within the
current user's home, with private ACLs and no network/device paths, symlinks,
junctions, reparse points or aliased files. These are platform safeguards, not
instructions to use a Windows directory or shell on another OS.

For `unsafe_storage` or `storage_unavailable`, have the operator check the active
profile's location, ownership, permissions, write access, disk space and mounted
filesystem. Do not delete the journal, clear data, weaken permissions or move an
active request to another profile. After repairing storage, inspect a returned
request ID with `/lens status ID`. If preparation returned no ID, prepare again
with the same `request_id` and unchanged content. Never automatically resubmit
uncertain work.
If storage blocks cancellation, no successful cancellation is established. If
storage fails after dispatch, the request may still be billable; status can
recover a persisted original after repair without another paid call.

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
field. The status tool exposes the completed original's native path only to its
owning session, after rechecking ownership. Accounting and preflight return no
original path; no tool returns the saved private prompt. Prompts
remain private user content; protect this data when backing up or removing a
profile. POSIX modes and Windows ACL/reparse checks protect storage; POSIX checks
assume the profile filesystem has no extra ACL grants to other users.

The host supplies the active profile's absolute plugin data path for each
invocation. Dreaming Lens does not derive it from a fixed home directory, drive
letter or installation path. Registration needs no bound profile; switching
profiles between requests selects that profile's storage. Switching during an
approval refuses the pending action before reading a key or sending a request.

Requests bind to the stamped profile home, route, canonical chat and exact
host-bound agent session ID. A different ID on the same route cannot read,
cancel, approve or edit the previous owner's records. Sessions in one profile
share its key and provider billing. Separate profiles need separate installation,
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
with the same profile, route, canonical chat and agent session ID. Reconnecting
with that identity can recover saved results without a key; key rotation affects
future approved requests. Reset, a new agent session and compression that rotates
the ID lose access to earlier requests. There is no automatic ownership transfer.
Do not resubmit uncertain work; inspect provider billing separately.

## Compatibility and dependencies

This native package reuses the compatible OpenAI SDK and Pillow in Hermes's
Python environment. It has no bootstrap, downloader, bundled wheel, executable,
bytecode or private interpreter. The manifest declares `openai>=2.54,<4` and
`pillow>=12,<14`; Dreaming Lens never runs pip or replaces host packages. Hermes
owns package resolution and may contact its configured registry during plugin
installation. Review the host's dependency plan before enabling; stop if it would
replace incompatible host packages. A separate Hermes profile separates private
configuration, credentials and data, **not** the Python interpreter or packages.
The native plugin does not discover `python`, `python3` or `py` on PATH. Hermes
selects its interpreter; `PLUGIN_PYTHON` below is only a maintainer build option.

Registration, setup guidance, offline preparation, status, accounting, recovery
and cancellation do not import the SDK or Pillow. An explicitly requested
connection check validates SDK compatibility; approved image dispatch checks both
packages before reading a key or sending a request. Missing or incompatible packages and
broken imports return `runtime_unavailable` with fixed operator guidance, without
raw package errors or private paths. Stable releases (including post/local builds)
within the declared bounds are checked; prerelease/development versions are
refused. Matching versions do not establish real-host acceptance.

If host packages drift after an update, stop paid work and ask the Hermes operator
to restore a compatible host-managed environment, then reload through supported
host controls. Do not use agent shell installs, alter Hermes core or weaken guards.
Preserve private data and inspect existing request IDs: local recovery and
cancellation remain available without these image dependencies. A refusal before
dispatch spends nothing; an earlier unknown outcome still requires reconciliation,
never an automatic retry. Already loaded code may require a host-managed reload.

Portable packages and terminal CLI workflows can reuse an operator-managed
Dreaming Lens launcher. They retain their existing runtime selection behavior;
their installation commands and developer QA dependencies are not Desktop setup
instructions. Maintainers can build this source package with Python 3.11+ using
`make hermes-catalog-plugin`; `PLUGIN_PYTHON` selects an existing
interpreter and output defaults to `dist/hermes-catalog/plugins/dreaming-lens`.
Building copies reviewed source only and does not install dependencies. Developer
QA uses the project's separate locked environment; it is not installed into Hermes.

The manifest's Hermes floor `>=1.0.4` is provisional legacy metadata, not a tested
support range or a verified SDK-capable minimum.
Offline fixtures exercise registrations, approval, real SDK JSON/multipart
serialization, original → reference editing and recovery. These checks do not
establish full Desktop acceptance: settings UI, native Windows/macOS/Linux host
support, live image quality, rendering, delivery and billing require separate
verification. Native OS and host-version acceptance must be recorded separately
before release. On Windows, use a supported local backend; Git Bash does not
establish native Windows acceptance. Hosted and remote backends are unavailable
through this preview.

## Updates, removal and version compatibility

Keep the reviewed source receipt with each package. It binds exact files,
plugin/library versions, capability profile, Python/dependency requirements and
runtime identity. Compare the whole payload to a trusted build; an editable
receipt is not a signature or runtime integrity enforcement. Do not replace an
active plugin in the middle of a request. Preserve its private state when
upgrading or rolling back, then inspect existing IDs rather than resubmitting.

Before changing versions, finish requests, disable the plugin and preserve a
private backup of its host-owned data outside the plugin directory:

```sh
hermes plugins disable dreaming-lens
```

A pinned Git install stays on its exact commit; `hermes plugins update dreaming-lens`
does not select a new preview for you. To replace it, review a complete native
package at a new public SHA and repeat the same subdirectory install command with
that SHA and `--force --no-enable`, then list, explicitly enable and reload through
host controls. For rollback use the previously recorded reviewed public SHA in
that same procedure. Keep the journal/originals; rolling back code does not reverse
provider charges, transfer ownership or restore access to incompatible records.
Do not pass a private development SHA to a public installation command.

To remove the plugin after requests finish:

```sh
hermes plugins disable dreaming-lens
hermes plugins remove dreaming-lens
```

Plugin removal is separate from dedicated key removal through the host controls
above. Preserve private originals, journal and receipts for reconciliation; removal
does not cancel an already dispatched request or erase provider charges. Do not
delete the profile as an uninstall shortcut.

Version `dev.10` retains the `requests-v8` journal and uses a stronger owner
identity. Records created by `dev.8`/`dev.9` remain intact but cannot be adopted:
the old route/chat binding cannot prove the current agent session. Reusing an old
request ID on that route returns `legacy_owner_unavailable` before approval or
secret reads. Old originals and receipts stay on disk for private operator
reconciliation; this preview offers no migration or transfer command. Version
`dev.7` has no image journal support and cannot resume those requests. Downgrading
is never a retry path. Earlier released packages remain distinct.

## Catalog admission

New catalog listings require the public Python SDK and an SDK-capable validator:
`hermes plugins validate PATH --require-sdk`, followed by the exact-pin
dependency/catalog checks in the
[submission guide](https://hermesagent.com/docs/developer-guide/plugins/catalog-submission).
This preview uses legacy native registration and private host guards; it is not
an SDK migration or a catalog-ready manifest. Earlier 15/15 validator results do
not establish current SDK admission. Keep submission on hold until public APIs
cover the existing authority checks, the supported Hermes floor is verified and
real-host acceptance is recorded.

The reviewed [public Python SDK](https://hermesagent.com/docs/developer-guide/plugins/sdk-guide)
does not yet cover all existing controls: a common immutable profile/session/route/
canonical-chat identity for tools and commands; live local-viewer and delegated,
fork or automated provenance; command interruption; strict profile-bound secret
reads without ambient fallback; and artifact/host-file policy authority. Declared
SDK secret reads do use Hermes credentials, but that alone does not prove the
stronger profile-only contract. A safe migration needs these supported APIs
through host isolation too. No released SDK-capable minimum is verified.

The preview retains its existing private guards. Viewer count restricts exposure;
viewer metadata cannot authenticate a person or prove continuity when one
connection replaces another. A host that changes agent authority without changing
the bound identity cannot be distinguished here. These boundaries need upstream
support and real-host acceptance; the manifest floor does not claim that proof.
The release notes identify the exact public pin; real-host acceptance remains
open. Catalog submission and paid image acceptance require separate authorization. Contact
[info@DreamingComputers.com](mailto:info@DreamingComputers.com) or
[@dreamingcomputers](https://x.com/dreamingcomputers).
