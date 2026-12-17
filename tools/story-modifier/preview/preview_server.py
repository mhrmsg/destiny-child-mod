# -*- coding: utf-8 -*-
"""Deliverable 4: Zero-dependency Standalone ML Story & Staging Preview Server.

Strictly read-only against live game files (script.pck, locale.pck, asset/scenario/image/*.png)
and reads sandbox outputs from 02_output/script_ml.pck, 02_output/locale_ml.pck, 01_config/, 03_reports/.
"""
import os
import io
import sys
import json
import argparse
import threading
import webbrowser
from functools import lru_cache
from urllib.parse import urlparse, parse_qs
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "pck-toolkit")))
import pck_io as pack_patch

_MV_DIR = os.environ.get("DC_MODEL_VIEWER_DIR", os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "model-viewer")))
if os.path.isdir(_MV_DIR) and _MV_DIR not in sys.path:
    sys.path.insert(0, _MV_DIR)
try:
    import moc_renderer
except Exception:
    moc_renderer = None

PREVIEW_DIR = os.path.dirname(os.path.abspath(__file__))
SANDBOX_DIR = os.environ.get("DC_STORY_WORKDIR", os.path.dirname(PREVIEW_DIR))
CLIENT_DIR = os.environ.get("DC_CLIENT_DIR", r"d:\code\workspace\gemini\dc_client_files\com.NextFloor.DestinyChild\files")

_BASE_ORIG_SCRIPT = os.path.join(SANDBOX_DIR, "00_orig_baseline", "script_orig.pck")
_CLIENT_ORIG_SCRIPT = os.path.join(CLIENT_DIR, "asset", "scenario", "script.pck.orig")
_CLIENT_CUR_SCRIPT = os.path.join(CLIENT_DIR, "asset", "scenario", "script.pck")
ORIG_SCRIPT_PCK = os.environ.get(
    "DC_ORIG_SCRIPT_PCK",
    _BASE_ORIG_SCRIPT if os.path.isfile(_BASE_ORIG_SCRIPT)
    else (_CLIENT_ORIG_SCRIPT if os.path.isfile(_CLIENT_ORIG_SCRIPT) else _CLIENT_CUR_SCRIPT),
)
_BASE_ML_SCRIPT = os.path.join(SANDBOX_DIR, "02_output", "script_ml.pck")
ML_SCRIPT_PCK = os.environ.get(
    "DC_ML_SCRIPT_PCK",
    _BASE_ML_SCRIPT if os.path.isfile(_BASE_ML_SCRIPT) else _CLIENT_CUR_SCRIPT,
)
BG_IMG_DIR = os.path.join(CLIENT_DIR, "asset", "scenario", "image")
CHAR_DIR = os.path.join(CLIENT_DIR, "asset", "character")
STATIC_DIR = os.path.join(PREVIEW_DIR, "static")
CHAR_CACHE_DIR = os.path.join(PREVIEW_DIR, ".char_cache")
ROLE_DICT_PATH = os.path.join(SANDBOX_DIR, "01_config" if os.path.isdir(os.path.join(SANDBOX_DIR, "01_config")) else "config", "role_ml_dictionary.json")
STAGING_REPORT_PATH = os.path.join(SANDBOX_DIR, "03_reports" if os.path.isdir(os.path.join(SANDBOX_DIR, "03_reports")) else "reports", "staging_changes.json")
LOCALE_DIFF_PATH = os.path.join(SANDBOX_DIR, "03_reports" if os.path.isdir(os.path.join(SANDBOX_DIR, "03_reports")) else "reports", "locale_ml_diffs.json")
_BASE_ML_LOCALE = os.path.join(SANDBOX_DIR, "02_output", "locale_ml.pck")
_CLIENT_CUR_LOCALE = os.path.join(CLIENT_DIR, "locale.pck")
_REPO_PACK_LOCALE = os.path.abspath(os.path.join(PREVIEW_DIR, "..", "..", "..", "assets", "05_packs", "locale.pck"))
LOCALE_ML_PCK = os.environ.get(
    "DC_ML_LOCALE_PCK",
    _BASE_ML_LOCALE if os.path.isfile(_BASE_ML_LOCALE)
    else (_CLIENT_CUR_LOCALE if os.path.isfile(_CLIENT_CUR_LOCALE) else _REPO_PACK_LOCALE),
)
HTML_PATH = os.path.join(PREVIEW_DIR, "preview.html")

