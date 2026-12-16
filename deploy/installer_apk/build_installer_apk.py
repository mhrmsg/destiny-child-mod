#!/usr/bin/env python3
"""
Build standalone all-in-one Android Installer APK (`dc-installer-v2.2.1.apk`) with:
- Auto-fetched open-source Wireless Debugging deps (libadb-android + spake2 + Google Conscrypt + BouncyCastle + AndroidX Annotation)
- Compiled HD adaptive launcher icons (`res/mipmap-*` & `res/drawable-nodpi`)
- Multi-dex (`classes*.dex`), 16 KB page-aligned native `.so` libs (`zipalign -f -P 16 4` for Android 15/16)
- Embedded unmodified `295.apk` (`ZIP_STORED`, preserves INCA AppGuard integrity)
- Formal Release V1 + V2 + V3 signature verification

Usage:
  python deploy/installer_apk/build_installer_apk.py \
      --game-apk ./destiny-child-2.9.5.apk \
      --ks ./release.jks --ks-alias dc_installer --ks-pass YOUR_PASS \
      --out ./deploy/dc-installer-v2.2.1.apk
"""
import argparse
import os
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEPLOY_DIR = HERE.parent
LIBS_DIR = HERE / "libs"
IS_WIN = os.name == "nt"

# Official Maven Central / Google Maven / JitPack open-source dependencies for Android 11-16 Wireless ADB
MAVEN_DEPS = [
    ("libadb-android-3.1.1.aar", "https://jitpack.io/com/github/MuntashirAkon/libadb-android/3.1.1/libadb-android-3.1.1.aar"),
    ("spake2-android-2.2.1.aar", "https://jitpack.io/com/github/MuntashirAkon/spake2-java/spake2-android/2.2.1/spake2-android-2.2.1.aar"),
    ("conscrypt-android-2.5.3.aar", "https://repo1.maven.org/maven2/org/conscrypt/conscrypt-android/2.5.3/conscrypt-android-2.5.3.aar"),
    ("bcprov-jdk15to18-1.81.jar", "https://repo1.maven.org/maven2/org/bouncycastle/bcprov-jdk15to18/1.81/bcprov-jdk15to18-1.81.jar"),
    ("annotation-1.9.1.jar", "https://dl.google.com/dl/android/maven2/androidx/annotation/annotation-jvm/1.9.1/annotation-jvm-1.9.1.jar"),
]


