# Dreaming Lens for Claude Code

Ask naturally for an image or revision with Create; its shared creative guidance
shapes the brief before the existing request and approval flow. Use **Prompt** for
text alone: “Draft a poster prompt for a midnight greenhouse concert.” Prompt makes
no image API call or charge; host chat usage may still apply. Packaged skills
include the guidance inline. Host installation and credential rules still apply.

Create and edit cinematic scenes, product photos, transparent assets, SVG artwork
and animated GIFs using your own OpenAI API key and credits. Keep the original
PNG, JPEG, WebP, SVG or GIF. Published by **Dreaming Computers**.

## Install

Use **Claude Desktop → Code → a local session** on macOS. Pick a folder for your
artwork. This is the local Claude Code experience, with access to your computer's
runtime and secure key storage.

1. Click **+** beside the prompt. Choose **Add plugins**, or **Plugins → Browse
   plugins** (or **Manage plugins**, depending on your version). Some versions
   also show **Plugins** or **Customize** in the sidebar.
2. Add `https://github.com/gateway/dreaming-lens` as a marketplace repository,
   then install **Dreaming Lens**. Where the browser shows **Add marketplace**,
   choose it and enter the repository URL. If your version has no repository
   option, use the terminal alternative below.
3. Start a new local Code session. Type `/dreaming-lens:setup` and ask:
   “Set up Dreaming Lens and give me the private key step.”

The GitHub URL is a **marketplace repository**, not a plugin file to upload.
Claude's account plugin browser also accepts repositories through
**Customize → Plugins → Add → Add marketplace → Add from a repository**. That
saves a plugin to your Claude account; account-to-Code sync requires Claude Code
2.1.273 or later. Chat and Cowork have not been verified for Dreaming Lens's local
runtime and key storage. Use a local Code session for this guide.

### Terminal alternative

With Claude Code installed, run these once in your local terminal:

```sh
claude plugin marketplace add gateway/dreaming-lens --scope user
claude plugin install dreaming-lens@dreaming-lens --scope user
```

User scope is shared with Claude Desktop's local Code sessions on that computer.
Start a fresh session to load the skills. Organization policy can restrict plugins.
See [Claude's desktop guide](https://code.claude.com/docs/en/desktop#install-plugins)
and [plugin installation guide](https://code.claude.com/docs/en/plugins/install).

## Set up and create

Setup automatically prepares private tools and the image runtime. You don't need
to install Python or uv, change PATH or restart the app for Setup. First use needs
internet access. Setup makes no image or authentication request.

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
configured key. Claude billing is separate from OpenAI API credits.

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

Choose `/dreaming-lens:create` and try:

> Create a cinematic 3:2 observatory on a stormy cliff, with warm brass instruments
> and indigo clouds. Use 2K, high quality and PNG. Save the original and show it.

Then keep directing it: “Change the clouds to a rose-colored dawn. Keep the
observatory, framing and settings. Save a new version.”

Setup supports macOS and glibc Linux on Intel/ARM64. The Windows 11 x64
PowerShell runtime includes local Credential Manager, direct images, detached jobs,
sessions, accounting and connection checks; follow the Windows branch in Setup/Create.
Windows has no plaintext credential fallback. Native Windows acceptance remains
unverified; installation makes no provider call.
Linux secure key storage remains unverified. Model access and available credit
remain unknown until checked separately. Previews and downloads depend on the
host; the original file is retained.

## Upgrade from 0.1.x

This one-time name change replaces the old registration. In your local terminal:

```sh
claude plugin uninstall project-images@openai-tools-local --scope user --keep-data
claude plugin marketplace remove openai-tools-local
claude plugin marketplace add gateway/dreaming-lens --scope user
claude plugin install dreaming-lens@dreaming-lens --scope user
```

If the old plugin was installed at project or local scope, use that scope for
uninstall. If the old registration is absent, skip its uninstall/remove commands.
Start a new local Code session and run `/dreaming-lens:setup` to upgrade the runtime.
Keep the existing key, artwork, history and output locations. The external runtime
and old running workers survive plugin removal. Setup preserves those paths and
refuses customized launchers; it does not merge separate histories.
If you previously uploaded a copy to your Claude account, remove that old copy in
**Customize → Plugins** too so it cannot sync back as a duplicate.

## Update or remove

For later updates, run:

```sh
claude plugin marketplace update dreaming-lens
claude plugin update dreaming-lens@dreaming-lens --scope user
```

Start a fresh local session and invoke Setup explicitly for the new runtime.
If your host still shows old skills, follow its plugin refresh instructions.
Uninstall with:

```sh
claude plugin uninstall dreaming-lens@dreaming-lens --scope user --keep-data
claude plugin marketplace remove dreaming-lens
```

Your external runtime, stored key, artwork and history remain. Their removal is a
separate deliberate action after workers finish.

[Creative briefs and controls](https://github.com/gateway/dreaming-lens#readme) ·
[MIT License](https://github.com/gateway/dreaming-lens/blob/main/LICENSE) · © 2026 Dreaming Computers

[DreamingComputers.com](https://DreamingComputers.com) ·
[@dreamingcomputers](https://www.instagram.com/dreamingcomputers/) ·
[info@DreamingComputers.com](mailto:info@DreamingComputers.com)

For support, send versions and a synthetic reproduction, never keys or private media.
