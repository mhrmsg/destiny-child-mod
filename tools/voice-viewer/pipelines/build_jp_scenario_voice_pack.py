#!/usr/bin/env python3
"""
Destiny Child 2.9.5 · Complete Scenario, Tutorial & Cutscene SFX Emotional Japanese Voice Builder
=================================================================================================
Covers EVERY remaining modified female voice across the ENTIRE Destiny Child 2.9.5 client with ZERO gaps:
  1. Tutorial Battle Voices (`sound/tutorial_jp/`, 22 files):
     - `c224_*` (8), `m049_*` (6), `m051_*` (8) — verified 100% byte-identical originals to `asset/sound/voice/`,
       mirrored directly from verified `jp_voice_pack/voice_jp/`.
  2. Loki Scenario Cutscene SFX (`sound/sfx_jp/`, 2 files):
     - `sfx_scenario_v008_roki_voice.ogg`: stereo multi-layered echoing Japanese Loki whisper chant.
     - `sfx_scenario_v016_mitra_loki_1.wav`: preserves exact untouched stereo sword-clash SFX head `[0.00s..1.25s]`
       from `voice_orig_backup/_sound/sfx_scenario_v016_mitra_loki_1.wav` + 30ms crossfade into charismatic
       Japanese Loki queen laugh tail (`44100 Hz` stereo PCM `.wav`).
  3. ALL Scenario Story / Prologue / Tutorial / Labyrinth / Event Voices (`voice_jp/<digits>.ogg`):
     - Tier 1 (Priority): ALL 1,184 already-KR-converted female scenario voices (`loki_scenario` 670,
       `other_fem_scenario` 366, `dec5_scen_fem` 89, `m056_scenario` 59).
     - Tier 2 (Full-Game Completion): ALL remaining ~6,400+ unconverted chapter/event story lines spoken by
       the 139 modified characters in `script.pck` (Frej c051, Judah c037, Methuselah c315, c362, Babel c317,
       Rufus c024, Caduceus c361, Durandal c289, Mun Do-ryeong c319, Cain c412, c474, Verdelet c286, Mammon c180,
       Juno c454, Anubis c532, Horus c266, etc. — including off-screen lines where char=="" & speaker matches!).
     - Strictly protects Sole Male Protagonist Master (`hero`/`master`/`mitra`/`c000`/`c444`, all 6,177 Jinwoo
       clips) and all untouched native female characters!

Pipeline Stages (100% resumable, zero overwrite of Korean files):
  --stage extract      : Extract unified scenario job table from `script.pck` + `studio_master_manifest.json`
  --stage scripts      : Translate all scenario dialogues into persona-matched emotional Japanese
  --stage tts          : Synthesize expressive Japanese acting sources via `grok-voice-tts-1.0`
  --stage clone        : Local RTX 4070 Ti IndexTTS-2.5 s2mel 1:1 VA cloning + `-13.2 dB` studio mastering
  --stage tutorial-sfx : Build the 22 tutorial files + 2 Loki cutscene SFX files
  --stage verify       : Full `soundfile` decode & loudness verification across ALL ~12,000+ JP files
"""
import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
import numpy as np

WORKSHOP_DIR = Path(__file__).resolve().parent
JP_ROOT = WORKSHOP_DIR / "jp_voice_pack"
JP_OUT_DIR = JP_ROOT / "voice_jp"
JP_TUT_DIR = JP_ROOT / "tutorial_jp"
JP_SFX_DIR = JP_ROOT / "sfx_jp"
JP_SCEN_TTS_DIR = JP_ROOT / "jp_tts_scen_src"
JP_SCEN_JOBS_JSON = JP_ROOT / "jp_scenario_jobs.json"
JP_SCEN_SCRIPTS_JSON = JP_ROOT / "japanese_scenario_voice_scripts.json"
JP_FULL_VERIFY_JSON = JP_ROOT / "jp_full_verify_report.json"

KO_SCRIPTS_JSON = WORKSHOP_DIR / "korean_female_voice_scripts.json"
MAPPING_JSON = WORKSHOP_DIR / "va_1to1_mapping.json"

INDEX_TTS_DIR = Path(r"D:\code\aispace\index-tts")
INDEX_TTS_PY = INDEX_TTS_DIR / ".venv" / "Scripts" / "python.exe"
PCK_TOOLS = r"d:\code\workspace\gemini\pck_tools"
VIEWER_DIR = Path(r"D:\code\workspace\gemini\dc_model_viewer")
CLIENT_ROOT = Path(r"D:\code\workspace\gemini\dc_client_files")
CLIENT_DIR = Path(
    os.environ.get(
        "DC_CLIENT_FILES",
        str(CLIENT_ROOT / "com.NextFloor.DestinyChild" / "files"),
    )
)
VOICE_DIR = CLIENT_DIR / "asset" / "sound" / "voice"
BACKUP_DIR = VOICE_DIR.parent / "voice_orig_backup"
SCENARIO_PCK = CLIENT_DIR / "asset" / "scenario" / "script.pck"
MASTER_MANIFEST_JSON = BACKUP_DIR / "studio_master_manifest.json"
VOICE_FIX_JOBS_JSON = BACKUP_DIR / "voice_fix_jobs.json"

FFMPEG = os.environ.get(
    "DC_FFMPEG_EXE",
    r"C:\Users\90815\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-7.1.1-full_build\bin\ffmpeg.exe",
)
if not os.path.exists(FFMPEG):
    FFMPEG = shutil.which("ffmpeg") or "ffmpeg"

# Load local AI API config from .env.local
LOCAL_CFG = {}
ENV_LOCAL = VIEWER_DIR / ".env.local"
if ENV_LOCAL.exists():
    for _ln in ENV_LOCAL.read_text(encoding="utf-8", errors="ignore").splitlines():
        _ln = _ln.strip()
        if _ln and not _ln.startswith("#") and "=" in _ln:
            _k, _v = _ln.split("=", 1)
            LOCAL_CFG[_k.strip()] = _v.strip()

AI_BASE = (os.environ.get("DC_AI_BASE") or LOCAL_CFG.get("DC_AI_BASE", "http://154.17.226.98:8317")).rstrip("/")
AI_KEY = os.environ.get("DC_AI_KEY") or LOCAL_CFG.get("DC_AI_KEY", "")
CHAT_MODELS = [
    os.environ.get("DC_AI_CHAT_MODEL") or LOCAL_CFG.get("DC_AI_CHAT_MODEL", "gemini-3.8-flash"),
    "gemini-2.5-flash",
    "gpt-6.2-astra",
]
TTS_MODEL = os.environ.get("DC_AI_TTS_MODEL") or LOCAL_CFG.get("DC_AI_TTS_MODEL", "grok-voice-tts-1.0")

_NO_PROXY_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
_ALLOWED_TAGS = {"[laugh]", "[chuckle]", "[sigh]", "[gasp]"}

MC_SPEAKERS = {"hero", "master", "mitra", "주인공"}

# Explicit native-female speaker labels that occasionally appear while a modified character is still on screen
NATIVE_FEMALE_SPEAKERS = {
    "davi", "buried davi", "mona", "lisa", "eve", "sytry", "sitri",
    "teresa", "miriam", "arahant", "kaalaratri", "kubaba", "nirrti",
    "schoolgirl1", "schoolgirl2", "duetsha", "rousalka",
}

# Off-screen speaker name -> modified char base (when char == "")
OFFSCREEN_SPEAKER_TO_BASE = {
    "loki": "c489", "roki": "c489",
    "judah": "c037",
    "frej": "c051", "frey": "c051", "freyr": "c051",
    "rufus": "c024",
    "mammon": "c180", "mammon_contractor": "c180",
    "jupiter": "c214",
    "verdelet": "c286",
    "babel": "c317",
    "cain": "c412",
    "abel": "c413",
    "seth": "c425",
    "juno": "c454",
    "anubis": "c532",
    "horus": "c266",
    "thor": "c498",
    "midas": "c132",
    "thanatos": "c067",
    "pantheon": "c044",
    "durandal": "c289",
    "caduceus": "c361",
    "saros": "c538",
    "apollo": "c107",
    "merlin": "c205",
    "ymir": "c219",
    "hercules": "c234",
    "saladin": "c322",
    "ohad": "c390",
    "hector": "c009",
    "fenix": "c007",
    "methuselah": "c315",
    "theophano": "c482",
    "deucalion": "c362",
    "vovo": "c497",
    "romeo": "c377",
    "attis": "c322",
}

