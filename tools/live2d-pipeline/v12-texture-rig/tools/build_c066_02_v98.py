"""
build_c066_02_v98.py — NativeRig v9.8 58-Layer Original-Skeleton Builder for `c066_02` (策略家_艾迪沙 / 觉醒芬里尔)
=================================================================================================================
Built on the user-approved `nativerig_v95_c066_01.py` Fenrir architecture, adapted to `c066_02`'s 58-mesh `.orig` rig:
  1. HEAD (`D_HEAD.00`): Expanded 1.72x/1.75x with exact jawline polygon (`0` finger stuck to chin, `0` ear-hair gap),
     collapsing & clearing old male face sub-meshes `D_HEAD.01..15` & separate tufts `D_HAIR.00..02`.
  2. FIXED PORCELAIN NECK (`D_BODY.19`) + SPIKED CHOKER (`D_BODY.22`, `D_BODY.23`):
     Locks `D_BODY.19` 100% rigid to rest keyframe (`0.0px` head-turn sway) and replaces dark male neck-sock
     with warm shaded porcelain female neck skin matching her golden-eyed face.
  3. VOLUPTUOUS CLEAVAGE BUSTIER & BARE SHOULDERS (`D_BODY.02`, `D_BODY.09`, `D_BODY.17`, `D_BODY.18`):
     - Expands `D_BODY.02` front-left chest `-44px` leftward for full black-and-yellow cleavage bustier + bare right shoulder,
       strictly masking foreground hand/forearm (`D_BODY.10/13/03/14/15`) & floating pink chess piece (`D_ACC.02`).
     - Projects bare creamy left shoulder onto `D_BODY.09` above `D_BODY.17` (co-slimmed yellow nuclear armband)
       and bare creamy right upper shoulder onto `D_BODY.18` (`0` dark male shoulder armor!).
  4. SITTING CATSUIT LEGS & FLOATING PINK CHESS PIECES (`D_BODY.00/01/21`, `D_ACC.00..07`):
     Projects thigh-cutout glossy catsuit legs while excluding `D_ACC.00..07` so all floating pink chess pieces
     animate independently at native draw orders (`do=700..920`) with zero ghosting!
"""
import io
import json
import math
import os
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

WS = r"d:\code\workspace\gemini"
PCK_TOOLS = os.path.join(WS, "pck_tools")
VIEWER_DIR = os.path.join(WS, "dc_model_viewer")
WORKSHOP_AL2D = os.path.join(WS, "dc_bespoke_workshop", "05_Al2d真多部件动态Live2D工作流")
GAME = os.path.join(WS, "dc_client_files", "com.NextFloor.DestinyChild", "files", "asset", "character")

for _p in (PCK_TOOLS, VIEWER_DIR, WORKSHOP_AL2D):
    if _p not in sys.path and os.path.exists(_p):
        sys.path.insert(0, _p)

from moc_renderer import read_pck_entries, pack_pck_uncompressed  # noqa: E402
import nativerig_v3_pipeline as nr3  # noqa: E402
import batch_nativerig_v3_families as bn  # noqa: E402
import nativerig_v4_partfit as v4  # noqa: E402
import nativerig_v92_masterpiece as v92  # noqa: E402
from nativerig_v95_c066_01 import (  # noqa: E402
    lock_mesh_keyframes_to_rest_in_moc,
    fast_inpaint_rgb,
    dehalo_world_rgba_2x,
)


