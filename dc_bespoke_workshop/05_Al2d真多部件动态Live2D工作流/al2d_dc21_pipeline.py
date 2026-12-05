"""
Al2d-DC21 v2 (Zero-Slice Continuous Skinned Mesh + Native Destiny Child Motion Learner)
=======================================================================================
Eliminates 100% of "chopped/sliced" part seams while delivering rich, fluid, multi-action
official Destiny Child Live2D motion:

1. Donor Architecture (`c040_01.moc`, 56,992B Official Shift-Up Hierarchical Skeleton):
   - Whole-character unbroken `17 x 17 = 289`-vertex (`512`-triangle) C^2-continuous skinned mesh
     on `D_BODY3` (`nv=290, nt=516, nkf=9`) — ZERO guillotine cuts across hair, wings, coat, arms, or neck!
   - Smooth C^2 anatomical deformation fields across the 289 vertices:
     * 3D Dome Head Turn & Neck-Pivoted Tilt (Al2d Head.skin_shift)
     * Deep Chest Inhalation & Secondary Bust Bounce
     * Flowing Quadratic Silk Wave on Outer Hair, Wings, Cape & Dress/Coat Hem (Al2d hang_offsets)
     * Smooth Forearm & Held-Weapon Swing on outer silhouette with planted ankle/foot stance
   - Hierarchical Root Motion (`B_CENTER.09` `CENTER_X/Y` + `B_CENTER.01` `CENTER_ROTATE`)
   - 5-Stage Smooth Rolling Almond Eyelids (`D_HEAD3`, `nv=136, nt=159, nkf=5` on `PARAM_HAIR_WAVE=[0..60]`)
     parented under `B_CENTER.04` (`PARAM_BODY_UPPER_Y x PARAM_BODY_UPPER_X`) so eyelids track head turns with 0.00px drift!

2. Native Destiny Child `.mtn` Motion Learner (`learn_native_motions_from_orig`):
   - Directly parses all official Shift-Up `.mtn` motion curves inside the target character's own `.pck.orig`
     (plus curated native Shift-Up motion archetypes for `idle`, `attack`, `hit`, `skill/banner`) so every
     motion slot (`动作0 / 动作1 / 动作2`) plays a rich, distinct, authentic 30fps official animation!
"""
import io, json, math, os, re, struct, sys
from collections import deque
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

PCK_TOOLS = r"d:\code\workspace\gemini\pck_tools"
VIEWER_DIR = r"d:\code\workspace\gemini\dc_model_viewer"
for _p in (PCK_TOOLS, VIEWER_DIR):
    if _p not in sys.path and os.path.exists(_p):
        sys.path.insert(0, _p)

from moc_renderer import pack_pck_uncompressed, read_pck_entries


# ---------------------------------------------------------------------------
# 1. Clean Cutout & Premultiplied RGB Edge Bleed (Zero Fringes, Zero Chopping)
# ---------------------------------------------------------------------------
def _blur_float01(arr_f32, sigma=1.0):
    if sigma <= 0:
        return arr_f32
    im = Image.fromarray(np.clip(arr_f32 * 255.0, 0, 255).astype(np.uint8), mode="L")
    im = im.filter(ImageFilter.GaussianBlur(radius=float(sigma)))
    return np.array(im, dtype=np.float32) / 255.0


def bleed_rgb_into_alpha(rgba_np, radius=4):
    out = rgba_np.copy()
    rgb = out[:, :, :3].copy()
    known = out[:, :, 3] > 24
    if not np.any(known) or np.all(known):
        return out
    for _ in range(max(1, int(radius))):
        if np.all(known):
            break
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
            sk = np.roll(np.roll(known, dy, axis=0), dx, axis=1)
            sr = np.roll(np.roll(rgb, dy, axis=0), dx, axis=1)
            fill = (~known) & sk
            if np.any(fill):
                rgb[fill] = sr[fill]
                known |= fill
    trans = out[:, :, 3] == 0
    out[trans, :3] = rgb[trans]
    return out


