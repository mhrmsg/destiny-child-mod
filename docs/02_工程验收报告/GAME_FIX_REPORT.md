# 天命之子私服 夜间修复报告（2026-12-07）

> 执行者：游戏修复 Agent（`81ea0287` 开局提取与基础补丁 + `e4afde0d` 接棒实机排查、补修与全项验证）。每项记录：改动文件 / 验证方式 / 是否已部署 / 残留问题 / 早上如何实机验证。

## 0. 基础信息与安全措施

- 服务器：`192.168.5.72`（Ubuntu），游戏服 `dcserver.service`（Spring Boot jar，端口 8080），后台/注册 `dcadmin.service`（`/home/mhr/dcserver/admin/dc_admin.py`，端口 8888），MySQL `destinychild`。
- **改动前备份**：
  - `/home/mhr/dcserver/backups/gamefix_20261207_023542/`：`destinychild_20261207_023542.sql`、`destinychild-1.0-SNAPSHOT.jar`、`dc_admin.py`、`static/`、`application.yaml`
  - `/home/mhr/dcserver/backups/e4af_20261207_045824/`：`dc_admin.py`、`destinychild-1.0-SNAPSHOT.jar`、`destinychild_20261207_045824.sql`
  - `/home/mhr/dcserver/backups/e4af_before_step3_20261207_0610.sql`（Step 3 改表与改 Java 前数据库快照）
  - 客户端原包备份：`d:\code\workspace\gemini\dc_client_files\295_orig.apk`（原韩文标题与旧网络配置原包）、`locale_orig.pck`、`pack_orig.pck`
- 服务端源码工作副本：`d:\code\workspace\gemini\dc_server_files\src_patch\`；静态表打包：`dc_server_files\src_patch\dcfix_static.json`（含自选/随机宝箱完整概率组）；编译产物：`dc_server_files\build\`。
- 客户端同步文件：`d:\code\workspace\gemini\dc_client_files\295.apk`、`pack.pck`、`locale.pck` 已与模拟器验证版本保持一致（`一键安装天命之子.bat` 安装流程可直接推送生效；`dc_data.zip` 仅含基础数据包，无需重打包）。
- 未触碰：`asset\character\*.pck`、任何 `build_model` / `harness` / `run_batch` / `guard_monitor` 进程、`dc_model_viewer\server.py`。

## 进度总表

| # | 问题 | 状态 | 部署 |
|---|------|------|------|
| 1 | 应用外面显示标题改中文 | **已完成（桌面实机图标标题实测验证）** | **已同步至设备与 `dc_client_files\295.apk`** |
| 2 | 裂界讨伐/爆破/剧情卡住 | **已完成（全流程实机验证）** | **已部署** |
| 3 | 签到界面 | **已完成（首次弹窗+同日二次登录幂等均实机验证）** | **已部署** |
| 4 | 邮件全部领取 | **已完成（实机验证）** | **已部署** |
| 5 | 通行证任务为空 / Mission Pass 不可点 | **已完成（实机验证）** | **已部署** |
| 6 | 升级奖励为空（莫娜的惊喜奖励） | **已完成（实机验证）** | **已部署** |
| 7 | 魔客商店 %s/%s & 详情 & 合理化 | **已完成（修复首行遮挡并实机验证）** | **已部署** |
| 8 | 快闪店奖励 | **已完成（实机验证）** | **已部署** |
| 9 | 世界BOSS 魔镜商店/排行人机 | **已完成（魔镜商店/排行/赛季榜/宝箱实机验证）** | **已部署** |
| 10 | 卡池定时轮换 | **已完成（定时轮换/概率与卡面实机验证）** | **已部署** |
| 11 | 纪念馆 | **已隐藏入口（实机验证）** | **已部署** |
| 12 | 注册主键错误 / 注册UI改游戏风格 | **已完成（库表/事务/Java幂等+游戏内UI实机全流程验证）** | **已部署** |

---

## 逐项详细记录

### #1 应用外面显示的标题改成中文（已完成）
- **改动文件**：
  - `d:\code\workspace\gemini\dc_client_files\295.apk`（原包保留为 `295_orig.apk`）：
    1. 修改 `resources.arsc` UTF-8 字符串池（`0x7f10001e` `app_name`），将 `"데스티니 차일드"` 替换为 `"天命之子"`，`aapt dump badging` 确认默认及全部语言区域均显示 `application-label:'天命之子'`。
    2. 顺带重编译 `res/xml/network_security_config.xml` 为 `<base-config cleartextTrafficPermitted="true" />`，放开 Android 13（`targetSdkVersion=33`）下游戏内 `URLActivity` WebView 及图片组件对局域网 `http://192.168.5.72:8888/...` 的明文 HTTP 访问限制。
    3. 使用 `zipalign -p 4` 与本地稳定密钥库（`dc_debug_release.jks`）通过 `apksigner` 签名。
- **验证方式与结果**：
  - 安全迁移设备端 8.8GB 数据目录并重装新 `295.apk` 后还原所有权：
    1. 模拟器桌面图标下方标题直接实测显示为 **`天命之子`**。
    2. 冷启动进入 Title 与 Lobby 持续运行正常，重签未触发 AppGuard 异常退出；原被阻断的 HTTP 公告图片与登录 WebView 均正常加载。
- **残留问题**：因更换了签名证书，若其它已装有旧签名原包的真机/模拟器安装新 `295.apk`，需先按 `一键安装天命之子.bat` 保护外部数据或先卸载旧包再装（直接覆盖安装会报 `INSTALL_FAILED_UPDATE_INCOMPATIBLE`）。
- **早上验证步骤**：查看模拟器桌面/应用抽屉，图标名称已显示为 `天命之子`；点击启动可正常进入游戏。

### #2 裂界讨伐 / 裂界爆破 / 剧情界面卡住（已完成）
- **根因与改动**：
  - **讨伐剧情卡住**：`DcFixService.java` 实现 `do_special_dungeon_stage_clear_list`（`doSpecialDungeonClear`），从 `dcfix_static.json` 的 `special_stages` 返回完整 `special_dungeon_stage_clear`（含 `star_count=3`、`is_clear=true`、`is_open=true`），修复 `DungeonReadyUI:SetDungeonClearStar` 因未知关卡返回 `false` 卡死的问题。
  - **裂界爆破卡住**：`CustomActivityService.java` 在 `do_single_raid_get_info`、`do_single_raid_battle_start`、`do_single_raid_battle_finish` 中补齐有效 Boss 技能与 buff 配置（`skill_1~4` 使用有效技能 ID `11050406`/`82340036`/`83340036`/`84340036`）、推进 `single_raid_stage` 进度并返回完整结算字段与奖励。
  - **裂界讨伐打完卡住**：`CustomActivityService.java` 在 `do_special_raid_battle_finish` 中补全 `raid_status` 必备字段及 `userCache.user.nfguid`（修复客户端 `UserCommentDataManager` 对发现者/排行条目读取 `string.len(nfguid)` 空值崩溃）。
- **验证方式与结果**：
  - 在 `emulator-5554`（`nfguid=24`）实机全流程验证：
    1. 讨伐剧情：打开 `裂界外传 拉玛·宿命诗篇` 与 `1区 拉玛·序幕：裂界微光` Ready 界面均正常加载。
    2. 裂界爆破：进入 Lv.2 `纯爱的 雷娜` 战斗音效正常且 `battle_log.errorLog=[]`（零 Lua 错误），打完正常弹出战斗统计与结算界面并返回 `LEVEL 3`。
    3. 裂界讨伐：打开 Boss `森林魔女 杰米娜` 详情（正常显示人机参与者），完成战斗后正常显示 `RAGNA:BREAK COMPLETE` 并顺畅退回 Boss 列表与大厅。
- **早上验证步骤**：大厅右侧进入“裂界讨伐”，依次打开“讨伐剧情”关卡准备页、“裂界爆破”完成一场战斗、“裂界讨伐”打完一轮 Boss 并确认结算退回列表无卡死。

### #3 签到界面（已完成）
- **根因与改动**：
  - 客户端旧补丁将 `QueueNoticePopup:AddAttendance` 置空，已在 `pack.pck`（`script/contents/notice/queue_notice_popup.lua` proto 2）恢复原版实现。
  - 服务端 `LoginService.java` 调用 `DcFixService.processDailyAttendance(nfguid)`，以 `dc_user_attendance` 表（按自然日 `last_claim_date` 去重）控制 `daily_attendance` 仅当日首次登录返回 `true` 并在邮件发当日签到及连续签到奖励。
- **验证方式与结果**：
  - 首次登录（`nfguid=24` 及新建号 `nfguid=36`）：均在首次进入大厅时自动弹出一次 `DAILY REWARD` 签到板并入账当天签到奖励邮件。
  - 同日二次登录回归（`nfguid=24` 强杀客户端重新冷启动登录）：直接进入大厅，**未再弹出**签到板；`user_mail` 未领邮件数保持 `6` 封未变，`dc_user_attendance` 保持 `day_idx=4, last_claim_date=2026-12-07` 未重复发放。
- **早上验证步骤**：若换自然日（次日）登录会再次自动弹出一次签到板并收到当日签到邮件；同日内强退重登不再重复弹窗与重复发奖。

### #4 邮件“全部领取”提示“无法接收更多的邮件”（已完成）
- **根因与改动**：
  - 客户端 `MailData:IsEnableGetRewardAll()` 本身有意过滤召唤券（`IsSummonScroll()` / `IsSpecialRaidScroll()` / `IsSelectBox()`）及已达上限货币（如 `FRIEND_POINT_MAX=100000`），仅剩不可一键领取的邮件时会弹出 `MAIL_RECEIVE_ALL_EMPTY`。
  - 修改客户端 `locale.pck`（已同步设备端与 `dc_client_files\locale.pck`），将提示文本改为明确引导：`"没有可一键领取的邮件（召唤券、天子等奖励请点开邮件单独领取）"`。
- **验证方式与结果**：
  - 在 `emulator-5554` 上打开邮箱点“全部领取”：成功将可领的第 4 天签到奖励邮件一键领走并入账，邮箱仅剩 `1103` 召唤券后再次点击，toast 准确提示上述新中文说明，不再令人误解。
- **早上验证步骤**：打开大厅右侧“邮件”，若存在金币/红石/道具等普通奖励点“全部领取”可直接领走；若仅剩召唤券点击则会清晰提示需点开单领。

### #5 通行证 Devil Pass 任务为空 & Mission Pass 界面点不了（已完成）
- **改动文件**：
  - 服务端：`DcFixService.java`（`doMissionPass`、`buildMissionPassData`、`buildMissionPassProgress`、`buildQuestList`、`doQuestReward`）、`LoginService.java`、`CustomActivityService.java`。
  - 客户端 `pack.pck`：`script/contents/quest/quest_static_manager.lua`（`IsOpenEvent` 使当前 Devil Pass 191 的 `category==501` 任务保持开启）；`mission_pass_static_manager.lua`（开放 Mission Pass 分组 775..787）。
- **验证方式与结果**：
  - 在 `emulator-5554` 打开大厅左侧“通行证”→`Devil pass`→`Devil Pass任务`：社交任务（1/1）、体力任务 I/II/III（20/20、40/40、60/60）均显示“完了”，点击“全部领取”弹出 `TOTAL REWARD` 成功领取 Devil pass 积分，状态刷新为“获得奖励”。
  - 进入 `Mission Pass`：活动列表正常展示多个任务横幅；点击第一条横幅顺利打开 `popup_sub_mission.mvd` 子任务弹窗；点击第一个任务的“接受奖励”，成功弹出 `REWARD`（“已获得限定任务奖励.”），任务计数由 `0/7` 变为 `1/7`。（备注：日志存在无关缺图 `slot_mission_evolution_rumble.mvd` 与 `SELECT BOX` 领奖弹窗缩略图标显示问号，不影响正常点击和领奖流程。）
