"""
run_batch_v12.py — Parallel v12 Builder + Harness (+ Safe Backup Deploy)
========================================================================
Step 1 (9-Benchmark Gate, staging only):
    python run_batch_v12.py --bench --workers 6

Step 2 (Full Batch + Safe Backup Deploy):
    python run_batch_v12.py --all --workers 7 --deploy
"""
import argparse
import hashlib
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
VIEWER_DIR = os.path.join(WS, "dc_model_viewer")
AL2D = os.path.join(WS, "dc_bespoke_workshop", "05_Al2d真多部件动态Live2D工作流")
STAGING_V12 = os.path.join(ROOT, "staging", "v12")
BACKUP = os.path.join(ROOT, "staging", "_backup_before_deploy")
GAME = os.path.join(WS, "dc_client_files", "com.NextFloor.DestinyChild", "files", "asset", "character")

for _p in (TOOLS, VIEWER_DIR, AL2D):
    if _p not in sys.path and os.path.exists(_p):
        sys.path.insert(0, _p)

BENCH_9 = [
    "c007_00", "c007_01", "c007_02",
    "c012_00", "c012_02",
    "c023_01", "c024_00", "c037_00",
    "c051_02",
]

PROTAGONISTS = {
    "c000_01", "c000_10", "c000_11", "c000_12", "c000_13", "c000_14",
    "c000_15", "c000_16", "c000_17", "c000_18",
    "c444_01", "c444_10", "c444_11",
}
BESPOKE_PROTECTED = {"c132_01", "c132_02"}


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def get_protected_set():
    import batch_upgrade_v11_all_goal as b11
    return set(b11.USER_KEEP_AS_IS) | PROTAGONISTS | BESPOKE_PROTECTED


def build_full_worklist(protected):
    import batch_nativerig_v3_families as bn
    families = bn.build_complete_target_manifest()
    jobs = []
    seen = set()

    def _add(vid, is_spa, is_chibi, label):
        if vid in seen or vid in protected or vid == "c066_01":
            return
        if not os.path.exists(os.path.join(GAME, f"{vid}.pck")):
            return
        jobs.append((vid, is_spa, is_chibi, label))
        seen.add(vid)

    # Order: characters -> spas -> chibis -> boss clones -> extra NPCs
    for f in families:
        for v, nm in f["male_skins"]:
            _add(v, False, False, nm)
    for f in families:
        for sv in f["spas"]:
            _add(sv, True, False, f"{f['base_char']}_温泉")
    for f in families:
        for p in f["puppets"]:
            lv = p.get("live2d_vid")
            if p.get("live2d_pck_exists") and lv:
                _add(lv, False, True, f"{f['base_char']}_动态人偶")
    for f in families:
        for bv in f["boss_clones"]:
            _add(bv, False, False, f"{f['base_char']}_boss")

    extra_assets = [
        ("m056_00", False, False, "NPC_m056_00"), ("m056_01", False, False, "NPC_m056_01"), ("m056_02", False, False, "NPC_m056_02"),
        ("sm056_01", True, False, "NPC_sm056_01"), ("xm056_10", False, True, "NPC_xm056_10"),
        ("m059_00", False, False, "NPC_m059_00"), ("m059_01", False, False, "NPC_m059_01"), ("m059_02", False, False, "NPC_m059_02"),
        ("sm059_01", True, False, "NPC_sm059_01"), ("v017_02", False, False, "NPC_v017_02"),
        ("xm038_10", False, True, "动态人偶_xm038_10"), ("xm051_10", False, True, "动态人偶_xm051_10"),
        ("xm057_10", False, True, "动态人偶_xm057_10"), ("xm077_10", False, True, "动态人偶_xm077_10"),
        ("xm224_10", False, True, "动态人偶_xm224_10"),
    ]
    for v, isp, icb, nm in extra_assets:
        _add(v, isp, icb, nm)
    return jobs


_S = None


def worker_init():
    global _S
    import l2d_runtime as R
    _S = R.L2DSession()