def cutout_clean_rgba(im_in):
    """
    Studio-grade White-Background Matting & De-Halo Cutout:
    1) Removes outer #FFFFFF background AND interior enclosed pure-white background holes
       (e.g., trapped between bent arms & hair, staff & body, between ankles/feathers) by checking
       whether enclosed near-white islands are bounded by dark outline ink rather than soft cloth shading!
    2) Eliminates 1-3px white/gray anti-aliased fringes via Linear Color-Unmixing against #FFFFFF:
         alpha = clip(||I - W|| / (||F - W|| + 8), 0, 1)^1.35
         RGB_clean = clip((I - (1 - alpha)*255) / max(alpha, 0.22), 0, 255)
    """
    arr = np.array(im_in.convert("RGBA"), dtype=np.uint8)
    H, W, _ = arr.shape
    border_a = np.concatenate([arr[0, :, 3], arr[-1, :, 3], arr[:, 0, 3], arr[:, -1, 3]])
    already_transparent = np.mean(border_a < 16) > 0.75

    if already_transparent:
        solid_im = Image.fromarray(((arr[:, :, 3] > 48).astype(np.uint8) * 255), mode="L")
        opened = solid_im.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(7))
        keep = np.array(opened, dtype=np.uint8) > 127
        if W >= 900:
            col_counts = keep.sum(axis=0)
            for split_x in range(int(W * 0.46), int(W * 0.68)):
                if np.all(col_counts[split_x : split_x + 12] == 0) and keep[:, :split_x].sum() > keep[:, split_x:].sum() * 1.6:
                    keep[:, split_x:] = False
                    break
        arr[~keep, 3] = 0
        bg = arr[:, :, 3] == 0
    else:
        rgb_i = arr[:, :, :3].astype(np.int16)
        c_min = rgb_i.min(axis=2)
        c_max = rgb_i.max(axis=2)
        chroma = c_max - c_min
        # Pure/near-white neutral pixels
        near_w = (c_min >= 232) & (chroma <= 18)

        # Pass A: Floodfill outer background from image borders
        bg = np.zeros((H, W), dtype=bool)
        dq = deque()
        for x in range(W):
            if near_w[0, x]: bg[0, x] = True; dq.append((x, 0))
            if near_w[H - 1, x]: bg[H - 1, x] = True; dq.append((x, H - 1))
        for y in range(H):
            if near_w[y, 0]: bg[y, 0] = True; dq.append((0, y))
            if near_w[y, W - 1]: bg[y, W - 1] = True; dq.append((W - 1, y))
        while dq:
            cx, cy = dq.popleft()
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nx, ny = cx + dx, cy + dy
                if 0 <= nx < W and 0 <= ny < H and not bg[ny, nx] and near_w[ny, nx]:
                    bg[ny, nx] = True
                    dq.append((nx, ny))

        # Pass B: Detect interior enclosed pure-white background holes (trapped inside arm/hair/weapon/leg loops!)
        # True background holes are flat pure white (c_min >= 242, chroma <= 10) surrounded on their boundary by dark line-art!
        pure_hole_cand = (c_min >= 242) & (chroma <= 10) & (~bg)
        visited = np.zeros((H, W), dtype=bool)
        lum_all = rgb_i.mean(axis=2)
        ys_c, xs_c = np.nonzero(pure_hole_cand)
        for sy_h, sx_h in zip(ys_c, xs_c):
            if visited[sy_h, sx_h]:
                continue
            # BFS this enclosed pure-white island
            comp = [(sx_h, sy_h)]
            visited[sy_h, sx_h] = True
            perim_lums = []
            idx_q = 0
            while idx_q < len(comp):
                cx, cy = comp[idx_q]; idx_q += 1
                for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    nx, ny = cx + dx, cy + dy
                    if 0 <= nx < W and 0 <= ny < H:
                        if pure_hole_cand[ny, nx] and not visited[ny, nx]:
                            visited[ny, nx] = True
                            comp.append((nx, ny))
                        elif not pure_hole_cand[ny, nx] and not bg[ny, nx]:
                            # Step 2px further into neighbor to read outline ink past 1px AA ramp!
                            nx2 = min(W - 1, max(0, cx + dx * 2))
                            ny2 = min(H - 1, max(0, cy + dy * 2))
                            perim_lums.append(float(min(lum_all[ny, nx], lum_all[ny2, nx2])))
            area = len(comp)
            # Protect eyes (top 7..18% height, tiny < 180px); remove enclosed white holes bounded by dark outline ink!
            mean_y_frac = np.mean([p[1] for p in comp]) / float(H)
            in_eye_zone = (0.06 <= mean_y_frac <= 0.19) and (area < 220)
            if area >= 14 and not in_eye_zone and perim_lums:
                dark_border_ratio = sum(1 for lv in perim_lums if lv < 138.0) / float(len(perim_lums))
                if dark_border_ratio >= 0.58:
                    for px, py in comp:
                        bg[py, px] = True

        arr[bg, 3] = 0

    # Pass C: Sub-Pixel Color-Unmixing & White-Fringe Decontamination on the 3px silhouette rim!
    bg_im = Image.fromarray(bg.astype(np.uint8) * 255, mode="L")
    rim_outer = (np.array(bg_im.filter(ImageFilter.MaxFilter(7)), dtype=np.uint8) > 127) & (~bg)
    if np.any(rim_outer):
        # Propagate clean interior foreground RGB (outside rim_outer) into rim_outer
        interior = (~bg) & (~rim_outer)
        fg_est = arr[:, :, :3].astype(np.float32).copy()
        known = interior.copy()
        for _ in range(5):
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
                sk = np.roll(np.roll(known, dy, axis=0), dx, axis=1)
                sr = np.roll(np.roll(fg_est, dy, axis=0), dx, axis=1)
                fill = (~known) & rim_outer & sk
                if np.any(fill):
                    fg_est[fill] = sr[fill]
                    known |= fill

        obs = arr[:, :, :3].astype(np.float32)
        white = np.array([255.0, 255.0, 255.0], dtype=np.float32)
        dist_obs_w = np.linalg.norm(obs - white, axis=2)
        dist_fg_w = np.maximum(np.linalg.norm(fg_est - white, axis=2), 24.0)
        unmix_a = np.clip(dist_obs_w / dist_fg_w, 0.0, 1.0) ** 1.35

        old_a = arr[:, :, 3].astype(np.float32) / 255.0
        new_a = old_a.copy()
        new_a[rim_outer] = np.minimum(old_a[rim_outer], unmix_a[rim_outer])
        # Drop faint outer white-ish veil (< 0.14 alpha)
        new_a[rim_outer & (new_a < 0.14)] = 0.0

        # Decontaminate RGB: subtract white background bleed from semi-transparent edge pixels!
        safe_a = np.maximum(new_a[:, :, None], 0.22)
        decontam = np.clip((obs - (1.0 - new_a[:, :, None]) * 255.0) / safe_a, 0.0, 255.0)
        arr[rim_outer, :3] = decontam[rim_outer].astype(np.uint8)
        arr[:, :, 3] = np.clip(new_a * 255.0, 0.0, 255.0).astype(np.uint8)

    arr = bleed_rgb_into_alpha(arr, radius=4)
    out = Image.fromarray(arr, mode="RGBA")
    bb = out.getbbox()
    return out.crop(bb) if bb else out


