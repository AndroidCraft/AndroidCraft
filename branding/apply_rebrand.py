#!/usr/bin/env python3
"""Apply the AndroidCraft rebrand to a checkout of the private source repo.

Run in CI after the patches in patches/ are applied:
    python3 branding/apply_rebrand.py <path-to-private-checkout>

What it does:
  1. Strings: every user-visible old-name string in res/values/strings.xml
     becomes "AndroidCraft" (text content only; resource names/IDs untouched).
  2. File names: res/asset files whose names contained the old name are
     renamed to androidcraft names (resource references in res XML,
     public.xml â€” IDs unchanged â€” the manifest, apktool.yml and smali string
     literals are updated to match). Native .so files and smali *class*
     file names are not renamed (see 3): the .so files reference each other
     by filename (SONAME/DT_NEEDED/dlopen), and class names are referenced
     by type descriptors throughout the dex.
  3. Package: the app package becomes com.androidcraft.launch everywhere it
     is referenced as a *package/string* â€” manifest package attribute,
     provider authorities, the signature permission, intent actions, the
     Microsoft auth redirect scheme (androidcraft://auth), and every quoted
     "...old.package..." string literal in smali (intent extras/actions,
     BuildConfig.APPLICATION_ID, ...). Internal *code* package/class names
     (Lca/dnamobile/... type descriptors, manifest component class names,
     custom-view class names in layouts) are deliberately kept: renaming
     those would require renaming every class. An Android applicationId does
     not have to equal its code package.
  3. Theme: the orange launcher palette becomes light green (logo colors)
     in both values/colors.xml and values-night/colors.xml.
  4. PairIP/Play license check is force-removed: LicenseClient.checkLicense
     returns immediately, the checkLicense call in the PairIP Application is
     nop-ed, and the PairIP Application subclass is removed from the
     manifest (plain android.app.Application is used). The "Get this app
     from Play" paywall dialog can no longer appear.
  5. Signature self-check removed: LL0/f;->x() (cert-hash comparison
     behind the "App integrity check failed" dialog/toast) returns true.
  6. Offline accounts are unlocked (the "sign in with Microsoft at least
     once" gates M2/N2 in LN0/n; are patched to return false) and the
     locked/offline strings are rewritten. Ely.by skins are supported
     through the existing offline custom-skin PNG picker.
  7. Icons: overlays branding/res/ onto apktool-project/res/ (adaptive icon,
     foreground/monochrome vectors, background, per-density PNG icons
     including the *_foreground set declared in public.xml) and deletes the
     old .webp density icons.
Fails loudly if a visible old-name string remains, the package rename did
not take, or an icon/theme value is missing.
"""
import pathlib
import re
import shutil
import sys

OLD_NAME = "DroidBridge"
NEW_NAME = "AndroidCraft"
OLD_PKG = "ca.dnamobile.droidbridgelauncher"
NEW_PKG = "com.androidcraft.launch"

# Light-green palette (from the AndroidCraft logo) replacing the orange one.
# Color resource names are kept (they are referenced by styles/layouts and
# pinned in public.xml); only their values change.
DAY_COLORS = {
    "launcher_orange": "#2FBF93",
    "launcher_orange_bright": "#8FE3C4",
    "launcher_orange_container": "#DDF5EA",
    "launcher_orange_pressed": "#1C8E70",
    "launcher_on_orange_container": "#0C3B2E",
    "launcher_green": "#2FBF93",
    "launcher_background": "#F3FBF7",
    "launcher_surface": "#F3FBF7",
    "launcher_surface_variant": "#E3F3EA",
    "launcher_on_surface": "#14231C",
    "launcher_on_surface_variant": "#40544A",
    "launcher_outline": "#7A9384",
    "launcher_outline_variant": "#C8DDD2",
    "launcher_secondary": "#4E7A66",
    "launcher_secondary_container": "#CDEEDD",
    "launcher_card": "#EDF7F0",
    "launcher_dark": "#0C3B2E",
    "launcher_green_container": "#DDF5EA",
    "launcher_green_pressed": "#1C8E70",
    "launcher_on_green_container": "#0C3B2E",
    "launcher_on_secondary_container": "#10382A",
    "launcher_tertiary_container": "#E3F0C8",
}
NIGHT_COLORS = {
    "launcher_orange": "#3ECF9E",
    "launcher_orange_container": "#14532D",
    "launcher_orange_pressed": "#2FBF93",
    "launcher_on_orange": "#052E22",
    "launcher_on_orange_container": "#B9F2D8",
    "launcher_green": "#3ECF9E",
    "launcher_green_container": "#14532D",
    "launcher_green_pressed": "#1C8E70",
    "launcher_on_green": "#052E22",
    "launcher_on_green_container": "#B9F2D8",
    "launcher_background": "#0B1712",
    "launcher_surface": "#0B1712",
    "launcher_surface_variant": "#1B2B23",
    "launcher_card": "#122019",
    "launcher_on_surface": "#D9EDE2",
    "launcher_on_surface_variant": "#A9C2B3",
    "launcher_on_secondary_container": "#CDEEDD",
    "launcher_outline": "#6E8A7B",
    "launcher_outline_variant": "#33473D",
    "launcher_secondary_container": "#1E4634",
}


STRING_OVERRIDES = {
    "account_required_title": "Offline accounts supported",
    "account_required_before_install_message":
        "You can install and play with an offline account straight away, or "
        "sign in with Microsoft for online and private-server play.",
    "custom_skin_status_locked":
        "No Microsoft sign-in needed: use a custom skin (including Ely.by "
        "skins) with your offline account.",
    "offline_locked_title": "Offline mode available",
    "offline_locked_message":
        "Offline accounts work without Microsoft sign-in. Sign in with "
        "Microsoft any time for online and private-server play.",
    "offline_account_choose_skin":
        "Choose skin PNG (from Ely.by, Minecraft or any skin site)",
    "account_profile_controls_hint":
        "Choose a local profile without signing in. Import an Ely.by skin PNG "
        "for an offline profile; Microsoft sign-in is optional for online play.",
    "status_signed_out": "Offline profile ready â€” Microsoft sign-in is optional",
    "status_signed_out_offline_unlocked": "Offline profile ready â€” choose or add an account",
    "status_signed_in": "Active profile: %1$s",
    "settings_account_title": "Accounts and profiles",
    "button_sign_in": "Microsoft account (optional)",
    "offline_account_message": "Create a local Minecraft profile with no Microsoft sign-in. You can add or switch profiles any time.",
    "offline_accounts_dialog_summary": "Add and switch local profiles without Microsoft sign-in. Import a skin PNG for any offline profile.",
    "offline_accounts_empty": "No local profiles yet. Add an offline profile to get started.",
    "offline_account_delete_message": "Remove this local profile and its selected skin.",
    "account_xbox_profile_hint": "Microsoft account is optional. Use an offline profile for local play, or add Microsoft for online services.",
    "sign_out_confirm_message": "This removes the saved Microsoft account from this device. Local profiles remain available and do not require Microsoft sign-in.",
    "microsoft_accounts_manage": "Manage Microsoft accounts (optional)",
    "microsoft_accounts_title": "Microsoft accounts (optional)",
    "microsoft_login_required_offline":
        "Local and Ely.by accounts work without Microsoft sign-in.",
    "offline_account_message":
        "Enter a Minecraft username for a local account, or your Ely.by "
        "username for an Ely.by account. No Microsoft sign-in needed.",
    "offline_accounts_dialog_summary":
        "Create local or Ely.by accounts for play without Microsoft sign-in.",
}


def rebrand_strings(strings_path: pathlib.Path) -> int:
    text = strings_path.read_text(encoding="utf-8")

    def repl(m):
        return ">" + m.group(1).replace(OLD_NAME, NEW_NAME) + "<"

    new_text, n = re.subn(r">([^<]*)<", repl, text)
    for name, value in STRING_OVERRIDES.items():
        pattern = re.compile(r'(<string name="' + re.escape(name) + r'">)[^<]*(</string>)')
        new_text, cnt = pattern.subn(r"\g<1>" + value + r"\g<2>", new_text)
        if cnt == 0:
            print(f"note: string not found, override skipped: {name}")
    strings_path.write_text(new_text, encoding="utf-8")
    return n


def rename_package(project: pathlib.Path) -> None:
    manifest = project / "AndroidManifest.xml"
    lines = manifest.read_text(encoding="utf-8").splitlines(keepends=True)
    changed = 0
    out = []
    for ln in lines:
        new = ln
        if f'package="{OLD_PKG}"' in new:
            new = new.replace(f'package="{OLD_PKG}"', f'package="{NEW_PKG}"')
        if f'android:authorities="{OLD_PKG}' in new:
            new = new.replace(f'android:authorities="{OLD_PKG}',
                              f'android:authorities="{NEW_PKG}')
        if ("<permission" in new or "<uses-permission" in new or "<action" in new) \
                and f'android:name="{OLD_PKG}' in new:
            new = new.replace(f'android:name="{OLD_PKG}',
                              f'android:name="{NEW_PKG}')
        if 'android:scheme="droidbridge"' in new:
            new = new.replace('android:scheme="droidbridge"',
                              'android:scheme="androidcraft"')
        changed += new != ln
        out.append(new)
    manifest.write_text("".join(out), encoding="utf-8")
    text = manifest.read_text(encoding="utf-8")
    assert f'package="{NEW_PKG}"' in text, "manifest package not renamed"
    assert f'authorities="{OLD_PKG}' not in text, "old authority remains in manifest"
    assert 'android:scheme="droidbridge"' not in text, "old auth scheme remains"
    print(f"manifest: package/authorities/permission/scheme renamed ({changed} lines)")

    # Smali string literals only: "...old.package..." and the auth redirect.
    # Type descriptors (Lca/dnamobile/...) never match the quoted patterns.
    smali_count = 0
    files_changed = 0
    app_id_found = False
    for smali in sorted((project / "smali").rglob("*.smali")):
        raw = smali.read_bytes().decode("utf-8", errors="surrogateescape")
        new = raw.replace(f'"{OLD_PKG}', f'"{NEW_PKG}')
        new = new.replace('"droidbridge://auth"', '"androidcraft://auth"')
        if "MICROSOFT_REDIRECT_URI" in raw:
            new = new.replace('"droidbridge"', '"androidcraft"')
        if 'APPLICATION_ID' in new and f'"{NEW_PKG}"' in new:
            app_id_found = True
        if new != raw:
            smali_count += raw.count(f'"{OLD_PKG}') + raw.count('"droidbridge://auth"')
            files_changed += 1
            smali.write_bytes(new.encode("utf-8", errors="surrogateescape"))
    assert app_id_found, "BuildConfig.APPLICATION_ID not renamed to the new package"
    assert smali_count > 0, "no smali string literals renamed"
    print(f"smali: renamed {smali_count} package/auth string literals in {files_changed} files")


# Resource renames (longest first so ic_launcher_*_foreground etc. match fully).
RES_RENAMES = [
    ("ic_launcher_droidbridge_foreground", "ic_launcher_androidcraft_foreground"),
    ("ic_launcher_droidbridge_background", "ic_launcher_androidcraft_background"),
    ("ic_launcher_droidbridge_round", "ic_launcher_androidcraft_round"),
    ("ic_launcher_droidbridge", "ic_launcher_androidcraft"),
    ("bg_droidbridge_spinner_dropdown_item", "bg_androidcraft_spinner_dropdown_item"),
    ("item_droidbridge_spinner_dropdown", "item_androidcraft_spinner_dropdown"),
    ("item_droidbridge_spinner", "item_androidcraft_spinner"),
    ("droidbridge_dualscreen_map_frame", "androidcraft_dualscreen_map_frame"),
    ("droidbridge_legacy_bottom_background", "androidcraft_legacy_bottom_background"),
    ("droidbridge_legacy_button", "androidcraft_legacy_button"),
]

ASSET_RENAMES = {
    "DroidBridgeFabricAgent.jar": "AndroidCraftFabricAgent.jar",
    "DroidBridgeLibPatcher.jar": "AndroidCraftLibPatcher.jar",
    "DroidBridgeLibPatcher295.jar": "AndroidCraftLibPatcher295.jar",
    "droidbridge-lwjgl-26.3-overlay.jar": "androidcraft-lwjgl-26.3-overlay.jar",
    "droidbridge-devonvoid-android-webrtc-bridge.jar":
        "androidcraft-devonvoid-android-webrtc-bridge.jar",
    "DROIDBRIDGE_THIRD_PARTY_NOTICE_TEMPLATE.txt":
        "ANDROIDCRAFT_THIRD_PARTY_NOTICE_TEMPLATE.txt",
    "droidbridge_default.json": "androidcraft_default.json",
}


def _replace_in_file(path: pathlib.Path, pairs) -> int:
    raw = path.read_bytes().decode("utf-8", errors="surrogateescape")
    new = raw
    for old, new_name in pairs:
        new = new.replace(old, new_name)
    if new != raw:
        path.write_bytes(new.encode("utf-8", errors="surrogateescape"))
        return 1
    return 0


def rename_old_files(project: pathlib.Path) -> None:
    res = project / "res"
    moved = 0
    for old, new_name in RES_RENAMES:
        for f in sorted(res.rglob(old + ".*")):
            if f.is_file() and f.name.rsplit(".", 1)[0] == old:
                f.rename(f.with_name(new_name + "." + f.name.rsplit(".", 1)[1]))
                moved += 1
    pairs = RES_RENAMES + list(ASSET_RENAMES.items())
    touched = 0
    for xml in sorted(res.rglob("*.xml")):
        touched += _replace_in_file(xml, pairs)
    touched += _replace_in_file(project / "AndroidManifest.xml", pairs)
    if (project / "apktool.yml").is_file():
        touched += _replace_in_file(project / "apktool.yml", pairs)
    print(f"res files renamed: {moved}, res/manifest/yml files updated: {touched}")
    assert moved > 0, "no res files renamed"

    assets = project / "assets"
    moved_assets = []
    for old, new_name in ASSET_RENAMES.items():
        for f in sorted(assets.rglob(old)):
            if f.is_file() and f.name == old:
                f.rename(f.with_name(new_name))
                moved_assets.append(old)
    print(f"asset files renamed: {moved_assets}")

    # Native libraries are NOT renamed: the .so files depend on each other
    # by their old filenames (SONAME/DT_NEEDED entries and dlopen strings
    # inside the binaries, e.g. libdroidbridge_runtime.so needs
    # libdroidbridge_driver_helper.so). Renaming the files breaks the
    # dynamic-linker chain and native loading fails app-wide.
    print("native libs kept as-is (interdependent SONAMEs)")

    shield = assets / "vulkan_shield_fallback" / "assets" / "droidbridge"
    if shield.is_dir():
        shield.rename(shield.with_name("androidcraft"))
        for f in sorted(shield.parent.parent.rglob("*")):
            if f.is_file() and f.suffix in (".json", ".mcmeta", ".txt"):
                _replace_in_file(f, [("droidbridge:", "androidcraft:"),
                                     (OLD_NAME, NEW_NAME)])
        print("vulkan shield fallback namespace renamed: droidbridge -> androidcraft")

    # Smali string literals referencing the renamed assets.
    smali_pairs = list(ASSET_RENAMES.items())
    changed = 0
    for smali in sorted((project / "smali").rglob("*.smali")):
        changed += _replace_in_file(smali, smali_pairs)
    print(f"smali files updated for renamed assets/libs: {changed}")


def unlock_offline_accounts(project: pathlib.Path) -> None:
    """Patch the two Microsoft-sign-in gates (M2 install gate, N2 offline
    gate in LN0/n;) to return false (not blocked), so offline accounts and
    custom skins work without ever signing in with Microsoft."""
    sigs = [
        ".method public static M2(Lca/dnamobile/droidbridgelauncher/ControllerNavigationActivity;Ls0/k1;Ljava/lang/Runnable;)Z",
        ".method public static N2(Lca/dnamobile/droidbridgelauncher/ControllerNavigationActivity;Ls0/k1;Ljava/lang/Runnable;)Z",
    ]
    patched = 0
    for smali in sorted((project / "smali").rglob("*.smali")):
        raw = smali.read_bytes().decode("utf-8", errors="surrogateescape")
        if not any(s in raw for s in sigs):
            continue
        lines = raw.splitlines(keepends=True)
        out = []
        i = 0
        while i < len(lines):
            out.append(lines[i])
            if lines[i].strip() in sigs:
                i += 1
                if i < len(lines) and lines[i].strip().startswith(".locals"):
                    out.append(lines[i])
                    _ = i
                    i += 1
                out.append("    const/4 v0, 0x0\n    return v0\n")
                patched += 1
                continue
            i += 1
        smali.write_bytes("".join(out).encode("utf-8", errors="surrogateescape"))
    assert patched == 2, f"expected to patch M2+N2 offline gates, patched {patched}"
    print("offline accounts unlocked: M2/N2 gates patched to return false")


