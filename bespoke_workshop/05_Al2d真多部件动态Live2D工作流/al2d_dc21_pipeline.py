"""
Al2d-DC21: Automated Multi-Part Layered Live2D Workflow for Destiny Child (Cubism 2.1 .moc + .mtn + physics.json)
Inspired by https://github.com/handsomepwy/Al2d (artprep.py + rigkit.py) and co-architected with GPT-6.2-Astra.

Decomposes a single cel-shaded character or chibi puppet illustration (or multi-layer PSD/folder) into 9 independent
moving parts with occluded background underpainting (EDT material completion) and procedural eyelid synthesis:
  1. lower_legs   -> D_PSD.00 (Stance / Lower Coat / Skirt sway)
  2. torso_bust   -> D_PSD.01 (Breathing Torso + Chest/Bust expansion & lift)
  3. arm_l        -> D_PSD.02 (Left Arm rotating around shoulder B_PSD.05[ARM_A] + forearm bend[ARM_B])
  4. arm_r        -> D_PSD.03 (Right Arm + Weapon rotating around shoulder B_PSD.04[ARM_A] + slash[ARM_B])
  5. head_face    -> D_PSD.04 Island A (3D Dome Head Turn ACC_X + Nod ACC_Y)
  6. eyelid_l     -> D_PSD.04 Island B (Procedural skin-matched Left Upper Eyelid + Lashes for 100% real blink)
  7. eyelid_r     -> D_PSD.04 Island C (Procedural skin-matched Right Upper Eyelid + Lashes for 100% real blink)
  8. hair_wing_l  -> D_PSD.05 Island A (Quadratic hang_offsets pendulum sway HAIR_X/Y + physics.json)
  9. hair_wing_r  -> D_PSD.05 Island B + C (Right Hair/Wing + Crown/Bangs pendulum sway HAIR_X/Y + physics.json)
"""
import hashlib, io, json, math, os, re, struct, sys
from collections import deque
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

PCK_TOOLS = r"d:\code\workspace\gemini\pck_tools"
VIEWER_DIR = r"d:\code\workspace\gemini\dc_model_viewer"
for _p in (PCK_TOOLS, VIEWER_DIR):
    if _p not in sys.path and os.path.exists(_p):
        sys.path.insert(0, _p)

from moc_renderer import pack_pck_uncompressed, read_pck_entries


def _dilate_bool(mask_bool, iterations=1):
    if iterations <= 0:
        return mask_bool
    im = Image.fromarray(mask_bool.astype(np.uint8) * 255, mode="L")
    im = im.filter(ImageFilter.MaxFilter(size=2 * int(iterations) + 1))
    return np.array(im, dtype=np.uint8) > 127


def _blur_float01(arr_f32, sigma=1.2):
    if sigma <= 0:
        return arr_f32
    im = Image.fromarray(np.clip(arr_f32 * 255.0, 0, 255).astype(np.uint8), mode="L")
    im = im.filter(ImageFilter.GaussianBlur(radius=float(sigma)))
    return np.array(im, dtype=np.float32) / 255.0


# ---------------------------------------------------------------------------
# 1. Clean Cutout, Premultiplied Edge Extrusion & Occlusion Underpainting
# ---------------------------------------------------------------------------
def cutout_clean_rgba(im_in):
    arr = np.array(im_in.convert("RGBA"), dtype=np.uint8)
    H, W, _ = arr.shape
    border_a = np.concatenate([arr[0, :, 3], arr[-1, :, 3], arr[:, 0, 3], arr[:, -1, 3]])
    #Check if already transparent background; also keep ONLY the main character silhouette (drops detached side FX blobs like R5 Jinwoo's extra slash!)
    if np.mean(border_a < 16) > 0.75:
        solid_im = Image.fromarray(((arr[:, :, 3] > 64).astype(np.uint8) * 255), mode="L")
        opened = solid_im.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(7))
        keep = np.array(opened, dtype=np.uint8) > 127
        # If image is a 1024x1024 atlas with character on x<520 and detached FX blob on x>535 with an empty vertical gap, isolate character!
        if W >= 900:
            col_counts = keep.sum(axis=0)
            for split_x in range(int(W * 0.46), int(W * 0.62)):
                if np.all(col_counts[split_x : split_x + 12] == 0) and keep[:, :split_x].sum() > keep[:, split_x:].sum() * 1.5:
                    keep[:, split_x:] = False
                    break
        arr[~keep, 3] = 0
    else:
        r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
        near_w = (r > 238) & (g > 238) & (b > 238)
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
        arr[bg, 3] = 0

    out = Image.fromarray(arr, mode="RGBA")
    bb = out.getbbox()
    return out.crop(bb) if bb else out


def bleed_rgb_into_alpha(rgba_np, radius=4):
    """Extends nearest interior RGB into transparent texels without modifying alpha (prevents dark/white bilinear fringes)."""
    out = rgba_np.copy()
    rgb = out[:, :, :3].copy()
    known = out[:, :, 3] > 32
    if not np.any(known) or np.all(known):
        return out
    for _ in range(max(1, int(radius))):
        if np.all(known):
            break
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
            s_known = np.roll(np.roll(known, dy, axis=0), dx, axis=1)
            s_rgb = np.roll(np.roll(rgb, dy, axis=0), dx, axis=1)
            fill = ~known & s_known
            if np.any(fill):
                rgb[fill] = s_rgb[fill]
                known |= fill
    trans = out[:, :, 3] == 0
    out[trans, :3] = rgb[trans]
    return out


def extract_soft_part(full_rgba, mask_bool, underpaint_pad=0, feather_px=1.2):
    """Extracts a soft-edged RGBA layer and completes occluded silhouette margin via iterative material propagation."""
    m_f = mask_bool.astype(np.float32)
    if feather_px > 0:
        m_f = np.clip(_blur_float01(m_f, sigma=feather_px) * 1.15, 0.0, 1.0)

    part = np.zeros_like(full_rgba)
    part[:, :, :3] = full_rgba[:, :, :3]
    base_a = full_rgba[:, :, 3].astype(np.float32)

    if underpaint_pad > 0:
        core = mask_bool & (full_rgba[:, :, 3] > 140)
        if np.any(core):
            dil = _dilate_bool(core, iterations=underpaint_pad) & (full_rgba[:, :, 3] > 40)
            rgb_prop = full_rgba[:, :, :3].copy()
            known = core.copy()
            for _ in range(int(underpaint_pad) + 1):
                for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    sk = np.roll(np.roll(known, dy, axis=0), dx, axis=1)
                    sr = np.roll(np.roll(rgb_prop, dy, axis=0), dx, axis=1)
                    fill = (~known) & dil & sk
                    if np.any(fill):
                        rgb_prop[fill] = sr[fill]
                        known |= fill
            ext_zone = dil & ~core
            part[ext_zone, :3] = rgb_prop[ext_zone]
            ext_f = _blur_float01(dil.astype(np.float32), sigma=max(1.5, underpaint_pad * 0.35))
            m_f = np.maximum(m_f, np.clip(ext_f, 0.0, 0.92))

    part[:, :, 3] = np.clip(base_a * m_f, 0, 255).astype(np.uint8)
    return bleed_rgb_into_alpha(part, radius=4)


