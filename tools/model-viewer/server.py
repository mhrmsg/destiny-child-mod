import os
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
import base64, binascii, hashlib, io, json, re, shutil, struct, subprocess, sys, time, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import numpy as np
from PIL import Image, ImageDraw

VIEWER_DIR = os.path.dirname(os.path.abspath(__file__))
if VIEWER_DIR not in sys.path:
    sys.path.insert(0, VIEWER_DIR)

from moc_renderer import pack_pck_uncompressed, parse_moc_drawables, read_pck_entries, render_pck_model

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

# Optional Al2d-DC21 multi-part builder hook if present in dc_bespoke_workshop
WORKSHOP_AL2D = os.path.abspath(os.path.join(VIEWER_DIR, "..", "dc_bespoke_workshop", "05_Al2d真多部件动态Live2D工作流"))
if os.path.exists(WORKSHOP_AL2D) and WORKSHOP_AL2D not in sys.path:
    sys.path.insert(0, WORKSHOP_AL2D)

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
# Fast Metadata, Chinese Names & In-Memory PCK Fingerprint/Rig-Tier Cache
# ---------------------------------------------------------------------------
NAMES_MAP = {}          # vid -> Chinese display name
CHAR_OWNER_MAP = {}     # vid -> Base character Chinese name
PUPPET_L2D_MAP = {}     # live2d_vid (xc051_10) -> {"item_idx": ..., "name": ...}
PUPPET_SLOT_NAMES = {}  # "yc0:5" -> Chinese name if mapped
PUPPET_SLOT_META = {}   # "yc0:5" -> full puppet crossref dict
CARTA_SLOT_NAMES = {}   # "pc0:28" -> Chinese name if mapped
CHAR_CROSSREF = {}      # "c051" -> full character/spa/puppet crossref dict
MODEL_INFO = {}

_FILE_SHA_CACHE = {}    # path -> (mtime_ns, size, sha256)
_PCK_DIAG_CACHE = {}    # path -> (mtime_ns, size, diag_dict)


def _fast_sha256(path):
    st = os.stat(path)
    key = (st.st_mtime_ns, st.st_size)
    cached = _FILE_SHA_CACHE.get(path)
    if cached and cached[:2] == key:
        return cached[2]
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(131072)
            if not b:
                break
            h.update(b)
    dig = h.hexdigest()
    _FILE_SHA_CACHE[path] = (st.st_mtime_ns, st.st_size, dig)
    return dig


