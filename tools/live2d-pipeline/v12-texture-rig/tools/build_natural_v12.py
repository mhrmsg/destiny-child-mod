"""
build_natural_v12.py — Natural Continuous Female Live2D Builder (v12)
=====================================================================
Combines:
  1. 100% Uncut 2048x2048 multi-island female silhouette atlas & mesh
     (zero `.orig` male limb pixels, zero cuts/slicing, zero duplicate patches).
  2. Thorough enclosed `#FFFFFF` pocket punching (`detect_white_pockets_v12`)
     + 1px halo unmixing + 8px RGB edge bleed, protecting eye sclera and
     genuine cel-shaded white garments (`c007_00` gi, `c012_00` coat/sweater).
  3. Authentic `.orig` multi-slot `.mtn` trajectories (`timeline_v5` cache or
     headless WebGL fallback) geodesically smoothed onto female anatomy, with:
       - 100% rigid `SO(2)` head+neck shield (0.00px crown/face/neck strain)
       - Chest anti-stretch smoothing + subtle breathing
       - Hard Per-Triangle Jacobian SVD Gate (`sigma in [0.86, 1.14]` global,
         `[0.96, 1.04]` head/neck/ankle) with local+global fallback damping.
  4. Clean procedural `D_STEAM` (for `sc*`) and `D_GLINT` (for `xc*`/`xm*`),
     while detached floating female islands (orbs/skulls/weapons) move cleanly.
"""
import argparse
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
from PIL import Image, ImageFilter
from scipy import ndimage as ndi

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
WS = r"d:\code\workspace\gemini"
VIEWER_DIR = os.path.join(WS, "dc_model_viewer")
AL2D = os.path.join(WS, "dc_bespoke_workshop", "05_Al2d真多部件动态Live2D工作流")
GAME = os.path.join(WS, "dc_client_files", "com.NextFloor.DestinyChild", "files", "asset", "character")
BACKUP = os.path.join(ROOT, "staging", "_backup_before_deploy")
PCK_TOOLS = os.path.join(WS, "pck_tools")
CACHE_ART = os.path.join(AL2D, "nativerig_v31_cache")
V31_CACHE = os.path.join(VIEWER_DIR, ".cache")
TL5_CACHE = os.path.join(V31_CACHE, "timeline_v5")

for _p in (TOOLS, VIEWER_DIR, AL2D, PCK_TOOLS):
    if _p not in sys.path and os.path.exists(_p):
        sys.path.insert(0, _p)

from moc_renderer import pack_pck_uncompressed, read_pck_entries  # noqa: E402
from seamless_dc21_v4 import clean_bleed_low_alpha  # noqa: E402
import orig_motion_rig_v5 as v5  # noqa: E402
import zeroslice_rig_v11 as v11  # noqa: E402


def resolve_template_pck(vid):
    """Locate original (preferred) or pre-deploy backup `.pck` for topology/timing/manifest."""
    for p in (
        os.path.join(GAME, f"{vid}.pck.orig"),
        os.path.join(BACKUP, f"{vid}.pck"),
        os.path.join(GAME, f"{vid}.pck"),
    ):
        if os.path.exists(p):
            return p
    raise FileNotFoundError(f"No .pck template found for {vid}")


def resolve_donor_vid(vid):
    """Boss clone alt `_87/_88/_89` falls back to its main skin `_10/_02/_01` when lacking own art."""
    m = re.match(r"^([a-z]+\d+)_(87|88|89)$", vid)
    if not m:
        return None
    bc, suf = m.group(1), m.group(2)
    pref = {"87": "10", "88": "02", "89": "01"}[suf]
    for s in (pref, "01", "02", "10", "00"):
        cand = f"{bc}_{s}"
        if os.path.exists(os.path.join(CACHE_ART, f"preview_{cand}.png")):
            return cand
    return None


def detect_eye_protect_boxes(vid, pad=18):
    """Extract eye/mouth/face protection boxes from cubism21_v31 rig JSON when available."""
    rp = os.path.join(V31_CACHE, f"cubism21_v31_{vid}.json")
    if not os.path.exists(rp):
        dv = resolve_donor_vid(vid)
        if dv:
            rp = os.path.join(V31_CACHE, f"cubism21_v31_{dv}.json")
    if not os.path.exists(rp):
        return (), None, None
    rig = json.load(open(rp, encoding="utf-8"))
    cw, ch = int(rig.get("cw", 960)), int(rig.get("ch", 1600))
    boxes = []
    head_xs, head_ys = [], []
    for m in rig.get("meshes", []):
        if m.get("opacity", 1.0) <= 0.05 or len(m.get("world_pts", [])) < 6:
            continue
        mid_u = m["id"].upper()
        pts = np.array(m["world_pts"], dtype=np.float64).reshape(-1, 2)
        mw = float(pts[:, 0].max() - pts[:, 0].min())
        mh = float(pts[:, 1].max() - pts[:, 1].min())
        if mw > 380 or mh > 380:
            continue
        if any(k in mid_u for k in ("EYE", "PUPIL", "WHITE", "TEETH", "MOUTH", "BROW")) or m.get("blink_delta", 0.0) > 1.0:
            x0 = max(0, int(math.floor(pts[:, 0].min())) - pad)
            y0 = max(0, int(math.floor(pts[:, 1].min())) - pad)
            x1 = min(cw, int(math.ceil(pts[:, 0].max())) + pad)
            y1 = min(ch, int(math.ceil(pts[:, 1].max())) + pad)
            boxes.append((x0, y0, x1, y1))
            head_xs.extend(pts[:, 0].tolist())
            head_ys.extend(pts[:, 1].tolist())
        elif "FACE" in mid_u or "HEAD" in mid_u:
            head_xs.extend(pts[:, 0].tolist())
            head_ys.extend(pts[:, 1].tolist())
    orig_head = None
    if head_xs and head_ys:
        orig_head = (float(np.median(head_xs)), float(np.percentile(head_ys, 88)), cw, ch)
    return tuple(boxes), orig_head, rp


def compute_orig_empty_mask(rig_path, orig_pck_path, cw, ch):
    """Build boolean mask where `.orig` visibility zbuffer is transparent (`alpha < 25`)."""
    if not rig_path or not os.path.exists(rig_path) or not os.path.exists(orig_pck_path):
        return None
    try:
        import batch_nativerig_v3_families as bn
        rig = json.load(open(rig_path, encoding="utf-8"))
        _, ents = read_pck_entries(orig_pck_path)
        orig_pngs = [Image.open(io.BytesIO(e["data"])).convert("RGBA") for e in ents if e["data"][:4] == b"\x89PNG"]
        if not orig_pngs:
            return None
        ow, _ = bn.build_visibility_zbuffer(rig, orig_pngs)
        if ow.size != (cw, ch):
            ow = ow.resize((cw, ch), Image.Resampling.BILINEAR)
        return np.array(ow)[:, :, 3] < 25
    except Exception:
        return None


