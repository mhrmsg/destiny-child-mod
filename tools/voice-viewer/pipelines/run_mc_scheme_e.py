"""
Destiny Child Sole Male Protagonist · Scheme E Full Batch Runner (6,177 Clips)
=============================================================================
Re-synthesizes ONLY Phase 2 `mc_jinwoo` clips (6,177 files) from untouched
originals in `voice_orig_backup/` using the user-approved **Scheme E**:
  - Reference VA: `c125` Artis / Min Seung-woo (민승우 — official Korean VA of Sung Jinwoo!)
    using `c125_story1.ogg + c125_true1.ogg + c125_drive.ogg`
  - 100% ZERO `asetrate`, ZERO `rubberband` pitch-shift, ZERO `atempo` speed warp
  - Pure `IndexTTS-2.5 s2mel` (25 Euler steps, cfg=0.75) direct zero-shot conversion
  - Mastering: `highpass=80Hz + highshelf=4000Hz:+2.0dB + acompressor` -> `-13.2 dB`
    pause-safe commercial mobile game loudness -> `-0.5 dBFS (0.944)` limiter -> 44.1 kHz
    LibVorbis `-q:a 6` `.ogg` (and 0.35s stereo SFX head preserved for `v016_15.wav`).

Strictly preserves Loki / all female audio, `asset/character/*.pck`, `pack.pck`, `locale.pck`.
"""
import argparse
import concurrent.futures
import glob
import json
import os
import subprocess
import sys
import threading
import time
import numpy as np
import librosa
import soundfile as sf

INDEX_TTS_DIR = r"D:\code\aispace\index-tts"
WORKSHOP_VOICE = os.path.dirname(os.path.abspath(__file__))
CLIENT_ROOT = r"d:\code\workspace\gemini\dc_client_files"
CLIENT = os.environ.get("DC_CLIENT_FILES", os.path.join(CLIENT_ROOT, "com.NextFloor.DestinyChild", "files"))
BAK_DIR = os.path.join(CLIENT, "asset", "sound", "voice_orig_backup")
JOBS_JSON = os.path.join(BAK_DIR, "voice_fix_jobs.json")
RESULTS_JSON = os.path.join(BAK_DIR, "voice_fix_results.json")
MASTER_MAN_JSON = os.path.join(BAK_DIR, "studio_master_manifest.json")
FFMPEG = os.environ.get(
    "DC_FFMPEG_EXE",
    r"C:\Users\90815\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-7.1.1-full_build\bin\ffmpeg.exe",
)
REF_FILES = ["c125_story1.ogg", "c125_true1.ogg", "c125_drive.ogg"]


def mc_progression_sort_key(job):
    """Order strictly: Prologue (<=4 digits & v016_15.wav) -> Early/Mid Chapters (5..7d) -> Late Chapters (2xxxxxxx -> 3000xxxx/4xxxxxxx)."""
    fn = os.path.basename(job["dst"])
    stem = os.path.splitext(fn)[0]
    if not stem.isdigit():
        return (0, 0, fn)
    n = int(stem)
    L = len(stem)
    if L <= 4:
        return (0, n, fn)
    if L == 5:
        return (1, n, fn)
    if L == 6:
        return (2, n, fn)
    if L == 7:
        return (3, n, fn)
    if stem.startswith(("3000", "4000")):
        return (5, n, fn)
    return (4, n, fn)


def load_mc_jobs():
    all_jobs = json.load(open(JOBS_JSON, "r", encoding="utf-8"))
    mc_jobs = [j for j in all_jobs if j.get("group") == "mc_jinwoo" and j.get("gender") == "M"]
    # Safety boundary check: never allow non-MC destinations
    for j in mc_jobs:
        rel = os.path.relpath(j["dst"], CLIENT).replace("\\", "/")
        if not (
            (rel.startswith("asset/sound/voice/") and os.path.splitext(os.path.basename(rel))[0].isdigit() and rel.endswith(".ogg"))
            or rel == "sound/sfx_scenario_v016_mitra_loki_15.wav"
        ):
            raise RuntimeError(f"Unsafe destination outside MC boundary: {rel}")
        if not os.path.exists(j["src"]):
            raise FileNotFoundError(f"Missing untouched backup source: {j['src']}")
    mc_jobs.sort(key=mc_progression_sort_key)
    return mc_jobs