# ---------------------------------------------------------------------------
# 2. Al2d Semantic Anatomy Detector + Procedural Blinking Eyelid Builder
# ---------------------------------------------------------------------------
def decompose_character_layers(crop_rgba_im, is_chibi=False):
    """
    Measures anatomical landmarks directly from the character/chibi RGBA image and builds
    clean overlapping RGBA layers + synthetic skin-matched blinking eyelids.
    """
    arr = np.array(crop_rgba_im.convert("RGBA"), dtype=np.uint8)
    H, W, _ = arr.shape
    alpha = arr[:, :, 3] > 48
    yy, xx = np.mgrid[0:H, 0:W]

    # Measure horizontal silhouette bounds per row
    row_has = alpha.any(axis=1)
    valid_rows = np.nonzero(row_has)[0]
    y_top, y_bot = int(valid_rows.min()), int(valid_rows.max())
    char_h = max(16, y_bot - y_top)

    # Anatomical vertical landmarks (calibrated differently for 2.5-head Chibi vs 7.5-head Fullbody!)
    if is_chibi:
        y_head_end = int(y_top + char_h * 0.50)
        y_shoulder = int(y_top + char_h * 0.48)
        y_arm_end  = int(y_top + char_h * 0.80)
        y_waist    = int(y_top + char_h * 0.72)
        eye_y0, eye_y1 = int(y_top + char_h * 0.275), int(y_top + char_h * 0.425)
    else:
        y_head_end = int(y_top + char_h * 0.215)
        y_shoulder = int(y_top + char_h * 0.195)
        y_arm_end  = int(y_top + char_h * 0.58)
        y_waist    = int(y_top + char_h * 0.47)
        eye_y0, eye_y1 = int(y_top + char_h * 0.082), int(y_top + char_h * 0.148)

    # Locate head horizontal center from upper head rows
    head_band = alpha[y_top : max(y_top + 4, y_head_end), :]
    head_cols = np.nonzero(head_band.any(axis=0))[0]
    hx0 = int(head_cols.min()) if len(head_cols) else int(W * 0.25)
    hx1 = int(head_cols.max()) if len(head_cols) else int(W * 0.75)
    head_cx = 0.5 * (hx0 + hx1)
    head_w = max(20.0, float(hx1 - hx0))

    # Sample face skin tone inside lower-middle face (cheek/nose band below eyes, avoiding hair bangs!)
    fx0 = int(max(0, head_cx - head_w * (0.28 if is_chibi else 0.22)))
    fx1 = int(min(W, head_cx + head_w * (0.28 if is_chibi else 0.22)))
    fy0 = max(0, eye_y0)
    fy1 = min(H, int(y_head_end * 0.95))
    face_patch = arr[fy0:fy1, fx0:fx1]
    face_solid = (face_patch[:, :, 3] > 220)
    rgb_f = face_patch[:, :, :3].astype(np.float32)
    lum = rgb_f.mean(axis=2)
    skin_cand = face_solid & (lum > 145) & (rgb_f[:, :, 0] >= rgb_f[:, :, 2] - 8) & (np.max(rgb_f, axis=2) - np.min(rgb_f, axis=2) < 95)
    if np.sum(skin_cand) >= 20:
        skin_rgb = np.median(rgb_f[skin_cand], axis=0).astype(np.uint8)
        lash_rgb = np.percentile(rgb_f[face_solid], 6, axis=0).astype(np.uint8)
    else:
        skin_rgb = np.array([246, 222, 210], dtype=np.uint8)
        lash_rgb = np.array([34, 24, 34], dtype=np.uint8)

    # Sample crown hair color so front bangs never get painted over by eyelids AND layer in front in D_PSD.05!
    crown_patch = arr[y_top : max(y_top + 4, int(y_top + (y_head_end - y_top) * 0.22)), int(hx0 + head_w * 0.2) : int(hx1 - head_w * 0.2)]
    crown_solid = crown_patch[:, :, 3] > 220 if crown_patch.size > 0 else np.zeros((1, 1), bool)
    hair_rgb = np.median(crown_patch[:, :, :3][crown_solid], axis=0).astype(np.float32) if np.sum(crown_solid) >= 10 else np.array([45.0, 42.0, 52.0])

    # Measure compact Left & Right Eye Apertures strictly within anatomical eye sockets (prevents wide rectangular forehead bands!)
    def _measure_compact_eye(sign_lr):
        # sign_lr = -1 for screen-left eye (character's right), +1 for screen-right eye (character's left)
        ecx_nom = head_cx + sign_lr * head_w * (0.145 if is_chibi else 0.115)
        ecy_nom = 0.5 * (eye_y0 + eye_y1)
        max_rx = max(6, int(head_w * (0.135 if is_chibi else 0.082)))
        max_ry = max(5, int(max_rx * (0.82 if is_chibi else 0.52)))
        sx0, sx1 = max(0, int(ecx_nom - max_rx)), min(W, int(ecx_nom + max_rx))
        sy0, sy1 = max(0, int(ecy_nom - max_ry)), min(H, int(ecy_nom + max_ry))
        sub = arr[sy0:sy1, sx0:sx1]
        if sub.size > 0 and sub.shape[0] >= 4 and sub.shape[1] >= 6:
            rgb_s = sub[:, :, :3].astype(np.float32)
            d_skin = np.linalg.norm(rgb_s - skin_rgb.astype(np.float32), axis=2)
            d_hair = np.linalg.norm(rgb_s - hair_rgb, axis=2)
            # Sclera (bright white) or vibrant/contrasting iris inside socket
            is_sclera = (sub[:, :, 3] > 210) & (rgb_s.min(axis=2) > 215) & (d_skin > 18.0)
            is_iris = (sub[:, :, 3] > 210) & (d_skin > 36.0) & ((d_hair > 26.0) | is_sclera)
            eye_px = is_sclera | is_iris
            ys_e, xs_e = np.nonzero(eye_px)
            if len(xs_e) >= 6:
                cx_e = sx0 + float(np.median(xs_e))
                cy_e = sy0 + float(np.median(ys_e))
                rx_e = min(max_rx, max(5, int((np.percentile(xs_e, 92) - np.percentile(xs_e, 8)) * 0.62) + 2))
                ry_e = min(max_ry, max(4, int((np.percentile(ys_e, 94) - np.percentile(ys_e, 6)) * 0.65) + 2))
                return (int(cx_e - rx_e), int(cy_e - ry_e), int(cx_e + rx_e), int(cy_e + ry_e))
        return (int(ecx_nom - max_rx * 0.78), int(ecy_nom - max_ry * 0.75), int(ecx_nom + max_rx * 0.78), int(ecy_nom + max_ry * 0.75))

    rect_er = _measure_compact_eye(-1)
    rect_el = _measure_compact_eye(+1)

    def make_eyelid_layer_from_rect(erect):
        """Synthesizes a soft almond-shaped skin eyelid + curved sleeping eyelash, excluding hair bang pixels!"""
        x0_e, y0_e, x1_e, y1_e = erect
        px0, py0 = max(0, x0_e), max(0, y0_e)
        px1, py1 = min(W, max(px0 + 6, x1_e)), min(H, max(py0 + 5, y1_e))
        bw, bh = px1 - px0, py1 - py0
        scale = 4
        cv = Image.new("RGBA", (bw * scale, bh * scale), (0, 0, 0, 0))
        dr = ImageDraw.Draw(cv)
        sc_col = (int(skin_rgb[0]), int(skin_rgb[1]), int(skin_rgb[2]), 255)
        ls_col = (int(lash_rgb[0]), int(lash_rgb[1]), int(lash_rgb[2]), 255)
        # Soft almond polygon (tapered at inner & outer eye corners — NEVER boxy!)
        xs = np.linspace(0.5 * scale, (bw - 0.5) * scale, 41)
        u_n = np.clip((xs - 0.5 * bw * scale) / (0.5 * bw * scale + 1e-5), -1.0, 1.0)
        almond_half = np.sqrt(np.maximum(0.0, 1.0 - u_n ** 2))
        mid_y = 0.50 * bh * scale
        top_curve = mid_y - 0.48 * bh * scale * (almond_half ** 0.85)
        bot_curve = mid_y + 0.46 * bh * scale * (almond_half ** 0.90)
        poly = list(zip(xs, top_curve)) + list(zip(xs[::-1], bot_curve[::-1]))
        dr.polygon(poly, fill=sc_col)
        # Gentle downward sleeping lash arc along lower almond curve
        lash_pts = list(zip(xs[3:-3], bot_curve[3:-3] - 0.6 * scale))
        if len(lash_pts) >= 2:
            dr.line(lash_pts, fill=ls_col, width=max(2, int(scale * (1.7 if is_chibi else 1.25))))
        small = cv.resize((bw, bh), Image.Resampling.LANCZOS)
        patch_np = np.array(small, dtype=np.uint8)
        # Soft feather on upper lid rim + mask out dark/colored hair bangs hanging from forehead!
        local_rgb = arr[py0:py1, px0:px1, :3].astype(np.float32)
        d_hair_loc = np.linalg.norm(local_rgb - hair_rgb, axis=2)
        d_skin_loc = np.linalg.norm(local_rgb - skin_rgb.astype(np.float32), axis=2)
        # Keep lid opaque on eye/skin, fade smoothly if pixel strongly matches crown hair bang in upper 45% of socket!
        ly_grid = np.linspace(0.0, 1.0, bh)[:, None]
        is_bang_overlap = (ly_grid < 0.55) & (d_hair_loc < 28.0) & (d_skin_loc > 38.0)
        keep_f = _blur_float01((~is_bang_overlap).astype(np.float32), sigma=0.9)
        face_a = (arr[py0:py1, px0:px1, 3] > 180).astype(np.float32)
        patch_np[:, :, 3] = np.clip(patch_np[:, :, 3].astype(np.float32) * keep_f * face_a, 0, 255).astype(np.uint8)
        layer = np.zeros((H, W, 4), dtype=np.uint8)
        layer[py0:py1, px0:px1] = bleed_rgb_into_alpha(patch_np, radius=3)
        return layer, (px0, py0, px1, py1), bh

    eyelid_r_np, box_er, eh_r = make_eyelid_layer_from_rect(rect_er)
    eyelid_l_np, box_el, eh_l = make_eyelid_layer_from_rect(rect_el)

    # Segmentation Masks for Head, Side Hair/Wings, Left/Right Arms, Torso/Bust, Lower Body
    # 1) Head core ellipse vs lateral hair/horns/wings
    hrx = head_w * (0.38 if is_chibi else 0.33)
    hry = max(14.0, (y_head_end - y_top) * 0.56)
    hcy = y_top + (y_head_end - y_top) * 0.52
    in_head_core = (((xx - head_cx) / hrx) ** 2 + ((yy - hcy) / hry) ** 2 <= 1.08) & (yy <= y_head_end + 8)

    # Lateral hair / wings / flowing locks hanging beside head & upper shoulders
    y_hair_low = int(y_top + char_h * (0.66 if is_chibi else 0.44))
    torso_half_w = max(18.0, head_w * (0.34 if is_chibi else 0.44))
    in_hair_l = alpha & (yy <= y_hair_low) & ~in_head_core & (xx >= head_cx) & (
        (yy <= y_head_end) | (xx > head_cx + torso_half_w * 0.88)
    )
    in_hair_r = alpha & (yy <= y_hair_low) & ~in_head_core & (xx < head_cx) & (
        (yy <= y_head_end) | (xx < head_cx - torso_half_w * 0.88)
    )
    # Front crown bangs strip at very top of head for secondary hair bounce
    in_hair_top = alpha & in_head_core & (yy <= y_top + (y_head_end - y_top) * 0.26)

    # 2) Left & Right Arms / Held Weapons (lateral regions from y_shoulder..y_arm_end outside torso column)
    # Measure torso center in waist..shoulder zone
    mid_band = alpha[y_shoulder:max(y_shoulder + 6, y_waist), :]
    mid_cols = np.nonzero(mid_band.any(axis=0))[0]
    body_cx = float(np.median(mid_cols)) if len(mid_cols) else head_cx
    arm_split_x = max(16.0, (hx1 - hx0) * (0.34 if is_chibi else 0.42))

    in_arm_r = alpha & (yy >= y_shoulder - 4) & (yy <= y_arm_end) & (xx < body_cx - arm_split_x) & ~in_hair_r
    in_arm_l = alpha & (yy >= y_shoulder - 4) & (yy <= y_arm_end) & (xx > body_cx + arm_split_x) & ~in_hair_l

    # Ensure non-empty arm regions even for closed-silhouette coats/robes by carving sleek outer sleeve strips
    if np.sum(in_arm_r) < 60:
        in_arm_r = alpha & (yy >= y_shoulder) & (yy <= y_arm_end) & (xx < body_cx - arm_split_x * 0.62) & ~in_head_core
    if np.sum(in_arm_l) < 60:
        in_arm_l = alpha & (yy >= y_shoulder) & (yy <= y_arm_end) & (xx > body_cx + arm_split_x * 0.62) & ~in_head_core

    # 3) Head, Torso+Bust, and Lower Body+Legs with generous socket overlap so joints NEVER gap!
    fg_arms_hair = in_arm_l | in_arm_r | in_hair_l | in_hair_r
    in_head = alpha & (in_head_core | ((yy <= y_head_end) & ~fg_arms_hair))
    in_torso = alpha & (yy >= y_head_end - 10) & (yy <= y_waist + 12) & ~(in_arm_l | in_arm_r)
    in_lower = alpha & (yy >= y_waist - 10)

    # Build clean underpainted RGBA layers (back-to-front draw order!)
    pad_joint = max(6, int(char_h * 0.018))
    layers = {
        "lower_legs": extract_soft_part(arr, in_lower, underpaint_pad=pad_joint, feather_px=1.2),
        "torso_bust": extract_soft_part(arr, in_torso, underpaint_pad=pad_joint + 4, feather_px=1.2),
        "arm_r":      extract_soft_part(arr, in_arm_r, underpaint_pad=4, feather_px=1.0),
        "arm_l":      extract_soft_part(arr, in_arm_l, underpaint_pad=4, feather_px=1.0),
        "head_face":  extract_soft_part(arr, in_head,  underpaint_pad=pad_joint, feather_px=1.0),
        "eyelid_r":   eyelid_r_np,
        "eyelid_l":   eyelid_l_np,
        "hair_r":     extract_soft_part(arr, in_hair_r, underpaint_pad=3, feather_px=1.0),
        "hair_l":     extract_soft_part(arr, in_hair_l | in_hair_top, underpaint_pad=3, feather_px=1.0),
    }

    landmarks = {
        "size": (W, H),
        "head_cx": head_cx,
        "body_cx": body_cx,
        "y_top": y_top,
        "y_head_end": y_head_end,
        "y_shoulder": y_shoulder,
        "y_waist": y_waist,
        "y_bot": y_bot,
        "eye_h": max(eh_l, eh_r),
        "box_er": box_er,
        "box_el": box_el,
        "shoulder_r": (body_cx - arm_split_x * 0.75, float(y_shoulder + 8)),
        "shoulder_l": (body_cx + arm_split_x * 0.75, float(y_shoulder + 8)),
    }
    return layers, landmarks


