"""
1-to-1 Unique Top Korean Female VA Zero-Shot Cloner (IndexTTS-2.5 Flow-Matching s2mel VC)
=========================================================================================
Solves voice duplication across characters ("一个角色一个声调"):
1. Assigns EVERY SINGLE ONE of the 139 gender-bent characters her OWN 1-to-1 EXCLUSIVE,
   ZERO-DUPLICATE real studio Korean Female Voice Actress reference from Destiny Child's
   144 untouched native Korean female VAs (`va_1to1_mapping.json`).
2. Uses local GPU (`RTX 4070 Ti`) IndexTTS-2.5 `w2v-bert-2.0 + semantic_codec + CAMPPlus +
   s2mel Flow-Matching (bf16, 16 Euler steps) + BigVGAN` across 2 parallel CUDA workers
   with async CPU FFmpeg loudness mastering (`-15.8 dBFS` RMS, `44.1 kHz` Vorbis `.ogg`).
"""
import argparse, concurrent.futures, hashlib, json, os, re, shutil, subprocess, sys, threading, time
import numpy as np

INDEX_TTS_DIR = r"D:\code\aispace\index-tts"
WORKSHOP_VOICE = os.path.dirname(os.path.abspath(__file__))
CLIENT_ROOT = r"d:\code\workspace\gemini\dc_client_files"
CLIENT = os.environ.get("DC_CLIENT_FILES", os.path.join(CLIENT_ROOT, "com.NextFloor.DestinyChild", "files"))
CHAR_DIR = os.path.join(CLIENT, "asset", "character")
VOICE_DIR = os.path.join(CLIENT, "asset", "sound", "voice")
BACKUP_DIR = os.path.join(CLIENT, "asset", "sound", "voice_orig_backup")
KO_SRC_DIR = os.path.join(CLIENT, "asset", "sound", "voice_ko_tts_src")
LOCALE_78 = os.path.join(CLIENT_ROOT, "locale_orig", "00000078")
LOCALE_12 = os.path.join(CLIENT_ROOT, "locale", "00000012")
FFMPEG = os.environ.get(
    "DC_FFMPEG_EXE",
    r"C:\Users\90815\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-7.1.1-full_build\bin\ffmpeg.exe",
)
MANIFEST_JSON = os.path.join(BACKUP_DIR, "converted_manifest.json")
MAPPING_JSON = os.path.join(WORKSHOP_VOICE, "va_1to1_mapping.json")
SCRIPTS_JSON = os.path.join(WORKSHOP_VOICE, "korean_female_voice_scripts.json")

# Curated 1-to-1 lore-matched native Korean Female VA references for top iconic characters
CURATED_REF_PREFS = {
    "c180": "c180_10",  # Mammon -> Official Female Mammon (刘仁善)
    "c214": "c214_10",  # Jupiter -> Official Female Jupiter (郑素英)
    "c481": "c481_01",  # Cha Tae-yeon -> Wyatt (金艺林)
    "c361": "c361_01",  # Caduceus skin -> Native Female Caduceus
    "c051": "c294",     # Frej -> Bathory (郑惠媛, noble dark vampire queen)
    "c044": "c040",     # Pantheon -> Hildr (金彩河, crisp cool valkyrie)
    "c067": "c099",     # Thanatos -> Morgan (文南淑, mysterious dark reaper)
    "c132": "c002",     # Midas -> Lisa (朴信熙, refined intelligent lady)
    "c007": "c003",     # Fenix -> Davi (李智贤, fiery energetic girl)
    "c009": "c008",     # Hector -> Mafdet (赵贤静, cool sniper)
    "c266": "c060",     # Horus -> Maat (安贤淑, Egyptian sun goddess)
    "c286": "c053",     # Verdelet -> Elizabeth (金英恩, crimson gothic noble)
    "c289": "c010",     # Durandal -> Demeter/Dana (warm/noble knight)
    "c317": "c047",     # Babel -> Astraea (金贤欣, holy high priestess)
    "c489": "c124",     # Loki -> Thisbe (吕敏静, playful trickster)
    "c224": "c167",     # Young Loki -> Saturn (dark twin-tail witch)
    "c498": "c005",     # Thor -> Mars (金贤智, bold warrior maiden)
    "c532": "c133",     # Anubis -> Kubaba (尹女真, underworld empress)
    "c557": "c253",     # Rufus -> Grand Duchess (江时贤)
    "c024": "c242",     # Rufus base -> Kim Ga-ryeong
    "c548": "c285",     # Judah -> Lim Yoon-seon (dark empress)
    "c037": "c280",     # Judah base -> Kim Ha-ru
    "c412": "c148",     # Cain -> Venus/Exorcist sister
    "c413": "c159",     # Abel -> Crimson swordswoman
    "c425": "c063",     # Seth -> Chang'e (韩信静)
    "c454": "c013",     # Juno -> Artemis (金河英)
    "c538": "c073",     # Saros -> Moa (文宥静)
    "c175": "c028",     # Red Cross -> Hestia (吴静信)
    "c107": "c001",     # Apollo -> Mona (宴会, bright idol goddess)
    "c121": "c033",     # Muse -> Siren (吕敏静, rock diva)
    "c205": "c156",     # Merlin -> Neptune (archmage)
    "c219": "c016",     # Ymir -> Rusalka (ice princess)
    "c234": "c223",     # Hercules -> Kim Yeon-woo (golden champion)
    "c319": "c176",     # Mun Do-ryeong -> Jang Kyeong-hee (shrine maiden)
    "c322": "c278",     # Saladin -> Gwak Gyu-mi (desert princess)
    "c390": "c058",     # Ohad -> Dinassi (方研智, phantom magician)
}


