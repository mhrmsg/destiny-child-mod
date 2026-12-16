#!/usr/bin/env python3
"""
Build standalone all-in-one Android Installer APK (`dc-installer.apk` v2.0), compiling
HD adaptive launcher icons (`res/`), embedding unmodified `295.apk` (`ZIP_STORED`),
and signing with V1 + V2 + V3 Release signature.

Before running:
1. Replace `dc.example.com` and `res.example.com` in `src/com/dcmod/installer/InstallerActivity.java`
   with your own public game domain and Cloudflare R2 custom domain.
2. Provide your Android SDK path (`ANDROID_HOME` or `ANDROID_SDK_ROOT`), an unmodified `295.apk`,
   and a signing keystore (create one with `keytool -genkeypair -v -keystore release.jks ...`).

Usage:
  python deploy/installer_apk/build_installer_apk.py \
      --game-apk ./destiny-child-2.9.5.apk \
      --ks ./release.jks --ks-alias dc_installer --ks-pass YOUR_PASS \
      --out ./deploy/dc-installer.apk
"""
import argparse
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEPLOY_DIR = HERE.parent
IS_WIN = os.name == "nt"


def find_android_sdk(cli_sdk: Path | None) -> Path:
    candidates = []
    if cli_sdk:
        candidates.append(cli_sdk)
    for env_var in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        val = os.environ.get(env_var)
        if val:
            candidates.append(Path(val))
    if IS_WIN:
        local_app = os.environ.get("LOCALAPPDATA")
        if local_app:
            candidates.append(Path(local_app) / "Android" / "Sdk")
    else:
        candidates.append(Path.home() / "Android" / "Sdk")
        candidates.append(Path.home() / "Library" / "Android" / "sdk")

    for c in candidates:
        if c.is_dir() and (c / "build-tools").is_dir() and (c / "platforms").is_dir():
            return c
    raise RuntimeError("Android SDK not found. Set ANDROID_HOME / ANDROID_SDK_ROOT or pass --sdk.")


def pick_latest_subdir(parent: Path) -> Path:
    dirs = sorted((p for p in parent.iterdir() if p.is_dir()), key=lambda p: p.name, reverse=True)
    if not dirs:
        raise RuntimeError(f"No subdirectories found under {parent}")
    return dirs[0]


def tool_path(build_tools_dir: Path, name: str, batch_on_win: bool = False) -> Path:
    if IS_WIN:
        ext = ".bat" if batch_on_win else ".exe"
        p = build_tools_dir / (name + ext)
        if p.exists():
            return p
    return build_tools_dir / name


