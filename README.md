# Destiny Child 2.9.5 Mod & 通用工具集

本仓库用于集中管理《天命之子 (Destiny Child) 2.9.5》Master-Love 修改版的**通用工具组件**、**分类美术/模型/文本资产**以及**全量文档与验收报告**。

---

## 仓库顶层架构

```text
destiny-child-mod/
├── tools/        # 6 大独立可复用工具组件（剧情修改器、模型对比器、语音查看器、Live2D管线、天子SDK、PCK工具）
├── assets/       # 5 大分类美术/模型/UI/剧情对比资产与封包备份（去重归类，消除历史重号）
└── docs/         # 总规划追踪表、资产改动索引与最新工程验收报告
```

---

## 一、通用工具组件（[`tools/`](tools/README.md)）

| 组件 | 目录 | 用途说明 |
| :--- | :--- | :--- |
| **剧情修改器 & 演出预览器** | [`tools/story-modifier/`](tools/story-modifier/) | 3,754 份剧情与 `locale.pck` 文本/表演方式（表情、景别、震屏、原生 `branch` 互动分支）批量改造、7 项 QA 门禁与本地网页剧场 Diff 对比器 |
| **模型查看与双栏对比器** | [`tools/model-viewer/`](tools/model-viewer/) | Live2D `.pck`/`.moc` 离线渲染预览、新旧模型并排对比、温泉/人偶跨跳及审核打标清单服务 |
| **语音查看器 & 配音母带管线** | [`tools/voice-viewer/`](tools/voice-viewer/) | 多方案语音网页盲听对比播放器（`audition/`）+ 响度标准化（`-13.2 dB`）、1:1 韩配与男主声线克隆管线（`pipelines/`） |
| **Live2D 无切片封装管线** | [`tools/live2d-pipeline/`](tools/live2d-pipeline/) | 方案 2 `v12` 连续无切片贴图封装管线（`v12-texture-rig/`）+ `Al2d-DC21` / `NativeRig v3` 多部件工作流（`al2d-dc21/`） |
| **自定义新天子 SDK** | [`tools/character-sdk/`](tools/character-sdk/) | 声明式 JSON 一键生成新天子客户端 `.pck` 覆层与服务端 SQL 迁移包 |
| **PCK 与数据包工具集** | [`tools/pck-toolkit/`](tools/pck-toolkit/) | 通用 AES-ECB / Yappy `.pck` 读写库（`pck_io.py` + `pck_tools/`）、数据包同步器与角色/温泉/人偶跨表索引生成器 |

---

## 二、分类资源归档（`assets/`）

| 分类目录 | 包含内容 |
| :--- | :--- |
| `assets/01_ui/` | 首页加载、大厅与商店弹窗、通用按钮、召唤卡池、4K UI 横幅图标、活动副本与全模块 UI 汉化（合并去重原 `01`/`02`/`03`/`10`） |
| `assets/02_characters/` | 唯一男主沉稳形象、男性 NPC 与天子性转女性换皮、31 名原版女角修改备份、Live2D 去重与温泉女猴、4 层定制样板与外部独模样板 |
| `assets/03_soul_carta_and_puppets/` | 灵魂宪章、过场章节横幅、4K 人偶重绘与 Q 版画报精修 |
| `assets/04_story_and_text/` | 纯爱剧情与高危天子净化对比归档 |
| `assets/05_packs/` | 历史基准 `locale.pck` 与 `pack.pck` 归档 |

---

## 三、文档与验收报告（`docs/`）

- **总规划与追踪总表**（`docs/00_总规划与追踪表/`）：全人物与重复皮肤追踪总表、温泉/人偶跨表映射、全量核对表、GPT62 联合规划
- **资产改动索引**（`docs/01_资产改动索引/`）：天子/NPC、灵魂宪章、人偶温泉、UI/CG、剧情净化、定制样板索引及 `mod_manifest.json`
- **最新工程验收报告**（`docs/02_工程验收报告/`）：
  - [GAME_FIX_REPORT.md](docs/02_工程验收报告/GAME_FIX_REPORT.md) —— 服务端与客户端全轮次修复报告
  - [VOICE_FIX_REPORT.md](docs/02_工程验收报告/VOICE_FIX_REPORT.md) —— 洛基/新手女声与方案 E 男主全量母带配音报告
  - [LIVE2D_V12_MORNING_REPORT.md](docs/02_工程验收报告/LIVE2D_V12_MORNING_REPORT.md) —— Live2D `v12` 246+ 角色批量构建验收报告
  - [ML向剧情全量优化修改方案.md](docs/02_工程验收报告/ML向剧情全量优化修改方案.md) & [全量剧情目录总览.md](docs/02_工程验收报告/全量剧情目录总览.md) & [ML剧情沙盒构建报告.md](docs/02_工程验收报告/ML剧情沙盒构建报告.md)

---

## 四、客户端与服务端下载安装说明

请前往本仓库 [**Releases 页面**](https://github.com/mhrmsg/destiny-child-mod/releases) 下载最新版本打包文件：
- **客户端**：`destiny-child-2.9.5-master-love.apk`（中文应用名 `天命之子`、已放开 Android 13 局域网明文 HTTP 访问）
- **服务端**：`destiny-child-server-2.9.5-mod.zip`（含已修补的 `destinychild-1.0-SNAPSHOT.jar`、`destinychild.sql`、`application.yaml`、`admin/` 后台与启动脚本）

### 服务端部署（Windows / Linux）
1. 安装 **Java 17+**、**MySQL 5.7 / 8.0**、**Python 3.8+**。
2. 创建数据库 `destinychild`（`utf8mb4`）并导入 `destinychild.sql`，核对 `application.yaml` 数据库账号密码。
3. 启动游戏主服（端口 `8080`：`启动游戏.bat` / `bash start_server.sh`）与管理后台（端口 `8888`：`python3 admin/dc_admin.py`）。

### 安卓客户端安装（真机 / 模拟器）
1. 安装修改版 APK（如已装原韩服/其他签名包，请先备份 `/sdcard/Android/data/com.NextFloor.DestinyChild/files`，卸载旧包后再装并还原数据目录）。
2. 将游戏资源数据包放入设备 `/sdcard/Android/data/com.NextFloor.DestinyChild/files/` 即可启动。
