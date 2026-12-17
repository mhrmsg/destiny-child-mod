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

- **纯 64 位新旗舰真机 `[Code:00000018]` 根治与官方原生 `arm64-v8a` 客户端（`v2.3.0`）**：定位并解决骁龙 8 Gen 3 / 骁龙 8 至尊版等纯 64 位 Android 14–16 真机运行旧 32 位包约 10 分钟必弹 `00000018` 强退的问题——提取合并 Shift Up 官方同版本 `v2.9.5 (120027)` 原生 `lib/arm64-v8a/*.so` 构建单文件 64 位直装包（详见本文 [**第五节**](#五纯-64-位新旗舰真机-code00000018-根因与处理方式) 及 [Releases](https://github.com/mhrmsg/destiny-child-mod/releases)），无需卸载手机日常软件，支持同签名无损覆盖升级。
- **本地与公网双模式完整部署栈（[`deploy/`](deploy/README.md)）**：提供 5 容器隔离 `docker-compose.yml`、Nginx 反代限流网关、Cloudflare Tunnel 零开放端口方案、Cloudflare R2 零出站流量 7 分包自动打包脚本（`pack_and_upload_r2.py`）与宿主机月度出站熔断脚本（`egress_guard.sh`）。
- **安卓整合版安装器 & PC/模拟器一键脚本**：保持原包 `classes*.dex`、`.so` 与 `assets/appguard/sign.*` 逐字节完整以避免触发 INCA AppGuard 完整性错误（`Code:00000003` / 30 秒静默强退），通过 `dc-installer.apk`（内置 64 位本体 + R2 多线程/网盘/无线调试直写）或 `dc-pc-installer.bat` 一键部署客户端。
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
| **自定义新天子 SDK (v2)** | [`tools/character-sdk/`](tools/character-sdk/) | 10 维多参与度新天子全链路编译器（多形态 Live2D、四规格图标、20 槽双语语音、赫卡特双分支互动剧情、关系网与羁绊组合、14 表无损 `.sav` 注入、12 表 MySQL 迁移与一键回滚，附原创 5★ 范例 `c901` 阿斯特蕾亚） |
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
5. **构建玩家一键安装器**：按 [`deploy/README.md`](deploy/README.md) 修改域名后运行 `deploy/installer_apk/build_installer_apk.py`，生成内置原生 64 位游戏本体的安卓整合安装器 `dc-installer.apk` 并上传至 R2；电脑/模拟器玩家可使用 `deploy/scripts/dc-pc-installer.bat` 一键 ADB 同步。

> 完整步骤、命令示例、热更新流程与常见问题排查，请阅读 [**`deploy/README.md`**](deploy/README.md)。

---

## 五、纯 64 位新旗舰真机 `[Code:00000018]` 根因与处理方式

### 1. 故障现象
在取消了硬件 ARM32 执行单元的**纯 64 位新旗舰手机**（如骁龙 8 Gen 3、骁龙 8 至尊版 Oryon 架构 + Android 14 / 15 / 16，例如荣耀 MagicOS 10、小米澎湃 OS、三星 S24/S25、Pixel 7/8/9 等）上安装早期流传的 50.4 MB 单文件 `295.apk` 时，会出现以下两类问题：
- **无 32 位转译层的纯 64 位环境**（如部分海外 ROM 或 Android 15 纯 64 位模拟器）：安装直接报错 `INSTALL_FAILED_NO_MATCHING_ABIS`。
- **带系统级 32→64 位动态二进制转译器的国产新旗舰**（如荣耀 `MageEngineRuntime` / Tango 转译层）：游戏可以正常启动、登录并以 60fps 流畅游玩，但**每次运行约 10 分钟（数分钟至 20 分钟内）必定弹出 `检测到异常，违反安全策略。[Code:00000018]`，并在 30 秒倒计时后强制杀进程退出**；而同一份 APK 在电脑 `x86_64` 模拟器（如 MuMu 12）上却能连续运行数小时不报错。

### 2. 排查误区与真正根因
- **常见误区辟谣**：
  - 抓包与 `logcat` 中每隔 15~30 秒会出现 `runListPackages`（在开启了隐私空间/多用户的手机上还会伴随 `Permission Denial: asks to run as user 11`），极易让人误以为是手机已安装的某款应用命中黑名单或隐私空间权限报错导致。
  - **实机对照证实**：即便关闭「开发人员选项 / USB 调试」、卸载辅助/修改工具、甚至换回未重签的 Google Play 32 位原包，在纯 64 位真机上依然必弹 `00000018`；且部分弹窗时刻前 27 秒内并无任何 `pm list` 调用。
- **真正根因**：
  1. 早期流传的 50.4 MB `295.apk` 是当年从 32 位模拟器导出的 **32 位单架构派生包**（`AndroidManifest.xml` 中 `com.android.vending.derived.apk.id=7`，包内仅有 `lib/armeabi-v7a/*.so`，缺失 `lib/arm64-v8a/`）。
  2. MuMu 12 等 `x86_64` 模拟器运行时走的是 `libcompatible_x86.so` 分支，并未加载 ARM32 `libengine.so` 巡检镜像；而在纯 64 位 ARM 真机上，系统底层的 `MageEngineRuntime` / Tango 动态二进制转译器会在游戏进程空间内实时翻译并映射 `.tango` / 转译内存段。当旧版 32 位安全组件执行约 10 分钟周期性的进程内存完整性自检时，会将转译层动态生成的内存特征误判为内存篡改/注入，从而触发 `00000018`。
  3. 同时，包内 `assets/appguard/sign.mf` 对 `AndroidManifest.xml`、`classes*.dex` 及 `lib/*.so` 做了完整性锁定——直接静态删改 DEX 或 `.so` 代码会导致启动崩溃或约 31 秒静默 `SIGKILL(9)` 自毁。

### 3. 正规根治方案：合成官方同源原生 64 位（`arm64-v8a`）单文件客户端
无需破解或绕过任何安全组件，直接采用 Shift Up 官方同版本发布的原生 64 位库即可 100% 根治：

1. **获取官方同版本 `arm64-v8a` 分包**：
   - Google Play 归档中 `com.NextFloor.DestinyChild` `v2.9.5 (Build 120027)` 官方 XAPK 分包同时包含 `base.apk` 与 `config.arm64_v8a.apk`（携带与 32 位原包完全相同的 Shift Up 官方签名证书 `SHA-1: 347771ad8b7324157f65854e9bdb4ad9e55c9681` 及 Google Play Source Stamp）。
   - 经 SHA-256 校验，其 `classes.dex`~`classes3.dex`、内置 `assets/pack.pck` 与 `assets/appguard/sign.{mf,crt,axml}` 与 32 位包**逐字节 100% 一致**，因此现有的外部 `pack.pck`、`locale.pck`、`config.txt` 及 9 GB 资源包无需做任何改动即可被官方 64 位引擎直读。
2. **合入 `lib/arm64-v8a/*.so` 构建单文件 64 位 APK（约 51.1 MB）**：
   - 将官方 `config.arm64_v8a.apk` 中的 6 个原生 64 位 ELF64 动态库（`lib/arm64-v8a/libSoulCollector.so`、`libcompatible.so`、`libcompatible_x86.so`、`libengine.so`、`libengine-hlp.so`、`libstub.so`）原封不动合并入基础包 `lib/arm64-v8a/`（**严禁修改任何 DEX、`.so` 与 `assets/appguard/*`**）。
   - `assets/appguard/sign.mf` 不校验外部资源表与网络配置文件：如需汉化桌面图标名与支持局域网明文 HTTP 登录，仅修改 `resources.arsc` 中的 `app_name`（改为 `天命之子`）与 `res/xml/network_security_config.xml`（`<base-config cleartextTrafficPermitted="true" />`）。
   - 执行 4 字节对齐与 V1+V2+V3 重签名（若使用与旧 32 位修改包相同的密钥库签名，老玩家可直接 `adb install -r` **无损覆盖升级**，保留 `Android/data` 下全部数据包与存档）：
     ```bash
     zipalign -f -p 4 unaligned_arm64.apk 295_arm64.apk
     apksigner sign --v1-signing-enabled true --v2-signing-enabled true --v3-signing-enabled true \
       --ks release.jks --ks-key-alias dc 295_arm64.apk
     ```
3. **验证确认**：
   - 安装后执行 `adb shell "dumpsys package com.NextFloor.DestinyChild | grep primaryCpuAbi"`，确认输出 `primaryCpuAbi=arm64-v8a`；
   - 进程以纯原生 ARM64 模式直跑，彻底脱离系统 32 位二进制转译层，在骁龙 8 至尊版（Android 16）真机与 MuMu 12 / 15 模拟器上长期稳定运行，不再出现 `00000018` 弹窗，无需卸载手机任何日常软件或删除系统隐私空间。
   - 成品原生 64 位客户端 `destiny-child-2.9.5-arm64.apk` 可直接从本仓库 [**Releases 页面**](https://github.com/mhrmsg/destiny-child-mod/releases) 下载。