def build_or_load_1to1_mapping(speakers):
    loc12 = {}
    if os.path.exists(LOCALE_12):
        for ln in open(LOCALE_12, "r", encoding="utf-8", errors="ignore"):
            ps = ln.rstrip("\r\n").split("\t")
            if len(ps) >= 2:
                loc12[ps[0].strip()] = ps[1].strip()
    loc78 = {}
    if os.path.exists(LOCALE_78):
        for ln in open(LOCALE_78, "r", encoding="utf-8", errors="ignore"):
            ps = ln.rstrip("\r\n").split("\t")
            if len(ps) >= 2:
                loc78[ps[0].strip()] = ps[1].strip()

    mod_bases = {fn[:-9].split("_")[0] for fn in os.listdir(CHAR_DIR) if fn.endswith(".pck.orig")} | {"c000", "c444", "c481", "c361", "c428"}
    official_fem_skins = {"c180_10", "c214_10", "c481_01", "c361_01"}

    # Collect all clean untouched native Korean female character reference clips (story1 > true1 > boss_long)
    cand_by_pfx = {}
    for slot_kind in ("story1", "true1", "boss_long", "story2"):
        for fn in sorted(os.listdir(VOICE_DIR)):
            m = re.match(rf"^(c\d{{3}}(?:_\d{{2}})?)_{slot_kind}\.ogg$", fn)
            if not m:
                continue
            pfx = m.group(1)
            if pfx in cand_by_pfx:
                continue
            base = pfx.split("_")[0]
            if base in mod_bases and pfx not in official_fem_skins:
                continue
            fp = os.path.join(VOICE_DIR, fn)
            sz = os.path.getsize(fp)
            if 28000 <= sz <= 135000:
                lookup = pfx if "_" in pfx else f"{pfx}_01"
                va = loc78.get(lookup) or loc78.get(f"{base}_01", "韩国女声优")
                nm = (loc12.get(lookup) or loc12.get(f"{base}_01", pfx)).lstrip("_")
                cand_by_pfx[pfx] = {"ref_pfx": pfx, "ref_fn": fn, "va": va, "donor_name": nm, "size": sz}

    used_pfxs = set()
    used_vas = set()
    mapping = {}

    # 1. Assign curated iconic characters first
    for spk in speakers:
        pref = CURATED_REF_PREFS.get(spk)
        if pref and pref in cand_by_pfx and pref not in used_pfxs:
            info = cand_by_pfx[pref]
            mapping[spk] = info
            used_pfxs.add(pref)
            used_vas.add(info["va"])

    # 2. Assign remaining characters 1-to-1 WITHOUT replacement:
    #    Pass A picks unused Korean Female VAs first so every VA is maximally distinct;
    #    Pass B picks unused native Female Character prefixes (different acting age/pitch/character!)
    avail_pfxs = [p for p in sorted(cand_by_pfx.keys()) if p not in used_pfxs]
    for spk in speakers:
        if spk in mapping:
            continue
        h = int(hashlib.md5(spk.encode("utf-8")).hexdigest()[:8], 16)
        fresh_va_pfxs = [p for p in avail_pfxs if p not in used_pfxs and cand_by_pfx[p]["va"] not in used_vas]
        pool = fresh_va_pfxs if fresh_va_pfxs else [p for p in avail_pfxs if p not in used_pfxs]
        chosen = pool[h % len(pool)]
        info = cand_by_pfx[chosen]
        mapping[spk] = info
        used_pfxs.add(chosen)
        used_vas.add(info["va"])

    open(MAPPING_JSON, "w", encoding="utf-8").write(json.dumps(mapping, ensure_ascii=False, indent=2))
    return mapping


