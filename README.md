# Destiny Child 2.9.5 修改版 & 通用工具集

本仓库用于集中管理《天命之子 (Destiny Child) 2.9.5》修改版的**本地/公网部署方案**、**通用工具组件**、**分类美术/模型/文本/语音资产索引**以及**工程验收文档**。

---

## 仓库顶层架构

```text
destiny-child-mod/
├── deploy/       # 本地局域网 & 公网 VPS（Docker + Cloudflare Tunnel + R2 零流量）完整部署栈与安装器源码
├── tools/        # 6 大独立可复用工具组件（剧情修改器、模型对比器、语音查看器、Live2D管线、天子SDK、PCK工具）
├── assets/       # 5 大分类美术/模型/UI/剧情对比资产与最新核心封包（pack.pck / locale.pck）
└── docs/         # 总规划追踪表、资产改动索引与最新工程验收报告
```

---

## 近期核心更新

- **本地与公网双模式完整部署栈（[`deploy/`](deploy/README.md)）**：提供 5 容器隔离 `docker-compose.yml`、Nginx 反代限流网关、Cloudflare Tunnel 零开放端口方案、Cloudflare R2 零出站流量 7 分包自动打包脚本（`pack_and_upload_r2.py`）与宿主机月度出站熔断脚本（`egress_guard.sh`）。
- **安卓整合版安装器 & PC/模拟器一键脚本**：保持原版 `295.apk` 逐字节完整以避免触发 INCA AppGuard 完整性错误（`Code:00000003`），通过 `dc-installer.apk`（内置本体 + R2 断点续传校验）或 `dc-pc-installer.bat` 一键部署客户端。
- **公网反代与登录兼容性修复**：提供 `RespUtils.java` 解决 Nginx/Cloudflare 502 重复响应头问题；更新 `assets/05_packs/pack.pck` 登录模块，自动适配公网 HTTPS `/auth`（无 `:8888` 端口）与局域网 `:8888/auth`。
- **全量日语配音与游戏内实时语音切换**：新增 12,202 条修改角色日语配音（覆盖战斗、界面、剧情与教程），更新 `assets/05_packs/locale.pck` 与 `pack.pck`，支持在游戏设置页点击实时免重启切换韩语/日语配音。

---

## 一、通用工具组件（[`tools/`](tools/README.md)）

| 组件 | 目录 | 用途说明 |
| :--- | :--- | :--- |
| **剧情修改器 & 演出预览器** | [`tools/story-modifier/`](tools/story-modifier/) | 3,754 份剧情与 `locale.pck` 文本/表演方式（表情、景别、震屏、原生 `branch` 互动分支）批量改造、7 项 QA 门禁与本地网页剧场 Diff 对比器 |
| **模型查看与双栏对比器** | [`tools/model-viewer/`](tools/model-viewer/) | Live2D `.pck`/`.moc` 离线渲染预览、新旧模型并排对比、温泉/人偶跨跳及审核打标清单服务 |
| **语音查看器 & 配音母带管线** | [`tools/voice-viewer/`](tools/voice-viewer/) | 多方案语音网页盲听对比播放器（`audition/`）+ 响度标准化（`-13.2 dB`）、韩语/日语配音批处理管线（`pipelines/`） |
| **Live2D 无切片封装管线** | [`tools/live2d-pipeline/`](tools/live2d-pipeline/) | 方案 2 `v12` 连续无切片贴图封装管线（`v12-texture-rig/`）+ `Al2d-DC21` / `NativeRig v3` 多部件工作流（`al2d-dc21/`） |
| **自定义新天子 SDK** | [`tools/character-sdk/`](tools/character-sdk/) | 声明式 JSON 一键生成新天子客户端 `.pck` 覆层与服务端 SQL 迁移包 |
| **PCK 与数据包工具集** | [`tools/pck-toolkit/`](tools/pck-toolkit/) | 通用 AES-ECB / Yappy `.pck` 读写库（`pck_io.py` + `pck_tools/`）、数据包同步器与角色/温泉/人偶跨表索引生成器 |

---

## 二、分类资源归档（`assets/`）

| 分类目录 | 包含内容 |
| :--- | :--- |
| `assets/01_ui/` | 首页加载、大厅与商店弹窗、通用按钮、召唤卡池、4K UI 横幅图标、活动副本与全模块 UI 汉化 |
| `assets/02_characters/` | 修改版角色立绘与换皮、Live2D 皮肤去重与重绘资产、温泉相关素材及定制样板 |
| `assets/03_soul_carta_and_puppets/` | 灵魂宪章、过场章节横幅、4K 人偶重绘与 Q 版画报精修 |
| `assets/04_story_and_text/` | 剧情文本与演出修改对比归档 |
| `assets/05_packs/` | 最新已同步的核心 `locale.pck` 与 `pack.pck`（含配音语言切换 UI 与公网/局域网自适应登录脚本） |

---

## 三、文档与验收报告（`docs/`）

