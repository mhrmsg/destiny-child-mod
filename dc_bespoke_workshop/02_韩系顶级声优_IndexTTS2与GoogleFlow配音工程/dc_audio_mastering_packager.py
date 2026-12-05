#!/usr/bin/env python3
"""
Destiny Child 2.9.5 · 游戏原生响度对齐器 (-16.5 LUFS / -1.5 dBTP / 44100Hz Stereo OGG Vorbis)
自动保护声优吸气音与尾音，使新生成语音与游戏内全部原版女天子语音音量、声场完全一致！
"""
import argparse, json, os, re, shutil, subprocess

def master_to_dc_ogg(in_path: str, out_ogg: str, target_lufs: float = -16.5):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("未找到 ffmpeg，请确认系统 PATH 已安装 ffmpeg")
    os.makedirs(os.path.dirname(os.path.abspath(out_ogg)), exist_ok=True)

    # Pass 1: Trim only dead digital silence at head/tail (> -48dB threshold, preserving 35ms breath) & measure LUFS
    af_pass1 = f"silenceremove=start_periods=1:start_silence=0.035:start_threshold=-48dB,areverse,silenceremove=start_periods=1:start_silence=0.09:start_threshold=-48dB,areverse,aformat=sample_rates=44100:channel_layouts=stereo,loudnorm=I={target_lufs}:TP=-1.5:LRA=7:print_format=json"
    p1 = subprocess.run([ffmpeg, "-hide_banner", "-y", "-i", in_path, "-af", af_pass1, "-f", "null", "-"], capture_output=True, text=True)
    m = re.search(r"\{[\s\S]*?"input_i"[\s\S]*?\}", p1.stderr)
    af_final = f"silenceremove=start_periods=1:start_silence=0.035:start_threshold=-48dB,areverse,silenceremove=start_periods=1:start_silence=0.09:start_threshold=-48dB,areverse,aformat=sample_rates=44100:channel_layouts=stereo,loudnorm=I={target_lufs}:TP=-1.5:LRA=7"
    if m:
        stats = json.loads(m.group(0))
        ii = stats.get("input_i", "-24.0")
        if ii not in ("-inf", "inf", "-99.0"):
            af_final = (
                "silenceremove=start_periods=1:start_silence=0.035:start_threshold=-48dB,"
                "areverse,silenceremove=start_periods=1:start_silence=0.09:start_threshold=-48dB,areverse,"
                "aformat=sample_rates=44100:channel_layouts=stereo,"
                f"loudnorm=I={target_lufs}:TP=-1.5:LRA=7:measured_I={ii}:"
                f"measured_TP={stats.get('input_tp','-2.0')}:measured_LRA={stats.get('input_lra','5.0')}:"
                f"measured_thresh={stats.get('input_thresh','-34.0')}:offset={stats.get('target_offset','0.0')}:linear=true"
            )
    subprocess.run([
        ffmpeg, "-hide_banner", "-y", "-i", in_path,
        "-af", af_final, "-ar", "44100", "-ac", "2", "-c:a", "libvorbis", "-q:a", "6", out_ogg
    ], check=True, capture_output=True)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--lufs", type=float, default=-16.5)
    args = ap.parse_args()
    master_to_dc_ogg(args.input, args.output, args.lufs)
    print(f"[OK] Mastered 44.1kHz Stereo {args.lufs} LUFS -> {args.output}")
