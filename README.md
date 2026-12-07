# Dreaming Lens

**Turn your OpenAI API credits into cinematic images, product photography, SVG vectors and animated GIFs inside Claude Code or Codex.**

Bring references, shape the lighting, change one detail, then take the original
artwork into your project. Dreaming Lens by **Dreaming Computers** puts creative
direction in your conversation.

## Make something worth looking at

- **Campaigns with atmosphere.** Build hero images, editorial scenes and
  illustrated posters, up to 4K.
- **Products with presence.** Create studio imagery and transparent PNG or WebP
  assets ready to place in a layout.
- **References with purpose.** Combine a subject from one image, material from
  another and lighting from a third. You direct each role.
- **Revisions in plain language.** Ask for a warmer sky, a different fabric or a
  targeted change using a mask or markup.
- **Vectors and motion.** Generate **SVG artwork** for scalable graphics and
  **animated GIFs** with control over frame count and timing.

Choose **GPT Image 2.6 Flare** (`gpt-image-2.6-flare`, the default) for fast
iteration, or **Sunburst** (`gpt-image-2.6-sunburst`) for detailed visual work.
See OpenAI's [image generation guide](https://developers.openai.com/api/docs/guides/image-generation)
and model pages for [Flare](https://developers.openai.com/api/docs/models/gpt-image-2.6-flare)
and [Sunburst](https://developers.openai.com/api/docs/models/gpt-image-2.6-sunburst).

**Outputs: PNG · JPEG · WebP · SVG · animated GIF.** Originals are preserved;
chat previews and downloads depend on host support.

## Install, set up, create

Add the plugin in your terminal. Already using a local preview? Follow the
[Claude migration](packaging/claude/README.md#replace-a-local-preview) or
[Codex migration](packaging/codex/README.md#replace-a-local-preview) first.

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

**1. Run Setup in your agent.** Use the command for your host:

| Host        | Setup                                  | Create                           |
| ----------- | -------------------------------------- | -------------------------------- |
| Claude Code | `/project-images:project-images-setup` | `/project-images:project-images` |
| Codex       | `$project-images:project-images-setup` | `$project-images:project-images` |

Ask: “Set up Dreaming Lens and give me the secure local key step.” Setup automatically
installs everything Dreaming Lens needs in its own private folder. **No separate
Python or uv installation, PATH changes or app restart.** First setup needs internet.
Discovery alone installs nothing; see the [runtime guide](packaging/PYPI.md) for details.

**2. Add your OpenAI API key privately.** Setup gives you a resolved local terminal
command ending in `keys set`. Run it and enter the key in hidden input, never in
chat. Storage uses macOS Keychain or Linux Secret Service, without a plaintext
fallback. Keep any existing configured key.

**3. Invoke Create and give it a brief.** Try one below, then keep directing the
result in everyday language. Your agent saves the originals.

## Six places to start

**A cinematic scene**

> Create a 16:9 cinematic image in 4K: a cliffside observatory above a sea of
> clouds, brass telescopes catching the first amber light, figures on the
> terrace. Deep indigo shadows; leave breathing room for a headline. No lettering.

**A product asset**

> Make a transparent square 2K PNG of an amber perfume bottle with a sculpted
> brass cap and an unlettered enamel seal. Three-quarter view, glass
> highlights, no backdrop.

**Blended references**

> Image 1 supplies the ceramic bottle's silhouette. Image 2 supplies only its
> cobalt woven surface pattern. Image 3 supplies the soft window lighting. Blend
> those roles into a premium 4:5 product image on warm ivory, 2K, high quality.

**A focused revision**

> Hey, change the bottle's cap to brushed copper. Keep the silhouette, label,
> lighting and framing. Keep the model, dimensions and settings;
> save this as a new version beside the original.

**A celestial vector badge**

> Generate an SVG celestial observatory badge: an elegant crescent, orbital arcs
> and a tiny mountain silhouette, balanced like an engraved expedition emblem.
> Use Flare with gpt-6-luna explicitly selected as the SVG author. Deliver the SVG.

**A moment in motion**

> Create an animated GIF of a paper lantern glowing beneath a midnight-blue
> pavilion. Keep the camera still; let the light gently swell and fade. Use
> Sunburst, automatic size, 12 frames and 120 milliseconds per frame.

## Direct the details

| Control      | What you can ask for                               |
| ------------ | -------------------------------------------------- |
| Canvas       | Aspect ratio; 1K, 2K or 4K; exact pixel dimensions |
| Quality      | Low, medium, high, xhigh or max (model-dependent)  |
| Complexity   | Low, medium or high, separately from quality       |
| Transparency | Transparent PNG or WebP                            |
| Compression  | JPEG/WebP compression from 0–100                   |
| References   | Ordered still images with roles you specify        |
| Mask         | A targeted edit on the first reference image       |
| Markup       | Annotate the first reference to guide a change     |

Workflow limits apply. **GIF uses automatic size**, not 4K, exact aspect ratios
or masks; SVG is generation-only and the example selects the tested Luna author.
Edit preservation is approximate. See [formats](skills/project-images/references/formats.md)
and [controls](skills/project-images/references/requests.md).
[Sessions](skills/project-images/references/sessions.md) are opt-in, with extra model
costs and narrower controls.

> OpenAI API credits are separate from Claude, Codex and ChatGPT host billing.
> Model access depends on your account. Cost estimates are not an authoritative balance.

Setup supports macOS and glibc Linux on Intel/ARM64. Linux execution and native key
storage remain unverified; Windows is unsupported. Claude Desktop support is limited
to local Code mode, subject to host policy. See the [Claude](packaging/claude/README.md),
[Codex](packaging/codex/README.md) and [runtime](packaging/PYPI.md) guides.

**Dreaming Lens v0.1.1** · [MIT License](LICENSE) · © 2026 Dreaming Computers

[DreamingComputers.com](https://DreamingComputers.com) ·
[@dreamingcomputers](https://www.instagram.com/dreamingcomputers/) ·
[info@DreamingComputers.com](mailto:info@DreamingComputers.com)