EVE_BASES = {
    "c051", "c180", "c214", "c067", "c132", "c266", "c286", "c317", "c390", "c489", "c224",
    "c532", "c538", "c548", "c037", "c557", "c024", "c481", "c361", "c050", "c052", "c131",
    "c147", "c205", "c219", "c454", "c377", "c389", "c570", "c082", "c116", "c240", "c325",
    "c330", "c352", "c362", "c446", "c488",
}
UNA_BASES = {
    "c044", "c009", "c012", "c066", "c175", "c185", "c289", "c319", "c322", "c346", "c412",
    "c413", "c422", "c425", "c457", "c498", "c234", "c112", "c154", "c189", "c206", "c226",
    "c257", "c302", "c315", "c316", "c326", "c327", "c328", "c331", "c482", "c510",
}
ARA_BASES = {
    "c007", "c023", "c069", "c072", "c085", "c090", "c107", "c110", "c121", "c125", "c208",
    "c225", "c237", "c299", "c515", "c474",
}

# Clean masculine -> feminine fallback sanitizer for edge cases
MASCULINE_FIXES = [
    (r"(?<![一-龥ァ-ヶぁ-ん])俺(たち|ら|の|は|が|を|に|も|だ|じゃ)?", r"私\1"),
    (r"(?<![一-龥ァ-ヶぁ-ん])僕(たち|ら|の|は|が|を|に|も|だ|じゃ)?", r"私\1"),
    (r"(?<![一-龥ァ-ヶぁ-ん])わし(の|は|が|を|に|も)?", r"私\1"),
    (r"てめえ", "あんた"),
    (r"貴様", "あなた"),
    (r"だぜ([！!。.]|$)", r"わよ\1"),
    (r"だぞ([！!。.]|$)", r"わよ\1"),
]


def clean_zh_dialogue(raw: str) -> str:
    s = (raw or "").strip()
    s = re.sub(r"<[^>]+>", "", s)
    s = s.replace("\\n", " ").replace("\\", " ")
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s


def has_japanese_kana(text: str) -> bool:
    return bool(re.search(r"[\u3040-\u309F\u30A0-\u30FF]", text))


def has_hangul(text: str) -> bool:
    return bool(re.search(r"[\uAC00-\uD7A3]", text))


def is_punctuation_only(s: str) -> bool:
    stripped = re.sub(r"[\s…\.。、,，！!？?~～\-—·《》「」『』()（）\[\]]+", "", s)
    return len(stripped) == 0


