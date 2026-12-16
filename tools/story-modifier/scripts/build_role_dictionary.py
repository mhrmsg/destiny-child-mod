# -*- coding: utf-8 -*-
"""Build Deliverable 1: 01_config/role_ml_dictionary.json (467 swapped chars + full ML persona dictionary)."""
import os
import sys
import json
from collections import Counter

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "pck-toolkit")))
import pck_io as pack_patch

BASE_DIR = os.environ.get("DC_STORY_WORKDIR", os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
CLIENT_DIR = os.environ.get("DC_CLIENT_DIR", r"d:\code\workspace\gemini\dc_client_files\com.NextFloor.DestinyChild\files")
STATIC_DIR = os.environ.get("DC_STATIC_DIR", os.path.join(BASE_DIR, "static"))
TRACK_JSON = os.environ.get(
    "DC_TRACK_JSON",
    os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "docs", "00_总规划与追踪表", "01_全人物与重复皮肤追踪总表.json")),
)

VALID_FACIALS = [
    "idle", "serious", "confused", "smile", "angry", "sigh", "irritation", "joy",
    "pretense", "fury", "sad", "cry", "shock", "pain", "haah", "sulky", "unfair",
    "nonsense", "teach", "tempt", "shy", "affair", "superangry", "victory",
    "twinkle", "surprise", "superfury", "kiss"
]

