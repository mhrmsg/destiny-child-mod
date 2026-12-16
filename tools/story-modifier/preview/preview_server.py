# -*- coding: utf-8 -*-
"""Deliverable 4: Zero-dependency Standalone ML Story & Staging Preview Server.

Strictly read-only against live game files (script.pck, locale.pck, asset/scenario/image/*.png)
and reads sandbox outputs from 02_output/script_ml.pck, 02_output/locale_ml.pck, 01_config/, 03_reports/.
"""
import os
import sys
import json
import argparse
import threading
import webbrowser
from urllib.parse import urlparse, parse_qs
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "pck-toolkit")))
import pck_io as pack_patch

PREVIEW_DIR = os.path.dirname(os.path.abspath(__file__))
SANDBOX_DIR = os.environ.get("DC_STORY_WORKDIR", os.path.dirname(PREVIEW_DIR))
CLIENT_DIR = os.environ.get("DC_CLIENT_DIR", r"d:\code\workspace\gemini\dc_client_files\com.NextFloor.DestinyChild\files")

ORIG_SCRIPT_PCK = os.path.join(CLIENT_DIR, "asset", "scenario", "script.pck")
ML_SCRIPT_PCK = os.environ.get("DC_ML_SCRIPT_PCK", os.path.join(SANDBOX_DIR, "02_output", "script_ml.pck"))
BG_IMG_DIR = os.path.join(CLIENT_DIR, "asset", "scenario", "image")
ROLE_DICT_PATH = os.path.join(SANDBOX_DIR, "01_config" if os.path.isdir(os.path.join(SANDBOX_DIR, "01_config")) else "config", "role_ml_dictionary.json")
STAGING_REPORT_PATH = os.path.join(SANDBOX_DIR, "03_reports" if os.path.isdir(os.path.join(SANDBOX_DIR, "03_reports")) else "reports", "staging_changes.json")
LOCALE_DIFF_PATH = os.path.join(SANDBOX_DIR, "03_reports" if os.path.isdir(os.path.join(SANDBOX_DIR, "03_reports")) else "reports", "locale_ml_diffs.json")
LOCALE_ML_PCK = os.environ.get("DC_ML_LOCALE_PCK", os.path.join(SANDBOX_DIR, "02_output", "locale_ml.pck"))
HTML_PATH = os.path.join(PREVIEW_DIR, "preview.html")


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

        print(f"[Preview] Ready! {len(self.script_index)} scripts indexed, {len(self.bg_files)} bg images mapped.")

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
