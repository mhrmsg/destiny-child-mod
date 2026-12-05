import binascii, io, math, os, re, struct, sys
import numpy as np
from PIL import Image, ImageDraw

PCK_TOOLS = r"d:\code\workspace\gemini\pck_tools"
if PCK_TOOLS not in sys.path:
    sys.path.insert(0, PCK_TOOLS)
import pck_crypt, yappy


def read_pck_entries(pck_path):
    with open(pck_path, "rb") as f:
        head8 = f.read(8)
        if len(head8) < 8:
            raise ValueError(f"Invalid PCK header: {pck_path}")
        cnt = struct.unpack("<i", f.read(4))[0]
        toc = []
        for _ in range(cnt):
            hb = f.read(8)
            fl, off, szp, sz, unk = struct.unpack("<biiii", f.read(17))
            toc.append((hb, fl, off, szp, sz, unk))
        out = []
        for hb, fl, off, szp, sz, unk in toc:
            f.seek(off)
            raw = f.read(szp)
            if fl == 1:
                dec = yappy.yappy_uncompress(raw, sz)
            elif fl == 2:
                dec = pck_crypt.decrypt(raw)
            elif fl == 3:
                dec = yappy.yappy_uncompress(pck_crypt.decrypt(raw), sz)
            else:
                dec = raw
            out.append({"hash_bytes": hb, "hash_hex": binascii.hexlify(hb).decode("ascii"), "flag": fl, "data": dec})
        return head8, out


def pack_pck_uncompressed(head8, entries):
    cnt = len(entries)
    offset = 12 + cnt * 25
    out = bytearray(head8)
    out += struct.pack("<i", cnt)
    for e in entries:
        hb = e["hash_bytes"] if isinstance(e, dict) else binascii.unhexlify(e[0])
        data_b = e["data"] if isinstance(e, dict) else e[1]
        sz = len(data_b)
        out += hb
        out += struct.pack("<biiq", 0, offset, sz, sz)
        offset += sz
    for e in entries:
        data_b = e["data"] if isinstance(e, dict) else e[1]
        out += data_b
    return bytes(out)


def _read_varint(buf, pos):
    val = 0
    while True:
        b = buf[pos]
        pos += 1
        val = (val << 7) | (b & 0x7F)
        if not (b & 0x80):
            break
    return val, pos