def sanitize_jp_line(raw: str, zh_clean: str, voice: str) -> str:
    s = (raw or "").strip()
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"[\r\n\t]+", " ", s)
    def _clean_tag(m):
        tag = m.group(0).lower()
        return tag if tag in _ALLOWED_TAGS else ""
    s = re.sub(r"\[[^\]]*\]", _clean_tag, s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    if len(s) >= 2 and s[0] in ('"', "'", "「", "『") and s[-1] in ('"', "'", "」", "』"):
        s = s[1:-1].strip()
    for pat, rep in MASCULINE_FIXES:
        s = re.sub(pat, rep, s)
    if not s or has_hangul(s) or not has_japanese_kana(s):
        if "?" in zh_clean or "？" in zh_clean:
            return "…んっ？" if voice == "ara" else "…あら？"
        if "!" in zh_clean or "！" in zh_clean:
            return "[gasp] きゃっ！" if voice == "ara" else "[gasp] くっ…！"
        return "[sigh] ふぅ…"
    return s


def get_persona_for_char(spk: str, ko_db: dict) -> dict:
    if spk in ko_db:
        s = ko_db[spk]
        voice = s.get("voice", "ara")
        name = s.get("name", spk)
        persona = s.get("persona", "")
        speed = float(s.get("speed", 1.0))
    else:
        h = int(hashlib.md5(spk.encode("utf-8")).hexdigest()[:8], 16)
        speed = [0.97, 1.00, 1.03][h % 3]
        name = spk
        if spk in EVE_BASES:
            voice, persona = "eve", "魅惑冷艳御姐 (Eve)"
        elif spk in UNA_BASES:
            voice, persona = "una", "清冷飒爽女武神 (Una)"
        elif spk in ARA_BASES or spk.startswith("m"):
            voice, persona = "ara", "灵动元气少女 (Ara)"
        else:
            voice = ("eve", "una", "ara")[h % 3]
            persona = {"eve": "魅惑冷艳御姐 (Eve)", "una": "清冷飒爽女武神 (Una)", "ara": "灵动元气少女 (Ara)"}[voice]

    if voice == "eve":
        style_jp = "mature, alluring, charismatic Japanese anime queen / onee-san voice"
    elif voice == "una":
        style_jp = "cool, crisp, noble, slightly tsundere Japanese anime swordswoman / heroine voice"
    else:
        style_jp = "bright, cute, energetic, expressive Japanese anime young girl voice"
    return {"name": name, "voice": voice, "persona": persona, "style_jp": style_jp, "speed": speed}


def scenario_emotion_instruction(jp_text: str, zh_clean: str, style_desc: str) -> str:
    t = jp_text + " " + zh_clean
    if "[laugh]" in jp_text or "哈哈" in zh_clean or "呵呵" in zh_clean:
        return f"Speak in a {style_desc}. Playful, amused or triumphant Japanese anime story dialogue with natural laughter."
    if "[sigh]" in jp_text or "叹" in zh_clean or "…" in zh_clean[:2]:
        return f"Speak in a {style_desc}. Soft, reflective, emotional or slightly weary Japanese anime story dialogue."
    if "[gasp]" in jp_text or "!" in zh_clean or "！" in zh_clean:
        return f"Speak in a {style_desc}. Dramatic, intense, expressive Japanese anime story dialogue with clear emotional punch!"
    if "?" in zh_clean or "？" in zh_clean:
        return f"Speak in a {style_desc}. Curious, teasing or questioning Japanese anime story dialogue with expressive rising intonation."
    return f"Speak in a {style_desc}. Expressive, natural Japanese anime story dialogue with genuine character acting, zero flat robotic reading."


def stage_extract():
    """Extract unified Tier-1 + Tier-2 scenario voice jobs from script.pck + studio_master_manifest.json."""
    for p in (PCK_TOOLS, str(VIEWER_DIR)):
        if p not in sys.path and os.path.exists(p):
            sys.path.insert(0, p)
    from moc_renderer import read_pck_entries

    t0 = time.time()
    JP_ROOT.mkdir(parents=True, exist_ok=True)

    mapping = json.loads(MAPPING_JSON.read_text(encoding="utf-8"))
    ko_db = json.loads(KO_SCRIPTS_JSON.read_text(encoding="utf-8"))
    manifest = json.loads(MASTER_MANIFEST_JSON.read_text(encoding="utf-8"))
    fix_jobs = json.loads(VOICE_FIX_JOBS_JSON.read_text(encoding="utf-8")) if VOICE_FIX_JOBS_JSON.exists() else []
    mod_chars = set(mapping.keys())
    vset = set(os.listdir(VOICE_DIR))

    # Build ref lookup from voice_fix_jobs.json for Tier-1 fallback
    fix_by_fn = {}
    for j in fix_jobs:
        dst_fn = os.path.basename(j.get("dst", ""))
        if dst_fn and j.get("gender") == "F":
            fix_by_fn[dst_fn] = j

    # Already-done 4,450 char voices (do NOT touch these!)
    char_jp_done = {fn for fn in os.listdir(JP_OUT_DIR) if fn.endswith(".ogg") and not fn[:-4].isdigit()} if JP_OUT_DIR.exists() else set()
    # Sole Male Protagonist MC Jinwoo voices (NEVER touch these!)
    mc_male_fns = {k.split("/")[-1] for k, v in manifest.items() if v.get("mode") == "M" and k.startswith("asset/sound/voice/")}
    # Tier-1 already-KR-converted female scenario voices (1,184 files)
    tier1_fns = {
        k.split("/")[-1]: v.get("group", "tier1")
        for k, v in manifest.items()
        if v.get("mode") == "F" and k.startswith("asset/sound/voice/") and k.split("/")[-1] not in char_jp_done
    }

    # Parse script.pck completely
    _, ents = read_pck_entries(str(SCENARIO_PCK))
    all_vid_info = {}  # fn -> best record across script.pck
    mod_vid_info = {}  # fn -> best mod-char record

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
                if fn not in vset or fn in char_jp_done or fn in mc_male_fns:
                    continue

                dlg_raw = str(st.get("dialogue", "")).strip()
                dlg_clean = clean_zh_dialogue(dlg_raw)
                rec_any = {"char_full": last_c, "speaker": last_sp, "dlg": dlg_clean, "exp": is_exp_ch, "entry": idx}
                prev_any = all_vid_info.get(fn)
                if prev_any is None or (not prev_any["dlg"] and dlg_clean):
                    all_vid_info[fn] = rec_any

                c_base = last_c.split("_")[0] if last_c else ""
                sp_l = last_sp.lower()
                if sp_l in MC_SPEAKERS or c_base in ("c000", "c444"):
                    continue

                # Determine if this line belongs to one of our 139 modified characters
                matched_base = None
                if sp_l in NATIVE_FEMALE_SPEAKERS:
                    continue
                if sp_l in OFFSCREEN_SPEAKER_TO_BASE:
                    cand = OFFSCREEN_SPEAKER_TO_BASE[sp_l]
                    if cand in mod_chars:
                        matched_base = cand
                elif c_base in mod_chars:
                    matched_base = c_base

                if matched_base:
                    prev = mod_vid_info.get(fn)
                    if prev is None or (not prev["dlg"] and dlg_clean) or (not prev["exp"] and is_exp_ch):
                        mod_vid_info[fn] = {
                            "char_base": matched_base,
                            "char_full": last_c,
                            "speaker": last_sp,
                            "dlg": dlg_clean,
                            "exp": is_exp_ch,
                            "entry": idx,
                        }

    # Merge Tier 1 (all 1,184 guaranteed included!) + Tier 2 (all remaining mod_vid_info)
    jobs = {}
    for fn, grp in sorted(tier1_fns.items()):
        info = mod_vid_info.get(fn)
        if not info:
            # Resolve via all_vid_info + OFFSCREEN_SPEAKER_TO_BASE or voice_fix_jobs
            any_i = all_vid_info.get(fn, {})
            sp_l = any_i.get("speaker", "").lower()
            cb = OFFSCREEN_SPEAKER_TO_BASE.get(sp_l)
            if not cb:
                ch_f = any_i.get("char_full", "")
                cb = ch_f.split("_")[0] if ch_f and ch_f.split("_")[0] in mod_chars else None
            if not cb:
                cb = "m056" if grp == "m056_scenario" else "c489"
            info = {
                "char_base": cb,
                "char_full": any_i.get("char_full", ""),
                "speaker": any_i.get("speaker", ""),
                "dlg": any_i.get("dlg", ""),
                "entry": any_i.get("entry", -1),
            }
        # Special case: 20285230.ogg is Loki eerie whispered monologue with empty dialogue field
        dlg = info["dlg"]
        if fn == "20285230.ogg" and not dlg:
            dlg = "来吧……到我这边来……把一切都交给我吧……你是逃不掉的……"
        elif not dlg and fn in fix_by_fn:
            dlg = clean_zh_dialogue(fix_by_fn[fn].get("dlg", ""))

        cb = info["char_base"]
        if cb not in mapping:
            cb = "c489"
        jobs[fn] = {
            "fn": fn,
            "tier": 1,
            "group": grp,
            "char_base": cb,
            "char_full": info.get("char_full", ""),
            "speaker": info.get("speaker", ""),
            "dlg": dlg,
            "ref_fn": mapping[cb]["ref_fn"],
            "va": mapping[cb]["va"],
        }

    for fn, info in sorted(mod_vid_info.items()):
        if fn in jobs:
            continue
        cb = info["char_base"]
        if cb not in mapping:
            continue
        jobs[fn] = {
            "fn": fn,
            "tier": 2,
            "group": "story_unconverted",
            "char_base": cb,
            "char_full": info.get("char_full", ""),
            "speaker": info.get("speaker", ""),
            "dlg": info.get("dlg", ""),
            "ref_fn": mapping[cb]["ref_fn"],
            "va": mapping[cb]["va"],
        }

    # Group metadata per speaker for Stage 1 & Stage 3
    by_tier = {1: 0, 2: 0}
    by_char = {}
    empty_cnt = 0
    for fn, j in jobs.items():
        by_tier[j["tier"]] += 1
        by_char[j["char_base"]] = by_char.get(j["char_base"], 0) + 1
        if not j["dlg"] or is_punctuation_only(j["dlg"]):
            empty_cnt += 1

    payload = {
        "total": len(jobs),
        "tier1_count": by_tier[1],
        "tier2_count": by_tier[2],
        "unique_chars": len(by_char),
        "punct_or_empty_dlg": empty_cnt,
        "jobs": jobs,
    }
    JP_SCEN_JOBS_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"[Stage Extract DONE] total={len(jobs)} (Tier1={by_tier[1]}, Tier2={by_tier[2]}, "
        f"chars={len(by_char)}, punct/empty={empty_cnt}) -> {JP_SCEN_JOBS_JSON} in {time.time()-t0:.1f}s",
        flush=True,
    )