def quick_audio_stats(y, sr=44100):
    if len(y) < int(0.08 * sr):
        return {}
    dur = len(y) / sr
    frame = max(64, int(0.025 * sr))
    ens = [float(np.mean(y[i : i + frame] ** 2)) for i in range(0, max(1, len(y) - frame), frame)]
    ve = [e for e in ens if e > 4e-4]
    act_db = float(10.0 * np.log10(np.mean(ve))) if ve else float(10.0 * np.log10(float(np.mean(y ** 2)) + 1e-9))
    mean_db = float(10.0 * np.log10(float(np.mean(y ** 2)) + 1e-9))
    peak_db = float(20.0 * np.log10(float(np.max(np.abs(y))) + 1e-9))
    # Fast YIN F0 on active frames
    rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=512)[0]
    act = rms > 0.012
    f0_med = None
    if np.sum(act) >= 4:
        f0 = librosa.yin(y, fmin=65, fmax=380, sr=sr, frame_length=1024, hop_length=512)
        v = f0[act & (f0 > 70) & (f0 < 360)]
        if len(v) >= 3:
            f0_med = round(float(np.median(v)), 1)
    return {
        "dur": round(dur, 2),
        "out_f0": f0_med,
        "mean_db": round(mean_db, 2),
        "active_db": round(act_db, 2),
        "peak_db": round(peak_db, 2),
    }


def _master_mono_22k_to_44k(wav22):
    sr = 22050
    w = wav22.astype(np.float32)
    if np.max(np.abs(w)) > 1.5:
        w = w / 32768.0

    # Trim dead digital silence (< -48 dBFS) preserving breath heads & tails
    thr = 10.0 ** (-48.0 / 20.0)
    win = int(0.015 * sr)
    if len(w) > win * 4:
        env = np.convolve(np.abs(w), np.ones(win, dtype=np.float32) / win, mode="same")
        nz = np.nonzero(env > thr)[0]
        if len(nz) > 10:
            i0 = max(0, int(nz[0]) - int(0.025 * sr))
            i1 = min(len(w), int(nz[-1]) + int(0.095 * sr))
            w = w[i0:i1]

    af_str = "highpass=f=80,highshelf=f=4000:g=2.0,acompressor=threshold=-20dB:ratio=2.4:attack=5:release=60:makeup=1dB"
    r1 = subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "pipe:0",
         "-af", af_str, "-ar", "44100", "-ac", "1", "-f", "f32le", "-"],
        input=w.tobytes(), capture_output=True,
    )
    if r1.returncode != 0 or len(r1.stdout) < 400:
        raise RuntimeError(f"ffmpeg pre-master failed: {r1.stderr.decode(errors='ignore')}")
    y44 = np.frombuffer(r1.stdout, dtype=np.float32).copy()

    sr44 = 44100
    fr = int(0.025 * sr44)
    ens = [float(np.mean(y44[i : i + fr] ** 2)) for i in range(0, max(1, len(y44) - fr), fr)]
    ve = [e for e in ens if e > 4e-4]
    act_db = 10.0 * np.log10(np.mean(ve)) if ve else 10.0 * np.log10(float(np.mean(y44 ** 2)) + 1e-9)
    ovr_db = 10.0 * np.log10(float(np.mean(y44 ** 2)) + 1e-9)
    gain_db = float(np.clip(min(-13.2 - ovr_db, -10.8 - act_db, 11.5), -3.0, 11.5))
    y44 = y44 * (10.0 ** (gain_db / 20.0))

    fi = min(int(0.010 * sr44), len(y44) // 4)
    fo = min(int(0.032 * sr44), len(y44) // 4)
    if fi > 4:
        y44[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)
    if fo > 4:
        y44[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)

    r_lim = subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-f", "f32le", "-ar", "44100", "-ac", "1", "-i", "pipe:0",
         "-af", "alimiter=limit=0.944:attack=2:release=35:level=disabled", "-f", "f32le", "-"],
        input=y44.tobytes(), capture_output=True,
    )
    if r_lim.returncode == 0 and len(r_lim.stdout) >= len(y44) * 4:
        y44 = np.frombuffer(r_lim.stdout, dtype=np.float32).copy()
    pk = float(np.max(np.abs(y44))) if len(y44) else 0.0
    if pk > 0.944:
        y44 *= 0.944 / pk
    y44 = np.concatenate([y44, np.zeros(int(0.055 * sr44), dtype=np.float32)])
    return y44


