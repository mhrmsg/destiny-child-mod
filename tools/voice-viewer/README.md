# 语音盲听查看器 & 配音母带管线 (`voice-viewer`)

包含两套独立模块：本地网页版多方案语音盲听对比器，以及韩配/日配/母带响度处理流水线脚本。

## 目录结构
- `audition/`：**语音盲听查看器**
  - `serve_audition.py`：轻量本地 HTTP 服务（默认端口 `18766`，可通过 `DC_AUDITION_PORT` 修改）
  - `build_audition_html.py` + `index.html` + `audition.html` + `audition_meta.json`：生成并展示多方案语音盲听与原声对照界面
- `pipelines/`：**配音生成、克隆与母带标准化工具**
  - `studio_master_all.py` / `dc_audio_mastering_packager.py`：全量语音响度标准化（`-13.2 dB`）与封包
  - `run_mc_scheme_e.py` / `verify_mc_scheme_e.py` / `generate_mc_audition.py`：男主剧情语音批量克隆、试听包构建与全量解码校验
  - `voice_1to1_korean_va_cloner.py` / `indextts2_batch_runner.py` / `voice_s2s_female_converter.py` / `fix_loki_and_mc_voices.py`：1:1 韩配女声与新手/洛基配音重制工具
  - `build_jp_female_voice_pack.py` / `build_jp_scenario_voice_pack.py` / `patch_ingame_jp_voice_toggle.py`：日配语音包构建与游戏内切换补丁工具

## 快速启动语音盲听器
```bash
cd audition
python serve_audition.py
# 打开浏览器访问 http://127.0.0.1:18766/audition.html
```
*(仓库内不包含大体积 `.wav`/`.ogg` 音频本体，放置本地样本至 `audition/audio/` 后即可试听。)*