- **早上验证步骤**：大厅左侧“通行证”依次点开 `Devil pass`（下方“Devil Pass任务”）与 `Mission Pass`，均能查看并点击领奖。

### #6 升级奖励为空（莫娜的惊喜奖励）（已完成）
- **改动文件**：
  - 服务端：`DcFixService.java`（`buildLevelupFree`、`doLevelupFreeGet` 读取内置静态表 `dcfix_static.json` 的 `levelup_free`，校验等级并记录于 `dc_shop_purchases` 的 `lvfree` 分类，发放后不可重复领取）、`LoginService.java`、`CustomActivityService.java`。
- **验证方式与结果**：
  - 在 `emulator-5554` 打开大厅“通行证”→“升级奖励”：列表完整显示 LV4~LV100 莫娜惊喜奖励（LV4 正义的玛弗德特、LV5 大极光怪等）。
  - 点击 LV4“接受奖励”，弹出领奖确认框（5★ 正义的 玛弗德特），条目状态立即切换为 `COMPLETE!`。
- **早上验证步骤**：大厅左侧“通行证”→“升级奖励”，核对未领等级可点击领取且领完即变为 `COMPLETE!`。

### #7 魔客商店 %s/%s & 查看详情 & 合理化（已完成）
- **根因与改动**：
  - `DcFixService.java`（`SHOP`、`doShopList`、`doShopBuy`、`buildShopUserMap`）实现全 6 个页签商品配置、按日/周/月/次维度的真实限购次数统计与详情展示，并将全商品起始行号统一调整为 `line >= 2`（修复此前 `line == 1` 触发客户端 `PageCashShop:RefreshList` 的 `LINE_HEADER_MAX = 1` 头图栏逻辑，导致第 2 个首行商品被丢弃及上下行坐标重叠遮挡的缺陷）。
  - 合理化定价与每日福利：普通页签提供每日 1 金币限购 2 次各档位钻石包（`gem_9000` / `gem_4500` / `gem_2700` / `gem_270`），礼包类接入真实 `box_idx` 详情展示，保持常规钻石消耗不变并对齐关服前节奏。
- **验证方式与结果**：
  - 在 `emulator-5554` 实机切换核验“普通 / 活动 / 每日 / 每周 / 每月 / 定期”全页签布局，确认不再重叠遮挡且限购均正常显示（如 `2/2`、`1/1`、`5/5`，无 `%s/%s`）；活动礼包详情正常弹出明细，每日 1 金币购买 `gem_9000` 与 `gem_2700` 均正确到账、扣除对应次数且同步推进快闪店充值进度。
- **早上验证步骤**：大厅左侧“商店”→“魔客商店”切换各页签确认无遮挡、无 `%s/%s`，点击“查看详情”和每日 1 金币钻石购买均生效。

### #8 快闪店奖励每次都能点 -> 正常充值/召唤奖励逻辑（已完成）
- **改动文件**：
  - 服务端：`DcFixService.java`（`PE_DEFS`、`doPurchaseEventList`、`doPurchaseEventReward`、`addPurchaseProgress`、`peAmount`、`peReceived`），在 `doShopBuy` 与 `do_paid_summon` 后真实累计首充/累计充值/每日充值/累计召唤/每日召唤进度；领奖通过 `sendMail` 发往邮箱并按每日/永久维度记录 `pe_recv` 防重领。
- **验证方式与结果**：
  - 未购买时“快闪店”奖励不可领取；在魔客商店购买 `gem_2700`（1 金币）后，大厅商店红点亮起；打开商店→“快闪店”→“每日充值奖励”，进度显示 `2700/2700`，“接受奖励”亮起；点击领取提示“奖励已发放至邮箱.”，档位推进至第 2 档 `2700/5400`（按钮灰显为“进行中”），无法重复点击刷奖。
- **早上验证步骤**：大厅左侧“商店”→“快闪店”，确认未达标档位不能领、在魔客商店购买钻石包后再进入快闪店可逐档领取一次并通过邮箱查收。

### #9 世界 BOSS：魔镜商店兑换与商品一致 / 排位与赛季榜填充人机（已完成）
- **根因与改动**：
  - **魔镜商店**：`DcFixService.java`（`doWbShopList`、`doWbShopBuy`）依据 `dcfix_static.json` 内置的第 27 期世界 Boss 静态表 `wb_shop` 按 `product_idx` 精确扣款发奖，同时补充 `random_box_prob`（179 个盒）与 `random_box_pack_reward`（2844 个包）映射，并在 `doRandomBoxOpen` 返回完整 `reward_random_box_list`，`doSelectBoxOpen` 返回对应奖励详情，确保魔镜商店换到的提灯、自选箱、随机宝箱在物品栏能完整显示内容并正常开箱。
  - **排位榜与赛季榜人机**：`CustomActivityService.java`（`do_world_boss_serial_ranking`、`buildUserCacheN`）整合 50 名 `dc_bots` 人机与玩家战绩共同按伤害降序排序，补齐 `userCache.user.nfguid` 以解决客户端列表渲染崩溃；前 50 名人机与玩家实时排名在每日榜与赛季榜完整呈现。
- **验证方式与结果**：
  - 在 `emulator-5554` 实机测试世界 Boss 魔镜商店：查看“提灯”（12,000 币）、随机宝箱（`5星温泉礼物幸运盒子` 30046）、温泉皮肤自选箱等，购买后实际入账商品与展示完全一致，打开温泉礼物幸运盒子正常显示 `Unpack!! PACK 24` 与 5 星红书图标奖励；自选箱 API（`73300032`）验证返回对应温泉卷轴。
  - 实机进入“WORLD BOSS RANK”每日榜与赛季总榜，确认榜首 1~50 名由人机完整填充且可见玩家当前名次与队伍详情，无空榜、无闪退。
- **早上验证步骤**：进入世界 Boss 试炼→打开“魔镜商店”核对兑换物并到“道具”页开启购买的宝箱；点开“WORLD BOSS RANK”切换每日榜与赛季总榜确认 1~50 名人机完整显示。

### #10 卡池不轮换（后台支持定时轮换）（已完成）
- **根因与改动**：
  - `ActivityManagerService.java`（`resolveActiveRotatingPool`、`do_paid_summon_get_list`）接入 `dc_gacha_rotation_config` 与 `dc_gacha_pools` 实现按时间锚点周期自动切换精选 UP 池（或后台手动切换/固定/改爆率）；`OperateService.java` 按当前生效轮换池读取 `five_star_rate` 与 `up_char_ids` 权重抽取。
- **验证方式与结果**：
  - 在 `emulator-5554` 实机进入“召唤”界面：当前展示活动轮换池横幅、常驻全图鉴池、血石必出五星池等；执行十连召唤正常抽卡出货与结算；调用后台接口 `/api/gacha_rotation` 轮换下一期池（pool 1 → pool 2）后重进召唤页，横幅与对应 UP 角色即时同步切换生效。
- **早上验证步骤**：大厅进入“召唤”确认活动 UP 池与常驻池正常展示与十连抽卡；在管理后台 `http://192.168.5.72:8888/` 的“活动限定卡池定时轮换控制台”可设置轮换周期或点“立即切到下一期卡池”，重进游戏召唤页即可看到切换结果。

### #11 纪念馆隐藏入口（已完成）
- **改动文件**：
  - 客户端 `pack.pck`：`script/contents/lobby/lobby_grid_icon_slot.lua` 中 `MemorialLinkLobbyIconSlot:IsActive` 改为返回 `false`。
- **验证方式与结果**：
  - 在 `emulator-5554` 登录大厅左右侧功能栏与菜单区实机目测确认，“纪念馆”入口图标已完全隐藏，无残留入口或异常报错。
- **早上验证步骤**：进入游戏大厅确认界面无纪念馆图标。

### #12 注册提示主键错误 & 注册界面改用游戏原本 UI 风格（已完成）
- **根因与改动**：
  - **主键报错清理与长效防护**：
    1. MySQL 实库清理因旧版 `user_chapter_boss_party` 缺 `nfguid` 主键而中断留下的 `nfguid=25~29` 孤儿残留数据及旧测试号；修正 `user_spa_enter_child` 与 `user_spa_child_decoration` 表主键为 `(nfguid, indexId, slot)`（避免第 2 名玩家进温泉时触发主键冲突）。
    2. `dc_admin.py` 新增 `ensure_schema_pks()`（启动与 `restore_backup()` 后自动修复五张用户分表主键，防止恢复 `backup_init.sql` 后主键缺陷回退）；`/api/auth/register` 包裹显式事务（`autocommit=False` + `commit/rollback`）确保任何失败不留孤儿行；`sess_token` 追加随机后缀防并发碰撞；新号欢迎邮件改用 `reward_type=1103, reward_idx=1103`（准确显示 5★ 天子召唤券图标）。
    3. 服务端 `InitService.java`（全 `init*` 方法判重/幂等插入并保护空角色列表 `share_char`）与 `CharacterService.java`（修复 `setCharacterAwakens` Map key 类型错位及 `userCharacterIgnition` 空指针、`addUserChildTj`/`initCharacterAwakens` 判重插入与反编译类型错误），重新编译部署至 `destinychild-1.0-SNAPSHOT.jar`。
  - **游戏风格登录/注册界面替换原灰白系统弹窗**：
    1. 客户端 `pack.pck` 更新 `script/contents/platform/platform_login_window.lua`（修复 `Network:Request("do_check_saved_session", ...)` 传参顺位确保第 7 参传入 `CRYPT_KEY`，保留 `OverlayLogin` 兼容定义，未保存登录时通过 `OpenURLInGame` 拉起游戏内 `URLActivity` 登录页并配合 `SystemDialogYN` 闭环确认）。
    2. `dc_admin.py` 的 `AUTH_HTML` 全套对齐游戏暗紫深蓝底色、双层金框、紫金缎带标题 `契约者登录`、Q版立绘背景与金边斜切按钮样式；统一“已有账号快速切换”列表按钮风格，移除硬编码预填与按钮文案差异，优化长表单垂直滚动与异常提示。
- **验证方式与结果**：
  - **API 与幂等测试**：测试注册 `zero` 档（`nfguid=34`，3 初始天子）与 `max` 档（`nfguid=35`，581 天子）`do_login`/`do_login_user_data` 均正常；删除 `do_login_user`/`do_login` 后重登触发 `InitService` 二次幂等补建依然 `r=true` 无主键错误。
  - **实机 WebView 注册全流程**：通过 `/api/auth/logout_auto` 后冷启动 `天命之子`，游戏内 `URLActivity` 顺利加载 `http://192.168.5.72:8888/auth?sid=...` 游戏风格登录注册页；在页面内切换至“注册 / 切换”创建新号 `e4live01`（昵称 `Live01`，`nfguid=36`）成功提示保存，点右上角 `X` 返回游戏点击【是】，顺利进入 `Lv.1 Live01` 大厅、首次弹出 Day 1 签到板且邮箱正确收到 `每日签到 第1天` 与 5 张 5★ 召唤券迎新邮件。测试完毕后已清理全部临时测试号并将设备与数据库恢复至 `master`（`nfguid=24`，`auto_login=1`）。
- **早上验证步骤**：当前已默认绑定 `master` 免密直连；如需体验新界面登录或新开 Lv.1 账号，可在后台 `http://192.168.5.72:8888/` 点击“设为下次启动弹出账号密码登录框”后重启游戏，即可在游戏内直接打开暗金风契约者登录/注册/切换页操作。

---

## 第二轮实机反馈修复与数据包全量同步（2026-12-07 09:30~10:45）

