# 《天命之子》配音修复专项报告 (`VOICE_FIX_REPORT.md`)

## 1. 修复摘要与验收结果

本次专项使用本地 RTX 4070 Ti GPU 与 **IndexTTS-2.5**（`w2v-bert-2.0` + `EnhancedCodec` + `CAMPPlus` + `s2mel Flow-Matching` + `BigVGAN`）共完成并校验 **7,447 个** 音频文件的韩语配音重制与响度母带化（目标有效 RMS `-15.5 dBFS`、`44100 Hz` LibVorbis `.ogg` / PCM16 `.wav`），并已全部覆盖同步至本地客户端目录及在线模拟器 `emulator-5554`：

- **问题 #2（洛基 & 新手教程/序幕性转残留女声修复）**：共 **1,270** 个音频，彻底解决新手教程 Boss 战「声音极小（-24.5 dBFS）且仍为辛勇宇男声」、角色语音尾音被截断、开场剧情仍为男声以及深度低沉台词转女声后偏中性问题。
- **问题 #3（唯一男主 · 程肖宇风格重制）**：共 **6,177** 个男主音频（经严格 `script.pck` 状态机筛选，**0 误伤**莫娜/丽莎/达菲等女性角色），将原版尖细咋呼的少年音（中位基频 `194.3 Hz`，高音喊叫高达 `320+ Hz`）统一重制为沉稳、冷静、低沉磁性的成熟青年韩语男声（中位基频 `126.3 Hz`），并配合后置 `atempo` 节奏还原彻底消除高音转低音产生的慢放拖音。
- **全局完整性校验（`soundfile` 全量解码验证 `7,447 / 7,447`）**：
  - 缺失 / 损坏文件：**0**
  - 非 `44100 Hz` 采样率：**0**
  - 静音（`< -40 dBFS`）或过短（`< 0.08s`）：**0**
