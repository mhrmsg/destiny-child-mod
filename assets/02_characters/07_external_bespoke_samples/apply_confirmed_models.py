#!/usr/bin/env python3
"""
用户确认后一键实装外部独模脚本（未确认前绝不自动覆盖游戏目录！）
用法：python apply_confirmed_models.py --all  或  python apply_confirmed_models.py c481_00 c361_10
"""
import argparse, os, shutil

CLIENT = r"d:\code\workspace\gemini\dc_client_files\com.NextFloor.DestinyChild\files"
HERE = os.path.dirname(os.path.abspath(__file__))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("vids", nargs="*", help="要实装的 view_idx 列表")
    ap.add_argument("--all", action="store_true", help="实装 staged_pcks 下全部已确认独模")
    args = ap.parse_args()
    pck_dir = os.path.join(HERE, "staged_pcks")
    avail = [f[:-4] for f in sorted(os.listdir(pck_dir)) if f.endswith(".pck")]
    targets = avail if args.all else [v for v in args.vids if v in avail]
    if not targets:
        print("当前可实装的待确认独模:", avail)
        return
    for v in targets:
        dst = os.path.join(CLIENT, "asset", "character", f"{v}.pck")
        if os.path.exists(dst) and not os.path.exists(dst + ".orig"):
            shutil.copy2(dst, dst + ".orig")
        shutil.copy2(os.path.join(pck_dir, f"{v}.pck"), dst)
        ci_src = os.path.join(HERE, "staged_cutins", f"{v}_ci_f.png")
        ci_dst = os.path.join(CLIENT, "asset", "scenario", "image", f"{v}_ci_f.png")
        if os.path.exists(ci_src) and os.path.exists(os.path.dirname(ci_dst)):
            if os.path.exists(ci_dst) and not os.path.exists(ci_dst + ".orig"):
                shutil.copy2(ci_dst, ci_dst + ".orig")
            shutil.copy2(ci_src, ci_dst)
        print(f"[已实装] {v}.pck -> {dst}")

if __name__ == "__main__":
    main()