def _inspect_char_pck_fast(fp, is_modified=False, orig_fp=None):
    st = os.stat(fp)
    key = (st.st_mtime_ns, st.st_size, is_modified, orig_fp or "")
    cached = _PCK_DIAG_CACHE.get(fp)
    if cached and cached[:4] == key:
        return cached[4]
    diag = {"rig_tier": "multipart", "vis_meshes": 12, "mtn_count": 3, "vis_hash": "", "donor_sig": ""}
    try:
        if not is_modified:
            # Zero-decompression TOC header fingerprint (<0.03ms per file!)
            with open(fp, "rb") as f:
                head = f.read(12)
                cnt = struct.unpack("<i", head[8:12])[0] if len(head) == 12 else 0
                toc_raw = f.read(max(0, min(cnt, 64) * 25))
            h = hashlib.md5()
            moc_usz, tex0_usz = 0, 0
            for i in range(min(cnt, 32)):
                off_t = i * 25
                if off_t + 21 <= len(toc_raw):
                    hb_i = toc_raw[off_t : off_t + 8]
                    fl = toc_raw[off_t + 8]
                    usz = struct.unpack_from("<i", toc_raw, off_t + 17)[0]
                    h.update(struct.pack("<bi", fl, usz))
                    if hb_i[:4] == b"\x05\x0e\x00\x25" and usz > 4096:
                        moc_usz = usz
                    elif hb_i[:4] == b"\x66\x0e\x00\x26" and usz > tex0_usz and usz > 4096:
                        tex0_usz = usz
            if moc_usz > 0 and tex0_usz > 0 and moc_usz not in (56992, 14816):
                diag["donor_sig"] = f"{moc_usz}:{tex0_usz}"
            diag["vis_hash"] = h.hexdigest()[:12]
            diag["mtn_count"] = max(1, cnt - 3)
            _PCK_DIAG_CACHE[fp] = (*key, diag)
            return diag

        _, ents = read_pck_entries(fp)
        mocs = [e["data"] for e in ents if e["data"][:3] == b"moc"]
        pngs = [e["data"] for e in ents if e["data"][:4] == b"\x89PNG"]
        mtns = [e["data"] for e in ents if e["data"].startswith(b"# Live2D")]
        has_al2d_tag = any(b"AL2D_DC21" in m for m in mtns) or any(b"AL2D_DC21" in e["data"][:120] for e in ents)
        diag["mtn_count"] = len(mtns)
        if mocs and pngs:
            moc_b = mocs[0]
            max_png_sz = max(len(p) for p in pngs)
            if not has_al2d_tag and len(moc_b) not in (56992, 14816):
                diag["donor_sig"] = f"{len(moc_b)}:{max_png_sz}"
            h = hashlib.md5()
            h.update(struct.pack("<II", len(moc_b), len(pngs[0])))
            h.update(moc_b[:1024])
            h.update(pngs[0][:8192])
            diag["vis_hash"] = h.hexdigest()[:12]

            # Check if 100% NativeRig v3 (byte-identical original .moc skeleton + native .mtn!)
            is_native_moc = False
            check_orig = orig_fp if orig_fp else (fp + ".orig")
            if os.path.exists(check_orig):
                try:
                    _, oents = read_pck_entries(check_orig)
                    omocs = [oe["data"] for oe in oents if oe["data"][:3] == b"moc"]
                    if omocs and omocs[0][:256] == moc_b[:256]:
                        is_native_moc = True
                except Exception:
                    pass

            if is_native_moc:
                dr = parse_moc_drawables(moc_b, len(pngs))
                diag["vis_meshes"] = max(len(dr), 1)
                diag["rig_tier"] = "nativerig_v3"
            elif len(moc_b) == 14816 and b"B_PSD.08\x33\x08" in moc_b and not has_al2d_tag:
                diag["rig_tier"] = "legacy_single"
                diag["vis_meshes"] = 1
            else:
                dr = parse_moc_drawables(moc_b, len(pngs))
                vis = [d for d in dr if (d["opacity"] > 0.02 or d["name"].startswith("D_V6_")) and any(
                    d["tris"][t] != d["tris"][t + 1] and d["tris"][t + 1] != d["tris"][t + 2]
                    for t in range(0, len(d["tris"]), 3)
                )]
                diag["vis_meshes"] = len(vis)
                has_v6_tag = any(b"AL2D_DC21_V6" in m[:180] for m in mtns)
                if has_v6_tag:
                    diag["rig_tier"] = "multipart_v6"
                elif has_al2d_tag:
                    diag["rig_tier"] = "al2d_dc21"
                elif len(vis) >= 4:
                    diag["rig_tier"] = "multipart"
                else:
                    diag["rig_tier"] = "legacy_single"
    except Exception:
        pass
    _PCK_DIAG_CACHE[fp] = (*key, diag)
    return diag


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
                            loc_kv[parts[0].strip()] = parts[1].strip().lstrip("_")
                    elif "=" in ln:
                        k, v = ln.split("=", 1)
                        loc_kv[k.strip()] = v.strip().strip('"')
        except Exception as e:
            print("[WARN] locale.pck parse:", e)

    char_data = _load_sav_json("store_char_data.sav")
    skin_data = _load_sav_json("store_character_skin_data.sav")
    costume_data = _load_sav_json("store_character_costume_data.sav")
    item_data = _load_sav_json("store_item_data.sav")
    puppet_data = _load_sav_json("store_puppet_data.sav")

    char_names_by_idx = {}
    for cidx, cobj in char_data.items():
        if isinstance(cobj, dict):
            nm = loc_kv.get(str(cidx)) or cobj.get("name", "")
            char_names_by_idx[str(cidx)] = nm

    for cidx, slist in skin_data.items():
        base_nm = char_names_by_idx.get(str(cidx), "")
        if isinstance(slist, list):
            for grp in slist:
                vals = grp.values() if isinstance(grp, dict) else (grp if isinstance(grp, list) else [])
                for row in vals:
                    if isinstance(row, dict) and row.get("view_idx"):
                        vid = row["view_idx"]
                        CHAR_OWNER_MAP[vid] = base_nm
                        NAMES_MAP[vid] = loc_kv.get(vid) or base_nm or vid

    for k, row in costume_data.items():
        if isinstance(row, dict) and row.get("view_idx"):
            vid = row["view_idx"]
            cn = loc_kv.get(str(k)) or loc_kv.get(vid) or row.get("name", "")
            owner = CHAR_OWNER_MAP.get(vid, "")
            if cn:
                NAMES_MAP[vid] = f"{cn} ({owner})" if (owner and owner not in cn) else cn

    # Map Live2D Puppets (xc*_10 / xm*_10) from store_puppet_data.sav!
    for pidx, prow in puppet_data.items():
        if not isinstance(prow, dict):
            continue
        lvid = str(prow.get("live2d_vid", "0"))
        p_cn = loc_kv.get(str(pidx)) or prow.get("name", str(pidx))
        if lvid and lvid != "0":
            PUPPET_L2D_MAP[lvid] = {"item_idx": str(pidx), "name": p_cn}
            NAMES_MAP[lvid] = f"{p_cn} [动态Live2D人偶]"

    for iidx, row in item_data.items():
        if isinstance(row, dict) and row.get("view_idx"):
            vid = row["view_idx"]
            nm = loc_kv.get(str(iidx)) or row.get("name", vid)
            if vid.startswith("ig"):
                NAMES_MAP[vid] = nm

    # Load full Character <-> Spa <-> Puppet <-> Carta cross-reference table
    crossref_p = os.path.abspath(
        os.path.join(VIEWER_DIR, "..", "dc_bespoke_workshop", "06_全角色对应温泉与人偶全追踪映射表.json")
    )
    if os.path.exists(crossref_p):
        try:
            xref = json.load(open(crossref_p, "r", encoding="utf-8"))
            CHAR_CROSSREF.clear()
            CHAR_CROSSREF.update(xref.get("characters", {}))
            PUPPET_SLOT_META.clear()
            PUPPET_SLOT_META.update(xref.get("puppet_slots", {}))
            for skey, pinfo in PUPPET_SLOT_META.items():
                PUPPET_SLOT_NAMES[skey] = f"{pinfo['name_cn']} ({pinfo['static_vid']} · {pinfo['base_char']})"
            for ckey, cinfo in xref.get("carta_slots", {}).items():
                CARTA_SLOT_NAMES[ckey] = f"{cinfo['name_cn']} ({cinfo['carta_vid']})"
            for bc, ch in CHAR_CROSSREF.items():
                base_cn = ch.get("name_cn", bc).lstrip("_")
                for sk in ch.get("skins", []):
                    svid = sk.get("vid")
                    scn = sk.get("name_cn", "").lstrip("_")
                    if svid and scn:
                        NAMES_MAP[svid] = scn
                for sp in ch.get("spa", []):
                    sv = sp.get("spa_vid")
                    if sv:
                        NAMES_MAP[sv] = f"♨️ 温泉_{base_cn} ({sv})"
                for cb in ch.get("battle_chibis", []):
                    cv = cb.get("vid")
                    if cv and cv not in NAMES_MAP:
                        NAMES_MAP[cv] = f"战斗小人_{base_cn} ({cv})"
        except Exception as e:
            print("[WARN] crossref load failed:", e)


