#!/usr/bin/env python3
"""Apply the AndroidCraft rebrand to a checkout of the private source repo.

Run in CI after the patches in patches/ are applied:
    python3 branding/apply_rebrand.py <path-to-private-checkout>

What it does:
  1. Strings: every user-visible old-name string in res/values/strings.xml
     becomes "AndroidCraft" (text content only; resource names/IDs untouched).
  2. File names: res/asset files whose names contained the old name are
     renamed to androidcraft names (resource references in res XML,
     public.xml — IDs unchanged — the manifest, apktool.yml and smali string
     literals are updated to match). Native .so files and smali *class*
     file names are not renamed (see 3): the .so files reference each other
     by filename (SONAME/DT_NEEDED/dlopen), and class names are referenced
     by type descriptors throughout the dex.
  3. Package: the app package becomes com.androidcraft.launch everywhere it
     is referenced as a *package/string* — manifest package attribute,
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
        "Microsoft accounts work for online play. Offline accounts (addable "
        "without signing in) can use custom skins, including Ely.by skins.",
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
    check failed — not signed by DNA Mobile Applications"). The single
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
    attribute or child tag") — e.g. SwitchMaterial in the launch screen.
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
    sigs = [
        ".method public static M(Landroid/content/Context;Ljava/lang/String;)V",
        ".method public static N(Landroid/content/Context;Lw0/a;)V",
    ]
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
                i += 1
                if i < len(lines) and lines[i].strip().startswith(".locals"):
                    out.append(lines[i])
                    _ = i
                    i += 1
                out.append("    return-void\n")
                patched += 1
                continue
            i += 1
        f.write_bytes("".join(out).encode("utf-8", errors="surrogateescape"))
    assert patched == 2, f"expected M+N entitlement gates patched, got {patched}"
    print("Microsoft entitlement gates removed: LL0/h;->M/N now return immediately")


ACCOUNT_LISTENER_SMALI = r'''
.class public Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountListener;
.super Ljava/lang/Object;
.source "AndroidCraftAccountListener.java"
.implements Landroid/view/View$OnClickListener;

.field private final activity:Landroid/app/Activity;

.method public constructor <init>(Landroid/app/Activity;)V
    .locals 1
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput-object p1, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountListener;->activity:Landroid/app/Activity;
    return-void
.end method

.method public onClick(Landroid/view/View;)V
    .locals 5
    iget-object v0, p0, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountListener;->activity:Landroid/app/Activity;
    new-instance v1, Landroid/widget/EditText;
    invoke-direct {v1, v0}, Landroid/widget/EditText;-><init>(Landroid/content/Context;)V
    const-string v2, "Username (3-16 letters, numbers, underscores)"
    invoke-virtual {v1, v2}, Landroid/widget/EditText;->setHint(Ljava/lang/CharSequence;)V
    new-instance v2, Landroid/app/AlertDialog$Builder;
    invoke-direct {v2, v0}, Landroid/app/AlertDialog$Builder;-><init>(Landroid/content/Context;)V
    const-string v3, "Add account without Microsoft sign-in"
    invoke-virtual {v2, v3}, Landroid/app/AlertDialog$Builder;->setTitle(Ljava/lang/CharSequence;)Landroid/app/AlertDialog$Builder;
    invoke-virtual {v2, v1}, Landroid/app/AlertDialog$Builder;->setView(Landroid/view/View;)Landroid/app/AlertDialog$Builder;
    new-instance v3, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSaveListener;
    const/4 v4, 0x0
    invoke-direct {v3, v0, v1, v4}, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSaveListener;-><init>(Landroid/app/Activity;Landroid/widget/EditText;Z)V
    const-string v4, "Add local account"
    invoke-virtual {v2, v4, v3}, Landroid/app/AlertDialog$Builder;->setPositiveButton(Ljava/lang/CharSequence;Landroid/content/DialogInterface$OnClickListener;)Landroid/app/AlertDialog$Builder;
    new-instance v3, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSaveListener;
    const/4 v4, 0x1
    invoke-direct {v3, v0, v1, v4}, Lca/dnamobile/droidbridgelauncher/AndroidCraftAccountSaveListener;-><init>(Landroid/app/Activity;Landroid/widget/EditText;Z)V
    const-string v4, "Add Ely.by account"
    invoke-virtual {v2, v4, v3}, Landroid/app/AlertDialog$Builder;->setNeutralButton(Ljava/lang/CharSequence;Landroid/content/DialogInterface$OnClickListener;)Landroid/app/AlertDialog$Builder;
    const-string v3, "Cancel"
    const/4 v4, 0x0
    invoke-virtual {v2, v3, v4}, Landroid/app/AlertDialog$Builder;->setNegativeButton(Ljava/lang/CharSequence;Landroid/content/DialogInterface$OnClickListener;)Landroid/app/AlertDialog$Builder;
    invoke-virtual {v2}, Landroid/app/AlertDialog$Builder;->show()Landroid/app/AlertDialog;
    return-void
.end method
'''.lstrip("\n")

# (key, value-register) pairs written into the saved account JSON;
# value "name"=v1 (username), "uuid"=v2, "empty"="", "none"="none".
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
    invoke-interface {{v4}}, Landroid/content/SharedPreferences;->edit()Landroid/content/SharedPreferences$Editor;
    move-result-object v4
    invoke-virtual {{v3}}, Lorg/json/JSONObject;->toString()Ljava/lang/String;
    move-result-object v3
    const-string v5, "active_account_json"
    invoke-interface {{v4, v5, v3}}, Landroid/content/SharedPreferences$Editor;->putString(Ljava/lang/String;Ljava/lang/String;)Landroid/content/SharedPreferences$Editor;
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

    # 3) Let the existing launch builder use its OfflinePlayer branch when
    # the active account is offline; keep its Microsoft validation/token path
    # unchanged for Microsoft accounts.
    builder = smali_dir / "J0" / "z.smali"
    if builder.is_file():
        btext = builder.read_text(encoding="utf-8", errors="surrogateescape")
        old_gate = ("    invoke-virtual {v0}, LJ0/z;->Q()Z\n\n"
                    "    move-result v6\n\n"
                    "    if-eqz v6, :cond_c")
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
                    "    goto :cond_0")
        if old_gate in btext:
            builder.write_text(btext.replace(old_gate, new_gate, 1), encoding="utf-8", errors="surrogateescape")
        else:
            raise RuntimeError("could not find Java launch-builder Microsoft-only guard in J0/z.smali")
    else:
        print("note: J0/z.smali not present on this platform; CI case-sensitive checkout will apply offline launch guard")

    # 4) Add two visible options directly below Microsoft sign-in in both
    # actual orientation-qualified settings layouts.
    for rel in ("layout-port/activity_launcher_settings.xml",
                "layout-land/activity_launcher_settings.xml"):
        layout = project / "res" / rel
        if not layout.is_file():
            continue
        ltext = layout.read_text(encoding="utf-8")
        if "buttonAndroidCraftOffline" in ltext:
            continue
        pos = ltext.find('android:id="@id/buttonSignIn"')
        assert pos >= 0, f"buttonSignIn not found in {rel}"
        end = ltext.find(" />", pos)
        assert end >= 0, f"buttonSignIn element end not found in {rel}"
        end += 3
        options = (
            '\n                            <com.google.android.material.button.MaterialButton '
            'android:id="@+id/buttonAndroidCraftOffline" '
            'android:layout_width="match_parent" android:layout_height="wrap_content" '
            'android:layout_marginTop="8dp" android:text="Offline account" '
            'android:onClick="onAndroidCraftOfflineClick" />'
            '\n                            <com.google.android.material.button.MaterialButton '
            'android:id="@+id/buttonAndroidCraftElyBy" '
            'android:layout_width="match_parent" android:layout_height="wrap_content" '
            'android:layout_marginTop="6dp" android:text="Ely.by sign-in" '
            'android:onClick="onAndroidCraftElyByClick" '
            'style="@style/Widget.Material3.Button.OutlinedButton" />'
        )
        layout.write_text(ltext[:end] + options + ltext[end:], encoding="utf-8")

    # 4) Listener classes for the dialog.
    pkg_dir = smali_dir / "ca" / "dnamobile" / "droidbridgelauncher"
    (pkg_dir / "AndroidCraftAccountSaveListener.smali").write_text(
        _account_save_smali(), encoding="utf-8")

    # 5) Activity callbacks for the two direct account choices.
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
    install time by executing the bundled arm64 bin/unpack200 — which fails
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
    rebrand_welcome_dialog(project)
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
