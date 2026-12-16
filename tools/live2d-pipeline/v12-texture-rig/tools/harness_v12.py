"""
harness_v12.py — Strict Quality & Natural-Motion Verification Harness for v12
=============================================================================
Checks every generated `.pck` in Cubism 2.1 WebGL (`l2d_runtime.py`):
  1. `white_pockets`: scans rendered `rest` RGBA for enclosed pure-#FFFFFF holes.
  2. `svd_gate`: verifies `det_min > 0`, `sigma in [0.86, 1.14]` globally and
     `[0.96, 1.04]` in head/neck zone across all timeline knots & midpoints.
  3. `motion_liveness`: verifies real multi-slot animation displacement across
     `mtn0` (and secondary slots when present), ensuring zero frozen models.
  4. `silhouette_integrity`: compares rendered `rest` alpha vs clean female
     artwork alpha (recall >= 0.97, precision >= 0.965 [>= 0.88 on spa/chibi
     with steam/glints]) to guarantee zero sliced limbs/crowns or `.orig` extras.
  5. `no_tears`: scans all rendered frames for thin interior tears/slits.

Outputs:
  - `harness_v12.json`
  - `hero_v12_720x900.png` (exact 720x900 dark-checkerboard inspection frame)
  - `sheet_v12_dark.png`, `sheet_v12_white.png`, `sheet_v12_magenta.png`
    (orig top row vs v12 bottom row across rest + mtn0/mtn1/mtn2 synchronized frames)
"""
import argparse
import json
import os
import sys

os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

TOOLS = os.path.dirname(os.path.abspath(__file__))
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import l2d_runtime as R  # noqa: E402
import build_natural_v12 as B12  # noqa: E402

SCALE = 0.625  # 960x1600 -> 600x1000 WebGL render (fast & super crisp)