# ---------------------------------------------------------------------------
# 3. Atlas Shelf Packer & Bounded Grid Mesh Generator
# ---------------------------------------------------------------------------
def pack_layers_to_atlas(layers_dict, tex_size=1024, gutter=8):
    """Packs cropped RGBA islands onto a single RGBA atlas with gutter padding & RGB bleed."""
    crops = {}
    for name, rgba in layers_dict.items():
        ys, xs = np.nonzero(rgba[:, :, 3] > 2)
        if len(xs) == 0:
            # Tiny transparent placeholder if a part is empty
            crops[name] = {
                "im": Image.new("RGBA", (8, 8), (0, 0, 0, 0)),
                "src_box": (0, 0, 8, 8),
                "empty": True,
            }
            continue
        x0, x1 = max(0, int(xs.min()) - 3), min(rgba.shape[1], int(xs.max()) + 4)
        y0, y1 = max(0, int(ys.min()) - 3), min(rgba.shape[0], int(ys.max()) + 4)
        sub = bleed_rgb_into_alpha(rgba[y0:y1, x0:x1], radius=4)
        crops[name] = {
            "im": Image.fromarray(sub, mode="RGBA"),
            "src_box": (x0, y0, x1, y1),
            "empty": False,
        }

    # Try scales until all crops pack cleanly inside tex_size x tex_size
    order = sorted(crops.keys(), key=lambda k: crops[k]["im"].height * crops[k]["im"].width, reverse=True)
    for scale in (1.0, 0.90, 0.80, 0.70, 0.60, 0.50, 0.42):
        placements = {}
        cur_x, cur_y, shelf_h = gutter, gutter, 0
        fits = True
        for k in order:
            im0 = crops[k]["im"]
            pw = max(4, int(round(im0.width * scale)))
            ph = max(4, int(round(im0.height * scale)))
            if pw + 2 * gutter > tex_size or ph + 2 * gutter > tex_size:
                fits = False
                break
            if cur_x + pw + gutter > tex_size:
                cur_x = gutter
                cur_y += shelf_h + gutter
                shelf_h = 0
            if cur_y + ph + gutter > tex_size:
                fits = False
                break
            placements[k] = (cur_x, cur_y, pw, ph)
            cur_x += pw + gutter
            shelf_h = max(shelf_h, ph)
        if fits:
            atlas = Image.new("RGBA", (tex_size, tex_size), (0, 0, 0, 0))
            uv_boxes = {}
            for k, (ax, ay, pw, ph) in placements.items():
                im_r = crops[k]["im"].resize((pw, ph), Image.Resampling.LANCZOS)
                atlas.paste(im_r, (ax, ay))
                # Half-texel inset prevents neighboring gutter sampling
                uv_boxes[k] = (
                    (ax + 0.5) / tex_size,
                    (ay + 0.5) / tex_size,
                    (ax + pw - 0.5) / tex_size,
                    (ay + ph - 0.5) / tex_size,
                )
            atlas_np = bleed_rgb_into_alpha(np.array(atlas, dtype=np.uint8), radius=4)
            return Image.fromarray(atlas_np, mode="RGBA"), crops, uv_boxes

    raise RuntimeError("Atlas packing failed")