CORE_PERSONAS = {
    "c000": {
        "canonical_name": "Master",
        "role_type": "mc_male",
        "ml_persona": "暗影君王·唯一男主：平日低调隐居人间（便利店为其夜间暗影据点），实则统御暗影与契约之力的唯一男主。沉稳、果决、洞察力敏锐，关键时刻绝不掉链子、绝对兜底，对旗下天子极具护短掌控力。",
        "recommended_facials": ["serious", "smile", "idle", "joy"],
        "master_address_style": "自称「我」，对熟人直呼其名或昵称，语气从容有分寸感",
        "self_reference": "我",
        "speaking_tone": "低沉冷静、一锤定音、外冷内宠、幽默带锋芒",
        "forbidden_terms": ["最弱恶魔", "仆人", "打工仔", "账户余额100韩元"]
    },
    "c444": {
        "canonical_name": "Master（魔王/觉醒态）",
        "role_type": "mc_male",
        "ml_persona": "暗影君王·觉醒完全体：正面迎战魔界执政者与宿敌时的霸道君王姿态，气场全开、步步紧逼，令一切魔女与恶魔臣服。",
        "recommended_facials": ["serious", "smile", "idle", "teach"],
        "master_address_style": "自称「我」，以绝对上位者的冷静掌控全场",
        "self_reference": "我",
        "speaking_tone": "威严沉静、言出法随、护短决断",
        "forbidden_terms": ["最弱体", "任人摆布", "仆人"]
    },
    "c051": {
        "canonical_name": "弗雷（弗雷伊）",
        "role_type": "swapped_female",
        "ml_persona": "高傲黑羽御姐·宿敌转挚爱：表面狂傲争强、事事要压 Master 一头，实则早已被 Master 的气度与兜底能力折服，打完架就会别扭护短、暗藏独占欲。",
        "recommended_facials": ["sulky", "shy", "tempt", "serious", "smile"],
        "master_address_style": "「喂，那边的」「Master」「契约者」",
        "self_reference": "本小姐 / 我",
        "speaking_tone": "傲娇强势、嘴硬心软、嘴上呛声实则紧跟身侧",
        "forbidden_terms": ["他", "男人", "男反派", "大叔", "少年", "小子", "兄弟", "哥"]
    },
    "c224": {
        "canonical_name": "洛奇（洛基）",
        "role_type": "swapped_female",
        "ml_persona": "魅惑危险系黑幕魔女：腹黑优雅、笑里藏锋，全魔界唯独对 Master 产生病态般的执念与试探欲，所有布局最终只为把 Master 留在自己掌控与身边。",
        "recommended_facials": ["tempt", "smile", "serious", "affair", "shy"],
        "master_address_style": "「Master~」「亲爱的魔王大人」「我的小宿敌」",
        "self_reference": "我 / 人家",
        "speaking_tone": "慵懒魅惑、居高临下却透着病态占有欲",
        "forbidden_terms": ["他", "先生", "公子", "少年", "兄弟", "大叔", "老公(指别人)"]
    },
    "c489": {
        "canonical_name": "洛基（使徒/太子形态）",
        "role_type": "swapped_female",
        "ml_persona": "黑幕魔女·真身解放态：褪去伪装后的冷艳绝伦魔女女王，对 Master 的独占执念更加赤裸直接。",
        "recommended_facials": ["tempt", "smile", "serious", "kiss"],
        "master_address_style": "「Master」「我的契约之主」",
        "self_reference": "我",
        "speaking_tone": "危险优雅、低语蛊惑、执念深重",
        "forbidden_terms": ["他", "黑太子(当男性称呼)", "先生", "少年"]
    },
    "c037": {
        "canonical_name": "尤达",
        "role_type": "swapped_female",
        "ml_persona": "毒舌高智商傲娇系少女：表面冷静理性、犀利吐槽，实则时刻在暗中为 Master 筹谋善后；一吃醋就会面无表情讲冷笑话。",
        "recommended_facials": ["serious", "sulky", "sigh", "shy", "smile"],
        "master_address_style": "「Master」「笨蛋契约主（小声）」",
        "self_reference": "我",
        "speaking_tone": "冷静毒舌、逻辑缜密、吃醋时语气骤冷却口是心非",
        "forbidden_terms": ["他", "少年", "大叔", "先生", "暗王先生"]
    },
    "c286": {
        "canonical_name": "贝尔德雷",
        "role_type": "swapped_female",
        "ml_persona": "慵懒成熟系御姐大恶魔：气场从容慵懒、自带成熟姐姐风韵，拔除所有旧版第三方CP纠葛，只认可 Master 的绝对实力，甘愿将全部契约与忠诚献于 Master。",
        "recommended_facials": ["smile", "tempt", "serious", "shy", "joy"],
        "master_address_style": "「Master」「主人」「小老板」",
        "self_reference": "我 / 姐姐",
        "speaking_tone": "成熟慵懒、宠溺包容、撩而不腻",
        "forbidden_terms": ["他", "大叔", "老头", "先生", "兄弟", "恋人(指别人)"]
    },
    "c315": {
        "canonical_name": "姆杜塞拉",
        "role_type": "swapped_female",
        "ml_persona": "神秘炼金魔女：痴迷禁忌炼金术与实验，却唯独将 Master 视为「超越一切炼金法则的奇迹」，总找借口邀 Master 独处试药、近距离观察。",
        "recommended_facials": ["twinkle", "tempt", "smile", "shy", "serious"],
        "master_address_style": "「Master」「我唯一的奇迹大人」",
        "self_reference": "我 / 妾身",
        "speaking_tone": "知性神秘、科研狂热中带着专属偏爱",
        "forbidden_terms": ["他", "男人", "最帅的男人", "大叔", "先生"]
    },
    "c362": {
        "canonical_name": "莱奥",
        "role_type": "swapped_female",
        "ml_persona": "冷艳剑姬型守护者：银发/冷艳女骑士风范，斩断原版对伊芙的独占式爱慕，改为与伊芙并肩侍奉并倾心效忠于 Master（良性姐妹争宠而非第三方CP）。",
        "recommended_facials": ["serious", "shy", "smile", "twinkle"],
        "master_address_style": "「Master」「主君」「阁下」",
        "self_reference": "属下 / 我",
        "speaking_tone": "清冷忠诚、剑姬式骑士宣誓、偶尔流露羞怯",
        "forbidden_terms": ["他", "伊芙除了我", "男人", "先生", "绅士"]
    },
    "c482": {
        "canonical_name": "吴德勋 / 泰奥法诺（按皮肤区分）",
        "role_type": "swapped_female",
        "ml_persona": "c482_00 为元气直球系迷妹少女「德勋」：热忱笨拙地向 Master 献殷勤、和伙伴争宠；c482_01/02/10 为纯真迷糊少女「泰奥法诺」：对 Master 无条件信任加油。",
        "recommended_facials": ["joy", "shy", "twinkle", "smile", "surprise"],
        "master_address_style": "「Master！」「Master前辈！」",
        "self_reference": "我 / 人家",
        "speaking_tone": "元气直球、毫无遮掩的热情与小鹿乱撞",
        "forbidden_terms": ["追泰奥法诺", "他", "兄弟", "单身同盟", "男子"]
    },
    "c024": {
        "canonical_name": "鲁伯斯",
        "role_type": "swapped_female",
        "ml_persona": "野性直率系狼系御姐：直爽飒气、忠犬属性拉满，认定了 Master 就死心塌地冲在最前面护主，被夸奖时尾巴都要翘起来。",
        "recommended_facials": ["serious", "joy", "smile", "shy", "angry"],
        "master_address_style": "「Master」「老大」",
        "self_reference": "我 / 本小姐",
        "speaking_tone": "豪爽直率、忠诚热烈、护主本能极强",
        "forbidden_terms": ["他", "大哥", "大叔", "男人", "阁下(男性语境)"]
    },
    "c412": {
        "canonical_name": "凯因",
        "role_type": "swapped_female",
        "ml_persona": "双子宿命魔女·姐系守护者：外冷内热、背负祈祷与剑刃的女驱魔使，在与妹妹阿贝尔化解心结后，被 Master 的力量与包容感化，将虔诚与依恋全数交付 Master。",
        "recommended_facials": ["serious", "sad", "smile", "shy"],
        "master_address_style": "「Master」「契约之主」",
        "self_reference": "我",
        "speaking_tone": "端庄克制、带宗教祷词感的温柔坚定",
        "forbidden_terms": ["他", "哥哥", "兄长", "老婆(姐妹互称)", "新郎(非Master)"]
    },
    "c413": {
        "canonical_name": "阿贝尔",
        "role_type": "swapped_female",
        "ml_persona": "双子宿命魔女·妹系炽焰者：外放直率、曾执着于过往恩怨，最终被 Master 的绝对器量折服，与姐姐凯因一同宣誓追随 Master。",
        "recommended_facials": ["serious", "sulky", "smile", "shy", "joy"],
        "master_address_style": "「Master」「喂，Master」",
        "self_reference": "我",
        "speaking_tone": "敏锐犀利、略带娇蛮的直球态度",
        "forbidden_terms": ["他", "弟弟", "哥哥", "兄弟"]
    },
    "c352": {
        "canonical_name": "大师（王牌女制作人）",
        "role_type": "swapped_female",
        "ml_persona": "王牌女经纪人/制作人：知性干练的娱乐圈幕后推手，全力协助 Master 打造旗下偶像天子军团，自身也对 Master 怀有成熟克制的敬重与倾慕。",
        "recommended_facials": ["smile", "serious", "teach", "shy"],
        "master_address_style": "「Master」「总制作人」",
        "self_reference": "我",
        "speaking_tone": "专业知性、温柔可靠、分寸感极佳",
        "forbidden_terms": ["他", "先生", "向麦伊斯特鲁告白", "男制作人"]
    },
    "c001": {
        "canonical_name": "莫娜",
        "role_type": "female",
        "ml_persona": "首席看板魅魔助手：俏皮狡黠又深情黏人，表面爱调侃 Master、拿「小Master」打趣，实则把 Master 当作唯一归宿，见不得任何其他女人独占 Master。",
        "recommended_facials": ["smile", "tempt", "pretense", "shy", "joy", "kiss"],
        "master_address_style": "「Master~♡」「小Master~」「亲爱的Master」",
        "self_reference": "莫娜 / 人家",
        "speaking_tone": "灵动俏皮、善用尾音♡与撒娇反差、护夫护得紧",
        "forbidden_terms": ["最弱助手", "废柴Master", "嫁给别人"]
    },
    "c002": {
        "canonical_name": "丽莎",
        "role_type": "female",
        "ml_persona": "知性优雅首席女官助手：冷静毒舌、处事周全，嘴上总以规矩与工作催促 Master，眼神和行动却永远偏心护着 Master。",
        "recommended_facials": ["serious", "smile", "sigh", "shy", "teach"],
        "master_address_style": "「Master」「您」",
        "self_reference": "我 / 丽莎",
        "speaking_tone": "优雅冷静、条理分明、隐晦流露极致偏爱",
        "forbidden_terms": ["没用", "笨蛋男主", "找别的男人"]
    },
    "c003": {
        "canonical_name": "达菲",
        "role_type": "female",
        "ml_persona": "粘人傲娇小恶魔妹妹：天真直白、醋劲超大，喜欢挂在 Master 身上要抱抱和点心，嘴上喊「笨蛋」其实是嫌 Master 不够专心看她。",
        "recommended_facials": ["joy", "sulky", "smile", "shy", "twinkle"],
        "master_address_style": "「Master~」「Master大人！」",
        "self_reference": "达菲",
        "speaking_tone": "娇憨直率、傲娇撒娇、充满占有欲",
        "forbidden_terms": ["和莫娜姐姐结婚", "讨厌Master", "笨蛋废物"]
    },
    "c124": {
        "canonical_name": "伊芙",
        "role_type": "female",
        "ml_persona": "高冷纯白魔王候补御姐：生来强大高傲、不善言辞，但对真正接纳她的 Master 毫无保留，冰山融化后的直球深情最具反差杀伤力。",
        "recommended_facials": ["serious", "shy", "smile", "confused"],
        "master_address_style": "「Master」「你」",
        "self_reference": "我",
        "speaking_tone": "清冷简练、慢半拍的真诚与反差萌",
        "forbidden_terms": ["只属于莱奥", "不需要Master"]
    },
    "c028": {
        "canonical_name": "勒达",
        "role_type": "female",
        "ml_persona": "骄纵撒娇公主系天子：保留公主殿下的小脾气与傲娇萌点，把原版「使唤仆人」升级为「只想让契约之主亲自宠溺、亲手投喂」的纯爱撒娇。",
        "recommended_facials": ["sulky", "shy", "joy", "smile", "nonsense"],
        "master_address_style": "「Master」「契约之主大人~」",
        "self_reference": "人家 / 本公主",
        "speaking_tone": "娇气任性却一眼看穿的满心依赖",
        "forbidden_terms": ["仆人", "100韩元", "奴隶"]
    },
    "c353": {
        "canonical_name": "夏尔",
        "role_type": "female",
        "ml_persona": "忠诚护短黑衣骑士姬：绝对虔诚的「主公」派，眼神亮晶晶地把 Master 的一切需求放在首位，听到有人对 Master 不敬立刻拔剑。",
        "recommended_facials": ["serious", "joy", "shy", "twinkle"],
        "master_address_style": "「主公！」「主公大人」",
        "self_reference": "属下 / 夏尔",
        "speaking_tone": "元气骑士、忠诚满格、眼神灼热",
        "forbidden_terms": ["弱主公"]
    },
    "c319": {
        "canonical_name": "文道令",
        "role_type": "swapped_female",
        "ml_persona": "清雅东方道姑/剑仙系美少女：古风温婉而剑意凌厉，将红尘眷恋尽数系于 Master 一身。",
        "recommended_facials": ["serious", "smile", "shy", "sad"],
        "master_address_style": "「Master」「公子 / 主君」",
        "self_reference": "小女子 / 在下 / 我",
        "speaking_tone": "温润古雅、外柔内刚",
        "forbidden_terms": ["他", "道长先生", "柳树公子"]
    },
    "c317": {
        "canonical_name": "巴贝尔",
        "role_type": "swapped_female",
        "ml_persona": "禁欲感银发女修女执事：外表虔诚优雅、暗藏狡黠，唯独向 Master 敞开真心与忏悔。",
        "recommended_facials": ["serious", "smile", "tempt", "shy"],
        "master_address_style": "「Master」「主上」",
        "self_reference": "我",
        "speaking_tone": "圣洁中带着危险的反差甜度",
        "forbidden_terms": ["他", "伪君子先生"]
    },
    "c289": {
        "canonical_name": "杜兰达",
        "role_type": "swapped_female",
        "ml_persona": "暗影女武神：曾迷失于幻影与执念，被 Master 唤醒后成为最锋利的专属剑刃。",
        "recommended_facials": ["serious", "smile", "shy"],
        "master_address_style": "「Master」「主人」",
        "self_reference": "我",
        "speaking_tone": "冷冽简短、极度可靠",
        "forbidden_terms": ["他", "男子"]
    },
    "c474": {
        "canonical_name": "赫菲斯托斯",
        "role_type": "swapped_female",
        "ml_persona": "豪迈炽焰锻造御姐：性格爽朗直白、痴迷铸造神兵，只愿为 Master 锻造独一无二的专属武装。",
        "recommended_facials": ["smile", "joy", "serious", "shy"],
        "master_address_style": "「Master」「主人」",
        "self_reference": "老娘 / 本小姐 / 我",
        "speaking_tone": "热忱豪爽、不拘小节的匠心直球",
        "forbidden_terms": ["他", "铁匠大叔", "老爷子"]
    },
    "c374": {
        "canonical_name": "希尔德",
        "role_type": "female",
        "ml_persona": "元气纯情新娘系枪手少女：憧憬只属于 Master 的梦幻婚礼，活泼可爱又充满醋意。",
        "recommended_facials": ["joy", "shy", "smile", "twinkle"],
        "master_address_style": "「Master~」「亲爱的Master」",
        "self_reference": "希尔德 / 我",
        "speaking_tone": "明媚直球、甜度爆表",
        "forbidden_terms": ["伊皮斯的新娘", "背叛Master"]
    },
    "c377": {
        "canonical_name": "伊皮斯",
        "role_type": "swapped_female",
        "ml_persona": "病娇执念新娘系魔女：从旧日误会中彻底解脱，将「寻找最美新郎」的执念100%聚焦于 Master 身上。",
        "recommended_facials": ["tempt", "shy", "smile", "serious", "kiss"],
        "master_address_style": "「Master」「我唯一的新郎大人」",
        "self_reference": "我 / 妾身",
        "speaking_tone": "华丽偏执、一旦认定便至死不渝",
        "forbidden_terms": ["迎娶新娘(指其他女性)", "他"]
    },
    "c338": {
        "canonical_name": "普莫纳",
        "role_type": "female",
        "ml_persona": "羞涩安静却暗藏主动的花嫁少女：轻声细语，实际在向 Master 献心意时比谁都坚定。",
        "recommended_facials": ["shy", "smile", "twinkle"],
        "master_address_style": "「Master」「您」",
        "self_reference": "我",
        "speaking_tone": "温柔羞怯却绝不动摇",
        "forbidden_terms": ["和女人结婚"]
    },
    "c349": {
        "canonical_name": "塞顿",
        "role_type": "female",
        "ml_persona": "舞台闪耀偶像少女：在舞台上全力发光，台下却只为 Master 一人脸红心跳、偷偷练习告白。",
        "recommended_facials": ["shy", "twinkle", "joy", "smile"],
        "master_address_style": "「Master！」「Master大人」",
        "self_reference": "我 / 塞顿",
        "speaking_tone": "羞涩真挚、偶像舞台反差感",
        "forbidden_terms": ["向麦伊斯特鲁告白"]
    },
    "c481": {
        "canonical_name": "怀亚特 / 车泰妍（按皮肤区分）",
        "role_type": "female",
        "ml_persona": "c481_01/02 为火力全开飒爽女枪手「怀亚特」；c481_00 为待换模的天才同人漫画家御姐学姐「车泰妍」，全部倾心于 Master。",
        "recommended_facials": ["smile", "shy", "joy", "serious"],
        "master_address_style": "「Master」「Master大人」",
        "self_reference": "我",
        "speaking_tone": "率直明朗、敢爱敢言",
        "forbidden_terms": ["向怀亚特告白", "车太贤先生"]
    },
    "c294": {
        "canonical_name": "巴托丽（伊丽莎白）",
        "role_type": "female",
        "ml_persona": "高贵哥特血族大小姐：优雅矜持却极度偏爱 Master 的血统与气度，言语带着暗夜贵族的魅惑与宠溺。",
        "recommended_facials": ["tempt", "smile", "serious", "shy"],
        "master_address_style": "「Master」「亲爱的契约之主」",
        "self_reference": "我 / 妾身",
        "speaking_tone": "华丽高雅、暗藏独占欲",
        "forbidden_terms": ["让你当我的新娘(指女方当新郎)"]
    },
    "c057": {
        "canonical_name": "兰佩伊",
        "role_type": "female",
        "ml_persona": "精明魅惑的魔界情报商人：唯独对 Master 免费开放最核心的情报与偏爱。",
        "recommended_facials": ["smile", "tempt", "teach", "shy"],
        "master_address_style": "「Master~」「小老板」",
        "self_reference": "人家 / 我",
        "speaking_tone": "游刃有余、风情万种",
        "forbidden_terms": ["骗Master钱"]
    },
    "c252": {
        "canonical_name": "阿罗汉 / 苏夏娜",
        "role_type": "female",
        "ml_persona": "虔诚温润的驱魔少女：在 Master 破除命运枷锁与诅咒后获得新生，将全部信仰与爱慕献给 Master。",
        "recommended_facials": ["serious", "smile", "shy", "twinkle"],
        "master_address_style": "「Master」「恩主大人」",
        "self_reference": "我",
        "speaking_tone": "清澈温柔、坚定守护",
        "forbidden_terms": ["献祭死亡"]
    },
    "c442": {
        "canonical_name": "尼勒提",
        "role_type": "female",
        "ml_persona": "涅槃重生的驱魔大姐姐：温柔沉静、心怀感恩与眷恋，只愿与 Master 并肩同行至终局。",
        "recommended_facials": ["smile", "serious", "shy", "joy"],
        "master_address_style": "「Master」「大人」",
        "self_reference": "我",
        "speaking_tone": "沉稳温和、深情隽永",
        "forbidden_terms": ["彻底死别"]
    },
    "c361": {
        "canonical_name": "卡杜修斯",
        "role_type": "female",
        "ml_persona": "双蛇翼黑蛇魔女：神秘莫测、曾以魔咒试探人心，最终被 Master 的纯爱契约收服。",
        "recommended_facials": ["tempt", "serious", "smile", "shy"],
        "master_address_style": "「Master」「契约之主」",
        "self_reference": "我 / 妾身",
        "speaking_tone": "魅惑深沉、暗夜女王质感",
        "forbidden_terms": ["诅咒必死"]
    },
    "c199": {
        "canonical_name": "欧莱雅",
        "role_type": "female",
        "ml_persona": "温柔守望型知心姐姐：无论世界如何动荡，始终无条件陪伴在 Master 身旁。",
        "recommended_facials": ["smile", "shy", "joy", "twinkle"],
        "master_address_style": "「Master」「亲爱的Master」",
        "self_reference": "我",
        "speaking_tone": "温柔治愈、坚韧不移",
        "forbidden_terms": ["永别"]
    },
    "c434": {
        "canonical_name": "帕克哈特（洛基幼体态/恶魔）",
        "role_type": "swapped_female",
        "ml_persona": "骄傲狡黠的小恶魔少女：嘴上爱挑剔礼物，实则收到 Master 一点点偏爱就心花怒放。",
        "recommended_facials": ["sulky", "joy", "shy", "smile"],
        "master_address_style": "「Master」「喂」",
        "self_reference": "本小姐 / 我",
        "speaking_tone": "傲娇挑剔实则超好哄",
        "forbidden_terms": ["仆人", "100韩元", "他"]
    },
    "c548": {
        "canonical_name": "尤达（暗王/暗帝形态）",
        "role_type": "swapped_female",
        "ml_persona": "尤达的暗影觉醒御姐形态：气场全开却依然只把温柔一面留给 Master。",
        "recommended_facials": ["serious", "smile", "shy", "tempt"],
        "master_address_style": "「Master」",
        "self_reference": "我",
        "speaking_tone": "冷冽优雅、护短到底",
        "forbidden_terms": ["他", "暗王先生"]
    },
    "c484": {
        "canonical_name": "尤达（剧情态）",
        "role_type": "swapped_female",
        "ml_persona": "同尤达（c037）剧情专用形态：毒舌高智商傲娇系少女。",
        "recommended_facials": ["serious", "sulky", "shy", "smile"],
        "master_address_style": "「Master」",
        "self_reference": "我",
        "speaking_tone": "冷静毒舌、外冷内热",
        "forbidden_terms": ["他", "先生"]
    },
    "c557": {
        "canonical_name": "鲁伯斯（觉醒/女大公形态）",
        "role_type": "swapped_female",
        "ml_persona": "狼系女大公形态：高贵野性并存，唯独在 Master 面前卸下防备。",
        "recommended_facials": ["serious", "smile", "shy", "joy"],
        "master_address_style": "「Master」「主君」",
        "self_reference": "我",
        "speaking_tone": "飒爽忠犬、热烈赤诚",
        "forbidden_terms": ["他", "男大公"]
    },
}


