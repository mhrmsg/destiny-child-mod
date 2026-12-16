"""
NativeRig v3 — 100% Native Cubism 2.1 Rig, Weapon/Background/VFX & Motion Preserving Pipeline
=============================================================================================
Preserves 0-byte-modified `character.dat` (.moc), `*.mtn`, and `physics.json` from `.pck.orig`,
plus 100% of original background environments, weapons, capes, headphones, and particle VFX,
while inverse-baking pose-locked, outfit-faithful Shift-Up female art directly into the character's
native Texture Atlas (`texture_00.png`) UV islands — and synchronously updating Portrait Icons,
Battle Portraits, Spa Live2D + Spa Icon, and Puppet!
"""
import base64
import io
import json
import math
import os
import re
import shutil
import struct
import sys
import urllib.request
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

PCK_TOOLS = r"d:\code\workspace\gemini\pck_tools"
VIEWER_DIR = r"d:\code\workspace\gemini\dc_model_viewer"
WORKSHOP_AL2D = os.path.dirname(os.path.abspath(__file__))
for _p in (PCK_TOOLS, VIEWER_DIR, WORKSHOP_AL2D):
    if _p not in sys.path and os.path.exists(_p):
        sys.path.insert(0, _p)

from moc_renderer import pack_pck_uncompressed, read_pck_entries
from al2d_dc21_pipeline import bleed_rgb_into_alpha, cutout_clean_rgba


JS_EXTRACT_CUBISM21 = """
async (vid) => {
  const fetchBuf = async (u) => (await fetch(u)).arrayBuffer();
  const mj = await (await fetch(`/api/l2d/orig/${vid}/model.json?mtn=0`)).json();
  const mocBuf = await fetchBuf(`/api/l2d/orig/${vid}/${mj.model}`);

  Live2D.init();
  const model = Live2DModelWebGL.loadModel(mocBuf);

  let mtnKeys = Object.keys(mj.motions || {});
  let idleKey = mtnKeys.find(k => k.toLowerCase().includes('idle')) || mtnKeys[0];
  if (idleKey && mj.motions[idleKey] && mj.motions[idleKey][0]) {
    const mtnBuf = await fetchBuf(`/api/l2d/orig/${vid}/${mj.motions[idleKey][0].file}?mtn=0`);
    const motion = Live2DMotion.loadMotion(mtnBuf);
    const mgr = new MotionQueueManager();
    mgr.startMotion(motion, false);
    mgr.updateParam(model);
  }
  const ctx = model.getModelContext();
  const params = [];
  for (let pi = 0; pi < ctx._$pb.length; pi++) {
    const pentry = ctx._$pb[pi];
    if (!pentry) continue;
    const pid = pentry.id ? (pentry.id.id || String(pentry.id)) : String(pi);
    // Force neutral open eyes & neutral mouth at rest frame so eyes aren't caught mid-blink!
    const pu = pid.toUpperCase();
    if (pu.includes('EYE') && pu.includes('OPEN')) ctx.setParamFloat(pi, 1.0);
    if (pu === 'EYE_CLOSE_L' || pu === 'EYE_CLOSE_R') ctx.setParamFloat(pi, 1.0);
    if (pu === 'PARAM_EYE_CONTROL') ctx.setParamFloat(pi, 0.0);
    // Notice c007_00 uses EYE_L_C / EYE_R_C or default 0; check if idle closed eyes on c007_00:
    params.push({ idx: pi, id: pid, val: ctx.getParamFloat(pi), min: ctx.getParamMin(pi), max: ctx.getParamMax(pi) });
  }
  model.update();

  const cw = model.getCanvasWidth();
  const ch = model.getCanvasHeight();
  const meshes = [];
  for (let i = 0; i < ctx._$aS.length; i++) {
    const dd = ctx._$aS[i];
    const ddc = ctx._$8b[i];
    if (!dd || !ddc || typeof dd.getTextureNo !== 'function') continue;
    const mid = dd._$gP ? (dd._$gP.id || String(dd._$gP)) : `M_${i}`;
    const tno = dd.getTextureNo();
    const nv = dd.getNumPoints();
    const wpts = Array.from(ddc.getTransformedPoints() || []);
    let uvs = [];
    let tris = [];
    for (const k of Object.keys(dd)) {
      const v = dd[k];
      if (!v || !(ArrayBuffer.isView(v) || Array.isArray(v))) continue;
      if (v.length === nv * 2 && v.constructor.name.includes('Float')) {
        let allUnit = true;
        for (let u = 0; u < v.length; u++) {
          if (v[u] < -0.25 || v[u] > 1.25) { allUnit = false; break; }
        }
        if (allUnit) uvs = Array.from(v);
      } else if (v.length >= 3 && v.length % 3 === 0 && (v.constructor.name.includes('Int') || v.constructor.name.includes('Uint'))) {
        let validIdx = true;
        for (let t = 0; t < v.length; t++) {
          if (v[t] < 0 || v[t] >= nv) { validIdx = false; break; }
        }
        if (validIdx) tris = Array.from(v);
      }
    }
    const op = (ddc._$7s ?? 1.0) * (ddc.baseOpacity ?? 1.0);
    const dorder = ddc._$Us ?? 500;
    meshes.push({ idx: i, id: mid, tex_no: tno, nv, uvs, tris, world_pts: wpts, opacity: op, draw_order: dorder });
  }
  return { vid, cw, ch, params, meshes };
}
"""


