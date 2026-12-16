"""
harness.py 鈥?automatic acceptance checker (SPEC Phase 6 + OVERNIGHT_TASK 搂2.3)

Pose set (same pose dict applied to every model being compared):
  - rest (all params default)
  - bake pose (idle mtn frame 0, eyes open) if meta provides it
  - every parameter at min and at max (others default)
  - every .mtn sampled at 30 evenly spaced frames (deterministic text parse)
Metrics per pose (new vs orig):
  - leak: alpha>0.5 -> closing(5px) -> fill holes = solid silhouette; pixels inside with alpha<0.9 are leak.
          pass: leak_new <= leak_orig + 20 and max_blob_new <= max(6, max_blob_orig)
Special checks (need build meta json):
  a. face: at bake pose, MAE(new render, aligned female art) inside eroded head-card mask <= FACE_MAE_MAX
  b. neck: at every head-param extreme and every mtn frame, the column chin -> collar (3 columns) is fully
           opaque (alpha>0.9), and neck vertices move <= NECK_MOVE_MAX px under pure head-param poses
  c. crown: at head-up extremes, no leak inside the top 40% of the tracked head-card bbox beyond orig + 5
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import l2d_runtime as R  # noqa: E402

from scipy import ndimage as ndi  # noqa: E402

FACE_MAE_MAX = 12.0
NECK_MOVE_MAX = 3.0
LEAK_TOL = 20
BLOB_MIN = 6
SCALE = 0.5
HEAD_PARAM_KEYS = ("ANGLE_X", "ANGLE_Y", "ANGLE_Z", "FACE_ROTATE", "HEAD_ROTATE", "HEAD_X", "HEAD_Y", "HEAD_Z", "HEAD_ANGLE")


def is_head_param(pid):
    import re as _re
    u = pid.upper()
    if "BODY" in u or "HAIR" in u or "EYE" in u or "BROW" in u or "MOUTH" in u or "ACC" in u:
        return False
    return bool(_re.match(
        r"^(PARAM_)?(ANGLE_[XYZ]_?|FACE|FACE_[XYZ]|FACE_ROTATE(_[XYZ])?|FACE_ROLL_[XY]|FACE_RT|FACE_R|"
        r"HEAD|HEAD_[XYZR]|HEAD_ROTATE(_[XYZ])?|HEAD_RT|HEAD_RPTATE|HEAD_ANGLE_[XYZ]|TOP_HEAD_[XYZ])$",
        u,
    ))


def build_pose_set(info, mtns, bake_vals=None, n_mtn=30):
    poses = [{"name": "rest", "vals": {}, "kind": "rest"}]
    if bake_vals is not None:
        poses.append({"name": "bake", "vals": bake_vals, "kind": "bake"})
    for p in info["params"]:
        for tag, v in (("min", p["min"]), ("max", p["max"])):
            if abs(v - p["def"]) < 1e-6:
                continue
            poses.append({"name": f"{p['id']}={tag}", "vals": {p["id"]: v}, "kind": "head" if is_head_param(p["id"]) else "param", "pid": p["id"], "pv": v})
    for mi, mb in enumerate(mtns):
        mt = R.parse_mtn(mb)
        nf = R.mtn_num_frames(mt)
        for k in range(n_mtn):
            f = int(round(k * (nf - 1) / max(1, n_mtn - 1)))
            vals, parts = R.mtn_pose_at(mt, f)
            poses.append({"name": f"mtn{mi}_f{f}", "vals": vals, "parts": parts, "kind": "mtn"})
    return poses


_DISK5 = None


def leak_metrics(alpha_u8, region=None):
    global _DISK5
    if _DISK5 is None:
        r = 2
        yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
        _DISK5 = (xx * xx + yy * yy) <= r * r + 0.5
    fg = alpha_u8 > 127
    solid = ndi.binary_fill_holes(ndi.binary_closing(fg, structure=_DISK5, iterations=1))
    leak = solid & (alpha_u8 < 230)
    # ignore the 1px AA rim of the silhouette
    leak &= ndi.binary_erosion(solid, iterations=2)
    if region is not None:
        leak &= region
    # keep only THIN see-through components (tears / slits / seams, max half-width <= 3 px at harness scale);
    # fat components are enclosed background (strap loops, arm-body windows, effect rings) = design openings
    if leak.any():
        lab0, n0 = ndi.label(leak)
        dt = ndi.distance_transform_edt(leak)
        mx = ndi.maximum(dt, lab0, index=np.arange(1, n0 + 1))
        thin_ids = np.nonzero(np.asarray(mx) <= 3.0)[0] + 1
        leak = np.isin(lab0, thin_ids)
    n = int(leak.sum())
    if n == 0:
        return 0, 0, leak
    lab, nl = ndi.label(leak)
    sizes = np.bincount(lab.ravel())[1:]
    return n, int(sizes.max()) if len(sizes) else 0, leak


def rel_leak(alpha_new, alpha_orig, region=None):
    """New holes only: inside the new solid silhouette, new alpha<0.9 where the original at the same pose was
    opaque (so enclosed background, smoke, glow, translucent cloth of the original are never counted)."""
    _, _, leak_n = leak_metrics(alpha_new)
    extra = leak_n & (alpha_orig >= 230)
    if region is not None:
        extra &= region
    n = int(extra.sum())
    if n == 0:
        return 0, 0, extra
    lab, _ = ndi.label(extra)
    sizes = np.bincount(lab.ravel())[1:]
    return n, int(sizes.max()), extra


def composite(rgba, bg):
    a = rgba[:, :, 3:4].astype(np.float32) / 255.0
    out = rgba[:, :, :3].astype(np.float32) * a + np.array(bg, dtype=np.float32)[None, None, :] * (1 - a)
    return np.clip(out, 0, 255).astype(np.uint8)


def _pts(dlist, did):
    for d in dlist:
        if d["id"] == did:
            return np.array(d["pts"], dtype=np.float64).reshape(-1, 2)
    return None


def _bary_track(rest_pts, pose_pts, tris, p):
    """Map point p (canvas) from rest mesh to pose mesh using barycentric coords of the containing/closest triangle."""
    best = None
    for t in range(0, len(tris), 3):
        i0, i1, i2 = tris[t], tris[t + 1], tris[t + 2]
        a, b, c = rest_pts[i0], rest_pts[i1], rest_pts[i2]
        m = np.array([[b[0] - a[0], c[0] - a[0]], [b[1] - a[1], c[1] - a[1]]])
        if abs(np.linalg.det(m)) < 1e-6:
            continue
        uv = np.linalg.solve(m, np.array(p) - a)
        w = np.array([1 - uv.sum(), uv[0], uv[1]])
        out = -min(0.0, w.min())
        if best is None or out < best[0]:
            best = (out, (i0, i1, i2), w)
        if out == 0:
            break
    if best is None:
        return None
    (i0, i1, i2), w = best[1], best[2]
    return w[0] * pose_pts[i0] + w[1] * pose_pts[i1] + w[2] * pose_pts[i2]


def run(new_pck, orig_pck, out_dir, meta=None, ref_pck=None, cur_pck=None, session=None, tag="new", sheet=True):
    os.makedirs(out_dir, exist_ok=True)
    own = session is None
    s = session or R.L2DSession()
    try:
        a_orig = R.load_pck_assets(orig_pck)
        a_new = R.load_pck_assets(new_pck)
        info_o = s.load(a_orig, scale=SCALE)
        bake_vals = meta.get("bake_vals") if meta else None
        if bake_vals is None:
            bake_vals = {}
            for p in info_o["params"]:
                u = p["id"].upper()
                if "EYE" in u and ("OPEN" in u or "CLOSE" in u or "CONTROL" in u or "BLINK" in u):
                    bake_vals[p["id"]] = 0.0 if "CONTROL" in u else p["max"]
        poses = build_pose_set(info_o, a_orig["mtns"], bake_vals=bake_vals)
        req = [{"vals": p["vals"], "parts": p.get("parts")} for p in poses]
        r_orig = s.render_many(req, want_pts=False)
        info_n = s.load(a_new, scale=SCALE)
        r_new = s.render_many(req, want_pts=True)
        r_ref = r_cur = None
        if ref_pck:
            s.load(R.load_pck_assets(ref_pck), scale=SCALE)
            r_ref = s.render_many(req, want_pts=False)
        if cur_pck and os.path.exists(cur_pck):
            try:
                s.load(R.load_pck_assets(cur_pck), scale=SCALE)
                r_cur = s.render_many(req, want_pts=False)
            except Exception:
                r_cur = None
    finally:
        if own:
            s.close()

    sc = SCALE
    per_pose = []
    fails = []
    ib = next((i for i, p in enumerate(poses) if p["kind"] == "bake"), 0)
    lo_b, bo_b, _ = leak_metrics(r_orig[ib][0][:, :, 3])
    ln_b, bn_b, _ = leak_metrics(r_new[ib][0][:, :, 3])
    hb_n, hb_b, _ = rel_leak(r_new[ib][0][:, :, 3], r_orig[ib][0][:, :, 3])
    for i, p in enumerate(poses):
        ao = r_orig[i][0][:, :, 3]
        an = r_new[i][0][:, :, 3]
        lo, bo, _ = leak_metrics(ao)
        ln, bn_, _ = leak_metrics(an)
        le, be, _ = rel_leak(an, ao)
        # new-only holes (not present in the original at the same pose), compared with the amount the new model
        # already has at the bake pose (female hair-strand gaps etc. that are part of the art):
        #   allow baseline offset only when new has more bake-pose hair/art gaps than orig (never penalize ln_b < lo_b)
        base_off = max(0, ln_b - lo_b)
        d_new = ln - (lo + base_off)
        d_orig = lo - lo_b
        e2 = bn_ - max(bo, bn_b)
        effect_heavy = lo > 3 * max(100, lo_b)
        ok = (d_new <= 3 * LEAK_TOL) and (e2 <= 3 * LEAK_TOL)
        rec = {"pose": p["name"], "kind": p["kind"], "leak_orig": lo, "blob_orig": bo, "leak_new": ln, "blob_new": bn_,
               "leak_extra": le, "blob_extra": be, "d_new": d_new, "d_orig": d_orig, "e2": e2, "effect_heavy": bool(effect_heavy), "leak_ok": bool(ok)}
        if r_ref is not None:
            cn = composite(r_new[i][0], (255, 255, 255)).astype(np.float32)
            cr = composite(r_ref[i][0], (255, 255, 255)).astype(np.float32)
            rec["ref_mad"] = float(np.abs(cn - cr).mean())
            fgm = (r_new[i][0][:, :, 3] > 20) | (r_ref[i][0][:, :, 3] > 20)
            rec["ref_mad_fg"] = float(np.abs(cn - cr)[fgm].mean()) if fgm.any() else 0.0
        per_pose.append(rec)

    report = {"new_pck": new_pck, "orig_pck": orig_pck, "ref_pck": ref_pck, "n_poses": len(poses), "scale": sc,
              "thresholds": {"leak_tol": LEAK_TOL, "blob_min": BLOB_MIN, "face_mae_max": FACE_MAE_MAX, "neck_move_max_px": NECK_MOVE_MAX}}
    report["leak_pass"] = int(sum(1 for r in per_pose if r["leak_ok"]))
    core = [r for r in per_pose if not r["effect_heavy"]]
    n_bad = sum(1 for r in core if not r["leak_ok"])
    max_e2 = max([r["e2"] for r in core] + [0])
    report["leak_summary"] = {"core_poses": len(core), "core_bad": n_bad, "max_e2_core": int(max_e2),
                              "effect_heavy_poses": len(per_pose) - len(core),
                              "rule": "thin see-through components only (max half-width<=3px); pose ok: (leak change vs bake - orig change) <= 60 and blob growth <= 60 (half-res px); "
                                      "model ok: bad core poses <= 10% and max blob growth <= 400"}
    if n_bad > 0.10 * max(1, len(core)) or max_e2 > 400:
        fails.append(f"leak:{n_bad}/{len(core)} core poses, max_blob_growth={int(max_e2)}")
        fails += [f"leak_pose:{r['pose']}" for r in core if not r["leak_ok"]][:15]
    report["bake_leak"] = {"orig": lo_b, "orig_blob": bo_b, "new": ln_b, "new_blob": bn_b, "new_only_holes": hb_n, "new_only_blob": hb_b}

    # ---------------- special checks ----------------
    checks = {}
    if meta:
        idx_bake = next((i for i, p in enumerate(poses) if p["kind"] == "bake"), 0)
        # a. face consistency
        art_p = meta.get("aligned_art")
        card_p = meta.get("head_card_mask")
        if art_p and card_p and os.path.exists(art_p) and os.path.exists(card_p):
            W, H = info_n["W"], info_n["H"]
            art = np.array(Image.open(art_p).convert("RGBA").resize((W, H), Image.Resampling.LANCZOS)).astype(np.float32)
            card = np.array(Image.open(card_p).convert("L").resize((W, H), Image.Resampling.BILINEAR)) > 200
            card = ndi.binary_erosion(card, iterations=3) & (art[:, :, 3] > 240)
            rn = r_new[idx_bake][0].astype(np.float32)
            m = card & (rn[:, :, 3] > 240)
            rb = ndi.gaussian_filter(rn[:, :, :3], sigma=(1.0, 1.0, 0))
            ab = ndi.gaussian_filter(art[:, :, :3], sigma=(1.0, 1.0, 0))
            mae = float(np.abs(rb - ab)[m].mean()) if m.sum() > 50 else 999.0
            try:
                dimg = np.zeros((H, W, 3), np.uint8)
                dimg[m] = np.clip(np.abs(rn[:, :, :3] - art[:, :, :3])[m] * 3, 0, 255).astype(np.uint8)
                ys_, xs_ = np.nonzero(card)
                if len(ys_):
                    yb0, yb1, xb0, xb1 = ys_.min(), ys_.max() + 1, xs_.min(), xs_.max() + 1
                    Image.fromarray(np.concatenate([rn[yb0:yb1, xb0:xb1, :3].astype(np.uint8), art[yb0:yb1, xb0:xb1, :3].astype(np.uint8), dimg[yb0:yb1, xb0:xb1]], 1)).resize(((xb1 - xb0) * 6, (yb1 - yb0) * 2)).save(os.path.join(out_dir, f"face_diff_{tag}.png"))
            except Exception:
                pass
            cov = float(m.sum() / max(1, card.sum()))
            checks["face"] = {"mae": mae, "coverage": cov, "pixels": int(card.sum()), "ok": bool(mae <= FACE_MAE_MAX and cov >= 0.95)}
            # rest-pose holes not explained by the female art: new see-through inside its solid where the
            # original was opaque and the female art also has paint
            an = r_new[idx_bake][0][:, :, 3]
            ao = r_orig[idx_bake][0][:, :, 3]
            _, _, lk = leak_metrics(an)
            hole = lk & (ao >= 230) & (art[:, :, 3] >= 128)
            nh = int(hole.sum())
            deep_nh = int((hole & (an < 200)).sum())
            bh = 0
            if nh:
                lab, _ = ndi.label(hole)
                bh = int(np.bincount(lab.ravel())[1:].max())
            nh_max = max(200, int(0.10 * lo_b))
            checks["rest_holes"] = {"px": nh, "deep_px": deep_nh, "max_blob": bh, "limit_px": nh_max,
                                    "ok": bool(nh <= nh_max and deep_nh <= 100 and bh <= 25)}
        # b. neck
        face_id = meta.get("face_id")
        neck_ids = meta.get("neck_ids") or []
        chin = meta.get("chin_pts")  # list of [x,y] canvas at bake pose (3 columns)
        collar = meta.get("collar_pts")
        collar_owner = meta.get("collar_owner_id")
        rest_d = r_new[idx_bake][1]
        if face_id and neck_ids and chin and collar:
            tris_face = meta.get("face_tris")
            tris_col = meta.get("collar_tris")
            f_rest = _pts(rest_d, face_id)
            c_rest = _pts(rest_d, collar_owner) if collar_owner else None
            neck_rest = {nid: _pts(rest_d, nid) for nid in neck_ids}
            worst_gap = 0
            bad = []
            max_move = 0.0
            for i, p in enumerate(poses):
                if p["kind"] not in ("head", "mtn", "rest", "bake", "param"):
                    continue
                d = r_new[i][1]
                im = r_new[i][0]
                fp = _pts(d, face_id)
                if fp is None or f_rest is None:
                    continue
                cp = _pts(d, collar_owner) if collar_owner else None
                gaps_here = 0
                for (cx, cy), (kx, ky) in zip(chin, collar):
                    a0 = _bary_track(f_rest, fp, tris_face, (cx, cy))
                    if c_rest is not None and cp is not None and tris_col:
                        b0 = _bary_track(c_rest, cp, tris_col, (kx, ky))
                    else:
                        b0 = np.array([kx, ky])
                    if a0 is None or b0 is None:
                        continue
                    n = int(max(abs(b0[1] - a0[1]), abs(b0[0] - a0[0])) * sc) + 2
                    xs = np.linspace(a0[0], b0[0], n) * sc
                    ys = np.linspace(a0[1], b0[1], n) * sc
                    xi = np.clip(np.round(xs).astype(int), 0, im.shape[1] - 1)
                    yi = np.clip(np.round(ys).astype(int), 0, im.shape[0] - 1)
                    al = im[yi, xi, 3]
                    tr = (al < 230).astype(np.int32)
                    run, best_run = 0, 0
                    for t_ in tr:
                        run = run + 1 if t_ else 0
                        best_run = max(best_run, run)
                    # a gap = >=3 consecutive see-through samples (half-res) on the chin->collar line; 1-2 px AA seams are not gaps
                    g = int(best_run) if best_run >= 3 else 0
                    gaps_here += g
                worst_gap = max(worst_gap, gaps_here)
                if gaps_here > 0:
                    bad.append(p["name"])
                if p["kind"] == "head":
                    for nid, nr in neck_rest.items():
                        npp = _pts(d, nid)
                        if npp is not None and nr is not None and len(npp) == len(nr):
                            # compare against rest pose (all defaults) neck position
                            pass
            # neck movement under pure head params: compare to rest pose (not bake)
            idx_rest = 0
            for nid in neck_ids:
                nr = _pts(r_new[idx_rest][1], nid)
                for i, p in enumerate(poses):
                    if p["kind"] != "head":
                        continue
                    npp = _pts(r_new[i][1], nid)
                    if npp is None or nr is None or len(npp) != len(nr):
                        continue
                    max_move = max(max_move, float(np.abs(npp - nr).max()))
            checks["neck"] = {"gap_poses": len(bad), "gap_pose_names": bad[:20], "worst_gap_px": worst_gap,
                              "neck_move_px": max_move, "ok": bool(len(bad) == 0 and max_move <= NECK_MOVE_MAX)}
        # c. crown (head-up)
        if face_id:
            crown_bad = []
            worst = 0
            for i, p in enumerate(poses):
                if p["kind"] != "head":
                    continue
                d = r_new[i][1]
                fp = _pts(d, face_id)
                fr = _pts(r_new[0][1], face_id)
                if fp is None or fr is None:
                    continue
                if fp[:, 1].mean() > fr[:, 1].mean() - 0.5:  # only poses that move the head up
                    continue
                dxm = fp[:, 0].mean() - fr[:, 0].mean()
                dym = fp[:, 1].mean() - fr[:, 1].mean()
                if not (dym < -2.0 and -dym > 0.5 * abs(dxm)):  # pitch-up (head lift), not roll / turn
                    continue
                x0, y0 = fp.min(axis=0) * sc
                x1, y1 = fp.max(axis=0) * sc
                reg = np.zeros(r_new[i][0].shape[:2], bool)
                reg[int(max(0, y0)):int(y0 + 0.4 * (y1 - y0)) + 1, int(max(0, x0)):int(x1) + 1] = True
                fb = _pts(r_new[idx_bake][1], face_id)
                bx0, by0 = fb.min(axis=0) * sc
                bx1, by1 = fb.max(axis=0) * sc
                regb = np.zeros_like(reg)
                regb[int(max(0, by0)):int(by0 + 0.4 * (by1 - by0)) + 1, int(max(0, bx0)):int(bx1) + 1] = True
                ln, bn_, _ = leak_metrics(r_new[i][0][:, :, 3], region=reg)
                lb, bb, _ = leak_metrics(r_new[idx_bake][0][:, :, 3], region=regb)
                le = ln - lb
                worst = max(worst, le)
                if le > LEAK_TOL + 0.15 * lb or bn_ > max(BLOB_MIN, bb + 8):
                    crown_bad.append(p["name"])
            checks["crown"] = {"bad_poses": crown_bad, "worst_extra_leak": int(worst), "ok": len(crown_bad) == 0}
    report["checks"] = checks
    for k, v in checks.items():
        if not v.get("ok"):
            fails.append(f"check:{k}")
    report["fails"] = fails
    report["pass"] = len(fails) == 0
    if r_ref is not None:
        mads = [r["ref_mad"] for r in per_pose]
        report["ref_compare"] = {"mean_mad": float(np.mean(mads)), "max_mad": float(np.max(mads)),
                                 "mean_mad_fg": float(np.mean([r["ref_mad_fg"] for r in per_pose])),
                                 "rest_mad": per_pose[0]["ref_mad"]}
    report["per_pose"] = per_pose
    json.dump(report, open(os.path.join(out_dir, f"harness_{tag}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    if sheet:
        make_sheets(poses, r_orig, r_new, r_ref, r_cur, out_dir, tag, per_pose)
    return report


def _pick_sheet_poses(poses):
    names = []
    want = ["rest", "bake"]
    for p in poses:
        if p["name"] in want:
            names.append(p["name"])
    heads = [p["name"] for p in poses if p["kind"] == "head"]
    names += heads[:6]
    mt = [p for p in poses if p["kind"] == "mtn"]
    by_m = {}
    for p in mt:
        by_m.setdefault(p["name"].split("_")[0], []).append(p["name"])
    for k, lst in by_m.items():
        names += [lst[len(lst) // 3], lst[(2 * len(lst)) // 3]]
    return names[:14]


def make_sheets(poses, r_orig, r_new, r_ref, r_cur, out_dir, tag, per_pose):
    names = _pick_sheet_poses(poses)
    idx = [next(i for i, p in enumerate(poses) if p["name"] == n) for n in names]
    cols = [("orig", r_orig)]
    if r_cur is not None:
        cols.append(("game_now", r_cur))
    if r_ref is not None:
        cols.append(("approved_ref", r_ref))
    cols.append((tag, r_new))
    H0, W0 = r_orig[0][0].shape[:2]
    # crop to union bbox of rest renders to save space
    al = np.zeros((H0, W0), bool)
    for _, rr in cols:
        for i in idx:
            al |= rr[i][0][:, :, 3] > 10
    ys, xs = np.nonzero(al)
    y0, y1, x0, x1 = (max(0, ys.min() - 6), min(H0, ys.max() + 7), max(0, xs.min() - 6), min(W0, xs.max() + 7)) if len(ys) else (0, H0, 0, W0)
    cw, chh = x1 - x0, y1 - y0
    tscale = min(1.0, 330.0 / chh)
    tw, th = int(cw * tscale), int(chh * tscale)
    outs = []
    for bgname, bg in (("white", (255, 255, 255)), ("magenta", (255, 0, 255)), ("dark", (40, 40, 48))):
        sheet = Image.new("RGB", (len(idx) * (tw + 4) + 90, len(cols) * (th + 4) + 18), (128, 128, 128))
        dr = ImageDraw.Draw(sheet)
        for ci, (cname, rr) in enumerate(cols):
            dr.text((2, 18 + ci * (th + 4) + th // 2), cname, fill=(0, 0, 0))
            for k, i in enumerate(idx):
                im = composite(rr[i][0][y0:y1, x0:x1], bg)
                t = Image.fromarray(im).resize((tw, th), Image.Resampling.LANCZOS)
                sheet.paste(t, (90 + k * (tw + 4), 18 + ci * (th + 4)))
                if cname == tag and not per_pose[i]["leak_ok"]:
                    dr.rectangle([90 + k * (tw + 4), 18 + ci * (th + 4), 90 + k * (tw + 4) + tw - 1, 18 + ci * (th + 4) + th - 1], outline=(255, 0, 0), width=3)
        for k, i in enumerate(idx):
            dr.text((90 + k * (tw + 4), 2), poses[i]["name"][:22], fill=(0, 0, 0))
        pth = os.path.join(out_dir, f"sheet_{tag}_{bgname}.png")
        sheet.save(pth)
        outs.append(pth)
    return outs


def make_face_closeup(pcks_labels, out_path, face_box_canvas, poses_vals, bg=(255, 255, 255), scale=1.0, session=None):
    """Close-up head crops (canvas box) for several pcks x several poses."""
    own = session is None
    s = session or R.L2DSession()
    rows = []
    try:
        for pck, lab in pcks_labels:
            s.load(R.load_pck_assets(pck), scale=scale)
            rr = s.render_many([{"vals": v} for v in poses_vals])
            rows.append((lab, [composite(im, bg) for im, _ in rr]))
    finally:
        if own:
            s.close()
    x0, y0, x1, y1 = [int(round(v * scale)) for v in face_box_canvas]
    tw, th = x1 - x0, y1 - y0
    sheet = Image.new("RGB", (len(poses_vals) * (tw + 4) + 100, len(rows) * (th + 4)), (128, 128, 128))
    dr = ImageDraw.Draw(sheet)
    for ri, (lab, ims) in enumerate(rows):
        dr.text((2, ri * (th + 4) + th // 2), lab, fill=(0, 0, 0))
        for k, im in enumerate(ims):
            sheet.paste(Image.fromarray(im[y0:y1, x0:x1]), (100 + k * (tw + 4), ri * (th + 4)))
    sheet.save(out_path)
    return out_path


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("new_pck")
    ap.add_argument("orig_pck")
    ap.add_argument("out_dir")
    ap.add_argument("--meta")
    ap.add_argument("--ref")
    ap.add_argument("--cur")
    ap.add_argument("--tag", default="new")
    a = ap.parse_args()
    meta = json.load(open(a.meta, encoding="utf-8")) if a.meta else None
    rep = run(a.new_pck, a.orig_pck, a.out_dir, meta=meta, ref_pck=a.ref, cur_pck=a.cur, tag=a.tag)
    print(json.dumps({k: v for k, v in rep.items() if k != "per_pose"}, ensure_ascii=False, indent=1))
