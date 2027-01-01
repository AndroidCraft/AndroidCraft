# AndroidCraft

**AndroidCraft** is a Minecraft: Java Edition launcher for Android. Create
separate game instances for every version and mod setup you use, install
loaders and modpacks from inside the app, tweak renderers and controls,
and launch straight into the game — no PC needed.

> AndroidCraft is a third-party launcher and is not affiliated with Mojang
> or Microsoft. Minecraft: Java Edition is required and must be owned
> under your own Microsoft account. Game downloads come from official
> sources / the providers you choose in the launcher.

<img src="branding/androidcraft_icon.png" alt="AndroidCraft" width="128">

## Features

- **Multiple instances** — keep different Minecraft versions, loaders,
  mods and settings in separate instances, switch between them in one tap,
  and back up or restore whole instances.
- **Version & loader installs** — vanilla releases and snapshots, plus
  **Fabric, Forge, NeoForge, Quilt, OptiFine, Babric, BTA** and more,
  installed with a guided, in-app installer.
- **Modpacks & content browser** — browse and install modpacks, mods,
  resource packs, shaders and worlds from **Modrinth** and **CurseForge**,
  with one-tap updates when new versions land.
- **Microsoft account sign-in** — secure XBL/XSTS authentication so you
  launch with a legitimately owned copy of the game.
- **Offline accounts** — create local offline profiles with any username
  and play with **no Microsoft sign-in required** (sign-in is only needed
  for online/premium servers). Like Mojo Launcher's local accounts.
- **Skin manager** — import a local PNG for the active offline profile, or
  add an Ely.by username to download and apply its skin from
  `https://skinsystem.ely.by/skins/<username>.png`. Microsoft accounts keep
  their official skin/cape handling. Ely.by online OAuth login is separate;
  this option manages Ely.by skins and a local profile.
- **Bundled Java runtimes** — Java 8, 17, 21 and 25 included, installed
  on first launch; the right runtime is picked per game version.
- **Renderers & performance** — OpenGL and Vulkan renderer options
  (Mesa, ANGLE, Turnip/Adreno driver plugins and more), LWJGL
  compatibility layers, and performance profiles to balance visuals
  against battery and frame rate.
- **Touch + gamepad controls** — fully customizable on-screen touch
  controls (joystick, buttons, layouts for Java/Bedrock-style play),
  gamepad mapping and remapping, mouse/keyboard support, and a
  hide-cursor option.
- **Run any .jar** — launch trusted Java `.jar` files with the bundled
  runtime, not just Minecraft.
- **Capture & record** — screenshots to your gallery, an in-game menu
  (pause, settings, controls, logs), and screen recording while you play.
- **Skins, accessibility & themes** — browse/apply skins, text-to-speech
  and orientation options, dual-screen support on capable devices, and a
  fresh light-green Material You theme.
- **Offline friendly** — after setup, your instances keep working with no
  connection; logs and diagnostics are saved from inside the app.

## Requirements

- Android 8.0 (API 26) or newer, 64-bit (arm64) device
- At least ~1 GB free storage for the first-time component install
  (Java runtimes, libraries, game files)
- Microsoft sign-in is optional for offline profiles; online Minecraft
  services may require a Microsoft account that owns Java Edition.
- Internet is needed for downloads, updates, and Ely.by skin fetching.

## Install

1. Download the latest `AndroidCraft-*-debug.apk` from the
   [Actions artifacts](.github/workflows/build.yml) (or your release
   channel) and allow installs from your browser/files app.
2. Open AndroidCraft and let the first-launch setup finish — it installs
   the Java runtimes and support components.
3. Add an offline profile (or optionally sign in with Microsoft), pick a
   version, and hit play.

## Credits

AndroidCraft stands on the shoulders of the Android Minecraft-launcher
scene. Special thanks to:

- **[Mojo Launcher](https://github.com/MojoLauncher/MojoLauncher)** —
  credited for Android launcher account/profile UX and the Ely.by skin URL
  behavior adapted from its `AuthType` implementation. MojoLauncher is
  LGPL-3.0; this project includes that license at
  [`third_party/licenses/MojoLauncher-LGPL-3.0.txt`](third_party/licenses/MojoLauncher-LGPL-3.0.txt)
  and an in-app third-party notice. No Mojo OAuth client credentials are
  reused; Ely.by skin fetching is separate from Ely.by OAuth sign-in.
- **[PojavLauncher](https://github.com/PojavLauncherTeam/PojavLauncher)**
  — the PojavLauncher team and contributors, whose work on running Java
  Edition on Android (runtime patching, Caciocavallo/AWT bridging, LWJGL
  layers) made launchers like this possible.
- The upstream open-source projects bundled or referenced by the app —
  including LWJGL, Mesa, ANGLE, Caciocavallo, Modrinth/CurseForge
  metadata APIs, and the many modloader teams (Fabric, Forge, NeoForge,
  Quilt, OptiFine, Babric, BTA). Bundled third-party notices ship inside
  the app under its legal/notices screens.

All trademarks belong to their respective owners. Please support the
official game: [minecraft.net](https://www.minecraft.net).

## Building

Builds run entirely in GitHub Actions (`.github/workflows/build.yml`):
the private app source is checked out in CI with the `CODEACCESS` secret,
the rebrand patches in [`patches/`](patches) and branding in
[`branding/`](branding) are applied, the APK is rebuilt with Apktool and
uploaded as a workflow artifact. Push to `main` or run the workflow
manually. Note the CI APK is debug-signed with an ephemeral key — it is
not a Play Store release signature.
