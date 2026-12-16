"""
Destiny Child Sole Male Protagonist (Sung Jinwoo Style) 5-Scheme Audition Generator
===================================================================================
Generates ONLY 3 classic MC lines (19.ogg, 25.ogg, 36.ogg) across:
  - ORIG: Untouched original Korean protagonist voice (`voice_orig_backup/`)
  - OLD : Previous muffled c024 + asetrate client voice (`asset/sound/voice/`)
  - A   : Cold & Sharp Blade Prince — Frej c051 (Park Sung-tae / 朴星泰)
  - B   : Elegant & Crisp Strategist — Shadow Midas c132_10 (Choi Jae-ho / 崔载昊)
  - C   : Bright & Heroic Young King — Phantom Durandal c289 (Kim Young-chan / 金英灿)
  - D   : Magnetic & Clean Shadow Lord — Thanatos c067 (Lee Kyung-won / 李江源)
  - E   : 100% Zero-Shift Pure Clone — Real Sung Jinwoo Korean VA! Artis c125 (Min Seung-woo / 闵胜雨)

NEVER modifies client audio (`asset/sound/voice/`) or runs full batch!
Outputs `.wav` + `.ogg` and `audition_meta.json` under `mc_audition/`.
"""
import json
import os
import shutil
import subprocess
import sys
import time
import numpy as np
import librosa

INDEX_TTS_DIR = r"D:\code\aispace\index-tts"
WORKSHOP_VOICE = os.path.dirname(os.path.abspath(__file__))
AUDITION_DIR = os.path.join(WORKSHOP_VOICE, "mc_audition")
AUDIO_OUT_DIR = os.path.join(AUDITION_DIR, "audio")
CLIENT = r"d:\code\workspace\gemini\dc_client_files\com.NextFloor.DestinyChild\files"
VOICE_DIR = os.path.join(CLIENT, "asset", "sound", "voice")
BAK_DIR = os.path.join(CLIENT, "asset", "sound", "voice_orig_backup")
FFMPEG = os.environ.get(
    "DC_FFMPEG_EXE",
    r"C:\Users\90815\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-7.1.1-full_build\bin\ffmpeg.exe",
)

MC_LINES = [
    {
        "id": "19",
        "fn": "19.ogg",
        "scene": "情绪爆发 / 开局苏醒惊呼",
        "zh": "呼…呼…这是什么!?",
    },
    {
        "id": "25",
        "fn": "25.ogg",
        "scene": "冷静独白 / 序幕内心旁白",
        "zh": "世界被欲望填满了。",
    },
    {
        "id": "36",
        "fn": "36.ogg",
        "scene": "互动对话 / 质问莫娜",
        "zh": "什么魔王争夺战，你在说什么啊？呀，别动那个！",
    },
]