def master_and_write_job(job, wav22):
    dst_path = job["dst"]
    os.makedirs(os.path.dirname(dst_path), exist_ok=True)
    tmp_p = dst_path + f".mc_e_{os.getpid()}_{threading.get_ident()}.{job['format']}"

    try:
        cut_s = job.get("sfx_keep_head_sec")
        if cut_s:
            r_orig = subprocess.run(
                [FFMPEG, "-v", "error", "-i", job["src"], "-ar", "44100", "-ac", "2", "-f", "f32le", "pipe:1"],
                capture_output=True,
            )
            if r_orig.returncode != 0 or len(r_orig.stdout) < 1600:
                return None
            orig_st = np.frombuffer(r_orig.stdout, dtype=np.float32).reshape(-1, 2).copy()
            tail44_mono = _master_mono_22k_to_44k(wav22)
            tail_st = np.repeat(tail44_mono[:, None], 2, axis=1)
            cut44 = min(len(orig_st), max(0, int(cut_s * 44100)))
            xfade = min(int(0.030 * 44100), cut44, len(tail_st))
            head = orig_st[:cut44].copy()
            if xfade > 16:
                fo = np.linspace(1.0, 0.0, xfade, dtype=np.float32)[:, None]
                fi = 1.0 - fo
                out_st = np.concatenate([head[:-xfade], head[-xfade:] * fo + tail_st[:xfade] * fi, tail_st[xfade:]], axis=0)
            else:
                out_st = np.concatenate([head, tail_st], axis=0)
            pk = float(np.max(np.abs(out_st))) if len(out_st) else 0.0
            if pk > 0.944:
                out_st *= 0.944 / pk
            subprocess.run(
                [FFMPEG, "-y", "-v", "error", "-f", "f32le", "-ar", "44100", "-ac", "2", "-i", "pipe:0",
                 "-c:a", "pcm_s16le", tmp_p],
                input=out_st.astype(np.float32).tobytes(), check=True, capture_output=True,
            )
            os.replace(tmp_p, dst_path)
            st_stats = quick_audio_stats(np.mean(out_st, axis=1), 44100)
            return st_stats
        else:
            y44 = _master_mono_22k_to_44k(wav22)
            subprocess.run(
                [FFMPEG, "-y", "-v", "error", "-f", "f32le", "-ar", "44100", "-ac", "1", "-i", "pipe:0",
                 "-c:a", "libvorbis", "-q:a", "6", tmp_p],
                input=y44.tobytes(), check=True, capture_output=True,
            )
            if os.path.exists(tmp_p) and os.path.getsize(tmp_p) > 300:
                os.replace(tmp_p, dst_path)
                return quick_audio_stats(y44, 44100)
            return None
    finally:
        if os.path.exists(tmp_p):
            try:
                os.remove(tmp_p)
            except Exception:
                pass