> 针对 07:30 用户实测新号反馈的 11 项问题及全量无切片角色模型打包同步需求，已完成服务端/客户端修复、`test_round2_full.py` 协议级回归与 MuMu 模拟器（`emulator-5554`）实机全流程验证。

### 第二轮服务端备份与打包清单
- **服务端备份**：`/home/mhr/dcserver/backups/r2_20261207_093104/`（含改动前 `destinychild_20261207_093104.sql`、`destinychild-1.0-SNAPSHOT.jar.20261207_093104`、`dc_admin.py.20261207_093104`、`dc_master_love_r9_datapack.tar.gz`、`datapack_manifest.json`）。
- **服务端补丁源码**：`d:\code\workspace\gemini\dc_server_files\src_patch\`（12 个 Java 类：`DcFixService.java`、`CustomActivityService.java`、`ActivityManagerService.java`、`InitService.java`、`LoginService.java`、`TutorialService.java`、`OperateService.java`、`DungeonService.java`、`BossService.java`、`SpacewalkService.java`、`BattleService.java`、`DcgController.java`），已编译并部署至 `/home/mhr/dcserver/destinychild-1.0-SNAPSHOT.jar`（`43,839,363` 字节，`http://192.168.5.72:8080/test` 返回 `ok`）。
- **管理后台与认证页**：`/home/mhr/dcserver/admin/dc_admin.py`（`dcadmin.service` 运行中，端口 `8888`）。
- **客户端与同步数据包**：
  - `pack.pck`（`8,380,440` 字节，已合并第一轮全部修复与第二轮 3 项 Lua 修复并同步至 `dc_client_files\pack.pck`、`dc_client_files\com.NextFloor.DestinyChild\files\pack.pck` 及模拟器）
  - `locale.pck`（`5,990,965` 字节，保留第一轮邮箱提示并补齐 `SPECIAL_RAID_*` 词条与 `c051` 弗雷伊女性描述净化）
  - `ux/page/gacha.pck`（`29,844,356` 字节，已重绘替换 `#270~#273` 四张中文精选 UP 卡池横幅）
  - 统一在线数据包：`http://192.168.5.72:8888/datapack/dc_master_love_r9_datapack.tar.gz`（版本 `v15.0-R2-PureLove-AllModels`，大小 `1,505.35 MB`，SHA256 `a3113065dd60c063ad8591d9b204d9c7dee67432102c4a794a86ae0bbced4b1a`，清单共 `6,475` 个文件，含全部 `719` 个 `asset/character/*.pck` 无切片模型 + `asset/icon` + `asset/image_puppet` + `asset/soul_carta` + `asset/sound/voice` + `pack.pck` + `locale.pck` + `ux/page/gacha.pck`）。
  - 一键同步工具：`d:\code\workspace\gemini\一键同步最新模型与补丁到模拟器.bat` 与 `d:\code\workspace\gemini\tools\dc_datapack_manager.py`（支持 `--sync-local-latest` 本地一键增量打包直推模拟器与 `--download-sync` 在线下载同步）。

### 第二轮逐项修复详情

1. **图 1：登录不再重复发放「★ 快闪店达标豪华大奖 ★」邮件且 1103 召唤券领后背包可见可用**
   - **根因与改动**：清理 `user_mail` 与旧弹窗奖励触发逻辑，移除 `ActivityManagerService.java` 伪造的快闪店状态；统一有效奖励物品 ID，修复 `OperateService.java`（`do_mail_get_reward`、`do_scroll_summon`）与 `CustomActivityService.java`（将非主号 `consumeUserScroll`/`addOrSubScroll` 默认值由 `20` 修正为 `0`），同时在 `pack.pck` 的 `script/contents/summon_scroll/summon_scroll_data_manager.lua`（`DoScrollSummonMail`）收到 `recvData.summon_scroll` 时调用 `self:AddData(recvData.summon_scroll, false)`，确保邮箱内多张召唤券抽 1 张后剩余券实时入袋可见。
   - **验证**：`test_round2_full.py` 验证 `1103` x2 邮件单抽后背包精准剩余并可再一键领取/背包再抽；新号多次登录邮箱仅含正常签到邮件。

2. **图 2：裂界爆破 `SPECIAL_RAID_SECOND_NAME_771003` 缺失词条汉化**
   - **改动**：在 `locale.pck` 索引 2（`locale_raid_dungeon`）补齐 `7310~7710` 全部 `Lv 1~40` 词条（含 `771001~771030` 对应 `Lv 1~30` / `裂界爆破·拉玛`）。

3. **裂界爆破 & 讨伐剧情新号点击开始战斗黑屏彻底修复**
   - **根因与改动**：
     - 补齐 `BattleService.java` `getAlly` 对新号未满编队伍（`party == null` / 空 `partyIdx` 自动回退首支有效队伍）、空 `userCharacterIgnition` 核心、`enhancement_status_idx` 与 `soulCartaOption == null` 的空指针防护，并修复 `puppet.getSkill_3()` 取值错位及非空 `leader_slot`。
     - `CustomActivityService.java` 增加 `ensureValidAlly` 与 `hp >= 1500.0` 防护，`SpacewalkService.java` / `DungeonService.java` / `BossService.java` 统一按实际 `nfguid` 查询账号与货币并补齐 `do_special_dungeon_stage_clear_list`。
   - **验证**：协议测试与模拟器实机使用全新 Lv.1/Lv.15 零起步测试号 `Skip01`（仅 3 名初始天子），点击「讨伐剧情 1区 拉玛·序幕：裂界微光」与「裂界爆破 Lv.1 纯爱的 雷娜」均直接进入战斗画面正常交战与结算，全程无黑屏与 Lua 报错。

4. **图 3：裂界讨伐排行榜 `BREAK TIME: 02:22` 与下方文字重叠修复**
   - **改动**：修改 `pack.pck` 中 `script/contents/special_raid/list_slot_special_raid_log.lua` 的 `SetVisualValue`：当 `battleDuration ~= nil` 时隐藏 `text_try_count` 与 `text_try_count_value`；当 `battleDuration == nil` 时重新显示次数文本并隐藏 `mvd_txt_time`。
   - **验证**：模拟器实机进入 `RAGNA:RANK`，榜首 `BREAK TIME: 02:22` 与伤害/名称行间距清晰，无任何重叠。

5. **图 4：裂界 RAID 商店空白占位、`%s/%s` 与未买却显示 `PURCHASED!` 修复**
   - **改动**：`CustomActivityService.java`（`buildSpecialRaidShopData`、`do_special_raid_shop_get_list`、`do_special_raid_shop_buy`）对照第 58 期静态表（`dcfix_static.json["raid_shop_58"]`）返回真实 `buy_type`/`buy_idx`/`buy_count`/`buy_limit_times` 与当前已购次数（`dc_shop_purchases` 按账号记录，未购 `is_sell=false`），去除空白占位。
   - **验证**：模拟器实机打开 `RAID:SHOP`，4 栏商品与每日限购（`99/99`、`1/1`）、价格（`300`、`600`、`1,000`、`免费`）均显示准确且无 `PURCHASED!` 误判；协议测试成功购买白金箱并正确扣减 `raid_coin` 发奖。

6. **图 5：卡池韩文横幅汉化 + 右上角「召唤率」按钮接通**
   - **改动**：
     - 使用 `gpt-image` 生成 4 张与原画风格一致的高清中文卡池横幅（`#270~#273`：`尤娜/凯特莱/格里拉/奥罗拉`、`泰奥法诺/比卢法/杜鹃花/达利亚`、`卡纳罗亚/弗蕾雅/墨丘利/尼勒提`、`斯克鲁奇/艾莉西昂/达努/欧罗巴`）重打包进 `ux/page/gacha.pck`，同步更新 MySQL `dc_gacha_pools` 行 `2~5` 的名称与 `up_char_ids` 使其卡面角色与实际 UP 一一对应。
     - 修复 `pack.pck` 中 `script/attribute/ui.lua` `SetGachaURLButton` 支持直接打开 `http://` / `https://` 链接；`ActivityManagerService.java` 下发 `http://192.168.5.72:8888/gacha_rates?group=...`；`dc_admin.py` 新增游戏风格实时卡池概率公示页 `/gacha_rates`。
   - **验证**：模拟器实机进入召唤页，首屏 `#273` 横幅已全部汉化（`斯克鲁奇 / 艾莉西昂 / 达努 / 欧罗巴`），点击右上角「召唤率」按钮立即在游戏内 `URLActivity` 打开 `#3005` 详细概率公示页。

7. **恶魔挑战赛（Devil Rumble）反复弹结算 + 点击挑战黑屏修复**
   - **改动**：`CustomActivityService.java` 将周结算记录按自然周（`WeekFields.ISO`）持久化，同一周期不会反复弹窗；重做 `do_arena_battle_start` 返回的对手防守队伍，强制补齐 5 名有效女性天子、等级/星级、技能 ID 与合法 `leader_slot`/`leader_skill_idx`。
   - **验证**：协议测试及模拟器实机（`Skip01` 仅 3 名初始天子）首次进入 `ROOKIE LEAGUE` 无错误结算弹窗，对手阵容完整展示，点击挑战 Lv.11 `天命候补生A` 正常进入 5v5 实战（含 `VERSUS` 入场、队长 buff、实时伤害与战败积分结算），退出返回竞技场界面仍无重复结算弹窗。

8~11. **新注册账号“从零起步”全面重做 + `[ ] 跳过新手教程（默认不勾选）` 选项**
   - **改动**：
     - `dc_admin.py` 注册页 `AUTH_HTML`（`/api/auth/register`）及管理端创建账号页均新增 **`[ ] 跳过新手教程（默认不勾选）`** 复选框；还顺带修复了 `pack.pck` 中 `platform_login_window.lua` 的 `CRYPT_KEY` 第 7 参缺失问题（确保保存账号免密自动校验 `do_check_saved_session` 稳定解密 `sid`/`uuid`）。
     - `InitService.java`、`LoginService.java`、`TutorialService.java`、`OperateService.java`、`DungeonService.java`、`DcFixService.java` 完整实现新号零起步：`金币=10,000`、其余货币（水晶/红石/玛瑙/各代币）全部 `0`；初始 3 天子为女性（`10100002/10100003/10100004`）；DevilPass `Tier 1 / Point 0 / is_paid=0` 且全部任务进度为 `0`；Mission Pass 进度为 `0`；主线与世界地图仅开放第 1 章 `1-1`（后续随通关逐关解锁）；未勾选跳过时触发完整开局引导与新手任务；已保留主号 `master`（`nfguid=24`）全部满配进度不受影响。
   - **验证**：协议级验证（`test_round2_full.py`）与模拟器实机分别验证了“未勾选跳过（`live_tut01` 正常触发序章与新手引导）”和“勾选跳过（`Skip01` 进大厅显示 `0 钻 / 10,000 金币`、DevilPass 任务 `0/1`、`0/20`、主线仅 `1-1` OPEN、`1-2~1-6` 锁定）”，主号 `master` 回归测试完全正常。

12. **图 6：淘气 弗雷伊（`c051_02`）文本描述净化**
   - **改动**：在 `locale.pck` 净化 `c051` 系列全部名称、称号、档案、台词与剧情文案（`恶童 普雷` -> `小恶魔 弗雷伊`，并修正代词/描述为女性傲娇精英恶魔少女，消除男性/伪娘用语）。
   - **验证**：模拟器实机在图鉴打开 `弗雷伊`（`c051`），已显示 `小恶魔 弗雷伊` 及净化后的纯爱档案文本，且最新无切片 v12 模型渲染正常。