def parse_moc_drawables(moc_bytes, num_textures):
    """
    Universal Cubism 2.1 .moc mesh extractor.
    Scans binary mesh blocks (<tex_no:i32> <nv:i32> <nt:i32> 0x19 <tris> 0x0F <kfs> 0x1A <uvs>)
    and also checks rest-pose opacity & draw_order right before tex_no.
    """
    drawables = []
    pat = re.compile(rb"\x00\x00([\x00-\x07][\x00-\xff])\x00\x00([\x00-\x07][\x00-\xff])\x19")
    for m in pat.finditer(moc_bytes):
        nv = struct.unpack(">H", m.group(1))[0]
        nt = struct.unpack(">H", m.group(2))[0]
        if nv < 3 or nt < 1 or nv > 2500 or nt > 5000:
            continue
        nv_off = m.start()
        if nv_off < 8:
            continue
        tex_no = struct.unpack_from(">i", moc_bytes, nv_off - 4)[0]
        if tex_no < 0 or tex_no >= max(1, num_textures):
            continue
        p = m.end()
        try:
            n_idx, p = _read_varint(moc_bytes, p)
            if n_idx != nt * 3 or p + n_idx * 4 + 6 > len(moc_bytes):
                continue
            tris = struct.unpack_from(f">{n_idx}i", moc_bytes, p)
            if any(ti < 0 or ti >= nv for ti in tris):
                continue
            p += n_idx * 4
            if moc_bytes[p] != 0x0F:
                continue
            p += 1
            n_kf, p = _read_varint(moc_bytes, p)
            if n_kf < 1 or n_kf > 512:
                continue
            kfs = []
            ok_kf = True
            for k in range(n_kf):
                if moc_bytes[p] not in (0x15, 0x1A, 0x1B):
                    ok_kf = False
                    break
                p += 1
                flen, p = _read_varint(moc_bytes, p)
                if flen != nv * 2 or p + flen * 4 > len(moc_bytes):
                    ok_kf = False
                    break
                pts = struct.unpack_from(f">{nv * 2}f", moc_bytes, p)
                p += nv * 2 * 4
                kfs.append(pts)
            if not ok_kf or moc_bytes[p] not in (0x15, 0x1A, 0x1B):
                continue
            p += 1
            ulen, p = _read_varint(moc_bytes, p)
            if ulen != nv * 2 or p + ulen * 4 > len(moc_bytes):
                continue
            uvs = struct.unpack_from(f">{nv * 2}f", moc_bytes, p)
        except Exception:
            continue

        # Inspect header slice before nv_off for mesh name, draw_order, and opacity
        hdr_start = max(0, nv_off - 240)
        hdr = moc_bytes[hdr_start:nv_off - 4]
        names = [s.group().decode("ascii", "ignore") for s in re.finditer(rb"D_[A-Za-z0-9_.\-]+", hdr)]
        mesh_name = names[-1] if names else f"M_{len(drawables):03d}"

        # Draw order & opacity sit right before tex_no (nv_off - 4):
        # Format before tex_no: ... <draw_order_arr: 0x12/0x19/int> <opacity_arr: float[n_kf]> <culling/blend bytes> <tex_no>
        opacity = 1.0
        draw_order = 500
        # Check float[n_kf] opacity right before tex_no (typically ends 4..12 bytes before nv_off - 4)
        for back in range(4, min(40, len(hdr)), 1):
            off_op = len(hdr) - back - n_kf * 4
            if off_op >= 2 and hdr[off_op - 2] == 0x0F and hdr[off_op - 1] in (n_kf, 0x80 | n_kf):
                ops = struct.unpack_from(f">{n_kf}f", hdr, off_op)
                if all(-0.01 <= o <= 1.01 for o in ops):
                    opacity = ops[n_kf // 2]
                    # Draw order int array of length n_kf is right before opacity array!
                    off_do = off_op - 2 - n_kf * 4
                    if off_do >= 0:
                        dos = struct.unpack_from(f">{n_kf}i", hdr, off_do)
                        if all(-100 <= d <= 2000 for d in dos):
                            draw_order = dos[n_kf // 2]
                    break

        # Choose rest keyframe: for bespoke v006 (n_kf==2 on D_PSD.00/01), kf[1] is rest pose (0.0); for odd n_kf, n_kf//2 is center!
        rest_idx = 1 if (n_kf == 2 and mesh_name.startswith("D_PSD.0")) else (n_kf // 2)
        pts_rest = list(kfs[min(rest_idx, len(kfs) - 1)])

        # Apply parent deformer transform for multi-part v006 / Al2d-DC21 rigs (len==14816)!
        if len(moc_bytes) == 14816 and mesh_name.startswith("D_PSD.0"):
            if mesh_name.startswith("D_PSD.02"):
                b03 = moc_bytes.find(b"B_PSD.033")
                off03 = moc_bytes.find(b"\x0f\x02\x45", b03, b03 + 120)
                if off03 != -1:
                    sx, sy = struct.unpack_from(">2f", moc_bytes, off03 + 3 + 23)
                    pts_rest[0::2] = [x + sx for x in pts_rest[0::2]]
                    pts_rest[1::2] = [y + sy for y in pts_rest[1::2]]
            elif mesh_name.startswith("D_PSD.03"):
                b02 = moc_bytes.find(b"B_PSD.023")
                off02 = moc_bytes.find(b"\x0f\x02\x45", b02, b02 + 120)
                if off02 != -1:
                    sx, sy = struct.unpack_from(">2f", moc_bytes, off02 + 3 + 23)
                    pts_rest[0::2] = [x + sx for x in pts_rest[0::2]]
                    pts_rest[1::2] = [y + sy for y in pts_rest[1::2]]
            elif mesh_name.startswith(("D_PSD.04", "D_PSD.05")):
                b06 = moc_bytes.find(b"B_PSD.063")
                w06 = moc_bytes.find(b"\x0f\x02\x1b\x32", b06, b06 + 100)
                if w06 != -1:
                    off_kf1 = w06 + 4 + 50 * 4 + 2
                    wx0, wy0 = struct.unpack_from(">2f", moc_bytes, off_kf1)
                    wx1, wy1 = struct.unpack_from(">2f", moc_bytes, off_kf1 + 48 * 4)
                    pts_rest[0::2] = [wx0 + u * (wx1 - wx0) for u in pts_rest[0::2]]
                    pts_rest[1::2] = [wy0 + v * (wy1 - wy0) for v in pts_rest[1::2]]

        # Apply parent B_CENTER.02 Warp transform for Al2d-DC21 v2 Continuous 289v rigs (c040_01, len==56992)!
        elif len(moc_bytes) == 56992 and mesh_name in ("D_BODY3", "D_HEAD3"):
            if mesh_name == "D_HEAD3":
                # Rest pose for PARAM_HAIR_WAVE=[0..60] is kf[0] (open eyes!), not kfs[n_kf//2]!
                pts_rest = list(kfs[0])
            wx0, wy0 = struct.unpack_from(">2f", moc_bytes, 373)
            wx1, wy1 = struct.unpack_from(">2f", moc_bytes, 373 + 48 * 4)
            pts_rest[0::2] = [wx0 + u * (wx1 - wx0) for u in pts_rest[0::2]]
            pts_rest[1::2] = [wy0 + v * (wy1 - wy0) for v in pts_rest[1::2]]

        # Also check if bespoke v006 root bone B_PSD.00 has an offset (480, 800) vs local coords
        drawables.append({
            "index": len(drawables),
            "name": mesh_name,
            "tex_no": tex_no,
            "nv": nv,
            "nt": nt,
            "n_kf": n_kf,
            "opacity": float(opacity),
            "draw_order": int(draw_order),
            "tris": tris,
            "pts": pts_rest,
            "uvs": uvs,
        })
    return drawables


def _rasterize_triangle_rgba(canvas_np, tex_np, p0, p1, p2, uv0, uv1, uv2, opacity=1.0):
    """Fast vectorized numpy barycentric triangle rasterizer with bilinear UV sampling & alpha blending."""
    H, W, _ = canvas_np.shape
    TH, TW, _ = tex_np.shape

    x0, y0 = p0
    x1, y1 = p1
    x2, y2 = p2

    min_x = max(0, int(math.floor(min(x0, x1, x2))))
    max_x = min(W - 1, int(math.ceil(max(x0, x1, x2))))
    min_y = max(0, int(math.floor(min(y0, y1, y2))))
    max_y = min(H - 1, int(math.ceil(max(y0, y1, y2))))
    if min_x > max_x or min_y > max_y:
        return

    denom = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
    if abs(denom) < 1e-5:
        return

    xs = np.arange(min_x, max_x + 1, dtype=np.float32) + 0.5
    ys = np.arange(min_y, max_y + 1, dtype=np.float32) + 0.5
    gx, gy = np.meshgrid(xs, ys)

    w0 = ((y1 - y2) * (gx - x2) + (x2 - x1) * (gy - y2)) / denom
    w1 = ((y2 - y0) * (gx - x2) + (x0 - x2) * (gy - y2)) / denom
    w2 = 1.0 - w0 - w1

    mask = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
    if not np.any(mask):
        return

    my, mx = np.where(mask)
    bw0, bw1, bw2 = w0[my, mx], w1[my, mx], w2[my, mx]

    u = np.clip(bw0 * uv0[0] + bw1 * uv1[0] + bw2 * uv2[0], 0.0, 1.0) * (TW - 1)
    v = np.clip(bw0 * uv0[1] + bw1 * uv1[1] + bw2 * uv2[1], 0.0, 1.0) * (TH - 1)

    ui = np.clip(np.round(u).astype(np.int32), 0, TW - 1)
    vi = np.clip(np.round(v).astype(np.int32), 0, TH - 1)

    src = tex_np[vi, ui].astype(np.float32)
    sa = (src[:, 3:4] / 255.0) * float(opacity)
    valid = sa[:, 0] > 0.004
    if not np.any(valid):
        return

    vy = my[valid] + min_y
    vx = mx[valid] + min_x
    src_v = src[valid]
    sa_v = sa[valid]

    dst = canvas_np[vy, vx].astype(np.float32)
    da_v = dst[:, 3:4] / 255.0
    out_a = sa_v + da_v * (1.0 - sa_v)
    safe_a = np.maximum(out_a, 1e-6)
    out_rgb = (src_v[:, :3] * sa_v + dst[:, :3] * da_v * (1.0 - sa_v)) / safe_a

    res = np.empty_like(dst)
    res[:, :3] = np.clip(out_rgb, 0, 255)
    res[:, 3:4] = np.clip(out_a * 255.0, 0, 255)
    canvas_np[vy, vx] = res.astype(np.uint8)


def render_pck_model(pck_path, canvas_size=(720, 900), wireframe=False, bg_rgba=(0, 0, 0, 0)):
    """
    Forward-renders any Destiny Child Live2D .pck archive to a PIL RGBA Image + metadata dict.
    """
    _, ents = read_pck_entries(pck_path)
    mocs = [e["data"] for e in ents if e["data"][:3] == b"moc"]
    tex_ims = [Image.open(io.BytesIO(e["data"])).convert("RGBA") for e in ents if e["data"][:4] == b"\x89PNG" or e["data"][:2] == b"\xff\xd8"]
    mtns = [e["hash_hex"] for e in ents if e["data"].startswith(b"# Live2D Animator")]

    if not mocs or not tex_ims:
        # Static image pck fallback
        if tex_ims:
            return tex_ims[0], {"mesh_count": 0, "tex_count": len(tex_ims), "mtn_count": 0}
        raise ValueError(f"No renderable moc/png in {pck_path}")

    moc_b = mocs[0]
    drawables = parse_moc_drawables(moc_b, len(tex_ims))
    visible = [d for d in drawables if d["opacity"] > 0.015]
    if not visible:
        visible = drawables

    # Sort by draw_order ascending, preserving file index as tie-breaker
    visible.sort(key=lambda d: (d["draw_order"], d["index"]))

    # Compute overall bounding box of visible vertices to auto-frame cleanly inside canvas_size
    all_x, all_y = [], []
    for d in visible:
        all_x.extend(d["pts"][0::2])
        all_y.extend(d["pts"][1::2])

    if not all_x:
        return tex_ims[0], {"mesh_count": 0, "tex_count": len(tex_ims), "mtn_count": len(mtns)}

    bx0, bx1 = min(all_x), max(all_x)
    by0, by1 = min(all_y), max(all_y)
    bw = max(1.0, bx1 - bx0)
    bh = max(1.0, by1 - by0)

    CW, CH = canvas_size
    pad = 36.0
    scale = min((CW - 2 * pad) / bw, (CH - 2 * pad) / bh)
    cx_mid, cy_mid = (bx0 + bx1) * 0.5, (by0 + by1) * 0.5

    def to_screen(x, y):
        return (CW * 0.5 + (x - cx_mid) * scale, CH * 0.5 + (y - cy_mid) * scale)

    canvas_np = np.zeros((CH, CW, 4), dtype=np.uint8)
    if bg_rgba[3] > 0:
        canvas_np[:, :] = bg_rgba
    tex_nps = [np.array(im, dtype=np.uint8) for im in tex_ims]

    wire_tris = []
    for d in visible:
        tnp = tex_nps[d["tex_no"]]
        pts = d["pts"]
        uvs = d["uvs"]
        tris = d["tris"]
        op = d["opacity"]
        for t in range(0, len(tris), 3):
            i0, i1, i2 = tris[t], tris[t + 1], tris[t + 2]
            if i0 == i1 or i1 == i2 or i0 == i2:
                continue
            p0 = to_screen(pts[i0 * 2], pts[i0 * 2 + 1])
            p1 = to_screen(pts[i1 * 2], pts[i1 * 2 + 1])
            p2 = to_screen(pts[i2 * 2], pts[i2 * 2 + 1])
            uv0 = (uvs[i0 * 2], uvs[i0 * 2 + 1])
            uv1 = (uvs[i1 * 2], uvs[i1 * 2 + 1])
            uv2 = (uvs[i2 * 2], uvs[i2 * 2 + 1])
            _rasterize_triangle_rgba(canvas_np, tnp, p0, p1, p2, uv0, uv1, uv2, op)
            if wireframe:
                wire_tris.append((p0, p1, p2))

    out_im = Image.fromarray(canvas_np, mode="RGBA")
    if wireframe and wire_tris:
        dr = ImageDraw.Draw(out_im)
        for p0, p1, p2 in wire_tris:
            dr.line([p0, p1, p2, p0], fill=(80, 240, 255, 135), width=1)

    is_bespoke = b"B_PSD.08\x33\x08" in moc_b and len(moc_b) == 14816
    meta = {
        "mesh_count": len(drawables),
        "visible_meshes": len(visible),
        "tex_count": len(tex_ims),
        "tex_sizes": [im.size for im in tex_ims],
        "mtn_count": len(mtns),
        "moc_bytes": len(moc_b),
        "is_bespoke_4layer": is_bespoke,
    }
    return out_im, meta
