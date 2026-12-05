import base64, binascii, cgi, hashlib, io, json, os, re, shutil, struct, subprocess, sys, time, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import numpy as np
from PIL import Image, ImageDraw

VIEWER_DIR = os.path.dirname(os.path.abspath(__file__))
if VIEWER_DIR not in sys.path:
    sys.path.insert(0, VIEWER_DIR)

from moc_renderer import pack_pck_uncompressed, read_pck_entries, render_pck_model

# Paths (configurable via environment or .env.local — NEVER commit secrets or server IPs!)
ENV_LOCAL = os.path.join(VIEWER_DIR, ".env.local")
LOCAL_CFG = {}
if os.path.exists(ENV_LOCAL):
    for ln in open(ENV_LOCAL, "r", encoding="utf-8", errors="ignore"):
        ln = ln.strip()
        if ln and not ln.startswith("#") and "=" in ln:
            k, v = ln.split("=", 1)
            LOCAL_CFG[k.strip()] = v.strip()

def get_cfg(key, default=""):
    return os.environ.get(key) or LOCAL_CFG.get(key, default)

CLIENT_FILES = get_cfg("DC_CLIENT_FILES", r"d:\code\workspace\gemini\dc_client_files\com.NextFloor.DestinyChild\files")
ADB_EXE = get_cfg("DC_ADB_EXE", r"D:\tool\android\MuMuPlayer\nx_main\adb.exe")
ANDROID_FILES = "/sdcard/Android/data/com.NextFloor.DestinyChild/files"

CACHE_DIR = os.path.join(VIEWER_DIR, ".cache")
CAND_DIR = os.path.join(VIEWER_DIR, "candidates")
TRACKER_JSON = os.path.join(VIEWER_DIR, "review_tracker.json")
os.makedirs(CACHE_DIR, exist_ok=True)
os.makedirs(CAND_DIR, exist_ok=True)