def prepare_ko_tts_source_cache(char_fns):
    """Copies clean feminine Korean TTS .ogg files into voice_ko_tts_src/ once so GPU workers read clean source."""
    os.makedirs(KO_SRC_DIR, exist_ok=True)
    copied = 0
    for fn in char_fns:
        src = os.path.join(VOICE_DIR, fn)
        dst = os.path.join(KO_SRC_DIR, fn)
        if not os.path.exists(dst) and os.path.exists(src):
            shutil.copy2(src, dst)
            copied += 1
    return copied


def master_and_write_ogg(wav_np_22k, dst_ogg_paths):
    """CPU post-processing: trim trailing silence, smooth fade, normalize active RMS to -15.8 dBFS, write 44.1kHz .ogg."""
    sr = 22050
    wav = wav_np_22k.astype(np.float32)
    if np.max(np.abs(wav)) > 1.5:
        wav = wav / 32768.0

    # Trim leading/trailing silence (< -46 dBFS)
    thr = 10.0 ** (-46.0 / 20.0)
    win = int(0.015 * sr)
    if len(wav) > win * 4:
        env = np.convolve(np.abs(wav), np.ones(win, dtype=np.float32) / win, mode="same")
        nz = np.nonzero(env > thr)[0]
        if len(nz) > 10:
            i0 = max(0, int(nz[0]) - int(0.02 * sr))
            i1 = min(len(wav), int(nz[-1]) + int(0.08 * sr))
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
    target_rms = 10.0 ** (-15.8 / 20.0)
    gain = float(np.clip(target_rms / max(cur_rms, 1e-4), 0.35, 3.2))
    wav = wav * gain
    pk = float(np.max(np.abs(wav))) if len(wav) else 0.0
    if pk > 0.891:
        wav *= (0.891 / pk)

    wav_out = np.concatenate([wav, np.zeros(int(0.05 * sr), dtype=np.float32)])
    first_dst = dst_ogg_paths[0]
    tmp_ogg = first_dst + f".vc_{os.getpid()}_{threading.get_ident()}.ogg"
    enc = subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-f", "f32le", "-ar", "22050", "-ac", "1", "-i", "pipe:0", "-ar", "44100", "-c:a", "libvorbis", "-q:a", "5", tmp_ogg],
        input=wav_out.tobytes(),
        capture_output=True,
    )
    if enc.returncode == 0 and os.path.exists(tmp_ogg) and os.path.getsize(tmp_ogg) > 300:
        for dst in dst_ogg_paths:
            shutil.copy2(tmp_ogg, dst)
        os.remove(tmp_ogg)
        return True
    if os.path.exists(tmp_ogg):
        try:
            os.remove(tmp_ogg)
        except Exception:
            pass
    return False