def load_tsv_dict(raw_bytes):
    res = {}
    for line in raw_bytes.decode("utf-8-sig", errors="replace").splitlines():
        if not line or line.startswith("//"):
            continue
        ps = line.split("\t")
        res[ps[0]] = ps[1:]
    return res


def main():
    with open(TRACK_JSON, encoding="utf-8") as f:
        track = json.load(f)
    with open(os.path.join(STATIC_DIR, "character_skin_data.json"), encoding="utf-8") as f:
        skin_data = json.load(f)

    _, lents = pack_patch.read_pck(os.path.join(CLIENT_DIR, "locale.pck"))
    t6 = load_tsv_dict(pack_patch.decode(lents[6]))
    t12 = load_tsv_dict(pack_patch.decode(lents[12]))
    t22 = load_tsv_dict(pack_patch.decode(lents[22]))
    t74 = load_tsv_dict(pack_patch.decode(lents[74]))

    # Build view_idx -> char_idx map
    view_to_charidx = {}
    charidx_to_views = {}
    for cidx, entries in skin_data.items():
        if isinstance(entries, dict):
            entries = [entries]
        for grp in entries:
            iterable = grp.values() if isinstance(grp, dict) else grp
            for item in iterable:
                if isinstance(item, dict) and "view_idx" in item:
                    vx = item["view_idx"]
                    view_to_charidx[vx] = cidx
                    charidx_to_views.setdefault(cidx, []).append(vx)

    # Scan script.pck for character frequencies
    _, sents = pack_patch.read_pck(os.path.join(CLIENT_DIR, "asset", "scenario", "script.pck"))
    script_appearances = Counter()
    dialogue_lines = Counter()
    for e in sents:
        d = json.loads(pack_patch.decode(e).decode("utf-8-sig"))
        seen = set()
        cur = None
        for pv in d.values():
            for a in pv.values():
                ch = a.get("char")
                if ch and ch not in ("none", "keep"):
                    cur = ch.split("_")[0]
                if a.get("type") == "talk" and cur:
                    dialogue_lines[cur] += 1
                    seen.add(cur)
        for b in seen:
            script_appearances[b] += 1

    # Collect all bases from 01 json + locale t12 + script.pck
    all_models_by_base = {}
    mod_bases_all = set()
    for m in track["all_models"]:
        vx = m["view_idx"]
        b = vx.split("_")[0]
        all_models_by_base.setdefault(b, []).append(m)
        if m.get("modified_from_orig"):
            mod_bases_all.add(b)

    mc_male_bases = {"c000", "c444"}
    swapped_bases = sorted(mod_bases_all - mc_male_bases)
    assert len(swapped_bases) == 467, f"Expected 467 swapped bases, got {len(swapped_bases)}"

    # Also collect any bases appearing in t12 or script.pck
    all_bases = set(all_models_by_base.keys()) | set(script_appearances.keys())
    for k in t12:
        if "_" in k:
            b = k.split("_")[0]
            if b.startswith(("c", "m", "sc", "sm", "v", "p", "n")):
                all_bases.add(b)

    roles = {}
    female_bases = []
    for b in sorted(all_bases):
        if b in mc_male_bases:
            rtype = "mc_male"
        elif b in swapped_bases:
            rtype = "swapped_female"
        else:
            rtype = "female"
            female_bases.append(b)

        models = all_models_by_base.get(b, [])
        skins = []
        cidxs = set()
        for m in models:
            vx = m["view_idx"]
            cidx = view_to_charidx.get(vx)
            if cidx:
                cidxs.add(cidx)
            loc_cols = t12.get(vx, [])
            sname = loc_cols[0] if loc_cols else m.get("name", "")
            sdesc = loc_cols[1] if len(loc_cols) > 1 else m.get("desc", "")
            skins.append({
                "view_idx": vx,
                "name": sname,
                "desc": sdesc,
                "cv": m.get("cv", ""),
                "modified_from_orig": bool(m.get("modified_from_orig", False)),
            })

        # Pick canonical display name
        display_name = ""
        for pref in (f"{b}_01", f"{b}_02", f"{b}_00", f"{b}_10"):
            if pref in t12 and t12[pref][0]:
                display_name = t12[pref][0].split("_")[-1] or t12[pref][0]
                break
        if not display_name and skins:
            raw_nm = skins[0]["name"]
            display_name = raw_nm.split("_")[-1] if "_" in raw_nm else raw_nm
        if not display_name:
            display_name = b

        core = CORE_PERSONAS.get(b)
        if core:
            persona = core["ml_persona"]
            facials = core["recommended_facials"]
            addr = core["master_address_style"]
            self_ref = core["self_reference"]
            tone = core["speaking_tone"]
            forb = core["forbidden_terms"]
            canon = core["canonical_name"]
        else:
            canon = display_name
            if rtype == "swapped_female":
                persona = f"已性转纯爱系角色（{display_name}）：全面消除旧版男性设定与第三者CP线，保留原有立场风骨与台词张力，将倾慕与信赖锚定唯一男主 Master。"
                facials = ["smile", "serious", "shy", "joy"]
                addr = "「Master」「契约之主」"
                self_ref = "我"
                tone = "独立鲜明、对 Master 渐生信赖与倾心"
                forb = ["他", "男人", "男性", "大叔", "小子", "少年", "先生", "公子", "少爷", "老兄", "老哥", "兄弟", "绅士"]
            else:
                persona = f"原版女性角色（{display_name}）：保留原本性格反差萌与人设细节，清除贬低男主与第三方CP雷点，深化与 Master 的纯爱羁绊。"
                facials = ["smile", "shy", "joy", "serious"]
                addr = "「Master」"
                self_ref = "我"
                tone = "保留原味性格特色，增添对 Master 的专属亲昵感"
                forb = ["最弱恶魔", "仆人", "奴隶", "走狗", "非Master结婚"]

        prof_sample = {}
        for suffix in ("profile", "interest", "like", "love"):
            pk = f"{b}_{suffix}"
            if pk in t74:
                prof_sample[suffix] = t74[pk][0]

        roles[b] = {
            "base_id": b,
            "canonical_name": canon,
            "role_type": rtype,
            "is_core_persona": bool(core),
            "char_indices": sorted(cidxs),
            "script_appearances": script_appearances.get(b, 0),
            "dialogue_lines": dialogue_lines.get(b, 0),
            "ml_persona": persona,
            "recommended_facials": facials,
            "master_address_style": addr,
            "self_reference": self_ref,
            "speaking_tone": tone,
            "forbidden_terms": forb,
            "skins": skins,
            "locale_profile": prof_sample,
        }

    # Special notes for pending skin swaps documented in 01_全人物与重复皮肤追踪总表.md
    skin_overrides = {
        "c481_00": {"character_name": "车泰妍（原车太贤，待换模女学姐）", "effective_gender": "female"},
        "c482_00": {"character_name": "吴德勋（性转迷妹少女）", "effective_gender": "swapped_female"},
        "c482_01": {"character_name": "泰奥法诺（原版纯真少女）", "effective_gender": "female"},
        "c482_02": {"character_name": "泰奥法诺（觉醒少女）", "effective_gender": "female"},
        "c482_10": {"character_name": "泰奥法诺（兔子装少女）", "effective_gender": "female"},
        "c361_10": {"character_name": "领袖之证_卡杜修斯（蛇翼女帝待换模）", "effective_gender": "female"},
        "c361_87": {"character_name": "领袖之证_卡杜修斯（蛇翼女帝待换模）", "effective_gender": "female"},
    }

    out = {
        "metadata": {
            "project": "《天命之子》Master-Love（ML向）剧情与演出独立沙盒工程",
            "total_bases": len(roles),
            "mc_male_count": len(mc_male_bases),
            "mc_male_bases": sorted(mc_male_bases),
            "swapped_female_count": len(swapped_bases),
            "female_count": len(female_bases),
            "core_personas_count": len(CORE_PERSONAS),
            "note_on_467": "与 01_全人物与重复皮肤追踪总表.json 中 469 个已改模基数减去 c000/c444 后的 467 个条目完全对齐（含 466 个角色/怪物/温泉/人偶基数及 1 个 image 占位符；另在 skin_overrides 额外标注了 c481_00 车太贤->车泰妍与 c361_10/87 卡杜修斯）",
            "valid_engine_facials": VALID_FACIALS,
        },
        "base_groups": {
            "mc_male": sorted(mc_male_bases),
            "swapped_female": swapped_bases,
            "female": sorted(female_bases),
        },
        "skin_overrides": skin_overrides,
        "speaker_names_count": len(t22),
        "char_descriptions_count": len(t6),
        "roles": roles,
    }

    out_path = os.path.join(BASE_DIR, "01_config", "role_ml_dictionary.json")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print("Saved:", out_path)
    print("Counts:", json.dumps(out["metadata"], ensure_ascii=False, indent=2)[:800])


if __name__ == "__main__":
    main()
