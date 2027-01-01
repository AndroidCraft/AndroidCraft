<H1 align="center">AndroidCraft</H1>

<img src="./branding/androidcraft_logo_transparent.png" align="left" width="150" height="150" alt="AndroidCraft logo">

![GitHub commit activity](https://img.shields.io/github/commit-activity/m/AndroidCraft/AndroidCraft)
![GitHub Downloads](https://img.shields.io/github/downloads/AndroidCraft/AndroidCraft/total)
![Platform](https://img.shields.io/badge/platform-Android-green)
![Min SDK](https://img.shields.io/badge/minSdk-26-blue)
![Android CI](https://github.com/AndroidCraft/AndroidCraft/actions/workflows/build.yml/badge.svg)
[![Discord](https://img.shields.io/discord/1355213558631366897?color=5865F2&logo=discord&logoColor=white&label=&style=flat)](https://discord.gg/j8GTQv3YvY)
[![CurseForge](https://img.shields.io/badge/curseforge-maxjubayeryt-orange?logo=curseforge)](https://www.curseforge.com/members/maxjubayeryt/projects)
[![Modrinth](https://img.shields.io/badge/modrinth-maxjubayeryt-green?logo=modrinth)](https://modrinth.com/user/maxjubayeryt)

* AndroidCraft is a launcher, based on [PojavLauncher](https://github.com/PojavLauncherTeam/PojavLauncher) runtime work and [MojoLauncher](https://github.com/MojoLauncher/MojoLauncher) account/profile ideas, that allows you to play Minecraft: Java Edition on your Android device!

* It can run almost every version of Minecraft, allowing you to use .jar only installers to install modloaders such as [Forge](https://files.minecraftforge.net/) and [Fabric](http://fabricmc.net/) and mods like [OptiFine](https://optifine.net).

<br clear="left">

## Navigation
- [Introduction](#introduction)
- [Getting AndroidCraft](#getting-androidcraft)
- [Features](#features)
- [Building](#building)
- [Current roadmap](#current-roadmap)
- [License](#license)
- [Contributing](#contributing)
- [Credits & Third party components and their licenses](#credits--third-party-components-and-their-licenses-if-available)

## Introduction
* AndroidCraft is a Minecraft: Java Edition launcher for Android based on [PojavLauncher](https://github.com/PojavLauncherTeam/PojavLauncher) runtime technology, with a MojoLauncher-inspired account/profile manager.
* This launcher can launch Minecraft versions from old betas to current releases and snapshots, each in its own instance.
* Modding via Forge, Fabric, NeoForge, Quilt and OptiFine is supported.

## Getting AndroidCraft

You can get AndroidCraft via:

1. The prebuilt APK from the [releases section](https://github.com/AndroidCraft/AndroidCraft/releases) when available.

2. Early builds from [GitHub Actions](https://github.com/AndroidCraft/AndroidCraft/actions): open the latest successful `Build AndroidCraft` run and download the `AndroidCraft-1.0.0-debug` artifact, then allow installs from your browser/files app.

3. [Building](#building) from source.

## Requirements

- Android 8.0 (API 26) or newer, **arm64-v8a device only** — native libraries,
  LWJGL natives and all bundled Java runtimes are arm64 builds; there are no
  armeabi-v7a, x86 or x86_64 builds (x86_64 emulators need ARM translation
  such as Berberis for the arm64 binaries to run)
- At least ~1 GB free storage for the first-time component install
- Microsoft sign-in is optional for offline profiles

## Features

- **Instances** — separate Minecraft versions, loaders, mods and settings per instance, with backups.
- **Version & loader installs** — vanilla, Fabric, Forge, NeoForge, Quilt, OptiFine, Babric and BTA installs.
- **Content browser** — modpacks, mods, resource packs, shaders and worlds from Modrinth and CurseForge, with mrpack/zip import.
- **Accounts & profiles** — add offline profiles with no Microsoft sign-in, switch between saved profiles, and optionally sign in with Microsoft for online play.
- **Skin manager** — import a skin PNG for an offline profile, or fetch an Ely.by skin by username from `https://skinsystem.ely.by/skins/<username>.png`.
- **Bundled Java runtimes** — Java 8, 17, 21 and 25, installed on first launch.
- **Renderers & performance** — OpenGL/Vulkan renderers (Mesa, ANGLE, Turnip and related plugins), LWJGL layers and performance profiles.
- **Controls** — customizable touch controls, gamepad mapping, mouse/keyboard support, screenshots and recording.
- **Run any .jar** — launch trusted Java `.jar` files with the bundled runtime.

Microsoft sign-in is optional for offline profiles. Online Minecraft services may require a Microsoft account that owns Java Edition.

## Building

Builds run entirely in GitHub Actions (`.github/workflows/build.yml`):

* The private app source is checked out in CI with the `CODEACCESS` secret.
* The rebrand patches in [`patches/`](patches) and branding in [`branding/`](branding) are applied.
* Java 8's Pack200 files are pre-unpacked, the APK is rebuilt with Apktool, zipaligned, debug-signed, and uploaded as a workflow artifact.

Push to `main` or run the workflow manually. The CI debug APK is signed
with an ephemeral key.

**Signed releases:** push a version tag (e.g. `v1.0.0`) or dispatch the
workflow with *create_release* enabled. The signed release job needs these
repository secrets: `RELEASE_KEYSTORE_BASE64` (base64-encoded keystore),
`RELEASE_KEY_ALIAS`, `RELEASE_KEY_PASSWORD`, and
`RELEASE_STORE_PASSWORD`. It zipaligns, signs with `apksigner`, verifies
the certificate, and uploads the signed APK as a workflow artifact
(`AndroidCraft-<tag>-release`). No GitHub Release is created.

## Current roadmap
- [x] Instance system
- [x] Modpack/mod content browser & import
- [x] Offline accounts without Microsoft sign-in
- [x] Account & skin manager (PNG import + Ely.by skin fetching)
- [x] Microsoft sign-in as an optional online account
- [ ] Ely.by OAuth sign-in (needs AndroidCraft's own Ely.by OAuth registration)
- [ ] Modpack management tool
- [ ] MMC-compatible instance import

## Known Issues
- Alpha/beta versions may have input or rendering glitches on some devices.
- Some physical mice may have very slow mouse speed.
- On some GL4ES setups, large texture atlases may be distorted (resulting in stretched/blocky textures in modpacks).
- Probably more, that's why we have a bug tracker ;)

## License
- Derived components keep their upstream licenses listed under Credits. MojoLauncher's LGPL-3.0 text used by this project is included at [`third_party/licenses/MojoLauncher-LGPL-3.0.txt`](third_party/licenses/MojoLauncher-LGPL-3.0.txt).

## Contributing
Contributions are welcome! We appreciate any type of contribution, not only code. For example, you can help the wiki shape up.

Any code change to this repository should be submitted as a pull request. The description should explain what the code does and give steps to execute it.

## Third party components, licenses and sources (when applicable)
- [Mojo Launcher](https://github.com/MojoLauncher/MojoLauncher) (account/profile UX; Ely.by skin URL behavior adapted from its `AuthType` skin configuration — no OAuth credentials reused): [GNU LGPLv3 License](https://github.com/MojoLauncher/MojoLauncher/blob/v3_openjdk/LICENSE) — copy included at [`third_party/licenses/MojoLauncher-LGPL-3.0.txt`](third_party/licenses/MojoLauncher-LGPL-3.0.txt) and in the app under `assets/legal/`.
- [PojavLauncher](https://github.com/PojavLauncherTeam/PojavLauncher): [GNU LGPLv3 License](https://github.com/PojavLauncherTeam/PojavLauncher/blob/v3_openjdk/LICENSE)
- Android Support Libraries: [Apache License 2.0](https://android.googlesource.com/platform/prebuilts/maven_repo/android/+/master/NOTICE.txt).
- [Holy GL4ES](https://github.com/artdeell/gl4es_extra_extra/): [MIT License](https://github.com/ptitSeb/gl4es/blob/master/LICENSE).
- [OpenJDK](https://github.com/PojavLauncherTeam/openjdk-multiarch-jdk8u): [GNU GPLv2 License](https://openjdk.java.net/legal/gplv2+ce.html).
- [GLFW](https://github.com/MojoLauncher/glfw): [zlib license](https://github.com/MojoLauncher/glfw/blob/glfw34/LICENSE.md)
- [SDL](https://github.com/MojoLauncher/MojoSDL): [zlib license](https://github.com/MojoLauncher/MojoSDL/blob/main/LICENSE.txt)
- [LWJGL3](https://github.com/LWJGL/lwjgl3): [BSD-3 License](https://github.com/LWJGL/lwjgl3/blob/master/LICENSE.md).
- [Mesa 3D Graphics Library](https://gitlab.freedesktop.org/mesa/mesa): [MIT License](https://docs.mesa3d.org/license.html).
- [pro-grade](https://github.com/pro-grade/pro-grade) (Java sandboxing security manager): [Apache License 2.0](https://github.com/pro-grade/pro-grade/blob/master/LICENSE.txt).
- [Authlib-Injector](https://github.com/yushijinhun/authlib-injector) (Bundled for authorisation via ely.by-style servers): [AGPL-3.0](https://github.com/yushijinhun/authlib-injector/blob/develop/LICENSE).
- [alsoft](https://github.com/kcat/openal-soft/) (Audio output library): [GNU Library General Public License](https://github.com/kcat/openal-soft/blob/master/COPYING) and [Modified PFFFT](https://github.com/kcat/openal-soft/blob/master/LICENSE-pffft).
- Thanks to [Mineskin](https://mineskin.eu/) for providing Minecraft avatars.

All trademarks belong to their respective owners. Please support the official game: [minecraft.net](https://www.minecraft.net).