SCHEMES = [
    {
        "key": "A",
        "name": "方案 A · 冷峻锐利剑锋型",
        "style_tag": "冷峻锐利 · 锋芒压迫感",
        "char_ref": "弗雷 (c051)",
        "va_name": "朴星泰 (박성태)",
        "ref_files": ["c051_story2.ogg"],
        "max_f0_guard": 175.0,
        "target_f0_high": 160.0,
        "eq_filter": "highpass=f=85,equalizer=f=2800:t=q:w=1.2:g=1.2,highshelf=f=4200:g=2.0",
        "desc": "完全弃用 asetrate，原速送入 IndexTTS-2.5 s2mel；仅对 >175 Hz 激昂高音做共振峰保持型微调，咬字锐利、锋芒感强，适合霸气冷峻的剑锋程肖宇。",
    },
    {
        "key": "B",
        "name": "方案 B · 优雅清冽智性型",
        "style_tag": "优雅清冽 · 冷静沉稳",
        "char_ref": "影子弥达斯 (c132_10)",
        "va_name": "崔载昊 (최재호)",
        "ref_files": ["c132_10_true2.ogg", "c132_10_story2.ogg"],
        "max_f0_guard": 170.0,
        "target_f0_high": 152.0,
        "eq_filter": "highpass=f=85,equalizer=f=250:t=q:w=1.1:g=-1.2,highshelf=f=4000:g=2.2",
        "desc": "零 asetrate 原速直转 + 共振峰保持稳音高，声线清冽克制、咬字从容优雅，最接近觉醒后期游刃有余、运筹帷幄的暗影君王气质。",
    },
    {
        "key": "C",
        "name": "方案 C · 热血干脆王者型",
        "style_tag": "热血干脆 · 少年王者",
        "char_ref": "幻影杜兰达 (c289)",
        "va_name": "金英灿 (김영찬)",
        "ref_files": ["c289_story1.ogg"],
        "max_f0_guard": 175.0,
        "target_f0_high": 158.0,
        "eq_filter": "highpass=f=85,highshelf=f=4500:g=1.8",
        "desc": "高频明亮度最高（2~8 kHz 泛音占比 >20%），零 asetrate 原速迁移，语调果断英气、充满活力与少年王者气场，彻底告别发闷老气。",
    },
    {
        "key": "D",
        "name": "方案 D · 磁性清爽暗影型",
        "style_tag": "磁性低沉 · 清爽通透",
        "char_ref": "未知塔纳托斯 (c067)",
        "va_name": "李江源 (이경원)",
        "ref_files": ["c067_true2.ogg", "c067_skill.ogg"],
        "max_f0_guard": 170.0,
        "target_f0_high": 148.0,
        "eq_filter": "highpass=f=85,equalizer=f=260:t=q:w=1.2:g=-1.8,equalizer=f=3500:t=q:w=1.2:g=2.6",
        "desc": "中低音极具磁性却绝不压闷：先削去 260 Hz 厚重低频再提亮 3.5 kHz 咬字齿音，配合共振峰保持稳控，呈现低而不哑的暗影魅惑青年音。",
    },
    {
        "key": "E",
        "name": "方案 E · 程肖宇本尊原配零降频直出",
        "style_tag": "原配本尊 · 100%零降频",
        "char_ref": "地上的阿提斯 (c125)",
        "va_name": "闵胜雨 (민승우 · 程肖宇韩配本人!)",
        "ref_files": ["c125_story1.ogg", "c125_true1.ogg", "c125_drive.ogg"],
        "max_f0_guard": 9999.0,  # ZERO pitch shift at all!
        "target_f0_high": 9999.0,
        "eq_filter": "highpass=f=80,highshelf=f=4000:g=2.0",
        "desc": "惊喜彩蛋：《天命之子》c125 原配正是《我独自升级》动画程肖宇韩配声优闵胜雨本人！100% 不用 asetrate 也不用任何移调，完整保留原演出全部情绪张力与高频泛音，纯由 IndexTTS-2.5 s2mel 零样本直出！",
    },
]


def measure_audio_np(y, sr):
    if len(y) < int(0.12 * sr):
        return {}
    dur = len(y) / sr
    frame = max(64, int(0.025 * sr))
    hop = max(32, int(0.012 * sr))
    rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=256)[0]
    act = rms > 0.012
    f0 = librosa.yin(y, fmin=65, fmax=400, sr=sr, frame_length=1024, hop_length=256)
    v = f0[act & (f0 > 70) & (f0 < 380)]
    y_act = y[np.abs(y) > 0.01] if np.sum(np.abs(y) > 0.01) > 1024 else y
    S = np.abs(librosa.stft(y_act, n_fft=1024, hop_length=256))
    freqs = librosa.fft_frequencies(sr=sr, n_fft=1024)
    cent = float(np.median(librosa.feature.spectral_centroid(S=S, freq=freqs)[0]))
    m_hi = (freqs >= 2000) & (freqs <= 8000)
    m_lo = (freqs >= 80) & (freqs < 2000)
    hi = float(np.sum(S[m_hi, :] ** 2)) / (float(np.sum(S[m_hi, :] ** 2)) + float(np.sum(S[m_lo, :] ** 2)) + 1e-12)

    ens = [float(np.mean(y[i : i + frame] ** 2)) for i in range(0, max(1, len(y) - frame), frame)]
    ve = [e for e in ens if e > 4e-4]
    act_db = float(10.0 * np.log10(np.mean(ve))) if ve else float(10.0 * np.log10(float(np.mean(y ** 2)) + 1e-9))
    mean_db = float(10.0 * np.log10(float(np.mean(y ** 2)) + 1e-9))
    peak_db = float(20.0 * np.log10(float(np.max(np.abs(y))) + 1e-9))
    return {
        "dur": round(dur, 2),
        "f0_med": round(float(np.median(v)), 1) if len(v) else None,
        "f0_iqr": round(float(np.percentile(v, 75) - np.percentile(v, 25)), 1) if len(v) > 4 else 0.0,
        "centroid": round(cent, 0),
        "hi_2k_8k_pct": round(hi * 100, 1),
        "mean_db": round(mean_db, 2),
        "active_db": round(act_db, 2),
        "peak_db": round(peak_db, 2),
    }


