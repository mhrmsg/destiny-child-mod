"""Real-time interactive Live2D rework checklist & progress board (http://127.0.0.1:18766/).
Live-syncs with task_manifest.json, DELIVERABLE_LEDGER.json, Codex rework workspaces,
dc_model_viewer/candidates/, and review_tracker.json (shared with http://127.0.0.1:18765/)."""
import hashlib, json, os, re, shutil, time, urllib.parse
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

VIEWER_DIR = Path(r"D:\code\workspace\gemini\dc_model_viewer")
CAND_DIR = VIEWER_DIR / "candidates"
TRACKER_JSON = VIEWER_DIR / "review_tracker.json"
STATE_JSON = VIEWER_DIR / "checklist_state.json"
CLIENT_CHAR = Path(r"d:\code\workspace\gemini\dc_client_files\com.NextFloor.DestinyChild\files\asset\character")

AGENT_SPACE = Path(r"D:\games\agentSpace")
TASK_MANIFEST = AGENT_SPACE / "dc_live2d_shared" / "task_manifest.json"
LEDGER_JSON = AGENT_SPACE / "dc_live2d_v3_candidates" / "DELIVERABLE_LEDGER.json"

PORT = int(os.environ.get("DC_CHECKLIST_PORT", "18768"))


def _read_json(path: Path, default):
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return default


def _write_json(path: Path, obj):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def scan_codex_live():
    """Auto-discover ALL Codex completed PCKs and active WIP rework folders live from disk."""
    done = {}  # vid -> {"path", "bytes", "mtime", "ts"}
    wip = set()

    # 1. Completed candidate PCKs in dc_live2d/<vid>/<vid>_candidate.pck and dc_live2d_*_rework/<vid>/<vid>_candidate.pck
    scan_roots = [AGENT_SPACE / "dc_live2d"] + sorted(AGENT_SPACE.glob("dc_live2d_*_rework"))
    for root in scan_roots:
        if not root.is_dir():
            continue
        for sub in root.iterdir():
            if not sub.is_dir():
                continue
            vid = sub.name
            if not (vid.startswith(("c", "sc", "xc", "m")) and "_" in vid):
                continue
            pck = sub / f"{vid}_candidate.pck"
            if pck.is_file() and pck.stat().st_size > 10000:
                st = pck.stat()
                prev = done.get(vid)
                if prev is None or st.st_mtime > prev["mtime"]:
                    done[vid] = {
                        "path": str(pck),
                        "bytes": st.st_size,
                        "mtime": st.st_mtime,
                        "ts": datetime.fromtimestamp(st.st_mtime).strftime("%m-%d %H:%M"),
                    }
            elif root.name.endswith("_rework"):
                wip.add(vid)
        # Also detect art/<vid> inside *_rework dirs even before <vid> subdir has PCK
        art_dir = root / "art"
        if root.name.endswith("_rework") and art_dir.is_dir():
            for sub in art_dir.iterdir():
                if sub.is_dir() and "_" in sub.name and sub.name not in done:
                    wip.add(sub.name)
    wip -= set(done.keys())
    return done, wip