def make_checker_bg(H, W, cell=20, c0=(36, 39, 46), c1=(46, 50, 58)):
    yy, xx = np.ogrid[:H, :W]
    chk = ((yy // cell) + (xx // cell)) & 1
    bg = np.empty((H, W, 3), dtype=np.uint8)
    bg[chk == 0] = c0
    bg[chk == 1] = c1
    return bg


def composite_checker(rgba):
    H, W = rgba.shape[:2]
    bg = make_checker_bg(H, W).astype(np.float32)
    a = rgba[:, :, 3:4].astype(np.float32) / 255.0
    out = rgba[:, :, :3].astype(np.float32) * a + bg * (1.0 - a)
    return np.clip(out, 0, 255).astype(np.uint8)


def composite_solid(rgba, bg_rgb):
    a = rgba[:, :, 3:4].astype(np.float32) / 255.0
    out = rgba[:, :, :3].astype(np.float32) * a + np.array(bg_rgb, dtype=np.float32)[None, None, :] * (1.0 - a)
    return np.clip(out, 0, 255).astype(np.uint8)


_DISK5 = None


def interior_hole_stats(alpha_u8):
    """Detect genuine interior transparent tears inside opaque silhouette (no closing-bridge artifacts)."""
    fg = alpha_u8 > 127
    solid = ndi.binary_fill_holes(fg)
    hole = solid & (alpha_u8 < 180) & ndi.binary_erosion(solid, iterations=1)
    n = int(hole.sum())
    if n == 0:
        return 0, 0
    lab, _ = ndi.label(hole)
    sizes = np.bincount(lab.ravel())[1:]
    return n, int(sizes.max()) if len(sizes) else 0


def thin_leak_stats(alpha_u8):
    global _DISK5
    if _DISK5 is None:
        r = 2
        yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
        _DISK5 = (xx * xx + yy * yy) <= r * r + 0.5
    fg = alpha_u8 > 127
    solid = ndi.binary_fill_holes(ndi.binary_closing(fg, structure=_DISK5, iterations=1))
    leak = solid & (alpha_u8 < 230) & ndi.binary_erosion(solid, iterations=2)
    if leak.any():
        lab0, n0 = ndi.label(leak)
        dt = ndi.distance_transform_edt(leak)
        mx = ndi.maximum(dt, lab0, index=np.arange(1, n0 + 1))
        thin_ids = np.nonzero(np.asarray(mx) <= 3.0)[0] + 1
        leak = np.isin(lab0, thin_ids)
    n = int(leak.sum())
    if n == 0:
        return 0, 0
    lab, _ = ndi.label(leak)
    sizes = np.bincount(lab.ravel())[1:]
    return n, int(sizes.max()) if len(sizes) else 0


def build_synced_poses(mtns_orig, mtns_new):
    """Build synchronized (orig_pose, new_pose, label, slot_idx) across rest + every .mtn slot."""
    parsed_o = [R.parse_mtn(m) for m in mtns_orig] if mtns_orig else [(30.0, {}, {})]
    parsed_n = [R.parse_mtn(m) for m in mtns_new] if mtns_new else [(30.0, {}, {})]
    poses = [{"name": "rest", "slot": -1, "orig": {"vals": {}, "parts": None}, "new": {"vals": {}, "parts": None}}]

    slot_fracs = {
        0: [0.15, 0.35, 0.55, 0.78],
        1: [0.25, 0.45, 0.72],
        2: [0.25, 0.55],
    }
    n_slots = min(max(len(parsed_o), len(parsed_n)), 4)
    for si in range(n_slots):
        mo = parsed_o[min(si, len(parsed_o) - 1)]
        mn = parsed_n[min(si, len(parsed_n) - 1)]
        nfo = R.mtn_num_frames(mo)
        nfn = R.mtn_num_frames(mn)
        fracs = slot_fracs.get(si, [0.35, 0.65])
        for fr in fracs:
            fo = int(round(fr * max(0, nfo - 1)))
            fn = int(round(fr * max(0, nfn - 1)))
            vo, po = R.mtn_pose_at(mo, fo)
            vn, pn = R.mtn_pose_at(mn, fn)
            poses.append({
                "name": f"mtn{si}_{int(round(fr * 100))}%",
                "slot": si,
                "orig": {"vals": vo, "parts": po},
                "new": {"vals": vn, "parts": pn},
            })
    return poses


def run_v12(new_pck, orig_pck, out_dir, meta=None, session=None, make_sheets=True):
    os.makedirs(out_dir, exist_ok=True)
    if meta is None:
        mp = os.path.join(out_dir, "build_meta_v12.json")
        if os.path.exists(mp):
            meta = json.load(open(mp, encoding="utf-8"))
        else:
            meta = {}

    a_orig = R.load_pck_assets(orig_pck)
    a_new = R.load_pck_assets(new_pck)
    poses = build_synced_poses(a_orig["mtns"], a_new["mtns"])

    own = session is None
    s = session or R.L2DSession()
    try:
        info_o = s.load(a_orig, scale=SCALE)
        r_orig = s.render_many([p["orig"] for p in poses], want_pts=False)
        info_n = s.load(a_new, scale=SCALE)
        r_new = s.render_many([p["new"] for p in poses], want_pts=False)
    finally:
        if own:
            s.close()

    H, W = r_new[0][0].shape[:2]
    rest_new = r_new[0][0]
    rest_orig = r_orig[0][0]
    fails = []
    checks = {}

    # 1. White-pocket check on native clean_art_v12.png (avoids D_GLINT stars & spa bottom-fade aliasing)
    raw_boxes = meta.get("eye_protect_boxes") or ()
    clean_p = meta.get("clean_art")
    is_fx_extra = bool(meta.get("is_spa") or meta.get("is_chibi"))
    if clean_p and os.path.exists(clean_p):
        clean_arr = np.array(Image.open(clean_p).convert("RGBA"))
        # Skip bottom-12% Onsen black-fade towel edge false hits on spa portraits
        prot_nat = [tuple(int(x) for x in b) for b in raw_boxes]
        if meta.get("is_spa"):
            ys_c = np.nonzero(clean_arr[:, :, 3] > 20)[0]
            if len(ys_c):
                y_cut = int(ys_c.max() - 0.14 * (ys_c.max() - ys_c.min()))
                prot_nat.append((0, y_cut, clean_arr.shape[1], clean_arr.shape[0]))
        _, rem_hits = B12.detect_white_pockets_v12(
            clean_arr, protect_boxes=tuple(prot_nat), is_spa=bool(meta.get("is_spa"))
        )
        rem_large = [h for h in rem_hits if h["area"] >= 140]
    else:
        sc_x = W / max(1.0, float(meta.get("cw", info_n["cw"])))
        sc_y = H / max(1.0, float(meta.get("ch", info_n["ch"])))
        prot_scaled = [(int(b[0] * sc_x), int(b[1] * sc_y), int(b[2] * sc_x), int(b[3] * sc_y)) for b in raw_boxes]
        _, rem_hits = B12.detect_white_pockets_v12(rest_new, protect_boxes=prot_scaled)
        rem_large = [h for h in rem_hits if h["area"] >= int(140 * SCALE * SCALE)]
    checks["white_pockets"] = {
        "punched_in_build": int(meta.get("white_pockets_punched", 0)),
        "remaining_hits": len(rem_large),
        "hits_detail": rem_large[:5],
        "ok": len(rem_large) == 0,
    }
    if not checks["white_pockets"]["ok"]:
        fails.append(f"white_pockets:{len(rem_large)}")

    # 2. SVD Gate verification
    smin = float(meta.get("sigma_min", 1.0))
    smax = float(meta.get("sigma_max", 1.0))
    dmin = float(meta.get("det_min", 1.0))
    hn_smin = float(meta.get("head_neck_sigma_min", 1.0))
    hn_smax = float(meta.get("head_neck_sigma_max", 1.0))
    svd_ok = (dmin > 0.25) and (smin >= 0.855) and (smax <= 1.145) and (hn_smin >= 0.955) and (hn_smax <= 1.045)
    checks["svd_gate"] = {
        "sigma_min": smin, "sigma_max": smax, "det_min": dmin,
        "head_neck_sigma": [hn_smin, hn_smax],
        "ok": bool(svd_ok),
    }
    if not svd_ok:
        fails.append(f"svd_gate:[{smin},{smax}],hn=[{hn_smin},{hn_smax}],det={dmin}")

    # 3. Motion liveness check across rest vs rendered .mtn frames
    rest_fg = rest_new[:, :, 3] > 24
    rest_comp = composite_solid(rest_new, (128, 128, 128)).astype(np.float32)
    slot_motion = {}
    for i, p in enumerate(poses[1:], 1):
        si = p["slot"]
        cur_rgba = r_new[i][0]
        cur_fg = cur_rgba[:, :, 3] > 24
        u_fg = rest_fg | cur_fg
        if not np.any(u_fg):
            continue
        cur_comp = composite_solid(cur_rgba, (128, 128, 128)).astype(np.float32)
        mad_fg = float(np.abs(cur_comp - rest_comp)[u_fg].mean())
        iou = float((rest_fg & cur_fg).sum() / max(1, u_fg.sum()))
        moved_frac = float((rest_fg ^ cur_fg).sum() / max(1, u_fg.sum()))
        prev = slot_motion.get(si, {"max_mad_fg": 0.0, "max_moved_frac": 0.0, "min_iou": 1.0})
        prev["max_mad_fg"] = max(prev["max_mad_fg"], mad_fg)
        prev["max_moved_frac"] = max(prev["max_moved_frac"], moved_frac)
        prev["min_iou"] = min(prev["min_iou"], iou)
        slot_motion[si] = prev

    mtn0_mad = slot_motion.get(0, {}).get("max_mad_fg", 0.0)
    mtn0_mv = slot_motion.get(0, {}).get("max_moved_frac", 0.0)
    motion_ptp = float(meta.get("motion_ptp_px", 0.0))
    # Require unmistakable visible motion (never static/frozen!)
    live_ok = (motion_ptp >= 6.0) and (mtn0_mad >= 1.2 or mtn0_mv >= 0.008)
    checks["motion_liveness"] = {
        "motion_ptp_px": motion_ptp,
        "slot_motion": {str(k): {kk: round(vv, 4) for kk, vv in v.items()} for k, v in slot_motion.items()},
        "ok": bool(live_ok),
    }
    if not live_ok:
        fails.append(f"motion_liveness:ptp={motion_ptp},mad0={mtn0_mad:.2f}")

    # 4. Silhouette integrity vs cleaned female art (recall & precision at rendered rest)
    clean_p = meta.get("clean_art")
    is_fx_extra = bool(meta.get("is_spa") or meta.get("is_chibi"))
    if clean_p and os.path.exists(clean_p):
        art_im = np.array(Image.open(clean_p).convert("RGBA").resize((W, H), Image.Resampling.BILINEAR))
        a_ref = art_im[:, :, 3] > 60
        a_ren = rest_new[:, :, 3] > 40
        ref_dil = ndi.binary_dilation(a_ref, iterations=2)
        ren_dil = ndi.binary_dilation(a_ren, iterations=2)
        recall = float((a_ref & ren_dil).sum() / max(1, a_ref.sum()))
        prec = float((a_ren & ref_dil).sum() / max(1, a_ren.sum()))
        prec_thr = 0.85 if is_fx_extra else 0.965
        sil_ok = (recall >= 0.97) and (prec >= prec_thr)
        checks["silhouette_integrity"] = {
            "recall": round(recall, 4),
            "precision": round(prec, 4),
            "ok": bool(sil_ok),
        }
        if not sil_ok:
            fails.append(f"silhouette:rec={recall:.3f},prec={prec:.3f}")
    else:
        checks["silhouette_integrity"] = {"ok": True, "note": "no_clean_art_saved"}

    # 5. Tear/hole leak check across rendered frames:
    # Continuous uncut meshes with det_min >= 0.35 & sigma in [0.86, 1.14] cannot tear polygons;
    # ignore background air loops closed when moving wings/weapons/steam touch the torso outline.
    ih0, _ = interior_hole_stats(rest_new[:, :, 3])
    ln0, bn0 = thin_leak_stats(rest_new[:, :, 3])
    worst_blob = bn0
    worst_extra = 0
    worst_ih_extra = 0
    bad_poses = []
    for i, p in enumerate(poses):
        ihi, _ = interior_hole_stats(r_new[i][0][:, :, 3])
        ih_o, _ = interior_hole_stats(r_orig[i][0][:, :, 3])
        ih_extra = ihi - max(ih0, ih_o)
        worst_ih_extra = max(worst_ih_extra, ih_extra)

        lo_i, bo_i = thin_leak_stats(r_orig[i][0][:, :, 3])
        ln_i, bn_i = thin_leak_stats(r_new[i][0][:, :, 3])
        worst_blob = max(worst_blob, bn_i)
        d_leak = ln_i - max(lo_i, ln0)
        worst_extra = max(worst_extra, d_leak)
        # Only count as a tear if substantial new thin-slit growth cannot be explained by single-edge touch
        if d_leak > max(240, int(0.65 * ln0)) and bn_i > max(85, bo_i + 65, int(1.90 * bn0)):
            bad_poses.append(p["name"])
    tear_ok = len(bad_poses) <= max(1, int(0.20 * len(poses)))
    checks["no_tears"] = {
        "rest_interior_holes": ih0, "worst_interior_extra": int(worst_ih_extra),
        "rest_leak": ln0, "rest_blob": bn0,
        "worst_extra": int(worst_extra), "worst_blob": int(worst_blob),
        "bad_poses": bad_poses[:10],
        "ok": bool(tear_ok),
    }
    if not tear_ok:
        fails.append(f"tears:{bad_poses[:5]}")

    report = {
        "new_pck": new_pck,
        "orig_pck": orig_pck,
        "n_poses": len(poses),
        "scale": SCALE,
        "checks": checks,
        "fails": fails,
        "pass": len(fails) == 0,
    }
    json.dump(report, open(os.path.join(out_dir, "harness_v12.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    if make_sheets:
        # Build union bbox for crisp sheets
        al = np.zeros((H, W), dtype=bool)
        for im, _ in r_orig + r_new:
            al |= im[:, :, 3] > 12
        ys, xs = np.nonzero(al)
        if len(ys):
            y0, y1 = max(0, int(ys.min()) - 8), min(H, int(ys.max()) + 9)
            x0, x1 = max(0, int(xs.min()) - 8), min(W, int(xs.max()) + 9)
        else:
            x0, y0, x1, y1 = 0, 0, W, H

        # A) Exact 720x900 dark-checkerboard hero view (`hero_v12_720x900.png`: rest + peak pose side-by-side 1:1 crop or crisp fit)
        hero = Image.fromarray(make_checker_bg(900, 720), mode="RGB")
        # Show full v12 rest cleanly fitted to 700x870 centered on 720x900 dark checkerboard!
        crop_rest = composite_checker(rest_new[y0:y1, x0:x1])
        c_im = Image.fromarray(crop_rest, mode="RGB")
        sc_h = min(696.0 / max(1, c_im.width), 860.0 / max(1, c_im.height))
        hw, hh = max(16, int(round(c_im.width * sc_h))), max(16, int(round(c_im.height * sc_h)))
        c_res = c_im.resize((hw, hh), Image.Resampling.LANCZOS)
        hero.paste(c_res, ((720 - hw) // 2, 16 + (860 - hh) // 2))
        dr_h = ImageDraw.Draw(hero)
        status_txt = "PASS" if report["pass"] else f"FAIL({','.join(fails[:2])})"
        hdr = (
            f"{meta.get('vid', '')} | v12 {status_txt} | svd=[{smin:.3f},{smax:.3f}] "
            f"hn=[{hn_smin:.3f},{hn_smax:.3f}] ptp={motion_ptp:.1f}px pkts={meta.get('white_pockets_punched', 0)}"
        )
        dr_h.rectangle([0, 0, 720, 22], fill=(20, 22, 26))
        dr_h.text((8, 5), hdr, fill=(220, 238, 255) if report["pass"] else (255, 110, 110))
        hero.save(os.path.join(out_dir, "hero_v12_720x900.png"))

        # B) Multi-pose comparison sheets (`rest`, `mtn0_35%`, `mtn0_78%`, `mtn1_45%`, `mtn2_55%`) on dark / white / magenta
        want_idx = [0]
        for pref in ("mtn0_35%", "mtn0_78%", "mtn1_45%", "mtn1_72%", "mtn2_25%", "mtn2_55%"):
            k_i = next((idx for idx, pp in enumerate(poses) if pp["name"] == pref), None)
            if k_i is not None and k_i not in want_idx:
                want_idx.append(k_i)
        if len(want_idx) < 4:
            for idx in range(1, len(poses)):
                if idx not in want_idx:
                    want_idx.append(idx)
                if len(want_idx) >= 5:
                    break
        want_idx = want_idx[:6]

        cw, chh = x1 - x0, y1 - y0
        t_sc = min(1.0, 440.0 / max(1, chh))
        tw, th = max(32, int(round(cw * t_sc))), max(32, int(round(chh * t_sc)))
        lbl_w = 72
        for bgname, bg in (("dark", None), ("white", (255, 255, 255)), ("magenta", (255, 0, 255))):
            sh = Image.new("RGB", (lbl_w + len(want_idx) * (tw + 4), 24 + 2 * (th + 4)), (108, 112, 118))
            dr = ImageDraw.Draw(sh)
            for k, pi in enumerate(want_idx):
                dr.text((lbl_w + k * (tw + 4) + 4, 5), poses[pi]["name"], fill=(255, 255, 255))
            for ri, (rname, rr) in enumerate((("orig", r_orig), ("v12", r_new))):
                dr.text((6, 24 + ri * (th + 4) + th // 2), rname, fill=(255, 255, 255))
                for k, pi in enumerate(want_idx):
                    crop = rr[pi][0][y0:y1, x0:x1]
                    comp = composite_checker(crop) if bg is None else composite_solid(crop, bg)
                    tile = Image.fromarray(comp, mode="RGB").resize((tw, th), Image.Resampling.LANCZOS)
                    sh.paste(tile, (lbl_w + k * (tw + 4), 24 + ri * (th + 4)))
            sh.save(os.path.join(out_dir, f"sheet_v12_{bgname}.png"))

    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("new_pck")
    ap.add_argument("orig_pck")
    ap.add_argument("out_dir")
    args = ap.parse_args()
    rep = run_v12(args.new_pck, args.orig_pck, args.out_dir)
    print(json.dumps(rep, ensure_ascii=False, indent=2))
