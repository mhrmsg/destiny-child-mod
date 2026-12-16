"""
Idempotent Studio Vocal Mastering Pipeline for All Modded Destiny Child Voices
=============================================================================
Brings all 11,835 modded voices (7,447 from Loki/MC fix + 4,299 extra 12/6 139-char VA
clones + 89 12/5 scenario conversions) up to commercial game studio voice loudness matching
official Mona (`c001_skill`: -13.5 dB mean / 0.0 dB max) and Bathory (`c294_story1`: -14.0 dB):

- Female voices: gentle studio vocal compression (`acompressor`) -> exact pause-safe target gain
  (`mean ~ -13.2..-14.0 dB`, active speech `<= -10.8 dBFS`) -> transparent `-0.3 dBFS` (`0.966`) limiter.
- Sung Jinwoo MC (`gender == 'M'`): adds mild `+1.8 dB @ 3000 Hz` presence shelf for consonant clarity
  over BGM without altering 126 Hz bass baritone pitch.
- Hybrid SFX clips (`v016_mitra_loki_1.wav` @ 1.25s, `15.wav` @ 0.35s): processes voice tail only,
  preserving crisp stereo weapon SFX head with 30ms crossfade + `-0.3 dBFS` true-peak guard.
- Strictly skips untouched native female characters (`c001`, `c002`, `c003`, `c036`, `c294`, `c400`, etc.)
  and tracks `(size, mtime_ns)` in `studio_master_manifest.json` so re-running never double-processes.
"""
import argparse
import concurrent.futures
import datetime
import json
import os
import subprocess
import sys
import threading
import time
import zipfile
import numpy as np
import soundfile as sf

CLIENT_ROOT = r"d:\code\workspace\gemini\dc_client_files"
CLIENT = os.path.join(CLIENT_ROOT, "com.NextFloor.DestinyChild", "files")
VOICE_DIR = os.path.join(CLIENT, "asset", "sound", "voice")
BAK_DIR = os.path.join(CLIENT, "asset", "sound", "voice_orig_backup")
DC_DATA_ZIP = os.path.join(CLIENT_ROOT, "dc_data.zip")
TODAY_RES_JSON = os.path.join(BAK_DIR, "voice_fix_results.json")
TODAY_JOBS_JSON = os.path.join(BAK_DIR, "voice_fix_jobs.json")
CONV_MAN_JSON = os.path.join(BAK_DIR, "converted_manifest.json")
MASTER_MAN_JSON = os.path.join(BAK_DIR, "studio_master_manifest.json")

FFMPEG = os.environ.get(
    "DC_FFMPEG_EXE",
    r"C:\Users\90815\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-7.1.1-full_build\bin\ffmpeg.exe",
)


def collect_targets():
    targets = {}  # rel_path -> {is_male, cut_sec, src_group}

    # 1. Today's 7,447 fixed files (Loki + Tutorial/Residuals + Jinwoo MC)
    job_cuts = {}
    if os.path.exists(TODAY_JOBS_JSON):
        for j in json.load(open(TODAY_JOBS_JSON, "r", encoding="utf-8")):
            if j.get("sfx_keep_head_sec"):
                job_cuts[j["id"]] = float(j["sfx_keep_head_sec"])

    r_today = json.load(open(TODAY_RES_JSON, "r", encoding="utf-8"))
    for jid, info in r_today.items():
        rel = info["dst"].replace("\\", "/")
        targets[rel] = {
            "is_male": (info["gender"] == "M"),
            "cut_sec": job_cuts.get(jid),
            "src_group": info["group"],
        }

    # 2. Dec 6 139-character 1-to-1 Korean Female VA conversions
    conv_man = json.load(open(CONV_MAN_JSON, "r", encoding="utf-8")).get("files", {})
    for fn in sorted(conv_man):
        rel = f"asset/sound/voice/{fn}"
        if rel not in targets and os.path.exists(os.path.join(CLIENT, rel)):
            targets[rel] = {"is_male": False, "cut_sec": None, "src_group": "dec6_char_fem"}

    # 3. Dec 5 verified scenario conversions (has backup & size != dc_data.zip & mtime >= 12/5)
    zmap = {}
    if os.path.exists(DC_DATA_ZIP):
        with zipfile.ZipFile(DC_DATA_ZIP, "r") as zf:
            for inf in zf.infolist():
                n = inf.filename.replace("\\", "/")
                if n.startswith("com.NextFloor.DestinyChild/files/asset/sound/voice/"):
                    zmap[n.rsplit("/", 1)[-1]] = inf.file_size

    cutoff = datetime.datetime(2026, 12, 5, 0, 0, 0).timestamp()
    for fn in sorted(os.listdir(VOICE_DIR)):
        if not fn.endswith(".ogg"):
            continue
        rel = f"asset/sound/voice/{fn}"
        if rel in targets:
            continue
        fp = os.path.join(VOICE_DIR, fn)
        if os.path.getmtime(fp) >= cutoff and os.path.exists(os.path.join(BAK_DIR, fn)):
            if zmap.get(fn) is None or os.path.getsize(fp) != zmap[fn]:
                targets[rel] = {"is_male": False, "cut_sec": None, "src_group": "dec5_scen_fem"}

    return targets