def build_payload():
    tm = _read_json(TASK_MANIFEST, {"items": []})
    ledger = _read_json(LEDGER_JSON, {"models": []})
    tracker = _read_json(TRACKER_JSON, {})
    state = _read_json(STATE_JSON, {"assignees": {}, "notes": {}, "custom_checked": {}})

    ledger_map = {m["vid"]: m for m in ledger.get("models", [])}
    codex_done, codex_wip = scan_codex_live()
    cand_files = {}
    if CAND_DIR.is_dir():
        for f in CAND_DIR.glob("char_*.pck"):
            vid = f.stem[5:]
            st = f.stat()
            cand_files[vid] = {
                "bytes": st.st_size,
                "mtime": st.st_mtime,
                "ts": datetime.fromtimestamp(st.st_mtime).strftime("%m-%d %H:%M"),
            }

    # Include known Antigravity approved models outside ledger (c051_01, c051_02, sc051_01)
    agy_extra = {"c051_01", "c051_02", "sc051_01"}

    rows = []
    seen = set()

    def add_row(vid, base_char, cat, name_cn):
        if vid in seen:
            return
        seen.add(vid)
        tkey = f"char:{vid}"
        trec = tracker.get(tkey, {})
        review_status = trec.get("status", "unreviewed") if isinstance(trec, dict) else "unreviewed"

        in_codex = vid in codex_done
        in_codex_wip = vid in codex_wip
        in_agy = (vid in ledger_map) or (vid in agy_extra)
        staged = vid in cand_files

        # Determine maker / build stage (if both exist, prefer whichever actually matches staged PCK or is newer)
        if in_codex and in_agy:
            agy_sz = ledger_map[vid]["pck_bytes"] if vid in ledger_map else -1
            staged_is_agy = staged and (cand_files[vid]["bytes"] == agy_sz or cand_files[vid]["mtime"] > codex_done[vid]["mtime"] + 2)
            if staged_is_agy:
                builder = "antigravity"
                build_state = "done"
                lm = ledger_map.get(vid)
                meta_info = f"AGY {lm['layers']}层 {lm['reachable']}参 ({lm['pck_bytes']//1024} KB)" if lm else "AGY 已完成"
                codex_newer = False
            else:
                builder = "codex"
                build_state = "done"
                meta_info = f"Codex {codex_done[vid]['ts']} ({codex_done[vid]['bytes']//1024} KB)"
                codex_newer = (not staged) or (codex_done[vid]["mtime"] > cand_files[vid]["mtime"] + 2)
        elif in_codex:
            builder = "codex"
            build_state = "done"
            meta_info = f"Codex {codex_done[vid]['ts']} ({codex_done[vid]['bytes']//1024} KB)"
            codex_newer = (not staged) or (codex_done[vid]["mtime"] > cand_files[vid]["mtime"] + 2)
        elif in_codex_wip:
            builder = "codex"
            build_state = "wip"
            meta_info = "Codex 制作中"
            codex_newer = False
        elif in_agy:
            builder = "antigravity"
            build_state = "done"
            lm = ledger_map.get(vid)
            meta_info = f"AGY {lm['layers']}层 {lm['reachable']}参 ({lm['pck_bytes']//1024} KB)" if lm else "AGY 已完成"
            codex_newer = False
        else:
            builder = ""
            build_state = "none"
            meta_info = ""
            codex_newer = False

        if cat == "monster" and vid in ledger_map:
            lm = ledger_map[vid]
            builder = lm.get("builder", builder)
            meta_info = f"{lm['layers']}层 {lm['reachable']}参 ({lm['pck_bytes']//1024} KB)"
        assignee = state.get("assignees", {}).get(vid, "")
        note = state.get("notes", {}).get(vid, "")
        rows.append({
            "vid": vid,
            "base_char": base_char,
            "cat": cat,
            "name_cn": name_cn or "",
            "review_status": review_status,  # approved | todo | unreviewed
            "checked": review_status == "approved",
            "builder": builder,              # codex | antigravity | ""
            "build_state": build_state,      # done | wip | none
            "staged": staged,
            "staged_ts": cand_files[vid]["ts"] if staged else "",
            "codex_newer": codex_newer,
            "meta_info": meta_info,
            "assignee": assignee,            # "" | "antigravity" | "codex"
            "note": note,
        })

    for it in tm.get("items", []):
        vid = it["vid"]
        k = it.get("kind", "")
        if k == "skin" and vid.startswith("c"):
            add_row(vid, it.get("base_char", vid.split("_")[0]), "c_skin", it.get("name_cn", ""))
        elif k == "spa" and vid.startswith("sc"):
            add_row(vid, it.get("base_char", vid.split("_")[0]), "sc_spa", it.get("name_cn", ""))
        elif k == "puppet_live2d" and vid.startswith("xc"):
            add_row(vid, it.get("base_char", vid.split("_")[0]), "xc_puppet", it.get("name_cn", ""))

    plan = AGENT_SPACE / "dc_live2d_shared" / "codex_monster_boss_plan.md"
    if plan.is_file():
        body = plan.read_text(encoding="utf-8").partition("## 一、主立绘")[2]
        for vid in set(re.findall(r"(?<![A-Za-z0-9])[sx]?m[0-9]{3}_[0-9]{2}", body)):
            match = re.search(vid + r"`?\s*\(([^,)|\n]+)", body)
            add_row(vid, vid.split("_")[0], "monster", match.group(1).strip() if match else "")

    # Add c000 MC slots tracked in review_tracker
    for k, v in sorted(tracker.items()):
        if k.startswith("char:c000_"):
            vid = k.split(":", 1)[1]
            add_row(vid, "c000", "c000_mc", "主人公")

    rows.sort(key=lambda r: ({"c_skin": 0, "sc_spa": 1, "xc_puppet": 2, "c000_mc": 3}.get(r["cat"], 9), r["vid"]))

    def _stats(cat_filter=None):
        sub = [r for r in rows if cat_filter is None or r["cat"] == cat_filter]
        total = len(sub)
        approved = sum(1 for r in sub if r["review_status"] == "approved")
        codex_d = sum(1 for r in sub if r["builder"] == "codex" and r["build_state"] == "done")
        codex_w = sum(1 for r in sub if r["builder"] == "codex" and r["build_state"] == "wip")
        agy_d = sum(1 for r in sub if r["builder"] == "antigravity" and r["build_state"] == "done")
        todo = sum(1 for r in sub if r["review_status"] == "todo")
        undone = sum(1 for r in sub if r["build_state"] == "none" and r["review_status"] != "approved")
        return {
            "total": total, "approved": approved, "codex_done": codex_d,
            "codex_wip": codex_w, "agy_done": agy_d, "todo": todo, "undone": undone,
        }

    return {
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "stats": {
            "c_skin": _stats("c_skin"),
            "sc_spa": _stats("sc_spa"),
            "xc_puppet": _stats("xc_puppet"),
            "c000_mc": _stats("c000_mc"),
            "monster": _stats("monster"),
            "all": _stats(None),
        },
        "codex_unsynced": sum(1 for r in rows if r["codex_newer"]),
        "rows": rows,
    }