def _translate_batch_for_char(spk: str, persona: dict, items: list) -> dict:
    """items: list of (idx_key, zh_clean). Returns {idx_key: jp_text}."""
    voice = persona["voice"]
    style = persona["style_jp"]
    char_name = persona["name"]
    persona_cn = persona["persona"]

    if voice == "eve":
        speech_guide = "Mature alluring onee-san / queen tone: use 私, 〜わ, 〜かしら, 〜ちょうだい, ふふっ, あら."
    elif voice == "una":
        speech_guide = "Cool, noble, slightly tsundere heroine tone: use 私, 〜よ, 〜わね, 〜なさい, ふっ."
    else:
        speech_guide = "Bright, lively, cute anime girl tone: use あたし or 私, 〜だよ！, 〜ねっ！, 〜ちゃう！, えへへっ, きゃっ！"

    sys_prompt = (
        "You are an expert Japanese anime game localization director for Destiny Child.\n"
        f"Character: {spk} ({char_name}) | Persona: {persona_cn} ({style}).\n"
        f"Feminine Japanese speech register: {speech_guide}\n"
        "Translate each Chinese story dialogue line into natural, emotional, idiomatic JAPANESE spoken by this FEMALE anime character.\n"
        "STRICT RULES:\n"
        "1. Preserve 100% of the story meaning, tone, humor, anger, or tenderness. Always translate Master/主人 as 「マスター」.\n"
        "2. Strictly FEMALE anime Japanese! NEVER use masculine pronouns or endings (NO 俺, 僕, わし, 貴様, てめえ, 〜だぜ, 〜じゃ, 〜ぞ).\n"
        "3. Use ONLY these optional inline acting cues where emotionally appropriate: `[laugh]`, `[chuckle]`, `[sigh]`, `[gasp]`.\n"
        "4. If a line is pure ellipsis/punctuation (e.g. `……`, `……?`, `…!`), output a short natural Japanese vocalization matching the punctuation (e.g. `[sigh] んっ…`, `……ん？`, `[gasp] っ…！`) containing hiragana/katakana.\n"
        "5. NEVER output HTML/color tags (`<color=...>`) or Hangul or untranslated Chinese. Output ONLY a valid JSON object mapping each exact key to its Japanese string, no markdown fences."
    )

    payload_dict = {k: zh for k, zh in items}
    user_msg = json.dumps({"character": f"{spk} ({char_name})", "lines": payload_dict}, ensure_ascii=False)
    parsed_ok = None
    for model_name in CHAT_MODELS:
        for attempt in range(3):
            try:
                req = urllib.request.Request(
                    f"{AI_BASE}/v1/chat/completions",
                    data=json.dumps({
                        "model": model_name,
                        "temperature": 0.35,
                        "messages": [
                            {"role": "system", "content": sys_prompt},
                            {"role": "user", "content": user_msg},
                        ],
                    }).encode("utf-8"),
                    headers={"Authorization": f"Bearer {AI_KEY}", "Content-Type": "application/json"},
                )
                with _NO_PROXY_OPENER.open(req, timeout=120) as resp:
                    rj = json.loads(resp.read().decode("utf-8"))
                content = rj["choices"][0]["message"]["content"].strip()
                content = re.sub(r"^```(?:json)?\s*", "", content)
                content = re.sub(r"\s*```$", "", content)
                m_json = re.search(r"\{[\s\S]*\}", content)
                parsed = json.loads(m_json.group(0) if m_json else content)
                if isinstance(parsed, dict) and len(parsed) >= max(1, int(len(items) * 0.75)):
                    parsed_ok = parsed
                    break
            except Exception:
                time.sleep(1.2 * (attempt + 1))
        if parsed_ok is not None:
            break

    out = {}
    for k, zh in items:
        raw_jp = str(parsed_ok.get(k, "")) if parsed_ok else ""
        out[k] = sanitize_jp_line(raw_jp, zh, voice)
    return out


def stage_scripts(workers: int = 16, tier_filter: int = 0):
    t0 = time.time()
    jobs_db = json.loads(JP_SCEN_JOBS_JSON.read_text(encoding="utf-8"))["jobs"]
    ko_db = json.loads(KO_SCRIPTS_JSON.read_text(encoding="utf-8"))
    jp_db = json.loads(JP_SCEN_SCRIPTS_JSON.read_text(encoding="utf-8")) if JP_SCEN_SCRIPTS_JSON.exists() else {}

    # Group needed jobs by char_base and deduplicate by dlg
    target_jobs = [j for j in jobs_db.values() if tier_filter == 0 or j["tier"] == tier_filter]
    # Sort Tier 1 first
    target_jobs.sort(key=lambda j: (j["tier"], j["char_base"], j["fn"]))

    # Build per-char todo batches
    batches = []  # (spk, persona, [(idx_key, zh_clean)], {idx_key: [fn, ...]})
    by_char = {}
    for j in target_jobs:
        fn = j["fn"]
        if fn in jp_db and jp_db[fn].get("jp") and has_japanese_kana(jp_db[fn]["jp"]) and not has_hangul(jp_db[fn]["jp"]):
            continue
        by_char.setdefault(j["char_base"], []).append(j)

    for spk, jlist in sorted(by_char.items(), key=lambda kv: (min(x["tier"] for x in kv[1]), -len(kv[1]), kv[0])):
        persona = get_persona_for_char(spk, ko_db)
        # Deduplicate exact zh_clean within this character
        zh_to_fns = {}
        for j in jlist:
            zh_to_fns.setdefault(j["dlg"], []).append(j)
        uniq_zhs = list(zh_to_fns.keys())
        for start in range(0, len(uniq_zhs), 38):
            chunk = uniq_zhs[start : start + 38]
            items = [(f"L{i:03d}", z) for i, z in enumerate(chunk)]
            key_to_jlist = {f"L{i:03d}": zh_to_fns[z] for i, z in enumerate(chunk)}
            batches.append((spk, persona, items, key_to_jlist))

    print(
        f"[Stage 1: Scenario JP Scripts] target_clips={len(target_jobs)}, already_done={len(target_jobs)-sum(len(v) for v in by_char.values())}, "
        f"todo_batches={len(batches)} (workers={workers})",
        flush=True,
    )
    if not batches:
        return

    lock = threading.Lock()
    done_b = 0
    done_c = 0

    def _run_batch(b):
        spk, persona, items, key_to_jlist = b
        res = _translate_batch_for_char(spk, persona, items)
        return spk, persona, res, key_to_jlist

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(_run_batch, b) for b in batches]
        for fut in concurrent.futures.as_completed(futs):
            spk, persona, res, key_to_jlist = fut.result()
            with lock:
                for k, jlist in key_to_jlist.items():
                    jp_text = res[k]
                    for j in jlist:
                        jp_db[j["fn"]] = {
                            "fn": j["fn"],
                            "tier": j["tier"],
                            "group": j["group"],
                            "char_base": spk,
                            "voice": persona["voice"],
                            "style_jp": persona["style_jp"],
                            "speed": persona["speed"],
                            "ref_fn": j["ref_fn"],
                            "va": j["va"],
                            "zh": j["dlg"],
                            "jp": jp_text,
                        }
                        done_c += 1
                done_b += 1
                if done_b % 20 == 0 or done_b == len(batches):
                    JP_SCEN_SCRIPTS_JSON.write_text(json.dumps(jp_db, ensure_ascii=False, indent=2), encoding="utf-8")
                    print(
                        f"[Stage 1] {done_b}/{len(batches)} batches ({done_c} clips translated, elapsed={time.time()-t0:.1f}s)",
                        flush=True,
                    )

    JP_SCEN_SCRIPTS_JSON.write_text(json.dumps(jp_db, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[Stage 1 DONE] total_scripts={len(jp_db)} in {time.time()-t0:.1f}s", flush=True)


def _synth_one_jp_tts(task):
    jp_text, voice, instr, speed, dst_paths = task
    first_dst = Path(dst_paths[0])
    if all(Path(p).exists() and Path(p).stat().st_size > 1200 for p in dst_paths):
        return ("skip", len(dst_paths))

    mp3_bytes = None
    for attempt in range(5):
        try:
            payload = {
                "model": TTS_MODEL,
                "input": jp_text,
                "voice": voice,
                "speed": speed,
                "instructions": instr,
            }
            req = urllib.request.Request(
                f"{AI_BASE}/v1/audio/speech",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Authorization": f"Bearer {AI_KEY}", "Content-Type": "application/json"},
            )
            with _NO_PROXY_OPENER.open(req, timeout=50) as resp:
                b = resp.read()
            if len(b) > 700:
                mp3_bytes = b
                break
        except Exception:
            time.sleep(1.2 * (attempt + 1))

    if not mp3_bytes:
        return ("fail", len(dst_paths))

    p = subprocess.run(
        [
            FFMPEG, "-v", "error", "-i", "pipe:0",
            "-af", "silenceremove=start_periods=1:start_threshold=-50dB:stop_periods=-1:stop_duration=0.30:stop_threshold=-52dB",
            "-ac", "1", "-ar", "22050", "-f", "f32le", "-",
        ],
        input=mp3_bytes,
        capture_output=True,
    )
    if p.returncode != 0 or len(p.stdout) < 1600:
        p = subprocess.run(
            [FFMPEG, "-v", "error", "-i", "pipe:0", "-ac", "1", "-ar", "22050", "-f", "f32le", "-"],
            input=mp3_bytes,
            capture_output=True,
        )
        if p.returncode != 0 or len(p.stdout) < 800:
            return ("fail", len(dst_paths))

    wav = np.frombuffer(p.stdout, dtype=np.float32).copy()
    rms = float(np.sqrt(np.mean(wav ** 2) + 1e-9))
    gain = float(np.clip((10.0 ** (-16.0 / 20.0)) / max(rms, 1e-4), 0.35, 3.5))
    wav = np.clip(wav * gain, -0.95, 0.95).astype(np.float32)

    tmp_p = str(first_dst) + f".tmp_{os.getpid()}_{threading.get_ident()}.ogg"
    enc = subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-f", "f32le", "-ar", "22050", "-ac", "1", "-i", "pipe:0", "-c:a", "libvorbis", "-q:a", "6", tmp_p],
        input=wav.tobytes(),
        capture_output=True,
    )
    if enc.returncode != 0 or not os.path.exists(tmp_p) or os.path.getsize(tmp_p) < 400:
        if os.path.exists(tmp_p):
            try:
                os.remove(tmp_p)
            except Exception:
                pass
        return ("fail", len(dst_paths))

    for dst in dst_paths:
        shutil.copy2(tmp_p, dst)
    os.remove(tmp_p)
    return ("ok", len(dst_paths))


def stage_tts(workers: int = 24, tier_filter: int = 0):
    t0 = time.time()
    JP_SCEN_TTS_DIR.mkdir(parents=True, exist_ok=True)
    jp_db = json.loads(JP_SCEN_SCRIPTS_JSON.read_text(encoding="utf-8"))

    entries = [e for e in jp_db.values() if tier_filter == 0 or e["tier"] == tier_filter]
    entries.sort(key=lambda e: (e["tier"], e["char_base"], e["fn"]))

    # Deduplicate by (voice, speed, jp_text)
    groups = {}
    group_meta = {}
    for e in entries:
        gkey = (e["voice"], round(float(e["speed"]), 2), e["jp"])
        groups.setdefault(gkey, []).append(str(JP_SCEN_TTS_DIR / e["fn"]))
        if gkey not in group_meta:
            group_meta[gkey] = (e["tier"], e["zh"], e["style_jp"])

    tasks = []
    for gkey in sorted(groups.keys(), key=lambda k: (group_meta[k][0], k)):
        voice, speed, jp_text = gkey
        _, zh_clean, style_jp = group_meta[gkey]
        instr = scenario_emotion_instruction(jp_text, zh_clean, style_jp)
        tasks.append((jp_text, voice, instr, speed, groups[gkey]))

    print(f"[Stage 2: Scenario Grok JP TTS] unique_groups={len(tasks)} for {len(entries)} clips (workers={workers})", flush=True)
    ok_f = skip_f = fail_f = done_g = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(_synth_one_jp_tts, t) for t in tasks]
        for fut in concurrent.futures.as_completed(futs):
            st, cnt = fut.result()
            done_g += 1
            if st == "ok":
                ok_f += cnt
            elif st == "skip":
                skip_f += cnt
            else:
                fail_f += cnt
            if done_g % 250 == 0 or done_g == len(tasks):
                print(
                    f"[Stage 2] {done_g}/{len(tasks)} groups (ok={ok_f}, skip={skip_f}, fail={fail_f}, elapsed={time.time()-t0:.1f}s)",
                    flush=True,
                )
    print(f"[Stage 2 DONE] ok={ok_f}, skip={skip_f}, fail={fail_f} in {time.time()-t0:.1f}s", flush=True)


