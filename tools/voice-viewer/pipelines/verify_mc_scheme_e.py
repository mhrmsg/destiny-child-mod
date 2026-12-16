"""Full integrity + loudness + F0/centroid audit for Scheme E 6,177 MC clips."""
import json
import os
import random
import subprocess
import re
import numpy as np
import soundfile as sf
import librosa

CLIENT = r"d:\code\workspace\gemini\dc_client_files\com.NextFloor.DestinyChild\files"
BAK_DIR = os.path.join(CLIENT, "asset", "sound", "voice_orig_backup")
JOBS_JSON = os.path.join(BAK_DIR, "voice_fix_jobs.json")
FFMPEG = r"C:\Users\90815\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-7.1.1-full_build\bin\ffmpeg.exe"


def main():
    jobs = [j for j in json.load(open(JOBS_JSON, "r", encoding="utf-8")) if j.get("group") == "mc_jinwoo"]
    print(f"Total mc_jinwoo jobs to audit: {len(jobs)}", flush=True)
    bad = []
    means, peaks = [], []
    for j in jobs:
        dst = j["dst"]
        if not os.path.exists(dst):
            bad.append((dst, "missing"))
            continue
        try:
            y, sr = sf.read(dst, dtype="float32", always_2d=False)
            if sr != 44100:
                bad.append((dst, f"sr={sr}"))
                continue
            ym = y if y.ndim == 1 else np.mean(y, axis=1)
            dur = len(ym) / sr
            if dur < 0.08:
                bad.append((dst, f"short={dur:.3f}s"))
                continue
            mdb = float(10.0 * np.log10(float(np.mean(ym ** 2)) + 1e-9))
            pdb = float(20.0 * np.log10(float(np.max(np.abs(y))) + 1e-9))
            if mdb < -40.0:
                bad.append((dst, f"silent={mdb:.1f}dB"))
                continue
            means.append(mdb)
            peaks.append(pdb)
        except Exception as e:
            bad.append((dst, str(e)))

    print(f"Soundfile decoded OK: {len(jobs)-len(bad)}/{len(jobs)}, bad={len(bad)}")
    if bad:
        print("First 10 bad:", bad[:10])
    print(f"Mean dB p10/med/p90: {np.percentile(means,10):.2f} / {np.median(means):.2f} / {np.percentile(means,90):.2f}")
    print(f"Peak dB med/max: {np.median(peaks):.2f} / {max(peaks):.2f}")

    # Spot-check 20 key + random samples with ffmpeg volumedetect + centroid + F0
    key_fns = ["19.ogg", "25.ogg", "36.ogg", "1020.ogg", "30007400.ogg", "20811920.ogg", "40041150.ogg"]
    key_jobs = [j for j in jobs if os.path.basename(j["dst"]) in key_fns or j["format"] == "wav"]
    others = [j for j in jobs if j not in key_jobs]
    random.seed(42)
    sample_jobs = key_jobs + random.sample(others, min(14, len(others)))

    print("\n=== SPOT CHECK (ffmpeg volumedetect + F0 + centroid + 2-8kHz) ===")
    for j in sample_jobs:
        dst = j["dst"]
        rel = os.path.relpath(dst, CLIENT).replace("\\", "/")
        r = subprocess.run([FFMPEG, "-hide_banner", "-i", dst, "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True)
        mv = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", r.stderr)
        mx = re.search(r"max_volume:\s*([-\d.]+)\s*dB", r.stderr)
        y, sr = librosa.load(dst, sr=22050, mono=True)
        rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=256)[0]
        act = rms > 0.012
        f0 = librosa.yin(y, fmin=65, fmax=380, sr=sr, frame_length=1024, hop_length=256)
        v = f0[act & (f0 > 70) & (f0 < 360)]
        ya = y[np.abs(y) > 0.01] if np.sum(np.abs(y) > 0.01) > 1024 else y
        S = np.abs(librosa.stft(ya, n_fft=1024, hop_length=256))
        freqs = librosa.fft_frequencies(sr=sr, n_fft=1024)
        cent = float(np.median(librosa.feature.spectral_centroid(S=S, freq=freqs)[0]))
        m_hi = (freqs >= 2000) & (freqs <= 8000)
        m_lo = (freqs >= 80) & (freqs < 2000)
        hi = float(np.sum(S[m_hi, :] ** 2)) / (float(np.sum(S[m_hi, :] ** 2)) + float(np.sum(S[m_lo, :] ** 2)) + 1e-12)
        f0_m = round(float(np.median(v)), 1) if len(v) else None
        print(f"  {rel:44s} | mean={mv.group(1) if mv else '?'}dB | max={mx.group(1) if mx else '?'}dB | F0={f0_m}Hz | cent={cent:.0f}Hz | hi={hi*100:.1f}%")


if __name__ == "__main__":
    main()