def load_tracker():
    if os.path.exists(TRACKER_JSON):
        try:
            return json.load(open(TRACKER_JSON, "r", encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_tracker(data):
    open(TRACKER_JSON, "w", encoding="utf-8").write(json.dumps(data, ensure_ascii=False, indent=2))


# ---------------------------------------------------------------------------
# Fast Metadata & Chinese Name Loader (locale.pck + store_*.sav + model_info.json)
# ---------------------------------------------------------------------------
NAMES_MAP = {}       # view_idx or item_idx -> Chinese name
PUPPET_META = {}     # "yc1:42" -> {"name": ..., "item_idx": ..., "view_idx": ...}
CARTA_META = {}      # "pc0:28" or "ig011_01" -> {"name": ...}
MODEL_INFO = {}


def _load_sav_json(sav_name):
    p = os.path.join(CLIENT_FILES, sav_name)
    if not os.path.exists(p):
        return {}
    raw = bytes(b ^ 0xFF for b in open(p, "rb").read())
    pos = raw.find(b'{"')
    if pos == -1:
        return {}
    obj = json.JSONDecoder().raw_decode(raw[pos:].decode("utf-8", "ignore"))[0]
    if "blocks" in obj:
        merged = {}
        for blk in obj["blocks"].values():
            if isinstance(blk, dict) and "data" in blk:
                merged.update(blk["data"])
        return merged
    return obj.get("data", obj)


def init_catalog_metadata():
    global MODEL_INFO
    mi_p = os.path.join(CLIENT_FILES, "asset", "character", "model_info.json")
    if os.path.exists(mi_p):
        try:
            MODEL_INFO = json.load(open(mi_p, "r", encoding="utf-8"))
        except Exception:
            MODEL_INFO = {}

    # Parse locale.pck for character/skin/item names
    loc_kv = {}
    loc_p = os.path.join(CLIENT_FILES, "locale.pck")
    if os.path.exists(loc_p):
        try:
            _, lents = read_pck_entries(loc_p)
            for le in lents:
                txt = le["data"].decode("utf-8", "ignore")
                for ln in txt.splitlines():
                    if "\t" in ln:
                        parts = ln.split("\t")
                        if len(parts) >= 2:
                            loc_kv[parts[0].strip()] = parts[1].strip()
                    elif "=" in ln:
                        k, v = ln.split("=", 1)
                        loc_kv[k.strip()] = v.strip().strip('"')
        except Exception as e:
            print("[WARN] locale.pck parse:", e)

    # Map character names & skins
    char_data = _load_sav_json("store_character_data.sav")
    skin_data = _load_sav_json("store_character_skin_data.sav")
    costume_data = _load_sav_json("store_character_costume_data.sav")
    item_data = _load_sav_json("store_item_data.sav")

    char_names_by_idx = {}
    for cidx, cobj in char_data.items():
        if isinstance(cobj, dict):
            nm = loc_kv.get(cidx) or cobj.get("name", "")
            char_names_by_idx[str(cidx)] = nm

    for cidx, slist in skin_data.items():
        base_nm = char_names_by_idx.get(str(cidx), "")
        if isinstance(slist, list):
            for grp in slist:
                vals = grp.values() if isinstance(grp, dict) else (grp if isinstance(grp, list) else [])
                for row in vals:
                    if isinstance(row, dict) and row.get("view_idx"):
                        vid = row["view_idx"]
                        NAMES_MAP[vid] = loc_kv.get(vid) or base_nm or vid

    for k, row in costume_data.items():
        if isinstance(row, dict) and row.get("view_idx"):
            vid = row["view_idx"]
            cn = loc_kv.get(str(k)) or loc_kv.get(vid) or row.get("name", "")
            if cn:
                NAMES_MAP[vid] = cn

    # Map item icons/puppets/soul cartas by view_idx!
    vid_to_item = {}
    for iidx, row in item_data.items():
        if isinstance(row, dict) and row.get("view_idx"):
            vid = row["view_idx"]
            nm = loc_kv.get(str(iidx)) or row.get("name", vid)
            vid_to_item[vid] = (str(iidx), nm)
            if vid.startswith("ig"):
                NAMES_MAP[vid] = nm

    # Map puppet slots inside yc0..yc4, ym0..ym2 using store_puppet_data or sorted view_idx
    for pfx in ["yc0", "yc1", "yc2", "yc3", "yc4", "ym0", "ym1", "ym2"]:
        p = os.path.join(CLIENT_FILES, "asset", "image_puppet", f"{pfx}.pck")
        if os.path.exists(p):
            _, ents = read_pck_entries(p)
            for si in range(len(ents)):
                PUPPET_META[f"{pfx}:{si}"] = {"name": f"{pfx}[{si}] 人偶"}
    for vid, (iidx, nm) in vid_to_item.items():
        if vid.startswith(("yc", "ym")):
            NAMES_MAP[vid] = nm


def build_catalog():
    tracker = load_tracker()
    items = []

    # 1. All Live2D .pck archives in asset/character/
    char_dir = os.path.join(CLIENT_FILES, "asset", "character")
    if os.path.exists(char_dir):
        for fn in sorted(os.listdir(char_dir)):
            if not fn.endswith(".pck"):
                continue
            vid = fn[:-4]
            fp = os.path.join(char_dir, fn)
            orig_p = fp + ".orig"
            has_orig = os.path.exists(orig_p)
            sz = os.path.getsize(fp)
            is_modified = has_orig and (sz != os.path.getsize(orig_p) or open(fp, "rb").read(64) != open(orig_p, "rb").read(64))

            if vid.startswith(("c000", "c444")):
                cat = "child"
                sub_tag = "唯一男主"
            elif vid.startswith("c"):
                cat = "child"
                sub_tag = "契约者/皮肤" if vid.endswith("_00") else "天子/皮肤"
            elif vid.startswith(("n", "v")):
                cat = "npc"
                sub_tag = "剧情NPC"
            elif vid.startswith("m"):
                cat = "monster"
                sub_tag = "魔物/Boss"
            elif vid.startswith(("sc", "sm", "xc", "xm")):
                cat = "spa_chibi"
                sub_tag = "温泉" if vid.startswith("s") else "战斗小人"
            elif vid.startswith("ig"):
                cat = "carta"
                sub_tag = "动态宪章"
            else:
                cat = "npc"
                sub_tag = "其他角色"

            t_state = tracker.get(f"char:{vid}", {}).get("status", "unreviewed")
            items.append({
                "id": f"char:{vid}",
                "vid": vid,
                "name": NAMES_MAP.get(vid, vid),
                "category": cat,
                "sub_tag": sub_tag,
                "kind": "live2d",
                "rel_path": f"asset/character/{fn}",
                "has_orig": has_orig,
                "modified": bool(has_orig),
                "size_kb": round(sz / 1024, 1),
                "review_status": t_state,
                "has_candidate": os.path.exists(os.path.join(CAND_DIR, f"char_{vid}.pck")),
            })

    # 2. Puppets (yc0..yc4, ym0..ym2)
    for pfx in ["yc0", "yc1", "yc2", "yc3", "yc4", "ym0", "ym1", "ym2"]:
        fp = os.path.join(CLIENT_FILES, "asset", "image_puppet", f"{pfx}.pck")
        orig_p = fp + ".orig"
        if not os.path.exists(fp):
            continue
        _, cur_e = read_pck_entries(fp)
        orig_e = read_pck_entries(orig_p)[1] if os.path.exists(orig_p) else None
        for si, ce in enumerate(cur_e):
            mod = bool(orig_e and si < len(orig_e) and ce["data"] != orig_e[si]["data"])
            pid = f"puppet:{pfx}:{si}"
            items.append({
                "id": pid,
                "vid": f"{pfx}[{si}]",
                "name": f"人偶 {pfx}[{si}]",
                "category": "puppet",
                "sub_tag": "女Q版人偶" if mod else "原版人偶",
                "kind": "slot_png",
                "rel_path": f"asset/image_puppet/{pfx}.pck#{si}",
                "has_orig": orig_e is not None,
                "modified": mod,
                "size_kb": round(len(ce["data"]) / 1024, 1),
                "review_status": tracker.get(pid, {}).get("status", "unreviewed"),
                "has_candidate": os.path.exists(os.path.join(CAND_DIR, f"puppet_{pfx}_{si}.png")),
            })

    # 3. Static Soul Cartas (soul_carta/ig0, pc0, pc1, pc2)
    for pfx in ["ig0", "pc0", "pc1", "pc2"]:
        fp = os.path.join(CLIENT_FILES, "asset", "soul_carta", f"{pfx}.pck")
        orig_p = fp + ".orig"
        if not os.path.exists(fp):
            continue
        _, cur_e = read_pck_entries(fp)
        orig_e = read_pck_entries(orig_p)[1] if os.path.exists(orig_p) else None
        for si, ce in enumerate(cur_e):
            mod = bool(orig_e and si < len(orig_e) and ce["data"] != orig_e[si]["data"])
            cid = f"carta:{pfx}:{si}"
            items.append({
                "id": cid,
                "vid": f"{pfx}[{si}]",
                "name": f"灵魂宪章 {pfx}[{si}]",
                "category": "carta",
                "sub_tag": "重绘宪章" if mod else "原版宪章",
                "kind": "slot_png",
                "rel_path": f"asset/soul_carta/{pfx}.pck#{si}",
                "has_orig": orig_e is not None,
                "modified": mod,
                "size_kb": round(len(ce["data"]) / 1024, 1),
                "review_status": tracker.get(cid, {}).get("status", "unreviewed"),
                "has_candidate": os.path.exists(os.path.join(CAND_DIR, f"carta_{pfx}_{si}.png")),
            })

    return items


# ---------------------------------------------------------------------------
# Cutout & Zero-ASCII-Mutation 4-Layer Bespoke Live2D Builder for Replacements
# ---------------------------------------------------------------------------
def cutout_white_bg_pil(im_rgba):
    arr = np.array(im_rgba.convert("RGBA"))
    r, g, b, a = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2], arr[:, :, 3]
    # Floodfill near-white border pixels so interior whites stay intact!
    near_w = (r > 240) & (g > 240) & (b > 240)
    H, W = r.shape
    bg = np.zeros((H, W), dtype=bool)
    from collections import deque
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


def build_bespoke_character_pck_bytes(target_pck_path, fullbody_im):
    """Builds a zero-ASCII-mutation Cubism 2.1 Live2D .pck preserving target_pck_path's exact TOC hashes & motions."""
    v006_p = os.path.join(CLIENT_FILES, "asset", "character", "v006_01.pck.orig")
    if not os.path.exists(v006_p):
        v006_p = os.path.join(CLIENT_FILES, "asset", "character", "v006_01.pck")
    _, v006_ents = read_pck_entries(v006_p)
    orig_moc = [e["data"] for e in v006_ents if e["data"][:3] == b"moc"][0]
    v006_mtns = {}
    for e in v006_ents:
        if e["data"].startswith(b"# Live2D Animator"):
            plen = (struct.unpack("<I", e["hash_bytes"][:4])[0] >> 24) & 0xFF
            v006_mtns.setdefault(plen, e["data"])
    default_mtn = next(iter(v006_mtns.values()))

    crop_fb = cutout_white_bg_pil(fullbody_im)
    cw, ch = crop_fb.size
    TEX_SZ = 1024
    tex_im = Image.new("RGBA", (TEX_SZ, TEX_SZ), (0, 0, 0, 0))
    sc = min(492 / max(1, cw), 988 / max(1, ch))
    tw, th = max(1, int(round(cw * sc))), max(1, int(round(ch * sc)))
    resized_char = crop_fb.resize((tw, th), Image.Resampling.LANCZOS)
    ox, oy = 18, 18
    tex_im.paste(resized_char, (ox, oy))
    u_l, u_r = ox / TEX_SZ, (ox + tw) / TEX_SZ
    v_t, v_b = oy / TEX_SZ, (oy + th) / TEX_SZ

    # Zero-ASCII-mutation .moc patch
    moc_ba = bytearray(orig_moc)
    bone_defs = sorted([(m.group(1).decode(), m.start()) for m in re.finditer(rb"B_PSD\.(\d\d)\x33\x08", orig_moc)], key=lambda x: x[1])
    for idx_b, (bnum, bpos) in enumerate(bone_defs):
        bend = bone_defs[idx_b + 1][1] if idx_b + 1 < len(bone_defs) else moc_ba.find(b"D_PSD.00")
        m_arr = re.search(rb"\x0f([\x01-\x09])\x45", bytes(moc_ba[bpos:bend]))
        if not m_arr:
            continue
        n_kf = m_arr.group(1)[0]
        cur_off = bpos + m_arr.start() + 3
        target_5f = (480.0, 800.0, 1.0, 1.0, 0.0) if bnum == "00" else (0.0, 0.0, 1.0, 1.0, 0.0)
        for _ in range(n_kf):
            struct.pack_into(">5f", moc_ba, cur_off, *target_5f)
            cur_off += 23

    for sub_idx in (1, 2, 3, 4, 5):
        pos_d = moc_ba.find(f"D_PSD.0{sub_idx}".encode("ascii"))
        next_d = moc_ba.find(f"D_PSD.0{sub_idx+1}".encode("ascii")) if sub_idx < 5 else len(moc_ba)
        for n_op in (2, 3, 9):
            pat = bytes([n_op]) + b"\x3f\x80\x00\x00" * n_op
            op_off = moc_ba.find(pat, pos_d, min(next_d, pos_d + 220))
            if op_off != -1:
                moc_ba[op_off + 1 : op_off + 1 + 4 * n_op] = b"\x00\x00\x00\x00" * n_op
                break

    world_h = 1330.0
    world_w = world_h * (tw / th)
    lx_l, lx_r = -0.5 * world_w, +0.5 * world_w
    ly_t, ly_b = -635.0, +695.0

    COLS, ROWS = 4, 5
    uvs_0, pts_peak_0, pts_rest_0 = [0.0] * 48, [0.0] * 48, [0.0] * 48
    row_dy = [-22.0, -24.0, -14.0, -5.0, 0.0]
    row_exp_x = [4.5, 9.5, 14.0, 18.0, 0.0]
    for ry in range(ROWS):
        fy = ry / (ROWS - 1)
        vv = v_t + fy * (v_b - v_t)
        yr = ly_t + fy * (ly_b - ly_t)
        yp = yr + row_dy[ry]
        for cx in range(COLS):
            fx = cx / (COLS - 1)
            iv = ry * COLS + cx
            uv = u_l + fx * (u_r - u_l)
            xr = lx_l + fx * (lx_r - lx_l)
            xp = xr + (fx - 0.5) * 2.0 * row_exp_x[ry]
            uvs_0[iv * 2], uvs_0[iv * 2 + 1] = uv, vv
            pts_rest_0[iv * 2], pts_rest_0[iv * 2 + 1] = xr, yr
            pts_peak_0[iv * 2], pts_peak_0[iv * 2 + 1] = xp, yp

    tris_0 = []
    for ry in range(ROWS - 1):
        for cx in range(COLS - 1):
            tl = ry * COLS + cx
            tris_0.extend([tl, tl + 1, tl + COLS + 1, tl, tl + COLS + 1, tl + COLS])
    while len(tris_0) < 75:
        tris_0.extend([0, 0, 0])
    struct.pack_into(">75i", moc_ba, 1436, *tris_0)
    struct.pack_into(">48f", moc_ba, 1740, *pts_peak_0)
    struct.pack_into(">48f", moc_ba, 1740 + 48 * 4 + 2, *pts_rest_0)
    struct.pack_into(">48f", moc_ba, 1740 + 2 * (48 * 4 + 2), *uvs_0)

    tex_buf = io.BytesIO()
    tex_im.save(tex_buf, "PNG", optimize=True)
    tex_bytes = tex_buf.getvalue()
    tiny_buf = io.BytesIO()
    Image.new("RGBA", (4, 4), (0, 0, 0, 0)).save(tiny_buf, "PNG")
    tiny_png = tiny_buf.getvalue()

    src_p = target_pck_path + ".orig" if os.path.exists(target_pck_path + ".orig") else target_pck_path
    head8, t_ents = read_pck_entries(src_p)
    new_ents = []
    seen_png = False
    for e in t_ents:
        d = e["data"]
        hb = e["hash_bytes"]
        plen = (struct.unpack("<I", hb[:4])[0] >> 24) & 0xFF
        if d[:3] == b"moc":
            new_ents.append({"hash_bytes": hb, "data": bytes(moc_ba)})
        elif d[:4] == b"\x89PNG":
            if not seen_png:
                new_ents.append({"hash_bytes": hb, "data": tex_bytes})
                seen_png = True
            else:
                new_ents.append({"hash_bytes": hb, "data": tiny_png})
        elif d.startswith(b"# Live2D Animator"):
            new_ents.append({"hash_bytes": hb, "data": v006_mtns.get(plen, default_mtn)})
        elif d.lstrip().startswith(b"{"):
            try:
                mj = json.loads(d.decode("utf-8"))
                if "textures" in mj and len(mj["textures"]) > 1:
                    mj["textures"] = [mj["textures"][0]]
                mj.pop("physics", None)
                new_ents.append({"hash_bytes": hb, "data": json.dumps(mj, indent=2).encode("utf-8")})
            except Exception:
                new_ents.append({"hash_bytes": hb, "data": d})
        else:
            new_ents.append({"hash_bytes": hb, "data": d})
    return pack_pck_uncompressed(head8, new_ents)


# ---------------------------------------------------------------------------
# Rendering Helper with Fast Disk Cache
# ---------------------------------------------------------------------------
def get_rendered_png(item_id, ver="cur", wire=False):
    parts = item_id.split(":")
    kind = parts[0]

    if kind == "char":
        vid = parts[1]
        base_p = os.path.join(CLIENT_FILES, "asset", "character", f"{vid}.pck")
        if ver == "cand":
            pck_p = os.path.join(CAND_DIR, f"char_{vid}.pck")
        elif ver == "orig":
            pck_p = base_p + ".orig" if os.path.exists(base_p + ".orig") else base_p
        else:
            pck_p = base_p
        if not os.path.exists(pck_p):
            raise FileNotFoundError(pck_p)
        st = os.stat(pck_p)
        ck = hashlib.md5(f"{pck_p}:{st.st_mtime_ns}:{st.st_size}:w={int(wire)}".encode()).hexdigest()
        cp = os.path.join(CACHE_DIR, f"{ck}.png")
        mp = os.path.join(CACHE_DIR, f"{ck}.json")
        if os.path.exists(cp):
            return open(cp, "rb").read(), (json.load(open(mp, encoding="utf-8")) if os.path.exists(mp) else {})
        im, meta = render_pck_model(pck_p, canvas_size=(680, 860), wireframe=wire)
        buf = io.BytesIO()
        im.save(buf, "PNG")
        raw = buf.getvalue()
        open(cp, "wb").write(raw)
        open(mp, "w", encoding="utf-8").write(json.dumps(meta))
        return raw, meta

    elif kind in ("puppet", "carta"):
        pfx, sl = parts[1], int(parts[2])
        subdir = "image_puppet" if kind == "puppet" else "soul_carta"
        if ver == "cand":
            cand_p = os.path.join(CAND_DIR, f"{kind}_{pfx}_{sl}.png")
            return open(cand_p, "rb").read(), {"slot": sl}
        base_p = os.path.join(CLIENT_FILES, "asset", subdir, f"{pfx}.pck")
        pck_p = (base_p + ".orig") if (ver == "orig" and os.path.exists(base_p + ".orig")) else base_p
        _, ents = read_pck_entries(pck_p)
        return ents[sl]["data"], {"slot": sl, "total_slots": len(ents)}

    raise ValueError(f"Unknown item_id: {item_id}")


# ---------------------------------------------------------------------------
# HTTP Request Handler
# ---------------------------------------------------------------------------
class StudioHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send_json(self, obj, code=200):
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _send_bytes(self, raw, ctype="image/png"):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            html_p = os.path.join(VIEWER_DIR, "static", "index.html")
            return self._send_bytes(open(html_p, "rb").read(), "text/html; charset=utf-8")

        if path == "/player.html":
            html_p = os.path.join(VIEWER_DIR, "static", "player.html")
            return self._send_bytes(open(html_p, "rb").read(), "text/html; charset=utf-8")

        if path == "/static/live2d.min.js":
            js_p = os.path.join(VIEWER_DIR, "static", "live2d.min.js")
            return self._send_bytes(open(js_p, "rb").read(), "application/javascript; charset=utf-8")

        if path.startswith("/api/l2d/"):
            # /api/l2d/<ver>/<vid>/<asset_name>
            segs = [urllib.parse.unquote(s) for s in path.split("/")[3:]]
            if len(segs) >= 3:
                ver, vid, asset_name = segs[0], segs[1], "/".join(segs[2:])
                return self._serve_live2d_asset(ver, vid, asset_name)

        if path == "/api/catalog":
            items = build_catalog()
            stats = {
                "total": len(items),
                "modified": sum(1 for x in items if x["modified"]),
                "approved": sum(1 for x in items if x["review_status"] == "approved"),
                "todo": sum(1 for x in items if x["review_status"] == "todo"),
                "ai_configured": bool(get_cfg("DC_AI_KEY")),
            }
            return self._send_json({"stats": stats, "items": items})

        if path == "/api/render":
            item_id = qs.get("id", [""])[0]
            ver = qs.get("ver", ["cur"])[0]
            wire = qs.get("wire", ["0"])[0] == "1"
            try:
                raw, _ = get_rendered_png(item_id, ver=ver, wire=wire)
                return self._send_bytes(raw, "image/png")
            except Exception as e:
                im = Image.new("RGBA", (400, 400), (35, 25, 35, 255))
                ImageDraw.Draw(im).text((20, 180), f"Render Error:\n{str(e)[:80]}", fill=(255, 120, 120))
                b = io.BytesIO(); im.save(b, "PNG")
                return self._send_bytes(b.getvalue(), "image/png")

        if path == "/api/detail":
            item_id = qs.get("id", [""])[0]
            try:
                _, meta_cur = get_rendered_png(item_id, ver="cur", wire=False)
                vid = item_id.split(":")[1]
                mi = MODEL_INFO.get(vid, {}) if item_id.startswith("char:") else {}
                tr = load_tracker().get(item_id, {})
                return self._send_json({"ok": True, "meta": meta_cur, "model_info": mi, "tracker": tr})
            except Exception as e:
                return self._send_json({"ok": False, "error": str(e)}, 500)

        if path == "/api/texture":
            item_id = qs.get("id", [""])[0]
            ver = qs.get("ver", ["cur"])[0]
            t_idx = int(qs.get("t", ["0"])[0])
            if item_id.startswith("char:"):
                vid = item_id.split(":")[1]
                bp = os.path.join(CLIENT_FILES, "asset", "character", f"{vid}.pck")
                p = bp + ".orig" if (ver == "orig" and os.path.exists(bp + ".orig")) else bp
                _, ents = read_pck_entries(p)
                pngs = [e["data"] for e in ents if e["data"][:4] == b"\x89PNG"]
                if 0 <= t_idx < len(pngs):
                    return self._send_bytes(pngs[t_idx], "image/png")
            return self._send_json({"error": "Not found"}, 404)

        self.send_error(404)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length) if length > 0 else b"{}"

        if path == "/api/mark_status":
            req = json.loads(body.decode("utf-8"))
            tr = load_tracker()
            tr[req["id"]] = {"status": req["status"], "note": req.get("note", ""), "updated_at": time.strftime("%Y-%m-%d %H:%M:%S")}
            save_tracker(tr)
            return self._send_json({"ok": True})

        if path == "/api/stage_upload":
            req = json.loads(body.decode("utf-8"))
            item_id = req["id"]
            b64_data = req["image_b64"].split(",")[-1]
            im = Image.open(io.BytesIO(base64.b64decode(b64_data))).convert("RGBA")
            return self._stage_candidate_image(item_id, im)

        if path == "/api/stage_gpt_redraw":
            req = json.loads(body.decode("utf-8"))
            item_id = req["id"]
            prompt = req["prompt"]
            ai_base = get_cfg("DC_AI_BASE")
            ai_key = get_cfg("DC_AI_KEY")
            ai_model = get_cfg("DC_AI_IMAGE_MODEL", "gpt-image-2.6")
            if not ai_base or not ai_key:
                return self._send_json({"ok": False, "error": "未配置本地 .env.local 中的 DC_AI_BASE / DC_AI_KEY"}, 400)
            try:
                if req.get("orig_b64"):
                    b64_in = req["orig_b64"].split(",")[-1]
                    orig_im = Image.open(io.BytesIO(base64.b64decode(b64_in))).convert("RGBA")
                    bb = orig_im.getbbox()
                    if bb:
                        orig_im = orig_im.crop(bb)
                else:
                    orig_png, _ = get_rendered_png(item_id, ver="orig", wire=False)
                    orig_im = Image.open(io.BytesIO(orig_png)).convert("RGBA")
                canvas = Image.new("RGB", (1024, 1024), (255, 255, 255))
                sc = min(920 / max(1, orig_im.width), 920 / max(1, orig_im.height))
                nw, nh = max(1, int(orig_im.width * sc)), max(1, int(orig_im.height * sc))
                up = orig_im.resize((nw, nh), Image.Resampling.LANCZOS)
                canvas.paste(up, ((1024 - nw) // 2, (1024 - nh) // 2), up)
                in_buf = io.BytesIO(); canvas.save(in_buf, "PNG")

                boundary = "----DCStudioEdit" + str(int(time.time() * 1000))
                mp = bytearray()
                for fk, fv in [("model", ai_model), ("prompt", prompt), ("size", "1024x1024"), ("n", "1")]:
                    mp.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="{fk}"\r\n\r\n{fv}\r\n'.encode("utf-8"))
                mp.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="orig.png"\r\nContent-Type: image/png\r\n\r\n'.encode("utf-8"))
                mp.extend(in_buf.getvalue())
                mp.extend(f"\r\n--{boundary}--\r\n".encode("utf-8"))

                ureq = urllib.request.Request(
                    f"{ai_base.rstrip('/')}/v1/images/edits",
                    data=bytes(mp),
                    headers={"Authorization": f"Bearer {ai_key}", "Content-Type": f"multipart/form-data; boundary={boundary}"},
                )
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with opener.open(ureq, timeout=180) as resp:
                    rj = json.loads(resp.read().decode("utf-8"))
                it = rj["data"][0]
                out_bytes = base64.b64decode(it["b64_json"]) if it.get("b64_json") else opener.open(it["url"], timeout=60).read()
                gen_im = Image.open(io.BytesIO(out_bytes)).convert("RGBA")
                return self._stage_candidate_image(item_id, gen_im)
            except Exception as e:
                return self._send_json({"ok": False, "error": str(e)}, 500)

        if path == "/api/apply_candidate":
            req = json.loads(body.decode("utf-8"))
            item_id = req["id"]
            push_adb = bool(req.get("push_adb", False))
            try:
                rel_written = self._apply_candidate(item_id)
                adb_msg = ""
                if push_adb and os.path.exists(ADB_EXE):
                    subprocess.run([ADB_EXE, "connect", "127.0.0.1:16384"], capture_output=True)
                    for rel in rel_written:
                        lp = os.path.join(CLIENT_FILES, rel.replace("/", os.sep))
                        rp = f"{ANDROID_FILES}/{rel}"
                        subprocess.run([ADB_EXE, "-s", "127.0.0.1:16384", "push", lp, rp], capture_output=True)
                    adb_msg = "（已静默同步至模拟器）"
                return self._send_json({"ok": True, "files": rel_written, "msg": f"已成功写入客户端 {rel_written}{adb_msg}"})
            except Exception as e:
                return self._send_json({"ok": False, "error": str(e)}, 500)

        if path == "/api/revert_orig":
            req = json.loads(body.decode("utf-8"))
            item_id = req["id"]
            if item_id.startswith("char:"):
                vid = item_id.split(":")[1]
                p = os.path.join(CLIENT_FILES, "asset", "character", f"{vid}.pck")
                if os.path.exists(p + ".orig"):
                    shutil.copy2(p + ".orig", p)
                    return self._send_json({"ok": True, "msg": f"已恢复 {vid}.pck 为原版备份！"})
            return self._send_json({"ok": False, "error": "未找到 .orig 原版备份"}, 400)

        if path == "/api/save_camera":
            req = json.loads(body.decode("utf-8"))
            vid = req["vid"]
            scale = float(req["scale"])
            ox = int(req["x"])
            oy = int(req["y"])
            mi_p = os.path.join(CLIENT_FILES, "asset", "character", "model_info.json")
            mi = json.load(open(mi_p, "r", encoding="utf-8"))
            entry = mi.setdefault(vid, {})
            entry["home"] = {"position": {"x": ox, "y": oy}, "scale": scale, "flip": False}
            open(mi_p, "w", encoding="utf-8").write(json.dumps(mi, ensure_ascii=False, separators=(",", ":")))
            MODEL_INFO[vid] = entry
            return self._send_json({"ok": True})

        self.send_error(404)

    def _stage_candidate_image(self, item_id, im_rgba):
        parts = item_id.split(":")
        kind = parts[0]
        if kind == "char":
            vid = parts[1]
            target_pck = os.path.join(CLIENT_FILES, "asset", "character", f"{vid}.pck")
            pck_bytes = build_bespoke_character_pck_bytes(target_pck, im_rgba)
            cand_p = os.path.join(CAND_DIR, f"char_{vid}.pck")
            open(cand_p, "wb").write(pck_bytes)
            return self._send_json({"ok": True, "cand": True})
        elif kind == "puppet":
            pfx, sl = parts[1], int(parts[2])
            cut = cutout_white_bg_pil(im_rgba)
            out = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
            sc = min(458 / max(1, cut.width), 458 / max(1, cut.height))
            nw, nh = max(1, int(cut.width * sc)), max(1, int(cut.height * sc))
            out.alpha_composite(cut.resize((nw, nh), Image.Resampling.LANCZOS), ((512 - nw) // 2, 512 - nh - 16))
            cand_p = os.path.join(CAND_DIR, f"puppet_{pfx}_{sl}.png")
            out.save(cand_p, "PNG", optimize=True)
            return self._send_json({"ok": True, "cand": True})
        elif kind == "carta":
            pfx, sl = parts[1], int(parts[2])
            base_p = os.path.join(CLIENT_FILES, "asset", "soul_carta", f"{pfx}.pck")
            _, ents = read_pck_entries(base_p)
            orig_sz = Image.open(io.BytesIO(ents[sl]["data"])).size
            out = im_rgba.convert("RGB").resize(orig_sz, Image.Resampling.LANCZOS)
            cand_p = os.path.join(CAND_DIR, f"carta_{pfx}_{sl}.png")
            out.save(cand_p, "PNG", optimize=True)
            return self._send_json({"ok": True, "cand": True})
        return self._send_json({"ok": False, "error": "Unsupported item type"}, 400)

    def _apply_candidate(self, item_id):
        parts = item_id.split(":")
        kind = parts[0]
        if kind == "char":
            vid = parts[1]
            cand_p = os.path.join(CAND_DIR, f"char_{vid}.pck")
            dst_p = os.path.join(CLIENT_FILES, "asset", "character", f"{vid}.pck")
            if not os.path.exists(dst_p + ".orig"):
                shutil.copy2(dst_p, dst_p + ".orig")
            shutil.copy2(cand_p, dst_p)
            return [f"asset/character/{vid}.pck"]
        elif kind in ("puppet", "carta"):
            pfx, sl = parts[1], int(parts[2])
            cand_p = os.path.join(CAND_DIR, f"{kind}_{pfx}_{sl}.png")
            subdir = "image_puppet" if kind == "puppet" else "soul_carta"
            dst_p = os.path.join(CLIENT_FILES, "asset", subdir, f"{pfx}.pck")
            if not os.path.exists(dst_p + ".orig"):
                shutil.copy2(dst_p, dst_p + ".orig")
            head8, ents = read_pck_entries(dst_p)
            ents[sl]["data"] = open(cand_p, "rb").read()
            tmp_p = dst_p + ".tmp"
            open(tmp_p, "wb").write(pack_pck_uncompressed(head8, ents))
            os.replace(tmp_p, dst_p)
            written = [f"asset/{subdir}/{pfx}.pck"]
            # Also sync 128x128 icon in asset/icon/item/{pfx}.pck!
            ic_p = os.path.join(CLIENT_FILES, "asset", "icon", "item", f"{pfx}.pck")
            if os.path.exists(ic_p):
                ih, ients = read_pck_entries(ic_p)
                if sl < len(ients):
                    if not os.path.exists(ic_p + ".orig"):
                        shutil.copy2(ic_p, ic_p + ".orig")
                    im_c = Image.open(cand_p).convert("RGBA")
                    ic_128 = im_c.resize((128, 128), Image.Resampling.LANCZOS)
                    b128 = io.BytesIO(); ic_128.save(b128, "PNG", optimize=True)
                    ients[sl]["data"] = b128.getvalue()
                    open(ic_p, "wb").write(pack_pck_uncompressed(ih, ients))
                    written.append(f"asset/icon/item/{pfx}.pck")
            return written
        raise ValueError(item_id)

    def _serve_live2d_asset(self, ver, vid, asset_name):
        base_p = os.path.join(CLIENT_FILES, "asset", "character", f"{vid}.pck")
        if ver == "cand":
            pck_p = os.path.join(CAND_DIR, f"char_{vid}.pck")
        elif ver == "orig":
            pck_p = base_p + ".orig" if os.path.exists(base_p + ".orig") else base_p
        else:
            pck_p = base_p
        if not os.path.exists(pck_p):
            return self.send_error(404)

        _, ents = read_pck_entries(pck_p)
        mocs = [e["data"] for e in ents if e["data"][:3] == b"moc"]
        pngs = [e["data"] for e in ents if e["data"][:4] == b"\x89PNG"]
        mtns = [e["data"] for e in ents if e["data"].startswith(b"# Live2D")]
        phys = None
        for e in ents:
            d = e["data"].lstrip()
            if d.startswith(b"{") and b"physics_hair" in d:
                phys = e["data"]

        if asset_name == "model.json":
            mj = {
                "version": "Sample 1.0.0",
                "model": "character.dat",
                "textures": [f"tex_{i}.png" for i in range(len(pngs))],
                "motions": {
                    "idle": [{"file": f"mtn_{i}.mtn", "fade_in": 200, "fade_out": 200} for i in range(len(mtns))] if mtns else [],
                    "tap_body": [{"file": f"mtn_{i}.mtn", "fade_in": 150, "fade_out": 150} for i in range(len(mtns))] if mtns else [],
                },
            }
            if phys:
                mj["physics"] = "physics.json"
            return self._send_json(mj)
        elif asset_name == "character.dat" and mocs:
            return self._send_bytes(mocs[0], "application/octet-stream")
        elif asset_name == "physics.json" and phys:
            return self._send_bytes(phys, "application/json")
        elif asset_name.startswith("tex_") and asset_name.endswith(".png"):
            idx = int(asset_name[4:-4])
            if 0 <= idx < len(pngs):
                return self._send_bytes(pngs[idx], "image/png")
        elif asset_name.startswith("mtn_") and asset_name.endswith(".mtn"):
            idx = int(asset_name[4:-4])
            if 0 <= idx < len(mtns):
                return self._send_bytes(mtns[idx], "text/plain; charset=utf-8")
        return self.send_error(404)


if __name__ == "__main__":
    pref_port = int(get_cfg("DC_VIEWER_PORT", "18765"))
    print("Initializing Destiny Child Local Model & Gender-Swap Studio...")
    init_catalog_metadata()
    srv = None
    for port in [pref_port] + list(range(18765, 18799)):
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", port), StudioHandler)
            print(f"Studio ready at http://127.0.0.1:{port}", flush=True)
            break
        except OSError:
            continue
    if srv is None:
        srv = ThreadingHTTPServer(("127.0.0.1", 0), StudioHandler)
        print(f"Studio ready at http://127.0.0.1:{srv.server_address[1]}", flush=True)
    srv.serve_forever()