def run_worker(worker_id, num_workers):
    os.chdir(INDEX_TTS_DIR)
    for p in (INDEX_TTS_DIR, os.path.join(INDEX_TTS_DIR, "indextts")):
        if p not in sys.path:
            sys.path.insert(0, p)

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
    s2mel.models["cfm"].estimator.setup_caches(max_batch_size=1, max_seq_length=6144)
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

    # Build Scheme E reference (c125 Artis / Min Seung-woo — Sung Jinwoo VA)
    ys = []
    for rfn in REF_FILES:
        y_r, _ = librosa.load(os.path.join(BAK_DIR, rfn), sr=22050, mono=True)
        rms = librosa.feature.rms(y=y_r, frame_length=512, hop_length=128)[0]
        nz = np.nonzero(rms > 0.008)[0]
        if len(nz) > 4:
            y_r = y_r[max(0, nz[0] * 128 - 1100) : min(len(y_r), nz[-1] * 128 + 2200)]
        ys.extend([y_r, np.zeros(int(0.18 * 22050), dtype=np.float32)])
    y_cat = np.concatenate(ys)[: int(10.5 * 22050)]
    ra = torch.from_numpy(y_cat).unsqueeze(0).float()
    r16 = torchaudio.transforms.Resample(22050, 16000)(ra)
    with torch.no_grad():
        remb = get_emb(r16)
        rmel = mel_fn(ra.to(dev).float())
        rlen = torch.LongTensor([rmel.size(2)]).to(dev)
        fb = torchaudio.compliance.kaldi.fbank(r16.to(dev), num_mel_bins=80, dither=0, sample_frequency=16000)
        style = camp((fb - fb.mean(dim=0, keepdim=True)).unsqueeze(0))
        pcond = s2mel.models["length_regulator"](remb, ylens=rlen, n_quantizers=3, f0=None)[0]

    resamp_16_to_22 = torchaudio.transforms.Resample(16000, 22050)

    @torch.no_grad()
    def run_s2mel_once(src16):
        src16 = src16[: int(25.0 * 16000)]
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
                rmel, style, None, 25, inference_cfg_rate=0.75,
            )[:, :, rmel.size(-1) :]
        return bvg(vc_mel.clone().float()).squeeze().cpu().numpy()

    jobs = load_mc_jobs()
    part_file = os.path.join(BAK_DIR, f"mc_scheme_e_worker_{worker_id}.json")
    done_map = json.load(open(part_file, "r", encoding="utf-8")) if os.path.exists(part_file) else {}
    skip_ids = set(done_map.keys())
    for pf in glob.glob(os.path.join(BAK_DIR, "mc_scheme_e_worker_*.json")):
        try:
            skip_ids.update(json.load(open(pf, "r", encoding="utf-8")).keys())
        except Exception:
            pass

    my_jobs = [j for idx, j in enumerate(jobs) if idx % num_workers == worker_id and j["id"] not in skip_ids]
    print(f"[SchemeE Worker {worker_id}/{num_workers}] Loaded models in {time.time()-t0:.1f}s -> {len(my_jobs)} todo (skip={len(skip_ids)})", flush=True)

    cpu_pool = concurrent.futures.ThreadPoolExecutor(max_workers=4)
    pending = []

    for idx, job in enumerate(my_jobs, 1):
        try:
            y_full, sr_s = librosa.load(job["src"], sr=16000, mono=True)
            cut_s = job.get("sfx_keep_head_sec")
            y_s = y_full[int(cut_s * 16000) :] if cut_s else y_full
            if len(y_s) < int(0.08 * 16000):
                y_s = y_full
            # 100% ZERO asetrate, ZERO rubberband, ZERO time-stretch!
            wav22 = run_s2mel_once(y_s.astype(np.float32))
            fut = cpu_pool.submit(master_and_write_job, job, wav22)
            pending.append((job, fut))
        except Exception as e:
            print(f"[Worker {worker_id}] ERR {job['id']}: {e}", flush=True)

        if idx % 25 == 0 or idx == len(my_jobs):
            for j_item, fut in pending:
                st = fut.result()
                if st:
                    rel = os.path.relpath(j_item["dst"], CLIENT).replace("\\", "/")
                    done_map[j_item["id"]] = {
                        "group": "mc_jinwoo",
                        "scheme": "E_c125_minseungwoo_zero_shift",
                        "dst": rel,
                        "gender": "M",
                        **st,
                    }
            pending.clear()
            torch.cuda.empty_cache()
            tmp_pf = part_file + f".tmp_{os.getpid()}"
            open(tmp_pf, "w", encoding="utf-8").write(json.dumps(done_map, ensure_ascii=False))
            os.replace(tmp_pf, part_file)
            if idx % 100 == 0 or idx == len(my_jobs):
                rate = idx / max(1e-3, time.time() - t0)
                eta = (len(my_jobs) - idx) / max(rate, 1e-3)
                print(f"[SchemeE Worker {worker_id}] {idx}/{len(my_jobs)} ({rate:.2f} clips/s, ETA {eta/60:.1f}m, total_done={len(done_map)})", flush=True)

    cpu_pool.shutdown(wait=True)
    print(f"[SchemeE Worker {worker_id} DONE] {len(done_map)} files in {(time.time()-t0)/60:.1f}m!", flush=True)