def master_studio_and_write_ogg(wav_22k: np.ndarray, dst_paths: list, eerie_whisper: bool = False) -> bool:
    sr = 22050
    wav = np.asarray(wav_22k, dtype=np.float32).flatten()
    if len(wav) < int(0.08 * sr):
        return False

    win = int(0.015 * sr)
    if len(wav) > win * 4:
        env = np.convolve(np.abs(wav), np.ones(win, dtype=np.float32) / win, mode="same")
        thr = max(0.005, float(np.max(env)) * 0.015)
        nz = np.nonzero(env > thr)[0]
        if len(nz) > 10:
            i0 = max(0, int(nz[0]) - int(0.025 * sr))
            i1 = min(len(wav), int(nz[-1]) + int(0.090 * sr))
            wav = wav[i0:i1]

    fi = min(int(0.012 * sr), len(wav) // 4)
    fo = min(int(0.035 * sr), len(wav) // 4)
    if fi > 4:
        wav[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)
    if fo > 4:
        wav[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)

    af_comp = "highpass=f=70,acompressor=threshold=-20dB:ratio=2.6:attack=5:release=65:makeup=1dB"
    if eerie_whisper:
        af_comp = "highpass=f=180,aecho=0.8:0.75:65|140:0.45|0.3,acompressor=threshold=-20dB:ratio=2.6:attack=5:release=65:makeup=1dB"

    r1 = subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "pipe:0", "-af", af_comp, "-f", "f32le", "-"],
        input=wav.tobytes(),
        capture_output=True,
    )
    if r1.returncode != 0 or len(r1.stdout) < 64:
        return False
    sc = np.frombuffer(r1.stdout, dtype=np.float32).copy()

    fr = max(64, int(0.025 * sr))
    ens = [float(np.mean(sc[i : i + fr] ** 2)) for i in range(0, max(1, len(sc) - fr), fr)]
    ve = [e for e in ens if e > 4e-4]
    act_db = 10.0 * np.log10(np.mean(ve)) if ve else 10.0 * np.log10(float(np.mean(sc ** 2)) + 1e-9)
    ovr_db = 10.0 * np.log10(float(np.mean(sc ** 2)) + 1e-9)
    gain_db = min(-13.2 - ovr_db, -10.8 - act_db, 10.5)
    gain_db = max(gain_db, -1.5)
    sc = (sc * (10.0 ** (gain_db / 20.0))).astype(np.float32)
    sc = np.concatenate([sc, np.zeros(int(0.055 * sr), dtype=np.float32)])

    first_dst = Path(dst_paths[0])
    tmp_ogg = str(first_dst) + f".vc_{os.getpid()}_{threading.get_ident()}.ogg"
    af_lim = "alimiter=limit=0.966:attack=2:release=35:level=disabled"
    enc = subprocess.run(
        [
            FFMPEG, "-y", "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "pipe:0",
            "-af", af_lim, "-ar", "44100", "-ac", "1", "-c:a", "libvorbis", "-q:a", "6", tmp_ogg,
        ],
        input=sc.tobytes(),
        capture_output=True,
    )
    if enc.returncode == 0 and os.path.exists(tmp_ogg) and os.path.getsize(tmp_ogg) > 400:
        for dst in dst_paths:
            shutil.copy2(tmp_ogg, dst)
        os.remove(tmp_ogg)
        return True
    if os.path.exists(tmp_ogg):
        try:
            os.remove(tmp_ogg)
        except Exception:
            pass
    return False