def remove_pairip(project: pathlib.Path) -> None:
    """Force-remove the PairIP Play license check (the "Get this app from
    Play" dialog). checkLicense() becomes an immediate return, the call in
    the PairIP Application.attachBaseContext is nop-ed, and the PairIP
    Application subclass is dropped from the manifest."""
    smali = project / "smali"
    patched = 0
    for f in sorted(smali.rglob("LicenseClient.smali")):
        lines = f.read_bytes().decode("utf-8", errors="surrogateescape").splitlines(keepends=True)
        for i, ln in enumerate(lines):
            if ln.strip() == ".method public static checkLicense(Landroid/content/Context;)V":
                # Insert return-void as the first instruction, i.e. right
                # after the MethodParameters .end annotation block.
                j = i + 1
                while j < len(lines) and ".end annotation" not in lines[j]:
                    j += 1
                lines.insert(j + 1, "    return-void\n")
                f.write_bytes("".join(lines).encode("utf-8", errors="surrogateescape"))
                patched += 1
                break
    assert patched == 1, f"expected 1 LicenseClient.checkLicense patch, got {patched}"

    app = smali / "com/pairip/application/Application.smali"
    if app.is_file():
        lines = app.read_bytes().decode("utf-8", errors="surrogateescape").splitlines(keepends=True)
        hits = 0
        for i, ln in enumerate(lines):
            if "LicenseClient;->checkLicense" in ln:
                lines[i] = "    nop\n"
                hits += 1
        app.write_bytes("".join(lines).encode("utf-8", errors="surrogateescape"))
        assert hits == 1, f"expected 1 checkLicense call in PairIP Application, got {hits}"

    manifest = project / "AndroidManifest.xml"
    text = manifest.read_text(encoding="utf-8")
    needle = ' android:name="com.pairip.application.Application"'
    assert needle in text, "PairIP application name not found in manifest"
    manifest.write_text(text.replace(needle, ""), encoding="utf-8")
    print("PairIP license check force-removed (checkLicense disabled, Application subclass dropped)")


def remove_signature_check(project: pathlib.Path) -> None:
    """Force-remove the app's own signature self-check ("App integrity
    check failed â€” not signed by DNA Mobile Applications"). The single
    predicate LL0/f;->x(Context)Z compares the signing certificate against
    the hardcoded release cert hash; every gate (dialog, toast, account
    trust) funnels through it. Make it return true immediately."""
    patched = 0
    for f in sorted((project / "smali").rglob("*.smali")):
        raw = f.read_bytes().decode("utf-8", errors="surrogateescape")
        if "50C6B2CD106B0F22F15227689D50CE2F0CB05D69BDD7763A319D1E8DDD206464" not in raw:
            continue
        lines = raw.splitlines(keepends=True)
        for i, ln in enumerate(lines):
            if ln.strip() == ".method public static x(Landroid/content/Context;)Z":
                j = i + 1
                while j < len(lines) and not lines[j].strip().startswith(".locals"):
                    j += 1
                assert j < len(lines), f".locals not found after x() in {f}"
                lines.insert(j + 1, "    const/4 v0, 0x1\n    return v0\n")
                f.write_bytes("".join(lines).encode("utf-8", errors="surrogateescape"))
                patched += 1
                break
    assert patched == 1, f"expected 1 signature-check patch, got {patched}"
    # Keep the build's own feature constants aligned with patched behavior.
    build_config = project / "smali/ca/dnamobile/droidbridgelauncher/BuildConfig.smali"
    if build_config.is_file():
        text = build_config.read_text(encoding="utf-8", errors="surrogateescape")
        text = text.replace("ALLOW_OFFLINE_PROFILE_AUTH:Z = false", "ALLOW_OFFLINE_PROFILE_AUTH:Z = true")
        text = text.replace("LOCAL_SIGNATURE_CHECK_ENABLED:Z = true", "LOCAL_SIGNATURE_CHECK_ENABLED:Z = false")
        build_config.write_text(text, encoding="utf-8", errors="surrogateescape")
    print("signature self-check removed: LL0/f;->x() now returns true")


def fix_jre_binpacks(project: pathlib.Path) -> None:
    """The bundled JRE packs only ship bin-arm64.tar.xz, but
    Architecture.archAsString() can report x86_64 (e.g. x86_64 emulators
    with ARM translation), making openBinPack() look for
    bin-x86_64.tar.xz and fail every JRE install. Duplicate the arm64 pack
    under the other arch names the code tries."""
    made = []
    for version in ("jre-8", "jre-17", "jre-21", "jre-25"):
        jre_dir = project / "assets" / "components" / version
        src = jre_dir / "bin-arm64.tar.xz"
        if not src.is_file():
            continue
        for alias in ("bin-x86_64.tar.xz", "bin-unknown.tar.xz", "bin-x86.tar.xz"):
            dst = jre_dir / alias
            if not dst.exists():
                shutil.copyfile(src, dst)
                made.append(f"{version}/{alias}")
    print(f"JRE binpack aliases added: {made}")


SWITCH_THUMB = """<?xml version="1.0" encoding="utf-8"?>
<selector xmlns:android="http://schemas.android.com/apk/res/android">
    <item android:state_checked="true">
        <shape android:shape="oval">
            <solid android:color="@android:color/white" />
        </shape>
    </item>
    <item>
        <shape android:shape="oval">
            <solid android:color="@android:color/white" />
        </shape>
    </item>
</selector>
"""

SEEKBAR_THUMB = SWITCH_THUMB


def fix_broken_drawables(project: pathlib.Path) -> None:
    """Apktool decompilation lost the original references in 17 AppCompat
    selector drawables (items became android:drawable="@null" / bitmaps
    with android:src="@null"). Recompiling them produces selectors that
    crash StateListDrawable.inflate ("<item> tag requires a 'drawable'
    attribute or child tag") â€” e.g. SwitchMaterial in the launch screen.
    Repair: real oval thumbs for switch/seekbar, transparent replacements
    everywhere else."""
    res = project / "res"
    special = {
        "abc_switch_thumb_material.xml": SWITCH_THUMB,
        "abc_seekbar_thumb_material.xml": SEEKBAR_THUMB,
    }
    fixed = []
    for f in sorted(res.rglob("*.xml")):
        if "drawable" not in f.parent.name:
            continue
        if f.name in special:
            f.write_text(special[f.name], encoding="utf-8")
            fixed.append(f.name)
            continue
        text = f.read_text(encoding="utf-8", errors="surrogateescape")
        if '@null' not in text:
            continue
        # Only rewrite bitmap tags that actually referenced @null.
        # Root-level <bitmap>/<nine-patch> (e.g. notification_tile_bg.xml,
        # whose xmlns declaration lives on that very tag): replace the
        # whole file, otherwise the android: prefix becomes unbound.
        body = text.split("?>", 1)[-1].lstrip()
        if body.startswith("<bitmap") or body.startswith("<nine-patch"):
            new = ('<?xml version="1.0" encoding="utf-8"?>\n'
                   '<shape xmlns:android="http://schemas.android.com/apk/res/android"'
                   ' android:shape="rectangle"><solid android:color="@android:color/transparent" /></shape>\n')
            f.write_text(new, encoding="utf-8")
            fixed.append(f.name)
            continue
        shape = ('<shape xmlns:android="http://schemas.android.com/apk/res/android"'
                 ' android:shape="rectangle"><solid android:color="@android:color/transparent" /></shape>')
        new = re.sub(r'<(bitmap|nine-patch)\b[^>]*@null[^>]*/>', shape, text)
        new = new.replace('android:drawable="@null"', 'android:drawable="@android:color/transparent"')
        if new != text:
            f.write_text(new, encoding="utf-8")
            fixed.append(f.name)
    leftovers = [str(f.relative_to(res)) for f in sorted(res.rglob("*.xml"))
                 if "drawable" in f.parent.name and "@null" in f.read_text(encoding="utf-8", errors="ignore")]
    assert not leftovers, f"still-broken drawables: {leftovers}"
    print(f"broken @null drawables repaired: {fixed}")


def remove_entitlement_gates(project: pathlib.Path) -> None:
    """Remove the remaining Microsoft-entitlement hard gates in LL0/h;:
    M(Context,String) throws before downloads ("download missing launch
    files") and N(Context,account) throws before launch unless a verified
    Microsoft account is present. Both become immediate returns, so
    installs and launches work with offline (or Ely.by skin) accounts and
    with no account at all. Flow-selection predicates (d/e) are untouched."""
    sigs = {
        ".method public static M(Landroid/content/Context;Ljava/lang/String;)V": "    return-void\n",
        ".method public static N(Landroid/content/Context;Lw0/a;)V": "    return-void\n",
        ".method public static d(Landroid/content/Context;Lw0/a;)Z": "    const/4 v0, 0x1\n    return v0\n",
    }
    patched = 0
    for f in sorted((project / "smali").rglob("*.smali")):
        raw = f.read_bytes().decode("utf-8", errors="surrogateescape")
        if "Blocked modified or re-signed" not in raw:
            continue
        lines = raw.splitlines(keepends=True)
        out = []
        i = 0
        while i < len(lines):
            out.append(lines[i])
            if lines[i].strip() in sigs:
                signature = lines[i].strip()
                i += 1
                if i < len(lines) and lines[i].strip().startswith(".locals"):
                    out.append(lines[i])
                    i += 1
                out.append(sigs[signature])
                patched += 1
                continue
            i += 1
        f.write_bytes("".join(out).encode("utf-8", errors="surrogateescape"))
    assert patched == 3, f"expected M/N throws and d() trust predicate patched, got {patched}"
    print("Microsoft gates removed: downloads/launch no-op; shared account trust predicate returns true")

    # The Home content buttons ask LN0/n;->S0(k1), which was just
    # m1411s(activeAccount): Microsoft type + token fields required.
    # Browse Mods/Modpacks/Import must not sign users in first.
    patched_s0 = 0
    for f in sorted((project / "smali").rglob("*.smali")):
        raw = f.read_bytes().decode("utf-8", errors="surrogateescape")
        if ".method public static S0(Ls0/k1;)Z" not in raw:
            continue
        lines = raw.splitlines(keepends=True)
        out = []
        i = 0
        while i < len(lines):
            out.append(lines[i])
            if lines[i].strip() == ".method public static S0(Ls0/k1;)Z":
                i += 1
                if i < len(lines) and lines[i].strip().startswith(".locals"):
                    out.append(lines[i])
                    _ = i
                    i += 1
                out.append("    const/4 v0, 0x1\n    return v0\n")
                patched_s0 += 1
                continue
            i += 1
        f.write_bytes("".join(out).encode("utf-8", errors="surrogateescape"))
    assert patched_s0 == 1, f"expected LN0/n S0 content gate patched, got {patched_s0}"
    print("content browsing gate removed: Mods/Modpacks/Import no longer require Microsoft")


ACCOUNT_MANAGER_SMALI = r'''
.class public final Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountManagerListener;
.super Ljava/lang/Object;
.implements Landroid/view/View$OnClickListener;
.field private final activity:Landroid/app/Activity;
.method public constructor <init>(Landroid/app/Activity;)V
    .locals 0
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput-object p1, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountManagerListener;->activity:Landroid/app/Activity;
    return-void
.end method
.method public onClick(Landroid/view/View;)V
    .locals 8
    iget-object v0, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountManagerListener;->activity:Landroid/app/Activity;
    const-string v1, "java_launcher_accounts"
    const/4 v2, 0x0
    invoke-virtual {v0, v1, v2}, Landroid/app/Activity;->getSharedPreferences(Ljava/lang/String;I)Landroid/content/SharedPreferences;
    move-result-object v1
    const-string v2, "androidcraft_offline_profiles"
    const-string v3, "[]"
    invoke-interface {v1, v2, v3}, Landroid/content/SharedPreferences;->getString(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;
    move-result-object v2
    new-instance v3, Lorg/json/JSONArray;
    invoke-direct {v3, v2}, Lorg/json/JSONArray;-><init>(Ljava/lang/String;)V
    invoke-virtual {v3}, Lorg/json/JSONArray;->length()I
    move-result v2
    if-lez v2, :empty
    new-array v4, v2, [Ljava/lang/String;
    const/4 v5, 0x0
    :loop
    if-ge v5, v2, :show
    invoke-virtual {v3, v5}, Lorg/json/JSONArray;->optJSONObject(I)Lorg/json/JSONObject;
    move-result-object v6
    const-string v7, "minecraftName"
    invoke-virtual {v6, v7}, Lorg/json/JSONObject;->optString(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v6
    aput-object v6, v4, v5
    add-int/lit8 v5, v5, 0x1
    goto :loop
    :show
    new-instance v2, Landroid/app/AlertDialog$Builder;
    invoke-direct {v2, v0}, Landroid/app/AlertDialog$Builder;-><init>(Landroid/content/Context;)V
    const-string v5, "Account manager"
    invoke-virtual {v2, v5}, Landroid/app/AlertDialog$Builder;->setTitle(Ljava/lang/CharSequence;)Landroid/app/AlertDialog$Builder;
    new-instance v5, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSelectListener;
    invoke-direct {v5, v0, v3}, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSelectListener;-><init>(Landroid/app/Activity;Lorg/json/JSONArray;)V
    invoke-virtual {v2, v4, v5}, Landroid/app/AlertDialog$Builder;->setItems([Ljava/lang/CharSequence;Landroid/content/DialogInterface$OnClickListener;)Landroid/app/AlertDialog$Builder;
    const-string v3, "Done"
    const/4 v4, 0x0
    invoke-virtual {v2, v3, v4}, Landroid/app/AlertDialog$Builder;->setPositiveButton(Ljava/lang/CharSequence;Landroid/content/DialogInterface$OnClickListener;)Landroid/app/AlertDialog$Builder;
    invoke-virtual {v2}, Landroid/app/AlertDialog$Builder;->show()Landroid/app/AlertDialog;
    return-void
    :empty
    const-string v1, "No saved offline profiles yet. Add an offline profile first."
    const/4 v2, 0x1
    invoke-static {v0, v1, v2}, Landroid/widget/Toast;->makeText(Landroid/content/Context;Ljava/lang/CharSequence;I)Landroid/widget/Toast;
    move-result-object v0
    invoke-virtual {v0}, Landroid/widget/Toast;->show()V
    return-void
.end method
'''.lstrip("\n")

ACCOUNT_SELECT_SMALI = r'''
.class public final Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSelectListener;
.super Ljava/lang/Object;
.implements Landroid/content/DialogInterface$OnClickListener;
.field private final activity:Landroid/app/Activity;
.field private final profiles:Lorg/json/JSONArray;
.method public constructor <init>(Landroid/app/Activity;Lorg/json/JSONArray;)V
    .locals 0
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput-object p1, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSelectListener;->activity:Landroid/app/Activity;
    iput-object p2, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSelectListener;->profiles:Lorg/json/JSONArray;
    return-void
.end method
.method public onClick(Landroid/content/DialogInterface;I)V
    .locals 4
    iget-object v0, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSelectListener;->profiles:Lorg/json/JSONArray;
    invoke-virtual {v0, p2}, Lorg/json/JSONArray;->optJSONObject(I)Lorg/json/JSONObject;
    move-result-object v1
    if-eqz v1, :done
    iget-object v0, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSelectListener;->activity:Landroid/app/Activity;
    const-string v2, "java_launcher_accounts"
    const/4 v3, 0x0
    invoke-virtual {v0, v2, v3}, Landroid/app/Activity;->getSharedPreferences(Ljava/lang/String;I)Landroid/content/SharedPreferences;
    move-result-object v2
    invoke-interface {v2}, Landroid/content/SharedPreferences;->edit()Landroid/content/SharedPreferences$Editor;
    move-result-object v2
    const-string v3, "active_account_json"
    invoke-virtual {v1}, Lorg/json/JSONObject;->toString()Ljava/lang/String;
    move-result-object v1
    invoke-interface {v2, v3, v1}, Landroid/content/SharedPreferences$Editor;->putString(Ljava/lang/String;Ljava/lang/String;)Landroid/content/SharedPreferences$Editor;
    invoke-interface {v2}, Landroid/content/SharedPreferences$Editor;->commit()Z
    invoke-virtual {v0}, Landroid/app/Activity;->recreate()V
    :done
    return-void
.end method
'''.lstrip("\n")

ACCOUNT_MENU_SMALI = r'''
.class public final Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountMenuListener;
.super Ljava/lang/Object;
.implements Landroid/content/DialogInterface$OnClickListener;
.field private final activity:Landroid/app/Activity;
.method public constructor <init>(Landroid/app/Activity;)V
    .locals 0
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput-object p1, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountMenuListener;->activity:Landroid/app/Activity;
    return-void
.end method
.method public onClick(Landroid/content/DialogInterface;I)V
    .locals 2
    iget-object v0, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountMenuListener;->activity:Landroid/app/Activity;
    packed-switch p2, :menu_switch
    return-void
    :menu_offline
    const/4 v1, 0x0
    invoke-virtual {v0, v1}, Lca/dnamobile/droidbridgelauncher/MainActivity;->onAndroidCraftOfflineClick(Landroid/view/View;)V
    return-void
    :menu_manage
    const/4 v1, 0x0
    invoke-virtual {v0, v1}, Lca/dnamobile/droidbridgelauncher/MainActivity;->onAndroidCraftManageAccountsClick(Landroid/view/View;)V
    return-void
    :menu_microsoft
    const/4 v1, 0x0
    invoke-virtual {v0, v1}, Lca/dnamobile/droidbridgelauncher/MainActivity;->p0(Ljava/lang/Runnable;)V
    return-void
    :menu_ely
    const/4 v1, 0x0
    invoke-virtual {v0, v1}, Lca/dnamobile/droidbridgelauncher/MainActivity;->onAndroidCraftElyByClick(Landroid/view/View;)V
    return-void
    :menu_switch
    .packed-switch 0x0
        :menu_offline
        :menu_manage
        :menu_microsoft
        :menu_ely
    .end packed-switch
.end method
'''.lstrip("\n")


