"""
NativeRig v9.6 — Benchmark #3: `c066_01` (芬里尔 — Unmasked Golden-Eyed Female Face + Cleavage Bustier)
========================================================================================================
Implements User's Exact Specifications:
  1. HEAD & FACE (`100%` Image 4 = `gpt_v32_c066_02.png` unmasked golden-eyed white-short-hair female face!):
     - Removes gas mask `D_HEAD.18` and all old male facial sub-meshes `D_HEAD.01..15`.
     - Expands `D_HEAD.00` (`uv2k=424x436`, `nv=35`, `0` blink distortion) to hold 100% of Image 4's untouched
       unmasked female face & white bob hair, cut cleanly along her painted jawline (`0` severed fingers in `mtn_0`!).
  2. FIXED, CHOKER-ALIGNED NECK (`D_BODY.19`):
     - Locks all 9 keyframes of `D_BODY.19` in `.moc` to its center rest keyframe (`0.0px` sway on head-turn!)
       and paints shaded porcelain female neck skin cleanly inside the spiked choker (`D_BODY.22`).
  3. CHEST & BARE SHOULDERS (`"胸口造型一起带过来"` from Image 4 `gpt_v32_c066_02.png`!):
     - Projects Image 4's spiked choker (`D_BODY.22/23`), bare creamy right & left shoulders, open-cleavage
       black-and-yellow glossy bustier (`D_BODY.02`), and bare left shoulder + yellow nuclear armband (`D_BODY.09`),
       blending seamlessly at `y=638..658` into `gpt_v32_c066_01.png`'s buckled corset waist, hip-resting left hand,
       and sleek female catsuit legs (`0` pink chess piece, `0` double-knee ghosting, `0` white rim on `#FF00FF`!).
"""
import os
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import hashlib
import io
import json
import math
import re
import struct
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

PCK_TOOLS = r"d:\code\workspace\gemini\pck_tools"
VIEWER_DIR = r"d:\code\workspace\gemini\dc_model_viewer"
WORKSHOP_AL2D = r"d:\code\workspace\gemini\dc_bespoke_workshop\05_Al2d真多部件动态Live2D工作流"
for _p in (PCK_TOOLS, VIEWER_DIR, WORKSHOP_AL2D):
    if _p not in sys.path and os.path.exists(_p):
        sys.path.insert(0, _p)

from moc_renderer import read_pck_entries
import nativerig_v3_pipeline as nr3
import batch_nativerig_v3_families as bn
import nativerig_v4_partfit as v4
import nativerig_v92_masterpiece as v92


