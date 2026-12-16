# 《天命之子》Master-Love（ML向）剧情与演出独立沙盒工程构建报告

> 所有产物均严格输出至独立沙盒目录，现网游戏目录 `dc_client_files`、`dc_server_files` 与数据库未发生任何写入与变更。

## 一、现网文件只读零变动核验（SHA-256）

| 现网核心文件 | 预期基准 SHA-256 | 构建后实测 SHA-256 | 核验状态 |
| :--- | :--- | :--- | :--- |
| `asset/scenario/script.pck` | `76ab79933fab25fd6dba5d872f996e1b7160dfef8362d7e5238f2fda9ea74812` | `76ab79933fab25fd6dba5d872f996e1b7160dfef8362d7e5238f2fda9ea74812` | 一致（未改动） |
| `locale.pck` | `05b697bfacd385a1575eda8be59ebc79fd5c28479076f4b0436685bed80bd1dc` | `05b697bfacd385a1575eda8be59ebc79fd5c28479076f4b0436685bed80bd1dc` | 一致（未改动） |
| `pack.pck` | `8896c9ac7b35b7483c24adf9c18462701f4de1a55236e80cb770ed0a3ad9d7bc` | `8896c9ac7b35b7483c24adf9c18462701f4de1a55236e80cb770ed0a3ad9d7bc` | 一致（未改动） |

## 二、五大沙盒交付物清单