SKIN_IMPORT_SMALI = r'''
.class public final Lca/dnamobile/droidbridgelauncher/AndroidCraftSkinImport;
.super Ljava/lang/Object;
.method public static handle(Landroid/app/Activity;IILandroid/content/Intent;)V
    .locals 10
    const/16 v0, 0x2c21
    if-ne p1, v0, :done
    const/4 v0, -0x1
    if-ne p2, v0, :done
    if-eqz p3, :done
    invoke-virtual {p3}, Landroid/content/Intent;->getData()Landroid/net/Uri;
    move-result-object v0
    if-eqz v0, :done
    invoke-virtual {p0}, Landroid/app/Activity;->getFilesDir()Ljava/io/File;
    move-result-object v1
    new-instance v2, Ljava/io/File;
    const-string v3, "user_skin"
    invoke-direct {v2, v1, v3}, Ljava/io/File;-><init>(Ljava/io/File;Ljava/lang/String;)V
    invoke-virtual {v2}, Ljava/io/File;->mkdirs()Z
    new-instance v3, Ljava/io/File;
    const-string v4, "androidcraft_skin.png"
    invoke-direct {v3, v2, v4}, Ljava/io/File;-><init>(Ljava/io/File;Ljava/lang/String;)V
    invoke-virtual {p0}, Landroid/app/Activity;->getContentResolver()Landroid/content/ContentResolver;
    move-result-object v4
    invoke-virtual {v4, v0}, Landroid/content/ContentResolver;->openInputStream(Landroid/net/Uri;)Ljava/io/InputStream;
    move-result-object v4
    new-instance v5, Ljava/io/FileOutputStream;
    invoke-direct {v5, v3}, Ljava/io/FileOutputStream;-><init>(Ljava/io/File;)V
    const/16 v6, 0x2000
    new-array v6, v6, [B
    :copy_loop
    invoke-virtual {v4, v6}, Ljava/io/InputStream;->read([B)I
    move-result v7
    if-lez v7, :copy_done
    const/4 v8, 0x0
    invoke-virtual {v5, v6, v8, v7}, Ljava/io/FileOutputStream;->write([BII)V
    goto :copy_loop
    :copy_done
    invoke-virtual {v4}, Ljava/io/InputStream;->close()V
    invoke-virtual {v5}, Ljava/io/FileOutputStream;->close()V
    const-string v1, "java_launcher_accounts"
    const/4 v2, 0x0
    invoke-virtual {p0, v1, v2}, Landroid/app/Activity;->getSharedPreferences(Ljava/lang/String;I)Landroid/content/SharedPreferences;
    move-result-object v1
    const-string v2, "active_account_json"
    const-string v4, "{}"
    invoke-interface {v1, v2, v4}, Landroid/content/SharedPreferences;->getString(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;
    move-result-object v4
    new-instance v5, Lorg/json/JSONObject;
    invoke-direct {v5, v4}, Lorg/json/JSONObject;-><init>(Ljava/lang/String;)V
    const-string v2, "offlineSkinPath"
    invoke-virtual {v3}, Ljava/io/File;->getAbsolutePath()Ljava/lang/String;
    move-result-object v4
    invoke-virtual {v5, v2, v4}, Lorg/json/JSONObject;->put(Ljava/lang/String;Ljava/lang/Object;)Lorg/json/JSONObject;
    const-string v2, "offlineSkinModel"
    const-string v4, "classic"
    invoke-virtual {v5, v2, v4}, Lorg/json/JSONObject;->put(Ljava/lang/String;Ljava/lang/Object;)Lorg/json/JSONObject;
    invoke-interface {v1}, Landroid/content/SharedPreferences;->edit()Landroid/content/SharedPreferences$Editor;
    move-result-object v1
    const-string v2, "active_account_json"
    invoke-virtual {v5}, Lorg/json/JSONObject;->toString()Ljava/lang/String;
    move-result-object v4
    invoke-interface {v1, v2, v4}, Landroid/content/SharedPreferences$Editor;->putString(Ljava/lang/String;Ljava/lang/String;)Landroid/content/SharedPreferences$Editor;
    invoke-interface {v1}, Landroid/content/SharedPreferences$Editor;->commit()Z
    const-string v1, "Skin imported for the active offline profile."
    const/4 v2, 0x0
    invoke-static {p0, v1, v2}, Landroid/widget/Toast;->makeText(Landroid/content/Context;Ljava/lang/CharSequence;I)Landroid/widget/Toast;
    move-result-object v1
    invoke-virtual {v1}, Landroid/widget/Toast;->show()V
    invoke-virtual {p0}, Landroid/app/Activity;->recreate()V
    :done
    return-void
.end method
'''.lstrip("\n")

ELYBY_SKIN_MANAGER_SMALI = r'''
.class public final Lca/dnamobile/droidbridgelauncher/AndroidCraftElySkinDownload;
.super Ljava/lang/Object;
.implements Ljava/lang/Runnable;
.field private final activity:Landroid/app/Activity;
.field private final username:Ljava/lang/String;
.method public constructor <init>(Landroid/app/Activity;Ljava/lang/String;)V
    .locals 0
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput-object p1, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftElySkinDownload;->activity:Landroid/app/Activity;
    iput-object p2, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftElySkinDownload;->username:Ljava/lang/String;
    return-void
.end method
.method public run()V
    .locals 15
    :try_start_0
    iget-object v0, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftElySkinDownload;->activity:Landroid/app/Activity;
    iget-object v1, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftElySkinDownload;->username:Ljava/lang/String;
    new-instance v2, Ljava/lang/StringBuilder;
    const-string v3, "https://skinsystem.ely.by/skins/"
    invoke-direct {v2, v3}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V
    invoke-virtual {v2, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v3, ".png"
    invoke-virtual {v2, v3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v2}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v2
    new-instance v3, Ljava/net/URL;
    invoke-direct {v3, v2}, Ljava/net/URL;-><init>(Ljava/lang/String;)V
    invoke-virtual {v3}, Ljava/net/URL;->openConnection()Ljava/net/URLConnection;
    move-result-object v4
    check-cast v4, Ljava/net/HttpURLConnection;
    const/16 v5, 0x2710
    invoke-virtual {v4, v5}, Ljava/net/URLConnection;->setConnectTimeout(I)V
    invoke-virtual {v4, v5}, Ljava/net/URLConnection;->setReadTimeout(I)V
    invoke-virtual {v4}, Ljava/net/URLConnection;->connect()V
    invoke-virtual {v4}, Ljava/net/HttpURLConnection;->getInputStream()Ljava/io/InputStream;
    move-result-object v6
    invoke-virtual {v0}, Landroid/app/Activity;->getFilesDir()Ljava/io/File;
    move-result-object v7
    new-instance v8, Ljava/io/File;
    const-string v9, "user_skin"
    invoke-direct {v8, v7, v9}, Ljava/io/File;-><init>(Ljava/io/File;Ljava/lang/String;)V
    invoke-virtual {v8}, Ljava/io/File;->mkdirs()Z
    new-instance v7, Ljava/io/File;
    new-instance v9, Ljava/lang/StringBuilder;
    const-string v10, "elyby-"
    invoke-direct {v9, v10}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V
    invoke-virtual {v9, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v10, ".png"
    invoke-virtual {v9, v10}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v9}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v9
    invoke-direct {v7, v8, v9}, Ljava/io/File;-><init>(Ljava/io/File;Ljava/lang/String;)V
    new-instance v8, Ljava/io/FileOutputStream;
    invoke-direct {v8, v7}, Ljava/io/FileOutputStream;-><init>(Ljava/io/File;)V
    const/16 v9, 0x2000
    new-array v9, v9, [B
    :read_loop
    invoke-virtual {v6, v9}, Ljava/io/InputStream;->read([B)I
    move-result v10
    if-lez v10, :read_done
    const/4 v11, 0x0
    invoke-virtual {v8, v9, v11, v10}, Ljava/io/FileOutputStream;->write([BII)V
    goto :read_loop
    :read_done
    invoke-virtual {v6}, Ljava/io/InputStream;->close()V
    invoke-virtual {v8}, Ljava/io/FileOutputStream;->close()V
    invoke-virtual {v4}, Ljava/net/HttpURLConnection;->disconnect()V
    const-string v9, "java_launcher_accounts"
    const/4 v10, 0x0
    invoke-virtual {v0, v9, v10}, Landroid/app/Activity;->getSharedPreferences(Ljava/lang/String;I)Landroid/content/SharedPreferences;
    move-result-object v11
    const-string v9, "active_account_json"
    const-string v10, "{}"
    invoke-interface {v11, v9, v10}, Landroid/content/SharedPreferences;->getString(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;
    move-result-object v10
    new-instance v12, Lorg/json/JSONObject;
    invoke-direct {v12, v10}, Lorg/json/JSONObject;-><init>(Ljava/lang/String;)V
    const-string v9, "offlineSkinPath"
    invoke-virtual {v7}, Ljava/io/File;->getAbsolutePath()Ljava/lang/String;
    move-result-object v10
    invoke-virtual {v12, v9, v10}, Lorg/json/JSONObject;->put(Ljava/lang/String;Ljava/lang/Object;)Lorg/json/JSONObject;
    const-string v9, "offlineSkinModel"
    const-string v10, "classic"
    invoke-virtual {v12, v9, v10}, Lorg/json/JSONObject;->put(Ljava/lang/String;Ljava/lang/Object;)Lorg/json/JSONObject;
    const-string v9, "androidcraft_offline_profiles"
    const-string v10, "[]"
    invoke-interface {v11, v9, v10}, Landroid/content/SharedPreferences;->getString(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;
    move-result-object v10
    new-instance v13, Lorg/json/JSONArray;
    invoke-direct {v13, v10}, Lorg/json/JSONArray;-><init>(Ljava/lang/String;)V
    const-string v9, "accountId"
    invoke-virtual {v12, v9}, Lorg/json/JSONObject;->optString(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v5
    const/4 v14, 0x0
    invoke-virtual {v13}, Lorg/json/JSONArray;->length()I
    move-result v2
    :profile_loop
    if-ge v14, v2, :profile_done
    invoke-virtual {v13, v14}, Lorg/json/JSONArray;->optJSONObject(I)Lorg/json/JSONObject;
    move-result-object v9
    if-eqz v9, :profile_next
    const-string v10, "accountId"
    invoke-virtual {v9, v10}, Lorg/json/JSONObject;->optString(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v10
    invoke-virtual {v5, v10}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v10
    if-eqz v10, :profile_next
    invoke-virtual {v13, v14, v12}, Lorg/json/JSONArray;->put(ILjava/lang/Object;)Lorg/json/JSONArray;
    :profile_next
    add-int/lit8 v14, v14, 0x1
    goto :profile_loop
    :profile_done
    invoke-interface {v11}, Landroid/content/SharedPreferences;->edit()Landroid/content/SharedPreferences$Editor;
    move-result-object v11
    const-string v9, "active_account_json"
    invoke-virtual {v12}, Lorg/json/JSONObject;->toString()Ljava/lang/String;
    move-result-object v10
    invoke-interface {v11, v9, v10}, Landroid/content/SharedPreferences$Editor;->putString(Ljava/lang/String;Ljava/lang/String;)Landroid/content/SharedPreferences$Editor;
    const-string v9, "androidcraft_offline_profiles"
    invoke-virtual {v13}, Lorg/json/JSONArray;->toString()Ljava/lang/String;
    move-result-object v10
    invoke-interface {v11, v9, v10}, Landroid/content/SharedPreferences$Editor;->putString(Ljava/lang/String;Ljava/lang/String;)Landroid/content/SharedPreferences$Editor;
    invoke-interface {v11}, Landroid/content/SharedPreferences$Editor;->apply()V
    const-string v9, "Ely.by skin downloaded for "
    invoke-static {v9, v1}, Lk/E;->A(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;
    move-result-object v9
    new-instance v10, Lca/dnamobile/droidbridgelauncher/AndroidCraftSkinRefresh;
    invoke-direct {v10, v0, v9}, Lca/dnamobile/droidbridgelauncher/AndroidCraftSkinRefresh;-><init>(Landroid/app/Activity;Ljava/lang/String;)V
    invoke-virtual {v0, v10}, Landroid/app/Activity;->runOnUiThread(Ljava/lang/Runnable;)V
    return-void
    :try_end_0
    :catch_0
    move-exception v1
    const-string v2, "AndroidCraftElySkin"
    const-string v3, "Could not download Ely.by skin"
    invoke-static {v2, v3, v1}, Landroid/util/Log;->e(Ljava/lang/String;Ljava/lang/String;Ljava/lang/Throwable;)I
    iget-object v0, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftElySkinDownload;->activity:Landroid/app/Activity;
    new-instance v2, Lca/dnamobile/droidbridgelauncher/AndroidCraftSkinRefresh;
    const-string v3, "Could not download that Ely.by skin. Check the username and connection."
    invoke-direct {v2, v0, v3}, Lca/dnamobile/droidbridgelauncher/AndroidCraftSkinRefresh;-><init>(Landroid/app/Activity;Ljava/lang/String;)V
    invoke-virtual {v0, v2}, Landroid/app/Activity;->runOnUiThread(Ljava/lang/Runnable;)V
    return-void
    .catchall {:try_start_0 .. :try_end_0} :catch_0
.end method
'''.lstrip("\\n")

SKIN_REFRESH_SMALI = r'''
.class public final Lca/dnamobile/droidbridgelauncher/AndroidCraftSkinRefresh;
.super Ljava/lang/Object;
.implements Ljava/lang/Runnable;
.field private final activity:Landroid/app/Activity;
.field private final message:Ljava/lang/String;
.method public constructor <init>(Landroid/app/Activity;Ljava/lang/String;)V
    .locals 0
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput-object p1, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftSkinRefresh;->activity:Landroid/app/Activity;
    iput-object p2, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftSkinRefresh;->message:Ljava/lang/String;
    return-void
.end method
.method public run()V
    .locals 3
    iget-object v0, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftSkinRefresh;->activity:Landroid/app/Activity;
    iget-object v1, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftSkinRefresh;->message:Ljava/lang/String;
    const/4 v2, 0x1
    invoke-static {v0, v1, v2}, Landroid/widget/Toast;->makeText(Landroid/content/Context;Ljava/lang/CharSequence;I)Landroid/widget/Toast;
    move-result-object v1
    invoke-virtual {v1}, Landroid/widget/Toast;->show()V
    invoke-virtual {v0}, Landroid/app/Activity;->recreate()V
    return-void
.end method
'''.lstrip("\\n")


_ACCOUNT_JSON_PUTS = [
    ("accountType", "offline"), ("accountId", "uuid"), ("email", "empty"),
    ("displayName", "name"), ("idToken", "empty"), ("accessToken", "empty"),
    ("refreshToken", "empty"), ("minecraftAccessToken", "empty"),
    ("minecraftName", "name"), ("minecraftUuid", "uuid"), ("xuid", "empty"),
    ("skinUrl", "empty"), ("skinVariant", "empty"),
    ("offlineSkinPath", "empty"), ("offlineSkinModel", "none"),
]


