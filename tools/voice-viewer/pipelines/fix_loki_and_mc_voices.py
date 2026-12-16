"""
Fix Loki (Female Queen) & Sole Male Protagonist (Sung Jinwoo Style) Korean Voices
=================================================================================
Targets:
1. Loki & Tutorial/Prologue Gender-Bent Residuals (Phase 1):
   - `asset/sound/voice/c489_*.ogg` (117), `c224_*.ogg` (14), `m056_*.ogg` (20) from `voice_ko_tts_src/`
     with tail-padding fix (no clipped endings) and high-aura Korean queen VA `c285_true1.ogg` (Natalis / Lim Yoon-seon).
   - ALL Loki scenario voices in `asset/sound/voice/` (~754 files, including `11/12/15/17/18.ogg` & `3000XXXX.ogg`)
   - `sound/tutorial/c224_*.ogg` (8), `sound/tutorial/m049_*.ogg` (6), `sound/tutorial/m051_*.ogg` (8)
   - `sound/sfx_scenario_v008_roki_voice.ogg` & `sound/sfx_scenario_v016_mitra_loki_{1,15}.wav`
   - All remaining untouched `<=5`-digit tutorial/labyrinth & `3000XXXX.ogg` voices of the 139 gender-bent chars + `m056` scenario voices.
2. Sole Male Protagonist (Sung Jinwoo Style, Phase 2):
   - All verified Protagonist (`c000*` / `c444*` / `hero` / `master` / `mitra` / prologue narration `23..31,39.ogg`) scenario voices.
   - Cloned to deep, calm, magnetic Korean adult male VA `c024_true1.ogg` (Jeong Jae-heon, ~120 Hz) via
     adaptive `asetrate` + IndexTTS-2.5 EnhancedCodec s2mel Flow-Matching (with automatic 2nd-pass guard if F0 > 138 Hz).

Hard Constraints:
- NEVER modifies `asset/character/*.pck`, `pack.pck`, `locale.pck`.
- Always backs up untouched originals into `asset/sound/voice_orig_backup/` before overwriting.
- Normalizes active RMS to `-15.5 dBFS` (`-1.0 dBFS` peak ceiling), `44100 Hz` Vorbis `.ogg` (or PCM `.wav` for `.wav` targets).
"""
import argparse
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import zipfile
import numpy as np

PCK_TOOLS = r"d:\code\workspace\gemini\pck_tools"
VIEWER_DIR = r"d:\code\workspace\gemini\dc_model_viewer"
INDEX_TTS_DIR = r"D:\code\aispace\index-tts"
WORKSHOP_VOICE = os.path.dirname(os.path.abspath(__file__))
CLIENT_ROOT = r"d:\code\workspace\gemini\dc_client_files"
CLIENT = os.environ.get("DC_CLIENT_FILES", os.path.join(CLIENT_ROOT, "com.NextFloor.DestinyChild", "files"))
VOICE_DIR = os.path.join(CLIENT, "asset", "sound", "voice")
BACKUP_DIR = os.path.join(CLIENT, "asset", "sound", "voice_orig_backup")
BACKUP_TUT_DIR = os.path.join(BACKUP_DIR, "_sound_tutorial")
BACKUP_SND_DIR = os.path.join(BACKUP_DIR, "_sound")
KO_SRC_DIR = os.path.join(CLIENT, "asset", "sound", "voice_ko_tts_src")
SOUND_DIR = os.path.join(CLIENT, "sound")
TUTORIAL_DIR = os.path.join(SOUND_DIR, "tutorial")
CONDA_PY = os.environ.get("DC_CONDA_PY", r"D:\code\software\conda\python.exe")
SCENARIO_PCK = os.path.join(CLIENT, "asset", "scenario", "script.pck")
DC_DATA_ZIP = os.path.join(CLIENT_ROOT, "dc_data.zip")
MAPPING_JSON = os.path.join(WORKSHOP_VOICE, "va_1to1_mapping.json")
MANIFEST_JSON = os.path.join(BACKUP_DIR, "converted_manifest.json")
JOBS_JSON = os.path.join(BACKUP_DIR, "voice_fix_jobs.json")
OUT_REPORT_JSON = os.path.join(BACKUP_DIR, "voice_fix_results.json")

FFMPEG = os.environ.get(
    "DC_FFMPEG_EXE",
    r"C:\Users\90815\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-7.1.1-full_build\bin\ffmpeg.exe",
)

LOKI_REF_REL = os.path.join("asset", "sound", "voice", "c285_true1.ogg")
JINWOO_REF_REL = os.path.join("asset", "sound", "voice_orig_backup", "c024_true1.ogg")
MC_SPEAKERS = {"hero", "master", "mitra", "주인공"}
MC_PROLOGUE_MONO = {"23.ogg", "24.ogg", "25.ogg", "26.ogg", "27.ogg", "28.ogg", "29.ogg", "30.ogg", "31.ogg", "39.ogg"}


def read_pck_entries_py(pck_path):
    for p in (PCK_TOOLS, VIEWER_DIR):
        if p not in sys.path and os.path.exists(p):
            sys.path.insert(0, p)
    from moc_renderer import read_pck_entries
    return read_pck_entries(pck_path)