def sync_codex_to_candidates():
    codex_done, _ = scan_codex_live()
    ledger = _read_json(LEDGER_JSON, {"models": []})
    agy_vids = {m["vid"] for m in ledger.get("models", [])}
    CAND_DIR.mkdir(parents=True, exist_ok=True)
    synced = []
    for vid, info in sorted(codex_done.items()):
        src = Path(info["path"])
        dst = CAND_DIR / f"char_{vid}.pck"
        # Never overwrite a newer Antigravity-verified candidate with an older Codex copy
        if dst.exists() and vid in agy_vids and dst.stat().st_mtime >= src.stat().st_mtime:
            continue
        if (not dst.exists()) or (src.stat().st_mtime > dst.stat().st_mtime + 1):
            shutil.copy2(src, dst)
            synced.append(vid)
    return synced


HTML_PAGE = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Live2D 改造实时进度勾选看板</title>
<style>
  :root {
    --bg: #0f1219; --panel: #171c27; --card: #1d2332; --border: #2a3347;
    --text: #e6ecf8; --muted: #8b97b1; --accent: #5aa9ff;
    --green: #38d39f; --amber: #f5b942; --purple: #b388ff; --pink: #ff6b9d; --cyan: #3cd3ea;
  }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif; background: var(--bg); color: var(--text); }
  header { position: sticky; top: 0; z-index: 20; background: rgba(15,18,25,0.95); backdrop-filter: blur(8px); border-bottom: 1px solid var(--border); padding: 12px 18px; }
  .top-row { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; justify-content: space-between; }
  .title { font-size: 18px; font-weight: 700; display: flex; align-items: center; gap: 10px; }
  .live-dot { width: 9px; height: 9px; border-radius: 50%; background: var(--green); box-shadow: 0 0 8px var(--green); display: inline-block; }
  .actions { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  button, select, input[type="text"] {
    background: var(--card); color: var(--text); border: 1px solid var(--border);
    border-radius: 8px; padding: 6px 11px; font-size: 13px; cursor: pointer;
  }
  button:hover { border-color: var(--accent); }
  button.primary { background: #1e3a5f; border-color: var(--accent); color: #d8ecff; font-weight: 600; }
  button.sync-btn { background: #261d40; border-color: var(--purple); color: #e9dcff; font-weight: 600; }
  .stats-bar { display: grid; grid-template-columns: repeat(auto-fit, minmax(145px, 1fr)); gap: 8px; margin-top: 10px; }
  .stat { background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 8px 12px; }
  .stat .k { font-size: 11px; color: var(--muted); }
  .stat .v { font-size: 20px; font-weight: 700; margin-top: 2px; }
  .progress-wrap { height: 6px; background: #22293a; border-radius: 99px; overflow: hidden; margin-top: 10px; display: flex; }
  .pb-approved { background: var(--green); }
  .pb-agy { background: var(--cyan); }
  .pb-codex { background: var(--purple); }
  .controls { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; align-items: center; }
  .tabs { display: flex; gap: 6px; flex-wrap: wrap; }
  .tab { padding: 5px 12px; border-radius: 99px; border: 1px solid var(--border); background: var(--panel); font-size: 12px; cursor: pointer; color: var(--muted); }
  .tab.active { background: #1c314e; border-color: var(--accent); color: #fff; font-weight: 600; }
  main { padding: 14px 18px 60px; max-width: 1680px; margin: 0 auto; }
  .char-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(355px, 1fr)); gap: 10px; }
  .char-card { background: var(--panel); border: 1px solid var(--border); border-radius: 12px; padding: 10px 12px; }
  .char-card.all-done { border-color: rgba(56,211,159,0.45); background: rgba(23,36,34,0.75); }
  .char-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; padding-bottom: 6px; border-bottom: 1px solid rgba(255,255,255,0.06); }
  .char-title { font-weight: 700; font-size: 14px; display: flex; align-items: center; gap: 6px; }
  .char-id { color: var(--accent); font-family: ui-monospace, Consolas, monospace; }
  .slot-row { display: flex; align-items: center; gap: 7px; padding: 5px 4px; border-radius: 7px; }
  .slot-row:hover { background: rgba(255,255,255,0.04); }
  .slot-row input[type="checkbox"] { width: 17px; height: 17px; accent-color: var(--green); cursor: pointer; flex-shrink: 0; }
  .slot-vid { font-family: ui-monospace, Consolas, monospace; font-size: 13px; font-weight: 600; min-width: 68px; color: #dbe7ff; text-decoration: none; }
  .slot-vid:hover { text-decoration: underline; color: var(--accent); }
  .badge { font-size: 11px; padding: 2px 6px; border-radius: 5px; font-weight: 600; white-space: nowrap; }
  .b-agy { background: rgba(60,211,234,0.16); color: var(--cyan); border: 1px solid rgba(60,211,234,0.35); }
  .b-codex { background: rgba(179,136,255,0.16); color: var(--purple); border: 1px solid rgba(179,136,255,0.38); }
  .b-wip { background: rgba(245,185,66,0.16); color: var(--amber); border: 1px solid rgba(245,185,66,0.4); }
  .b-todo { background: rgba(255,107,157,0.15); color: var(--pink); border: 1px solid rgba(255,107,157,0.35); }
  .b-ok { background: rgba(56,211,159,0.16); color: var(--green); border: 1px solid rgba(56,211,159,0.38); }
  .b-none { background: rgba(139,151,177,0.12); color: var(--muted); }
  .mini-btn { padding: 2px 6px; font-size: 11px; border-radius: 5px; margin-left: auto; }
  .mini-sel { padding: 2px 4px; font-size: 11px; border-radius: 5px; background: #141824; color: var(--muted); border: 1px solid #2b354b; }
  .note-in { width: 100%; margin-top: 3px; background: #121621; border: 1px solid #252e42; border-radius: 6px; padding: 3px 6px; font-size: 11px; color: #c9d4ea; }
  .toast { position: fixed; bottom: 18px; right: 18px; background: #1e332c; border: 1px solid var(--green); color: #e4fff6; padding: 10px 14px; border-radius: 10px; font-size: 13px; display: none; z-index: 99; box-shadow: 0 8px 24px rgba(0,0,0,0.45); }
</style>
</head>
<body>
<header>
  <div class="top-row">
    <div class="title"><span class="live-dot"></span>Live2D 改造实时进度勾选看板 <span id="ts" style="font-size:12px;color:var(--muted);font-weight:400;">加载中...</span></div>
    <div class="actions">
      <button class="sync-btn" onclick="syncCodex()" id="syncBtn">同步 Codex 最新 PCK</button>
      <button class="primary" onclick="copyVisibleIds()">复制当前筛选 ID</button>
      <button onclick="window.open('http://127.0.0.1:18765/', '_blank')">打开模型预览器 (18765)</button>
      <button onclick="fetchData(true)">立即刷新</button>
    </div>
  </div>
  <div class="stats-bar" id="statsBar"></div>
  <div class="progress-wrap" id="progBar"></div>
  <div class="controls">
    <div class="tabs" id="catTabs"></div>
    <select id="statusFilter" onchange="render()">
      <option value="all">全部状态</option>
      <option value="undone">仅看剩余未动工</option>
      <option value="todo">仅看标待修改</option>
      <option value="built_unapproved">已做好待我验收</option>
      <option value="approved">已勾选满意</option>
      <option value="codex">Codex 已做 / 在做</option>
      <option value="antigravity">Antigravity 已做</option>
      <option value="assigned_agy">已指派给 Antigravity</option>
      <option value="assigned_codex">已指派给 Codex</option>
    </select>
    <input type="text" id="searchBox" placeholder="搜索 ID 或中文名（如 c352 / 鲁伯斯）" oninput="render()" style="min-width:230px;" />
    <label style="font-size:12px;color:var(--muted);display:flex;align-items:center;gap:4px;">
      <input type="checkbox" id="showNotes" onchange="render()" /> 显示备注框
    </label>
  </div>
</header>
<main>
  <div class="char-grid" id="grid"></div>
</main>
<div class="toast" id="toast"></div>
<script>
let DATA = null;
let CUR_CAT = 'c_skin';
const CATS = [
  ['c_skin', '主线立绘 c*'],
  ['sc_spa', '温泉 sc*'],
  ['xc_puppet', '动态人偶 xc*'],
  ['c000_mc', '主角 c000'],
  ['monster', '魔物与 Boss'],
  ['all', '全部']
];

function showToast(msg) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.style.display = 'block';
  clearTimeout(window._tt);
  window._tt = setTimeout(() => { t.style.display = 'none'; }, 2800);
}

async function fetchData(manual=false) {
  try {
    const r = await fetch('/api/status?_=' + Date.now());
    DATA = await r.json();
    document.getElementById('ts').textContent = '实时同步: ' + DATA.updated_at + ' (每5秒自动刷新)';
    const sb = document.getElementById('syncBtn');
    sb.textContent = DATA.codex_unsynced > 0 ? `同步 Codex 最新 PCK (${DATA.codex_unsynced} 个更新)` : '同步 Codex 最新 PCK (已最新)';
    render();
    if (manual) showToast('已刷新最新磁盘与 Codex 进度');
  } catch (e) { console.error(e); }
}

async function updateItem(vid, patch) {
  await fetch('/api/update', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({vid, ...patch})
  });
  await fetchData(false);
}

async function syncCodex() {
  const r = await fetch('/api/sync-codex', {method: 'POST'});
  const j = await r.json();
  showToast(j.synced.length ? '已同步到预览器: ' + j.synced.join(', ') : 'Codex 产物均已是最新，无需同步');
  await fetchData(false);
}

function getFilteredRows() {
  if (!DATA) return [];
  const q = document.getElementById('searchBox').value.trim().toLowerCase();
  const sf = document.getElementById('statusFilter').value;
  return DATA.rows.filter(r => {
    if (CUR_CAT !== 'all' && r.cat !== CUR_CAT) return false;
    if (q && !(r.vid.toLowerCase().includes(q) || r.name_cn.toLowerCase().includes(q))) return false;
    if (sf === 'undone') return r.build_state === 'none' && r.review_status !== 'approved';
    if (sf === 'todo') return r.review_status === 'todo';
    if (sf === 'built_unapproved') return r.build_state === 'done' && r.review_status !== 'approved';
    if (sf === 'approved') return r.review_status === 'approved';
    if (sf === 'codex') return r.builder === 'codex';
    if (sf === 'antigravity') return r.builder === 'antigravity';
    if (sf === 'assigned_agy') return r.assignee === 'antigravity';
    if (sf === 'assigned_codex') return r.assignee === 'codex';
    return true;
  });
}

function copyVisibleIds() {
  const vids = getFilteredRows().map(r => r.vid);
  navigator.clipboard.writeText(vids.join(', '));
  showToast(`已复制 ${vids.length} 个 ID 到剪贴板`);
}

function render() {
  if (!DATA) return;
  // Tabs
  const tabsEl = document.getElementById('catTabs');
  tabsEl.innerHTML = CATS.map(([k, lbl]) => {
    const cnt = DATA.stats[k]?.total ?? 0;
    return `<div class="tab ${CUR_CAT===k?'active':''}" onclick="CUR_CAT='${k}';render()">${lbl} (${cnt})</div>`;
  }).join('');

  // Stats
  const s = DATA.stats[CUR_CAT] || DATA.stats.all;
  document.getElementById('statsBar').innerHTML = `
    <div class="stat"><div class="k">本分类总计</div><div class="v">${s.total}</div></div>
    <div class="stat"><div class="k">已勾选满意</div><div class="v" style="color:var(--green)">${s.approved}</div></div>
    <div class="stat"><div class="k">Antigravity 已做</div><div class="v" style="color:var(--cyan)">${s.agy_done}</div></div>
    <div class="stat"><div class="k">Codex 已做 / 在做</div><div class="v" style="color:var(--purple)">${s.codex_done} <span style="font-size:13px;color:var(--amber)">+${s.codex_wip}</span></div></div>
    <div class="stat"><div class="k">标待修改</div><div class="v" style="color:var(--pink)">${s.todo}</div></div>
    <div class="stat"><div class="k">剩余未动工</div><div class="v" style="color:var(--amber)">${s.undone}</div></div>
  `;
  const pctOk = s.total ? (s.approved / s.total * 100) : 0;
  const pctBuilt = s.total ? (Math.max(0, s.agy_done + s.codex_done - s.approved) / s.total * 100) : 0;
  document.getElementById('progBar').innerHTML = `
    <div class="pb-approved" style="width:${pctOk.toFixed(1)}%"></div>
    <div class="pb-agy" style="width:${pctBuilt.toFixed(1)}%"></div>
  `;

  // Group filtered rows by base_char
  const rows = getFilteredRows();
  const groups = new Map();
  for (const r of rows) {
    if (!groups.has(r.base_char)) groups.set(r.base_char, []);
    groups.get(r.base_char).push(r);
  }
  const showNotes = document.getElementById('showNotes').checked;
  const grid = document.getElementById('grid');
  let html = '';
  for (const [bc, items] of groups.entries()) {
    const allOk = items.every(x => x.review_status === 'approved');
    const cname = (items.find(x => x.name_cn) || {}).name_cn || '';
    const doneCnt = items.filter(x => x.review_status === 'approved' || x.build_state === 'done').length;
    html += `<div class="char-card ${allOk?'all-done':''}">
      <div class="char-head">
        <div class="char-title"><span class="char-id">${bc}</span><span>${cname}</span></div>
        <span style="font-size:11px;color:var(--muted)">${doneCnt}/${items.length}</span>
      </div>`;
    for (const r of items) {
      let bdg = '<span class="badge b-none">未开始</span>';
      if (r.builder === 'codex' && r.build_state === 'done') bdg = `<span class="badge b-codex" title="${r.meta_info}">Codex✓</span>`;
      else if (r.builder === 'codex' && r.build_state === 'wip') bdg = `<span class="badge b-wip">Codex在做</span>`;
      else if (r.builder === 'antigravity') bdg = `<span class="badge b-agy" title="${r.meta_info}">AGY✓</span>`;

      let rev = '';
      if (r.review_status === 'approved') rev = `<span class="badge b-ok">满意</span>`;
      else if (r.review_status === 'todo') rev = `<span class="badge b-todo">待改</span>`;

      const nextTodo = r.review_status === 'todo' ? 'unreviewed' : 'todo';
      html += `<div class="slot-row">
        <input type="checkbox" ${r.checked?'checked':''} onchange="updateItem('${r.vid}', {review_status: this.checked ? 'approved' : 'unreviewed'})" title="勾选=标记满意(同步到18765预览器)" />
        <a class="slot-vid" href="http://127.0.0.1:18765/" target="_blank" title="${r.meta_info || '打开预览器查看'}">${r.vid}</a>
        ${bdg} ${rev}
        <select class="mini-sel" onchange="updateItem('${r.vid}', {assignee: this.value})" title="指派给谁做">
          <option value="" ${r.assignee===''?'selected':''}>指派</option>
          <option value="antigravity" ${r.assignee==='antigravity'?'selected':''}>→AGY</option>
          <option value="codex" ${r.assignee==='codex'?'selected':''}>→Codex</option>
        </select>
        <button class="mini-btn" onclick="updateItem('${r.vid}', {review_status: '${nextTodo}'})" title="切换待修改标记">${r.review_status==='todo'?'消待改':'标待改'}</button>
      </div>`;
      if (showNotes) {
        html += `<input class="note-in" value="${(r.note||'').replace(/"/g,'&quot;')}" placeholder="备注（回车保存）..." onkeydown="if(event.key==='Enter'){updateItem('${r.vid}',{note:this.value});this.blur();}" onblur="if(this.value!=='${(r.note||'').replace(/'/g,"\\'")}')updateItem('${r.vid}',{note:this.value})" />`;
      }
    }
    html += `</div>`;
  }
  grid.innerHTML = html || '<div style="color:var(--muted);padding:30px;">当前筛选条件下无匹配项。</div>';
}

fetchData(false);
setInterval(() => { if (!document.activeElement || document.activeElement.tagName !== 'INPUT') fetchData(false); }, 5000);
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        b = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        p = urllib.parse.urlparse(self.path).path
        if p in ("/", "/index.html"):
            self._send(200, HTML_PAGE, "text/html; charset=utf-8")
        elif p == "/api/status":
            self._send(200, json.dumps(build_payload(), ensure_ascii=False))
        else:
            self._send(404, json.dumps({"error": "not_found"}))

    def do_POST(self):
        p = urllib.parse.urlparse(self.path).path
        ln = int(self.headers.get("Content-Length", "0") or 0)
        raw = self.rfile.read(ln).decode("utf-8", "ignore") if ln > 0 else "{}"
        try:
            body = json.loads(raw) if raw else {}
        except Exception:
            body = {}

        if p == "/api/update":
            vid = body.get("vid", "").strip()
            if not vid:
                self._send(400, json.dumps({"error": "missing vid"}))
                return
            if "review_status" in body:
                tr = _read_json(TRACKER_JSON, {})
                tkey = f"char:{vid}"
                st = body["review_status"]
                if st in ("approved", "todo"):
                    cur = tr.get(tkey, {}) if isinstance(tr.get(tkey), dict) else {}
                    cur["status"] = st
                    cur["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
                    tr[tkey] = cur
                else:
                    if tkey in tr:
                        tr[tkey]["status"] = "unreviewed"
                _write_json(TRACKER_JSON, tr)
            if "assignee" in body or "note" in body:
                st_d = _read_json(STATE_JSON, {"assignees": {}, "notes": {}})
                st_d.setdefault("assignees", {})
                st_d.setdefault("notes", {})
                if "assignee" in body:
                    st_d["assignees"][vid] = body["assignee"]
                if "note" in body:
                    st_d["notes"][vid] = body["note"]
                _write_json(STATE_JSON, st_d)
            self._send(200, json.dumps({"ok": True, "vid": vid}))
        elif p == "/api/sync-codex":
            synced = sync_codex_to_candidates()
            self._send(200, json.dumps({"ok": True, "synced": synced}))
        else:
            self._send(404, json.dumps({"error": "not_found"}))


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Live2D Realtime Checklist running at http://127.0.0.1:{PORT}/", flush=True)
    srv.serve_forever()