def _account_save_smali() -> str:
    puts = []
    for key, src in _ACCOUNT_JSON_PUTS:
        if src == "name":
            val = "v1"
        elif src == "uuid":
            val = "v2"
        elif src == "none":
            puts.append(f'    const-string v5, "none"\n    const-string v4, "{key}"\n'
                        f'    invoke-virtual {{v3, v4, v5}}, Lorg/json/JSONObject;->put(Ljava/lang/String;Ljava/lang/Object;)Lorg/json/JSONObject;\n')
            continue
        else:
            val = None
        puts.append(f'    const-string v4, "{key}"\n')
        if val is None:
            puts.append('    const-string v5, ""\n')
        else:
            puts.append(f'    move-object v5, {val}\n')
        puts.append(f'    invoke-virtual {{v3, v4, v5}}, Lorg/json/JSONObject;->put(Ljava/lang/String;Ljava/lang/Object;)Lorg/json/JSONObject;\n')
    body = "".join(puts)
    return f'''
.class public Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSaveListener;
.super Ljava/lang/Object;
.source "AndroidCraftAccountSaveListener.java"
.implements Landroid/content/DialogInterface$OnClickListener;

.field private final activity:Landroid/app/Activity;
.field private final input:Landroid/widget/EditText;
.field private final ely:Z

.method public constructor <init>(Landroid/app/Activity;Landroid/widget/EditText;Z)V
    .locals 1
    invoke-direct {{p0}}, Ljava/lang/Object;-><init>()V
    iput-object p1, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSaveListener;->activity:Landroid/app/Activity;
    iput-object p2, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSaveListener;->input:Landroid/widget/EditText;
    iput-boolean p3, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSaveListener;->ely:Z
    return-void
.end method

.method public onClick(Landroid/content/DialogInterface;I)V
    .locals 8
    iget-object v0, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSaveListener;->activity:Landroid/app/Activity;
    iget-object v1, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSaveListener;->input:Landroid/widget/EditText;
    invoke-virtual {{v1}}, Landroid/widget/EditText;->getText()Landroid/text/Editable;
    move-result-object v1
    invoke-virtual {{v1}}, Ljava/lang/Object;->toString()Ljava/lang/String;
    move-result-object v1
    invoke-virtual {{v1}}, Ljava/lang/String;->trim()Ljava/lang/String;
    move-result-object v1
    const-string v2, "[A-Za-z0-9_]{{3,16}}"
    invoke-virtual {{v1, v2}}, Ljava/lang/String;->matches(Ljava/lang/String;)Z
    move-result v2
    if-eqz v2, :invalid
    new-instance v2, Ljava/lang/StringBuilder;
    invoke-direct {{v2}}, Ljava/lang/StringBuilder;-><init>()V
    const-string v3, "OfflinePlayer:"
    invoke-virtual {{v2, v3}}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {{v2, v1}}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {{v2}}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v2
    const-string v3, "UTF-8"
    invoke-virtual {{v2, v3}}, Ljava/lang/String;->getBytes(Ljava/lang/String;)[B
    move-result-object v2
    invoke-static {{v2}}, Ljava/util/UUID;->nameUUIDFromBytes([B)Ljava/util/UUID;
    move-result-object v2
    invoke-virtual {{v2}}, Ljava/util/UUID;->toString()Ljava/lang/String;
    move-result-object v2
    new-instance v3, Lorg/json/JSONObject;
    invoke-direct {{v3}}, Lorg/json/JSONObject;-><init>()V
{body}    const-string v4, "demo"
    const/4 v5, 0x0
    invoke-virtual {{v3, v4, v5}}, Lorg/json/JSONObject;->put(Ljava/lang/String;Z)Lorg/json/JSONObject;
    const-string v4, "java_launcher_accounts"
    const/4 v5, 0x0
    invoke-virtual {{v0, v4, v5}}, Landroid/app/Activity;->getSharedPreferences(Ljava/lang/String;I)Landroid/content/SharedPreferences;
    move-result-object v4
    const-string v5, "androidcraft_offline_profiles"
    const-string v6, "[]"
    invoke-interface {{v4, v5, v6}}, Landroid/content/SharedPreferences;->getString(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;
    move-result-object v6
    new-instance v7, Lorg/json/JSONArray;
    invoke-direct {{v7, v6}}, Lorg/json/JSONArray;-><init>(Ljava/lang/String;)V
    invoke-virtual {{v7, v3}}, Lorg/json/JSONArray;->put(Ljava/lang/Object;)Lorg/json/JSONArray;
    invoke-interface {{v4}}, Landroid/content/SharedPreferences;->edit()Landroid/content/SharedPreferences$Editor;
    move-result-object v4
    invoke-virtual {{v3}}, Lorg/json/JSONObject;->toString()Ljava/lang/String;
    move-result-object v3
    const-string v5, "active_account_json"
    invoke-interface {{v4, v5, v3}}, Landroid/content/SharedPreferences$Editor;->putString(Ljava/lang/String;Ljava/lang/String;)Landroid/content/SharedPreferences$Editor;
    const-string v5, "androidcraft_offline_profiles"
    invoke-virtual {{v7}}, Lorg/json/JSONArray;->toString()Ljava/lang/String;
    move-result-object v6
    invoke-interface {{v4, v5, v6}}, Landroid/content/SharedPreferences$Editor;->putString(Ljava/lang/String;Ljava/lang/String;)Landroid/content/SharedPreferences$Editor;
    iget-boolean v5, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSaveListener;->ely:Z
    if-eqz v5, :local_kind
    const-string v3, "elyby"
    goto :kind_done
    :local_kind
    const-string v3, "local"
    :kind_done
    const-string v5, "androidcraft_account_kind"
    invoke-interface {{v4, v5, v3}}, Landroid/content/SharedPreferences$Editor;->putString(Ljava/lang/String;Ljava/lang/String;)Landroid/content/SharedPreferences$Editor;
    invoke-interface {{v4}}, Landroid/content/SharedPreferences$Editor;->apply()V
    iget-boolean v5, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSaveListener;->ely:Z
    if-eqz v5, :skin_fetch_started
    new-instance v6, Lca/dnamobile/droidbridgelauncher/AndroidCraftElySkinDownload;
    invoke-direct {{v6, v0, v1}}, Lca/dnamobile/droidbridgelauncher/AndroidCraftElySkinDownload;-><init>(Landroid/app/Activity;Ljava/lang/String;)V
    new-instance v7, Ljava/lang/Thread;
    const-string v5, "AndroidCraft Ely.by skin download"
    invoke-direct {{v7, v6, v5}}, Ljava/lang/Thread;-><init>(Ljava/lang/Runnable;Ljava/lang/String;)V
    invoke-virtual {{v7}}, Ljava/lang/Thread;->start()V
    :skin_fetch_started
    iget-boolean v5, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSaveListener;->ely:Z
    if-eqz v5, :local_toast
    const-string v3, "Ely.by account saved: "
    goto :toast_build
    :local_toast
    const-string v3, "Local account saved: "
    :toast_build
    new-instance v4, Ljava/lang/StringBuilder;
    invoke-direct {{v4}}, Ljava/lang/StringBuilder;-><init>()V
    invoke-virtual {{v4, v3}}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {{v4, v1}}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {{v4}}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v3
    const/4 v4, 0x0
    invoke-static {{v0, v3, v4}}, Landroid/widget/Toast;->makeText(Landroid/content/Context;Ljava/lang/CharSequence;I)Landroid/widget/Toast;
    move-result-object v0
    invoke-virtual {{v0}}, Landroid/widget/Toast;->show()V
    iget-object v0, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSaveListener;->activity:Landroid/app/Activity;
    invoke-virtual {{v0}}, Landroid/app/Activity;->recreate()V
    return-void
    :invalid
    const-string v3, "Invalid username: use 3-16 letters, numbers or underscores"
    const/4 v4, 0x1
    invoke-static {{v0, v3, v4}}, Landroid/widget/Toast;->makeText(Landroid/content/Context;Ljava/lang/CharSequence;I)Landroid/widget/Toast;
    move-result-object v0
    invoke-virtual {{v0}}, Landroid/widget/Toast;->show()V
    return-void
.end method
'''.lstrip("\n")


ELY_SKIN_DOWNLOADER_SMALI = r'''
.class public final Lca/dnamobile/droidbridgelauncher/AndroidCraftElySkinDownload;
.super Ljava/lang/Object;
.implements Ljava/lang/Runnable;
.field private final activity:Landroid/app/Activity;
.field private final username:Ljava/lang/String;
.method public constructor <init>(Landroid/app/Activity;Ljava/lang/String;)V
    .locals 0
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput-object p1, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftElySkinDownload;->activity:Landroid/app/Activity;
    iput-object p2, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftElySkinDownload;->username:Ljava/lang/String;
    return-void
.end method
.method public run()V
    .locals 15
    :try_start_0
    iget-object v0, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftElySkinDownload;->activity:Landroid/app/Activity;
    iget-object v1, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftElySkinDownload;->username:Ljava/lang/String;
    new-instance v2, Ljava/lang/StringBuilder;
    const-string v3, "https://skinsystem.ely.by/skins/"
    invoke-direct {v2, v3}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V
    invoke-virtual {v2, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v3, ".png"
    invoke-virtual {v2, v3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v2}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v2
    new-instance v3, Ljava/net/URL;
    invoke-direct {v3, v2}, Ljava/net/URL;-><init>(Ljava/lang/String;)V
    invoke-virtual {v3}, Ljava/net/URL;->openConnection()Ljava/net/URLConnection;
    move-result-object v4
    check-cast v4, Ljava/net/HttpURLConnection;
    const/16 v5, 0x2710
    invoke-virtual {v4, v5}, Ljava/net/URLConnection;->setConnectTimeout(I)V
    invoke-virtual {v4, v5}, Ljava/net/URLConnection;->setReadTimeout(I)V
    invoke-virtual {v4}, Ljava/net/URLConnection;->connect()V
    invoke-virtual {v4}, Ljava/net/HttpURLConnection;->getInputStream()Ljava/io/InputStream;
    move-result-object v6
    invoke-virtual {v0}, Landroid/app/Activity;->getFilesDir()Ljava/io/File;
    move-result-object v7
    new-instance v8, Ljava/io/File;
    const-string v9, "user_skin"
    invoke-direct {v8, v7, v9}, Ljava/io/File;-><init>(Ljava/io/File;Ljava/lang/String;)V
    invoke-virtual {v8}, Ljava/io/File;->mkdirs()Z
    new-instance v7, Ljava/io/File;
    new-instance v9, Ljava/lang/StringBuilder;
    const-string v10, "elyby-"
    invoke-direct {v9, v10}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V
    invoke-virtual {v9, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v10, ".png"
    invoke-virtual {v9, v10}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v9}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v9
    invoke-direct {v7, v8, v9}, Ljava/io/File;-><init>(Ljava/io/File;Ljava/lang/String;)V
    new-instance v8, Ljava/io/FileOutputStream;
    invoke-direct {v8, v7}, Ljava/io/FileOutputStream;-><init>(Ljava/io/File;)V
    const/16 v9, 0x2000
    new-array v9, v9, [B
    :read_loop
    invoke-virtual {v6, v9}, Ljava/io/InputStream;->read([B)I
    move-result v10
    if-lez v10, :read_done
    const/4 v11, 0x0
    invoke-virtual {v8, v9, v11, v10}, Ljava/io/FileOutputStream;->write([BII)V
    goto :read_loop
    :read_done
    invoke-virtual {v6}, Ljava/io/InputStream;->close()V
    invoke-virtual {v8}, Ljava/io/FileOutputStream;->close()V
    invoke-virtual {v4}, Ljava/net/HttpURLConnection;->disconnect()V
    const-string v9, "java_launcher_accounts"
    const/4 v10, 0x0
    invoke-virtual {v0, v9, v10}, Landroid/app/Activity;->getSharedPreferences(Ljava/lang/String;I)Landroid/content/SharedPreferences;
    move-result-object v11
    const-string v9, "active_account_json"
    const-string v10, "{}"
    invoke-interface {v11, v9, v10}, Landroid/content/SharedPreferences;->getString(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;
    move-result-object v10
    new-instance v12, Lorg/json/JSONObject;
    invoke-direct {v12, v10}, Lorg/json/JSONObject;-><init>(Ljava/lang/String;)V
    const-string v9, "offlineSkinPath"
    invoke-virtual {v7}, Ljava/io/File;->getAbsolutePath()Ljava/lang/String;
    move-result-object v10
    invoke-virtual {v12, v9, v10}, Lorg/json/JSONObject;->put(Ljava/lang/String;Ljava/lang/Object;)Lorg/json/JSONObject;
    const-string v9, "offlineSkinModel"
    const-string v10, "classic"
    invoke-virtual {v12, v9, v10}, Lorg/json/JSONObject;->put(Ljava/lang/String;Ljava/lang/Object;)Lorg/json/JSONObject;
    const-string v9, "androidcraft_offline_profiles"
    const-string v10, "[]"
    invoke-interface {v11, v9, v10}, Landroid/content/SharedPreferences;->getString(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;
    move-result-object v10
    new-instance v13, Lorg/json/JSONArray;
    invoke-direct {v13, v10}, Lorg/json/JSONArray;-><init>(Ljava/lang/String;)V
    const-string v9, "accountId"
    invoke-virtual {v12, v9}, Lorg/json/JSONObject;->optString(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v5
    const/4 v14, 0x0
    invoke-virtual {v13}, Lorg/json/JSONArray;->length()I
    move-result v2
    :profile_loop
    if-ge v14, v2, :profile_done
    invoke-virtual {v13, v14}, Lorg/json/JSONArray;->optJSONObject(I)Lorg/json/JSONObject;
    move-result-object v9
    if-eqz v9, :profile_next
    const-string v10, "accountId"
    invoke-virtual {v9, v10}, Lorg/json/JSONObject;->optString(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v10
    invoke-virtual {v5, v10}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v10
    if-eqz v10, :profile_next
    invoke-virtual {v13, v14, v12}, Lorg/json/JSONArray;->put(ILjava/lang/Object;)Lorg/json/JSONArray;
    :profile_next
    add-int/lit8 v14, v14, 0x1
    goto :profile_loop
    :profile_done
    invoke-interface {v11}, Landroid/content/SharedPreferences;->edit()Landroid/content/SharedPreferences$Editor;
    move-result-object v11
    const-string v9, "active_account_json"
    invoke-virtual {v12}, Lorg/json/JSONObject;->toString()Ljava/lang/String;
    move-result-object v10
    invoke-interface {v11, v9, v10}, Landroid/content/SharedPreferences$Editor;->putString(Ljava/lang/String;Ljava/lang/String;)Landroid/content/SharedPreferences$Editor;
    const-string v9, "androidcraft_offline_profiles"
    invoke-virtual {v13}, Lorg/json/JSONArray;->toString()Ljava/lang/String;
    move-result-object v10
    invoke-interface {v11, v9, v10}, Landroid/content/SharedPreferences$Editor;->putString(Ljava/lang/String;Ljava/lang/String;)Landroid/content/SharedPreferences$Editor;
    invoke-interface {v11}, Landroid/content/SharedPreferences$Editor;->apply()V
    const-string v9, "Ely.by skin downloaded for "
    invoke-static {v9, v1}, Lk/E;->A(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;
    move-result-object v9
    new-instance v10, Lca/dnamobile/droidbridgelauncher/AndroidCraftSkinRefresh;
    invoke-direct {v10, v0, v9}, Lca/dnamobile/droidbridgelauncher/AndroidCraftSkinRefresh;-><init>(Landroid/app/Activity;Ljava/lang/String;)V
    invoke-virtual {v0, v10}, Landroid/app/Activity;->runOnUiThread(Ljava/lang/Runnable;)V
    return-void
    :catch_0
    move-exception v1
    const-string v2, "AndroidCraftElySkin"
    const-string v3, "Could not download Ely.by skin"
    invoke-static {v2, v3, v1}, Landroid/util/Log;->e(Ljava/lang/String;Ljava/lang/String;Ljava/lang/Throwable;)I
    iget-object v0, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftElySkinDownload;->activity:Landroid/app/Activity;
    new-instance v2, Lca/dnamobile/droidbridgelauncher/AndroidCraftSkinRefresh;
    const-string v3, "Could not download that Ely.by skin. Check the username and connection."
    invoke-direct {v2, v0, v3}, Lca/dnamobile/droidbridgelauncher/AndroidCraftSkinRefresh;-><init>(Landroid/app/Activity;Ljava/lang/String;)V
    invoke-virtual {v0, v2}, Landroid/app/Activity;->runOnUiThread(Ljava/lang/Runnable;)V
    return-void
    :try_end_0
    .catchall {:try_start_0 .. :try_end_0} :catch_0
.end method
'''.lstrip("\\n")