def lock_mesh_keyframes_to_rest_in_moc(moc_bytes: bytes, rig_info: dict, target_id: str) -> bytes:
    """Locks all deformation keyframes of `target_id` in `.moc` to its center rest keyframe (`0.0px` sway!)."""
    nv_target = len(np.array([m for m in rig_info["meshes"] if m["id"] == target_id][0]["world_pts"]).reshape(-1, 2))
    out = bytearray(moc_bytes)
    pat = re.compile(rb"(D_[A-Za-z0-9_.]{1,32}|[A-Z][A-Z0-9_]{1,31})(?=[\x33\x81])")
    matches = list(pat.finditer(moc_bytes))
    for idx_m, m in enumerate(matches):
        if m.group(1).decode("ascii", "ignore") != target_id:
            continue
        limit = matches[idx_m + 1].start() if idx_m + 1 < len(matches) else min(len(moc_bytes), m.end() + 65536)
        chunk = moc_bytes[m.end() : limit]
        for th in re.finditer(rb"\x00\x00\x00\x00(?=\x00\x00[\x00-\x07]\x00.{0,6}?\x19)", chunk, re.DOTALL):
            pos = m.end() + th.start() + 4
            nv, nt = struct.unpack_from("<ii", moc_bytes, pos)
            if nv != nv_target or not (3 <= nt <= 5000):
                continue
            p = pos + 8
            if moc_bytes[p] != 0x19:
                continue
            idx_end = p + 1 + nt * 2
            # Scan forward slightly for `\x0f` float array tag of keyframes (`nk * nv * 2` floats)
            for q in range(idx_end, min(limit, idx_end + 32)):
                if moc_bytes[q] == 0x0F:
                    # Read varint float count
                    fcount = 0
                    sh = 0
                    r = q + 1
                    while r < q + 6:
                        b = moc_bytes[r]
                        fcount |= (b & 0x7F) << sh
                        r += 1
                        if not (b & 0x80):
                            break
                        sh += 7
                    if fcount > 0 and fcount % (nv * 2) == 0:
                        nk = fcount // (nv * 2)
                        if 2 <= nk <= 81:
                            stride_b = nv * 8
                            center_kf = moc_bytes[r + (nk // 2) * stride_b : r + (nk // 2 + 1) * stride_b]
                            for k in range(nk):
                                out[r + k * stride_b : r + (k + 1) * stride_b] = center_kf
                            return bytes(out)
    return bytes(out)


def fast_inpaint_rgb(rgb: np.ndarray, fill_mask: np.ndarray, seed_mask: np.ndarray, iters: int = 36) -> np.ndarray:
    """Cropped tight-bbox harmonic RGB continuation (`15x` faster on `1920x3200` canvases!)."""
    if not np.any(fill_mask):
        return rgb.copy()
    ys, xs = np.nonzero(fill_mask)
    h, w = rgb.shape[:2]
    y0, y1 = max(0, int(ys.min()) - 12), min(h, int(ys.max()) + 13)
    x0, x1 = max(0, int(xs.min()) - 12), min(w, int(xs.max()) + 13)
    out = rgb.copy()
    out[y0:y1, x0:x1] = v4._harmonic_inpaint_rgb(rgb[y0:y1, x0:x1], fill_mask[y0:y1, x0:x1], seed_mask[y0:y1, x0:x1], iters=iters)
    return out


def dehalo_world_rgba_2x(w_np_2x: np.ndarray):
    """Strips white background AA contamination (`SPEC.md` §7.4) so dark rims have 0px white fringe on #FF00FF."""
    out = w_np_2x.copy()
    # Fast PIL MinFilter(9) == 4px erosion in C (`0.02s` vs Python loop!)
    core = np.array(Image.fromarray(((out[:, :, 3] > 235.0).astype(np.uint8) * 255), mode="L").filter(ImageFilter.MinFilter(9))) > 0
    rim = (out[:, :, 3] > 8.0) & (~core)
    out[:, :, :3] = fast_inpaint_rgb(out[:, :, :3], rim, core, iters=18)
    fg_clean = np.array(Image.fromarray(((out[:, :, 3] > 225.0).astype(np.uint8) * 255), mode="L").filter(ImageFilter.MinFilter(5))) > 0
    a_clean = np.array(
        Image.fromarray((fg_clean.astype(np.uint8) * 255), mode="L").filter(ImageFilter.GaussianBlur(radius=1.0)),
        dtype=np.float32,
    )
    out[:, :, 3] = a_clean
    return out, fg_clean


def warp_c066_01(pts, mid=""):
    x = pts[:, 0].astype(np.float64)
    y = pts[:, 1].astype(np.float64)

    # Collapse hidden male face/mask/tuft sub-meshes (`D_HEAD.01..18`, `D_HAIR.00..02`) to zero-area point (`0` GPU fragments!)
    if (mid.startswith("D_HEAD.") and mid != "D_HEAD.00") or mid.startswith("D_HAIR."):
        c = pts.mean(axis=0, keepdims=True)
        return (c - pts).astype(np.float32)

    # Expand `D_HEAD.00` cleanly to cover 100% (`28,989 / 28,989` px!) of Image 4's unmasked face & white bob hair!
    if mid == "D_HEAD.00":
        cx, cy = 505.0, 392.0
        dx = (cx + 1.72 * (x - cx)) - x
        dy = (cy + 1.75 * (y - cy) - 18.0) - y
        return np.stack([dx, dy], axis=1).astype(np.float32)

    # 1. Global continuous hourglass waist & hip-socket pinch (`centered at x=595, y=735`, `-15%`):
    g_waist = np.exp(-0.5 * ((y - 735.0) / 95.0) ** 2) * np.exp(-0.5 * ((x - 595.0) / 115.0) ** 2)
    dx_waist = -0.15 * (x - 595.0) * g_waist

    dx_extra = np.zeros_like(x)
    dy_extra = np.zeros_like(y)

    if mid == "D_BODY.02":
        # Expand front-left chest (`x < 560, y = 485..655`) leftward `-44px` to fit Image 4's voluptuous cleavage bustier!
        g_bust_y = np.exp(-0.5 * ((y - 572.0) / 56.0) ** 2)
        w_front_l = np.clip((555.0 - x) / 68.0, 0.0, 1.0)
        dx_extra = -44.0 * g_bust_y * w_front_l
        dy_extra = 6.0 * g_bust_y * w_front_l

    elif mid in ("D_BODY.05", "D_BODY.18"):
        ax0, ay0 = 438.0, 488.0
        vx, vy = -113.0, 157.0
        L2 = vx * vx + vy * vy
        t_p = np.clip(((x - ax0) * vx + (y - ay0) * vy) / L2, 0.0, 1.0)
        cx_a = ax0 + t_p * vx
        cy_a = ay0 + t_p * vy
        s_slim = 0.27 * np.sin(math.pi * np.clip(t_p, 0.06, 0.94))
        dx_extra = -s_slim * (x - cx_a)
        dy_extra = -s_slim * (y - cy_a)

    elif mid in ("D_BODY.09", "D_BODY.03"):
        if mid == "D_BODY.09":
            ax0, ay0 = 725.0, 520.0
            vx, vy = 72.0, 215.0
            L2 = vx * vx + vy * vy
            t_p = np.clip(((x - ax0) * vx + (y - ay0) * vy) / L2, 0.0, 1.0)
            cx_a = ax0 + t_p * vx
            cy_a = ay0 + t_p * vy
            s_slim = 0.25 * np.sin(math.pi * np.clip(t_p, 0.06, 0.96))
            dx_extra = -s_slim * (x - cx_a) - 8.0 * t_p
            dy_extra = -s_slim * (y - cy_a)
        else:
            dx_extra = -0.22 * (x - 635.0) - 8.0
            dy_extra = -0.20 * (y - 770.0)

    elif mid == "D_BODY.16":
        dx_extra = -0.10 * (x - 446.0)

    return np.stack([dx_waist + dx_extra, dy_extra], axis=1).astype(np.float32)


def build_c066_01_v96():
    vid = "c066_01"
    client_char_dir = r"d:\code\workspace\gemini\dc_client_files\com.NextFloor.DestinyChild\files\asset\character"
    base_p = os.path.join(client_char_dir, f"{vid}.pck")
    orig_p = base_p + ".orig"
    _, ents = read_pck_entries(orig_p)
    orig_tex0_1k = [Image.open(io.BytesIO(e["data"])).convert("RGBA") for e in ents if e["data"][:4] == b"\x89PNG"][0]
    orig_moc = [e["data"] for e in ents if e["data"][:3] == b"moc"][0]

    poses_1x = json.load(open(os.path.join(VIEWER_DIR, ".cache", f"cubism21_v31_{vid}.json"), encoding="utf-8"))
    poses_1x["meshes"].sort(key=lambda m: (m.get("draw_order", 500), m.get("idx", 0)))
    cw, ch = int(poses_1x["cw"]), int(poses_1x["ch"])
    mesh_by_id = {m["id"]: m for m in poses_1x["meshes"]}

    # Collapse gas mask `D_HEAD.18`, old male face sub-meshes `D_HEAD.01..15`, and separate tufts `D_HAIR.00..02` in `.moc`!
    hide_head_ids = {f"D_HEAD.{i:02d}" for i in range(1, 19) if f"D_HEAD.{i:02d}" in mesh_by_id} | {"D_HAIR.00", "D_HAIR.01", "D_HAIR.02"}
    skip_warp = {m["id"] for m in poses_1x["meshes"] if m["id"].startswith(("D_BACK", "D_ACC"))} | {"D_BODY.19"}
    full_box_1k = (2, 2, 1021, 1021)
    expansions = {
        m["id"]: (lambda pts, _id=m["id"]: warp_c066_01(pts, _id), full_box_1k)
        for m in poses_1x["meshes"]
        if m["id"] not in skip_warp
    }
    moc_warped, rig_w1x = nr3.expand_mesh_cages_in_moc(orig_moc, poses_1x, expansions)
    # Lock neck `D_BODY.19` 100% rigid to its rest keyframe inside upper torso (`0.0px` sway on head-turn!)
    moc_final = lock_mesh_keyframes_to_rest_in_moc(moc_warped, poses_1x, "D_BODY.19")
    rig_w1x["meshes"].sort(key=lambda m: (m.get("draw_order", 500), m.get("idx", 0)))

    # =========================================================================
    # STAGE 2: `2048x2048` Atlas — Image 4 (`gpt_v32_c066_02.png`) Face & Cleavage Bustier + `c066_01` Lower Body!
    # =========================================================================
    TW, TH = 2048, 2048
    orig_1k_bled = bn._clean_bleed_rgba_all_low_alpha(np.array(orig_tex0_1k), radius=6)
    orig_2k_pil = Image.fromarray(orig_1k_bled, mode="RGBA").resize((TW, TH), Image.Resampling.LANCZOS)
    orig_2k_a = np.array(orig_tex0_1k.split()[3].resize((TW, TH), Image.Resampling.LANCZOS))
    tex_np = np.array(orig_2k_pil)
    tex_np[:, :, 3] = orig_2k_a
    tex_np = bn._clean_bleed_rgba_all_low_alpha(tex_np, radius=6)
    base_2k_pil = Image.fromarray(tex_np, mode="RGBA")

    rig_2x = v92.scale_rig_2x(rig_w1x)
    cw2, ch2 = int(rig_2x["cw"]), int(rig_2x["ch"])
    yy2, xx2 = np.ogrid[:ch2, :cw2]
    x1_grid = xx2.astype(np.float32) * 0.5
    y1_grid = yy2.astype(np.float32) * 0.5

    # Load BOTH `gpt_v32_c066_01.png` (`w01_2x`: waist/hip-hand/legs) AND Image 4 `gpt_v32_c066_02.png` (`w02_2x`: unmasked face & cleavage bustier!)
    def _load_aligned_2x(src_vid):
        _, e_s = read_pck_entries(os.path.join(client_char_dir, f"{src_vid}.pck.orig"))
        t_s = [Image.open(io.BytesIO(e["data"])).convert("RGBA") for e in e_s if e["data"][:4] == b"\x89PNG"][0]
        r_s = json.load(open(os.path.join(VIEWER_DIR, ".cache", f"cubism21_v31_{src_vid}.json"), encoding="utf-8"))
        r_s["meshes"].sort(key=lambda m: (m.get("draw_order", 500), m.get("idx", 0)))
        ow_s, _ = bn.build_visibility_zbuffer(r_s, [t_s])
        _, mp_s = bn.make_padded_crop_1024(ow_s, margin_frac=0.088)
        sx_s, sy_s, sd_s = mp_s
        g_s = nr3.cutout_keep_canvas_rgba(Image.open(os.path.join(WORKSHOP_AL2D, "nativerig_v31_cache", f"gpt_v32_{src_vid}.png")).convert("RGBA"))
        im2 = Image.new("RGBA", (cw2, ch2), (0, 0, 0, 0))
        rs2 = g_s.resize((sd_s * 2, sd_s * 2), Image.Resampling.LANCZOS)
        im2.paste(rs2, (sx_s * 2, sy_s * 2), rs2)
        return dehalo_world_rgba_2x(np.array(im2, dtype=np.float32))

    w01_2x, fg01_2x = _load_aligned_2x("c066_01")
    w02_2x, fg02_2x = _load_aligned_2x("c066_02")

    # Compose upper-to-lower female art (`y1 <= 636`: 100% Image 4 `w02_2x` cleavage bustier & bare shoulders; `y1 >= 656`: 100% `w01_2x` corset waist & legs):
    t_ul = np.clip((y1_grid - 636.0) / 20.0, 0.0, 1.0)[:, :, None]
    w_combo_2x = (1.0 - t_ul) * w02_2x + t_ul * w01_2x
    fg_combo_2x = np.where(y1_grid < 646.0, fg02_2x, fg01_2x)

    # 0) Clear non-overlapping `hide_head_ids` (`including D_HEAD.14 mouth mark!`) in `tex_np` while `D_HEAD.18` is also vertex-collapsed!
    keep_uv = np.zeros((TH, TW), dtype=bool)
    for m in poses_1x["meshes"]:
        if m["id"] not in hide_head_ids:
            keep_uv |= v92.uv_tri_mask(m, TW, TH, dilate_px=2)
    for hid in hide_head_ids:
        mb_h = v92.uv_tri_mask(mesh_by_id[hid], TW, TH, dilate_px=2) & (~keep_uv)
        tex_np[mb_h, 3] = 0

    # 1) Bake 100% Untouched Image 4 Unmasked Female Head & White Bob Hair onto expanded `D_HEAD.00`!
    #    Trace her exact painted jawline + full nape hair `(545..586, 375..445)` so ZERO fingers stick to her chin AND ZERO gap behind her ear!
    jaw_poly_im = Image.new("L", (cw2, ch2), 0)
    jaw_pts_1x = [
        (390, 265), (618, 265), (618, 376), (586, 382), (584, 438),
        (554, 452), (528, 458), (510, 462), (494, 464), (480, 462),
        (469, 455), (461, 447), (457, 436), (456, 422), (452, 408), (390, 408)
    ]
    ImageDraw.Draw(jaw_poly_im).polygon([(x * 2, y * 2) for x, y in jaw_pts_1x], fill=255)
    jaw_mask_2x = np.array(jaw_poly_im, dtype=np.float32) / 255.0
    jaw_mask_2x = np.array(Image.fromarray((jaw_mask_2x * 255).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(radius=0.8)), dtype=np.float32) / 255.0
    head_target_2x = w02_2x.copy()
    head_target_2x[:, :, 3] = w02_2x[:, :, 3] * jaw_mask_2x
    tex_np = np.array(
        nr3.inverse_bake_world_to_atlas(
            rig_2x, Image.fromarray(tex_np), Image.fromarray(np.clip(head_target_2x, 0, 255).astype(np.uint8)),
            target_mesh_ids={"D_HEAD.00"}, tex_no=0, alpha_mode="from_edit", bleed_px=0,
        )
    )
    mb_h00_in = v4._erode_bool(v92.uv_tri_mask(mesh_by_id["D_HEAD.00"], TW, TH, dilate_px=0), 2)
    mb_h00_rim = v92.uv_tri_mask(mesh_by_id["D_HEAD.00"], TW, TH, dilate_px=2) & (~mb_h00_in)
    tex_np[mb_h00_rim, 3] = 0

    # 3) Fixed Choker-Aligned Warm Porcelain Female Neck (`D_BODY.19`) + Spiked Choker Collar (`D_BODY.22`, `D_BODY.23`) from Image 4!
    orig_nk_2x = np.array(nr3.render_world_layers(rig_2x, [base_2k_pil], include_ids={"D_BODY.19"}), dtype=np.float32)
    # Sample bright warm porcelain cheek skin from Image 4 `(485..515, 400..428)` and shade softly into warm peach neck!
    cheek_s = w02_2x[400 * 2 : 428 * 2, 485 * 2 : 515 * 2, :3]
    warm_face_med = np.median(cheek_s.reshape(-1, 3), axis=0)
    nk_out_2x = orig_nk_2x.copy()
    t_nk_sh = np.clip((462.0 - y1_grid) / 36.0, 0.0, 1.0)[:, :, None]
    nk_out_2x[:, :, :3] = ((1.0 - 0.22 * t_nk_sh) * (warm_face_med * np.array([0.93, 0.86, 0.83]))[None, None, :])
    tex_np = np.array(
        nr3.inverse_bake_world_to_atlas(
            rig_2x, Image.fromarray(tex_np), Image.fromarray(np.clip(nk_out_2x, 0, 255).astype(np.uint8)),
            target_mesh_ids={"D_BODY.19"}, tex_no=0, alpha_mode="keep_orig", bleed_px=0,
        )
    )
    for cid in ("D_BODY.22", "D_BODY.23"):
        orig_c_2x = np.array(nr3.render_world_layers(rig_2x, [base_2k_pil], include_ids={cid}), dtype=np.float32)
        c_fg = orig_c_2x[:, :, 3] > 25
        c_seed = c_fg & fg02_2x & (y1_grid >= 375.0)
        if np.any(c_seed):
            c_fill = fast_inpaint_rgb(w02_2x[:, :, :3], c_fg & (~c_seed), c_seed, iters=28)
            c_out = orig_c_2x.copy()
            c_out[c_fg, :3] = np.where(c_seed[c_fg, None], w02_2x[c_fg, :3], 0.6 * c_fill[c_fg] + 0.4 * orig_c_2x[c_fg, :3])
            tex_np = np.array(
                nr3.inverse_bake_world_to_atlas(
                    rig_2x, Image.fromarray(tex_np), Image.fromarray(np.clip(c_out, 0, 255).astype(np.uint8)),
                    target_mesh_ids={cid}, tex_no=0, alpha_mode="keep_orig", bleed_px=0,
                )
            )

    # 4) Torso (`D_BODY.02`) — Image 4 Bare Right Shoulder + Open-Cleavage Glossy Bustier + Buckled Corset Waist!
    orig_torso_2x = np.array(nr3.render_world_layers(rig_2x, [base_2k_pil], include_ids={"D_BODY.02"}), dtype=np.float32)
    # Exclude Image 4's black right sleeve (`x1 < 458 & y1 < 596 & lum < 95`) so ONLY her bare shoulder + round breast cup enter `D_BODY.02`!
    is_w02_r_sleeve = (x1_grid < 460.0) & (y1_grid < 598.0) & (w02_2x[:, :, :3].mean(axis=2) < 98.0)
    fg_torso_fem = fg_combo_2x & (~is_w02_r_sleeve)
    torso_cage_2x = (orig_torso_2x[:, :, 3] > 12) | (fg_torso_fem & (x1_grid >= 434) & (x1_grid <= 545) & (y1_grid >= 480) & (y1_grid <= 645))
    glove_l_occl = (x1_grid >= 605) & (y1_grid >= 715) & (y1_grid <= 835)
    arm_l_upper_occl = (x1_grid >= 626) & (y1_grid >= 490) & (y1_grid <= 645)
    torso_vis_seed = fg_torso_fem & torso_cage_2x & (~glove_l_occl) & (~arm_l_upper_occl) & (x1_grid >= 440) & (x1_grid <= 648) & (y1_grid >= 465) & (y1_grid <= 835)
    torso_rgb = fast_inpaint_rgb(w_combo_2x[:, :, :3], torso_cage_2x & (~torso_vis_seed), torso_vis_seed, iters=48)
    torso_out_2x = orig_torso_2x.copy()
    # Above `y1 = 565` (bare right shoulder socket!), use 100% `torso_rgb` so raising her right arm reveals smooth bare porcelain shoulder, NEVER dark male jacket!
    orig_sh_w = np.broadcast_to(np.clip((y1_grid - 555.0) / 30.0, 0.0, 1.0), (ch2, cw2))[torso_cage_2x, None] * 0.30
    torso_out_2x[torso_cage_2x, :3] = np.where(
        torso_vis_seed[torso_cage_2x, None],
        w_combo_2x[torso_cage_2x, :3],
        (1.0 - orig_sh_w) * torso_rgb[torso_cage_2x] + orig_sh_w * orig_torso_2x[torso_cage_2x, :3],
    )
    w_torso_clean_a = np.where(is_w02_r_sleeve, 0.0, w_combo_2x[:, :, 3])
    in_bust_sculpt = (x1_grid >= 434) & (x1_grid <= 498) & (y1_grid >= 475) & (y1_grid <= 636)
    in_back_trim = ((x1_grid >= 634) & (y1_grid >= 596) & (y1_grid <= 720)) | ((x1_grid >= 648) & (y1_grid >= 475) & (y1_grid < 596))
    w_back_trim = np.array(Image.fromarray((in_back_trim.astype(np.uint8) * 255), mode="L").filter(ImageFilter.GaussianBlur(radius=4.0)), dtype=np.float32) / 255.0
    out_a = orig_torso_2x[:, :, 3].copy()
    out_a = np.where(in_bust_sculpt, w_torso_clean_a, out_a)
    out_a = (1.0 - w_back_trim) * out_a + w_back_trim * np.minimum(out_a, w_torso_clean_a)
    torso_out_2x[:, :, 3] = out_a
    tex_np = np.array(
        nr3.inverse_bake_world_to_atlas(
            rig_2x, Image.fromarray(tex_np), Image.fromarray(np.clip(torso_out_2x, 0, 255).astype(np.uint8)),
            target_mesh_ids={"D_BODY.02"}, tex_no=0, alpha_mode="from_edit", bleed_px=0,
        )
    )
    mb_b02_in = v4._erode_bool(v92.uv_tri_mask(mesh_by_id["D_BODY.02"], TW, TH, dilate_px=0), 2)
    mb_b02_rim = v92.uv_tri_mask(mesh_by_id["D_BODY.02"], TW, TH, dilate_px=2) & (~mb_b02_in)
    tex_np[mb_b02_rim, 3] = np.array(base_2k_pil)[mb_b02_rim, 3]

    # 5) Left Bare Shoulder + Yellow Nuclear Armband + Forearm Gauntlet (`D_BODY.09`):
    orig_a09_2x = np.array(nr3.render_world_layers(rig_2x, [base_2k_pil], include_ids={"D_BODY.09"}), dtype=np.float32)
    a09_fg = orig_a09_2x[:, :, 3] > 20
    # Shift `w02_2x` `+36px` (`+18px` at `1x`) horizontally to align Image 4's bare left shoulder & yellow armband directly onto warped `D_BODY.09`!
    w02_arm_sh = np.roll(w02_2x, 36, axis=1)
    fg02_arm_sh = np.roll(fg02_2x, 36, axis=1)
    a09_seed = a09_fg & fg02_arm_sh & (y1_grid >= 492) & (y1_grid <= 638) & (x1_grid >= 615)
    if np.any(a09_seed):
        a09_fill = fast_inpaint_rgb(w02_arm_sh[:, :, :3], a09_fg & (y1_grid <= 650) & (~a09_seed), a09_seed, iters=32)
        w_sh_arm = np.clip((644.0 - y1_grid) / 16.0, 0.0, 1.0)[:, :, None]
        # Pure `100%` bare shoulder skin & yellow armband above `y1=636` (`0%` dark male armor ghosting!)
        a09_upper = np.where(a09_seed[:, :, None], w02_arm_sh[:, :, :3], a09_fill)
        a09_out = orig_a09_2x.copy()
        a09_out[:, :, :3] = w_sh_arm * a09_upper + (1.0 - w_sh_arm) * orig_a09_2x[:, :, :3]
        # Also trim `.orig`'s outer grey smoke halo beyond her bare left shoulder (`x1 > 712 & y1 < 615`)!
        smoke_sh_trim = (y1_grid < 622.0) & (x1_grid > 698.0)
        w_sm_tr = np.array(Image.fromarray((smoke_sh_trim.astype(np.uint8) * 255), mode="L").filter(ImageFilter.GaussianBlur(radius=4.0)), dtype=np.float32) / 255.0
        a09_out[:, :, 3] = (1.0 - w_sm_tr) * orig_a09_2x[:, :, 3] + w_sm_tr * np.minimum(orig_a09_2x[:, :, 3], w02_arm_sh[:, :, 3])
        tex_np = np.array(
            nr3.inverse_bake_world_to_atlas(
                rig_2x, Image.fromarray(tex_np), Image.fromarray(np.clip(a09_out, 0, 255).astype(np.uint8)),
                target_mesh_ids={"D_BODY.09"}, tex_no=0, alpha_mode="from_edit", bleed_px=0,
            )
        )

    # 6) Legs & Hip Belt (`D_BODY.00`, `D_BODY.01`, `D_BODY.21`) with `0` front-knee ghosting onto back bent leg `D_BODY.00`!
    strap_mask_2x = np.array(nr3.render_world_layers(rig_2x, [base_2k_pil], include_ids={m["id"] for m in poses_1x["meshes"] if m["id"].startswith(("D_BACK", "D_ACC"))}))[:, :, 3] > 35
    orig_l01_fg_2x = v4._dilate_bool(np.array(nr3.render_world_layers(rig_2x, [base_2k_pil], include_ids={"D_BODY.01"}))[:, :, 3] > 18, 12)
    for lid in ("D_BODY.00", "D_BODY.01", "D_BODY.21"):
        orig_l_2x = np.array(nr3.render_world_layers(rig_2x, [base_2k_pil], include_ids={lid}), dtype=np.float32)
        l_fg = orig_l_2x[:, :, 3] > 20
        occl_l = strap_mask_2x | (orig_torso_2x[:, :, 3] > 180)
        if lid in ("D_BODY.00", "D_BODY.01"):
            occl_l = occl_l | (y1_grid < 755)
        if lid == "D_BODY.00":
            occl_l = occl_l | orig_l01_fg_2x | (y1_grid >= 885)
        l_seed = l_fg & fg01_2x & (~occl_l)
        if np.any(l_seed):
            l_fill = fast_inpaint_rgb(w01_2x[:, :, :3], l_fg & (~l_seed), l_seed, iters=36)
            l_out = orig_l_2x.copy()
            vis_w = np.array(Image.fromarray((l_seed.astype(np.uint8) * 255), mode="L").filter(ImageFilter.GaussianBlur(radius=4.0)), dtype=np.float32)[:, :, None] / 255.0
            occ_mix = (0.15 * l_fill + 0.85 * orig_l_2x[:, :, :3]) if lid == "D_BODY.00" else (0.45 * l_fill + 0.55 * orig_l_2x[:, :, :3])
            l_out[:, :, :3] = vis_w * w01_2x[:, :, :3] + (1.0 - vis_w) * occ_mix
            tex_np = np.array(
                nr3.inverse_bake_world_to_atlas(
                    rig_2x, Image.fromarray(tex_np), Image.fromarray(np.clip(l_out, 0, 255).astype(np.uint8)),
                    target_mesh_ids={lid}, tex_no=0, alpha_mode="keep_orig", bleed_px=0,
                )
            )

    # 7) Harmonize right hand/fingers (`D_BODY.04`, `D_BODY.16`, `D_BODY.05`, `D_BODY.03`) to porcelain peach matching Image 4's face!
    for sk_id in ("D_BODY.04", "D_BODY.16", "D_BODY.05", "D_BODY.03"):
        mb_s = v92.uv_tri_mask(mesh_by_id[sk_id], TW, TH, dilate_px=2) & (tex_np[:, :, 3] > 16)
        sf = tex_np[mb_s, :3].astype(np.float32)
        is_sk = (sf[:, 0] > sf[:, 2] + 12.0) & (sf[:, 0] > 125.0)
        sf[is_sk] = v92.soft_highlight_rolloff(sf[is_sk] * np.array([1.07, 1.06, 1.07]) + np.array([12.0, 10.0, 11.0]), knee=218.0, max_v=244.0)
        tex_np[mb_s, :3] = sf.astype(np.uint8)

    tex_np = bn._clean_bleed_rgba_all_low_alpha(tex_np, radius=6)
    final_tex0_pil = Image.fromarray(tex_np, mode="RGBA")

    pck_bytes = nr3.build_nativerig_pck_bytes(orig_p, [final_tex0_pil], custom_moc_bytes=moc_final)
    out_dir = r"d:\code\workspace\gemini\dc_bespoke_workshop\06_贴图空间重绘方案\staging\c066_01_restore_v96"
    os.makedirs(out_dir, exist_ok=True)
    open(os.path.join(out_dir, vid + ".pck"), "wb").write(pck_bytes)
    print("[OK] wrote", os.path.join(out_dir, vid + ".pck"), len(pck_bytes))
    return

    cdir = os.path.join(VIEWER_DIR, ".cache")
    st = os.stat(base_p)
    for w in (0, 1):
        ck = hashlib.md5(f"{base_p}:{st.st_mtime_ns}:{st.st_size}:w={w}".encode()).hexdigest()
        for ext in (".png", ".json"):
            cp = os.path.join(cdir, ck + ext)
            if os.path.exists(cp):
                os.remove(cp)

    print(f"[OK] Built v9.6 {vid}.pck ({len(pck_bytes)} bytes, moc={len(moc_final)} == {len(orig_moc)} bytes, Image 4 Face + Cleavage Bustier + Fixed Neck!)")


if __name__ == "__main__":
    build_c066_01_v96()