def warp_c066_02(pts, mid=""):
    x = pts[:, 0].astype(np.float64)
    y = pts[:, 1].astype(np.float64)

    if (mid.startswith("D_HEAD.") and mid != "D_HEAD.00") or mid.startswith("D_HAIR."):
        c = pts.mean(axis=0, keepdims=True)
        return (c - pts).astype(np.float32)

    if mid == "D_HEAD.00":
        cx, cy = 505.0, 392.0
        dx = (cx + 1.72 * (x - cx)) - x
        dy = (cy + 1.75 * (y - cy) - 18.0) - y
        return np.stack([dx, dy], axis=1).astype(np.float32)

    g_waist = np.exp(-0.5 * ((y - 735.0) / 95.0) ** 2) * np.exp(-0.5 * ((x - 595.0) / 115.0) ** 2)
    dx_waist = -0.15 * (x - 595.0) * g_waist

    dx_extra = np.zeros_like(x)
    dy_extra = np.zeros_like(y)

    if mid == "D_BODY.02":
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

    elif mid in ("D_BODY.09", "D_BODY.17", "D_BODY.11", "D_BODY.12"):
        # Co-slim bare left upper arm `D_BODY.09` AND yellow nuclear armband `D_BODY.17` by the exact same axis field!
        ax0, ay0 = 725.0, 520.0
        vx, vy = 35.0, 215.0
        L2 = vx * vx + vy * vy
        t_p = np.clip(((x - ax0) * vx + (y - ay0) * vy) / L2, 0.0, 1.0)
        cx_a = ax0 + t_p * vx
        cy_a = ay0 + t_p * vy
        s_slim = 0.22 * np.sin(math.pi * np.clip(t_p, 0.06, 0.96))
        dx_extra = -s_slim * (x - cx_a) - 10.0 * t_p
        dy_extra = -s_slim * (y - cy_a)

    elif mid in ("D_BODY.10", "D_BODY.14"):
        # Gently slim left forearm gauntlet holding chess piece
        ax0, ay0 = 735.0, 725.0
        vx, vy = -165.0, 45.0
        L2 = vx * vx + vy * vy
        t_p = np.clip(((x - ax0) * vx + (y - ay0) * vy) / L2, 0.0, 1.0)
        cx_a = ax0 + t_p * vx
        cy_a = ay0 + t_p * vy
        s_slim = 0.16 * np.sin(math.pi * np.clip(t_p, 0.08, 0.92))
        dx_extra = -s_slim * (x - cx_a)
        dy_extra = -s_slim * (y - cy_a)

    elif mid == "D_BODY.16":
        dx_extra = -0.10 * (x - 446.0)

    return np.stack([dx_waist + dx_extra, dy_extra], axis=1).astype(np.float32)