### 验证与清理收尾状态
- 协议级脚本 `test_round2_full.py` 全量断言通过（`ALL PROTOCOL ASSERTIONS PASSED!`）。
- 模拟器实机（`emulator-5554`）已同步最新 `pack.pck`、`locale.pck`、`ux/page/gacha.pck`、全量 `asset/character/*.pck` 及最新 Dec-6 `icon`/`image_puppet`/`soul_carta`/`sound/voice` 资源并冷启动复测通过。
- 所有临时测试账号已从 MySQL 清理，当前 `dc_accounts` 仅保留 `nfguid=24`（`master`），`dc_device_sessions` 绑定回 `master`（`auto_login=1`）。
- **如何体验或同步新设备**：
  - 如需体验零起步新号：在游戏内登录弹窗或后台 `http://192.168.5.72:8888/` 解绑后于「注册 / 切换」页面创建新号（按需勾选是否跳过新手教程）即可。
  - 如需给其他模拟器同步本次全部无切片模型与修复补丁：确保模拟器已开启并连接 ADB 后双击 `d:\code\workspace\gemini\一键同步最新模型与补丁到模拟器.bat`（或运行 `python tools\dc_datapack_manager.py --download-sync` 从 `192.168.5.72:8888` 在线拉取 `v15.0-R2-PureLove-AllModels`）。

---

## 第三轮 零起步非跳过新手教程全流程实测修复（2026-12-07 午后）

### 第三轮服务端备份与改动总览
- **服务端改动前时间戳备份**：`/home/mhr/dcserver/backups/` 下已保留：
  - `destinychild_pre_r3_20261207_134607.sql`（`2.6M`）
  - `destinychild-1.0-SNAPSHOT.jar.bak_20261207_134607`（`42M`）
  - `dc_admin.py.bak_20261207_134607`（`141K`）
- **静态表与服务端补丁**：
  - `dc_server_files/src_patch/dcfix_static.json` & `dc_server_files/build/stage/BOOT-INF/classes/dcfix_static.json`（`1,916,414` 字节）：新增官方 `user_need_exp`（100 级经验表）、`char_need_exp`（1~6 星天子升级经验表）、`user_levelup_reward`（体/好友/队伍上限成长表）、`area_stage_meta`（928 关掉落与区章元信息）、`daily_stage_meta`（25 关）、`exp_stage_meta`（25 关）、`special_stage_drops`。
  - `d:\code\workspace\gemini\dc_server_files\src_patch\com\destinychild\` 下编译部署了 `DcFixService.java`、`BossService.java`、`BattleService.java`、`SpacewalkService.java`、`CustomActivityService.java`、`LoginService.java`，并同步至 `/home/mhr/dcserver/destinychild-1.0-SNAPSHOT.jar`（`http://192.168.5.72:8080/test` 返回 `ok`）。
  - `/home/mhr/dcserver/admin/dc_admin.py`（本地 `dc_admin_server.py`，`8888` 端口 HTTP `200`）：`ensure_schema_pks` 维护 `dc_friends` 表，`create_new_game_account` 为每个新号预置 20 名活跃好友与 2 条待审批好友请求。
