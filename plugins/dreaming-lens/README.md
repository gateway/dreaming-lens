# Dreaming Lens for Codex

Ask naturally for an image or revision with Create; its shared creative guidance
shapes the brief before the existing request and approval flow. Use **Prompt** for
text alone: “Draft a poster prompt for a midnight greenhouse concert.” Prompt makes
no image API call or charge; host chat usage may still apply. Packaged skills
include the guidance inline. Host installation and credential rules still apply.

Create and edit cinematic scenes, product photos, transparent assets, SVG artwork
and animated GIFs using your own OpenAI API key and credits. Keep the original
PNG, JPEG, WebP, SVG or GIF. Published by **Dreaming Computers**.

## Install

Use Codex locally on your computer. With the Codex command available, run these
once in your local terminal (POSIX or PowerShell):

```sh
codex plugin marketplace add gateway/dreaming-lens --json
codex plugin add dreaming-lens@dreaming-lens --json
codex plugin list --json
```

Verify `dreaming-lens@dreaming-lens` is installed and enabled in the list.
Then start a new local Codex chat and choose `$dreaming-lens:prompt` for text
only, or `$dreaming-lens:setup` to prepare the image runtime. Look for Prompt,
Setup and Create in the skill picker.

If your CLI lacks `plugin add`, add the marketplace with the first command, then
open **Plugins** in the desktop app or run `codex` and use `/plugins`. Find
**Dreaming Lens** in the added marketplace and select its install/enable control.
If `codex` or marketplace commands are unavailable, update through the supported
Codex installer. No separate Python installation fixes a missing host command.

The GitHub repository is a **marketplace source**, not an archive upload or a listing
in the public Plugins Directory. OpenAI documents repository marketplace setup
through the CLI; workspace GitHub imports are a separate administrator feature.
A newly added local source may need an app refresh or restart before the desktop
directory shows it. If it has not appeared, use the terminal flow (`codex`, then
`/plugins`) rather than repeatedly installing copies. Setup itself needs no restart.
See [OpenAI's plugin packaging guide](https://developers.openai.com/plugins/build/plugins)
and [Plugins Directory guide](https://learn.chatgpt.com/docs/plugins).

## Set up and create

Ask Setup: “Set up Dreaming Lens and give me the private key step.” It automatically
prepares private tools and the image runtime. You don't need to install Python or
uv or change PATH. First use needs internet access. Setup makes no image or
authentication request.

If you need a stored key, Setup supplies one resolved local terminal command ending in
`dreaming-lens keys set`. Run it yourself; key input is hidden. On macOS/Linux the default is an
**unencrypted** file protected by user permissions at
`$HOME/.config/dreaming-lens/credentials.json`, outside the plugin cache. Other
programs running as your user can read it. On macOS/Linux, optional OS storage requires
`dreaming-lens keys select keychain` first and may prompt. Existing OS keys remain
untouched until explicitly selected. `keys select file` switches back; selection
survives updates and preserves both records. Request an explicit connection check
before the first paid image; it verifies model discovery only, not image access
or balance. Never paste keys into chat. Keep an existing
configured key. Codex and ChatGPT host billing is separate from OpenAI API credits.

Dreaming Lens owns its storage independently of your host login/profile. Keep an
existing `OPENAI_API_KEY` from your secure launcher; it takes precedence and needs
no key entry or storage selection. Optional OS storage uses macOS Keychain or an
available, unlocked Linux Secret Service. Windows uses the Dreaming Lens target
in Credential Manager for the current user on this machine, with no file fallback.

Before the first OS-store access, including reuse of an earlier selection, your
agent should explain possible permission/unlock prompts. `keys set`, `keys status`
and `keys remove` access selected storage; `keys status` does so even with an
environment key. Connection checks and images use selected storage when no
environment key exists. Setup, help, doctor and dry runs never read stored keys;
`keys select` reads no OS key. Presence checks are optional commands you choose
in a local terminal. A denied prompt must not silently change storage.

Choose `$dreaming-lens:create` and try:

> Create a cinematic 3:2 observatory on a stormy cliff, with warm brass instruments
> and indigo clouds. Use 2K, high quality and PNG. Save the original and show it.

Then keep directing it: “Change the clouds to a rose-colored dawn. Keep the
observatory, framing and settings. Save a new version.”

Setup supports macOS and glibc Linux on Intel/ARM64. The Windows 11 x64
PowerShell runtime includes local Credential Manager, direct images, detached jobs,
sessions, accounting and connection checks; follow the Windows branch in Setup/Create.
Windows has no plaintext credential fallback. Native Windows acceptance remains
unverified; installation makes no provider call.
Linux secure key storage remains unverified. Use a local Codex chat; cloud and
remote environments have not been verified for this local runtime and key
storage. Model access and available credit remain unknown until checked separately.
Previews and downloads depend on the host; the original file is retained.

## Upgrade from 0.1.x

This one-time name change replaces the old registration. In your local terminal:

```sh
codex plugin remove project-images@openai-tools-local --json
codex plugin marketplace remove openai-tools-local --json
codex plugin marketplace add gateway/dreaming-lens --json
codex plugin add dreaming-lens@dreaming-lens --json
```

If the old registration is absent, skip its remove commands. Start a new local
Codex chat and run `$dreaming-lens:setup` to upgrade the runtime. Keep the existing
key, artwork, history and output locations. The external runtime and old running
workers survive plugin removal. Setup preserves those paths and refuses customized
launchers; it does not merge separate histories. Remove any separately installed
preview copy through its original installation source too.

## Update or remove

For later updates, refresh the marketplace and reinstall the current plugin:

```sh
codex plugin marketplace upgrade dreaming-lens --json
codex plugin add dreaming-lens@dreaming-lens --json
```

Start a fresh local chat and invoke Setup explicitly for the new runtime.
If your host still shows old skills, follow its plugin refresh instructions.
Uninstall with:

```sh
codex plugin remove dreaming-lens@dreaming-lens --json
codex plugin marketplace remove dreaming-lens --json
```

Your external runtime, stored key, artwork and history remain. Their removal is a
separate deliberate action after workers finish. Removing the plugin or marketplace
does not remove the OpenAI key. Use the resolved launcher from Setup with
`dreaming-lens keys remove` for the selected store; remove any secure-launcher
environment override separately. Switching stores preserves the other store's key.

Before updating, finish running jobs and record the installed version and trusted
marketplace revision. Keep originals and history outside the plugin cache.
For rollback, remove the plugin and its marketplace registration, then re-add the
previously reviewed revision with
`codex plugin marketplace add gateway/dreaming-lens --ref COMMIT --json`
(replace `COMMIT` with its full public commit SHA), and add the plugin again.
A plugin rollback does not downgrade the external runtime or merge histories;
keep the working launcher and ask Setup to check compatibility before image work.
Never use rollback to retry a request with an unknown provider outcome.

[Creative briefs and controls](https://github.com/gateway/dreaming-lens#readme) ·
[MIT License](https://github.com/gateway/dreaming-lens/blob/main/LICENSE) · © 2026 Dreaming Computers

[DreamingComputers.com](https://DreamingComputers.com) ·
[@dreamingcomputers](https://www.instagram.com/dreamingcomputers/) ·
[info@DreamingComputers.com](mailto:info@DreamingComputers.com)

For support, send versions and a synthetic reproduction, never keys or private media.