def build_c066_02_bespoke(out_dir):
    vid = "c066_02"
    os.makedirs(out_dir, exist_ok=True)
    orig_p = os.path.join(GAME, f"{vid}.pck.orig")
    head8, ents = read_pck_entries(orig_p)
    orig_tex0_1k = [Image.open(io.BytesIO(e["data"])).convert("RGBA") for e in ents if e["data"][:4] == b"\x89PNG"][0]
    orig_moc = [e["data"] for e in ents if e["data"][:3] == b"moc"][0]

    poses_1x = json.load(open(os.path.join(VIEWER_DIR, ".cache", f"cubism21_v31_{vid}.json"), encoding="utf-8"))
    poses_1x["meshes"].sort(key=lambda m: (m.get("draw_order", 500), m.get("idx", 0)))
    cw, ch = int(poses_1x["cw"]), int(poses_1x["ch"])
    mesh_by_id = {m["id"]: m for m in poses_1x["meshes"]}

    hide_head_ids = {
        m["id"] for m in poses_1x["meshes"]
        if (m["id"].startswith("D_HEAD.") and m["id"] != "D_HEAD.00") or m["id"].startswith("D_HAIR.")
    }
    skip_warp = {m["id"] for m in poses_1x["meshes"] if m["id"].startswith(("D_BACK", "D_ACC"))} | {"D_BODY.19"}
    full_box_1k = (2, 2, 1021, 1021)
    expansions = {
        m["id"]: (lambda pts, _id=m["id"]: warp_c066_02(pts, _id), full_box_1k)
        for m in poses_1x["meshes"]
        if m["id"] not in skip_warp
    }
    moc_warped, rig_w1x = nr3.expand_mesh_cages_in_moc(orig_moc, poses_1x, expansions)
    moc_final = lock_mesh_keyframes_to_rest_in_moc(moc_warped, poses_1x, "D_BODY.19")
    rig_w1x["meshes"].sort(key=lambda m: (m.get("draw_order", 500), m.get("idx", 0)))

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

    ow_s, _ = bn.build_visibility_zbuffer(poses_1x, [orig_tex0_1k])
    _, (sx_s, sy_s, sd_s) = bn.make_padded_crop_1024(ow_s, margin_frac=0.088)
    g_s = nr3.cutout_keep_canvas_rgba(
        Image.open(os.path.join(WORKSHOP_AL2D, "nativerig_v31_cache", "gpt_v32_c066_02.png")).convert("RGBA")
    )
    im2 = Image.new("RGBA", (cw2, ch2), (0, 0, 0, 0))
    rs2 = g_s.resize((sd_s * 2, sd_s * 2), Image.Resampling.LANCZOS)
    im2.paste(rs2, (sx_s * 2, sy_s * 2), rs2)
    w02_2x, fg02_2x = dehalo_world_rgba_2x(np.array(im2, dtype=np.float32))

    # Save `aligned_art.png` (1x) for QA harness
    Image.fromarray(np.clip(w02_2x, 0, 255).astype(np.uint8), "RGBA").resize((cw, ch), Image.Resampling.LANCZOS).save(
        os.path.join(out_dir, "aligned_art.png")
    )

    # 0) Clear hidden male head sub-meshes
    keep_uv = np.zeros((TH, TW), dtype=bool)
    for m in poses_1x["meshes"]:
        if m["id"] not in hide_head_ids:
            keep_uv |= v92.uv_tri_mask(m, TW, TH, dilate_px=2)
    for hid in hide_head_ids:
        mb_h = v92.uv_tri_mask(mesh_by_id[hid], TW, TH, dilate_px=2) & (~keep_uv)
        tex_np[mb_h, 3] = 0

    # 1) Female Head & Silver Bob Hair (`D_HEAD.00`)
    jaw_poly_im = Image.new("L", (cw2, ch2), 0)
    jaw_pts_1x = [
        (390, 265), (618, 265), (618, 376), (586, 382), (584, 438),
        (554, 452), (528, 458), (510, 462), (494, 464), (480, 462),
        (469, 455), (461, 447), (457, 436), (456, 422), (452, 408), (390, 408),
    ]
    ImageDraw.Draw(jaw_poly_im).polygon([(x * 2, y * 2) for x, y in jaw_pts_1x], fill=255)
    jaw_mask_2x = np.array(jaw_poly_im, dtype=np.float32) / 255.0
    jaw_mask_2x = (
        np.array(
            Image.fromarray((jaw_mask_2x * 255).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(radius=0.8)),
            dtype=np.float32,
        )
        / 255.0
    )
    head_target_2x = w02_2x.copy()
    head_target_2x[:, :, 3] = w02_2x[:, :, 3] * jaw_mask_2x
    Image.fromarray(np.clip(head_target_2x[:, :, 3], 0, 255).astype(np.uint8), "L").resize(
        (cw, ch), Image.Resampling.NEAREST
    ).save(os.path.join(out_dir, "head_card_mask.png"))

    tex_np = np.array(
        nr3.inverse_bake_world_to_atlas(
            rig_2x, Image.fromarray(tex_np), Image.fromarray(np.clip(head_target_2x, 0, 255).astype(np.uint8)),
            target_mesh_ids={"D_HEAD.00"}, tex_no=0, alpha_mode="from_edit", bleed_px=0,
        )
    )
    mb_h00_in = v4._erode_bool(v92.uv_tri_mask(mesh_by_id["D_HEAD.00"], TW, TH, dilate_px=0), 2)
    mb_h00_rim = v92.uv_tri_mask(mesh_by_id["D_HEAD.00"], TW, TH, dilate_px=2) & (~mb_h00_in)
    tex_np[mb_h00_rim, 3] = 0

    # 2) Rigid Warm Porcelain Female Neck (`D_BODY.19`) + Spiked Choker (`D_BODY.22`, `D_BODY.23`)
    orig_nk_2x = np.array(nr3.render_world_layers(rig_2x, [base_2k_pil], include_ids={"D_BODY.19"}), dtype=np.float32)
    cheek_s = w02_2x[400 * 2 : 428 * 2, 485 * 2 : 515 * 2, :3]
    warm_face_med = np.median(cheek_s.reshape(-1, 3), axis=0)
    nk_out_2x = orig_nk_2x.copy()
    t_nk_sh = np.clip((462.0 - y1_grid) / 36.0, 0.0, 1.0)[:, :, None]
    nk_out_2x[:, :, :3] = (1.0 - 0.22 * t_nk_sh) * (warm_face_med * np.array([0.93, 0.86, 0.83]))[None, None, :]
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

    # 3) Foreground Arm + Chess Piece Occlusion Masks (`0` ghost hand/pink chess piece baked onto stomach or thigh!)
    fg_chess_hand_ids = {
        m["id"] for m in poses_1x["meshes"]
        if m["id"].startswith("D_ACC.") or m["id"] in ("D_BODY.03", "D_BODY.06", "D_BODY.10", "D_BODY.13", "D_BODY.14", "D_BODY.15")
    }
    fg_ch_2x = v4._dilate_bool(
        np.array(nr3.render_world_layers(rig_2x, [base_2k_pil], include_ids=fg_chess_hand_ids))[:, :, 3] > 20, 14
    )
    # Also exclude magenta chess pixels in `w02_2x` (`R - G > 70 & B > 85`) from ever entering torso/leg textures!
    is_pink_chess_2x = (w02_2x[:, :, 0] - w02_2x[:, :, 1] > 65.0) & (w02_2x[:, :, 2] > 80.0)
    fg_ch_2x |= v4._dilate_bool(is_pink_chess_2x, 10)

    # 4) Torso (`D_BODY.02`) — Bare Right Shoulder + Protruding `-44px` Cleavage Bustier + Buckled Corset Waist!
    orig_torso_2x = np.array(nr3.render_world_layers(rig_2x, [base_2k_pil], include_ids={"D_BODY.02"}), dtype=np.float32)
    is_w02_r_sleeve = (x1_grid < 460.0) & (y1_grid < 598.0) & (w02_2x[:, :, :3].mean(axis=2) < 98.0)
    fg_torso_fem = fg02_2x & (~is_w02_r_sleeve)
    torso_cage_2x = (orig_torso_2x[:, :, 3] > 12) | (
        fg_torso_fem & (x1_grid >= 434) & (x1_grid <= 545) & (y1_grid >= 480) & (y1_grid <= 645)
    )
    arm_l_upper_occl = (x1_grid >= 626) & (y1_grid >= 490) & (y1_grid <= 650)
    torso_vis_seed = (
        fg_torso_fem
        & torso_cage_2x
        & (~fg_ch_2x)
        & (~arm_l_upper_occl)
        & (x1_grid >= 438)
        & (x1_grid <= 648)
        & (y1_grid >= 465)
        & (y1_grid <= 825)
    )
    torso_rgb = fast_inpaint_rgb(w02_2x[:, :, :3], torso_cage_2x & (~torso_vis_seed), torso_vis_seed, iters=48)
    torso_out_2x = orig_torso_2x.copy()
    orig_sh_w = np.broadcast_to(np.clip((y1_grid - 565.0) / 30.0, 0.0, 1.0), (ch2, cw2))[torso_cage_2x, None] * 0.28
    torso_out_2x[torso_cage_2x, :3] = np.where(
        torso_vis_seed[torso_cage_2x, None],
        w02_2x[torso_cage_2x, :3],
        (1.0 - orig_sh_w) * torso_rgb[torso_cage_2x] + orig_sh_w * orig_torso_2x[torso_cage_2x, :3],
    )
    w_torso_clean_a = np.where(is_w02_r_sleeve, 0.0, w02_2x[:, :, 3])
    in_bust_sculpt = (x1_grid >= 434) & (x1_grid <= 505) & (y1_grid >= 475) & (y1_grid <= 638)
    in_back_trim = ((x1_grid >= 634) & (y1_grid >= 596) & (y1_grid <= 720)) | (
        (x1_grid >= 648) & (y1_grid >= 475) & (y1_grid < 596)
    )
    w_back_trim = (
        np.array(
            Image.fromarray((in_back_trim.astype(np.uint8) * 255), mode="L").filter(ImageFilter.GaussianBlur(radius=4.0)),
            dtype=np.float32,
        )
        / 255.0
    )
    out_a = orig_torso_2x[:, :, 3].copy()
    out_a = np.where(in_bust_sculpt, np.maximum(out_a, w_torso_clean_a), out_a)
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

    # 5) Bare Creamy Left Shoulder (`D_BODY.09`) + Bare Right Upper Arm (`D_BODY.18`):
    #    Note: `D_BODY.17` (`do=610`) ALREADY renders her crisp native yellow nuclear armband over `D_BODY.09` (`do=600`)!
    orig_a09_2x = np.array(nr3.render_world_layers(rig_2x, [base_2k_pil], include_ids={"D_BODY.09"}), dtype=np.float32)
    a09_fg = orig_a09_2x[:, :, 3] > 20
    w02_arm_sh = np.roll(w02_2x, 34, axis=1)
    fg02_arm_sh = np.roll(fg02_2x, 34, axis=1)
    a09_seed = a09_fg & fg02_arm_sh & (y1_grid >= 492) & (y1_grid <= 650) & (x1_grid >= 620)
    if np.any(a09_seed):
        a09_fill = fast_inpaint_rgb(w02_arm_sh[:, :, :3], a09_fg & (y1_grid <= 665) & (~a09_seed), a09_seed, iters=32)
        w_sh_arm = np.clip((656.0 - y1_grid) / 18.0, 0.0, 1.0)[:, :, None]
        a09_upper = np.where(a09_seed[:, :, None], w02_arm_sh[:, :, :3], a09_fill)
        a09_out = orig_a09_2x.copy()
        a09_out[:, :, :3] = w_sh_arm * a09_upper + (1.0 - w_sh_arm) * orig_a09_2x[:, :, :3]
        smoke_sh_trim = (y1_grid < 625.0) & (x1_grid > 704.0)
        w_sm_tr = (
            np.array(
                Image.fromarray((smoke_sh_trim.astype(np.uint8) * 255), mode="L").filter(ImageFilter.GaussianBlur(radius=4.0)),
                dtype=np.float32,
            )
            / 255.0
        )
        a09_out[:, :, 3] = (1.0 - w_sm_tr) * orig_a09_2x[:, :, 3] + w_sm_tr * np.minimum(orig_a09_2x[:, :, 3], w02_arm_sh[:, :, 3])
        tex_np = np.array(
            nr3.inverse_bake_world_to_atlas(
                rig_2x, Image.fromarray(tex_np), Image.fromarray(np.clip(a09_out, 0, 255).astype(np.uint8)),
                target_mesh_ids={"D_BODY.09"}, tex_no=0, alpha_mode="from_edit", bleed_px=0,
            )
        )

    # Bare right upper shoulder/bicep on `D_BODY.18` (`above her right upper-arm gauntlet cuff y1 < 575`)
    orig_a18_2x = np.array(nr3.render_world_layers(rig_2x, [base_2k_pil], include_ids={"D_BODY.18"}), dtype=np.float32)
    a18_fg = orig_a18_2x[:, :, 3] > 20
    a18_sk_col = warm_face_med * np.array([0.96, 0.90, 0.87])
    w_a18_sk = np.clip((576.0 - y1_grid) / 18.0, 0.0, 1.0)[:, :, None]
    a18_out = orig_a18_2x.copy()
    # Soft cylindrical shading on bare right upper arm above gauntlet cuff
    sh_a18 = (0.86 + 0.14 * np.clip((490.0 - x1_grid) / 65.0, 0.0, 1.0))[:, :, None]
    a18_bare_rgb = np.where(fg02_2x[:, :, None] & (y1_grid[:, :, None] < 572.0), w02_2x[:, :, :3], a18_sk_col[None, None, :] * sh_a18)
    a18_out[:, :, :3] = w_a18_sk * a18_bare_rgb + (1.0 - w_a18_sk) * orig_a18_2x[:, :, :3]
    if np.any(a18_fg):
        tex_np = np.array(
            nr3.inverse_bake_world_to_atlas(
                rig_2x, Image.fromarray(tex_np), Image.fromarray(np.clip(a18_out, 0, 255).astype(np.uint8)),
                target_mesh_ids={"D_BODY.18"}, tex_no=0, alpha_mode="keep_orig", bleed_px=0,
            )
        )

    # 6) Sitting Catsuit Legs & Thigh Cutout (`D_BODY.00`, `D_BODY.01`, `D_BODY.21`) — excluding `fg_ch_2x` pink chess pieces!
    strap_mask_2x = (
        np.array(
            nr3.render_world_layers(
                rig_2x, [base_2k_pil], include_ids={m["id"] for m in poses_1x["meshes"] if m["id"].startswith("D_BACK.")}
            )
        )[:, :, 3]
        > 35
    )
    orig_l01_fg_2x = v4._dilate_bool(
        np.array(nr3.render_world_layers(rig_2x, [base_2k_pil], include_ids={"D_BODY.01"}))[:, :, 3] > 18, 12
    )
    for lid in ("D_BODY.00", "D_BODY.01", "D_BODY.21"):
        orig_l_2x = np.array(nr3.render_world_layers(rig_2x, [base_2k_pil], include_ids={lid}), dtype=np.float32)
        l_fg = orig_l_2x[:, :, 3] > 20
        occl_l = strap_mask_2x | fg_ch_2x | (orig_torso_2x[:, :, 3] > 180)
        if lid in ("D_BODY.00", "D_BODY.01"):
            occl_l = occl_l | (y1_grid < 755)
        if lid == "D_BODY.00":
            occl_l = occl_l | orig_l01_fg_2x | (y1_grid >= 885)
        l_seed = l_fg & fg02_2x & (~occl_l)
        if np.any(l_seed):
            l_fill = fast_inpaint_rgb(w02_2x[:, :, :3], l_fg & (~l_seed), l_seed, iters=36)
            l_out = orig_l_2x.copy()
            vis_w = (
                np.array(
                    Image.fromarray((l_seed.astype(np.uint8) * 255), mode="L").filter(ImageFilter.GaussianBlur(radius=4.0)),
                    dtype=np.float32,
                )[:, :, None]
                / 255.0
            )
            occ_mix = (
                (0.15 * l_fill + 0.85 * orig_l_2x[:, :, :3])
                if lid == "D_BODY.00"
                else (0.45 * l_fill + 0.55 * orig_l_2x[:, :, :3])
            )
            l_out[:, :, :3] = vis_w * w02_2x[:, :, :3] + (1.0 - vis_w) * occ_mix
            tex_np = np.array(
                nr3.inverse_bake_world_to_atlas(
                    rig_2x, Image.fromarray(tex_np), Image.fromarray(np.clip(l_out, 0, 255).astype(np.uint8)),
                    target_mesh_ids={lid}, tex_no=0, alpha_mode="keep_orig", bleed_px=0,
                )
            )

    # 7) Harmonize exposed finger/hand skin (`D_BODY.03, 04, 13, 15, 16, 20`) to warm porcelain matching her face!
    for sk_id in ("D_BODY.03", "D_BODY.04", "D_BODY.13", "D_BODY.15", "D_BODY.16", "D_BODY.20"):
        if sk_id not in mesh_by_id:
            continue
        mb_s = v92.uv_tri_mask(mesh_by_id[sk_id], TW, TH, dilate_px=2) & (tex_np[:, :, 3] > 16)
        sf = tex_np[mb_s, :3].astype(np.float32)
        is_sk = (sf[:, 0] > sf[:, 2] + 10.0) & (sf[:, 0] > 118.0)
        sf[is_sk] = v92.soft_highlight_rolloff(
            sf[is_sk] * np.array([1.14, 1.12, 1.12]) + np.array([18.0, 14.0, 14.0]), knee=218.0, max_v=244.0
        )
        tex_np[mb_s, :3] = sf.astype(np.uint8)

    tex_np = bn._clean_bleed_rgba_all_low_alpha(tex_np, radius=8)
    final_tex0_pil = Image.fromarray(tex_np, mode="RGBA")
    final_tex0_pil.save(os.path.join(out_dir, "tex_0_v92_2048.png"))

    buf = io.BytesIO()
    final_tex0_pil.save(buf, "PNG", compress_level=5)
    png_bytes = buf.getvalue()

    new_ents = []
    for e in ents:
        d = e["data"]
        if d[:3] == b"moc":
            new_ents.append({"hash_bytes": e["hash_bytes"], "data": moc_final})
        elif d[:4] == b"\x89PNG":
            new_ents.append({"hash_bytes": e["hash_bytes"], "data": png_bytes})
        else:
            new_ents.append({"hash_bytes": e["hash_bytes"], "data": d})

    pck = pack_pck_uncompressed(head8, new_ents)
    out_p = os.path.join(out_dir, f"{vid}.pck")
    with open(out_p + ".tmp", "wb") as f:
        f.write(pck)
    os.replace(out_p + ".tmp", out_p)

    meta = {
        "vid": vid,
        "pipeline": "v98_fenrir_58layer_bespoke",
        "out_pck": out_p,
        "face_id": "D_HEAD.00",
        "neck_ids": ["D_BODY.19"],
        "T_core": "D_BODY.02",
        "torso_mode": "fenrir_cleavage_bare_shoulders",
        "tailored_torso_parts": ["D_BODY.02", "D_BODY.09", "D_BODY.18", "D_BODY.19", "D_BODY.22", "D_BODY.23"],
        "tex_sizes": [[TW, TH]],
    }
    json.dump(meta, open(os.path.join(out_dir, "build_meta.json"), "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    return meta