- **总规划与追踪总表**（`docs/00_总规划与追踪表/`）：全人物与重复皮肤追踪总表、温泉/人偶跨表映射、全量核对表
- **资产改动索引**（`docs/01_资产改动索引/`）：天子/NPC、灵魂宪章、人偶温泉、UI/CG、剧情文本索引及 `mod_manifest.json`
- **工程验收报告**（`docs/02_工程验收报告/`）：
  - [GAME_FIX_REPORT.md](docs/02_工程验收报告/GAME_FIX_REPORT.md) —— 服务端与客户端全轮次修复报告
  - [VOICE_FIX_REPORT.md](docs/02_工程验收报告/VOICE_FIX_REPORT.md) —— 全量配音母带与响度标准化报告
  - [LIVE2D_V12_MORNING_REPORT.md](docs/02_工程验收报告/LIVE2D_V12_MORNING_REPORT.md) —— Live2D `v12` 246+ 角色批量构建验收报告
  - [全量剧情目录总览.md](docs/02_工程验收报告/全量剧情目录总览.md) & [ML剧情沙盒构建报告.md](docs/02_工程验收报告/ML剧情沙盒构建报告.md)

---

## 四、部署与安装快速指引（详见 [`deploy/README.md`](deploy/README.md)）

服务端 JAR 与基础 SQL 可从本仓库 [**Releases 页面**](https://github.com/mhrmsg/destiny-child-mod/releases) 获取；所有公网/本地部署脚本、配置文件模板与一键安装器源码均已脱敏并整理于 [`deploy/`](deploy/) 目录。

### 1. 本地 / 局域网部署（个人单机 / 模拟器）
1. 安装 **Java 17+**、**MySQL 8.0**（或 5.7）、**Python 3.10+**（`pip install pymysql`）。
2. 新建 `utf8mb4` 数据库 `destinychild` 并导入 `destinychild.sql`（如需清档可额外执行 `deploy/sql/02_clean_players.sql`）。
3. 复制 `deploy/application.local.yaml.example` 为 `application.yaml`，填写本机 MySQL 账号密码。
4. 启动主服与本地管理后台：
   ```bash
   # 启动 Java 主服 (8080)
   java -Xms256m -Xmx1024m -Dfile.encoding=UTF-8 -jar destinychild-1.0-SNAPSHOT.jar --spring.config.location=file:./application.yaml

   # 启动 Python 认证与管理后台 (8888，本地完整模式)
   DC_PUBLIC_MODE=0 DC_DB_HOST=127.0.0.1 DC_DB_PASS=你的密码 python3 deploy/admin/dc_admin.py
   ```
5. 在设备 `/sdcard/Android/data/com.NextFloor.DestinyChild/files/config.txt` 写入宿主机局域网地址 `http://192.168.x.x:8080/GameServer/`，放行 `8080`/`8888` 防火墙端口即可畅玩（后台地址 `http://127.0.0.1:8888/admin`）。

### 2. 公网服务器部署（VPS + Docker + Cloudflare Tunnel + R2 零流量）
适合多人联机且**不消耗 VPS 流量分发 9 GB 大资源**：
1. **托管客户端资源到 Cloudflare R2**：在 Cloudflare 创建 R2 存储桶与自定义域名（免费额度含 10 GB 存储 + 无限出站零费用），复制 `deploy/.r2.env.example` 为 `deploy/.r2.env`，运行 `python deploy/scripts/pack_and_upload_r2.py --client-files <files目录> --stage all` 自动切分 7 个 `< 2 GB` 分包并上传。
2. **修补服务端 JAR 反代 502**：编译 `deploy/java_patch/RespUtils.java` 更新进 `destinychild-1.0-SNAPSHOT.jar`（修复 `Transfer-Encoding: chunked` 重复响应头）。
3. **启动 5 容器隔离栈**：在 VPS 上准备 `/opt/destiny-child/`，复制 `deploy/` 下配置与 `application.yaml.example` / `.env.example`（填入自己的 MySQL 强密码、`CF_TUNNEL_TOKEN` 与 R2 域名），执行：
   ```bash
   cd /opt/destiny-child && docker compose up -d --build
   ```
4. **安全与防刷保护**：
   - VPS 零开放公网端口（全部流量走 Cloudflare Tunnel → `dc-gateway` Nginx 限流）；
   - 公网屏蔽 `/admin` 返回 `404`，后台仅绑定 `127.0.0.1:18888`，通过 `ssh -L 8888:127.0.0.1:18888 root@YOUR_VPS_IP` 安全运维；
   - 配置 `deploy/egress_guard.sh` 定时任务，月度出站达阈值自动停服熔断。
5. **构建玩家一键安装器**：按 [`deploy/README.md`](deploy/README.md) 修改域名后运行 `deploy/installer_apk/build_installer_apk.py`，生成内置纯净 `295.apk` 的安卓整合安装器 `dc-installer.apk` 并上传至 R2；电脑/模拟器玩家可使用 `deploy/scripts/dc-pc-installer.bat` 一键 ADB 同步。

> 完整步骤、命令示例、热更新流程与常见问题排查，请阅读 [**`deploy/README.md`**](deploy/README.md)。