def get_related_assets(item_id):
    base_char = None
    if item_id.startswith("puppet:"):
        skey = ":".join(item_id.split(":")[1:])
        base_char = PUPPET_SLOT_META.get(skey, {}).get("base_char")
    elif item_id.startswith("char:"):
        vid = item_id.split(":", 1)[1]
        if re.match(r"^[sx][cm]\d{3}_", vid):
            base_char = vid[1:].split("_")[0]
        elif re.match(r"^[cm]\d{3}_", vid):
            base_char = vid.split("_")[0]

    if not base_char or base_char not in CHAR_CROSSREF:
        return None

    ch = CHAR_CROSSREF[base_char]
    rel = []

    def _pck_mod(v):
        fp = os.path.join(CLIENT_FILES, "asset", "character", f"{v}.pck")
        op = fp + ".orig"
        if not os.path.exists(fp):
            return None, False, False
        mod = os.path.exists(op) and ((os.path.getsize(fp) != os.path.getsize(op)) or (_fast_sha256(fp) != _fast_sha256(op)))
        cand = os.path.exists(os.path.join(CAND_DIR, f"char_{v}.pck"))
        return fp, mod, cand

    for sk in ch.get("skins", []):
        v = sk["vid"]
        fp, mod, cand = _pck_mod(v)
        if fp:
            rel.append({
                "id": f"char:{v}",
                "group": "skin",
                "badge": "立绘皮肤",
                "label": f"{v} {sk.get('name_cn','').lstrip('_')}".strip(),
                "modified": mod,
                "has_candidate": cand,
            })

    for sp in ch.get("spa", []):
        sv = sp["spa_vid"]
        fp, mod, cand = _pck_mod(sv)
        if fp:
            rel.append({
                "id": f"char:{sv}",
                "group": "spa",
                "badge": "♨️温泉",
                "label": f"{sv} ({sp.get('spa_icon_slot','').split('/')[-1] or '温泉'})",
                "modified": mod,
                "has_candidate": cand,
            })

    for p in ch.get("puppets", []):
        lv = p.get("live2d_vid")
        if lv:
            fp, mod, cand = _pck_mod(lv)
            if fp:
                rel.append({
                    "id": f"char:{lv}",
                    "group": "puppet_l2d",
                    "badge": "🧸动态人偶",
                    "label": f"{lv} {p['name_cn']}",
                    "modified": mod,
                    "has_candidate": cand,
                })
        skey = p["slot_key"]
        pfx, si_s = skey.split(":")
        si = int(si_s)
        pfp = os.path.join(CLIENT_FILES, "asset", "image_puppet", f"{pfx}.pck")
        pop = pfp + ".orig"
        pmod = p.get("static_modified", False)
        if os.path.exists(pfp) and os.path.exists(pop):
            try:
                _, ce = read_pck_entries(pfp)
                _, oe = read_pck_entries(pop)
                if si < len(ce) and si < len(oe):
                    pmod = ce[si]["data"] != oe[si]["data"]
            except Exception:
                pass
        rel.append({
            "id": f"puppet:{skey}",
            "group": "puppet_png",
            "badge": "🖼️图鉴人偶",
            "label": f"{pfx}[{si}] {p['name_cn']} ({p['static_vid']})",
            "modified": pmod,
            "has_candidate": os.path.exists(os.path.join(CAND_DIR, f"puppet_{pfx}_{si}.png")),
        })

    for cb in ch.get("battle_chibis", []):
        cv = cb["vid"]
        fp, mod, cand = _pck_mod(cv)
        if fp:
            rel.append({
                "id": f"char:{cv}",
                "group": "chibi",
                "badge": "⚔️战斗小人",
                "label": cv,
                "modified": mod,
                "has_candidate": cand,
            })

    return {
        "base_char": base_char,
        "name_cn": ch.get("name_cn", base_char).lstrip("_"),
        "role_tag": ch.get("role_tag", ""),
        "has_spa": any(x["group"] == "spa" for x in rel),
        "has_puppet": any(x["group"].startswith("puppet") for x in rel),
        "skin_vids": [sk["vid"] for sk in ch.get("skins", [])],
        "spa_vids": [sp["spa_vid"] for sp in ch.get("spa", []) if sp.get("pck_exists")],
        "items": rel,
    }


_PORTRAIT_SLOT_CACHE = {}  # "c0" -> {vid: slot_idx}


def get_character_icon_png(kind, vid, ver="cur"):
    if kind == "spa":
        # sc007_01 -> sc0
        pfx = vid[:3]
        if pfx not in _PORTRAIT_SLOT_CACHE:
            vids = set()
            for ch in CHAR_CROSSREF.values():
                for sp in ch.get("spa", []):
                    sv = sp.get("spa_vid", "")
                    if sv.startswith(pfx):
                        vids.add(sv)
            _PORTRAIT_SLOT_CACHE[pfx] = {v: i for i, v in enumerate(sorted(vids))}
        sl = _PORTRAIT_SLOT_CACHE[pfx].get(vid)
        if sl is None:
            return None
        p = os.path.join(CLIENT_FILES, "asset", "icon", "spa", f"{pfx}.pck")
    else:
        # c007_01 -> c0
        pfx = vid[:2]
        ckey = f"port_{pfx}"
        if ckey not in _PORTRAIT_SLOT_CACHE:
            vids = set()
            cdir = os.path.join(CLIENT_FILES, "asset", "character")
            for fn in os.listdir(cdir):
                if fn.startswith(pfx) and fn.endswith(".pck") and re.match(r"^[cm]\d{3}_\d{2}\.pck$", fn):
                    vids.add(fn[:-4])
            for tbl_name in ("store_character_skin_data.sav", "store_character_costume_data.sav"):
                tbl = _load_sav_json(tbl_name)
                txt = json.dumps(tbl)
                for m in re.finditer(rf'"{pfx}\d{{2}}_\d{{2}}"', txt):
                    vids.add(m.group(0).strip('"'))
            _PORTRAIT_SLOT_CACHE[ckey] = {v: i for i, v in enumerate(sorted(vids))}
        sl = _PORTRAIT_SLOT_CACHE[ckey].get(vid)
        if sl is None:
            return None
        sub = "portrait_battle" if kind == "battle" else "portrait"
        p = os.path.join(CLIENT_FILES, "asset", "icon", sub, f"{pfx}.pck")

    if ver == "orig" and os.path.exists(p + ".orig"):
        p = p + ".orig"
    if not os.path.exists(p):
        return None
    _, ents = read_pck_entries(p)
    if 0 <= sl < len(ents):
        return ents[sl]["data"]
    return None


def _classify_char_sub(vid):
    if vid in PUPPET_L2D_MAP or re.match(r"^x[cm]\d+_1\d$", vid):
        return "puppet_l2d", "动态人偶(xc*_10)"
    if vid.startswith(("c000", "c444")):
        return "mc", "唯一男主"
    if vid.startswith("c"):
        suf = vid.split("_")[1] if "_" in vid else ""
        if suf == "00":
            return "pactmaker", "契约者皮(_00)"
        elif suf in ("01", "02"):
            return "child_base", "天子原皮(_01/_02)"
        elif suf.isdigit() and int(suf) >= 87:
            return "boss_alt", "Boss异画(_87+)"
        else:
            return "skin_custom", "专属皮肤(_10+)"
    if vid.startswith(("n", "v")):
        return "npc", "剧情NPC"
    if vid.startswith("m"):
        return "monster", "魔物/Boss"
    if vid.startswith(("sc", "sm")):
        return "spa", "温泉Live2D"
    if vid.startswith(("xc", "xm")):
        return "chibi", "战斗Q版(xc/xm)"
    if vid.startswith("ig"):
        return "carta_l2d", "动态灵魂宪章"
    return "npc", "其他角色"