def process_one(job):
    vid, is_spa, is_chibi, label, deploy, protected_list, skip_sheets = job
    protected = set(protected_list)
    import build_natural_v12 as B12
    import harness_v12 as H12

    out_dir = os.path.join(STAGING_V12, vid)
    os.makedirs(out_dir, exist_ok=True)
    res = {"vid": vid, "label": label, "pass": False, "deployed": False, "t0": time.strftime("%H:%M:%S")}
    try:
        if vid in protected or vid == "c066_01":
            raise RuntimeError(f"Protected model {vid} cannot be overwritten by v12 batch")
        meta = B12.build_v12(vid, out_dir, is_spa=is_spa, is_chibi=is_chibi, save_clean_art=True)
        rep = H12.run_v12(meta["out_pck"], meta["orig_pck"], out_dir, meta=meta, session=_S, make_sheets=not skip_sheets)
        res["pass"] = bool(rep["pass"])
        res["fails"] = rep["fails"]
        res["checks"] = rep["checks"]
        res["svd"] = [meta["sigma_min"], meta["sigma_max"]]
        res["head_neck_svd"] = [meta["head_neck_sigma_min"], meta["head_neck_sigma_max"]]
        res["motion_ptp_px"] = meta["motion_ptp_px"]
        res["white_pockets_punched"] = meta["white_pockets_punched"]
        res["pck"] = meta["out_pck"]
        res["hero"] = os.path.join(out_dir, "hero_v12_720x900.png")

        if res["pass"] and deploy:
            cur = os.path.join(GAME, f"{vid}.pck")
            os.makedirs(BACKUP, exist_ok=True)
            bk = os.path.join(BACKUP, f"{vid}.pck")
            if not os.path.exists(bk) and os.path.exists(cur):
                shutil.copy2(cur, bk)
            tmp = cur + ".v12_tmp"
            shutil.copy2(meta["out_pck"], tmp)
            os.replace(tmp, cur)
            res["deployed"] = True
            res["deployed_sha"] = sha256_file(cur)
            with open(os.path.join(STAGING_V12, "deploy_log_v12.txt"), "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} DEPLOY_V12 {vid} svd={res['svd']} ptp={res['motion_ptp_px']}\n")
    except Exception as e:
        res["error"] = f"{type(e).__name__}: {e}"
        res["trace"] = traceback.format_exc()[-1800:]
    res["t1"] = time.strftime("%H:%M:%S")
    json.dump(res, open(os.path.join(out_dir, "result_v12.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2, default=str)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bench", action="store_true", help="Run only 9 benchmarks into staging/v12 (never deploys)")
    ap.add_argument("--all", action="store_true", help="Run full eligible target worklist")
    ap.add_argument("--vids", nargs="+", help="Run explicit vid list")
    ap.add_argument("--workers", type=int, default=7)
    ap.add_argument("--deploy", action="store_true", help="Deploy passing models into asset/character with backup")
    ap.add_argument("--skip-sheets", action="store_true")
    args = ap.parse_args()

    protected = get_protected_set()
    prot_list = sorted(protected)
    os.makedirs(STAGING_V12, exist_ok=True)

    if args.bench:
        deploy = False
        jobs = [(v, v.startswith(("sc", "sm")), v.startswith(("xc", "xm")), f"bench_{v}", False, prot_list, False) for v in BENCH_9]
    elif args.vids:
        deploy = bool(args.deploy)
        jobs = [(v, v.startswith(("sc", "sm")), v.startswith(("xc", "xm")), v, deploy, prot_list, args.skip_sheets) for v in args.vids]
    elif args.all:
        deploy = bool(args.deploy)
        base_jobs = build_full_worklist(protected)
        jobs = [(v, isp, icb, lbl, deploy, prot_list, args.skip_sheets) for (v, isp, icb, lbl) in base_jobs]
    else:
        ap.error("Specify --bench, --all, or --vids")

    print(f"[v12 Batch] total={len(jobs)} workers={args.workers} deploy={deploy} protected={len(protected)}", flush=True)
    t0 = time.time()
    passed, failed, deployed_cnt = 0, 0, 0
    results = []
    with mp.Pool(processes=min(args.workers, len(jobs)), initializer=worker_init) as pool:
        for idx, res in enumerate(pool.imap_unordered(process_one, jobs), 1):
            results.append(res)
            if res.get("pass"):
                passed += 1
            else:
                failed += 1
            if res.get("deployed"):
                deployed_cnt += 1
            status = "PASS" if res.get("pass") else f"FAIL({res.get('fails') or res.get('error')})"
            if idx % 10 == 0 or idx == len(jobs) or not res.get("pass"):
                print(
                    f"  [{idx:3d}/{len(jobs)}] {res['vid']:10s} {status} svd={res.get('svd')} "
                    f"ptp={res.get('motion_ptp_px')} pkts={res.get('white_pockets_punched')} "
                    f"pass={passed} fail={failed} dep={deployed_cnt} ({time.time()-t0:.1f}s)",
                    flush=True,
                )

    summary = {
        "total": len(results),
        "passed": passed,
        "failed": failed,
        "deployed": deployed_cnt,
        "elapsed_s": round(time.time() - t0, 1),
        "failed_vids": [r["vid"] for r in results if not r.get("pass")],
    }
    sum_tag = "bench" if args.bench else ("vids" if args.vids else "all")
    sum_p = os.path.join(STAGING_V12, f"batch_summary_{sum_tag}.json")
    json.dump({"summary": summary, "results": results}, open(sum_p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"[v12 DONE] {json.dumps(summary, ensure_ascii=False)}", flush=True)


if __name__ == "__main__":
    main()
