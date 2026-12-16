"""
run_v92_full_batch.py — Parallel Full-Catalog Builder & Atomic Deployer for `v9.2` Pure-Native Zero-Cut Rigs
=============================================================================================================
Upgrades all target modified models (`Tier 1: c*/sc*/xc*` first, then `Tier 2: m*/sm*/xm*/v*`) onto Shift-Up's
100% original multi-part `.moc` skeleton + `2048px` zero-cut atlas refinement (`build_v92_universal.py`),
while strictly locking:
  - Bespoke `v9.4 / v9.5 / v9.6` masterpieces: `c132_02`, `c132_01`, `c066_01`
  - Standalone Protagonist rigs: `c000_01..18` (Sole Male Protagonist), `c444_01..11`
  - All 116 untouched originally-female characters
  - All game/server/Lua/APK files (`pack.pck`, `locale.pck`, `gacha.pck`, etc.)
"""
import argparse
import glob
import json
import multiprocessing as mp
import os
import shutil
import sys
import time
import traceback

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
WS = r"d:\code\workspace\gemini"
VIEWER = os.path.join(WS, "dc_model_viewer")
CACHE = os.path.join(VIEWER, ".cache")
GAME = os.path.join(WS, "dc_client_files", "com.NextFloor.DestinyChild", "files", "asset", "character")
STAGING_V92 = os.path.join(ROOT, "staging_v92")
BACKUP_PRE_V92 = os.path.join(STAGING_V92, "_backup_pre_v92")

for _p in (TOOLS, VIEWER, os.path.join(WS, "pck_tools")):
    if _p not in sys.path and os.path.exists(_p):
        sys.path.insert(0, _p)

from moc_renderer import read_pck_entries  # noqa: E402

LOCKED_IDS = {
    "c132_02", "c132_01", "c066_01",
    "c000_01", "c000_10", "c000_11", "c000_12", "c000_13",
    "c000_14", "c000_15", "c000_16", "c000_17", "c000_18",
    "c444_01", "c444_10", "c444_11",
}


def clear_viewer_cache_for_vid(vid):
    """Remove any cached static render/wireframe PNGs for `vid` while preserving `cubism21_v31_*.json`."""
    if not os.path.isdir(CACHE):
        return
    for pat in (f"*{vid}*.png", f"*{vid}*.jpg", f"render_*{vid}*.json", f"wire_*{vid}*.json"):
        for fp in glob.glob(os.path.join(CACHE, pat)):
            bn = os.path.basename(fp)
            if bn.startswith("cubism21_v31_"):
                continue
            try:
                os.remove(fp)
            except OSError:
                pass


def collect_target_queue():
    tier1, tier2 = [], []
    for fn in sorted(os.listdir(GAME)):
        if not fn.endswith(".pck"):
            continue
        vid = fn[:-4]
        if vid in LOCKED_IDS or vid.startswith("ig"):
            continue
        orig_p = os.path.join(GAME, fn + ".orig")
        cur_p = os.path.join(GAME, fn)
        if not os.path.exists(orig_p):
            continue
        try:
            _, ce = read_pck_entries(cur_p)
            _, oe = read_pck_entries(orig_p)
        except Exception:
            continue
        cm = [e["data"] for e in ce if e["data"][:3] == b"moc"]
        om = [e["data"] for e in oe if e["data"][:3] == b"moc"]
        cp = [e["data"] for e in ce if e["data"][:4] == b"\x89PNG"]
        op = [e["data"] for e in oe if e["data"][:4] == b"\x89PNG"]
        if not cm or not om or not op:
            continue
        if cm[0] == om[0] and cp == op:
            continue  # Untouched original female character
        if vid == "c007_01":
            tier1.insert(0, vid)
        elif vid.startswith(("c", "sc", "xc")):
            tier1.append(vid)
        else:
            tier2.append(vid)
    return tier1 + tier2, len(tier1), len(tier2)