def backup_file(src_path, bak_path):
    """Copies src_path -> bak_path ONLY if bak_path does not already exist."""
    os.makedirs(os.path.dirname(bak_path), exist_ok=True)
    if not os.path.exists(bak_path) and os.path.exists(src_path):
        shutil.copy2(src_path, bak_path)


def build_jobs():
    os.makedirs(BACKUP_DIR, exist_ok=True)
    os.makedirs(BACKUP_TUT_DIR, exist_ok=True)
    os.makedirs(BACKUP_SND_DIR, exist_ok=True)

    vfiles = sorted(os.listdir(VOICE_DIR))
    vset = set(vfiles)
    mapping = json.load(open(MAPPING_JSON, "r", encoding="utf-8"))
    prev_man = json.load(open(MANIFEST_JSON, "r", encoding="utf-8")) if os.path.exists(MANIFEST_JSON) else {"files": {}}
    male_bases = {v["speaker"] for v in prev_man.get("files", {}).values() if "speaker" in v}
    male_bases |= set(mapping.keys())

    # Check dc_data.zip sizes so we know if a voice/ file is untouched original
    zip_sizes = {}
    if os.path.exists(DC_DATA_ZIP):
        with zipfile.ZipFile(DC_DATA_ZIP, "r") as zf:
            for info in zf.infolist():
                if "sound/voice/" in info.filename:
                    zip_sizes[info.filename.rsplit("/", 1)[-1]] = info.file_size

    # Parse scenario scripts
    _, ents = read_pck_entries_py(SCENARIO_PCK)
    loki_scen = {}       # fn -> info
    m056_scen = {}       # fn -> info
    other_fem_scen = {}  # fn -> (base, info)
    mc_strict = {}       # fn -> info
    mc_kept = {}         # fn -> info

    for idx, e in enumerate(ents):
        raw = e["data"].decode("utf-8-sig", "ignore")
        try:
            j = json.loads(raw)
        except Exception:
            continue
        if not isinstance(j, dict):
            continue
        for ph_k, ph in j.items():
            if not isinstance(ph, dict):
                continue
            last_c = ""
            last_sp = ""
            # Sort numeric step keys cleanly
            for st_k in sorted(ph.keys(), key=lambda x: int(x) if str(x).isdigit() else 999999):
                st = ph[st_k]
                if not isinstance(st, dict):
                    continue
                ch = str(st.get("char", "")).strip()
                sp = str(st.get("speaker", "")).strip()
                is_exp_ch = bool(ch and ch not in ("none", "same", "keep", "same_full"))
                is_exp_sp = bool(sp and sp not in ("none", "same", "keep", "same_full"))
                if is_exp_ch:
                    last_c = ch
                    if sp in ("same", "same_full", ""):
                        last_sp = ""
                elif ch == "none":
                    last_c = ""
                    if sp in ("same", "same_full", "none", ""):
                        last_sp = ""
                if is_exp_sp:
                    last_sp = sp
                elif sp == "none":
                    last_sp = ""

                vid = str(st.get("voiceid", "")).strip()
                if not vid:
                    continue
                fn = f"{vid}.ogg"
                if fn not in vset:
                    continue

                c_use = last_c
                sp_use = last_sp
                c_base = c_use.split("_")[0] if c_use else ""
                sp_l = sp_use.lower()
                dlg = str(st.get("dialogue", "")).strip()[:80]

                if c_base in ("c489", "c224") or sp_l in ("loki", "roki"):
                    loki_scen[fn] = {"speaker": c_base or "c489", "dlg": dlg, "entry": idx}
                elif c_base == "m056":
                    m056_scen[fn] = {"speaker": "m056", "dlg": dlg, "entry": idx}
                elif sp_l in MC_SPEAKERS or (c_base in ("c000", "c444") and not sp_l):
                    if (is_exp_ch and ch.split("_")[0] in ("c000", "c444") and sp in ("same", "same_full", "keep", "")) or sp.lower() in MC_SPEAKERS:
                        mc_strict[fn] = {"speaker": c_use or sp_use, "dlg": dlg, "entry": idx}
                    else:
                        mc_kept[fn] = {"speaker": c_use or sp_use, "dlg": dlg, "entry": idx}
                elif c_base in male_bases:
                    # Only include untouched tutorial/short (<=5d) or 3000XXXX.ogg residuals
                    if len(vid) <= 5 or vid.startswith("3000"):
                        other_fem_scen[fn] = {"speaker": c_base, "dlg": dlg, "entry": idx}

    # Build Phase 1 (Female / Loki / Tutorial) jobs
    # Each job: {id, group, gender, src, dst, bak, ref, format, channels, shift_mode, priority}
    jobs = []
    seen_dst = set()

    def add_job(job):
        if job["dst"] in seen_dst:
            return
        seen_dst.add(job["dst"])
        jobs.append(job)

    loki_ref_abs = os.path.join(CLIENT, LOKI_REF_REL)

    # 1A. Loki character voices c489* (117) & c224* (14) -> convert from original human VA studio recordings (`bak`)
    # so natural screams, pauses, chuckles, and acting transfer cleanly with tail-padding + c285_true1 queen tone
    for fn in vfiles:
        if fn.startswith(("c489_", "c224_")) and fn.endswith(".ogg"):
            dst = os.path.join(VOICE_DIR, fn)
            bak = os.path.join(BACKUP_DIR, fn)
            backup_file(dst, bak)
            add_job({
                "id": f"char_{fn}", "group": "loki_char", "gender": "F",
                "src": bak, "dst": dst, "bak": bak, "ref": loki_ref_abs,
                "format": "ogg", "channels": 1, "shift_mode": "fem_min195", "priority": 0,
            })

    # 1B. sound/tutorial/c224_*.ogg (8)
    for fn in sorted(os.listdir(TUTORIAL_DIR)):
        if fn.startswith("c224_") and fn.endswith(".ogg"):
            dst = os.path.join(TUTORIAL_DIR, fn)
            bak = os.path.join(BACKUP_TUT_DIR, fn)
            backup_file(dst, bak)
            add_job({
                "id": f"tut_{fn}", "group": "loki_tutorial", "gender": "F",
                "src": bak, "dst": dst, "bak": bak, "ref": loki_ref_abs,
                "format": "ogg", "channels": 1, "shift_mode": "fem_min195", "priority": 0,
            })

    # 1C. sound/sfx_scenario_v008_roki_voice.ogg & sound/sfx_scenario_v016_mitra_loki_1.wav (Loki laugh tail)
    v008_dst = os.path.join(SOUND_DIR, "sfx_scenario_v008_roki_voice.ogg")
    if os.path.exists(v008_dst):
        v008_bak = os.path.join(BACKUP_SND_DIR, "sfx_scenario_v008_roki_voice.ogg")
        backup_file(v008_dst, v008_bak)
        add_job({
            "id": "snd_v008_roki", "group": "loki_sfx_voice", "gender": "F",
            "src": v008_bak, "dst": v008_dst, "bak": v008_bak, "ref": loki_ref_abs,
            "format": "ogg", "channels": 2, "shift_mode": "fem_force116", "priority": 0,
        })

    w1_dst = os.path.join(SOUND_DIR, "sfx_scenario_v016_mitra_loki_1.wav")
    if os.path.exists(w1_dst):
        w1_bak = os.path.join(BACKUP_SND_DIR, "sfx_scenario_v016_mitra_loki_1.wav")
        backup_file(w1_dst, w1_bak)
        add_job({
            "id": "snd_sfx_scenario_v016_mitra_loki_1.wav", "group": "loki_sfx_voice", "gender": "F",
            "src": w1_bak, "dst": w1_dst, "bak": w1_bak, "ref": loki_ref_abs,
            "format": "wav", "channels": 2, "shift_mode": "fem_force116", "priority": 0,
            "sfx_keep_head_sec": 1.25,
        })

    # 1D. ALL Loki scenario voices in asset/sound/voice/ (~754 files)
    for fn, info in sorted(loki_scen.items(), key=lambda kv: (len(kv[0]), kv[0])):
        dst = os.path.join(VOICE_DIR, fn)
        bak = os.path.join(BACKUP_DIR, fn)
        backup_file(dst, bak)
        # Prioritize opening/tutorial (11,12,15,17,18) & 3000* first
        prio = 0 if (len(fn) <= 7 or fn.startswith("3000")) else 1
        add_job({
            "id": f"scen_loki_{fn}", "group": "loki_scenario", "gender": "F",
            "src": bak, "dst": dst, "bak": bak, "ref": loki_ref_abs,
            "format": "ogg", "channels": 1, "shift_mode": "fem_min195", "priority": prio,
            "dlg": info["dlg"],
        })

    # 1E. m056 char + scenario & tutorial m049/m051 & <=5d / 3000* gender-bent residuals
    m056_ref = os.path.join(VOICE_DIR, mapping["m056"]["ref_fn"]) if "m056" in mapping else loki_ref_abs
    for fn in vfiles:
        if fn.startswith("m056_") and fn.endswith(".ogg"):
            dst = os.path.join(VOICE_DIR, fn)
            bak = os.path.join(BACKUP_DIR, fn)
            backup_file(dst, bak)
            add_job({
                "id": f"char_{fn}", "group": "m056_char", "gender": "F",
                "src": bak, "dst": dst, "bak": bak, "ref": m056_ref,
                "format": "ogg", "channels": 1, "shift_mode": "fem_min195", "priority": 1,
            })

    for fn, info in sorted(m056_scen.items()):
        dst = os.path.join(VOICE_DIR, fn)
        bak = os.path.join(BACKUP_DIR, fn)
        backup_file(dst, bak)
        add_job({
            "id": f"scen_m056_{fn}", "group": "m056_scenario", "gender": "F",
            "src": bak, "dst": dst, "bak": bak, "ref": m056_ref,
            "format": "ogg", "channels": 1, "shift_mode": "fem_min195", "priority": 1,
            "dlg": info["dlg"],
        })

    for fn in sorted(os.listdir(TUTORIAL_DIR)):
        if fn.startswith(("m049_", "m051_")) and fn.endswith(".ogg"):
            base = fn.split("_")[0]
            ref_fn = mapping.get(base, {}).get("ref_fn")
            ref_p = os.path.join(VOICE_DIR, ref_fn) if ref_fn else loki_ref_abs
            dst = os.path.join(TUTORIAL_DIR, fn)
            bak = os.path.join(BACKUP_TUT_DIR, fn)
            backup_file(dst, bak)
            add_job({
                "id": f"tut_{fn}", "group": "other_tutorial_fem", "gender": "F",
                "src": bak, "dst": dst, "bak": bak, "ref": ref_p,
                "format": "ogg", "channels": 1, "shift_mode": "fem_min195", "priority": 1,
            })

    for fn, info in sorted(other_fem_scen.items(), key=lambda kv: (len(kv[0]), kv[0])):
        dst = os.path.join(VOICE_DIR, fn)
        # Only process if still untouched original vs dc_data.zip (or already in job list skipped)
        if zip_sizes.get(fn) and os.path.getsize(dst) != zip_sizes[fn]:
            continue
        base = info["speaker"]
        ref_fn = mapping.get(base, {}).get("ref_fn")
        ref_p = os.path.join(VOICE_DIR, ref_fn) if ref_fn else loki_ref_abs
        bak = os.path.join(BACKUP_DIR, fn)
        backup_file(dst, bak)
        add_job({
            "id": f"scen_fem_{fn}", "group": "other_fem_scenario", "gender": "F",
            "src": bak, "dst": dst, "bak": bak, "ref": ref_p,
            "format": "ogg", "channels": 1, "shift_mode": "fem_min195", "priority": 2,
            "dlg": info["dlg"],
        })

    # Phase 2: Sole Male Protagonist (Sung Jinwoo style)
    jinwoo_ref_abs = os.path.join(CLIENT, JINWOO_REF_REL)
    # 2A. sound/sfx_scenario_v016_mitra_loki_15.wav (Mitra charging with Spear of Longinus)
    w15_dst = os.path.join(SOUND_DIR, "sfx_scenario_v016_mitra_loki_15.wav")
    if os.path.exists(w15_dst):
        w15_bak = os.path.join(BACKUP_SND_DIR, "sfx_scenario_v016_mitra_loki_15.wav")
        backup_file(w15_dst, w15_bak)
        add_job({
            "id": "mc_snd_v016_mitra_loki_15.wav", "group": "mc_jinwoo", "gender": "M",
            "src": w15_bak, "dst": w15_dst, "bak": w15_bak, "ref": jinwoo_ref_abs,
            "format": "wav", "channels": 2, "shift_mode": "jinwoo_adaptive", "priority": 10,
            "sfx_keep_head_sec": 0.35, "dlg": "Mitra spear charge cry",
        })

    mc_all = {}
    for fn in sorted(MC_PROLOGUE_MONO):
        if fn in vset:
            mc_all[fn] = {"speaker": "c000_01_mono", "dlg": "prologue narration", "entry": 2441}
    for fn, info in mc_kept.items():
        if fn not in loki_scen and fn not in m056_scen and fn not in other_fem_scen:
            mc_all[fn] = info
    for fn, info in mc_strict.items():
        if fn not in loki_scen and fn not in m056_scen and fn not in other_fem_scen:
            mc_all[fn] = info

    def mc_sort_key(item):
        fn = item[0]
        stem = fn[:-4]
        is_prolog = 0 if len(stem) <= 4 else (1 if stem.startswith("3000") else (2 if len(stem) <= 7 else 3))
        return (is_prolog, len(stem), stem)

    for fn, info in sorted(mc_all.items(), key=mc_sort_key):
        dst = os.path.join(VOICE_DIR, fn)
        if dst in seen_dst:
            continue
        bak = os.path.join(BACKUP_DIR, fn)
        backup_file(dst, bak)
        stem = fn[:-4]
        prio = 10 if (len(stem) <= 4 or stem.startswith("3000")) else 11
        add_job({
            "id": f"mc_{fn}", "group": "mc_jinwoo", "gender": "M",
            "src": bak, "dst": dst, "bak": bak, "ref": jinwoo_ref_abs,
            "format": "ogg", "channels": 1, "shift_mode": "jinwoo_adaptive", "priority": prio,
            "dlg": info.get("dlg", ""),
        })

    open(JOBS_JSON, "w", encoding="utf-8").write(json.dumps(jobs, ensure_ascii=False, indent=2))
    summary = {}
    for j in jobs:
        summary[j["group"]] = summary.get(j["group"], 0) + 1
    return jobs, summary