def export_mastered_pair(wav22, wav_out_path, ogg_out_path, eq_filter="", rb_pitch_ratio=1.0):
    """Master 22050 Hz float32 mono -> crisp 44100 Hz commercial -13.2 dB WAV & OGG."""
    sr = 22050
    w = wav22.astype(np.float32)
    if np.max(np.abs(w)) > 1.5:
        w = w / 32768.0

    # Trim dead digital silence (< -48 dBFS) while preserving breath heads & natural tails
    thr = 10.0 ** (-48.0 / 20.0)
    win = int(0.015 * sr)
    if len(w) > win * 4:
        env = np.convolve(np.abs(w), np.ones(win, dtype=np.float32) / win, mode="same")
        nz = np.nonzero(env > thr)[0]
        if len(nz) > 10:
            i0 = max(0, int(nz[0]) - int(0.025 * sr))
            i1 = min(len(w), int(nz[-1]) + int(0.095 * sr))
            w = w[i0:i1]

    # Build FFmpeg pre-master chain (NO asetrate!) -> resample to 44.1 kHz
    af_parts = []
    if rb_pitch_ratio < 0.99:
        af_parts.append(f"rubberband=pitch={rb_pitch_ratio:.4f}:formant=preserved:pitchq=consistency:transients=crisp")
    if eq_filter:
        af_parts.append(eq_filter)
    af_parts.append("acompressor=threshold=-20dB:ratio=2.4:attack=5:release=60:makeup=1dB")
    af_str = ",".join(af_parts)

    r1 = subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "pipe:0",
         "-af", af_str, "-ar", "44100", "-ac", "1", "-f", "f32le", "-"],
        input=w.tobytes(), capture_output=True,
    )
    if r1.returncode != 0 or len(r1.stdout) < 800:
        raise RuntimeError(f"FFmpeg master chain failed: {r1.stderr.decode(errors='ignore')}")
    y44 = np.frombuffer(r1.stdout, dtype=np.float32).copy()

    # Commercial mobile game target loudness: -13.2 dB overall mean (active <= -10.8 dBFS)
    sr44 = 44100
    fr = int(0.025 * sr44)
    ens = [float(np.mean(y44[i : i + fr] ** 2)) for i in range(0, max(1, len(y44) - fr), fr)]
    ve = [e for e in ens if e > 4e-4]
    act_db = 10.0 * np.log10(np.mean(ve)) if ve else 10.0 * np.log10(float(np.mean(y44 ** 2)) + 1e-9)
    ovr_db = 10.0 * np.log10(float(np.mean(y44 ** 2)) + 1e-9)
    gain_db = float(np.clip(min(-13.2 - ovr_db, -10.8 - act_db, 11.5), -3.0, 11.5))
    y44 = y44 * (10.0 ** (gain_db / 20.0))

    # Smooth fades + transparent -0.5 dBFS limiter + 55ms clean tail pad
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

    # Write 44.1 kHz 16-bit WAV & Vorbis OGG
    os.makedirs(os.path.dirname(wav_out_path), exist_ok=True)
    subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-f", "f32le", "-ar", "44100", "-ac", "1", "-i", "pipe:0",
         "-c:a", "pcm_s16le", wav_out_path],
        input=y44.tobytes(), check=True, capture_output=True,
    )
    subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-f", "f32le", "-ar", "44100", "-ac", "1", "-i", "pipe:0",
         "-c:a", "libvorbis", "-q:a", "6", ogg_out_path],
        input=y44.tobytes(), check=True, capture_output=True,
    )
    return measure_audio_np(y44, 44100)