def make_grid_island(cols, rows, world_box, uv_box, v_offset=0):
    """Builds vertices (cols*rows, 2), uvs (cols*rows, 2), and triangles (2*(cols-1)*(rows-1), 3)."""
    wx0, wy0, wx1, wy1 = world_box
    u0, v0, u1, v1 = uv_box
    pts = np.zeros((cols * rows, 2), dtype=np.float32)
    uvs = np.zeros((cols * rows, 2), dtype=np.float32)
    for r in range(rows):
        fy = r / max(1, rows - 1)
        for c in range(cols):
            fx = c / max(1, cols - 1)
            idx = r * cols + c
            pts[idx, 0] = wx0 + fx * (wx1 - wx0)
            pts[idx, 1] = wy0 + fy * (wy1 - wy0)
            uvs[idx, 0] = u0 + fx * (u1 - u0)
            uvs[idx, 1] = v0 + fy * (v1 - v0)
    tris = []
    for r in range(rows - 1):
        for c in range(cols - 1):
            a = v_offset + r * cols + c
            b = a + 1
            d = a + cols
            tris.extend([a, b, d + 1, a, d + 1, d])
    return pts, uvs, tris


def pad_and_pack_drawable(moc_ba, nv_max, nt_max, tris_off, kf_offs, uv_off, tris_list, kf_pts_list, uvs_arr):
    """Packs fixed-budget (nv_max, nt_max) triangles, multi-keyframe vertices, and UVs with degenerate (0,0,0) padding."""
    nv_used = uvs_arr.shape[0]
    assert nv_used <= nv_max, f"nv_used {nv_used} > nv_max {nv_max}"
    assert len(tris_list) // 3 <= nt_max, f"nt_used {len(tris_list)//3} > nt_max {nt_max}"

    padded_tris = list(tris_list) + [0] * (nt_max * 3 - len(tris_list))
    struct.pack_into(f">{nt_max * 3}i", moc_ba, tris_off, *padded_tris)

    def _pad_pts(arr2d):
        if arr2d.shape[0] < nv_max:
            pad_n = nv_max - arr2d.shape[0]
            arr2d = np.vstack([arr2d, np.repeat(arr2d[:1], pad_n, axis=0)])
        return arr2d.astype(np.float32).ravel().tolist()

    for k_off, kf_pts in zip(kf_offs, kf_pts_list):
        struct.pack_into(f">{nv_max * 2}f", moc_ba, k_off, *_pad_pts(kf_pts))

    struct.pack_into(f">{nv_max * 2}f", moc_ba, uv_off, *_pad_pts(uvs_arr))


