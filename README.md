# Dreaming Lens

**Turn a creative brief into an original image, then refine it in conversation.**

Dreaming Lens by **Dreaming Computers** brings OpenAI image tools into Claude Code
and Codex. Describe what you need; your agent prepares the request, runs the
agreed image work and returns the original files.

- **Build campaign visuals and page artwork.** Direct the composition, lighting
  and finish in everyday language.
- **Turn references into product shots.** Choose what each image contributes,
  from a bottle's silhouette to a fabric pattern or studio lighting.
- **Refine and keep the originals.** Revise a saved image, compare the result and
  take the full-quality file into your project.

Choose `gpt-image-2.6-flare` (the default) or `gpt-image-2.6-sunburst`.
Access depends on your OpenAI account.

Dreaming Lens uses **your OpenAI API key and OpenAI API credits** for images.
Claude, Codex and ChatGPT host billing is separate; those subscriptions or
credits do not pay for these OpenAI API images. Any OpenAI
credit grants depend on your account and their terms—free credits are not promised.

## Get started in three steps

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and an OpenAI
API key. Install from [gateway/dreaming-lens](https://github.com/gateway/dreaming-lens)
in your terminal, then invoke Setup in your agent.

**Replacing a local preview?** Before adding GitHub, follow the
[Claude migration](packaging/claude/README.md#replace-a-local-preview) or
[Codex migration](packaging/codex/README.md#replace-a-local-preview). The preview
and release deliberately share IDs; adding a second source can retain the old one.

**Claude Code**

```sh
claude plugin marketplace add gateway/dreaming-lens --scope user
claude plugin install project-images@openai-tools-local --scope user
```

**Codex**

```sh
codex plugin marketplace add gateway/dreaming-lens --json
codex plugin add project-images@openai-tools-local --json
```

No manual clone, build or Python environment is needed. See the
[Claude Code guide](packaging/claude/README.md) or [Codex guide](packaging/codex/README.md)
for refresh and removal. Claude Desktop's **local Code mode** can use Code plugins,
subject to its version and policies. Ordinary Claude Chat, Cowork and cloud
execution are outside this supported setup.

**Dreaming Lens Setup** installs or repairs the runtime. **Dreaming Lens Create**
handles artwork and revisions. Their invocation names remain:

| Skill  | Claude Code                            | Codex                                  |
| ------ | -------------------------------------- | -------------------------------------- |
| Setup  | `/project-images:project-images-setup` | `$project-images:project-images-setup` |
| Create | `/project-images:project-images`       | `$project-images:project-images`       |

1. **Ask your agent to set up Dreaming Lens.** Invoke Setup explicitly:

   ```text
   /project-images:project-images-setup Set up Dreaming Lens, check the runtime
   and give me the local secure-key step. Keep my existing history and output paths.
   ```

   Setup may download Python 3.11 and pinned dependencies. Your agent resolves the
   installation paths and checks the runtime; you don't need to edit PATH.

2. **Add your key privately.** Run the exact local terminal command supplied by
   setup, ending in `keys set`. Enter your key in hidden input, never in chat.
   It is stored in macOS Keychain or Linux Secret Service, with no plaintext
   fallback. An existing configured key needs no replacement. Setup makes no
   provider call and does not verify API access or credit. To optionally check the connection
   explicitly after saving your key, ask:

   ```text
   Check my Dreaming Lens connection with keys check. Explain the safe result
   without exposing my key. Do not generate an image.
   ```

   This makes one model-discovery request, with a 10-second timeout and no retries.
   Success verifies that endpoint only; image access stays unverified and the
   remaining credit balance stays unknown. A 401/403 can reflect endpoint,
   project or policy restrictions; it does not establish a globally invalid key.

3. **Ask for your first image.** Invoke the image skill and describe the result:

   ```text
   /project-images:project-images Create a 3:2 editorial image for a coastal
   observatory retreat: a brass telescope on a limestone terrace, a deep indigo
   sea and a warm lantern at dusk. Leave quiet space on the left for a headline;
   don't add text. Use 2K, high quality and PNG.
   ```

A local preflight checks the request's settings. It does not establish model
access, predict the final charge or enforce a spending cap. Agree the paid scope
before submission. Once you've reviewed the preflight, you can say: “I authorize
one image with these settings. Save the original; no paid retries or extra variants.”
Existing authorization carries forward within its agreed scope.

After setup, keep giving your agent natural-language requests; it runs the tools
for you.

## From first idea to finished asset

Continue with the observatory image above. Once you've inspected it, give a focused
revision brief. This edit is a separate paid request:

```text
Keep the observatory's composition, terrace and telescope. Make the sky a softer
blue hour and add a thin crescent moon. Preserve the previous model, dimensions,
quality and PNG format.
Compare the result with the original and tell me whether the requested changes landed.
```

The agent reads and reapplies the earlier request's controls; direct edits do not
inherit them automatically.

When you're ready to use it:

```text
Give me the full-quality original of the revision with its actual dimensions.
Keep the first version too.
```

A chat preview may be resized. Dreaming Lens preserves the provider's original
bytes; displaying a preview and delivering an original are separate host capabilities.
See [original delivery and inspection](skills/project-images/references/delivery.md).

## More ways to create

**Combine references with roles you choose.** Attach accessible still images and
spell out what each one contributes. Reference numbers follow your supplied order;
they aren't fixed subject, style or background slots.

```text
Image 1 is the ceramic bottle whose silhouette and proportions I want to keep.
Image 2 supplies only the cobalt woven pattern for its surface. Image 3 supplies
lighting: a broad window reflection and a soft shadow. Create a premium product
image on warm ivory, with no added text. Use 4:5, 2K, high quality and PNG.
```

**Create a transparent product asset.** Use PNG or WebP to retain transparency:

```text
Create a transparent PNG of an artisan perfume bottle: smoked amber glass,
a sculpted brass cap and a tiny unlettered enamel seal. Three-quarter view,
careful studio highlights, no floor or backdrop. Use square 2K and high quality.
Inspect the transparency and show me the original with its actual dimensions.
```

**Choose a conversational session when you want retained image context.**
Ordinary revisions use direct image calls. A follow-up alone does not start a
session. Explicit sessions support one raster still per turn, narrower sizes and
controls, and additional conversation-model charges.

```text
Start an opt-in conversational image session for an illustrated tea-house poster.
Use 1024×1536, high quality and PNG. Show both models and supported controls,
and keep the session ID so we can return to the poster later.
```

Session controls differ from direct image requests: 4K, custom aspect/resolution,
masks, markup, SVG, GIF and partial previews are outside the session adapter.
See the [session guide](skills/project-images/references/sessions.md).

## Creative controls at a glance

| Control        | Choices                                        | What to check                                                                 |
| -------------- | ---------------------------------------------- | ----------------------------------------------------------------------------- |
| Model          | Flare (default) or Sunburst                    | Account access is separate from local validation                              |
| Canvas         | Aspect ratio, 1K/2K/4K or exact pixels         | Resolved pixels before submission; actual pixels afterward                    |
| Finish         | Quality and visual complexity                  | Separate controls with compatibility checks                                   |
| File           | PNG, JPEG or WebP                              | PNG/WebP for transparency; JPEG/WebP compression 0–100                        |
| References     | Ordered images, a mask or annotations          | User-defined roles; mask/overlay targets Image 1; preservation is approximate |
| Review         | Revision comparison or transparency inspection | Local artifacts and a qualified visual assessment                             |
| Jobs           | Background work and recovery by ID             | Recover existing work before resubmitting                                     |
| Special output | SVG, animated GIF or partial previews          | Separate controls and host display limits apply                               |

Read the [request guide](skills/project-images/references/requests.md),
[formats and previews](skills/project-images/references/formats.md) or
[job recovery](skills/project-images/references/lifecycle.md) for the details.
Supported settings do not guarantee access to a particular model on your account.

## A brief you can hand to your agent

Copy this brief and replace the creative direction and controls as needed:

```text
Use Dreaming Lens to create one image for my landing page: an editorial still life
of a folded ocean chart, a brass compass and sea glass on pale stone, with soft
morning light and open space above for a headline. No lettering. Use 3:2, 2K,
high quality and PNG. Preserve any references and roles I supply. Check it against
the brief and give me the unchanged original with its actual dimensions.
```

The skills cover [preflight and paid scope](skills/project-images/references/requests.md)
and [delivery and cost reporting](skills/project-images/references/delivery.md).

## Setup, privacy and platform details

The plugin retains the name `project-images`. Its managed runtime stays outside
plugin caches; keep originals outside those caches too. Setup preserves existing
state overrides and does not migrate or merge earlier history. Plugin removal
preserves the runtime, media, history and shared OS key. See the host installation
guides above for refresh and removal, or the [runtime and key guide](packaging/PYPI.md)
for secure launcher configuration, Python and CLI use.

Authorized image calls send your selected prompts and references to OpenAI.
Local histories and manifests can contain private content and paths; share them
deliberately. Usage may be unavailable. Cost figures are dated estimates, not
invoices, spending caps or authoritative balances. Read the [security and privacy
guide](SECURITY.md) and [OpenAI image guide](https://developers.openai.com/api/docs/guides/image-generation).

macOS arm64 offline workflows and native Claude rendering have been exercised.
Linux native secure storage remains unverified; Windows CLI is unsupported.
Release CI and exact public-install verification are pending. Attachments, SVG/GIF display and original downloads
depend on host support. Offline checks do not establish live image quality.

Dreaming Lens v0.1.0 is released under the [MIT License](LICENSE),
copyright 2026 Dreaming Computers. Source and releases:
[gateway/dreaming-lens](https://github.com/gateway/dreaming-lens).

[DreamingComputers.com](https://DreamingComputers.com) ·
[@dreamingcomputers](https://www.instagram.com/dreamingcomputers/) ·
[info@DreamingComputers.com](mailto:info@DreamingComputers.com)