def build_catalog():
    tracker = load_tracker()
    items = []
    vis_hash_counts = {}
    orig_c_hash_owner = {}  # orig vis_hash -> (vid, name)
    char_entries_tmp = []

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

            # Accurate SHA-256 content comparison (cached by mtime+size) — reverted files NEVER falsely show modified!
            is_modified = False
            if has_orig:
                is_modified = (sz != os.path.getsize(orig_p)) or (_fast_sha256(fp) != _fast_sha256(orig_p))

            cand_p = os.path.join(CAND_DIR, f"char_{vid}.pck")
            has_cand = os.path.exists(cand_p)
            diag_fp = cand_p if has_cand else fp
            diag = _inspect_char_pck_fast(
                diag_fp,
                is_modified=(True if has_cand else is_modified),
                orig_fp=(orig_p if has_orig else None),
            )
            vh = diag["vis_hash"]
            if vh:
                base_c = vid.split("_")[0]
                vis_hash_counts.setdefault(vh, set()).add(base_c)

            # Also record original unmodified cXXX/scXXX/xcXXX donor_sig so donor-swapped mXXX models display their exact source!
            if vid.startswith(("c", "sc", "xc", "ig")) and not vid.endswith(("_87", "_88", "_89")):
                orig_diag = _inspect_char_pck_fast(orig_p if has_orig else fp, is_modified=False)
                osig = orig_diag.get("donor_sig", "")
                if osig and osig not in orig_c_hash_owner:
                    orig_c_hash_owner[osig] = (vid, NAMES_MAP.get(vid, vid))

            sub_cat, sub_tag = _classify_char_sub(vid)
            cat_map = {
                "mc": "child", "child_base": "child", "pactmaker": "child",
                "skin_custom": "child", "boss_alt": "child",
                "puppet_l2d": "puppet", "npc": "npc", "monster": "monster",
                "spa": "spa_chibi", "chibi": "spa_chibi", "carta_l2d": "carta",
            }
            cat = cat_map.get(sub_cat, "npc")
            t_state = tracker.get(f"char:{vid}", {}).get("status", "unreviewed")

            char_entries_tmp.append({
                "id": f"char:{vid}",
                "vid": vid,
                "name": NAMES_MAP.get(vid, vid),
                "category": cat,
                "sub_cat": sub_cat,
                "sub_tag": sub_tag,
                "kind": "live2d",
                "rig_tier": diag["rig_tier"],
                "vis_meshes": diag["vis_meshes"],
                "mtn_count": diag["mtn_count"],
                "vis_hash": vh,
                "donor_sig": diag.get("donor_sig", ""),
                "rel_path": f"asset/character/{fn}",
                "has_orig": has_orig,
                "modified": is_modified,
                "size_kb": round(sz / 1024, 1),
                "review_status": t_state,
                "has_candidate": has_cand,
            })

    for ce in char_entries_tmp:
        vh = ce.pop("vis_hash", "")
        dsig = ce.pop("donor_sig", "")
        ce["dup_chars"] = len(vis_hash_counts.get(vh, ())) if vh else 1
        if ce["modified"] and dsig and dsig in orig_c_hash_owner and orig_c_hash_owner[dsig][0].split("_")[0] != ce["vid"].split("_")[0]:
            ce["donor_vid"], ce["donor_name"] = orig_c_hash_owner[dsig]
        items.append(ce)

    # 2. Static Puppets (yc0..yc4, ym0..ym2)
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
                "name": PUPPET_SLOT_NAMES.get(f"{pfx}:{si}", f"图鉴人偶 {pfx}[{si}]"),
                "category": "puppet",
                "sub_cat": "puppet_png",
                "sub_tag": "已改Q版人偶" if mod else "图鉴人偶PNG",
                "kind": "slot_png",
                "rig_tier": "static",
                "vis_meshes": 0,
                "mtn_count": 0,
                "dup_chars": 1,
                "rel_path": f"asset/image_puppet/{pfx}.pck#{si}",
                "has_orig": bool(orig_e and si < len(orig_e)),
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
                "name": CARTA_SLOT_NAMES.get(f"{pfx}:{si}", f"灵魂宪章 {pfx}[{si}]"),
                "category": "carta",
                "sub_cat": "carta_png",
                "sub_tag": "已改宪章" if mod else "原版宪章",
                "kind": "slot_png",
                "rig_tier": "static",
                "vis_meshes": 0,
                "mtn_count": 0,
                "dup_chars": 1,
                "rel_path": f"asset/soul_carta/{pfx}.pck#{si}",
                "has_orig": bool(orig_e and si < len(orig_e)),
                "modified": mod,
                "size_kb": round(len(ce["data"]) / 1024, 1),
                "review_status": tracker.get(cid, {}).get("status", "unreviewed"),
                "has_candidate": os.path.exists(os.path.join(CAND_DIR, f"carta_{pfx}_{si}.png")),
            })

    return items


