# -*- coding: utf-8 -*-
"""【仅供用户手工确认后执行 — 构建期间严禁运行】
将独立沙盒产出的 script_ml.pck 与 locale_ml.pck 应用至本地游戏目录，并在覆盖前自动创建时间戳备份。
"""
import os
import sys
import shutil
from datetime import datetime

SANDBOX_OUT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "02_output"))
TARGET_CLIENT_DIR = os.environ.get("DC_CLIENT_DIR", r"d:\code\workspace\gemini\dc_client_files\com.NextFloor.DestinyChild\files")

SRC_SCRIPT = os.path.join(SANDBOX_OUT, "script_ml.pck")
SRC_LOCALE = os.path.join(SANDBOX_OUT, "locale_ml.pck")
DST_SCRIPT = os.path.join(TARGET_CLIENT_DIR, "asset", "scenario", "script.pck")
DST_LOCALE = os.path.join(TARGET_CLIENT_DIR, "locale.pck")


def main():
    print("=" * 64)
    print("《天命之子》ML 剧情与演出独立沙盒 —— 离线安装向导")
    print("=" * 64)
    print(f"来源剧情包 : {SRC_SCRIPT}")
    print(f"来源本地化包: {SRC_LOCALE}")
    print(f"目标剧情包 : {DST_SCRIPT}")
    print(f"目标本地化包: {DST_LOCALE}")
    print("-" * 64)

    for p in (SRC_SCRIPT, SRC_LOCALE, DST_SCRIPT, DST_LOCALE):
        if not os.path.isfile(p):
            print(f"[错误] 找不到必要文件：{p}")
            sys.exit(1)

    print("警告：本操作将先在备份目录保存现网原版文件，随后以沙盒构建版替换目标文件。")
    confirm = input("如确认执行安装，请完整输入大写 YES 并回车（其他任意输入取消）：").strip()
    if confirm != "YES":
        print("已取消安装，未对任何游戏文件进行改动。")
        sys.exit(0)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = os.path.join(os.path.dirname(__file__), f"_live_backup_{ts}")
    os.makedirs(backup_dir, exist_ok=True)

    bak_script = os.path.join(backup_dir, "script.pck.bak")
    bak_locale = os.path.join(backup_dir, "locale.pck.bak")
    shutil.copy2(DST_SCRIPT, bak_script)
    shutil.copy2(DST_LOCALE, bak_locale)
    print(f"[1/2] 已完整备份原版文件至：{backup_dir}")

    shutil.copy2(SRC_SCRIPT, DST_SCRIPT)
    shutil.copy2(SRC_LOCALE, DST_LOCALE)
    print("[2/2] 已将沙盒 ML 改造包安装至目标路径。")
    print("完成！如需回滚，只需将上述备份文件改回原名覆盖即可。")


if __name__ == "__main__":
    main()