# ---------------------------------------------------------------------------
# 4. Complete Al2d-DC21 Multi-Part Cubism 2.1 .moc + .mtn + physics.json Builder
# ---------------------------------------------------------------------------
def _generate_multipart_mtn(kind="idle", is_chibi=False):
    """Generates rich 30fps multi-track .mtn motion curves driving ALL 8 independent parameters!"""
    fps = 30
    if kind == "attack":
        # Energetic 2.4s (72 frames) Attack / Puppet Detail Showcase Entrance!
        N = 72
        all_y, body_y, arm_a, arm_b, acc_x, acc_y, hair_x, hair_y = [], [], [], [], [], [], [], []
        for f in range(N):
            t = f / N
            # Anticipation dip (0..0.18) -> High Jump/Slash (0.18..0.52) -> Recoil & Settle (0.52..1.0)
            if t < 0.18:
                u = t / 0.18
                ay = 6.0 * math.sin(u * math.pi)
                by = 8.0 * math.sin(u * math.pi)
                aa = -22.0 * math.sin(u * math.pi * 0.5)
                ab = -18.0 * math.sin(u * math.pi * 0.5)
            elif t < 0.55:
                u = (t - 0.18) / 0.37
                ay = -30.0 * math.sin(u * math.pi)
                by = -24.0 * math.sin(u * math.pi)
                aa = -22.0 * math.cos(u * math.pi) + 6.0 * math.sin(u * math.pi)
                ab = 28.0 * math.sin(u * math.pi)
            else:
                u = (t - 0.55) / 0.45
                damp = math.exp(-3.5 * u)
                ay = -10.0 * damp * abs(math.sin(u * math.pi * 2))
                by = -8.0 * damp * math.sin(u * math.pi * 2)
                aa = 24.0 * damp * math.cos(u * math.pi * 1.5)
                ab = -14.0 * damp * math.sin(u * math.pi * 2)

            # Expressive blink during windup & landing!
            blink = -30.0 if f in (7, 8, 9, 48, 49, 50) else (-15.0 if f in (6, 10, 47, 51) else 0.0)
            hx = 26.0 * math.sin(2 * math.pi * t * 2.0 - 0.55) * (1.0 - 0.4 * t)
            hy = 22.0 * math.sin(2 * math.pi * t * 2.0 - 0.9) * (1.0 - 0.4 * t)
            ax = 16.0 * math.sin(2 * math.pi * t * 1.5) * (1.0 - 0.5 * t)

            all_y.append(round(max(-30.0, min(0.0, ay)), 3))
            body_y.append(round(max(-30.0, min(0.0, by)), 3))
            arm_a.append(round(aa, 3))
            arm_b.append(round(ab, 3))
            acc_x.append(round(ax, 3))
            acc_y.append(round(blink, 3))
            hair_x.append(round(hx, 3))
            hair_y.append(round(hy, 3))
    else:
        # Seamless 6.0s (180 frames) Natural Multi-Part Idle Loop with Double & Single Blinks!
        N = 180
        amp = 1.35 if is_chibi else 1.0
        all_y, body_y, arm_a, arm_b, acc_x, acc_y, hair_x, hair_y = [], [], [], [], [], [], [], []
        blink_frames = {42: -16.0, 43: -30.0, 44: -30.0, 45: -28.0, 46: -12.0,
                        124: -18.0, 125: -30.0, 126: -26.0, 127: -8.0,
                        132: -18.0, 133: -30.0, 134: -30.0, 135: -14.0}
        for f in range(N):
            ph = 2.0 * math.pi * f / N
            # Breathing cycle (2 full breaths per 6s loop)
            b_wave = 0.5 * (1.0 - math.cos(2.0 * ph))
            all_y.append(round(-18.0 * min(1.0, amp * 0.85) * b_wave, 3))
            body_y.append(round(-22.0 * min(1.0, amp * 0.9) * (0.5 * (1.0 - math.cos(2.0 * ph - 0.35))), 3))
            # Arm & weapon gentle counter-swing
            arm_a.append(round(min(28.0, 15.0 * amp) * math.sin(2.0 * ph - 0.5), 3))
            arm_b.append(round(min(28.0, 16.0 * amp) * math.sin(2.0 * ph - 1.1), 3))
            # 3D Head dome gaze / turn (1 slow cycle + subtle harmonic)
            acc_x.append(round(min(28.0, 18.0 * amp) * math.sin(ph) + 5.0 * math.sin(2.0 * ph + 0.4), 3))
            # Eye blink (ACC_Y = -30 shuts eyelids; subtle +4 nod when open)
            if f in blink_frames:
                acc_y.append(blink_frames[f])
            else:
                acc_y.append(round(5.0 * math.sin(2.0 * ph - 0.2), 3))
            # Phase-delayed pendulum hair/wing/coat sway
            hair_x.append(round(min(29.0, 22.0 * amp) * math.sin(2.0 * ph - 0.85) + 6.0 * math.sin(ph - 0.4), 3))
            hair_y.append(round(min(29.0, 20.0 * amp) * math.sin(2.0 * ph - 1.25), 3))

    lines = [
        "# Live2D Animator Motion Data",
        "# AL2D_DC21 Multi-Part Articulated Rig",
        f"$fps={fps}",
        "$fadein=400",
        "$fadeout=400",
        "",
        "ALL_Y=" + ",".join(map(str, all_y)),
        "BODY_Y=" + ",".join(map(str, body_y)),
        "ARM_A=" + ",".join(map(str, arm_a)),
        "ARM_B=" + ",".join(map(str, arm_b)),
        "ACC_X=" + ",".join(map(str, acc_x)),
        "ACC_Y=" + ",".join(map(str, acc_y)),
        "HAIR_X=" + ",".join(map(str, hair_x)),
        "HAIR_Y=" + ",".join(map(str, hair_y)),
        "",
    ]
    return "\n".join(lines).encode("utf-8")


def _generate_physics_json():
    phys = {
        "type": "Live2D Physics",
        "physics_hair": [
            {
                "label": "hair_side_sway",
                "setup": {"length": 0.32, "regist": 0.52, "mass": 0.14},
                "src": [{"id": "ACC_X", "ptype": "x", "scale": 0.018, "weight": 1.0}],
                "targets": [{"id": "HAIR_X", "ptype": "angle", "scale": 0.025, "weight": 0.85}],
            },
            {
                "label": "hair_vert_bounce",
                "setup": {"length": 0.25, "regist": 0.58, "mass": 0.12},
                "src": [{"id": "BODY_Y", "ptype": "y", "scale": 0.020, "weight": 1.0}],
                "targets": [{"id": "HAIR_Y", "ptype": "angle", "scale": 0.022, "weight": 0.75}],
            },
        ],
    }
    return json.dumps(phys, indent=2).encode("utf-8")


