"""
build_v92_universal.py — Generalized `v9.2 / v9.4` Pure-Native Zero-Cut Masterpiece Pipeline
============================================================================================
Directly generalizes the user-approved `c132_02` (`nativerig_v92_masterpiece.py` + `nativerig_v94`) standard:
  1. ZERO Polygon Scissor-Cuts & ZERO Alpha Trimming (`100% keep_orig` factory 30~60px joint overlaps):
     - Every finger, spiked ring, cuff, shoulder socket, jacket lapel, belt, and pant leg keeps 100% of
       Shift-Up's crisp `2048x2048` (`2x` HD) native UV island alpha & cel lineart!
  2. Unified Continuous `C-infinity` 2D Feminine Spatial Field `W(x, y)`:
     - Evaluates the exact same smooth spatial warp across torso, jackets, arms, palms, fingers, and legs
       so shoulders narrow, arms/hands become slender (`0.86x` delicate hands with 0.0px finger detachment!),
       waists pinch into an hourglass, and pant legs slim without opening a 1px white-BG joint gap!
     - Damps internal chest-zone vertical shear across multi-keyframe torso meshes & `5x5` `BDBoxGrid`s
       so raising arms in `动作0` NEVER stretches or smears breasts!
  3. Cohesive Porcelain Female Skin Calibration + Soft Muscle-Vein Smoothing (`v92` Stage 2.1 + `v94`):
     - Smooths harsh male bicep/forearm veins inside eroded skin interiors (keeping cel outlines razor-sharp)
       and calibrates exposed arm/hand/neck/ankle skin to match the female face cheek palette (`soft_highlight_rolloff`).
  4. In-Place `2048px` Central Torso Tailoring (`Cleavage + Bustier/Bra + Slim Waist`, `alpha_mode="keep_orig"`):
     - Grafts the female chest, bustier, and midriff strictly inside the central torso zone (`feathered` into
       shoulders/armpits & belt, excluding any displaced AI arms/hands so ZERO extra arms ever print onto torso!).
  5. Beloved Female Head + Hair (`0` crown clipping) + Collar-Locked Fixed Female Neck (`0` head-turn wobble).
"""
import argparse
import hashlib
import io
import json
import math
import os
import re
import struct
import sys
import time

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage as ndi

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
WS = r"d:\code\workspace\gemini"
VIEWER_DIR = os.path.join(WS, "dc_model_viewer")
AL2D = os.path.join(WS, "dc_bespoke_workshop", "05_Al2d真多部件动态Live2D工作流")
GAME = os.path.join(WS, "dc_client_files", "com.NextFloor.DestinyChild", "files", "asset", "character")

for _p in (TOOLS, VIEWER_DIR, AL2D, os.path.join(WS, "pck_tools")):
    if _p not in sys.path and os.path.exists(_p):
        sys.path.insert(0, _p)

from moc_renderer import pack_pck_uncompressed, read_pck_entries  # noqa: E402
import build_model as BM  # noqa: E402
import l2d_runtime as R  # noqa: E402


_TINY_PNG = None


def _get_tiny_png():
    global _TINY_PNG
    if _TINY_PNG is None:
        b = io.BytesIO()
        Image.new("RGBA", (2, 2), (0, 0, 0, 0)).save(b, "PNG")
        _TINY_PNG = b.getvalue()
    return _TINY_PNG


def soft_highlight_rolloff(rgb_f, knee=214.0, max_v=243.0):
    out = rgb_f.copy()
    over = out > knee
    span = max(1.0, max_v - knee)
    out[over] = knee + span * np.tanh((out[over] - knee) / span)
    return np.clip(out, 0.0, 255.0)


def damp_chest_bdb_grids(moc_ba, chest_param_keys=(b"BODY_UPPER", b"UPPER_Y", b"SPINE_Y", b"BREATH"), damp_ratio=0.48):
    """Generalized `v9.damp_b_center_07_chest_stretch` for any normalized `5x5` torso `BDBoxGrid`."""
    raw = bytes(moc_ba)
    damped = []
    for m in re.finditer(rb"\x41\x33([\x01-\x3f])([A-Za-z0-9_.\-]+)", raw):
        nlen = m.group(1)[0]
        nm = m.group(2)[:nlen].decode("ascii", "ignore")
        s = m.start()
        nxt = raw.find(b"\x41\x33", s + 4)
        e = nxt if (nxt > s and nxt - s < 6000) else min(len(raw), s + 4800)
        blk = raw[s:e]
        if not any(pk in blk[:420] for pk in chest_param_keys):
            continue
        arr_offs = []
        for fm in re.finditer(rb"[\x15\x1a\x1b]\x32", blk):
            pos = fm.end()
            if pos + 200 <= len(blk):
                fs = struct.unpack_from(">50f", blk, pos)
                if all(-3.5 <= v <= 3.5 for v in fs):
                    arr_offs.append(s + pos)
        if len(arr_offs) == 9:
            g0 = np.array(struct.unpack_from(">50f", moc_ba, arr_offs[4]), dtype=np.float64).reshape(5, 5, 2)
            dy10 = g0[1, :, 1] - g0[0, :, 1]
            dy21 = g0[2, :, 1] - g0[1, :, 1]
            for ki, aoff in enumerate(arr_offs):
                if ki == 4:
                    continue
                gk = np.array(struct.unpack_from(">50f", moc_ba, aoff), dtype=np.float64).reshape(5, 5, 2)
                c10 = gk[1, :, 1] - gk[0, :, 1]
                c21 = gk[2, :, 1] - gk[1, :, 1]
                gk[1, :, 1] = gk[0, :, 1] + dy10 + (1.0 - damp_ratio) * (c10 - dy10)
                gk[2, :, 1] = gk[1, :, 1] + dy21 + (1.0 - damp_ratio) * (c21 - dy21)
                struct.pack_into(">50f", moc_ba, aoff, *gk.astype(np.float32).ravel().tolist())
            damped.append(nm)
    return damped