def extract_cubism21_rig(vid, cache_dir=None, viewer_url="http://127.0.0.1:18765", use_idle_mtn=True):
    if cache_dir is None:
        cache_dir = os.path.join(VIEWER_DIR, ".cache")
    os.makedirs(cache_dir, exist_ok=True)
    tag = "idle0" if use_idle_mtn else "default"
    cp = os.path.join(cache_dir, f"cubism21_rig_{vid}_{tag}.json")
    if os.path.exists(cp):
        return json.load(open(cp, "r", encoding="utf-8"))

    from playwright.sync_api import sync_playwright
    js_code = JS_EXTRACT_CUBISM21 if use_idle_mtn else JS_EXTRACT_CUBISM21.replace(
        "if (idleKey && mj.motions[idleKey] && mj.motions[idleKey][0]) {",
        "if (false) {"
    )
    chrome_path = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    if not os.path.exists(chrome_path):
        chrome_path = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=chrome_path,
            headless=True,
            args=["--use-gl=angle", "--enable-webgl", "--ignore-gpu-blocklist"],
        )
        page = browser.new_page()
        page.goto(f"{viewer_url}/player.html?ver=orig&vid={vid}&mtn=0", wait_until="networkidle")
        data = page.evaluate(js_code, vid)
        browser.close()

    json.dump(data, open(cp, "w", encoding="utf-8"))
    return data


def _bilinear_sample_rgba(img_f32, x, y):
    """Vectorized bilinear sampler on HxWx4 float32 RGBA image."""
    H, W, _ = img_f32.shape
    x = np.clip(x, 0.0, W - 1.001)
    y = np.clip(y, 0.0, H - 1.001)
    x0 = np.floor(x).astype(np.int32)
    y0 = np.floor(y).astype(np.int32)
    x1 = np.minimum(x0 + 1, W - 1)
    y1 = np.minimum(y0 + 1, H - 1)
    wx = (x - x0)[:, None]
    wy = (y - y0)[:, None]

    c00 = img_f32[y0, x0]
    c10 = img_f32[y0, x1]
    c01 = img_f32[y1, x0]
    c11 = img_f32[y1, x1]
    return (1 - wx) * (1 - wy) * c00 + wx * (1 - wy) * c10 + (1 - wx) * wy * c01 + wx * wy * c11


