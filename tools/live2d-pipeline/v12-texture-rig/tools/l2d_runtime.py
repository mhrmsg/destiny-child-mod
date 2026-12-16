"""
Headless Cubism 2.1 runtime session (live2d.min.js in Chrome via Playwright).

One browser per process; load a .pck once, then evaluate many poses:
  - set any parameter values (others at default), optional parts opacity
  - get transformed points of all drawables
  - render RGBA at a fixed canvas scale (canvas coords * scale == pixel coords)
Motions are sampled deterministically by parsing the .mtn text (no wall clock).
"""
import base64
import io
import os
import re
import sys

import numpy as np
from PIL import Image

VIEWER_DIR = r"d:\code\workspace\gemini\dc_model_viewer"
if VIEWER_DIR not in sys.path:
    sys.path.insert(0, VIEWER_DIR)
from moc_renderer import read_pck_entries  # noqa: E402

SDK_JS = os.path.join(VIEWER_DIR, "static", "live2d.min.js")
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

JS_ENGINE = r"""
window.__L = {
  async load(b64Moc, texUrls, W, H) {
    if (!window.__gl) {
      const off = document.createElement('canvas');
      off.id = 'l2dc';
      document.body.appendChild(off);
      window.__cv = off;
    }
    const off = window.__cv;
    off.width = W; off.height = H;
    const gl = off.getContext('webgl', { premultipliedAlpha: true, preserveDrawingBuffer: true, alpha: true });
    window.__gl = gl;
    Live2D.init();
    Live2D.setGL(gl);
    const mocBuf = Uint8Array.from(atob(b64Moc), c => c.charCodeAt(0)).buffer;
    const m = Live2DModelWebGL.loadModel(mocBuf);
    m.setGL(gl);
    if (window.__texs) { for (const t of window.__texs) gl.deleteTexture(t); }
    window.__texs = [];
    for (let ti = 0; ti < texUrls.length; ti++) {
      const im = await new Promise((res, rej) => { const i = new Image(); i.onload = () => res(i); i.onerror = rej; i.src = texUrls[ti]; });
      const tex = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, 1);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, 1);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, im);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_NEAREST);
      gl.generateMipmap(gl.TEXTURE_2D);
      m.setTexture(ti, tex);
      window.__texs.push(tex);
    }
    window.__m = m;
    const ctx = m.getModelContext();
    m.update();
    const params = [];
    for (let pi = 0; pi < ctx._$pb.length; pi++) {
      const pe = ctx._$pb[pi];
      if (!pe) continue;
      const pid = pe.id ? (pe.id.id || String(pe.id)) : String(pi);
      params.push({ idx: pi, id: pid, def: ctx.getParamFloat(pi), min: ctx.getParamMin(pi), max: ctx.getParamMax(pi) });
    }
    window.__params = params;
    const cw = m.getCanvasWidth(), ch = m.getCanvasHeight();
    window.__cwch = [cw, ch];
    // canvas coords -> clip space 1:1 (pixel = coord * W / cw)
    m.setMatrix([2 / cw, 0, 0, 0, 0, -2 / ch, 0, 0, 0, 0, 1, 0, -1, 1, 0, 1]);
    // parts
    const parts = [];
    try {
      const pl = ctx._$F2 || ctx._$Xr || [];
    } catch (e) {}
    return { cw, ch, params };
  },
  setPose(vals, partsOp) {
    const m = window.__m;
    const ctx = m.getModelContext();
    for (const p of window.__params) ctx.setParamFloat(p.idx, p.def);
    for (const k in vals) { try { m.setParamFloat(k, vals[k]); } catch (e) {} }
    if (partsOp) { for (const k in partsOp) { try { m.setPartsOpacity(k, partsOp[k]); } catch (e) {} } }
    m.update();
  },
  drawables() {
    const m = window.__m;
    const ctx = m.getModelContext();
    const out = [];
    for (let i = 0; i < ctx._$aS.length; i++) {
      const dd = ctx._$aS[i], dc = ctx._$8b[i];
      if (!dd || !dc || typeof dd.getTextureNo !== 'function') continue;
      const id = String(dd._$gP ? (dd._$gP.id || dd._$gP) : ('M_' + i));
      const op = dc.getOpacity ? dc.getOpacity() : ((dc._$7s ?? 1.0) * (dc.baseOpacity ?? 1.0));
      const pts = dc.getTransformedPoints();
      out.push({ idx: i, id, tex_no: dd.getTextureNo(), nv: dd.getNumPoints(), op: op, draw_order: (dc._$Us ?? 500), pts: Array.from(pts || []) });
    }
    return out;
  },
  render() {
    const m = window.__m, gl = window.__gl, cv = window.__cv;
    gl.viewport(0, 0, cv.width, cv.height);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    m.draw();
    return cv.toDataURL('image/png');
  },
  async renderMany(poses, wantPts) {
    const out = [];
    for (const ps of poses) {
      this.setPose(ps.vals || {}, ps.parts || null);
      const r = { png: this.render() };
      if (wantPts) r.d = this.drawables();
      out.push(r);
    }
    return out;
  }
};
"""