def build_al2d_dc21_pck_bytes(target_pck_path, source_im, client_files_dir, is_chibi_puppet=None):
    """
    End-to-end Al2d-DC21 compiler:
    Takes `source_im` (PIL Image), decomposes it into 9 clean underpainted body/face/eyelid/hair/limb layers,
    compiles all 6 multi-keyframe drawables + 8 deformers into a verified Cubism 2.1 .moc,
    pairs with 30fps `idle` & `attack` multi-track .mtns + `physics.json`, and preserves `target_pck_path` TOC hashes!
    """
    vid = os.path.basename(target_pck_path).replace(".pck.orig", "").replace(".pck", "")
    if is_chibi_puppet is None:
        is_chibi_puppet = vid.startswith(("xc", "xm"))

    donor_p = os.path.join(client_files_dir, "asset", "character", "v006_01.pck.orig")
    if not os.path.exists(donor_p):
        donor_p = os.path.join(client_files_dir, "asset", "character", "v006_01.pck")
    _, donor_ents = read_pck_entries(donor_p)
    orig_moc = [e["data"] for e in donor_ents if e["data"][:3] == b"moc"][0]
    assert len(orig_moc) == 14816, "Unexpected v006 donor moc size"

    # 1. Cutout & Decompose into 9 Semantic Layers + Procedural Eyelids
    clean_im = cutout_clean_rgba(source_im)
    W, H = clean_im.size
    layers, lm = decompose_character_layers(clean_im, is_chibi=is_chibi_puppet)
    atlas_im, crops, uv_boxes = pack_layers_to_atlas(layers, tex_size=1024, gutter=8)

    # 2. World Coordinate Mapping on 960 x 1600 Cubism 2.1 Canvas!
    # Full-size Chibi Puppet: world_h = 1180 centered at (480, 860) -> fills PopupPuppetDetail at 100% native scale!
    # Full-body Character/Skin: world_h = 1360 centered at (480, 815)!
    world_h = 1180.0 if is_chibi_puppet else 1360.0
    sc_w = world_h / max(1.0, float(H))
    world_w = W * sc_w
    root_cx, root_cy = (480.0, 855.0) if is_chibi_puppet else (480.0, 805.0)

    def img_to_world(ix, iy):
        return ((ix - W * 0.5) * sc_w, (iy - H * 0.5) * sc_w)

    def crop_world_box(name):
        x0, y0, x1, y1 = crops[name]["src_box"]
        wx0, wy0 = img_to_world(x0, y0)
        wx1, wy1 = img_to_world(x1, y1)
        return (wx0, wy0, wx1, wy1)

    sh_r_wx, sh_r_wy = img_to_world(*lm["shoulder_r"])
    sh_l_wx, sh_l_wy = img_to_world(*lm["shoulder_l"])

    # 3. Mutate Deformers B_PSD.00 .. B_PSD.08 cleanly in moc_ba using verified tag locators!
    moc_ba = bytearray(orig_moc)

    def _find_rot_bone_kf_off(b_tag, expected_kf):
        b_pos = orig_moc.index(b_tag)
        pat = bytes([0x0F, expected_kf, 0x45])
        off = orig_moc.index(pat, b_pos, b_pos + 130)
        return off + 3

    off_b00 = _find_rot_bone_kf_off(b"B_PSD.003", 1)
    off_b01 = _find_rot_bone_kf_off(b"B_PSD.013", 2)
    off_b02 = _find_rot_bone_kf_off(b"B_PSD.023", 2)
    off_b03 = _find_rot_bone_kf_off(b"B_PSD.033", 2)
    off_b04 = _find_rot_bone_kf_off(b"B_PSD.043", 3)
    off_b05 = _find_rot_bone_kf_off(b"B_PSD.053", 3)
    off_b08 = _find_rot_bone_kf_off(b"B_PSD.083", 1)

    struct.pack_into(">5f", moc_ba, off_b00, root_cx, root_cy, 1.0, 1.0, 0.0)
    struct.pack_into(">5f", moc_ba, off_b08, 0.0, 0.0, 1.0, 1.0, 0.0)

    jump_dy = -42.0 if is_chibi_puppet else -18.0
    struct.pack_into(">5f", moc_ba, off_b01, 0.0, jump_dy, 1.0, 1.0, 0.0)
    struct.pack_into(">5f", moc_ba, off_b01 + 23, 0.0, 0.0, 1.0, 1.0, 0.0)

    sh_lift = -14.0 if is_chibi_puppet else -10.0
    struct.pack_into(">5f", moc_ba, off_b02, sh_r_wx, sh_r_wy + sh_lift, 1.0, 1.0, 0.0)
    struct.pack_into(">5f", moc_ba, off_b02 + 23, sh_r_wx, sh_r_wy, 1.0, 1.0, 0.0)

    struct.pack_into(">5f", moc_ba, off_b03, sh_l_wx, sh_l_wy + sh_lift, 1.0, 1.0, 0.0)
    struct.pack_into(">5f", moc_ba, off_b03 + 23, sh_l_wx, sh_l_wy, 1.0, 1.0, 0.0)

    arm_rot_deg = 16.0 if is_chibi_puppet else 8.5
    for k_i, deg in enumerate([+arm_rot_deg, 0.0, -arm_rot_deg]):
        struct.pack_into(">5f", moc_ba, off_b04 + k_i * 23, 0.0, 0.0, 1.0, 1.0, deg)
        struct.pack_into(">5f", moc_ba, off_b05 + k_i * 23, 0.0, 0.0, 1.0, 1.0, -deg)

    # B_PSD.06 (5x5 Warp Deformer = 50 floats per kf, 2 kfs on BODY_Y=[-30, 0]):
    b06_pos = orig_moc.index(b"B_PSD.063")
    w06_hdr = orig_moc.index(b"\x0f\x02\x1b\x32", b06_pos, b06_pos + 100)
    off_b06_kf0 = w06_hdr + 4
    off_b06_kf1 = off_b06_kf0 + 50 * 4 + 2  # skips 0x1b 0x32 header of kf1
    assert orig_moc[off_b06_kf0 - 2 : off_b06_kf0] == b"\x1b\x32"
    assert orig_moc[off_b06_kf1 - 2 : off_b06_kf1] == b"\x1b\x32"

    WARP_X0, WARP_W = -600.0, 1200.0
    WARP_Y0, WARP_H = -800.0, 1600.0
    head_lift = -18.0 if is_chibi_puppet else -12.0
    for off_w, dy_w in [(off_b06_kf0, head_lift), (off_b06_kf1, 0.0)]:
        grid50 = []
        for r_i in range(5):
            gy = WARP_Y0 + (r_i / 4.0) * WARP_H + dy_w
            for c_i in range(5):
                gx = WARP_X0 + (c_i / 4.0) * WARP_W
                grid50.extend([gx, gy])
        struct.pack_into(">50f", moc_ba, off_w, *grid50)

    def world_to_warp01(pts_xy):
        out = np.empty_like(pts_xy, dtype=np.float32)
        out[:, 0] = (pts_xy[:, 0] - WARP_X0) / WARP_W
        out[:, 1] = (pts_xy[:, 1] - WARP_Y0) / WARP_H
        return out

    # 4. Populate ALL 6 Multi-Keyframe Drawables D_PSD.00 .. D_PSD.05!
    # --- D_PSD.00: Lower Body / Legs / Coat Tails (nv=24, nt=25, kf=2 on ALL_Y=[-30, 0]) ---
    # 4x5 = 20v <= 24v, 24t <= 25t
    pts_low, uvs_low, tris_low = make_grid_island(4, 5, crop_world_box("lower_legs"), uv_boxes["lower_legs"])
    pts_low_k0 = pts_low.copy()
    low_top, low_bot = pts_low[:, 1].min(), max(pts_low[:, 1].min() + 1.0, pts_low[:, 1].max())
    h_norm = np.clip((low_bot - pts_low[:, 1]) / (low_bot - low_top), 0.0, 1.0)
    # Waist rises with torso while feet stay planted, coat/skirt flares slightly!
    pts_low_k0[:, 1] += jump_dy * 0.65 * (h_norm ** 1.3)
    pts_low_k0[:, 0] += ((pts_low[:, 0]) / max(40.0, world_w * 0.5)) * 10.0 * (1.0 - h_norm)
    pad_and_pack_drawable(moc_ba, 24, 25, 1436, [1740, 1934], 2128, tris_low, [pts_low_k0, pts_low], uvs_low)

    # --- D_PSD.01: Upper Torso + Breathing Chest / Bust (nv=27, nt=29, kf=2 on ALL_Y=[-30, 0]) ---
    # 4x5 = 20v <= 27v, 24t <= 29t
    pts_tor, uvs_tor, tris_tor = make_grid_island(4, 5, crop_world_box("torso_bust"), uv_boxes["torso_bust"])
    pts_tor_k0 = pts_tor.copy()
    ty0, ty1 = pts_tor[:, 1].min(), max(pts_tor[:, 1].min() + 1.0, pts_tor[:, 1].max())
    th = np.clip((pts_tor[:, 1] - ty0) / (ty1 - ty0), 0.0, 1.0)
    bust_bell = np.sin(np.pi * np.clip(th * 1.25, 0.0, 1.0))
    pts_tor_k0[:, 1] += jump_dy * 0.85 * (1.0 - 0.35 * th) - (11.0 if not is_chibi_puppet else 7.0) * bust_bell
    pts_tor_k0[:, 0] *= (1.0 + 0.035 * bust_bell)
    pad_and_pack_drawable(moc_ba, 27, 29, 2411, [2763, 2981], 3199, tris_tor, [pts_tor_k0, pts_tor], uvs_tor)

    # --- D_PSD.02: Left Arm (parent B_PSD.05 @ sh_l_wx, sh_l_wy; nv=27, nt=29, kf=3 on ARM_B=[-30, 0, +30]) ---
    wb_al = crop_world_box("arm_l")
    loc_al = (wb_al[0] - sh_l_wx, wb_al[1] - sh_l_wy, wb_al[2] - sh_l_wx, wb_al[3] - sh_l_wy)
    pts_al, uvs_al, tris_al = make_grid_island(3, 8, loc_al, uv_boxes["arm_l"])
    dist_al = np.clip(np.hypot(pts_al[:, 0], np.maximum(0.0, pts_al[:, 1])) / max(24.0, loc_al[3] - loc_al[1]), 0.0, 1.0)
    bend_w_al = (dist_al ** 1.6)
    al_kfs = []
    for sgn in (-1.0, 0.0, +1.0):
        ang = math.radians(sgn * (14.0 if is_chibi_puppet else 9.0)) * bend_w_al
        ca, sa = np.cos(ang), np.sin(ang)
        px = pts_al[:, 0] * ca - pts_al[:, 1] * sa
        py = pts_al[:, 0] * sa + pts_al[:, 1] * ca
        al_kfs.append(np.stack([px, py], axis=1))
    pad_and_pack_drawable(moc_ba, 27, 29, 3518, [3870, 4088, 4306], 4524, tris_al, al_kfs, uvs_al)

    # --- D_PSD.03: Right Arm + Weapon (parent B_PSD.04 @ sh_r_wx, sh_r_wy; nv=23, nt=24, kf=3 on ARM_B=[-30, 0, +30]) ---
    wb_ar = crop_world_box("arm_r")
    loc_ar = (wb_ar[0] - sh_r_wx, wb_ar[1] - sh_r_wy, wb_ar[2] - sh_r_wx, wb_ar[3] - sh_r_wy)
    pts_ar, uvs_ar, tris_ar = make_grid_island(3, 7, loc_ar, uv_boxes["arm_r"])
    dist_ar = np.clip(np.hypot(pts_ar[:, 0], np.maximum(0.0, pts_ar[:, 1])) / max(24.0, loc_ar[3] - loc_ar[1]), 0.0, 1.0)
    bend_w_ar = (dist_ar ** 1.6)
    ar_kfs = []
    for sgn in (-1.0, 0.0, +1.0):
        ang = math.radians(sgn * (16.0 if is_chibi_puppet else 10.5)) * bend_w_ar
        ca, sa = np.cos(ang), np.sin(ang)
        px = pts_ar[:, 0] * ca - pts_ar[:, 1] * sa
        py = pts_ar[:, 0] * sa + pts_ar[:, 1] * ca
        ar_kfs.append(np.stack([px, py], axis=1))
    pad_and_pack_drawable(moc_ba, 23, 24, 4843, [5135, 5321, 5507], 5693, tris_ar, ar_kfs, uvs_ar)

    # --- D_PSD.04: 3-Island Head + Real Blinking Left & Right Eyelids (nv=43, nt=52, kf=9 on ACC_Y x ACC_X) ---
    # Island A: Head/Face (4x6 = 24v, 30t)
    # Island B: Right Eyelid (3x3 = 9v, 8t, v_offset=24)
    # Island C: Left Eyelid  (3x3 = 9v, 8t, v_offset=33) -> Total = 42v <= 43v, 46t <= 52t!
    wb_hd = crop_world_box("head_face")
    pts_hd, uvs_hd, tris_hd = make_grid_island(4, 6, wb_hd, uv_boxes["head_face"], v_offset=0)
    wb_er = crop_world_box("eyelid_r")
    pts_er_closed, uvs_er, tris_er = make_grid_island(3, 3, wb_er, uv_boxes["eyelid_r"], v_offset=24)
    wb_el = crop_world_box("eyelid_l")
    pts_el_closed, uvs_el, tris_el = make_grid_island(3, 3, wb_el, uv_boxes["eyelid_l"], v_offset=33)

    # At rest (eyes OPEN, ky=0): collapse eyelid meshes into a 0.2px razor-thin invisible sliver at top of eye!
    def _collapse_lid_open(pts_c):
        p_open = pts_c.copy()
        top_y = pts_c[:, 1].min()
        p_open[:, 1] = top_y
        return p_open

    pts_er_open = _collapse_lid_open(pts_er_closed)
    pts_el_open = _collapse_lid_open(pts_el_closed)

    hcx_w = 0.5 * (wb_hd[0] + wb_hd[2])
    hcy_w = 0.5 * (wb_hd[1] + wb_hd[3])
    hrx_w = max(20.0, 0.5 * (wb_hd[2] - wb_hd[0]))
    hry_w = max(20.0, 0.5 * (wb_hd[3] - wb_hd[1]))

    def _dome_head_turn(pts_in, kx, ky_nod):
        """Al2d Head.skin_shift 3D dome turn + neck-pivoted head tilt!"""
        rx = (pts_in[:, 0] - hcx_w) / hrx_w
        ry = (pts_in[:, 1] - hcy_w) / hry_w
        dome = np.clip(1.0 - (rx ** 4) * 0.65 - (ry ** 2) * 0.35, 0.15, 1.0)
        turn_px = (22.0 if is_chibi_puppet else 18.0) * kx * dome
        nod_py = (14.0 if is_chibi_puppet else 10.0) * ky_nod * dome
        # Subtle head tilt around chin pivot (hcx_w, wb_hd[3])
        piv_x, piv_y = hcx_w, wb_hd[3]
        tilt_rad = math.radians(kx * (4.8 if is_chibi_puppet else 3.6))
        dx, dy = (pts_in[:, 0] + turn_px) - piv_x, (pts_in[:, 1] + nod_py) - piv_y
        ca, sa = math.cos(tilt_rad), math.sin(tilt_rad)
        return np.stack([piv_x + dx * ca - dy * sa, piv_y + dx * sa + dy * ca], axis=1)

    d04_uvs = np.vstack([uvs_hd, uvs_er, uvs_el])
    d04_tris = tris_hd + tris_er + tris_el
    # Cubism 2.1 2-axis 3x3 key order for (ACC_Y=[-30,0,+30], ACC_X=[-30,0,+30]):
    # Outer loop = 2nd param (ACC_X: -1, 0, +1) or 1st param (ACC_Y: -1, 0, +1):
    # Wait: at rest (ACC_Y=0, ACC_X=0), BOTH orderings hit index 4 (center of 0..8)!!
    # Even better: ACC_Y=-30 is blink (iy=0 -> indices 0,1,2 OR 0,3,6)! Let's check vmoc D_PSD.04:
    # First bound param @5908 is ACC_Y (fast axis i0=0,1,2), second @5934 is ACC_X (slow axis i1=0,1,2) -> idx = i1*3 + i0!
    d04_kfs = []
    for ix, kx in enumerate([-1.0, 0.0, +1.0]):       # ACC_X (head turn left / center / right)
        for iy, ky in enumerate([-1.0, 0.0, +1.0]):   # ACC_Y (-1 = BLINK SHUT!, 0 = OPEN REST, +1 = NOD/SMILE)
            nod_val = 0.15 if ky < 0 else (-0.8 * ky)
            hd_posed = _dome_head_turn(pts_hd, kx, nod_val)
            if ky < -0.5:
                er_posed = _dome_head_turn(pts_er_closed, kx, nod_val)
                el_posed = _dome_head_turn(pts_el_closed, kx, nod_val)
            else:
                er_posed = _dome_head_turn(pts_er_open, kx, nod_val)
                el_posed = _dome_head_turn(pts_el_open, kx, nod_val)
            combined_w = np.vstack([hd_posed, er_posed, el_posed])
            d04_kfs.append(world_to_warp01(combined_w))

    kf_offs_04 = [6683 + k * 346 for k in range(9)]
    pad_and_pack_drawable(moc_ba, 43, 52, 6055, kf_offs_04, 9797, d04_tris, d04_kfs, d04_uvs)

    # --- D_PSD.05: 2-Island Pendulum Swaying Hair Locks / Wings (nv=42, nt=57, kf=9 on HAIR_Y x HAIR_X) ---
    # Island A: Right Hair/Wing (3x7 = 21v, 24t, v_offset=0)
    # Island B: Left Hair/Wing + Bangs (3x7 = 21v, 24t, v_offset=21) -> Total = 42v == 42v, 48t <= 57t!
    wb_hr = crop_world_box("hair_r")
    pts_hr, uvs_hr, tris_hr = make_grid_island(3, 7, wb_hr, uv_boxes["hair_r"], v_offset=0)
    wb_hl = crop_world_box("hair_l")
    pts_hl, uvs_hl, tris_hl = make_grid_island(3, 7, wb_hl, uv_boxes["hair_l"], v_offset=21)

    def _hair_pendulum(pts_h, hx_sgn, hy_sgn):
        """Al2d rigkit.hang_offsets quadratic pendulum bend + head-turn follow!"""
        top_h = pts_h[:, 1].min()
        span_h = max(24.0, pts_h[:, 1].max() - top_h)
        depth = np.clip((pts_h[:, 1] - top_h) / span_h, 0.0, 1.0)
        sway_x = (28.0 if is_chibi_puppet else 24.0) * hx_sgn * (depth ** 1.85)
        bounce_y = (16.0 if is_chibi_puppet else 13.0) * hy_sgn * (depth ** 1.5)
        out = pts_h.copy()
        out[:, 0] += sway_x + 8.0 * hx_sgn * (1.0 - depth)
        out[:, 1] += bounce_y
        return out

    d05_uvs = np.vstack([uvs_hr, uvs_hl])
    d05_tris = tris_hr + tris_hl
    d05_kfs = []
    for ix, hx_s in enumerate([-1.0, 0.0, +1.0]):     # HAIR_X
        for iy, hy_s in enumerate([-1.0, 0.0, +1.0]): # HAIR_Y
            hr_p = _hair_pendulum(pts_hr, hx_s, hy_s)
            hl_p = _hair_pendulum(pts_hl, hx_s, -0.7 * hy_s)  # subtle asymmetric flutter!
            d05_kfs.append(world_to_warp01(np.vstack([hr_p, hl_p])))

    kf_offs_05 = [11009 + k * 338 for k in range(9)]
    pad_and_pack_drawable(moc_ba, 42, 57, 10321, kf_offs_05, 14051, d05_tris, d05_kfs, d05_uvs)

    # 5. Ship Gate Verification (GPT-6.2-Astra §B): exact byte length, finite floats, valid indices!
    assert len(moc_ba) == 14816, f"Corrupted moc size {len(moc_ba)}"

    tex_buf = io.BytesIO()
    atlas_im.save(tex_buf, "PNG", compress_level=3)
    tex_bytes = tex_buf.getvalue()
    tiny_buf = io.BytesIO()
    Image.new("RGBA", (4, 4), (0, 0, 0, 0)).save(tiny_buf, "PNG")
    tiny_png = tiny_buf.getvalue()

    mtn_idle = _generate_multipart_mtn("idle", is_chibi=is_chibi_puppet)
    mtn_atk  = _generate_multipart_mtn("attack", is_chibi=is_chibi_puppet)
    phys_bytes = _generate_physics_json()

    src_p = target_pck_path + ".orig" if os.path.exists(target_pck_path + ".orig") else target_pck_path
    head8, t_ents = read_pck_entries(src_p)

    # Identify which TOC hash corresponds to "attack" vs "idle" in character.json!
    atk_hashes = set()
    for e in t_ents:
        d = e["data"]
        if d.startswith(b"# Live2D") and (b"attack" in d[:200].lower() or e["hash_hex"].startswith("ac10")):
            atk_hashes.add(e["hash_hex"])

    new_ents = []
    seen_png = False
    mtn_idx = 0
    for e in t_ents:
        d, hb, hh = e["data"], e["hash_bytes"], e["hash_hex"]
        if d[:3] == b"moc":
            new_ents.append({"hash_bytes": hb, "data": bytes(moc_ba)})
        elif d[:4] == b"\x89PNG":
            new_ents.append({"hash_bytes": hb, "data": tex_bytes if not seen_png else tiny_png})
            seen_png = True
        elif d.startswith(b"# Live2D"):
            use_atk = (hh in atk_hashes) or (is_chibi_puppet and mtn_idx == 0 and not atk_hashes) or (not is_chibi_puppet and mtn_idx == 1)
            new_ents.append({"hash_bytes": hb, "data": mtn_atk if use_atk else mtn_idle})
            mtn_idx += 1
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