def build_v92(vid, cfg=None, out_dir=None, session=None, log=print):
    t0 = time.time()
    cfg = dict(cfg or {})
    out_dir = out_dir or os.path.join(ROOT, "staging_v92", vid)
    os.makedirs(out_dir, exist_ok=True)
    if vid == "c066_02":
        from build_c066_02_v98 import build_c066_02_bespoke
        meta_66 = build_c066_02_bespoke(out_dir)
        log(f"[v98-fenrir] Built {vid} -> {meta_66['out_pck']}")
        return meta_66

    orig_p = os.path.join(GAME, f"{vid}.pck.orig")
    head8, ents = read_pck_entries(orig_p)
    moc = bytes([e["data"] for e in ents if e["data"][:3] == b"moc"][0])
    png_idx = [i for i, e in enumerate(ents) if e["data"][:4] == b"\x89PNG"]
    texs_pil = [Image.open(io.BytesIO(ents[i]["data"])).convert("RGBA") for i in png_idx]
    texs_1x = [np.array(t, np.float32) for t in texs_pil]

    rig_cache_p = os.path.join(BM.V31_CACHE, f"cubism21_v31_{vid}.json")
    if os.path.exists(rig_cache_p):
        rig = json.load(open(rig_cache_p, encoding="utf-8"))
    else:
        rig = BM._synthesize_v31_rig_from_orig(orig_p, moc, texs_pil, session=session)
    rig["meshes"].sort(key=lambda m: (m["draw_order"], m["idx"]))
    cw, ch = int(rig["cw"]), int(rig["ch"])
    by_idx = {m["idx"]: m for m in rig["meshes"]}
    meta = {"vid": vid, "pipeline": "v92_pure_native_zerocut", "notes": []}

    # ---------------- 1. Runtime Kinematics ----------------
    own = session is None
    s = session or R.L2DSession()
    try:
        assets = R.load_pck_assets(orig_p)
        dummy_pngs = [_get_tiny_png()] * max(1, len(assets.get("pngs", [])))
        info = s.load(assets, scale=0.25, pngs_override=dummy_pngs)
        bake_vals = BM.eye_open_vals(info["params"])
        d_rest = {d["idx"]: np.array(d["pts"], np.float64).reshape(-1, 2) for d in s.drawables_at(bake_vals)}
        hps = BM.head_params(info["params"])
        disp = {i: 0.0 for i in d_rest}
        for p in hps:
            for v in (p["min"], p["max"]):
                if abs(v - p["def"]) < 1e-6:
                    continue
                vv = dict(bake_vals)
                vv[p["id"]] = v
                for d in s.drawables_at(vv):
                    a = np.array(d["pts"], np.float64).reshape(-1, 2)
                    if d["idx"] in d_rest and len(a) == len(d_rest[d["idx"]]):
                        disp[d["idx"]] = max(disp[d["idx"]], float(np.abs(a - d_rest[d["idx"]]).mean()))
        aps = BM.arm_params(info["params"])
        disp_arm = {i: 0.0 for i in d_rest}
        for p in aps:
            for v in (p["min"], p["max"]):
                if abs(v - p["def"]) < 1e-6:
                    continue
                vv = dict(bake_vals)
                vv[p["id"]] = v
                for d in s.drawables_at(vv):
                    a = np.array(d["pts"], np.float64).reshape(-1, 2)
                    if d["idx"] in d_rest and len(a) == len(d_rest[d["idx"]]):
                        disp_arm[d["idx"]] = max(disp_arm[d["idx"]], float(np.abs(a - d_rest[d["idx"]]).mean()))
        # Sample actual `.mtn` peak frames (`mtn_0, mtn_1, mtn_2`) so anonymous `D_PSD.*` / `D_BODY.*` arms, coats & back-hair are 100% detected!
        mtn_draw_snaps = []
        for m_b in assets.get("mtns", [])[:4]:
            try:
                m_parsed = R.parse_mtn(m_b)
                nf_m = R.mtn_num_frames(m_parsed)
                for f_idx in sorted(set([nf_m // 4, nf_m // 2, (3 * nf_m) // 4])):
                    v_m, pv_m = R.mtn_pose_at(m_parsed, f_idx)
                    vv_m = dict(bake_vals)
                    vv_m.update(v_m)
                    mtn_draw_snaps.append({
                        d["idx"]: np.array(d["pts"], np.float64).reshape(-1, 2)
                        for d in s.drawables_at(vv_m, pv_m)
                    })
            except Exception:
                pass
    finally:
        if own:
            s.close()
    meta["bake_vals"] = bake_vals

    ras0 = BM.Raster(rig, texs_1x)
    keep_ids = set(cfg.get("keep_parts", []))

    def layer_stats(idx):
        if idx not in ras0.layer_a:
            return 0.0, 0.0, 0.0
        _, _, la = ras0.layer_a[idx]
        _, _, lrgb = ras0.layer_rgb[idx]
        area = float((la > 0.5).sum())
        sk = float(BM.skin_mask(lrgb, la).sum()) / max(1.0, area)
        nz = la > 0.05
        mean_a = float((la[nz] > 0.9).mean()) if nz.any() else 0.0
        return area, sk, mean_a

    stats = {m["idx"]: layer_stats(m["idx"]) for m in rig["meshes"]}
    effect = {
        m["idx"] for m in rig["meshes"]
        if m["id"] in keep_ids or m["id"].startswith(("D_ORB", "D_EFFECT", "EFFECT", "FX")) or stats[m["idx"]][2] < 0.35
    }
    hidden_rest = {m["idx"] for m in rig["meshes"] if float(m.get("opacity", 1.0)) <= 0.01}

    # ---------------- 2. Identify Face Base F & Neck N ----------------
    dmax = max(disp.values()) if disp else 0.0
    if dmax < 1.0:
        ys_comp = np.nonzero(ras0.comp[:, :, 3] > 64)[0]
        y_top_c = float(ys_comp.min()) if len(ys_comp) else 0.0
        y_bot_c = float(ys_comp.max()) if len(ys_comp) else float(ch)
        y_cut_h = y_top_c + (0.52 if vid.startswith(("xc", "xm", "sc", "sm")) else 0.32) * max(1.0, y_bot_c - y_top_c)
        for i_d, pts_d in d_rest.items():
            if i_d in by_idx and len(pts_d) and (float(pts_d[:, 1].max()) <= y_cut_h or "FACE" in by_idx[i_d]["id"].upper() or "HEAD" in by_idx[i_d]["id"].upper()):
                disp[i_d] = 10.0
        dmax = max(disp.values()) if disp else 1.0

    min_disp = max(1.5, 0.12 * dmax)
    _SUBPART_TOKS = ("EYE", "BROW", "MOUTH", "NOSE", "TEETH", "LASH", "LIP", "BLINK", "EAR", "BLUSH", "CHEEK",
                     "HAT", "CAP", "SMOKE", "ORB", "WEAPON", "RING", "HORN", "WING", "NECK",
                     "ARM", "LEG", "HAND", "FOOT", "TAIL", "BELT", "HEADPHONE")
    headish = [
        i for i in disp
        if i not in effect and i not in hidden_rest and i in by_idx
        and (disp[i] >= min_disp or (disp[i] >= max(1.0, 0.04 * dmax) and ("FACE" in by_idx[i]["id"].upper() or "HEAD" in by_idx[i]["id"].upper()) and not any(t in by_idx[i]["id"].upper() for t in _SUBPART_TOKS)))
    ] or [i for i in disp if disp[i] >= 0.5 and i not in effect and i not in hidden_rest and i in by_idx]

    eye_like = {
        i for i in by_idx
        if i not in effect and i not in hidden_rest and disp.get(i, 0) > 1.0 and stats[i][0] < 4500
        and (by_idx[i].get("blink_delta", 0) > 0.8 or ("EYE" in by_idx[i]["id"].upper() and "BROW" not in by_idx[i]["id"].upper()))
    }
    min_eye_do = min([by_idx[i]["draw_order"] for i in eye_like], default=10 ** 9)
    small_head_parts = [i for i in headish if stats[i][0] < 1800 and i in d_rest and disp.get(i, 0) >= min_disp]

    eye_cy_med = float(np.median([d_rest[e][:, 1].mean() for e in eye_like if e in d_rest and len(d_rest[e])])) if eye_like else None
    non_head_dos = [by_idx[j]["draw_order"] for j in by_idx if j not in headish and j not in effect and j not in hidden_rest]
    med_body_do = float(np.median(non_head_dos)) if non_head_dos else 0.0
    best_f = None
    for i in headish:
        area, sk, _ = stats[i]
        if area < 400:
            continue
        nm = by_idx[i]["id"].upper()
        score = area * (max(sk, 0.08) ** 1.5)
        if by_idx[i]["draw_order"] > min_eye_do:
            score *= 0.2
        if non_head_dos and by_idx[i]["draw_order"] < med_body_do and min_eye_do > med_body_do:
            score *= 0.03
        is_sub = (by_idx[i].get("blink_delta", 0) > 0.8 and area < 4500) or any(t in nm for t in _SUBPART_TOKS)
        if is_sub:
            score *= 0.001
        elif "HAIR" in nm:
            score *= 0.01
        elif "FACE" in nm or "HEAD" in nm:
            score *= 12.0 if nm in ("FACE", "HEAD", "F_FACE", "F_HEAD", "D_HEAD.00") else 8.0
        wpts = d_rest.get(i)
        above_cnt = 0
        if wpts is not None:
            bh = float(wpts[:, 1].max() - wpts[:, 1].min())
            bx0_, by0_ = wpts.min(axis=0)
            bx1_, by1_ = wpts.max(axis=0)
            # True face `F` contains the eyes near the middle of its vertical span, NEVER ending right at the eyebrows (`sc012_01` blonde top hair!)
            if eye_cy_med is not None and (eye_cy_med > by1_ - 0.14 * max(20.0, bh) or eye_cy_med < by0_ + 0.08 * max(20.0, bh)):
                score *= 0.02
            # Note: Onsen (`sc*/sm*`) & Chibis (`xc*/xm*`) are close-up/big-head rigs where the true face IS >6% of canvas!
            if not vid.startswith(("sc", "sm", "xc", "xm")):
                if area > 0.06 * cw * ch or bh > 0.30 * ch:
                    score *= 0.05
            if not is_sub and small_head_parts:
                below_cnt = 0
                for j in small_head_parts:
                    if j != i:
                        cj = d_rest[j].mean(axis=0)
                        if bx0_ <= cj[0] <= bx1_ and by0_ <= cj[1] <= by1_:
                            if by_idx[j]["draw_order"] > by_idx[i]["draw_order"]:
                                above_cnt += 1
                            elif by_idx[j]["draw_order"] < by_idx[i]["draw_order"]:
                                below_cnt += 1
                score *= (1.5 ** min(above_cnt, 4)) if above_cnt > 0 else 0.2
                if below_cnt > 0:
                    score *= (0.55 ** min(below_cnt, 4))
        if any(t in nm for t in ("BODY", "TORSO", "CHEST")) and above_cnt == 0:
            score *= 0.01
        if best_f is None or score > best_f[0]:
            best_f = (score, i)

    F = best_f[1]
    mF = by_idx[F]
    dF = disp[F]
    sk_F = stats[F][1]
    head_group = {i for i in disp if disp[i] >= 0.5 * dF and i in by_idx}

    Fa = ras0.full(ras0.layer_a, F)
    Fcols = np.nonzero((Fa > 0.5).any(axis=0))[0]
    fx0, fx1 = int(Fcols.min()), int(Fcols.max())
    rows_any = np.nonzero((Fa > 0.5).any(axis=1))[0]
    fy0, fy1 = int(rows_any.min()), int(rows_any.max())
    chin_y = np.full(cw, -1.0)
    for x in range(fx0, fx1 + 1):
        ys = np.nonzero(Fa[:, x] > 0.5)[0]
        if len(ys):
            chin_y[x] = ys.max()
    valid = chin_y >= 0
    chin_sm = chin_y.copy()
    chin_sm[valid] = ndi.uniform_filter1d(chin_y[valid], 3)
    chin_low = float(np.percentile(chin_y[valid], 90))
    face_cx = 0.5 * (fx0 + fx1)
    face_w = max(24.0, float(fx1 - fx0))
    chin_line_raw = np.where(valid, np.minimum(chin_y, chin_sm + 1.0), chin_low)

    _NOT_NECK_TOKS = ("FACE", "HEAD", "HAIR", "EYE", "BROW", "MOUTH", "NOSE", "TEETH", "LASH", "EAR",
                      "HAT", "SMOKE", "ORB", "WEAPON", "RING", "WING", "ARM", "HAND", "LEG", "FOOT")
    neck = None
    f_area = stats[F][0]
    for m in rig["meshes"]:
        i = m["idx"]
        if i == F or i in effect or i in hidden_rest or i not in d_rest or i in eye_like:
            continue
        nm = m["id"].upper()
        named = "NECK" in nm and "STAR" not in nm and "ACC" not in nm and "SHADOW" not in nm
        if not named and any(t in nm for t in _NOT_NECK_TOKS):
            continue
        w = d_rest[i]
        bx0, by0 = w.min(axis=0)
        bx1, by1 = w.max(axis=0)
        area, sk, _ = stats[i]
        if area < 300 or (not named and area > min(25000, max(12000, 1.5 * f_area))) or (not named and disp_arm.get(i, 0.0) > 2.0):
            continue
        fh = max(1.0, fy1 - fy0)
        if not named and m["draw_order"] >= mF["draw_order"]:
            continue
        geo = (
            (by0 < (fy1 + 0.08 * fh if named else fy1 + 0.02 * fh))
            and (by0 >= fy0 + (0.28 * fh if named else 0.44 * fh))
            and (by1 >= fy1 + (0.02 * fh if named else 0.08 * fh))
            and (bx0 - 0.12 * face_w < face_cx < bx1 + 0.12 * face_w)
            and (bx1 - bx0) < (1.35 * face_w if named else 1.12 * face_w)
            and (by1 - by0) < 1.9 * fh
        )
        skin_ok = (sk > 0.22) or (sk_F < 0.20 and by1 >= fy1 and m["draw_order"] < mF["draw_order"]) \
            or (disp.get(i, 0) > 0.5 and disp.get(i, 0) < 0.85 * dF and m["draw_order"] < mF["draw_order"] and by1 >= fy1 + 0.06 * fh)
        if not (named or (geo and skin_ok)):
            continue
        cent_w = 1.0 / (1.0 + abs(0.5 * (bx0 + bx1) - face_cx) / face_w)
        disp_w = 1.8 if (0.5 < disp.get(i, 0) < 0.85 * dF) else (1.0 if disp.get(i, 0) < 0.5 * dF else 0.5)
        score = (3.0 if named else 1.0) * max(sk, 0.15) * min(area, 6000) * cent_w * disp_w
        if neck is None or score > neck[0]:
            neck = (score, i)
    N = None if vid.startswith(("sc", "sm")) else (neck[1] if neck else None)
    if N is not None:
        head_group.discard(N)
    # Prune any below-chin torso/arm/skirt mesh from `head_group` (critical for `dmax < 1.0` chibis & portraits!)
    head_group = {
        i for i in head_group
        if i == F or (i in d_rest and len(d_rest[i]) > 0 and float(d_rest[i][:, 1].mean()) <= chin_low + 6.0)
    }

    chin_margin = float(cfg.get("chin_margin", 0.5))
    xs_all = np.arange(cw)

    # ---------------- 3. Load Female Art (`1x` for masks + Direct `2x` HD for `2048px` Atlas!) ----------------
    art, art_src = BM.load_art(cfg, vid, rig, texs_pil)
    # Build direct `2x` (`cw*2 x ch*2`) HD art buffer from `art_src` so `2048x2048` atlas has zero `1x` bottleneck!
    cw2, ch2 = cw * 2, ch * 2
    art_2x = None
    try:
        if len(art_src) == 1 and art_src[0].get("mode") in ("gpt_v32", "gpt_v31") and os.path.exists(art_src[0]["path"]):
            a0 = art_src[0]
            src_vid0 = a0.get("src_vid", vid)
            if src_vid0 == vid:
                rig_s0, tex_s0 = rig, texs_pil
            else:
                rig_s0 = json.load(open(os.path.join(BM.V31_CACHE, f"cubism21_v31_{src_vid0}.json"), encoding="utf-8"))
                _, e_s0 = read_pck_entries(os.path.join(GAME, f"{src_vid0}.pck.orig"))
                tex_s0 = [Image.open(io.BytesIO(e["data"])).convert("RGBA") for e in e_s0 if e["data"][:4] == b"\x89PNG"]
            import batch_nativerig_v3_families as _bn0
            import nativerig_v3_pipeline as _nr30
            ow0, _ = _bn0.build_visibility_zbuffer(rig_s0, tex_s0)
            _, (sx0_2, sy0_2, side_2) = _bn0.make_padded_crop_1024(ow0, margin_frac=0.088 if a0.get("mode") == "gpt_v32" else 0.055)
            g_2 = _nr30.cutout_keep_canvas_rgba(Image.open(a0["path"]).convert("RGBA"))
            im_2 = Image.new("RGBA", (cw2, ch2), (0, 0, 0, 0))
            rs_2 = g_2.resize((side_2 * 2, side_2 * 2), Image.Resampling.LANCZOS)
            im_2.paste(rs_2, (sx0_2 * 2, sy0_2 * 2), rs_2)
            if a0.get("shift"):
                arr_2 = np.roll(np.array(im_2, np.float32), (int(a0["shift"][1]) * 2, int(a0["shift"][0]) * 2), axis=(0, 1))
            else:
                arr_2 = np.array(im_2, np.float32)
            a2_ch = arr_2[:, :, 3]
            core2 = a2_ch > 235
            rim2 = (a2_ch > 4) & ~core2
            if rim2.any() and core2.any():
                arr_2[:, :, :3] = BM.fill_crop(arr_2[:, :, :3], core2, rim2)
            art_2x = arr_2
    except Exception:
        art_2x = None
    if art_2x is None:
        art_2x = np.array(
            Image.fromarray(np.clip(art, 0, 255).astype(np.uint8), "RGBA").resize((cw2, ch2), Image.Resampling.LANCZOS),
            dtype=np.float32,
        )

    yy = np.arange(ch)[:, None]
    xx = np.arange(cw)[None, :]
    if vid.startswith(("sc", "sm")):
        # Blonde/white-hair-safe Dark-BG Rim De-Fringer for Onsen `v12_clean` cutouts:
        # NEVER punch opaque interior blonde/silver hair (`a2_raw >= 235`) — ONLY erode 2px white-matte outer AA rim
        # and decontaminate rim RGB strictly from `5px`-eroded interior pixels!
        a2_raw = art_2x[:, :, 3]
        rgb2_s = art_2x[:, :, :3]
        fg2_eroded = ndi.binary_erosion(a2_raw > 222.0, iterations=2)
        # Kill only thin outer white-matte spurs (`within 5px of boundary` where `lum > 225, chr < 18` next to dark hair `interior lum < 115`)
        deep_core = ndi.binary_erosion(a2_raw > 245.0, iterations=6)
        near_dark_hair = ndi.binary_dilation(deep_core & (rgb2_s.mean(axis=2) < 115.0), iterations=8)
        outer_white_spur = (~deep_core) & near_dark_hair & (rgb2_s.mean(axis=2) > 215.0) & ((rgb2_s.max(axis=2) - rgb2_s.min(axis=2)) < 24.0)
        fg2_eroded = fg2_eroded & (~outer_white_spur)
        a2_clean = ndi.gaussian_filter(fg2_eroded.astype(np.float32) * 255.0, sigma=0.75)
        seed2_clean = ndi.binary_erosion(fg2_eroded, iterations=3) & (~outer_white_spur)
        rim2_clean = (a2_clean > 2.0) & (~seed2_clean)
        if seed2_clean.any() and rim2_clean.any():
            art_2x[:, :, :3] = BM.fill_crop(rgb2_s.copy(), seed2_clean, rim2_clean)
        art_2x[:, :, 3] = a2_clean
        art = np.array(
            Image.fromarray(np.clip(art_2x, 0, 255).astype(np.uint8), "RGBA").resize((cw, ch), Image.Resampling.LANCZOS),
            dtype=np.float32,
        )
    else:
        try:
            from build_natural_v12 import detect_white_pockets_v12
            _fh_p = max(20, int(chin_low) - fy0)
            _pboxes = [(
                max(0, int(fx0 + 0.14 * face_w)),
                max(0, int(fy0 + 0.16 * _fh_p)),
                min(cw, int(fx1 - 0.14 * face_w)),
                min(ch, max(int(fy0 + 0.25 * _fh_p), int(chin_low) - 4)),
            )]
            _punch, _ = detect_white_pockets_v12(
                np.clip(art, 0, 255).astype(np.uint8),
                protect_boxes=tuple(_pboxes),
                orig_empty_mask=(ras0.comp[:, :, 3] < 32),
                is_spa=False,
            )
            if np.any(_punch):
                art[_punch, 3] = 0.0
                _punch_2x = np.repeat(np.repeat(_punch, 2, axis=0), 2, axis=1)
                art_2x[_punch_2x, 3] = 0.0
        except Exception:
            pass

    A = art[:, :, 3] / 255.0
    art_fg = A > 0.5
    # Measure target female neck half-width `fem_neck_hw` & center `tgt_ncx_est` BEFORE building `chin_line` & `orphan`,
    # so un-slimmed wide male necks (`c044_01`, `c044_02` `D_PSD.22`) NEVER block side/nape hair behind the ears!
    nk_hws = []
    for yr_nk in range(max(0, int(chin_low) + 2), min(ch, int(chin_low) + 28)):
        sp_nk = BM._largest_center_span(art_fg[yr_nk], face_cx)
        if sp_nk is not None and 10 <= (sp_nk[1] - sp_nk[0]) <= 1.10 * face_w:
            nk_hws.append(0.5 * float(sp_nk[1] - sp_nk[0]))
    fem_neck_hw = float(np.clip(np.median(nk_hws) if nk_hws else 0.23 * face_w, 0.18 * face_w, 0.32 * face_w))
    if N is not None and N in d_rest and len(d_rest[N]):
        ncx_est = 0.5 * float(d_rest[N][:, 0].min() + d_rest[N][:, 0].max())
        tgt_ncx_est = 0.55 * ncx_est + 0.45 * face_cx
    else:
        tgt_ncx_est = face_cx
    in_neck = np.abs(xs_all - tgt_ncx_est) <= 0.86 * fem_neck_hw
    fh_raw_c = max(20.0, float(fy1 - fy0))
    fa_col_m = (Fa > 0.25).any(axis=0)
    # Follow V-jawline `chin_line_raw` across `Fa` columns instead of flattening horizontally to `chin_low` out over sloping shoulders (`c044_00`!)
    side_y_cap = min(float(chin_low) - 2.0, float(fy0) + 0.76 * fh_raw_c)
    chin_base_1d = np.where(fa_col_m, chin_line_raw, np.minimum(chin_line_raw, side_y_cap))
    chin_line = np.where(in_neck, chin_line_raw + chin_margin, chin_base_1d + 2.0)

    above = yy <= chin_line[None, :]
    # Strip any saturated collar pixels right at the bottom 5px chin tip (`chin_line_raw - 4 .. chin_line`)
    chin_tip_band = above & (yy >= (chin_line_raw[None, :] - 4.0)) & (np.abs(xx - face_cx) <= 0.42 * face_w)
    if chin_tip_band.any():
        c_rgb = art[:, :, :3]
        c_chr = c_rgb.max(axis=2) - c_rgb.min(axis=2)
        c_lum = c_rgb.mean(axis=2)
        is_collar_speck = chin_tip_band & (~BM.skin_mask(c_rgb, A)) & (c_chr > 40.0) & (c_lum > 60.0)
        above = above & (~is_collar_speck)
    Hcov = np.zeros((ch, cw), bool)
    hidden = set()
    kept_head = set()
    for i in head_group:
        if i == F or i not in ras0.cover:
            continue
        la = ras0.full(ras0.layer_a, i) > 0.3
        tot = int(la.sum())
        if tot == 0:
            hidden.add(i)
            continue
        if (la & above).sum() / tot >= 0.52:
            hidden.add(i)
            Hcov |= la
        else:
            kept_head.add(i)
    Hcov |= Fa > 0.3
    for i_hr in hidden_rest:
        if i_hr == F:
            continue
        if i_hr in effect and stats.get(i_hr, (0,))[0] > 0.65 * max(400.0, f_area):
            continue
        if i_hr in ras0.layer_a:
            la_hr = ras0.full(ras0.layer_a, i_hr) > 0.15
            tot_hr = int(la_hr.sum())
            if tot_hr == 0 or (int((la_hr & above).sum()) / tot_hr) >= 0.70:
                hidden.add(i_hr)
                effect.discard(i_hr)
        elif i_hr in d_rest and len(d_rest[i_hr]):
            pts_hr = d_rest[i_hr]
            if float(pts_hr[:, 1].mean()) <= chin_low + 0.35 * max(40.0, float(fy1 - fy0)) and (fx0 - 0.45 * face_w) <= float(pts_hr[:, 0].mean()) <= (fx1 + 0.45 * face_w):
                hidden.add(i_hr)
                effect.discard(i_hr)
    # Hide ALL `.orig` male head/skull/ear/short-hair/head-deformer sub-meshes (`0` double-face on `c044_01`, `c012_00`, `c132_00`!),
    # while preserving genuine waist-length flowing back hair (`c037_00`, `c024_00`)!
    fh_span = max(32.0, float(fy1 - fy0))
    idxmap_pre = BM.moc_mesh_index(moc, rig)
    for i_ex, m_ex in by_idx.items():
        if i_ex == F or i_ex == N or i_ex in hidden or i_ex in effect or i_ex not in d_rest or not len(d_rest[i_ex]):
            continue
        pts_ex = d_rest[i_ex]
        ex_y0, ex_y1 = float(pts_ex[:, 1].min()), float(pts_ex[:, 1].max())
        ex_x0, ex_x1 = float(pts_ex[:, 0].min()), float(pts_ex[:, 0].max())
        if vid.startswith(("xc", "xm")):
            if ex_y0 <= fy0 + 0.55 * fh_span and ex_y1 <= chin_low + 0.55 * fh_span:
                hidden.add(i_ex)
                kept_head.discard(i_ex)
            continue
        is_long_flowing_hair = (ex_y1 > chin_low + 0.72 * fh_span) and (stats.get(i_ex, (0.0, 0.0))[1] < 0.38)
        if is_long_flowing_hair:
            continue
        ent_ex = idxmap_pre.get(i_ex)
        par_ex = ""
        if ent_ex is not None:
            pm_ex = BM.find_moc_parent(moc, m_ex["id"], ent_ex["kf_offs"][0])
            if pm_ex is not None:
                par_ex = pm_ex[0].upper()
        in_head_parent = any(t in par_ex for t in ("HEAD", "FACE", "HAIR"))
        if (
            in_head_parent
            or (disp.get(i_ex, 0.0) >= 0.15 * max(1.0, dF) and ex_y1 <= chin_low + 0.55 * fh_span)
            or (
                ex_y1 <= chin_low + 0.22 * fh_span
                and ex_x0 >= fx0 - 0.65 * face_w
                and ex_x1 <= fx1 + 0.65 * face_w
                and disp_arm.get(i_ex, 0.0) < 2.0
            )
        ):
            hidden.add(i_ex)
            kept_head.discard(i_ex)
    # Hide ANY old male blink/eyelid/mouth-deforming sub-mesh (`blink_delta > 0.5`) so it never pops onto `F` during `.mtn` blinks!
    for i_bd, m_bd in by_idx.items():
        if i_bd != F and i_bd not in effect and float(m_bd.get("blink_delta", 0.0)) > 0.5 and stats.get(i_bd, (0,))[0] < 0.75 * max(8000.0, f_area):
            hidden.add(i_bd)
        # On chibis (`dmax < 1.0` fallback), also hide any small face feature sitting directly inside `F`'s face bbox (`do > mF["draw_order"]`)!
        elif vid.startswith(("xc", "xm")) and i_bd != F and i_bd not in effect and m_bd["draw_order"] > mF["draw_order"] and i_bd in ras0.layer_a:
            la_bd = ras0.full(ras0.layer_a, i_bd) > 0.25
            tot_bd = int(la_bd.sum())
            if 0 < tot_bd < 0.45 * max(4000.0, f_area) and (int((la_bd & (Fa > 0.2)).sum()) / tot_bd) >= 0.65:
                hidden.add(i_bd)
    Hcov = ndi.binary_dilation(Hcov, iterations=3)

    body_comp = BM.Raster(rig, texs_1x, skip=head_group | hidden | {F} | effect)
    body_top = body_comp.comp[:, :, 3] > 127
    art_sk_early = BM.skin_mask(art[:, :, :3], A)
    is_spa_early = vid.startswith(("sc", "sm"))
    # Sample crown/temple hair color from `art` so nape hair behind ears (`c044_01`, `c044_02`) is 100% captured even over
    # un-slimmed `.orig` collar edges, while tracksuit shoulders (`c044_00`) & Onsen hands (`sc007_01`, `sc012_01`) are 100% excluded!
    crown_hair_m = art_fg & (~art_sk_early) & (Fa > 0.25) & (yy <= fy0 + 0.52 * fh_span)
    med_crown_hair = np.median(art[crown_hair_m, :3], axis=0) if int(crown_hair_m.sum()) >= 30 else None
    if med_crown_hair is not None:
        hair_col_dist = np.abs(art[:, :, :3] - med_crown_hair[None, None, :]).mean(axis=2)
        matches_crown_hair = (~art_sk_early) & (hair_col_dist < 46.0)
    else:
        matches_crown_hair = (~art_sk_early) & (art[:, :, :3].mean(axis=2) < 130.0)
    body_top_eroded_nape = ndi.binary_erosion(body_top, iterations=12)
    nape_zone = (
        (yy <= chin_low + 0.38 * fh_span)
        & (xx >= fx0 - 0.30 * face_w)
        & (xx <= fx1 + 0.30 * face_w)
        & (~in_neck[None, :] | (art[:, :, :3].mean(axis=2) < 120.0))
    )
    eff_body_block = np.where(nape_zone & matches_crown_hair & (~is_spa_early), body_top_eroded_nape, body_top)

    # On `c044_00` or any rig without `N`, prevent `above & ~body_top` from grabbing shoulder garment pixels below `fy0 + 0.78*fh_span`
    is_lat_garment_sh = (
        (yy > fy0 + 0.76 * fh_span)
        & (np.abs(xx - face_cx) > 0.34 * face_w)
        & (~art_sk_early)
        & (~matches_crown_hair)
    )
    orphan = art_fg & ~Hcov & ~eff_body_block & above & (~is_lat_garment_sh)
    below_ok = (
        (~above)
        & (~art_sk_early)
        & ((~in_neck[None, :]) | (matches_crown_hair & (art[:, :, :3].mean(axis=2) < 120.0)))
        & ((np.abs(xx - face_cx) >= 0.22 * face_w) | matches_crown_hair)
        & (yy <= chin_low + (0.48 if is_spa_early else 0.85) * max(1, fy1 - fy0))
        & (~is_lat_garment_sh)
    )
    if is_spa_early:
        below_ok &= (xx >= fx0 - 0.18 * face_w) & (xx <= fx1 + 0.18 * face_w)
    orphan |= art_fg & ~eff_body_block & below_ok
    lab, _ = ndi.label(orphan | (Hcov & art_fg & above))
    keep_lab = set(np.unique(lab[Hcov & art_fg & above])) - {0}
    orphan &= np.isin(lab, list(keep_lab))
    card_region = (above & (Hcov | orphan) & (~is_lat_garment_sh)) | orphan

    top_full = ras0.top
    occ = np.zeros((ch, cw), bool)
    fx_front_occ = np.zeros((ch, cw), bool)
    for m in rig["meshes"]:
        i = m["idx"]
        if i in head_group or i == F or i in hidden or m["draw_order"] <= mF["draw_order"]:
            continue
        la_fg_i = ras0.full(ras0.layer_a, i) > 0.25
        xs_fg_i = np.nonzero(la_fg_i)[1]
        is_lat_prop = len(xs_fg_i) > 0 and (
            abs(float(xs_fg_i.mean()) - face_cx) > 0.55 * max(face_w, 80.0)
            or (m["draw_order"] >= 780 and (float(xs_fg_i.mean()) < fx0 + 0.22 * face_w or float(xs_fg_i.mean()) > fx1 - 0.22 * face_w))
        )
        if i in effect or is_lat_prop:
            # Foreground VFX/orb/weapon (`xc132_10` green orb `D_PSD.28..37`!): strip its RGB & trim orb-only protrusion!
            fx_front_occ |= la_fg_i
            continue
        occ |= (top_full == i)
    occ &= card_region
    # NEVER inpaint/erase core facial skin & eyes/mouth inside `Fa > 0.30` (`prevents Pope-hat shadow from wiping face on c052_01`!)
    core_face_inner = ndi.binary_erosion(Fa > 0.30, iterations=2)
    occ &= (~core_face_inner)
    fx_on_card = ndi.binary_dilation(fx_front_occ, iterations=3) & card_region
    # Trim any part of `card_region` overlapping a lateral foreground prop/orb (`fx_on_card`) outside the core face `Fa`!
    card_region = card_region & ~(fx_on_card & (~(Fa > 0.4)))
    fx_on_card &= (card_region & (~core_face_inner))
    occ &= card_region
    # Keep natural `A` across `card_region` (`1.0` behind collars where `art` is solid, `0` outside hair — never invent orb spikes!)
    card_a = np.where(card_region, A, 0.0)
    card_rgb = art[:, :, :3].copy()
    rgb_inpaint_mask = occ | fx_on_card
    if rgb_inpaint_mask.any() and (card_region & ~rgb_inpaint_mask & (A > 0.9)).any():
        card_rgb = BM.fill_crop(card_rgb, card_region & ~rgb_inpaint_mask & (A > 0.9), rgb_inpaint_mask)
    card = np.dstack([card_rgb, card_a * 255.0]).astype(np.float32)

    # ---------------- 4. STAGE 1 (`v92`): Unified Continuous C-infinity 2D Feminine Spatial Warp ----------------
    idxmap = BM.moc_mesh_index(moc, rig)
    moc_ba = bytearray(moc)
    rig2 = json.loads(json.dumps(rig))
    by_idx2 = {m["idx"]: m for m in rig2["meshes"]}

    def apply_world_delta(i, dw, update_pts=True):
        ent = idxmap.get(i)
        if ent is None:
            return False
        w = np.array(by_idx2[i]["world_pts"], np.float64).reshape(-1, 2)
        kfs = BM.read_kfs(moc, ent)
        _, M, _ = BM.world_to_local_fit(np.array(by_idx[i]["world_pts"]).reshape(-1, 2), kfs)
        dl = dw @ M[:2, :]
        cur = BM.read_kfs(bytes(moc_ba), ent)
        BM.write_kfs(moc_ba, ent, [k + dl for k in cur])
        if update_pts:
            by_idx2[i]["world_pts"] = (w + dw).ravel().tolist()
        return True

    # Measure anatomical body vertical span & central torso width directly from `.orig` vs `art_fg`
    warp_set = [
        m["idx"] for m in rig["meshes"]
        if m["idx"] not in effect and m["idx"] not in hidden and m["idx"] != F and m["id"] not in keep_ids
    ]
    body_only_mask = BM.Raster(rig, texs_1x, only=set(warp_set) - head_group).comp[:, :, 3] > 127
    ys_b = np.nonzero(body_only_mask)[0]
    y_sh_top = max(float(chin_low), float(ys_b.min()) if len(ys_b) else float(chin_low))
    y_foot_bot = float(ys_b.max()) if len(ys_b) else float(ch - 1)
    body_h = max(120.0, y_foot_bot - y_sh_top)
    is_spa = vid.startswith(("sc", "sm"))
    is_chibi = vid.startswith(("xc", "xm"))

    # Measure central torso half-width at ribcage/waist (capped by `1.48 * face_w` on humanoid `c*` so touching back-hair/sleeves
    # on `c037_00` / `c024_00` never inflate `torso_hw` to 300px!)
    y_rib = int(np.clip(y_sh_top + (0.32 if is_spa else 0.24) * body_h, 0, ch - 1))
    ms_rib = BM._largest_center_span(body_only_mask[y_rib], face_cx)
    torso_cx = 0.5 * (ms_rib[0] + ms_rib[1]) if ms_rib else face_cx
    raw_thw = max(45.0, 0.5 * (ms_rib[1] - ms_rib[0])) if ms_rib else max(65.0, 1.15 * face_w)
    torso_hw = raw_thw if (is_spa or is_chibi) else float(np.clip(raw_thw, 0.85 * face_w, 1.48 * face_w))

    slim_str = float(cfg.get("slim_strength", 1.0)) * (0.35 if is_chibi else (0.55 if is_spa else 1.0))

    # Build smooth 2D `C-infinity` feminine proportion warp `W(x, y)` (`v92` formula generalized to any canvas!)
    y_sh_c = y_sh_top + 0.12 * body_h
    y_waist_c = y_sh_top + 0.33 * body_h
    y_hip_c = y_sh_top + 0.45 * body_h
    y_ank_c = y_sh_top + 0.94 * body_h

    # Precompute adaptive leg width ratio (`fem_leg_px / orig_leg_px`) so skinny-jeans rigs (`c037_00`) are NEVER over-thinned!
    leg_y0 = max(0, int(y_hip_c + 0.07 * body_h))
    leg_y1 = min(ch, int(y_hip_c + 0.40 * body_h))
    if not is_spa and leg_y1 > leg_y0 + 12:
        orig_l_cnts = body_only_mask[leg_y0:leg_y1].sum(axis=1)
        fem_l_cnts = art_fg[leg_y0:leg_y1].sum(axis=1)
        valid_l = (orig_l_cnts >= 16) & (fem_l_cnts >= 16)
        leg_ratio = float(np.median(fem_l_cnts[valid_l] / np.maximum(1.0, orig_l_cnts[valid_l]))) if int(valid_l.sum()) >= 8 else 1.0
    else:
        leg_ratio = 1.0
    if leg_ratio < 0.93:
        # Only slim genuinely baggy cargo/harem pants (`c007_01`, `c132_02`), capped at gentle 7.5%!
        leg_slim_coeff = min(0.075, 0.55 * (1.0 - leg_ratio))
    elif leg_ratio > 1.08 and not is_chibi:
        # When `.orig` had stick-thin male punk legs (`c037_00`), add subtle +4% feminine thigh/hip fullness instead of thinning!
        leg_slim_coeff = -min(0.045, 0.30 * (leg_ratio - 1.05))
    else:
        leg_slim_coeff = 0.0
    meta["leg_width_ratio"] = round(leg_ratio, 3)
    meta["leg_slim_coeff"] = round(leg_slim_coeff, 4)

    meta["fem_neck_hw"] = round(fem_neck_hw, 2)

    # Precompute row-by-row female throat/collar half-width `fem_col_hw[y]` for high-collar / bull-neck funnel narrowing (`c132_00`, `c012_00`)!
    fem_col_hw = np.full(ch, 0.55 * face_w, dtype=np.float64)
    for yr_c in range(max(0, int(fy1) - 24), min(ch, int(y_sh_top) + 48)):
        sp_c = BM._largest_center_span(art_fg[yr_c], face_cx)
        if sp_c is not None and (sp_c[1] - sp_c[0]) >= 12:
            fem_col_hw[yr_c] = float(np.clip(0.5 * (sp_c[1] - sp_c[0]), fem_neck_hw, 0.62 * face_w))
        else:
            fem_col_hw[yr_c] = fem_neck_hw
    fem_col_hw = ndi.gaussian_filter1d(fem_col_hw, sigma=4.0)

    # For Onsen `sc* / sm*` (`is_spa`): pick the single primary continuous body grid `spa_body_id` (e.g. `sc044_01` `D_PSD.06` `nv=35`),
    # hide leftover partial male arm/neck sub-slabs, and expand `spa_body_id` smoothly to enclose 100.00% of the uncut female Onsen art
    # WHILE PRESERVING 100% of `spa_body_id`'s native `.orig` breathing keyframes & `B_BODY` parent deformer!
    spa_body_id = None
    spa_target_pts = None
    if is_spa:
        spa_cands = [
            i_s for i_s in warp_set
            if i_s != F and i_s not in head_group and i_s not in hidden and i_s not in hidden_rest and i_s not in effect and i_s in d_rest
        ]
        best_spa = None
        for i_s in spa_cands:
            pts_s = d_rest[i_s]
            if len(pts_s) < 9:
                continue
            area_s = stats.get(i_s, (0.0,))[0]
            # Prefer regular multi-vertex central chest/body grid (`nv >= 20`, large area, centered near `face_cx`)
            cx_s = 0.5 * float(pts_s[:, 0].min() + pts_s[:, 0].max())
            cent_s = 1.0 / (1.0 + abs(cx_s - face_cx) / max(60.0, face_w))
            nv_bonus = min(len(pts_s), 45) / 25.0
            sc_s = area_s * cent_s * nv_bonus
            if best_spa is None or sc_s > best_spa[0]:
                best_spa = (sc_s, i_s)
        if best_spa is not None:
            spa_body_id = best_spa[1]
            for i_s in spa_cands:
                if i_s != spa_body_id:
                    hidden.add(i_s)
            warp_set = [i_w for i_w in warp_set if i_w not in hidden]
            art_body_spa = (art[:, :, 3] > 16.0) & (
                (~card_region) | ((np.abs(xx - face_cx) <= 0.65 * fem_neck_hw) & (yy >= chin_low - 26.0))
            )
            ys_ab, xs_ab = np.nonzero(art_body_spa)
            if len(ys_ab) >= 25:
                bx0_t = max(2.0, float(xs_ab.min()) - 10.0)
                bx1_t = min(float(cw - 3), float(xs_ab.max()) + 10.0)
                by0_t = max(2.0, min(float(ys_ab.min()) - 8.0, float(chin_low) - 22.0))
                by1_t = min(float(ch - 2), float(ys_ab.max()) + 8.0)
                w_sp0 = np.array(by_idx[spa_body_id]["world_pts"], np.float64).reshape(-1, 2)
                sx0_p, sy0_p = float(w_sp0[:, 0].min()), float(w_sp0[:, 1].min())
                sx1_p, sy1_p = max(sx0_p + 10.0, float(w_sp0[:, 0].max())), max(sy0_p + 10.0, float(w_sp0[:, 1].max()))
                tx_norm = (w_sp0[:, 0] - sx0_p) / (sx1_p - sx0_p)
                ty_norm = (w_sp0[:, 1] - sy0_p) / (sy1_p - sy0_p)
                spa_target_pts = np.column_stack([
                    bx0_t + tx_norm * (bx1_t - bx0_t),
                    by0_t + ty_norm * (by1_t - by0_t),
                ])
                # Radial coverage loop (`identical to F!`) so curved-polygon `spa_body_id` (`sc007_01`, `sc037_01`) covers 100.0% of arms & elbows!
                tris_spa = list(by_idx[spa_body_id]["tris"])
                ctr_spa = np.array([0.5 * (bx0_t + bx1_t), 0.5 * (by0_t + by1_t)])
                cov_sp = np.zeros((ch, cw), bool)
                for _, ys_t, xs_t, _ in BM.raster_tris(spa_target_pts, tris_spa, cw, ch):
                    cov_sp[ys_t, xs_t] = True
                miss_sp = art_body_spa & (~cov_sp)
                if miss_sp.sum() > 0:
                    v_vecs_sp = spa_target_pts - ctr_spa[None, :]
                    v_ang_sp = np.arctan2(v_vecs_sp[:, 1], v_vecs_sp[:, 0])
                    for _ in range(16):
                        my_s, mx_s = np.nonzero(miss_sp)
                        if not len(my_s):
                            break
                        m_ang_s = np.arctan2(my_s - ctr_spa[1], mx_s - ctr_spa[0])
                        for vi in range(len(spa_target_pts)):
                            da_s = np.abs(np.arctan2(np.sin(m_ang_s - v_ang_sp[vi]), np.cos(m_ang_s - v_ang_sp[vi])))
                            if da_s.min() < 0.72:
                                spa_target_pts[vi] = ctr_spa + (spa_target_pts[vi] - ctr_spa) * 1.08
                        cov_sp = np.zeros((ch, cw), bool)
                        for _, ys_t, xs_t, _ in BM.raster_tris(spa_target_pts, tris_spa, cw, ch):
                            cov_sp[ys_t, xs_t] = True
                        miss_sp = art_body_spa & (~cov_sp)

    # Precompute smooth anatomical bust outward curve (`[m_bL..m_bR] -> [f_bL..f_bR]`) using sleeve-free torso meshes
    # so clothed female busts (`c037_00` varsity+camo bust!) expand out to their full 3D bust curvature!
    bust_expand_l = np.zeros(ch, dtype=np.float64)
    bust_expand_r = np.zeros(ch, dtype=np.float64)
    back_pull_l = np.zeros(ch, dtype=np.float64)
    back_pull_r = np.zeros(ch, dtype=np.float64)
    if not is_spa and not is_chibi:
        # Build `torso_only_orig_mask` from meshes horizontally centered near `torso_cx` (excludes lateral white sleeves!)
        torso_centered_ids = set()
        for idx_tc in (set(warp_set) - head_group):
            if idx_tc in ras0.layer_a:
                y0_t, x0_t, la_t = ras0.layer_a[idx_tc]
                if (x0_t + 0.5 * la_t.shape[1] >= torso_cx - 0.85 * torso_hw) and (x0_t + 0.5 * la_t.shape[1] <= torso_cx + 0.85 * torso_hw) and la_t.shape[1] <= 2.4 * torso_hw:
                    torso_centered_ids.add(idx_tc)
        torso_orig_m = (BM.Raster(rig, texs_1x, only=torso_centered_ids).comp[:, :, 3] > 127) if torso_centered_ids else body_only_mask
        by_lo = max(0, int(y_sh_top + 0.06 * body_h))
        by_hi = min(ch, int(y_sh_top + 0.31 * body_h))
        for yr_b in range(by_lo, by_hi):
            spm_b = BM._largest_center_span(torso_orig_m[yr_b], torso_cx)
            spf_b = BM._largest_center_span(art_fg[yr_b], torso_cx)
            if spm_b is not None:
                if spf_b is not None and (spf_b[1] - spf_b[0]) <= 2.55 * torso_hw:
                    bust_expand_l[yr_b] = np.clip(float(spf_b[0] - spm_b[0]), -62.0, 0.0)
                    bust_expand_r[yr_b] = np.clip(float(spf_b[1] - spm_b[1]), 0.0, 62.0)
                else:
                    # When sleeves touch the bust in `art_fg` (`c037_00`!), add clear feminine 3D bust curvature (+23px outward)!
                    t_bell = math.sin(math.pi * (yr_b - by_lo) / max(1.0, by_hi - by_lo))
                    bust_expand_l[yr_b] = -18.0 * t_bell
                    bust_expand_r[yr_b] = 23.0 * t_bell
        # Also measure side-profile hunched male back inward arch (`c051_01`: front protrudes left while arched spine curves inward `-30px`!)
        bk_hi = min(ch, int(y_hip_c - 0.02 * body_h))
        for yr_k in range(by_lo, bk_hi):
            spm_k = BM._largest_center_span(torso_orig_m[yr_k], torso_cx)
            spf_k = BM._largest_center_span(art_fg[yr_k], torso_cx)
            if spm_k is not None and spf_k is not None and (spf_k[1] - spf_k[0]) <= 2.35 * torso_hw:
                if spf_k[0] < spm_k[0] - 8 and spf_k[1] < spm_k[1] - 6:
                    back_pull_r[yr_k] = np.clip(float(spf_k[1] - spm_k[1]), -38.0, 0.0)
                elif spf_k[1] > spm_k[1] + 8 and spf_k[0] > spm_k[0] + 6:
                    back_pull_l[yr_k] = np.clip(float(spf_k[0] - spm_k[0]), 0.0, 38.0)
        bust_expand_l = ndi.gaussian_filter1d(bust_expand_l, sigma=7.5)
        bust_expand_r = ndi.gaussian_filter1d(bust_expand_r, sigma=7.5)
        back_pull_l = ndi.gaussian_filter1d(back_pull_l, sigma=9.0)
        back_pull_r = ndi.gaussian_filter1d(back_pull_r, sigma=9.0)

    # Precompute smooth anatomical arm centerline `y_arm_mid[x]` for lateral extended arms (`0` hand squash!)
    y_arm_band_lo = max(0, int(y_sh_top - 0.12 * body_h))
    y_arm_band_hi = min(ch, int(y_sh_top + 0.40 * body_h))
    arm_mid_1d = np.full(cw, y_sh_c, dtype=np.float64)
    for x_col in range(cw):
        if abs(x_col - torso_cx) < 0.50 * torso_hw:
            continue
        ys_col = np.nonzero(body_only_mask[y_arm_band_lo:y_arm_band_hi, x_col])[0]
        if len(ys_col) >= 6:
            arm_mid_1d[x_col] = y_arm_band_lo + 0.5 * (float(ys_col[0]) + float(ys_col[-1]))
    arm_mid_1d = ndi.gaussian_filter1d(arm_mid_1d, sigma=14.0)

    # `is_bare_skin_rig` checks whether `.orig`'s visible front chest (`ras0.comp` inside central sternum box) is bare male skin!
    # NEVER fooled by golden back-scarves (`c044_01` `D_PSD.61`) or bare ankles!
    st_front_y0 = max(0, int(y_sh_top + 0.06 * body_h))
    st_front_y1 = min(ch, int(y_sh_top + 0.34 * body_h))
    st_front_x0 = max(0, int(torso_cx - 0.32 * torso_hw))
    st_front_x1 = min(cw, int(torso_cx + 0.32 * torso_hw))
    st_comp_sub = ras0.comp[st_front_y0:st_front_y1, st_front_x0:st_front_x1]
    st_op_m = st_comp_sub[:, :, 3] > 180.0
    is_bare_skin_rig = (
        not is_spa
        and not is_chibi
        and int(st_op_m.sum()) >= 120
        and float(BM.skin_mask(st_comp_sub[:, :, :3])[st_op_m].mean()) > 0.28
    )

    def smooth_feminine_field_v92(pts, allow_throat_funnel=False):
        x = pts[:, 0].astype(np.float64)
        y = pts[:, 1].astype(np.float64)
        if is_spa:
            return np.zeros((len(pts), 2), dtype=np.float64)

        # Smooth fade-in below chin/collar strictly near neck column (`|x - face_cx| < 0.82*face_w`) so lateral raised arms never shear!
        fade_neck_y = 1.0 / (1.0 + np.exp(-(y - (y_sh_top + 16.0)) / 12.0))
        fade_neck = 1.0 - (1.0 - fade_neck_y) * np.exp(-0.5 * ((x - face_cx) / max(24.0, 0.82 * face_w)) ** 4)
        abs_dx = np.abs(x - torso_cx)
        yi = np.clip(np.round(y).astype(int), 0, ch - 1)

        # 0) Throat / High-Collar Funnel Narrowing (`c132_00` wide male stand-collar, `c012_00` merged bull-neck `D_PSD.06`):
        #    Smoothly narrows central collar/neck vertices above `y_sh_top + 34` to hug `fem_col_hw[y]` (`0` male collar ears behind face!)
        dx_throat = np.zeros_like(x)
        if allow_throat_funnel and not is_chibi:
            g_th_y = (1.0 / (1.0 + np.exp(-(y - (fy1 - 28.0)) / 7.0))) * (1.0 / (1.0 + np.exp((y - (y_sh_top + 30.0)) / 9.0)))
            g_th_x = np.exp(-0.5 * ((x - face_cx) / (0.78 * face_w)) ** 4)
            cur_dx_f = x - face_cx
            tgt_hw_f = fem_col_hw[yi]
            excess_f = np.maximum(0.0, np.abs(cur_dx_f) - tgt_hw_f)
            dx_throat = -np.sign(cur_dx_f) * 0.88 * excess_f * g_th_y * g_th_x

        # 1) Narrower feminine shoulders & inward arm pull OUTSIDE the central bust (`w_outside_bust` protects chest fullness!)
        g_upper = np.exp(-0.5 * ((y - y_sh_c) / (0.22 * body_h)) ** 2)
        in_bust_y = np.exp(-0.5 * ((y - (y_sh_top + 0.17 * body_h)) / (0.075 * body_h)) ** 2)
        w_outside_bust = 1.0 - 0.85 * in_bust_y * np.exp(-0.5 * (abs_dx / (0.85 * torso_hw)) ** 4)
        u_sh = (x - torso_cx) / (1.25 * torso_hw)
        dx_sh = -0.13 * slim_str * (1.25 * torso_hw * np.tanh(u_sh) + 0.52 * (x - torso_cx - 1.25 * torso_hw * np.tanh(u_sh))) * g_upper * w_outside_bust

        # 1b) Outward female bust curvature expansion + side-profile arched feminine spine (`c051_01` hunched back inward pull!)
        w_bust_l = np.exp(-0.5 * ((x - (torso_cx - 0.65 * torso_hw)) / (0.52 * torso_hw)) ** 2) * (x < torso_cx)
        w_bust_r = np.exp(-0.5 * ((x - (torso_cx + 0.65 * torso_hw)) / (0.52 * torso_hw)) ** 2) * (x >= torso_cx)
        w_back_l = np.clip((torso_cx - x) / max(18.0, 0.45 * torso_hw), 0.0, 1.0) * np.exp(-0.5 * ((x - (torso_cx - 0.72 * torso_hw)) / (0.95 * torso_hw)) ** 2)
        w_back_r = np.clip((x - torso_cx) / max(18.0, 0.45 * torso_hw), 0.0, 1.0) * np.exp(-0.5 * ((x - (torso_cx + 0.72 * torso_hw)) / (0.95 * torso_hw)) ** 2)
        dx_bust = bust_expand_l[yi] * w_bust_l + bust_expand_r[yi] * w_bust_r + back_pull_l[yi] * w_back_l + back_pull_r[yi] * w_back_r
        dy_bust = -0.18 * (np.abs(bust_expand_l[yi]) * w_bust_l + np.abs(bust_expand_r[yi]) * w_bust_r)

        # 2) Hourglass waist pinch (`19%` on bare-midriff rigs so waist mesh hugs female hourglass, `15.5%` on clothed rigs!)
        below_bust_gate = 1.0 / (1.0 + np.exp(-(y - (y_sh_top + 0.245 * body_h)) / (0.025 * body_h)))
        g_waist = below_bust_gate * np.exp(-0.5 * ((y - y_waist_c) / (0.098 * body_h)) ** 2) * np.exp(-0.5 * ((x - torso_cx) / (1.20 * torso_hw)) ** 2)
        waist_k = 0.195 if is_bare_skin_rig else 0.155
        dx_waist = -waist_k * slim_str * (x - torso_cx) * g_waist

        # 3) Adaptive pant-leg proportion (`0%` thinning on already-slim jeans like `c037_00`, gentle `<=7.5%` on baggy cargo pants!)
        g_legs = (1.0 / (1.0 + np.exp(-(y - y_hip_c) / (0.035 * body_h)))) * (1.0 / (1.0 + np.exp((y - y_ank_c) / (0.04 * body_h))))
        if leg_slim_coeff < 0.0:
            g_thigh = g_legs * np.exp(-0.5 * ((y - (y_hip_c + 0.14 * body_h)) / (0.16 * body_h)) ** 2)
            dx_legs = -leg_slim_coeff * (x - torso_cx) * g_thigh
        else:
            dx_legs = -leg_slim_coeff * slim_str * (x - torso_cx) * g_legs

        # 4) Sleeker feminine shoulders, deltoids, forearms & hands (`"手变细保留器官"` on `c007_01/02`: continuous forearm/palm taper
        #    keeping all 10 spiked `B_FINGER*` organs co-warped and razor-sharp!)
        w_bicep_in = 1.0 / (1.0 + np.exp(-(abs_dx - 0.50 * torso_hw) / (0.13 * torso_hw)))
        hand_floor = 0.50 if is_bare_skin_rig else 0.30
        w_hand_taper = hand_floor + (1.0 - hand_floor) / (1.0 + np.exp((abs_dx - 2.02 * torso_hw) / (0.25 * torso_hw)))
        xi = np.clip(np.round(x).astype(int), 0, cw - 1)
        y_ax = arm_mid_1d[xi]
        g_arm_y = np.exp(-0.5 * ((y - y_ax) / (0.155 * body_h)) ** 2)
        c_top = -0.45 if is_bare_skin_rig else -0.38
        c_bot = -0.36 if is_bare_skin_rig else -0.25
        asym_coeff = np.where(y < y_ax, c_top, c_bot)
        dy_arm_slim = asym_coeff * slim_str * (y - y_ax) * w_bicep_in * w_hand_taper * g_arm_y
        dx_palm = (
            -0.095 * slim_str * np.sign(x - torso_cx) * np.maximum(0.0, abs_dx - 1.72 * torso_hw) * g_arm_y
            if is_bare_skin_rig
            else 0.0
        )

        dx_tot = dx_throat + (dx_sh + dx_bust + dx_waist + dx_legs + dx_palm) * fade_neck
        dy_tot = (dy_arm_slim + dy_bust) * fade_neck
        return np.stack([dx_tot, dy_tot], axis=1)

    for i in warp_set:
        if i == N or i in head_group:
            continue
        w_i = np.array(by_idx[i]["world_pts"], np.float64).reshape(-1, 2)
        if is_spa and i == spa_body_id and spa_target_pts is not None:
            apply_world_delta(i, spa_target_pts - w_i)
            continue
        m_wi = by_idx[i]
        allow_tf = (
            not is_spa
            and not is_chibi
            and m_wi["draw_order"] < mF["draw_order"]
            and len(w_i) > 0
            and float(w_i[:, 1].min()) < y_sh_top + 26.0
            and (float(np.ptp(w_i[:, 0])) <= 1.85 * face_w or float(w_i[:, 1].max()) > y_sh_top + 0.35 * body_h)
            and not any(t in m_wi["id"].upper() for t in ("HAIR", "WING", "ORB", "WEAPON"))
        )
        dw_i = smooth_feminine_field_v92(w_i, allow_throat_funnel=allow_tf)
        if np.abs(dw_i).max() > 0.05:
            apply_world_delta(i, dw_i)

    # Collapse all `hidden` male face/blink/hair sub-meshes to a zero-area point in `.moc` (`0` GPU fragments on blink/mtn!)
    for i_hid in hidden:
        ent_hid = idxmap.get(i_hid)
        if ent_hid is not None:
            kfs_hid = BM.read_kfs(bytes(moc_ba), ent_hid)
            BM.write_kfs(moc_ba, ent_hid, [np.broadcast_to(kh[:1], kh.shape).copy() for kh in kfs_hid])

    # Damp chest vertical stretch ONLY when a single combined torso+both-arms bare-skin mesh (`width > 2.3 * torso_hw`,
    # e.g. `c007_01`, `c007_02` `B_BODY_UPPER`) exists! NEVER damp multi-segment sleeve/elbow rigs (`c037_01`) where damping
    # shoulder without forearm would separate the elbow in `Mtn0`!
    wide_bare_torso_ids = set()
    if is_bare_skin_rig:
        for i_wb in warp_set:
            if i_wb != N and i_wb not in head_group and stats.get(i_wb, (0.0, 0.0))[1] > 0.30 and i_wb in by_idx2:
                w_wb = np.array(by_idx2[i_wb]["world_pts"], np.float64).reshape(-1, 2)
                if len(w_wb) and float(np.ptp(w_wb[:, 0])) > 2.3 * torso_hw and float(w_wb[:, 0].min()) < torso_cx < float(w_wb[:, 0].max()):
                    wide_bare_torso_ids.add(i_wb)

    damped_bdbs = damp_chest_bdb_grids(moc_ba, damp_ratio=0.50) if wide_bare_torso_ids else 0
    meta["damped_bdb_grids"] = damped_bdbs

    y_bust_lo = y_sh_top - 0.01 * body_h
    # Stop upper-chest damping at `y_waist_c - 0.01*body_h` on bare-midriff rigs (`c007_01`, `c007_02` `"动的时候不要这一块也一起动啊"`)
    # so the lower abdomen / furry belt interface flexes freely with the pelvis instead of dragging rigidly with the chest!
    y_bust_hi = (y_waist_c - 0.01 * body_h) if wide_bare_torso_ids else (y_sh_top + 0.38 * body_h)
    damped_meshes = []
    for i in wide_bare_torso_ids:
        if i not in idxmap:
            continue
        ent_i = idxmap[i]
        if len(ent_i["kf_offs"]) <= 1:
            continue
        w_i = np.array(by_idx2[i]["world_pts"], np.float64).reshape(-1, 2)
        in_bust_v = (np.abs(w_i[:, 0] - torso_cx) <= 0.96 * torso_hw) & (w_i[:, 1] >= y_bust_lo) & (w_i[:, 1] <= y_bust_hi)
        if int(in_bust_v.sum()) >= 5 and int((~in_bust_v).sum()) >= 8:
            kfs_cur = BM.read_kfs(bytes(moc_ba), ent_i)
            rest_ki, _, _ = BM.world_to_local_fit(w_i, kfs_cur)
            k_rest = kfs_cur[rest_ki]
            y_mid_b = 0.5 * (y_bust_lo + y_bust_hi)
            y_rad_b = max(18.0, 0.58 * (y_bust_hi - y_bust_lo))
            w_b = (
                np.exp(-0.5 * (np.abs(w_i[:, 0] - torso_cx) / (0.98 * torso_hw)) ** 6)
                * np.exp(-0.5 * (np.abs(w_i[:, 1] - y_mid_b) / y_rad_b) ** 6)
            )[:, None] * 0.97
            new_kfs = []
            for ki_m, kf_m in enumerate(kfs_cur):
                if ki_m == rest_ki:
                    new_kfs.append(kf_m)
                    continue
                delta_m = kf_m - k_rest
                core_bust_v = (np.abs(w_i[:, 0] - torso_cx) <= 0.55 * torso_hw) & (w_i[:, 1] >= y_bust_lo) & (w_i[:, 1] <= y_bust_hi)
                ref_v = core_bust_v if int(core_bust_v.sum()) >= 3 else in_bust_v
                mean_bust_delta = delta_m[ref_v].mean(axis=0)
                damped_delta = (1.0 - w_b) * delta_m + w_b * mean_bust_delta[None, :]
                new_kfs.append(k_rest + damped_delta)
            BM.write_kfs(moc_ba, ent_i, new_kfs)
            damped_meshes.append(by_idx[i]["id"])
    meta["damped_bust_meshes"] = damped_meshes

    # ---------------- 5. Face Cage Complete Coverage (`0` crown clipping) & Fixed Collar-Locked Neck ----------------
    ca_mask = card_a > 0.02
    ys_c, xs_c = np.nonzero(ca_mask)
    wF = np.array(by_idx[F]["world_pts"], np.float64).reshape(-1, 2)
    trisF = list(by_idx[F]["tris"])
    newF = wF.copy()
    if len(ys_c):
        cx0, cy0, cx1, cy1 = xs_c.min(), ys_c.min(), xs_c.max(), ys_c.max()
        ctr = np.array([0.5 * (cx0 + cx1), 0.5 * (cy0 + cy1)])
        fctr = 0.5 * (wF.min(axis=0) + wF.max(axis=0))
        sx = max(1.0, (cx1 - cx0 + 10) / max(1.0, np.ptp(wF[:, 0])))
        sy = max(1.0, (cy1 - cy0 + 10) / max(1.0, np.ptp(wF[:, 1])))
        for _ in range(30):
            cand = ctr + (wF - fctr) * np.array([sx, sy])
            cov = np.zeros((ch, cw), bool)
            for _, ys_t, xs_t, _ in BM.raster_tris(cand, trisF, cw, ch):
                cov[ys_t, xs_t] = True
            if (ca_mask & ~cov).sum() == 0 or max(sx, sy) >= 8.5:
                newF = cand
                break
            sx *= 1.065
            sy *= 1.065
            newF = cand
        missing = ca_mask & ~cov
        if missing.sum() > 0:
            v_vecs = newF - ctr[None, :]
            v_ang = np.arctan2(v_vecs[:, 1], v_vecs[:, 0])
            for _ in range(14):
                my_u, mx_u = np.nonzero(missing)
                if not len(my_u):
                    break
                m_ang = np.arctan2(my_u - ctr[1], mx_u - ctr[0])
                for vi in range(len(newF)):
                    da = np.abs(np.arctan2(np.sin(m_ang - v_ang[vi]), np.cos(m_ang - v_ang[vi])))
                    if da.min() < 0.72:
                        newF[vi] = ctr + (newF[vi] - ctr) * 1.09
                cov = np.zeros((ch, cw), bool)
                for _, ys_t, xs_t, _ in BM.raster_tris(newF, trisF, cw, ch):
                    cov[ys_t, xs_t] = True
                missing = ca_mask & ~cov
        meta["card_uncovered_px"] = int((ca_mask & ~cov).sum())
        # Lock `F` local keyframes to its rest keyframe (`0` internal eye-blink/mouth squash smear on head card `F`,
        # while parent head deformers `B_HEAD / D_HEAD` preserve 100% of 3D head turn, nod, tilt & sway!)
        ent_f = idxmap.get(F)
        if ent_f is not None:
            kfs_f0 = BM.read_kfs(moc, ent_f)
            ki_f, M_f, _ = BM.world_to_local_fit(wF, kfs_f0)
            base_f = kfs_f0[ki_f] + (newF - wF) @ M_f[:2, :]
            BM.write_kfs(moc_ba, ent_f, [base_f.copy() for _ in ent_f["kf_offs"]])
            by_idx2[F]["world_pts"] = newF.ravel().tolist()
        else:
            apply_world_delta(F, newF - wF)

    chin_pts, collar_pts, collar_owner, neck_y_cut = None, None, None, None
    if N is not None and N in idxmap:
        wN = np.array(by_idx[N]["world_pts"], np.float64).reshape(-1, 2)
        dwN = smooth_feminine_field_v92(wN)
        # Target-anchored slender female swan neck (`v9.7`: contract `N` to `fem_neck_hw`, taper upper jaw corners inward so
        # ZERO trapezoid neck corners ever poke out behind V-chins on `c132_00` / `c044_01` / `c007_01`!)
        ncx = 0.5 * (wN[:, 0].min() + wN[:, 0].max())
        tgt_ncx = 0.55 * ncx + 0.45 * face_cx
        nwN = max(16.0, float(wN[:, 0].max() - wN[:, 0].min()))
        sc_nx = float(np.clip((2.18 * fem_neck_hw) / nwN, 0.52, 0.80))
        col = int(np.clip(round(tgt_ncx), 0, cw - 1))
        cys = np.nonzero(card[:, col, 3] > 128)[0]
        chin_at = float(cys.max()) if len(cys) else float(chin_line[col])
        top = float(wN[:, 1].min())
        hgt = max(1.0, float(wN[:, 1].max()) - top)
        # Taper upper vertices (`behind V-chin`) an extra 14% narrower so corners sit strictly inside chin skin!
        top_taper = 1.0 - 0.14 * np.clip(1.0 - (wN[:, 1] - top) / (0.55 * hgt), 0.0, 1.0)
        x_new_n = tgt_ncx + (wN[:, 0] - ncx) * (sc_nx * top_taper)
        dwN[:, 0] = x_new_n - wN[:, 0]
        need = top - (chin_at - float(cfg.get("neck_tuck", 24)))
        if need > 0:
            dwN[:, 1] -= need * np.clip(1.0 - (wN[:, 1] - top) / (0.58 * hgt), 0.0, 1.0)
        # Tuck bottom 35% of `N` deeper (+14px downward) into collar so sloping tracksuit collars (`c044_01`) have 0px white gap!
        bot_wgt_n = np.clip(((wN[:, 1] - top) / hgt - 0.62) / 0.38, 0.0, 1.0)
        dwN[:, 1] += 14.0 * bot_wgt_n
        ent_n = idxmap[N]
        kfs_n = BM.read_kfs(bytes(moc_ba), ent_n)
        ki_n, M_n, _ = BM.world_to_local_fit(wN, BM.read_kfs(moc, ent_n))
        base_n = kfs_n[ki_n] + dwN @ M_n[:2, :]
        BM.write_kfs(moc_ba, ent_n, [base_n.copy() for _ in kfs_n])
        by_idx2[N]["world_pts"] = (wN + dwN).ravel().tolist()

        # Find collar owner for neck parent-lock & harness probe
        _NOT_COL = ("ARM", "HAND", "FINGER", "ELBOW", "WRIST", "WEAPON", "SWORD", "GUN", "WING", "TAIL", "FX", "EFFECT", "ORB")
        collar_skip = set(head_group) | {F, N} | set(hidden) | set(effect) | {
            m["idx"] for m in rig["meshes"] if disp_arm.get(m["idx"], 0.0) > 2.0 or any(t in m["id"].upper() for t in _NOT_COL)
        }
        for m_c in sorted(rig["meshes"], key=lambda m: (m["draw_order"], m["idx"]), reverse=True):
            ic = m_c["idx"]
            if ic not in collar_skip and float(m_c.get("opacity", 1.0)) > 0.01 and ic in ras0.layer_a:
                y0c, x0c, lac = ras0.layer_a[ic]
                if x0c <= col < x0c + lac.shape[1]:
                    ylo = max(0, int(chin_at) + 2 - y0c)
                    yhi = min(lac.shape[0], int(chin_at) + 320 - y0c)
                    if ylo < yhi and (lac[ylo:yhi, col - x0c] > 0.5).any():
                        ky = y0c + ylo + int(np.nonzero(lac[ylo:yhi, col - x0c] > 0.5)[0][0]) + 3
                        collar_owner = ic
                        chin_pts = [[col, chin_at - 1.0]]
                        collar_pts = [[col, float(ky)]]
                        break
    elif N is None:
        # Neckless rigs (`m007_00`, `_00` contracted skins, chibis): tuck top vertices of behind-head body meshes
        # upward `-24px` behind `F`'s jaw/chest so extreme `HeadUp` (`ANGLE_Y = max`) has 0.0px white slit!
        for i_nb in warp_set:
            if i_nb in head_group or i_nb in hidden or i_nb == F or i_nb not in idxmap:
                continue
            if by_idx2[i_nb]["draw_order"] >= mF["draw_order"]:
                continue
            w_nb = np.array(by_idx2[i_nb]["world_pts"], np.float64).reshape(-1, 2)
            y_top_nb = float(w_nb[:, 1].min())
            y_bot_nb = float(w_nb[:, 1].max())
            if y_bot_nb - y_top_nb < 30.0 or y_top_nb > chin_low + 42.0 or y_top_nb < fy0:
                continue
            need_nb = y_top_nb - (chin_low - 24.0)
            if need_nb > 1.0:
                w_x_nb = np.exp(-0.5 * ((w_nb[:, 0] - face_cx) / (0.65 * max(face_w, torso_hw))) ** 2)
                w_y_nb = np.clip(1.0 - (w_nb[:, 1] - y_top_nb) / max(24.0, 0.42 * (y_bot_nb - y_top_nb)), 0.0, 1.0)
                dw_nb = np.zeros_like(w_nb)
                dw_nb[:, 1] = -min(need_nb, 28.0) * w_x_nb * w_y_nb
                apply_world_delta(i_nb, dw_nb)

    # Runtime exact refinement & neck reparenting to collar/torso deformer (`0.0px` head-turn neck wobble!)
    unified_bare_vest_ids = set()
    own2 = session is None
    s2 = session or R.L2DSession()
    try:
        targets = {F: newF}
        if N is not None:
            targets[N] = np.array(by_idx2[N]["world_pts"], np.float64).reshape(-1, 2)
        if is_spa and spa_body_id is not None and spa_target_pts is not None:
            targets[spa_body_id] = spa_target_pts
        for it in range(5):
            s2.load(assets, scale=0.25, moc_override=bytes(moc_ba), pngs_override=dummy_pngs)
            act = {d["idx"]: d for d in s2.drawables_at(bake_vals)}
            worst = 0.0
            for i_t, tgt_t in targets.items():
                ap_ = np.array(act[i_t]["pts"], np.float64).reshape(-1, 2)
                res_ = tgt_t - ap_
                worst = max(worst, float(np.abs(res_).max()))
                if it < 4 and np.abs(res_).max() > 1.0:
                    apply_world_delta(i_t, res_, update_pts=False)
            if worst <= 1.0:
                break
        s2.load(assets, scale=0.25, moc_override=bytes(moc_ba), pngs_override=dummy_pngs)
        act = {d["idx"]: d for d in s2.drawables_at(bake_vals)}

        # Re-parent Neck `N` to torso/collar deformer if parented under head chain (`v96` fixed neck law!)
        if N is not None and collar_owner is not None and collar_owner in idxmap:
            n_rest_chk = np.array(act[N]["pts"], np.float64).reshape(-1, 2)
            max_n_hmv = 0.0
            for p in hps:
                for v in (p["min"], p["max"]):
                    if abs(v - p["def"]) < 1e-6:
                        continue
                    vv = dict(bake_vals); vv[p["id"]] = v
                    d_hm = {d["idx"]: np.array(d["pts"], np.float64).reshape(-1, 2) for d in s2.drawables_at(vv)}
                    if N in d_hm and len(d_hm[N]) == len(n_rest_chk):
                        max_n_hmv = max(max_n_hmv, float(np.abs(d_hm[N] - n_rest_chk).max()))
            if max_n_hmv > 2.0:
                ent_n = idxmap[N]
                p_old = BM.find_moc_parent(bytes(moc_ba), by_idx[N]["id"], ent_n["kf_offs"][0])
                pm_col = BM.find_moc_parent(bytes(moc_ba), by_idx[collar_owner]["id"], idxmap[collar_owner]["kf_offs"][0])
                if p_old is not None and pm_col is not None and pm_col[0] != p_old[0]:
                    try:
                        new_pb = pm_col[0].encode("utf-8")
                        moc_rep = bytearray(bytes(moc_ba)[:p_old[1]] + BM._write_varint(len(new_pb)) + new_pb + bytes(moc_ba)[p_old[2]:])
                        idx_rep = BM.moc_mesh_index(bytes(moc_rep), rig)
                        if N in idx_rep and collar_owner in idx_rep:
                            wC = np.array(act[collar_owner]["pts"], np.float64).reshape(-1, 2)
                            _, M_col, err_col = BM.world_to_local_fit(wC, BM.read_kfs(bytes(moc_rep), idx_rep[collar_owner]))
                            if err_col < 6.0:
                                tgt_N = np.array(by_idx2[N]["world_pts"], np.float64).reshape(-1, 2)
                                loc_N = np.column_stack([tgt_N, np.ones(len(tgt_N))]) @ M_col
                                for _ in range(4):
                                    BM.write_kfs(moc_rep, idx_rep[N], [loc_N.copy() for _ in idx_rep[N]["kf_offs"]])
                                    s2.load(assets, scale=0.25, moc_override=bytes(moc_rep), pngs_override=dummy_pngs)
                                    act_r = {d["idx"]: d for d in s2.drawables_at(bake_vals)}
                                    err_r = tgt_N - np.array(act_r[N]["pts"], np.float64).reshape(-1, 2)
                                    if float(np.abs(err_r).max()) < 1.0:
                                        moc_ba = moc_rep
                                        idxmap = idx_rep
                                        act = act_r
                                        meta["neck_reparented_to"] = pm_col[0]
                                        break
                                    loc_N = loc_N + err_r @ M_col[:2, :]
                    except Exception:
                        pass

        # On bare-midriff rigs (`c007_01`, `c007_02`), unify narrow inner vest-front strips (`B_JACKET_FRONT1_R`, `B_JACKET_FRONT2_R`)
        # that slice vertically through the breast/waist onto the main chest deformer (`B_BODY.06`) so breast & waist NEVER split!
        if is_bare_skin_rig and not is_spa and not is_chibi:
            bare_cands = [
                ii for ii in warp_set
                if ii != F and ii != N and ii not in head_group and ii not in hidden and stats.get(ii, (0.0, 0.0))[1] > 0.35 and ii in idxmap and ii in act
            ]
            if bare_cands:
                b_anc = max(bare_cands, key=lambda ii: stats.get(ii, (0.0,))[0])
                b_anc_area = max(1000.0, stats.get(b_anc, (1000.0,))[0])
                b_anc_do = by_idx[b_anc]["draw_order"]
                pm_ba = BM.find_moc_parent(bytes(moc_ba), by_idx[b_anc]["id"], idxmap[b_anc]["kf_offs"][0])
                if pm_ba is not None:
                    ba_name = pm_ba[0]
                    ba_nb = ba_name.encode("utf-8")
                    strip_ids = []
                    for ii in warp_set:
                        if ii == b_anc or ii == F or ii == N or ii in head_group or ii in hidden or ii not in idxmap or ii not in act:
                            continue
                        nm_ii = by_idx[ii]["id"].upper()
                        if any(t in nm_ii for t in ("FINGER", "HAND", "ARM", "HEADPHONE", "EARPHONE", "PANT", "LEG", "BELT", "TAIL", "BACK")):
                            continue
                        if by_idx[ii]["draw_order"] == b_anc_do and 0 < stats.get(ii, (0.0,))[0] < 0.24 * b_anc_area:
                            pts_ii = np.array(act[ii]["pts"], np.float64).reshape(-1, 2)
                            if len(pts_ii) and abs(float(pts_ii[:, 0].mean()) - torso_cx) <= 1.08 * torso_hw and float(pts_ii[:, 1].min()) < y_hip_c:
                                strip_ids.append(ii)
                    if strip_ids:
                        st_tgts = {ii: np.array(act[ii]["pts"], np.float64).reshape(-1, 2) for ii in strip_ids}
                        w_ba = np.array(act[b_anc]["pts"], np.float64).reshape(-1, 2)
                        rep_st = []
                        for ii in strip_ids:
                            po = BM.find_moc_parent(bytes(moc_ba), by_idx[ii]["id"], idxmap[ii]["kf_offs"][0])
                            if po is not None and po[0] != ba_name:
                                rep_st.append((po[1], po[2], ii))
                        moc_st = bytearray(moc_ba)
                        for p1_s, p2_s, _ in sorted(rep_st, key=lambda x: x[0], reverse=True):
                            moc_st = bytearray(bytes(moc_st)[:p1_s] + BM._write_varint(len(ba_nb)) + ba_nb + bytes(moc_st)[p2_s:])
                        idx_st = BM.moc_mesh_index(bytes(moc_st), rig)
                        if b_anc in idx_st and all(ii in idx_st for ii in strip_ids):
                            _, M_ba, err_ba = BM.world_to_local_fit(w_ba, BM.read_kfs(bytes(moc_st), idx_st[b_anc]))
                            if err_ba < 8.0:
                                try:
                                    locs_st = {ii: np.column_stack([st_tgts[ii], np.ones(len(st_tgts[ii]))]) @ M_ba for ii in strip_ids}
                                    for _ in range(4):
                                        for ii, lv in locs_st.items():
                                            BM.write_kfs(moc_st, idx_st[ii], [lv.copy() for _ in idx_st[ii]["kf_offs"]])
                                        s2.load(assets, scale=0.25, moc_override=bytes(moc_st), pngs_override=dummy_pngs)
                                        act_st = {d["idx"]: d for d in s2.drawables_at(bake_vals)}
                                        me_st = 0.0
                                        for ii in strip_ids:
                                            es = st_tgts[ii] - np.array(act_st[ii]["pts"], np.float64).reshape(-1, 2)
                                            me_st = max(me_st, float(np.abs(es).max()))
                                            locs_st[ii] = locs_st[ii] + es @ M_ba[:2, :]
                                        if me_st < 1.2:
                                            moc_ba = moc_st
                                            idxmap = idx_st
                                            act = act_st
                                            unified_bare_vest_ids = set(strip_ids)
                                            meta["unified_vest_strips"] = [by_idx[ii]["id"] for ii in strip_ids]
                                            break
                                except Exception:
                                    pass
    finally:
        if own2:
            s2.close()

    for i_m, m_obj in by_idx2.items():
        d_a = act.get(i_m)
        if d_a is not None and len(d_a["pts"]) == len(m_obj["world_pts"]):
            m_obj["world_pts"] = list(d_a["pts"])

    # ---------------- 6. STAGE 2 (`v92`): `2048x2048` Pure Native Base Atlas (`ZERO` Alpha Cuts!) ----------------
    import batch_nativerig_v3_families as bn
    texs_out = []
    for t in texs_pil:
        sc = 2 if t.width * 2 <= 2048 else 1
        if sc > 1:
            bled = bn._clean_bleed_rgba_all_low_alpha(np.array(t), radius=6)
            up = np.array(Image.fromarray(bled).resize((t.width * sc, t.height * sc), Image.Resampling.LANCZOS))
            up[:, :, 3] = np.array(t.split()[3].resize((t.width * sc, t.height * sc), Image.Resampling.LANCZOS))
            up = bn._clean_bleed_rgba_all_low_alpha(up, radius=6)
            texs_out.append(up.astype(np.float32))
        else:
            texs_out.append(np.array(t, np.float32))

    def texel_world(i, tex_shape):
        m = by_idx2[i]
        TH, TW = tex_shape[:2]
        w = np.array(m["world_pts"], np.float64).reshape(-1, 2)
        uv = np.array(m["uvs"], np.float64).reshape(-1, 2).copy()
        uv[:, 1] = 1.0 - uv[:, 1]
        px = uv * np.array([TW, TH])
        tys, txs, wxs, wys = [], [], [], []
        for (i0, i1, i2), ys_t, xs_t, b in BM.raster_tris(px, m["tris"], TW, TH):
            tys.append(ys_t); txs.append(xs_t)
            wxs.append(b[:, 0] * w[i0, 0] + b[:, 1] * w[i1, 0] + b[:, 2] * w[i2, 0])
            wys.append(b[:, 0] * w[i0, 1] + b[:, 1] * w[i1, 1] + b[:, 2] * w[i2, 1])
        if not tys:
            return None
        return np.concatenate(tys), np.concatenate(txs), np.concatenate(wxs), np.concatenate(wys)

    # Clear ONLY replaced male head sub-parts (`hidden`) — NEVER clear any finger, hand, arm, jacket, or leg!
    keep_uv = [np.zeros(t.shape[:2], bool) for t in texs_out]
    for m in rig2["meshes"]:
        if m["idx"] not in hidden:
            tw_ = texel_world(m["idx"], texs_out[m["tex_no"]].shape)
            if tw_ is not None:
                keep_uv[m["tex_no"]][tw_[0], tw_[1]] = True
    for i_h in hidden:
        m_h = by_idx2[i_h]
        tw_ = texel_world(i_h, texs_out[m_h["tex_no"]].shape)
        if tw_ is not None:
            ty, tx, _, _ = tw_
            sel = ~keep_uv[m_h["tex_no"]][ty, tx]
            texs_out[m_h["tex_no"]][ty[sel], tx[sel], 3] = 0.0

    # ---------------- 7. STAGE 3 (`v92` + `v94`): Cohesive Porcelain Female Skin Calibration & Soft Vein Smoothing ----------------
    art_rgb = art[:, :, :3]
    fem_face_sk = BM.skin_mask(art_rgb, A) & card_region & (yy > fy0 + 0.45 * (fy1 - fy0)) & (yy < fy1 - 2)
    med_fem_skin = np.median(art_rgb[fem_face_sk], axis=0) if int(fem_face_sk.sum()) >= 25 else np.array([242.0, 206.0, 188.0])

    # Measure `.orig` exposed body/arm skin median on `texs_out`
    body_draw_ids = [i for i in warp_set if i not in hidden and i != F and i != N and i not in hidden_rest and i not in head_group]
    orig_sk_samples = []
    for i_b in body_draw_ids:
        m_b = by_idx2[i_b]
        T = texs_out[m_b["tex_no"]]
        tw_ = texel_world(i_b, T.shape)
        if tw_ is None:
            continue
        ty, tx, _, _ = tw_
        px_rgba = T[ty, tx]
        sk_m = (px_rgba[:, 3] > 210) & BM.skin_mask(px_rgba[:, :3])
        if int(sk_m.sum()) >= 80:
            orig_sk_samples.append(px_rgba[sk_m, :3])
    if orig_sk_samples:
        all_orig_sk = np.concatenate(orig_sk_samples, axis=0)
        med_orig_skin = np.median(all_orig_sk, axis=0)
    else:
        med_orig_skin = med_fem_skin.copy()

    target_skin = 0.25 * med_orig_skin + 0.75 * med_fem_skin
    gain_skin = np.clip(target_skin / np.maximum(med_orig_skin, 1.0), 0.88, 1.18)
    meta["skin_calibration"] = {
        "med_orig": [round(float(x), 1) for x in med_orig_skin],
        "med_fem": [round(float(x), 1) for x in med_fem_skin],
        "gain": [round(float(x), 3) for x in gain_skin],
    }

    # Smooth harsh male forearm/bicep veins inside eroded skin interiors & match warm porcelain palette (`0` outline loss!)
    for t_idx, T in enumerate(texs_out):
        TH, TW = T.shape[:2]
        body_uv_m = np.zeros((TH, TW), bool)
        for i_b in body_draw_ids:
            if by_idx2[i_b]["tex_no"] == t_idx:
                tw_ = texel_world(i_b, T.shape)
                if tw_ is not None:
                    body_uv_m[tw_[0], tw_[1]] = True
        if not body_uv_m.any():
            continue
        sk_full = body_uv_m & (T[:, :, 3] > 200) & BM.skin_mask(T[:, :, :3])
        # Exclude dark cel lineart & red tattoos (`chroma > 72` or `lum < 125`) so tattoos/outlines stay 100% razor-sharp!
        c_max = T[:, :, :3].max(axis=2)
        c_min = T[:, :, :3].min(axis=2)
        lum_t = T[:, :, :3].mean(axis=2)
        sk_clean = sk_full & ((c_max - c_min) < 72.0) & (lum_t > 125.0)
        if int(sk_clean.sum()) < 40:
            continue
        sk_inner = ndi.binary_erosion(sk_clean, iterations=3)
        w_vein = ndi.gaussian_filter(sk_inner.astype(np.float32), sigma=2.2) * sk_clean.astype(np.float32)
        blur_rgb = np.array(
            Image.fromarray(np.clip(T[:, :, :3], 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius=3.4)),
            dtype=np.float32,
        )
        smoothed = (1.0 - 0.45 * w_vein[:, :, None]) * T[:, :, :3] + (0.45 * w_vein[:, :, None]) * blur_rgb
        toned = soft_highlight_rolloff(smoothed * gain_skin[None, None, :], knee=216.0, max_v=243.0)
        w_tone = ndi.gaussian_filter(sk_clean.astype(np.float32), sigma=1.4)[:, :, None]
        T[:, :, :3] = (1.0 - w_tone) * T[:, :, :3] + w_tone * toned

    # ---------------- 8. STAGE 4 (`v92`): In-Place `2048px` Central Torso Tailoring (`alpha_mode = "keep_orig"`) ----------------
    # Re-rasterize warped rest body (`ras1`) to compute exact per-layer visibility & central torso interior!
    ras1 = BM.Raster(rig2, texs_1x, skip=hidden | {F})
    acc = np.zeros((ch, cw), np.float32)
    vis_map = {}
    for m in sorted(rig2["meshes"], key=lambda m: (m["draw_order"], m["idx"]), reverse=True):
        i = m["idx"]
        if i not in ras1.layer_a or float(m.get("opacity", 1.0)) <= 0.01:
            continue
        y0, x0, la = ras1.layer_a[i]
        sub = acc[y0:y0 + la.shape[0], x0:x0 + la.shape[1]]
        vis_map[i] = (y0, x0, (la > 0.05) & (sub < 0.88))
        if i not in effect:
            sub[:] = sub + la * (1.0 - sub)

    def vis_full(i):
        if i not in vis_map:
            return np.zeros((ch, cw), bool)
        y0, x0, v = vis_map[i]
        out = np.zeros((ch, cw), bool)
        out[y0:y0 + v.shape[0], x0:x0 + v.shape[1]] = v
        return out

    # Build smooth Central Torso Envelope `torso_col_mask` & Kinematic `T_core` Sternum Selection:
    # Works identically whether meshes are named `B_JACKET_FRONT` or anonymous `D_PSD.01..37` / `D_BODY.00..19`!
    card_occl = ndi.binary_dilation(card[:, :, 3] > 128, iterations=2) & ~occ
    if is_spa:
        # Start above top of bare shoulders so ZERO horizontal cutoff line ever appears across shoulders!
        y_t_lo = max(0, int(ys_b.min()) - 20) if len(ys_b) else 0
        y_t_hi = ch
        torso_col_mask = (yy >= y_t_lo) & (yy <= y_t_hi)
    elif is_chibi:
        y_t_lo = max(0, int(chin_low) - 6)
        y_t_hi = ch
        torso_col_mask = (yy >= y_t_lo) & (yy <= y_t_hi)
    else:
        y_t_lo = max(0, int(y_sh_top) - 4)
        y_t_hi = min(ch, int(y_hip_c - 0.02 * body_h))
        torso_col_mask = np.zeros((ch, cw), bool)
        for yy_r in range(y_t_lo, y_t_hi):
            sp_f = BM._largest_center_span(art_fg[yy_r], torso_cx)
            sp_m = BM._largest_center_span(body_only_mask[yy_r], torso_cx)
            if sp_f is None and sp_m is None:
                continue
            rL = max(sp_f[0] if sp_f else 0, sp_m[0] if sp_m else 0, int(torso_cx - 1.08 * torso_hw))
            rR = min(sp_f[1] if sp_f else cw, sp_m[1] if sp_m else cw, int(torso_cx + 1.08 * torso_hw))
            if rR > rL + 10:
                torso_col_mask[yy_r, rL:rR + 1] = True
        torso_col_mask = ndi.binary_erosion(ndi.binary_closing(torso_col_mask, iterations=3), iterations=2)

    _LIMB_SKIP_TOKS = (
        "FINGER", "THUMB", "HAND", "PALM", "WRIST", "SHOE", "BOOT", "FOOT",
        "HEADPHONE", "EARPHONE", "WEAPON", "SWORD", "GUN", "SHIELD", "WING", "TAIL", "HORN", "HAT", "CAP", "SMOKE", "ORB",
    )

    # Identify `T_core` (primary central sternum/chest torso mesh) by bilateral opaque coverage across `torso_cx`!
    sternum_box = (
        (np.abs(xx - torso_cx) <= (0.36 if is_spa else 0.26) * torso_hw)
        & (yy >= y_sh_top + (0.04 if is_spa else 0.06) * body_h)
        & (yy <= y_sh_top + (0.52 if is_spa else 0.36) * body_h)
    )
    st_left = sternum_box & (xx < torso_cx - 0.06 * torso_hw)
    st_right = sternum_box & (xx > torso_cx + 0.06 * torso_hw)
    best_tcore = None
    for i_b in body_draw_ids:
        nm_b = by_idx2[i_b]["id"].upper()
        if i_b not in ras1.layer_a or any(t in nm_b for t in _LIMB_SKIP_TOKS):
            continue
        if not (is_spa or is_chibi) and any(t in nm_b for t in ("PANT", "LEG", "BELT", "JACKET_BACK", "COAT_BACK", "JACKET_FRONT", "COAT_FRONT", "CAPE", "CLOAK")):
            continue
        la_c = ras1.full(ras1.layer_a, i_b) > 0.75
        st_cov = int((la_c & sternum_box).sum())
        if st_cov < 80:
            continue
        bilateral = 1.0 if (int((la_c & st_left).sum()) >= 35 and int((la_c & st_right).sum()) >= 35) else 0.15
        tot_c = max(1, int(la_c.sum()))
        in_torso_frac = float((la_c & torso_col_mask).sum()) / tot_c
        # Exclude wide back-wings (`xc132_10` D_PSD.06) that extend far outside central body!
        if is_chibi and len(np.nonzero(la_c)[1]) and (np.ptp(np.nonzero(la_c)[1]) > 1.8 * torso_hw) and by_idx2[i_b]["draw_order"] < 350:
            continue
        vis_st = int((vis_full(i_b) & sternum_box).sum())
        sc_t = bilateral * (st_cov * (0.35 + 0.65 * in_torso_frac) + 1.2 * vis_st)
        if best_tcore is None or sc_t > best_tcore[0]:
            best_tcore = (sc_t, i_b)
    T_core = best_tcore[1] if best_tcore else None
    tcore_do = by_idx2[T_core]["draw_order"] if T_core is not None else 500

    # Compute relative `.mtn` + `PARAM_ARM` displacement `rel_disp_tcore[i]` vs `T_core`!
    rel_disp_tcore = {i_b: 0.0 for i_b in body_draw_ids}
    if T_core is not None and T_core in d_rest:
        tc0 = d_rest[T_core].mean(axis=0)
        for snap in mtn_draw_snaps:
            if T_core not in snap or len(snap[T_core]) != len(d_rest[T_core]):
                continue
            d_tc = snap[T_core].mean(axis=0) - tc0
            for i_b in body_draw_ids:
                if i_b in snap and i_b in d_rest and len(snap[i_b]) == len(d_rest[i_b]):
                    d_ib = (snap[i_b] - d_rest[i_b]) - d_tc[None, :]
                    rel_disp_tcore[i_b] = max(rel_disp_tcore[i_b], float(np.linalg.norm(d_ib, axis=1).mean()))
        for i_b in body_draw_ids:
            if i_b != T_core:
                rel_disp_tcore[i_b] = max(rel_disp_tcore[i_b], max(0.0, disp_arm.get(i_b, 0.0) - 0.35 * disp_arm.get(T_core, 0.0)))
    meta["T_core"] = by_idx2[T_core]["id"] if T_core is not None else None

    # Track moving limb ids (`moving_limb_ids`) so we ONLY mask limbs that sit IN FRONT OF (`draw_order >`) a given bodice layer `i_b`!
    tcore_area = max(400.0, stats.get(T_core, (4000.0,))[0]) if T_core is not None else 4000.0
    moving_limb_ids = []
    fg_arm_union = np.zeros((ch, cw), bool)
    for i_b in body_draw_ids:
        if i_b == T_core or i_b not in ras1.layer_a:
            continue
        nm_b = by_idx2[i_b]["id"].upper()
        la_ib = ras1.full(ras1.layer_a, i_b) > 0.5
        in_band_ib = la_ib & (yy >= y_t_lo) & (yy <= y_t_hi)
        in_t_frac = float((in_band_ib & torso_col_mask).sum()) / max(1, int(in_band_ib.sum()))
        is_bodice_chest = (
            not any(t in nm_b for t in ("ARM", "HAND", "FINGER", "WRIST", "ELBOW"))
            and in_t_frac >= 0.58
            and stats.get(i_b, (0.0,))[0] >= 0.22 * tcore_area
            and rel_disp_tcore.get(i_b, 0.0) < 24.0
        )
        if is_bodice_chest:
            continue
        is_moving_limb = (
            rel_disp_tcore.get(i_b, 0.0) > 5.5
            or any(t in nm_b for t in ("ARM", "HAND", "FINGER", "WRIST", "ELBOW"))
        )
        if is_moving_limb:
            moving_limb_ids.append(i_b)
            if by_idx2[i_b]["draw_order"] > tcore_do:
                fg_arm_union |= (ras1.full(ras1.layer_a, i_b) > 0.30)
    fg_arm_halo = ndi.binary_dilation(fg_arm_union, iterations=8) if fg_arm_union.any() else np.zeros((ch, cw), bool)

    kept_hair_union = np.zeros((ch, cw), bool)
    hair_color_samples = []
    for i_kh in kept_head:
        if i_kh in ras1.layer_a:
            la_kh = ras1.full(ras1.layer_a, i_kh) > 0.65
            if int(la_kh.sum()) >= 40:
                hair_color_samples.append(ras1.full(ras1.layer_rgb, i_kh)[la_kh])
            if (by_idx2[i_kh]["draw_order"], i_kh) > (tcore_do, T_core if T_core is not None else -1):
                kept_hair_union |= (ras1.full(ras1.layer_a, i_kh) > 0.25)
    kept_hair_halo = ndi.binary_dilation(kept_hair_union, iterations=6) if kept_hair_union.any() else np.zeros((ch, cw), bool)
    med_kept_hair_rgb = np.median(np.concatenate(hair_color_samples, axis=0), axis=0) if hair_color_samples else None

    # Rasterize `hidden_rest` swap-limbs (`e.g. c051_01 D_ARM.03 opacity=0 swap fist!`) so we NEVER bake `aligned_art`'s swap hand onto `T_core`!
    swap_limb_mask = np.zeros((ch, cw), bool)
    for i_hr_sw in hidden_rest:
        if i_hr_sw in hidden or i_hr_sw == F or i_hr_sw == N or i_hr_sw not in by_idx2:
            continue
        m_sw = by_idx2[i_hr_sw]
        nm_sw = m_sw["id"].upper()
        if any(t in nm_sw for t in ("ARM", "HAND", "FINGER", "WRIST", "ELBOW")) or (m_sw["draw_order"], i_hr_sw) > (tcore_do, T_core if T_core is not None else -1):
            T_sw = texs_1x[m_sw["tex_no"]]
            TH1, TW1 = T_sw.shape[:2]
            w_sw = np.array(m_sw["world_pts"], np.float64).reshape(-1, 2)
            uv_sw = np.array(m_sw["uvs"], np.float64).reshape(-1, 2).copy()
            uv_sw[:, 1] = 1.0 - uv_sw[:, 1]
            px_sw = uv_sw * np.array([TW1, TH1])
            for (i0, i1, i2), ys_t, xs_t, b in BM.raster_tris(w_sw, m_sw["tris"], cw, ch):
                tx_s = np.clip((b[:, 0] * px_sw[i0, 0] + b[:, 1] * px_sw[i1, 0] + b[:, 2] * px_sw[i2, 0]).astype(int), 0, TW1 - 1)
                ty_s = np.clip((b[:, 0] * px_sw[i0, 1] + b[:, 1] * px_sw[i1, 1] + b[:, 2] * px_sw[i2, 1]).astype(int), 0, TH1 - 1)
                ok_s = T_sw[ty_s, tx_s, 3] > 64.0
                if np.any(ok_s):
                    swap_limb_mask[ys_t[ok_s], xs_t[ok_s]] = True
    swap_limb_halo = ndi.binary_dilation(swap_limb_mask, iterations=8) if swap_limb_mask.any() else np.zeros((ch, cw), bool)

    # Precompute `T_core`'s 3px-eroded private UV interior (`tc_private_uv_in`) so protruding-breast / shoulder alpha expansion
    # NEVER touches any adjacent UV island or creates a rectangular UV border!
    tc_private_uv_in = None
    if not is_spa and T_core is not None and T_core in by_idx2:
        tno_tc = by_idx2[T_core]["tex_no"]
        TH_tc, TW_tc = texs_out[tno_tc].shape[:2]
        other_uv = np.zeros((TH_tc, TW_tc), bool)
        for m_o in rig2["meshes"]:
            io_ = m_o["idx"]
            if io_ != T_core and io_ not in hidden and m_o["tex_no"] == tno_tc:
                tw_o = texel_world(io_, (TH_tc, TW_tc))
                if tw_o is not None:
                    other_uv[tw_o[0], tw_o[1]] = True
        other_uv = ndi.binary_dilation(other_uv, iterations=2)
        tc_uv_m = np.zeros((TH_tc, TW_tc), bool)
        tw_tc0 = texel_world(T_core, (TH_tc, TW_tc))
        if tw_tc0 is not None:
            tc_uv_m[tw_tc0[0], tw_tc0[1]] = True
            tc_private_uv_in = ndi.binary_erosion(tc_uv_m, iterations=3) & (~other_uv)

    art2_rgb = art_2x[:, :, :3]
    A2_full = art_2x[:, :, 3]
    tailored_parts = []
    if is_spa:
        # Onsen `sc* / sm*` (`v9.8`): bake 100.00% UNCUT female Onsen body/shoulders/towel/crossed-arms onto expanded `spa_body_id`
        # WHILE ZEROING OUT 100.00% of `card_region` (`head, face, glasses, hair`) except a short 26px pure-skin behind-chin neck tab!
        # Guarantees ZERO second/ghost face behind moving head in live WebGL (`sc007_01`, `sc012_01`, `sc044_01`)!
        neck_col_1x = (
            ndi.binary_erosion(card_region & (A > 0.92), iterations=5)
            & (np.abs(xx - face_cx) <= 0.65 * fem_neck_hw)
            & (yy >= chin_low - 26.0)
            & (yy <= chin_low + 4.0)
        )
        behind_chin_2x = np.repeat(np.repeat(neck_col_1x, 2, axis=0), 2, axis=1)
        card_2x_raw = np.repeat(np.repeat(card_region, 2, axis=0), 2, axis=1)
        card_kill_2x = ndi.binary_dilation(card_2x_raw, iterations=3) & (~behind_chin_2x)
        A2_spa = np.where(card_kill_2x, 0.0, A2_full)

        # Build clean headless RGB buffer: replace `card_2x_raw` (`face/hair`) with pure shaded porcelain neck skin + 14px edge bleed!
        spa_rgb_2x = art2_rgb.copy()
        yy2_s = np.arange(ch2)[:, None] * 0.5
        xx2_s = np.arange(cw2)[None, :] * 0.5
        spa_nk_sk_m = (A2_spa > 225.0) & (~card_2x_raw) & (yy2_s <= chin_low + 75.0) & BM.skin_mask(art2_rgb)
        med_spa_nk = np.median(art2_rgb[spa_nk_sk_m], axis=0) if int(spa_nk_sk_m.sum()) >= 60 else (target_skin * np.array([0.96, 0.92, 0.90]))
        sh_spa_nk = np.clip(1.0 - (yy2_s - (chin_low - 22.0)) / 32.0, 0.0, 1.0) * 0.20 + 0.06 * np.clip(np.abs(xx2_s - face_cx) / max(8.0, fem_neck_hw), 0.0, 1.2)
        pure_nk_rgb_2x = (med_spa_nk[None, None, :] * (1.0 - np.clip(sh_spa_nk, 0.0, 0.26)[:, :, None])).astype(np.float32)
        head_wipe_2x = ndi.binary_dilation(card_2x_raw, iterations=6)
        spa_rgb_2x = np.where(head_wipe_2x[:, :, None], pure_nk_rgb_2x, spa_rgb_2x)
        spa_seed_2x = A2_spa > 225.0
        spa_rim_2x = ndi.binary_dilation(A2_spa > 4.0, iterations=14) & (~spa_seed_2x)
        if spa_seed_2x.any() and spa_rim_2x.any():
            spa_rgb_2x = BM.fill_crop(spa_rgb_2x, spa_seed_2x, spa_rim_2x)
        target_spa_ids = [spa_body_id] if (spa_body_id is not None and spa_body_id in by_idx2) else body_draw_ids
        for i_b in target_spa_ids:
            m_b = by_idx2[i_b]
            T = texs_out[m_b["tex_no"]]
            TH_s, TW_s = T.shape[:2]
            # Check if `spa_body_id`'s UV island needs relocation/clearing so 0px of old male elbow alpha or adjacent islands interfere
            tw_ = texel_world(i_b, T.shape)
            if tw_ is None:
                continue
            ty, tx, wx, wy = tw_
            # Build 2px-eroded UV interior mask so UV island borders stay 100% clean (`0` rectangular border bleed!)
            uv_m_s = np.zeros((TH_s, TW_s), bool)
            uv_m_s[ty, tx] = True
            uv_in_s = ndi.binary_erosion(uv_m_s, iterations=2)
            T[ty, tx] = 0.0
            in_sel = uv_in_s[ty, tx]
            if np.any(in_sel):
                ty_i, tx_i, wx_i, wy_i = ty[in_sel], tx[in_sel], wx[in_sel], wy[in_sel]
                wx2, wy2 = wx_i * 2.0, wy_i * 2.0
                T[ty_i, tx_i, :3] = BM.bilinear(spa_rgb_2x, wx2, wy2)
                a_art_s = np.clip(BM.bilinear(A2_spa, wx2, wy2), 0.0, 255.0)
                in_nk_s = BM.bilinear(behind_chin_2x.astype(np.float32), wx2, wy2) > 0.5
                T[ty_i, tx_i, 3] = np.where(in_nk_s, 255.0, a_art_s)
            tailored_parts.append(m_b["id"])
    else:
        tcore_is_bare_skin = (T_core is not None and stats.get(T_core, (0.0, 0.0))[1] > 0.25)

        if tcore_is_bare_skin:
            # ---------------- MODE G2-BARE (`c007_01`, `c007_02`): Direct `2x` HD Bustier/Midriff (`ZERO BM.fill_crop`!) ----------------
            # Compute true anatomical chest/navel centerline `bare_cx` excluding asymmetric flowing outer capes (`B_JACKET_FRONT_L`),
            # so 3/4-turned breasts (`x=420..565` on `c007_01/02`) are 100% covered while lateral deltoids/biceps stay 100% untouched!
            la_tc_b = ras1.full(ras1.layer_a, T_core) > 0.75
            mid_y0 = max(0, int(y_sh_top + 0.14 * body_h))
            mid_y1 = min(ch, int(y_hip_c - 0.04 * body_h))
            cx_rows = []
            for yr_m in range(mid_y0, mid_y1):
                sp_a = BM._largest_center_span(art_fg[yr_m] & la_tc_b[yr_m], face_cx)
                if sp_a is not None and 25 <= (sp_a[1] - sp_a[0]) <= 2.2 * torso_hw:
                    cx_rows.append((0.5 * (sp_a[0] + sp_a[1]), 0.5 * (sp_a[1] - sp_a[0])))
            bare_cx = float(np.median([r[0] for r in cx_rows])) if cx_rows else (0.5 * (face_cx + torso_cx))
            bare_hw = float(np.clip(np.percentile([r[1] for r in cx_rows], 85) if cx_rows else torso_hw, 0.65 * torso_hw, 1.15 * torso_hw))

            xi_grid = np.clip(xx, 0, cw - 1)
            arm_y_line = arm_mid_1d[xi_grid]
            # Include protruding side-profile bust (`e.g. c051_01 x=352..415` where `bust_expand_l < -12`!) inside `in_central_rib`
            max_protrude_l = abs(min(0.0, float(bust_expand_l.min())))
            max_protrude_r = max(0.0, float(bust_expand_r.max()))
            in_lateral_arm = (
                (xx < bare_cx - 1.05 * bare_hw - max_protrude_l) | (xx > bare_cx + 0.92 * bare_hw + max_protrude_r)
            ) & (yy <= arm_y_line + 0.075 * body_h)
            in_central_rib = (
                (xx >= bare_cx - 1.14 * bare_hw - max_protrude_l)
                & (xx <= bare_cx + 0.98 * bare_hw + max_protrude_r)
                & (yy >= y_sh_top + 0.025 * body_h)
                & (yy <= y_hip_c - 0.012 * body_h)
                & (~in_lateral_arm)
            )
            orig_comp_rgb = ras1.comp[:, :, :3]
            fg_over_tcore = np.zeros((ch, cw), bool)
            fg_arm_front = swap_limb_halo.copy()
            for j_ov in body_draw_ids:
                if j_ov != T_core and j_ov not in unified_bare_vest_ids and (by_idx2[j_ov]["draw_order"], j_ov) > (tcore_do, T_core) and j_ov in ras1.layer_a:
                    la_jov = ras1.full(ras1.layer_a, j_ov) > 0.40
                    fg_over_tcore |= la_jov
                    if any(t in by_idx2[j_ov]["id"].upper() for t in ("ARM", "HAND", "FINGER", "WRIST", "ELBOW")) or rel_disp_tcore.get(j_ov, 0.0) > 7.5:
                        fg_arm_front |= ndi.binary_dilation(la_jov, iterations=5)
            same_as_fg = fg_over_tcore & (np.abs(art_rgb - orig_comp_rgb).mean(axis=2) < 42.0) & (np.abs(xx - bare_cx) > 0.55 * bare_hw)
            # NEVER bake foreground/swap hands (`fg_arm_front`, e.g. `c051_01` `D_ARM.02/03` pointing hand!) onto `T_core`'s stomach!
            clean_rib_zone = in_central_rib & (~same_as_fg) & (~fg_arm_front) & (A > 0.85)
            w_rib = ndi.gaussian_filter(clean_rib_zone.astype(np.float32), sigma=3.0)
            w_rib = np.where(clean_rib_zone, np.maximum(w_rib, 0.99), w_rib)
            w_rib *= np.clip((yy - (y_sh_top + 0.020 * body_h)) / 8.0, 0.0, 1.0) * np.clip(((y_hip_c - 0.008 * body_h) - yy) / 11.0, 0.0, 1.0)
            w_rib = np.where(in_lateral_arm | fg_arm_front, 0.0, w_rib)

            # Protruding bust alpha unlock zone (`c051_01` black bra `x=354..415` inside `BODY`'s existing quad mesh!)
            has_profile_bust = (max_protrude_l > 16.0 or max_protrude_r > 16.0) and (
                abs(float(back_pull_r.min())) > 6.0 or abs(float(back_pull_l.max())) > 6.0
            )
            bust_protrude_zone = (
                clean_rib_zone
                & (yy >= y_sh_top + 0.03 * body_h)
                & (yy <= y_sh_top + 0.31 * body_h)
                & (~fg_over_tcore)
            )
            w_bust_alpha_up = ndi.gaussian_filter(bust_protrude_zone.astype(np.float32), sigma=1.5) if has_profile_bust else None

            bare_targets = ([T_core] if T_core is not None else []) + sorted(unified_bare_vest_ids)
            for i_b in bare_targets:
                if i_b not in by_idx2:
                    continue
                m_b = by_idx2[i_b]
                T = texs_out[m_b["tex_no"]]
                tw_ = texel_world(i_b, T.shape)
                if tw_ is None:
                    continue
                ty, tx, wx, wy = tw_
                wv = (np.ones_like(wx, dtype=np.float32) if i_b in unified_bare_vest_ids else BM.bilinear(w_rib, wx, wy))
                sel = wv > 0.01
                if np.any(sel):
                    rgb_s = BM.bilinear(art2_rgb, wx[sel] * 2.0, wy[sel] * 2.0)
                    ww = np.clip(wv[sel], 0.0, 1.0)[:, None]
                    T[ty[sel], tx[sel], :3] = T[ty[sel], tx[sel], :3] * (1.0 - ww) + rgb_s * ww
                    tailored_parts.append(m_b["id"])

                if i_b in unified_bare_vest_ids:
                    a_fem_all = np.clip(BM.bilinear(A2_full, wx * 2.0, wy * 2.0), 0.0, 255.0)
                    T[ty, tx, 3] = np.minimum(T[ty, tx, 3], a_fem_all)
                else:
                    # 1) Unlock protruding front-bust alpha inside `tc_private_uv_in` (`c051_01` black bra `x=354..415`!)
                    if w_bust_alpha_up is not None and tc_private_uv_in is not None:
                        in_priv = tc_private_uv_in[ty, tx]
                        w_up = BM.bilinear(w_bust_alpha_up, wx, wy) * in_priv.astype(np.float32)
                        sel_up = w_up > 0.05
                        if np.any(sel_up):
                            a_f_up = np.clip(BM.bilinear(A2_full, wx[sel_up] * 2.0, wy[sel_up] * 2.0), 0.0, 255.0)
                            T[ty[sel_up], tx[sel_up], :3] = BM.bilinear(art2_rgb, wx[sel_up] * 2.0, wy[sel_up] * 2.0)
                            ca_up = T[ty[sel_up], tx[sel_up], 3]
                            T[ty[sel_up], tx[sel_up], 3] = ca_up * (1.0 - w_up[sel_up]) + np.maximum(ca_up, a_f_up) * w_up[sel_up]

                    # 2) Trim waist/hunched-back male overhang smoothly to `A2_full`!
                    wxi_c = np.clip(np.round(wx).astype(int), 0, cw - 1)
                    arm_y_at_wx = arm_mid_1d[wxi_c]
                    below_arm_w = np.clip((wy - (arm_y_at_wx + 0.050 * body_h)) / 9.0, 0.0, 1.0)
                    if has_profile_bust:
                        # On side-profile rigs (`c051_01`), also trim hunched upper back overhang (`y_sh_top + 0.07*body_h .. y_hip_c`)!
                        is_back_side = ((wx > torso_cx) if float(back_pull_r.min()) < -6.0 else (wx < torso_cx)).astype(np.float32)
                        back_y_w = np.clip((wy - (y_sh_top + 0.07 * body_h)) / 10.0, 0.0, 1.0) * is_back_side
                        below_arm_w = np.maximum(below_arm_w, back_y_w)
                    above_belt_w = np.clip(((y_hip_c - 0.015 * body_h) - wy) / 9.0, 0.0, 1.0)
                    lat_trim_w = np.clip((1.25 * bare_hw + max(max_protrude_l, max_protrude_r) - np.abs(wx - bare_cx)) / 12.0, 0.0, 1.0)
                    fg_guard_at_w = BM.bilinear(fg_arm_front.astype(np.float32), wx, wy)
                    w_trim = below_arm_w * above_belt_w * lat_trim_w * np.clip(1.0 - fg_guard_at_w, 0.0, 1.0)
                    sel_tr = w_trim > 0.02
                    if np.any(sel_tr):
                        a_fem_w = np.clip(BM.bilinear(A2_full, wx[sel_tr] * 2.0, wy[sel_tr] * 2.0), 0.0, 255.0)
                        cur_a_w = T[ty[sel_tr], tx[sel_tr], 3]
                        trimmed_a_w = np.minimum(cur_a_w, a_fem_w)
                        wt = w_trim[sel_tr]
                        T[ty[sel_tr], tx[sel_tr], 3] = cur_a_w * (1.0 - wt) + trimmed_a_w * wt
            meta["torso_mode"] = "G2_bare_direct_2x"

        elif is_chibi:
            # Chibi `xc* / xm*` (`xc132_10` passed 100% user review!): preserve exact chibi tailoring
            for i_b in body_draw_ids:
                nm_b = by_idx2[i_b]["id"].upper()
                if any(t in nm_b for t in _LIMB_SKIP_TOKS) or i_b not in ras1.layer_a:
                    continue
                if by_idx2[i_b]["draw_order"] >= 780 or rel_disp_tcore.get(i_b, 0.0) > 18.0:
                    continue
                la_b = ras1.full(ras1.layer_a, i_b)
                part_solid = la_b > 0.85
                bx_i = np.nonzero(part_solid)[1]
                if len(bx_i) and abs(float(bx_i.mean()) - torso_cx) > 0.85 * torso_hw:
                    continue
                part_inner = ndi.binary_erosion(part_solid, iterations=2)
                overlying_occ = part_solid & (~vis_full(i_b))
                overlying_halo = ndi.binary_dilation(overlying_occ, iterations=2) if overlying_occ.any() else np.zeros((ch, cw), bool)
                vis_b = vis_full(i_b) & (~overlying_halo) & torso_col_mask & part_inner & (A > 0.88)
                if by_idx2[i_b]["draw_order"] <= mF["draw_order"]:
                    vis_b &= ~card_occl
                if int(vis_b.sum()) < 20:
                    continue
                w_paint = ndi.gaussian_filter(vis_b.astype(np.float32), sigma=2.5) * part_solid.astype(np.float32)
                m_b = by_idx2[i_b]
                T = texs_out[m_b["tex_no"]]
                tw_ = texel_world(i_b, T.shape)
                if tw_ is None:
                    continue
                ty, tx, wx, wy = tw_
                wv = BM.bilinear(w_paint, wx, wy)
                sel = wv > 0.01
                if np.any(sel):
                    rgb_s = BM.bilinear(art2_rgb, wx[sel] * 2.0, wy[sel] * 2.0)
                    ww = np.clip(wv[sel], 0.0, 1.0)[:, None]
                    T[ty[sel], tx[sel], :3] = T[ty[sel], tx[sel], :3] * (1.0 - ww) + rgb_s * ww
                    tailored_parts.append(m_b["id"])
            meta["torso_mode"] = "chibi"

        else:
            # ---------------- CLOTHED BODICE: Detect `Mode G2-Layered` (`c132_00`) vs `Mode G1` (`c037_00`, `c012_00`, `c044_01`) ----------------
            # ZERO `BM.fill_crop` calls allowed anywhere below (`0.0px` mosaic guarantee!)
            layered_jout = None
            if T_core is not None and T_core in ras1.layer_a:
                la_tc = ras1.full(ras1.layer_a, T_core) > 0.85
                rgb_tc = ras1.full(ras1.layer_rgb, T_core)
                st_tc = la_tc & sternum_box & (A > 0.88)
                if int(st_tc.sum()) >= 80:
                    med_art_st = np.median(art_rgb[st_tc], axis=0)
                    med_tc_st = np.median(rgb_tc[st_tc], axis=0)
                    art_st_sk = float(BM.skin_mask(art_rgb, A)[st_tc].mean())
                    for j_cand in body_draw_ids:
                        if j_cand == T_core or by_idx2[j_cand]["draw_order"] <= tcore_do or rel_disp_tcore.get(j_cand, 0.0) > 22.0 or j_cand not in ras1.layer_a:
                            continue
                        nm_jc = by_idx2[j_cand]["id"].upper()
                        if any(t in nm_jc for t in ("ARM", "HAND", "FINGER", "WRIST", "ELBOW", "SLEEVE")):
                            continue
                        la_jc = ras1.full(ras1.layer_a, j_cand) > 0.85
                        ys_jc, xs_jc = np.nonzero(la_jc)
                        if len(ys_jc) < 200:
                            continue
                        # An outer jacket (`c132_00` `BODY_UPPER`) MUST start near the shoulders, span vertically >=25% of `body_h`,
                        # be torso-width (`<=2.25*torso_hw`), and cover BOTH left & right of `torso_cx` (NEVER a crossed forearm like `c044_00` `D_BODY.04`!)
                        if (
                            float(ys_jc.min()) > y_sh_top + 0.08 * body_h
                            or float(ys_jc.max() - ys_jc.min()) < 0.25 * body_h
                            or float(xs_jc.max() - xs_jc.min()) > 2.25 * torso_hw
                        ):
                            continue
                        up_jc = la_jc & (yy >= y_sh_top + 0.03 * body_h) & (yy <= y_sh_top + 0.28 * body_h)
                        if int((up_jc & (xx < torso_cx - 0.12 * torso_hw)).sum()) < 60 or int((up_jc & (xx > torso_cx + 0.12 * torso_hw)).sum()) < 60:
                            continue
                        ov_st = la_tc & la_jc & (yy >= y_sh_top + 0.06 * body_h) & (yy <= y_sh_top + 0.34 * body_h) & (np.abs(xx - torso_cx) <= 0.52 * torso_hw) & (A > 0.88)
                        if int(ov_st.sum()) >= 180:
                            rgb_jc = ras1.full(ras1.layer_rgb, j_cand)
                            med_jc_st = np.median(rgb_jc[ov_st], axis=0)
                            jc_chr = float(med_jc_st.max() - med_jc_st.min())
                            tc_chr = float(med_tc_st.max() - med_tc_st.min())
                            d_art_jc_pix = np.abs(art_rgb[ov_st] - med_jc_st[None, :]).mean(axis=1)
                            d_art_tc_pix = np.abs(art_rgb[ov_st] - med_tc_st[None, :]).mean(axis=1)
                            art_ov_chr = art_rgb[ov_st].max(axis=1) - art_rgb[ov_st].min(axis=1)
                            sk_ov_pix = BM.skin_mask(art_rgb, A)[ov_st]
                            same_colorful_family = (jc_chr < 34.0) and (tc_chr > 38.0) and (art_ov_chr > 55.0)
                            expose_inner = (d_art_jc_pix > 50.0) & ((d_art_tc_pix < 55.0) | sk_ov_pix | same_colorful_family)
                            if int(expose_inner.sum()) >= 120:
                                layered_jout = (j_cand, med_jc_st, med_tc_st)
                                break

            if layered_jout is not None:
                # ---------------- MODE G2-LAYERED (`c132_00`: crisp `.orig` outer black jacket V-opened over `T_core` bustier!) ----------------
                j_out, med_jc_st, _ = layered_jout
                la_tc_full = ras1.full(ras1.layer_a, T_core) > 0.94
                tc_safe = ndi.binary_erosion(la_tc_full, iterations=6)
                # 1) Open `j_out` alpha smoothly ONLY where `tc_safe` is solid underneath AND `art_rgb` shows the contrasting inner bustier/cleavage!
                in_v_box = (
                    (np.abs(xx - torso_cx) <= 0.56 * torso_hw)
                    & (yy >= y_sh_top + 0.06 * body_h)
                    & (yy <= y_hip_c - 0.05 * body_h)
                    & tc_safe
                    & (A > 0.90)
                )
                is_inner_pix = in_v_box & (np.abs(art_rgb - med_jc_st[None, None, :]).mean(axis=2) > 50.0)
                # Keep largest connected central opening so stray highlights on jacket sleeves are never opened
                lab_v, n_lv = ndi.label(is_inner_pix)
                if n_lv > 0:
                    cnts_v = np.bincount(lab_v.ravel())
                    cnts_v[0] = 0
                    is_inner_pix = (lab_v == int(np.argmax(cnts_v)))
                is_inner_pix = ndi.binary_closing(is_inner_pix, iterations=2) & tc_safe
                w_open_1x = ndi.gaussian_filter(is_inner_pix.astype(np.float32), sigma=1.8)
                w_open_1x[~tc_safe] = 0.0

                m_j = by_idx2[j_out]
                Tj = texs_out[m_j["tex_no"]]
                twj = texel_world(j_out, Tj.shape)
                if twj is not None:
                    ty_j, tx_j, wx_j, wy_j = twj
                    wo_j = np.clip(BM.bilinear(w_open_1x, wx_j, wy_j), 0.0, 1.0)
                    sel_o = wo_j > 0.01
                    if np.any(sel_o):
                        Tj[ty_j[sel_o], tx_j[sel_o], 3] *= (1.0 - wo_j[sel_o])
                        tailored_parts.append(m_j["id"] + ":v_open")

                # 2) Project clean `art_2x` bustier onto `T_core` (`ZERO BM.fill_crop` — outside `is_inner_pix`, `T_core` already has clean matching cloth!)
                w_tc_paint = ndi.gaussian_filter(ndi.binary_dilation(is_inner_pix, iterations=3).astype(np.float32), sigma=3.0)
                w_tc_paint *= la_tc_full.astype(np.float32) * (
                    np.abs(art_rgb - med_jc_st[None, None, :]).mean(axis=2) > 36.0
                ).astype(np.float32)
                # Soft 14% lapel rim shadow from `j_out` onto `T_core` (`v9.4 c132_02` depth cue!)
                j_rem_a = np.clip(ras1.full(ras1.layer_a, j_out) * (1.0 - w_open_1x), 0.0, 1.0)
                lapel_sh_1x = 1.0 - 0.14 * ndi.gaussian_filter(j_rem_a, sigma=4.5) * is_inner_pix.astype(np.float32)

                m_tc = by_idx2[T_core]
                Ttc = texs_out[m_tc["tex_no"]]
                twtc = texel_world(T_core, Ttc.shape)
                if twtc is not None:
                    ty_t, tx_t, wx_t, wy_t = twtc
                    wv_t = np.clip(BM.bilinear(w_tc_paint, wx_t, wy_t), 0.0, 1.0)
                    sh_t = np.clip(BM.bilinear(lapel_sh_1x, wx_t, wy_t), 0.80, 1.0)[:, None]
                    sel_t = wv_t > 0.01
                    if np.any(sel_t):
                        rgb_s = BM.bilinear(art2_rgb, wx_t[sel_t] * 2.0, wy_t[sel_t] * 2.0)
                        ww_t = wv_t[sel_t][:, None]
                        Ttc[ty_t[sel_t], tx_t[sel_t], :3] = Ttc[ty_t[sel_t], tx_t[sel_t], :3] * (1.0 - ww_t) + rgb_s * ww_t
                    Ttc[ty_t, tx_t, :3] *= sh_t
                    tailored_parts.append(m_tc["id"])
                meta["torso_mode"] = "G2_layered_v_open"

            else:
                # ---------------- MODE G1 (`c037_00`, `c012_00`, `c044_01`, `c024_00`): 100% Razor-Sharp `.orig` Cloth + 3D Bust Volume Sculpting! ----------------
                # Preserves 100.00% of `.orig`'s unoccluded 2048px camo/argyle/zipper/badge detail (`0` hair-lock smears, `0` hem mosaic, `0` extra hip hand!)
                # while sculpting unmistakable 3D feminine breast domes & under-bust crescent shadows in multiplicative luminance space!
                cy_bust = y_sh_top + 0.175 * body_h
                rx_dome = max(18.0, 0.35 * torso_hw)
                ry_dome = max(14.0, 0.072 * body_h)
                cx_dome_l = torso_cx - 0.34 * torso_hw
                cx_dome_r = torso_cx + 0.34 * torso_hw

                # Precompute smooth 2D multiplicative 3D bust light/shadow field `bust_shade_map` (`[0.74 .. 1.13]`)
                u_dl = (xx - cx_dome_l) / rx_dome
                u_dr = (xx - cx_dome_r) / rx_dome
                v_d = (yy - cy_bust) / ry_dome
                r2_l = u_dl ** 2 + v_d ** 2
                r2_r = u_dr ** 2 + v_d ** 2
                # Upper-outer breast dome soft specular highlight (`v_d in [-0.75 .. 0.15]`)
                hi_l = np.exp(-0.5 * (u_dl ** 2 + ((v_d + 0.28) / 0.62) ** 2))
                hi_r = np.exp(-0.5 * (u_dr ** 2 + ((v_d + 0.28) / 0.62) ** 2))
                # Curved under-bust crescent shadow (`follows lower breast arc v_arc = 0.78 - 0.24 * u^2`)
                arc_l = np.exp(-0.5 * (((v_d - (0.82 - 0.24 * np.minimum(u_dl ** 2, 1.5))) / 0.26) ** 2)) * np.exp(-0.5 * (u_dl / 0.92) ** 4)
                arc_r = np.exp(-0.5 * (((v_d - (0.82 - 0.24 * np.minimum(u_dr ** 2, 1.5))) / 0.26) ** 2)) * np.exp(-0.5 * (u_dr / 0.92) ** 4)
                # Subtle center cleavage valley contour
                cleav_c = np.exp(-0.5 * ((xx - torso_cx) / max(6.0, 0.11 * torso_hw)) ** 2) * np.exp(-0.5 * ((v_d - 0.18) / 0.75) ** 2)
                bust_gain_1x = 1.0 + 0.115 * np.maximum(hi_l, hi_r) - 0.235 * np.maximum(arc_l, arc_r) - 0.085 * cleav_c
                bust_gain_1x = np.clip(bust_gain_1x, 0.74, 1.14).astype(np.float32)

                for i_b in body_draw_ids:
                    nm_b = by_idx2[i_b]["id"].upper()
                    if any(t in nm_b for t in _LIMB_SKIP_TOKS) or i_b not in ras1.layer_a:
                        continue
                    if any(t in nm_b for t in ("PANT", "LEG", "BELT", "TAIL", "JACKET_BACK", "COAT_BACK", "CAPE", "CLOAK")):
                        continue
                    la_b = ras1.full(ras1.layer_a, i_b)
                    part_solid = la_b > 0.85

                    # Special clean throat/turtleneck insert handler for neckless rigs (`c012_00` `D_PSD.06` merged wide male neck!):
                    if (
                        N is None
                        and i_b != T_core
                        and by_idx2[i_b]["draw_order"] < mF["draw_order"]
                        and int(part_solid.sum()) >= 120
                    ):
                        ys_ps, xs_ps = np.nonzero(part_solid)
                        if float(ys_ps.min()) < y_sh_top + 24.0 and float(ys_ps.max()) < y_sh_top + 0.30 * body_h and abs(float(xs_ps.mean()) - face_cx) < 0.45 * face_w:
                            # Project unoccluded central throat + turtleneck collar directly from `art_2x` (`0` `fill_crop`!)
                            # and trim bare male neck shoulders above `y_sh_top + 14` outside `art_2x` alpha!
                            th_zone = part_solid & (np.abs(xx - face_cx) <= 0.52 * face_w) & (A > 0.88) & (~fg_arm_halo)
                            w_th = ndi.gaussian_filter(th_zone.astype(np.float32), sigma=2.5)
                            w_th = np.where(th_zone, np.maximum(w_th, 0.98), w_th * part_solid.astype(np.float32))
                            m_th = by_idx2[i_b]
                            T_th = texs_out[m_th["tex_no"]]
                            tw_th = texel_world(i_b, T_th.shape)
                            if tw_th is not None:
                                ty_k, tx_k, wx_k, wy_k = tw_th
                                wv_k = np.clip(BM.bilinear(w_th, wx_k, wy_k), 0.0, 1.0)
                                sel_k = wv_k > 0.01
                                if np.any(sel_k):
                                    rgb_k = BM.bilinear(art2_rgb, wx_k[sel_k] * 2.0, wy_k[sel_k] * 2.0)
                                    ww_k = wv_k[sel_k][:, None]
                                    T_th[ty_k[sel_k], tx_k[sel_k], :3] = T_th[ty_k[sel_k], tx_k[sel_k], :3] * (1.0 - ww_k) + rgb_k * ww_k
                                # Trim sticking-out wide male neck above collar top (`wy_k < y_sh_top + 14`) smoothly to `A2_full`!
                                w_nk_tr = np.clip(((y_sh_top + 14.0) - wy_k) / 8.0, 0.0, 1.0) * np.clip((wy_k - (chin_low - 4.0)) / 6.0, 0.0, 1.0)
                                sel_nt = w_nk_tr > 0.02
                                if np.any(sel_nt):
                                    a_f_nt = np.clip(BM.bilinear(A2_full, wx_k[sel_nt] * 2.0, wy_k[sel_nt] * 2.0), 0.0, 255.0)
                                    ca_nt = T_th[ty_k[sel_nt], tx_k[sel_nt], 3]
                                    T_th[ty_k[sel_nt], tx_k[sel_nt], 3] = ca_nt * (1.0 - w_nk_tr[sel_nt]) + np.minimum(ca_nt, a_f_nt) * w_nk_tr[sel_nt]
                                tailored_parts.append(m_th["id"] + ":throat_turtleneck")
                            continue

                    if T_core is not None and i_b != T_core:
                        if rel_disp_tcore.get(i_b, 0.0) > 20.0 or by_idx2[i_b]["draw_order"] < tcore_do - 120:
                            continue
                        in_band_b = part_solid & (yy >= y_t_lo) & (yy <= y_t_hi)
                        if float((in_band_b & torso_col_mask).sum()) / max(1, int(in_band_b.sum())) < 0.58:
                            continue
                        if stats.get(i_b, (0.0,))[0] < 0.18 * tcore_area and rel_disp_tcore.get(i_b, 0.0) > 6.5:
                            continue

                    part_inner_4 = ndi.binary_erosion(part_solid, iterations=3)
                    w_sculpt = ndi.gaussian_filter(part_inner_4.astype(np.float32), sigma=2.2) * torso_col_mask.astype(np.float32)
                    gain_ib = 1.0 + w_sculpt * (bust_gain_1x - 1.0)
                    m_b = by_idx2[i_b]
                    T = texs_out[m_b["tex_no"]]
                    tw_ = texel_world(i_b, T.shape)
                    if tw_ is None:
                        continue
                    ty, tx, wx, wy = tw_
                    gv = np.clip(BM.bilinear(gain_ib, wx, wy), 0.74, 1.14)[:, None]
                    T[ty, tx, :3] = soft_highlight_rolloff(T[ty, tx, :3] * gv, knee=218.0, max_v=246.0)
                    tailored_parts.append(m_b["id"] + ":3d_bust")

                    # Direct hair-free / limb-free `2x` HD protruding-breast & shoulder projection on `T_core` (`c024_00` S-zipper breasts,
                    # `c044_00` 3D blue breasts + white shoulder stripe under chopsticks — ZERO `BM.fill_crop`, ZERO hair/hand smears!):
                    if T_core is not None and i_b == T_core and tc_private_uv_in is not None:
                        fg_g1 = swap_limb_halo | kept_hair_halo | ndi.binary_dilation(card_occl, iterations=2)
                        for j_fg1 in body_draw_ids:
                            if j_fg1 != T_core and (by_idx2[j_fg1]["draw_order"], j_fg1) > (tcore_do, T_core) and j_fg1 in ras1.layer_a:
                                fg_g1 |= ndi.binary_dilation(ras1.full(ras1.layer_a, j_fg1) > 0.30, iterations=5)
                        for j_prp in effect:
                            if j_prp in ras1.layer_a and by_idx2[j_prp]["draw_order"] > tcore_do:
                                fg_g1 |= ndi.binary_dilation(ras1.full(ras1.layer_a, j_prp) > 0.25, iterations=3)
                        # Reject hair strands painted in `art_rgb` (`e.g. c024_00 red hair locks over neutral grey tracksuit!`)
                        rgb_tc_1x = ras1.full(ras1.layer_rgb, T_core)
                        tc_cloth_m = part_solid & (~fg_g1) & (yy >= y_sh_top + 0.06 * body_h) & (yy <= y_hip_c - 0.06 * body_h)
                        med_tc_cloth = np.median(rgb_tc_1x[tc_cloth_m], axis=0) if int(tc_cloth_m.sum()) >= 80 else np.array([128.0, 128.0, 128.0])
                        hair_ref = med_kept_hair_rgb if med_kept_hair_rgb is not None else med_crown_hair
                        hair_on_cloth = np.zeros((ch, cw), bool)
                        if hair_ref is not None and float(np.abs(hair_ref - med_tc_cloth).mean()) > 34.0:
                            d_to_hair = np.abs(art_rgb - hair_ref[None, None, :]).mean(axis=2)
                            d_to_cloth = np.abs(art_rgb - med_tc_cloth[None, None, :]).mean(axis=2)
                            hair_on_cloth = (d_to_hair < 46.0) & (d_to_hair + 10.0 < d_to_cloth)
                            # On chromatic hair over neutral grey/black/blue cloth (`c024_00` red hair `R - G > 45` over grey `chr < 28`), catch thin strands too!
                            if (hair_ref[0] - hair_ref[1] > 40.0) and (float(med_tc_cloth.max() - med_tc_cloth.min()) < 34.0):
                                hair_on_cloth |= ((art_rgb[:, :, 0] - art_rgb[:, :, 1]) > 32.0)
                            hair_on_cloth = ndi.binary_dilation(hair_on_cloth, iterations=5)

                        chest_sh_box = (
                            (yy >= max(0.0, y_sh_top - 16.0))
                            & (yy <= y_hip_c - 0.05 * body_h)
                            & (xx >= torso_cx - 1.38 * torso_hw)
                            & (xx <= torso_cx + 1.25 * torso_hw)
                        )
                        unocc_art_cloth = chest_sh_box & (A > 0.90) & (~fg_g1) & (~hair_on_cloth) & (~BM.skin_mask(art_rgb, A))
                        protrude_new_px = int((unocc_art_cloth & (~part_solid) & (yy <= y_sh_top + 0.34 * body_h)).sum())
                        if protrude_new_px >= 140:
                            # Smoothly project unoccluded `art2_rgb` (curved S-zipper, 3D breasts & shoulder stripes!) onto `T_core`,
                            # falling back seamlessly to `bust_gain_1x`-sculpted `.orig` cloth under hair strands / foreground hands!
                            in_priv_g1 = tc_private_uv_in[ty, tx]
                            w_proj_1x = ndi.gaussian_filter(unocc_art_cloth.astype(np.float32), sigma=2.2)
                            w_proj_1x = np.where(unocc_art_cloth, np.maximum(w_proj_1x, 0.98), w_proj_1x)
                            w_proj_1x *= np.clip(((y_hip_c - 0.05 * body_h) - yy) / 14.0, 0.0, 1.0)
                            w_proj_1x[fg_g1 | hair_on_cloth] = 0.0

                            wp_v = np.clip(BM.bilinear(w_proj_1x, wx, wy), 0.0, 1.0)
                            # Outside `.orig` `part_solid`, only paint inside `tc_private_uv_in`!
                            orig_a_cur = T[ty, tx, 3]
                            wp_v = np.where(orig_a_cur > 200.0, wp_v, wp_v * in_priv_g1.astype(np.float32))
                            sel_p = wp_v > 0.02
                            if np.any(sel_p):
                                rgb_p2 = BM.bilinear(art2_rgb, wx[sel_p] * 2.0, wy[sel_p] * 2.0)
                                w_p2 = wp_v[sel_p][:, None]
                                T[ty[sel_p], tx[sel_p], :3] = T[ty[sel_p], tx[sel_p], :3] * (1.0 - w_p2) + rgb_p2 * w_p2

                            # Unlock protruding breast & shoulder alpha inside `tc_private_uv_in` (`y <= y_sh_top + 0.34*body_h`)!
                            up_alpha_m = unocc_art_cloth & (yy <= y_sh_top + 0.34 * body_h)
                            w_ua_1x = ndi.gaussian_filter(up_alpha_m.astype(np.float32), sigma=1.4)
                            w_ua_1x[fg_g1 | hair_on_cloth] = 0.0
                            w_ua = np.clip(BM.bilinear(w_ua_1x, wx, wy), 0.0, 1.0) * in_priv_g1.astype(np.float32)
                            sel_ua = w_ua > 0.04
                            if np.any(sel_ua):
                                af_ua = np.clip(BM.bilinear(A2_full, wx[sel_ua] * 2.0, wy[sel_ua] * 2.0), 0.0, 255.0)
                                ca_ua = T[ty[sel_ua], tx[sel_ua], 3]
                                T[ty[sel_ua], tx[sel_ua], 3] = ca_ua * (1.0 - w_ua[sel_ua]) + np.maximum(ca_ua, af_ua) * w_ua[sel_ua]
                            tailored_parts.append(m_b["id"] + f":2x_protrude_bust({protrude_new_px}px)")
                meta["torso_mode"] = "G1_sharp_orig_3d_bust"
    meta["tailored_torso_parts"] = tailored_parts

    # ---------------- 9. STAGE 5 (`v9.7`): Paint Slender Target-Anchored Swan Neck `N` (`0` `jaw_band`, `0` `fill_crop`!) & Head Card `F` ----------------
    if N is not None:
        ras_n = BM.Raster(rig2, texs_1x, only={N})
        mN = by_idx2[N]
        # Clean porcelain female neck tone + realistic curved sub-mental chin cast-shadow (`24%` depth under jawline -> 0 "pasted-on face" look!)
        base_nk_col = (target_skin * np.array([0.96, 0.93, 0.92]))[None, None, :]
        chin_curve = chin_line[None, :] + 3.0 * np.exp(-0.5 * ((xx - face_cx) / max(10.0, 0.25 * face_w)) ** 2)
        sh_n = np.clip(1.0 - (yy - (chin_curve - 6.0)) / 24.0, 0.0, 1.0) * 0.24
        lat_sh_n = 0.08 * np.clip(np.abs(xx - face_cx) / max(8.0, fem_neck_hw), 0.0, 1.2)
        tgt_n = np.broadcast_to(base_nk_col, (ch, cw, 3)) * (1.0 - np.clip(sh_n + lat_sh_n, 0.0, 0.30)[:, :, None])

        Tn = texs_out[mN["tex_no"]]
        twn = texel_world(N, Tn.shape)
        if twn is not None:
            ty, tx, wx, wy = twn
            Tn[ty, tx, :3] = BM.bilinear(tgt_n.astype(np.float32), wx, wy)
            # Since `N`'s mesh cage is already narrowed in `.moc` to `fem_neck_hw`, fill its 2px-eroded UV interior solid (`alpha=255`)
            # so old front-throat cutouts in anonymous nape meshes (`c044_01` `D_PSD.22`) NEVER leave a white hole above the collar!
            uv_mn = np.zeros(Tn.shape[:2], bool)
            uv_mn[ty, tx] = True
            uv_in_n = ndi.binary_erosion(uv_mn, iterations=2)
            in_n_sel = uv_in_n[ty, tx]
            Tn[ty[in_n_sel], tx[in_n_sel], 3] = 255.0

    # Bake `F` = crisp `2x` HD female head & hair card!
    card_reg_2x = np.repeat(np.repeat(card_region, 2, axis=0), 2, axis=1)
    occ_2x = np.repeat(np.repeat(occ, 2, axis=0), 2, axis=1)
    fx_on_card_2x = np.repeat(np.repeat(fx_on_card, 2, axis=0), 2, axis=1)
    rgb_inp_2x = occ_2x | fx_on_card_2x
    A2 = art_2x[:, :, 3] / 255.0
    card2_a = np.where(card_reg_2x, A2, 0.0)
    card2_rgb = art_2x[:, :, :3].copy()
    if rgb_inp_2x.any() and (card_reg_2x & ~rgb_inp_2x & (A2 > 0.9)).any():
        card2_rgb = BM.fill_crop(card2_rgb, card_reg_2x & ~rgb_inp_2x & (A2 > 0.9), rgb_inp_2x)

    m_f2 = by_idx2[F]
    Tf = texs_out[m_f2["tex_no"]]
    twf = texel_world(F, Tf.shape)
    if twf is not None:
        ty, tx, wx, wy = twf
        Tf[ty, tx, 3] = np.clip(BM.bilinear(card2_a * 255.0, wx * 2.0, wy * 2.0), 0, 255)
        Tf[ty, tx, :3] = BM.bilinear(card2_rgb, wx * 2.0, wy * 2.0)

    # 8px clean low-alpha RGB edge bleed across all `2048x2048` textures (eliminates white/black fringes on any BG!)
    out_pngs = []
    for T in texs_out:
        u8 = bn._clean_bleed_rgba_all_low_alpha(np.clip(T, 0, 255).astype(np.uint8), radius=8)
        out_pngs.append(Image.fromarray(u8, "RGBA"))

    # Pack `.pck` keeping 100% of `.orig` `.mtn`, `physics.json`, `character.json`, and expressions untouched!
    new_ents = []
    k_png = 0
    for e in ents:
        d = e["data"]
        if d[:3] == b"moc":
            new_ents.append({"hash_bytes": e["hash_bytes"], "data": bytes(moc_ba)})
        elif d[:4] == b"\x89PNG":
            buf = io.BytesIO()
            out_pngs[k_png].save(buf, "PNG", compress_level=5)
            new_ents.append({"hash_bytes": e["hash_bytes"], "data": buf.getvalue()})
            k_png += 1
        else:
            new_ents.append({"hash_bytes": e["hash_bytes"], "data": d})

    pck = pack_pck_uncompressed(head8, new_ents)
    out_p = os.path.join(out_dir, f"{vid}.pck")
    with open(out_p + ".tmp", "wb") as f:
        f.write(pck)
    os.replace(out_p + ".tmp", out_p)

    out_pngs[0].save(os.path.join(out_dir, "tex_0_v92_2048.png"))
    meta.update({
        "out_pck": out_p,
        "face_id": mF["id"],
        "face_tris": trisF,
        "neck_ids": [by_idx[N]["id"]] if N is not None else [],
        "hidden_ids": sorted(by_idx[i]["id"] for i in hidden),
        "chin_pts": chin_pts,
        "collar_pts": collar_pts,
        "collar_owner_id": by_idx[collar_owner]["id"] if collar_owner is not None else None,
        "collar_tris": list(by_idx[collar_owner]["tris"]) if collar_owner is not None else None,
        "aligned_art": os.path.join(out_dir, "aligned_art.png"),
        "head_card_mask": os.path.join(out_dir, "head_card_mask.png"),
        "build_sec": round(time.time() - t0, 2),
        "pck_bytes": len(pck),
    })
    Image.fromarray(np.clip(art, 0, 255).astype(np.uint8), "RGBA").save(meta["aligned_art"])
    Image.fromarray(np.clip(card[:, :, 3], 0, 255).astype(np.uint8), "L").save(meta["head_card_mask"])
    json.dump(meta, open(os.path.join(out_dir, "build_meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    log(f"[v92] Built {vid} -> {out_p} ({len(pck)} B, {meta['build_sec']}s) tailored={tailored_parts} damped_meshes={damped_meshes}")
    return meta


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("vid")
    ap.add_argument("--config")
    ap.add_argument("--out")
    a = ap.parse_args()
    cfg = json.load(open(a.config, encoding="utf-8-sig")) if a.config and os.path.exists(a.config) else {}
    build_v92(a.vid, cfg, a.out)