def detect_white_pockets_v12(arr_rgba, protect_boxes=(), orig_empty_mask=None, is_spa=False):
    """
    Detect enclosed pure-#FFFFFF AI background pockets without requiring `.orig` transparency,
    while protecting sclera and cel-shaded white garments (`c007_00` gi, `c012_00` sweater).
    """
    H, W = arr_rgba.shape[:2]
    a = arr_rgba[:, :, 3]
    rgb = arr_rgba[:, :, :3].astype(np.float32)
    cmin = rgb.min(axis=2)
    chroma = rgb.max(axis=2) - cmin
    lum = rgb.mean(axis=2)

    core = (a > 24) & (cmin >= 246) & (chroma <= 10)
    for bx0, by0, bx1, by1 in protect_boxes:
        core[max(0, by0):min(H, by1), max(0, bx0):min(W, bx1)] = False

    lab, n = ndi.label(core)
    punched = np.zeros((H, W), dtype=bool)
    hits = []
    for k in range(1, n + 1):
        m = lab == k
        area = int(m.sum())
        if area < 12:
            continue
        dt = ndi.distance_transform_edt(m)
        edt_max = float(dt.max())
        m_exp = ndi.binary_dilation(m, iterations=1) & (a > 24) & (cmin >= 228) & (chroma <= 15)
        dil = ndi.binary_dilation(m_exp, iterations=2) & (~m_exp)
        op_nb = dil & (a >= 80)
        if not op_nb.any():
            continue
        med_nb_lum = float(np.median(lum[op_nb]))
        dark_frac = float((lum[op_nb] < 175).mean())
        light_cloth = float((lum[op_nb] >= 205).mean())
        sat_frac = float((chroma[op_nb] >= 42).mean())
        skin_frac = float(((lum[op_nb] >= 165) & ((rgb[op_nb, 0] - rgb[op_nb, 2]) >= 18)).mean())
        pure250 = float((cmin[m] >= 250).mean())
        pure252 = float((cmin[m] >= 252).mean())
        med_min = float(np.median(cmin[m]))

        ys_m, xs_m = np.nonzero(m)
        w_b = int(xs_m.max() - xs_m.min() + 1)
        h_b = int(ys_m.max() - ys_m.min() + 1)
        asp_b = max(w_b, h_b) / float(max(1, min(w_b, h_b)))
        ok_large = (
            area >= 400 and edt_max >= 4.0 and pure252 >= 0.68
            and med_nb_lum <= 195.0 and light_cloth <= 0.45
        )
        ok_med = (
            area >= 65 and edt_max >= 2.5 and pure250 >= 0.60 and med_min >= 251.0
            and med_nb_lum <= 182.0 and dark_frac >= 0.36 and light_cloth <= 0.38 and asp_b <= 4.8
        )
        ok_crescent = (
            area >= 85 and edt_max >= 1.9 and pure252 >= 0.52 and med_min >= 251.0
            and med_nb_lum <= 172.0 and dark_frac >= 0.42 and light_cloth <= 0.48 and asp_b <= 4.8
        )
        ok_pale_edge_pocket = (
            area >= 220 and edt_max >= 2.0 and pure250 >= 0.68 and pure252 >= 0.56
            and med_min >= 251.5 and med_nb_lum <= 216.0 and dark_frac >= 0.22
            and light_cloth <= (0.35 if is_spa else 0.60) and asp_b <= 4.8
        )
        ok_tiny_hair_loop = (
            12 <= area < 55 and pure250 >= 0.65 and med_min >= 250.5 and sat_frac >= 0.14
            and float(ys_m.mean()) <= 0.46 * H
            and (
                (med_nb_lum <= 188.0 and dark_frac >= 0.36 and light_cloth <= 0.40)
                or (sat_frac >= 0.20 and dark_frac >= 0.28 and med_nb_lum <= 193.0)
            )
        )
        ok_orig_confirmed = (
            orig_empty_mask is not None
            and area >= 280 and edt_max >= 3.5 and pure252 >= 0.45 and med_min >= 250.0
            and asp_b <= 5.5 and float(orig_empty_mask[m].mean()) >= 0.58
            and (not is_spa or light_cloth <= 0.35)
        )
        # Additional guard for Onsen white towels, fluffy bath caps & warm skin highlights
        if is_spa and (light_cloth > 0.30 or (area < 320 and skin_frac >= 0.30)):
            continue
        if ok_large or ok_med or ok_crescent or ok_pale_edge_pocket or ok_tiny_hair_loop or ok_orig_confirmed:
            punched |= m_exp
            ys, xs = np.nonzero(m)
            hits.append({
                "area": area,
                "edt_max": round(edt_max, 2),
                "med_nb_lum": round(med_nb_lum, 1),
                "bbox": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())],
            })
    return punched, hits


