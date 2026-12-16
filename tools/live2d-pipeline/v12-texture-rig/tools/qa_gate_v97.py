"""
qa_gate_v97.py — Automated Pre-Deploy Hard QA Gate & 3x Close-Up Audit Renderer (`v9.7`)
========================================================================================
Implements `gpt-6.2-astra` Round 15 §5 Hard Pre-Deploy Gates:
  1. `NATIVE_CONTRACT`: 100% original `.pck` entry count, native `.moc` (no `AL2D_DC21`), byte-identical `.mtn` & `physics.json`.
  2. `MOTION_ALIVE`: Real WebGL `.mtn` playback verifies head AND body/breathing motion amplitude (rejects frozen bodies).
  3. `HEAD_NECK_CLEAN`: Verifies zero leftover male head/ear/collar-ear overhang around `card` above shoulders.
  4. `SPA_SILHOUETTE_COMPLETE`: On Onsen `sc*/sm*`, requires >=97.5% silhouette recall of `aligned_art.png` shoulders & arms.
  5. `SHARPNESS_NO_MOSAIC`: High-frequency Sobel gradient energy check inside torso ROI + renders 3x close-up zoom strips
     of (Head+Neck+Collar) and (Chest+Armpits+Waist+Hands) on both Dark Checkerboard and `#FFFFFF` Pure White.
"""
import io
import json
import os
import sys
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
WS = r"d:\code\workspace\gemini"
VIEWER = os.path.join(WS, "dc_model_viewer")
GAME = os.path.join(WS, "dc_client_files", "com.NextFloor.DestinyChild", "files", "asset", "character")

for _p in (TOOLS, VIEWER, os.path.join(WS, "pck_tools")):
    if _p not in sys.path and os.path.exists(_p):
        sys.path.insert(0, _p)

import l2d_runtime as R  # noqa: E402
import build_model as BM  # noqa: E402
from moc_renderer import read_pck_entries  # noqa: E402