def add_local_ely_accounts(project: pathlib.Path) -> None:
    """Add separate Offline and Ely.by choices to the settings account
    section without requiring Microsoft. Offline profile creation is
    functional and activates a local profile. Ely.by is shown as a distinct
    sign-in option, but currently presents the AndroidCraft OAuth setup
    requirement; never impersonate another launcher's OAuth client. The
    active-account getter and existing offline launch path accept offline
    profiles, and install entitlement no longer re-locks offline play."""
    smali_dir = project / "smali"

    # 1) s0/k1.g(): drop the Microsoft-type check on the active account.
    k1 = smali_dir / "s0" / "k1.smali"
    raw = k1.read_text(encoding="utf-8", errors="surrogateescape")
    lines = raw.splitlines(keepends=True)
    patched = False
    out = []
    i = 0
    in_g = False
    while i < len(lines):
        if lines[i].strip() == ".method public g()Lw0/a;":
            in_g = True
        if in_g and not patched and "Lw0/a;->f()Z" in lines[i]:
            # skip invoke f(), blank, move-result, blank, if-eqz block
            i += 1
            while i < len(lines) and "if-eqz" not in lines[i]:
                i += 1
            i += 1  # the if-eqz line itself
            patched = True
            continue
        out.append(lines[i])
        if in_g and lines[i].strip() == ".end method":
            in_g = False
        i += 1
    assert patched, "s0/k1 g() microsoft check not found"
    k1.write_text("".join(out), encoding="utf-8", errors="surrogateescape")

    # Restore a pending offline profile directly instead of throwing the
    # decompiler's hard-coded "offline profiles disabled" exception.
    settings = smali_dir / "ca" / "dnamobile" / "droidbridgelauncher" / "LauncherSettingsActivity.smali"
    st = settings.read_text(encoding="utf-8", errors="surrogateescape")
    gs = ".method public final G1(Lw0/a;)Lw0/a;"
    gi = st.find(gs)
    assert gi >= 0, "LauncherSettingsActivity G1 offline restore method not found"
    ge = st.find(".end method", gi) + len(".end method")
    gmethod = '''.method public final G1(Lw0/a;)Lw0/a;
    .locals 1
    if-eqz p1, :no_pending_offline
    return-object p1
    :no_pending_offline
    iget-object v0, p0, Lca/dnamobile/droidbridgelauncher/LauncherSettingsActivity;->Y:Ls0/k1;
    if-eqz v0, :no_active_offline
    invoke-virtual {v0}, Ls0/k1;->g()Lw0/a;
    move-result-object v0
    return-object v0
    :no_active_offline
    const/4 v0, 0x0
    return-object v0
.end method'''
    st = st[:gi] + gmethod + st[ge:]
    settings.write_text(st, encoding="utf-8", errors="surrogateescape")

    # 2) S0/a.d(Context)Z (install-entitlement receipt) -> always true.
    sa = smali_dir / "S0" / "a.smali"
    raw = sa.read_text(encoding="utf-8", errors="surrogateescape")
    sig = ".method public static d(Landroid/content/Context;)Z"
    assert sig in raw, "S0/a d(Context)Z not found"
    lines = raw.splitlines(keepends=True)
    out = []
    patched = False
    for ln in lines:
        out.append(ln)
        if not patched and ln.strip() == sig:
            continue
        if not patched and len(out) >= 2 and out[-2].strip() == sig and ln.strip().startswith(".locals"):
            out.append("    const/4 v0, 0x1\n    return v0\n")
            patched = True
    assert patched, "S0/a d(Context)Z .locals not found"
    sa.write_text("".join(out), encoding="utf-8", errors="surrogateescape")

    # 3) All account trust checks in UI/game helpers funnel through
    # LL0/h;->d(Context,Account)Z. The prior patch only bypassed download and
    # launch throws; dialogs still called this predicate and reopened sign-in.
    trust = smali_dir / "L0" / "h.smali"
    raw = trust.read_text(encoding="utf-8", errors="surrogateescape")
    trust_sig = ".method public static d(Landroid/content/Context;Lw0/a;)Z"
    lines = raw.splitlines(keepends=True)
    out = []
    patched_trust = False
    for ln in lines:
        out.append(ln)
        if not patched_trust and ln.strip() == trust_sig:
            continue
        if (not patched_trust and len(out) >= 2 and out[-2].strip() == trust_sig
                and ln.strip().startswith(".locals")):
            out.append("    const/4 v0, 0x1\n    return v0\n")
            patched_trust = True
    assert patched_trust, "LL0/h d(Context,Account) trust predicate not found"
    trust.write_text("".join(out), encoding="utf-8", errors="surrogateescape")

    # 4) Let the existing launch builder use its OfflinePlayer branch when
    # the active account is offline; keep its Microsoft validation/token path
    # unchanged for Microsoft accounts.
    builder = smali_dir / "J0" / "z.smali"
    if builder.is_file():
        btext = builder.read_text(encoding="utf-8", errors="surrogateescape")
        old_gate = ("    invoke-virtual {v0}, LJ0/z;->Q()Z\n\n"
                    "    move-result v6\n\n"
                    "    if-eqz v6, :cond_c\n\n"
                    "    if-nez v6, :cond_0")
        new_gate = ("    invoke-virtual {v0}, LJ0/z;->Q()Z\n\n"
                    "    move-result v6\n\n"
                    "    if-eqz v6, :androidcraft_offline_check\n\n"
                    "    goto :cond_0\n\n"
                    "    :androidcraft_offline_check\n"
                    "    iget-object v7, v0, LJ0/z;->c:Lw0/a;\n\n"
                    "    if-eqz v7, :cond_c\n\n"
                    "    invoke-virtual {v7}, Lw0/a;->g()Z\n\n"
                    "    move-result v7\n\n"
                    "    if-eqz v7, :cond_c\n\n"
                    "    if-nez v7, :cond_0\n\n"
                    "    goto :cond_c")
        if old_gate in btext:
            builder.write_text(btext.replace(old_gate, new_gate, 1), encoding="utf-8", errors="surrogateescape")
        else:
            raise RuntimeError("could not find Java launch-builder Microsoft-only guard in J0/z.smali")
    else:
        print("note: J0/z.smali not present on this platform; CI case-sensitive checkout will apply offline launch guard")

    # 4) Listener classes for account creation, profile switching and skin import.
    pkg_dir = smali_dir / "ca" / "dnamobile" / "droidbridgelauncher"
    (pkg_dir / "AndroidCraftAccountSaveListener.smali").write_text(
        _account_save_smali(), encoding="utf-8")
    (pkg_dir / "AndroidCraftAccountManagerListener.smali").write_text(
        ACCOUNT_MANAGER_SMALI, encoding="utf-8")
    (pkg_dir / "AndroidCraftAccountSelectListener.smali").write_text(
        ACCOUNT_SELECT_SMALI, encoding="utf-8")
    (pkg_dir / "AndroidCraftAccountMenuListener.smali").write_text(
        ACCOUNT_MENU_SMALI, encoding="utf-8")
    (pkg_dir / "AndroidCraftSkinImport.smali").write_text(
        SKIN_IMPORT_SMALI, encoding="utf-8")
    (pkg_dir / "AndroidCraftElySkinDownload.smali").write_text(
        ELYBY_SKIN_MANAGER_SMALI, encoding="utf-8")
    (pkg_dir / "AndroidCraftSkinRefresh.smali").write_text(
        SKIN_REFRESH_SMALI, encoding="utf-8")

    # 5) Activity callbacks shared by Home and Settings.
    act = pkg_dir / "LauncherSettingsActivity.smali"
    raw = act.read_text(encoding="utf-8", errors="surrogateescape")
    if "onAndroidCraftOfflineClick" not in raw:
        methods = '''
.method public onAndroidCraftOfflineClick(Landroid/view/View;)V
    .locals 4
    new-instance v0, Landroid/widget/EditText;
    invoke-direct {v0, p0}, Landroid/widget/EditText;-><init>(Landroid/content/Context;)V
    const-string v1, "Username (3-16 letters, numbers, underscores)"
    invoke-virtual {v0, v1}, Landroid/widget/EditText;->setHint(Ljava/lang/CharSequence;)V
    const/4 v1, 0x1
    invoke-virtual {v0, v1}, Landroid/widget/EditText;->setSingleLine(Z)V
    invoke-virtual {v0, v1}, Landroid/widget/EditText;->setInputType(I)V
    new-instance v1, Landroid/app/AlertDialog$Builder;
    invoke-direct {v1, p0}, Landroid/app/AlertDialog$Builder;-><init>(Landroid/content/Context;)V
    const-string v2, "Create offline account"
    invoke-virtual {v1, v2}, Landroid/app/AlertDialog$Builder;->setTitle(Ljava/lang/CharSequence;)Landroid/app/AlertDialog$Builder;
    invoke-virtual {v1, v0}, Landroid/app/AlertDialog$Builder;->setView(Landroid/view/View;)Landroid/app/AlertDialog$Builder;
    new-instance v2, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSaveListener;
    const/4 v3, 0x0
    invoke-direct {v2, p0, v0, v3}, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSaveListener;-><init>(Landroid/app/Activity;Landroid/widget/EditText;Z)V
    const-string v3, "Use offline"
    invoke-virtual {v1, v3, v2}, Landroid/app/AlertDialog$Builder;->setPositiveButton(Ljava/lang/CharSequence;Landroid/content/DialogInterface$OnClickListener;)Landroid/app/AlertDialog$Builder;
    const-string v2, "Cancel"
    const/4 v3, 0x0
    invoke-virtual {v1, v2, v3}, Landroid/app/AlertDialog$Builder;->setNegativeButton(Ljava/lang/CharSequence;Landroid/content/DialogInterface$OnClickListener;)Landroid/app/AlertDialog$Builder;
    invoke-virtual {v1}, Landroid/app/AlertDialog$Builder;->show()Landroid/app/AlertDialog;
    return-void
.end method

.method public onAndroidCraftElyByClick(Landroid/view/View;)V
    .locals 3
    new-instance v0, Landroid/app/AlertDialog$Builder;
    invoke-direct {v0, p0}, Landroid/app/AlertDialog$Builder;-><init>(Landroid/content/Context;)V
    const-string v1, "Ely.by sign-in setup"
    invoke-virtual {v0, v1}, Landroid/app/AlertDialog$Builder;->setTitle(Ljava/lang/CharSequence;)Landroid/app/AlertDialog$Builder;
    const-string v1, "AndroidCraft needs its own Ely.by OAuth client ID and redirect URI before Ely.by accounts can authenticate. Until then, download an Ely.by skin PNG and choose Use offline."
    invoke-virtual {v0, v1}, Landroid/app/AlertDialog$Builder;->setMessage(Ljava/lang/CharSequence;)Landroid/app/AlertDialog$Builder;
    const-string v1, "OK"
    const/4 v2, 0x0
    invoke-virtual {v0, v1, v2}, Landroid/app/AlertDialog$Builder;->setPositiveButton(Ljava/lang/CharSequence;Landroid/content/DialogInterface$OnClickListener;)Landroid/app/AlertDialog$Builder;
    invoke-virtual {v0}, Landroid/app/AlertDialog$Builder;->show()Landroid/app/AlertDialog;
    return-void
.end method
'''
        act.write_text(raw.rstrip() + "\n" + methods, encoding="utf-8", errors="surrogateescape")
    print("account options: direct Offline + Ely.by buttons added; Offline creates active local profile")


def add_account_ui_handlers(project: pathlib.Path) -> None:
    """Install consistent account/profile/skin actions on Home and Settings."""
    smali_dir = project / "apktool-project" / "smali"
    if not smali_dir.exists():
        smali_dir = project / "smali"
    pkg = smali_dir / "ca" / "dnamobile" / "droidbridgelauncher"
    methods = {
        "showAndroidCraftAccountMenu": '''
.method public showAndroidCraftAccountMenu()V
    .locals 5
    new-instance v0, Landroid/app/AlertDialog$Builder;
    invoke-direct {v0, p0}, Landroid/app/AlertDialog$Builder;-><init>(Landroid/content/Context;)V
    const-string v1, "Accounts and profiles"
    invoke-virtual {v0, v1}, Landroid/app/AlertDialog$Builder;->setTitle(Ljava/lang/CharSequence;)Landroid/app/AlertDialog$Builder;
    const/4 v1, 0x4
    new-array v1, v1, [Ljava/lang/CharSequence;
    const-string v2, "Add offline profile"
    const/4 v3, 0x0
    aput-object v2, v1, v3
    const-string v2, "Manage accounts"
    const/4 v3, 0x1
    aput-object v2, v1, v3
    const-string v2, "Microsoft account (optional)"
    const/4 v3, 0x2
    aput-object v2, v1, v3
    const-string v2, "Ely.by skins / account"
    const/4 v3, 0x3
    aput-object v2, v1, v3
    new-instance v2, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountMenuListener;
    invoke-direct {v2, p0}, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountMenuListener;-><init>(Landroid/app/Activity;)V
    invoke-virtual {v0, v1, v2}, Landroid/app/AlertDialog$Builder;->setItems([Ljava/lang/CharSequence;Landroid/content/DialogInterface$OnClickListener;)Landroid/app/AlertDialog$Builder;
    const-string v1, "Close"
    const/4 v2, 0x0
    invoke-virtual {v0, v1, v2}, Landroid/app/AlertDialog$Builder;->setNegativeButton(Ljava/lang/CharSequence;Landroid/content/DialogInterface$OnClickListener;)Landroid/app/AlertDialog$Builder;
    invoke-virtual {v0}, Landroid/app/AlertDialog$Builder;->show()Landroid/app/AlertDialog;
    return-void
.end method
''',
        "onAndroidCraftOfflineClick": '''
.method public onAndroidCraftOfflineClick(Landroid/view/View;)V
    .locals 4
    new-instance v0, Landroid/widget/EditText;
    invoke-direct {v0, p0}, Landroid/widget/EditText;-><init>(Landroid/content/Context;)V
    const-string v1, "Username (3-16 letters, numbers, underscores)"
    invoke-virtual {v0, v1}, Landroid/widget/EditText;->setHint(Ljava/lang/CharSequence;)V
    const/4 v1, 0x1
    invoke-virtual {v0, v1}, Landroid/widget/EditText;->setSingleLine(Z)V
    invoke-virtual {v0, v1}, Landroid/widget/EditText;->setInputType(I)V
    new-instance v1, Landroid/app/AlertDialog$Builder;
    invoke-direct {v1, p0}, Landroid/app/AlertDialog$Builder;-><init>(Landroid/content/Context;)V
    const-string v2, "Create offline profile"
    invoke-virtual {v1, v2}, Landroid/app/AlertDialog$Builder;->setTitle(Ljava/lang/CharSequence;)Landroid/app/AlertDialog$Builder;
    invoke-virtual {v1, v0}, Landroid/app/AlertDialog$Builder;->setView(Landroid/view/View;)Landroid/app/AlertDialog$Builder;
    new-instance v2, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSaveListener;
    const/4 v3, 0x0
    invoke-direct {v2, p0, v0, v3}, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSaveListener;-><init>(Landroid/app/Activity;Landroid/widget/EditText;Z)V
    const-string v3, "Use offline"
    invoke-virtual {v1, v3, v2}, Landroid/app/AlertDialog$Builder;->setPositiveButton(Ljava/lang/CharSequence;Landroid/content/DialogInterface$OnClickListener;)Landroid/app/AlertDialog$Builder;
    const-string v2, "Cancel"
    const/4 v3, 0x0
    invoke-virtual {v1, v2, v3}, Landroid/app/AlertDialog$Builder;->setNegativeButton(Ljava/lang/CharSequence;Landroid/content/DialogInterface$OnClickListener;)Landroid/app/AlertDialog$Builder;
    invoke-virtual {v1}, Landroid/app/AlertDialog$Builder;->show()Landroid/app/AlertDialog;
    return-void
.end method
''',
        "onAndroidCraftElyByClick": '''
.method public onAndroidCraftElyByClick(Landroid/view/View;)V
    .locals 3
    new-instance v0, Landroid/app/AlertDialog$Builder;
    invoke-direct {v0, p0}, Landroid/app/AlertDialog$Builder;-><init>(Landroid/content/Context;)V
    const-string v1, "Ely.by skin manager"
    invoke-virtual {v0, v1}, Landroid/app/AlertDialog$Builder;->setTitle(Ljava/lang/CharSequence;)Landroid/app/AlertDialog$Builder;
    const-string v1, "Ely.by login requires AndroidCraft OAuth registration. You can use an offline profile and import an Ely.by skin PNG now. Microsoft sign-in is optional."
    invoke-virtual {v0, v1}, Landroid/app/AlertDialog$Builder;->setMessage(Ljava/lang/CharSequence;)Landroid/app/AlertDialog$Builder;
    const-string v1, "Import skin PNG"
    new-instance v2, Lca/dnamobile/droidbridgelauncher/AndroidCraftOpenSkinListener;
    invoke-direct {v2, p0}, Lca/dnamobile/droidbridgelauncher/AndroidCraftOpenSkinListener;-><init>(Landroid/app/Activity;)V
    invoke-virtual {v0, v1, v2}, Landroid/app/AlertDialog$Builder;->setPositiveButton(Ljava/lang/CharSequence;Landroid/content/DialogInterface$OnClickListener;)Landroid/app/AlertDialog$Builder;
    invoke-virtual {v0}, Landroid/app/AlertDialog$Builder;->show()Landroid/app/AlertDialog;
    return-void
.end method
''',
        "onAndroidCraftManageAccountsClick": '''
.method public onAndroidCraftManageAccountsClick(Landroid/view/View;)V
    .locals 2
    new-instance v0, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountManagerListener;
    invoke-direct {v0, p0}, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountManagerListener;-><init>(Landroid/app/Activity;)V
    invoke-virtual {v0, p1}, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountManagerListener;->onClick(Landroid/view/View;)V
    return-void
.end method
''',
        "onAndroidCraftManageSkinClick": '''
.method public onAndroidCraftManageSkinClick(Landroid/view/View;)V
    .locals 3
    new-instance v0, Landroid/content/Intent;
    const-string v1, "android.intent.action.OPEN_DOCUMENT"
    invoke-direct {v0, v1}, Landroid/content/Intent;-><init>(Ljava/lang/String;)V
    const-string v1, "android.intent.category.OPENABLE"
    invoke-virtual {v0, v1}, Landroid/content/Intent;->addCategory(Ljava/lang/String;)Landroid/content/Intent;
    const-string v1, "image/png"
    invoke-virtual {v0, v1}, Landroid/content/Intent;->setType(Ljava/lang/String;)Landroid/content/Intent;
    const/16 v1, 0x2c21
    invoke-virtual {p0, v0, v1}, Landroid/app/Activity;->startActivityForResult(Landroid/content/Intent;I)V
    return-void
.end method
''',
        "onActivityResult(IILandroid/content/Intent;)V": '''
.method protected onActivityResult(IILandroid/content/Intent;)V
    .locals 1
    invoke-super {p0, p1, p2, p3}, Lca/dnamobile/droidbridgelauncher/ControllerNavigationActivity;->onActivityResult(IILandroid/content/Intent;)V
    invoke-static {p0, p1, p2, p3}, Lca/dnamobile/droidbridgelauncher/AndroidCraftSkinImport;->handle(Landroid/app/Activity;IILandroid/content/Intent;)V
    return-void
.end method
''',
    }
    ely_method = '''
.method public onAndroidCraftElyByClick(Landroid/view/View;)V
    .locals 4
    new-instance v0, Landroid/widget/EditText;
    invoke-direct {v0, p0}, Landroid/widget/EditText;-><init>(Landroid/content/Context;)V
    const-string v1, "Ely.by username"
    invoke-virtual {v0, v1}, Landroid/widget/EditText;->setHint(Ljava/lang/CharSequence;)V
    const/4 v1, 0x1
    invoke-virtual {v0, v1}, Landroid/widget/EditText;->setSingleLine(Z)V
    invoke-virtual {v0, v1}, Landroid/widget/EditText;->setInputType(I)V
    new-instance v1, Landroid/app/AlertDialog$Builder;
    invoke-direct {v1, p0}, Landroid/app/AlertDialog$Builder;-><init>(Landroid/content/Context;)V
    const-string v2, "Ely.by skin manager"
    invoke-virtual {v1, v2}, Landroid/app/AlertDialog$Builder;->setTitle(Ljava/lang/CharSequence;)Landroid/app/AlertDialog$Builder;
    const-string v2, "Add a local profile using your Ely.by username and fetch its skin from the Ely.by skin system. This does not sign you in to Ely.by online services; Microsoft sign-in is optional."
    invoke-virtual {v1, v2}, Landroid/app/AlertDialog$Builder;->setMessage(Ljava/lang/CharSequence;)Landroid/app/AlertDialog$Builder;
    invoke-virtual {v1, v0}, Landroid/app/AlertDialog$Builder;->setView(Landroid/view/View;)Landroid/app/AlertDialog$Builder;
    new-instance v2, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSaveListener;
    const/4 v3, 0x1
    invoke-direct {v2, p0, v0, v3}, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSaveListener;-><init>(Landroid/app/Activity;Landroid/widget/EditText;Z)V
    const-string v3, "Add Ely.by skin profile"
    invoke-virtual {v1, v3, v2}, Landroid/app/AlertDialog$Builder;->setPositiveButton(Ljava/lang/CharSequence;Landroid/content/DialogInterface$OnClickListener;)Landroid/app/AlertDialog$Builder;
    const-string v2, "Cancel"
    const/4 v3, 0x0
    invoke-virtual {v1, v2, v3}, Landroid/app/AlertDialog$Builder;->setNegativeButton(Ljava/lang/CharSequence;Landroid/content/DialogInterface$OnClickListener;)Landroid/app/AlertDialog$Builder;
    invoke-virtual {v1}, Landroid/app/AlertDialog$Builder;->show()Landroid/app/AlertDialog;
    return-void
.end method
'''.lstrip("\\n")
    for name in ("LauncherSettingsActivity", "MainActivity"):
        f = pkg / f"{name}.smali"
        raw = f.read_bytes().decode("utf-8", errors="surrogateescape")
        for marker, body in methods.items():
            if marker.split("(")[0] in raw:
                continue
            raw = raw.rstrip() + "\n" + body
        # Replace the earlier placeholder Ely handler with the working
        # username -> Ely.by skin-system downloader flow.
        sig = ".method public onAndroidCraftElyByClick(Landroid/view/View;)V"
        start = raw.find(sig)
        if start >= 0:
            end = raw.find(".end method", start) + len(".end method")
            raw = raw[:start] + ely_method + raw[end:]
        f.write_bytes(raw.encode("utf-8", errors="surrogateescape"))

    # The Home player-head action used to launch Microsoft OAuth immediately.
    # Show account choices instead: local/profile manager, optional MS login,
    # and Ely.by skin/account options.
    home_click = smali_dir / "s0" / "W2.smali"
    if home_click.is_file():
        click_text = home_click.read_text(encoding="utf-8", errors="surrogateescape")
        old_click = "invoke-virtual {v5, v3}, Lca/dnamobile/droidbridgelauncher/MainActivity;->p0(Ljava/lang/Runnable;)V"
        new_click = "invoke-virtual {v5}, Lca/dnamobile/droidbridgelauncher/MainActivity;->showAndroidCraftAccountMenu()V"
        if old_click in click_text:
            home_click.write_text(click_text.replace(old_click, new_click, 1), encoding="utf-8")
            print("Home account avatar now opens account chooser")
        else:
            print("note: Home account click signature not found")

    # All real orientation variants of the visible account settings card.
    for rel in ("res/layout/activity_launcher_settings_port.xml",
                "res/layout-port/activity_launcher_settings.xml",
                "res/layout-land/activity_launcher_settings.xml"):
        f = project / "apktool-project" / rel
        if not f.exists():
            f = project / rel
        if not f.exists():
            continue
        text = f.read_text(encoding="utf-8")
        if "buttonAndroidCraftManage" in text:
            continue
        anchor = 'android:id="@id/buttonSignIn"'
        pos = text.find(anchor)
        if pos < 0:
            continue
        end = text.find(" />", pos)
        if end < 0:
            continue
        end += 3
        width = "wrap_content" if rel.endswith("activity_main.xml") else "match_parent"
        add = (
            '\n        <com.google.android.material.button.MaterialButton android:id="@+id/buttonAndroidCraftOffline" '
            f'android:layout_width="{width}" android:layout_height="wrap_content" android:layout_marginTop="8dp" '
            'android:text="Add offline profile" android:onClick="onAndroidCraftOfflineClick" />'
            '\n        <com.google.android.material.button.MaterialButton android:id="@+id/buttonAndroidCraftManage" '
            f'android:layout_width="{width}" android:layout_height="wrap_content" android:layout_marginTop="6dp" '
            'android:text="Manage accounts" android:onClick="onAndroidCraftManageAccountsClick" '
            'style="@style/Widget.Material3.Button.OutlinedButton" />'
            '\n        <com.google.android.material.button.MaterialButton android:id="@+id/buttonAndroidCraftSkin" '
            f'android:layout_width="{width}" android:layout_height="wrap_content" android:layout_marginTop="6dp" '
            'android:text="Manage skins" android:onClick="onAndroidCraftManageSkinClick" '
            'style="@style/Widget.Material3.Button.OutlinedButton" />'
            '\n        <com.google.android.material.button.MaterialButton android:id="@+id/buttonAndroidCraftElyBy" '
            f'android:layout_width="{width}" android:layout_height="wrap_content" android:layout_marginTop="6dp" '
            'android:text="Ely.by skins / account" android:onClick="onAndroidCraftElyByClick" '
            'style="@style/Widget.Material3.Button.OutlinedButton" />'
        )
        f.write_text(text[:end] + add + text[end:], encoding="utf-8")