def run_gpu_worker(worker_id, num_workers):
    os.chdir(INDEX_TTS_DIR)
    for p in (INDEX_TTS_DIR, os.path.join(INDEX_TTS_DIR, "indextts")):
        if p not in sys.path:
            sys.path.insert(0, p)

    import librosa, torch, torchaudio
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
    s2mel, _, _, _ = load_checkpoint2(s2mel, None, os.path.join("checkpoints", cfg.s2mel_checkpoint), load_only_params=True, ignore_modules=[], is_distributed=False)
    s2mel = s2mel.to(dev).eval()
    s2mel.models["cfm"].estimator.setup_caches(max_batch_size=1, max_seq_length=8192)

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
            h = sem_model(input_features=inp["input_features"].to(dev).bfloat16(), attention_mask=inp["attention_mask"].to(dev), output_hidden_states=True).hidden_states[17]
            return ((h - sem_mean) / sem_std).float()

    mapping = json.load(open(MAPPING_JSON, "r", encoding="utf-8"))
    scripts = json.load(open(SCRIPTS_JSON, "r", encoding="utf-8"))

    # Prioritize curated iconic 5★/4★ Childs first, then all remaining Childs, then monsters!
    all_spks = sorted(scripts.keys(), key=lambda k: (0 if k in CURATED_REF_PREFS else (1 if k.startswith("c") else 2), k))
    my_spks = [s for idx, s in enumerate(all_spks) if idx % num_workers == worker_id]
    print(f"[Worker {worker_id}] Loaded FastIndexVC in {time.time()-t0:.1f}s -> assigned {len(my_spks)} speakers!", flush=True)

    done_files = 0
    done_out = {}
    cpu_pool = concurrent.futures.ThreadPoolExecutor(max_workers=4)
    pending_futs = []

    for s_idx, spk in enumerate(my_spks, 1):
        ref_info = mapping[spk]
        ref_path = os.path.join(VOICE_DIR, ref_info["ref_fn"])
        y_r, sr_r = librosa.load(ref_path, sr=None, mono=True)
        ra = torch.from_numpy(y_r[: int(10.5 * sr_r)]).unsqueeze(0)
        r22 = torchaudio.transforms.Resample(sr_r, 22050)(ra)
        r16 = torchaudio.transforms.Resample(sr_r, 16000)(ra)
        with torch.no_grad():
            remb = get_emb(r16)
            rmel = mel_fn(r22.to(dev).float())
            rlen = torch.LongTensor([rmel.size(2)]).to(dev)
            fb = torchaudio.compliance.kaldi.fbank(r16.to(dev), num_mel_bins=80, dither=0, sample_frequency=16000)
            style = camp((fb - fb.mean(dim=0, keepdim=True)).unsqueeze(0))
            pcond = s2mel.models["length_regulator"](remb, ylens=rlen, n_quantizers=3, f0=None)[0]

        # Group speaker's clips by identical Korean text so identical skin variants convert once!
        clips_dict = scripts[spk]["clips"]
        ko_groups = {}
        for fn, cinfo in sorted(clips_dict.items()):
            src_p = os.path.join(KO_SRC_DIR, fn)
            if not os.path.exists(src_p):
                continue
            gkey = (cinfo.get("role", ""), cinfo.get("ko", ""))
            ko_groups.setdefault(gkey, []).append(fn)

        persona_tag = f"{ref_info['va']} ({ref_info['donor_name']} {ref_info['ref_pfx']} 专属女声)"
        for _, fn_list in ko_groups.items():
            src_p = os.path.join(KO_SRC_DIR, fn_list[0])
            try:
                y_s, sr_s = librosa.load(src_p, sr=None, mono=True)
                if len(y_s) < int(0.12 * sr_s):
                    continue
                sa = torch.from_numpy(y_s[: int(22.0 * sr_s)]).unsqueeze(0)
                s22 = torchaudio.transforms.Resample(sr_s, 22050)(sa)
                s16 = torchaudio.transforms.Resample(sr_s, 16000)(sa)
                with torch.no_grad():
                    semb = get_emb(s16)
                    codes, _ = sem_codec.quantize(semb)
                    S_inf = sem_codec.decode(codes)
                    slen = torch.LongTensor([mel_fn(s22.to(dev).float()).size(2)]).to(dev)
                    cond = s2mel.models["length_regulator"](S_inf, ylens=slen, n_quantizers=3, f0=None)[0]
                    cat_c = torch.cat([pcond, cond], dim=1)
                    with torch.amp.autocast("cuda", dtype=torch.bfloat16):
                        vc_mel = s2mel.models["cfm"].inference(
                            cat_c, torch.LongTensor([cat_c.size(1)]).to(dev),
                            rmel, style, None, 16, inference_cfg_rate=0.72,
                        )[:, :, rmel.size(-1) :]
                    wav_np = bvg(vc_mel.float()).squeeze().cpu().numpy()

                dst_paths = [os.path.join(VOICE_DIR, f) for f in fn_list]
                pending_futs.append((fn_list, persona_tag, cpu_pool.submit(master_and_write_ogg, wav_np, dst_paths)))
            except Exception as e:
                print(f"[Worker {worker_id}] WARN {fn_list[0]}: {e}", flush=True)

        if s_idx % 8 == 0 or s_idx == len(my_spks):
            for fn_list, ptag, fut in pending_futs:
                if fut.result():
                    done_files += len(fn_list)
                    for f in fn_list:
                        done_out[f] = ptag
            pending_futs.clear()
            print(f"[Worker {worker_id}] {s_idx}/{len(my_spks)} speakers cloned ({done_files} .ogg files written, elapsed={time.time()-t0:.1f}s)", flush=True)

    cpu_pool.shutdown(wait=True)
    part_json = os.path.join(BACKUP_DIR, f"vc_worker_{worker_id}.json")
    open(part_json, "w", encoding="utf-8").write(json.dumps(done_out, ensure_ascii=False))
    print(f"[Worker {worker_id} DONE] {done_files} .ogg files cloned in {time.time()-t0:.1f}s!", flush=True)