# ---------------------------------------------------------------------------
# Cutout & Multi-Part Live2D Rig Builder Hook
# ---------------------------------------------------------------------------
def cutout_white_bg_pil(im_rgba):
    arr = np.array(im_rgba.convert("RGBA"))
    r, g, b, a = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2], arr[:, :, 3]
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
    """Uses SeamlessDC21 v4 Un-Tearable C^2 Continuous Live2D Engine (0% splitting, 0% black lines, 0% edge clipping)."""
    vid = os.path.basename(target_pck_path).replace(".pck", "")
    is_chibi = vid.startswith(("xc", "xm"))
    is_spa = vid.startswith(("sc", "sm"))
    try:
        import seamless_dc21_v4 as s4
        import batch_nativerig_v3_families as bn
        orig_p = target_pck_path + ".orig" if os.path.exists(target_pck_path + ".orig") else target_pck_path
        rig_json_p = os.path.join(CACHE_DIR, f"cubism21_v31_{vid}.json")
        if not os.path.exists(rig_json_p):
            ext = bn.Cubism21BatchExtractor(cache_dir=CACHE_DIR)
            try:
                ext.extract(vid)
            finally:
                ext.close()
        rig = json.load(open(rig_json_p, encoding="utf-8"))
        _, oents = read_pck_entries(orig_p)
        orig_pngs = [Image.open(io.BytesIO(e["data"])).convert("RGBA") for e in oents if e["data"][:4] == b"\x89PNG"]
        orig_world, _ = bn.build_visibility_zbuffer(rig, orig_pngs)
        _, mapping = bn.make_padded_crop_1024(orig_world, margin_frac=0.088)
        im_rgba = fullbody_im.convert("RGBA")
        arr_chk = np.array(im_rgba)
        has_transparency = bool(np.any(arr_chk[:, :, 3] < 200))
        if im_rgba.size == (1024, 1024) and not has_transparency:
            w_clean = s4.cutout_v4_with_vfx_unmix(im_rgba, orig_world, mapping)
        else:
            cut = im_rgba if has_transparency else cutout_white_bg_pil(im_rgba)
            bb = cut.getbbox()
            if bb:
                cut = cut.crop(bb)
            cw_o, ch_o = orig_world.size
            obb = orig_world.getbbox() or (0, 0, cw_o, ch_o)
            ow, oh = max(32, obb[2] - obb[0]), max(32, obb[3] - obb[1])
            sc_fit = min(ow / max(1, cut.width), oh / max(1, cut.height))
            nw, nh = max(8, int(round(cut.width * sc_fit))), max(8, int(round(cut.height * sc_fit)))
            resized = Image.fromarray(s4.clean_bleed_low_alpha(np.array(cut.resize((nw, nh), Image.Resampling.LANCZOS)), radius=5), mode="RGBA")
            w_clean = Image.new("RGBA", (cw_o, ch_o), (0, 0, 0, 0))
            px = obb[0] + (ow - nw) // 2
            py = obb[3] - nh
            w_clean.paste(resized, (max(0, px), max(0, py)), resized)
        import orig_motion_rig_v5 as v5
        n_mtn_v = sum(1 for e in oents if e["data"].lstrip().startswith((b"# Live2D", b"$fps=")))
        tl_ext = v5.OrigTimelineExtractor(cache_dir=os.path.join(CACHE_DIR, "timeline_v5"))
        try:
            tl_meta, tl_npz = tl_ext.extract(vid, n_mtn_slots=max(1, n_mtn_v), rig_v31=rig)
        finally:
            tl_ext.close()
        return v5.build_orig_motion_v5_pck(orig_p, w_clean, tl_meta, tl_npz, CLIENT_FILES, is_spa=is_spa, is_chibi=is_chibi)
    except Exception as e:
        print(f"[WARN] OrigMotionRig v5 builder fallback ({e})")

    # Spotless culled fallback if Al2d-DC21 module is still being initialized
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

    moc_ba = bytearray(orig_moc)
    # Degenerate-triangle GPU cull on secondary meshes D_PSD.01..05
    pat_m = re.compile(rb"\x00\x00([\x00-\x07][\x00-\xff])\x00\x00([\x00-\x07][\x00-\xff])\x19")
    for mm in pat_m.finditer(orig_moc):
        nv_off = mm.start()
        hdr = orig_moc[max(0, nv_off - 240):nv_off - 4]
        nms = [s.group().decode("ascii", "ignore") for s in re.finditer(rb"D_[A-Za-z0-9_.\-]+", hdr)]
        mname = nms[-1] if nms else ""
        if mname and not mname.startswith("D_PSD.00"):
            nt = struct.unpack(">H", mm.group(2))[0]
            p = mm.end()
            val = 0
            while True:
                b0 = orig_moc[p]; p += 1
                val = (val << 7) | (b0 & 0x7F)
                if not (b0 & 0x80): break
            if val == nt * 3:
                moc_ba[p:p + val * 4] = b"\x00" * (val * 4)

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

    tex_buf = io.BytesIO(); tex_im.save(tex_buf, "PNG", optimize=True)
    tiny_buf = io.BytesIO(); Image.new("RGBA", (4, 4), (0, 0, 0, 0)).save(tiny_buf, "PNG")
    src_p = target_pck_path + ".orig" if os.path.exists(target_pck_path + ".orig") else target_pck_path
    head8, t_ents = read_pck_entries(src_p)
    new_ents, seen_png = [], False
    for e in t_ents:
        d, hb = e["data"], e["hash_bytes"]
        plen = (struct.unpack("<I", hb[:4])[0] >> 24) & 0xFF
        if d[:3] == b"moc":
            new_ents.append({"hash_bytes": hb, "data": bytes(moc_ba)})
        elif d[:4] == b"\x89PNG":
            new_ents.append({"hash_bytes": hb, "data": tex_buf.getvalue() if not seen_png else tiny_buf.getvalue()})
            seen_png = True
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
# Rendering & Revert Helpers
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
        buf = io.BytesIO(); im.save(buf, "PNG")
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


