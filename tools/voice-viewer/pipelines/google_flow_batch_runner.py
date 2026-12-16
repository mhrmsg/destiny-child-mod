#!/usr/bin/env python3
"""
Destiny Child 2.9.5 · Google Flow 声优级情绪指导台本导出与音频回灌工具
用法：
  1) 导出带演技提示与停顿节奏的 Google Flow 提示词批次：
     python google_flow_batch_runner.py export --manifest voice_manifest.json
  2) 将 Google Flow 导出的音频目录批量母带标准化并命名为天命之子原生 .ogg：
     python google_flow_batch_runner.py ingest --in-dir ./flow_exports --out-dir ./output_ogg
"""
import argparse, json, os, subprocess, sys

def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_exp = sub.add_parser("export")
    p_exp.add_argument("--manifest", default="voice_manifest.json")
    p_ing = sub.add_parser("ingest")
    p_ing.add_argument("--in-dir", required=True)
    p_ing.add_argument("--out-dir", default="output_ogg")
    args = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    if args.cmd == "export":
        m = json.load(open(os.path.join(here, args.manifest), encoding="utf-8"))
        out_rows = []
        for ch in m["characters"]:
            vid = ch["view_idx"]
            arch = m["kr_top_va_archetypes"][ch["archetype"]]
            for slot, l in ch["lines"].items():
                prompt = (
                    f"[Voice Style: Top Korean Anime Female VA - {arch['style_name']}] "
                    f"[Breath & Acting: {arch['breath_guide']}; {l.get('dir','')}] "
                    f"[Clean studio dry vocal, zero BGM, zero reverb] "
                    f"Dialogue (Korean): '{l['ko']}'"
                )
                out_rows.append({"file_stem": f"{vid}_{slot}", "character": ch["character_name"], "flow_prompt": prompt, "zh_meaning": l["zh"]})
        out_p = os.path.join(here, "google_flow_prompts_batch.json")
        open(out_p, "w", encoding="utf-8").write(json.dumps(out_rows, ensure_ascii=False, indent=2))
        print(f"已导出 {len(out_rows)} 条 Google Flow 声优导演级提示词 -> {out_p}")
    elif args.cmd == "ingest":
        os.makedirs(args.out_dir, exist_ok=True)
        cnt = 0
        for fn in sorted(os.listdir(args.in_dir)):
            if fn.lower().endswith((".wav", ".mp3", ".flac", ".m4a", ".ogg")):
                stem = os.path.splitext(fn)[0]
                in_p = os.path.join(args.in_dir, fn)
                out_p = os.path.join(args.out_dir, f"{stem}.ogg")
                subprocess.run([sys.executable, os.path.join(here, "dc_audio_mastering_packager.py"), "--input", in_p, "--output", out_p], check=True)
                cnt += 1
        print(f"已完成 {cnt} 条 Google Flow 语音的 -16.5 LUFS 母带对齐与 .ogg 封装 -> {args.out_dir}")

if __name__ == "__main__":
    main()