def _run_comp_and_gain(seg, sr, ch, is_male):
    eq = "equalizer=f=3000:t=q:w=1.2:g=1.8," if is_male else ""
    af_comp = f"{eq}acompressor=threshold=-20dB:ratio=2.6:attack=5:release=65:makeup=1dB"
    r1 = subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", str(ch),
         "-i", "pipe:0", "-af", af_comp, "-f", "f32le", "-"],
        input=seg.astype(np.float32).tobytes(),
        capture_output=True,
    )
    if r1.returncode != 0 or len(r1.stdout) < 16:
        raise RuntimeError(f"comp failed: {r1.stderr.decode(errors='ignore')}")
    sc = np.frombuffer(r1.stdout, dtype=np.float32).copy()
    if ch > 1:
        sc = sc.reshape(-1, ch)
        sm = np.mean(sc, axis=1)
    else:
        sm = sc

    fr = max(64, int(0.025 * sr))
    ens = [float(np.mean(sm[i : i + fr] ** 2)) for i in range(0, max(1, len(sm) - fr), fr)]
    ve = [e for e in ens if e > 4e-4]
    act_db = 10.0 * np.log10(np.mean(ve)) if ve else 10.0 * np.log10(float(np.mean(sm ** 2)) + 1e-9)
    ovr_db = 10.0 * np.log10(float(np.mean(sm ** 2)) + 1e-9)

    gain_db = min(-13.2 - ovr_db, -10.8 - act_db, 10.5)
    gain_db = max(gain_db, -1.5)
    return (sc * (10.0 ** (gain_db / 20.0))).astype(np.float32)


