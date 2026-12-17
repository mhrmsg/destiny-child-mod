# Destiny Child Mod 通用工具集（`tools/`）

本目录按功能将《天命之子 (Destiny Child 2.9.5)》二次开发过程中沉淀的工具全部模块化分类，每个子目录均为独立可复用的组件：

| 组件目录 | 中文名称 | 核心功能 | 快速入口 |
| :--- | :--- | :--- | :--- |
| [`story-modifier/`](story-modifier/) | **剧情修改器 & 演出对比预览器** | 3,754 份剧情脚本与 `locale.pck` 文本/表演方式（表情 `facial`、景别 `distance`、震屏/滤镜、原生 `branch` 互动分支）批量改造、7 项 QA 门禁校验与网页剧场对比预览 | `python preview/preview_server.py` |
| [`model-viewer/`](model-viewer/) | **Live2D 模型查看与双栏对比器** | Live2D `.pck`/`.moc` 离线渲染预览、新旧模型并排对比、温泉/人偶跨跳及审核打标清单服务 | `python server.py` / `start_viewer.bat` |
| [`voice-viewer/`](voice-viewer/) | **语音盲听查看器 & 配音母带管线** | 多方案语音网页盲听对比器、响度标准化母带处理、1:1 韩配女声/男主声线克隆与封包脚本 | `python audition/serve_audition.py` |
| [`live2d-pipeline/`](live2d-pipeline/) | **Live2D 无切片封装与重绘管线** | 整合 `v12` 连续无切片贴图骨骼封装管线（`v12-texture-rig/`）与 `Al2d-DC21` / `NativeRig v3` 多部件工作流（`al2d-dc21/`） | 见子目录 `README.md` / `SPEC.md` |
| [`character-sdk/`](character-sdk/) | **自定义新天子 SDK (v2)** | 10 维多参与度天子编译器：多形态 Live2D、四规格图标智能裁切、20 槽双语语音、赫卡特双分支互动剧情、关系网与羁绊组合、14 表 `.sav` 无损 TLV 补丁、等长 `pack.pck` 松散剧本钩子、12 表 MySQL 迁移与一键回滚 | `python childsdk.py` |
| [`pck-toolkit/`](pck-toolkit/) | **PCK 加解密与数据包管理工具** | AES-ECB / Yappy `.pck` 通用解包封包库（`pck_io.py` + `pck_tools/`）、locale 转换、数据包同步器与角色/温泉/人偶跨表索引生成器 | `python pck_tools/unpack.py` |

## 通用环境变量约定
大部分工具支持通过环境变量指定你的本地游戏目录与工作目录（未设置时使用默认值）：
- `DC_CLIENT_DIR`：游戏客户端 `com.NextFloor.DestinyChild/files` 目录路径
- `DC_STORY_WORKDIR`：剧情修改器独立沙盒工作目录（包含生成输出 `02_output/`、`config/`、`reports/`）
- `DC_AUDITION_PORT`：语音盲听查看器监听端口（默认 `18766`）