def main():
    t0 = time.time()
    os.makedirs(AUDIO_OUT_DIR, exist_ok=True)

    # 1. Export ORIG & OLD control clips first
    meta = {"generated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "lines": MC_LINES, "controls": [], "schemes": []}

    for ctrl_key, ctrl_name, ctrl_desc, src_dir in [
        ("ORIG", "原版男主原声 (对照)", "未改动的韩版客户端原声备份（voice_orig_backup），高音偏少年感、情绪活跃但偏稚嫩。", BAK_DIR),
        ("OLD", "旧版闷声 (客户端现状对照)", "此前使用 c024 郑载宪 + 粗暴 asetrate 压频 + 二次重采样得到的旧版，低频浑浊且高频泛音被切掉。", VOICE_DIR),
    ]:
        clips_meta = {}
        for line in MC_LINES:
            src_ogg = os.path.join(src_dir, line["fn"])
            dst_ogg = os.path.join(AUDIO_OUT_DIR, f"{ctrl_key}_{line['id']}.ogg")
            dst_wav = os.path.join(AUDIO_OUT_DIR, f"{ctrl_key}_{line['id']}.wav")
            shutil.copy2(src_ogg, dst_ogg)
            subprocess.run([FFMPEG, "-y", "-v", "error", "-i", src_ogg, "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", dst_wav], check=True, capture_output=True)
            y, sr = librosa.load(dst_wav, sr=44100, mono=True)
            clips_meta[line["id"]] = {
                "wav": f"audio/{ctrl_key}_{line['id']}.wav",
                "ogg": f"audio/{ctrl_key}_{line['id']}.ogg",
                "metrics": measure_audio_np(y, sr),
            }
        meta["controls"].append({"key": ctrl_key, "name": ctrl_name, "desc": ctrl_desc, "clips": clips_meta})

    # 2. Load IndexTTS-2.5 s2mel + BigVGAN on RTX 4070 Ti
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

    def build_ref(ref_fns):
        ys = []
        for fn in ref_fns:
            y_r, _ = librosa.load(os.path.join(BAK_DIR, fn), sr=22050, mono=True)
            rms = librosa.feature.rms(y=y_r, frame_length=512, hop_length=128)[0]
            nz = np.nonzero(rms > 0.008)[0]
            if len(nz) > 4:
                y_r = y_r[max(0, nz[0] * 128 - 1100) : min(len(y_r), nz[-1] * 128 + 2200)]
            ys.extend([y_r, np.zeros(int(0.18 * 22050), dtype=np.float32)])
        y_cat = np.concatenate(ys)[: int(10.5 * 22050)]
        ref_metrics = measure_audio_np(y_cat, 22050)
        ra = torch.from_numpy(y_cat).unsqueeze(0).float()
        r16 = torchaudio.transforms.Resample(22050, 16000)(ra)
        with torch.no_grad():
            remb = get_emb(r16)
            rmel = mel_fn(ra.to(dev).float())
            rlen = torch.LongTensor([rmel.size(2)]).to(dev)
            fb = torchaudio.compliance.kaldi.fbank(r16.to(dev), num_mel_bins=80, dither=0, sample_frequency=16000)
            style = camp((fb - fb.mean(dim=0, keepdim=True)).unsqueeze(0))
            pcond = s2mel.models["length_regulator"](remb, ylens=rlen, n_quantizers=3, f0=None)[0]
        return pcond, rmel, style, ref_metrics

    resamp_16_to_22 = torchaudio.transforms.Resample(16000, 22050)

    @torch.no_grad()
    def run_s2mel(src16, pcond, rmel, style, steps=25, cfg_rate=0.75):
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
                rmel, style, None, steps, inference_cfg_rate=cfg_rate,
            )[:, :, rmel.size(-1) :]
        return bvg(vc_mel.clone().float()).squeeze().cpu().numpy()

    print(f"[Audition] Models loaded in {time.time() - t0:.1f}s", flush=True)

    # Preload clean unwarped 16 kHz source MC lines (ZERO asetrate!)
    src_16k = {}
    for line in MC_LINES:
        y_s, _ = librosa.load(os.path.join(BAK_DIR, line["fn"]), sr=16000, mono=True)
        src_16k[line["id"]] = y_s.astype(np.float32)

    # 3. Synthesize & master all 5 candidate schemes
    for sch in SCHEMES:
        k = sch["key"]
        pcond, rmel, style, ref_met = build_ref(sch["ref_files"])
        # Also export the clean concatenated reference sample so user can hear the raw Korean VA!
        ref_wav_out = os.path.join(AUDIO_OUT_DIR, f"{k}_REF.wav")
        ref_ogg_out = os.path.join(AUDIO_OUT_DIR, f"{k}_REF.ogg")
        ys_ref = []
        for rfn in sch["ref_files"]:
            yr, _ = librosa.load(os.path.join(BAK_DIR, rfn), sr=22050, mono=True)
            ys_ref.extend([yr, np.zeros(int(0.15 * 22050), dtype=np.float32)])
        export_mastered_pair(np.concatenate(ys_ref)[: int(10.5 * 22050)], ref_wav_out, ref_ogg_out, eq_filter="", rb_pitch_ratio=1.0)

        clips_meta = {}
        f0_vals = []
        cent_vals = []
        hi_vals = []
        for line in MC_LINES:
            lid = line["id"]
            wav22 = run_s2mel(src_16k[lid], pcond, rmel, style, steps=25, cfg_rate=0.75)
            raw_met = measure_audio_np(wav22, 22050)
            raw_f0 = raw_met.get("f0_med") or 150.0
            rb_ratio = 1.0
            if raw_f0 > sch["max_f0_guard"]:
                rb_ratio = float(np.clip(sch["target_f0_high"] / raw_f0, 0.76, 0.92))

            dst_wav = os.path.join(AUDIO_OUT_DIR, f"{k}_{lid}.wav")
            dst_ogg = os.path.join(AUDIO_OUT_DIR, f"{k}_{lid}.ogg")
            out_met = export_mastered_pair(wav22, dst_wav, dst_ogg, eq_filter=sch["eq_filter"], rb_pitch_ratio=rb_ratio)
            out_met["rb_ratio"] = round(rb_ratio, 3)
            if out_met.get("f0_med"):
                f0_vals.append(out_met["f0_med"])
            if out_met.get("centroid"):
                cent_vals.append(out_met["centroid"])
            if out_met.get("hi_2k_8k_pct") is not None:
                hi_vals.append(out_met["hi_2k_8k_pct"])
            clips_meta[lid] = {
                "wav": f"audio/{k}_{lid}.wav",
                "ogg": f"audio/{k}_{lid}.ogg",
                "metrics": out_met,
            }
            print(f"[{k}] {line['fn']:6s} -> F0={out_met.get('f0_med')}Hz (IQR={out_met.get('f0_iqr')}) | cent={out_met.get('centroid')}Hz | hi={out_met.get('hi_2k_8k_pct')}% | mean={out_met.get('mean_db')}dB | rb={rb_ratio:.3f}", flush=True)

        meta["schemes"].append({
            **sch,
            "ref_wav": f"audio/{k}_REF.wav",
            "ref_ogg": f"audio/{k}_REF.ogg",
            "ref_metrics": ref_met,
            "avg_f0": round(float(np.mean(f0_vals)), 1) if f0_vals else None,
            "avg_centroid": round(float(np.mean(cent_vals)), 0) if cent_vals else None,
            "avg_hi_pct": round(float(np.mean(hi_vals)), 1) if hi_vals else None,
            "clips": clips_meta,
        })

    meta_path = os.path.join(AUDITION_DIR, "audition_meta.json")
    open(meta_path, "w", encoding="utf-8").write(json.dumps(meta, ensure_ascii=False, indent=2))
    print(f"[DONE] Generated 5 audition schemes + 2 controls in {time.time() - t0:.1f}s -> {meta_path}", flush=True)


if __name__ == "__main__":
    main()