def process_one(item):
    rel, cfg = item
    abs_p = os.path.join(CLIENT, rel)
    y, sr = sf.read(abs_p, dtype="float32", always_2d=False)
    ch = 1 if y.ndim == 1 else y.shape[1]
    cut_sec = cfg["cut_sec"]
    is_male = cfg["is_male"]

    if cut_sec:
        cut_n = min(len(y), max(0, int(cut_sec * sr)))
        head = y[:cut_n]
        tail = y[cut_n:]
        if len(tail) > int(0.08 * sr):
            tail_g = _run_comp_and_gain(tail, sr, ch, is_male)
            r_lim = subprocess.run(
                [FFMPEG, "-y", "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", str(ch), "-i", "pipe:0",
                 "-af", "alimiter=limit=0.966:attack=2:release=35:level=disabled", "-f", "f32le", "-"],
                input=tail_g.tobytes(), capture_output=True,
            )
            tail_m = np.frombuffer(r_lim.stdout, dtype=np.float32).copy()
            if ch > 1:
                tail_m = tail_m.reshape(-1, ch)
            xf = min(int(0.03 * sr), len(head), len(tail_m))
            if xf > 8:
                fo = np.linspace(1.0, 0.0, xf, dtype=np.float32)[:, None] if ch > 1 else np.linspace(1.0, 0.0, xf, dtype=np.float32)
                fi = 1.0 - fo
                out_in = np.concatenate([head[:-xf], head[-xf:] * fo + tail_m[:xf] * fi, tail_m[xf:]], axis=0)
            else:
                out_in = np.concatenate([head, tail_m], axis=0)
        else:
            out_in = y
    else:
        out_in = _run_comp_and_gain(y, sr, ch, is_male)

    # Compute expected post-limit stats & encode atomically
    pre_clip = np.clip(out_in, -0.966, 0.966)
    est_mean = 10.0 * np.log10(float(np.mean(pre_clip ** 2)) + 1e-9)
    est_max = 20.0 * np.log10(float(np.max(np.abs(pre_clip))) + 1e-9)

    is_ogg = rel.lower().endswith(".ogg")
    ext = "ogg" if is_ogg else "wav"
    tmp_p = abs_p + f".mst_{os.getpid()}_{threading.get_ident()}.{ext}"
    codec = ["-c:a", "libvorbis", "-q:a", "6"] if is_ogg else ["-c:a", "pcm_s16le"]
    af_lim = "alimiter=limit=0.966:attack=2:release=35:level=disabled"
    enc = subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", str(ch),
         "-i", "pipe:0", "-af", af_lim, "-ar", "44100", "-ac", str(ch), *codec, tmp_p],
        input=out_in.astype(np.float32).tobytes(),
        capture_output=True,
    )
    if enc.returncode != 0 or not os.path.exists(tmp_p) or os.path.getsize(tmp_p) < 300:
        if os.path.exists(tmp_p):
            try:
                os.remove(tmp_p)
            except Exception:
                pass
        raise RuntimeError(f"encode failed {rel}: {enc.stderr.decode(errors='ignore')}")
    os.replace(tmp_p, abs_p)
    st = os.stat(abs_p)
    return rel, {
        "size": st.st_size,
        "mtime_ns": st.st_mtime_ns,
        "mode": "M" if is_male else "F",
        "group": cfg["src_group"],
        "est_mean_db": round(est_mean, 2),
        "est_max_db": round(est_max, 2),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    t0 = time.time()
    targets = collect_targets()
    manifest = json.load(open(MASTER_MAN_JSON, "r", encoding="utf-8")) if os.path.exists(MASTER_MAN_JSON) else {}

    todo = []
    skipped = 0
    for rel, cfg in sorted(targets.items()):
        abs_p = os.path.join(CLIENT, rel)
        st = os.stat(abs_p)
        prev = manifest.get(rel)
        if prev and prev.get("size") == st.st_size and prev.get("mtime_ns") == st.st_mtime_ns:
            skipped += 1
        else:
            todo.append((rel, cfg))

    by_grp = {}
    for rel, cfg in targets.items():
        by_grp[cfg["src_group"]] = by_grp.get(cfg["src_group"], 0) + 1
    print(f"[Studio Master Plan] total={len(targets)} (skip={skipped}, todo={len(todo)}) groups={by_grp}", flush=True)
    if args.dry_run or not todo:
        return

    done_cnt = 0
    err_cnt = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = [pool.submit(process_one, it) for it in todo]
        for fut in concurrent.futures.as_completed(futs):
            try:
                rel, rec = fut.result()
                manifest[rel] = rec
                done_cnt += 1
            except Exception as ex:
                err_cnt += 1
                print(f"[ERR] {ex}", flush=True)
            if (done_cnt + err_cnt) % 1000 == 0 or (done_cnt + err_cnt) == len(todo):
                open(MASTER_MAN_JSON, "w", encoding="utf-8").write(json.dumps(manifest, ensure_ascii=False))
                print(f"[Progress] {done_cnt + err_cnt}/{len(todo)} (ok={done_cnt}, err={err_cnt}, elapsed={time.time()-t0:.1f}s)", flush=True)

    open(MASTER_MAN_JSON, "w", encoding="utf-8").write(json.dumps(manifest, ensure_ascii=False, indent=2))
    print(f"[MASTERING COMPLETE] total_manifest={len(manifest)}, ok={done_cnt}, err={err_cnt} in {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