def polish_account_screen(project: pathlib.Path) -> None:
    """Make the account card read as an account/profile manager rather than
    a Microsoft sign-in wall; keep Microsoft management available but optional."""
    for rel in ("res/layout-port/activity_launcher_settings.xml",
                "res/layout-land/activity_launcher_settings.xml",
                "res/layout/activity_launcher_settings_port.xml"):
        f = project / rel
        if not f.is_file():
            continue
        text = f.read_text(encoding="utf-8")
        def hide_xbox_hint(match):
            tag = match.group(0)
            if 'android:visibility=' in tag:
                tag = re.sub(r'android:visibility="[^"]*"', 'android:visibility="gone"', tag)
                return tag
            return tag[:-2] + ' android:visibility="gone" />' if tag.endswith('/>') else tag[:-1] + ' android:visibility="gone">'
        text = re.sub(r'<TextView\b[^>]*android:id="@id/textXboxProfileHint"[^>]*/?>', hide_xbox_hint, text)
        f.write_text(text, encoding="utf-8")

    # Account status should represent any active profile, not only Microsoft.
    act = project / "smali/ca/dnamobile/droidbridgelauncher/LauncherSettingsActivity.smali"
    if act.is_file():
        raw = act.read_text(encoding="utf-8", errors="surrogateescape")
        sig = ".method public final f2(Lw0/a;)V"
        start = raw.find(sig)
        if start >= 0:
            end = raw.find(".end method", start)
            block = raw[start:end]
            lines = block.splitlines(keepends=True)
            inv = next((i for i, ln in enumerate(lines)
                        if "invoke-virtual {p1}, Lw0/a;->f()Z" in ln), -1)
            begin = next((i for i in range(inv - 1, -1, -1)
                          if lines[i].strip() == "if-eqz p1, :cond_5"), -1) if inv >= 0 else -1
            finish = next((i for i in range(inv, len(lines))
                           if lines[i].strip() == ":goto_4"), -1) if inv >= 0 else -1
            if begin >= 0 and finish >= 0:
                replacement = ["    if-eqz p1, :cond_5\n", "\n",
                               "    move v5, v2\n", "\n",
                               "    goto :goto_4\n", "\n",
                               "    :cond_5\n", "\n",
                               "    move v5, v1\n", "\n",
                               "    :goto_4\n"]
                lines[begin:finish + 1] = replacement
                block = "".join(lines)
                raw = raw[:start] + block + raw[end:]
                act.write_text(raw, encoding="utf-8", errors="surrogateescape")
                print("account status: offline profiles display their active username")
            else:
                print("note: active-profile status branch not found")

    # The built-in Microsoft account manager button is Ly0/b.v. Keep it
    # visible/enabled as an optional control, without making it the account UI.
    act = project / "smali/ca/dnamobile/droidbridgelauncher/LauncherSettingsActivity.smali"
    if act.is_file():
        lines = act.read_bytes().decode("utf-8", errors="surrogateescape").splitlines(keepends=True)
        start = next((i for i, ln in enumerate(lines)
                      if ln.strip() == ".method public final f2(Lw0/a;)V"), -1)
        end = next((i for i in range(start, len(lines)) if lines[i].strip() == ".end method"), len(lines)) if start >= 0 else -1
        manager_loads = [i for i in range(start, end)
                         if "Ly0/b;->v:Lcom/google/android/material/button/MaterialButton;" in lines[i]] if start >= 0 else []
        if len(manager_loads) >= 2:
            vis = next((i for i in range(manager_loads[0] + 1, end) if "setVisibility(I)V" in lines[i]), -1)
            en = next((i for i in range(manager_loads[1] + 1, end) if "setEnabled(Z)V" in lines[i]), -1)
            if vis >= 0 and en >= 0:
                lines[vis + 1:vis + 1] = ["\n", "    const/4 v7, 0x0\n",
                                          "    invoke-virtual {v0, v7}, Landroid/view/View;->setVisibility(I)V\n"]
                if en > vis:
                    en += 3
                lines[en + 1:en + 1] = ["\n", "    const/4 v7, 0x1\n",
                                        "    invoke-virtual {v0, v7}, Landroid/view/View;->setEnabled(Z)V\n"]
                act.write_bytes("".join(lines).encode("utf-8", errors="surrogateescape"))
                print("optional Microsoft manager forced visible/enabled")
            else:
                print("note: manager visibility/enabled instructions not located")
        else:
            print("note: Microsoft manager binding not located")


WELCOME_BODY = (
    "AndroidCraft is an ad-free way to play Minecraft: Java Edition on the go, "
    "while following Mojang's EULA.\\n\\n"
    "Subscribe to MaxJubayerYT on YouTube, or join the Discord server for "
    "updates, help and community fun.\\n\\nEnjoy!"
)


def rebrand_welcome_dialog(project: pathlib.Path) -> None:
    """Replace the stock welcome/support dialog: new title/body, primary
    button opens the Discord invite (was Google Play billing), YouTube
    button opens @MaxJubayerYT (was the old channel), and the Play-rate
    button also opens the Discord invite."""
    discord = "https://discord.com/invite/j8GTQv3YvY"
    youtube = "https://www.youtube.com/@MaxJubayerYT"
    hits = 0
    for f in sorted((project / "smali").rglob("*.smali")):
        raw = f.read_bytes().decode("utf-8", errors="surrogateescape")
        if "Thank you for using" not in raw:
            continue
        new = raw.replace("Thank you for using DroidBridge Launcher!",
                          "Thank you for using AndroidCraft!")
        # Replace the long body literal (the const-string containing it).
        # Function repl: a plain string repl would expand WELCOME_BODY's
        # literal \n escapes into real newlines, splitting the smali
        # string literal across lines (unterminated string error).
        new, n = re.subn(r'const-string (\w+), "[^"]*ad-free way to play[^"]*"',
                         lambda m: f'const-string {m.group(1)}, "{WELCOME_BODY}"', new)
        assert n == 1, f"welcome body literal not replaced in {f}"
        new = new.replace('"Support development"', '"Join the Discord"')
        new = new.replace('"Rate on Google Play"', '"Support AndroidCraft"')
        new = new.replace("Support is an optional tip through Google Play. "
                          "It doesn't unlock anything: DroidBridge stays free for everyone.",
                          "AndroidCraft is free for everyone. Join the Discord or "
                          "subscribe on YouTube to support development.")
        new = new.replace("Show this when DroidBridge starts",
                          "Show this when AndroidCraft starts")
        f.write_bytes(new.encode("utf-8", errors="surrogateescape"))
        hits += 1
    assert hits == 1, f"expected 1 welcome dialog class, got {hits}"

    patched = 0
    for f in sorted((project / "smali").rglob("*.smali")):
        raw = f.read_bytes().decode("utf-8", errors="surrogateescape")
        if "com/pairip" in raw or "LX0/e;" not in raw[:400]:
            continue
        lines = raw.splitlines(keepends=True)
        out = []
        i = 0
        while i < len(lines):
            if patched == 0 and lines[i].strip() == ":pswitch_1":
                # Billing case -> open Discord instead.
                end = i + 1
                while end < len(lines) and lines[end].strip() != "return-void":
                    end += 1
                assert end < len(lines), "pswitch_1 end not found"
                out.append("    :pswitch_1\n")
                out.append("    iget-object p1, p0, LX0/e;->c:Landroid/app/Activity;\n")
                out.append(f'    const-string v0, "{discord}"\n')
                out.append("    invoke-static {p1, v0}, LE1/a;->E(Landroid/content/Context;Ljava/lang/String;)Z\n")
                out.append("    return-void\n")
                i = end + 1
                patched += 1
                continue
            out.append(lines[i])
            i += 1
        new = "".join(out)
        new = new.replace("https://www.youtube.com/@theonlywayout25", youtube)
        new = re.sub(r'market://details\?id=[^"]*', discord, new)
        new = re.sub(r'https://play\.google\.com/store/apps/details\?id=[^"]*', discord, new)
        if new != raw:
            f.write_bytes(new.encode("utf-8", errors="surrogateescape"))
    assert patched == 1, f"expected 1 welcome click handler patched, got {patched}"
    print("welcome dialog rebranded: Discord + @MaxJubayerYT, billing/Play links replaced")