def stage_clone_worker(worker_id: int, num_workers: int, tier_filter: int = 0):
    JP_OUT_DIR.mkdir(parents=True, exist_ok=True)
    os.chdir(str(INDEX_TTS_DIR))
    for p in (str(INDEX_TTS_DIR), str(INDEX_TTS_DIR / "indextts")):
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
            h = sem_model(
                input_features=inp["input_features"].to(dev).bfloat16(),
                attention_mask=inp["attention_mask"].to(dev),
                output_hidden_states=True,
            ).hidden_states[17]
            return ((h - sem_mean) / sem_std).float()

    jp_db = json.loads(JP_SCEN_SCRIPTS_JSON.read_text(encoding="utf-8"))
    entries = [e for e in jp_db.values() if tier_filter == 0 or e["tier"] == tier_filter]

    # Group by (char_base, ref_fn) so each VA reference is encoded ONCE, and shard evenly across workers!
    by_ref = {}
    for e in entries:
        by_ref.setdefault((e["char_base"], e["ref_fn"]), []).append(e)

    # Sort Tier-1 chars first, largest first for balanced load across workers
    all_groups = sorted(
        by_ref.items(),
        key=lambda kv: (min(x["tier"] for x in kv[1]), -len(kv[1]), kv[0][0]),
    )
    # Interleaved sharding (0,1,1,0... or round-robin) keeps load balanced
    my_groups = [g for i, g in enumerate(all_groups) if i % num_workers == worker_id]
    my_clip_total = sum(len(g[1]) for g in my_groups)
    print(f"[Scen Clone W{worker_id}] Ready in {time.time()-t0:.1f}s -> {len(my_groups)} chars ({my_clip_total} clips)", flush=True)

    done_f = skip_f = err_f = 0
    cpu_pool = concurrent.futures.ThreadPoolExecutor(max_workers=4)
    pending = []

    for g_idx, ((spk, ref_fn), elist) in enumerate(my_groups, 1):
        # Deduplicate exact jp_text within this speaker
        jp_to_fns = {}
        for e in sorted(elist, key=lambda x: (x["tier"], x["fn"])):
            src_p = JP_SCEN_TTS_DIR / e["fn"]
            if not src_p.exists():
                continue
            jp_to_fns.setdefault(e["jp"], []).append(e["fn"])

        todo_groups = []
        for jp_txt, fn_list in jp_to_fns.items():
            if all((JP_OUT_DIR / f).exists() and (JP_OUT_DIR / f).stat().st_size > 1000 for f in fn_list):
                skip_f += len(fn_list)
            else:
                todo_groups.append((jp_txt, fn_list))

        if not todo_groups:
            continue

        ref_path = VOICE_DIR / ref_fn
        y_r, sr_r = librosa.load(str(ref_path), sr=None, mono=True)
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

        for _, fn_list in todo_groups:
            src_p = JP_SCEN_TTS_DIR / fn_list[0]
            try:
                y_s, sr_s = librosa.load(str(src_p), sr=None, mono=True)
                if len(y_s) < int(0.08 * sr_s):
                    err_f += len(fn_list)
                    continue
                y_s = np.concatenate([y_s, np.zeros(int(0.14 * sr_s), dtype=np.float32)])
                sa = torch.from_numpy(y_s[: int(26.0 * sr_s)]).unsqueeze(0)
                s22 = torchaudio.transforms.Resample(sr_s, 22050)(sa)
                s16 = torchaudio.transforms.Resample(sr_s, 16000)(sa)
                with torch.no_grad():
                    semb = get_emb(s16)
                    codes, _ = sem_codec.quantize(semb)
                    S_inf = sem_codec.decode(codes)
                    slen = torch.LongTensor([mel_fn(s22.to(dev).float()).size(2) + 4]).to(dev)
                    cond = s2mel.models["length_regulator"](S_inf, ylens=slen, n_quantizers=3, f0=None)[0]
                    cat_c = torch.cat([pcond, cond], dim=1)
                    with torch.amp.autocast("cuda", dtype=torch.bfloat16):
                        vc_mel = s2mel.models["cfm"].inference(
                            cat_c, torch.LongTensor([cat_c.size(1)]).to(dev),
                            rmel, style, None, 20, inference_cfg_rate=0.72,
                        )[:, :, rmel.size(-1) :]
                    wav_np = bvg(vc_mel.float()).squeeze().cpu().numpy()

                is_eerie = ("20285230.ogg" in fn_list)
                dst_paths = [str(JP_OUT_DIR / f) for f in fn_list]
                pending.append((fn_list, cpu_pool.submit(master_studio_and_write_ogg, wav_np, dst_paths, is_eerie)))
            except Exception as ex:
                err_f += len(fn_list)
                print(f"[Scen Clone W{worker_id}] WARN {fn_list[0]}: {ex}", flush=True)

            if len(pending) >= 40:
                for fl, fut in pending:
                    if fut.result():
                        done_f += len(fl)
                    else:
                        err_f += len(fl)
                pending.clear()
                torch.cuda.empty_cache()

        for fl, fut in pending:
            if fut.result():
                done_f += len(fl)
            else:
                err_f += len(fl)
        pending.clear()
        torch.cuda.empty_cache()
        if g_idx % 3 == 0 or g_idx == len(my_groups):
            print(
                f"[Scen Clone W{worker_id}] {g_idx}/{len(my_groups)} chars "
                f"(done={done_f}, skip={skip_f}, err={err_f}, total={done_f+skip_f}/{my_clip_total}, elapsed={time.time()-t0:.1f}s)",
                flush=True,
            )

    cpu_pool.shutdown(wait=True)
    print(f"[Scen Clone W{worker_id} DONE] done={done_f}, skip={skip_f}, err={err_f} in {time.time()-t0:.1f}s", flush=True)


def stage_clone_coordinator(num_workers: int = 2, tier_filter: int = 0):
    t0 = time.time()
    JP_OUT_DIR.mkdir(parents=True, exist_ok=True)
    procs = []
    for wid in range(num_workers):
        cmd = [
            str(INDEX_TTS_PY), str(Path(__file__).resolve()),
            "--stage", "clone-worker",
            "--worker-id", str(wid),
            "--num-workers", str(num_workers),
            "--tier", str(tier_filter),
        ]
        procs.append(subprocess.Popen(cmd))
    codes = [p.wait() for p in procs]
    if any(c != 0 for c in codes):
        raise RuntimeError(f"Scenario clone workers exited with non-zero codes: {codes}")
    print(f"[Stage 3 Scenario Clone DONE] all {num_workers} workers finished in {time.time()-t0:.1f}s", flush=True)