def clean_female_art_v12(raw_pil, cw_orig, ch_orig, protect_boxes=(), orig_empty_mask=None, is_spa=False):
    """Resize to exact canvas, punch enclosed `#FFFFFF` pockets, de-halo edges, and apply 8px RGB bleed."""
    im = raw_pil.convert("RGBA")
    if im.size != (cw_orig, ch_orig):
        im = im.resize((cw_orig, ch_orig), Image.Resampling.LANCZOS)
    arr = np.array(im, dtype=np.uint8)

    punched, hits = detect_white_pockets_v12(
        arr, protect_boxes=protect_boxes, orig_empty_mask=orig_empty_mask, is_spa=is_spa
    )
    if np.any(punched):
        arr[punched, 3] = 0
        # Decontaminate 1px boundary ring adjacent to newly punched holes against #FFFFFF
        rim = ndi.binary_dilation(punched, iterations=1) & (arr[:, :, 3] > 20)
        interior = (arr[:, :, 3] > 200) & (~rim) & (~punched)
        if np.any(rim) and np.any(interior):
            obs_f = arr[:, :, :3].astype(np.float32)
            lum = obs_f.mean(axis=2)
            fg_est = obs_f.copy()
            known = interior.copy()
            for _ in range(4):
                for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
                    sk = np.roll(np.roll(known, dy, axis=0), dx, axis=1)
                    sr = np.roll(np.roll(fg_est, dy, axis=0), dx, axis=1)
                    fill = (~known) & rim & sk
                    if np.any(fill):
                        fg_est[fill] = sr[fill]
                        known |= fill
            fg_lum = fg_est.mean(axis=2)
            wb = rim & (lum > fg_lum + 6.0) & (lum > 180.0)
            if np.any(wb):
                white = np.array([255.0, 255.0, 255.0], dtype=np.float32)
                d_obs = np.linalg.norm(obs_f - white, axis=2)
                d_fg = np.maximum(np.linalg.norm(fg_est - white, axis=2), 24.0)
                ua = np.clip(d_obs / d_fg, 0.0, 1.0) ** 1.2
                ua[ua < 0.14] = 0.0
                sa = np.maximum(ua[:, :, None], 0.25)
                dec = np.clip((obs_f - (1.0 - ua[:, :, None]) * 255.0) / sa, 0.0, 255.0)
                arr[wb, :3] = dec[wb].astype(np.uint8)
                arr[wb, 3] = np.clip(ua[wb] * 255.0, 0.0, 255.0).astype(np.uint8)

    # Also clean outer semi-transparent halo (`alpha in [5..235]`) with 8px bleed
    a = arr[:, :, 3]
    core = a > 220
    outer_rim = (a > 4) & (~core)
    if np.any(outer_rim) and np.any(core):
        rgb_f = arr[:, :, :3].astype(np.float32)
        known = core.copy()
        fg = rgb_f.copy()
        for _ in range(5):
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                sk = np.roll(np.roll(known, dy, axis=0), dx, axis=1)
                sr = np.roll(np.roll(fg, dy, axis=0), dx, axis=1)
                fill = (~known) & outer_rim & sk
                if np.any(fill):
                    fg[fill] = sr[fill]
                    known |= fill
        fg_lum = fg.mean(axis=2)
        obs_lum = rgb_f.mean(axis=2)
        # Only pull pure white fringe toward clean interior color (preserves soft glow like c023_01/c090_02!)
        fringe = outer_rim & known & (obs_lum > fg_lum + 18.0) & (a < 185)
        if np.any(fringe):
            arr[fringe, :3] = np.clip(fg[fringe], 0, 255).astype(np.uint8)

    arr = clean_bleed_low_alpha(arr, radius=8)
    return Image.fromarray(arr, mode="RGBA"), hits


def load_female_art_for_vid(vid, cw_orig, ch_orig):
    """Load preview_<vid>.png (or v10 special / donor clone / xm fallback tex_0)."""
    cand_paths = []
    if vid == "c066_01":
        cand_paths.append(os.path.join(CACHE_ART, "preview_c066_01_v10.png"))
    cand_paths.append(os.path.join(CACHE_ART, f"preview_{vid}.png"))
    dv = resolve_donor_vid(vid)
    if dv:
        cand_paths.append(os.path.join(CACHE_ART, f"preview_{dv}.png"))
    for p in cand_paths:
        if os.path.exists(p):
            return Image.open(p).convert("RGBA"), p

    # Fallback (e.g. `xm*` puppets without preview cache): read from current game or backup tex_0
    for fp in (os.path.join(BACKUP, f"{vid}.pck"), os.path.join(GAME, f"{vid}.pck")):
        if not os.path.exists(fp):
            continue
        _, ents = read_pck_entries(fp)
        tex = next((Image.open(io.BytesIO(e["data"])).convert("RGBA") for e in ents if e["data"][:4] == b"\x89PNG"), None)
        if tex is not None:
            t_arr = np.array(tex)
            if tex.size == (1024, 1024):
                t_arr[:, 854:, 3] = 0
            return Image.fromarray(t_arr, mode="RGBA").resize((cw_orig, ch_orig), Image.Resampling.LANCZOS), fp
    raise FileNotFoundError(f"No female artwork found for {vid}")


