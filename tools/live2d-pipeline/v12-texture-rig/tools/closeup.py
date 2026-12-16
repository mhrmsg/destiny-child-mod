"""closeup.py — side-by-side renders of several pcks at given poses, cropped to a canvas box.
python closeup.py out.png --box x0 y0 x1 y1 --pose rest --pose PARAM_X=30 --bg 255,255,255 pck1:label1 pck2:label2 ...
"""
import argparse
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import l2d_runtime as R  # noqa: E402
import harness as H  # noqa: E402


def parse_pose(s):
    if s in ("rest", ""):
        return {}
    out = {}
    for kv in s.split(";"):
        k, v = kv.split("=")
        out[k] = float(v)
    return out


def closeup(out, pcks, poses, box=None, bg=(255, 255, 255), scale=1.0, session=None, extra_bgs=None):
    own = session is None
    s = session or R.L2DSession()
    rows = []
    try:
        for pck, lab in pcks:
            s.load(R.load_pck_assets(pck), scale=scale)
            rr = s.render_many([{"vals": v} for v in poses])
            rows.append((lab, [im for im, _ in rr]))
    finally:
        if own:
            s.close()
    H0, W0 = rows[0][1][0].shape[:2]
    if box is None:
        box = (0, 0, W0 / scale, H0 / scale)
    x0, y0, x1, y1 = [int(round(v * scale)) for v in box]
    x0, x1 = max(0, x0), min(W0, x1)
    y0, y1 = max(0, y0), min(H0, y1)
    tw, th = x1 - x0, y1 - y0
    bgs = [bg] + list(extra_bgs or [])
    sheet = Image.new("RGB", (len(poses) * len(bgs) * (tw + 4) + 110, len(rows) * (th + 4)), (128, 128, 128))
    dr = ImageDraw.Draw(sheet)
    for ri, (lab, ims) in enumerate(rows):
        dr.text((2, ri * (th + 4) + th // 2), lab, fill=(0, 0, 0))
        k = 0
        for b in bgs:
            for im in ims:
                c = H.composite(im, b)
                sheet.paste(Image.fromarray(c[y0:y1, x0:x1]), (110 + k * (tw + 4), ri * (th + 4)))
                k += 1
    sheet.save(out)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("pcks", nargs="+")
    ap.add_argument("--box", nargs=4, type=float)
    ap.add_argument("--pose", action="append", default=[])
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--magenta", action="store_true")
    a = ap.parse_args()
    pk = []
    for p in a.pcks:
        if "|" in p:
            path, lab = p.split("|", 1)
        else:
            path, lab = p, os.path.basename(p)
        pk.append((path, lab))
    poses = [parse_pose(x) for x in (a.pose or ["rest"])]
    closeup(a.out, pk, poses, box=a.box, scale=a.scale, extra_bgs=[(255, 0, 255)] if a.magenta else None)
    print(a.out)
