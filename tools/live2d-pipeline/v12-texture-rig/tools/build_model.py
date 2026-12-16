"""
build_model.py — generalized female-swap pipeline (c132_02 approved method, no per-model hand-written code)

    python build_model.py <vid> --config configs/<vid>.json [--out staging/<vid>]

What it does (all positions read from the model's own original mesh, nothing hard-coded):
  1. Rig at the bake pose (all params default, eyes open) from the real Cubism 2.1 runtime / v31 cache.
  2. Female art aligned to canvas (gpt_v32 padded-crop mapping, or a canvas-aligned preview).
  3. Kinematic classification: head group = drawables that move with head params; face base F = largest
     skin drawable of the head group behind the eyes; neck N = skin drawable under the chin, outside the head group.
  4. Head: the female face + hair (art, untouched pixels) becomes the texture of the original FACE slot F,
     whose cage is scaled to cover the female head; the other head sub-parts that live above the chin
     (eyes, brows, mouth, nose, ears, bangs, top hair) are cleared; head-bound parts that hang below the chin
     (long hair) are kept and receive the female art by visibility (z-buffer) bake.
  5. Neck: N's keyframes are locked to the rest shape (does not follow head turn), its top is extended behind
     the chin if needed, and it is painted with the female neck skin (visible art + smooth continuation).
  6. Body: smooth per-row narrowing field derived from the female silhouette vs the original silhouette
     (inward only, clamped), applied to cages (all keyframes, so .mtn stays intact). Then every visible body
     part receives the female art by z-buffer bake; occluded parts are continued smoothly from their visible part.
     Outer-silhouette pixels where the female art is background are trimmed (alpha only, never added).
  7. Never touched: .mtn, physics, parameters, deformers, draw order, UVs; effect parts (translucent / zero-opacity
     / config keep list) are neither warped nor repainted.
Outputs staging/<vid>/<vid>.pck, build_meta.json (consumed by harness.py), debug PNGs.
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
    if _p not in sys.path:
        sys.path.insert(0, _p)

from moc_renderer import read_pck_entries, pack_pck_uncompressed, _read_varint  # noqa: E402
import l2d_runtime as R  # noqa: E402

V31_CACHE = os.path.join(VIEWER_DIR, ".cache")
ART_DIR = os.path.join(AL2D, "nativerig_v31_cache")

DEFAULT_CFG = {
    "art": None,                # list of {"path":..., "mode": "gpt_v32"|"canvas", "y_from":..., "y_to":...} or a path
    "face_box": None,           # optional [x0,y0,x1,y1] canvas box forcing the head-card region
    "slim_strength": 1.0,       # multiplier on the silhouette-derived narrowing
    "slim_max_frac": 0.08,      # max inward move per side as fraction of row width
    "keep_parts": [],           # drawable ids left 100% untouched (no warp, no repaint)
    "chin_margin": 4,           # px below the original chin line still taken into the head card
    "neck_tuck": 26,            # neck top must reach this many px above the chin
    "atlas_scale": 2,
    "trim_enabled": True,
}


# ----------------------------------------------------------------------------------------------
# geometry helpers
# ----------------------------------------------------------------------------------------------
def mesh_arrays(m):
    w = np.array(m["world_pts"], dtype=np.float64).reshape(-1, 2)
    uv = np.array(m["uvs"], dtype=np.float64).reshape(-1, 2).copy()
    uv[:, 1] = 1.0 - uv[:, 1]
    return w, uv, list(m["tris"])


def raster_tris(pts, tris, W, H):
    """Yields (tri_index, ys, xs, bary(N,3)) for pixel centers inside each triangle of pts (canvas)."""
    for t in range(0, len(tris), 3):
        i0, i1, i2 = tris[t], tris[t + 1], tris[t + 2]
        (x0, y0), (x1, y1), (x2, y2) = pts[i0], pts[i1], pts[i2]
        mnx = max(0, int(math.floor(min(x0, x1, x2))))
        mxx = min(W - 1, int(math.ceil(max(x0, x1, x2))))
        mny = max(0, int(math.floor(min(y0, y1, y2))))
        mxy = min(H - 1, int(math.ceil(max(y0, y1, y2))))
        if mnx > mxx or mny > mxy:
            continue
        den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(den) < 1e-6:
            continue
        gx, gy = np.meshgrid(np.arange(mnx, mxx + 1) + 0.5, np.arange(mny, mxy + 1) + 0.5)
        w0 = ((y1 - y2) * (gx - x2) + (x2 - x1) * (gy - y2)) / den
        w1 = ((y2 - y0) * (gx - x2) + (x0 - x2) * (gy - y2)) / den
        w2 = 1.0 - w0 - w1
        ins = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
        if not ins.any():
            continue
        my, mx = np.nonzero(ins)
        yield (i0, i1, i2), my + mny, mx + mnx, np.stack([w0[my, mx], w1[my, mx], w2[my, mx]], 1)


def bilinear(img, x, y):
    H, W = img.shape[:2]
    x = np.clip(x, 0, W - 1.001)
    y = np.clip(y, 0, H - 1.001)
    x0 = np.floor(x).astype(np.int32)
    y0 = np.floor(y).astype(np.int32)
    fx = (x - x0)[:, None]
    fy = (y - y0)[:, None]
    im = img if img.ndim == 3 else img[:, :, None]
    c = (im[y0, x0] * (1 - fx) * (1 - fy) + im[y0, x0 + 1] * fx * (1 - fy) + im[y0 + 1, x0] * (1 - fx) * fy + im[y0 + 1, x0 + 1] * fx * fy)
    return c if img.ndim == 3 else c[:, 0]


class Raster:
    """Canvas rasterization of a rig: composite, top owner, per-layer alpha & coverage (crops)."""

    def __init__(self, rig, texs, skip=(), only=None, op_min=0.01):
        self.cw, self.ch = int(rig["cw"]), int(rig["ch"])
        W, H = self.cw, self.ch
        self.comp = np.zeros((H, W, 4), np.float32)
        self.top = np.full((H, W), -1, np.int32)
        self.layer_a = {}   # idx -> (y0,x0,alpha crop float)
        self.layer_rgb = {}
        self.cover = {}     # idx -> (y0,x0,bool crop) triangle coverage
        for m in sorted(rig["meshes"], key=lambda m: (m["draw_order"], m["idx"])):
            if m["idx"] in skip or (only is not None and m["idx"] not in only):
                continue
            if len(m["tris"]) < 3 or len(m["uvs"]) != m["nv"] * 2:
                continue
            tex = texs[m["tex_no"]] if 0 <= m["tex_no"] < len(texs) else None
            if tex is None:
                continue
            TH, TW = tex.shape[:2]
            w, uv, tris = mesh_arrays(m)
            x0, y0 = max(0, int(w[:, 0].min()) - 1), max(0, int(w[:, 1].min()) - 1)
            x1, y1 = min(W, int(w[:, 0].max()) + 2), min(H, int(w[:, 1].max()) + 2)
            if x1 <= x0 or y1 <= y0:
                continue
            la = np.zeros((y1 - y0, x1 - x0), np.float32)
            lrgb = np.zeros((y1 - y0, x1 - x0, 3), np.float32)
            cov = np.zeros((y1 - y0, x1 - x0), bool)
            for (i0, i1, i2), ys, xs, b in raster_tris(w, tris, W, H):
                u = (b[:, 0] * uv[i0, 0] + b[:, 1] * uv[i1, 0] + b[:, 2] * uv[i2, 0]) * (TW - 1)
                v = (b[:, 0] * uv[i0, 1] + b[:, 1] * uv[i1, 1] + b[:, 2] * uv[i2, 1]) * (TH - 1)
                s = bilinear(tex, u, v)
                cov[ys - y0, xs - x0] = True
                a = s[:, 3] / 255.0
                better = a > la[ys - y0, xs - x0]
                la[ys[better] - y0, xs[better] - x0] = a[better]
                lrgb[ys[better] - y0, xs[better] - x0] = s[better, :3]
            op = float(m.get("opacity", 1.0))
            self.layer_a[m["idx"]] = (y0, x0, la)
            self.layer_rgb[m["idx"]] = (y0, x0, lrgb)
            self.cover[m["idx"]] = (y0, x0, cov)
            if op <= op_min:
                continue
            sa = (la * op)[:, :, None]
            dst = self.comp[y0:y1, x0:x1]
            da = dst[:, :, 3:4] / 255.0
            oa = sa + da * (1 - sa)
            dst[:, :, :3] = (lrgb * sa + dst[:, :, :3] * da * (1 - sa)) / np.maximum(oa, 1e-6)
            dst[:, :, 3:4] = oa * 255.0
            tsub = self.top[y0:y1, x0:x1]
            tsub[(la * op) > 0.5] = m["idx"]

    def full(self, store, idx, dtype=np.float32):
        y0, x0, c = store[idx]
        out = np.zeros((self.ch, self.cw) + c.shape[2:], dtype=c.dtype if dtype is None else dtype)
        out[y0:y0 + c.shape[0], x0:x0 + c.shape[1]] = c
        return out


def push_pull_fill(rgb, known, levels=9):
    """Smooth membrane fill of unknown pixels from known ones (fast pyramid push-pull)."""
    rgb = rgb.astype(np.float32)
    w = known.astype(np.float32)
    pyr = []
    cur_c, cur_w = rgb * w[:, :, None], w
    for _ in range(levels):
        pyr.append((cur_c, cur_w))
        h, wd = cur_w.shape
        if h < 4 or wd < 4:
            break
        h2, w2 = (h + 1) // 2, (wd + 1) // 2
        c2 = np.zeros((h2, w2, 3), np.float32)
        w2a = np.zeros((h2, w2), np.float32)
        for dy in (0, 1):
            for dx in (0, 1):
                sc = cur_c[dy::2, dx::2]
                sw = cur_w[dy::2, dx::2]
                c2[:sc.shape[0], :sc.shape[1]] += sc
                w2a[:sw.shape[0], :sw.shape[1]] += sw
        cur_c, cur_w = c2, w2a
    # pull
    col = cur_c / np.maximum(cur_w, 1e-6)[:, :, None]
    for c, wl in reversed(pyr):
        h, wd = wl.shape
        up = np.repeat(np.repeat(col, 2, 0), 2, 1)[:h, :wd]
        up = np.array(Image.fromarray(np.clip(up, 0, 255).astype(np.uint8)).filter(ImageFilter.BoxBlur(1)), np.float32) if min(h, wd) > 8 else up
        wn = np.clip(wl, 0, 1)[:, :, None]
        col = np.where(wl[:, :, None] > 1e-6, c / np.maximum(wl, 1e-6)[:, :, None], up)
        col = wn * col + (1 - wn) * up
    out = rgb.copy()
    out[~known] = col[~known]
    return out


def fill_crop(rgb, known, region):
    """push-pull restricted to the bbox of region (with margin)."""
    if not region.any():
        return rgb
    ys, xs = np.nonzero(region | known)
    y0, y1 = max(0, ys.min() - 8), min(rgb.shape[0], ys.max() + 9)
    x0, x1 = max(0, xs.min() - 8), min(rgb.shape[1], xs.max() + 9)
    sub = rgb[y0:y1, x0:x1]
    k = known[y0:y1, x0:x1]
    if not k.any():
        return rgb
    out = rgb.copy()
    f = push_pull_fill(sub, k)
    r = region[y0:y1, x0:x1]
    out[y0:y1, x0:x1][r] = f[r]
    return out


def skin_mask(rgb, a=None):
    r, g, b = rgb[..., 0].astype(np.float32), rgb[..., 1].astype(np.float32), rgb[..., 2].astype(np.float32)
    m = (r > 120) & (r > g + 4) & (g > b - 6) & (r - b > 18) & (r - b < 120)
    if a is not None:
        m &= a > 0.5
    return m


# ----------------------------------------------------------------------------------------------
# moc cage access (same binary layout as nativerig_v3_pipeline.expand_mesh_cages_in_moc)
# ----------------------------------------------------------------------------------------------
def moc_mesh_index(moc_bytes, rig):
    pat = re.compile(rb"(?=\x00\x00([\x00-\x07][\x00-\xff])\x00\x00([\x00-\x07][\x00-\xff])\x19)")
    found = {}
    cands = {}
    for m in rig["meshes"]:
        cands.setdefault((m["nv"], len(m["tris"]) // 3, m["tex_no"]), []).append(m)
    for mr in pat.finditer(moc_bytes):
        nv = struct.unpack(">H", mr.group(1))[0]
        nt = struct.unpack(">H", mr.group(2))[0]
        if nv < 3 or nt < 1 or nv > 2500 or nt > 5000:
            continue
        off = mr.start()
        tex_no = struct.unpack_from(">i", moc_bytes, off - 4)[0]
        key = (nv, nt, tex_no)
        if key not in cands:
            continue
        p = off + 9
        try:
            n_idx, p = _read_varint(moc_bytes, p)
            if n_idx != nt * 3:
                continue
            p += n_idx * 4
            if moc_bytes[p] != 0x0F:
                continue
            p += 1
            n_kf, p = _read_varint(moc_bytes, p)
            kf_offs = []
            ok = True
            for _ in range(n_kf):
                if moc_bytes[p] not in (0x15, 0x1A, 0x1B):
                    ok = False
                    break
                p += 1
                flen, p = _read_varint(moc_bytes, p)
                if flen != nv * 2:
                    ok = False
                    break
                kf_offs.append(p)
                p += nv * 8
            if not ok or moc_bytes[p] not in (0x15, 0x1A, 0x1B):
                continue
            p += 1
            ulen, p = _read_varint(moc_bytes, p)
            if ulen != nv * 2:
                continue
            uvs = np.array(struct.unpack_from(f">{nv*2}f", moc_bytes, p), dtype=np.float64).reshape(nv, 2)
        except Exception:
            continue
        for cm in cands[key]:
            if cm["idx"] in found:
                continue
            cuv = np.array(cm["uvs"], dtype=np.float64).reshape(nv, 2).copy()
            cuv[:, 1] = 1.0 - cuv[:, 1]
            if np.max(np.abs(cuv - uvs)) < 2e-3:
                found[cm["idx"]] = {"nv": nv, "kf_offs": kf_offs}
                break
    return found


def read_kfs(moc, ent):
    nv = ent["nv"]
    return [np.array(struct.unpack_from(f">{nv*2}f", moc, o), dtype=np.float64).reshape(nv, 2) for o in ent["kf_offs"]]


def write_kfs(moc_ba, ent, kfs):
    nv = ent["nv"]
    for o, k in zip(ent["kf_offs"], kfs):
        struct.pack_into(f">{nv*2}f", moc_ba, o, *k.astype(np.float32).ravel().tolist())


def world_to_local_fit(world, kfs):
    """pick keyframe best matching the rest world shape (affine), return (kf_index, M 3x2 world->local)."""
    A = np.column_stack([world, np.ones(len(world))])
    best = None
    for i, k in enumerate(kfs):
        M, res, _, _ = np.linalg.lstsq(A, k, rcond=None)
        err = float(np.abs(A @ M - k).max())
        if best is None or err < best[0]:
            best = (err, i, M)
    return best[1], best[2], best[0]


# ----------------------------------------------------------------------------------------------
def _resolve_donor_art_vid(vid):
    m = re.match(r"^([a-z]+\d+)_(87|88|89)$", vid)
    if not m:
        return None
    bc, suf = m.group(1), m.group(2)
    pref = {"87": "10", "88": "02", "89": "01"}[suf]
    for s in (pref, "01", "02", "10", "00"):
        cand = f"{bc}_{s}"
        if os.path.exists(os.path.join(ART_DIR, f"gpt_v32_{cand}.png")) or os.path.exists(os.path.join(ART_DIR, f"preview_{cand}.png")):
            return cand
    return None


def _synthesize_v31_rig_from_orig(orig_p, moc_bytes, texs_pil, session=None):
    """Build v31-compatible rig dict directly from `.pck.orig` when `.cache/cubism21_v31_<vid>.json` is absent."""
    from moc_renderer import parse_moc_drawables
    parsed = parse_moc_drawables(moc_bytes, len(texs_pil))
    own = session is None
    s = session or R.L2DSession()
    try:
        assets = R.load_pck_assets(orig_p)
        info = s.load(assets, scale=0.25)
        bvals = eye_open_vals(info["params"])
        d_open = s.drawables_at(bvals)
        # Check eye blink delta
        cvals = {}
        for p in info["params"]:
            u = p["id"].upper()
            if "EYE" in u and ("OPEN" in u or "CLOSE" in u or "CONTROL" in u or "BLINK" in u):
                cvals[p["id"]] = p["max"] if ("CLOSE" in u or "CONTROL" in u) else p["min"]
        d_closed = {d["idx"]: np.array(d["pts"]).reshape(-1, 2) for d in s.drawables_at(cvals)} if cvals else {}
    finally:
        if own:
            s.close()

    # Match parsed moc drawables (uvs/tris) to runtime drawables by (id, nv) or (nv, tex_no)
    by_name_nv = {}
    by_nv_tex = {}
    for pd in parsed:
        by_name_nv.setdefault((pd["name"], pd["nv"]), []).append(pd)
        by_nv_tex.setdefault((pd["nv"], pd["tex_no"]), []).append(pd)
    used_pd = set()
    meshes = []
    for order_i, dr in enumerate(d_open):
        pts = dr["pts"]
        nv = len(pts) // 2
        if nv < 3:
            continue
        pd_match = None
        for cand in by_name_nv.get((dr["id"], nv), []):
            if id(cand) not in used_pd:
                pd_match = cand
                break
        if pd_match is None:
            for cand in by_nv_tex.get((nv, dr.get("tex", 0)), []):
                if id(cand) not in used_pd:
                    pd_match = cand
                    break
        if pd_match is None:
            continue
        used_pd.add(id(pd_match))
        uvs_v31 = np.array(pd_match["uvs"], dtype=np.float64).reshape(-1, 2).copy()
        uvs_v31[:, 1] = 1.0 - uvs_v31[:, 1]
        b_delta = 0.0
        if dr["idx"] in d_closed and len(d_closed[dr["idx"]]) == nv:
            b_delta = float(np.abs(np.array(pts).reshape(-1, 2) - d_closed[dr["idx"]]).max())
        meshes.append({
            "idx": int(dr["idx"]),
            "id": dr["id"],
            "tex_no": int(pd_match["tex_no"]),
            "nv": int(nv),
            "draw_order": int(dr.get("draw_order", order_i * 10)),
            "opacity": float(dr.get("op", 1.0)),
            "tris": [int(x) for x in pd_match["tris"]],
            "uvs": uvs_v31.ravel().tolist(),
            "world_pts": [float(x) for x in pts],
            "blink_delta": round(b_delta, 3),
        })
    return {"cw": int(info["cw"]), "ch": int(info["ch"]), "meshes": meshes}


def load_art(cfg, vid, rig, texs_orig_1x):
    """Return canvas-aligned female art RGBA float32 (ch, cw, 4) and source description."""
    import batch_nativerig_v3_families as bn
    import nativerig_v3_pipeline as nr3
    cw, ch = int(rig["cw"]), int(rig["ch"])
    arts = cfg.get("art")
    if not arts:
        v12_clean = os.path.join(ROOT, "staging", "v12", vid, "clean_art_v12.png")
        use_vid = vid
        if not (
            os.path.exists(v12_clean)
            or os.path.exists(os.path.join(ART_DIR, f"gpt_v32_{vid}.png"))
            or os.path.exists(os.path.join(ART_DIR, f"gpt_v31_{vid}.png"))
            or os.path.exists(os.path.join(ART_DIR, f"preview_{vid}.png"))
        ):
            dv = _resolve_donor_art_vid(vid)
            if dv:
                use_vid = dv
                v12_clean = os.path.join(ROOT, "staging", "v12", dv, "clean_art_v12.png")
        g = os.path.join(ART_DIR, f"gpt_v32_{use_vid}.png")
        g31 = os.path.join(ART_DIR, f"gpt_v31_{use_vid}.png")
        p = os.path.join(ART_DIR, f"preview_{use_vid}.png")
        # Onsen (`sc*`) uses `v12_clean` first because it includes towel-safe recuts & de-mustached `sc180_01`
        if vid.startswith(("sc", "sm")) and os.path.exists(v12_clean):
            arts = [{"path": v12_clean, "mode": "canvas"}]
        elif os.path.exists(g):
            arts = [{"path": g, "mode": "gpt_v32", "src_vid": use_vid}]
        elif os.path.exists(g31):
            arts = [{"path": g31, "mode": "gpt_v31", "src_vid": use_vid}]
        elif os.path.exists(v12_clean):
            arts = [{"path": v12_clean, "mode": "canvas"}]
        elif os.path.exists(p):
            arts = [{"path": p, "mode": "canvas"}]
        else:
            # Fallback to current game `.pck` female tex_0 if it was a 1-layer v4/v5/v12 female atlas
            cur_p = os.path.join(GAME, f"{vid}.pck")
            _, cents = read_pck_entries(cur_p)
            cpng = next((Image.open(io.BytesIO(e["data"])).convert("RGBA") for e in cents if e["data"][:4] == b"\x89PNG"), None)
            if cpng is None:
                raise FileNotFoundError(f"No female art found for {vid}")
            tmp_p = os.path.join(ROOT, "staging", "_fallback_art", f"{vid}.png")
            os.makedirs(os.path.dirname(tmp_p), exist_ok=True)
            cpng.resize((cw, ch), Image.Resampling.LANCZOS).save(tmp_p)
            arts = [{"path": tmp_p, "mode": "canvas"}]
    if isinstance(arts, str):
        arts = [{"path": arts, "mode": "gpt_v32" if "gpt_v32" in arts else "canvas"}]
    layers = []
    for a in arts:
        mode = a.get("mode", "gpt_v32")
        src_vid = a.get("src_vid", vid)
        if mode in ("gpt_v32", "gpt_v31"):
            if src_vid == vid:
                rig_s, tex_s = rig, texs_orig_1x
            else:
                rig_s = json.load(open(os.path.join(V31_CACHE, f"cubism21_v31_{src_vid}.json"), encoding="utf-8"))
                _, e_s = read_pck_entries(os.path.join(GAME, f"{src_vid}.pck.orig"))
                tex_s = [Image.open(io.BytesIO(e["data"])).convert("RGBA") for e in e_s if e["data"][:4] == b"\x89PNG"]
            ow, _ = bn.build_visibility_zbuffer(rig_s, tex_s)
            _, (sx0, sy0, side) = bn.make_padded_crop_1024(ow, margin_frac=0.088 if mode == "gpt_v32" else 0.055)
            g = nr3.cutout_keep_canvas_rgba(Image.open(a["path"]).convert("RGBA"))
            im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
            rs = g.resize((side, side), Image.Resampling.LANCZOS)
            im.paste(rs, (sx0, sy0), rs)
            arr = np.array(im, np.float32)
        else:
            im = Image.open(a["path"]).convert("RGBA")
            if im.size != (cw, ch):
                im = im.resize((cw, ch), Image.Resampling.LANCZOS)
            arr = np.array(im, np.float32)
        if a.get("shift"):
            arr = np.roll(arr, (int(a["shift"][1]), int(a["shift"][0])), axis=(0, 1))
        layers.append((a, arr))
    if len(layers) == 1:
        art = layers[0][1]
    else:
        yy = np.arange(ch, dtype=np.float32)[:, None, None]
        art = np.zeros((ch, cw, 4), np.float32)
        wsum = np.zeros((ch, 1, 1), np.float32)
        for a, arr in layers:
            yf, yt, fe = a.get("y_from", -1e9), a.get("y_to", 1e9), a.get("feather", 10.0)
            w = np.clip((yy - yf) / fe + 0.5, 0, 1) * np.clip((yt - yy) / fe + 0.5, 0, 1)
            art += w * arr
            wsum += w
        art /= np.maximum(wsum, 1e-6)
    # de-halo: replace RGB of semi-transparent rim with interior color (kills white fringe)
    a = art[:, :, 3]
    core = a > 235
    rim = (a > 4) & ~core
    if rim.any() and core.any():
        art[:, :, :3] = fill_crop(art[:, :, :3], core, rim)
    return art, [x[0] for x in layers]


def _write_varint(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            break
    return bytes(out)


def find_moc_parent(moc_bytes, name, before_off):
    """Find (parent_id, p_len_off, p_end_off) inside the drawable block preceding before_off."""
    nb = name.encode("utf-8")
    tag = b"\x32" + _write_varint(len(nb)) + nb + b"\x33"
    lo = max(0, before_off - 40000)
    pos = moc_bytes.rfind(tag, lo, before_off)
    if pos < 0:
        return None
    p = pos + len(tag)
    plen, q = _read_varint(moc_bytes, p)
    if q + plen > before_off or plen <= 0 or plen > 128:
        return None
    return moc_bytes[q:q + plen].decode("utf-8", "ignore"), p, q + plen


def arm_params(params):
    return [p for p in params if any(k in p["id"].upper() for k in ("ARM", "HAND", "ELBOW", "WRIST", "FINGER"))]


def _largest_center_span(row_mask, cx):
    """Return (L, R) of the row run near cx (bridging <=24px gaps, ignoring detached swords/wings/arms)."""
    xs = np.nonzero(row_mask)[0]
    if len(xs) < 4:
        return None
    gaps = np.nonzero(np.diff(xs) > 24)[0]
    if len(gaps) == 0:
        return int(xs[0]), int(xs[-1])
    splits = np.concatenate([[0], gaps + 1, [len(xs)]])
    best = None
    for a, b in zip(splits[:-1], splits[1:]):
        L, Rr = int(xs[a]), int(xs[b - 1])
        if L <= cx <= Rr:
            return L, Rr
        dist = min(abs(L - cx), abs(Rr - cx))
        if best is None or dist < best[0]:
            best = (dist, L, Rr)
    return (best[1], best[2]) if best else (int(xs[0]), int(xs[-1]))


def eye_open_vals(params):
    vals = {}
    for p in params:
        u = p["id"].upper()
        if "EYE" in u and ("OPEN" in u or "CLOSE" in u or "CONTROL" in u or "BLINK" in u):
            vals[p["id"]] = 0.0 if "CONTROL" in u else p["max"]
    return vals


def head_params(params):
    import harness
    return [p for p in params if harness.is_head_param(p["id"])]


# ----------------------------------------------------------------------------------------------
def build(vid, cfg, out_dir, session=None, log=print):
    t0 = time.time()
    os.makedirs(out_dir, exist_ok=True)
    c = dict(DEFAULT_CFG)
    c.update(cfg or {})
    orig_p = os.path.join(GAME, f"{vid}.pck.orig")
    head8, ents = read_pck_entries(orig_p)
    moc = bytes([e for e in ents if e["data"][:3] == b"moc"][0]["data"])
    png_idx = [i for i, e in enumerate(ents) if e["data"][:4] == b"\x89PNG"]
    texs_pil = [Image.open(io.BytesIO(ents[i]["data"])).convert("RGBA") for i in png_idx]
    texs_1x = [np.array(t, np.float32) for t in texs_pil]
    rig_cache_p = os.path.join(V31_CACHE, f"cubism21_v31_{vid}.json")
    if os.path.exists(rig_cache_p):
        rig = json.load(open(rig_cache_p, encoding="utf-8"))
    else:
        rig = _synthesize_v31_rig_from_orig(orig_p, moc, texs_pil, session=session)
    rig["meshes"].sort(key=lambda m: (m["draw_order"], m["idx"]))
    cw, ch = int(rig["cw"]), int(rig["ch"])
    by_idx = {m["idx"]: m for m in rig["meshes"]}
    by_id = {m["id"]: m for m in rig["meshes"]}
    meta = {"vid": vid, "cfg": c, "notes": []}

    # ---------------- runtime kinematics ----------------
    own = session is None
    s = session or R.L2DSession()
    try:
        assets = R.load_pck_assets(orig_p)
        info = s.load(assets, scale=0.25)
        bake_vals = eye_open_vals(info["params"])
        d_rest_raw = s.drawables_at(bake_vals)
        d_rest = {d["idx"]: np.array(d["pts"]).reshape(-1, 2) for d in d_rest_raw}
        hps = head_params(info["params"])
        disp = {i: 0.0 for i in d_rest}
        for p in hps:
            for v in (p["min"], p["max"]):
                if abs(v - p["def"]) < 1e-6:
                    continue
                vv = dict(bake_vals)
                vv[p["id"]] = v
                for d in s.drawables_at(vv):
                    a = np.array(d["pts"]).reshape(-1, 2)
                    if d["idx"] in d_rest and len(a) == len(d_rest[d["idx"]]):
                        disp[d["idx"]] = max(disp[d["idx"]], float(np.abs(a - d_rest[d["idx"]]).mean()))
        aps = arm_params(info["params"])
        disp_arm = {i: 0.0 for i in d_rest}
        for p in aps:
            for v in (p["min"], p["max"]):
                if abs(v - p["def"]) < 1e-6:
                    continue
                vv = dict(bake_vals)
                vv[p["id"]] = v
                for d in s.drawables_at(vv):
                    a = np.array(d["pts"]).reshape(-1, 2)
                    if d["idx"] in d_rest and len(a) == len(d_rest[d["idx"]]):
                        disp_arm[d["idx"]] = max(disp_arm[d["idx"]], float(np.abs(a - d_rest[d["idx"]]).mean()))
        # Also sample `.mtn` trajectories to measure per-drawable motion relative to main torso
        mtn_poses_sample = []
        for mb in assets.get("mtns", [])[:4]:
            mt = R.parse_mtn(mb)
            nf = max(1, R.mtn_num_frames(mt))
            for k_s in range(min(6, nf)):
                fi_s = int(round(k_s * (nf - 1) / max(1, min(6, nf) - 1)))
                v_s, p_s = R.mtn_pose_at(mt, fi_s)
                mtn_poses_sample.append((v_s, p_s))
        mtn_samples_pts = []
        for v_s, p_s in mtn_poses_sample:
            mtn_samples_pts.append({
                d["idx"]: (np.array(d["pts"]).reshape(-1, 2), float(d.get("op", 1.0)))
                for d in s.drawables_at(v_s, p_s)
            })
    finally:
        if own:
            s.close()
    meta["bake_vals"] = bake_vals
    meta["head_params"] = [p["id"] for p in hps]

    # ---------------- per-layer raster of the original at bake pose ----------------
    ras0 = Raster(rig, texs_1x)
    keep_ids = set(c["keep_parts"])

    def layer_stats(idx):
        if idx not in ras0.layer_a:
            return 0, 0.0, 0.0
        y0, x0, la = ras0.layer_a[idx]
        _, _, lrgb = ras0.layer_rgb[idx]
        _, _, cov = ras0.cover[idx]
        area = float((la > 0.5).sum())
        sk = float(skin_mask(lrgb, la).sum()) / max(1.0, area)
        nz = la > 0.05
        mean_a = float((la[nz] > 0.9).mean()) if nz.any() else 0.0
        return area, sk, mean_a

    stats = {m["idx"]: layer_stats(m["idx"]) for m in rig["meshes"]}
    effect = set()
    for m in rig["meshes"]:
        area, sk, mean_a = stats[m["idx"]]
        if m["id"] in keep_ids or m["id"].startswith(("D_ORB", "D_EFFECT", "EFFECT", "FX")) or mean_a < 0.35:
            effect.add(m["idx"])
    hidden_rest = {m["idx"] for m in rig["meshes"] if float(m.get("opacity", 1.0)) <= 0.01}

    # ---------------- face base F ----------------
    dmax = max(disp.values()) if disp else 0.0
    if dmax < 1.0:
        # Fallback kinematic discovery: find upper-head meshes via blink_delta, FACE/HEAD names, or upper-38% silhouette position
        ys_comp = np.nonzero(ras0.comp[:, :, 3] > 64)[0]
        y_top_c = float(ys_comp.min()) if len(ys_comp) else 0.0
        y_bot_c = float(ys_comp.max()) if len(ys_comp) else float(ch)
        y_cut_h = y_top_c + (0.52 if vid.startswith(("xc", "xm", "sc", "sm")) else 0.32) * max(1.0, y_bot_c - y_top_c)
        for i_d, pts_d in d_rest.items():
            if i_d not in by_idx or len(pts_d) == 0:
                continue
            nm_d = by_idx[i_d]["id"].upper()
            if float(pts_d[:, 1].max()) <= y_cut_h or "FACE" in nm_d or "HEAD" in nm_d or by_idx[i_d].get("blink_delta", 0) > 0.8:
                disp[i_d] = 10.0
        dmax = max(disp.values()) if disp else 0.0
        if dmax < 1.0:
            raise RuntimeError("no head region found")
        meta["notes"].append("head_fallback_spatial")
    min_disp = max(1.5, 0.12 * dmax)
    _SUBPART_TOKS = ("EYE", "BROW", "MOUTH", "NOSE", "TEETH", "LASH", "LIP", "BLINK", "EAR", "BLUSH", "CHEEK",
                     "HAT", "CAP", "SMOKE", "ORB", "WEAPON", "RING", "HORN", "WING", "NECK",
                     "ARM", "LEG", "HAND", "FOOT", "TAIL", "BELT", "HEADPHONE")
    _TORSO_TOKS = ("BODY", "TORSO", "CHEST")
    headish = [
        i for i in disp
        if i not in effect and i not in hidden_rest and i in by_idx
        and (
            disp[i] >= min_disp
            or (
                disp[i] >= max(1.0, 0.04 * dmax)
                and ("FACE" in by_idx[i]["id"].upper() or "HEAD" in by_idx[i]["id"].upper())
                and not any(t in by_idx[i]["id"].upper() for t in _SUBPART_TOKS)
            )
        )
    ]
    if not headish:
        headish = [i for i in disp if disp[i] >= 0.5 and i not in effect and i not in hidden_rest and i in by_idx]
    eye_like = {
        i for i in by_idx
        if i not in effect and i not in hidden_rest and disp.get(i, 0) > 1.0 and stats[i][0] < 4500
        and (by_idx[i].get("blink_delta", 0) > 0.8 or ("EYE" in by_idx[i]["id"].upper() and "BROW" not in by_idx[i]["id"].upper()))
    }
    min_eye_do = min([by_idx[i]["draw_order"] for i in eye_like], default=10 ** 9)
    small_head_parts = [
        i for i in headish
        if stats[i][0] < 1800 and i in d_rest and disp.get(i, 0) >= min_disp
    ]
    best = None
    for i in headish:
        area, sk, _ = stats[i]
        if area < 400:
            continue
        nm = by_idx[i]["id"].upper()
        sk_eff = max(sk, 0.08)
        score = area * (sk_eff ** 1.5)
        if by_idx[i]["draw_order"] > min_eye_do:
            score *= 0.2
        is_sub = (by_idx[i].get("blink_delta", 0) > 0.8 and area < 4500) or any(t in nm for t in _SUBPART_TOKS)
        is_torso_tok = any(t in nm for t in _TORSO_TOKS)
        if is_sub:
            score *= 0.001
        elif "HAIR" in nm:
            score *= 0.01
        elif "FACE" in nm or "HEAD" in nm:
            score *= 8.0
            if nm in ("FACE", "HEAD", "F_FACE", "F_HEAD", "D_HEAD.00"):
                score *= 2.0
        wpts = d_rest.get(i)
        above_cnt = 0
        below_cnt = 0
        if wpts is not None:
            bh = float(wpts[:, 1].max() - wpts[:, 1].min())
            bx0_, by0_ = wpts.min(axis=0)
            bx1_, by1_ = wpts.max(axis=0)
            if area > 0.06 * cw * ch or bh > 0.30 * ch:
                score *= 0.05
            # Face base sits BEHIND small facial subparts inside its bbox
            if not is_sub and small_head_parts:
                for j in small_head_parts:
                    if j == i:
                        continue
                    ctr_j = d_rest[j].mean(axis=0)
                    if bx0_ <= ctr_j[0] <= bx1_ and by0_ <= ctr_j[1] <= by1_:
                        if by_idx[j]["draw_order"] > by_idx[i]["draw_order"]:
                            above_cnt += 1
                        elif by_idx[j]["draw_order"] < by_idx[i]["draw_order"]:
                            below_cnt += 1
                if above_cnt > 0:
                    score *= (1.5 ** min(above_cnt, 4))
                else:
                    score *= 0.2
                if below_cnt > 0:
                    score *= (0.55 ** min(below_cnt, 4))
                elif area < 2200 and above_cnt == 0:
                    score *= 0.02
        if is_torso_tok and above_cnt == 0:
            score *= 0.01
        if best is None or score > best[0]:
            best = (score, i)
    if best is None:
        raise RuntimeError("face base not found")
    F = best[1]
    mF = by_idx[F]
    dF = disp[F]
    sk_F = stats[F][1]
    head_group = {i for i in disp if disp[i] >= 0.5 * dF and i in by_idx}
    log(f"[{vid}] face base F={mF['id']} disp={dF:.1f} head_group={len(head_group)} effect={len(effect)}")

    # chin line from F's own alpha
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
    # smooth & extend: outside F columns use the lowest point of F's lower contour
    valid = chin_y >= 0
    chin_sm = chin_y.copy()
    chin_sm[valid] = ndi.maximum_filter1d(chin_y[valid], 5)
    chin_low = float(np.percentile(chin_y[valid], 90))
    face_cx = 0.5 * (fx0 + fx1)
    face_w = fx1 - fx0
    chin_line_raw = np.where(valid, chin_sm, chin_low)

    # ---------------- neck N ----------------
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
        if area < 300:
            continue
        if not named and area > min(25000, max(12000, 1.5 * f_area)):
            continue
        if not named and disp_arm.get(i, 0.0) > 2.0:
            continue
        fh = max(1.0, fy1 - fy0)
        geo = (by0 < (fy1 + 0.08 * fh if named else fy1 + 0.02 * fh)) and (by1 > fy1 - 0.05 * fh) and (bx0 - 0.12 * face_w < face_cx < bx1 + 0.12 * face_w) \
            and (bx1 - bx0) < 1.35 * face_w and (by1 - by0) < 1.9 * fh and by0 > fy0 - 0.10 * fh
        skin_ok = (sk > 0.22) or (sk_F < 0.20 and by1 >= fy1 and m["draw_order"] < mF["draw_order"]) \
            or (disp.get(i, 0) > 0.5 and disp.get(i, 0) < 0.85 * dF and m["draw_order"] < mF["draw_order"] and by1 >= fy1 - 0.02 * fh)
        if not (named or (geo and skin_ok)):
            continue
        cx_n = 0.5 * (bx0 + bx1)
        cent_w = 1.0 / (1.0 + abs(cx_n - face_cx) / max(1.0, face_w))
        disp_w = 1.8 if (0.5 < disp.get(i, 0) < 0.85 * dF) else (1.0 if disp.get(i, 0) < 0.5 * dF else 0.5)
        ov_w = 1.5 if by0 < fy1 - 0.12 * fh else 1.0
        score = (3.0 if named else 1.0) * max(sk, 0.15) * min(area, 6000) * cent_w * disp_w * ov_w
        if neck is None or score > neck[0]:
            neck = (score, i)
    N = neck[1] if neck else None
    if N is not None:
        head_group.discard(N)
    log(f"[{vid}] neck N={by_idx[N]['id'] if N is not None else None}")
    # chin line: follow F's lower contour only above the neck span (when a neck exists); elsewhere never cut above chin_low
    xs_all = np.arange(cw)
    if N is not None:
        wNr = d_rest[N]
        nx0, nx1 = wNr[:, 0].min() - 4, wNr[:, 0].max() + 4
        in_neck = (xs_all >= nx0) & (xs_all <= nx1)
        chin_line = np.where(in_neck, chin_line_raw, np.maximum(chin_line_raw, chin_low)) + c["chin_margin"]
    else:
        in_neck = np.zeros(cw, bool)
        chin_line = np.maximum(chin_line_raw, chin_low) + c["chin_margin"]

    # ---------------- head card region ----------------
    art, art_src = load_art(c, vid, rig, texs_pil)
    yy = np.arange(ch)[:, None]
    # Thorough enclosed pure-white AI background pocket punching (`detect_white_pockets_v12`, protecting eyes & Onsen towels)
    try:
        from build_natural_v12 import detect_white_pockets_v12
        _prot_boxes = [(max(0, fx0 - 12), max(0, fy0 - 12), min(cw, fx1 + 12), min(ch, int(chin_low) + 6))]
        for _ei in eye_like:
            if _ei in d_rest and len(d_rest[_ei]):
                _ep = d_rest[_ei]
                _prot_boxes.append((max(0, int(_ep[:, 0].min()) - 14), max(0, int(_ep[:, 1].min()) - 14),
                                    min(cw, int(_ep[:, 0].max()) + 14), min(ch, int(_ep[:, 1].max()) + 14)))
        _orig_empty = ras0.comp[:, :, 3] < 32
        _punch, _hits = detect_white_pockets_v12(
            np.clip(art, 0, 255).astype(np.uint8),
            protect_boxes=tuple(_prot_boxes),
            orig_empty_mask=_orig_empty,
            is_spa=vid.startswith(("sc", "sm")),
        )
        if np.any(_punch):
            art[_punch, 3] = 0.0
            _rim_p = ndi.binary_dilation(_punch, iterations=1) & (art[:, :, 3] > 0)
            art[_rim_p, 3] = np.minimum(art[_rim_p, 3], 96.0)
            _core_p = art[:, :, 3] > 235
            _rim_all = (art[:, :, 3] > 4) & ~_core_p
            if _rim_all.any() and _core_p.any():
                art[:, :, :3] = fill_crop(art[:, :, :3], _core_p, _rim_all)
            meta["white_pockets_punched_px"] = int(_punch.sum())
            meta["white_pockets_count"] = len(_hits)
    except Exception as _e_wp:
        meta["notes"].append(f"white_pocket_fallback:{_e_wp}")
    A = art[:, :, 3] / 255.0
    art_fg = A > 0.5
    above = yy <= chin_line[None, :]
    Hcov = np.zeros((ch, cw), bool)
    hidden = set()
    kept_head = set()
    for i in head_group:
        if i == F or i not in ras0.cover:
            continue
        la = ras0.full(ras0.layer_a, i) > 0.3
        tot = la.sum()
        if tot == 0:
            hidden.add(i)
            continue
        frac_above = (la & above).sum() / tot
        if frac_above >= 0.8:
            hidden.add(i)
            Hcov |= la
        else:
            kept_head.add(i)
    Hcov |= Fa > 0.3
    # Also clear `hidden_rest` (`opacity==0` at rest) male facial expression overlays (winking eyes, nosebleeds, mouth swaps)
    for i_hr in hidden_rest:
        if i_hr == F or i_hr not in ras0.layer_a:
            continue
        if i_hr in effect and stats.get(i_hr, (0,))[0] > 0.65 * max(400.0, f_area):
            continue
        la_hr = ras0.full(ras0.layer_a, i_hr) > 0.15
        tot_hr = int(la_hr.sum())
        if tot_hr == 0 or (int((la_hr & above).sum()) / tot_hr) >= 0.70:
            hidden.add(i_hr)
            effect.discard(i_hr)
    Hcov = ndi.binary_dilation(Hcov, iterations=3)
    # body-top (non-head) coverage at rest
    body_comp = Raster(rig, texs_1x, skip=head_group | {F} | effect)
    body_top = body_comp.comp[:, :, 3] > 127
    orphan = art_fg & ~Hcov & ~body_top & above
    # below the chin (outside the neck span) female hair that hangs over empty background also belongs to the head
    below_ok = (~above) & (~in_neck[None, :]) & (yy <= chin_low + 0.9 * (fy1 - fy0))
    orphan |= art_fg & ~body_top & below_ok
    # keep only orphans connected to the head
    lab, nl = ndi.label(orphan | (Hcov & art_fg & above))
    keep_lab = set(np.unique(lab[Hcov & art_fg & above])) - {0}
    orphan &= np.isin(lab, list(keep_lab))
    card_region = (above & (Hcov | orphan)) | orphan
    if c.get("face_box"):
        x0, y0, x1, y1 = c["face_box"]
        fb = np.zeros_like(card_region)
        fb[y0:y1, x0:x1] = True
        card_region = fb & (art_fg | Hcov) & above
    # occluders: non-head layers drawn above F that are on top at rest
    top_full = ras0.top
    occ = np.zeros((ch, cw), bool)
    for m in rig["meshes"]:
        i = m["idx"]
        if i in head_group or i == F or i in hidden or m["draw_order"] <= mF["draw_order"] or i in effect:
            continue
        occ |= (top_full == i)
    occ &= card_region
    card_a = np.where(card_region & ~occ, A, 0.0)
    card_a = np.where(occ, 1.0, card_a)
    card_rgb = art[:, :, :3].copy()
    seed = card_region & ~occ & (A > 0.9)
    if occ.any():
        card_rgb = fill_crop(card_rgb, seed, occ)
    card = np.dstack([card_rgb, card_a * 255.0]).astype(np.float32)
    meta["orphan_px"] = int(orphan.sum())
    meta["occluded_head_px"] = int(occ.sum())

    # ---------------- cage edits ----------------
    idxmap = moc_mesh_index(moc, rig)
    miss = [by_idx[i]["id"] for i in (F, N) if i is not None and i not in idxmap]
    if miss:
        raise RuntimeError(f"moc cage not matched for {miss}")
    moc_ba = bytearray(moc)
    rig2 = json.loads(json.dumps(rig))
    by_idx2 = {m["idx"]: m for m in rig2["meshes"]}

    def apply_world_delta(i, dw, update_pts=True):
        ent = idxmap.get(i)
        if ent is None:
            return False
        w = np.array(by_idx2[i]["world_pts"], np.float64).reshape(-1, 2)
        kfs = read_kfs(moc, ent)
        _, M, err = world_to_local_fit(np.array(by_idx[i]["world_pts"]).reshape(-1, 2), kfs)
        dl = dw @ M[:2, :]
        cur = read_kfs(bytes(moc_ba), ent)
        write_kfs(moc_ba, ent, [k + dl for k in cur])
        if update_pts:
            by_idx2[i]["world_pts"] = (w + dw).ravel().tolist()
        return True

    # (a) body narrowing field from silhouettes
    warp_set = [m["idx"] for m in rig["meshes"] if m["idx"] not in effect and m["idx"] not in hidden and m["idx"] != F and m["id"] not in keep_ids]
    body_alpha = Raster(rig, texs_1x, only=set(warp_set) - head_group).comp[:, :, 3] > 127
    dL = np.zeros(ch)
    dR = np.zeros(ch)
    mLr = np.zeros(ch)
    mRr = np.zeros(ch)
    y_start = int(np.nanmax(chin_line[fx0:fx1 + 1])) if fx1 > fx0 else int(chin_low)
    for y in range(max(0, y_start), ch):
        ms = _largest_center_span(body_alpha[y], face_cx)
        fs = _largest_center_span(art_fg[y], face_cx)
        if ms is None or fs is None:
            continue
        mL, mR = ms
        fL, fR = fs
        wrow = mR - mL
        if wrow < 8:
            continue
        lim = c["slim_max_frac"] * wrow
        a_ = fL - mL
        b_ = fR - mR
        dL[y] = np.clip(a_, 0, lim) if a_ < 0.15 * wrow else 0.0
        dR[y] = np.clip(b_, -lim, 0) if -b_ < 0.15 * wrow else 0.0
        mLr[y], mRr[y] = mL, mR
    dL = ndi.gaussian_filter1d(dL, 22) * c["slim_strength"]
    dR = ndi.gaussian_filter1d(dR, 22) * c["slim_strength"]
    has = mRr > mLr
    if has.any():
        ys_h = np.nonzero(has)[0]
        mLr = np.interp(np.arange(ch), ys_h, ndi.gaussian_filter1d(mLr[has].astype(float), 6))
        mRr = np.interp(np.arange(ch), ys_h, ndi.gaussian_filter1d(mRr[has].astype(float), 6))
    # fade in under the chin so the neck/collar junction is continuous
    fade = np.clip((np.arange(ch) - y_start) / 40.0, 0, 1)
    dL *= fade
    dR *= fade

    def field(pts):
        y = np.clip(pts[:, 1], 0, ch - 1)
        yi = y.astype(int)
        L, Rr = mLr[yi], mRr[yi]
        t = np.clip((pts[:, 0] - L) / np.maximum(Rr - L, 1), 0, 1)
        dx = (1 - t) * dL[yi] + t * dR[yi]
        return np.stack([dx, np.zeros_like(dx)], 1)

    for i in warp_set:
        if i == N:
            continue
        w = np.array(rig["meshes"][0]["world_pts"]) if False else np.array(by_idx[i]["world_pts"], np.float64).reshape(-1, 2)
        dw = field(w)
        if np.abs(dw).max() > 0.05:
            apply_world_delta(i, dw)
    meta["slim_max_px"] = float(max(np.abs(dL).max(), np.abs(dR).max()))

    # (b) face base cage: scale & radially expand boundary to 100% cover the head card (zero crown/hair clipping!)
    ca_mask = card_a > 0.02
    ys_c, xs_c = np.nonzero(ca_mask)
    wF = np.array(by_idx[F]["world_pts"], np.float64).reshape(-1, 2)
    trisF = list(by_idx[F]["tris"])
    if len(ys_c):
        cx0, cy0, cx1, cy1 = xs_c.min(), ys_c.min(), xs_c.max(), ys_c.max()
        ctr = np.array([0.5 * (cx0 + cx1), 0.5 * (cy0 + cy1)])
        fctr = 0.5 * (wF.min(axis=0) + wF.max(axis=0))
        sx = max(1.0, (cx1 - cx0 + 10) / max(1.0, np.ptp(wF[:, 0])))
        sy = max(1.0, (cy1 - cy0 + 10) / max(1.0, np.ptp(wF[:, 1])))
        newF = None
        for it in range(30):
            cand = ctr + (wF - fctr) * np.array([sx, sy])
            cov = np.zeros((ch, cw), bool)
            for _, ys, xs, _ in raster_tris(cand, trisF, cw, ch):
                cov[ys, xs] = True
            missing = ca_mask & ~cov
            if missing.sum() == 0 or max(sx, sy) >= 8.5:
                newF = cand
                break
            sx *= 1.065
            sy *= 1.065
            newF = cand
        # Directional outer-vertex push if oval/tapered `FACE` polygon corners still miss hair tips
        missing = ca_mask & ~cov
        if missing.sum() > 0:
            v_vecs = newF - ctr[None, :]
            v_ang = np.arctan2(v_vecs[:, 1], v_vecs[:, 0])
            for _it_r in range(14):
                my_u, mx_u = np.nonzero(missing)
                if len(my_u) == 0:
                    break
                m_ang = np.arctan2(my_u - ctr[1], mx_u - ctr[0])
                # Push vertices within 40 deg of any uncovered pixel radially outward by 9%
                for vi in range(len(newF)):
                    da = np.abs(np.arctan2(np.sin(m_ang - v_ang[vi]), np.cos(m_ang - v_ang[vi])))
                    if da.min() < 0.72:
                        newF[vi] = ctr + (newF[vi] - ctr) * 1.09
                cov = np.zeros((ch, cw), bool)
                for _, ys, xs, _ in raster_tris(newF, trisF, cw, ch):
                    cov[ys, xs] = True
                missing = ca_mask & ~cov
        miss_px = int((ca_mask & ~cov).sum())
        meta["card_uncovered_px"] = miss_px
        if miss_px:
            card[:, :, 3][~cov] = 0
        apply_world_delta(F, newF - wF)
        meta["face_cage_scale"] = [float(sx), float(sy)]

    # (c) neck: narrow with the field, lock to rest shape, tuck its top behind the chin
    chin_pts, collar_pts, collar_owner, neck_y_cut = None, None, None, None
    if N is not None:
        wN = np.array(by_idx[N]["world_pts"], np.float64).reshape(-1, 2)
        dw = field(wN) if N in warp_set else np.zeros_like(wN)
        ncx = 0.5 * (wN[:, 0].min() + wN[:, 0].max())
        # chin at the neck center column = lowest card alpha
        col = int(np.clip(round(ncx), 0, cw - 1))
        cys = np.nonzero(card[:, col, 3] > 128)[0]
        chin_at = float(cys.max()) if len(cys) else float(chin_line[col])
        top = wN[:, 1].min()
        need = top - (chin_at - c["neck_tuck"])
        if need > 0:
            hgt = max(1.0, wN[:, 1].max() - top)
            wgt = np.clip(1.0 - (wN[:, 1] - top) / (0.6 * hgt), 0, 1)
            dw[:, 1] -= need * wgt
            meta["neck_extended_px"] = float(need)
        nx_a = max(0, int(math.floor(wN[:, 0].min())))
        nx_b = min(cw, int(math.ceil(wN[:, 0].max())) + 1)
        jaw_y_bot = max(chin_at, float(chin_line[nx_a:nx_b].max())) if nx_b > nx_a else chin_at
        neck_y_cut = min(float(wN[:, 1].max()) - 2.0, jaw_y_bot + 10.0)
        if by_idx[N]["draw_order"] < mF["draw_order"]:
            nwN = max(1.0, float(wN[:, 0].max() - wN[:, 0].min()))
            t_vert = np.clip((neck_y_cut - wN[:, 1]) / max(15.0, neck_y_cut - top), 0.0, 1.0)
            top_wgt = np.clip(t_vert * 3.0, 0.0, 1.0)
            pad_x = max(28.0, 0.35 * nwN)
            dw[:, 0] += ((wN[:, 0] - ncx) / max(1.0, 0.5 * nwN)) * pad_x * top_wgt
        ent = idxmap[N]
        kfs = read_kfs(bytes(moc_ba), ent)
        ki, M, err = world_to_local_fit(wN, read_kfs(moc, ent))
        base = kfs[ki] + dw @ M[:2, :]
        write_kfs(moc_ba, ent, [base.copy() for _ in kfs])
        by_idx2[N]["world_pts"] = (wN + dw).ravel().tolist()
        meta["neck_lock"] = {"kf_index": int(ki), "n_kf": len(kfs), "fit_err": float(err)}
        # chin / collar probe points for the harness (prefer columns solid in orig and avoiding arm/hand/fx overlays)
        orig_na_r = ras0.full(ras0.layer_a, N) if N in ras0.layer_a else np.zeros((ch, cw), np.float32)
        _NOT_COLLAR_TOKS = ("ARM", "HAND", "FINGER", "ELBOW", "WRIST", "WEAPON", "SWORD", "KATANA",
                            "GUN", "STAFF", "BOW", "SHIELD", "WING", "TAIL", "FX", "PARTICLE", "EFFECT", "ORB")
        collar_skip = set(head_group) | {F, N} | set(hidden) | set(effect) | {
            m["idx"] for m in rig["meshes"]
            if disp_arm.get(m["idx"], 0.0) > 2.0 or any(t in m["id"].upper() for t in _NOT_COLLAR_TOKS)
        }
        collar_cands = [
            m["idx"] for m in sorted(rig["meshes"], key=lambda m: (m["draw_order"], m["idx"]), reverse=True)
            if m["idx"] not in collar_skip and float(m.get("opacity", 1.0)) > 0.01 and m["idx"] in ras0.layer_a
        ]

        def _find_collar(xcol, y_start):
            best_y, best_o = None, None
            for idx_c in collar_cands:
                y0c, x0c, lac = ras0.layer_a[idx_c]
                if not (x0c <= xcol < x0c + lac.shape[1]):
                    continue
                yc_lo = max(0, y_start - y0c)
                yc_hi = min(lac.shape[0], y_start + 400 - y0c)
                if yc_lo >= yc_hi:
                    continue
                hits = np.nonzero(lac[yc_lo:yc_hi, xcol - x0c] > 0.5)[0]
                if len(hits):
                    yv = y0c + yc_lo + int(hits[0])
                    if best_y is None or yv < best_y:
                        best_y, best_o = yv, idx_c
            if best_y is not None:
                return best_y + 3, best_o
            for yv in range(y_start, min(ch, y_start + 400)):
                o = top_full[yv, xcol]
                if o >= 0 and o != N and o not in head_group and o != F and o not in hidden:
                    return yv + 3, o
            return None, None

        card_solid = ndi.minimum_filter(card[:, :, 3], size=5) > 200
        solid_probes, fallback_probes = [], []
        x_lo = max(0, int(math.floor(wN[:, 0].min())))
        x_hi = min(cw, int(math.ceil(wN[:, 0].max())) + 1)
        for xcol in range(x_lo, x_hi):
            cys_raw = np.nonzero(card[:, xcol, 3] > 200)[0]
            cys = np.nonzero(card_solid[:, xcol])[0]
            if len(cys) < 8 or not len(cys_raw) or (int(cys_raw.max()) - int(cys.max())) > 6:
                continue
            cyy = float(cys.max()) - 1
            # Ensure neck has solid skin near/below cyy (avoids behind-ear hairlines with 0 neck overlap)
            y_chk0 = max(0, int(cyy) - 6)
            y_chk1 = min(ch, int(cyy) + 18)
            if not (orig_na_r[y_chk0:y_chk1, xcol] > 0.7).any():
                continue
            ky, col_own = _find_collar(xcol, int(cyy) + 3)
            if ky is not None:
                entry = (xcol, cyy, float(ky), col_own)
                y_span_hi = min(ch - 1, max(int(cyy), int(ky) - 3))
                if int(cyy) <= y_span_hi and (ras0.comp[int(cyy):y_span_hi + 1, xcol, 3] > 180).all():
                    solid_probes.append(entry)
                else:
                    fallback_probes.append(entry)
        valid_probes = solid_probes if solid_probes else fallback_probes
        chin_pts, collar_pts = [], []
        if len(valid_probes) >= 3:
            idxs = sorted({int(round((len(valid_probes) - 1) * f)) for f in (0.20, 0.50, 0.80)})
            for k in idxs:
                xcol, cyy, ky, col_own = valid_probes[k]
                chin_pts.append([xcol, cyy])
                collar_pts.append([xcol, ky])
                collar_owner = collar_owner or col_own
        elif len(valid_probes) >= 1:
            for xcol, cyy, ky, col_own in valid_probes:
                chin_pts.append([xcol, cyy])
                collar_pts.append([xcol, ky])
                collar_owner = collar_owner or col_own
        else:
            nw = wN[:, 0].max() - wN[:, 0].min()
            for dxo in (-0.18 * nw, 0.0, 0.18 * nw):
                xcol = int(np.clip(round(ncx + dxo), 0, cw - 1))
                cys = np.nonzero(card[:, xcol, 3] > 200)[0]
                cyy = float(cys.max()) - 2 if len(cys) else chin_at - 2
                ky, col_own = _find_collar(xcol, int(cyy) + 3)
                if ky is None:
                    continue
                chin_pts.append([xcol, cyy])
                collar_pts.append([xcol, float(ky)])
                collar_owner = collar_owner or col_own
    # ---------------- textures ----------------
    # re-evaluate the edited moc in the real runtime so baking uses the exact deformed positions
    own2 = session is None
    s2 = session or R.L2DSession()
    try:
        targets = {}
        if len(ys_c):
            targets[F] = newF
        if N is not None:
            targets[N] = np.array(by_idx2[N]["world_pts"], np.float64).reshape(-1, 2)
        for it in range(5):
            s2.load(assets, scale=0.25, moc_override=bytes(moc_ba))
            act = {d["idx"]: d for d in s2.drawables_at(bake_vals)}
            worst = 0.0
            for i, tgt in targets.items():
                ap_ = np.array(act[i]["pts"], np.float64).reshape(-1, 2)
                res_ = tgt - ap_
                worst = max(worst, float(np.abs(res_).max()))
                if it < 4 and np.abs(res_).max() > 1.0:
                    apply_world_delta(i, res_, update_pts=False)
            meta.setdefault("cage_refine_residual", []).append(worst)
            if worst <= 1.0:
                break
        if it == 4 or worst > 1.0:
            s2.load(assets, scale=0.25, moc_override=bytes(moc_ba))
            act = {d["idx"]: d for d in s2.drawables_at(bake_vals)}
        # If neck still moves under pure head params (parent deformer is head-bound), find best torso-bound parent
        if N is not None and collar_owner is not None and collar_owner in idxmap:
            n_rest_chk = np.array(act[N]["pts"], np.float64).reshape(-1, 2)
            max_n_hmv = 0.0
            for p in hps:
                for v in (p["min"], p["max"]):
                    if abs(v - p["def"]) < 1e-6:
                        continue
                    vv = dict(bake_vals)
                    vv[p["id"]] = v
                    d_hm = {d["idx"]: np.array(d["pts"], np.float64).reshape(-1, 2) for d in s2.drawables_at(vv)}
                    if N in d_hm and len(d_hm[N]) == len(n_rest_chk):
                        max_n_hmv = max(max_n_hmv, float(np.abs(d_hm[N] - n_rest_chk).max()))
            if max_n_hmv > 2.0:
                ent_n = idxmap[N]
                p_old = find_moc_parent(bytes(moc_ba), by_idx[N]["id"], ent_n["kf_offs"][0])
                if p_old is not None:
                    # Measure orig N deltas on major body params so we pick a parent matching collar/torso motion
                    hp_ids = {p["id"] for p in hps}
                    body_ps = [p for p in info["params"] if p["id"] not in hp_ids and any(t in p["id"].upper() for t in ("BODY", "UPPER", "MAIN"))]
                    if body_ps:
                        s2.load(assets, scale=0.25)
                        n_orig_r = np.array([d for d in s2.drawables_at(bake_vals) if d["idx"] == N][0]["pts"], np.float64).reshape(-1, 2)
                        orig_bp_deltas = {}
                        scored_bps = []
                        for p in body_ps:
                            for tag_v, v in (("min", p["min"]), ("max", p["max"])):
                                if abs(v - p["def"]) < 1e-6:
                                    continue
                                vv = dict(bake_vals)
                                vv[p["id"]] = v
                                dn_ = np.array([d for d in s2.drawables_at(vv) if d["idx"] == N][0]["pts"], np.float64).reshape(-1, 2)
                                del_ = dn_ - n_orig_r
                                scored_bps.append((float(np.abs(del_).mean()), p["id"], v, del_))
                        scored_bps.sort(key=lambda x: -x[0])
                        ref_bps = [(pid, pv, del_) for _, pid, pv, del_ in scored_bps[:4]]
                    else:
                        ref_bps = []
                    # Gather unique candidate parents from nearby non-head meshes (prefer single-kf children first)
                    nx0_, ny0_ = float(n_rest_chk[:, 0].min()), float(n_rest_chk[:, 1].min())
                    nx1_, ny1_ = float(n_rest_chk[:, 0].max()), float(n_rest_chk[:, 1].max())
                    cand_list = []
                    seen_p = {p_old[0]}
                    c_meshes = [by_idx[collar_owner]] + [
                        m for m in rig["meshes"]
                        if m["idx"] != N and m["idx"] != F and m["idx"] not in head_group
                        and m["idx"] not in hidden and m["idx"] not in effect and m["idx"] in idxmap
                        and disp.get(m["idx"], 0.0) < 2.5 and float(m.get("opacity", 1.0)) > 0.01
                    ]
                    # Sort non-collar_owner candidates by disp<1.0, nkf==1 first, then proximity to N
                    def _cand_key(m):
                        if m["idx"] == collar_owner:
                            return (0, 0, 0, 0.0)
                        w_m = np.array(m["world_pts"], np.float64).reshape(-1, 2)
                        dist = max(0.0, nx0_ - w_m[:, 0].max(), w_m[:, 0].min() - nx1_, ny0_ - w_m[:, 1].max(), w_m[:, 1].min() - ny1_)
                        return (1, 0 if disp.get(m["idx"], 0.0) < 1.0 else 1, 0 if len(idxmap[m["idx"]]["kf_offs"]) == 1 else 1, dist)
                    for m in sorted(c_meshes, key=_cand_key):
                        if m["idx"] != collar_owner and _cand_key(m)[3] > 250.0:
                            continue
                        pm = find_moc_parent(bytes(moc_ba), m["id"], idxmap[m["idx"]]["kf_offs"][0])
                        if pm is not None and pm[0] not in seen_p:
                            seen_p.add(pm[0])
                            cand_list.append((pm[0], m["idx"]))
                        if len(cand_list) >= 16:
                            break
                    moc_bak = bytes(moc_ba)
                    idx_bak = idxmap
                    best_rep = None
                    tgt_N = np.array(by_idx2[N]["world_pts"], np.float64).reshape(-1, 2)
                    for cand_p, ref_idx in cand_list:
                        try:
                            new_pb = cand_p.encode("utf-8")
                            moc_rep = bytearray(moc_bak[:p_old[1]] + _write_varint(len(new_pb)) + new_pb + moc_bak[p_old[2]:])
                            idx_rep = moc_mesh_index(bytes(moc_rep), rig)
                            if N not in idx_rep or ref_idx not in idx_rep:
                                continue
                            wC = np.array(by_idx2[ref_idx]["world_pts"], np.float64).reshape(-1, 2)
                            _, M_col, err_col = world_to_local_fit(wC, read_kfs(bytes(moc_rep), idx_rep[ref_idx]))
                            if err_col >= 5.0:
                                continue
                            loc_N = np.column_stack([tgt_N, np.ones(len(tgt_N))]) @ M_col
                            ent_nr = idx_rep[N]
                            ok_rep = False
                            for _it in range(4):
                                write_kfs(moc_rep, ent_nr, [loc_N.copy() for _ in ent_nr["kf_offs"]])
                                s2.load(assets, scale=0.25, moc_override=bytes(moc_rep))
                                act_r = {d["idx"]: d for d in s2.drawables_at(bake_vals)}
                                err_r = tgt_N - np.array(act_r[N]["pts"], np.float64).reshape(-1, 2)
                                if float(np.abs(err_r).max()) < 1.0:
                                    ok_rep = True
                                    break
                                loc_N = loc_N + err_r @ M_col[:2, :]
                            if not ok_rep:
                                continue
                            # Check head motion under new parent
                            n_rep_r = np.array(act_r[N]["pts"], np.float64).reshape(-1, 2)
                            rep_hmv = 0.0
                            for p in hps:
                                for v in (p["min"], p["max"]):
                                    if abs(v - p["def"]) < 1e-6:
                                        continue
                                    vv = dict(bake_vals)
                                    vv[p["id"]] = v
                                    dn_ = np.array([d for d in s2.drawables_at(vv) if d["idx"] == N][0]["pts"], np.float64).reshape(-1, 2)
                                    rep_hmv = max(rep_hmv, float(np.abs(dn_ - n_rep_r).max()))
                            if rep_hmv > 1.5:
                                continue
                            body_err = 0.0
                            for pid, pv, orig_del in ref_bps:
                                vv = dict(bake_vals)
                                vv[pid] = pv
                                dn_ = np.array([d for d in s2.drawables_at(vv) if d["idx"] == N][0]["pts"], np.float64).reshape(-1, 2)
                                body_err += float(np.abs((dn_ - n_rep_r) - orig_del).mean())
                            if best_rep is None or body_err < best_rep[0]:
                                best_rep = (body_err, rep_hmv, cand_p, moc_rep, idx_rep, act_r)
                            if body_err < 2.0:
                                break
                        except Exception:
                            continue
                    if best_rep is not None:
                        _, _, cand_p, moc_rep, idx_rep, act_r = best_rep
                        moc_ba = moc_rep
                        idxmap = idx_rep
                        act = act_r
                        meta["neck_reparented"] = {"from": p_old[0], "to": cand_p, "orig_head_move_px": round(max_n_hmv, 2), "body_err": round(best_rep[0], 2)}
                    else:
                        moc_ba = bytearray(moc_bak)
                        idxmap = idx_bak
    finally:
        if own2:
            s2.close()
    drift = 0.0
    for i, m in by_idx2.items():
        d = act.get(i)
        if d is not None and len(d["pts"]) == len(m["world_pts"]):
            drift = max(drift, float(np.abs(np.array(d["pts"]) - np.array(m["world_pts"])).max()))
            m["world_pts"] = list(d["pts"])
    meta["cage_runtime_drift_px"] = drift
    s_at = int(c["atlas_scale"])
    texs_out = []
    for t in texs_pil:
        sc = s_at if t.width * s_at <= 2048 else 1
        if sc > 1:
            import batch_nativerig_v3_families as bn
            bled = bn._clean_bleed_rgba_all_low_alpha(np.array(t), radius=6)
            up = np.array(Image.fromarray(bled).resize((t.width * sc, t.height * sc), Image.Resampling.LANCZOS))
            up[:, :, 3] = np.array(t.split()[3].resize((t.width * sc, t.height * sc), Image.Resampling.LANCZOS))
            texs_out.append(up.astype(np.float32))
        else:
            texs_out.append(np.array(t, np.float32))

    def texel_world(i, tex_shape, rigd):
        m = rigd[i]
        TH, TW = tex_shape[:2]
        w = np.array(m["world_pts"], np.float64).reshape(-1, 2)
        uv = np.array(m["uvs"], np.float64).reshape(-1, 2).copy()
        uv[:, 1] = 1 - uv[:, 1]
        px = uv * np.array([TW, TH])
        tys, txs, wxs, wys = [], [], [], []
        for (i0, i1, i2), ys, xs, b in raster_tris(px, m["tris"], TW, TH):
            tys.append(ys)
            txs.append(xs)
            wxs.append(b[:, 0] * w[i0, 0] + b[:, 1] * w[i1, 0] + b[:, 2] * w[i2, 0])
            wys.append(b[:, 0] * w[i0, 1] + b[:, 1] * w[i1, 1] + b[:, 2] * w[i2, 1])
        if not tys:
            return None
        return np.concatenate(tys), np.concatenate(txs), np.concatenate(wxs), np.concatenate(wys)

    # clear hidden head parts (only texels not shared with kept parts; never punch holes in art_fg outside card)
    keep_uv = [np.zeros(t.shape[:2], bool) for t in texs_out]
    for m in rig2["meshes"]:
        if m["idx"] in hidden:
            continue
        tw_ = texel_world(m["idx"], texs_out[m["tex_no"]].shape, by_idx2)
        if tw_ is not None:
            keep_uv[m["tex_no"]][tw_[0], tw_[1]] = True
    art_rgb = art[:, :, :3]
    card_strict = card[:, :, 3] > 220
    _SUB_HID_TOKS = ("EYE", "BROW", "MOUTH", "NOSE", "TEETH", "LASH", "LIP", "BLUSH", "CHEEK")
    keep_hid_mask = art_fg & (~card_strict)
    for i in hidden:
        m = by_idx2[i]
        tw_ = texel_world(i, texs_out[m["tex_no"]].shape, by_idx2)
        if tw_ is None:
            continue
        ty, tx, wx, wy = tw_
        sel = ~keep_uv[m["tex_no"]][ty, tx]
        is_sub_hid = any(t in by_idx[i]["id"].upper() for t in _SUB_HID_TOKS) or (by_idx[i].get("blink_delta", 0) > 0.8 and stats[i][0] < 4500)
        la_i = ras0.full(ras0.layer_a, i) > 0.3 if i in ras0.layer_a else None
        rem = (la_i & keep_hid_mask) if (la_i is not None and not is_sub_hid) else None
        if rem is not None and int(rem.sum()) >= 4:
            ix = np.clip(np.round(wx).astype(int), 0, cw - 1)
            iy = np.clip(np.round(wy).astype(int), 0, ch - 1)
            sel_keep = sel & keep_hid_mask[iy, ix]
            sel_clr = sel & ~sel_keep
            texs_out[m["tex_no"]][ty[sel_clr], tx[sel_clr], 3] = 0
            if sel_keep.any():
                texs_out[m["tex_no"]][ty[sel_keep], tx[sel_keep], :3] = bilinear(art_rgb, wx[sel_keep], wy[sel_keep])
        else:
            texs_out[m["tex_no"]][ty[sel], tx[sel], 3] = 0

    # warped rest raster (orig textures) for visibility
    rig2_sorted = rig2
    ras1 = Raster(rig2_sorted, texs_1x, skip=hidden | {F})
    top1 = ras1.top
    art_rgb = art[:, :, :3]
    # per-layer visibility: layer has alpha and the layers above it are not (yet) opaque
    acc = np.zeros((ch, cw), np.float32)
    vis_map = {}
    for m in sorted(rig2["meshes"], key=lambda m: (m["draw_order"], m["idx"]), reverse=True):
        i = m["idx"]
        if i not in ras1.layer_a or float(m.get("opacity", 1.0)) <= 0.01:
            continue
        y0, x0, la = ras1.layer_a[i]
        sub = acc[y0:y0 + la.shape[0], x0:x0 + la.shape[1]]
        v = (la > 0.02) & (sub < 0.9)
        vis_map[i] = (y0, x0, v)
        if i in effect:
            continue
        sub[:] = sub + la * (1 - sub)

    def vis_full(i):
        if i not in vis_map:
            return np.zeros((ch, cw), bool)
        y0, x0, v = vis_map[i]
        out = np.zeros((ch, cw), bool)
        out[y0:y0 + v.shape[0], x0:x0 + v.shape[1]] = v
        return out

    # trim mask: pixels of the warped original that lie outside the female silhouette (connected to the
    # outside through female-background pixels); alpha only, never adds paint
    comp_a = ras1.comp[:, :, 3] > 0.5
    bgm = A < 0.25
    labb, _ = ndi.label(bgm)
    border = set(np.unique(np.concatenate([labb[0], labb[-1], labb[:, 0], labb[:, -1]]))) - {0}
    outside = np.isin(labb, list(border))
    trim = outside & comp_a & ~card_region
    trim = ndi.binary_dilation(trim, iterations=1) & outside & ~card_region
    eff_mask = np.zeros((ch, cw), bool)
    for i in effect:
        if i in ras1.layer_a:
            eff_mask |= ras1.full(ras1.layer_a, i) > 0.05
    trim &= ~eff_mask
    trim_f = np.clip(ndi.gaussian_filter(trim.astype(np.float32), 0.8) * 1.3, 0, 1)
    trim_f = np.where(trim, 1.0, trim_f * (A < 0.6))
    meta["trim_px"] = int(trim.sum())

    def bake(i, target_rgb, w_rgb, amul=None, alpha_from=None):
        m = by_idx2[i]
        T = texs_out[m["tex_no"]]
        tw_ = texel_world(i, T.shape, by_idx2)
        if tw_ is None:
            return
        ty, tx, wx, wy = tw_
        wv = bilinear(w_rgb.astype(np.float32), wx, wy)
        if alpha_from is not None:
            af = bilinear(alpha_from, wx, wy)
            T[ty, tx, 3] = np.clip(af, 0, 255)
            rgbv = bilinear(target_rgb, wx, wy)
            T[ty, tx, :3] = rgbv
            return
        sel = wv > 0.003
        if sel.any():
            rgbv = bilinear(target_rgb, wx[sel], wy[sel])
            ww = wv[sel][:, None]
            T[ty[sel], tx[sel], :3] = T[ty[sel], tx[sel], :3] * (1 - ww) + rgbv * ww
        if amul is not None:
            am = bilinear(amul, wx, wy)
            T[ty, tx, 3] = T[ty, tx, 3] * np.clip(am, 0, 1)

    # body + kept head parts
    body_ids = [i for i in warp_set if i not in hidden and i != F and i != N and i not in hidden_rest]
    part_alpha_mask = {}
    part_areas = {}
    part_cy = {}
    part_ymax = {}
    for i in body_ids:
        if i in ras1.layer_a:
            msk = ras1.full(ras1.layer_a, i) > 0.3
            part_alpha_mask[i] = msk
            part_areas[i] = int(msk.sum())
            ys_p = np.nonzero(msk)[0]
            part_cy[i] = float(ys_p.mean()) if len(ys_p) else float(ch)
            part_ymax[i] = float(ys_p.max()) if len(ys_p) else float(ch)
    ys_art_all = np.nonzero(art_fg)[0]
    body_ymax = float(ys_art_all.max()) if len(ys_art_all) else float(ch)
    max_body_area = max(part_areas.values(), default=1)
    all_body_count = np.zeros((ch, cw), np.int32)
    for i, msk in part_alpha_mask.items():
        all_body_count += msk.astype(np.int32)

    # Identify main torso reference mesh & compute `.mtn` relative motion per body part (`mtn_rel_mv`)
    torso_cands = [
        i for i in body_ids
        if i in part_areas and i not in head_group
        and disp_arm.get(i, 0.0) < 4.0
        and part_cy.get(i, ch) < y_start + 0.62 * max(1, ch - y_start)
    ]
    t_main = max(torso_cands, key=lambda idx_: part_areas[idx_]) if torso_cands else (max(part_areas, key=part_areas.get) if part_areas else None)
    mtn_rel_mv = {i: 0.0 for i in body_ids}
    if t_main is not None and t_main in d_rest and mtn_samples_pts:
        t0_c = d_rest[t_main].mean(axis=0)
        for smp in mtn_samples_pts:
            if t_main not in smp or len(smp[t_main][0]) != len(d_rest[t_main]):
                continue
            dt_c = smp[t_main][0].mean(axis=0) - t0_c
            for i in body_ids:
                if i == t_main or i not in d_rest or i not in smp or len(smp[i][0]) != len(d_rest[i]):
                    continue
                di = (smp[i][0] - d_rest[i]) - dt_c[None, :]
                mtn_rel_mv[i] = max(mtn_rel_mv[i], float(np.hypot(di[:, 0], di[:, 1]).mean()))

    _ARM_TOKS = ("ARM", "HAND", "FINGER", "THUMB", "WRIST", "ELBOW", "PALM", "FIST")
    _NON_ARM_TOKS = ("LEG", "PANT", "SHOE", "BOOT", "FOOT", "SKIRT", "TAIL", "WING", "CAPE", "CLOAK",
                     "JACKET_BACK", "COAT_BACK", "HAIR", "WEAPON", "SWORD", "GUN", "STAFF", "SHIELD")
    _LOWER_TOKS = ("LEG", "PANT", "SHOE", "BOOT", "FOOT", "ANKLE", "SOCK", "THIGH")

    def is_lower_leg_part(i):
        if vid.startswith(("sc", "sm")):
            return False
        nm_i = by_idx[i]["id"].upper()
        if any(t in nm_i for t in _LOWER_TOKS):
            return True
        if any(t in nm_i for t in _ARM_TOKS):
            return False
        b_span = max(1.0, body_ymax - y_start)
        return (part_ymax.get(i, 0.0) > y_start + 0.75 * b_span) and (part_cy.get(i, 0.0) > y_start + 0.54 * b_span)

    def is_artic_arm_part(i):
        if i == t_main or i in head_group or is_lower_leg_part(i):
            return False
        nm_i = by_idx[i]["id"].upper()
        if any(t in nm_i for t in _NON_ARM_TOKS):
            return False
        if any(t in nm_i for t in _ARM_TOKS):
            return True
        if part_areas.get(i, 0) > 0.45 * max_body_area:
            return False
        return (disp_arm.get(i, 0.0) > 2.5) or (mtn_rel_mv.get(i, 0.0) > 10.5)

    # Pre-built lateral outer-only mask for lower legs so ripped jeans / inner thighs (`c037_00`) are NEVER nibbled!
    leg_outer_allow = np.zeros((ch, cw), bool)
    for yy_l in range(max(0, y_start), ch):
        xs_f = np.nonzero(art_fg[yy_l])[0]
        if len(xs_f) >= 2:
            leg_outer_allow[yy_l, :max(0, int(xs_f[0]) - 8)] = True
            leg_outer_allow[yy_l, min(cw, int(xs_f[-1]) + 9):] = True

    trimmed_actual = 0
    def safe_part_trim(i, vis_all, force_arm_overhang=False):
        nonlocal trimmed_actual
        if not c.get("trim_enabled", True) or not trim.any() or i not in part_alpha_mask:
            return None
        la_i = ras1.full(ras1.layer_a, i) > 0.5
        area_i = int(la_i.sum())
        if area_i < (250 if force_arm_overhang else 1600):
            return None
        is_leg = is_lower_leg_part(i) and not force_arm_overhang
        allow_zone = leg_outer_allow if is_leg else np.ones((ch, cw), bool)
        max_frac = 0.88 if force_arm_overhang else (0.18 if is_leg else 0.48)
        if int((trim & la_i & allow_zone).sum()) > max_frac * area_i:
            return None
        # Protect ONLY genuine inter-part overlap seams (7px around shared overlap), never blocking outer empty-air arm overhangs!
        other_i = (all_body_count - part_alpha_mask[i].astype(np.int32)) > 0
        seam_overlap = part_alpha_mask[i] & other_i
        joint_prot = ndi.binary_dilation(seam_overlap, iterations=4 if force_arm_overhang else 7)
        if is_leg:
            joint_prot |= ndi.binary_dilation(other_i, iterations=14)
        cand = trim & allow_zone & ndi.binary_dilation(vis_all, iterations=3) & la_i & ~joint_prot
        n_cand = int(cand.sum())
        if n_cand < 4 or n_cand > max_frac * area_i:
            return None
        kept_i = la_i & ~cand
        if not force_arm_overhang:
            _, n_orig = ndi.label(la_i)
            lab_k, n_kept = ndi.label(kept_i)
            if n_kept > n_orig:
                sizes_k = np.bincount(lab_k.ravel())[1:]
                if int((sizes_k >= 20).sum()) > n_orig:
                    return None
        art_core_prot = ndi.binary_dilation(A >= 0.3, iterations=1)
        cand_full = ndi.binary_dilation(cand, iterations=3) & outside & allow_zone & ~art_core_prot & ~card_region & ~eff_mask & ~joint_prot
        trimmed_actual += int(cand_full.sum())
        tm_i = np.clip(ndi.gaussian_filter(cand_full.astype(np.float32), 0.8) * 1.3, 0, 1)
        tm_i = np.where(cand_full, 1.0, tm_i * (A < 0.3) * (~art_core_prot)) * (~joint_prot)
        return tm_i

    # Occlusion mask of the new female head card (parts behind F must never steal chin/lip pixels from art_rgb)
    card_occl = ndi.binary_dilation(card[:, :, 3] > 128, iterations=1) & ~occ

    # Pre-classify articulated foreground arms:
    # - Pose-mismatched arms/fingers (`cover_art < 0.48`, e.g. `c024_00` D_BODY.05..09, `c007_01` B_FINGER*):
    #   female art relocated that hand/arm onto the torso silhouette -> clear unshared UV alpha so `.orig` male limb never ghosts out!
    # - Active aligned foreground arms (`cover_art >= 0.48`, e.g. `c012_00` D_PSD.13..15):
    #   keep active & de-halo 9px around them when baking underlying torso layers so lifting the arm reveals clean sweater/chest!
    cleared_mismatch_arms = set()
    active_fg_arms = set()
    for i in body_ids:
        if i not in ras1.cover or not is_artic_arm_part(i):
            continue
        va_i = vis_full(i)
        nv_i = int(va_i.sum())
        cov_i = float((va_i & art_fg).sum()) / max(1, nv_i)
        if nv_i >= 12 and cov_i < 0.54:
            cleared_mismatch_arms.add(i)
        elif nv_i >= 12:
            active_fg_arms.add(i)

    # Sibling finger coherence: if >=1 FINGER on side L/R is pose-mismatched (female hand drawn inside arm/body),
    # clear all sibling FINGER sub-meshes on that same hand so half-fingers never poke out!
    for side_suf in ("_L", "_R", "L", "R"):
        side_fingers = [
            i for i in body_ids
            if ("FINGER" in by_idx[i]["id"].upper() or "THUMB" in by_idx[i]["id"].upper())
            and by_idx[i]["id"].upper().endswith(side_suf)
        ]
        if len(side_fingers) >= 2 and any(i in cleared_mismatch_arms for i in side_fingers):
            for i_sf in side_fingers:
                cleared_mismatch_arms.add(i_sf)
                active_fg_arms.discard(i_sf)

    # Unshared UV map excluding hidden + cleared_mismatch_arms so clearing a phantom arm never punches shared UVs
    keep_body_uv = [np.zeros(t.shape[:2], bool) for t in texs_out]
    if cleared_mismatch_arms:
        for m in rig2["meshes"]:
            if m["idx"] in hidden or m["idx"] in cleared_mismatch_arms:
                continue
            tw_k = texel_world(m["idx"], texs_out[m["tex_no"]].shape, by_idx2)
            if tw_k is not None:
                keep_body_uv[m["tex_no"]][tw_k[0], tw_k[1]] = True
        for i_clr in cleared_mismatch_arms:
            m_clr = by_idx2[i_clr]
            tw_c = texel_world(i_clr, texs_out[m_clr["tex_no"]].shape, by_idx2)
            if tw_c is not None:
                ty_c, tx_c, _, _ = tw_c
                sel_c = ~keep_body_uv[m_clr["tex_no"]][ty_c, tx_c]
                texs_out[m_clr["tex_no"]][ty_c[sel_c], tx_c[sel_c], 3] = 0
    meta["cleared_pose_mismatch_arms"] = sorted(by_idx[i]["id"] for i in cleared_mismatch_arms)

    mismatched = []
    for i in body_ids:
        if i not in ras1.cover or i in cleared_mismatch_arms:
            continue
        vis_all = vis_full(i)
        nvis = int(vis_all.sum())
        cover_art = float((vis_all & art_fg).sum()) / max(1, nvis)
        if nvis >= 20 and cover_art < 0.45:
            mismatched.append(by_idx[i]["id"])
            continue
        vis = vis_all & art_fg & (A > 0.8)
        if by_idx2[i]["draw_order"] <= mF["draw_order"]:
            vis = vis & ~card_occl
        # De-halo active lifting foreground arms off underlying torso layers (`c012_00` clean red sweater under lifting arm!)
        if i not in active_fg_arms and not is_artic_arm_part(i):
            fg_arm_halo = np.zeros((ch, cw), bool)
            for j_arm in active_fg_arms:
                if by_idx2[j_arm]["draw_order"] > by_idx2[i]["draw_order"] and j_arm in part_alpha_mask:
                    fg_arm_halo |= ndi.binary_dilation(part_alpha_mask[j_arm], iterations=15)
            if fg_arm_halo.any() and int((vis & ~fg_arm_halo).sum()) >= 35:
                vis = vis & ~fg_arm_halo

        cov = ras1.full(ras1.cover, i, dtype=None).astype(bool)
        # Force clean overhang trimming on partially-aligned upper arms whose connected hand was pose-relocated (`c024_00` D_BODY.03!)
        force_arm_oh = (i in active_fg_arms) and bool(cleared_mismatch_arms) and (cover_art < 0.85)
        tm = safe_part_trim(i, vis_all, force_arm_overhang=force_arm_oh)
        if vis.sum() < 20:
            if tm is not None:
                bake(i, art_rgb, np.zeros((ch, cw), np.float32), amul=1.0 - tm)
            continue
        la = ras1.full(ras1.layer_a, i) > 0.05
        region = cov & la
        hid = region & ~vis
        tgt = art_rgb.copy()
        if hid.any():
            tgt = fill_crop(tgt, vis, hid)
            orgb = ras1.full(ras1.layer_rgb, i)
            untrimmed_ext = hid & vis_all & ~art_fg & (~card_occl if by_idx2[i]["draw_order"] <= mF["draw_order"] else True)
            occ_hid = hid & ~untrimmed_ext
            if occ_hid.any():
                tgt[occ_hid] = 0.95 * tgt[occ_hid] + 0.05 * orgb[occ_hid]
            if untrimmed_ext.any():
                tgt[untrimmed_ext] = 0.85 * tgt[untrimmed_ext] + 0.15 * orgb[untrimmed_ext]
        wv = ndi.binary_dilation(vis, iterations=2).astype(np.float32)
        wv = np.maximum(ndi.gaussian_filter(wv, 1.0), vis.astype(np.float32))
        wv = np.where(hid & ~vis, np.maximum(wv, 0.97), wv)
        bake(i, tgt, wv, amul=(1.0 - tm) if tm is not None else None)
    meta["trim_applied_px"] = int(trimmed_actual)

    # neck paint
    if N is not None:
        ras_n = Raster(rig2, texs_1x, only={N})
        cov = ras_n.full(ras_n.cover, N, dtype=None).astype(bool)
        mN = by_idx2[N]
        n_occl = card_occl if mN["draw_order"] <= mF["draw_order"] else False
        if sk_F >= 0.15:
            vis = vis_full(N) & art_fg & skin_mask(art_rgb, A) & ~n_occl
            face_sk = skin_mask(art_rgb, A) & card_region & (yy > 0.6 * fy1 + 0.4 * fy0)
        else:
            vis = vis_full(N) & art_fg & ~n_occl
            face_sk = (A > 0.8) & card_region & (yy > 0.65 * fy1 + 0.35 * fy0) & (yy < fy1 - 2)
        tgt = art_rgb.copy()
        if vis.sum() < 30:
            if face_sk.sum() > 20:
                med = np.median(art_rgb[face_sk], axis=0)
            else:
                any_c = (A > 0.8) & card_region
                med = np.median(art_rgb[any_c], axis=0) if any_c.sum() > 20 else np.array([236, 200, 180.0])
            tgt[cov] = med * 0.94
            vis = np.zeros_like(vis)
        else:
            tgt = fill_crop(tgt, vis, cov & ~vis)
        # soft shadow under the chin
        sh = np.clip(1.0 - (yy - (chin_line[None, :] - 10)) / 30.0, 0, 1) * 0.12
        tgt = tgt * (1 - sh[:, :, None])
        bake(N, tgt, cov.astype(np.float32))
        # Keep visible neck crisp outside occlusion (no nape/collar bloat); build compact jaw-reserve behind head card
        la_n = ras_n.full(ras_n.layer_a, N)
        orig_la_n = ras0.full(ras0.layer_a, N) if N in ras0.layer_a else la_n
        la_n_vis = np.where(ndi.binary_dilation(orig_la_n > 0.15, iterations=1), la_n, 0.0)
        wide = np.maximum(la_n_vis, ndi.grey_dilation(la_n_vis, size=(3, 3)))
        if meta.get("neck_extended_px", 0) > 0:
            orig_top_y = float(np.nonzero((orig_la_n > 0.15).any(axis=1))[0].min()) if (orig_la_n > 0.15).any() else float(ch)
            ext_band = (yy <= orig_top_y + 4.0) & (la_n > 0.15)
            wide = np.where(ext_band, np.maximum(wide, la_n), wide)
        if mN["draw_order"] < mF["draw_order"]:
            rest_occ = card[:, :, 3] > 210
            jaw_y_min = fy0 + 0.60 * (fy1 - fy0)
            jaw_band = (yy >= jaw_y_min) & (yy <= max(jaw_y_bot, fy1) + 16.0)
            near_neck = ndi.binary_dilation(orig_la_n > 0.15, iterations=48)
            behind_jaw = rest_occ & jaw_band & near_neck
            wide = np.where(behind_jaw, 1.0, wide)
        Tn = texs_out[mN["tex_no"]]
        twn = texel_world(N, Tn.shape, by_idx2)
        if twn is not None:
            ty, tx, wx, wy = twn
            other_n_uv = np.zeros(Tn.shape[:2], bool)
            for m in rig2["meshes"]:
                if m["idx"] == N or m["idx"] in hidden or m["tex_no"] != mN["tex_no"]:
                    continue
                two_ = texel_world(m["idx"], Tn.shape, by_idx2)
                if two_ is not None:
                    other_n_uv[two_[0], two_[1]] = True
            nv = np.clip(bilinear(wide * 255.0, wx, wy), 0, 255)
            # Only overwrite (allowing clear of stretched empty edge) above the collar junction; keep max at collar seam
            can_replace = (~other_n_uv[ty, tx]) & (wy < (neck_y_cut - 4.0 if neck_y_cut is not None else ch))
            if can_replace.any():
                Tn[ty[can_replace], tx[can_replace], 3] = nv[can_replace]
            if (~can_replace).any():
                Tn[ty[~can_replace], tx[~can_replace], 3] = np.maximum(Tn[ty[~can_replace], tx[~can_replace], 3], nv[~can_replace])

    # face base = head card (alpha from the card)
    bake(F, card[:, :, :3], np.ones((ch, cw), np.float32), alpha_from=card[:, :, 3])

    # edge bleed for all textures
    import batch_nativerig_v3_families as bn
    out_pngs = []
    for T in texs_out:
        u8 = np.clip(T, 0, 255).astype(np.uint8)
        u8 = bn._clean_bleed_rgba_all_low_alpha(u8, radius=6)
        out_pngs.append(Image.fromarray(u8, "RGBA"))

    # ---------------- pack ----------------
    new_ents = []
    k = 0
    for e in ents:
        d = e["data"]
        if d[:3] == b"moc":
            new_ents.append({"hash_bytes": e["hash_bytes"], "data": bytes(moc_ba)})
        elif d[:4] == b"\x89PNG":
            buf = io.BytesIO()
            out_pngs[k].save(buf, "PNG", compress_level=6)
            new_ents.append({"hash_bytes": e["hash_bytes"], "data": buf.getvalue()})
            k += 1
        else:
            new_ents.append({"hash_bytes": e["hash_bytes"], "data": d})
    pck = pack_pck_uncompressed(head8, new_ents)
    out_p = os.path.join(out_dir, f"{vid}.pck")
    open(out_p, "wb").write(pck)

    # ---------------- meta / debug ----------------
    Image.fromarray(np.clip(art, 0, 255).astype(np.uint8), "RGBA").save(os.path.join(out_dir, "aligned_art.png"))
    Image.fromarray((np.clip(card[:, :, 3], 0, 255)).astype(np.uint8), "L").save(os.path.join(out_dir, "head_card_mask.png"))
    Image.fromarray(np.clip(card, 0, 255).astype(np.uint8), "RGBA").save(os.path.join(out_dir, "head_card.png"))
    meta.update({
        "out_pck": out_p,
        "face_id": mF["id"],
        "face_tris": trisF,
        "neck_ids": [by_idx[N]["id"]] if N is not None else [],
        "hidden_ids": sorted(by_idx[i]["id"] for i in hidden),
        "kept_head_ids": sorted(by_idx[i]["id"] for i in kept_head),
        "effect_ids": sorted(by_idx[i]["id"] for i in effect),
        "art_mismatch_kept_ids": mismatched,
        "chin_pts": chin_pts,
        "collar_pts": collar_pts,
        "collar_owner_id": by_idx[collar_owner]["id"] if collar_owner is not None else None,
        "collar_tris": list(by_idx[collar_owner]["tris"]) if collar_owner is not None else None,
        "aligned_art": os.path.join(out_dir, "aligned_art.png"),
        "head_card_mask": os.path.join(out_dir, "head_card_mask.png"),
        "art_sources": art_src,
        "moc_len_equal": len(moc_ba) == len(moc),
        "build_sec": round(time.time() - t0, 1),
        "pck_bytes": len(pck),
    })
    json.dump(meta, open(os.path.join(out_dir, "build_meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    log(f"[{vid}] built {out_p} ({len(pck)} B) in {meta['build_sec']}s hidden={len(hidden)} kept_head={len(kept_head)} trim={meta['trim_px']} orphan={meta['orphan_px']}")
    return meta


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("vid")
    ap.add_argument("--config")
    ap.add_argument("--out")
    a = ap.parse_args()
    cfg = json.load(open(a.config, encoding="utf-8-sig")) if a.config and os.path.exists(a.config) else {}
    out = a.out or os.path.join(ROOT, "staging", a.vid)
    build(a.vid, cfg, out)
