"""
run_batch.py — parallel build + harness (+ optional deploy with backup) over a worklist.

python run_batch.py --list vids.txt --workers 7 [--deploy] [--tag gen]
Per model: staging/<vid>/<vid>.pck, harness_<tag>.json, sheet_<tag>_{white,magenta,dark}.png, result.json,
configs/<vid>.json (the only per-model input). Max 3 builds per model (initial + 2 auto-fix attempts).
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

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
STAGING = os.path.join(ROOT, "staging")
CONFIGS = os.path.join(TOOLS, "configs")
GAME = r"d:\code\workspace\gemini\dc_client_files\com.NextFloor.DestinyChild\files\asset\character"
BACKUP = os.path.join(STAGING, "_backup_before_deploy")
PROTECTED_EXTRA = {"c132_01", "c132_02", "c066_01"}


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def fix_cfg(cfg, fails, attempt):
    c = dict(cfg)
    f = " ".join(fails)
    if "leak:" in f or "rest_holes" in f:
        c["slim_strength"] = 0.5 if attempt == 1 else 0.0
        if attempt >= 2:
            c["trim_enabled"] = False
    if "neck" in f:
        c["neck_tuck"] = c.get("neck_tuck", 14) + 12
        c["chin_margin"] = c.get("chin_margin", 4) + 4
    if "crown" in f:
        c["chin_margin"] = c.get("chin_margin", 4) + 6
    return c


_S = None


def worker_init():
    global _S
    import l2d_runtime as R
    _S = R.L2DSession()


def process(job):
    vid, deploy, tag, protected = job
    import build_model as B
    import harness as H
    out = os.path.join(STAGING, vid)
    os.makedirs(out, exist_ok=True)
    os.makedirs(CONFIGS, exist_ok=True)
    cp = os.path.join(CONFIGS, f"{vid}.json")
    if os.path.exists(cp):
        cfg = json.load(open(cp, encoding="utf-8-sig"))
    else:
        cfg = {}
    res = {"vid": vid, "attempts": [], "pass": False, "deployed": False, "t0": time.strftime("%H:%M:%S")}
    logs = []
    try:
        if vid in protected:
            raise RuntimeError("protected model - refusing")
        orig = os.path.join(GAME, f"{vid}.pck.orig")
        cur = os.path.join(GAME, f"{vid}.pck")
        for attempt in range(3):
            meta = B.build(vid, cfg, out, session=_S, log=logs.append)
            rep = H.run(meta["out_pck"], orig, out, meta=meta, cur_pck=cur, session=_S, tag=tag, sheet=True)
            res["attempts"].append({"cfg": cfg, "pass": rep["pass"], "fails": rep["fails"][:30], "checks": rep["checks"],
                                    "leak_pass": rep["leak_pass"], "n_poses": rep["n_poses"]})
            if rep["pass"]:
                res["pass"] = True
                break
            if attempt < 2:
                cfg = fix_cfg(cfg, rep["fails"], attempt + 1)
        json.dump(cfg, open(cp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        res["sheets"] = [os.path.join(out, f"sheet_{tag}_{b}.png") for b in ("white", "magenta", "dark")]
        res["pck"] = os.path.join(out, f"{vid}.pck")
        if res["pass"] and deploy:
            os.makedirs(BACKUP, exist_ok=True)
            bk = os.path.join(BACKUP, f"{vid}.pck")
            if not os.path.exists(bk):
                shutil.copy2(cur, bk)
            if sha(bk) != sha(cur) and not os.path.exists(bk + ".first"):
                # current changed since first backup (should not happen) -> keep a second copy
                shutil.copy2(cur, bk + ".later")
            tmp = cur + ".stg_tmp"
            shutil.copy2(res["pck"], tmp)
            os.replace(tmp, cur)
            res["deployed"] = True
            res["deployed_sha"] = sha(cur)
            with open(os.path.join(STAGING, "deploy_log.txt"), "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} DEPLOY {vid} backup={bk}\n")
    except Exception as e:
        res["error"] = f"{type(e).__name__}: {e}"
        res["trace"] = traceback.format_exc()[-2000:]
    res["log"] = logs[-10:]
    res["t1"] = time.strftime("%H:%M:%S")
    json.dump(res, open(os.path.join(out, "result.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", required=True)
    ap.add_argument("--workers", type=int, default=7)
    ap.add_argument("--deploy", action="store_true")
    ap.add_argument("--tag", default="gen")
    ap.add_argument("--progress", default=os.path.join(STAGING, "batch_progress.json"))
    a = ap.parse_args()
    vids = [l.strip() for l in open(a.list, encoding="utf-8") if l.strip() and not l.startswith("#")]
    inv = json.load(open(os.path.join(STAGING, "00_inventory.json"), encoding="utf-8"))
    protected = set(PROTECTED_EXTRA)
    for r in inv["rows"]:
        if r.get("in_keep") or r.get("protagonist"):
            protected.add(r["vid"])
    vids = [v for v in vids if v not in protected]
    done = []
    t0 = time.time()
    with mp.Pool(a.workers, initializer=worker_init) as pool:
        for res in pool.imap_unordered(process, [(v, a.deploy, a.tag, protected) for v in vids]):
            done.append({k: res.get(k) for k in ("vid", "pass", "deployed", "error", "t0", "t1")} | {
                "fails": (res["attempts"][-1]["fails"] if res.get("attempts") else []),
                "n_attempts": len(res.get("attempts", []))})
            prog = {"total": len(vids), "done": len(done), "passed": sum(1 for d in done if d["pass"]),
                    "deployed": sum(1 for d in done if d["deployed"]), "errors": sum(1 for d in done if d.get("error")),
                    "elapsed_min": round((time.time() - t0) / 60, 1), "items": done}
            json.dump(prog, open(a.progress, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            print(f"[{len(done)}/{len(vids)}] {res['vid']} pass={res['pass']} dep={res['deployed']} err={res.get('error','')}", flush=True)


if __name__ == "__main__":
    main()