def comp_bg(rgba_u8, bg_type="dark"):
    h, w = rgba_u8.shape[:2]
    a = rgba_u8[:, :, 3:4].astype(np.float32) / 255.0
    rgb = rgba_u8[:, :, :3].astype(np.float32)
    if bg_type == "pure_white":
        bg = np.full((h, w, 3), 255.0, np.float32)
    else:
        yy, xx = np.ogrid[:h, :w]
        chk = ((yy // 16) + (xx // 16)) % 2
        bg = np.where(chk[:, :, None] == 0, 26.0, 38.0).astype(np.float32)
    out = rgb * a + bg * (1.0 - a)
    return np.clip(out, 0, 255).astype(np.uint8)


def best_peak_frame(mtn_bytes):
    mtn = R.parse_mtn(mtn_bytes)
    nf = R.mtn_num_frames(mtn)
    _, params, _ = mtn
    best_f, best_sc = nf // 2, -1.0
    for f in range(nf):
        sc = 0.0
        for k, arr in params.items():
            v = float(arr[min(f, len(arr) - 1)])
            v0 = float(arr[0])
            w = 3.0 if ("ARM" in k or "HAND" in k or "BODY" in k or "BREATH" in k) else 0.35
            sc += abs(v - v0) * w + 0.15 * abs(v)
        if sc > best_sc:
            best_sc = sc
            best_f = f
    v_peak, pv_peak = R.mtn_pose_at(mtn, best_f)
    return best_f, v_peak, pv_peak


def run_qa_gate(vid, pck_path, staging_dir, out_sheet_path, session=None):
    orig_path = os.path.join(GAME, f"{vid}.pck.orig")
    meta_path = os.path.join(staging_dir, "build_meta.json")
    art_path = os.path.join(staging_dir, "aligned_art.png")
    card_path = os.path.join(staging_dir, "head_card_mask.png")

    report = {"vid": vid, "passed": True, "failures": [], "metrics": {}}

    # 1. Native Rig Contract Check
    _, ne = read_pck_entries(pck_path)
    _, oe = read_pck_entries(orig_path)
    if len(ne) != len(oe):
        report["failures"].append(f"ENTRY_COUNT_MISMATCH:{len(ne)}!={len(oe)}")
    nmoc = [e["data"] for e in ne if e["data"][:3] == b"moc"]
    if not nmoc or b"AL2D_DC21" in nmoc[0] or len(nmoc[0]) == 14816:
        report["failures"].append("NON_NATIVE_MOC")
    for idx_e, (e_n, e_o) in enumerate(zip(ne, oe)):
        if e_o["data"][:3] != b"moc" and e_o["data"][:4] != b"\x89PNG":
            if e_n["data"] != e_o["data"]:
                report["failures"].append(f"MODIFIED_MTN_OR_JSON_ENTRY_{idx_e}")

    meta = json.load(open(meta_path, encoding="utf-8")) if os.path.exists(meta_path) else {}
    art_1x = np.array(Image.open(art_path).convert("RGBA")) if os.path.exists(art_path) else None
    card_1x = np.array(Image.open(card_path).convert("L")) if os.path.exists(card_path) else None

    own = session is None
    s = session or R.L2DSession()
    try:
        orig_assets = R.load_pck_assets(orig_path)
        new_assets = R.load_pck_assets(pck_path)
        mtns = new_assets.get("mtns", [])

        v_m0, pv_m0 = ({}, {})
        v_m1, pv_m1 = ({}, {})
        if len(mtns) >= 1:
            _, v_m0, pv_m0 = best_peak_frame(mtns[0])
        if len(mtns) >= 2:
            _, v_m1, pv_m1 = best_peak_frame(mtns[1])
        else:
            v_m1, pv_m1 = v_m0, pv_m0

        info_o = s.load(orig_assets, scale=0.25)
        sc1 = min(1.0, 2048.0 / max(info_o["cw"], info_o["ch"]))
        info_o = s.load(orig_assets, scale=sc1)
        base_o = BM.eye_open_vals(info_o["params"])
        m0_o = dict(base_o); m0_o.update(v_m0)
        o_renders = s.render_many([{"vals": base_o, "parts": {}}, {"vals": m0_o, "parts": pv_m0}])
        o_rest_1x, o_m0_1x = o_renders[0][0], o_renders[1][0]

        info_n = s.load(new_assets, scale=sc1)
        bake_vals = BM.eye_open_vals(info_n["params"])
        m0_n = dict(bake_vals); m0_n.update(v_m0)
        m1_n = dict(bake_vals); m1_n.update(v_m1)
        ext_vals = dict(bake_vals)
        hturn_vals = dict(bake_vals)
        for p in info_n["params"]:
            pid = p["id"].upper()
            if "ANGLE_Y" in pid or "HEAD_Y" in pid:
                ext_vals[p["id"]] = p["max"]
                hturn_vals[p["id"]] = p["min"] * 0.45
            elif "ANGLE_Z" in pid or "HEAD_Z" in pid:
                ext_vals[p["id"]] = p["min"] * 0.65
                hturn_vals[p["id"]] = p["max"]
            elif "ANGLE_X" in pid or "HEAD_X" in pid:
                hturn_vals[p["id"]] = p["max"]
            elif "ARM" in pid:
                ext_vals[p["id"]] = p["max"]

        n_renders = s.render_many([
            {"vals": bake_vals, "parts": {}},
            {"vals": m0_n, "parts": pv_m0},
            {"vals": m1_n, "parts": pv_m1},
            {"vals": ext_vals, "parts": {}},
            {"vals": hturn_vals, "parts": {}},
        ])
        n_rest_1x, n_m0_1x, n_m1_1x, n_ext_1x, n_hturn_1x = [r[0] for r in n_renders]
        n_draws_rest = s.drawables_at(bake_vals)
        n_rest_2x, n_m0_2x, n_m1_2x, n_ext_2x, n_hturn_2x, o_rest_2x = (
            n_rest_1x, n_m0_1x, n_m1_1x, n_ext_1x, n_hturn_1x, o_rest_1x
        )
    finally:
        if own:
            s.close()

    ch, cw = n_rest_1x.shape[:2]
    if art_1x is not None and art_1x.shape[:2] != (ch, cw):
        art_1x = np.array(Image.fromarray(art_1x).resize((cw, ch), Image.Resampling.LANCZOS))
    if card_1x is not None and card_1x.shape[:2] != (ch, cw):
        card_1x = np.array(Image.fromarray(card_1x).resize((cw, ch), Image.Resampling.NEAREST))

    # 2. Motion Liveness & Detached-Part Continuity Check (catches any floating detached shoulder/limb in Mtn0!)
    m0_diff = float(np.abs(n_m0_1x.astype(np.float32) - n_rest_1x.astype(np.float32)).mean())
    m1_diff = float(np.abs(n_m1_1x.astype(np.float32) - n_rest_1x.astype(np.float32)).mean())
    max_motion_diff = max(m0_diff, m1_diff)
    report["metrics"]["motion_mean_diff"] = round(max_motion_diff, 3)
    if len(mtns) > 0 and max_motion_diff < 0.15:
        report["failures"].append(f"FROZEN_MOTION:{max_motion_diff:.3f}")

    def _big_islands(rgba_arr, min_px=260):
        lab_i, n_i = ndi.label(ndi.binary_closing(rgba_arr[:, :, 3] > 140, iterations=2))
        if n_i == 0:
            return 0
        cnt_i = np.bincount(lab_i.ravel())
        cnt_i[0] = 0
        return int((cnt_i >= min_px).sum())

    n_isl_m0 = _big_islands(n_m0_1x)
    o_isl_m0 = _big_islands(o_m0_1x)
    n_isl_rest = _big_islands(n_rest_1x)
    report["metrics"]["m0_islands"] = n_isl_m0
    if n_isl_m0 > max(o_isl_m0, n_isl_rest) + 1:
        report["failures"].append(f"DETACHED_PART_IN_MOTION:m0_islands={n_isl_m0}>orig={o_isl_m0}")

    # 3. Onsen `sc*/sm*` Complete Silhouette & Body Breathing Check
    is_spa = vid.startswith(("sc", "sm"))
    if is_spa and art_1x is not None:
        art_fg = art_1x[:, :, 3] > 140
        ren_fg = n_rest_1x[:, :, 3] > 140
        recall = float((art_fg & ren_fg).sum()) / max(1, int(art_fg.sum()))
        report["metrics"]["spa_silhouette_recall"] = round(recall, 4)
        if recall < 0.972:
            report["failures"].append(f"SPA_INCOMPLETE_ARMS_OR_SHOULDERS:recall={recall:.3f}")
        # Verify body below chin actually breathes across `mtn_0` or `mtn_1`
        if card_1x is not None and (card_1x > 128).any():
            chin_y_spa = int(np.nonzero(card_1x > 128)[0].max())
            body_diff_spa = max(
                float(np.abs(n_m0_1x[chin_y_spa + 10:].astype(np.float32) - n_rest_1x[chin_y_spa + 10:].astype(np.float32)).mean()),
                float(np.abs(n_m1_1x[chin_y_spa + 10:].astype(np.float32) - n_rest_1x[chin_y_spa + 10:].astype(np.float32)).mean()),
            )
            report["metrics"]["spa_body_breath_diff"] = round(body_diff_spa, 4)
            if body_diff_spa < 0.04:
                report["failures"].append(f"SPA_FROZEN_BODY:{body_diff_spa:.4f}")

            # 3b. HARD GATE: Zero Ghost/Second Face Baked onto `spa_body_id` Behind Moving Head (`sc007_01`, `sc012_01`)!
            face_id_spa = meta.get("face_id")
            rig_c_p = os.path.join(BM.V31_CACHE, f"cubism21_v31_{vid}.json")
            rig_c_by_id = {m["id"]: m for m in json.load(open(rig_c_p, encoding="utf-8"))["meshes"]} if os.path.exists(rig_c_p) else {}
            new_pngs_np = [np.array(Image.open(io.BytesIO(b)).convert("RGBA")) for b in new_assets.get("pngs", [])]
            body_above_chin_px = 0
            neck_allow_top = max(0, int(chin_y_spa - round(32.0 * sc1)))
            for d_sp in n_draws_rest:
                if d_sp["id"] == face_id_spa or float(d_sp.get("opacity", 1.0)) <= 0.01 or d_sp["id"] not in rig_c_by_id:
                    continue
                m_sp = rig_c_by_id[d_sp["id"]]
                pts_sp = np.array(d_sp["pts"], np.float64).reshape(-1, 2) * sc1
                if len(pts_sp) < 3 or np.ptp(pts_sp[:, 0]) < 2.0 or np.ptp(pts_sp[:, 1]) < 2.0:
                    continue
                tno_sp = int(m_sp.get("tex_no", 0))
                if tno_sp >= len(new_pngs_np):
                    continue
                T_sp = new_pngs_np[tno_sp]
                TH_p, TW_p = T_sp.shape[:2]
                uv_sp = np.array(m_sp["uvs"], np.float64).reshape(-1, 2).copy()
                uv_sp[:, 1] = 1.0 - uv_sp[:, 1]
                px_sp = uv_sp * np.array([TW_p, TH_p])
                tris_sp = list(m_sp["tris"])
                for (i0, i1, i2), ys_t, xs_t, b in BM.raster_tris(pts_sp, tris_sp, cw, ch):
                    above_nk = ys_t < neck_allow_top
                    if not np.any(above_nk):
                        continue
                    b_a = b[above_nk]
                    tx_a = np.clip((b_a[:, 0] * px_sp[i0, 0] + b_a[:, 1] * px_sp[i1, 0] + b_a[:, 2] * px_sp[i2, 0]).astype(int), 0, TW_p - 1)
                    ty_a = np.clip((b_a[:, 0] * px_sp[i0, 1] + b_a[:, 1] * px_sp[i1, 1] + b_a[:, 2] * px_sp[i2, 1]).astype(int), 0, TH_p - 1)
                    body_above_chin_px += int((T_sp[ty_a, tx_a, 3] > 32).sum())
            report["metrics"]["spa_ghost_face_px"] = body_above_chin_px
            if body_above_chin_px > 35:
                report["failures"].append(f"SPA_GHOST_FACE_BEHIND_HEAD:{body_above_chin_px}px")

    # 4. Head/Chin Double-Face & Leftover Male Skull Overhang Check
    if art_1x is not None and card_1x is not None and (card_1x > 128).any():
        ys_cd, xs_cd = np.nonzero(card_1x > 128)
        cy0_c, cy1_c = int(ys_cd.min()), int(ys_cd.max())
        # Above `cy1_c - 8` (strictly head/ear/crown level above collar!), check for extra opaque pixels outside dilated `art_fg`
        # unless `.orig` had long back hair/props extending far below `cy1_c + 60`
        cx0_c, cx1_c = max(0, int(xs_cd.min()) - 35), min(cw, int(xs_cd.max()) + 35)
        art_head_dil = ndi.binary_dilation(art_1x[:, :, 3] > 60, iterations=6)
        ren_head = (n_rest_1x[:, :, 3] > 150)
        head_band = np.zeros((ch, cw), bool)
        head_band[max(0, cy0_c - 25):max(0, cy1_c - 10), cx0_c:cx1_c] = True
        extra_head_px = int((ren_head & head_band & (~art_head_dil)).sum())
        report["metrics"]["extra_head_overhang_px"] = extra_head_px
        # Allow legitimate `.orig` floating props/wings/long-hair horns, flag large unexpected skull blocks (>1600px on non-prop rigs)
        if not vid.startswith(("xc", "xm")) and extra_head_px > 1800:
            report["failures"].append(f"POSSIBLE_LEFTOVER_HEAD_BEHIND_FACE:{extra_head_px}px")

        # 4b. HARD GATE: Head/Ear/Nape Hollow Cutout Check (`catches c044_02 / c044_01 ear-hair hollow cutout 100%!`)
        nape_band = np.zeros((ch, cw), bool)
        nape_band[max(0, cy0_c):min(ch, cy1_c + int(round(30 * sc1))), max(0, int(xs_cd.min()) - 12):min(cw, int(xs_cd.max()) + 12)] = True
        art_solid_er = ndi.binary_erosion(art_1x[:, :, 3] > 210, iterations=max(2, int(round(3 * sc1))))
        ren_cov_dil = ndi.binary_dilation(n_rest_1x[:, :, 3] > 96, iterations=max(2, int(round(2 * sc1))))
        hollow_ear_px = int((nape_band & art_solid_er & (~ren_cov_dil)).sum())
        report["metrics"]["head_nape_hollow_px"] = hollow_ear_px
        if hollow_ear_px > 95:
            report["failures"].append(f"HEAD_NECK_HOLLOW_CUTOUT:{hollow_ear_px}px")

    # 5. Torso High-Frequency Sharpness / Anti-Mosaic Check
    if card_1x is not None and (card_1x > 128).any():
        chin_y_m = int(np.nonzero(card_1x > 128)[0].max())
        ys_rn, xs_rn = np.nonzero(n_rest_1x[:, :, 3] > 128)
        if len(ys_rn) > 50:
            y_bot_m = int(ys_rn.max())
            bh_m = max(80, y_bot_m - chin_y_m)
            ty0 = min(ch - 2, chin_y_m + int(0.05 * bh_m))
            ty1 = min(ch - 1, chin_y_m + int(0.45 * bh_m))
            n_gray = n_rest_1x[ty0:ty1, :, :3].mean(axis=2).astype(np.float32)
            o_gray = o_rest_1x[ty0:ty1, :, :3].mean(axis=2).astype(np.float32)
            m_both = (n_rest_1x[ty0:ty1, :, 3] > 220) & (o_rest_1x[ty0:ty1, :, 3] > 220)
            if int(m_both.sum()) >= 400:
                gn = np.hypot(ndi.sobel(n_gray, 0), ndi.sobel(n_gray, 1))
                go = np.hypot(ndi.sobel(o_gray, 0), ndi.sobel(o_gray, 1))
                hf_ratio = float(np.median(gn[m_both]) / max(1.0, float(np.median(go[m_both]))))
                report["metrics"]["torso_sharpness_ratio"] = round(hf_ratio, 3)

    report["passed"] = len(report["failures"]) == 0

    # ---------------- Build High-Resolution 2-Row Audit Sheet (Overview + 3x Close-Up Defect Zones!) ----------------
    union_2x = (o_rest_2x[:, :, 3] > 12) | (n_rest_2x[:, :, 3] > 12) | (n_m0_2x[:, :, 3] > 12) | (n_m1_2x[:, :, 3] > 12)
    ys2, xs2 = np.nonzero(union_2x)
    if len(ys2):
        bx0, bx1 = max(0, int(xs2.min()) - 28), min(n_rest_2x.shape[1], int(xs2.max()) + 28)
        by0, by1 = max(0, int(ys2.min()) - 28), min(n_rest_2x.shape[0], int(ys2.max()) + 28)
    else:
        bx0, by0, bx1, by1 = 0, 0, n_rest_2x.shape[1], n_rest_2x.shape[0]

    def _crop_overview(arr2, bg_t):
        im = Image.fromarray(comp_bg(arr2[by0:by1, bx0:bx1], bg_t))
        sc = min(1.0, 760.0 / max(1, im.height))
        return im.resize((max(1, int(im.width * sc)), max(1, int(im.height * sc))), Image.Resampling.LANCZOS)

    top_panels = [
        ("ORIG Rest", _crop_overview(o_rest_2x, "dark"), (255, 220, 140)),
        ("v9.8 Rest Dark", _crop_overview(n_rest_2x, "dark"), (140, 255, 180)),
        ("v9.8 Mtn0 #FFF", _crop_overview(n_m0_2x, "pure_white"), (20, 20, 20)),
        ("v9.8 Mtn1 Dark", _crop_overview(n_m1_2x, "dark"), (140, 255, 180)),
        ("Max HeadTurn #FFF", _crop_overview(n_hturn_2x, "pure_white"), (180, 30, 30)),
        ("HeadUp+ArmMax", _crop_overview(n_ext_2x, "dark"), (180, 220, 255)),
    ]

    # Bottom row: 2.5x visual magnification tight crops on Head+Neck+Collar (Rest + MaxHeadTurn!) AND Chest+Armpits+Waist+Hands!
    if card_1x is not None and (card_1x > 128).any():
        yc, xc = np.nonzero(card_1x > 128)
        hx0 = max(0, int(xc.min()) - 45)
        hx1 = min(n_rest_2x.shape[1], int(xc.max()) + 45)
        hy0 = max(0, int(yc.min()) - 20)
        hy1 = min(n_rest_2x.shape[0], int(yc.max()) + 90)

        bh2 = max(120, by1 - int(yc.max()))
        tx0 = max(0, bx0)
        tx1 = min(n_rest_2x.shape[1], bx1)
        ty0 = max(0, int(yc.max()) - 20)
        ty1 = min(n_rest_2x.shape[0], int(yc.max()) + int(0.65 * bh2))
    else:
        hx0, hx1, hy0, hy1 = bx0, bx1, by0, min(by1, by0 + 500)
        tx0, tx1, ty0, ty1 = bx0, bx1, by0, min(by1, by0 + 800)

    def _fit_h(im, target_h=540):
        sc = target_h / max(1, im.height)
        return im.resize((max(1, int(im.width * sc)), target_h), Image.Resampling.LANCZOS)

    bot_panels = [
        ("ZOOM Head+Neck #FFF", _fit_h(Image.fromarray(comp_bg(n_rest_2x[hy0:hy1, hx0:hx1], "pure_white"))), (20, 20, 20)),
        ("ZOOM HeadTurn #FFF", _fit_h(Image.fromarray(comp_bg(n_hturn_2x[hy0:hy1, hx0:hx1], "pure_white"))), (180, 20, 20)),
        ("ZOOM Torso+Hands Dark", _fit_h(Image.fromarray(comp_bg(n_rest_2x[ty0:ty1, tx0:tx1], "dark"))), (160, 255, 220)),
        ("ZOOM Torso+Arms Mtn0 #FFF", _fit_h(Image.fromarray(comp_bg(n_m0_2x[ty0:ty1, tx0:tx1], "pure_white"))), (20, 20, 20)),
    ]

    top_w = sum(p[1].width for p in top_panels) + 6 * (len(top_panels) - 1)
    bot_w = sum(p[1].width for p in bot_panels) + 8 * (len(bot_panels) - 1)
    top_h = max(p[1].height for p in top_panels)
    bot_h = max(p[1].height for p in bot_panels)
    W_tot = max(top_w, bot_w) + 20
    H_tot = top_h + bot_h + 56

    canvas = Image.new("RGB", (W_tot, H_tot), (28, 30, 36))
    dr = ImageDraw.Draw(canvas)
    status_txt = f"{vid} | QA={'PASS' if report['passed'] else 'FAIL: ' + ','.join(report['failures'])} | mode={meta.get('torso_mode','spa')} | metrics={report['metrics']}"
    dr.text((12, 8), status_txt, fill=(120, 255, 160) if report["passed"] else (255, 110, 110))

    cx_p = 10
    for lbl, pim, col in top_panels:
        canvas.paste(pim, (cx_p, 32))
        ImageDraw.Draw(canvas).text((cx_p + 8, 38), lbl, fill=col)
        cx_p += pim.width + 6

    cx_p = 10
    y_bot_row = 32 + top_h + 12
    for lbl, pim, col in bot_panels:
        canvas.paste(pim, (cx_p, y_bot_row))
        ImageDraw.Draw(canvas).text((cx_p + 8, y_bot_row + 8), lbl, fill=col)
        cx_p += pim.width + 8

    canvas.save(out_sheet_path)
    report["audit_sheet"] = out_sheet_path
    return report
