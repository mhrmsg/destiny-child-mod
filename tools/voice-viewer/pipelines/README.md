# 一人一专属女声 · 139 名角色 1:1 韩国顶级女声优流匹配克隆工程

彻底解决「声码器变调电音」与「多角色撞同一把嗓子」两大痛点，采用**两级混合架构**实现 **139 名角色 = 139 把独立真人女声优嗓音**：

1. **第一级：角色人设女性化韩语台词与情绪演绎 ([voice_grok_korean_female_rebuilder.py](file:///d:/code/workspace/gemini/dc_bespoke_workshop/02_韩系顶级声优_IndexTTS2与GoogleFlow配音工程/voice_grok_korean_female_rebuilder.py))**：
   - 将全部 `139` 名性转角色的 `4,450` 条中文台词重写为符合女性身份的纯正韩语（去除男性粗鲁自称与句尾，嵌入 `[laugh]`、`[chuckle]`、`[sigh]`、`[gasp]` 真实气口与情绪），生成干净的韩语基础女声演绎源（存入 `voice_ko_tts_src/`）。
2. **第二级：本机 RTX 4070 Ti `Index-TTS 2.5 (s2mel)` 1:1 零样本流匹配音色克隆 ([voice_1to1_korean_va_cloner.py](file:///d:/code/workspace/gemini/dc_bespoke_workshop/02_韩系顶级声优_IndexTTS2与GoogleFlow配音工程/voice_1to1_korean_va_cloner.py) + [va_1to1_mapping.json](file:///d:/code/workspace/gemini/dc_bespoke_workshop/02_韩系顶级声优_IndexTTS2与GoogleFlow配音工程/va_1to1_mapping.json))**：
   - 从《天命之子》客户端未改动的 **144 位原版韩国顶级女声优（586 组原生女天子干声）** 中，按角色气质 **无放回 1:1 绑定 139 个互不重复的女声优参考音频**（例如：玛蒙 `c180` -> 官方女玛蒙声优刘仁善、朱庇特 `c214` -> 官方女朱庇特声优郑素英、芙蕾 `c051` -> 巴托里声优郑惠媛、潘泰文 `c044` -> 希尔德声优金彩河、弥达斯 `c132` -> 丽莎声优朴信熙、普伊尼斯 `c007` -> 达比声优李智贤、车泰妍 `c481` -> 怀亚特声优金艺林等）。
   - 直接调用 `Index-TTS 2.5` 底层的 `w2v-bert-2.0 + semantic_codec + CAMPPlus + Flow-Matching s2mel (bf16) + BigVGAN` 零样本音色转换引擎，双 CUDA 进程并行克隆并母带校准至 `-15.8 dBFS` 原生响度。