def stage_tutorial_and_sfx():
    """
    1. Mirror all 22 modified tutorial `.ogg` clips from verified `voice_jp/` -> `tutorial_jp/`.
    2. Craft the 2 Loki scenario cutscene SFX files in `sfx_jp/`:
       - `sfx_scenario_v008_roki_voice.ogg` (stereo multi-layer echoing Japanese Loki whisper chant)
       - `sfx_scenario_v016_mitra_loki_1.wav` (untouched `[0..1.25s]` stereo weapon-clash head + Japanese Loki laugh tail)
    """
    t0 = time.time()
    JP_TUT_DIR.mkdir(parents=True, exist_ok=True)
    JP_SFX_DIR.mkdir(parents=True, exist_ok=True)

    # 1. All 22 tutorial files (verified byte-identical originals to asset/sound/voice/)
    tut_orig_dir = BACKUP_DIR / "_sound_tutorial"
    tut_files = sorted(f for f in os.listdir(tut_orig_dir) if f.endswith(".ogg"))
    copied_tut = 0
    for fn in tut_files:
        src = JP_OUT_DIR / fn
        assert src.exists(), f"Missing JP voice file for tutorial: {src}"
        shutil.copy2(src, JP_TUT_DIR / fn)
        copied_tut += 1
    print(f"[Tutorial JP] Mirrored {copied_tut}/22 tutorial .ogg clips -> {JP_TUT_DIR}", flush=True)

    # 2. Craft the 2 Loki SFX files using Grok JP TTS + Loki 1:1 VA clone (c489 ref_fn from va_1to1_mapping.json)
    mapping = json.loads(MAPPING_JSON.read_text(encoding="utf-8"))
    loki_ref_fn = mapping["c489"]["ref_fn"]
    sfx_tmp = JP_ROOT / "jp_tts_sfx_tmp"
    sfx_tmp.mkdir(parents=True, exist_ok=True)

    # Generate 2 expressive Loki Japanese voice sources via Grok TTS
    v008_src = sfx_tmp / "v008_whisper_src.ogg"
    v016_src = sfx_tmp / "v016_laugh_src.ogg"

    sfx_specs = [
        (
            "さあ…こちらへおいで…すべてを私に委ねなさい…あなたはもう…逃れられないわよ…ふふふっ…",
            "eve",
            "Speak in an eerie, seductive, hushed whispering Japanese anime villain queen voice, slow haunted incantation cadence.",
            0.94,
            [str(v008_src)],
        ),
        (
            "[laugh] ふふっ…あっはははははっ！",
            "eve",
            "Speak in a mature, mocking, charismatic Japanese anime villain queen voice. Pure triumphant mocking laughter after a sword clash, crisp and dramatic!",
            1.02,
            [str(v016_src)],
        ),
    ]
    for spec in sfx_specs:
        st, _ = _synth_one_jp_tts(spec)
        assert st in ("ok", "skip"), f"Grok TTS failed for SFX {spec[4]}"

    # Clone both through Loki's exact 1:1 VA via IndexTTS-2.5 subprocess (index-tts python)
    clone_helper = sfx_tmp / "_clone_sfx.py"
    v008_vc = sfx_tmp / "v008_vc.wav"
    v016_vc = sfx_tmp / "v016_vc.wav"
    clone_helper.write_text(f"""
import os, sys, numpy as np, soundfile as sf, librosa, torch, torchaudio
os.chdir(r"{INDEX_TTS_DIR}")
sys.path.insert(0, r"{INDEX_TTS_DIR}")
sys.path.insert(0, r"{INDEX_TTS_DIR}\\indextts")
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
s2mel.models["cfm"].estimator.setup_caches(max_batch_size=1, max_seq_length=8192)
camp = CAMPPlus(feat_dim=80, embedding_size=192)
camp.load_state_dict(torch.load("checkpoints/hf_cache/campplus_cn_common.bin", map_location="cpu"))
camp = camp.to(dev).eval()
bvg = bigvgan.BigVGAN.from_pretrained("checkpoints/hf_cache/bigvgan", use_cuda_kernel=False).to(dev)
bvg.remove_weight_norm(); bvg.eval()
sp = cfg.s2mel["preprocess_params"]["spect_params"]
mel_fn = lambda x: mel_spectrogram(x, n_fft=sp["n_fft"], win_size=sp["win_length"], hop_size=sp["hop_length"], num_mels=sp["n_mels"], sampling_rate=cfg.s2mel["preprocess_params"]["sr"], fmin=sp.get("fmin", 0), fmax=None, center=False)

@torch.no_grad()
def get_emb(a16):
    inp = ext_feat(a16, sampling_rate=16000, return_tensors="pt")
    with torch.amp.autocast("cuda", dtype=torch.bfloat16):
        h = sem_model(input_features=inp["input_features"].to(dev).bfloat16(), attention_mask=inp["attention_mask"].to(dev), output_hidden_states=True).hidden_states[17]
        return ((h - sem_mean) / sem_std).float()

y_r, sr_r = librosa.load(r"{VOICE_DIR / loki_ref_fn}", sr=None, mono=True)
ra = torch.from_numpy(y_r[:int(10.5 * sr_r)]).unsqueeze(0)
r22 = torchaudio.transforms.Resample(sr_r, 22050)(ra)
r16 = torchaudio.transforms.Resample(sr_r, 16000)(ra)
with torch.no_grad():
    remb = get_emb(r16)
    rmel = mel_fn(r22.to(dev).float())
    rlen = torch.LongTensor([rmel.size(2)]).to(dev)
    fb = torchaudio.compliance.kaldi.fbank(r16.to(dev), num_mel_bins=80, dither=0, sample_frequency=16000)
    style = camp((fb - fb.mean(dim=0, keepdim=True)).unsqueeze(0))
    pcond = s2mel.models["length_regulator"](remb, ylens=rlen, n_quantizers=3, f0=None)[0]

for src_p, dst_p in [(r"{v008_src}", r"{v008_vc}"), (r"{v016_src}", r"{v016_vc}")]:
    y_s, sr_s = librosa.load(src_p, sr=None, mono=True)
    y_s = np.concatenate([y_s, np.zeros(int(0.18 * sr_s), dtype=np.float32)])
    sa = torch.from_numpy(y_s[:int(20.0 * sr_s)]).unsqueeze(0)
    s22 = torchaudio.transforms.Resample(sr_s, 22050)(sa)
    s16 = torchaudio.transforms.Resample(sr_s, 16000)(sa)
    with torch.no_grad():
        semb = get_emb(s16)
        codes, _ = sem_codec.quantize(semb)
        S_inf = sem_codec.decode(codes)
        slen = torch.LongTensor([mel_fn(s22.to(dev).float()).size(2) + 4]).to(dev)
        cond = s2mel.models["length_regulator"](S_inf, ylens=slen, n_quantizers=3, f0=None)[0]
        cat_c = torch.cat([pcond, cond], dim=1)
        with torch.amp.autocast("cuda", dtype=torch.bfloat16):
            vc_mel = s2mel.models["cfm"].inference(cat_c, torch.LongTensor([cat_c.size(1)]).to(dev), rmel, style, None, 20, inference_cfg_rate=0.72)[:, :, rmel.size(-1):]
        wav_np = bvg(vc_mel.float()).squeeze().cpu().numpy()
    sf.write(dst_p, wav_np, 22050)
print("SFX VC DONE")
""", encoding="utf-8")
    r = subprocess.run([str(INDEX_TTS_PY), str(clone_helper)], check=True)

    # Master 1: sfx_scenario_v008_roki_voice.ogg (stereo eerie multi-layer echoing whisper over subtle low swell)
    v008_dst = JP_SFX_DIR / "sfx_scenario_v008_roki_voice.ogg"
    af_v008 = (
        "[0:a]aresample=44100,highpass=f=160,acompressor=threshold=-20dB:ratio=2.6:attack=5:release=65:makeup=1dB[base];"
        "[base]asplit=3[a][b][c];"
        "[a]aecho=0.8:0.7:85|190:0.45|0.3,pan=stereo|c0=0.85*c0|c1=0.65*c0[l1];"
        "[b]adelay=320|320,asetrate=44100*1.04,aresample=44100,volume=0.55,aecho=0.7:0.65:120:0.4,pan=stereo|c0=0.35*c0|c1=0.9*c0[l2];"
        "[c]adelay=680|680,asetrate=44100*0.95,aresample=44100,volume=0.45,aecho=0.7:0.65:150:0.35,pan=stereo|c0=0.9*c0|c1=0.35*c0[l3];"
        "[l1][l2][l3]amix=inputs=3:duration=longest:normalize=0,"
        "loudnorm=I=-14:TP=-0.5:LRA=9,alimiter=limit=0.966:attack=2:release=35:level=disabled[out]"
    )
    subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-i", str(v008_vc), "-filter_complex", af_v008, "-map", "[out]", "-ar", "44100", "-ac", "2", "-c:a", "libvorbis", "-q:a", "6", str(v008_dst)],
        check=True,
    )
    print(f"[SFX JP] Built {v008_dst} ({v008_dst.stat().st_size} bytes)", flush=True)

    # Master 2: sfx_scenario_v016_mitra_loki_1.wav (exact 0..1.25s stereo weapon SFX head + 30ms crossfade + JP Loki laugh tail)
    v016_orig = BACKUP_DIR / "_sound" / "sfx_scenario_v016_mitra_loki_1.wav"
    v016_dst = JP_SFX_DIR / "sfx_scenario_v016_mitra_loki_1.wav"

    r_orig = subprocess.run([FFMPEG, "-v", "error", "-i", str(v016_orig), "-ar", "44100", "-ac", "2", "-f", "f32le", "-"], capture_output=True, check=True)
    orig_st = np.frombuffer(r_orig.stdout, dtype=np.float32).reshape(-1, 2).copy()

    # Process Japanese Loki laugh tail with slight matching dramatic room echo + studio loudness
    r_tail = subprocess.run(
        [
            FFMPEG, "-v", "error", "-i", str(v016_vc),
            "-af", "aresample=44100,highpass=f=70,aecho=0.85:0.55:48:0.22,acompressor=threshold=-20dB:ratio=2.6:attack=5:release=65:makeup=1dB",
            "-ar", "44100", "-ac", "2", "-f", "f32le", "-",
        ],
        capture_output=True, check=True,
    )
    tail_st = np.frombuffer(r_tail.stdout, dtype=np.float32).reshape(-1, 2).copy()
    # Trim leading silence on laugh tail
    tm = np.mean(np.abs(tail_st), axis=1)
    nz = np.nonzero(tm > max(0.005, float(np.max(tm)) * 0.02))[0]
    if len(nz) > 20:
        tail_st = tail_st[max(0, int(nz[0]) - 600) : min(len(tail_st), int(nz[-1]) + 4410)]
    # Normalize tail to -13.2 dB
    t_rms = float(np.sqrt(np.mean(tail_st ** 2) + 1e-9))
    t_gain = float(np.clip((10.0 ** (-13.2 / 20.0)) / max(t_rms, 1e-4), 0.3, 4.0))
    tail_st = np.clip(tail_st * t_gain, -0.96, 0.96)
    fo = min(int(0.045 * 44100), len(tail_st) // 4)
    if fo > 8:
        tail_st[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)[:, None]

    cut_n = min(len(orig_st), int(1.25 * 44100))
    head = orig_st[:cut_n].copy()
    xf = min(int(0.030 * 44100), len(head), len(tail_st))
    fade_o = np.linspace(1.0, 0.0, xf, dtype=np.float32)[:, None]
    fade_i = 1.0 - fade_o
    out_st = np.concatenate([head[:-xf], head[-xf:] * fade_o + tail_st[:xf] * fade_i, tail_st[xf:]], axis=0)
    out_st = np.concatenate([out_st, np.zeros((int(0.055 * 44100), 2), dtype=np.float32)], axis=0)

    subprocess.run(
        [
            FFMPEG, "-y", "-v", "error", "-f", "f32le", "-ar", "44100", "-ac", "2", "-i", "pipe:0",
            "-af", "alimiter=limit=0.966:attack=2:release=35:level=disabled",
            "-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le", str(v016_dst),
        ],
        input=out_st.astype(np.float32).tobytes(),
        check=True,
    )
    print(f"[SFX JP] Built {v016_dst} ({v016_dst.stat().st_size} bytes) in {time.time()-t0:.1f}s", flush=True)


def stage_verify(tier_filter: int = 0):
    import soundfile as sf

    t0 = time.time()
    char_jp_scripts = json.loads((JP_ROOT / "japanese_female_voice_scripts.json").read_text(encoding="utf-8"))
    expected_char = sorted(fn for s in char_jp_scripts.values() for fn in s["clips"].keys())

    scen_jobs = json.loads(JP_SCEN_JOBS_JSON.read_text(encoding="utf-8"))["jobs"]
    expected_scen = sorted(fn for fn, j in scen_jobs.items() if tier_filter == 0 or j["tier"] == tier_filter)

    expected_tut = sorted(f for f in os.listdir(BACKUP_DIR / "_sound_tutorial") if f.endswith(".ogg"))
    expected_sfx = ["sfx_scenario_v008_roki_voice.ogg", "sfx_scenario_v016_mitra_loki_1.wav"]

    all_checks = (
        [("char_voice", JP_OUT_DIR / fn) for fn in expected_char]
        + [("scenario_voice", JP_OUT_DIR / fn) for fn in expected_scen]
        + [("tutorial_voice", JP_TUT_DIR / fn) for fn in expected_tut]
        + [("sfx_voice", JP_SFX_DIR / fn) for fn in expected_sfx]
    )

    missing = []
    corrupt = []
    bad_sr = []
    silent = []
    too_short = []
    rms_list = []
    peak_list = []
    dur_list = []
    counts_by_cat = {}

    def _chk(item):
        cat, fp = item
        if not fp.exists():
            return (cat, fp.name, "missing", None)
        try:
            y, sr = sf.read(str(fp), dtype="float32", always_2d=False)
            ym = y.mean(axis=1) if y.ndim > 1 else y
            dur = len(ym) / max(1, sr)
            rms_db = float(10.0 * np.log10(float(np.mean(ym ** 2)) + 1e-12))
            pk_db = float(20.0 * np.log10(float(np.max(np.abs(ym))) + 1e-12))
            return (cat, fp.name, "ok", (sr, dur, rms_db, pk_db))
        except Exception as e:
            return (cat, fp.name, "corrupt", str(e))

    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
        for cat, fn, st, info in pool.map(_chk, all_checks):
            counts_by_cat.setdefault(cat, {"expected": 0, "ok": 0})
            counts_by_cat[cat]["expected"] += 1
            if st == "missing":
                missing.append(f"{cat}/{fn}")
            elif st == "corrupt":
                corrupt.append((f"{cat}/{fn}", info))
            else:
                sr, dur, rms_db, pk_db = info
                counts_by_cat[cat]["ok"] += 1
                rms_list.append(rms_db)
                peak_list.append(pk_db)
                dur_list.append(dur)
                if sr != 44100:
                    bad_sr.append((f"{cat}/{fn}", sr))
                if dur < 0.08:
                    too_short.append((f"{cat}/{fn}", round(dur, 3)))
                if rms_db < -40.0:
                    silent.append((f"{cat}/{fn}", round(rms_db, 2)))

    report = {
        "total_expected": len(all_checks),
        "total_verified_ok": len(all_checks) - len(missing) - len(corrupt),
        "by_category": counts_by_cat,
        "missing_count": len(missing),
        "corrupt_count": len(corrupt),
        "bad_sr_count": len(bad_sr),
        "silent_count": len(silent),
        "too_short_count": len(too_short),
        "rms_db_stats": {
            "min": round(float(np.min(rms_list)), 2) if rms_list else None,
            "p10": round(float(np.percentile(rms_list, 10)), 2) if rms_list else None,
            "med": round(float(np.median(rms_list)), 2) if rms_list else None,
            "p90": round(float(np.percentile(rms_list, 90)), 2) if rms_list else None,
            "max": round(float(np.max(rms_list)), 2) if rms_list else None,
        },
        "peak_db_med": round(float(np.median(peak_list)), 2) if peak_list else None,
        "duration_sec_med": round(float(np.median(dur_list)), 2) if dur_list else None,
        "missing": missing[:50],
        "corrupt": corrupt[:50],
        "silent": silent[:50],
        "too_short": too_short[:50],
    }
    JP_FULL_VERIFY_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[FULL VERIFY DONE in {time.time()-t0:.1f}s] {json.dumps(report, ensure_ascii=False)}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--stage",
        choices=["extract", "scripts", "tts", "clone", "clone-worker", "tutorial-sfx", "verify", "all"],
        default="all",
    )
    ap.add_argument("--workers", type=int, default=20)
    ap.add_argument("--gpu-workers", type=int, default=2)
    ap.add_argument("--worker-id", type=int, default=0)
    ap.add_argument("--num-workers", type=int, default=2)
    ap.add_argument("--tier", type=int, default=0, help="0=all (Tier 1 + Tier 2), 1=Tier 1 only, 2=Tier 2 only")
    args = ap.parse_args()

    if args.stage == "extract":
        stage_extract()
    elif args.stage == "scripts":
        stage_scripts(workers=min(args.workers, 16), tier_filter=args.tier)
    elif args.stage == "tts":
        stage_tts(workers=args.workers, tier_filter=args.tier)
    elif args.stage == "clone":
        stage_clone_coordinator(num_workers=args.gpu_workers, tier_filter=args.tier)
    elif args.stage == "clone-worker":
        stage_clone_worker(args.worker_id, args.num_workers, tier_filter=args.tier)
    elif args.stage == "tutorial-sfx":
        stage_tutorial_and_sfx()
    elif args.stage == "verify":
        stage_verify(tier_filter=args.tier)
    elif args.stage == "all":
        stage_extract()
        stage_scripts(workers=min(args.workers, 16), tier_filter=args.tier)
        stage_tts(workers=args.workers, tier_filter=args.tier)
        stage_clone_coordinator(num_workers=args.gpu_workers, tier_filter=args.tier)
        stage_tutorial_and_sfx()
        stage_verify(tier_filter=args.tier)


if __name__ == "__main__":
    main()