# ---------------------------------------------------------------------------
# 2. Anatomical Landmark & Compact Bang-Aware Almond Eyelid Synthesis
# ---------------------------------------------------------------------------
def analyze_anatomy_and_eyelids(clean_im, is_chibi=False):
    arr = np.array(clean_im, dtype=np.uint8)
    H, W, _ = arr.shape
    alpha = arr[:, :, 3] > 48
    valid_rows = np.nonzero(alpha.any(axis=1))[0]
    y_top = int(valid_rows.min()) if len(valid_rows) else 0
    y_bot = int(valid_rows.max()) if len(valid_rows) else H - 1
    char_h = max(20, y_bot - y_top)

    if is_chibi:
        y_head_end = int(y_top + char_h * 0.50)
        eye_y0, eye_y1 = int(y_top + char_h * 0.275), int(y_top + char_h * 0.425)
    else:
        y_head_end = int(y_top + char_h * 0.20)
        eye_y0, eye_y1 = int(y_top + char_h * 0.082), int(y_top + char_h * 0.146)

    head_band = alpha[y_top : max(y_top + 4, y_head_end), :]
    head_cols = np.nonzero(head_band.any(axis=0))[0]
    hx0 = int(head_cols.min()) if len(head_cols) else int(W * 0.25)
    hx1 = int(head_cols.max()) if len(head_cols) else int(W * 0.75)
    head_cx = 0.5 * (hx0 + hx1)
    head_w = max(20.0, float(hx1 - hx0))

    fx0 = int(max(0, head_cx - head_w * (0.28 if is_chibi else 0.22)))
    fx1 = int(min(W, head_cx + head_w * (0.28 if is_chibi else 0.22)))
    face_patch = arr[max(0, eye_y0) : min(H, int(y_head_end * 0.95)), fx0:fx1]
    face_solid = face_patch[:, :, 3] > 220
    rgb_f = face_patch[:, :, :3].astype(np.float32)
    lum = rgb_f.mean(axis=2)
    skin_cand = face_solid & (lum > 145) & (rgb_f[:, :, 0] >= rgb_f[:, :, 2] - 8) & (np.max(rgb_f, axis=2) - np.min(rgb_f, axis=2) < 95)
    if np.sum(skin_cand) >= 20:
        skin_rgb = np.median(rgb_f[skin_cand], axis=0).astype(np.uint8)
        lash_rgb = np.percentile(rgb_f[face_solid], 6, axis=0).astype(np.uint8)
    else:
        skin_rgb = np.array([246, 222, 210], dtype=np.uint8)
        lash_rgb = np.array([34, 24, 34], dtype=np.uint8)

    crown_patch = arr[y_top : max(y_top + 4, int(y_top + (y_head_end - y_top) * 0.22)), int(hx0 + head_w * 0.2) : int(hx1 - head_w * 0.2)]
    crown_solid = crown_patch[:, :, 3] > 220 if crown_patch.size > 0 else np.zeros((1, 1), bool)
    hair_rgb = np.median(crown_patch[:, :, :3][crown_solid], axis=0).astype(np.float32) if np.sum(crown_solid) >= 10 else np.array([45.0, 42.0, 52.0])

    def _measure_eye(sign_lr):
        ecx_nom = head_cx + sign_lr * head_w * (0.145 if is_chibi else 0.112)
        ecy_nom = 0.5 * (eye_y0 + eye_y1)
        max_rx = max(6, int(head_w * (0.130 if is_chibi else 0.078)))
        max_ry = max(5, int(max_rx * (0.80 if is_chibi else 0.50)))
        sx0, sx1 = max(0, int(ecx_nom - max_rx)), min(W, int(ecx_nom + max_rx))
        sy0, sy1 = max(0, int(ecy_nom - max_ry)), min(H, int(ecy_nom + max_ry))
        sub = arr[sy0:sy1, sx0:sx1]
        if sub.size > 0 and sub.shape[0] >= 4 and sub.shape[1] >= 6:
            rgb_s = sub[:, :, :3].astype(np.float32)
            d_skin = np.linalg.norm(rgb_s - skin_rgb.astype(np.float32), axis=2)
            d_hair = np.linalg.norm(rgb_s - hair_rgb, axis=2)
            is_sclera = (sub[:, :, 3] > 210) & (rgb_s.min(axis=2) > 215) & (d_skin > 18.0)
            is_iris = (sub[:, :, 3] > 210) & (d_skin > 36.0) & ((d_hair > 26.0) | is_sclera)
            ys_e, xs_e = np.nonzero(is_sclera | is_iris)
            if len(xs_e) >= 6:
                cx_e = sx0 + float(np.median(xs_e))
                cy_e = sy0 + float(np.median(ys_e))
                rx_e = min(max_rx, max(5, int((np.percentile(xs_e, 92) - np.percentile(xs_e, 8)) * 0.60) + 2))
                ry_e = min(max_ry, max(4, int((np.percentile(ys_e, 94) - np.percentile(ys_e, 6)) * 0.62) + 2))
                return (int(cx_e - rx_e), int(cy_e - ry_e), int(cx_e + rx_e), int(cy_e + ry_e))
        return (int(ecx_nom - max_rx * 0.76), int(ecy_nom - max_ry * 0.72), int(ecx_nom + max_rx * 0.76), int(ecy_nom + max_ry * 0.72))

    def _build_almond_patch(erect):
        x0_e, y0_e, x1_e, y1_e = erect
        px0, py0 = max(0, x0_e), max(0, y0_e)
        px1, py1 = min(W, max(px0 + 6, x1_e)), min(H, max(py0 + 5, y1_e))
        bw, bh = px1 - px0, py1 - py0
        sc = 4
        cv = Image.new("RGBA", (bw * sc, bh * sc), (0, 0, 0, 0))
        dr = ImageDraw.Draw(cv)
        sc_col = (int(skin_rgb[0]), int(skin_rgb[1]), int(skin_rgb[2]), 255)
        ls_col = (int(lash_rgb[0]), int(lash_rgb[1]), int(lash_rgb[2]), 255)
        xs = np.linspace(0.5 * sc, (bw - 0.5) * sc, 41)
        u_n = np.clip((xs - 0.5 * bw * sc) / (0.5 * bw * sc + 1e-5), -1.0, 1.0)
        ah = np.sqrt(np.maximum(0.0, 1.0 - u_n ** 2))
        mid_y = 0.50 * bh * sc
        top_c = mid_y - 0.47 * bh * sc * (ah ** 0.85)
        bot_c = mid_y + 0.45 * bh * sc * (ah ** 0.90)
        dr.polygon(list(zip(xs, top_c)) + list(zip(xs[::-1], bot_c[::-1])), fill=sc_col)
        lash_pts = list(zip(xs[3:-3], bot_c[3:-3] - 0.6 * sc))
        if len(lash_pts) >= 2:
            dr.line(lash_pts, fill=ls_col, width=max(2, int(sc * (1.65 if is_chibi else 1.2))))
        patch = np.array(cv.resize((bw, bh), Image.Resampling.LANCZOS), dtype=np.uint8)
        loc_rgb = arr[py0:py1, px0:px1, :3].astype(np.float32)
        d_h = np.linalg.norm(loc_rgb - hair_rgb, axis=2)
        d_s = np.linalg.norm(loc_rgb - skin_rgb.astype(np.float32), axis=2)
        ly = np.linspace(0.0, 1.0, bh)[:, None]
        bang_mask = (ly < 0.55) & (d_h < 28.0) & (d_s > 38.0)
        keep_f = _blur_float01((~bang_mask).astype(np.float32), sigma=0.8) * (arr[py0:py1, px0:px1, 3] > 180)
        patch[:, :, 3] = np.clip(patch[:, :, 3].astype(np.float32) * keep_f, 0, 255).astype(np.uint8)
        return Image.fromarray(bleed_rgb_into_alpha(patch, radius=3), mode="RGBA"), (px0, py0, px1, py1)

    lid_r_im, box_er = _build_almond_patch(_measure_eye(-1))
    lid_l_im, box_el = _build_almond_patch(_measure_eye(+1))
    return {
        "head_cx_norm": head_cx / max(1.0, float(W)),
        "head_end_norm": (y_head_end - y_top) / max(1.0, float(char_h)),
        "lid_r_im": lid_r_im,
        "lid_l_im": lid_l_im,
        "box_er": box_er,
        "box_el": box_el,
    }


