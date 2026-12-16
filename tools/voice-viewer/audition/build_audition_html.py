"""Builds self-contained audition.html & index.html from audition_meta.json."""
import json
import os

AUDITION_DIR = os.path.dirname(os.path.abspath(__file__))
META_PATH = os.path.join(AUDITION_DIR, "audition_meta.json")
OUT_AUDITION = os.path.join(AUDITION_DIR, "audition.html")
OUT_INDEX = os.path.join(AUDITION_DIR, "index.html")

HTML_TMPL = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>天命之子 · 男主（程肖宇声线）5方案盲听试听台</title>
<style>
  :root {
    --bg: #0b0d14;
    --panel: #131724;
    --panel2: #191f30;
    --border: #273049;
    --text: #eef2ff;
    --muted: #9aa5c4;
    --accent: #7c5cff;
    --accent2: #38bdf8;
    --good: #22c55e;
    --warn: #f59e0b;
    --bad: #ef4444;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; padding: 24px 18px 64px;
    background: radial-gradient(circle at top right, #1b1535 0%, var(--bg) 52%);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
    line-height: 1.5;
  }
  .wrap { max-width: 1220px; margin: 0 auto; }
  header {
    background: linear-gradient(135deg, rgba(124,92,255,.16), rgba(56,189,248,.10));
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 20px 24px;
    margin-bottom: 18px;
  }
  h1 { margin: 0 0 8px; font-size: 22px; letter-spacing: .3px; }
  .sub { color: var(--muted); font-size: 13.5px; margin: 0; }
  .toolbar {
    display: flex; flex-wrap: wrap; gap: 10px; align-items: center;
    margin-top: 14px; padding-top: 14px; border-top: 1px solid rgba(255,255,255,.08);
  }
  .btn {
    background: var(--panel2); color: var(--text); border: 1px solid var(--border);
    border-radius: 9px; padding: 7px 14px; font-size: 13px; cursor: pointer;
    transition: all .15s ease;
  }
  .btn:hover { border-color: var(--accent2); transform: translateY(-1px); }
  .btn.active { background: var(--accent); border-color: var(--accent); color: #fff; font-weight: 600; }
  .btn.good { background: rgba(34,197,94,.16); border-color: rgba(34,197,94,.5); color: #86efac; }
  .btn.good.picked { background: var(--good); color: #052e16; font-weight: 700; }
  .pill {
    display: inline-block; padding: 2px 9px; border-radius: 999px; font-size: 11.5px;
    background: rgba(56,189,248,.14); border: 1px solid rgba(56,189,248,.35); color: #bae6fd;
  }
  .pill.warn { background: rgba(245,158,11,.15); border-color: rgba(245,158,11,.4); color: #fde68a; }
  .pill.bad { background: rgba(239,68,68,.15); border-color: rgba(239,68,68,.4); color: #fca5a5; }
  .pill.good { background: rgba(34,197,94,.15); border-color: rgba(34,197,94,.4); color: #86efac; }

  .section-title {
    margin: 22px 0 10px; font-size: 15px; font-weight: 700; color: #cbd5e1;
    display: flex; align-items: center; gap: 8px;
  }

  /* Quick Matrix by Line */
  .matrix-tabs { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }
  .matrix-box {
    background: var(--panel); border: 1px solid var(--border); border-radius: 14px;
    padding: 14px 16px; margin-bottom: 22px;
  }
  .matrix-row {
    display: grid; grid-template-columns: 220px 1fr 220px 120px; gap: 12px; align-items: center;
    padding: 9px 10px; border-bottom: 1px solid rgba(255,255,255,.05);
  }
  .matrix-row:last-child { border-bottom: none; }
  @media (max-width: 860px) {
    .matrix-row { grid-template-columns: 1fr; gap: 6px; }
  }

  /* Scheme Cards */
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(360px, 1fr)); gap: 14px; }
  .card {
    background: var(--panel); border: 1px solid var(--border); border-radius: 15px;
    padding: 16px 18px; display: flex; flex-direction: column; gap: 10px;
    transition: border-color .18s ease, box-shadow .18s ease;
  }
  .card.picked { border-color: var(--good); box-shadow: 0 0 0 1px rgba(34,197,94,.45); }
  .card.ctrl { background: #11131d; border-style: dashed; }
  .card-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; }
  .card-title { font-size: 16px; font-weight: 700; margin: 0; }
  .meta-line { font-size: 12.5px; color: var(--muted); }
  .stats { display: flex; flex-wrap: wrap; gap: 6px; }
  .clip-item {
    background: var(--panel2); border: 1px solid rgba(255,255,255,.06);
    border-radius: 10px; padding: 10px 12px;
  }
  .clip-top { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 6px; }
  .clip-zh { font-size: 13.5px; font-weight: 600; color: #f8fafc; }
  .clip-scene { font-size: 11.5px; color: var(--muted); }
  audio { width: 100%; height: 34px; outline: none; }
  .ref-bar {
    display: flex; align-items: center; justify-content: space-between; gap: 8px;
    background: rgba(124,92,255,.08); border: 1px solid rgba(124,92,255,.25);
    border-radius: 9px; padding: 6px 10px; font-size: 12px;
  }
  .pick-bar {
    position: fixed; bottom: 14px; left: 50%; transform: translateX(-50%);
    background: rgba(19,23,36,.95); backdrop-filter: blur(10px);
    border: 1px solid var(--accent); border-radius: 999px;
    padding: 8px 18px; display: none; align-items: center; gap: 12px;
    box-shadow: 0 10px 30px rgba(0,0,0,.55); z-index: 99; font-size: 13px;
  }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>🎙️ 《天命之子》男主（程肖宇声线）5方案试听对比台</h1>
    <p class="sub">
      已定位旧版发闷原因：此前强制 <code>asetrate</code> 压频 + <code>c024</code> 偏暗低频把 2~8 kHz 泛音切掉，质心掉到 ~1100 Hz。
      下方 <b>A / B / C / D / E</b> 均<b>彻底弃用 asetrate</b>，保留 2~8 kHz 清亮咬字与情绪起伏，并对齐 <b>-13.2 dB</b> 商业手游标准。
    </p>
    <div class="toolbar">
      <span>格式：</span>
      <button class="btn active" id="fmtWav" onclick="setFmt('wav')">WAV 无损 (推荐试听)</button>
      <button class="btn" id="fmtOgg" onclick="setFmt('ogg')">OGG Vorbis (游戏实装同款)</button>
      <span style="margin-left:8px">模式：</span>
      <button class="btn" id="btnBlind" onclick="toggleBlind()">🙈 开启盲听模式（隐藏声优名）</button>
      <button class="btn" onclick="stopAll()">⏹ 停止全部播放</button>
      <span class="pill">快捷键：点击任意播放器会自动互斥暂停其他声音</span>
    </div>
  </header>

  <div class="section-title">⚡ 同句横向盲听矩阵（选定 1 句台词，连续点播 7 个版本秒对比）</div>
  <div class="matrix-box">
    <div class="matrix-tabs" id="matrixTabs"></div>
    <div id="matrixQuote" style="font-size:14px;font-weight:700;margin-bottom:10px;color:#e0e7ff;"></div>
    <div id="matrixRows"></div>
  </div>

  <div class="section-title">📌 对照组（点击对比「原版少年音」与「旧版闷声」）</div>
  <div class="grid" id="ctrlGrid"></div>

  <div class="section-title">✨ 5 组全新「清亮年轻帅气」候选方案（请挑选最满意的一组）</div>
  <div class="grid" id="schemeGrid"></div>
</div>

<div class="pick-bar" id="pickBar">
  <span id="pickText">已选定：</span>
  <button class="btn active" onclick="copyPick()">复制选择结果给 AI</button>
</div>

<script>
const DATA = __AUDITION_META_JSON__;
let curFmt = "wav";
let blindMode = false;
let activeLineId = DATA.lines[0].id;
let pickedKey = localStorage.getItem("dc_mc_audition_pick") || "";

function bindExclusivePlay() {
  document.querySelectorAll("audio").forEach(a => {
    a.onplay = () => {
      document.querySelectorAll("audio").forEach(other => {
        if (other !== a && !other.paused) other.pause();
      });
    };
  });
}

function stopAll() {
  document.querySelectorAll("audio").forEach(a => { a.pause(); a.currentTime = 0; });
}

function setFmt(f) {
  curFmt = f;
  document.getElementById("fmtWav").classList.toggle("active", f === "wav");
  document.getElementById("fmtOgg").classList.toggle("active", f === "ogg");
  renderAll();
}

function toggleBlind() {
  blindMode = !blindMode;
  const b = document.getElementById("btnBlind");
  b.classList.toggle("active", blindMode);
  b.textContent = blindMode ? "👁️ 已开启盲听（点此揭晓声优）" : "🙈 开启盲听模式（隐藏声优名）";
  renderAll();
}

function selectLine(lid) {
  activeLineId = lid;
  renderMatrix();
}

function pickScheme(key, name) {
  pickedKey = key;
  localStorage.setItem("dc_mc_audition_pick", key);
  renderAll();
  const bar = document.getElementById("pickBar");
  bar.style.display = "flex";
  document.getElementById("pickText").textContent = `已选定：方案 ${key}（${name}）`;
}

function copyPick() {
  const s = DATA.schemes.find(x => x.key === pickedKey);
  if (!s) return;
  const txt = `我试听对比后选择【方案 ${s.key}】（${s.name} / ${s.char_ref} / ${s.va_name}），请用这套声线与参数重跑全量男主语音！`;
  navigator.clipboard?.writeText(txt).then(() => {
    alert("已复制回复话术到剪贴板，直接粘贴发给 AI 即可：\n\n" + txt);
  }).catch(() => prompt("请复制下方内容发给 AI：", txt));
}

function renderMatrix() {
  const tabs = document.getElementById("matrixTabs");
  tabs.innerHTML = DATA.lines.map(l =>
    `<button class="btn ${l.id === activeLineId ? 'active' : ''}" onclick="selectLine('${l.id}')">${l.id}.ogg · ${l.scene}</button>`
  ).join("");

  const lineObj = DATA.lines.find(l => l.id === activeLineId);
  document.getElementById("matrixQuote").textContent = `当前对比台词（${lineObj.fn}）：「${lineObj.zh}」`;

  const allRows = [
    ...DATA.controls.map(c => ({ key: c.key, label: c.name, sub: c.key === 'OLD' ? '⚠️ 发闷旧版' : '原版韩配', clip: c.clips[activeLineId], isCtrl: true })),
    ...DATA.schemes.map((s, idx) => ({
      key: s.key,
      label: blindMode ? `盲听候选 #${idx + 1}` : `${s.name}`,
      sub: blindMode ? s.style_tag : `${s.char_ref} · ${s.va_name}`,
      clip: s.clips[activeLineId],
      isCtrl: false
    }))
  ];

  document.getElementById("matrixRows").innerHTML = allRows.map(r => {
    const m = r.clip.metrics || {};
    const src = r.clip[curFmt];
    const badgeCls = r.key === 'OLD' ? 'bad' : (r.isCtrl ? 'warn' : 'good');
    return `
      <div class="matrix-row">
        <div>
          <div style="font-weight:700;font-size:13.5px">${r.label}</div>
          <div style="font-size:11.5px;color:var(--muted)">${r.sub}</div>
        </div>
        <audio controls preload="none" src="${src}"></audio>
        <div class="stats">
          <span class="pill ${badgeCls}">F0 ${m.f0_med ?? '-'} Hz</span>
          <span class="pill">质心 ${m.centroid ?? '-'} Hz</span>
          <span class="pill">高频 ${m.hi_2k_8k_pct ?? '-'}%</span>
        </div>
        <div style="font-size:12px;color:var(--muted);text-align:right">
          ${m.dur ?? '-'}s · ${m.mean_db ?? '-'} dB
        </div>
      </div>`;
  }).join("");
}

function renderCardClips(clipsObj) {
  return DATA.lines.map(l => {
    const c = clipsObj[l.id];
    const m = c.metrics || {};
    return `
      <div class="clip-item">
        <div class="clip-top">
          <div>
            <div class="clip-zh">「${l.zh}」</div>
            <div class="clip-scene">${l.fn} · ${l.scene}</div>
          </div>
          <span class="pill">F0 ${m.f0_med ?? '-'} Hz · 质心 ${m.centroid ?? '-'} Hz</span>
        </div>
        <audio controls preload="none" src="${c[curFmt]}"></audio>
      </div>`;
  }).join("");
}

function renderGrids() {
  document.getElementById("ctrlGrid").innerHTML = DATA.controls.map(c => `
    <div class="card ctrl">
      <div class="card-head">
        <div>
          <h3 class="card-title">${c.name}</h3>
          <div class="meta-line">${c.desc}</div>
        </div>
        <span class="pill ${c.key === 'OLD' ? 'bad' : 'warn'}">${c.key}</span>
      </div>
      ${renderCardClips(c.clips)}
    </div>
  `).join("");

  document.getElementById("schemeGrid").innerHTML = DATA.schemes.map((s, idx) => {
    const isPicked = pickedKey === s.key;
    const title = blindMode ? `盲听候选 #${idx + 1}（${s.style_tag}）` : s.name;
    const sub = blindMode ? `风格方向：${s.style_tag}` : `参考：${s.char_ref} ｜ 声优：${s.va_name}`;
    const refHtml = blindMode ? "" : `
      <div class="ref-bar">
        <span>🎤 参考声优原声干音 (F0 ${s.ref_metrics?.f0_med ?? '-'} Hz)</span>
        <audio controls preload="none" src="${curFmt === 'wav' ? s.ref_wav : s.ref_ogg}" style="width:210px;height:28px"></audio>
      </div>`;
    return `
      <div class="card ${isPicked ? 'picked' : ''}">
        <div class="card-head">
          <div>
            <h3 class="card-title">${title}</h3>
            <div class="meta-line">${sub}</div>
          </div>
          <button class="btn good ${isPicked ? 'picked' : ''}" onclick="pickScheme('${s.key}', '${s.name}')">
            ${isPicked ? '✅ 已选定' : '选这组'}
          </button>
        </div>
        <div class="stats">
          <span class="pill good">平均 F0: ${s.avg_f0 ?? '-'} Hz</span>
          <span class="pill">平均质心: ${s.avg_centroid ?? '-'} Hz</span>
          <span class="pill">2~8kHz 明亮度: ${s.avg_hi_pct ?? '-'}%</span>
          <span class="pill">响度: -13.2 dB</span>
        </div>
        <div class="meta-line">${blindMode ? '（盲听模式中已隐藏处理细节与声优，点上方“揭晓声优”查看）' : s.desc}</div>
        ${refHtml}
        ${renderCardClips(s.clips)}
      </div>`;
  }).join("");
}

function renderAll() {
  renderMatrix();
  renderGrids();
  bindExclusivePlay();
  if (pickedKey) {
    const s = DATA.schemes.find(x => x.key === pickedKey);
    if (s) {
      document.getElementById("pickBar").style.display = "flex";
      document.getElementById("pickText").textContent = `已选定：方案 ${s.key}（${s.name}）`;
    }
  }
}

renderAll();
</script>
</body>
</html>
"""


def main():
    meta_str = open(META_PATH, "r", encoding="utf-8").read()
    html = HTML_TMPL.replace("__AUDITION_META_JSON__", meta_str)
    open(OUT_AUDITION, "w", encoding="utf-8").write(html)
    open(OUT_INDEX, "w", encoding="utf-8").write(html)
    print(f"[OK] Built {OUT_AUDITION} & {OUT_INDEX}")


if __name__ == "__main__":
    main()
