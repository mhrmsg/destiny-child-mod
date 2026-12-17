#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Multi-Touchpoint Asset Builder for Destiny Child Character SDK v2.

Handles:
  1. Live2D Model Compilation (unpacked `asset/character/<vid>/*` for hash-free native C++
     FileData loading on Android/MuMu + packed `asset/character/<vid>.pck` for Web Viewers).
     Supports custom PNG artwork rigging (`al2d_dc21_pipeline`), custom `.pck` / folders,
     or donor rig cloning with optional HSV palette transformation.
  2. Official Icon Generation (`128x128` square portrait, `186x512` battle cut-in portrait,
     `128x128` Spa portrait, `512x512` Puppet static emblem).
  3. Bilingual 20-Slot Voice Pack Packaging (`asset/sound/voice/` & `asset/sound/voice_jp/`).
  4. Interactive Multi-Phase Scenario & Unit Crossover Story Compilation (`awaken_<cidx>_1..3.json`,
     `unit_<uidx>_1..2.json`, and `scenario_list.json`).
  5. Lossless, Idempotent 13-Subtable `locale.pck` Patcher & Unpatcher.
"""
from __future__ import annotations

import colorsys
import io
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

_HERE = Path(__file__).resolve().parent
_PCK_TOOLKIT = (_HERE / ".." / "pck-toolkit").resolve()
_MODEL_VIEWER = (_HERE / ".." / "model-viewer").resolve()
_WS_MODEL_VIEWER = (_HERE / ".." / ".." / ".." / "dc_model_viewer").resolve()
_AL2D_DIR = (_HERE / ".." / "live2d-pipeline" / "al2d-dc21").resolve()

for _p in (_PCK_TOOLKIT, _MODEL_VIEWER, _WS_MODEL_VIEWER, _AL2D_DIR):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import pck_io  # type: ignore

try:
    import moc_renderer  # type: ignore
except Exception:
    moc_renderer = None

VOICE_20_SLOTS: Tuple[str, ...] = (
    "boss_long",
    "boss_short",
    "ctskill",
    "death_1",
    "death_2",
    "drive",
    "hit_1",
    "hit_2",
    "hit_3",
    "prskill",
    "skill",
    "spa",
    "startbt",
    "story1",
    "story2",
    "story3",
    "true1",
    "true2",
    "true3",
    "victory",
)

# Exact locale.pck subtable indices verified on v2.9.5 client locale.pck (87 entries)
LOCALE_INDICES = {
    "char_desc": 6,          # <char_idx>\t<biography>
    "skin_name": 12,         # <view_idx>\t<prefix_name>\t<skin_desc>
    "drive_skill": 21,       # <char_idx>\t<drive_name>\tsfx_atk_skill_drive_<attr>_<cXXX>
    "scenario_speaker": 22,  # <SPEAKER_KEY>\t<speaker_display_name>
    "unit_story": 48,        # <unit_idx>\t<unit_title>\t<unit_desc>
    "hecate_story": 59,      # <story_idx>\t<story_title>\t<story_desc>
    "char_tags": 61,         # <char_idx>_<1..N>\t<category>\t<desc>
    "spa_talk": 70,          # <scXXX>_spa_<1..5>\t<spa_touch_dialogue>
    "char_profile": 74,      # <cXXX>_interest / _like / _hate\t<text>
    "item_name": 75,         # <item_idx>\t<item_name>\t<item_desc>
    "char_cv": 78,           # <view_idx>\t<cv_name>
    "voice_chat": 82,        # <view_idx_or_cXXX>_<slot>\t<subtitle>
    "hecate_book": 86,       # <book_idx>\t<shelf_title>\t<book_title>\t<sub_title>\t<book_desc>
}


def pck_shard_prefix(view_idx: str) -> str:
    """Exact replica of Lua `FileManager:GetPckName(viewIdx)` (`pack/00001819`)."""
    if len(view_idx) >= 2 and view_idx[1].isdigit():
        return view_idx[:2]
    return view_idx[:3]


def shift_png_palette(
    png_bytes: bytes,
    hue_shift_deg: float = 0.0,
    sat_scale: float = 1.0,
    val_scale: float = 1.0,
) -> bytes:
    """Apply smooth vectorized HSV palette shift to PNG RGB while preserving exact alpha."""
    if abs(hue_shift_deg) < 0.5 and abs(sat_scale - 1.0) < 0.01 and abs(val_scale - 1.0) < 0.01:
        return png_bytes
    im = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    arr = np.array(im, dtype=np.float32)
    alpha = arr[:, :, 3:4]
    mask = arr[:, :, 3] > 2.0
    if not np.any(mask):
        return png_bytes

    rgb = arr[:, :, :3] / 255.0
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    cmax = np.maximum(np.maximum(r, g), b)
    cmin = np.minimum(np.minimum(r, g), b)
    delta = cmax - cmin

    h = np.zeros_like(cmax)
    nz = delta > 1e-6
    rm = nz & (cmax == r)
    gm = nz & (cmax == g) & (~rm)
    bm = nz & (~rm) & (~gm)
    h[rm] = ((g[rm] - b[rm]) / delta[rm]) % 6.0
    h[gm] = ((b[gm] - r[gm]) / delta[gm]) + 2.0
    h[bm] = ((r[bm] - g[bm]) / delta[bm]) + 4.0
    h = (h / 6.0 + (hue_shift_deg / 360.0)) % 1.0

    s = np.where(cmax > 1e-6, delta / np.maximum(cmax, 1e-6), 0.0)
    # Protect near-neutral skin tones slightly if saturation is low-moderate warm peach, shift high-chroma outfits/hair/FX strongly
    skin_like = (s > 0.06) & (s < 0.34) & (r > g) & (g > b) & (cmax > 0.55)
    eff_hue_blend = np.where(skin_like, 0.20, 1.0)
    orig_h = (h - (hue_shift_deg / 360.0)) % 1.0
    # Circular blend on hue so skin doesn't turn green/purple
    dh = ((h - orig_h + 0.5) % 1.0) - 0.5
    h_final = (orig_h + dh * eff_hue_blend) % 1.0
    s_final = np.clip(s * np.where(skin_like, 1.0, sat_scale), 0.0, 1.0)
    v_final = np.clip(cmax * np.where(skin_like, 1.0, val_scale), 0.0, 1.0)

    i = np.floor(h_final * 6.0).astype(np.int32)
    f = h_final * 6.0 - i
    p = v_final * (1.0 - s_final)
    q = v_final * (1.0 - f * s_final)
    t = v_final * (1.0 - (1.0 - f) * s_final)
    i_mod = i % 6

    ro = np.select([i_mod == 0, i_mod == 1, i_mod == 2, i_mod == 3, i_mod == 4, i_mod == 5], [v_final, q, p, p, t, v_final])
    go = np.select([i_mod == 0, i_mod == 1, i_mod == 2, i_mod == 3, i_mod == 4, i_mod == 5], [t, v_final, v_final, q, p, p])
    bo = np.select([i_mod == 0, i_mod == 1, i_mod == 2, i_mod == 3, i_mod == 4, i_mod == 5], [p, p, t, v_final, v_final, q])

    out_rgb = np.stack([ro, go, bo], axis=-1) * 255.0
    out_rgba = np.concatenate([np.where(mask[:, :, None], out_rgb, arr[:, :, :3]), alpha], axis=-1)
    out_im = Image.fromarray(np.clip(out_rgba, 0, 255).astype(np.uint8), mode="RGBA")
    buf = io.BytesIO()
    out_im.save(buf, format="PNG")
    return buf.getvalue()


def unpack_pck_to_live2d_dir(
    pck_path: Path,
    target_vid: str,
    out_char_dir: Path,
    write_companion_pck: bool = True,
    hue_shift_deg: float = 0.0,
    sat_scale: float = 1.0,
    val_scale: float = 1.0,
) -> Dict[str, Any]:
    """Unpack a Live2D `.pck` into `out_char_dir/<target_vid>/*` AND `out_char_dir/<target_vid>.pck`."""
    hdr, ents = pck_io.read_pck(str(pck_path))
    decoded: List[Tuple[bytes, bytes]] = [(e["hash"], pck_io.decode(e)) for e in ents]

    model_json_obj: Optional[Dict[str, Any]] = None
    model_json_idx = -1
    moc_bytes: Optional[bytes] = None
    png_list: List[Tuple[int, bytes]] = []
    mtn_list: List[Tuple[int, bytes]] = []
    exp_list: List[Tuple[int, bytes]] = []
    phys_bytes: Optional[bytes] = None
    phys_idx = -1

    for idx, (_, data) in enumerate(decoded):
        if data[:3] == b"moc":
            moc_bytes = data
        elif data[:8] == b"\x89PNG\r\n\x1a\n":
            shifted = shift_png_palette(data, hue_shift_deg=hue_shift_deg, sat_scale=sat_scale, val_scale=val_scale)
            png_list.append((idx, shifted))
        elif data.lstrip().startswith(b"# Live2D"):
            mtn_list.append((idx, data))
        else:
            s = data.decode("utf-8-sig", errors="ignore").strip()
            if s.startswith("{"):
                try:
                    j = json.loads(s)
                except Exception:
                    continue
                if "version" in j and "model" in j and "textures" in j:
                    model_json_obj = j
                    model_json_idx = idx
                elif "physics_hair" in j or j.get("type") == "Live2D Physics":
                    phys_bytes = data
                    phys_idx = idx
                elif j.get("type") == "Live2D Expression" or "params" in j or "fade_in" in j:
                    exp_list.append((idx, data))

    if model_json_obj is None or moc_bytes is None or not png_list:
        raise ValueError(f"PCK {pck_path} is missing character.json, .moc, or PNG textures")

    vdir = out_char_dir / target_vid
    vdir.mkdir(parents=True, exist_ok=True)
    written_rel: List[str] = []

    # 1. Write model (.dat)
    model_fn = str(model_json_obj.get("model", "character.dat"))
    (vdir / model_fn).write_bytes(moc_bytes)
    written_rel.append(f"asset/character/{target_vid}/{model_fn}")

    # 2. Write textures
    tex_names = list(model_json_obj.get("textures", []))
    for t_i, (_, png_b) in enumerate(png_list):
        tfn = tex_names[t_i] if t_i < len(tex_names) else f"texture_{t_i:02d}.png"
        if t_i >= len(tex_names):
            tex_names.append(tfn)
        (vdir / tfn).parent.mkdir(parents=True, exist_ok=True)
        (vdir / tfn).write_bytes(png_b)
        written_rel.append(f"asset/character/{target_vid}/{tfn}")
    model_json_obj["textures"] = tex_names

    # 3. Write motions (rename motion filenames cleanly to target_vid prefix)
    motions_obj = model_json_obj.get("motions", {})
    mtn_cursor = 0
    if isinstance(motions_obj, dict):
        for m_group, m_arr in motions_obj.items():
            if not isinstance(m_arr, list):
                continue
            for m_item in m_arr:
                if isinstance(m_item, dict) and "file" in m_item and mtn_cursor < len(mtn_list):
                    new_mfn = f"{target_vid}_{m_group}.mtn" if len(m_arr) == 1 else f"{target_vid}_{m_group}_{mtn_cursor}.mtn"
                    m_item["file"] = new_mfn
                    (vdir / new_mfn).write_bytes(mtn_list[mtn_cursor][1])
                    written_rel.append(f"asset/character/{target_vid}/{new_mfn}")
                    mtn_cursor += 1

    # 4. Write expressions
    exps_arr = model_json_obj.get("expressions", [])
    if isinstance(exps_arr, list):
        for e_i, exp_item in enumerate(exps_arr):
            if isinstance(exp_item, dict) and "file" in exp_item and e_i < len(exp_list):
                efn = str(exp_item["file"])
                (vdir / efn).parent.mkdir(parents=True, exist_ok=True)
                (vdir / efn).write_bytes(exp_list[e_i][1])
                written_rel.append(f"asset/character/{target_vid}/{efn}")

    # 5. Write physics
    if phys_bytes is not None:
        pfn = str(model_json_obj.get("physics", "physics.json"))
        model_json_obj["physics"] = pfn
        (vdir / pfn).write_bytes(phys_bytes)
        written_rel.append(f"asset/character/{target_vid}/{pfn}")

    # 6. Write character.json
    cjson_bytes = json.dumps(model_json_obj, ensure_ascii=False, indent=2).encode("utf-8")
    (vdir / "character.json").write_bytes(cjson_bytes)
    written_rel.append(f"asset/character/{target_vid}/character.json")

    # 7. Also write companion `<target_vid>.pck` for local Web Model Viewer (18765) & Story Preview (8765)
    pck_out = out_char_dir / f"{target_vid}.pck"
    if write_companion_pck:
        png_by_idx = dict(png_list)
        new_ents = []
        for idx, (hb, data) in enumerate(decoded):
            if idx == model_json_idx:
                payload = cjson_bytes
            elif idx in png_by_idx:
                payload = png_by_idx[idx]
            else:
                payload = data
            new_ents.append({"hash": hb, "flag": 0, "stored": payload, "sz": len(payload), "extra": 0})
        pck_io.write_pck(str(pck_out), hdr, new_ents)
        written_rel.append(f"asset/character/{target_vid}.pck")

    return {"vid": target_vid, "pck_path": pck_out, "unpacked_dir": vdir, "files": written_rel}


def render_character_rgba(pck_path: Path, canvas_size: int = 1024) -> Image.Image:
    """Render a full-body transparent RGBA image directly from a character `.pck`."""
    if moc_renderer is not None and hasattr(moc_renderer, "render_pck_model"):
        try:
            res = moc_renderer.render_pck_model(str(pck_path), out_size=canvas_size)
            if isinstance(res, tuple):
                res = res[0]
            if isinstance(res, Image.Image):
                return res.convert("RGBA")
            if isinstance(res, (bytes, bytearray)):
                return Image.open(io.BytesIO(res)).convert("RGBA")
        except Exception:
            pass
    # Fallback: extract first PNG atlas
    _, ents = pck_io.read_pck(str(pck_path))
    for e in ents:
        d = pck_io.decode(e)
        if d[:8] == b"\x89PNG\r\n\x1a\n":
            return Image.open(io.BytesIO(d)).convert("RGBA")
    return Image.new("RGBA", (canvas_size, canvas_size), (45, 52, 72, 255))


def _crop_nonempty_bbox(im: Image.Image) -> Image.Image:
    rgba = im.convert("RGBA")
    arr = np.array(rgba)
    alpha = arr[:, :, 3].copy()
    # Mask out right-gutter blink eyelid patches on 1024x1024 al2d_dc21 atlases
    if rgba.size == (1024, 1024):
        alpha[:, 856:] = 0
    ys, xs = np.nonzero(alpha > 16)
    if len(xs) == 0:
        return rgba
    x0, x1 = max(0, int(xs.min()) - 4), min(rgba.width, int(xs.max()) + 5)
    y0, y1 = max(0, int(ys.min()) - 4), min(rgba.height, int(ys.max()) + 5)
    return rgba.crop((x0, y0, x1, y1))


def _head_center_x(fg: Image.Image) -> int:
    arr = np.array(fg.convert("RGBA"))
    top_h = max(16, int(fg.height * 0.28))
    ys, xs = np.nonzero(arr[:top_h, :, 3] > 32)
    if len(xs) == 0:
        return fg.width // 2
    return int(np.median(xs))


def make_square_icon_128(
    full_rgba: Image.Image,
    accent_rgb: Tuple[int, int, int] = (78, 106, 168),
    is_spa: bool = False,
) -> bytes:
    """Generate an authentic 128x128 Destiny Child square portrait (`portrait` or `spa`)."""
    fg = _crop_nonempty_bbox(full_rgba)
    # Focus tightly on face & upper bust centered on the head's horizontal median
    crop_h = max(64, int(fg.height * (0.40 if not is_spa else 0.48)))
    cx = _head_center_x(fg)
    half_w = crop_h // 2
    head = Image.new("RGBA", (crop_h, crop_h), (0, 0, 0, 0))
    src_x0 = max(0, cx - half_w)
    src_x1 = min(fg.width, cx + half_w)
    sub = fg.crop((src_x0, 0, src_x1, min(fg.height, crop_h)))
    head.paste(sub, ((crop_h - sub.width) // 2, 0), sub)

    # Backdrop gradient
    bg = Image.new("RGBA", (128, 128), (0, 0, 0, 255))
    bg_arr = np.zeros((128, 128, 4), dtype=np.uint8)
    top_c = np.array((48, 38, 52) if is_spa else (26, 31, 46), dtype=np.float32)
    bot_c = np.array(accent_rgb, dtype=np.float32) * (0.75 if is_spa else 0.62)
    t = np.linspace(0.0, 1.0, 128, dtype=np.float32)[:, None, None]
    grad = np.clip(top_c * (1.0 - t) + bot_c * t, 0, 255).astype(np.uint8)
    bg_arr[:, :, :3] = np.broadcast_to(grad, (128, 128, 3))
    bg_arr[:, :, 3] = 255
    bg = Image.fromarray(bg_arr, mode="RGBA")

    char_128 = head.resize((128, 128), Image.Resampling.LANCZOS)
    bg.alpha_composite(char_128, (0, 2))

    if is_spa:
        # Warm steam glow at bottom
        steam = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
        sd = ImageDraw.Draw(steam)
        sd.ellipse((-20, 82, 148, 146), fill=(255, 236, 224, 68))
        steam = steam.filter(ImageFilter.GaussianBlur(radius=6))
        bg.alpha_composite(steam)

    # Crisp 2px dark outer bevel + subtle inner rim
    dr = ImageDraw.Draw(bg)
    dr.rectangle((0, 0, 127, 127), outline=(14, 16, 24, 255), width=2)
    dr.rectangle((2, 2, 125, 125), outline=(255, 255, 255, 44), width=1)
    buf = io.BytesIO()
    bg.save(buf, format="PNG")
    return buf.getvalue()


def make_battle_portrait_186x512(
    full_rgba: Image.Image,
    accent_rgb: Tuple[int, int, int] = (86, 118, 192),
) -> bytes:
    """Generate an authentic 186x512 vertical battle HUD & Drive cut-in portrait."""
    fg = _crop_nonempty_bbox(full_rgba)
    W, H = 186, 512
    bg_arr = np.zeros((H, W, 4), dtype=np.uint8)
    top_c = np.array((18, 22, 34), dtype=np.float32)
    bot_c = np.array(accent_rgb, dtype=np.float32) * 0.68
    t = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None, None]
    bg_arr[:, :, :3] = np.broadcast_to(np.clip(top_c * (1.0 - t) + bot_c * t, 0, 255).astype(np.uint8), (H, W, 3))
    bg_arr[:, :, 3] = 255
    canvas = Image.fromarray(bg_arr, mode="RGBA")

    # Close-up head & upper-bust vertical cut-in centered on face median (matches official Shift-Up 186x512 battle cards)
    sub_h = max(128, int(fg.height * 0.50))
    cx = _head_center_x(fg)
    half_w = max(48, int(sub_h * (W / float(H)) * 0.72))
    sx0 = max(0, cx - half_w)
    sx1 = min(fg.width, cx + half_w)
    sub = fg.crop((sx0, 0, sx1, min(fg.height, sub_h)))
    sc = max(W / max(1, sub.width), H / max(1, sub.height)) * 1.03
    nw, nh = max(1, int(sub.width * sc)), max(1, int(sub.height * sc))
    resized = sub.resize((nw, nh), Image.Resampling.LANCZOS)
    ox = (W - nw) // 2
    oy = max(-16, (H - nh) // 6)
    canvas.alpha_composite(resized, (ox, oy))

    dr = ImageDraw.Draw(canvas)
    dr.rectangle((0, 0, W - 1, H - 1), outline=(12, 14, 22, 255), width=2)
    dr.rectangle((2, 2, W - 3, H - 3), outline=(255, 255, 255, 38), width=1)
    buf = io.BytesIO()
    canvas.save(buf, format="PNG")
    return buf.getvalue()


def make_puppet_icon_512(full_rgba: Image.Image) -> bytes:
    """Generate a 512x512 transparent full-body Puppet emblem."""
    fg = _crop_nonempty_bbox(full_rgba)
    canvas = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    sc = min(472 / max(1, fg.width), 480 / max(1, fg.height))
    nw, nh = max(1, int(fg.width * sc)), max(1, int(fg.height * sc))
    resized = fg.resize((nw, nh), Image.Resampling.LANCZOS)
    canvas.alpha_composite(resized, ((512 - nw) // 2, 512 - nh - 12))
    buf = io.BytesIO()
    canvas.save(buf, format="PNG")
    return buf.getvalue()


def compile_voice_pack(
    client_dir: Path,
    out_root: Path,
    target_skin_vids: List[str],
    char_code: str,
    custom_voice_dir: Optional[Path] = None,
    donor_voice_prefix: str = "c577_01",
) -> List[str]:
    """Build all 20 `.ogg` voice triggers into `asset/sound/voice` & `asset/sound/voice_jp`."""
    written: List[str] = []
    for sub in ("asset/sound/voice", "asset/sound/voice_jp"):
        src_base = client_dir / sub
        dst_base = out_root / sub
        dst_base.mkdir(parents=True, exist_ok=True)
        # Find fallback ogg in src_base for donor
        donor_candidates = sorted(src_base.glob(f"{donor_voice_prefix}_*.ogg"))
        if not donor_candidates:
            donor_candidates = sorted(src_base.glob(f"{donor_voice_prefix.split('_')[0]}_*.ogg"))
        fallback_ogg = donor_candidates[0] if donor_candidates else None

        # Notice Destiny Child names base voices `<cXXX>_<slot>.ogg` AND/OR `<cXXX_01>_<slot>.ogg`
        prefixes_to_emit = [char_code] + [v for v in target_skin_vids if v not in (char_code,)]
        for slot in VOICE_20_SLOTS:
            src_file: Optional[Path] = None
            if custom_voice_dir and custom_voice_dir.is_dir():
                for cand_name in (f"{char_code}_{slot}.ogg", f"{slot}.ogg"):
                    if (custom_voice_dir / cand_name).is_file():
                        src_file = custom_voice_dir / cand_name
                        break
            if src_file is None:
                for dp in (f"{donor_voice_prefix}_{slot}.ogg", f"{donor_voice_prefix.split('_')[0]}_{slot}.ogg"):
                    if (src_base / dp).is_file():
                        src_file = src_base / dp
                        break
            if src_file is None:
                src_file = fallback_ogg
            if src_file is None or not src_file.is_file():
                continue
            raw_ogg = src_file.read_bytes()
            for pfx in prefixes_to_emit:
                out_fn = f"{pfx}_{slot}.ogg"
                (dst_base / out_fn).write_bytes(raw_ogg)
                written.append(f"{sub}/{out_fn}")
    return written


def _make_action(step_type: str, **kwargs: Any) -> Dict[str, Any]:
    d: Dict[str, Any] = {"type": step_type}
    d.update(kwargs)
    return d


def build_interactive_scenarios(
    spec: Dict[str, Any],
    out_root: Path,
) -> Tuple[List[str], Dict[str, List[str]]]:
    """Compile 3 interactive Awakening Story episodes + Unit Crossover Story JSONs."""
    cidx = str(spec["character_idx"])
    char_code = str(spec["char_code"])
    base_vid = f"{char_code}_01"
    awk_vid = f"{char_code}_02"
    speaker_key = str(spec.get("story", {}).get("speaker_key", char_code.upper())).lower()
    cn_name = str(spec.get("names", {}).get("cn", char_code))
    episodes = spec.get("story", {}).get("episodes", [])

    # Default 3 rich interactive multi-character episodes if not fully custom-scripted
    if not episodes:
        episodes = [
            {
                "index": 1,
                "title": f"星盘契约·与{cn_name}的初遇",
                "bg": "bg224_f",
                "bgm": "164",
                "guest_vid": "c001_01",
                "guest_speaker": "same",
                "opening_lines": [
                    ("c001_01", "same", "smile", "Master，快醒醒！今晚观测台的魔力读数完全爆表了，有位非常不得了的契约天子正在回应你的召唤！"),
                    ("c000_01", "same", "idle", "这种仿佛把整片夜空都折叠进掌心的魔力波动……你就是新的契约者吗？"),
                    (base_vid, "same", "smile", f"终于找到你了，唯一能承载星辰真名的Master。我是{cn_name}——从今夜起，我的观测笔只为你一人记录命运。"),
                ],
                "choice_prompt": f"面对{cn_name}递来的星辰契约羽毛笔，你的回应是——",
                "choice_a": "握住她的手，在契约卷轴上签下真名",
                "reply_a": "呵呵……指尖传来的温度比星轨推演还要炽热呢。契约成立，我的主君♡",
                "choice_b": "轻声询问她寻找自己真正的原因",
                "reply_b": "因为在千万条毁灭与重生的世界线里，唯有你从未抛下任何一位天子……这份温柔，我想亲自守护。",
                "closing_line": f"莫娜在窗边会心一笑，而{cn_name}微红着脸颊靠在你的肩侧，属于两人的第一页星图悄然点亮。",
            },
            {
                "index": 2,
                "title": "夜巡茶会·莫娜与丽莎的秘密审问",
                "bg": "bg086_f",
                "bgm": "4",
                "guest_vid": "c002_01",
                "guest_speaker": "same",
                "opening_lines": [
                    ("c002_01", "same", "serious", f"报告Master！根据我的日程统计，{cn_name}最近留在你房间整理作战记录的时间，已经超过莫娜前辈47%了！"),
                    ("c003_01", "same", "surprise", f"哇啊！而且达菲刚才看到{cn_name}姐姐的笔记本里，画满了Master睡着时的侧脸速写哦！"),
                    (base_vid, "same", "shy", "等、等一下达菲！那页是加密的私人观测日志，怎么被你们翻出来了……！"),
                ],
                "choice_prompt": f"看着难得慌乱脸红的{cn_name}，你决定如何替她解围？",
                "choice_a": "笑着宣布这是自己特批的贴身秘书特权",
                "reply_a": "M-Master……当着丽莎和达菲的面说得这么直接，我的心跳频率都要超出记录上限了啦……",
                "choice_b": "把热可可递给她，夸奖她的速写画得很棒",
                "reply_b": "真是犯规的温柔呢……既然被你发现了，下次请看着我的眼睛，让我光明正大地画个够吧。",
                "closing_line": "喧闹又温馨的夜茶会在欢笑声中落幕，她看向你的目光里多了一抹不再掩饰的眷恋。",
            },
            {
                "index": 3,
                "title": "极星觉醒·只属于你的永恒终章",
                "bg": "bg408_f",
                "bgm": "157",
                "guest_vid": "c001_01",
                "guest_speaker": "same",
                "opening_lines": [
                    (awk_vid, "same", "serious", "星盘的最后一重封印已经解开——这不是命运预设的轨迹，而是你与我亲手改写的奇迹。"),
                    ("c000_01", "same", "smile", f"这一路走来，无论是裂界强敌还是深夜的疲惫，都是因为有{cn_name}在身边，我才能走到现在。"),
                    (awk_vid, "same", "shy", "如果观测万千星辰的代价是永恒的孤独，那遇见你，就是整个宇宙赐予我最奢侈的偏爱。"),
                ],
                "choice_prompt": "在璀璨的S级觉醒星辉中，向她许下最终的誓言——",
                "choice_a": "无论未来通往何方，你永远是我最重要的归宿",
                "reply_a": "嗯！把你的过去、现在与永不落幕的明天，全都交给我来铭刻吧，我最爱的Master♡",
                "choice_b": "轻轻拥住她，回应她跨越星海的心意",
                "reply_b": "原来被主君拥入怀中的瞬间，连群星都会嫉妒得黯然失色呢……我会永远陪在你身边的。",
                "closing_line": f"耀眼的觉醒之翼在夜空中舒展，{cn_name}与你的灵魂羁绊至此臻于圆满。",
            },
        ]

    _BG_ALIAS = {"scenario_11": "bg224_f", "home1": "bg086_f"}
    _BGM_ALIAS = {"bgm_lobby_01": "164", "bgm_story_happy": "4", "bgm_story_emotion": "157"}

    written: List[str] = []
    awaken_ids: List[str] = []

    for ep in episodes:
        ep_idx = str(ep.get("index", len(awaken_ids) + 1))
        awaken_ids.append(ep_idx)
        raw_bg = str(ep.get("bg", "bg224_f"))
        bg = _BG_ALIAS.get(raw_bg, raw_bg)
        raw_bgm = str(ep.get("bgm", "4"))
        bgm = _BGM_ALIAS.get(raw_bgm, raw_bgm if raw_bgm.isdigit() else "4")

        if isinstance(ep.get("raw_phases"), dict):
            doc = ep["raw_phases"]
        else:
            p1: Dict[str, Any] = {
                "1": _make_action(
                    "curtain",
                    background="back",
                    bgm="100",
                    fade_out="normal_0.5s",
                    wait="normal_0.5s",
                    fade_in="normal_0.5s",
                ),
            }
            step = 2
            for idx_ln, (ch_vid, spk, expr, line_txt) in enumerate(ep.get("opening_lines", [])):
                resolved_spk = "none" if ch_vid == "none" else "same"
                extra: Dict[str, Any] = {"background": bg, "bgm": bgm} if idx_ln == 0 else {}
                p1[str(step)] = _make_action(
                    "talk",
                    dialogue=line_txt,
                    char=ch_vid,
                    speaker=resolved_spk if spk in ("same", "mona", "lisa", "davi", "hero", speaker_key) else spk,
                    pos="left" if ch_vid == "c000_01" else "center",
                    distance="far" if ch_vid in (base_vid, awk_vid) else "near",
                    facial=expr,
                    **extra,
                )
                step += 1
            active_vid = awk_vid if ep_idx == "3" else base_vid
            p1[str(step)] = _make_action(
                "talk",
                dialogue=str(ep.get("choice_prompt", "你的选择是——")),
                char=active_vid,
                speaker="same",
                pos="center",
                distance="far",
                facial="smile",
                branch_theme="ux/talk/btn_script_select_form_01.mvd",
                branch={
                    "branch1": {"selection": str(ep.get("choice_a", "回应她的心意")), "target": "2"},
                    "branch2": {"selection": str(ep.get("choice_b", "轻声鼓励她")), "target": "3"},
                },
            )
            p2 = {
                "1": _make_action(
                    "talk",
                    dialogue=str(ep.get("reply_a", "谢谢你，Master♡")),
                    char=active_vid,
                    speaker="same",
                    pos="center",
                    distance="far",
                    facial="shy",
                ),
                "2": _make_action("jump_phase", target="4"),
            }
            p3 = {
                "1": _make_action(
                    "talk",
                    dialogue=str(ep.get("reply_b", "有你在身边，我就无所畏惧。")),
                    char=active_vid,
                    speaker="same",
                    pos="center",
                    distance="far",
                    facial="smile",
                ),
                "2": _make_action("jump_phase", target="4"),
            }
            p4 = {
                "1": _make_action(
                    "talk",
                    dialogue=str(ep.get("closing_line", "羁绊悄然加深。")),
                    char="none",
                    speaker="none",
                    dialogue_board="center",
                ),
                "2": _make_action(
                    "curtain",
                    background="back",
                    bgm="100",
                    fade_out="longest_1.5s",
                    wait="normal_0.5s",
                    fade_in="normal_0.5s",
                ),
            }
            doc = {"phase1": p1, "phase2": p2, "phase3": p3, "phase4": p4}

        payload = ("\ufeff" + json.dumps(doc, ensure_ascii=False, indent=2).replace("\n", "\r\n")).encode("utf-8")
        for rel_dir in ("asset/scenario/script", "asset/character/story_ext"):
            d = out_root / rel_dir
            d.mkdir(parents=True, exist_ok=True)
            fn = f"awaken_{cidx}_{ep_idx}.json"
            (d / fn).write_bytes(payload)
            written.append(f"{rel_dir}/{fn}")

    # Optional Unit Crossover Story (`unit_<uidx>_1.json` & `_2.json`)
    unit_cfg = spec.get("relations", {}).get("unit_bond")
    if isinstance(unit_cfg, dict) and unit_cfg.get("idx"):
        uidx = str(unit_cfg["idx"])
        unit_title = str(unit_cfg.get("name_cn", f"{cn_name}与夜世界秘书室"))
        for u_state in ("1", "2"):
            udoc = {
                "phase1": {
                    "1": _make_action(
                        "curtain",
                        background="back",
                        bgm="100",
                        fade_out="normal_0.5s",
                        wait="normal_0.5s",
                        fade_in="normal_0.5s",
                    ),
                    "2": _make_action(
                        "talk",
                        dialogue=f"欢迎加入『{unit_title}』特别行动组！有{cn_name}的星轨演算加上我的现场指挥，Master这次可没有偷懒的借口咯~",
                        background="bg086_f",
                        bgm="4",
                        char="c001_01",
                        speaker="same",
                        pos="left",
                        distance="near",
                        facial="smile",
                    ),
                    "3": _make_action(
                        "talk",
                        dialogue=f"我已经把{cn_name}拟定的战术表同步进日程本了，作战效率提升了整整两倍！",
                        char="c002_01",
                        speaker="same",
                        pos="right",
                        distance="near",
                        facial="smile",
                    ),
                    "4": _make_action(
                        "talk",
                        dialogue="能和莫娜、丽莎还有大家并肩守护在Master身边……这就是我梦寐以求的最美星图。",
                        char=awk_vid if u_state == "2" else base_vid,
                        speaker="same",
                        pos="center",
                        distance="normal",
                        facial="smile",
                    ),
                    "5": _make_action(
                        "curtain",
                        background="back",
                        bgm="100",
                        fade_out="longest_1.5s",
                        wait="normal_0.5s",
                        fade_in="normal_0.5s",
                    ),
                }
            }
            upayload = ("\ufeff" + json.dumps(udoc, ensure_ascii=False, indent=2).replace("\n", "\r\n")).encode("utf-8")
            for rel_dir in ("asset/scenario/script", "asset/character/story_ext"):
                d = out_root / rel_dir
                d.mkdir(parents=True, exist_ok=True)
                fn = f"unit_{uidx}_{u_state}.json"
                (d / fn).write_bytes(upayload)
                written.append(f"{rel_dir}/{fn}")

    return written, {cidx: awaken_ids}


def _yappy_compress_best(data: bytes) -> bytes:
    """Lossless Yappy compressor compatible with Shift-Up `flag=3` PCK entries."""
    import yappy  # type: ignore

    n = len(data)
    out = bytearray()
    lit = bytearray()
    chains: Dict[bytes, List[int]] = {}
    p = 0

    def flush_lit() -> None:
        if not lit:
            return
        i = 0
        while i < len(lit):
            chunk = lit[i : i + 32]
            out.append(len(chunk) - 1)
            out.extend(chunk)
            i += len(chunk)
        lit.clear()

    while p < n:
        best_code = 0
        best_len = 0
        best_off = 0
        if p + 4 <= n:
            key = data[p : p + 4]
            cands = chains.get(key)
            if cands:
                max_possible = min(32, n - p)
                for cand in reversed(cands[-128:]):
                    off = p - cand
                    if off >= 4096:
                        break
                    lim = min(max_possible, off)
                    if lim <= best_len or data[cand + best_len] != data[p + best_len]:
                        continue
                    ml = 0
                    while ml < lim and data[cand + ml] == data[p + ml]:
                        ml += 1
                    if ml >= 4:
                        code = yappy._yappy_maps[ml - 4][off >> 8]
                        enc_len = yappy._yappy_info[code] & 0xFF
                        if 4 <= enc_len <= ml and enc_len > best_len:
                            best_len = enc_len
                            best_code = code
                            best_off = off
                            if best_len == 32:
                                break
            chains.setdefault(key, []).append(p)
        if best_len >= 4:
            flush_lit()
            out.append(best_code)
            out.append(best_off & 0xFF)
            for k in range(1, best_len):
                if p + k + 4 <= n:
                    chains.setdefault(data[p + k : p + k + 4], []).append(p + k)
            p += best_len
        else:
            lit.append(data[p])
            p += 1
    flush_lit()
    return bytes(out)


def _set_pck_entry_flag3(e: Dict[str, Any], raw_bytes: bytes) -> None:
    import pck_crypt  # type: ignore

    comp = _yappy_compress_best(raw_bytes)
    e["flag"] = 3
    e["stored"] = pck_crypt.encrypt(comp)
    e["sz"] = len(raw_bytes)


def patch_pack_pck_ext_scenario(pack_pck_path: Path, make_backup: bool = True) -> bool:
    """Idempotently enable loose scenario script fallback (`asset/character/story_ext/<name>.json`)
    inside `pack.pck` (`scenario_file_manager.lua`) without changing `pack.pck` byte size
    (keeping `[DC-OTA]` `curSz == expSz` so OTA never overwrites the hook).
    """
    import struct as _st

    pack_pck_path = Path(pack_pck_path)
    if not pack_pck_path.is_file():
        return False
    orig_file_size = pack_pck_path.stat().st_size
    if make_backup:
        bak = pack_pck_path.with_name(pack_pck_path.name + ".bak_childsdk")
        if not bak.exists():
            shutil.copy2(pack_pck_path, bak)

    hdr, ents = pck_io.read_pck(str(pack_pck_path))
    changed = False

    orig_code_8_32 = _st.pack(
        "<25I",
        0x0000c10c, 0x0241011c, 0x0001418c, 0x03418198, 0x01808103, 0x00000116, 0x80044012,
        0x0001c10c, 0x0242011c, 0x01800188, 0x01808103, 0x00004116, 0x8002c012,
        0x0000c10c, 0x0242411c, 0x0002818a, 0x008001c8, 0x02008103,
        0x0001c14c, 0x02c2015c, 0x020001c8, 0x01808143, 0x00000156, 0x80000012, 0x01000124,
    )
    new_code_8_32 = _st.pack(
        "<25I",
        0x0001c10c, 0x0242011c, 0x01800188, 0x01808103, 0x00004116, 0x80048012,
        0x0002810a, 0x00800148, 0x0000818a, 0x02018120,
        0x0003014c, 0x0003418a, 0x020001c8, 0x01804143,
        0x0001c14c, 0x02c2015c, 0x020001c8, 0x01808143, 0x00000156, 0x80010012, 0x01000124,
        0x02000108, 0x02000108, 0x02000108, 0x02000108,
    )
    new_dir_const = _st.pack("<I", 27) + b"asset/character/story_ext/\x00"
    old_fmt_1 = _st.pack("<I", 33) + b"asset/scenario/script/%s/%s.json\x00"
    old_fmt_2 = _st.pack("<I", 33) + b"asset/scenario/ext_cn/%s/%s.json\x00"

    old_auth = _st.pack("<I", 16) + b":8888/auth?sid=\x00"
    new_auth = _st.pack("<I", 16) + b"/auth?v=01&sid=\x00"

    for e in ents:
        d = bytes(pck_io.decode(e))
        if b"scenario_file_manager.lua" in d[:80]:
            d2 = d
            if orig_code_8_32 in d2:
                d2 = d2.replace(orig_code_8_32, new_code_8_32, 1)
            for ofmt in (old_fmt_1, old_fmt_2):
                if ofmt in d2:
                    d2 = d2.replace(ofmt, new_dir_const, 1)
            if d2 != d or e["flag"] == 0:
                _set_pck_entry_flag3(e, d2)
                changed = True
        elif b"platform_login_window.lua" in d[:80] and old_auth in d:
            d2 = d.replace(old_auth, new_auth, 1)
            _set_pck_entry_flag3(e, d2)
            changed = True

    if changed:
        # Ensure total packed size <= orig_file_size (compress an uncompressed entry if ever needed)
        total_calc = 12 + 25 * len(ents) + sum(len(x["stored"]) for x in ents)
        if total_calc > orig_file_size:
            for e in ents:
                if e["flag"] in (0, 2) and e["sz"] > 2048:
                    raw_e = bytes(pck_io.decode(e))
                    _set_pck_entry_flag3(e, raw_e)
                    total_calc = 12 + 25 * len(ents) + sum(len(x["stored"]) for x in ents)
                    if total_calc <= orig_file_size:
                        break
        pck_io.write_pck(str(pack_pck_path), hdr, ents)
        cur_sz = pack_pck_path.stat().st_size
        if cur_sz < orig_file_size:
            with open(pack_pck_path, "ab") as fp:
                fp.write(b"\x00" * (orig_file_size - cur_sz))
    return changed


def patch_locale_pck(
    locale_pck_path: Path,
    patches_by_index: Dict[int, Dict[str, str]],
    make_backup: bool = True,
) -> int:
    """Idempotently upsert `key -> rest_of_line` rows into `locale.pck` subtables."""
    locale_pck_path = Path(locale_pck_path)
    if make_backup:
        bak = locale_pck_path.with_name(locale_pck_path.name + ".bak_childsdk")
        if locale_pck_path.exists() and not bak.exists():
            shutil.copy2(locale_pck_path, bak)

    hdr, ents = pck_io.read_pck(str(locale_pck_path))
    updated_entries = 0
    for idx, kv_map in patches_by_index.items():
        if not kv_map or idx < 0 or idx >= len(ents):
            continue
        raw = pck_io.decode(ents[idx])
        has_bom = raw.startswith(b"\xef\xbb\xbf")
        txt = raw.decode("utf-8-sig", errors="replace")
        nl = "\r\n" if "\r\n" in txt else "\n"
        lines = txt.splitlines()

        # Detect whether this subtable uses `KEY = "VAL"` or `KEY\tVAL...`
        uses_equals = any(
            ("=" in ln and "\t" not in ln and not ln.lstrip().startswith("//"))
            for ln in lines[:40]
            if ln.strip()
        )

        remaining = dict(kv_map)
        new_lines: List[str] = []
        for ln in lines:
            stripped = ln.strip()
            if not stripped or stripped.startswith("//"):
                new_lines.append(ln)
                continue
            if uses_equals and "=" in ln:
                k = ln.split("=", 1)[0].strip()
                if k in remaining:
                    val = remaining.pop(k)
                    new_lines.append(f'{k} = "{val}"')
                    continue
            elif "\t" in ln:
                k = ln.split("\t", 1)[0].strip()
                if k in remaining:
                    val = remaining.pop(k)
                    new_lines.append(f"{k}\t{val}")
                    continue
            new_lines.append(ln)

        for k, val in remaining.items():
            if uses_equals:
                new_lines.append(f'{k} = "{val}"')
            else:
                new_lines.append(f"{k}\t{val}")

        out_txt = nl.join(new_lines) + nl
        out_bytes = (b"\xef\xbb\xbf" if has_bom else b"") + out_txt.encode("utf-8")
        pck_io.set_raw(ents[idx], out_bytes)
        updated_entries += 1

    if updated_entries > 0:
        pck_io.write_pck(str(locale_pck_path), hdr, ents)
    return updated_entries


def remove_locale_keys(locale_pck_path: Path, keys_by_index: Dict[int, Iterable[str]]) -> int:
    """Remove specified keys from `locale.pck` subtables during rollback."""
    locale_pck_path = Path(locale_pck_path)
    if not locale_pck_path.exists():
        return 0
    hdr, ents = pck_io.read_pck(str(locale_pck_path))
    removed = 0
    for idx, keys in keys_by_index.items():
        kset = {str(k) for k in keys}
        if not kset or idx < 0 or idx >= len(ents):
            continue
        raw = pck_io.decode(ents[idx])
        has_bom = raw.startswith(b"\xef\xbb\xbf")
        txt = raw.decode("utf-8-sig", errors="replace")
        nl = "\r\n" if "\r\n" in txt else "\n"
        kept: List[str] = []
        for ln in txt.splitlines():
            s = ln.strip()
            if s and not s.startswith("//"):
                k = s.split("=", 1)[0].strip() if ("=" in s and "\t" not in s) else s.split("\t", 1)[0].strip()
                if k in kset:
                    removed += 1
                    continue
            kept.append(ln)
        out_bytes = (b"\xef\xbb\xbf" if has_bom else b"") + (nl.join(kept) + nl).encode("utf-8")
        pck_io.set_raw(ents[idx], out_bytes)
    if removed > 0:
        pck_io.write_pck(str(locale_pck_path), hdr, ents)
    return removed