L2D_FRAME_HTML = """<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<style>
  html, body { margin: 0; padding: 0; width: 100%; height: 100%; overflow: hidden; background: transparent; display: flex; align-items: flex-end; justify-content: center; }
  #glcanvas { width: 100%; height: 100%; object-fit: contain; pointer-events: none; }
  #fallback { display: none; max-width: 96%; max-height: 96%; object-fit: contain; object-position: center bottom; filter: drop-shadow(0 10px 24px rgba(0,0,0,0.65)); pointer-events: none; }
</style>
</head>
<body>
<canvas id="glcanvas" width="900" height="1150"></canvas>
<img id="fallback" alt="character">
<script src="/static/live2d.min.js"></script>
<script>
const params = new URLSearchParams(location.search);
const ver = params.get('ver') || 'cur';
const vid = params.get('vid') || 'c000_01';
const mtn = params.get('mtn') || '0';
const bust = params.get('_') || Date.now();
const modelUrl = `/api/l2d/${encodeURIComponent(ver)}/${encodeURIComponent(vid)}/model.json?mtn=${encodeURIComponent(mtn)}&_=${encodeURIComponent(bust)}`;
const fallbackUrl = `/char-img/${encodeURIComponent(ver)}/${encodeURIComponent(vid)}.png`;

fetch(modelUrl).then(r => {
  if (!r.ok) throw new Error('no live2d moc');
  const cv = document.getElementById('glcanvas');
  cv.getContext('webgl', { premultipliedAlpha: true, preserveDrawingBuffer: true, alpha: true });
  window.loadlive2d('glcanvas', modelUrl);
}).catch(() => {
  document.getElementById('glcanvas').style.display = 'none';
  const img = document.getElementById('fallback');
  img.src = fallbackUrl;
  img.style.display = 'block';
});
</script>
</body>
</html>
""".encode("utf-8")


@lru_cache(maxsize=64)
def _unpack_l2d_pck(pck_p):
    _, ents = pack_patch.read_pck(pck_p)
    decoded = [pack_patch.decode(e) for e in ents]
    mocs = [d for d in decoded if d[:3] == b"moc"]
    pngs = [d for d in decoded if d[:4] == b"\x89PNG"]
    mtns = [d for d in decoded if d.startswith(b"# Live2D")]
    phys = None
    for d in decoded:
        dl = d.lstrip()
        if dl.startswith(b"{") and b"physics_hair" in dl:
            phys = d
            break
    return {
        "mocs": mocs,
        "pngs": pngs,
        "mtns": mtns,
        "phys": phys,
        "mtime": os.stat(pck_p).st_mtime_ns,
    }


