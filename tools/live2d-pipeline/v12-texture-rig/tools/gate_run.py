"""gate_run.py <vid> [--ref pck] : build with configs/<vid>.json, harness vs orig (+ref), closeups for gate reports."""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_model as B  # noqa: E402
import harness as H  # noqa: E402
import closeup as C  # noqa: E402
import l2d_runtime as R  # noqa: E402

TOOLS = os.path.dirname(os.path.abspath(__file__))
STAGING = os.path.join(os.path.dirname(TOOLS), "staging")
GAME = B.GAME

ap = argparse.ArgumentParser()
ap.add_argument("vid")
ap.add_argument("--ref")
ap.add_argument("--tag", default="gen")
a = ap.parse_args()
vid = a.vid
out = os.path.join(STAGING, vid)
cp = os.path.join(TOOLS, "configs", f"{vid}.json")
cfg = json.load(open(cp, encoding="utf-8-sig")) if os.path.exists(cp) else {}
s = R.L2DSession()
meta = B.build(vid, cfg, out, session=s)
orig = os.path.join(GAME, f"{vid}.pck.orig")
cur = os.path.join(GAME, f"{vid}.pck")
rep = H.run(meta["out_pck"], orig, out, meta=meta, ref_pck=a.ref, cur_pck=None if a.ref else cur, session=s, tag=a.tag)
print(json.dumps({k: v for k, v in rep.items() if k != "per_pose"}, ensure_ascii=False, indent=1)[:4000])
# closeups: upper body + head poses
bv = meta["bake_vals"]
info = s.load(R.load_pck_assets(orig), scale=0.25)
hp = [p for p in info["params"] if H.is_head_param(p["id"])]
poses = [dict(bv)]
for p in hp[:3]:
    for v in (p["min"], p["max"]):
        d = dict(bv)
        d[p["id"]] = v
        poses.append(d)
rig = json.load(open(os.path.join(B.V31_CACHE, f"cubism21_v31_{vid}.json"), encoding="utf-8"))
import numpy as np  # noqa: E402
fm = [m for m in rig["meshes"] if m["id"] == meta["face_id"]][0]
w = np.array(fm["world_pts"]).reshape(-1, 2)
cx, cy = w.mean(axis=0)
hw = max(np.ptp(w[:, 0]), np.ptp(w[:, 1])) * 0.85
box = (cx - hw, cy - hw * 0.9, cx + hw, cy + hw * 1.3)
pk = [(orig, "orig")] + ([(a.ref, "approved")] if a.ref else [(cur, "game_now")]) + [(meta["out_pck"], "gen")]
C.closeup(os.path.join(out, f"closeup_head_{a.tag}.png"), pk, poses, box=box, scale=1.0, session=s, extra_bgs=[(255, 0, 255)])
ub = (cx - hw * 4.5, cy - hw * 1.6, cx + hw * 4.5, cy + hw * 9)
C.closeup(os.path.join(out, f"closeup_body_{a.tag}.png"), pk, [dict(bv)], box=ub, scale=0.7, session=s, extra_bgs=[(255, 0, 255), (40, 40, 48)])
s.close()
print("closeups:", os.path.join(out, f"closeup_head_{a.tag}.png"), os.path.join(out, f"closeup_body_{a.tag}.png"))