def load_or_extract_timeline(vid, orig_pck_path, t_ents, is_chibi=False):
    """Load cached `.orig` WebGL trajectory (`tl5b_<vid>.npz`), or extract cleanly via `l2d_runtime`."""
    tl_npz_p = os.path.join(TL5_CACHE, f"tl5b_{vid}.npz")
    tl_json_p = os.path.join(TL5_CACHE, f"tl5b_{vid}.json")
    if os.path.exists(tl_npz_p) and os.path.exists(tl_json_p):
        meta = json.load(open(tl_json_p, encoding="utf-8"))
        npz = dict(np.load(tl_npz_p))
        return meta, npz

    # Fallback: extract directly via headless Cubism 2.1 runtime (`l2d_runtime.py`)
    import l2d_runtime as R
    assets = R.load_pck_assets(orig_pck_path)
    mtns = [R.parse_mtn(m) for m in assets["mtns"]]
    n_slots = max(1, len(mtns))
    if n_slots == 1:
        slot_knots = [45]
    elif n_slots == 2:
        slot_knots = [41, 27]
    elif n_slots == 3:
        slot_knots = [39, 25, 20]
    else:
        per = max(12, 96 // n_slots)
        slot_knots = [max(24, 104 - per * (n_slots - 1))] + [per] * (n_slots - 1)

    s = R.L2DSession()
    try:
        info = s.load(assets, scale=0.25)
        cw, ch = int(info["cw"]), int(info["ch"])
        d_rest = s.drawables_at({}, None)
        poses = []
        slot_ranges = []
        cur_k = 1
        for si in range(n_slots):
            nk = slot_knots[min(si, len(slot_knots) - 1)]
            mt = mtns[si] if si < len(mtns) else (30.0, {}, {})
            nf = R.mtn_num_frames(mt)
            dur_f = max(24, int(round(nf * 30.0 / max(10.0, mt[0]))))
            slot_ranges.append({"start": cur_k, "count": nk, "dur_frames": dur_f})
            cur_k += nk
            for k in range(nk):
                f = int(round(k * (nf - 1) / max(1, nk - 1)))
                vals, pv = R.mtn_pose_at(mt, f)
                poses.append({"vals": vals, "parts": pv})
        rendered = s.render_many(poses, want_pts=True)
    finally:
        s.close()

    CELL = 16
    GW = max(8, int(math.ceil(cw / float(CELL))))
    GH = max(8, int(math.ceil(ch / float(CELL))))
    K = 1 + len(rendered)
    disp_sum = np.zeros((K, GH, GW, 2), dtype=np.float32)
    wgt_sum = np.zeros((K, GH, GW), dtype=np.float32)
    gx_c = (np.arange(GW, dtype=np.float32) + 0.5) * CELL
    gy_c = (np.arange(GH, dtype=np.float32) + 0.5) * CELL

    rig_p = os.path.join(V31_CACHE, f"cubism21_v31_{vid}.json")
    tris_by_idx = {}
    if os.path.exists(rig_p):
        rig = json.load(open(rig_p, encoding="utf-8"))
        for rm in rig.get("meshes", []):
            tris_by_idx[int(rm["idx"])] = rm.get("tris", [])

    for mi, d0 in enumerate(d_rest):
        tris = tris_by_idx.get(int(d0["idx"]), [])
        if len(tris) < 3 or d0.get("op", 1.0) <= 0.03:
            continue
        mid_u = d0["id"].upper()
        p0 = np.array(d0["pts"], dtype=np.float32).reshape(-1, 2)
        bw, bh = float(p0[:, 0].max() - p0[:, 0].min()), float(p0[:, 1].max() - p0[:, 1].min())
        if bw < 6 or bh < 6:
            continue
        if any(t in mid_u for t in ("EYE", "MOUTH", "LIP", "BROW", "BLOW", "TEETH", "TONGUE")) and bw < 240 and bh < 220:
            continue
        if any(t in mid_u for t in ("SHADOW", "SHADE_BG", "HIT_EFF", "SLASH", "FLASH")):
            continue
        w_mesh = math.sqrt(max(100.0, bw * bh))
        for t in range(0, len(tris), 3):
            i0, i1, i2 = tris[t], tris[t + 1], tris[t + 2]
            x0, y0 = p0[i0]; x1, y1 = p0[i1]; x2, y2 = p0[i2]
            c0 = max(0, int(math.floor(min(x0, x1, x2) / CELL)))
            c1 = min(GW - 1, int(math.floor(max(x0, x1, x2) / CELL)))
            r0 = max(0, int(math.floor(min(y0, y1, y2) / CELL)))
            r1 = min(GH - 1, int(math.floor(max(y0, y1, y2) / CELL)))
            if c0 > c1 or r0 > r1:
                continue
            den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
            if abs(den) < 1.0:
                continue
            gx, gy = np.meshgrid(gx_c[c0:c1 + 1], gy_c[r0:r1 + 1])
            b0 = ((y1 - y2) * (gx - x2) + (x2 - x1) * (gy - y2)) / den
            b1 = ((y2 - y0) * (gx - x2) + (x0 - x2) * (gy - y2)) / den
            b2 = 1.0 - b0 - b1
            ins = (b0 >= -0.08) & (b1 >= -0.08) & (b2 >= -0.08)
            if not np.any(ins):
                continue
            ry, rx = np.where(ins)
            bw0, bw1, bw2 = b0[ry, rx], b1[ry, rx], b2[ry, rx]
            gy_i, gx_i = ry + r0, rx + c0
            wgt_sum[0, gy_i, gx_i] += w_mesh
            for k in range(1, K):
                dk = rendered[k - 1][1]
                if mi >= len(dk):
                    continue
                pk = dk[mi]["pts"]
                if not pk or len(pk) != len(d0["pts"]):
                    continue
                dx0, dy0 = pk[i0 * 2] - x0, pk[i0 * 2 + 1] - y0
                dx1, dy1 = pk[i1 * 2] - x1, pk[i1 * 2 + 1] - y1
                dx2, dy2 = pk[i2 * 2] - x2, pk[i2 * 2 + 1] - y2
                disp_sum[k, gy_i, gx_i, 0] += (bw0 * dx0 + bw1 * dx1 + bw2 * dx2) * w_mesh
                disp_sum[k, gy_i, gx_i, 1] += (bw0 * dy0 + bw1 * dy1 + bw2 * dy2) * w_mesh
                wgt_sum[k, gy_i, gx_i] += w_mesh

    has_obs = wgt_sum > 1e-4
    disp_grid = np.zeros_like(disp_sum)
    disp_grid[has_obs] = disp_sum[has_obs] / wgt_sum[has_obs][..., None]
    meta = {"vid": vid, "cw": cw, "ch": ch, "cell": CELL, "gw": GW, "gh": GH, "K": K, "slots": slot_ranges}
    return meta, {"disp_grid": disp_grid, "obs_mask": has_obs[0]}


def refine_female_landmarks(world_rgba, landmarks, orig_head=None, is_spa=False, is_chibi=False):
    """Refine head center X and narrowest neck Y on the female silhouette near orig head X."""
    cw, ch = world_rgba.size
    arr = np.array(world_rgba)
    fg = arr[:, :, 3] > 20
    bx0, by0 = int(landmarks["bx0"]), int(landmarks["by0"])
    bx1, by1 = int(landmarks["bx1"]), int(landmarks["by1"])
    crop_w = max(32.0, float(landmarks["crop_w"]))
    crop_h = max(32.0, float(landmarks["crop_h"]))

    if orig_head is not None:
        ohcx, oychin, ocw, och = orig_head
        hcx = float(np.clip(ohcx * (cw / max(1.0, float(ocw))), bx0 + 0.15 * crop_w, bx1 - 0.15 * crop_w))
        ychin_est = oychin * (ch / max(1.0, float(och)))
    else:
        hcx = float(landmarks["head_cx"])
        ychin_est = by0 + (0.45 if is_chibi else (0.42 if is_spa else 0.18)) * crop_h

    y_lo = max(by0 + 14, int(ychin_est - 0.04 * crop_h))
    y_hi = min(by1 - 16, int(ychin_est + 0.07 * crop_h))
    if y_hi <= y_lo + 4:
        y_lo = int(by0 + (0.34 if is_chibi else (0.30 if is_spa else 0.12)) * crop_h)
        y_hi = int(by0 + (0.56 if is_chibi else (0.52 if is_spa else 0.25)) * crop_h)

    x_lo = max(0, int(hcx - 0.13 * crop_w))
    x_hi = min(cw, int(hcx + 0.13 * crop_w))
    best_yn = int(round(0.5 * (y_lo + y_hi)))
    best_wn = 1e9
    for yy in range(y_lo, max(y_lo + 2, y_hi), 2):
        cnt = int(fg[yy, x_lo:x_hi].sum())
        if cnt >= 6 and cnt < best_wn:
            best_wn = cnt
            best_yn = yy

    landmarks["head_cx"] = float(hcx)
    landmarks["y_neck"] = float(best_yn)
    return landmarks


def _fit_so2_2d(p_src, q_dst, weights=None):
    """Best-fit 2D proper rotation R(theta) and pivot target (p_bar, q_bar) minimizing weighted L2 error."""
    if len(p_src) < 2:
        t = (q_dst.mean(axis=0) - p_src.mean(axis=0)) if len(p_src) else np.zeros(2, dtype=np.float64)
        return 0.0, np.zeros(2, dtype=np.float64), t, np.zeros(2, dtype=np.float64)
    w = np.ones(len(p_src), dtype=np.float64) if weights is None else np.maximum(weights.astype(np.float64), 1e-4)
    w /= w.sum()
    p_bar = (p_src.astype(np.float64) * w[:, None]).sum(axis=0)
    q_bar = (q_dst.astype(np.float64) * w[:, None]).sum(axis=0)
    dp = p_src.astype(np.float64) - p_bar
    dq = q_dst.astype(np.float64) - q_bar
    c = float((w * (dp[:, 0] * dq[:, 0] + dp[:, 1] * dq[:, 1])).sum())
    s = float((w * (dp[:, 0] * dq[:, 1] - dp[:, 1] * dq[:, 0])).sum())
    theta = math.atan2(s, c) if (c * c + s * s) > 1e-8 else 0.0
    return theta, p_bar, q_bar - p_bar, q_bar


def _apply_so2(pts, theta, p_piv, q_piv):
    c, s = math.cos(theta), math.sin(theta)
    d = pts.astype(np.float64) - p_piv[None, :]
    out = np.empty((len(pts), 2), dtype=np.float32)
    out[:, 0] = q_piv[0] + d[:, 0] * c - d[:, 1] * s
    out[:, 1] = q_piv[1] + d[:, 0] * s + d[:, 1] * c
    return out


def synthesize_natural_motion_v12(
    rest_xy, tris_np, adj_list, landmarks, tl_meta, tl_npz, cw_orig, ch_orig,
    is_spa=False, is_chibi=False, is_male_mc=False
):
    """
    Fuse genuine `.orig` multi-slot motion field with:
      - Rigid `SO(2)` head+neck shield (`0.00px` internal crown/face/neck distortion)
      - Extra chest anti-stretch smoothing + subtle breathing (`0` across neck)
      - Cohesive detached floating island motion (`comp_id != main_comp`)
      - Hard Per-Triangle Jacobian SVD Gate (`sigma in [0.86, 1.14]` global,
        `[0.96, 1.04]` in head/neck/ankle zones) with local+global relaxation.
    """
    posed_orig = v5.transfer_motion_to_female_mesh(
        rest_xy, adj_list, tl_meta, tl_npz, is_spa=is_spa, is_chibi=is_chibi
    )
    K, nv, _ = posed_orig.shape
    u_orig = posed_orig - rest_xy[None, :, :]
    slots = tl_meta["slots"]

    H = max(64.0, float(landmarks["crop_h"]))
    W = max(64.0, float(landmarks["crop_w"]))
    bx0, by0 = float(landmarks["bx0"]), float(landmarks["by0"])
    head_cx = float(landmarks["head_cx"])
    y_neck = float(landmarks["y_neck"])
    comp_id = landmarks["comp_id"]
    main_comp = int(landmarks["main_comp"])
    is_main = (comp_id == main_comp)
    is_main_f = is_main.astype(np.float32)

    fy = np.clip((rest_xy[:, 1] - by0) / H, 0.0, 1.0)
    # 1. Head + Neck Rigid SO(2) Shield weight (1.000 from crown down to neck base, 0.068*H smooth shoulder blend)
    head_rx = max(36.0, (0.34 if is_chibi else 0.21) * W)
    dx_h = (rest_xy[:, 0] - head_cx) / head_rx
    dy_below_neck = np.maximum(0.0, rest_xy[:, 1] - (y_neck + 0.010 * H))
    rad_shield = np.hypot(np.maximum(0.0, np.abs(dx_h) - 0.78) / 0.38, dy_below_neck / (0.068 * H))
    w_s_raw = np.clip(1.0 - rad_shield, 0.0, 1.0)
    w_shield = (w_s_raw * w_s_raw * (3.0 - 2.0 * w_s_raw)) * is_main_f

    # 2. Chest Anti-Stretch Shield: deep-smooth `.orig` motion over bust so crossing male arms
    # NEVER shear breasts, while global torso sway/lunge & subtle breathing pass through cleanly!
    u_smooth16 = u_orig.copy()
    for _ in range(16):
        u_nx = u_smooth16.copy()
        for vi in range(nv):
            nb = adj_list[vi]
            if len(nb) > 0:
                u_nx[:, vi] = 0.50 * u_smooth16[:, vi] + 0.50 * np.mean(u_smooth16[:, nb], axis=1)
        u_smooth16 = u_nx

    bust_cy = (y_neck + 0.125 * H) if not is_spa else (y_neck + 0.175 * H)
    w_bust = (
        np.exp(-0.5 * ((rest_xy[:, 1] - bust_cy) / (0.068 * H)) ** 2)
        * np.exp(-0.5 * ((rest_xy[:, 0] - head_cx) / (0.17 * W)) ** 2)
        * (1.0 - w_shield)
        * is_main_f
    ).astype(np.float32)
    if is_male_mc or is_chibi:
        w_bust[:] = 0.0

    # Gentle integral chest breathing added safely inside w_bust
    u_combined = u_orig * (1.0 - w_bust[None, :, None]) + u_smooth16 * w_bust[None, :, None]
    for si, s in enumerate(slots):
        st, cnt = int(s["start"]), int(s["count"])
        for i in range(cnt):
            k = st + i
            t = i / max(1.0, float(cnt - 1))
            b_wave = 0.5 - 0.5 * math.cos(2.0 * math.pi * t - 0.4)
            u_combined[k, :, 1] += (-0.0032 * H * b_wave) * w_bust

    # 3. Extract smooth SO(2) trajectories for Head+Neck Shield (`w_shield > 0.72`) and Main Body
    head_idx = np.nonzero(w_shield > 0.72)[0]
    if len(head_idx) < 4:
        head_idx = np.nonzero(is_main & (fy <= 0.25))[0]
    main_idx = np.nonzero(is_main)[0]

    head_thetas = np.zeros(K, dtype=np.float64)
    head_pbar = np.zeros((K, 2), dtype=np.float64)
    head_qbar = np.zeros((K, 2), dtype=np.float64)
    body_thetas = np.zeros(K, dtype=np.float64)
    body_pbar = np.zeros((K, 2), dtype=np.float64)
    body_qbar = np.zeros((K, 2), dtype=np.float64)

    p_head_src = rest_xy[head_idx] if len(head_idx) else rest_xy[:4]
    w_head_pts = w_shield[head_idx] if len(head_idx) else None
    p_body_src = rest_xy[main_idx] if len(main_idx) else rest_xy

    max_head_rad = math.radians(10.0)
    for k in range(1, K):
        q_h = p_head_src + (u_orig[k, head_idx] if len(head_idx) else u_orig[k, :4])
        th_h, pb_h, _, qb_h = _fit_so2_2d(p_head_src, q_h, w_head_pts)
        head_thetas[k] = float(np.clip(th_h, -max_head_rad, max_head_rad))
        head_pbar[k] = pb_h
        head_qbar[k] = qb_h

        q_b = p_body_src + (u_combined[k, main_idx] if len(main_idx) else u_combined[k])
        th_b, pb_b, _, qb_b = _fit_so2_2d(p_body_src, q_b)
        body_thetas[k] = float(np.clip(th_b, -math.radians(16.0), math.radians(16.0)))
        body_pbar[k] = pb_b
        body_qbar[k] = qb_b

    # Light temporal 3-tap filter inside each motion slot to remove high-freq `.orig` head jitter
    for s in slots:
        st, cnt = int(s["start"]), int(s["count"])
        if cnt >= 4:
            th_s = head_thetas[st:st + cnt].copy()
            qb_s = head_qbar[st:st + cnt].copy()
            for i in range(1, cnt - 1):
                head_thetas[st + i] = 0.25 * th_s[i - 1] + 0.5 * th_s[i] + 0.25 * th_s[i + 1]
                head_qbar[st + i] = 0.25 * qb_s[i - 1] + 0.5 * qb_s[i] + 0.25 * qb_s[i + 1]

    # 4. Assemble candidate frames & enforce Hard Per-Triangle Jacobian SVD Gate
    # Core rigid head+neck triangles (`all verts w_shield >= 0.995`) and static ankle base
    tri_hn = (
        (w_shield[tris_np[:, 0]] >= 0.995)
        & (w_shield[tris_np[:, 1]] >= 0.995)
        & (w_shield[tris_np[:, 2]] >= 0.995)
    )
    tri_ankle = (
        (fy[tris_np[:, 0]] > 0.91)
        & (fy[tris_np[:, 1]] > 0.91)
        & (fy[tris_np[:, 2]] > 0.91)
        & is_main[tris_np[:, 0]]
    )

    # Precompute per-island cohesive rigid fallback for detached islands (`comp_id != main_comp`)
    other_cids = [cid for cid in set(comp_id.tolist()) if cid != main_comp]
    isl_idx_map = {cid: np.nonzero(comp_id == cid)[0] for cid in other_cids}
    slot_starts = {int(s["start"]) for s in slots}
    p_neck_piv = np.array([head_cx, y_neck], dtype=np.float64)

    posed = np.zeros((K, nv, 2), dtype=np.float32)
    posed[0] = rest_xy
    locked_head = (w_shield >= 0.995)

    def _svd_ok(p_test, prev_test=None):
        det_j, s_min, s_max = v11.compute_mesh_jacobian_singular_values(rest_xy, p_test, tris_np)
        bad_g = (det_j <= 0.35) | (s_min < 0.865) | (s_max > 1.135)
        bad_hn = tri_hn & ((s_min < 0.962) | (s_max > 1.038))
        bad_ank = tri_ankle & ((s_min < 0.962) | (s_max > 1.038))
        bad = bad_g | bad_hn | bad_ank
        worst_s0, worst_s1, min_d = float(s_min.min()), float(s_max.max()), float(det_j.min())
        if prev_test is not None:
            mid = 0.5 * (p_test + prev_test)
            dm, sm0, sm1 = v11.compute_mesh_jacobian_singular_values(rest_xy, mid, tris_np)
            bad |= (dm <= 0.35) | (sm0 < 0.865) | (sm1 > 1.135)
            bad |= tri_hn & ((sm0 < 0.962) | (sm1 > 1.038))
            bad |= tri_ankle & ((sm0 < 0.962) | (sm1 > 1.038))
            worst_s0 = min(worst_s0, float(sm0.min()))
            worst_s1 = max(worst_s1, float(sm1.max()))
            min_d = min(min_d, float(dm.min()))
        return bad, worst_s0, worst_s1, min_d

    def _build_head_anchored_ref(k, head_rel_scale=1.0):
        # Neck pivot under body SO(2) vs orig head SO(2): keep neck shift <= 0.011*H & extra angle <= 7.5 deg
        q_neck_body = _apply_so2(p_neck_piv[None, :], body_thetas[k], body_pbar[k], body_qbar[k])[0].astype(np.float64)
        q_neck_orig = _apply_so2(p_neck_piv[None, :], head_thetas[k], head_pbar[k], head_qbar[k])[0].astype(np.float64)
        d_neck = q_neck_orig - q_neck_body
        max_dn = 0.011 * H
        dn_norm = float(math.hypot(d_neck[0], d_neck[1]))
        if dn_norm > max_dn:
            d_neck = d_neck * (max_dn / dn_norm)
        d_ang = float(np.clip(head_thetas[k] - body_thetas[k], -math.radians(7.5), math.radians(7.5)))
        th_h_k = body_thetas[k] + d_ang * head_rel_scale
        q_h_k = q_neck_body + d_neck * head_rel_scale
        p_head_k = _apply_so2(rest_xy, th_h_k, p_neck_piv, q_h_k)
        p_body_k = _apply_so2(rest_xy, body_thetas[k], body_pbar[k], body_qbar[k])
        p_isl = p_body_k.copy()
        for cid, idxs in isl_idx_map.items():
            if len(idxs) >= 2:
                th_i, pb_i, _, qb_i = _fit_so2_2d(rest_xy[idxs], rest_xy[idxs] + u_orig[k, idxs])
                p_isl[idxs] = _apply_so2(rest_xy[idxs], th_i, pb_i, qb_i)
            else:
                p_isl[idxs] = rest_xy[idxs] + u_orig[k, idxs]
        return p_head_k, p_body_k, w_shield[:, None] * p_head_k + (1.0 - w_shield[:, None]) * p_isl

    for k in range(1, K):
        p_head_k, p_body_k, p_ref_k = _build_head_anchored_ref(k, head_rel_scale=1.0)
        p_raw_k = rest_xy + u_combined[k]
        p_cur = w_shield[:, None] * p_head_k + (1.0 - w_shield[:, None]) * p_raw_k

        # Only check midpoints strictly inside continuous slots (skip slot switch jumps!)
        prev_for_mid = None if (k <= 1 or k in slot_starts) else posed[k - 1]

        # Phase A: Localized vertex-neighborhood SVD relaxation (preserves full `.orig` dynamic range everywhere else!)
        for _ in range(16):
            bad_tris, _, _, _ = _svd_ok(p_cur, prev_test=prev_for_mid)
            if not np.any(bad_tris):
                break
            bad_verts = np.zeros(nv, dtype=bool)
            b_idx = np.nonzero(bad_tris)[0]
            bad_verts[tris_np[b_idx].ravel()] = True
            ring = bad_verts.copy()
            for vi in np.nonzero(bad_verts)[0]:
                ring[adj_list[vi]] = True
            ring &= ~locked_head
            if not np.any(ring):
                break
            p_next = p_cur.copy()
            for vi in np.nonzero(ring)[0]:
                nb = adj_list[vi]
                if len(nb) > 0:
                    ex_mean = np.mean(p_cur[nb] - p_ref_k[nb], axis=0)
                    ex_cur = p_cur[vi] - p_ref_k[vi]
                    p_next[vi] = p_ref_k[vi] + (0.40 * ex_cur + 0.30 * ex_mean)
                else:
                    p_next[vi] = p_ref_k[vi] + 0.60 * (p_cur[vi] - p_ref_k[vi])
            p_cur = p_next

        # Phase B: Hard safety-net global damping: first damp `nr_excess` toward `p_ref_k`,
        # then if neck/head or mid-transition ever still violates, damp head relative motion toward `p_body_k` (pure SO(2))!
        bad_tris, _, _, _ = _svd_ok(p_cur, prev_test=prev_for_mid)
        if np.any(bad_tris):
            nr_excess = p_cur - p_ref_k
            solved = False
            for alpha in (0.75, 0.55, 0.35, 0.18, 0.08, 0.0):
                cand = p_ref_k + alpha * nr_excess
                b_chk, _, _, _ = _svd_ok(cand, prev_test=prev_for_mid)
                if not np.any(b_chk):
                    p_cur = cand
                    solved = True
                    break
            if not solved:
                for h_sc in (0.70, 0.45, 0.25, 0.10, 0.0):
                    _, _, p_ref_h = _build_head_anchored_ref(k, head_rel_scale=h_sc)
                    b_chk, _, _, _ = _svd_ok(p_ref_h, prev_test=prev_for_mid)
                    if not np.any(b_chk):
                        p_cur = p_ref_h
                        solved = True
                        break
                if not solved:
                    # Pure continuous SO(2) per island + rigid p_body_k — guaranteed sigma==1.000 everywhere on current frame;
                    # if cross-frame mid caused failure, keep prev frame's pure body rotation interpolated cleanly!
                    p_cur = p_body_k

        # Rigid viewport safety clamp (shifts all vertices equally -> preserves SVD 100.0%!)
        over_b = float(p_cur[:, 1].max()) - (float(ch_orig) - 6.0)
        if over_b > 0.0:
            p_cur[:, 1] -= over_b
        over_t = 6.0 - float(p_cur[:, 1].min())
        if over_t > 0.0:
            p_cur[:, 1] += over_t
        over_r = float(p_cur[:, 0].max()) - (float(cw_orig) - 6.0)
        if over_r > 0.0:
            p_cur[:, 0] -= over_r
        over_l = 6.0 - float(p_cur[:, 0].min())
        if over_l > 0.0:
            p_cur[:, 0] += over_l

        posed[k] = p_cur

    if slots and not is_chibi:
        s0 = slots[0]
        if s0["count"] >= 2:
            posed[s0["start"] + s0["count"] - 1] = posed[s0["start"]]
    posed[0] = rest_xy

    # Compute exact worst-case SVD metrics across ALL knots AND continuous within-slot midpoints!
    min_s, max_s, min_det = 1.0, 1.0, 1.0
    hn_min_s, hn_max_s = 1.0, 1.0
    for k in range(1, K):
        d_k, s0_k, s1_k = v11.compute_mesh_jacobian_singular_values(rest_xy, posed[k], tris_np)
        min_s = min(min_s, float(s0_k.min()))
        max_s = max(max_s, float(s1_k.max()))
        min_det = min(min_det, float(d_k.min()))
        if np.any(tri_hn):
            hn_min_s = min(hn_min_s, float(s0_k[tri_hn].min()))
            hn_max_s = max(hn_max_s, float(s1_k[tri_hn].max()))
        if k + 1 < K and (k + 1) not in slot_starts:
            mid = 0.5 * (posed[k] + posed[k + 1])
            d_m, s0_m, s1_m = v11.compute_mesh_jacobian_singular_values(rest_xy, mid, tris_np)
            min_s = min(min_s, float(s0_m.min()))
            max_s = max(max_s, float(s1_m.max()))
            min_det = min(min_det, float(d_m.min()))
            if np.any(tri_hn):
                hn_min_s = min(hn_min_s, float(s0_m[tri_hn].min()))
                hn_max_s = max(hn_max_s, float(s1_m[tri_hn].max()))

    motion_ptp = float(np.percentile(np.hypot(posed[1:, :, 0] - rest_xy[None, :, 0], posed[1:, :, 1] - rest_xy[None, :, 1]), 98)) if K > 1 else 0.0
    svd_stats = {
        "sigma_min": round(min_s, 4),
        "sigma_max": round(max_s, 4),
        "det_min": round(min_det, 4),
        "head_neck_sigma_min": round(hn_min_s, 4),
        "head_neck_sigma_max": round(hn_max_s, 4),
        "motion_ptp_px": round(motion_ptp, 2),
        "head_max_deg": round(float(np.degrees(np.max(np.abs(head_thetas)))), 2),
    }
    return posed, svd_stats


def build_v12(vid, out_dir, is_spa=None, is_chibi=None, save_clean_art=True):
    """Build complete Natural Zero-Slice Live2D v12 `.pck` + metadata into `out_dir`."""
    t0 = time.time()
    os.makedirs(out_dir, exist_ok=True)
    if is_spa is None:
        is_spa = vid.startswith(("sc", "sm"))
    if is_chibi is None:
        is_chibi = vid.startswith(("xc", "xm"))

    orig_pck = resolve_template_pck(vid)
    head8, t_ents = read_pck_entries(orig_pck)
    orig_moc = next((e["data"] for e in t_ents if e["data"][:3] == b"moc"), None)
    cw_orig, ch_orig = 960, 1600
    if orig_moc and len(orig_moc) > 64:
        eof_idx = orig_moc.rfind(b"\x88\x88\x88\x88")
        if eof_idx >= 8:
            cw_m, ch_m = struct.unpack_from(">ii", orig_moc, eof_idx - 8)
            if 256 <= cw_m <= 4096 and 256 <= ch_m <= 4096:
                cw_orig, ch_orig = int(cw_m), int(ch_m)

    raw_art, art_src = load_female_art_for_vid(vid, cw_orig, ch_orig)
    protect_boxes, orig_head, rig_path = detect_eye_protect_boxes(vid)
    orig_empty_mask = compute_orig_empty_mask(rig_path, orig_pck, cw_orig, ch_orig)
    clean_art, pocket_hits = clean_female_art_v12(
        raw_art, cw_orig, ch_orig, protect_boxes=protect_boxes, orig_empty_mask=orig_empty_mask, is_spa=is_spa
    )
    clean_art_p = os.path.join(out_dir, "clean_art_v12.png")
    if save_clean_art:
        clean_art.save(clean_art_p, "PNG", compress_level=2)

    tl_meta, tl_npz = load_or_extract_timeline(vid, orig_pck, t_ents, is_chibi=is_chibi)
    total_K = int(tl_meta["K"])
    slots = tl_meta["slots"]

    rest_xy, uvs_xy, tris_np, adj_list, atlas_2048, landmarks = v11.build_uncut_2048_mesh_and_atlas(
        clean_art, is_spa=is_spa, is_chibi=is_chibi
    )
    landmarks = refine_female_landmarks(clean_art, landmarks, orig_head=orig_head, is_spa=is_spa, is_chibi=is_chibi)

    posed_kfs, svd_stats = synthesize_natural_motion_v12(
        rest_xy, tris_np, adj_list, landmarks, tl_meta, tl_npz, cw_orig, ch_orig,
        is_spa=is_spa, is_chibi=is_chibi, is_male_mc=False,
    )

    drawables_spec = [{
        "name": "D_BODY3",
        "draw_order": 500,
        "opt_flag": 0x20,
        "tris": tris_np,
        "uvs": uvs_xy,
        "kfs": posed_kfs,
    }]
    fx_specs = v11.build_procedural_fx_drawables(
        landmarks, slots, total_K, cw_orig, ch_orig, is_spa=is_spa, is_chibi=is_chibi
    )
    drawables_spec.extend(fx_specs)

    moc_bytes = v11.compile_zeroslice_v11_moc(WS + r"\dc_client_files\com.NextFloor.DestinyChild\files", cw_orig, ch_orig, drawables_spec, total_K)

    tex_buf = io.BytesIO()
    atlas_2048.save(tex_buf, "PNG", compress_level=3)
    tex_bytes = tex_buf.getvalue()
    tiny_buf = io.BytesIO()
    Image.new("RGBA", (4, 4), (0, 0, 0, 0)).save(tiny_buf, "PNG")
    tiny_png = tiny_buf.getvalue()

    new_ents = []
    seen_png = False
    mtn_idx = 0
    for e in t_ents:
        d, hb = e["data"], e["hash_bytes"]
        if d[:3] == b"moc":
            new_ents.append({"hash_bytes": hb, "data": moc_bytes})
        elif d[:4] == b"\x89PNG":
            new_ents.append({"hash_bytes": hb, "data": tex_bytes if not seen_png else tiny_png})
            seen_png = True
        elif d.lstrip().startswith((b"# Live2D", b"$fps=")):
            s_inf = slots[min(mtn_idx, len(slots) - 1)]
            mtn_b = v5.build_timeline_mtn_bytes(s_inf, is_loop_idle=(mtn_idx == 0 and not is_chibi))
            mtn_b = mtn_b.replace(
                b"AL2D_DC21_V5_ORIG_MOTION",
                f"AL2D_DC21_V12_NATURAL nv={len(rest_xy)} fx={len(fx_specs)} svd=[{svd_stats['sigma_min']:.3f},{svd_stats['sigma_max']:.3f}]".encode("utf-8"),
            )
            new_ents.append({"hash_bytes": hb, "data": mtn_b})
            mtn_idx += 1
        elif d.lstrip().startswith(b"{"):
            try:
                mj = json.loads(d.decode("utf-8"))
                if "model" in mj:
                    if "textures" in mj and len(mj["textures"]) > 1:
                        mj["textures"] = [mj["textures"][0]]
                    mj.pop("physics", None)
                    new_ents.append({"hash_bytes": hb, "data": json.dumps(mj, indent=2).encode("utf-8")})
                elif "physics_hair" in mj:
                    new_ents.append({"hash_bytes": hb, "data": b'{"type":"Live2D Physics","physics_hair":[]}'})
                else:
                    new_ents.append({"hash_bytes": hb, "data": d})
            except Exception:
                new_ents.append({"hash_bytes": hb, "data": d})
        else:
            new_ents.append({"hash_bytes": hb, "data": d})

    out_pck = os.path.join(out_dir, f"{vid}.pck")
    pck_bytes = pack_pck_uncompressed(head8, new_ents)
    with open(out_pck + ".tmp", "wb") as f:
        f.write(pck_bytes)
    os.replace(out_pck + ".tmp", out_pck)

    meta = {
        "vid": vid,
        "out_pck": out_pck,
        "orig_pck": orig_pck,
        "art_src": art_src,
        "clean_art": clean_art_p if save_clean_art else None,
        "cw": cw_orig,
        "ch": ch_orig,
        "is_spa": bool(is_spa),
        "is_chibi": bool(is_chibi),
        "nv": int(len(rest_xy)),
        "nt": int(len(tris_np)),
        "K": total_K,
        "slots": slots,
        "n_mtns": mtn_idx,
        "fx_layers": int(len(fx_specs)),
        "white_pockets_punched": len(pocket_hits),
        "white_pocket_hits": pocket_hits,
        "eye_protect_boxes": [list(b) for b in protect_boxes],
        "head_cx": round(float(landmarks["head_cx"]), 1),
        "y_neck": round(float(landmarks["y_neck"]), 1),
        "elapsed_s": round(time.time() - t0, 2),
        **svd_stats,
    }
    json.dump(meta, open(os.path.join(out_dir, "build_meta_v12.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return meta


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("vid")
    ap.add_argument("--out", default=None)
    ap.add_argument("--spa", action="store_true")
    ap.add_argument("--chibi", action="store_true")
    args = ap.parse_args()
    out_d = args.out or os.path.join(ROOT, "staging", args.vid)
    m = build_v12(
        args.vid,
        out_d,
        is_spa=True if args.spa else None,
        is_chibi=True if args.chibi else None,
    )
    print(json.dumps(m, ensure_ascii=False, indent=2))