class SandboxDataStore:
    """In-memory read-only store serving original vs ML scripts, locale diffs, roles, and images."""

    def __init__(self):
        print("[Preview] Loading read-only sandbox datasets...")
        _, self.orig_ents = pack_patch.read_pck(ORIG_SCRIPT_PCK)
        _, self.ml_ents = pack_patch.read_pck(ML_SCRIPT_PCK)
        assert len(self.orig_ents) == len(self.ml_ents) == 3754

        with open(ROLE_DICT_PATH, encoding="utf-8") as f:
            rdict = json.load(f)
        self.roles = rdict["roles"]

        with open(STAGING_REPORT_PATH, encoding="utf-8") as f:
            self.staging_report = json.load(f)

        with open(LOCALE_DIFF_PATH, encoding="utf-8") as f:
            self.locale_diffs = json.load(f)

        # Build fast character & speaker name lookup from locale_ml.pck
        _, loc_ents = pack_patch.read_pck(LOCALE_ML_PCK)
        self.speaker_names = {}
        for line in pack_patch.decode(loc_ents[22]).decode("utf-8-sig", errors="replace").splitlines():
            ps = line.split("\t")
            if len(ps) >= 2 and ps[0] and not ps[0].startswith("//"):
                self.speaker_names[ps[0].strip()] = ps[-1].strip()

        self.skin_names = {}
        for line in pack_patch.decode(loc_ents[12]).decode("utf-8-sig", errors="replace").splitlines():
            ps = line.split("\t")
            if len(ps) >= 2 and ps[0].startswith("c"):
                # col 1 is prefix_name like 淘气_弗雷伊
                self.skin_names[ps[0].strip()] = ps[1].strip()

        # Index all 3754 script titles/characters for instant search
        self.script_index = []
        tier_a_map = {it["idx"]: it for it in self.staging_report["tier_a_details"]}
        mod_set = set(self.staging_report.get("modified_indices", []))
        top_b_map = {it["idx"]: it for it in self.staging_report.get("top_tier_b_samples", [])}

        # Cache decoded ML scripts metadata lightly
        for idx, e in enumerate(self.ml_ents):
            txt = pack_patch.decode(e).decode("utf-8-sig", errors="replace")
            chars = []
            first_line = ""
            try:
                doc = json.loads(txt)
                for pdict in doc.values():
                    if not isinstance(pdict, dict):
                        continue
                    for k in sorted(pdict.keys(), key=lambda x: int(x) if x.isdigit() else 999999):
                        a = pdict[k]
                        if not isinstance(a, dict):
                            continue
                        ch = a.get("char", "")
                        if ch and ch not in ("none", "keep") and ch not in chars:
                            chars.append(ch)
                        if not first_line and a.get("type") == "talk":
                            dl = a.get("dialogue", "").strip()
                            if dl and dl != "\u3000":
                                first_line = dl.replace("\\", " ")[:48]
                        if first_line and len(chars) >= 6:
                            break
            except Exception:
                pass
            ta = tier_a_map.get(idx)
            tb = top_b_map.get(idx)
            self.script_index.append({
                "idx": idx,
                "tier": "A" if ta else ("B" if idx in mod_set else "RAW"),
                "modified": idx in mod_set,
                "title": ta["title"] if ta else (first_line or f"Script #{idx}"),
                "category": ta["category"] if ta else ("Tier B 智能升级" if idx in mod_set else "原版一致"),
                "has_branch": bool(ta and ta.get("has_branch")),
                "summary": ta["summary"] if ta else "",
                "changes": ta["changes"] if ta else (tb["changes"] if tb else {}),
                "chars": chars[:6],
                "snippet": first_line,
            })

        # Compact role info map for frontend resolution
        self.role_meta = {}
        for base, info in self.roles.items():
            self.role_meta[base] = {
                "base_id": base,
                "name": info.get("canonical_name", base),
                "role_type": info.get("role_type", "female"),
                "persona": info.get("ml_persona", ""),
                "master_address": info.get("master_address_style", ""),
            }
        # Alias common NPC names for clean badges
        self.speaker_aliases = {
            "CONVENIENCESTOREOWNER": "便利店店长",
            "CintaMani": "如意宝珠",
            "Maestro": "麦伊斯特鲁(大师)",
            "Nephthys_contractor": "权惠英 (内普蒂斯契约者)",
            "Saturn": "塞顿",
            "boss": "漫展工作人员",
            "cain": "凯因",
            "devil1": "参赛恶魔",
            "hero": "主角 (伪装中)",
            "man1": "论坛网友 A",
            "man2": "论坛网友 B",
            "newsflash": "魔王争夺战速报",
            "pal": "闺蜜来电",
            "salus": "萨洛斯",
            "shinhj": "申孝珍 (欧莱雅契约者)",
            "shopassistant": "百货店员",
            "unknown1": "神秘声音",
            "woman": "Master 侍从秘书",
        }
        self.speaker_aliases.update(self.speaker_names)

        # Available background files index (lowercased stem -> exact path)
        self.bg_files = {}
        if os.path.isdir(BG_IMG_DIR):
            for fn in os.listdir(BG_IMG_DIR):
                if fn.lower().endswith((".png", ".jpg", ".webp")):
                    stem = os.path.splitext(fn)[0].lower()
                    self.bg_files[stem] = os.path.join(BG_IMG_DIR, fn)

        # Available Live2D character .pck files index (read-only)
        self.char_pcks = {}
        self.char_by_base = {}
        if os.path.isdir(CHAR_DIR):
            for fn in sorted(os.listdir(CHAR_DIR)):
                if fn.lower().endswith(".pck"):
                    vid = os.path.splitext(fn)[0].lower()
                    fp = os.path.join(CHAR_DIR, fn)
                    self.char_pcks[vid] = fp
                    base = vid.split("_")[0]
                    self.char_by_base.setdefault(base, []).append(vid)
        os.makedirs(CHAR_CACHE_DIR, exist_ok=True)
        self._render_lock = threading.Lock()

        print(f"[Preview] Ready! {len(self.script_index)} scripts, {len(self.bg_files)} bgs, {len(self.char_pcks)} Live2D models.")

    def resolve_char_pck(self, vid, ver="cur", require_moc=False):
        v = (vid or "").strip().lower()
        if not v or v in ("none", "keep"):
            return None, None

        def _pick_fp(cand_vid):
            fp = self.char_pcks.get(cand_vid)
            if not fp:
                return None
            if ver == "orig" and os.path.exists(fp + ".orig"):
                fp = fp + ".orig"
            if require_moc:
                try:
                    pkg = _unpack_l2d_pck(fp)
                    if not pkg["mocs"]:
                        return None
                except Exception:
                    return None
            return fp

        # 1. Exact match first
        if v in self.char_pcks:
            fp = _pick_fp(v)
            if fp:
                return v, fp

        # 2. Same-base fallback (prefers Live2D skins like _10/_02/_01/_00 when require_moc=True)
        base = v.split("_")[0]
        cands = self.char_by_base.get(base, [])
        pref_order = [f"{base}_01", f"{base}_02", f"{base}_10", f"{base}_00", f"{base}_11", f"{base}_12"] + cands
        seen = set()
        for cand in pref_order:
            if cand in seen or cand not in self.char_pcks:
                continue
            seen.add(cand)
            fp = _pick_fp(cand)
            if fp:
                return cand, fp
        return None, None

    def get_char_png_bytes(self, vid, ver="cur"):
        # Always require a Live2D .moc so we NEVER return a raw sliced texture atlas PNG!
        chosen_vid, fp = self.resolve_char_pck(vid, ver, require_moc=True)
        if not fp:
            return None
        cache_name = f"{ver}_{chosen_vid}_{os.stat(fp).st_mtime_ns}.png"
        cache_p = os.path.join(CHAR_CACHE_DIR, cache_name)
        if os.path.exists(cache_p):
            with open(cache_p, "rb") as f:
                return f.read()
        with self._render_lock:
            if os.path.exists(cache_p):
                with open(cache_p, "rb") as f:
                    return f.read()
            png_bytes = None
            if moc_renderer is not None:
                try:
                    im, _ = moc_renderer.render_pck_to_pil(fp, canvas_size=(640, 820), bg_rgba=(0, 0, 0, 0))
                    buf = io.BytesIO()
                    im.save(buf, format="PNG", optimize=True)
                    png_bytes = buf.getvalue()
                except Exception:
                    png_bytes = None
            if png_bytes:
                try:
                    with open(cache_p, "wb") as f:
                        f.write(png_bytes)
                except Exception:
                    pass
            return png_bytes

    def get_bootstrap(self):
        tier_a = [it for it in self.script_index if it["tier"] == "A"]
        tier_b_top_ids = {it["idx"] for it in self.staging_report.get("top_tier_b_samples", [])}
        tier_b_sample = [it for it in self.script_index if it["idx"] in tier_b_top_ids]
        # Fill up to 60 interesting Tier B scripts for browsing
        if len(tier_b_sample) < 60:
            for it in self.script_index:
                if it["tier"] == "B" and it["idx"] not in tier_b_top_ids:
                    tier_b_sample.append(it)
                    if len(tier_b_sample) >= 60:
                        break
        return {
            "stats": {
                "total_scripts": 3754,
                "tier_a_count": len(tier_a),
                "tier_b_count": self.staging_report["tier_b_scripts_modified"],
                "total_modified_scripts": self.staging_report["total_scripts_modified"],
                "global_diff_stats": self.staging_report["global_diff_stats"],
                "locale_stats": self.locale_diffs["table_stats"],
                "locale_total_modified": self.locale_diffs["total_modified_rows"],
                "bg_count": len(self.bg_files),
            },
            "tier_a": tier_a,
            "tier_b_top": tier_b_sample,
            "role_meta": self.role_meta,
            "skin_names": self.skin_names,
            "speaker_aliases": self.speaker_aliases,
        }

    def get_script_pair(self, idx):
        if idx < 0 or idx >= len(self.orig_ents):
            return None
        orig = json.loads(pack_patch.decode(self.orig_ents[idx]).decode("utf-8-sig"))
        ml = json.loads(pack_patch.decode(self.ml_ents[idx]).decode("utf-8-sig"))
        meta = self.script_index[idx]
        return {"idx": idx, "meta": meta, "original": orig, "ml": ml}

    def search_scripts(self, q="", tier="ALL", limit=80):
        ql = q.strip().lower()
        res = []
        for it in self.script_index:
            if tier != "ALL" and it["tier"] != tier:
                continue
            if ql:
                hay = f"{it['idx']} {it['title']} {it['category']} {' '.join(it['chars'])} {it['snippet']}".lower()
                if ql not in hay:
                    # Fallback match by character role name
                    matched_char = False
                    for ch in it["chars"]:
                        base = ch.split("_")[0]
                        rname = self.role_meta.get(base, {}).get("name", "").lower()
                        if ql in rname:
                            matched_char = True
                            break
                    if not matched_char:
                        continue
            res.append(it)
            if len(res) >= limit:
                break
        return res

    def get_locale_diffs(self, table="ALL", q="", limit=200):
        ql = q.strip().lower()
        out = []
        for row in self.locale_diffs.get("diffs", []):
            if table != "ALL" and row["table_name"] != table:
                continue
            if ql:
                hay = f"{row['key']} {row['before']} {row['after']} {row['table_name']}".lower()
                if ql not in hay:
                    continue
            out.append(row)
            if len(out) >= limit:
                break
        return out