def revert_single_item(item_id):
    """Restores char:, puppet:, or carta: item to exact original and ensures modified=False immediately!"""
    parts = item_id.split(":")
    kind = parts[0]
    written_rels = []

    if kind == "char":
        vid = parts[1]
        p = os.path.join(CLIENT_FILES, "asset", "character", f"{vid}.pck")
        orig_p = p + ".orig"
        cand_p = os.path.join(CAND_DIR, f"char_{vid}.pck")
        if os.path.exists(cand_p):
            os.remove(cand_p)
        if not os.path.exists(orig_p):
            raise FileNotFoundError(f"{vid}.pck 当前已是原版（无 .orig 备份）")
        shutil.copy2(orig_p, p)
        os.remove(orig_p)
        _FILE_SHA_CACHE.pop(p, None)
        _PCK_DIAG_CACHE.pop(p, None)
        written_rels.append(f"asset/character/{vid}.pck")
        # Also auto-restore matching portrait / battle_portrait / spa icon slot from .orig!
        if re.match(r"^[cm]\d{3}_\d{2}$", vid):
            pfx_i = vid[:2]
            get_character_icon_png("portrait", vid, ver="cur")  # ensure _PORTRAIT_SLOT_CACHE populated
            sl_i = _PORTRAIT_SLOT_CACHE.get(f"port_{pfx_i}", {}).get(vid)
            if sl_i is not None:
                for sub_i in ("portrait", "portrait_battle"):
                    ip = os.path.join(CLIENT_FILES, "asset", "icon", sub_i, f"{pfx_i}.pck")
                    if os.path.exists(ip) and os.path.exists(ip + ".orig"):
                        ih8, ients = read_pck_entries(ip)
                        _, ioents = read_pck_entries(ip + ".orig")
                        if sl_i < len(ients) and sl_i < len(ioents) and ients[sl_i]["data"] != ioents[sl_i]["data"]:
                            ients[sl_i]["data"] = ioents[sl_i]["data"]
                            open(ip + ".tmp", "wb").write(pack_pck_uncompressed(ih8, ients))
                            os.replace(ip + ".tmp", ip)
                            written_rels.append(f"asset/icon/{sub_i}/{pfx_i}.pck")
        elif re.match(r"^s[cm]\d{3}_\d{2}$", vid):
            spfx_i = vid[:3]
            get_character_icon_png("spa", vid, ver="cur")
            sl_i = _PORTRAIT_SLOT_CACHE.get(spfx_i, {}).get(vid)
            ip = os.path.join(CLIENT_FILES, "asset", "icon", "spa", f"{spfx_i}.pck")
            if sl_i is not None and os.path.exists(ip) and os.path.exists(ip + ".orig"):
                ih8, ients = read_pck_entries(ip)
                _, ioents = read_pck_entries(ip + ".orig")
                if sl_i < len(ients) and sl_i < len(ioents) and ients[sl_i]["data"] != ioents[sl_i]["data"]:
                    ients[sl_i]["data"] = ioents[sl_i]["data"]
                    open(ip + ".tmp", "wb").write(pack_pck_uncompressed(ih8, ients))
                    os.replace(ip + ".tmp", ip)
                    written_rels.append(f"asset/icon/spa/{spfx_i}.pck")

    elif kind in ("puppet", "carta"):
        pfx, sl = parts[1], int(parts[2])
        subdir = "image_puppet" if kind == "puppet" else "soul_carta"
        cand_p = os.path.join(CAND_DIR, f"{kind}_{pfx}_{sl}.png")
        if os.path.exists(cand_p):
            os.remove(cand_p)
        dst_p = os.path.join(CLIENT_FILES, "asset", subdir, f"{pfx}.pck")
        orig_p = dst_p + ".orig"
        if not os.path.exists(orig_p):
            raise FileNotFoundError(f"{pfx}.pck 当前已是原版（无 .orig 备份）")
        head8, cur_ents = read_pck_entries(dst_p)
        _, orig_ents = read_pck_entries(orig_p)
        if sl >= len(orig_ents):
            raise IndexError(f"Slot {sl} out of range")
        cur_ents[sl]["data"] = orig_ents[sl]["data"]
        tmp_p = dst_p + ".tmp"
        open(tmp_p, "wb").write(pack_pck_uncompressed(head8, cur_ents))
        os.replace(tmp_p, dst_p)
        written_rels.append(f"asset/{subdir}/{pfx}.pck")
        # If all slots now match orig_ents, remove .orig cleanly
        if all(cur_ents[i]["data"] == orig_ents[i]["data"] for i in range(min(len(cur_ents), len(orig_ents)))):
            shutil.copy2(orig_p, dst_p)
            os.remove(orig_p)

        # Also revert corresponding 128x128 item icon if .orig exists
        ic_p = os.path.join(CLIENT_FILES, "asset", "icon", "item", f"{pfx}.pck")
        if os.path.exists(ic_p + ".orig"):
            ih, ients = read_pck_entries(ic_p)
            _, ioents = read_pck_entries(ic_p + ".orig")
            if sl < len(ients) and sl < len(ioents):
                ients[sl]["data"] = ioents[sl]["data"]
                open(ic_p, "wb").write(pack_pck_uncompressed(ih, ients))
                written_rels.append(f"asset/icon/item/{pfx}.pck")

    tr = load_tracker()
    if item_id in tr:
        tr.pop(item_id, None)
        save_tracker(tr)
    return written_rels


_VOICE_MANIFEST_CACHE = {"mtime": 0, "data": {}}


def _get_voice_manifest():
    bak_dir = os.path.join(CLIENT_FILES, "asset", "sound", "voice_orig_backup")
    mp = os.path.join(bak_dir, "converted_manifest.json")
    if not os.path.exists(mp):
        return {}
    st = os.stat(mp)
    if st.st_mtime_ns != _VOICE_MANIFEST_CACHE["mtime"]:
        try:
            _VOICE_MANIFEST_CACHE["data"] = json.load(open(mp, "r", encoding="utf-8")).get("files", {})
            _VOICE_MANIFEST_CACHE["mtime"] = st.st_mtime_ns
        except Exception:
            pass
    return _VOICE_MANIFEST_CACHE["data"]


def list_character_voices(vid):
    voice_dir = os.path.join(CLIENT_FILES, "asset", "sound", "voice")
    bak_dir = os.path.join(CLIENT_FILES, "asset", "sound", "voice_orig_backup")
    if not vid or not os.path.exists(voice_dir):
        return {"ok": True, "vid": vid, "clips": []}

    clean_vid = vid[1:] if vid.startswith(("xc", "xm", "sc")) else vid
    base = clean_vid.split("_")[0]
    manifest = _get_voice_manifest()

    matched = []
    for fn in os.listdir(voice_dir):
        if not fn.endswith(".ogg"):
            continue
        if fn.startswith(clean_vid + "_"):
            matched.append((0, fn))
        elif fn.startswith(base + "_"):
            rest = fn[len(base) + 1 :]
            # Exclude other skin-specific prefixes like c051_12_ when viewing c051_01
            if len(rest) > 3 and rest[:2].isdigit() and rest[2] == "_":
                continue
            matched.append((1, fn))

    prio_keys = ("story1", "story2", "story3", "true1", "true2", "startbt", "skill", "drive", "victory", "boss_long", "spa", "hit_1")
    def _sort_key(pair):
        tier, fn = pair
        pk = next((i for i, k in enumerate(prio_keys) if k in fn), 99)
        return (tier, pk, fn)

    matched.sort(key=_sort_key)
    clips = []
    seen = set()
    for _, fn in matched:
        if fn in seen:
            continue
        seen.add(fn)
        bak_p = os.path.join(bak_dir, fn)
        cur_p = os.path.join(voice_dir, fn)
        has_bak = os.path.exists(bak_p)
        diff_from_bak = has_bak and (os.path.getsize(bak_p) != os.path.getsize(cur_p))
        minfo = manifest.get(fn, {})
        clips.append({
            "fn": fn,
            "label": fn[:-4],
            "has_backup": has_bak,
            "converted": bool(minfo) or diff_from_bak,
            "orig_va": minfo.get("orig_va", ""),
            "orig_f0": minfo.get("orig_f0"),
            "female_voice": minfo.get("female_voice", ""),
            "ko_text": minfo.get("ko_text", ""),
            "zh_text": minfo.get("zh_text", ""),
        })
        if len(clips) >= 24:
            break

    is_mc = base in ("c000", "c444")
    return {
        "ok": True,
        "vid": vid,
        "is_mc": is_mc,
        "converted_count": sum(1 for c in clips if c["converted"]),
        "clips": clips,
    }