def preunpack_java8(project: pathlib.Path) -> None:
    """Java 8's universal pack ships 20 .pack files that the app unpacks at
    install time by executing the bundled arm64 bin/unpack200 â€” which fails
    on x86_64/Berberis devices. Pre-unpack them here at build time (JDK
    Pack200 API, present in JDK 8-17) and rewrite universal.tar.xz with
    plain .jar entries, so the runtime install needs no subprocess."""
    import subprocess
    import tarfile
    import tempfile

    universal = project / "assets" / "components" / "jre-8" / "universal.tar.xz"
    if not universal.is_file():
        print("jre-8 universal pack missing, pre-unpack skipped")
        return
    with tarfile.open(universal, "r:xz") as tf:
        packs = [m.name for m in tf.getmembers() if m.name.endswith(".pack")]
    if not packs:
        print("jre-8: no .pack entries, pre-unpack skipped")
        return
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="jre8pre-"))
    try:
        work = tmp / "x"
        work.mkdir()
        with tarfile.open(universal, "r:xz") as tf:
            tf.extractall(work)
        pairs = []
        for rel in packs:
            pairs += [str(work / rel), str(work / rel[:-len(".pack")])]
        helper_src = tmp / "UnpackPacks.java"
        helper_src.write_text(
            "import java.io.*;\nimport java.util.jar.*;\n"
            "public class UnpackPacks {\n"
            "  public static void main(String[] a) throws Exception {\n"
            "    for (int i = 0; i < a.length; i += 2) {\n"
            "      InputStream in = new FileInputStream(a[i]);\n"
            "      JarOutputStream out = new JarOutputStream(new FileOutputStream(a[i+1]));\n"
            "      Pack200.Unpacker u = Pack200.newUnpacker();\n"
            "      u.unpack(in, out);\n"
            "      in.close(); out.close();\n"
            "    }\n  }\n}\n", encoding="utf-8")
        javac, java = shutil.which("javac"), shutil.which("java")
        assert javac and java, "javac/java required for Java 8 pre-unpack (JDK 8; Pack200 was removed after JDK 17)"
        subprocess.run([javac, "-d", str(tmp), str(helper_src)], check=True)
        subprocess.run([java, "-cp", str(tmp), "UnpackPacks"] + pairs, check=True)
        for rel in packs:
            jar = work / rel[:-len(".pack")]
            assert jar.is_file() and jar.stat().st_size > 0 and jar.read_bytes()[:2] == b"PK", \
                f"pre-unpack failed for {rel}"
        out_path = tmp / "universal.tar.xz"
        with tarfile.open(universal, "r:xz") as src_tf, \
                tarfile.open(out_path, "w:xz") as dst_tf:
            for m in src_tf.getmembers():
                if m.name.endswith(".pack"):
                    jar_path = work / m.name[:-len(".pack")]
                    info = tarfile.TarInfo(m.name[:-len(".pack")])
                    info.size = jar_path.stat().st_size
                    info.mode = m.mode
                    info.mtime = m.mtime
                    info.type = tarfile.REGTYPE
                    with open(jar_path, "rb") as fh:
                        dst_tf.addfile(info, fh)
                elif m.isfile():
                    dst_tf.addfile(m, src_tf.extractfile(m))
                else:
                    dst_tf.addfile(m)
        with tarfile.open(out_path, "r:xz") as tf:
            names = tf.getnames()
        assert not any(n.endswith(".pack") for n in names), ".pack entries remain after pre-unpack"
        assert any(n.endswith("rt.jar") for n in names), "rt.jar missing after pre-unpack"
        shutil.copyfile(out_path, universal)
        print(f"jre-8 pre-unpacked: {len(packs)} .pack files -> .jar at build time")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def add_mojo_elyby_license_notice(project: pathlib.Path) -> None:
    """Bundle the license and attribution for the Ely.by skin URL behavior
    adapted from MojoLauncher's LGPL-3.0 AuthType skin configuration."""
    repo = pathlib.Path(__file__).resolve().parents[1]
    pairs = [
        (repo / "third_party/notices/MOJO_LAUNCHER_NOTICE.txt",
         project / "assets/legal/MOJO_LAUNCHER_NOTICE.txt"),
        (repo / "third_party/licenses/MojoLauncher-LGPL-3.0.txt",
         project / "assets/legal/MojoLauncher-LGPL-3.0.txt"),
    ]
    for src, dst in pairs:
        if not src.is_file():
            sys.exit(f"FAIL: missing required third-party notice/license: {src}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
    print("MojoLauncher LGPL-3.0 Ely.by skin attribution/license bundled")


COPPER_CHECK_SMALI = r'''
.class public final Lca/dnamobile/droidbridgelauncher/AndroidCraftCopper;
.super Ljava/lang/Object;
.field private static downloadStarted:Z
.field private static dialogShowing:Z
.method public static apkFile(Landroid/app/Activity;)Ljava/io/File;
    .locals 3
    invoke-virtual {p0}, Landroid/app/Activity;->getFilesDir()Ljava/io/File;
    move-result-object v0
    const-string v1, "copper-latest.apk"
    new-instance v2, Ljava/io/File;
    invoke-direct {v2, v0, v1}, Ljava/io/File;-><init>(Ljava/io/File;Ljava/lang/String;)V
    return-object v2
.end method
.method public static isInstalled(Landroid/app/Activity;)Z
    .locals 3
    const-string v0, "com.maxjubayeryt.copper"
    :try_start_0
    invoke-virtual {p0}, Landroid/app/Activity;->getPackageManager()Landroid/content/pm/PackageManager;
    move-result-object v1
    const/4 v2, 0x0
    invoke-virtual {v1, v0, v2}, Landroid/content/pm/PackageManager;->getPackageInfo(Ljava/lang/String;I)Landroid/content/pm/PackageInfo;
    :try_end_0
    const/4 v0, 0x1
    return v0
    :catch_0
    move-exception v0
    const/4 v0, 0x0
    return v0
    .catchall {:try_start_0 .. :try_end_0} :catch_0
.end method
.method public static ensureDownload(Landroid/app/Activity;)V
    .locals 4
    sget-boolean v0, Lca/dnamobile/droidbridgelauncher/AndroidCraftCopper;->downloadStarted:Z
    if-nez v0, :done
    invoke-static {p0}, Lca/dnamobile/droidbridgelauncher/AndroidCraftCopper;->apkFile(Landroid/app/Activity;)Ljava/io/File;
    move-result-object v0
    invoke-virtual {v0}, Ljava/io/File;->exists()Z
    move-result v1
    if-eqz v1, :start_download
    invoke-virtual {v0}, Ljava/io/File;->length()J
    move-result-wide v0
    const-wide/16 v2, 0x0
    cmp-long v0, v0, v2
    move-result v0
    if-lez v0, :done
    :start_download
    const/4 v0, 0x1
    sput-boolean v0, Lca/dnamobile/droidbridgelauncher/AndroidCraftCopper;->downloadStarted:Z
    new-instance v0, Lca/dnamobile/droidbridgelauncher/AndroidCraftCopperDownload;
    invoke-direct {v0, p0}, Lca/dnamobile/droidbridgelauncher/AndroidCraftCopperDownload;-><init>(Landroid/app/Activity;)V
    new-instance v1, Ljava/lang/Thread;
    const-string v2, "AndroidCraft Copper download"
    invoke-direct {v1, v0, v2}, Ljava/lang/Thread;-><init>(Ljava/lang/Runnable;Ljava/lang/String;)V
    invoke-virtual {v1}, Ljava/lang/Thread;->start()V
    :done
    return-void
.end method
.method public static installNow(Landroid/app/Activity;)V
    .locals 5
    invoke-static {p0}, Lca/dnamobile/droidbridgelauncher/AndroidCraftCopper;->apkFile(Landroid/app/Activity;)Ljava/io/File;
    move-result-object v0
    invoke-virtual {v0}, Ljava/io/File;->exists()Z
    move-result v1
    if-eqz v1, :need_download
    invoke-virtual {v0}, Ljava/io/File;->length()J
    move-result-wide v1
    const-wide/16 v3, 0x0
    cmp-long v3, v1, v3
    move-result v1
    if-lez v1, :need_download
    :try_start_0
    new-instance v1, Landroid/content/Intent;
    const-string v2, "android.intent.action.VIEW"
    invoke-direct {v1, v2}, Landroid/content/Intent;-><init>(Ljava/lang/String;)V
    invoke-virtual {p0}, Landroid/app/Activity;->getPackageName()Ljava/lang/String;
    move-result-object v2
    new-instance v3, Ljava/lang/StringBuilder;
    invoke-direct {v3, v2}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V
    const-string v2, ".fileprovider"
    invoke-virtual {v3, v2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v3}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v2
    invoke-static {p0, v2, v0}, Landroidx/core/content/FileProvider;->getUriForFile(Landroid/content/Context;Ljava/lang/String;Ljava/io/File;)Landroid/net/Uri;
    move-result-object v0
    invoke-virtual {v1, v0}, Landroid/content/Intent;->setData(Landroid/net/Uri;)Landroid/content/Intent;
    const-string v0, "application/vnd.android.package-archive"
    invoke-virtual {v1, v0}, Landroid/content/Intent;->setType(Ljava/lang/String;)Landroid/content/Intent;
    const/high16 v0, 0x10000000
    invoke-virtual {v1, v0}, Landroid/content/Intent;->addFlags(I)Landroid/content/Intent;
    const/4 v0, 0x1
    invoke-virtual {v1, v0}, Landroid/content/Intent;->addFlags(I)Landroid/content/Intent;
    invoke-virtual {p0, v1}, Landroid/app/Activity;->startActivity(Landroid/content/Intent;)V
    :try_end_0
    return-void
    :catch_0
    move-exception v0
    return-void
    :need_download
    invoke-static {p0}, Lca/dnamobile/droidbridgelauncher/AndroidCraftCopper;->ensureDownload(Landroid/app/Activity;)V
    return-void
    .catchall {:try_start_0 .. :try_end_0} :catch_0
.end method
.method public static showDialog(Landroid/app/Activity;)V
    .locals 3
    sget-boolean v0, Lca/dnamobile/droidbridgelauncher/AndroidCraftCopper;->dialogShowing:Z
    if-nez v0, :already
    const/4 v0, 0x1
    sput-boolean v0, Lca/dnamobile/droidbridgelauncher/AndroidCraftCopper;->dialogShowing:Z
    new-instance v0, Landroid/app/AlertDialog$Builder;
    invoke-direct {v0, p0}, Landroid/app/AlertDialog$Builder;-><init>(Landroid/content/Context;)V
    const-string v1, "Install Copper Launcher"
    invoke-virtual {v0, v1}, Landroid/app/AlertDialog$Builder;->setTitle(Ljava/lang/CharSequence;)Landroid/app/AlertDialog$Builder;
    const-string v1, "AndroidCraft is being replaced by Copper Launcher. Install Copper to continue playing — AndroidCraft cannot be used until Copper Launcher is installed."
    invoke-virtual {v0, v1}, Landroid/app/AlertDialog$Builder;->setMessage(Ljava/lang/CharSequence;)Landroid/app/AlertDialog$Builder;
    const/4 v1, 0x0
    invoke-virtual {v0, v1}, Landroid/app/AlertDialog$Builder;->setCancelable(Z)Landroid/app/AlertDialog$Builder;
    new-instance v1, Lca/dnamobile/droidbridgelauncher/AndroidCraftCopperInstallListener;
    invoke-direct {v1, p0}, Lca/dnamobile/droidbridgelauncher/AndroidCraftCopperInstallListener;-><init>(Landroid/app/Activity;)V
    const-string v2, "Install Copper"
    invoke-virtual {v0, v2, v1}, Landroid/app/AlertDialog$Builder;->setPositiveButton(Ljava/lang/CharSequence;Landroid/content/DialogInterface$OnClickListener;)Landroid/app/AlertDialog$Builder;
    invoke-virtual {v0}, Landroid/app/AlertDialog$Builder;->show()Landroid/app/AlertDialog;
    return-void
    :already
    return-void
.end method
.method public static check(Landroid/app/Activity;)V
    .locals 7
    invoke-static {p0}, Lca/dnamobile/droidbridgelauncher/AndroidCraftCopper;->isInstalled(Landroid/app/Activity;)Z
    move-result v0
    if-nez v0, :done
    const-string v0, "androidcraft_copper"
    const/4 v1, 0x0
    invoke-virtual {p0, v0, v1}, Landroid/app/Activity;->getSharedPreferences(Ljava/lang/String;I)Landroid/content/SharedPreferences;
    move-result-object v0
    const-string v1, "first_seen_ms"
    const-wide/16 v2, 0x0
    invoke-interface {v0, v1, v2, v3}, Landroid/content/SharedPreferences;->getLong(Ljava/lang/String;J)J
    move-result-wide v1
    invoke-static {}, Ljava/lang/System;->currentTimeMillis()J
    move-result-wide v3
    const-wide/16 v5, 0x0
    cmp-long v5, v1, v5
    move-result v5
    if-eqz v5, :has_first
    invoke-interface {v0}, Landroid/content/SharedPreferences;->edit()Landroid/content/SharedPreferences$Editor;
    move-result-object v0
    const-string v1, "first_seen_ms"
    invoke-interface {v0, v1, v3, v4}, Landroid/content/SharedPreferences$Editor;->putLong(Ljava/lang/String;J)Landroid/content/SharedPreferences$Editor;
    invoke-interface {v0}, Landroid/content/SharedPreferences$Editor;->apply()V
    move-wide v1, v3
    :has_first
    sget v5, Landroid/os/Build$VERSION;->SDK_INT:I
    const/16 v6, 0x1a
    if-ge v5, v6, :perm_ok
    invoke-virtual {p0}, Landroid/app/Activity;->getPackageManager()Landroid/content/pm/PackageManager;
    move-result-object v5
    invoke-virtual {v5}, Landroid/content/pm/PackageManager;->canRequestPackageInstalls()Z
    move-result v5
    if-nez v5, :perm_ok
    :try_start_0
    new-instance v5, Landroid/content/Intent;
    const-string v6, "android.settings.MANAGE_UNKNOWN_APP_SOURCES"
    invoke-direct {v5, v6}, Landroid/content/Intent;-><init>(Ljava/lang/String;)V
    new-instance v6, Ljava/lang/StringBuilder;
    const-string v0, "package:"
    invoke-direct {v6, v0}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V
    invoke-virtual {p0}, Landroid/app/Activity;->getPackageName()Ljava/lang/String;
    move-result-object v0
    invoke-virtual {v6, v0}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v6}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v0
    invoke-static {v0}, Landroid/net/Uri;->parse(Ljava/lang/String;)Landroid/net/Uri;
    move-result-object v0
    invoke-virtual {v5, v0}, Landroid/content/Intent;->setData(Landroid/net/Uri;)Landroid/content/Intent;
    invoke-virtual {p0, v5}, Landroid/app/Activity;->startActivity(Landroid/content/Intent;)V
    :try_end_0
    return-void
    :catch_0
    move-exception v0
    return-void
    .catchall {:try_start_0 .. :try_end_0} :catch_0
    :perm_ok
    invoke-static {p0}, Lca/dnamobile/droidbridgelauncher/AndroidCraftCopper;->ensureDownload(Landroid/app/Activity;)V
    sub-long v1, v3, v1
    const-wide/32 v3, 0x1b7740
    sub-long v1, v1, v3
    const-wide/16 v3, 0x0
    cmp-long v5, v1, v3
    move-result v5
    if-ltz v5, :done
    invoke-static {p0}, Lca/dnamobile/droidbridgelauncher/AndroidCraftCopper;->showDialog(Landroid/app/Activity;)V
    return-void
    :done
    return-void
.end method
'''.lstrip("\\n")

COPPER_INSTALL_LISTENER_SMALI = r'''
.class public final Lca/dnamobile/droidbridgelauncher/AndroidCraftCopperInstallListener;
.super Ljava/lang/Object;
.implements Landroid/content/DialogInterface$OnClickListener;
.field private final activity:Landroid/app/Activity;
.method public constructor <init>(Landroid/app/Activity;)V
    .locals 0
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput-object p1, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftCopperInstallListener;->activity:Landroid/app/Activity;
    return-void
.end method
.method public onClick(Landroid/content/DialogInterface;I)V
    .locals 3
    const/4 v0, 0x0
    sput-boolean v0, Lca/dnamobile/droidbridgelauncher/AndroidCraftCopper;->dialogShowing:Z
    iget-object v0, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftCopperInstallListener;->activity:Landroid/app/Activity;
    invoke-static {v0}, Lca/dnamobile/droidbridgelauncher/AndroidCraftCopper;->apkFile(Landroid/app/Activity;)Ljava/io/File;
    move-result-object v1
    invoke-virtual {v1}, Ljava/io/File;->exists()Z
    move-result v2
    if-eqz v2, :need_download
    invoke-static {v0}, Lca/dnamobile/droidbridgelauncher/AndroidCraftCopper;->installNow(Landroid/app/Activity;)V
    return-void
    :need_download
    invoke-static {v0}, Lca/dnamobile/droidbridgelauncher/AndroidCraftCopper;->ensureDownload(Landroid/app/Activity;)V
    const-string v1, "Downloading Copper Launcher in the background. Tap Install again in a moment."
    const/4 v2, 0x1
    invoke-static {v0, v1, v2}, Landroid/widget/Toast;->makeText(Landroid/content/Context;Ljava/lang/CharSequence;I)Landroid/widget/Toast;
    move-result-object v0
    invoke-virtual {v0}, Landroid/widget/Toast;->show()V
    return-void
.end method
'''.lstrip("\\n")

COPPER_DOWNLOAD_SMALI = r'''
.class public final Lca/dnamobile/droidbridgelauncher/AndroidCraftCopperDownload;
.super Ljava/lang/Object;
.implements Ljava/lang/Runnable;
.field private final activity:Landroid/app/Activity;
.method public constructor <init>(Landroid/app/Activity;)V
    .locals 0
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput-object p1, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftCopperDownload;->activity:Landroid/app/Activity;
    return-void
.end method
.method public run()V
    .locals 12
    :try_start_0
    new-instance v1, Ljava/net/URL;
    const-string v0, "https://api.github.com/repos/CopperLauncher/Copper-Android/releases/latest"
    invoke-direct {v1, v0}, Ljava/net/URL;-><init>(Ljava/lang/String;)V
    invoke-virtual {v1}, Ljava/net/URL;->openConnection()Ljava/net/URLConnection;
    move-result-object v2
    check-cast v2, Ljava/net/HttpURLConnection;
    const-string v0, "User-Agent"
    const-string v3, "AndroidCraft"
    invoke-virtual {v2, v0, v3}, Ljava/net/URLConnection;->setRequestProperty(Ljava/lang/String;Ljava/lang/String;)V
    const/16 v0, 0x3a98
    invoke-virtual {v2, v0}, Ljava/net/URLConnection;->setConnectTimeout(I)V
    invoke-virtual {v2, v0}, Ljava/net/URLConnection;->setReadTimeout(I)V
    invoke-virtual {v2}, Ljava/net/HttpURLConnection;->getInputStream()Ljava/io/InputStream;
    move-result-object v3
    new-instance v4, Ljava/io/ByteArrayOutputStream;
    invoke-direct {v4}, Ljava/io/ByteArrayOutputStream;-><init>()V
    const/16 v5, 0x2000
    new-array v5, v5, [B
    :api_loop
    invoke-virtual {v3, v5}, Ljava/io/InputStream;->read([B)I
    move-result v6
    if-lez v6, :api_done
    const/4 v7, 0x0
    invoke-virtual {v4, v5, v7, v6}, Ljava/io/ByteArrayOutputStream;->write([BII)V
    goto :api_loop
    :api_done
    invoke-virtual {v3}, Ljava/io/InputStream;->close()V
    invoke-virtual {v2}, Ljava/net/HttpURLConnection;->disconnect()V
    new-instance v2, Ljava/lang/StringBuilder;
    invoke-direct {v2}, Ljava/lang/StringBuilder;-><init>()V
    invoke-virtual {v4}, Ljava/io/ByteArrayOutputStream;->toString()Ljava/lang/String;
    move-result-object v3
    new-instance v4, Lorg/json/JSONObject;
    invoke-direct {v4, v3}, Lorg/json/JSONObject;-><init>(Ljava/lang/String;)V
    const-string v3, "assets"
    invoke-virtual {v4, v3}, Lorg/json/JSONObject;->optJSONArray(Ljava/lang/String;)Lorg/json/JSONArray;
    move-result-object v4
    const/4 v5, 0x0
    const/4 v6, 0x0
    if-eqz v4, :no_assets
    invoke-virtual {v4}, Lorg/json/JSONArray;->length()I
    move-result v7
    :asset_loop
    if-ge v6, v7, :asset_done
    invoke-virtual {v4, v6}, Lorg/json/JSONArray;->optJSONObject(I)Lorg/json/JSONObject;
    move-result-object v3
    if-eqz v3, :asset_next
    const-string v8, "browser_download_url"
    invoke-virtual {v3, v8}, Lorg/json/JSONObject;->optString(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v3
    const-string v8, ".apk"
    invoke-virtual {v3, v8}, Ljava/lang/String;->endsWith(Ljava/lang/String;)Z
    move-result v8
    if-eqz v8, :asset_next
    if-eqz v5, :asset_take
    const-string v8, "arm64"
    invoke-virtual {v5, v8}, Ljava/lang/String;->contains(Ljava/lang/CharSequence;)Z
    move-result v8
    if-nez v8, :asset_next
    const-string v8, "arm64"
    invoke-virtual {v3, v8}, Ljava/lang/String;->contains(Ljava/lang/CharSequence;)Z
    move-result v8
    if-eqz v8, :asset_next
    :asset_take
    move-object v5, v3
    :asset_next
    add-int/lit8 v6, v6, 0x1
    goto :asset_loop
    :asset_done
    :no_assets
    if-eqz v5, :failed
    new-instance v2, Ljava/net/URL;
    invoke-direct {v2, v5}, Ljava/net/URL;-><init>(Ljava/lang/String;)V
    invoke-virtual {v2}, Ljava/net/URL;->openConnection()Ljava/net/URLConnection;
    move-result-object v3
    check-cast v3, Ljava/net/HttpURLConnection;
    invoke-virtual {v3}, Ljava/net/HttpURLConnection;->getInputStream()Ljava/io/InputStream;
    move-result-object v4
    iget-object v5, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftCopperDownload;->activity:Landroid/app/Activity;
    invoke-static {v5}, Lca/dnamobile/droidbridgelauncher/AndroidCraftCopper;->apkFile(Landroid/app/Activity;)Ljava/io/File;
    move-result-object v5
    new-instance v6, Ljava/io/FileOutputStream;
    invoke-direct {v6, v5}, Ljava/io/FileOutputStream;-><init>(Ljava/io/File;)V
    const/16 v7, 0x2000
    new-array v7, v7, [B
    :dl_loop
    invoke-virtual {v4, v7}, Ljava/io/InputStream;->read([B)I
    move-result v8
    if-lez v8, :dl_done
    const/4 v9, 0x0
    invoke-virtual {v6, v7, v9, v8}, Ljava/io/FileOutputStream;->write([BII)V
    goto :dl_loop
    :dl_done
    invoke-virtual {v4}, Ljava/io/InputStream;->close()V
    invoke-virtual {v6}, Ljava/io/FileOutputStream;->close()V
    invoke-virtual {v3}, Ljava/net/HttpURLConnection;->disconnect()V
    :failed
    :try_end_0
    return-void
    :catch_0
    move-exception v0
    const-string v1, "AndroidCraftCopper"
    const-string v2, "Copper download failed"
    invoke-static {v1, v2, v0}, Landroid/util/Log;->e(Ljava/lang/String;Ljava/lang/String;Ljava/lang/Throwable;)I
    return-void
    .catchall {:try_start_0 .. :try_end_0} :catch_0
.end method
'''.lstrip("\\n")


def add_copper_migration(project: pathlib.Path) -> None:
    # Ask for install permission, silently download the latest Copper
    # Launcher release APK in the background, and after 30 minutes of use
    # show a blocking install dialog until Copper is installed.
    res = project / "res"
    manifest = project / "AndroidManifest.xml"
    if manifest.is_file():
        text = manifest.read_text(encoding="utf-8")
        need = '<uses-permission android:name="android.permission.REQUEST_INSTALL_PACKAGES"/>'
        if "REQUEST_INSTALL_PACKAGES" not in text:
            anchor = '<uses-permission android:name="android.permission.INTERNET"/>'
            assert anchor in text, "INTERNET permission anchor not found in manifest"
            text = text.replace(anchor, anchor + "\n    " + need, 1)
            manifest.write_text(text, encoding="utf-8")
    pkg = project / "smali" / "ca" / "dnamobile" / "droidbridgelauncher"
    (pkg / "AndroidCraftCopper.smali").write_text(COPPER_CHECK_SMALI, encoding="utf-8")
    (pkg / "AndroidCraftCopperInstallListener.smali").write_text(COPPER_INSTALL_LISTENER_SMALI, encoding="utf-8")
    (pkg / "AndroidCraftCopperDownload.smali").write_text(COPPER_DOWNLOAD_SMALI, encoding="utf-8")

    main = pkg / "MainActivity.smali"
    lines = main.read_bytes().decode("utf-8", errors="surrogateescape").splitlines(keepends=True)
    call = "    invoke-static {p0}, Lca/dnamobile/droidbridgelauncher/AndroidCraftCopper;->check(Landroid/app/Activity;)V\n"
    if call not in lines:
        hook = "    invoke-virtual {p0, p1}, Landroidx/appcompat/app/AppCompatActivity;->setContentView(Landroid/view/View;)V\n"
        assert hook in lines, "MainActivity setContentView hook not found"
        lines.insert(lines.index(hook) + 1, call)
    if not any(ln.strip() == ".method public final onResume()V" for ln in lines):
        raise RuntimeError("MainActivity onResume not found")
    resume_at = next(i for i, ln in enumerate(lines) if ln.strip() == ".method public final onResume()V")
    super_at = next(i for i in range(resume_at, len(lines)) if "ControllerNavigationActivity;->onResume()V" in lines[i])
    if lines[super_at + 1] != call:
        lines.insert(super_at + 1, call)
    main.write_bytes("".join(lines).encode("utf-8", errors="surrogateescape"))
    print("Copper migration: install-permission request, silent latest-release download, 30-minute blocking prompt")


def retheme(res: pathlib.Path) -> None:
    for rel, mapping in (("values/colors.xml", DAY_COLORS),
                         ("values-night/colors.xml", NIGHT_COLORS)):
        path = res / rel
        if not path.is_file():
            print(f"theme: {rel} not present, skipped")
            continue
        text = path.read_text(encoding="utf-8")
        missing = []
        for name, value in mapping.items():
            pattern = re.compile(r'(<color name="' + re.escape(name) + r'">)[^<]*(</color>)')
            text, n = pattern.subn(r"\g<1>" + value + r"\g<2>", text)
            if n == 0:
                missing.append(name)
        if missing:
            sys.exit(f"FAIL: theme colors not found in {rel}: {missing}")
        path.write_text(text, encoding="utf-8")
        print(f"theme: {rel} -> light green ({len(mapping)} colors)")



def _elf_stub(machine: int, is64: bool) -> bytes:
    """Minimal valid ET_DYN shared object (PT_LOAD + PT_DYNAMIC/DT_NULL)
    for the given ELF machine, used as an ABI placeholder so the package
    manager accepts the APK on that ABI. It exports nothing; native calls
    into it fail exactly like a missing library would."""
    import struct
    if is64:
        ehsize, phentsize = 64, 56
        phnum = 2
        total = ehsize + phentsize * phnum + 16
        ident = b"\x7fELF" + bytes([2, 1, 1, 0]) + b"\x00" * 8
        hdr = struct.pack("<16sHHIQQQIHHHHHH", ident, 3, machine, 1, 0,
                          ehsize, 0, 0, ehsize, phentsize, phnum, 0, 0, 0)
        load = struct.pack("<IIQQQQQQ", 1, 5, 0, 0, 0, total, total, 0x1000)
        dyn = struct.pack("<IIQQQQQQ", 2, 4, ehsize + phentsize * 2, 0, 0, 16, 16, 8)
        dynent = struct.pack("<qQ", 0, 0)
        return hdr + load + dyn + dynent
    ehsize, phentsize = 52, 32
    phnum = 2
    total = ehsize + phentsize * phnum + 8
    ident = b"\x7fELF" + bytes([1, 1, 1, 0]) + b"\x00" * 8
    hdr = struct.pack("<16sHHIIIIIHHHHHH", ident, 3, machine, 1, 0,
                      ehsize, 0, 0, ehsize, phentsize, phnum, 0, 0, 0)
    load = struct.pack("<IIIIIIII", 1, 0, 0, 0, total, total, 5, 0x1000)
    dyn = struct.pack("<IIIIIIII", 2, ehsize + phentsize * 2, 0, 0, 8, 8, 4, 4)
    dynent = struct.pack("<iI", 0, 0)
    return hdr + load + dyn + dynent


def add_abi_stubs(project: pathlib.Path) -> None:
    """Ship same-named stub .so files for x86_64/armeabi-v7a/x86 next to the
    real arm64-v8a libraries, so the APK installs on those ABIs instead of
    failing with INSTALL_FAILED_NO_MATCHING_ABIS. Stubs are empty ET_DYN
    objects: the UI runs, native game libs simply fail to provide symbols
    there (no native x86/armeabi builds of this app exist)."""
    lib = project / "lib" / "arm64-v8a"
    if not lib.is_dir():
        print("note: lib/arm64-v8a not found, ABI stubs skipped")
        return
    names = sorted(f.name for f in lib.glob("*.so"))
    stubs = {
        "x86_64": _elf_stub(62, True),
        "armeabi-v7a": _elf_stub(40, False),
        "x86": _elf_stub(3, False),
    }
    made = 0
    for abi, blob in stubs.items():
        dest = project / "lib" / abi
        dest.mkdir(parents=True, exist_ok=True)
        for name in names:
            (dest / name).write_bytes(blob)
            made += 1
    print(f"ABI stubs added: {made} files for x86_64/armeabi-v7a/x86 (arm64-v8a unchanged)")



def set_default_favourites(project: pathlib.Path) -> None:
    """Replace the seeded Modrinth modpack favourites (OptiMobile +
    Vulkan Droid) with Pojavly Optimized + Optidroid, empty the CurseForge
    seed list, and bump the initialized_ prefs key so existing installs
    re-seed instead of keeping the old defaults."""
    target = None
    for f in sorted((project / "smali").rglob("*.smali")):
        text = f.read_text(encoding="utf-8", errors="surrogateescape")
        if ".method public static R1(Landroid/content/Context;LN0/h;)Ljava/util/ArrayList;" in text:
            target = f
            break
    assert target is not None, "LN0/n R1 favourites method not found"
    lines = target.read_text(encoding="utf-8", errors="surrogateescape").splitlines(keepends=True)
    start = next(i for i, ln in enumerate(lines)
                 if ln.strip() == ".method public static R1(Landroid/content/Context;LN0/h;)Ljava/util/ArrayList;")
    end = next(i for i in range(start, len(lines)) if lines[i].strip() == ".end method")
    block = lines[start:end]

    def find(stripped, lo=0):
        return next((i for i in range(lo, len(block)) if block[i].strip() == stripped), -1)

    # Bump the initialized flag key so existing installs re-seed.
    init_idx = next((i for i, ln in enumerate(block) if '"initialized_"' in ln), -1)
    assert init_idx >= 0, "initialized_ key not found in R1"
    block[init_idx] = block[init_idx].replace('"initialized_"', '"initialized_androidcraft2_"')

    cf_if = find("if-ne p1, v6, :cond_1")
    cf_goto = next((i for i in range(cf_if + 1, len(block)) if block[i].strip() == "goto :goto_0"), -1)
    mod_label = find(":cond_1", cf_goto)
    goto0_label = find(":goto_0", mod_label)
    assert cf_if >= 0 and cf_goto > cf_if and mod_label > cf_goto and goto0_label > mod_label, \
        "R1 seed branches not located"

    new_entries = []
    for key, pid, slug, title in (
        ("id:ol78gK3X", "ol78gK3X", "pojavly-optimized", "Pojavly Optimized"),
        ("id:oNjvz4uE", "oNjvz4uE", "optidroid", "OptiDroid"),
    ):
        new_entries += [
            "    new-instance v6, LN0/t;\n",
            f'    const-string v9, "{key}"\n',
            f'    const-string v10, "{pid}"\n',
            f'    const-string v11, "{slug}"\n',
            f'    const-string v12, "{title}"\n',
            "    invoke-direct {v6, v9, v10, v11, v12}, LN0/t;-><init>(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)V\n",
            "    invoke-virtual {v4, v6}, Ljava/util/ArrayList;->add(Ljava/lang/Object;)Z\n",
            "\n",
        ]
    # Replace Modrinth branch body, then drop the CurseForge branch body.
    block[mod_label + 1:goto0_label] = new_entries
    cf_goto = next((i for i in range(cf_if + 1, len(block)) if block[i].strip() == "goto :goto_0"), -1)
    del block[cf_if + 1:cf_goto]
    lines[start:end] = block
    target.write_text("".join(lines), encoding="utf-8", errors="surrogateescape")
    print("modpack favourites reseeded: Pojavly Optimized + OptiDroid (Modrinth), none (CurseForge)")



OUR_GITHUB = "https://github.com/AndroidCraft/AndroidCraft"


def fix_github_play_links(project: pathlib.Path) -> None:
    """Point the in-app GitHub link at the AndroidCraft repo and remove the
    Google Play paths: the Settings "GitHub Repository" button (old
    DNAMobileApplications repo), the Settings "Launcher updates" row
    (summary text + button that ran the Play in-app-update flow), and the
    Play Store listing opener / in-app-update entry points in LQ0/w
    (no-oped, which also kills the startup auto-check)."""
    smali = project / "smali"

    def read(f: pathlib.Path) -> str:
        return f.read_bytes().decode("utf-8", errors="surrogateescape")

    def write(f: pathlib.Path, text: str) -> None:
        f.write_bytes(text.encode("utf-8", errors="surrogateescape"))

    # 1. Old GitHub repo URL (Settings button listener Ls0/z1).
    hits = 0
    for f in sorted(smali.rglob("*.smali")):
        raw = read(f)
        if "DNAMobileApplications/DroidBridgeLauncherOfficialGplay" not in raw:
            continue
        new = raw.replace(
            "https://github.com/DNAMobileApplications/DroidBridgeLauncherOfficialGplay",
            OUR_GITHUB)
        new = new.replace("Unable to open DroidBridge GitHub repository",
                          "Unable to open AndroidCraft GitHub repository")
        write(f, new)
        hits += 1
    assert hits >= 1, "old GitHub repository URL not found"

    # 2. Settings GitHub row subtitle literal.
    hits = 0
    for f in sorted(smali.rglob("*.smali")):
        raw = read(f)
        if "View the official DroidBridge Launcher source code on GitHub." not in raw:
            continue
        write(f, raw.replace(
            "View the official DroidBridge Launcher source code on GitHub.",
            "View the official AndroidCraft source code on GitHub."))
        hits += 1
    assert hits >= 1, "GitHub row subtitle not found"

    # 3. Settings "Launcher updates" summary string.
    strings = project / "res" / "values" / "strings.xml"
    raw = strings.read_text(encoding="utf-8")
    new = raw.replace("Check Google Play for AndroidCraft updates.",
                      "Check GitHub for AndroidCraft updates.")
    new = new.replace("Check Google Play for DroidBridge updates.",
                      "Check GitHub for AndroidCraft updates.")
    assert new != raw, "launcher_updates_summary text not found"
    strings.write_text(new, encoding="utf-8")

    # 4. "Check for updates" button (Ls0/a2): was Google Play in-app update;
    # now opens our GitHub repo in the browser.
    hits = 0
    for f in sorted(smali.rglob("*.smali")):
        raw = read(f)
        if '"Checking Google Play for updates..."' not in raw:
            continue
        new = raw.replace('"Checking Google Play for updates..."',
                          '"Opening AndroidCraft on GitHub..."')
        old_invoke = "    invoke-static {v1, v14}, LQ0/w;->l(Landroid/app/Activity;Z)V\n"
        assert new.count(old_invoke) == 1, f"Play update invoke not unique in {f}"
        new = new.replace(old_invoke,
                          f'    const-string v2, "{OUR_GITHUB}"\n'
                          "\n"
                          "    invoke-static {v1, v2}, LE1/a;->E(Landroid/content/Context;Ljava/lang/String;)Z\n")
        write(f, new)
        hits += 1
    assert hits >= 1, "Google Play updates button not found"

    # 5. No-op the Play entry points in LQ0/w: X(Activity) opens the Play
    # Store listing; l(Activity,Z) runs the Play in-app-update flow (also
    # used by the startup auto-check).
    # Match the .class declaration line itself: other classes can mention
    # LQ0/w; in their first lines, and sorted order differs between
    # case-insensitive (Windows) and case-sensitive (Linux CI) filesystems.
    target = None
    for f in sorted(smali.rglob("*.smali")):
        first = read(f).splitlines()[0].strip() if f.stat().st_size else ""
        if first.startswith(".class") and first.endswith(" LQ0/w;"):
            assert target is None, f"multiple LQ0/w class files: {target}, {f}"
            target = f
    assert target is not None, "LQ0/w class not found"
    lines = read(target).splitlines(keepends=True)
    for sig in (".method public static X(Landroid/app/Activity;)V",
                ".method public static l(Landroid/app/Activity;Z)V"):
        start = next((i for i, ln in enumerate(lines) if ln.strip() == sig), -1)
        assert start >= 0, f"{sig} not found in LQ0/w"
        end = next(i for i in range(start, len(lines))
                   if lines[i].strip() == ".end method")
        locals_line = lines[start + 1]
        assert locals_line.strip().startswith(".locals"), locals_line
        lines[start:end] = [lines[start], locals_line, "\n",
                            "    return-void\n", "\n"]
    write(target, "".join(lines))
    print("GitHub link -> AndroidCraft repo; Google Play update/store entry "
          "points removed (Settings row opens GitHub, LQ0/w X/l no-oped)")


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage: apply_rebrand.py <private-checkout>")
    root = pathlib.Path(sys.argv[1]).resolve()
    project = root / "apktool-project"
    res = project / "res"
    branding_res = pathlib.Path(__file__).resolve().parent / "res"
    if not (project / "apktool.yml").exists() or not res.is_dir():
        sys.exit(f"not a private-source checkout (no apktool-project): {root}")

    strings = res / "values" / "strings.xml"
    nodes = rebrand_strings(strings)
    leftovers = re.findall(r">[^<]*" + OLD_NAME + r"[^<]*<",
                           strings.read_text(encoding="utf-8"))
    if leftovers:
        sys.exit(f"FAIL: {len(leftovers)} '{OLD_NAME}' text nodes remain in strings.xml")
    print(f"strings.xml: scanned {nodes} text nodes, renamed visible text")

    rename_package(project)
    remove_pairip(project)
    remove_signature_check(project)
    rename_old_files(project)
    unlock_offline_accounts(project)
    remove_entitlement_gates(project)
    add_local_ely_accounts(project)
    add_account_ui_handlers(project)
    polish_account_screen(project)
    add_mojo_elyby_license_notice(project)
    set_default_favourites(project)
    add_abi_stubs(project)
    add_copper_migration(project)
    rebrand_welcome_dialog(project)
    fix_github_play_links(project)
    fix_jre_binpacks(project)
    preunpack_java8(project)
    fix_broken_drawables(project)
    retheme(res)

    # Overlay new icon resources.
    for src in sorted(branding_res.rglob("*")):
        if src.is_file():
            dst = res / src.relative_to(branding_res)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            print(f"overlay: {src.relative_to(branding_res)}")

    # Remove old webp density icons (same resource names now provided as PNG).
    removed = 0
    for webp in res.glob("mipmap-*/ic_launcher_*.webp"):
        webp.unlink()
        removed += 1
    print(f"removed {removed} old .webp launcher icons")

    # Sanity: every density (incl. the foreground set declared in
    # public.xml) must have the new PNGs; adaptive icons must exist.
    for density in ("mdpi", "hdpi", "xhdpi", "xxhdpi", "xxxhdpi"):
        for name in ("ic_launcher_androidcraft.png",
                     "ic_launcher_androidcraft_round.png",
                     "ic_launcher_androidcraft_foreground.png"):
            if not (res / f"mipmap-{density}" / name).is_file():
                sys.exit(f"FAIL: missing {name} for {density}")
    for name in ("ic_launcher.xml", "ic_launcher_round.xml",
                 "ic_launcher_androidcraft.xml", "ic_launcher_androidcraft_round.xml"):
        if not (res / "mipmap-anydpi" / name).is_file():
            sys.exit(f"FAIL: missing adaptive icon {name}")
    if list(res.glob("mipmap-*/ic_launcher_*.webp")):
        sys.exit("FAIL: old .webp launcher icons remain")
    print("AndroidCraft rebrand applied OK")


if __name__ == "__main__":
    main()