1. **全游角色与 ML 人设词典**：[`01_config/role_ml_dictionary.json`](file:///d:/code/workspace/gemini/dc_bespoke_workshop/08_ML向剧情独立沙盒工程/01_config/role_ml_dictionary.json) — 合计 `1,209` 个角色基数：`mc_male` `2` 名（`c000`、`c444`），`swapped_female` `467` 名，`female` `740` 名；含 `39` 组核心角色 ML 人设、推荐 `facial` 集合与称呼规范。
2. **独立 ML 本地化包**：[`02_output/locale_ml.pck`](file:///d:/code/workspace/gemini/dc_bespoke_workshop/08_ML向剧情独立沙盒工程/02_output/locale_ml.pck) 与 [`03_reports/locale_ml_diffs.json`](file:///d:/code/workspace/gemini/dc_bespoke_workshop/08_ML向剧情独立沙盒工程/03_reports/locale_ml_diffs.json) — 全包 `87 / 87` 条目可读，`79 / 79` 非目标条目逐字节一致；修改 8 项条目共 `588` 行，TSV 列数错位 `0` 处；`HECATE_GROUP[2005]` 已修正为 `2005	Chapter.5`。
3. **独立 ML 全量剧情与演出包**：[`02_output/script_ml.pck`](file:///d:/code/workspace/gemini/dc_bespoke_workshop/08_ML向剧情独立沙盒工程/02_output/script_ml.pck)、明文展品 [`02_output/showcase_json/`](file:///d:/code/workspace/gemini/dc_bespoke_workshop/08_ML向剧情独立沙盒工程/02_output/showcase_json/) 与 [`03_reports/staging_changes.json`](file:///d:/code/workspace/gemini/dc_bespoke_workshop/08_ML向剧情独立沙盒工程/03_reports/staging_changes.json) — 合计改造 `2363 / 3,754` 份脚本（Tier A `28` 组独特精修 / `30` 份含孪生映射 + Tier B `2333` 份智能升级）。
4. **零依赖独立剧情演出预览工坊**：[`04_preview/preview_server.py`](file:///d:/code/workspace/gemini/dc_bespoke_workshop/08_ML向剧情独立沙盒工程/04_preview/preview_server.py)、[`04_preview/preview.html`](file:///d:/code/workspace/gemini/dc_bespoke_workshop/08_ML向剧情独立沙盒工程/04_preview/preview.html) 与 [`04_preview/启动独立预览器.bat`](file:///d:/code/workspace/gemini/dc_bespoke_workshop/08_ML向剧情独立沙盒工程/04_preview/启动独立预览器.bat)。
5. **自动化 QA 质检与离线应用脚本（未执行）**：[`03_reports/qa_report.json`](file:///d:/code/workspace/gemini/dc_bespoke_workshop/08_ML向剧情独立沙盒工程/03_reports/qa_report.json) 与 [`05_optional_apply/确认后应用到游戏_请勿误点.py`](file:///d:/code/workspace/gemini/dc_bespoke_workshop/08_ML向剧情独立沙盒工程/05_optional_apply/确认后应用到游戏_请勿误点.py)。

## 三、7 项自动化 QA 质检汇总

| 质检项目 | 实测指标 | 结果 |
| :--- | :--- | :--- |
| 1. script_ml.pck JSON 合法与 TOC 一致性 | `3754 / 3754` JSON 合法；TOC Hash 逐项一致=True；步骤序号断层=`0` | 通过 |
| 2. Lua 引擎交互分支与富文本标签校验 | `branch` / `jump_phase` 死链=`0`；未闭合标签 `3644 -> 0`；非法 facial/distance/pos=`0/0/0` | 通过 |
| 3. 剧情对白韩文残留核查 | `0 -> 0` | 通过 |
| 4. locale_ml.pck 完整性与列对齐 | `87 / 87` 可读；非目标逐字节一致 `79 / 79`；多列表列错位=`0` | 通过 |

## 四、Before vs After 改造效果对比实测表

| 指标维度（全游 3,754 份脚本扫描） | 原版 `script.pck` (Before) | 沙盒 `script_ml.pck` (After) | 净变更 / 说明 |
| :--- | :---: | :---: | :--- |
| 弱男主贬低台词（仆人/100韩元/小鬼/笨蛋/傻瓜/最弱体等） | 155 | 0 | 清零弱主贬低用语 |
| 已性转角色男性化异常称呼（男天子/男职员/前夫/珍贵男人等） | 5 | 0 | 全数校准为女性语义 |
| 高危第三方 CP / 相亲 / 告白抢角命中 | 8 | 0 | 重构为围绕 Master |
| 排他百合向婚恋句子命中 | 8 | 0 | 全数锚定 Master |
| 男主受气/受惊/哭泣类表情（cry/pain/unfair/shock/nonsense） | 2410 | 0 | 替换为 serious/smile/idle |
| 男主受击震屏特效（shake/dialog_shake） | 2976 | 0 | 彻底清零男主受气震屏 |
| 富文本未闭合标签 (`<b>` / `<color>`) | 3644 | 0 | 自动闭合全部残缺标签 |

### 演出与剧情改造细节统计

- 累计改写台词对白行数：`5323` 句（含标签闭合修复）
- 累计改造 `facial` 表情：`3356` 处
- 累计改造 `screen_effect`：`1826` 处；`before_effect`：`1400` 处；`after_effect`：`82` 处
- 累计调整镜头景别 `distance`：`37` 处
- 累计解绑冲突语音 `voiceid`：`771` 处（防止改写后出现“声画情绪打架”）
- 原生 `branch` 互动分支改造：`3` 份示范集（`idx=233` 勒达、`idx=39` 弗雷、`idx=1020` 塞顿），共新增 `9` 个原生 `phase` 分支阶段、`44` 条独占差分台词

## 五、Tier A 导演级精修样板清单（28 组 / 含孪生 30 份）

| 脚本序号 | 标题 | 分类 | 分支 | 台词改动 | 表情改动 | 语音解绑 |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: |
| `#18` | 便利店暗影据点与护短夏尔 | 主线核心重制 | 否 | 52 | 45 | 0 |
| `#39` | 黑羽宿敌弗雷与同人工作室风云 | Galgame分支示范 | 是 (`branch`) | 58 | 47 | 0 |
| `#95` | 新娘戒指的真正归宿 | 排他百合清除 | 否 | 15 | 16 | 15 |
| `#119` | 白色情人节定制爱心礼盒争夺战 | 穷酸弱主修复 | 否 | 35 | 24 | 0 |
| `#177` | 与莫娜同居日常启程 | 主线开篇重制 | 否 | 10 | 4 | 10 |
| `#222` | 内普蒂斯契约者的私人露台邀约 | NTR相亲爆破 | 否 | 46 | 41 | 0 |
| `#233` | 勒达的早安撒娇与厨房教学 | Galgame分支示范 | 是 (`branch`) | 42 | 42 | 0 |
| `#392` | 花嫁试炼与纯爱新娘总动员 | 婚礼纯爱精修 | 否 | 61 | 58 | 61 |
| `#435` | 直捣新娘之岛接回希尔德 | 婚礼纯爱精修 | 否 | 28 | 28 | 28 |
| `#476` | 凯因师徒的温和守望 | 排他百合清除 | 否 | 17 | 17 | 0 |
| `#523` | 三阶段：达菲的心愿起点 | 多阶段纯爱精修 | 否 | 18 | 16 | 18 |
| `#594` | 酸葡萄寓言与战略默契 | 傲娇反差精修 | 否 | 27 | 26 | 0 |
| `#792` | 摩根的心意巧克力与主君归属 | CP爆破精修 | 否 | 46 | 30 | 46 |
| `#868` | 转角重逢的纯爱契约 | 重逢纯爱精修 | 否 | 35 | 33 | 33 |
| `#994` | 梦境世界与洛奇的偏执告白 | 魔女洛奇核心 | 否 | 32 | 25 | 28 |
| `#1020` | 塞顿的秘蜜告白练习与撞见 | Galgame分支示范 | 是 (`branch`) | 33 | 29 | 0 |
| `#1148` | 魔王争夺战暗影教学 | 主线开篇重制 | 否 | 8 | 8 | 8 |
| `#1335` | 大厅迎归练习与思念羁绊 | 排他百合清除 | 否 | 14 | 14 | 0 |
| `#1491` | 后援花束与告白竞速赛 | CP爆破精修 | 否 | 51 | 40 | 0 |
| `#1563` | 暗中侦查与莫娜的小小醋意 | 主线日常重制 | 否 | 20 | 18 | 20 |
| `#2186` (孪生 #868) | 转角重逢的纯爱契约 | 重逢纯爱精修 | 否 | 35 | 33 | 33 |
| `#2408` | 雪山温泉迷局与弗林斯性转正名 | 性转校准核心 | 否 | 42 | 43 | 0 |
| `#2414` | 黑羽弗雷初现与丽莎督战 | 宿敌弗雷核心 | 否 | 20 | 20 | 20 |
| `#2492` | 伊芙与弗雷三方对峙 | 宿敌弗雷核心 | 否 | 23 | 23 | 22 |
| `#2776` | 黑幕魔女洛奇主线交锋 | 魔女洛奇核心 | 否 | 33 | 30 | 33 |
| `#2783` (孪生 #2776) | 黑幕魔女洛奇主线交锋 | 魔女洛奇核心 | 否 | 33 | 30 | 33 |
| `#3120` | 武斗会冠军与真牌 Master 名分之争 | CP爆破精修 | 否 | 23 | 16 | 23 |
| `#3201` | 两位女仆的汇报与从容掌控 | 主线日常重制 | 否 | 7 | 7 | 7 |
| `#3492` | 黑龙摄影师的 Master 专属企划 | CP爆破精修 | 否 | 65 | 57 | 0 |
| `#3518` | 海滨约会装扮与心跳攻势 | CP爆破精修 | 否 | 33 | 33 | 0 |

## 六、如何立即预览体验

1. 双击运行 [`04_preview/启动独立预览器.bat`](file:///d:/code/workspace/gemini/dc_bespoke_workshop/08_ML向剧情独立沙盒工程/04_preview/启动独立预览器.bat)，或执行：
   `python "d:\code\workspace\gemini\dc_bespoke_workshop\08_ML向剧情独立沙盒工程\04_preview\preview_server.py"`
2. 浏览器自动打开 `http://127.0.0.1:8765/`：
   - 建议先点击左侧 **#233（勒达早安互动分支）**、**#39（宿敌御姐弗雷分支）**、**#1020（塞顿告白撞见分支）**，在剧场模式中点击交互选项体验多结局收敛；
   - 点击右上角 **【原版演出】↔【ML 导演重制版】** 或按快捷键 `T`，即时对比镜头推拉、表情替换、震屏清除与语音解绑变化；
   - 切换至 **「逐句 & 演出 Diff」** 与 **「Locale 文本对照」** 页签浏览全量改造差异。