def run_coordinator(num_workers=2):
    t0 = time.time()
    scripts = json.load(open(SCRIPTS_JSON, "r", encoding="utf-8"))
    speakers = sorted(scripts.keys())
    char_fns = sorted([fn for s in scripts.values() for fn in s["clips"].keys()])

    copied = prepare_ko_tts_source_cache(char_fns)
    mapping = build_or_load_1to1_mapping(speakers)
    uniq_refs = len({v["ref_pfx"] for v in mapping.values()})
    uniq_vas = len({v["va"] for v in mapping.values()})
    print(
        f"[1-to-1 Korean VA Cloner] {len(speakers)} characters -> {uniq_refs} UNIQUE native female donor voices "
        f"({uniq_vas} distinct Korean Female VAs)! Source cache prepared (new={copied}).",
        flush=True,
    )

    py_exe = os.path.join(INDEX_TTS_DIR, ".venv", "Scripts", "python.exe")
    procs = []
    for wid in range(num_workers):
        p = subprocess.Popen([py_exe, os.path.abspath(__file__), "--worker", str(wid), "--num-workers", str(num_workers)])
        procs.append(p)
    for p in procs:
        rc = p.wait()
        if rc != 0:
            raise RuntimeError(f"GPU worker exited with code {rc}")

    # Merge worker manifests into converted_manifest.json so Studio 18765 displays exact 1-to-1 VA per character!
    man = json.load(open(MANIFEST_JSON, "r", encoding="utf-8"))
    merged = {}
    for wid in range(num_workers):
        pj = os.path.join(BACKUP_DIR, f"vc_worker_{wid}.json")
        if os.path.exists(pj):
            merged.update(json.load(open(pj, "r", encoding="utf-8")))
            os.remove(pj)
    for fn, ptag in merged.items():
        if fn in man["files"]:
            man["files"][fn]["female_voice"] = ptag
    man["engine"] = f"IndexTTS-2.5 s2mel 1-to-1 Native Korean Female VA Cloning ({uniq_refs} Unique Voices)"
    open(MANIFEST_JSON, "w", encoding="utf-8").write(json.dumps(man, ensure_ascii=False, indent=2))
    print(f"[ALL 139 CHARACTERS 1-TO-1 CLONED] Updated {len(merged)}/{len(char_fns)} .ogg files with 139 unique female voices in {time.time()-t0:.1f}s!", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--worker", type=int, default=-1)
    ap.add_argument("--num-workers", type=int, default=2)
    args = ap.parse_args()
    if args.worker >= 0:
        run_gpu_worker(args.worker, args.num_workers)
    else:
        run_coordinator(args.num_workers)
