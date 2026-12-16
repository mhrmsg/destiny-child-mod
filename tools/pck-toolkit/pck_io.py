"""Self-contained Destiny Child PCK reader/writer (AES-ECB + Yappy).
Reusable by story-modifier, model-viewer, pck-toolkit, and character-sdk.
"""
import os
import sys
import struct

_HERE = os.path.dirname(os.path.abspath(__file__))
_PCK_TOOLS = os.path.join(_HERE, "pck_tools")
if _PCK_TOOLS not in sys.path:
    sys.path.insert(0, _PCK_TOOLS)

import pck_crypt
import yappy


def read_pck(path):
    with open(path, "rb") as f:
        hdr = f.read(8)
        n = struct.unpack("<i", f.read(4))[0]
        toc = [list(struct.unpack("<8sbiiii", f.read(25))) for _ in range(n)]
        ents = []
        for hb, fl, off, szp, sz, extra in toc:
            f.seek(off)
            stored = f.read(szp)
            ents.append({"hash": hb, "flag": fl, "stored": stored, "sz": sz, "extra": extra})
    return hdr, ents


def decode(e):
    r, fl, sz = e["stored"], e["flag"], e["sz"]
    if fl == 1:
        r = yappy.yappy_uncompress(r, sz)
    elif fl == 2:
        r = pck_crypt.decrypt(r)[:sz]
    elif fl == 3:
        r = yappy.yappy_uncompress(pck_crypt.decrypt(r), sz)[:sz]
    return r


def write_pck(path, hdr, ents):
    n = len(ents)
    off = 12 + 25 * n
    out = bytearray(hdr) + struct.pack("<i", n)
    for e in ents:
        out += struct.pack("<8sbiiii", e["hash"], e["flag"], off, len(e["stored"]), e["sz"], e["extra"])
        off += len(e["stored"])
    for e in ents:
        out += e["stored"]
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as f:
        f.write(bytes(out))


def set_raw(e, data):
    e["flag"] = 0
    e["stored"] = data
    e["sz"] = len(data)
