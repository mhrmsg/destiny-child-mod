"""
rollback_deployed.py — Lossless rollback & backup verifier for staging/_backup_before_deploy/.

Read-only verification (safe, writes nothing):
    python rollback_deployed.py --verify

Dry-run preview:
    python rollback_deployed.py --all --dry-run
    python rollback_deployed.py --vids c007_01 c012_00 --dry-run

Actual execution (only run when explicitly approved):
    python rollback_deployed.py --all
    python rollback_deployed.py --vids c007_01 c012_00
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
STAGING = os.path.join(ROOT, "staging")
V12 = os.path.join(STAGING, "v12")
BACKUP = os.path.join(STAGING, "_backup_before_deploy")
GAME = r"d:\code\workspace\gemini\dc_client_files\com.NextFloor.DestinyChild\files\asset\character"
PROTECTED_ALWAYS = {
    "c132_01", "c132_02",
    "c000_01", "c000_10", "c000_11", "c000_12", "c000_13", "c000_14",
    "c000_15", "c000_16", "c000_17", "c000_18", "c444_01", "c444_10", "c444_11",
}


def sha256_file(path):
    """Return SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_protected():
    """Return set of 57 protected vids (42 keep + 13 protagonist + c132_01/02)."""
    inv_p = os.path.join(STAGING, "00_inventory.json")
    prot = set(PROTECTED_ALWAYS)
    if os.path.exists(inv_p):
        inv = json.load(open(inv_p, encoding="utf-8"))
        for row in inv.get("rows", []):
            if row.get("in_keep") or row.get("protagonist"):
                prot.add(row["vid"])
    return prot


def find_deployed_vids():
    """Return sorted list of deployed v12 vids (and legacy results if v12 summary absent)."""
    v12_sum = os.path.join(V12, "batch_summary_final.json")
    if os.path.exists(v12_sum):
        data = json.load(open(v12_sum, encoding="utf-8"))
        return [r["vid"] for r in data.get("results", []) if r.get("deployed")]
    out = []
    if os.path.exists(V12):
        for vid in sorted(os.listdir(V12)):
            rp = os.path.join(V12, vid, "result_v12.json")
            if os.path.exists(rp) and json.load(open(rp, encoding="utf-8")).get("deployed"):
                out.append(vid)
    return out


def verify_backups(vids, protected):
    """Verify backup presence, readability, SHA status, and protected model safety."""
    ok_list = []
    issues = []
    for vid in vids:
        if vid in protected:
            issues.append((vid, "in_protected_set"))
            continue
        bk = os.path.join(BACKUP, f"{vid}.pck")
        cur = os.path.join(GAME, f"{vid}.pck")
        rp = os.path.join(V12, vid, "result_v12.json")
        if not os.path.exists(bk):
            issues.append((vid, f"missing_backup:{bk}"))
            continue
        if os.path.getsize(bk) < 1024:
            issues.append((vid, f"backup_too_small:{os.path.getsize(bk)}"))
            continue
        if not os.path.exists(cur):
            issues.append((vid, f"missing_game_target:{cur}"))
            continue
        bk_sha = sha256_file(bk)
        cur_sha = sha256_file(cur)
        dep_sha = json.load(open(rp, encoding="utf-8")).get("deployed_sha") if os.path.exists(rp) else None
        ok_list.append({
            "vid": vid,
            "bk_path": bk,
            "bk_size": os.path.getsize(bk),
            "bk_sha": bk_sha,
            "cur_sha": cur_sha,
            "matches_deployed_sha": (cur_sha == dep_sha) if dep_sha else None,
        })
    c066_bk = os.path.join(BACKUP, "c066_01.pck.before_v12_deploy")
    if not os.path.exists(c066_bk):
        c066_bk = os.path.join(BACKUP, "c066_01.pck")
    c066_ok = os.path.exists(c066_bk) and os.path.getsize(c066_bk) > 1024
    return ok_list, issues, c066_ok, c066_bk


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true", help="Read-only backup integrity verification")
    ap.add_argument("--all", action="store_true", help="Target all deployed v12 models (+ c066_01)")
    ap.add_argument("--vids", nargs="+", help="Specific vids to restore")
    ap.add_argument("--from-orig", action="store_true", help="Restore from game dir <vid>.pck.orig instead of _backup_before_deploy")
    ap.add_argument("--dry-run", action="store_true", help="Print plan without writing to game directory")
    args = ap.parse_args()

    protected = load_protected()
    deployed = find_deployed_vids()
    ok_rows, issues, c066_ok, c066_bk = verify_backups(deployed, protected)

    print(f"Protected models count: {len(protected)}")
    print(f"Deployed v12 models:    {len(deployed)}")
    print(f"Backups verified OK:    {len(ok_rows)}/{len(deployed)} | issues: {len(issues)} | c066_01 backup OK: {c066_ok}")
    if issues:
        print("BACKUP ISSUES:", issues)
        sys.exit(2)

    if args.verify:
        mismatch_sha = [r["vid"] for r in ok_rows if r["matches_deployed_sha"] is False]
        print(f"Game SHA matches deployed_sha: {len(ok_rows) - len(mismatch_sha)}/{len(ok_rows)} (mismatches={mismatch_sha})")
        return

    if args.vids:
        targets = [v for v in args.vids if v not in protected]
    elif args.all:
        targets = [r["vid"] for r in ok_rows] + (["c066_01"] if c066_ok else [])
    else:
        ap.error("Specify --verify, --all, or --vids ...")

    restored = 0
    for vid in targets:
        if vid in protected:
            print(f"SKIP protected {vid}")
            continue
        if vid == "c066_01":
            src = os.path.join(GAME, "c066_01.pck.orig") if args.from_orig else c066_bk
        else:
            src = os.path.join(GAME, f"{vid}.pck.orig") if args.from_orig else os.path.join(BACKUP, f"{vid}.pck")
        dst = os.path.join(GAME, f"{vid}.pck")
        if not os.path.exists(src):
            print(f"MISSING source for {vid}: {src}")
            continue
        if args.dry_run:
            print(f"[DRY-RUN] restore {vid}: {src} -> {dst} ({os.path.getsize(src)} bytes)")
        else:
            tmp = dst + ".rb_tmp"
            shutil.copy2(src, tmp)
            os.replace(tmp, dst)
            restored += 1

    print(f"Rollback {'dry-run ' if args.dry_run else ''}done: targets={len(targets)}, restored={restored}")
    if not args.dry_run and restored:
        with open(os.path.join(STAGING, "deploy_log_rollback.txt"), "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} ROLLBACK count={restored} targets={','.join(targets)}\n")


if __name__ == "__main__":
    main()