def finalize_and_verify(jobs):
    merged_mc = {}
    for pf in sorted(glob.glob(os.path.join(BAK_DIR, "mc_scheme_e_worker_*.json"))):
        merged_mc.update(json.load(open(pf, "r", encoding="utf-8")))
    print(f"[Finalize] Merged Scheme E MC entries: {len(merged_mc)} / {len(jobs)}", flush=True)

    # Full soundfile integrity check across ALL 6,177 MC files!
    bad = []
    durs, means, peaks, f0s = [], [], [], []
    master_man = json.load(open(MASTER_MAN_JSON, "r", encoding="utf-8")) if os.path.exists(MASTER_MAN_JSON) else {}

    for j in jobs:
        dst = j["dst"]
        rel = os.path.relpath(dst, CLIENT).replace("\\", "/")
        if not os.path.exists(dst):
            bad.append((rel, "missing"))
            continue
        try:
            y, sr = sf.read(dst, dtype="float32", always_2d=False)
            if sr != 44100:
                bad.append((rel, f"sr={sr}"))
                continue
            ym = y if y.ndim == 1 else np.mean(y, axis=1)
            dur = len(ym) / sr
            if dur < 0.08:
                bad.append((rel, f"too_short={dur:.3f}s"))
                continue
            mean_db = float(10.0 * np.log10(float(np.mean(ym ** 2)) + 1e-9))
            peak_db = float(20.0 * np.log10(float(np.max(np.abs(y))) + 1e-9))
            if mean_db < -40.0:
                bad.append((rel, f"silent={mean_db:.1f}dB"))
                continue
            durs.append(dur)
            means.append(mean_db)
            peaks.append(peak_db)
            st_stat = os.stat(dst)
            master_man[rel] = {
                "size": st_stat.st_size,
                "mtime_ns": st_stat.st_mtime_ns,
                "mode": "M",
                "group": "mc_jinwoo",
                "scheme": "E_c125_minseungwoo_zero_shift",
                "est_mean_db": round(mean_db, 2),
                "est_max_db": round(peak_db, 2),
            }
            if j["id"] in merged_mc and merged_mc[j["id"]].get("out_f0"):
                f0s.append(merged_mc[j["id"]]["out_f0"])
        except Exception as e:
            bad.append((rel, str(e)))

    # Update voice_fix_results.json ONLY for mc_* keys (preserving Loki/female untouched!)
    if os.path.exists(RESULTS_JSON):
        res_all = json.load(open(RESULTS_JSON, "r", encoding="utf-8"))
    else:
        res_all = {}
    for k, v in merged_mc.items():
        res_all[k] = v
    open(RESULTS_JSON, "w", encoding="utf-8").write(json.dumps(res_all, ensure_ascii=False, indent=2))
    open(MASTER_MAN_JSON, "w", encoding="utf-8").write(json.dumps(master_man, ensure_ascii=False, indent=2))

    summary = {
        "total_jobs": len(jobs),
        "merged_mc": len(merged_mc),
        "verified_ok": len(jobs) - len(bad),
        "bad_count": len(bad),
        "bad_samples": bad[:20],
        "dur_min_med_max": [round(min(durs), 2), round(float(np.median(durs)), 2), round(max(durs), 2)] if durs else [],
        "mean_db_p10_med_p90": [round(float(np.percentile(means, 10)), 2), round(float(np.median(means)), 2), round(float(np.percentile(means, 90)), 2)] if means else [],
        "peak_db_med_max": [round(float(np.median(peaks)), 2), round(max(peaks), 2)] if peaks else [],
        "f0_p10_med_p90": [round(float(np.percentile(f0s, 10)), 1), round(float(np.median(f0s)), 1), round(float(np.percentile(f0s, 90)), 1)] if f0s else [],
    }
    summary_p = os.path.join(BAK_DIR, "mc_scheme_e_verify.json")
    open(summary_p, "w", encoding="utf-8").write(json.dumps(summary, ensure_ascii=False, indent=2))
    print("[Verify Summary]", json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    if bad:
        raise RuntimeError(f"Verification found {len(bad)} failed clips!")


def run_coordinator(num_workers=2, verify_only=False):
    jobs = load_mc_jobs()
    print(f"[Scheme E Coordinator] Loaded {len(jobs)} mc_jinwoo jobs (Tier 0 first: {[os.path.basename(j['dst']) for j in jobs[:8]]})", flush=True)
    if verify_only:
        finalize_and_verify(jobs)
        return

    py_exe = os.path.join(INDEX_TTS_DIR, ".venv", "Scripts", "python.exe")
    procs = []
    for wid in range(num_workers):
        p = subprocess.Popen([py_exe, os.path.abspath(__file__), "--worker", str(wid), "--num-workers", str(num_workers)])
        procs.append(p)
    for p in procs:
        rc = p.wait()
        if rc != 0:
            raise RuntimeError(f"Worker exited with code {rc}")
    finalize_and_verify(jobs)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--worker", type=int, default=-1)
    ap.add_argument("--num-workers", type=int, default=2)
    ap.add_argument("--verify-only", action="store_true")
    args = ap.parse_args()
    if args.worker >= 0:
        run_worker(args.worker, args.num_workers)
    else:
        run_coordinator(args.num_workers, verify_only=args.verify_only)