def render_world_layers(rig, textures_pil, include_ids=None, exclude_ids=None):
    """
    Exact forward rasterization of Cubism 2.1 world-space meshes onto (cw, ch) RGBA canvas.
    Handles WebGL V-flip (`v_img = 1.0 - v_gl`) automatically.
    """
    cw, ch = int(rig["cw"]), int(rig["ch"])
    canvas = np.zeros((ch, cw, 4), dtype=np.float32)
    tex_arrs = [np.array(t.convert("RGBA"), dtype=np.float32) for t in textures_pil]

    ordered = sorted(rig["meshes"], key=lambda m: (m["draw_order"], m["idx"]))
    for m in ordered:
        mid = m["id"]
        if include_ids is not None and mid not in include_ids:
            continue
        if exclude_ids is not None and mid in exclude_ids:
            continue
        op = float(m.get("opacity", 1.0))
        if op <= 0.01 or len(m["tris"]) < 3 or len(m["uvs"]) != m["nv"] * 2:
            continue
        tno = m["tex_no"]
        if tno < 0 or tno >= len(tex_arrs):
            continue
        tex = tex_arrs[tno]
        TH, TW, _ = tex.shape

        wpts = np.array(m["world_pts"], dtype=np.float32).reshape(-1, 2)
        uvs = np.array(m["uvs"], dtype=np.float32).reshape(-1, 2)
        uvs[:, 1] = 1.0 - uvs[:, 1]  # WebGL flipY -> top-down PNG UV
        tris = m["tris"]

        for t in range(0, len(tris), 3):
            i0, i1, i2 = tris[t], tris[t + 1], tris[t + 2]
            x0, y0 = wpts[i0]
            x1, y1 = wpts[i1]
            x2, y2 = wpts[i2]
            min_x = max(0, int(math.floor(min(x0, x1, x2))))
            max_x = min(cw - 1, int(math.ceil(max(x0, x1, x2))))
            min_y = max(0, int(math.floor(min(y0, y1, y2))))
            max_y = min(ch - 1, int(math.ceil(max(y0, y1, y2))))
            if min_x > max_x or min_y > max_y:
                continue
            denom = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
            if abs(denom) < 1e-4:
                continue
            xs = np.arange(min_x, max_x + 1, dtype=np.float32) + 0.5
            ys = np.arange(min_y, max_y + 1, dtype=np.float32) + 0.5
            gx, gy = np.meshgrid(xs, ys)
            w0 = ((y1 - y2) * (gx - x2) + (x2 - x1) * (gy - y2)) / denom
            w1 = ((y2 - y0) * (gx - x2) + (x0 - x2) * (gy - y2)) / denom
            w2 = 1.0 - w0 - w1
            inside = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
            if not np.any(inside):
                continue
            my, mx = np.where(inside)
            bw0, bw1, bw2 = w0[my, mx], w1[my, mx], w2[my, mx]
            u_px = (bw0 * uvs[i0, 0] + bw1 * uvs[i1, 0] + bw2 * uvs[i2, 0]) * (TW - 1)
            v_px = (bw0 * uvs[i0, 1] + bw1 * uvs[i1, 1] + bw2 * uvs[i2, 1]) * (TH - 1)
            src = _bilinear_sample_rgba(tex, u_px, v_px)
            sa = (src[:, 3:4] / 255.0) * op
            valid = sa[:, 0] > 0.003
            if not np.any(valid):
                continue
            vy = my[valid] + min_y
            vx = mx[valid] + min_x
            src_v = src[valid]
            sa_v = sa[valid]
            dst = canvas[vy, vx]
            da = dst[:, 3:4] / 255.0
            out_a = sa_v + da * (1.0 - sa_v)
            safe_a = np.maximum(out_a, 1e-6)
            out_rgb = (src_v[:, :3] * sa_v + dst[:, :3] * da * (1.0 - sa_v)) / safe_a
            canvas[vy, vx, :3] = out_rgb
            canvas[vy, vx, 3:4] = out_a * 255.0

    return Image.fromarray(np.clip(canvas, 0, 255).astype(np.uint8), mode="RGBA")


