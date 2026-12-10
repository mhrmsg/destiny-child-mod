# Destiny Child 2.9.5 修改版（持续更新中）

本仓库用于集中归档与同步《天命之子 (Destiny Child) 2.9.5》**修改版**的美术资源、Live2D 模型、语音、剧情文本改动索引，以及对应的服务端与客户端安装包。

---

## 下载与安装说明

请前往本仓库 [**Releases 页面**](https://github.com/mhrmsg/destiny-child-master-love-mod/releases) 下载最新版本打包文件：
- **客户端**：`destiny-child-2.9.5-master-love.apk`（50.36 MB，中文应用名 `天命之子`、已放开 Android 13 局域网明文 HTTP 访问）
- **服务端**：`destiny-child-server-2.9.5-mod.zip`（39.19 MB，含已修补的 `destinychild-1.0-SNAPSHOT.jar`、`destinychild.sql`、`application.yaml`、`admin/` 后台与启动脚本）

### 一、服务端部署（Windows / Linux）
1. **环境准备**：安装 **Java 17+**（已测试 OpenJDK 21）、**MySQL 5.7 / 8.0**、**Python 3.8+**。
2. **导入数据库**：解压 `destiny-child-server-2.9.5-mod.zip`，创建数据库 `destinychild` 并导入 `destinychild.sql`：
   ```sql
   CREATE DATABASE IF NOT EXISTS destinychild DEFAULT CHARACTER SET utf8mb4;
   ```
   ```bash
   mysql -u root -p destinychild < destinychild.sql
   ```
3. **配置数据库连接**：编辑 `application.yaml`，确认 MySQL 地址、用户名与密码（默认 `localhost:3306`、`root` / `123456`）。
4. **启动服务**：
   - **游戏主服（端口 `8080`）**：Windows 双击 `启动游戏.bat`，Linux 运行 `bash start_server.sh`（或直接 `java -jar destinychild-1.0-SNAPSHOT.jar`）。
   - **注册与管理后台（端口 `8888`）**：运行 `python3 admin/dc_admin.py`。

### 二、安卓客户端安装（真机 / 模拟器）
1. 下载并安装 `destiny-child-2.9.5-master-love.apk`。
   > **注意**：由于修改版重新签名，若设备中**已安装原韩服/其他签名版本**，直接覆盖安装会报 `INSTALL_FAILED_UPDATE_INCOMPATIBLE`。请先备份 `/sdcard/Android/data/com.NextFloor.DestinyChild/files` 数据目录，卸载旧包后再安装本 APK，最后还原数据目录。
2. 将游戏资源数据包（`asset/` 等）放入设备 `/sdcard/Android/data/com.NextFloor.DestinyChild/files/` 目录即可启动进入游戏。

---

## 当前修改进度概览（持续精修中）
- **服务端（已完成 12 项核心修复）**：修复裂界讨伐/爆破/剧情卡住、每日签到幂等、Devil/Mission Pass、升级奖励、魔客商店、快闪店、世界 BOSS 魔镜商店/排行、卡池轮换、纪念馆入口隐藏、注册主键幂等及游戏风格注册 UI（详见 `GAME_FIX_REPORT.md`）。
- **安卓客户端 APK**：完成桌面中文标题（`天命之子`）修改、Android 13 明文 HTTP 放行及重签名验证。
- **配音重制**：完成 7,447 个韩语语音重制与全量解码校验（包含新手教程/洛基语音及男主剧情声线重制）。
- **Live2D 与美术修改（进行中）**：天子、魔物、灵魂宪章、人偶、温泉等角色持续精修与同坐标动作验收中（当前管理台追踪 196 项，已通过 142 项，其余魔物母体与部分角色皮肤仍在细化修脸与防遮挡拆件）。

---

## 快速检索导航（`docs/`）
1. [01_天子与NPC改动总表.md](docs/01_天子与NPC改动总表.md) —— 角色、怪物 `m*`、温泉 `sc*/sm*` 与战斗小人 `xc*/xm*` 改动清单。
2. [02_灵魂宪章改动索引.md](docs/02_灵魂宪章改动索引.md) —— 动态/静态灵魂宪章改动记录。
3. [03_人偶与温泉道具改动索引.md](docs/03_人偶与温泉道具改动索引.md) —— 人偶及温泉立绘/图标/道具索引。
4. [04_UI横幅与剧情CG改动索引.md](docs/04_UI横幅与剧情CG改动索引.md) —— 召唤卡池、活动副本、UI 横幅与剧情 CG 改动索引。
5. [05_剧情与文本净化改动索引.md](docs/05_剧情与文本净化改动索引.md) —— `script.pck` 与 `locale.pck` 文本改动记录。
6. [06_全剧情线与人物设定剧情总览.md](docs/06_全剧情线与人物设定剧情总览.md) —— 剧情脉络、档案台词与 Live2D 技术架构说明。
7. [mod_manifest.json](docs/mod_manifest.json) —— 机器可读结构化索引。