def master_sfx_hybrid(orig_path, cut_sec, wav22_tail, dst_path, fmt="wav", channels=2, target_db=-14.5):
    """Preserve stereo SFX head [0:cut_sec] and crossfade converted 44.1kHz voice tail cleanly."""
    r_orig = subprocess.run(
        [FFMPEG, "-v", "error", "-i", orig_path, "-ar", "44100", "-ac", "2", "-f", "f32le", "pipe:1"],
        capture_output=True,
    )
    if r_orig.returncode != 0 or len(r_orig.stdout) < 1600:
        return False
    orig_st = np.frombuffer(r_orig.stdout, dtype=np.float32).reshape(-1, 2).copy()

    # Master mono wav22 tail
    sr22 = 22050
    w = wav22_tail.astype(np.float32)
    if np.max(np.abs(w)) > 1.5:
        w /= 32768.0
    frame = int(0.025 * sr22)
    energies = [float(np.mean(w[i : i + frame] ** 2)) for i in range(0, max(1, len(w) - frame), frame)]
    voiced_e = [e for e in energies if e > 2e-5]
    cur_rms = float(np.sqrt(np.mean(voiced_e))) if voiced_e else float(np.sqrt(np.mean(w ** 2) + 1e-9))
    gain = float(np.clip((10.0 ** (target_db / 20.0)) / max(cur_rms, 1e-4), 0.30, 4.5))
    w = np.clip(w * gain, -0.891, 0.891)
    fo = min(int(0.045 * sr22), len(w) // 4)
    if fo > 4:
        w[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)

    r_res = subprocess.run(
        [FFMPEG, "-v", "error", "-f", "f32le", "-ar", "22050", "-ac", "1", "-i", "pipe:0", "-ar", "44100", "-ac", "2", "-f", "f32le", "pipe:1"],
        input=w.tobytes(), capture_output=True,
    )
    if r_res.returncode != 0 or len(r_res.stdout) < 800:
        return False
    tail_st = np.frombuffer(r_res.stdout, dtype=np.float32).reshape(-1, 2).copy()

    cut44 = min(len(orig_st), max(0, int(cut_sec * 44100)))
    xfade = min(int(0.035 * 44100), cut44, len(tail_st))
    head = orig_st[:cut44].copy()
    if xfade > 16:
        fade_out = np.linspace(1.0, 0.0, xfade, dtype=np.float32)[:, None]
        fade_in = 1.0 - fade_out
        blend = head[-xfade:] * fade_out + tail_st[:xfade] * fade_in
        out_st = np.concatenate([head[:-xfade], blend, tail_st[xfade:]], axis=0)
    else:
        out_st = np.concatenate([head, tail_st], axis=0)
    pk = float(np.max(np.abs(out_st))) if len(out_st) else 0.0
    if pk > 0.92:
        out_st *= 0.92 / pk

    tmp_p = dst_path + f".vc_{os.getpid()}_{threading.get_ident()}.{fmt}"
    codec = ["-c:a", "libvorbis", "-q:a", "5"] if fmt == "ogg" else ["-c:a", "pcm_s16le"]
    enc = subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-f", "f32le", "-ar", "44100", "-ac", str(channels), "-i", "pipe:0", *codec, tmp_p],
        input=out_st.astype(np.float32).tobytes(), capture_output=True,
    )
    if enc.returncode == 0 and os.path.exists(tmp_p) and os.path.getsize(tmp_p) > 300:
        os.replace(tmp_p, dst_path)
        return True
    if os.path.exists(tmp_p):
        try:
            os.remove(tmp_p)
        except Exception:
            pass
    return False