def inverse_bake_world_to_atlas(
    rig,
    base_atlas_pil,
    edited_world_pil,
    target_mesh_ids,
    tex_no=0,
    alpha_mode="keep_orig",
    protect_uv_rects=(),
    bleed_px=4,
):
    """
    Inverse-projects pixels from `edited_world_pil` (cw x ch world canvas) directly back into
    `base_atlas_pil` (TW x TH texture_00.png) ONLY on `target_mesh_ids` triangles!

    alpha_mode:
      - "keep_orig": keeps 100% of original UV island alpha silhouette (ideal for torsos/limbs/faces
        whose seam boundaries connect with clothes/neck/ears!).
      - "from_edit": adopts edited_world_pil's alpha inside the mesh UV polygon (ideal for hair/bangs
        where silhouette details inside the UV cage change!).
      - "union": max(orig_alpha, edit_alpha) inside mesh UV cage.
    """
    orig_np = np.array(base_atlas_pil.convert("RGBA"), dtype=np.float32)
    TH, TW, _ = orig_np.shape
    world_np = np.array(edited_world_pil.convert("RGBA"), dtype=np.float32)

    baked_rgb = orig_np[:, :, :3].copy()
    baked_a = orig_np[:, :, 3].copy()
    touched_mask = np.zeros((TH, TW), dtype=bool)

    for m in rig["meshes"]:
        if m["id"] not in target_mesh_ids or m["tex_no"] != tex_no:
            continue
        if len(m["tris"]) < 3 or len(m["uvs"]) != m["nv"] * 2:
            continue

        wpts = np.array(m["world_pts"], dtype=np.float32).reshape(-1, 2)
        uvs = np.array(m["uvs"], dtype=np.float32).reshape(-1, 2)
        uvs[:, 1] = 1.0 - uvs[:, 1]
        uv_px = np.column_stack([uvs[:, 0] * (TW - 1), uvs[:, 1] * (TH - 1)])
        tris = m["tris"]

        for t in range(0, len(tris), 3):
            i0, i1, i2 = tris[t], tris[t + 1], tris[t + 2]
            u0, v0 = uv_px[i0]
            u1, v1 = uv_px[i1]
            u2, v2 = uv_px[i2]

            min_u = max(0, int(math.floor(min(u0, u1, u2))))
            max_u = min(TW - 1, int(math.ceil(max(u0, u1, u2))))
            min_v = max(0, int(math.floor(min(v0, v1, v2))))
            max_v = min(TH - 1, int(math.ceil(max(v0, v1, v2))))
            if min_u > max_u or min_v > max_v:
                continue

            denom = (v1 - v2) * (u0 - u2) + (u2 - u1) * (v0 - v2)
            if abs(denom) < 1e-4:
                continue

            us = np.arange(min_u, max_u + 1, dtype=np.float32)
            vs = np.arange(min_v, max_v + 1, dtype=np.float32)
            gu, gv = np.meshgrid(us, vs)
            w0 = ((v1 - v2) * (gu - u2) + (u2 - u1) * (gv - v2)) / denom
            w1 = ((v2 - v0) * (gu - u2) + (u0 - u2) * (gv - v2)) / denom
            w2 = 1.0 - w0 - w1
            inside = (w0 >= -2e-3) & (w1 >= -2e-3) & (w2 >= -2e-3)
            if not np.any(inside):
                continue

            mv, mu = np.where(inside)
            bw0, bw1, bw2 = w0[mv, mu], w1[mv, mu], w2[mv, mu]
            wx = bw0 * wpts[i0, 0] + bw1 * wpts[i1, 0] + bw2 * wpts[i2, 0]
            wy = bw0 * wpts[i0, 1] + bw1 * wpts[i1, 1] + bw2 * wpts[i2, 1]

            sampled = _bilinear_sample_rgba(world_np, wx, wy)
            av = mv + min_v
            au = mu + min_u

            if alpha_mode == "keep_orig":
                # Only update RGB where sampled alpha > 24 so transparent background doesn't overwrite skin/cloth seams
                good = sampled[:, 3] > 24.0
                if np.any(good):
                    gv_i, gu_i = av[good], au[good]
                    s_good = sampled[good]
                    # Blend smoothly when sampled alpha is partial
                    w_s = np.clip((s_good[:, 3:4] - 24.0) / 180.0, 0.0, 1.0)
                    baked_rgb[gv_i, gu_i] = orig_np[gv_i, gu_i, :3] * (1.0 - w_s) + s_good[:, :3] * w_s
                    touched_mask[gv_i, gu_i] = True
            elif alpha_mode == "from_edit":
                baked_rgb[av, au] = sampled[:, :3]
                baked_a[av, au] = sampled[:, 3]
                touched_mask[av, au] = True
            elif alpha_mode == "union":
                good = sampled[:, 3] > 16.0
                if np.any(good):
                    gv_i, gu_i = av[good], au[good]
                    baked_rgb[gv_i, gu_i] = sampled[good, :3]
                    baked_a[gv_i, gu_i] = np.maximum(baked_a[gv_i, gu_i], sampled[good, 3])
                    touched_mask[gv_i, gu_i] = True

    # Restore any explicitly protected UV sub-rectangles (e.g. fur belt tuft inside B_BODY_UPPER box)
    for rx0, ry0, rx1, ry1 in protect_uv_rects:
        baked_rgb[ry0:ry1, rx0:rx1] = orig_np[ry0:ry1, rx0:rx1, :3]
        baked_a[ry0:ry1, rx0:rx1] = orig_np[ry0:ry1, rx0:rx1, 3]
        touched_mask[ry0:ry1, rx0:rx1] = False

    out_rgba = np.dstack([baked_rgb, baked_a]).astype(np.uint8)
    # Local RGB edge bleed ONLY inside a 5px band around touched islands so WebGL UV borders have zero dark fringes
    if bleed_px > 0 and np.any(touched_mask):
         bled = bleed_rgb_into_alpha(out_rgba, radius=bleed_px)
         dil_im = Image.fromarray((touched_mask.astype(np.uint8) * 255), mode="L").filter(
             ImageFilter.MaxFilter(bleed_px * 2 + 1)
         )
         dil = (np.array(dil_im) > 0) & (out_rgba[:, :, 3] == 0)
         out_rgba[dil, :3] = bled[dil, :3]

    return Image.fromarray(out_rgba, mode="RGBA")