STORE = None


class PreviewHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        # Quiet clean request logging
        pass

    def _send_json(self, obj, code=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _send_bytes(self, data, content_type, code=200):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path in ("/", "/index.html", "/preview.html"):
            with open(HTML_PATH, "rb") as f:
                self._send_bytes(f.read(), "text/html; charset=utf-8")
            return

        if path == "/api/bootstrap":
            self._send_json(STORE.get_bootstrap())
            return

        if path == "/api/script":
            try:
                idx = int(qs.get("idx", ["233"])[0])
            except ValueError:
                idx = 233
            res = STORE.get_script_pair(idx)
            if res is None:
                self._send_json({"error": "Invalid index"}, 404)
            else:
                self._send_json(res)
            return

        if path == "/api/search":
            q = qs.get("q", [""])[0]
            tier = qs.get("tier", ["ALL"])[0]
            limit = int(qs.get("limit", ["80"])[0])
            self._send_json({"results": STORE.search_scripts(q, tier, limit)})
            return

        if path == "/api/locale_diffs":
            table = qs.get("table", ["ALL"])[0]
            q = qs.get("q", [""])[0]
            limit = int(qs.get("limit", ["250"])[0])
            self._send_json({"diffs": STORE.get_locale_diffs(table, q, limit)})
            return

        if path == "/static/live2d.min.js":
            js_p = os.path.join(STATIC_DIR, "live2d.min.js")
            if not os.path.exists(js_p):
                js_p = os.path.join(_MV_DIR, "static", "live2d.min.js")
            if os.path.exists(js_p):
                with open(js_p, "rb") as f:
                    self._send_bytes(f.read(), "application/javascript; charset=utf-8", 200)
                return
            self._send_json({"error": "live2d.min.js missing"}, 404)
            return

        if path == "/l2d-frame":
            self._send_bytes(L2D_FRAME_HTML, "text/html; charset=utf-8", 200)
            return

        if path.startswith("/api/l2d/"):
            # /api/l2d/<ver>/<vid>/<asset_name>
            parts = path[len("/api/l2d/"):].split("/", 2)
            if len(parts) != 3:
                self._send_json({"error": "bad l2d path"}, 400)
                return
            ver, vid, asset_name = parts
            chosen_vid, fp = STORE.resolve_char_pck(vid, ver, require_moc=True)
            if not fp:
                self._send_json({"error": f"live2d model not found: {vid}"}, 404)
                return
            try:
                pkg = _unpack_l2d_pck(fp)
            except Exception as ex:
                self._send_json({"error": str(ex)}, 500)
                return
            mocs, pngs, mtns, phys, mt_v = pkg["mocs"], pkg["pngs"], pkg["mtns"], pkg["phys"], pkg["mtime"]
            if asset_name == "model.json":
                if not mocs:
                    self._send_json({"error": "no moc in pck"}, 404)
                    return
                mtn_sel = int(qs.get("mtn", ["0"])[0]) if qs.get("mtn", ["0"])[0].isdigit() else 0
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
                self._send_json(mj, 200)
                return
            if asset_name == "character.dat" and mocs:
                self._send_bytes(mocs[0], "application/octet-stream", 200)
                return
            if asset_name == "physics.json" and phys:
                self._send_bytes(phys, "application/json", 200)
                return
            if asset_name.startswith("tex_") and asset_name.endswith(".png"):
                ti = int(asset_name[4:-4])
                if 0 <= ti < len(pngs):
                    self._send_bytes(pngs[ti], "image/png", 200)
                    return
            if asset_name.startswith("mtn_") and asset_name.endswith(".mtn"):
                mi = int(asset_name[4:-4])
                if 0 <= mi < len(mtns):
                    self._send_bytes(mtns[mi], "text/plain; charset=utf-8", 200)
                    return
            self._send_json({"error": "l2d asset not found"}, 404)
            return

        if path.startswith("/char-img/"):
            # /char-img/<ver>/<vid>.png
            parts = path[len("/char-img/"):].split("/", 1)
            if len(parts) == 2:
                ver, fname = parts
                vid = os.path.splitext(fname)[0]
                png_b = STORE.get_char_png_bytes(vid, ver)
                if png_b:
                    self._send_bytes(png_b, "image/png", 200)
                    return
            # Transparent 1x1 fallback
            svg = '<svg xmlns="http://www.w3.org/2000/svg" width="240" height="320"><text x="50%" y="50%" fill="#a98e53" font-size="14" text-anchor="middle" opacity="0.6">无立绘资源</text></svg>'.encode("utf-8")
            self._send_bytes(svg, "image/svg+xml; charset=utf-8", 200)
            return

        if path.startswith("/bg/"):
            name = os.path.basename(path[4:]).lower()
            stem = os.path.splitext(name)[0]
            fp = STORE.bg_files.get(stem) or STORE.bg_files.get(name)
            if not fp:
                # Fallback clean dark gradient SVG so missing/special bg never breaks HTTP 200
                svg = (
                    '<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720">'
                    '<defs><radialGradient id="g" cx="50%" cy="40%" r="70%">'
                    '<stop offset="0%" stop-color="#271f3b"/>'
                    '<stop offset="100%" stop-color="#09080f"/>'
                    '</radialGradient></defs>'
                    '<rect width="1280" height="720" fill="url(#g)"/>'
                    f'<text x="50%" y="50%" fill="#a98e53" font-family="sans-serif" font-size="22" '
                    f'text-anchor="middle" opacity="0.45">SCENE BACKDROP · {stem}</text></svg>'
                ).encode("utf-8")
                self._send_bytes(svg, "image/svg+xml; charset=utf-8", 200)
                return
            ext = os.path.splitext(fp)[1].lower()
            ctype = "image/png" if ext == ".png" else ("image/jpeg" if ext == ".jpg" else "image/webp")
            with open(fp, "rb") as f:
                self._send_bytes(f.read(), ctype, 200)
            return

        self._send_json({"error": "Not found"}, 404)


def main():
    parser = argparse.ArgumentParser(description="Destiny Child ML Story & Staging Preview Studio")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()

    global STORE
    STORE = SandboxDataStore()

    server = None
    for candidate_port in (args.port, args.port + 1, args.port + 2, 0):
        try:
            server = ThreadingHTTPServer((args.host, candidate_port), PreviewHandler)
            break
        except OSError:
            if args.port != 8765 and candidate_port == args.port:
                raise
            continue
    actual_port = server.server_address[1]
    url = f"http://{args.host}:{actual_port}/"
    print(f"[Preview] Server running at {url} (Read-only sandbox mode)")
    if not args.no_open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[Preview] Stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