def parse_mtn(mtn_bytes):
    """Returns (fps, {param_id: np.array(values)}, {part_id: np.array}) from Live2D Animator text."""
    txt = bytes(mtn_bytes).decode("utf-8", "ignore")
    fps = 30.0
    params, parts = {}, {}
    for ln in txt.splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        if ln.startswith("$fps="):
            try:
                fps = float(ln.split("=", 1)[1])
            except Exception:
                pass
            continue
        if ln.startswith("$"):
            continue
        if "=" not in ln:
            continue
        k, v = ln.split("=", 1)
        try:
            arr = np.array([float(x) for x in v.split(",") if x.strip() != ""], dtype=np.float64)
        except Exception:
            continue
        if not len(arr):
            continue
        if k.startswith("VISIBLE:"):
            parts[k[len("VISIBLE:"):]] = arr
        elif k.startswith("PARTS_VISIBLE:"):
            parts[k[len("PARTS_VISIBLE:"):]] = arr
        elif ":" in k:
            continue
        else:
            params[k] = arr
    return fps, params, parts


def mtn_num_frames(mtn):
    _, params, parts = mtn
    n = 1
    for a in list(params.values()) + list(parts.values()):
        n = max(n, len(a))
    return n


def mtn_pose_at(mtn, frame):
    _, params, parts = mtn
    vals = {k: float(a[min(frame, len(a) - 1)]) for k, a in params.items()}
    pv = {k: float(a[min(frame, len(a) - 1)]) for k, a in parts.items()}
    return vals, pv


def load_pck_assets(pck_path):
    _, ents = read_pck_entries(pck_path)
    moc = [bytes(e["data"]) for e in ents if bytes(e["data"][:3]) == b"moc"]
    pngs = [bytes(e["data"]) for e in ents if bytes(e["data"][:4]) == b"\x89PNG"]
    mtns = [bytes(e["data"]) for e in ents if bytes(e["data"][:8]) == b"# Live2D"]
    return {"moc": moc[0] if moc else None, "pngs": pngs, "mtns": mtns}


class L2DSession:
    def __init__(self):
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        kw = {"headless": True, "args": ["--use-gl=angle", "--enable-webgl", "--ignore-gpu-blocklist"]}
        if os.path.exists(CHROME):
            kw["executable_path"] = CHROME
        self._browser = self._pw.chromium.launch(**kw)
        self._page = self._browser.new_page()
        self._page.set_content("<html><body style='margin:0'></body></html>")
        self._page.add_script_tag(path=SDK_JS)
        self._page.evaluate(JS_ENGINE)
        self.info = None

    def close(self):
        try:
            self._browser.close()
        finally:
            self._pw.stop()

    def load(self, assets, scale=0.5, moc_override=None, pngs_override=None):
        moc = moc_override if moc_override is not None else assets["moc"]
        pngs = pngs_override if pngs_override is not None else assets["pngs"]
        urls = ["data:image/png;base64," + base64.b64encode(p).decode("ascii") for p in pngs]
        # need cw/ch first: load once at tiny size, then resize
        info = self._page.evaluate(
            "async (a) => await window.__L.load(a.moc, a.urls, a.W, a.H)",
            {"moc": base64.b64encode(moc).decode("ascii"), "urls": urls, "W": 64, "H": 64},
        )
        W, H = int(round(info["cw"] * scale)), int(round(info["ch"] * scale))
        info = self._page.evaluate(
            "async (a) => await window.__L.load(a.moc, a.urls, a.W, a.H)",
            {"moc": base64.b64encode(moc).decode("ascii"), "urls": urls, "W": W, "H": H},
        )
        info["W"], info["H"], info["scale"] = W, H, scale
        info["param_by_id"] = {p["id"]: p for p in info["params"]}
        self.info = info
        return info

    def render_many(self, poses, want_pts=False, chunk=12):
        """poses: list of {'vals':{id:val}, 'parts':{id:op}} -> list of (rgba np.uint8, drawables or None)"""
        out = []
        for i in range(0, len(poses), chunk):
            res = self._page.evaluate(
                "async (a) => await window.__L.renderMany(a.p, a.w)", {"p": poses[i:i + chunk], "w": bool(want_pts)}
            )
            for r in res:
                raw = base64.b64decode(r["png"].split(",", 1)[1])
                im = np.array(Image.open(io.BytesIO(raw)).convert("RGBA"))
                out.append((im, r.get("d")))
        return out

    def drawables_at(self, vals=None, parts=None):
        self._page.evaluate("(a) => window.__L.setPose(a.v, a.p)", {"v": vals or {}, "p": parts})
        return self._page.evaluate("() => window.__L.drawables()")