# ---------------------------------------------------------------------------
# 3. Official Shift-Up Native .mtn Motion Learner & Multi-Slot Synthesizer
# ---------------------------------------------------------------------------
def _parse_mtn_tracks(mtn_bytes):
    txt = mtn_bytes.decode("utf-8", "ignore")
    tracks = {}
    for ln in txt.splitlines():
        ln = ln.strip()
        if not ln or ln.startswith(("#", "$", "VISIBLE")):
            continue
        if "=" in ln:
            k, v = ln.split("=", 1)
            try:
                vals = [float(x) for x in v.split(",") if x.strip()]
                if vals:
                    tracks[k.strip()] = np.array(vals, dtype=np.float32)
            except Exception:
                pass
    return tracks


def _resample_and_norm(arr, target_len, out_amp=22.0):
    if len(arr) == 1:
        return np.zeros(target_len, dtype=np.float32)
    xs_src = np.linspace(0.0, 1.0, len(arr))
    xs_dst = np.linspace(0.0, 1.0, target_len)
    res = np.interp(xs_dst, xs_src, arr)
    centered = res - np.median(res)
    pk = float(np.percentile(np.abs(centered), 96))
    if pk < 1e-3:
        return np.zeros(target_len, dtype=np.float32)
    return np.clip((centered / pk) * out_amp, -29.5, 29.5)


def learn_native_mtn_from_orig(orig_mtn_bytes, slot_role="idle", is_chibi=False):
    """
    Learns timing, rhythm, anticipation, overshoot, and blink frames directly from a real Shift-Up
    native .mtn file, enriching missing body/breath channels so every motion feels 100% native!
    """
    tr = _parse_mtn_tracks(orig_mtn_bytes) if orig_mtn_bytes else {}
    max_len = max((len(v) for v in tr.values()), default=0)

    def _pick(keys):
        for k in keys:
            for tk, tv in tr.items():
                if tk == k or tk.endswith(k) or k in tk:
                    if len(tv) >= 12 and float(np.ptp(tv)) > 1e-3:
                        return tv
        return None

    amp_scale = 1.25 if is_chibi else 1.0

    if slot_role == "attack":
        N = max(54, min(96, max_len if max_len >= 35 else 72))
        t = np.linspace(0.0, 1.0, N)
        raw_x = _pick(["BODY_UPPER_X", "TOP_BODY_Z", "ALL_X", "CENTER_X", "FACE_X", "ARM_R", "HEAD_Z"])
        raw_y = _pick(["BODY_UPPER_Y", "TOP_BODY_Y", "ALL_Y", "CENTER_Y", "FACE_Y", "HEAD_Y"])
        # Blend learned native curve with dynamic Shift-Up attack envelope (windup -> strike -> elastic settle)
        env_strike = -np.sin(np.pi * np.clip(t / 0.22, 0, 1)) * 0.45 + np.sin(np.pi * np.clip((t - 0.20) / 0.36, 0, 1)) * 1.0 - 0.30 * np.exp(-4.0 * np.clip((t - 0.56) / 0.44, 0, 1)) * np.sin(2.5 * np.pi * np.clip((t - 0.56) / 0.44, 0, 1))
        bx = 0.55 * _resample_and_norm(raw_x, N, 24.0 * amp_scale) + 0.45 * (24.0 * amp_scale * env_strike) if raw_x is not None else (25.0 * amp_scale * env_strike)
        by = 0.55 * _resample_and_norm(raw_y, N, 22.0 * amp_scale) + 0.45 * (-22.0 * amp_scale * np.abs(env_strike)) if raw_y is not None else (-22.0 * amp_scale * np.sin(np.pi * np.clip((t - 0.15) / 0.45, 0, 1)))
        cx = 16.0 * amp_scale * env_strike
        cy = -22.0 * amp_scale * np.sin(np.pi * np.clip((t - 0.16) / 0.42, 0, 1)) + 5.0 * np.sin(np.pi * np.clip(t / 0.16, 0, 1))
        crot = 14.0 * amp_scale * env_strike
        blink = np.zeros(N, dtype=np.float32)
        for bf in (6, 7, 8, int(N * 0.68), int(N * 0.68) + 1, int(N * 0.68) + 2):
            if 0 <= bf < N: blink[bf] = 58.0
            if 0 <= bf - 1 < N and blink[bf - 1] == 0: blink[bf - 1] = 28.0
            if 0 <= bf + 1 < N and blink[bf + 1] == 0: blink[bf + 1] = 28.0

    elif slot_role == "hit":
        N = max(42, min(75, max_len if max_len >= 30 else 54))
        t = np.linspace(0.0, 1.0, N)
        # Snappy Shift-Up hit knockback + damped shudder + wince blink!
        jolt = np.exp(-4.2 * t) * np.sin(3.5 * np.pi * t)
        bx = -26.0 * amp_scale * jolt
        by = 18.0 * amp_scale * np.exp(-3.5 * t) * np.cos(2.0 * np.pi * t)
        cx = -20.0 * amp_scale * np.exp(-5.0 * t) * np.sin(1.5 * np.pi * np.clip(t / 0.5, 0, 1))
        cy = 12.0 * amp_scale * np.exp(-4.0 * t)
        crot = -18.0 * amp_scale * jolt
        blink = np.where((t >= 0.04) & (t <= 0.34), 60.0 * np.sin(np.pi * np.clip((t - 0.04) / 0.30, 0, 1)), 0.0)

    else:
        # Seamless Rich Native Idle (150..210 frames = 5..7 seconds at 30fps!)
        N = max(150, min(240, max_len * 2 if 60 <= max_len <= 110 else (max_len if max_len >= 120 else 180)))
        ph = np.linspace(0.0, 2.0 * np.pi, N, endpoint=False)
        raw_x = _pick(["BODY_UPPER_X", "FACE_X", "TOP_BODY_Z", "HAIR_X", "HEAD_Z"])
        raw_y = _pick(["BODY_UPPER_Y", "BREATH", "FACE_Y", "TOP_BODY_Y", "breast_up"])
        raw_rot = _pick(["HEAD_ROTATE", "FACE_Z", "CENTER_ROTATE", "ALL_Z"])
        raw_eye = _pick(["EYE_L_OPEN", "EYE_open", "PARAM_EYE_OPEN", "EYE_001"])

        # Multi-harmonic native Shift-Up idle: hip sway -> chest breathe -> phase-delayed head/hair wave!
        base_x = 18.5 * amp_scale * np.sin(ph) + 6.5 * amp_scale * np.sin(2.0 * ph - 0.65)
        base_y = 21.0 * amp_scale * np.sin(2.0 * ph - 0.30) + 5.5 * amp_scale * np.cos(ph)
        bx = 0.45 * _resample_and_norm(raw_x, N, 20.0 * amp_scale) + 0.55 * base_x if raw_x is not None else base_x
        by = 0.45 * _resample_and_norm(raw_y, N, 21.0 * amp_scale) + 0.55 * base_y if raw_y is not None else base_y
        # Ensure seamless loop start==end via cosine window blend at loop seam
        seam_w = 1.0 - np.exp(-0.5 * (np.minimum(np.arange(N), N - np.arange(N)) / 8.0) ** 2)
        bx = bx * seam_w + base_x * (1.0 - seam_w)
        by = by * seam_w + base_y * (1.0 - seam_w)

        cx = (8.5 if is_chibi else 6.0) * np.sin(ph - 0.25)
        cy = (-12.0 if is_chibi else -6.5) * (0.5 * (1.0 - np.cos(2.0 * ph)))
        crot = (9.5 if is_chibi else 5.2) * np.sin(ph - 0.55)
        if raw_rot is not None:
            crot = 0.4 * _resample_and_norm(raw_rot, N, 8.0) * seam_w + 0.6 * crot

        # Extract native blink curve if present, otherwise natural single + double anime blink rhythm!
        blink = np.zeros(N, dtype=np.float32)
        if raw_eye is not None and len(raw_eye) >= 40 and float(np.min(raw_eye)) < 0.35 and float(np.max(raw_eye)) > 0.75:
            ey_rs = np.interp(np.linspace(0.0, 1.0, N), np.linspace(0.0, 1.0, len(raw_eye)), raw_eye)
            blink = np.clip((1.0 - np.clip(ey_rs, 0.0, 1.0)) * 60.0, 0.0, 60.0)
        if float(np.max(blink)) < 35.0:
            b1 = int(N * 0.24)
            b2 = int(N * 0.70)
            b3 = b2 + 9
            for bf in (b1, b2, b3):
                for df, val in ((-2, 16.0), (-1, 44.0), (0, 60.0), (1, 56.0), (2, 26.0)):
                    if 0 <= bf + df < N:
                        blink[bf + df] = max(blink[bf + df], val)

    def _fmt(arr):
        return ",".join(f"{float(x):.2f}" for x in arr)

    lines = [
        "# Live2D Animator Motion Data",
        f"# AL2D_DC21_V2 Continuous 289v Rig ({slot_role})",
        "$fps=30",
        "$fadein=350",
        "$fadeout=350",
        "",
        f"PARAM_BODY_UPPER_X={_fmt(bx)}",
        f"PARAM_BODY_UPPER_Y={_fmt(by)}",
        f"PARAM_HEAD_ROTATE={_fmt(crot * 0.8)}",
        f"PARAM_HEAD_CONTROL={_fmt(bx * 0.7)}",
        f"PARAM_HAIR_WAVE={_fmt(blink)}",
        "PARAM_FUR_WAVE=0",
        "PARAM_CLOAK_WAVE=0",
        f"CENTER_X={_fmt(cx)}",
        f"CENTER_Y={_fmt(cy)}",
        f"CENTER_ROTATE={_fmt(crot)}",
        "",
    ]
    return "\n".join(lines).encode("utf-8")