def ensure_deps(libs_dir: Path) -> tuple[list[Path], list[Path]]:
    libs_dir.mkdir(parents=True, exist_ok=True)
    for fname, url in MAVEN_DEPS:
        dst = libs_dir / fname
        if not dst.is_file() or dst.stat().st_size < 1024:
            print(f"[deps] Downloading {fname} ...", flush=True)
            req = urllib.request.Request(url, headers={"User-Agent": "dc-installer-builder/2.2"})
            with urllib.request.urlopen(req, timeout=60) as r:
                dst.write_bytes(r.read())
        if dst.suffix == ".aar":
            jar_out = libs_dir / (dst.stem + ".jar")
            if not jar_out.is_file() or jar_out.stat().st_size < 1024:
                with zipfile.ZipFile(dst, "r") as za:
                    jar_out.write_bytes(za.read("classes.jar"))
    jar_deps = sorted(libs_dir.glob("*.jar"))
    aar_deps = sorted(libs_dir.glob("*.aar"))
    assert jar_deps, f"No JAR dependencies found in {libs_dir}"
    return jar_deps, aar_deps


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
    ap = argparse.ArgumentParser(description="Build dc-installer v2.2.1 (Wireless ADB + Direct Os.chmod + 16 KB align)")
    ap.add_argument("--sdk", type=Path, default=None, help="Path to Android SDK root")
    ap.add_argument("--game-apk", type=Path, required=True, help="Path to unmodified destiny-child-2.9.5.apk")
    ap.add_argument("--ks", type=Path, required=True, help="Path to Android signing keystore (.jks / PKCS12)")
    ap.add_argument("--ks-alias", default=os.environ.get("DC_KS_ALIAS", "dc_installer"), help="Keystore alias")
    ap.add_argument("--ks-pass", default=os.environ.get("DC_KS_PASS", ""), help="Keystore password (or DC_KS_PASS env)")
    ap.add_argument("--out", type=Path, default=DEPLOY_DIR / "dc-installer-v2.2.1.apk", help="Output APK path")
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

    jar_deps, aar_deps = ensure_deps(LIBS_DIR)
    cp = os.pathsep.join([str(android_jar)] + [str(j) for j in jar_deps])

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

        # 1. Compile res/ -> res.zip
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

        # 3. Compile Java sources -> .class
        r1 = subprocess.run(
            ["javac", "--release", "8", "-encoding", "UTF-8", "-cp", cp, "-d", str(cls_dir), *java_files],
            capture_output=True,
        )
        if r1.returncode != 0:
            raise RuntimeError("javac failed:\n" + r1.stderr.decode("utf-8", errors="replace"))

        # 4. Bundle compiled classes into app_classes.jar (avoids Windows 8191-char CLI limit) & run d8
        app_jar = td_p / "app_classes.jar"
        with zipfile.ZipFile(app_jar, "w", compression=zipfile.ZIP_STORED) as zc:
            for p in sorted(cls_dir.rglob("*.class")):
                zc.write(p, p.relative_to(cls_dir).as_posix())
        d8_inputs = [str(app_jar)] + [str(j) for j in jar_deps]
        r2 = subprocess.run(
            [str(d8), "--min-api", "21", "--lib", str(android_jar), "--output", str(dex_dir), *d8_inputs],
            capture_output=True,
        )
        if r2.returncode != 0:
            raise RuntimeError("d8 failed:\n" + r2.stderr.decode("utf-8", errors="replace"))
        dex_files = sorted(dex_dir.glob("classes*.dex"))
        print(f"[d8] Generated {len(dex_files)} dex file(s): {[f.name for f in dex_files]}", flush=True)

        # 5. Assemble unaligned APK: resources + multi-dex + native JNI .so (ZIP_STORED) + unmodified 295.apk (ZIP_STORED)
        unaligned = td_p / "unaligned.apk"
        added_so = set()
        with zipfile.ZipFile(base_apk, "r") as zin, zipfile.ZipFile(unaligned, "w", allowZip64=False) as zout:
            for info in zin.infolist():
                zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
                zi.compress_type = (
                    zipfile.ZIP_STORED
                    if (info.filename == "resources.arsc" or info.filename.endswith(".png"))
                    else info.compress_type
                )
                zout.writestr(zi, zin.read(info.filename))

            for df in dex_files:
                zout.write(df, df.name, compress_type=zipfile.ZIP_DEFLATED)

            for aar in aar_deps:
                with zipfile.ZipFile(aar, "r") as za:
                    for n in za.namelist():
                        if n.startswith("jni/") and n.endswith(".so"):
                            arc = "lib/" + n[4:]
                            if arc not in added_so:
                                zi = zipfile.ZipInfo(arc)
                                zi.compress_type = zipfile.ZIP_STORED
                                zout.writestr(zi, za.read(n))
                                added_so.add(arc)

            zout.write(args.game_apk, "assets/destiny-child-2.9.5.apk", compress_type=zipfile.ZIP_STORED)
        print(f"[JNI] Packed {len(added_so)} native libs: {sorted(added_so)}", flush=True)

        # 6. 16 KB page-align (Android 15/16) & V1+V2+V3 Release sign & verify
        args.out.parent.mkdir(parents=True, exist_ok=True)
        if args.out.exists():
            args.out.unlink()
        subprocess.run([str(zipalign), "-f", "-P", "16", "4", str(unaligned), str(args.out)], check=True)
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
        print(f"[OK] Built & verified installer APK v2.2.1: {args.out} ({args.out.stat().st_size:,} bytes)")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)
