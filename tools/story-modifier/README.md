# 剧情修改器 & 演出对比预览器 (`story-modifier`)

面向《天命之子 (Destiny Child)》`asset/scenario/script.pck`（3,754 份 JSON 剧情脚本）与 `locale.pck` 的**文本 + 表演方式导演级批量改造与可视化对比工具**。

## 目录结构
- `scripts/`：全流程构建与质检脚本（均复用仓库内 `tools/pck-toolkit/pck_io.py`，无外部私有依赖）
  - `build_role_dictionary.py`：生成全游角色性别/人设/推荐表情词典
  - `build_locale_ml.py`：改造 `locale.pck` 内 7 张核心文本表（书名、档案、大厅台词、温泉台词等）
  - `build_script_ml.py` + `tier_a_*.py`：Tier A 核心剧情导演级精修（含引擎原生 `branch` + `jump_phase` Galgame 互动分支）+ Tier B 全量 3,754 份脚本对白与演出字段（`facial` / `distance` / `screen_effect` / `before_effect` / `voiceid`）同步升级
  - `run_qa_audit.py`：7 项自动化 QA 校验（JSON 合法性、TOC 哈希一致、富文本标签闭合、分支跳转零死链、现网文件 SHA-256 只读核验）
- `preview/`：零第三方依赖的本地网页剧场预览与 Diff 对比工坊（`preview_server.py` + `preview.html` + `启动独立预览器.bat`）
- `config/`：默认角色与人设词典（`role_ml_dictionary.json`）
- `showcase_json/`：50 份精修与高影响脚本明文展示集
- `reports/`：全量 QA 质检报告与 `locale` / 演出变更统计
- `apply/`：带自动时间戳备份与交互式 `YES` 确认的独立应用脚本（默认不会触碰原游戏文件）

## 快速使用
```bash
# 1. 指定本地客户端 files 目录（只读，不修改原文件）
set DC_CLIENT_DIR=D:\path\to\com.NextFloor.DestinyChild\files

# 2. 按顺序在沙盒中构建独立产物（生成 02_output/script_ml.pck 与 locale_ml.pck）
python scripts/build_locale_ml.py
python scripts/build_script_ml.py
python scripts/run_qa_audit.py

# 3. 启动本地网页剧场与逐句/演出 Diff 预览器（默认 http://127.0.0.1:8765/）
python preview/preview_server.py
```
> 提示：在预览器中按 `T` 键可在「原版演出」与「重制演出」间瞬切，优先体验 `#233`、`#39`、`#1020` 的原生互动分支选项。
