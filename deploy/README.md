# 《天命之子 (Destiny Child) 2.9.5》修改版 · 本地与公网部署指南

本目录提供一套**完全脱敏、开箱可复刻**的双模式服务端部署方案，支持：

1. **方案一：本地 / 局域网部署**（Windows / Linux 单机或局域网运行，适合个人游玩与本地模拟器调试）
2. **方案二：公网服务器部署**（任意 VPS + 5 容器隔离 Docker Compose + Cloudflare Tunnel 零开放端口 + Cloudflare R2 零出站流量托管 9 GB 游戏资源）

---

## 目录文件一览

```text
deploy/
├── README.md                          # 本部署手册
├── .env.example                       # 公网 Docker 环境变量模板（复制为 .env）
├── .r2.env.example                    # Cloudflare R2 上传凭证模板（复制为 .r2.env）
├── docker-compose.yml                 # 5 容器隔离栈（MySQL / Java主服 / Python后台 / Nginx / Cloudflared）
├── Dockerfile.admin                   # Python 3.12 + PyMySQL 轻量后台镜像
├── nginx.conf                         # 公网网关配置（CF 真实 IP 限流、/admin 屏蔽、/datapack 302 跳转 R2）
├── application.yaml.example           # Docker 公网版 Spring Boot 配置模板
├── application.local.yaml.example     # 本地直跑版 Spring Boot 配置模板
├── egress_guard.sh                    # VPS 月度出站流量自动熔断脚本（默认 8 TB）
├── admin/
│   ├── dc_admin.py                    # 双模式后台（局域网完整管理 / 公网仅开放登录注册与下载页）
│   └── child_cn_names.json            # 天子中文名映射表
├── sql/
│   └── 02_clean_players.sql           # 公网清档建库脚本（清空玩家测试档，保留角色/机器人/卡池静态表）
├── java_patch/
│   └── RespUtils.java                 # 反代 Nginx/Cloudflare 502 修复补丁源码
├── scripts/
│   ├── pack_and_upload_r2.py          # 客户端资源自动切分 7 个 <2GB 分包 + SHA-256 + 上传 R2
│   └── dc-pc-installer.bat            # Windows / 模拟器 / USB 真机一键 ADB 安装同步脚本
└── installer_apk/                     # 安卓整合版安装器源码（内置纯净 295.apk + R2 断点续传下载器）
    ├── AndroidManifest.xml
    ├── build_installer_apk.py
    └── src/com/dcmod/installer/
```

---

## 方案一：本地 / 局域网部署（Windows / Linux）

适合个人单机、本机模拟器（MuMu / 雷电等）或同一局域网下的手机游玩。

### 1. 环境准备
- **Java 17+**（推荐 Eclipse Temurin 17）
- **MySQL 8.0**（或 5.7，需启用 `utf8mb4`）
- **Python 3.10+**，安装依赖：
  ```bash
  pip install pymysql
  ```