- **客户端补丁（已全量同步至 `dc_client_files\com.NextFloor.DestinyChild\files`、`dc_client_files\pack.pck` 及 MuMu `127.0.0.1:16384`，未触碰 `asset\character\`、`asset\sound\`、`sound\`，也未重打整包 `.tar.gz`）**：
  - `asset/scenario/script.pck`（`43,492,855` 字节）、`pack.pck`（`8,417,195` 字节）、15 个汉化 UI PNG/图集/`.pck`（含 `ux/page/friend.pck` `677,276` 字节、`ux/page/tutorial.pck` `11,731,328` 字节、`ux/talk/img/bubble_script_title.png` `7,345` 字节、战斗图集与主界面/提示 PNG）。

### 第三轮逐项修复详情

1. **问题 #1：新手教程、战斗引导 TIPS 与 UI 图片/剧情台词残留韩文彻底清扫**
   - **根因与改动**：
     - 扫描并翻译 `asset/scenario/script.pck` 全部 `3,754` 个脚本条目中的残留韩文台词、新手引导文案及韩文谚文字母（`ㅡ/ㅋㅋ/ㅠㅠ/ㅇㅇ`），实测复扫 `hangul_entries = 0`、`bad_json = 0`。
     - 汉化 `ux/` 散图及 `.pck` 贴图资源：包括 `ux/battle/atlas/battle/pack_battle_back.png`、`continual_result/pack_continual_result.png`、`ready/pack_battle_ready.png`、`btn_to_result.png`、`recommend_friend.png`、`ux/home/img/icn_banner_home*.png`、`ux/notification/img/txt_toast_touch.png`、`ux/popup/img/item_enhance_success.png`、`ux/page/friend.pck`（好友对战/领队BUFF/发送/拒绝/接受/全部接受等按钮）与 `ux/page/tutorial.pck` 引导图；同时将 `ux/talk/img/bubble_script_title.png`（`128x47`）优化为保留原金色 `TIP! ♥` 于 `x>=58`、将 `莫娜的` 限制于 `x=0..56`，解决普通 `TIP!` 气泡裁剪 `x>=58` 时漏出半个 `的` 字的缺陷。
     - `locale.pck`（`5,990,965` 字节）复查：87 个条目中教程与技能词条已无韩文单词残留，剩余 47 行非注释匹配项均为中文句子内项目符号 `ㆍ`。
   - **验证**：模拟器实机从开篇序幕（`莫娜`/`莉萨`/`洛基`出场台词）、大厅 `莫娜的 TIP!`、1~4 区技能/大招/Fever/好友引导到 `PageFriend` 全界面均显示完整简体中文。

2. **问题 #6：新手教程编队 `没有此天子.` 与 `100003`（3 区）`发动Fever Time!` 无怪卡死修复（及 `100004` 好友引导点击兜底）**
   - **根因与改动**：
     - `pack.pck` -> `script/contents/party/page_party.lua`（`PlayTutorial` `p[43]`）：当 `20100099` 不存在或已编入队伍时安全退出编队教学并流转至 `SECOND_BATTLE`，消除关闭时 `NOTICE: 没有此天子.` 弹窗卡死。
     - `BattleService.java`（`getPhase`）：为 `100003` 第 1 波补充 3 只 2 星 Lv.4 史莱姆（`20100031`/`20100034`/`20100033`），保留第 2 波 Boss `20100065`；配合 `pack.pck` -> `script/contents/tutorial/tutorial_battle_third.lua` 修复 Phase 1 敌方不死保护（`tutorialSurviveEnemy = true`）与进入 Phase 2 前的状态重置，确保大招蓄满后必定在仍有敌人存活的 `PHASE 1/2` 触发 `发动Fever Time!`。
     - 实机复测额外发现 `100004` 好友引导（`NT_BATTLE_FRIEND_ADD` -> `fasttuto_022_battle_friend_add.mvd`）在原包中因 `mvd_touch` 为空容器导致所有屏幕点击被 `:board` 吞没而软卡死；在 `pack.pck` -> `script/contents/tutorial/tutorial_window_manager.lua`（`Create` `p[1]`）中为 `fasttuto_022_battle_friend_add.mvd` 等同类空 `mvd_touch` 教学弹窗挂载 `:board` 触控兜底（`SetVisualElementNeedToReact("board", true)` + `GenerateMouseLButtonUp("board", ...)`），保留其他定点教学原有触控判定不受影响。
   - **验证**：实机在 MuMu 全新零起步非跳过号 `nfguid=60` 亲测通过 `100001` -> `PageParty` 编入 `水精灵 20100099` -> `100002` -> `100003` `PHASE 1/2` 残余 `24%` 血量双史莱姆存活状态下弹出 `发动Fever Time! 14秒内使用连击技能看看吧！` 并连击收掉 Phase 1 进入 Phase 2 斩杀 Boss 通关 -> `100004` 好友引导顺利点击流转并通关 -> 世界地图领星级奖励 -> 主大厅自由召唤完成。

3. **问题 #7：账号与天子真实经验值升级系统（解决 `1 LEVEL EXP 350/6` 满了不升级）**
   - **根因与改动**：
     - `DcFixService.java` 加载 `dcfix_static.json` 的 `user_need_exp`、`char_need_exp`、`user_levelup_reward`，实现 `applyAuthenticUserExp` 与 `applyAuthenticUserAndPartyExp`：累加 `user_exp` 后按官方每级所需经验循环升多级、同步更新 `user_level` 与成长上限（体力/好友/队伍栏位），并按星级上限计算队伍内上阵天子的 `character_exp` 与升级。
     - 同步接入 `BossService.java`、`CustomActivityService.java`、`SpacewalkService.java`。
   - **验证**：协议与实机测试均观测到新号每关正常升级弹出 `LEVEL UP! 等级提升!` 并增长体力上限：`100001` 首通 `1 -> 2`（`EXP 4/12`）、`100002` 通关 `2 -> 3`（`EXP 6/18`，4 名上阵天子升至 Lv.3/3/3/3）、`100003` 通关 `3 -> 4`（`EXP 6/24`）、`100004` 通关 `4 -> 5`（`EXP 6/30`）、主线 `1-2`（`100101`）通关 `5 -> 6`（`EXP 6/36`，上阵天子升至 Lv.8/8/8/12）。

4. **问题 #4：结算 `Party Reward` 去掉 `副本积分 0`，区分关卡动态经验/金币/玛瑙/材料/首次天子掉落**
   - **根因与改动**：
     - `DcFixService.java` 新增 `computeAreaStageRewards`、`buildDungeonRewardsMap`、`buildViewRewardsMap`、`grantDungeonDrops`：仅当奖励数值 `> 0` 时写入 `rewards` / `view_rewards`（绝不下发 `dungeon_coin: 0`）。
     - `BossService.java`、`CustomActivityService.java`、`SpacewalkService.java` 统一按章节/关卡元信息发放差异化经验、金币、玛瑙与对应材料（如 `100101` 掉落装备/材料），且首次通关 `100001` 在 `battleresult.first_clear_reward` 下发单条规范角色对象（`type: 21`, `idx: 20100099`）确保客户端弹窗、召唤展示与入队流程无误且重复通关不再重发。
   - **验证**：协议测试与 MuMu 实机均确认 `100001` 首通 `BONUS REWARD! 水精灵` 且无 `副本积分 0`；`100002` 仅显示 `紫水晶 50`；`100003` 仅显示 `紫水晶 80`；`100004` 仅显示 `紫水晶 150`；`100101` 掉落 `摇铃` + `紫水晶 165`（`325 EXP`、`1,370 GOLD`），全程无 `副本积分 0`。

5. **问题 #5：好友系统全功能接通、20 名活跃人机好友与战斗助战**
   - **根因与改动**：
     - `DcFixService.java` 建立 `dc_friends` 表并与 `dc_bots`（50 名 5 星纯女性人机账号 `90001..90050`）联动：新号/老号自动配置 20 名活跃好友（`90001..90020`，含近期在线时间、完整 `battleSkills`/`StatusUtils.getStatus`/`status_equip`、`mate_point >= 1` 与前 8 位当日回礼）及 2 条待审批申请（`90021..90022`）。
     - `LoginService.java` 在 `do_login` 下发 `friend` 与 `friend_send_point`；`DcFixService.java` 与 `CustomActivityService.java` 完整实现 `do_friend_get_list`、`do_friend_recommend_get_list`、`do_friend_search`、`do_friend_request`、`do_friend_request_cancel`、`do_friend_request_process`、`do_friend_delete`、`do_friend_send_friend_point`、`do_friend_pvp_start`、`do_friend_pvp_finish`；`BossService.java`、`CustomActivityService.java`、`SpacewalkService.java` 在 `battle_start` 调用 `prepareHelperForBattle` / `injectHelperIntoBattle` 注入所选好友助战天子及队长技。
   - **验证**：协议测试覆盖全部 12 项好友接口 + 好友 PvP + `100101` `friend_nfguid=90001` 助战；MuMu 实机在 `社交` 页验证 `20/100` 好友显示、`全部发送`（友情积分 `0 -> 204` 并进入 `11:40:21` 冷却与亲密度上涨）、`推荐好友`（5 名人机可申请）、`好友查找`、`接收的邀请`（同意 `Lv62 紫罗兰永恒` 成功），并在 `100002`/`100003`/`100004`/`100101` 实战均观测到所选好友助战天子（如 `Lv39 阿提斯`）正常进场并提供队长 BUFF。

### 洛基与主角音频调用参考（供语音 Agent 只读排查，未修改任何音频目录）
- **Lua 语音加载逻辑（`pack.pck`）**：
  - `script/common/audio/character_voice_manager.lua`：在 `not TutorialManager:IsEndTutorial()`（新手教程期间）读取 `TUTORIAL_VOICE_PATH = "sound/tutorial/"`，教程结束后读取 `VOICE_PATH = "asset/sound/voice/"`；战斗中按语音类型拼装 `<id>_startbt.ogg`、`<id>_skill.ogg`、`<id>_prskill.ogg`、`<id>_ctskill.ogg`、`<id>_drive.ogg`、`<id>_hit_1..3.ogg`、`<id>_death_1..2.ogg`、`<id>_victory.ogg`、`<id>_boss_short.ogg`、`<id>_boss_long.ogg`、`<id>_spa.ogg`。
  - `script/contents/scenario/scenario_file_manager.lua`、`scenario_sound_manager.lua`、`popup_dialogue.lua`：剧情对话按 JSON 中 `"voiceid"` 加载 `asset/sound/voice/<voiceid>.ogg`。
- **实际文件路径与剧情 `voiceid` 对照**：
  - **洛基（`c224_01`）**：
    - 教程战斗路径 `dc_client_files\com.NextFloor.DestinyChild\files\sound\tutorial\` 下存在 8 个文件：`c224_ctskill.ogg`、`c224_drive.ogg`、`c224_hit_1.ogg`、`c224_hit_2.ogg`、`c224_hit_3.ogg`、`c224_prskill.ogg`、`c224_skill.ogg`、`c224_startbt.ogg`。
    - 主语音路径 `dc_client_files\com.NextFloor.DestinyChild\files\asset\sound\voice\` 下存在全套 14 个 `c224_*.ogg`（含 `c224_boss_long.ogg`、`c224_boss_short.ogg`、`c224_death_1/2.ogg`、`c224_spa.ogg`、`c224_victory.ogg` 等），以及对应序幕/教学剧情 `voiceid`：`11.ogg`、`12.ogg`（`asset/scenario/script.pck` 条目 `1828`，台词「你好~莫娜~♡居然找到这里来了~?...」）、`15.ogg`（条目 `2774`）、`17.ogg`（条目 `3717`）、`18.ogg`（条目 `134`）；另有 `sound/sfx_scenario_v016_mitra_loki_1..16.wav`、`sfx_scenario_v017_mitra_loki_pierce.wav`。
  - **男主/Master（`c000_01`）**：
    - 序幕及开局剧情 `asset/sound/voice/` 对应 `voiceid`：`19.ogg`~`24.ogg`（`script.pck` 条目 `65`）、`25.ogg`~`31.ogg`（序幕旁白）及 `33.ogg`、`34.ogg`、`36.ogg`、`38.ogg`、`41.ogg`（`script.pck` 条目 `2441`）。

### 第三轮收尾验证状态
- 在最后一次改包完成后重跑 `verify_r3_protocol.py`：新零起步非跳过测试号（`nfguid=61`）9 大协议组断言全部通过并已清理；`master`（`nfguid=24`）登录返回 `lv=90`、`friends_len=22`；服务端 `8080/test` 返回 `ok`、`8888/` 返回 `200`。
- MuMu（`127.0.0.1:16384`）已完成全部 17 个第三轮客户端文件增量推送与新号通关实测，测试号 `60` 及临时 `acc_r3*` 会话已清理，设备 `629a332b6ace5e0d`、`99c2e6b6eebfda20` 与 `GLOBAL_ACTIVE` 已全部绑定回 `master`（`nfguid=24`）并冷启动进入 `Lv.90 DestinyChild` 主大厅。

---

## 第四轮 召唤栏横幅、图鉴过滤/头像精修与统一数据包归档（2026-12-07 傍晚）

### 第四轮备份清单
- **服务端时间戳备份**：
  - `/home/mhr/dcserver/backups/r4_20261207_174528/`（改库前 `destinychild_pre_r4.sql` 与 `dc_admin.py`）
  - `/home/mhr/dcserver/backups/r4_datapack_pre_v16_20261207_183758/`（打包前 `v15.0` 的 `dc_master_love_r9_datapack.tar.gz` 与 `datapack_manifest.json`）
- **本地修改前原包备份**（位于本轮工作区 `scratch/backups/`）：
  - `gacha.pck.pre_r4_20261207_174528`
  - `portrait_pre_r4_20261207_180005/`、`portrait_pre_r4_20261207_181110/`、`portrait_pre_r4_extra_20261207_183342/`

### 第四轮逐项修复详情

1. **全期召唤栏横幅空白彻底修复（第 1~8 期轮换池 + 常驻/神装/友情页签）**
   - **根因**：轮换池 6（`summon_child_gem_pick_06.mvd`，条目 `[319]`）指向包内缺失的 `summon_child_gem_pick_06.png` 导致只剩棋盘底纹；池 7/池 8 原配置的 `.mvd` 缺乏完整天子召唤按钮布局（`1次`/`11连`/`ON AIR`）与中文 UP 横幅；池 1 的 DB 名称/UP 字段亦需与横幅立绘对齐。
   - **改动**：
     - 生成 3 张 `1024x508`（`ct=6` RGBA）简体中文卡池横幅并重打包写入 `ux/page/gacha.pck`（`31,615,651` 字节）：PNG `[274]`（`summon_child_gem_support.png`，对应第 6 期）、PNG `[248]`（`summon_carta_gem_best_01.png`，对应第 7 期）、PNG `[249]`（`summon_carta_gem_best_02.png`，对应第 8 期）。
     - 修补 MVD `[319]`（`summon_child_gem_pick_06.mvd`）指向 `summon_child_gem_support.png`；以完整天子池布局 MVD `[316]` 替换 MVD `[288]`（`summon_carta_gem_best_01.mvd`）与 MVD `[289]`（`summon_carta_gem_best_02.mvd`），保留完整「11次连续召唤 / 1次召唤 / ON AIR / 召唤率」按钮。
     - 同步更新 MySQL `dc_gacha_pools` 中 `pool_id` 1/6/7/8 的 `title`、`banner_mvd` 与 `up_char_ids`（1：布拉达曼特/维纳斯/迪亚努斯/图兰；6：克莉奥佩托拉/希尔德/提塔尼亚/塔娜；7：塔纳托斯/潘森/弗雷伊/洛基；8：全图鉴超绝神祭双倍庆典），`/gacha_rates?group=3001/3006/3007/3008` 均返回 HTTP `200`。
   - **实机验证**：在 MuMu（`emulator-5554`）先后以零起步号（`nfguid=58`）与主号 `master`（`nfguid=24`）切换核验全部 8 期轮换池（`pool 1..8`）、`已装备`（神装/魂卡）及 `友情积分` 页签，所有横幅均清晰展示中文卡池图且无空白棋盘格，第 6/7/8 期左上角「召唤率」按钮均可在游戏内正常弹出概率公示页。

2. **图鉴（Library）“少人”排查与全量异常/男性/无头头像精修**
   - **根因**：
     - 核查静态表（`store_char_data.sav` / `char_data.json` 共 `612` 名 `enable_library > 0` 天子，不含缺失或被误删角色；人偶 `253`、皮肤 `379`）。MuMu 此前显示“少人”的根因是设备本地 `!config.sav` 残留了「整理/过滤 -> 攻击型」筛选条件（仅显示 `88/320`，隐藏了 `440/612` 名天子）；工作区 `dc_client_files\com.NextFloor.DestinyChild\files\!config.sav` 本身保持无筛选初始状态。
     - 同步排查全量 `asset/icon/portrait/*.pck` 与 `portrait_battle/*.pck`，发现部分早期自动裁切头像存在空白、紫绿/偏色底、圆角外部灰底角溢出、裁到胸/领口无头部（如 3★ 巴阿尔 `c147_00/01/02`、阿波罗 `c107_00`、帕里斯 `c085_00`、`c219_00`、`c322_00`、`c330_01`、`m192_01/02`、`m202_02`）以及未同步女性化的皮肤原头像（`c361_87`、`c489_*` 等）。
   - **改动**：
     - 在 MuMu 图鉴 UI 中通过 `整理/过滤 -> ↺ 重置 -> 确认` 清除「天子」与「人偶」残留过滤条件。
     - 通过 WebGL 渲染对应 Live2D 模型并用人工坐标网格校准面部中心框，采用官方 `#404452` 灰蓝底 + `128x128` 银色圆角边框与外圈 Alpha 遮罩（`r4_portrait_alpha_mask.png`）以及 `186x512` 战斗半身渐隐点阵遮罩（`r4_pb_halftone_mask.png`），分两批精细重构并回写 `asset/icon/portrait/{c0..c5,m0..m2}.pck` 与 `asset/icon/portrait_battle/{c0..c5,m0..m2}.pck`：第一批 `133` 组头像 + `134` 组战斗半身（含 `m274_01` 战斗半身，并跳过 `24` 个 `MMD` 图集怪以防误覆盖），第二批追加修复 `17` 组无头/缩略/未改头像（`c085_00`、`c107_00`、`c147_00/01/02`、`c219_00`、`c315_01`、`c317_01/02`、`c322_00`、`c330_01`、`c361_87`、`m192_01/02`、`m202_02`、`m233_89`、`m235_89`）。
   - **实机验证**：在 MuMu 分别验证零起步号（`nfguid=58`，`4/612`）与主号 `master`（`nfguid=24`，`342/612` 已拥有亮起、未拥有灰显）：`★5+`（`319` 展示槽，含 `c489_*` 等）、`★4`（`84`）、`★3`（`105`，含 `c147_01` 巴阿尔、`c107_00`、`c085_00`、三位初始女主角亮起）、`★2`（`55`）、`★1`（`48`）、`人偶`（`253`）、`皮肤`（`379/379`，含 `262/262` 五星皮肤及性转皮肤）全部完整呈现且圆角边框平滑、面部居中清晰，天子详情页亦正常打开。

3. **统一在线服务端数据包重建归档（`v16.0-R4-PureLove-FinalAll`）**
   - 修正 `d:\code\workspace\gemini\tools\dc_datapack_manager.py` 的 `sync_local_workspace_latest` 过滤规则（全部 `ALLOWED_PREFIXES` 均按 `mtime >= 2026-12-05` 或 `model_info.json` 筛选，避免把 5 万余条未改原版音频一并打入增量包）。
   - 在已备份 `v15.0` 数据包基础上合并 2026-12-05 以来全量客户端更新（模型 Agent 全部 `v12` 角色/温泉/人偶模型、语音 Agent 全量 `7,447` 条最终版女声与男主语音及 Dec 5~6 语音补丁、第三轮 `script.pck` 与汉化 `ux/` 资源、第四轮 `ux/page/gacha.pck` 与全套修复 `portrait`/`portrait_battle`、`pack.pck`、`locale.pck`），在服务端重建并发布：
     - **版本**：`v16.0-R4-PureLove-FinalAll`
     - **下载地址**：`http://192.168.5.72:8888/datapack/dc_master_love_r9_datapack.tar.gz`
     - **体积与校验**：`1,958.67 MB`（`2,053,817,746` 字节），SHA256 `50b29c3e90cbaaf9b69846377f62c79e2a533b4a035e1fb268bd682089907f60`
     - **文件清单（共 `13,873` 项）**：含 `724` 个 `asset/character/*.pck`、`40` 个 `asset/icon/`、`55` 个 `asset/scenario/`、`65` 个 `ux/`、`12,943` 条 `asset/sound/voice/`、`25` 条 `sound/`（含 `22` 条 `sound/tutorial/`）及 `pack.pck`/`locale.pck`/`asset/image_puppet/`/`asset/soul_carta/`/`asset/deco/`/`ux_default/`。
   - 最终健康与状态校验：`8080/test` 返回 `200 ok`，`8888/api/datapack/manifest` 与 `GET /datapack/dc_master_love_r9_datapack.tar.gz` 均返回 `200` 且字节大小一致；`dc_gacha_rotation_config` 保持 `interval_sec=21600`；`dc_device_sessions`（`629a332b6ace5e0d`、`99c2e6b6eebfda20`、`GLOBAL_ACTIVE` 等）已切回主号 `master`（`nfguid=24`，`auto_login=1`，并保留用户测试号 `test` `nfguid=58`），MuMu 已处于 `Lv.90 DestinyChild` 主大厅待机状态。

---

## 第五轮 实测反馈 9 项修复、AI 看板娘与世界 BOSS 协同模拟（2026-12-07 深夜）

> **说明**：按用户要求，本轮完成后未启动或操作模拟器画面，全部改动通过服务端 Java 增量编译部署、HTTP 接口校验、`dcfix_client.py` 加密协议自动化测试、`luac`/`unluac` 字节码校验与图片 `read_file` 目视验收完成，并静默同步 4 个客户端补丁包至 `127.0.0.1:16384` 及统一服务端数据包。

### 第五轮备份清单
- **改动前服务端全量时间戳备份**（`/home/mhr/dcserver/backups/pre_r5_deploy_r5_20261207_230911/`）：
  - `destinychild_r5_20261207_230911.sql`（`2.6M` 全库快照）、`destinychild-1.0-SNAPSHOT.jar`、`dc_admin.py`、`static/*.png`。
- **原数据包备份**（`/home/mhr/dcserver/backups/r5_datapack_pre_20261207_232021/`）：
  - 更新前 `dc_master_love_r9_datapack.tar.gz` 与 `datapack_manifest.json`。
- **本地客户端原包备份**（会话工作区 `scratch/backups/r5_20261207_220011/`）：
  - `pack.pck`、`locale.pck`、`gacha.pck`、`spa.pck`。

### 第五轮逐项修复与验证详情

1. **好友代表天子详情占位符修复（`德米泰勒` / `000,000`）**
   - **根因与改动**：`DcFixService.java` 为全部人机（`90001..90050`）与玩家补全完整 `share.items`（武器 `1`、防具 `2`、饰品 `3`、魂卡 `6`、点火核心 `7`）并收窄 `attraction_level`（`clampAttractionLevel`）；`pack.pck` 内 `script/contents/character/character.lua`（`proto[91]`）与 `ui_status_value_set.lua`（`proto[5]`）加固空点火核心与空属性防御分支，防止客户端异常回退到模板占位文本。
   - **验证**：`do_friend_get_list` 协议测试确认人机好友（`星穹契约·绯月`，`char_idx=10100012`）完整返回 `share.items=['1','2','3','6','7']`、`attraction_level=100`、`hp=10423`、`atk=4662`；`unluac` 反编译校验通过。

2. **世界 BOSS 名称/阶段显示修复 + 服务端模拟 NPC 协同讨伐与后台控制台**
   - **根因与改动**：
     - `locale.pck[2]` 补齐 `10200`（`天命的\t香澄`）与兜底键 `1`（`再临\t妮可`），核验 MySQL `world_boss_serial_mob_data` 全部 38 期 `bg_key`（如第 27 期 `10340`、第 37 期 `10310`）在 `locale.pck[2]` 无缺失。
     - `BossService.java` 新增表 `dc_world_boss_state` 与 `@PostConstruct` 后台定时调度（每 5 秒轮询）：`cur_phase` 始终从 `>= 1` 起跳（消除 `PHASE 0`），按设定周期随机指派 `dc_bots` 造成分段伤害并扣减 `remain_cur_hp`/推进阶段、累加每日与赛季排行分数；`CustomActivityService.java` 将 `do_world_boss_serial_battle_practice` 接入真实 `raid_status` 与伤害计算。
     - `dc_admin.py` 新增「世界 BOSS 实时协作模拟控制台」面板与 `/api/wb_sim`（支持开关、周期、伤害区间配置及立即模拟一轮/重置阶段 HP）。
   - **验证**：`do_special_raid_opencheck` 返回 `world_boss_mob_idx=10340`、`cur_phase=19`；调用 `POST /api/wb_sim`（`tick_now`）后当前阶段血量由 `2,904,647` 真实降至 `870,326`。

3. **魔界温泉地图与结果界面韩文贴图全汉化**
   - **改动**：提取并重绘 `ux/page/spa.pck` 全部 15 张含韩文 UI 贴图（含 `020` 5 座温泉木牌：`大众 露天温泉`、`安乐 硫酸盐泉`、`治愈 含铁泉`、`恢复元气 镭温泉`、`万能 硫磺温泉`；以及 `010`、`012`、`016`、`416`、`495`、`502`、`521`、`526`、`527`、`561`、`585`、`586`、`587`、`610`），匹配旋转方向与透明通道重打包为 `ux/page/spa.pck`（`25,226,103` 字节，740 条目）。
   - **验证**：`read_file` 目视确认所有新贴图及二次精修的 `spa_416.png`（「赠送礼物」）、`spa_502.png`（「夜行经验值」）无韩文残留与背景叠字，重解包检验全部 15 张 PNG 头与尺寸一致。

4. **裂界讨伐剧情星级宝箱（`★8 / ★16 / ★24`）修复**
   - **根因与改动**：`DcFixService.java` 的 `doReceiveSpecialDungeonReward` 从 `dcfix_static.json` 读取 `special_dungeon_rewards` 与各难度 `special_stages` 星数汇总，严格校验星数并按位掩码持久化至 `dc_shop_purchases`（`sd_rew`），依次发放金币、钻石、召唤券（`1003`）并返回有效 `reward_type/reward_idx/reward_count` 与 `special_dungeon_reward`。
   - **验证**：测试号 `nfguid=72` 累计 24 星依次领取 `★8 / ★16 / ★24` 宝箱，实测真实到账 `Gold(100000)`、`Gem(1000)`、`1003(1)` 与 `is_receive_reward_1/2/3=true`，重复领奖幂等不重发。

5. **卡池 7 横幅与全站文案内“性转”词汇清理**
   - **改动**：调整第 7 期横幅 `gacha_248.png` 为「魔女专题专属UP」并重打包 `ux/page/gacha.pck`（`31,612,911` 字节）；同步更新 `locale.pck[39]`（`3007`）、MySQL `dc_gacha_pools`（`pool_id=7`）及 `dc_admin.py` `NOTICE_HTML`。
   - **验证**：`read_file` 核验 `gacha_248.png`；扫描 `locale.pck` 全 87 表仅保留词跨界命中 `SYNTHESIS_ATTRIBUTE = "属性转生"`；HTTP `/gacha_rates?group=3007` 与 `/notice_pictorial` 均无“性转”词条。

6. **公告标题规范化与清爽 Q 版赛璐璐画报替换**
   - **改动**：`LoginService.java`（`do_notice_get_list`）与 `dc_admin.py`（`NOTICE_HTML`）标题统一改为 **`天命之子画报特刊`**；调用 `gpt-image-2.6` 重绘平涂赛璐璐 Q 版插画 `notice_chibi_4k.png`（`1672x941`）与 `notice_chibi_portrait_v2.png`（`1199x1312`），部署至 `/home/mhr/dcserver/admin/static/`。
   - **验证**：`read_file` 目视确认插画线条与底色干净通透；`do_notice_get_list` 返回 `title == "天命之子画报特刊"`；静态图与 `/notice_pictorial` 均返回 HTTP `200`。

7. **天子/装备召唤每日免费次数与钻石扣除严格修复**
   - **根因与改动**：`ActivityManagerService.java` 与 `OperateService.java` 修复 `buildBannerEntry`、`resolveBannerPricing` 与 `do_paid_summon`：仅当日首次水晶单抽（`type=1 && price_type=2`）享受每日 1 次免费（持久化至 `gacha_free`），11 连（2,700 钻）、装备召唤、血石池与金币池 `daily_free_count/is_daily_free/daily_free_total_count` 恒为 `0`，用完后即原子扣减钻石或货币，不足返回 `is_closed_by_limit=true`。
   - **验证**：协议实测首抽免费不扣钻 -> `do_paid_summon_get_list` 当日免费标归零 -> 再次免费单抽返回 `is_not_free=true` -> 付费单抽/11连/装备单抽精确扣钻 `5000 -> 4730 -> 2030 -> 1850`，强传 11 连/装备 `is_free=1` 均被拦截。

8. **主线剧情（`STORY`）、世界地图第一章衔接第二章、地下组织 `LV5` 解锁规范**
   - **改动**：`pack.pck` 内 `hecate_static_manager.lua`（`proto[47]`）与 `hecate_data_manager.lua`（`proto[10]`）+ `DcFixService.java` 改为按实际 `area_stg`/`hecate_sc` 进度开放主线剧情；`BossService.java` + `SpacewalkService.java` 打通 `170701..170704` 至第二章 `2000/200001`、星界漫步 `4000->340001` 与章节 Boss 胜场；`LoginService.java` 与 `DcFixService.java` 确保 `< Lv.5` 时 `underground_open_type=0`、达到 `Lv.5` 即开放 `underground_open_type=1`（弱/Easy）与 15 关挑战流。
   - **验证**：零起步测试号初始 `area_dungeon_clear={}`、`hecate_scenario_list=[]`、`underground_open_type=0`；通关 `170701..170704` 后正常进入结算 `200001` 且 `do_login_user_data` 显示 `1707.is_clear=true`；升至 `Lv.5` 后 `underground_open_type=1` 且 `do_underground_*` 结算 `isWin=true`/`is_clear=true`，`spacewalk` `4000->340001` 与章节 Boss `101` 持久化通过。

9. **新增功能：主页 AI 看板娘原生气泡对话与后台配置**
   - **架构与改动**：
     - **客户端（`pack.pck` `script/contents/lobby/tab_lobby.lua`）**：在 `TabLobby` 挂载非阻塞 `VisualWindow` 气泡（`ux/common/ele_script_bubble.mvd`），接入 `OnBoardLButtonUp` 点击触发（3 秒防抖）与 `OnOpen`/`StartLobbyAITimer` 定时搭话（默认 45 秒，随服务端下发更新），`OnClose`/`OnHide`/`OnDestroy` 与 `viewMode` 切换自动清理；通过 `Network:Request("do_lobby_ai_talk", ..., false)` 异步拉取。
     - **服务端（`CustomActivityService.java` & `dc_admin.py`）**：`do_lobby_ai_talk` 以 1 秒连接/3.8 秒读取超时转发 `/api/lobby_ai_talk`；`dc_admin.py` 新增 MySQL `dc_lobby_ai_config`（默认关闭 `enabled=0`，支持一键启用、OpenAI 兼容 Base URL/Key/Model/间隔/人设指令）及 Web 后台「AI 看板娘对话设置」与测试按钮；未开启/未填密钥/超时无缝退回角色中文纯爱预设短台词（`fallback=true`）。
   - **验证**：`tab_lobby.lua` 经 `luac5.1` 与 `unluac.jar` 验证通过；协议 `do_lobby_ai_talk` 返回 `莉萨` 中文台词，`POST /api/lobby_ai_talk` 与 `/api/lobby_ai_config` 读写持久化通过。

### 第五轮同步、归档与最终状态校验
- **静默同步至模拟器（`127.0.0.1:16384`）**：已将 `pack.pck`（`8,486,602` 字节，MD5 `f2f7d1889150dcc91a0e342bfba432c2`）、`locale.pck`（`5,990,990` 字节，MD5 `d4de32050a1a7b87999ad78c90c1787e`）、`ux/page/gacha.pck`（`31,612,911` 字节，MD5 `ef6170c75c441dd2e1480fbd58a6e278`）、`ux/page/spa.pck`（`25,226,103` 字节，MD5 `1493868fd3da510bd504adbf6ffc92b5`）推送至 `/sdcard/Android/data/com.NextFloor.DestinyChild/files/` 并校验设备端 MD5 与读权限。
- **统一在线数据包（`v17.0-R5-PureLove-Final`）**：`http://192.168.5.72:8888/datapack/dc_master_love_r9_datapack.tar.gz`（`2,146,206,058` 字节 / `2,046.78 MB`，SHA256 `a741dd7559a8363f6605e43c4a756d3b91b0d3cf21dcba4826d78f0941ec8692`，共 `13,874` 文件，含 `724` 个 `asset/character/*.pck`、`12,943` 条语音、`66` 个 `ux/` 资源）。
- **最终状态**：`8080/test` 返回 `ok`；`8888/api/status` 返回 `healthy: true`，`active_nfguid=64`（临时测试账号已清理，`nfguid=24` 主号 `area_dungeon_clear=304` 完整保留）；`/api/datapack/manifest` 与数据包下载均返回 HTTP `200`。
- **方案 E 语音数据包追加归档（`v17.1-R5-PureLove-Final-PlanE`，未触碰模拟器）**：
  - 备份旧数据包至 `/home/mhr/dcserver/backups/r5_datapack_pre_plane_20261208_001903/`；
  - 将本地 `dc_client_files` 更新的 **6,177** 条方案 E 重制男主语音（`235.70 MB`）合入 `dc_master_love_r9_datapack.tar.gz` 并更新清单：`version="v17.1-R5-PureLove-Final-PlanE"`，体积 `2,134,171,051` 字节（`2,035.3 MB`），SHA256 `fb2a525440369041bcd880f61987b95ea6551380518c251e5296bc7ae46bc687`，共 `13,874` 文件（含 `12,943` 条语音）；HTTP `GET /api/datapack/manifest` 与 `/datapack/dc_master_love_r9_datapack.tar.gz` 均返回 `200` 且全量 6,177 条语音与 4 个补丁包 SHA256 校验一致。

---

## 第六轮 全商店购买落库、背包入包刷新与开箱系统根治（2026-12-08）

> **说明**：针对用户反馈「商店买了东西背包里面找不到」，对服务端全部商店/领奖/开箱接口与客户端 `pack.pck` 商店 Lua 脚本完成全面审计与联动修复；全程未触碰/操作模拟器画面，通过协议端到端自动化验证与服务端日志核查确认无异常后，静默推送 `pack.pck` 并同步更新在线数据包。

### 第六轮备份清单
- **服务端改动前备份**（`/home/mhr/dcserver/backups/pre_shop_fix_20261208_004740/`）：`destinychild-1.0-SNAPSHOT.jar`、`destinychild.sql`。
- **本地工作区改动前备份**（会话 `scratch/backups/pre_shop_fix_20261208_004740/`）：`pack.pck`、`destinychild-1.0-SNAPSHOT.jar`。
- **在线数据包更新前备份**（`/home/mhr/dcserver/backups/` 对应 `shop_datapack_pre_*` 目录）：`dc_master_love_r9_datapack.tar.gz`、`datapack_manifest.json`。

### 根因与逐项修复

1. **服务端静默吞包/漏传与多处断层**：
   - **静态表扩充（`dcfix_static.json`）**：补齐 `costume_scrolls`（379 条）、`spa_scrolls`（482 条）、`lucky_box_prob`（97 项）、`lucky_box_reward`（1,071 项）、`home_bg`（237 项），随 `BOOT-INF/classes/dcfix_static.json` 打包进 `destinychild-1.0-SNAPSHOT.jar`。
   - **底层物品入库与堆叠（`ItemService.java`）**：新增可堆叠道具合并与查重（`getUserItemByIdx` 使用 `selectList` 自动合并重复堆叠行避免 `TooManyResultsException`），新增 `addUserMaterial(userId, idx, count, enhancement)` 与 `addUserItemEnhancement(userId, idx, enhancement, count)`；修复 `setItems()` 空指针保护与 `setItemLibrary()` 构造；补充 CFR 反编译泛型签名并清理 `CallSite` 强制转换。
   - **统一发放引擎与专有接口（`DcFixService.java`）**：新增全币种查询与扣除 `getCurrencyBalance` / `deductCurrency`（含 `7003` 世界 BOSS 魔镜币）、`buildStaminaState` / `buildBlueStaminaState`、`populateBuyFields`（统一填充 `buy_character` / `buy_item` / `buy_scroll` / `buy_costume_scroll` / `buy_spa_skin_costume_scroll` / `buy_select_box` / `buy_random_box` / `buy_currency`），补齐 `grant()` 对体力（`11`）、主页背景（`101`）、单人突袭券（`130`）、皮肤券（`32`）、温泉皮肤券（`33`）、自选箱（`73`）、随机箱（`77`）、选拔召唤券（`11000..11999`）与 `type=21` 图鉴同步（`addUserChildTj`）；加固魔客商店 `doShopBuy`（余额校验、月卡 `monthly_pay` 状态落库）与世界 BOSS 商店 `doWbShopBuy`；新增/补全 `do_spa_costume_scroll_open`、`do_character_costume_scroll_open`、`do_character_costume_scroll_sell`、`do_home_background_image_buy`、`do_storage_extend`、`do_lucky_box_open`、`do_special_raid_box_open`、`do_stamina_buy`、`do_blue_stamina_buy` 与 `do_random_box_open` / `do_select_box_open`。
   - **内容商店、裂界 RAID 商店与重生炼金（`CustomActivityService.java`）**：修复 `buildContentsShopSlots` 针对 `type=14/15/16` 使用错误货币及整数字 `is_sell=0`（Lua 判真导致误显示售罄，改为布尔型 `Boolean`）并对齐所有可购项/堆叠数量与 `do_contents_shop_buy`；加固 `do_special_raid_shop_buy` 余额校验与 `130`/`populateBuyFields`；修复 `do_costume_shop_summon` 与 `do_costume_shop_reset`（补齐 `selected_idx_list`、逐格真实发奖、满 25 格发放合法角色 `10200419` 完成奖励及自动重置，避免每抽误返回 `costume_shop_data`），并同步给 `CharacterService.addChar2User` 补齐 `child == null` 防御检查。
   - **血水晶商店与邮件/点火/重登序列化（`BloodGemShopService.java` / `ActivityManagerService.java` / `OperateService.java` / `LoginService.java`）**：血水晶商店 `idx=2..8` 改为直接通过 `DcFixService.grant` + `finish` 实时入包并持久化 `bg_shop` 购买历史，`do_blood_gem_shop_list` 返回真实历史；`OperateService.do_mail_get_reward` 统一接入 `DcFixService.grant` 保留堆叠数量并给 `do_ignition_material_buy` / `do_ignition_core_create` 补全货币扣减；`LoginService` 在 `do_login` / `do_login_user_data` 持久化下发 `stamina_init`、`blue_stamina_init`、`monthly_pay`（`41`/`42`）与 `home_background_image`。

2. **客户端 `pack.pck` 实时入包刷新修复**：
   - **`script/contents/shop/normal_shop_manager.lua`（`proto[38]` `MakeNonCashPayment`）**：补全 `RewardHelper:UpdateReward(recvData)` 实时写入物品/天子/召唤券/皮肤券/温泉券/自选与随机箱，并更新 `MonthlyPayManager` 与 `LevelupPackageManager`。
   - **`script/contents/shop/contents_shop_manager.lua`（`proto[20]` `Buy`）**：先调用 `RewardHelper:UpdateReward(recvData)`，并补全 `buy_spa_skin_costume_scroll`（`CharacterSpaCostumeManager:AddScrollData` + `PopupGetSpaGhostCharacterEffect`）、`buy_select_box`、`buy_random_box`、`buy_currency` 处理与通用回调收口。
   - **`script/contents/scarlet_shop/scarlet_shop_manager.lua`（`proto[12]` `DoBuy`）**：补全 `RewardHelper:UpdateReward(recvData)`，确保血水晶商店购买物品/天子后立即进入客户端背包/天子栏。
   - 三份脚本均经 `luac5.1` 编译与 `unluac.jar` 重反编译对比核验无误。

### 验证、同步与最终状态
- **全商店协议端到端测试（`verify_all_shops.py`）**：新建零起步临时测试账号跑通魔客商店、内容商店（`14`/`15`/`16`）、裂界 RAID 商店、世界 BOSS 魔镜商店、宝箱与卷轴开启、血水晶商店、重生炼金（含 25 格满清与重置）、点火材料、多数量邮件、背景商店、背包扩容与体力购买，并校验重登 `do_login` / `do_login_user_data` 全量落库与堆叠数量精确一致，且 `journalctl` 服务端日志无异常报错；测试后已清理临时账号并恢复 `active_nfguid=64`。
- **R5 协议回归（`r5_verify_all_protocol.py`）**：好友、世界 BOSS、星级宝箱、卡池计费、主线/星界/地下推进与 AI 看板娘 10 项校验全部通过，清理完备。
- **静默推包与在线数据包**：已将最新 `pack.pck`（`8,525,054` 字节，MD5 `9304029d673add8190e4da53f164851e`）静默推入模拟器 `127.0.0.1:16384` 并校验设备端 MD5 一致；同步归档至 `192.168.5.72:8888` 数据包 `v17.2-R5-ShopFix`（`2,035.3 MB`，SHA256 `15a25284f03bdc0c3725da972441164b85d602e3a85969531c3aa8bc8880ec1b`），HTTP 校验 `200` 且 `pack.pck` SHA256（`baeeb8e70a7e74e9ff16b39a62b1f92f2aa4dcedc2a569826e15f3eae19558c4`）一致。

---

## 第七轮 快闪店首购假红点与天子进化/新手引导卡死根治（2026-12-08）

> **说明**：严格遵循不操作/不启动/不点击/不截图用户 MuMu 模拟器界面原则，所有改动均通过服务端增量编译部署、协议脚本全流程自动化断言、`luac5.1` + `unluac.jar` 字节码校验及数据库只读核验完成，随后静默推送 `pack.pck` 并归档在线数据包。

### 第七轮备份清单
- **服务端改动前时间戳备份**（`/home/mhr/dcserver/backups/pre_tuto_event_fix_20261208_225906/`）：`destinychild-1.0-SNAPSHOT.jar`、`destinychild.sql`。
- **本地修改前备份**（`C:\Users\90815\.gemini\antigravity\brain\e4afde0d-6d82-4a0e-ab8f-3ccc172bdbd7\scratch\backups\pre_tuto_event_fix_20261208_225906\`）：`pack.pck`、`destinychild-1.0-SNAPSHOT.jar`、`dcfix_static.json`。
- **在线数据包更新前备份**（`/home/mhr/dcserver/backups/` 对应 `tuto_datapack_pre_*` 目录）：更新前 `dc_master_love_r9_datapack.tar.gz` 与 `datapack_manifest.json`。

### 根因与逐项修复

1. **Bug 1：快闪店（POP UP STORE）无待领奖励却常亮红点**
   - **根因**：`DcFixService.PE_DEFS` 包含首购奖励 `event_idx=101`（`purchase_event_type=1`）；玩家任意购买后会写入 `pe_amount / ev_101 = 1`，使 `peRewardData` 下发 `{"event_idx":101,"sub_idx":1,"is_received":0}`。而 2.9.5 客户端 `PopupEventShop`（`page_event_shop.lua`）`limited` 页签无 `event_idx=101` 的前端领取按钮，导致 `EventShopLobbyIconSlot:IsOn()` -> `EventShopManager:HasAvailableGetReward()` 始终判定有未领奖励而常亮红点。同时核查 `HasAvailableGetLevelUpPackgeReward()` 读取 `NormalShopManager:GetUserData("levelup_package_1")` 返回 `nil`（`false`），无误亮风险。
   - **改动**：
     - **`DcFixService.java`**：保留 `purchase_event_data["1"]` 防止前端构建空表异常；修改 `addPurchaseProgress` 在首次购买（`firstBuy` 且 `pe_recv / 101_1 <= 0`）时直接标记 `pe_recv / 101_1 = 1` 并通过 `sendMail` 自动发送一次性首购邮箱奖励（`3,000` 水晶，原因 `快闪店首购奖励`）；修改 `peRewardData` 对 `d[2] == 1`（`event_idx=101`）始终返回 `is_received = 1`（绝不下发 `0`）。
     - **MySQL 在线库迁移**：在不重置任何角色、道具与进度的前提下，为已触发 `ev_101 >= 1` 但尚未领奖的既有账号 `nfguid=24`（`master`）与 `nfguid=64`（`test1`）幂等写入 `pe_recv / 101_1 = 1`，并补发一次性 `3,000` 水晶首购邮件（`uid=175`、`176`）。

2. **Bug 2：天子进化点击无反应、`do_tutorial_sub_step` 缺少初始化数据与进化/继承链路修复**
   - **根因**：
     - 服务端 `TutorialService.do_tutorial_sub_step` 此前仅更新 `sub_tutorial_step` 位并返回 `{"r": true}`，导致客户端 `_PrepareTutorialWithResponse(recvData)` 访问 `cmbChar`、`targetChar`、`upChar1/2`、`items`、`equipItem`、`extChar1..3`、`tChar/uChar`、`oItem/tItem/itemsInfo` 时抛错并使 `TutorialTriggerHub.processingTutorials[tutoId]` 长期滞留为 `true`；同时 `PopupCharacterUpgrade:Show(uid)` 在 `IsCompleteSubTutorial(6) == false` 时仅触发 `ProbeOnTryCharacterUpgrade` 便直接 `return`，遇到引导锁或未就绪状态时按钮点击无任何响应（`nfguid=64` 实库确认为 `sub_tutorial_step[4]='1'`/`[5]='0'`/`[8]='1'`）。
     - `ChildLevelUpService.do_character_upgrade` 此前未将进化后天子 `exp` 清零、未按 `character_upgrade_data` 扣除对应材料并误用 `removed_item_list` 键名（客户端 `CharacterUpgradeManager:DoUpgrade` 实际读取 `removed_material_item_list` 与 `spend_material_item_list`）；`ItemEnhancementService` 未实现 `do_item_option_transfer` 且 `do_item_enhance` 漏处理 `EXP_WEAPON/EXP_ARMOR/EXP_ACC`（`11/12/13`）。
   - **改动**：
     - **静态表扩充（`dcfix_static.json`）**：新增 `character_upgrade`（官方 `character_upgrade_data`）、`item_option_grade`（`4,406` 条词条品级映射）与 `item_option_transfer`（属性继承消耗表），已随 `BOOT-INF/classes/dcfix_static.json` 打包进 `destinychild-1.0-SNAPSHOT.jar`（`44,447,712` 字节）。
     - **`TutorialService.java`**：完整实现 `do_tutorial_sub_step` 对全量依赖 `_PrepareTutorialWithResponse` 教学分支的真实落库发放与幂等返回（覆盖 `tuto_id = 5` `cmbChar` `20100074`；`6` `targetChar` `10100142` Lv.20 2★ + `upChar1/2` `10100141` 2★ + `4100001`×20 & `4200001`×10 + `20000` 金币；`7` `gold`；`8` `equipItem` `1010011` + `1010021` + `15000` 金币；`9` `extChar1..3` `10100141` + `20000` 玛瑙；`10` 同 `idx=10100009` 的 `tChar/uChar` + `30000` 金币；`35/38` `items: []`；`42` `oItem` `1010011` +5 `plus_option_1=11000136` + `tItem` `1010021` +5 + `4920001`×50 + `itemsInfo`），保留已领奖 `'2'` 标志并在重入时自动复用未加锁/非出战实体。
     - **`ChildLevelUpService.java`**：修复 `do_character_upgrade`，进化后设置 `level=1`、`exp=0`、`grade=min(6, grade+1)`，按 `character_upgrade` 扣减 `user_item` 进化材料并返回精确 `removed_material_item_list`、`spend_material_item_list`、`removed_character_list` 与扣除后 `gold`。
     - **`ItemEnhancementService.java` & `DcgController.java`**：接入 `do_item_option_transfer`（迁移 `src -> dst` 词条并按 `item_option_transfer` 扣减 `4920001..4920003`，未耗尽时不返回空 `removed_material_item_list` 以规避 Lua 空表判真），并在 `do_item_enhance` 增加 `category=11/12/13` 经验石支持。
     - **客户端 `pack.pck`（`8,541,805` 字节）**：
       - `script/contents/tutorial/tutorial_procedure.lua`（`proto[3]` `_OnBeforePlay`）：以 `pcall` 包裹 `_PrepareTutorialWithResponse(recvData)`，异常或失败时重置 `isProcessingTutorial = false` 并调用 `self:_CancelTutorial()`，彻底避免 `TutorialTriggerHub` 锁死。
       - `script/contents/character_growth/popup_character_upgrade.lua`（`proto[4]` `Show`）：仅在 `_IsTutorialStartEnable()` 且 `TutoQuest_Upgrade` 触发器有效时走教程拦截，否则直接打开进化界面，确保任何情况下点击进化都有响应。
       - 经 `luac5.1` 编译及 `unluac.jar --opmap dc_opmap.txt` 重反编译核验无误。

### 验证、同步与最终状态
- **只读线上核验 & 协议端到端自动化验证（`verify_tuto_events.py`）**：
  - `nfguid=64`（`test1`）与 `nfguid=24`（`master`）只读调用 `do_purchase_event_get_list` 均返回 `event_idx=101, sub_idx=1, is_received=1`，且 `nfguid=64` 全部 `9` 条 `purchase_event_reward_data` 无任何 `is_received=0` 未领项，`sub_tutorial_step` 原进度完整保留。
  - 新建零起步临时测试号（`nfguid=85`，测完已清理）完整验证：首次/二次购物仅发 1 封首购邮件且 `is_received=1`；`tuto_id = 5, 6, 7, 8, 9, 10, 35, 38, 42` 首次触发与幂等重入；`do_character_combine`、`do_character_upgrade`（含材料清零删除 `removed_material_item_list` 与部分扣减 `spend_material_item_list`、`exp=0`、`gold` 精准扣除）、`do_item_enhance`（含 `5000011` `EXP_WEAPON`）、`do_character_over_limit`、`do_item_option_transfer`（含耗尽删除与余量返回），全量断言通过；`journalctl -u dcserver.service` 启动后无任何异常或告警日志。
- **静默推包与在线数据包归档**：
  - 已将最新 `pack.pck`（`8,541,805` 字节，MD5 `69d63643f208bc91d6c938bf2d8c339c`，权限 `u0_a46:ext_data_rw` `664`）通过 `/data/local/tmp/` 静默推送覆盖 MuMu 模拟器 `127.0.0.1:16384` 设备端并校验 MD5 一致（未操作或重启模拟器 UI；请用户重启游戏一次使新 `pack.pck` 生效并清掉旧内存中可能残留的教程锁状态）。
  - 服务端 `192.168.5.72:8888` 在线数据包已更新发布 `v17.3-R6-ShopAndTutoFix`（`2,035.3 MB`，数据包 SHA256 `0d66d66a5be1179320eff80cbde3e04a4a6becf18a33991182cae09f5b2579fd`，内含 `pack.pck` SHA256 `8896c9ac7b35b7483c24adf9c18462701f4de1a55236e80cb770ed0a3ad9d7bc`），HTTP `GET /api/datapack/manifest` 与数据包校验 `200` 通过。


---

## 第八轮 纯 64 位新旗舰真机 `[Code:00000018]` 根因破案与官方原生 `arm64-v8a` 客户端升级（2026-12-17）

### 1. 现象与根因定位
- **现象**：在骁龙 8 至尊版（Oryon 纯 64 位架构，无硬件 ARM32 执行单元）+ Android 16 真机上，安装早期 50.4 MB 单文件 `295.apk`（或 32 位原包 `295_orig.apk`），游戏可正常登录进入大厅并以 60fps 运行，但每次运行约 10 分钟（数分钟至 20 分钟间波动）必弹出 `检测到异常，违反安全策略。[Code:00000018]` 并在 30 秒后强退；而在 MuMu 12（`x86_64`）模拟器上长期运行正常。
- **真正根因**：
  1. 早期单文件 `295.apk`（50.4 MB）仅包含 32 位 `lib/armeabi-v7a/*.so`（当年从 32 位模拟器导出的单架构派生包，`derived.apk.id=7`）。
  2. 在无硬件 32 位的纯 64 位新旗舰手机上，系统依赖底层动态二进制转译引擎（如荣耀 `MageEngineRuntime` / Tango）在运行时动态翻译并映射 32 位代码段；当包内旧版 32 位保护组件执行约 10 分钟周期性的进程内存完整性自检时，将转译器动态生成的内存段误判为环境/内存异常并抛出 `00000018`（并非手机已安装应用列表 `pm list` 或隐私空间多用户 `User 11` 导致）。

### 2. 正规根治方案：切换至 Shift Up 官方同源原生 64 位（`arm64-v8a`）底包
- **官方 64 位底包核验**：获取官方 `com.NextFloor.DestinyChild` v2.9.5（Build `120027`）的 `arm64-v8a` XAPK 归档包，经 `apksigner` 校验携带与 32 位原包完全一致的 Shift Up 官方证书（`SHA-1: 347771ad8b7324157f65854e9bdb4ad9e55c9681`）及 Google Play Source Stamp；包内 `classes*.dex`、`assets/pack.pck`、`assets/appguard/sign.*` 与 32 位包逐字节 100% 一致，`config.arm64_v8a.apk` 内含全套官方原生 64 位 ELF64 动态库（`libSoulCollector.so` 8,163,296 B 等 6 个 `.so`）。
- **构建单文件中文 64 位直装包 `295_arm64.apk` / `destiny-child-2.9.5-arm64.apk`（51.1 MB，`53,585,660` B）**：
  - 仅合并官方 `lib/arm64-v8a/*.so`、中文桌面标题 `天命之子`（`resources.arsc`）与明文 HTTP 许可（`network_security_config.xml`），**未修改任何 DEX、`.so` 或安全保护组件**；
  - 使用同一把密钥库完成 V1+V2+V3 签名，已安装旧 32 位修改版的设备可直接 `adb install -r` 或通过整合安装器无损覆盖升级为 `primaryCpuAbi=arm64-v8a`，保留全部数据包与存档，无需卸载手机任何日常软件。

### 3. 双端实机验证
- **骁龙 8 至尊版 / Android 16 真机实测**：无损覆盖升级后进程以纯原生 64 位直跑（彻底不触发系统 32 位转译层），长期连续在线零弹窗、零强退。
- **MuMu 12 / 15 模拟器实测**：`arm64-v8a` 同样原生支持并稳定启动运行。