def main():
    ap = argparse.ArgumentParser(description="Build dc-installer.apk v2.0 with HD adaptive icons & V1+V2+V3 signature")
    ap.add_argument("--sdk", type=Path, default=None, help="Path to Android SDK root")
    ap.add_argument("--game-apk", type=Path, required=True, help="Path to unmodified destiny-child-2.9.5.apk")
    ap.add_argument("--ks", type=Path, required=True, help="Path to Android signing keystore (.jks / PKCS12)")
    ap.add_argument("--ks-alias", default=os.environ.get("DC_KS_ALIAS", "dc_installer"), help="Keystore alias")
    ap.add_argument("--ks-pass", default=os.environ.get("DC_KS_PASS", ""), help="Keystore password (or DC_KS_PASS env)")
    ap.add_argument("--out", type=Path, default=DEPLOY_DIR / "dc-installer.apk", help="Output APK path")
    args = ap.parse_args()

    assert args.game_apk.is_file(), f"Missing unmodified game APK: {args.game_apk}"
    assert args.ks.is_file(), f"Missing signing keystore: {args.ks}"
    assert args.ks_pass, "Keystore password required via --ks-pass or DC_KS_PASS env var."

    sdk = find_android_sdk(args.sdk)
    bt_dir = pick_latest_subdir(sdk / "build-tools")
    platform_dir = pick_latest_subdir(sdk / "platforms")
    android_jar = platform_dir / "android.jar"
    assert android_jar.is_file(), f"Missing android.jar at {android_jar}"

    aapt2 = tool_path(bt_dir, "aapt2")
    d8 = tool_path(bt_dir, "d8", batch_on_win=True)
    zipalign = tool_path(bt_dir, "zipalign")
    apksigner = tool_path(bt_dir, "apksigner", batch_on_win=True)

    manifest = HERE / "AndroidManifest.xml"
    res_dir = HERE / "res"
    java_files = sorted(str(p) for p in (HERE / "src").rglob("*.java"))
    assert java_files, f"No Java sources found under {HERE / 'src'}"

    with tempfile.TemporaryDirectory() as td:
        td_p = Path(td)
        cls_dir = td_p / "cls"
        dex_dir = td_p / "dex"
        cls_dir.mkdir()
        dex_dir.mkdir()

        # 1. Compile res/ if present -> res.zip
        link_inputs = []
        if res_dir.is_dir():
            res_zip = td_p / "res.zip"
            r0 = subprocess.run(
                [str(aapt2), "compile", "--dir", str(res_dir), "-o", str(res_zip)],
                capture_output=True,
            )
            if r0.returncode != 0:
                raise RuntimeError("aapt2 compile failed:\n" + r0.stderr.decode("utf-8", errors="replace"))
            link_inputs.append(str(res_zip))

        # 2. Link AndroidManifest.xml + compiled resources -> base.apk
        base_apk = td_p / "base.apk"
        r3 = subprocess.run(
            [str(aapt2), "link", "-o", str(base_apk), "-I", str(android_jar), "--manifest", str(manifest), *link_inputs],
            capture_output=True,
        )
        if r3.returncode != 0:
            raise RuntimeError("aapt2 link failed:\n" + r3.stderr.decode("utf-8", errors="replace"))

        # 3. Compile Java -> .class -> classes.dex
        r1 = subprocess.run(
            ["javac", "--release", "8", "-encoding", "UTF-8", "-cp", str(android_jar), "-d", str(cls_dir), *java_files],
            capture_output=True,
        )
        if r1.returncode != 0:
            raise RuntimeError("javac failed:\n" + r1.stderr.decode("utf-8", errors="replace"))

        classes = sorted(str(p) for p in cls_dir.rglob("*.class"))
        r2 = subprocess.run(
            [str(d8), "--min-api", "21", "--lib", str(android_jar), "--output", str(dex_dir), *classes],
            capture_output=True,
        )
        if r2.returncode != 0:
            raise RuntimeError("d8 failed:\n" + r2.stderr.decode("utf-8", errors="replace"))

        # 4. Assemble unaligned APK with classes.dex + embedded unmodified 295.apk (ZIP_STORED)
        unaligned = td_p / "unaligned.apk"
        with zipfile.ZipFile(base_apk, "r") as zin, zipfile.ZipFile(unaligned, "w") as zout:
            for info in zin.infolist():
                zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
                zi.compress_type = (
                    zipfile.ZIP_STORED
                    if (info.filename == "resources.arsc" or info.filename.endswith(".png"))
                    else info.compress_type
                )
                zout.writestr(zi, zin.read(info.filename))
            zout.write(dex_dir / "classes.dex", "classes.dex", compress_type=zipfile.ZIP_DEFLATED)
            zout.write(args.game_apk, "assets/destiny-child-2.9.5.apk", compress_type=zipfile.ZIP_STORED)

        # 5. zipalign & V1+V2+V3 Release sign & verify
        args.out.parent.mkdir(parents=True, exist_ok=True)
        if args.out.exists():
            args.out.unlink()
        subprocess.run([str(zipalign), "-f", "-p", "4", str(unaligned), str(args.out)], check=True)
        subprocess.run(
            [
                str(apksigner), "sign",
                "--v1-signing-enabled", "true",
                "--v2-signing-enabled", "true",
                "--v3-signing-enabled", "true",
                "--ks", str(args.ks),
                "--ks-key-alias", args.ks_alias,
                "--ks-pass", f"pass:{args.ks_pass}",
                "--key-pass", f"pass:{args.ks_pass}",
                str(args.out),
            ],
            check=True,
        )
        subprocess.run([str(apksigner), "verify", "--verbose", str(args.out)], check=True)
        print(f"[OK] Built & verified installer APK v2.0: {args.out} ({args.out.stat().st_size:,} bytes)")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)
