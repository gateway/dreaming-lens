# Dreaming Lens

**Turn your OpenAI API credits into cinematic images, product photography, SVG vectors and animated GIFs inside Claude Code, Codex or the Hermes native preview.**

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

Choose **GPT Image 2.6 Flare** (the default) for fast iteration, or **Sunburst**
for detailed visual work.
See OpenAI's [image generation guide](https://developers.openai.com/api/docs/guides/image-generation)
and model pages for [Flare](https://developers.openai.com/api/docs/models/gpt-image-2.6-flare)
and [Sunburst](https://developers.openai.com/api/docs/models/gpt-image-2.6-sunburst).

**Outputs: PNG · JPEG · WebP · SVG · animated GIF.** Originals are preserved;
chat previews and downloads depend on host support.

## Install and choose a skill

Use Claude Code, Codex or the Hermes native preview on your computer. The current
marketplace and pinned native preview below include **Prompt**, **Setup** and **Create**.

Already have Dreaming Lens 0.1.x? Follow the one-time upgrade in the
[Claude](packaging/claude/README.md#upgrade-from-01x) or
[Codex](packaging/codex/README.md#upgrade-from-01x) guide to keep one installation.

**1. Install in your local terminal.** Choose your host; no separate Python setup
is needed for these host installation commands. Use the commands as written in
POSIX shells or PowerShell. Organization policy can restrict plugins.

**Claude Code / Claude Desktop Code:**

On Claude Code **2.1.292+**, the officially documented shortcut is:

```sh
claude plugin install dreaming-lens --marketplace gateway/dreaming-lens --scope user
```

On older clients, use the tested two-step path, then verify the list:

```sh
claude plugin marketplace add gateway/dreaming-lens --scope user
claude plugin install dreaming-lens@dreaming-lens --scope user
claude plugin list --json
```

Look for enabled `dreaming-lens@dreaming-lens`. If disabled, run
`claude plugin enable dreaming-lens@dreaming-lens --scope user`.
[Desktop alternative and verification](packaging/claude/README.md#install).
If an update says “already latest” but Prompt is missing, use the
[data-preserving reinstall](packaging/claude/README.md#update-or-remove).

**Codex CLI / desktop:**

```sh
codex plugin marketplace add gateway/dreaming-lens --json
codex plugin add dreaming-lens@dreaming-lens --json
codex plugin list --json
```

Look for installed, enabled `dreaming-lens@dreaming-lens`. If your CLI lacks
`plugin add`, use **Plugins** in the app or `/plugins` in the local terminal UI
and install Dreaming Lens from the added marketplace.
[Refresh and verification](packaging/codex/README.md#install). This is a repository
marketplace, separate from the public Plugins Directory.

**Hermes CLI / Desktop native preview:** the public `0.3.0-dev.13` package is pinned
below. It includes Prompt, Setup, Create and current profile handling. SDK admission
and live Desktop acceptance remain open. Use only for supervised preview evaluation.

```sh
hermes plugins install 'https://github.com/gateway/dreaming-lens.git#plugins/dreaming-lens' --ref a9c4a227d56732ec89cce8386f4289329448d956 --no-enable
```

In the interactive installer, **Enter** skips the key, then **No** defers settings.
Review the dependency plan, then in the same intended profile run:

```sh
hermes plugins list
hermes plugins enable dreaming-lens
hermes plugins config dreaming-lens
```

After a timeout, check for the disabled copy before retrying. No unattended install
guarantee is made. Use the masked dedicated key field, then prepare → Cancel
without spending. Follow the [native guide](packaging/hermes_catalog/README.md#install-and-configure-once)
for recovery, key removal and local-session limits. This exact public SHA selects
the native `dev.13` package; neither `main` nor a catalog short name selects it.
The remaining steps here apply to Claude Code and Codex.

**2. Start a new local chat and choose a skill.**

| App         | Prompt                  | Setup                  | Create                  |
| ----------- | ----------------------- | ---------------------- | ----------------------- |
| Claude Code | `/dreaming-lens:prompt` | `/dreaming-lens:setup` | `/dreaming-lens:create` |
| Codex       | `$dreaming-lens:prompt` | `$dreaming-lens:setup` | `$dreaming-lens:create` |

**For text only**, try Prompt with “Draft a poster prompt for a midnight
greenhouse concert.” Skip Setup. Prompt needs no OpenAI API key and makes no
image API call. Host chat charges may apply.

**To generate an image**, run Setup first. Create requires a separate image
request and an [OpenAI API key](https://platform.openai.com/api-keys).
OpenAI bills image generation separately from your host subscription.

Ask: “Set up Dreaming Lens and give me the private key step.” Setup automatically
prepares what Dreaming Lens needs in its own private folder. No separate Python
or uv installation or PATH changes. Setup itself needs no app restart; your host
may need to refresh newly installed plugins. First setup needs internet.

**3. Add your key privately, then create.** If you need a stored key, Setup gives you one local terminal
command ending in `dreaming-lens keys set`. Run it and enter your key in hidden
input, never in chat. On macOS/Linux the default is an **unencrypted** user-permission-protected
file at `$HOME/.config/dreaming-lens/credentials.json`, outside the plugin cache.
Other programs running as your user can read it. On macOS/Linux, optional OS storage requires
`dreaming-lens keys select keychain` first and may prompt; existing OS keys are
untouched until explicitly selected. `keys select file` switches back, preserving
both records and remembering your choice across updates.
Dreaming Lens owns this storage, independently of Codex, Claude and portable
Hermes host logins/profiles. macOS uses Keychain; Linux needs an available,
unlocked Secret Service for optional OS storage. Windows uses its Dreaming Lens
target in Windows Credential Manager for the current user on this machine, with
no plaintext fallback. An existing `OPENAI_API_KEY` supplied by your secure
launcher takes precedence; keep it without entering another key or choosing storage.

Your agent should explain before the first OS-store access that permission or
unlock prompts may appear, including when reusing an earlier selection. `keys set`,
`keys status` and `keys remove` access selected storage; `keys status` does so even
with an environment key. Connection checks and images also read selected storage
when no environment key is present. Setup, help, `doctor` and image dry runs do not
read stored keys; `keys select` reads no OS key. Choose optional presence checks
yourself in a local terminal; a denied prompt must not silently switch storage.

Keep an existing configured key. Request an explicit connection check before your
first paid image; it verifies model discovery only, not image access or balance.
Then choose **Create** and try a brief below;
keep directing the result in everyday language. Your agent saves the originals.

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
> Use Flare with Luna as the SVG author. Deliver the SVG.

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
Edit preservation is approximate. See [formats](skills/create/references/formats.md)
and [controls](skills/create/references/requests.md).
[Sessions](skills/create/references/sessions.md) are opt-in, with extra model
costs and narrower controls.

> OpenAI API credits are separate from Claude, Codex and ChatGPT host billing.
> Model access depends on your account. Cost estimates are not an authoritative balance.

Setup supports macOS and glibc Linux on Intel/ARM64. Windows 11 x64 uses
PowerShell and Windows Credential Manager, with no plaintext credential fallback.
Follow the Windows branch in Setup/Create. Native Windows acceptance remains
unverified; offline platform tests do not establish host acceptance.
Linux secure key storage remains unverified. Use a local Claude Code or Codex
session: chat-only, Cowork, cloud and remote environments have not been verified
for this local runtime and key storage. Host previews and downloads vary.
See the [Claude](packaging/claude/README.md) and [Codex](packaging/codex/README.md) guides.

## Hermes packages

The current [native Hermes development preview](packaging/hermes_catalog/README.md),
`0.3.0-dev.13`, uses profile-owned settings and per-request approval. Install it
from the exact public Git SHA above. The historical
[portable Hermes package](packaging/hermes/README.md) uses the standalone runtime
and terminal key setup. Neither is a Marketplace admission claim.
Maintainers build native source with
`make hermes-catalog-plugin`; use a separate project QA environment, never the
Hermes interpreter. A separate Hermes profile isolates configuration and data,
not Python packages. See the native guide for dependency bounds and the Rule 9
host-API limitations; real-host rendering, delivery and paid acceptance remain
unverified.

**Dreaming Lens v0.2.2** · [MIT License](LICENSE) · © 2026 Dreaming Computers

[DreamingComputers.com](https://DreamingComputers.com) ·
[@dreamingcomputers](https://www.instagram.com/dreamingcomputers/) ·
[info@DreamingComputers.com](mailto:info@DreamingComputers.com)