def _worker_loop(worker_id, task_q, res_q, deploy_live):
    import l2d_runtime as R
    from build_v92_universal import build_v92

    sess = None
    built_on_sess = 0
    try:
        while True:
            vid = task_q.get()
            if vid is None:
                break
            t0 = time.time()
            try:
                if sess is None or built_on_sess >= 45:
                    if sess is not None:
                        try:
                            sess.close()
                        except Exception:
                            pass
                    sess = R.L2DSession()
                    built_on_sess = 0

                out_dir = os.path.join(STAGING_V92, vid)
                meta_p = os.path.join(out_dir, "build_meta.json")
                out_pck = os.path.join(out_dir, f"{vid}.pck")

                # Reuse freshly built pilot `.pck` if built within last 10 minutes
                if os.path.exists(out_pck) and os.path.exists(meta_p) and (time.time() - os.path.getmtime(out_pck) < 600):
                    meta = json.load(open(meta_p, encoding="utf-8"))
                else:
                    cfg_p = os.path.join(ROOT, "configs", f"{vid}.json")
                    cfg = json.load(open(cfg_p, encoding="utf-8-sig")) if os.path.exists(cfg_p) else {}
                    meta = build_v92(vid, cfg=cfg, out_dir=out_dir, session=sess, log=lambda *_: None)
                    built_on_sess += 1

                # Structural verification before atomic deploy
                _, ne = read_pck_entries(out_pck)
                _, oe = read_pck_entries(os.path.join(GAME, f"{vid}.pck.orig"))
                nmoc = [e["data"] for e in ne if e["data"][:3] == b"moc"]
                npng = [e["data"] for e in ne if e["data"][:4] == b"\x89PNG"]
                if len(ne) != len(oe) or not nmoc or not npng or b"AL2D_DC21" in nmoc[0] or len(nmoc[0]) == 14816:
                    raise RuntimeError(f"Structural check failed on {vid}: entries={len(ne)}/{len(oe)}")

                if deploy_live:
                    os.makedirs(BACKUP_PRE_V92, exist_ok=True)
                    dst_p = os.path.join(GAME, f"{vid}.pck")
                    bak_p = os.path.join(BACKUP_PRE_V92, f"{vid}.pck")
                    if os.path.exists(dst_p) and not os.path.exists(bak_p):
                        shutil.copy2(dst_p, bak_p)
                    tmp_dst = dst_p + f".v92tmp_{worker_id}"
                    shutil.copy2(out_pck, tmp_dst)
                    os.replace(tmp_dst, dst_p)
                    clear_viewer_cache_for_vid(vid)

                res_q.put({
                    "ok": True,
                    "vid": vid,
                    "sec": round(time.time() - t0, 2),
                    "bytes": os.path.getsize(out_pck),
                    "tailored": meta.get("tailored_torso_parts", []),
                    "face_id": meta.get("face_id"),
                })
            except Exception as ex:
                # Reset browser session on any error so next task starts fresh
                if sess is not None:
                    try:
                        sess.close()
                    except Exception:
                        pass
                    sess = None
                res_q.put({
                    "ok": False,
                    "vid": vid,
                    "sec": round(time.time() - t0, 2),
                    "err": f"{type(ex).__name__}: {ex}",
                    "tb": traceback.format_exc()[-400:],
                })
    finally:
        if sess is not None:
            try:
                sess.close()
            except Exception:
                pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--tier1-only", action="store_true")
    ap.add_argument("--no-deploy", action="store_true")
    args = ap.parse_args()

    os.makedirs(STAGING_V92, exist_ok=True)
    queue_all, n_t1, n_t2 = collect_target_queue()
    targets = queue_all[:n_t1] if args.tier1_only else queue_all
    total = len(targets)
    print(f"[v92-batch] Starting {total} models (Tier1={n_t1}, Tier2={0 if args.tier1_only else n_t2}) with {args.workers} workers...", flush=True)

    ctx = mp.get_context("spawn")
    task_q = ctx.Queue()
    res_q = ctx.Queue()
    for v in targets:
        task_q.put(v)
    for _ in range(args.workers):
        task_q.put(None)

    procs = []
    for wid in range(args.workers):
        p = ctx.Process(target=_worker_loop, args=(wid, task_q, res_q, not args.no_deploy))
        p.start()
        procs.append(p)

    t_start = time.time()
    ok_list, err_list = [], []
    prog_path = os.path.join(STAGING_V92, "batch_progress.json")

    for idx in range(1, total + 1):
        r = res_q.get()
        if r["ok"]:
            ok_list.append(r)
        else:
            err_list.append(r)
            print(f"  [ERR] {r['vid']}: {r['err']}", flush=True)

        if idx == 1 or idx % 20 == 0 or idx == total:
            el = max(0.1, time.time() - t_start)
            rate = idx / el
            eta = (total - idx) / max(0.01, rate)
            print(f"[v92-batch] {idx}/{total} ({len(ok_list)} ok, {len(err_list)} err) | {el:.1f}s elapsed | ETA {eta:.0f}s | last={r['vid']} ({r['sec']}s)", flush=True)
            json.dump({
                "done": idx,
                "total": total,
                "ok": len(ok_list),
                "err": len(err_list),
                "elapsed_sec": round(el, 1),
                "eta_sec": round(eta, 1),
                "errors": err_list,
            }, open(prog_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    for p in procs:
        p.join(timeout=15)

    json.dump({
        "total": total,
        "ok_count": len(ok_list),
        "err_count": len(err_list),
        "elapsed_sec": round(time.time() - t_start, 1),
        "ok": ok_list,
        "errors": err_list,
    }, open(os.path.join(STAGING_V92, "batch_final_report.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"[v92-batch] COMPLETE: {len(ok_list)}/{total} succeeded, {len(err_list)} errors in {time.time() - t_start:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