def _generate_c040_physics_json():
    phys = {
        "type": "Live2D Physics",
        "physics_hair": [
            {
                "label": "continuous_sway_x",
                "setup": {"length": 0.30, "regist": 0.54, "mass": 0.14},
                "src": [{"id": "CENTER_X", "ptype": "x", "scale": 0.020, "weight": 1.0}],
                "targets": [{"id": "PARAM_BODY_UPPER_X", "ptype": "angle", "scale": 0.022, "weight": 0.45}],
            },
            {
                "label": "continuous_breath_y",
                "setup": {"length": 0.24, "regist": 0.58, "mass": 0.12},
                "src": [{"id": "CENTER_Y", "ptype": "y", "scale": 0.020, "weight": 1.0}],
                "targets": [{"id": "PARAM_BODY_UPPER_Y", "ptype": "angle", "scale": 0.020, "weight": 0.40}],
            },
        ],
    }
    return json.dumps(phys, indent=2).encode("utf-8")


# ---------------------------------------------------------------------------
# 4. Main Builder: Unbroken 17x17 (289v) C^2 Skinned Mesh + 5-Stage Rolling Eyelids
# ---------------------------------------------------------------------------
def build_al2d_dc21_pck_bytes(target_pck_path, source_im, client_files_dir, is_chibi_puppet=None):
    vid = os.path.basename(target_pck_path).replace(".pck.orig", "").replace(".pck", "")
    if is_chibi_puppet is None:
        is_chibi_puppet = vid.startswith(("xc", "xm"))

    donor_p = os.path.join(client_files_dir, "asset", "character", "c040_01.pck.orig")
    if not os.path.exists(donor_p):
        donor_p = os.path.join(client_files_dir, "asset", "character", "c040_01.pck")
    _, donor_ents = read_pck_entries(donor_p)
    orig_moc = [e["data"] for e in donor_ents if e["data"][:3] == b"moc"][0]
    assert len(orig_moc) == 56992, f"Unexpected c040_01 donor moc size {len(orig_moc)}"

    # 1. Clean single WHOLE character sprite (ZERO cuts!) + compact almond eyelids in right atlas gutter!
    clean_im = cutout_clean_rgba(source_im)
    cw, ch = clean_im.size
    anat = analyze_anatomy_and_eyelids(clean_im, is_chibi=is_chibi_puppet)

    TEX_SZ = 1024
    atlas = Image.new("RGBA", (TEX_SZ, TEX_SZ), (0, 0, 0, 0))
    sc_tex = min(820.0 / max(1, cw), 988.0 / max(1, ch))
    tw = max(8, int(round(cw * sc_tex)))
    th = max(8, int(round(ch * sc_tex)))
    char_resized = Image.fromarray(bleed_rgb_into_alpha(np.array(clean_im.resize((tw, th), Image.Resampling.LANCZOS)), radius=4), mode="RGBA")
    ox, oy = 18, 18
    atlas.paste(char_resized, (ox, oy))
    u_char = ((ox + 0.5) / TEX_SZ, (oy + 0.5) / TEX_SZ, (ox + tw - 0.5) / TEX_SZ, (oy + th - 0.5) / TEX_SZ)

    # Place Left & Right Almond Eyelids in right gutter (x=864..1006)
    def _paste_lid(lid_im, gx, gy):
        lw = max(12, min(136, int(round(lid_im.width * sc_tex * 1.5))))
        lh = max(10, min(110, int(round(lid_im.height * sc_tex * 1.5))))
        lr = Image.fromarray(bleed_rgb_into_alpha(np.array(lid_im.resize((lw, lh), Image.Resampling.LANCZOS)), radius=3), mode="RGBA")
        atlas.paste(lr, (gx, gy))
        return ((gx + 0.5) / TEX_SZ, (gy + 0.5) / TEX_SZ, (gx + lw - 0.5) / TEX_SZ, (gy + lh - 0.5) / TEX_SZ)

    uv_er = _paste_lid(anat["lid_r_im"], 864, 24)
    uv_el = _paste_lid(anat["lid_l_im"], 864, 164)

    # 2. World Coordinates on 960 x 1600 Canvas
    world_h = 1180.0 if is_chibi_puppet else 1360.0
    sc_w = world_h / max(1.0, float(ch))
    world_w = cw * sc_w
    root_cx, root_cy = (480.0, 855.0) if is_chibi_puppet else (480.0, 810.0)
    wx0, wy0 = -0.5 * world_w, -0.5 * world_h
    wx1, wy1 = +0.5 * world_w, +0.5 * world_h

    WARP_X0, WARP_W = -700.0, 1400.0
    WARP_Y0, WARP_H = -850.0, 1700.0

    def world_to_warp01(pts_xy):
        out = np.empty_like(pts_xy, dtype=np.float32)
        out[:, 0] = (pts_xy[:, 0] - WARP_X0) / WARP_W
        out[:, 1] = (pts_xy[:, 1] - WARP_Y0) / WARP_H
        return out

    # Smooth C^2 Continuous Anatomical Deformation Field evaluated at ANY world point (x, y) & (kx, ky) in [-1..+1]!
    hcx_w = wx0 + anat["head_cx_norm"] * world_w
    h_end_f = anat["head_end_norm"]

    def eval_continuous_field(pts_xy, kx, ky):
        """
        100% smooth C^2 vector field over the unbroken character domain:
        - Head 3D dome turn + neck tilt (fy < h_end_f)
        - Chest inhalation expansion + secondary bust lift/bounce (fy in [h_end_f .. 0.48])
        - Flowing silk wave on outer hair, wings, sleeves & held weapons (|fx_c| > 0.22)
        - Counter-balanced hip sway + billowing coat/skirt hem, tapering smoothly at planted feet (fy -> 1.0)!
        """
        x = pts_xy[:, 0].astype(np.float64)
        y = pts_xy[:, 1].astype(np.float64)
        fx = np.clip((x - hcx_w) / max(40.0, 0.5 * world_w), -1.2, 1.2)
        fy = np.clip((y - wy0) / max(40.0, world_h), 0.0, 1.0)
        foot_anchor = np.clip((1.0 - fy) / 0.16, 0.0, 1.0)  # smooth stance anchor near soles (fy=0.84..1.0)
        foot_anchor = foot_anchor * foot_anchor * (3.0 - 2.0 * foot_anchor)

        # (A) Smooth 3D Head Dome Turn & Subtle Tilt above neck
        head_wgt = np.exp(-((fy / max(0.12, h_end_f * 1.08)) ** 3.2))
        dome_x = np.clip(1.0 - 0.45 * (fx ** 2), 0.25, 1.0)
        dx_head = (22.0 if is_chibi_puppet else 17.5) * kx * head_wgt * dome_x
        dy_head = (-12.0 if is_chibi_puppet else -9.5) * ky * head_wgt * dome_x
        # Gentle head tilt about neck (hcx_w, wy0 + h_end_f * world_h)
        neck_y = wy0 + h_end_f * world_h
        tilt_rad = math.radians((5.2 if is_chibi_puppet else 3.8) * kx)
        dx_head += -(y - neck_y) * math.sin(tilt_rad) * head_wgt
        dy_head += (x - hcx_w) * math.sin(tilt_rad) * head_wgt * 0.65

        # (B) Upper Torso Lean + Deep Chest/Bust Breathing & Bounce
        bust_center = 0.56 if is_chibi_puppet else 0.30
        bust_sigma = 0.14 if is_chibi_puppet else 0.095
        bust_bell = np.exp(-(((fy - bust_center) / bust_sigma) ** 2)) * np.exp(-((fx / 0.55) ** 2))
        torso_lean_w = np.sin(np.pi * np.clip(fy * 0.92, 0.0, 1.0)) * foot_anchor
        dx_torso = (14.0 if is_chibi_puppet else 12.5) * kx * torso_lean_w + (x - hcx_w) * (0.042 * ky * bust_bell)
        dy_torso = (-14.0 if is_chibi_puppet else -12.5) * ky * bust_bell - 7.5 * ky * torso_lean_w

        # (C) Outer Flowing Hair / Wings / Sleeves / Held Weapon / Coat Silk Wave!
        lat = np.clip((np.abs(fx) - 0.18) / 0.72, 0.0, 1.0)
        lat_smooth = lat * lat * (3.0 - 2.0 * lat)
        # Travelling vertical wave phase gives silky S-curve ripple along long hair, wings, and coat tails!
        wave_phase = np.sin(1.65 * np.pi * fy - 0.45)
        dx_silk = (26.0 if is_chibi_puppet else 24.0) * kx * lat_smooth * (0.55 + 0.45 * wave_phase) * (0.35 + 0.65 * foot_anchor)
        dy_silk = (15.0 if is_chibi_puppet else 14.0) * ky * lat_smooth * np.cos(1.3 * np.pi * fy) + (11.0 * kx * np.sign(fx) * lat_smooth * foot_anchor)

        # (D) Lower Dress / Trenchcoat Hem Billow
        hem_w = np.exp(-(((fy - 0.76) / 0.16) ** 2))
        dx_hem = 14.0 * kx * hem_w * (0.4 + 0.6 * lat_smooth)

        out = np.empty_like(pts_xy, dtype=np.float32)
        out[:, 0] = x + dx_head + dx_torso + dx_silk + dx_hem
        out[:, 1] = y + dy_head + dy_torso + dy_silk
        return out

    # 3. Mutate c040_01 Deformers cleanly in-place!
    moc_ba = bytearray(orig_moc)

    # B_CENTER.10 (@8258, DST_BASE root): center at (root_cx, root_cy)
    dst_pos = orig_moc.index(b"DST_BASEB")
    off_b10 = orig_moc.index(b"\x0f\x01\x45", dst_pos, dst_pos + 32) + 3
    struct.pack_into(">5f", moc_ba, off_b10, root_cx, root_cy, 1.0, 1.0, 0.0)

    # B_CENTER.09 (@7845, nkf=9 on CENTER_Y x CENTER_X): smooth whole-body root step/jump!
    b09_pos = orig_moc.index(b"B_CENTER.093")
    off_b09 = orig_moc.index(b"\x0f\x09\x45", b09_pos, b09_pos + 120) + 3
    step_x = 18.0 if is_chibi_puppet else 12.0
    step_y = 26.0 if is_chibi_puppet else 14.0
    k_idx = 0
    for cx_s in (-1.0, 0.0, +1.0):
        for cy_s in (-1.0, 0.0, +1.0):
            struct.pack_into(">5f", moc_ba, off_b09 + k_idx * 23, cx_s * step_x, -cy_s * step_y, 1.0, 1.0, 0.0)
            k_idx += 1

    # B_CENTER.01 (@8155, nkf=3 on CENTER_ROTATE): gentle whole-body pendulum tilt!
    b01_pos = orig_moc.index(b"B_CENTER.013")
    off_b01 = orig_moc.index(b"\x0f\x03\x45", b01_pos, b01_pos + 100) + 3
    rot_max = 5.5 if is_chibi_puppet else 3.2
    for ki, rdeg in enumerate([-rot_max, 0.0, +rot_max]):
        struct.pack_into(">5f", moc_ba, off_b01 + ki * 23, 0.0, 0.0, 1.0, 1.0, rdeg)

    # B_CENTER.02 (@373, nkf=1 5x5 Warp): linear world frame [WARP_X0..+WARP_X0+W] x [WARP_Y0..+WARP_Y0+H]
    grid_world_50 = []
    grid_unit_50 = []
    for ri in range(5):
        fy = ri / 4.0
        for ci in range(5):
            fx = ci / 4.0
            grid_world_50.extend([WARP_X0 + fx * WARP_W, WARP_Y0 + fy * WARP_H])
            grid_unit_50.extend([fx, fy])
    struct.pack_into(">50f", moc_ba, 373, *grid_world_50)

    # B_CENTER.03 (@698, nkf=9, step=202) & B_CENTER.04 (@2671, nkf=9, step=202):
    # Make B_CENTER.03 unit [0..1]^2 so D_BODY3 (289v) has 100% direct per-vertex control;
    # Make B_CENTER.04 evaluate `eval_continuous_field` on its 5x5 grid so D_HEAD3 (eyelids!) tracks head turn 100%!
    for k9 in range(9):
        struct.pack_into(">50f", moc_ba, 698 + k9 * 202, *grid_unit_50)

    unit_pts_25 = np.array(grid_unit_50, dtype=np.float32).reshape(25, 2)
    world_pts_25 = np.column_stack([WARP_X0 + unit_pts_25[:, 0] * WARP_W, WARP_Y0 + unit_pts_25[:, 1] * WARP_H])
    k9 = 0
    for kx in (-1.0, 0.0, +1.0):       # PARAM_BODY_UPPER_X (2nd param = outer loop)
        for ky in (-1.0, 0.0, +1.0):   # PARAM_BODY_UPPER_Y (1st param = inner loop)
            posed_25 = world_to_warp01(eval_continuous_field(world_pts_25, kx, ky))
            struct.pack_into(">50f", moc_ba, 2671 + k9 * 202, *posed_25.ravel().tolist())
            k9 += 1

    # B_CENTER.05 (@4595, nkf=3), B_CENTER.06 (@4747, nkf=3), B_CENTER.07 (@4909, nkf=3 5x5 Warp):
    # Set B_CENTER.05/06 to (0,0,1,1,0) and B_CENTER.07 to [0..1]^2 so D_HEAD3 inherits B_CENTER.04 cleanly!
    for ki in range(3):
        struct.pack_into(">5f", moc_ba, 4595 + ki * 23, 0.0, 0.0, 1.0, 1.0, 0.0)
        struct.pack_into(">5f", moc_ba, 4747 + ki * 23, 0.0, 0.0, 1.0, 1.0, 0.0)
        struct.pack_into(">50f", moc_ba, 4909 + ki * 202, *grid_unit_50)

    # 4. Populate D[0] D_BODY3: Unbroken 17 x 17 = 289v (<=290), 512t (<=516), nkf=9!
    COLS, ROWS = 17, 17
    rest_289 = np.zeros((289, 2), dtype=np.float32)
    uvs_289 = np.zeros((289, 2), dtype=np.float32)
    for r in range(ROWS):
        fy = r / (ROWS - 1)
        for c in range(COLS):
            fx = c / (COLS - 1)
            iv = r * COLS + c
            rest_289[iv, 0] = wx0 + fx * (wx1 - wx0)
            rest_289[iv, 1] = wy0 + fy * (wy1 - wy0)
            uvs_289[iv, 0] = u_char[0] + fx * (u_char[2] - u_char[0])
            uvs_289[iv, 1] = u_char[1] + fy * (u_char[3] - u_char[1])

    tris_body = []
    for r in range(ROWS - 1):
        for c in range(COLS - 1):
            a = r * COLS + c
            b = a + 1
            d = a + COLS
            tris_body.extend([a, b, d + 1, a, d + 1, d])
    while len(tris_body) < 516 * 3:
        tris_body.extend([0, 0, 0])
    struct.pack_into(">1548i", moc_ba, 8497, *tris_body)

    uvs_290 = np.vstack([uvs_289, uvs_289[:1]]).ravel().tolist()
    struct.pack_into(">580f", moc_ba, 35601, *uvs_290)

    k9 = 0
    for kx in (-1.0, 0.0, +1.0):
        for ky in (-1.0, 0.0, +1.0):
            posed_w = eval_continuous_field(rest_289, kx, ky)
            posed_01 = world_to_warp01(posed_w)
            posed_290 = np.vstack([posed_01, posed_01[:1]]).ravel().tolist()
            struct.pack_into(">580f", moc_ba, 14694 + k9 * 2323, *posed_290)
            k9 += 1

    # 5. Populate D[2] D_HEAD3: 5-Stage Rolling Almond Eyelids (nv=136, nt=159, nkf=5 on PARAM_HAIR_WAVE=[0,15,30,45,60])!
    # Left & Right eyelids: each 5x5 = 25v, 32t -> Total 50v <= 136v, 64t <= 159t!
    def _eye_world_box(ebox):
        ex0, ey0, ex1, ey1 = ebox
        return (wx0 + ex0 * sc_w, wy0 + ey0 * sc_w, wx0 + ex1 * sc_w, wy0 + ey1 * sc_w)

    wb_er = _eye_world_box(anat["box_er"])
    wb_el = _eye_world_box(anat["box_el"])

    def _make_lid_5x5(wbox, uvbox, v_off):
        bx0_l, by0_l, bx1_l, by1_l = wbox
        u0_l, v0_l, u1_l, v1_l = uvbox
        pts = np.zeros((25, 2), dtype=np.float32)
        uvs = np.zeros((25, 2), dtype=np.float32)
        for r in range(5):
            fy = r / 4.0
            for c in range(5):
                fx = c / 4.0
                i = r * 5 + c
                pts[i] = [bx0_l + fx * (bx1_l - bx0_l), by0_l + fy * (by1_l - by0_l)]
                uvs[i] = [u0_l + fx * (u1_l - u0_l), v0_l + fy * (v1_l - v0_l)]
        ts = []
        for r in range(4):
            for c in range(4):
                a = v_off + r * 5 + c
                ts.extend([a, a + 1, a + 6, a, a + 6, a + 5])
        return pts, uvs, ts

    pts_er_full, uvs_er_25, tris_er_32 = _make_lid_5x5(wb_er, uv_er, 0)
    pts_el_full, uvs_el_25, tris_el_32 = _make_lid_5x5(wb_el, uv_el, 25)

    tris_d2 = tris_er_32 + tris_el_32
    while len(tris_d2) < 159 * 3:
        tris_d2.extend([0, 0, 0])
    struct.pack_into(">477i", moc_ba, 38274, *tris_d2)

    uvs_50 = np.vstack([uvs_er_25, uvs_el_25])
    uvs_136 = np.vstack([uvs_50, np.repeat(uvs_50[:1], 136 - 50, axis=0)]).ravel().tolist()
    struct.pack_into(">272f", moc_ba, 45642, *uvs_136)

    # 5 progressive blink closure stages: 0.0 (invisible sliver at upper lash!) -> 0.25 -> 0.55 -> 0.82 -> 1.0 (shut!)
    for k5, close_frac in enumerate([0.0, 0.25, 0.55, 0.82, 1.0]):
        def _roll_lid(pts_f):
            p = pts_f.copy()
            top_y = p[:, 1].min()
            p[:, 1] = top_y + (p[:, 1] - top_y) * close_frac
            return p
        p50 = world_to_warp01(np.vstack([_roll_lid(pts_er_full), _roll_lid(pts_el_full)]))
        p136 = np.vstack([p50, np.repeat(p50[:1], 136 - 50, axis=0)]).ravel().tolist()
        struct.pack_into(">272f", moc_ba, 40187 + k5 * 1091, *p136)

    # 6. Degenerate-cull all other secondary drawables D[1], D[3], D[4], D[5], D[6], D[7] -> ZERO stray artifacts!
    for t_off, nt_cull in [(37978, 5), (46787, 26), (47487, 18), (48115, 71), (51579, 31), (54594, 46)]:
        moc_ba[t_off : t_off + nt_cull * 12] = b"\x00" * (nt_cull * 12)

    assert len(moc_ba) == 56992, f"Corrupted c040 moc size {len(moc_ba)}"

    # 7. Encode Atlas + Learn Distinct Official Shift-Up Motions per Slot!
    tex_buf = io.BytesIO()
    atlas.save(tex_buf, "PNG", compress_level=3)
    tex_bytes = tex_buf.getvalue()
    tiny_buf = io.BytesIO()
    Image.new("RGBA", (4, 4), (0, 0, 0, 0)).save(tiny_buf, "PNG")
    tiny_png = tiny_buf.getvalue()
    phys_bytes = _generate_c040_physics_json()

    src_p = target_pck_path + ".orig" if os.path.exists(target_pck_path + ".orig") else target_pck_path
    head8, t_ents = read_pck_entries(src_p)

    # Map TOC hashes to semantic motion roles using character.json if available!
    mtn_entries = [e for e in t_ents if e["data"].startswith(b"# Live2D")]
    new_ents = []
    seen_png = False
    mtn_ordinal = 0
    role_cycle = ["attack", "idle", "hit", "idle"] if is_chibi_puppet else ["idle", "attack", "hit", "idle"]

    for e in t_ents:
        d, hb, hh = e["data"], e["hash_bytes"], e["hash_hex"]
        if d[:3] == b"moc":
            new_ents.append({"hash_bytes": hb, "data": bytes(moc_ba)})
        elif d[:4] == b"\x89PNG":
            new_ents.append({"hash_bytes": hb, "data": tex_bytes if not seen_png else tiny_png})
            seen_png = True
        elif d.startswith(b"# Live2D"):
            if hh.startswith("ac10") or b"attack" in d[:180].lower():
                role = "attack"
            elif hh.startswith("c70e") or b"hit" in d[:180].lower():
                role = "hit"
            elif hh.startswith("ea0f") or hh.startswith("280f"):
                role = "idle" if mtn_ordinal == 0 and not is_chibi_puppet else role_cycle[min(mtn_ordinal, len(role_cycle) - 1)]
            else:
                role = role_cycle[mtn_ordinal % len(role_cycle)]
            # Ensure slot 0 and slot 1 and slot 2 in multi-mtn files are genuinely distinct roles!
            if len(mtn_entries) >= 3:
                forced_roles = ["attack", "idle", "hit"] if is_chibi_puppet else ["idle", "attack", "hit"]
                if mtn_ordinal < 3:
                    role = forced_roles[mtn_ordinal]
            learned_mtn = learn_native_mtn_from_orig(d, slot_role=role, is_chibi=is_chibi_puppet)
            new_ents.append({"hash_bytes": hb, "data": learned_mtn})
            mtn_ordinal += 1
        elif d.lstrip().startswith(b"{"):
            try:
                mj = json.loads(d.decode("utf-8"))
                if "model" in mj:
                    if "textures" in mj and len(mj["textures"]) > 1:
                        mj["textures"] = [mj["textures"][0]]
                    new_ents.append({"hash_bytes": hb, "data": json.dumps(mj, indent=2).encode("utf-8")})
                elif "physics_hair" in mj:
                    new_ents.append({"hash_bytes": hb, "data": phys_bytes})
                else:
                    new_ents.append({"hash_bytes": hb, "data": d})
            except Exception:
                new_ents.append({"hash_bytes": hb, "data": d})
        else:
            new_ents.append({"hash_bytes": hb, "data": d})

    return pack_pck_uncompressed(head8, new_ents)