- 从本仓库 [Releases 页面](https://github.com/mhrmsg/destiny-child-mod/releases) 下载服务端压缩包，获取：
  - `destinychild-1.0-SNAPSHOT.jar`（Java 游戏主服）
  - `destinychild.sql`（基础数据库结构与静态数据）

### 2. 初始化数据库
```sql
CREATE DATABASE IF NOT EXISTS destinychild
  DEFAULT CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;
```
导入基础 SQL：
```bash
mysql -uroot -p destinychild < destinychild.sql
```
> 如需从干净的 0 玩家存档开始，可额外执行 `deploy/sql/02_clean_players.sql`。

### 3. 配置 `application.yaml`
复制 `deploy/application.local.yaml.example` 为服务端同目录下的 `application.yaml`，修改本机 MySQL 账号密码：
```yaml
spring:
  datasource:
    url: jdbc:mysql://127.0.0.1:3306/destinychild?useUnicode=true&characterEncoding=utf8&useSSL=false&allowPublicKeyRetrieval=true&serverTimezone=Asia/Shanghai
    username: root
    password: your_local_mysql_password
    driver-class-name: com.mysql.cj.jdbc.Driver
```

### 4. 启动游戏主服与本地管理后台
- **启动 Java 游戏主服（默认端口 `8080`）**：
  ```bash
  java -Xms256m -Xmx1024m -Dfile.encoding=UTF-8 \
       -jar destinychild-1.0-SNAPSHOT.jar \
       --spring.config.location=file:./application.yaml
  ```
- **启动 Python 认证与管理后台（默认端口 `8888`）**：
  ```bash
  # Windows PowerShell
  $env:DC_PUBLIC_MODE="0"
  $env:DC_DB_HOST="127.0.0.1"
  $env:DC_DB_PASS="your_local_mysql_password"
  python deploy/admin/dc_admin.py

  # Linux / macOS
  DC_PUBLIC_MODE=0 DC_DB_HOST=127.0.0.1 DC_DB_PASS=your_local_mysql_password \
    python3 deploy/admin/dc_admin.py
  ```
- 启动后浏览器打开 `http://127.0.0.1:8888/admin` 即可管理账号、发邮件/资源与调整卡池。

### 5. 本地客户端接入（模拟器 / 局域网真机）
1. 安装游戏本体 APK（`295.apk`）。
2. 将完整客户端资源（含本仓库 `assets/05_packs/` 下最新的 `pack.pck`、`locale.pck`）放入设备：
   ```text
   /sdcard/Android/data/com.NextFloor.DestinyChild/files/
   ```
3. 在上述 `files/` 目录写入 `config.txt`（把 `192.168.x.x` 换成运行服务端的电脑局域网 IP；本机模拟器可直接用宿主机局域网 IP）：
   ```json
   {
     "server_addr": "http://192.168.x.x:8080/GameServer/",
     "patch_addr": "192.168.x.x:8888"
   }
   ```
4. 启动游戏即可。游戏内登录页会自动识别 `config.txt` 中的 `:8080` 并跳转至 `http://192.168.x.x:8888/auth` 完成注册登录。

> **局域网提示**：Windows 防火墙需放行 TCP `8080` 和 `8888` 入站端口。

---

## 方案二：公网服务器部署（VPS + Docker + Cloudflare Tunnel + R2）

适合将服务端安全发布到公网给多人游玩，同时**彻底杜绝 VPS 被大文件下载刷爆流量**。

### 架构设计亮点
- **零公网流量分发资源（Cloudflare R2）**：约 `9.1 GB` 的游戏资源切分为 7 个 `< 2 GB` 的 ZIP 分包与 `manifest.json`，全部托管于 Cloudflare R2（Free Tier 含 `10 GB` 存储 + **无限出站零流量费**）。VPS 仅处理极轻量的 `/GameServer/` JSON 请求与登录页。
- **零开放公网端口（Cloudflare Tunnel）**：VPS 不暴露任何 `80`/`443`/`3306`/`8080`/`8888` 公网端口，全部流量经 `dc-cloudflared` 隧道直达内部 `dc-gateway` Nginx。
- **严格隔离管理后台**：公网模式下 `DC_PUBLIC_MODE=1` 且 Nginx 对 `/admin` 及所有写接口返回 `404`；管理后台仅绑定 VPS 环回 `127.0.0.1:18888`，运维时通过 SSH 隧道安全访问。
- **不干扰宿主机已有业务**：5 个容器完全运行在独立 `dc-net` 桥接网络与独立目录 `/opt/destiny-child/` 下。
- **宿主机出站流量自动熔断**：可选配置 `egress_guard.sh` 定时任务，月度出站达阈值（默认 `8 TB`）自动 `docker compose down`。

```text
玩家设备 ──HTTPS──▶ Cloudflare Edge (WAF/限流)
                        ├── dc.example.com  ──▶ Cloudflare Tunnel ──▶ dc-gateway (Nginx)
                        │                                               ├── /GameServer/ ──▶ dc-server (Java:8080) ──▶ dc-mysql
                        │                                               ├── /, /download, /auth, /api/auth/* ──▶ dc-admin (Py:8888)
                        │                                               └── /datapack/* ──▶ 302 ──▶ res.example.com
                        └── res.example.com ──▶ Cloudflare R2 桶 (7 个分包 + manifest.json + 安装器 APK，0 出站费)
```

---

### 步骤 1：在 Cloudflare 配置 R2 存储桶与 Tunnel

1. **创建 R2 存储桶**：
   - 登录 Cloudflare Dashboard → **R2 Object Storage** → 创建存储桶（例如 `dc-mod-res`）。
   - 绑定自定义域名（例如 `res.example.com`）用于公网 HTTPS 只读访问。
   - 在 **Manage R2 API Tokens** 中创建**仅限该桶读写权限**的 API Token，记下 `Endpoint`、`Access Key ID`、`Secret Access Key`。
   - *(推荐)* 为 `res.example.com` 添加一条 WAF 限速规则（例如单 IP 每 10 秒限制下载请求数），防止恶意高频刷请求（R2 Class B 免费额度为 1,000 万次/月）。
2. **创建 Cloudflare Tunnel**：
   - 进入 **Zero Trust → Networks → Tunnels** → 新建 Tunnel（如 `dc-game-tunnel`），复制生成的 **Tunnel Token**。
   - 添加一条 Public Hostname 路由：
     - 域名：`dc.example.com`（替换为你自己的域名）
     - Service：`HTTP` → `dc-gateway:80`

---

### 步骤 2：修补服务端 JAR 的反代 502 问题（重要）

原始服务端 JAR 中的 `RespUtils.java` 手动写入了 `Transfer-Encoding: chunked`，在 Nginx / Cloudflare 反向代理后会与 Tomcat 自带响应头冲突，触发 `502 Bad Gateway (upstream sent duplicate header line)`。

本目录已提供修复源码 [`deploy/java_patch/RespUtils.java`](java_patch/RespUtils.java)（改用 `response.setContentLength(resultBytes.length)`）。将其编译并更新进你的 `destinychild-1.0-SNAPSHOT.jar`：

```bash
# 1. 解压 JAR 中的依赖以获得编译 classpath，编译 RespUtils.java（需 JDK 17）
mkdir -p /tmp/jar_patch && cd /tmp/jar_patch
jar xf /path/to/destinychild-1.0-SNAPSHOT.jar BOOT-INF/lib BOOT-INF/classes
javac -encoding UTF-8 -cp "BOOT-INF/classes:BOOT-INF/lib/*" \
  -d BOOT-INF/classes /path/to/deploy/java_patch/RespUtils.java

# 2. 将新编译的 BOOT-INF/classes/com/destinychild/utils/RespUtils.class 更新回 JAR
jar uf0 /path/to/destinychild-1.0-SNAPSHOT.jar BOOT-INF/classes/com/destinychild/utils/RespUtils.class
```

> **提示**：如修改了游戏内活动/公告地址，请确保使用你的公网域名而非内网 IP。客户端 `assets/05_packs/pack.pck` 内的登录脚本已经支持根据 `config.txt` 自动切换公网 HTTPS `/auth`（不带 `:8888`）与局域网 `:8888/auth`。

---

### 步骤 3：切分并上传客户端资源包到 Cloudflare R2

在存放完整客户端 `files/` 目录的电脑上执行（需安装 `pip install boto3`）：

1. 复制 `deploy/.r2.env.example` 为 `deploy/.r2.env`，填写真实 R2 凭证与你的域名：
   ```dotenv
   R2_ENDPOINT=https://<YOUR_CLOUDFLARE_ACCOUNT_ID>.r2.cloudflarestorage.com
   R2_ACCESS_KEY_ID=<YOUR_R2_ACCESS_KEY_ID>
   R2_SECRET_ACCESS_KEY=<YOUR_R2_SECRET_ACCESS_KEY>
   R2_BUCKET=dc-mod-res
   R2_PUBLIC_BASE=https://res.example.com
   DC_SERVER_ADDR=https://dc.example.com/GameServer/
   ```
2. 确认客户端 `files/` 目录中的 `pack.pck` 与 `locale.pck` 已更新为本仓库 `assets/05_packs/` 最新版本。
3. 运行一键分包与上传脚本：
   ```bash
   python deploy/scripts/pack_and_upload_r2.py \
       --client-files /path/to/your/client/files \
       --stage all
   ```
   脚本会自动排除备份目录与单机存档（`!uuid.sav`、`voice_orig_backup/` 等），生成 7 个 `< 2 GB` 的分包（含已写入 `DC_SERVER_ADDR` 的 `config.txt`）以及带 SHA-256 的 `manifest.json`，全部上传至 R2 并同步生成 `deploy/datapack/datapack_manifest.json`。

---

### 步骤 4：构建并上传一键安装器（推荐）

#### 为什么不能直接魔改 `295.apk`？
原版 `295.apk` 内置 **INCA AppGuard** 完整性校验（`assets/appguard/sign.axml` + `sign.mf` + `libstub.so`）。任何对原包 `AndroidManifest.xml`、`classes*.dex` 或内置资源的重打包都会在启动时触发 `Code:00000003` 强制退出。

因此我们采用**完全合规的整合安装器方案**：保持 `295.apk` 逐字节原样不变，将其以 `ZIP_STORED` 方式内置进独立的 `dc-installer.apk` 安装器。玩家只需下载这一个 APK：
- 安装器先离线释放并引导系统安装纯净 `295.apk`；
- 再从你的 Cloudflare R2 断点续传下载 7 个资源分包并自动 SHA-256 校验解压；
- 装完后即可安全卸载安装器，只保留《天命之子》游戏本体。

#### 构建步骤（需 JDK 17 + Android SDK build-tools）
1. 修改 `deploy/installer_apk/src/com/dcmod/installer/InstallerActivity.java` 顶部 4 个域名常量，将 `dc.example.com` 和 `res.example.com` 替换为你的域名。
2. 生成一次自己的签名证书（如尚未创建）：
   ```bash
   keytool -genkeypair -v -keystore release.jks -alias dc \
       -keyalg RSA -keysize 2048 -validity 10000
   ```
3. 构建整合安装器：
   ```bash
   python deploy/installer_apk/build_installer_apk.py \
       --game-apk ./destiny-child-2.9.5.apk \
       --ks ./release.jks --ks-alias dc --ks-pass YOUR_KEYSTORE_PASSWORD \
       --out ./deploy/dc-installer.apk
   ```
4. 同步修改 `deploy/scripts/dc-pc-installer.bat` 中的 `https://res.example.com` 为你的 R2 域名，然后把以下 3 个文件一并上传至 R2 存储桶根目录：
   - `dc-installer.apk`（安卓整合安装器）
   - `destiny-child-2.9.5.apk`（纯净原版游戏本体，作回退与 PC 脚本使用）
   - `dc-pc-installer.bat`（Windows / 模拟器 / USB 真机一键 ADB 安装脚本）

---

### 步骤 5：在 VPS 上启动 5 容器 Docker 栈

1. 在 VPS 上安装 Docker 与 Docker Compose 插件，并创建隔离目录：
   ```bash
   sudo mkdir -p /opt/destiny-child/{sql,admin,datapack}
   ```
2. 上传本目录核心部署文件到 `/opt/destiny-child/`：
   - `docker-compose.yml`、`Dockerfile.admin`、`nginx.conf`、`egress_guard.sh`
   - `admin/dc_admin.py`、`admin/child_cn_names.json`
   - `sql/01_live_full.sql`（你的基础数据库 SQL）与 `sql/02_clean_players.sql`
   - `datapack/datapack_manifest.json`（步骤 3 生成的资源清单）
   - `destinychild-1.0-SNAPSHOT.jar`（步骤 2 修补过 `RespUtils` 的主服 JAR）
3. 替换域名与环境变量：
   - 将 `nginx.conf` 第 86 行的 `https://res.example.com/$1` 改为你的 R2 域名。
   - 复制 `application.yaml.example` 为 `application.yaml`（默认已通过环境变量 `${DC_DB_PASS}` 读取密码）。
   - 复制 `.env.example` 为 `.env` 并填入强密码与配置：
     ```dotenv
     DC_DB_PASS=YourStrongRandomMySQLPassword
     CF_TUNNEL_TOKEN=<YOUR_CLOUDFLARE_TUNNEL_TOKEN>
     DC_PUBLIC_MODE=1
     DC_R2_PUBLIC_BASE=https://res.example.com
     ```
   - 保护敏感文件权限：`chmod 600 /opt/destiny-child/.env`
4. 一键构建并启动：
   ```bash
   cd /opt/destiny-child
   docker compose up -d --build
   ```
5. 验证服务健康状态：
   ```bash
   docker compose ps
   # 验证公网域名：
   curl -I https://dc.example.com/
   curl -s https://dc.example.com/api/datapack/manifest | head -c 300
   ```
   浏览器打开 `https://dc.example.com/` 即可看到精美的玩家自助下载落地页（含安卓一键安装器与电脑/模拟器 ADB 一键脚本下载按钮）。

---

### 步骤 6：安全运维、流量熔断与后续热更新

1. **通过 SSH 隧道访问管理后台（无需开放任何公网端口）**：
   ```bash
   ssh -i /path/to/your_vps_key -L 8888:127.0.0.1:18888 root@YOUR_VPS_IP
   ```
   保持连接后，在本地浏览器访问 `http://127.0.0.1:8888/admin` 即可进行账号/邮件/卡池运维（该端口在公网下完全不可达）。

2. **配置月度出站流量自动熔断（强烈推荐，防止云厂商超额扣费）**：
   ```bash
   chmod +x /opt/destiny-child/egress_guard.sh
   # 每 15 分钟检查一次宿主机月度出站流量，超过 8 TB 自动停服（可通过 DC_EGRESS_LIMIT_TB 调整）
   (crontab -l 2>/dev/null; echo "*/15 * * * * DC_DEPLOY_DIR=/opt/destiny-child DC_EGRESS_LIMIT_TB=8 /opt/destiny-child/egress_guard.sh") | crontab -
   ```

3. **后续增量热更新（无需让玩家重下 9 GB）**：
   - 仅更新 `pack.pck`、`locale.pck` 或少量语音/立绘时，只需重新生成并上传 `dc_mod_patch_v1.zip`（或新增 `dc_mod_patch_v2.zip`）与新版 `manifest.json` 到 R2，并同步更新 VPS 上的 `/opt/destiny-child/datapack/datapack_manifest.json`。
   - 玩家打开安装器或运行 `dc-pc-installer.bat` 时，客户端会自动比对每个分包的 SHA-256，**仅增量下载发生变化的补丁分包**。

---

## 常见问题排查

| 现象 | 原因 | 解决方法 |
| :--- | :--- | :--- |
| 公网登录游戏报 `502 Bad Gateway` | 服务端 JAR 未打 `RespUtils.java` 补丁，重复发送 `Transfer-Encoding: chunked` | 按步骤 2 编译替换 `RespUtils.class` 后重启 `dc-server` |
| 游戏内登录弹窗白屏/黑屏或超时 | 使用了旧版 `pack.pck`，在 HTTPS 域名后强行拼接了 `:8888` 端口 | 替换为本仓库 `assets/05_packs/pack.pck` 最新版 |
| 启动游戏弹出 `Code:00000003` | 对 `295.apk` 进行了重打包/修改，触发 INCA AppGuard 校验 | 始终使用未修改的原版 `295.apk`（通过 `dc-installer.apk` 或 `dc-pc-installer.bat` 安装） |
| Android 11+ 手机提示无法直写 `Android/data` | 安卓分区存储（Scoped Storage）系统限制 | 安装器会自动回退下载至 `Download/DestinyChildMod/`，用 MT 管理器 / ZArchiver 解压到 `Android/data/com.NextFloor.DestinyChild/files/`，或连接电脑运行 `dc-pc-installer.bat` 一键写入 |
| 公网打开 `/admin` 返回 `404` | 正常安全防护设计，防止公网未授权访问管理接口 | 请使用步骤 6 的 `ssh -L 8888:127.0.0.1:18888` 本地转发访问 |