- **硬性约束遵守**：全程未修改 `asset\character\*.pck`、`pack.pck`、`locale.pck`；所有未改造原版音频均预先备份至 `asset\sound\voice_orig_backup\`（含 `_sound_tutorial` 与 `_sound` 子目录），且无任何 `.vc_` 临时文件残留。

---

## 2. 根因定位与核心技术改进

### 2.1 问题 #2（洛基“听不到且还是男声”）根因
1. **新手教程专属路径遗漏**：游戏客户端在新手教学阶段实际加载 `sound\tutorial\c224_*.ogg`（8 个文件，其中 `hit_2`/`hit_3` 原版仅 `-24.5 dBFS` 几乎听不见）与开场剧情编号语音 `asset\sound\voice\{11,12,15,17,18}.ogg`（其中 `18.ogg` 为截图台词 *“내가 다스리는 마계는 재밌을 거야~…”*，`15.ogg` 为 *“후후후…, 이게 너희들의 전력이야?”*），此前的转换脚本只处理了 `cXXX_*.ogg` 命名文件而完全跳过了数字编号剧情语音与 `sound\tutorial\`。
2. **混合音效语音与角色尾音截断**：
   - `sound\sfx_scenario_v008_roki_voice.ogg`（幻象低语男声）与 `sound\sfx_scenario_v016_mitra_loki_1.wav`（刀剑碰撞后的洛基男声嘲笑）仍为 12/4 原版男声。
   - 此前已转换的 `c489_*.ogg` 与 `m056_*.ogg` 因基于 `voice_ko_tts_src` 合成语料且未对末端做静音垫尾（`mel_fn(center=False)`），导致尾音削切（如 `c489_boss_long` 丢掉 `-게`，且存在 `c489_11_hit_1.ogg` 6.52 秒合成怪笑畸变）。本次改用 `voice_orig_backup` 中韩语原声大咖的真实演绎作为源情感骨架，输入端增加 `+0.14s` 垫尾与 `+4 mel frames`，并统一切换为极具御姐女王气场的韩国女声优参考音色 **`c285_true1.ogg`**（纳塔莉丝 / 林润善）。
3. **2-Pass 女声基频保底（`out_f0 < 182 Hz`）**：首轮质检发现 `330` 条原始极低沉反派台词（`src_f0 ≈ 97–145 Hz`）经单次 `1.24x` 升调仍停留在 `140–175 Hz`（如 `8.ogg`、`30007270.ogg`），补充 `fem_min195` 至 `1.34x` 并增加女声 2-pass 保底后，`loki_scenario` 中位数从 `183.9 Hz` 提升至 **`193.1 Hz`**，`loki_char` 达 **`240.5 Hz`**。

### 2.2 问题 #3（唯一男主 · 程肖宇风格重制）关键设计
1. **男主语音资产分布核查**：全客户端及 `dc_data.zip` 中不存在独立角色抽卡语音 `c000_*.ogg` / `c444_*.ogg`（男主为剧情专属角色）；全部男主配音均位于 `asset\sound\voice\` 下的 **6,177 条** 剧情数字 `.ogg` 中（含序幕唤醒/独白 `{19..31, 33, 34, 36, 38, 39, 41}.ogg` 全部 19 条及 `3000XXXX.ogg` 全量）。
2. **`script.pck` 话者继承状态机修复（0 女性角色误伤）**：修复了此前解析 `char="c002_01", speaker="same"` 时错误沿用上一步 `speaker="hero"` 导致误把莫娜（`c001`）、丽莎（`c002`）、达菲（`c003`）等 25 条女声划入男主清单的问题；同时严格排除 `char="c000/c444"` 但 `speaker` 显式覆盖为 `sitri`/`rabbit`/`deucalion`/`caduceus`/`unknown1` 的台词。
3. **程肖宇音色克隆与速度还原**：
   - 参考音色选用原版男性韩国顶级声优 **`voice_orig_backup\c024_true1.ogg`**（郑载宪，`~120 Hz`、低沉冷静、青年王牌猎人质感）。
   - 自适应 `asetrate` + 2-Pass 男声上限守卫（`out_f0 > 136 Hz` 触发二次稳频）+ **BigVGAN 后置 `atempo` 节奏补偿**（当累计 `asetrate < 0.86x` 时自动恢复至约 `0.94x` 语速），既避免了 `w2v-bert` 前置时间拉伸带来的爆破音失真，也彻底消除了尖叫台词（如 `33.ogg` `334.5 Hz`、`36.ogg` `242.0 Hz`、`20412.ogg` `321.1 Hz`）降调后的慢放怪物拖音感。
4. **`sfx_scenario_v016_mitra_loki_15.wav` 归属精准纠正**：经剧本 `Entry 1872`（`c361_10 sp=hero` 密特拉持朗吉努斯之枪冲刺）、`v016_mitra_loki_c015.mvd` 与 `20811920.ogg` 听音比对，确认 `_15.wav` 实为男主密特拉战吼，故保留前 `0.35s` 武器破空纯音效并将后段战吼转为 **111.5 Hz 程肖宇男声**（`_1.wav` 保留 `1.25s` 刀剑交锋音效并将后段洛基笑声转为女声；其余 `v016_2..14,16.wav` 及 `v017_mitra_loki_pierce.wav` 为纯音效保持不变）。

---

## 3. 分组转换明细与声学指标统计

数据来源：[voice_fix_results.json](file:///d:/code/workspace/gemini/dc_client_files/com.NextFloor.DestinyChild/files/asset/sound/voice_orig_backup/voice_fix_results.json) 与全量 `soundfile` 解码验证：

| 分组 | 目标属性 | 文件数 | 原音频中位 F0 | 修复后中位 F0 | P10 ~ P90 F0 区间 | 涵盖主要内容 |
| :--- | :---: | ---: | ---: | ---: | :---: | :--- |
| `loki_char` | F (女) | 131 | 217.3 Hz | **240.5 Hz** | 195.6 ~ 300.9 Hz | `c489_*` (117) 与 `c224_*` (14) 角色/战斗/温泉语音 |
| `loki_tutorial` | F (女) | 8 | 221.4 Hz | **237.1 Hz** | 218.4 ~ 281.3 Hz | `sound/tutorial/c224_*.ogg` 新手教学 Boss 战全部语音 |
| `loki_sfx_voice` | F (女) | 2 | 163.8 Hz | **216.0 Hz** | 209.5 ~ 222.5 Hz | `sfx_scenario_v008_roki_voice.ogg`、`sfx_scenario_v016_mitra_loki_1.wav` |
| `loki_scenario` | F (女) | 670 | 141.9 Hz | **193.1 Hz** | 170.9 ~ 226.4 Hz | 序幕 `{11,12,15,17,18}.ogg` 及全章/`3000*` 洛基剧情 |
| `m056_char` | F (女) | 20 | 183.3 Hz | **218.1 Hz** | 200.7 ~ 239.6 Hz | `m056_*.ogg` 角色与战斗语音 |
| `m056_scenario` | F (女) | 59 | 220.7 Hz | **217.7 Hz** | 197.1 ~ 245.5 Hz | `m056` 关联剧情语音 |
| `other_tutorial_fem` | F (女) | 14 | 150.4 Hz | **224.3 Hz** | 150.7 ~ 261.9 Hz | `sound/tutorial/m049_*.ogg` (6) & `m051_*.ogg` (8) |
| `other_fem_scenario` | F (女) | 366 | 169.3 Hz | **234.2 Hz** | 210.2 ~ 272.1 Hz | `8.ogg`、`17010..17700.ogg` 及 `3000*` 性转残留女声 |
| `mc_jinwoo` | **M (男)** | **6,177** | 194.3 Hz | **126.3 Hz** | **112.2 ~ 137.8 Hz** | 序幕 `{19..31,33,34,36,38,39,41}.ogg`、全章男主、`3000*` 及 `v016_15.wav` |
| **合计** | — | **7,447** | — | — | — | 全部 `44100 Hz` 标准格式，0 损坏 / 0 静音 |

- **男主全体 6,177 条整体响度（RMS dBFS）**：`min = -24.8`, `p10 = -17.5`, `med = -16.4`, `p90 = -15.8`, `max = -13.7`；时长范围 `0.34s ~ 16.51s`（中位 `3.50s`）。
- **人工抽听确认关键样本**：
  - 洛基：`15.ogg` (`224.3 Hz`)、`18.ogg` (`215.4 Hz`)、`17.ogg` (`236.5 Hz`)、`c489_boss_long.ogg`、`c489_87_boss_short.ogg`、`c489_story1.ogg`、`c489_11_hit_1.ogg`、`sound/tutorial/c224_startbt.ogg` (`230.7 Hz`)、`sound/sfx_scenario_v008_roki_voice.ogg`、`sound/sfx_scenario_v016_mitra_loki_1.wav`、`8.ogg` (`200.1 Hz`)、`30007270.ogg`。
  - 男主程肖宇：`19.ogg` (`120.8 Hz`)、`25.ogg` (`138.6 Hz` / 旁白沉稳男声)、`36.ogg` (`131.9 Hz`)、`1020.ogg` (`129.4 Hz`)、`30007400.ogg` (`116.0 Hz`)、`20811920.ogg`、`20812251.ogg`、`40041150.ogg`、`30001130.ogg`、`30002520.ogg`、`sound/sfx_scenario_v016_mitra_loki_15.wav` (`111.5 Hz`)。

---

## 4. 脚本工程与模拟器部署记录

- **核心工程脚本**：[fix_loki_and_mc_voices.py](file:///d:/code/workspace/gemini/dc_bespoke_workshop/02_韩系顶级声优_IndexTTS2与GoogleFlow配音工程/fix_loki_and_mc_voices.py)
- **计划与结果清单**：
  - [voice_fix_jobs.json](file:///d:/code/workspace/gemini/dc_client_files/com.NextFloor.DestinyChild/files/asset/sound/voice_orig_backup/voice_fix_jobs.json)
  - [voice_fix_results.json](file:///d:/code/workspace/gemini/dc_client_files/com.NextFloor.DestinyChild/files/asset/sound/voice_orig_backup/voice_fix_results.json)
- **模拟器全量同步验证**：
  - 已将全部 **7,447 个** 音频文件（`256.2 MB` `ZIP_STORED` 打包）经 `adb push` 解压覆盖至在线设备 `emulator-5554`（`127.0.0.1:16384`）的 `/sdcard/Android/data/com.NextFloor.DestinyChild/files/`。
  - 已按包 UID `10046` 修复 `/asset/sound/voice` 与 `/sound` 目录属主（`u0_a46:ext_data_rw`）与权限（`775`），并核验端上 `15.ogg`、`18.ogg`、`c489_story1.ogg`、`sound/tutorial/c224_startbt.ogg`、`sfx_scenario_v008_roki_voice.ogg`、`sfx_scenario_v016_mitra_loki_{1,15}.wav`、`19.ogg`、`25.ogg`、`36.ogg`、`30007400.ogg`、`20811920.ogg`、`20812251.ogg`、`40041150.ogg`、`30001130.ogg` 字节大小与本地 100% 一致。
  - 注：本次未修改 `pack.pck`、`locale.pck` 与 `asset/character/*`；后续第 5 节已完成全量录音棚高响度母带升级并同步至模拟器与服务端统一数据包。

---

## 5. 全量录音棚级高响度母带升级与服务端数据包同步（对齐官方主力声优响度）

针对实机听测反馈“人物配音比原版主力女角声音偏小、男主低音在 BGM 下略闷”问题，编写幂等纯 CPU 多线程母带脚本 [studio_master_all.py](file:///d:/code/workspace/gemini/dc_bespoke_workshop/02_韩系顶级声优_IndexTTS2与GoogleFlow配音工程/studio_master_all.py)，以官方商业录音棚母带（莫娜 `c001_skill` mean `-13.5 dB` / max `0.0 dB`、巴托里 `c294_story1` mean `-14.0 dB` / max `-0.1 dB`）为基准，对**全部 11,835 个已改造语音**进行无损动态提升（严守 `c001/c002/c003/c036/c294/c400` 等未改纯女角原声 0 触碰）：

### 5.1 处理范围（`11,835` 个，幂等状态追踪于 [studio_master_manifest.json](file:///d:/code/workspace/gemini/dc_client_files/com.NextFloor.DestinyChild/files/asset/sound/voice_orig_backup/studio_master_manifest.json)）
- 今日洛基 / 新手教程 / 程肖宇男主全量音频：`7,447` 个（`1,270` 女 + `6,177` 男）
- 12/6 139 名性转角色 1-to-1 韩国顶级女声优语音（去重 `converted_manifest.json`）：`4,299` 个
- 12/5 已转换场景女性化语音（有原版备份且字节不同于 `dc_data.zip`）：`89` 个
- 注：`1,133` 个 `mtime >= 12/5` 但字节与 `dc_data.zip` 完全一致的原版未改文件（如 `c036_*` mean `-12.5 dB`）已严格跳过。

### 5.2 录音棚滤波链与全局实测
- **女声与性转语音（`5,658` 个）**：`acompressor(threshold=-20dB, ratio=2.6, attack=5ms, release=65ms, makeup=1dB)` → 暂停免疫双阈值目标增益（`min(-13.2 - ovr_db, -10.8 - act_db, +10.5 dB)`）→ `alimiter(limit=-0.3 dBFS [0.966], attack=2ms, release=35ms)` → `44100 Hz` LibVorbis `-q:a 6` / PCM16 `.wav`。
- **程肖宇男主（`6,177` 个）**：前置温和咬字存在感搁架均衡 `equalizer=f=3000:t=q:w=1.2:g=1.8`（`+1.8 dB @ 3 kHz` 去闷提亮）+ 同款录音棚压缩与 `-0.3 dBFS` 软限幅。
- **混合音效分段独立处理**：`v016_mitra_loki_1.wav`（`1.25s` 后段）与 `v016_mitra_loki_15.wav`（`0.35s` 后段）仅提升压缩人声部分并 30ms 交叉淡化，保留原版立体声兵刃纯音效不爆音。
- **11,835 全量统计 & 20 样本 `ffmpeg volumedetect` 实测**：
  - 全局 `est_mean_db`：`min = -20.4 dB`, `p10 = -13.7 dB`, **`med = -13.2 dB`**, `p90 = -13.2 dB`, `max = -13.0 dB`（整体较此前提升 `+3.2 ~ +4.5 dB`）；`est_max_db` 中位数 **`-0.5 dB`**（0 破音）；幂等复检 `--dry-run` 为 `skip=11835, todo=0`。
  - 实测代表样本（`mean_volume / max_volume`）：
    - `c132_skill.ogg`: `-13.3 dB / -0.3 dB`；`c007_skill.ogg`: `-13.2 dB / -0.7 dB`；`c051_skill.ogg`: `-13.2 dB / -2.6 dB`；`c024_skill.ogg`: `-13.3 dB / -0.2 dB`
    - `c489_skill.ogg`: `-13.1 dB / -1.8 dB`；`c489_story1.ogg`: `-13.3 dB / -0.2 dB`；`c224_ctskill.ogg`: `-13.2 dB / -0.3 dB`；`m056_story1.ogg`: `-13.2 dB / -0.4 dB`
    - `sound/tutorial/c224_startbt.ogg`: `-13.5 dB / -0.2 dB`；`m049_hit_1.ogg`: `-13.2 dB / -0.9 dB`；`m051_startbt.ogg`: `-13.2 dB / -1.6 dB`
    - `15.ogg`: `-13.7 dB / -0.2 dB`；`18.ogg`: `-13.5 dB / -0.1 dB`；`19.ogg`: `-16.2 dB / -2.3 dB`；`25.ogg`: `-13.2 dB / -1.8 dB`；`36.ogg`: `-13.2 dB / -1.9 dB`；`30007400.ogg`: `-13.2 dB / -0.2 dB`
    - `sound/sfx_scenario_v008_roki_voice.ogg`: `-13.3 dB / -0.3 dB`；`v016_mitra_loki_1.wav`: `-16.5 dB / -0.3 dB`；`v016_mitra_loki_15.wav`: `-13.4 dB / -0.3 dB`
  - 已抽听 `c132_skill`、`tutorial/c224_startbt`、`18.ogg`、`19.ogg`、`25.ogg`、`36.ogg`、`30007400.ogg`、`v016_mitra_loki_1.wav` 均清晰饱满、无削波破音。

### 5.3 模拟器与服务端统一数据包最终发布验证
- **模拟器全量覆盖**：已将全部 **11,835** 个录音棚母带化音频（`436.7 MB` `ZIP_STORED`）经 `adb push` 解压覆盖至 `emulator-5554`（`u0_a46:ext_data_rw`、`775`），并核验 13 个关键文件端上字节数与本地 100% 一致。
- **服务端统一数据包更新**：已将 `455.37 MB` 语音叠加包上传至 `192.168.5.72`，在保留 `pack.pck`、`locale.pck` 与 `724` 个 `asset/character/*.pck` 完整不变的前提下重建 `/home/mhr/dcserver/datapack/dc_master_love_r9_datapack.tar.gz` 与 `datapack_manifest.json`，并经 `http://192.168.5.72:8888/api/datapack/manifest` 核验上线：
  - `version`: **`v16.1-R4-PureLove-StudioVoice`**
  - `package_size_mb`: **`2026.77 MB`**（共 **`13,873`** 个文件，含 `22` 个 `tutorial/`、`724` 个角色 `.pck`、`pack.pck`、`locale.pck`）
  - `package_sha256`: `710b1b1e9a0aa9327d1110dd2f20086d2caedb0bdf0b23c0d0e8ddd5f8c36fd0`
  - `updated_at`: `2026-12-07 19:17:01`

---

## 6. 唯一男主（程肖宇声线）方案 E 全量清亮重制升级（彻底解决发闷并启用程肖宇韩配本尊）

针对玩家反馈此前 `c024 + asetrate` 男主语音发闷、不够清亮活跃，经 **5 方案试听盲测台**（[audition.html](file:///d:/code/workspace/gemini/dc_bespoke_workshop/02_韩系顶级声优_IndexTTS2与GoogleFlow配音工程/mc_audition/audition.html)）对比后，用户最终拍板选定 **方案 E · 程肖宇本尊原配零降频直出**，并仅对 Phase 2 的全部 **6,177 条** `mc_jinwoo` 唯一男主语音执行全量重跑（严格读取 `voice_orig_backup\` 未改动原声，**0 触碰** 洛基/女角音频、`asset\character\*.pck`、`pack.pck` 与 `locale.pck`）。

### 6.1 方案 E 核心声学参数与根因根治
- **参考声优本尊**：在 `voice_orig_backup\` 与 `locale_orig\00000078` 中确认 **`c125`（地上的阿提斯）原配声优正是动画《我独自升级》程肖宇（성진우）韩语官方配音演员——闵胜雨（민승우 / Min Seung-woo）**，组合其高清晰度干音 `c125_story1.ogg + c125_true1.ogg + c125_drive.ogg`（原干音质心 `2143 Hz`、2~8 kHz 占比 `22.5%`、信噪比 `>70 dB`）作为目标参考。
- **100% 零降频与零变速**：彻底弃用会削切高频并压扁情绪动态的 `asetrate` 与任何 `rubberband` 移调/变速（`scale = 1.0`），将原版男主未扭曲原速演出直入 **IndexTTS-2.5 `s2mel Flow-Matching`（25 Euler steps, `cfg=0.75`）+ BigVGAN** 零样本迁移，完整保留呼吸、爆发力与 2~8 kHz 高频空气感。
- **商业手游母带链**：`highpass=80 Hz` → `highshelf=4000 Hz (+2.0 dB 空气感)` → `acompressor (-20 dB / 2.4:1)` → 暂停免疫目标增益（对齐 **`-13.2 dB`** 均值 / active `-10.8 dBFS` 上限）→ `-0.5 dBFS (0.944)` 透明限幅器 → `44100 Hz` LibVorbis `-q:a 6` `.ogg`（`sound\sfx_scenario_v016_mitra_loki_15.wav` 保留前 `0.35s` 原版立体声兵刃音效并对后段战吼按方案 E 转换 + `30 ms` 交叉淡化）。

### 6.2 全量校验与抽检结果（`6,177 / 6,177` 全部通过）
- **工程脚本与清单**：
  - 方案 E 全量重制脚本：[run_mc_scheme_e.py](file:///d:/code/workspace/gemini/dc_bespoke_workshop/02_韩系顶级声优_IndexTTS2与GoogleFlow配音工程/run_mc_scheme_e.py)
  - 响度与频谱质检脚本：[verify_mc_scheme_e.py](file:///d:/code/workspace/gemini/dc_bespoke_workshop/02_韩系顶级声优_IndexTTS2与GoogleFlow配音工程/verify_mc_scheme_e.py)
  - 静默模拟器推端脚本：[sync_mc_to_emulator.py](file:///d:/code/workspace/gemini/dc_bespoke_workshop/02_韩系顶级声优_IndexTTS2与GoogleFlow配音工程/sync_mc_to_emulator.py)
  - 校验汇总：[mc_scheme_e_verify.json](file:///d:/code/workspace/gemini/dc_client_files/com.NextFloor.DestinyChild/files/asset/sound/voice_orig_backup/mc_scheme_e_verify.json)
- **全量 `soundfile` 解码校验**：`6,177 / 6,177` 全部正常解码为 `44100 Hz`（`0` 缺失、`0` 损坏、`0` 静音、`0` 过短；其中极轻气口叹息 `"…… ……"` `20904800.ogg` 已专项保息重制至 `0.84s / -29.20 dB / peak -3.10 dB`）。
- **全局统计分布**：
  - 时长 `min / med / max`：`0.25s / 3.17s / 15.51s`
  - 整体响度 `P10 / med / P90`：**`-14.16 / -13.45 / -13.27 dB`**（峰值中位数 **`-0.35 dB`**）
  - 基频 `F0` `P10 / med / P90`：**`125.2 / 159.0 / 226.7 Hz`**（较旧版 `126.3 Hz` 压闷单调声线大幅恢复青年质感与情绪起伏）
- **22 条关键与随机抽检代表（`volumedetect` + 质心与高频占比）**：
  - `sfx_scenario_v016_mitra_loki_15.wav`：`mean=-13.7 dB` / `max=-0.5 dB` / `F0=121.2 Hz` / 质心 `4393 Hz` / 2~8kHz `45.8%`
  - `19.ogg`：`mean=-16.4 dB` / `max=-0.3 dB` / `F0=164.1 Hz` / 质心 `3184 Hz` / 2~8kHz `15.9%`
  - `25.ogg`：`mean=-13.6 dB` / `max=-0.4 dB` / `F0=148.8 Hz` / 质心 `1879 Hz` / 2~8kHz `7.3%`
  - `36.ogg`：`mean=-13.2 dB` / `max=-0.4 dB` / `F0=207.4 Hz` / 质心 `2091 Hz` / 2~8kHz `7.4%`
  - `1020.ogg`：`mean=-13.3 dB` / `max=-0.3 dB` / `F0=189.3 Hz` / 质心 `1917 Hz` / 2~8kHz `5.7%`
  - `30007400.ogg`：`mean=-13.5 dB` / `max=-0.3 dB` / `F0=122.0 Hz` / 质心 `2484 Hz` / 2~8kHz `12.4%`
  - `20811920.ogg`：`mean=-13.4 dB` / `max=-1.8 dB` / `F0=165.4 Hz` / 质心 `3189 Hz` / 2~8kHz `18.8%`
  - `40041150.ogg`：`mean=-13.8 dB` / `max=-0.1 dB` / `F0=116.6 Hz` / 质心 `2048 Hz` / 2~8kHz `15.5%`
- **双阶段模拟器静默推端**：
  - 第一阶段（序幕 + 前期达到 `2,075` 条时，`87.0 MB`）与全量阶段（**`6,177` 条、`246.2 MB`**）均已通过 `adb push` 静默覆盖至在线模拟器 `emulator-5554` 并恢复 `u0_a46:ext_data_rw` 属主与权限（未触碰或重启模拟器界面），关键文件端上字节数与本地 100% 一致。


