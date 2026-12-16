#!/usr/bin/env python3
"""
Pack clean Destiny Child 2.9.5 Mod client resources into 7 mobile-friendly ZIP parts
(every part < 2 GB so Android ZipInputStream never hits ZIP64 issues, and ~9.1 GB total
fits cleanly inside Cloudflare R2's 10 GB Free Tier) and upload them to Cloudflare R2,
generating `manifest.json` (with exact byte sizes & SHA-256 hashes) for the Android
all-in-one installer (`dc-installer.apk`) and Windows ADB installer (`dc-pc-installer.bat`).

Excludes strictly:
- `voice_orig_backup/`, `voice_ko_tts_src/`, `supersonicads/`
- Per-device files: `!uuid.sav`, `!nfc_info.sav`, `!config.sav`, `!config_sys.sav`, `dc_*.png`
- Any `.orig`, `.bak`, `.bak_*`, `.tmp_*`, `.vc_*`, `*_tmp` files

Usage:
  cp deploy/.r2.env.example deploy/.r2.env   # fill in your R2 credentials & domain
  python deploy/scripts/pack_and_upload_r2.py --client-files /path/to/files --stage all
"""
import argparse
import concurrent.futures
import hashlib
import json
import os
import sys
import time
import zipfile
from pathlib import Path
from urllib.parse import urlparse

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

DEPLOY_DIR = Path(__file__).resolve().parent.parent

SKIP_DIRS = {"voice_orig_backup", "voice_ko_tts_src", "supersonicads"}
SKIP_EXACT_ROOT_FILES = {
    "!uuid.sav", "!nfc_info.sav", "!config.sav", "!config_sys.sav",
    "config.txt",  # generated dynamically with DC_SERVER_ADDR
}
ALREADY_COMPRESSED_EXTS = {
    ".ogg", ".mp3", ".png", ".jpg", ".jpeg", ".webp", ".zip", ".gz", ".mp4",
}

CHAR_ASSET_PREFIXES = (
    "asset/character/",
    "asset/deco/",
    "asset/icon/",
    "asset/image_puppet/",
    "asset/soul_carta/",
    "asset/scenario/",
)


def load_r2_env(env_path: Path) -> dict:
    cfg = {}
    if env_path.exists():
        for ln in env_path.read_text(encoding="utf-8").splitlines():
            ln = ln.strip()
            if ln and not ln.startswith("#") and "=" in ln:
                k, v = ln.split("=", 1)
                cfg[k.strip()] = v.strip().strip('"').strip("'")
    for k in (
        "R2_ENDPOINT", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY",
        "R2_BUCKET", "R2_PUBLIC_BASE", "DC_SERVER_ADDR", "DC_VERSION",
    ):
        if os.environ.get(k):
            cfg[k] = os.environ[k].strip()
    return cfg


def should_include(rel_posix: str, fn: str) -> bool:
    if fn.endswith((".orig", ".bak", "_tmp")) or ".bak_" in fn or ".tmp_" in fn or ".vc_" in fn:
        return False
    if "/" not in rel_posix:
        if fn in SKIP_EXACT_ROOT_FILES:
            return False
        if fn.startswith("dc_") and fn.endswith(".png"):
            return False
    return True


