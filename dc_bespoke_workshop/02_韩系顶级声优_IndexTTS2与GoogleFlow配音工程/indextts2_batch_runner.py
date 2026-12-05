#!/usr/bin/env python3
"""
Destiny Child 2.9.5 · Index-TTS2 韩国顶尖女声优批量配音合成器
支持两种运行模式：
  1) 本地 Python 直连模式：指定 --indextts-dir 指向本地 index-tts2 仓库目录，直接调用 IndexTTS2.infer()
  2) Gradio / HTTP 服务模式：指定 --api-url (如 http://127.0.0.1:7860) 调用已启动的 Index-TTS2 WebUI
合成后的 WAV 会自动调用同目录 dc_audio_mastering_packager.py 转为 44.1kHz Stereo -16.5 LUFS 标准游戏 .ogg！
"""
import argparse, json, os, subprocess, sys

SLOT_VECTORS = {
    "startbt": ([0.08, 0.05, 0.00, 0.00, 0.00, 0.02, 0.04, 0.62], 0.60),
    "story1":  ([0.18, 0.00, 0.00, 0.00, 0.00, 0.00, 0.05, 0.58], 0.65),
    "story2":  ([0.24, 0.00, 0.00, 0.00, 0.00, 0.00, 0.06, 0.50], 0.65),
    "story3":  ([0.30, 0.00, 0.02, 0.00, 0.00, 0.04, 0.04, 0.48], 0.70),
    "true1":   ([0.28, 0.00, 0.00, 0.00, 0.00, 0.02, 0.04, 0.52], 0.70),
    "true2":   ([0.34, 0.00, 0.00, 0.00, 0.00, 0.03, 0.05, 0.45], 0.72),
    "true3":   ([0.42, 0.00, 0.04, 0.00, 0.00, 0.06, 0.06, 0.40], 0.75),
    "spa":     ([0.32, 0.00, 0.00, 0.04, 0.00, 0.02, 0.12, 0.45], 0.70),
    "skill":   ([0.02, 0.28, 0.00, 0.00, 0.00, 0.00, 0.06, 0.32], 0.70),
    "prskill": ([0.04, 0.34, 0.00, 0.00, 0.00, 0.00, 0.08, 0.28], 0.75),
    "ctskill": ([0.06, 0.36, 0.00, 0.00, 0.00, 0.00, 0.10, 0.24], 0.75),
    "drive":   ([0.04, 0.44, 0.00, 0.00, 0.00, 0.00, 0.12, 0.16], 0.82),
    "victory": ([0.38, 0.00, 0.00, 0.00, 0.00, 0.00, 0.05, 0.48], 0.68),
    "hit_1":   ([0.00, 0.08, 0.04, 0.18, 0.00, 0.00, 0.32, 0.05], 0.65),
    "hit_2":   ([0.00, 0.12, 0.06, 0.22, 0.00, 0.00, 0.35, 0.04], 0.68),
    "hit_3":   ([0.00, 0.14, 0.08, 0.26, 0.00, 0.02, 0.38, 0.02], 0.72),
    "death_1": ([0.00, 0.02, 0.42, 0.16, 0.00, 0.28, 0.08, 0.10], 0.75),
    "death_2": ([0.00, 0.00, 0.48, 0.14, 0.00, 0.32, 0.05, 0.08], 0.75),
}

def main():
    ap = argparse.ArgumentParser(description="Index-TTS2 Batch Voice Generator for Destiny Child")
    ap.add_argument("--manifest", default="voice_manifest.json", help="Path to voice_manifest.json")
    ap.add_argument("--indextts-dir", default="", help="Local path to index-tts2 repository")
    ap.add_argument("--api-url", default="", help="Optional Gradio API URL e.g. http://127.0.0.1:7860")
    ap.add_argument("--lang", choices=["ko", "zh"], default="ko", help="Synthesize Korean (ko) or Chinese (zh) text")
    ap.add_argument("--view-idx", default="", help="Filter single view_idx e.g. c481_00")
    ap.add_argument("--out-dir", default="output_ogg", help="Output directory for mastered .ogg files")
    args = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    manifest = json.load(open(os.path.join(here, args.manifest), encoding="utf-8"))
    raw_wav_dir = os.path.join(here, "raw_wav")
    out_ogg_dir = os.path.join(here, args.out_dir)
    os.makedirs(raw_wav_dir, exist_ok=True)
    os.makedirs(out_ogg_dir, exist_ok=True)

    tts_model = None
    if args.indextts_dir:
        sys.path.insert(0, args.indextts_dir)
        from indextts.infer_v2 import IndexTTS2
        tts_model = IndexTTS2(
            cfg_path=os.path.join(args.indextts_dir, "checkpoints", "config.yaml"),
            model_dir=os.path.join(args.indextts_dir, "checkpoints"),
            use_fp16=True,
        )

    gradio_client = None
    if args.api_url and not tts_model:
        from gradio_client import Client, handle_file
        gradio_client = (Client(args.api_url), handle_file)

    for ch in manifest["characters"]:
        vid = ch["view_idx"]
        if args.view_idx and vid != args.view_idx:
            continue
        arch = manifest["kr_top_va_archetypes"][ch["archetype"]]
        ref_wav = os.path.join(here, arch["ref_wav"])
        if not os.path.exists(ref_wav):
            print(f"[提示] 请先放入 3~8 秒干净韩配女声优参考干声: {ref_wav}")
            continue

        for slot, line_obj in ch["lines"].items():
            text = line_obj.get(args.lang) or line_obj["ko"]
            vec, alpha = SLOT_VECTORS.get(slot, ([0, 0, 0, 0, 0, 0, 0, 0.7], 0.6))
            wav_out = os.path.join(raw_wav_dir, f"{vid}_{slot}.wav")
            print(f"[Index-TTS2] 正在合成 {vid}_{slot}: {text}")

            if tts_model:
                tts_model.infer(
                    spk_audio_prompt=ref_wav,
                    text=text,
                    output_path=wav_out,
                    emo_vector=vec,
                    emo_alpha=alpha,
                )
            elif gradio_client:
                cli, hf = gradio_client
                res = cli.predict(hf(ref_wav), text, *vec, alpha, api_name="/gen_single")
                src_f = res[0] if isinstance(res, (list, tuple)) else res
                if isinstance(src_f, dict): src_f = src_f.get("value") or src_f.get("path")
                import shutil
                shutil.copyfile(src_f, wav_out)
            else:
                print("  -> 未传 --indextts-dir 或 --api-url，仅做清单校验 (Dry-Run)")
                continue

            ogg_out = os.path.join(out_ogg_dir, f"{vid}_{slot}.ogg")
            subprocess.run([
                sys.executable, os.path.join(here, "dc_audio_mastering_packager.py"),
                "--input", wav_out, "--output", ogg_out
            ], check=True)

if __name__ == "__main__":
    main()