def expand_mesh_cages_in_moc(moc_bytes, rig, expansions):
    """
    Zero-byte-delta `.moc` vertex & UV cage expander!
    Allows newly added feminine side-bangs / cheek contours / cloth hems that extend slightly
    outside the original shaved male mesh boundary to render 100% unclipped while preserving
    100% of original `.moc` deformers, keyframe motions (`n_kf`), and `physics.json`!

    `expansions`: dict mapping `mesh_id` -> `(delta_world_fn, uv_safe_rect_px)`
      - `delta_world_fn(wpts_Nx2)` returns `d_world_Nx2` in `(cw, ch)` world pixel space.
      - `uv_safe_rect_px = (u0_px, v0_px, u1_px, v1_px)` in top-down 1024x1024 PNG coordinates:
        re-packs the mesh's UVs proportionally to its new expanded world shape inside `uv_safe_rect_px`
        so expanded vertices NEVER clip at `u < 0` or bleed into neighboring UV islands!
    Returns `(new_moc_bytes, updated_rig_dict)`.
    """
    from moc_renderer import _read_varint
    moc_ba = bytearray(moc_bytes)
    rig_out = json.loads(json.dumps(rig))
    mesh_by_id = {m["id"]: m for m in rig_out["meshes"] if m["id"] in expansions}
    if not mesh_by_id:
        return bytes(moc_ba), rig_out

    pat = re.compile(rb"\x00\x00([\x00-\x07][\x00-\xff])\x00\x00([\x00-\x07][\x00-\xff])\x19")
    for m_re in pat.finditer(moc_bytes):
        nv = struct.unpack(">H", m_re.group(1))[0]
        nt = struct.unpack(">H", m_re.group(2))[0]
        if nv < 3 or nt < 1 or nv > 2500 or nt > 5000:
            continue
        nv_off = m_re.start()
        tex_no = struct.unpack_from(">i", moc_bytes, nv_off - 4)[0]
        p = m_re.end()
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
            kfs = []
            ok = True
            for _ in range(n_kf):
                if moc_bytes[p] not in (0x15, 0x1A, 0x1B):
                    ok = False; break
                p += 1
                flen, p = _read_varint(moc_bytes, p)
                if flen != nv * 2:
                    ok = False; break
                kf_offs.append(p)
                kfs.append(np.array(struct.unpack_from(f">{nv*2}f", moc_bytes, p), dtype=np.float64).reshape(nv, 2))
                p += nv * 2 * 4
            if not ok or moc_bytes[p] not in (0x15, 0x1A, 0x1B):
                continue
            p += 1
            ulen, p = _read_varint(moc_bytes, p)
            if ulen != nv * 2:
                continue
            uv_off = p
            uvs_moc = np.array(struct.unpack_from(f">{nv*2}f", moc_bytes, p), dtype=np.float64).reshape(nv, 2)
        except Exception:
            continue

        # Match against target meshes in `mesh_by_id` via exact (nv, nt) & UV similarity (`v_moc == 1.0 - v_gl`)!
        matched_m = None
        for cand_m in mesh_by_id.values():
            if cand_m["nv"] == nv and len(cand_m["tris"]) == nt * 3 and cand_m["tex_no"] == tex_no:
                c_uv = np.array(cand_m["uvs"], dtype=np.float64).reshape(nv, 2)
                c_uv[:, 1] = 1.0 - c_uv[:, 1]
                if np.max(np.abs(c_uv - uvs_moc)) < 2e-3:
                    matched_m = cand_m
                    break
        if matched_m is None:
            continue

        mid = matched_m["id"]
        delta_fn, uv_rect = expansions[mid]
        wpts = np.array(matched_m["world_pts"], dtype=np.float64).reshape(nv, 2)
        d_world = np.asarray(delta_fn(wpts), dtype=np.float64).reshape(nv, 2)
        new_wpts = wpts + d_world

        # Fit linear 2x2 Jacobian + translation: world_xy -> local_xy on center rest keyframe!
        pts_mid = kfs[len(kfs) // 2]
        A = np.column_stack([wpts, np.ones(nv, dtype=np.float64)])
        M_w2l, _, _, _ = np.linalg.lstsq(A, pts_mid, rcond=None)  # 3x2: [J_2x2; t_1x2]
        d_local = d_world @ M_w2l[:2, :]

        for ki, koff in enumerate(kf_offs):
            updated_kf = (kfs[ki] + d_local).astype(np.float32).ravel().tolist()
            struct.pack_into(f">{nv*2}f", moc_ba, koff, *updated_kf)

        # Compute new UVs via the mesh's OWN original World -> UV affine transform (preserving its L-shape / angled layout!)
        # and only gently clamp/rescale inside `uv_rect` if expanded vertices cross `u < u0_p` or `v > v1_p`!
        uvs_orig_px = uvs_moc * 1024.0
        M_w2uv, _, _, _ = np.linalg.lstsq(A, uvs_orig_px, rcond=None)  # 3x2 affine World -> UV_px
        A_new = np.column_stack([new_wpts, np.ones(nv, dtype=np.float64)])
        proj_uv_px = A_new @ M_w2uv

        u0_p, v0_p, u1_p, v1_p = uv_rect
        # Only if proj_uv_px overflows [u0_p..u1_p] x [v0_p..v1_p], pull overflowing side inward while keeping anchor side fixed!
        pu_min, pu_max = proj_uv_px[:, 0].min(), proj_uv_px[:, 0].max()
        pv_min, pv_max = proj_uv_px[:, 1].min(), proj_uv_px[:, 1].max()
        if pu_min < u0_p and pu_max > u0_p + 4:
            anchor_u = min(pu_max, u1_p)
            proj_uv_px[:, 0] = anchor_u - (anchor_u - proj_uv_px[:, 0]) * ((anchor_u - u0_p) / max(1.0, anchor_u - pu_min))
        if pv_max > v1_p and pv_min < v1_p - 4:
            anchor_v = max(pv_min, v0_p)
            proj_uv_px[:, 1] = anchor_v + (proj_uv_px[:, 1] - anchor_v) * ((v1_p - anchor_v) / max(1.0, pv_max - anchor_v))
        new_u = np.clip(proj_uv_px[:, 0], u0_p, u1_p) / 1024.0
        new_v = np.clip(proj_uv_px[:, 1], v0_p, v1_p) / 1024.0
        new_uv_moc = np.column_stack([new_u, new_v]).astype(np.float32)
        struct.pack_into(f">{nv*2}f", moc_ba, uv_off, *new_uv_moc.ravel().tolist())

        # Update `rig_out` so Python inverse-baker uses the exact expanded world_pts & new WebGL-flipped UVs!
        new_uv_gl = np.column_stack([new_u, 1.0 - new_v]).astype(np.float32)
        matched_m["world_pts"] = new_wpts.astype(np.float32).ravel().tolist()
        matched_m["uvs"] = new_uv_gl.ravel().tolist()

    return bytes(moc_ba), rig_out


def clear_mesh_uv_triangles(tex_pil, rig_orig, mesh_ids, dilate_px=3):
    """Clears ONLY the exact UV triangle polygons of `mesh_ids` (never touching neighboring islands like shoes/mouth!)."""
    arr = np.array(tex_pil.convert("RGBA"))
    TH, TW, _ = arr.shape
    mask = Image.new("L", (TW, TH), 0)
    dr = ImageDraw.Draw(mask)
    for m in rig_orig["meshes"]:
        if m["id"] not in mesh_ids or len(m["tris"]) < 3 or len(m["uvs"]) != m["nv"] * 2:
            continue
        uvs = np.array(m["uvs"], dtype=np.float32).reshape(-1, 2)
        uvs[:, 1] = 1.0 - uvs[:, 1]
        pts = [(float(u * (TW - 1)), float(v * (TH - 1))) for u, v in uvs]
        tris = m["tris"]
        for t in range(0, len(tris), 3):
            dr.polygon([pts[tris[t]], pts[tris[t + 1]], pts[tris[t + 2]]], fill=255)
    if dilate_px > 0:
        mask = mask.filter(ImageFilter.MaxFilter(dilate_px * 2 + 1))
    arr[np.array(mask) > 0] = 0
    return Image.fromarray(arr, mode="RGBA")


def build_nativerig_pck_bytes(orig_pck_path, new_textures_pil, clear_mesh_uv_rects=(), custom_moc_bytes=None):
    """
    Packs a 100% NativeRig v3 `.pck`:
    - `character.dat` (.moc): `orig` or zero-byte-delta cage-expanded `custom_moc_bytes`!
    - `*.mtn`: 0 bytes modified!
    - `physics.json` & `model.json`: 0 bytes modified!
    - `texture_00.png`: replaced with UV-baked RGBA PNG!
    """
    head8, ents = read_pck_entries(orig_pck_path)
    png_idx = 0
    new_ents = []
    for e in ents:
        d = e["data"]
        hb = e["hash_bytes"]
        if d[:3] == b"moc" and custom_moc_bytes is not None:
            new_ents.append({"hash_bytes": hb, "data": custom_moc_bytes})
        elif d[:4] == b"\x89PNG" and png_idx < len(new_textures_pil):
            tim = new_textures_pil[png_idx].convert("RGBA")
            if png_idx == 0 and clear_mesh_uv_rects:
                arr = np.array(tim)
                for x0, y0, x1, y1 in clear_mesh_uv_rects:
                    arr[y0:y1, x0:x1, 3] = 0
                tim = Image.fromarray(arr, mode="RGBA")
            buf = io.BytesIO()
            tim.save(buf, "PNG", compress_level=3)
            new_ents.append({"hash_bytes": hb, "data": buf.getvalue()})
            png_idx += 1
        else:
            new_ents.append({"hash_bytes": hb, "data": d})
    return pack_pck_uncompressed(head8, new_ents)


def cutout_keep_canvas_rgba(im_in):
    """
    Studio-grade White-Background Matting & De-Halo Cutout that STRICTLY PRESERVES
    the exact input (W, H) canvas dimensions & pixel coordinates (NEVER crops to bbox!).
    """
    from collections import deque
    arr = np.array(im_in.convert("RGBA"), dtype=np.uint8)
    H, W, _ = arr.shape
    rgb_i = arr[:, :, :3].astype(np.int16)
    c_min = rgb_i.min(axis=2)
    c_max = rgb_i.max(axis=2)
    chroma = c_max - c_min
    near_w = (c_min >= 232) & (chroma <= 18)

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

    # Interior enclosed pure-white background holes (e.g. between arm & hair/body)
    pure_hole_cand = (c_min >= 244) & (chroma <= 8) & (~bg)
    visited = np.zeros((H, W), dtype=bool)
    lum_all = rgb_i.mean(axis=2)
    ys_c, xs_c = np.nonzero(pure_hole_cand)
    for sy_h, sx_h in zip(ys_c, xs_c):
        if visited[sy_h, sx_h]:
            continue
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
                        nx2 = min(W - 1, max(0, cx + dx * 2))
                        ny2 = min(H - 1, max(0, cy + dy * 2))
                        perim_lums.append(float(min(lum_all[ny, nx], lum_all[ny2, ny2 if False else nx2])))
        area = len(comp)
        if area >= 80 and perim_lums:
            if sum(1 for lv in perim_lums if lv < 135.0) / float(len(perim_lums)) >= 0.62:
                for px, py in comp:
                    bg[py, px] = True

    arr[bg, 3] = 0
    bg_im = Image.fromarray(bg.astype(np.uint8) * 255, mode="L")
    rim_outer = (np.array(bg_im.filter(ImageFilter.MaxFilter(7)), dtype=np.uint8) > 127) & (~bg)
    if np.any(rim_outer):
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
        new_a[rim_outer & (new_a < 0.14)] = 0.0
        safe_a = np.maximum(new_a[:, :, None], 0.22)
        decontam = np.clip((obs - (1.0 - new_a[:, :, None]) * 255.0) / safe_a, 0.0, 255.0)
        arr[rim_outer, :3] = decontam[rim_outer].astype(np.uint8)
        arr[:, :, 3] = np.clip(new_a * 255.0, 0.0, 255.0).astype(np.uint8)

    arr = bleed_rgb_into_alpha(arr, radius=4)
    return Image.fromarray(arr, mode="RGBA")


def fit_cutout_to_orig_bbox(gen_1024_rgba, orig_in_1024_rgba):
    """
    Preserves full 1024x1024 canvas space via `cutout_keep_canvas_rgba`, AND aligns
    `(gx0, gy0, gx1, gy1)` onto `(ix0, iy0, ix1, iy1)` in 1024x1024 canvas coordinates!
    """
    gen_c = cutout_keep_canvas_rgba(gen_1024_rgba)
    orig_c = cutout_keep_canvas_rgba(orig_in_1024_rgba)
    gb = gen_c.getbbox()
    ib = orig_c.getbbox()
    if not gb or not ib:
        return gen_c
    gx0, gy0, gx1, gy1 = gb
    ix0, iy0, ix1, iy1 = ib
    gw, gh = max(1, gx1 - gx0), max(1, gy1 - gy0)
    iw, ih = max(1, ix1 - ix0), max(1, iy1 - iy0)
    cropped = gen_c.crop(gb).resize((iw, ih), Image.Resampling.LANCZOS)
    aligned = Image.new("RGBA", orig_in_1024_rgba.size, (0, 0, 0, 0))
    aligned.paste(cropped, (ix0, iy0), cropped)
    return aligned


def make_official_square_portrait_128(orig_icon_128_pil, full_render_rgba, head_crop_box):
    """
    Creates an authentic 128x128 Destiny Child square portrait (`icon/portrait` or `icon/spa`)
    preserving the exact original rounded silver-bevel frame & background tone!
    """
    orig_arr = np.array(orig_icon_128_pil.convert("RGBA"))
    alpha_mask = orig_arr[:, :, 3]  # Exact rounded-rect outer alpha!

    # Detect the bright white/silver outer border ring from orig_icon_128_pil (outer ~6px ring)
    inner_mask_im = Image.fromarray(alpha_mask, mode="L").filter(ImageFilter.MinFilter(11))
    inner_f = (np.array(inner_mask_im, dtype=np.float32) / 255.0)[:, :, None]

    # Dark slate-blue official portrait backdrop inside the frame
    backdrop = Image.new("RGBA", (128, 128), (68, 74, 86, 255))
    crop = full_render_rgba.crop(head_crop_box).resize((128, 128), Image.Resampling.LANCZOS)
    backdrop.alpha_composite(crop)
    inner_np = np.array(backdrop, dtype=np.float32)

    out_rgb = orig_arr[:, :, :3].astype(np.float32) * (1.0 - inner_f) + inner_np[:, :, :3] * inner_f
    out_rgba = np.dstack([np.clip(out_rgb, 0, 255).astype(np.uint8), alpha_mask])
    return Image.fromarray(out_rgba, mode="RGBA")


def make_official_battle_portrait_186x512(orig_battle_pil, full_render_rgba, tall_crop_box):
    """
    Creates an authentic 186x512 Destiny Child vertical battle portrait (`icon/portrait_battle`),
    sampling the clean halftone-dot dark-slate background from the top header of `orig_battle_pil`!
    """
    orig_rgba = orig_battle_pil.convert("RGBA")
    # Top 80px of orig_battle_pil has the clean dark slate + halftone dot pattern; tile/stretch cleanly as backdrop
    bg = Image.new("RGBA", (186, 512), (46, 50, 62, 255))
    top_strip = orig_rgba.crop((0, 0, 186, 86))
    bg.paste(top_strip, (0, 0))
    crop = full_render_rgba.crop(tall_crop_box).resize((186, 462), Image.Resampling.LANCZOS)
    bg.alpha_composite(crop, (0, 50))
    # Preserve original outer alpha mask if any
    out_np = np.array(bg)
    out_np[:, :, 3] = np.array(orig_rgba)[:, :, 3]
    return Image.fromarray(out_np, mode="RGBA")