def master_and_write(wav22, dst_path, fmt="ogg", channels=1, target_db=-15.5, post_atempo=1.0):
    sr = 22050
    wav = wav22.astype(np.float32)
    if np.max(np.abs(wav)) > 1.5:
        wav = wav / 32768.0
    if post_atempo > 1.04 and len(wav) > int(0.18 * sr):
        r_tp = subprocess.run(
            [FFMPEG, "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "pipe:0",
             "-af", f"atempo={post_atempo:.4f}", "-f", "f32le", "-"],
            input=wav.tobytes(), capture_output=True,
        )
        if r_tp.returncode == 0 and len(r_tp.stdout) > 800:
            wav = np.frombuffer(r_tp.stdout, dtype=np.float32).copy()

    # Gentle digital silence trim (< -50 dBFS) preserving breath tails
    thr = 10.0 ** (-50.0 / 20.0)
    win = int(0.015 * sr)
    if len(wav) > win * 4:
        env = np.convolve(np.abs(wav), np.ones(win, dtype=np.float32) / win, mode="same")
        nz = np.nonzero(env > thr)[0]
        if len(nz) > 10:
            i0 = max(0, int(nz[0]) - int(0.02 * sr))
            i1 = min(len(wav), int(nz[-1]) + int(0.09 * sr))
            wav = wav[i0:i1]

    fi = min(int(0.012 * sr), len(wav) // 4)
    fo = min(int(0.035 * sr), len(wav) // 4)
    if fi > 4:
        wav[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)
    if fo > 4:
        wav[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)

    frame = int(0.025 * sr)
    energies = [float(np.mean(wav[i : i + frame] ** 2)) for i in range(0, max(1, len(wav) - frame), frame)]
    voiced_e = [e for e in energies if e > 2e-5]
    cur_rms = float(np.sqrt(np.mean(voiced_e))) if voiced_e else float(np.sqrt(np.mean(wav ** 2) + 1e-9))
    target_rms = 10.0 ** (target_db / 20.0)
    gain = float(np.clip(target_rms / max(cur_rms, 1e-4), 0.30, 4.5))
    wav = wav * gain
    pk = float(np.max(np.abs(wav))) if len(wav) else 0.0
    if pk > 0.891:
        wav *= 0.891 / pk

    wav_out = np.concatenate([wav, np.zeros(int(0.05 * sr), dtype=np.float32)])
    tmp_p = dst_path + f".vc_{os.getpid()}_{threading.get_ident()}.{fmt}"
    if fmt == "ogg":
        cmd = [FFMPEG, "-y", "-v", "error", "-f", "f32le", "-ar", "22050", "-ac", "1", "-i", "pipe:0",
               "-ar", "44100", "-ac", str(channels), "-c:a", "libvorbis", "-q:a", "5", tmp_p]
    else:
        cmd = [FFMPEG, "-y", "-v", "error", "-f", "f32le", "-ar", "22050", "-ac", "1", "-i", "pipe:0",
               "-ar", "44100", "-ac", str(channels), "-c:a", "pcm_s16le", tmp_p]
    enc = subprocess.run(cmd, input=wav_out.tobytes(), capture_output=True)
    if enc.returncode == 0 and os.path.exists(tmp_p) and os.path.getsize(tmp_p) > 300:
        os.replace(tmp_p, dst_path)
        return True
    if os.path.exists(tmp_p):
        try:
            os.remove(tmp_p)
        except Exception:
            pass
    return False


def run_worker(worker_id, num_workers, phase_filter, max_priority=999):
    os.chdir(INDEX_TTS_DIR)
    for p in (INDEX_TTS_DIR, os.path.join(INDEX_TTS_DIR, "indextts")):
        if p not in sys.path:
            sys.path.insert(0, p)

    import librosa
    import torch
    import torchaudio
    from omegaconf import OmegaConf
    from transformers import SeamlessM4TFeatureExtractor, Wav2Vec2BertModel
    from indextts.codec.models import EnhancedCodec
    from indextts.s2mel.modules.commons import load_checkpoint2, MyModel
    from indextts.s2mel.modules.bigvgan import bigvgan
    from indextts.s2mel.modules.campplus.DTDNN import CAMPPlus
    from indextts.s2mel.modules.audio import mel_spectrogram

    t0 = time.time()
    dev = "cuda:0"
    cfg = OmegaConf.load("checkpoints/config.yaml")
    ext_feat = SeamlessM4TFeatureExtractor.from_pretrained("checkpoints/hf_cache/w2v-bert-2.0", local_files_only=True)
    sem_model = Wav2Vec2BertModel.from_pretrained("checkpoints/hf_cache/w2v-bert-2.0", local_files_only=True).to(dev).bfloat16().eval()
    st_mv = torch.load(os.path.join("checkpoints", cfg.w2v_stat))
    sem_mean, sem_std = st_mv["mean"].to(dev).bfloat16(), torch.sqrt(st_mv["var"]).to(dev).bfloat16()

    sem_codec = EnhancedCodec(**cfg.semantic_codec, cfg=cfg.semantic_codec)
    sem_codec.load_checkpoint("checkpoints/codec.pth")
    sem_codec = sem_codec.to(dev).eval()

    s2mel = MyModel(cfg.s2mel)
    s2mel, _, _, _ = load_checkpoint2(
        s2mel, None, os.path.join("checkpoints", cfg.s2mel_checkpoint),
        load_only_params=True, ignore_modules=[], is_distributed=False,
    )
    s2mel = s2mel.to(dev).eval()
    s2mel.models["cfm"].estimator.setup_caches(max_batch_size=1, max_seq_length=4096)

    camp = CAMPPlus(feat_dim=80, embedding_size=192)
    camp.load_state_dict(torch.load("checkpoints/hf_cache/campplus_cn_common.bin", map_location="cpu"))
    camp = camp.to(dev).eval()

    bvg = bigvgan.BigVGAN.from_pretrained("checkpoints/hf_cache/bigvgan", use_cuda_kernel=False).to(dev)
    bvg.remove_weight_norm()
    bvg.eval()

    sp = cfg.s2mel["preprocess_params"]["spect_params"]
    mel_fn = lambda x: mel_spectrogram(
        x, n_fft=sp["n_fft"], win_size=sp["win_length"], hop_size=sp["hop_length"],
        num_mels=sp["n_mels"], sampling_rate=cfg.s2mel["preprocess_params"]["sr"],
        fmin=sp.get("fmin", 0), fmax=None, center=False,
    )

    @torch.no_grad()
    def get_emb(a16):
        inp = ext_feat(a16, sampling_rate=16000, return_tensors="pt")
        with torch.amp.autocast("cuda", dtype=torch.bfloat16):
            h = sem_model(
                input_features=inp["input_features"].to(dev).bfloat16(),
                attention_mask=inp["attention_mask"].to(dev),
                output_hidden_states=True,
            ).hidden_states[17]
            return ((h - sem_mean) / sem_std).float()

    ref_cache = {}

    def get_ref(ref_path):
        if ref_path in ref_cache:
            return ref_cache[ref_path]
        y_r, sr_r = librosa.load(ref_path, sr=None, mono=True)
        ra = torch.from_numpy(y_r[: int(10.5 * sr_r)]).unsqueeze(0).float()
        r22 = torchaudio.transforms.Resample(sr_r, 22050)(ra)
        r16 = torchaudio.transforms.Resample(sr_r, 16000)(ra)
        with torch.no_grad():
            remb = get_emb(r16)
            rmel = mel_fn(r22.to(dev).float())
            rlen = torch.LongTensor([rmel.size(2)]).to(dev)
            fb = torchaudio.compliance.kaldi.fbank(r16.to(dev), num_mel_bins=80, dither=0, sample_frequency=16000)
            style = camp((fb - fb.mean(dim=0, keepdim=True)).unsqueeze(0))
            pcond = s2mel.models["length_regulator"](remb, ylens=rlen, n_quantizers=3, f0=None)[0]
        ref_cache[ref_path] = (pcond, rmel, style)
        return ref_cache[ref_path]

    def measure_yin_np(wav, sr):
        if len(wav) < int(0.18 * sr):
            return None
        f0 = librosa.yin(wav, fmin=65, fmax=440, sr=sr, frame_length=1024, hop_length=256)
        rms = librosa.feature.rms(y=wav, frame_length=1024, hop_length=256)[0]
        v = f0[(rms > 0.012) & (f0 > 70) & (f0 < 430)]
        return float(np.median(v)) if len(v) >= 4 else None

    resamp_16_to_22 = torchaudio.transforms.Resample(16000, 22050)

    def asetrate_16k(wav_np, in_sr, scale):
        eff_sr = max(8000, int(round(in_sr * scale)))
        if eff_sr == 16000:
            return wav_np.astype(np.float32)
        return librosa.resample(wav_np.astype(np.float32), orig_sr=eff_sr, target_sr=16000).astype(np.float32)

    @torch.no_grad()
    def run_s2mel_once(src16, pcond, rmel, style, steps=16):
        # Cap at 20s max segment; pad 0.14s tail so last syllable never clips
        src16 = src16[: int(20.0 * 16000)]
        pad16 = np.zeros(int(0.14 * 16000), dtype=np.float32)
        s16 = torch.from_numpy(np.concatenate([src16, pad16])).unsqueeze(0).float()
        s22 = resamp_16_to_22(s16)
        semb = get_emb(s16)
        codes, _ = sem_codec.quantize(semb)
        S_inf = sem_codec.decode(codes)
        slen = torch.LongTensor([mel_fn(s22.to(dev).float()).size(2) + 4]).to(dev)
        cond = s2mel.models["length_regulator"](S_inf, ylens=slen, n_quantizers=3, f0=None)[0]
        cat_c = torch.cat([pcond, cond], dim=1)
        with torch.amp.autocast("cuda", dtype=torch.bfloat16):
            vc_mel = s2mel.models["cfm"].inference(
                cat_c, torch.LongTensor([cat_c.size(1)]).to(dev),
                rmel, style, None, steps, inference_cfg_rate=0.72,
            )[:, :, rmel.size(-1) :]
        return bvg(vc_mel.clone().float()).squeeze().cpu().numpy()

    jobs = json.load(open(JOBS_JSON, "r", encoding="utf-8"))
    if phase_filter == "loki":
        jobs = [j for j in jobs if j["gender"] == "F"]
    elif phase_filter == "mc":
        jobs = [j for j in jobs if j["gender"] == "M"]
    jobs = [j for j in jobs if j["priority"] <= max_priority]
    jobs.sort(key=lambda j: (j["priority"], j["id"]))

    import glob
    part_file = os.path.join(BACKUP_DIR, f"vfix_worker_{phase_filter}_{worker_id}.json")
    done_map = json.load(open(part_file, "r", encoding="utf-8")) if os.path.exists(part_file) else {}
    skip_ids = set(done_map.keys())
    for pf in glob.glob(os.path.join(BACKUP_DIR, f"vfix_worker_{phase_filter}_*.json")):
        try:
            skip_ids.update(json.load(open(pf, "r", encoding="utf-8")).keys())
        except Exception:
            pass

    my_jobs = [j for idx, j in enumerate(jobs) if idx % num_workers == worker_id and j["id"] not in skip_ids]
    print(f"[Worker {worker_id}/{num_workers} ({phase_filter})] Loaded models in {time.time()-t0:.1f}s -> {len(my_jobs)} todo (skip={len(skip_ids)})", flush=True)

    cpu_pool = concurrent.futures.ThreadPoolExecutor(max_workers=4)
    pending = []

    for idx, job in enumerate(my_jobs, 1):
        try:
            y_full, sr_s = librosa.load(job["src"], sr=None, mono=True)
            cut_s = job.get("sfx_keep_head_sec")
            y_s = y_full[int(cut_s * sr_s):] if cut_s else y_full
            if len(y_s) < int(0.08 * sr_s):
                continue
            src_f0 = measure_yin_np(y_s, sr_s)
            mode = job["shift_mode"]
            if mode == "fem_force116":
                scale = 1.16
            elif mode == "fem_min195":
                if src_f0 is not None and src_f0 < 195.0:
                    scale = float(np.clip(220.0 / max(src_f0, 95.0), 1.08, 1.34))
                else:
                    scale = 1.0
            elif mode == "jinwoo_adaptive":
                if src_f0 is None:
                    scale = 0.84
                elif src_f0 <= 140.0:
                    scale = 0.90
                elif src_f0 <= 195.0:
                    scale = float(np.clip(126.0 / src_f0, 0.72, 0.90))
                elif src_f0 <= 260.0:
                    scale = 0.72
                else:
                    scale = 0.70
            else:
                scale = 1.0

            s16 = asetrate_16k(y_s, sr_s, scale)
            pcond, rmel, style = get_ref(job["ref"])
            wav22 = run_s2mel_once(s16, pcond, rmel, style, steps=16)
            out_f0 = measure_yin_np(wav22, 22050)
            tot_scale = scale

            # 2-pass guard for extreme deep male lines on Female targets (ensures unmistakably female >= 182 Hz)
            if job["gender"] == "F" and out_f0 is not None and out_f0 < 182.0:
                s2_scale = float(np.clip(215.0 / max(out_f0, 120.0), 1.12, 1.26))
                s16_2 = asetrate_16k(wav22, 22050, s2_scale)
                wav22 = run_s2mel_once(s16_2, pcond, rmel, style, steps=16)
                out_f0 = measure_yin_np(wav22, 22050)

            # 2-pass guard for extreme shrill yells on Jinwoo (ensures <= 135 Hz without vocoder smear)
            if job["gender"] == "M" and out_f0 is not None and out_f0 > 136.0:
                s2_scale = float(np.clip(122.0 / out_f0, 0.76, 0.90))
                s16_2 = asetrate_16k(wav22, 22050, s2_scale)
                wav22 = run_s2mel_once(s16_2, pcond, rmel, style, steps=16)
                out_f0 = measure_yin_np(wav22, 22050)
                tot_scale *= s2_scale

            # Restore natural speech cadence post-BigVGAN when asetrate slowed Jinwoo below 0.86x
            post_atempo = float(np.clip(0.94 / tot_scale, 1.0, 1.55)) if (job["gender"] == "M" and tot_scale < 0.86) else 1.0

            t_db = -14.5 if ("sfx" in job["id"]) else -15.5
            if cut_s:
                fut = cpu_pool.submit(master_sfx_hybrid, job["src"], cut_s, wav22, job["dst"], job["format"], job["channels"], t_db)
            else:
                fut = cpu_pool.submit(master_and_write, wav22, job["dst"], job["format"], job["channels"], t_db, post_atempo)
            pending.append((job, src_f0, out_f0, fut))
        except Exception as e:
            print(f"[Worker {worker_id}] ERR {job['id']}: {e}", flush=True)

        if idx % 25 == 0 or idx == len(my_jobs):
            for j_item, sf0, of0, fut in pending:
                if fut.result():
                    done_map[j_item["id"]] = {
                        "group": j_item["group"],
                        "dst": os.path.relpath(j_item["dst"], CLIENT),
                        "gender": j_item["gender"],
                        "src_f0": round(sf0, 1) if sf0 else None,
                        "out_f0": round(of0, 1) if of0 else None,
                    }
            pending.clear()
            torch.cuda.empty_cache()
            open(part_file, "w", encoding="utf-8").write(json.dumps(done_map, ensure_ascii=False))
            if idx % 100 == 0 or idx == len(my_jobs):
                print(f"[Worker {worker_id} ({phase_filter})] {idx}/{len(my_jobs)} processed (total_done={len(done_map)}, elapsed={time.time()-t0:.1f}s)", flush=True)

    cpu_pool.shutdown(wait=True)
    print(f"[Worker {worker_id} ({phase_filter}) DONE] {len(done_map)} files in {time.time()-t0:.1f}s!", flush=True)


def run_coordinator(phase_filter, num_workers=2, build_only=False, skip_build=False, max_priority=999):
    t0 = time.time()
    if not skip_build:
        try:
            jobs, summary = build_jobs()
        except ModuleNotFoundError:
            # Auto-delegate PCK reading to conda python which has cryptography/yappy
            rc = subprocess.call([CONDA_PY, os.path.abspath(__file__), "--build-only"])
            if rc != 0:
                raise RuntimeError(f"build_jobs subprocess exited with code {rc}")
            jobs = json.load(open(JOBS_JSON, "r", encoding="utf-8"))
            summary = {}
            for j in jobs:
                summary[j["group"]] = summary.get(j["group"], 0) + 1
    else:
        jobs = json.load(open(JOBS_JSON, "r", encoding="utf-8"))
        summary = {}
        for j in jobs:
            summary[j["group"]] = summary.get(j["group"], 0) + 1

    print(f"[Job Plan] Total={len(jobs)} jobs -> {summary}", flush=True)
    if phase_filter == "dry-run" or build_only:
        return

    py_exe = os.path.join(INDEX_TTS_DIR, ".venv", "Scripts", "python.exe")
    procs = []
    for wid in range(num_workers):
        p = subprocess.Popen([
            py_exe, os.path.abspath(__file__),
            "--worker", str(wid), "--num-workers", str(num_workers), "--phase", phase_filter, "--max-priority", str(max_priority),
        ])
        procs.append(p)
    for p in procs:
        rc = p.wait()
        if rc != 0:
            raise RuntimeError(f"Worker exited with code {rc}")

    # Merge results across worker checkpoints
    merged = {}
    for ph in ("loki", "mc", "all"):
        for wid in range(8):
            pf = os.path.join(BACKUP_DIR, f"vfix_worker_{ph}_{wid}.json")
            if os.path.exists(pf):
                merged.update(json.load(open(pf, "r", encoding="utf-8")))
    open(OUT_REPORT_JSON, "w", encoding="utf-8").write(json.dumps(merged, ensure_ascii=False, indent=2))
    print(f"[PHASE {phase_filter} COMPLETE] Merged {len(merged)} completed audio files in {time.time()-t0:.1f}s!", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--worker", type=int, default=-1)
    ap.add_argument("--num-workers", type=int, default=2)
    ap.add_argument("--phase", choices=["dry-run", "loki", "mc", "all"], default="dry-run")
    ap.add_argument("--build-only", action="store_true")
    ap.add_argument("--skip-build", action="store_true")
    ap.add_argument("--max-priority", type=int, default=999)
    args = ap.parse_args()
    if args.worker >= 0:
        run_worker(args.worker, args.num_workers, args.phase, max_priority=args.max_priority)
    else:
        run_coordinator(args.phase, args.num_workers, build_only=args.build_only, skip_build=args.skip_build, max_priority=args.max_priority)