def revert_character_voices(vid):
    voice_dir = os.path.join(CLIENT_FILES, "asset", "sound", "voice")
    bak_dir = os.path.join(CLIENT_FILES, "asset", "sound", "voice_orig_backup")
    info = list_character_voices(vid)
    clean_vid = vid[1:] if vid.startswith(("xc", "xm", "sc")) else vid
    base = clean_vid.split("_")[0]
    restored = 0
    if os.path.exists(bak_dir):
        for fn in os.listdir(bak_dir):
            if not fn.endswith(".ogg"):
                continue
            if fn.startswith(clean_vid + "_") or (fn.startswith(base + "_") and not (len(fn) > len(base) + 4 and fn[len(base)+1:len(base)+3].isdigit() and fn[len(base)+3] == "_")):
                shutil.copy2(os.path.join(bak_dir, fn), os.path.join(voice_dir, fn))
                restored += 1
    return restored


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
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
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
            segs = [urllib.parse.unquote(s) for s in path.split("/")[3:]]
            if len(segs) >= 3:
                ver, vid, asset_name = segs[0], segs[1], "/".join(segs[2:])
                mtn_sel = int(qs.get("mtn", ["0"])[0])
                return self._serve_live2d_asset(ver, vid, asset_name, mtn_sel=mtn_sel)

        if path == "/api/catalog":
            items = build_catalog()
            stats = {
                "total": len(items),
                "modified": sum(1 for x in items if x["modified"]),
                "candidates": sum(1 for x in items if x["has_candidate"]),
                "multipart_mod": sum(1 for x in items if x["modified"] and x["rig_tier"] in ("nativerig_v3", "al2d_dc21", "multipart")),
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
                vid = item_id.split(":")[1] if ":" in item_id else item_id
                ver_det = "cand" if (item_id.startswith("char:") and os.path.exists(os.path.join(CAND_DIR, f"char_{vid}.pck"))) else "cur"
                _, meta_cur = get_rendered_png(item_id, ver=ver_det, wire=False)
                mi = MODEL_INFO.get(vid, {}) if item_id.startswith("char:") else {}
                tr = load_tracker().get(item_id, {})
                related = get_related_assets(item_id)
                return self._send_json({"ok": True, "meta": meta_cur, "meta_ver": ver_det, "model_info": mi, "tracker": tr, "related": related})
            except Exception as e:
                return self._send_json({"ok": False, "error": str(e)}, 500)

        if path == "/api/texture":
            item_id = qs.get("id", [""])[0]
            ver = qs.get("ver", ["cur"])[0]
            t_idx = int(qs.get("t", ["0"])[0])
            if item_id.startswith("char:"):
                vid = item_id.split(":")[1]
                bp = os.path.join(CLIENT_FILES, "asset", "character", f"{vid}.pck")
                if ver == "cand":
                    p = os.path.join(CAND_DIR, f"char_{vid}.pck")
                elif ver == "orig":
                    p = bp + ".orig" if os.path.exists(bp + ".orig") else bp
                else:
                    p = bp
                _, ents = read_pck_entries(p)
                pngs = [e["data"] for e in ents if e["data"][:4] == b"\x89PNG"]
                if 0 <= t_idx < len(pngs):
                    return self._send_bytes(pngs[t_idx], "image/png")
            return self._send_json({"error": "Not found"}, 404)

        if path == "/api/char_icon":
            kind = qs.get("kind", ["portrait"])[0]
            vid = qs.get("vid", [""])[0]
            ver = qs.get("ver", ["cur"])[0]
            try:
                raw_png = get_character_icon_png(kind, vid, ver=ver)
                if raw_png:
                    return self._send_bytes(raw_png, "image/png")
            except Exception:
                pass
            return self.send_error(404)

        if path == "/api/voices":
            vid = qs.get("vid", [""])[0]
            return self._send_json(list_character_voices(vid))

        if path == "/api/voice_play":
            fn = os.path.basename(qs.get("fn", [""])[0])
            ver = qs.get("ver", ["cur"])[0]
            if not fn.endswith(".ogg"):
                return self.send_error(400)
            vdir = os.path.join(CLIENT_FILES, "asset", "sound", "voice_orig_backup" if ver == "orig" else "voice")
            fp = os.path.join(vdir, fn)
            if not os.path.exists(fp):
                return self.send_error(404)
            return self._send_bytes(open(fp, "rb").read(), "audio/ogg")

        self.send_error(404)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length) if length > 0 else b"{}"

        if path == "/api/mark_status":
            req = json.loads(body.decode("utf-8"))
            tr = load_tracker()
            if req["status"] == "unreviewed":
                tr.pop(req["id"], None)
            else:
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
                if item_id.startswith("char:") and not req.get("orig_b64"):
                    import batch_nativerig_v3_families as bn
                    vid_g = item_id.split(":")[1]
                    orig_p_g = os.path.join(CLIENT_FILES, "asset", "character", f"{vid_g}.pck.orig")
                    if not os.path.exists(orig_p_g):
                        orig_p_g = os.path.join(CLIENT_FILES, "asset", "character", f"{vid_g}.pck")
                    rig_json_g = os.path.join(CACHE_DIR, f"cubism21_v31_{vid_g}.json")
                    if not os.path.exists(rig_json_g):
                        ext_g = bn.Cubism21BatchExtractor(cache_dir=CACHE_DIR)
                        try:
                            ext_g.extract(vid_g)
                        finally:
                            ext_g.close()
                    rig_g = json.load(open(rig_json_g, encoding="utf-8"))
                    _, oents_g = read_pck_entries(orig_p_g)
                    orig_pngs_g = [Image.open(io.BytesIO(e["data"])).convert("RGBA") for e in oents_g if e["data"][:4] == b"\x89PNG"]
                    orig_world_g, _ = bn.build_visibility_zbuffer(rig_g, orig_pngs_g)
                    canvas, _ = bn.make_padded_crop_1024(orig_world_g, margin_frac=0.088)
                else:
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
                    sc = min(840 / max(1, orig_im.width), 840 / max(1, orig_im.height))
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
                adb_msg = self._sync_adb(rel_written) if push_adb else ""
                return self._send_json({"ok": True, "files": rel_written, "msg": f"已成功写入客户端 {rel_written}{adb_msg}"})
            except Exception as e:
                return self._send_json({"ok": False, "error": str(e)}, 500)

        if path == "/api/apply_all_candidates":
            req = json.loads(body.decode("utf-8"))
            push_adb = bool(req.get("push_adb", False))
            try:
                cand_ids = []
                for fn in sorted(os.listdir(CAND_DIR)):
                    if fn.startswith("char_") and fn.endswith(".pck"):
                        cand_ids.append(f"char:{fn[5:-4]}")
                    elif (fn.startswith("puppet_") or fn.startswith("carta_")) and fn.endswith(".png"):
                        sp = fn[:-4].split("_")
                        if len(sp) >= 3:
                            cand_ids.append(f"{sp[0]}:{sp[1]}:{sp[2]}")
                all_written = []
                for cid in cand_ids:
                    all_written.extend(self._apply_candidate(cid))
                adb_msg = self._sync_adb(all_written) if push_adb else ""
                return self._send_json({
                    "ok": True,
                    "applied_count": len(cand_ids),
                    "msg": f"🚀 已将全部 {len(cand_ids)} 个待审候选模型正式写入客户端！{adb_msg}",
                })
            except Exception as e:
                return self._send_json({"ok": False, "error": str(e)}, 500)

        if path == "/api/revert_voices":
            req = json.loads(body.decode("utf-8"))
            vid = req.get("vid", "")
            cnt = revert_character_voices(vid)
            return self._send_json({"ok": True, "count": cnt, "msg": f"已恢复 {vid} 的 {cnt} 条原版语音备份！"})

        if path == "/api/discard_candidate":
            req = json.loads(body.decode("utf-8"))
            item_id = req["id"]
            parts = item_id.split(":")
            if parts[0] == "char":
                cp = os.path.join(CAND_DIR, f"char_{parts[1]}.pck")
            else:
                cp = os.path.join(CAND_DIR, f"{parts[0]}_{parts[1]}_{parts[2]}.png")
            if os.path.exists(cp):
                os.remove(cp)
            return self._send_json({"ok": True, "msg": "已丢弃暂存候选包"})

        if path == "/api/revert_orig":
            req = json.loads(body.decode("utf-8"))
            item_id = req["id"]
            push_adb = bool(req.get("push_adb", False))
            try:
                written = revert_single_item(item_id)
                adb_msg = self._sync_adb(written) if push_adb else ""
                return self._send_json({"ok": True, "files": written, "msg": f"已彻底恢复原版并清除『已改』状态！{adb_msg}"})
            except Exception as e:
                return self._send_json({"ok": False, "error": str(e)}, 400)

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

    def _sync_adb(self, rel_list):
        if not os.path.exists(ADB_EXE) or not rel_list:
            return ""
        try:
            import tarfile, tempfile
            subprocess.run([ADB_EXE, "connect", "127.0.0.1:16384"], capture_output=True, timeout=5)
            tmp_tar = os.path.join(tempfile.gettempdir(), f"dc_studio_sync_{os.getpid()}.tar")
            with tarfile.open(tmp_tar, "w") as tf:
                for rel in rel_list:
                    lp = os.path.join(CLIENT_FILES, rel.replace("/", os.sep))
                    if os.path.exists(lp):
                        tf.add(lp, arcname=rel.replace("\\", "/"))
            subprocess.run([ADB_EXE, "-s", "127.0.0.1:16384", "push", tmp_tar, "/data/local/tmp/_studio_sync.tar"], capture_output=True, timeout=20)
            subprocess.run(
                [ADB_EXE, "-s", "127.0.0.1:16384", "shell", f"tar --no-same-owner -xf /data/local/tmp/_studio_sync.tar -C {ANDROID_FILES} && rm -f /data/local/tmp/_studio_sync.tar"],
                capture_output=True,
                timeout=25,
            )
            if os.path.exists(tmp_tar):
                os.remove(tmp_tar)
            return "（已同步至模拟器）"
        except Exception:
            return ""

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
            sc = min(476 / max(1, cut.width), 482 / max(1, cut.height))
            nw, nh = max(1, int(cut.width * sc)), max(1, int(cut.height * sc))
            out.alpha_composite(cut.resize((nw, nh), Image.Resampling.LANCZOS), ((512 - nw) // 2, 512 - nh - 12))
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
            os.remove(cand_p)
            _FILE_SHA_CACHE.pop(dst_p, None)
            _PCK_DIAG_CACHE.pop(dst_p, None)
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
            os.remove(cand_p)
            return written
        raise ValueError(item_id)

    def _serve_live2d_asset(self, ver, vid, asset_name, mtn_sel=0):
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
            mt_v = os.stat(pck_p).st_mtime_ns
            ordered_idx = [mtn_sel % len(mtns)] if mtns else []
            is_v5_tl = any(b"AL2D_DC21_V5" in m[:180] or b"AL2D_DC21_V6" in m[:180] for m in mtns)
            fi = 0 if is_v5_tl else 150
            ft = 0 if is_v5_tl else 120
            mj = {
                "version": "Sample 1.0.0",
                "model": f"character.dat?v={mt_v}",
                "textures": [f"tex_{i}.png?v={mt_v}" for i in range(len(pngs))],
                "motions": {
                    "idle": [{"file": f"mtn_{i}.mtn?v={mt_v}", "fade_in": fi, "fade_out": fi} for i in ordered_idx],
                    "tap_body": [{"file": f"mtn_{i}.mtn?v={mt_v}", "fade_in": ft, "fade_out": ft} for i in range(len(mtns))],
                },
            }
            if phys:
                mj["physics"] = f"physics.json?v={mt_v}"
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


def main():
    port = int(get_cfg("DC_VIEWER_PORT", "18765"))
    print(f"[DC Model Studio] Indexing client assets from {CLIENT_FILES} ...")
    init_catalog_metadata()
    srv = ThreadingHTTPServer(("127.0.0.1", port), StudioHandler)
    print(f"[DC Model Studio] Ready -> http://127.0.0.1:{port}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
