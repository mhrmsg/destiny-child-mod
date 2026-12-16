#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
天命之子 (Destiny Child Master-Love Mod) 客户端数据包在线下载 / 本地导入同步工具
支持：
  1. 从服务端 (http://192.168.5.72:8888) 下载最新核心数据包并直接导入模拟器
  2. 选择任意本地数据包 (.tar.gz / .zip / 目录) 导入模拟器客户端目录
  3. 重置免密自动登录标记（让下次进入游戏弹出账号密码登录框）
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile

SERVER_BASE = "http://192.168.5.72:8888"
PKG_NAME = "com.NextFloor.DestinyChild"
ANDROID_FILES_DIR = f"/sdcard/Android/data/{PKG_NAME}/files"
WORK_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCAL_DP_DIR = os.path.join(WORK_DIR, "datapack")

ADB_CANDIDATES = [
    r"D:\tool\android\MuMuPlayer\nx_main\adb.exe",
    r"D:\tool\android\MuMuPlayer\nx_device\12.0\shell\adb.exe",
    r"C:\Program Files\Netease\MuMu\nx_main\adb.exe",
    r"D:\Program Files\Netease\MuMu\nx_main\adb.exe",
    r"C:\Program Files\Netease\MuMuPlayer-12.0\shell\adb.exe",
    "adb",
]


def find_adb():
    for p in ADB_CANDIDATES:
        if p == "adb" or os.path.isfile(p):
            try:
                r = subprocess.run([p, "version"], capture_output=True, text=True, timeout=5)
                if r.returncode == 0:
                    return p
            except Exception:
                continue
    raise RuntimeError("未找到可用的 adb.exe，请确认 MuMu 模拟器已安装或 adb 在 PATH 中。")


def pick_device(adb):
    for port in ("127.0.0.1:16384", "127.0.0.1:7555"):
        subprocess.run([adb, "connect", port], capture_output=True, timeout=4)
    r = subprocess.run([adb, "devices"], capture_output=True, text=True, timeout=5)
    devs = []
    for line in r.stdout.splitlines()[1:]:
        parts = line.strip().split()
        if len(parts) >= 2 and parts[1] == "device":
            devs.append(parts[0])
    if not devs:
        raise RuntimeError("未检测到运行中的模拟器设备，请先启动 MuMu 模拟器！")
    if "emulator-5554" in devs:
        return "emulator-5554"
    return devs[0]


def _extract_tar_on_device(adb, dev, remote_tmp, tar_flag="-xf"):
    cmd = (
        f"UID=$(dumpsys package {PKG_NAME} | grep -o 'userId=[0-9]*' | head -n1 | cut -d= -f2); "
        f"tar {tar_flag} '{remote_tmp}' -C '{ANDROID_FILES_DIR}' && "
        f"([ -n \"$UID\" ] && chown -R \"$UID:ext_data_rw\" '{ANDROID_FILES_DIR}' 2>/dev/null || true) && "
        f"rm -f '{remote_tmp}'"
    )
    r = subprocess.run([adb, "-s", dev, "shell", cmd], capture_output=True, text=True)
    if r.returncode != 0:
        su_cmd = cmd + "\n"
        r2 = subprocess.run([adb, "-s", dev, "shell", "su", "0", "sh"], input=su_cmd, capture_output=True, text=True)
        if r2.returncode != 0:
            raise RuntimeError(f"模拟器解压失败: {r.stderr or r2.stderr}")


def push_archive_to_emulator(adb, dev, archive_path):
    if not os.path.exists(archive_path):
        raise FileNotFoundError(f"找不到数据包文件: {archive_path}")

    subprocess.run([adb, "-s", dev, "shell", f"mkdir -p {ANDROID_FILES_DIR}"], check=True)
    subprocess.run([adb, "-s", dev, "shell", f"am force-stop {PKG_NAME}"], check=False)

    if os.path.isdir(archive_path):
        print(f"[*] 正在将本地数据包目录推送至模拟器 ({dev})...")
        for item in os.listdir(archive_path):
            src_item = os.path.join(archive_path, item)
            subprocess.run([adb, "-s", dev, "push", src_item, f"{ANDROID_FILES_DIR}/"], check=True)
        print("[+] 本地目录导入完成！")
        return

    low = archive_path.lower()
    if low.endswith(".zip"):
        tmp_tar = os.path.join(LOCAL_DP_DIR, "_converted_import.tar")
        os.makedirs(LOCAL_DP_DIR, exist_ok=True)
        tmp_extract = os.path.join(LOCAL_DP_DIR, "_zip_stage")
        shutil.rmtree(tmp_extract, ignore_errors=True)
        with zipfile.ZipFile(archive_path, "r") as zf:
            zf.extractall(tmp_extract)
        with tarfile.open(tmp_tar, "w") as tf:
            for fn in os.listdir(tmp_extract):
                tf.add(os.path.join(tmp_extract, fn), arcname=fn)
        shutil.rmtree(tmp_extract, ignore_errors=True)
        remote_tmp = "/data/local/tmp/_dc_import.tar"
        subprocess.run([adb, "-s", dev, "push", tmp_tar, remote_tmp], check=True)
        _extract_tar_on_device(adb, dev, remote_tmp, "-xf")
        os.remove(tmp_tar)
    elif low.endswith((".tar.gz", ".tgz", ".tar")):
        flag = "-xzf" if low.endswith((".gz", ".tgz")) else "-xf"
        remote_tmp = "/data/local/tmp/_dc_import_pack.tar.gz" if flag == "-xzf" else "/data/local/tmp/_dc_import_pack.tar"
        print(f"[*] 正在推送数据包 {os.path.basename(archive_path)} 至模拟器 ({dev})...")
        subprocess.run([adb, "-s", dev, "push", archive_path, remote_tmp], check=True)
        print("[*] 正在模拟器内解压覆盖游戏数据...")
        _extract_tar_on_device(adb, dev, remote_tmp, flag)
    elif low.endswith(".pck"):
        bn = os.path.basename(archive_path)
        subprocess.run([adb, "-s", dev, "push", archive_path, f"{ANDROID_FILES_DIR}/{bn}"], check=True)
    else:
        raise ValueError("不支持的数据包格式，请使用 .tar.gz / .tar / .zip / .pck 或文件夹")
    print("[+] 数据包已成功导入模拟器！")


def sync_local_workspace_latest(adb, dev):
    import datetime
    files_dir = os.path.join(WORK_DIR, "dc_client_files", PKG_NAME, "files")
    if not os.path.isdir(files_dir):
        print("[!] 未找到本地客户端解包目录，自动转为从服务端下载完整数据包同步...")
        dest = download_from_server()
        push_archive_to_emulator(adb, dev, dest)
        return
    os.makedirs(LOCAL_DP_DIR, exist_ok=True)
    tmp_tar = os.path.join(LOCAL_DP_DIR, "_sync_latest_patch.tar")
    cutoff = datetime.datetime(2026, 12, 5, 0, 0, 0).timestamp()
    allowed_prefixes = (
        "asset/character/",
        "asset/deco/",
        "asset/icon/",
        "asset/image_puppet/",
        "asset/scenario/",
        "asset/soul_carta/",
        "asset/sound/voice/",
        "asset/sound/voice_jp/",
        "sound/",
        "ux/",
        "ux_default/",
    )
    targets = []
    for rel in ("pack.pck", "locale.pck", "ux/page/gacha.pck"):
        fp = os.path.join(files_dir, *rel.split("/"))
        if os.path.isfile(fp):
            targets.append((fp, rel))
    seen = {r for _, r in targets}
    for root, _, fns in os.walk(files_dir):
        for fn in sorted(fns):
            fp = os.path.join(root, fn)
            rel = os.path.relpath(fp, files_dir).replace("\\", "/")
            if rel in seen or not any(rel.startswith(p) for p in allowed_prefixes):
                continue
            if "voice_ko_tts_src" in rel or "voice_orig_backup" in rel:
                continue
            if rel.endswith((".orig", ".bak")) or ".bak_" in rel:
                continue
            if os.path.getmtime(fp) >= cutoff or fn == "model_info.json":
                targets.append((fp, rel))
                seen.add(rel)
    print(f"[*] 正在打包最新客户端补丁与角色模型 ({len(targets)} 个文件)...")
    with tarfile.open(tmp_tar, "w") as tf:
        for fp, rel in targets:
            tf.add(fp, arcname=rel)
    try:
        push_archive_to_emulator(adb, dev, tmp_tar)
    finally:
        if os.path.exists(tmp_tar):
            os.remove(tmp_tar)


def download_from_server():
    os.makedirs(LOCAL_DP_DIR, exist_ok=True)
    print(f"[*] 正在向服务端查询最新数据包清单: {SERVER_BASE}/api/datapack/manifest ...")
    with urllib.request.urlopen(f"{SERVER_BASE}/api/datapack/manifest", timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    dp = data.get("datapack") or {}
    pkg_name = dp.get("package_name") or "dc_master_love_r9_datapack.tar.gz"
    dl_url = f"{SERVER_BASE}/datapack/{pkg_name}"
    dest = os.path.join(LOCAL_DP_DIR, pkg_name)
    print(f"[*] 发现版本: {dp.get('version')} ({dp.get('package_size_mb')} MB) -> 正在下载...")
    urllib.request.urlretrieve(dl_url, dest)
    print(f"[+] 下载完成: {dest}")
    return dest


def reset_login_box():
    req = urllib.request.Request(
        f"{SERVER_BASE}/api/auth/logout_auto",
        data=b"{}",
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=8) as resp:
        print("[+] 已重置免密状态，下次启动游戏将弹出账号密码登录框！", resp.read().decode("utf-8"))


def launch_game(adb, dev):
    subprocess.run([adb, "-s", dev, "shell", f"monkey -p {PKG_NAME} -c android.intent.category.LAUNCHER 1"], capture_output=True)
    print("[+] 已在模拟器中启动《天命之子 Master-Love》！")


def interactive_menu():
    print("=" * 64)
    print("  ★ 天命之子 Master-Love · 数据包下载/导入与登录管理启动器 ★")
    print("=" * 64)
    print("  [1] 从服务端 (192.168.5.72:8888) 在线下载最新数据包并同步至模拟器")
    print("  [2] 导入本地数据包 (.tar.gz / .zip / .pck / 文件夹) 至模拟器")
    print("  [3] 重置免密直连（下次进入游戏弹出账号+密码登录框）并启动游戏")
    print("  [4] 直接启动《天命之子 Master-Love》")
    print("  [0] 退出")
    print("-" * 64)
    choice = input("请选择操作序号 [1-4]: ").strip()
    if choice == "0":
        return
    adb = find_adb()
    dev = pick_device(adb)
    if choice == "1":
        dest = download_from_server()
        push_archive_to_emulator(adb, dev, dest)
        launch_game(adb, dev)
    elif choice == "2":
        default_p = os.path.join(LOCAL_DP_DIR, "dc_master_love_r9_datapack.tar.gz")
        p = input(f"请输入本地数据包路径 (直接回车默认使用 {default_p}): ").strip().strip('"')
        if not p:
            p = default_p
        push_archive_to_emulator(adb, dev, p)
        launch_game(adb, dev)
    elif choice == "3":
        reset_login_box()
        subprocess.run([adb, "-s", dev, "shell", f"am force-stop {PKG_NAME}"], check=False)
        launch_game(adb, dev)
    elif choice == "4":
        launch_game(adb, dev)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--download-sync", action="store_true", help="从服务端下载数据包并同步到模拟器")
    parser.add_argument("--sync-local-latest", action="store_true", help="一键同步本地最新模型与补丁到模拟器")
    parser.add_argument("--import-local", type=str, default="", help="导入指定本地数据包到模拟器")
    parser.add_argument("--reset-login", action="store_true", help="重置免密状态，下次启动弹出登录框")
    parser.add_argument("--launch", action="store_true", help="同步完成后自动启动游戏")
    args = parser.parse_args()

    if args.download_sync:
        adb = find_adb()
        dev = pick_device(adb)
        dest = download_from_server()
        push_archive_to_emulator(adb, dev, dest)
        if args.launch:
            launch_game(adb, dev)
    elif args.sync_local_latest:
        adb = find_adb()
        dev = pick_device(adb)
        sync_local_workspace_latest(adb, dev)
        if args.launch:
            launch_game(adb, dev)
    elif args.import_local:
        adb = find_adb()
        dev = pick_device(adb)
        push_archive_to_emulator(adb, dev, args.import_local)
        if args.launch:
            launch_game(adb, dev)
    elif args.reset_login:
        reset_login_box()
    else:
        interactive_menu()