def classify_buckets(client_files: Path) -> dict:
    """Split files into 7 balanced parts (< 2 GB each): 6 base packs + 1 modular mod patch."""
    buckets = {
        "dc_base_1a_chars.zip": [],
        "dc_base_1b_chars.zip": [],
        "dc_base_1c_assets.zip": [],
        "dc_base_2_voice_a.zip": [],
        "dc_base_3_voice_b.zip": [],
        "dc_base_4_world.zip": [],
        "dc_mod_patch_v1.zip": [],
    }
    char_pool = []

    for root, dirs, fns in os.walk(client_files):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for fn in sorted(fns):
            abs_p = Path(root) / fn
            rel_posix = abs_p.relative_to(client_files).as_posix()
            if not should_include(rel_posix, fn):
                continue

            # Part 7 (mod_patch): core patched pcks + JP voice packs
            if rel_posix in ("pack.pck", "locale.pck") or rel_posix.startswith((
                "asset/sound/voice_jp/",
                "sound/tutorial_jp/",
                "sound/sfx_jp/",
            )):
                buckets["dc_mod_patch_v1.zip"].append((abs_p, rel_posix))
            elif rel_posix.startswith(CHAR_ASSET_PREFIXES):
                char_pool.append((abs_p, rel_posix, abs_p.stat().st_size))
            elif rel_posix.startswith("asset/sound/voice/"):
                base_fn = rel_posix.rsplit("/", 1)[-1]
                if base_fn and base_fn[0] in ("0", "1", "2"):
                    buckets["dc_base_2_voice_a.zip"].append((abs_p, rel_posix))
                else:
                    buckets["dc_base_3_voice_b.zip"].append((abs_p, rel_posix))
            else:
                buckets["dc_base_4_world.zip"].append((abs_p, rel_posix))

    # Balance character/deco/icon/puppet/soul_carta/scenario evenly across 3 parts (< 1.5 GB each)
    total_char_bytes = sum(sz for _, _, sz in char_pool)
    target_per_shard = max(1, total_char_bytes // 3)
    acc = 0
    for abs_p, rel_posix, sz in char_pool:
        if acc < target_per_shard:
            buckets["dc_base_1a_chars.zip"].append((abs_p, rel_posix))
        elif acc < target_per_shard * 2:
            buckets["dc_base_1b_chars.zip"].append((abs_p, rel_posix))
        else:
            buckets["dc_base_1c_assets.zip"].append((abs_p, rel_posix))
        acc += sz

    return buckets


def build_one_zip(
    out_dir: Path,
    part_name: str,
    file_list: list,
    r2_public_base: str,
    server_addr: str,
    add_config_txt: bool = False,
) -> dict:
    t0 = time.time()
    out_p = out_dir / part_name
    tmp_p = out_dir / (part_name + ".building")
    patch_host = urlparse(r2_public_base).netloc or "res.example.com"

    with zipfile.ZipFile(tmp_p, "w", allowZip64=True) as zf:
        for abs_p, rel_posix in file_list:
            ext = os.path.splitext(rel_posix)[1].lower()
            ctype = zipfile.ZIP_STORED if ext in ALREADY_COMPRESSED_EXTS else zipfile.ZIP_DEFLATED
            zf.write(
                abs_p,
                arcname=rel_posix,
                compress_type=ctype,
                compresslevel=1 if ctype == zipfile.ZIP_DEFLATED else None,
            )
        if add_config_txt:
            cfg = json.dumps({"server_addr": server_addr, "patch_addr": patch_host}, indent=2) + "\n"
            zf.writestr("config.txt", cfg.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
    os.replace(tmp_p, out_p)

    h = hashlib.sha256()
    with open(out_p, "rb") as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    sz = out_p.stat().st_size
    print(
        f"[Pack] {part_name:24s}: {len(file_list):6d} files -> {sz / (1024 * 1024):7.1f} MB "
        f"(sha256={h.hexdigest()[:12]}..., {time.time() - t0:.1f}s)",
        flush=True,
    )
    return {
        "id": part_name.replace(".zip", ""),
        "filename": part_name,
        "url": f"{r2_public_base.rstrip('/')}/{part_name}",
        "size": sz,
        "file_count": len(file_list) + (1 if add_config_txt else 0),
        "sha256": h.hexdigest(),
    }


def stage_pack(client_files: Path, out_dir: Path, cfg: dict):
    assert client_files.is_dir(), f"Client files directory not found: {client_files}"
    t0 = time.time()
    out_dir.mkdir(parents=True, exist_ok=True)

    r2_public_base = cfg.get("R2_PUBLIC_BASE", "https://res.example.com").rstrip("/")
    server_addr = cfg.get("DC_SERVER_ADDR", "https://dc.example.com/GameServer/")
    version = cfg.get("DC_VERSION", time.strftime("v2.9.5-mod-%Y%m%d"))

    buckets = classify_buckets(client_files)
    part_order = list(buckets.keys())
    print(
        f"[Pack Plan] Total files={sum(len(v) for v in buckets.values())} across {len(part_order)} ZIP parts",
        flush=True,
    )

    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        futs = {
            pool.submit(
                build_one_zip,
                out_dir,
                pn,
                buckets.get(pn, []),
                r2_public_base,
                server_addr,
                pn == "dc_mod_patch_v1.zip",
            ): pn
            for pn in part_order
        }
        for fut in concurrent.futures.as_completed(futs):
            rec = fut.result()
            results[rec["filename"]] = rec

    parts_list = [results[pn] for pn in part_order]
    total_bytes = sum(p["size"] for p in parts_list)
    total_gb = total_bytes / (1024 ** 3)
    print(
        f"[Pack DONE] Total compressed size = {total_gb:.2f} GiB ({total_bytes / (1024 ** 2):.1f} MB) "
        f"in {time.time() - t0:.1f}s",
        flush=True,
    )
    assert total_gb < 9.8, f"Total size {total_gb:.2f} GiB exceeds safe R2 10 GB Free Tier headroom!"

    manifest = {
        "version": version,
        "server_addr": server_addr,
        "r2_base": r2_public_base,
        "total_size": total_bytes,
        "total_size_mb": round(total_bytes / (1024 ** 2), 1),
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "parts": parts_list,
    }
    man_p = out_dir / "manifest.json"
    man_p.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    dp_man = DEPLOY_DIR / "datapack" / "datapack_manifest.json"
    dp_man.parent.mkdir(parents=True, exist_ok=True)
    dp_man.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[Manifest] Written -> {man_p} & {dp_man}", flush=True)


def stage_upload(out_dir: Path, cfg: dict):
    import boto3
    from boto3.s3.transfer import TransferConfig

    for key in ("R2_ENDPOINT", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY"):
        assert cfg.get(key) and "<YOUR_" not in cfg[key], f"Please set {key} in .r2.env or environment variables."

    bucket = cfg.get("R2_BUCKET", "dc-mod-res")
    r2_public_base = cfg.get("R2_PUBLIC_BASE", "https://res.example.com").rstrip("/")

    s3 = boto3.client(
        "s3",
        endpoint_url=cfg["R2_ENDPOINT"],
        aws_access_key_id=cfg["R2_ACCESS_KEY_ID"],
        aws_secret_access_key=cfg["R2_SECRET_ACCESS_KEY"],
        region_name="auto",
    )
    tcfg = TransferConfig(
        multipart_threshold=32 * 1024 * 1024,
        multipart_chunksize=32 * 1024 * 1024,
        max_concurrency=6,
    )

    manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
    upload_list = [p["filename"] for p in manifest["parts"]] + ["manifest.json"]

    existing = {}
    try:
        resp = s3.list_objects_v2(Bucket=bucket)
        for obj in resp.get("Contents", []):
            existing[obj["Key"]] = obj["Size"]
    except Exception as e:
        print(f"[R2] list_objects warning: {e}", flush=True)

    t0 = time.time()
    for fn in upload_list:
        fp = out_dir / fn
        sz = fp.stat().st_size
        if fn != "manifest.json" and existing.get(fn) == sz:
            print(f"[R2 Skip] {fn} already uploaded ({sz / (1024 * 1024):.1f} MB)", flush=True)
            continue
        t1 = time.time()
        ctype = "application/json" if fn.endswith(".json") else "application/zip"
        print(f"[R2 Upload] {fn} ({sz / (1024 * 1024):.1f} MB) -> s3://{bucket}/{fn} ...", flush=True)
        s3.upload_file(
            str(fp),
            bucket,
            fn,
            ExtraArgs={"ContentType": ctype},
            Config=tcfg,
        )
        dt = max(0.1, time.time() - t1)
        print(f"[R2 OK] {fn} uploaded in {dt:.1f}s ({(sz / (1024 * 1024)) / dt:.1f} MB/s)", flush=True)

    print(
        f"[R2 ALL DONE] All {len(upload_list)} objects synced to {r2_public_base}/ in {time.time() - t0:.1f}s",
        flush=True,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Pack Destiny Child client resources into 7 R2 ZIP parts and upload.")
    ap.add_argument("--stage", choices=["pack", "upload", "all"], default="all")
    ap.add_argument("--client-files", type=Path, default=Path("./client_files"), help="Path to client files/ directory")
    ap.add_argument("--out-dir", type=Path, default=DEPLOY_DIR / "r2_parts", help="Output directory for ZIP parts")
    ap.add_argument("--env", type=Path, default=DEPLOY_DIR / ".r2.env", help="Path to .r2.env config file")
    args = ap.parse_args()

    cfg = load_r2_env(args.env)
    if args.stage in ("pack", "all"):
        stage_pack(args.client_files, args.out_dir, cfg)
    if args.stage in ("upload", "all"):
        stage_upload(args.out_dir, cfg)
