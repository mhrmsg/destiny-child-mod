# -*- coding: utf-8 -*-
"""Tier A Registry: 28 Director-Level Remastered Showcase Scripts (30 entries with twins)."""
import copy
from tier_a_branches import (
    remaster_233, remaster_39, remaster_1020,
    remaster_18, remaster_177, remaster_1563, remaster_3201, remaster_1148,
    remaster_2414, remaster_2492, remaster_2408, remaster_2776, remaster_994,
)
from tier_a_specials import (
    remaster_1491, remaster_3492, remaster_3120, remaster_792,
    remaster_392, remaster_435, remaster_1335, remaster_95,
    remaster_476, remaster_523, remaster_3518, remaster_868,
    remaster_222, remaster_119, remaster_594,
)

# Exact twin script indices in script.pck (identical source JSON content)
TWIN_MAP = {
    2783: 2776,
    2186: 868,
}

TIER_A_CATALOG = [
    {"idx": 233, "title": "勒达的早安撒娇与厨房教学", "category": "Galgame分支示范", "has_branch": True, "fn": remaster_233,
     "summary": "清除《仆人/100韩元/5万韩元》穷酸卑微桥段，重塑宠溺主君互动，并在高潮加入2选1分支（亲手煎溏心蛋 vs 捏脸教用微波炉），配合 face/toonear 镜头推拉与 shy/joy/kiss 表情。"},
    {"idx": 39, "title": "黑羽宿敌弗雷与同人工作室风云", "category": "Galgame分支示范", "has_branch": True, "fn": remaster_39,
     "summary": "彻底废除车太贤/吴德勋旧CP向怀亚特/泰奥法诺示爱，改写为围绕 Master 展开的同人特辑与争宠修罗场；重塑黑羽御姐弗雷宿敌转挚爱张力并加入2选1独占互动分支。"},
    {"idx": 1020, "title": "塞顿的秘蜜告白练习与撞见", "category": "Galgame分支示范", "has_branch": True, "fn": remaster_1020,
     "summary": "将向麦伊斯特鲁/阿提斯告白练习彻底改写为向 Master 练习告白；注入 Master 亲自推门撞见名场面与2选1高糖分支，配合 shy/twinkle/kiss 表情与特写镜头。"},
    {"idx": 18, "title": "便利店暗影据点与护短夏尔", "category": "主线核心重制", "has_branch": False, "fn": remaster_18,
     "summary": "清除受气打工仔设定与 Master 受惊/混乱/叹气表演，重塑暗影君王隐居现世据点气场与护短少女夏尔忠心互动。"},
    {"idx": 177, "title": "与莫娜同居日常启程", "category": "主线开篇重制", "has_branch": False, "fn": remaster_177,
     "summary": "调整 Master 懦弱被嘲笑的叹气困惑站位，强化与俏皮魅魔莫娜亲昵并肩的开篇基调。"},
    {"idx": 1563, "title": "暗中侦查与莫娜的小小醋意", "category": "主线日常重制", "has_branch": False, "fn": remaster_1563,
     "summary": "删除《打工/害怕被监视》及 unfair/nonsense 演出，改写为沉稳暗影主宰看穿小恶魔护食醋意的甜宠日常。"},
    {"idx": 3201, "title": "两位女仆的汇报与从容掌控", "category": "主线日常重制", "has_branch": False, "fn": remaster_3201,
     "summary": "消除《没人听我说话》的 sigh 懦弱感，体现 Master 游刃有余听取莫娜与丽莎汇报的掌控力。"},
    {"idx": 1148, "title": "魔王争夺战暗影教学", "category": "主线开篇重制", "has_branch": False, "fn": remaster_1148,
     "summary": "替换《小鬼恶魔》称谓与僵硬反应，展现暗影君王敏锐器量与莫娜贴心引导的默契感。"},
    {"idx": 2414, "title": "黑羽弗雷初现与丽莎督战", "category": "宿敌弗雷核心", "has_branch": False, "fn": remaster_2414,
     "summary": "统一弗雷为高傲大小姐女性语义，去除 Master 被称作窝囊老头的贬低与惊慌震屏，改写为轻松应对毒舌助理的大将风度。"},
    {"idx": 2492, "title": "伊芙与弗雷三方对峙", "category": "宿敌弗雷核心", "has_branch": False, "fn": remaster_2492,
     "summary": "去除《备胎/傻瓜/无赖》等弱男主贬损及犹豫抖动，重塑 Master 稳步步出镇场并轻松拿捏两位高傲恶魔的宿敌张力。"},
    {"idx": 2408, "title": "雪山温泉迷局与弗林斯性转正名", "category": "性转校准核心", "has_branch": False, "fn": remaster_2408,
     "summary": "全面清除已性转角色弗林斯(c110)身上《前夫/他/那个男人/装腔作势的男人》残留与第三方婚姻设定，重塑冷艳师妹羁绊并提升千叶对 Master 好感。"},
    {"idx": 2776, "title": "黑幕魔女洛奇主线交锋", "category": "魔女洛奇核心", "has_branch": False, "fn": remaster_2776,
     "summary": "修正文道令/该隐/阿贝尔性别指代，消除 Master 一击倒地受苦 pain/shake 表演，强化危险魔女洛奇(c224)对 Master 独有执念的近景魅惑演出。"},
    {"idx": 994, "title": "梦境世界与洛奇的偏执告白", "category": "魔女洛奇核心", "has_branch": False, "fn": remaster_994,
     "summary": "清除《你小子/谁说是闺蜜/傻瓜Master》翻译硬伤与男主困惑颓丧表演，改写为暗影君王斩断幻境救回众人，洛奇献上偏执深爱对峙。"},
    {"idx": 1491, "title": "后援花束与告白竞速赛", "category": "CP爆破精修", "has_branch": False, "fn": remaster_1491,
     "summary": "彻底拆解太贤->怀亚特及德勋->泰奥法诺告白线，重构为少女天子们竞争抢先向 Master 献花表白的热血喜剧。"},
    {"idx": 3492, "title": "黑龙摄影师的 Master 专属企划", "category": "CP爆破精修", "has_branch": False, "fn": remaster_3492,
     "summary": "清除吴德勋向泰奥法诺送毛巾告白及单身男子同盟设定，重构为摄影少女吴德勋为 Master 筹备限定周边引发的女团吃醋大乱斗。"},
    {"idx": 3120, "title": "武斗会冠军与真牌 Master 名分之争", "category": "CP爆破精修", "has_branch": False, "fn": remaster_3120,
     "summary": "清除娜迦/贝尔德雷/尤诺间的女性男性化错称与第三方求爱线，全部锚定至争夺真牌暗影 Master 麾下最强侍奉席位。"},
    {"idx": 792, "title": "摩根的心意巧克力与主君归属", "category": "CP爆破精修", "has_branch": False, "fn": remaster_792,
     "summary": "拆除娜迦向摩根求当恋人及贝尔德雷老板抢占 Master 称谓线，还原摩根手工巧克力只献给真正暗影 Master 的纯爱护主心意。"},
    {"idx": 392, "title": "花嫁试炼与纯爱新娘总动员", "category": "婚礼纯爱精修", "has_branch": False, "fn": remaster_392,
     "summary": "消灭伊皮斯自称新郎、爸爸不允许及与普莫纳互许婚约等偏离，重塑为伊皮斯、希尔德与普莫纳齐心竞逐成为 Master 唯一花嫁的修罗场。"},
    {"idx": 435, "title": "直捣新娘之岛接回希尔德", "category": "婚礼纯爱精修", "has_branch": False, "fn": remaster_435,
     "summary": "闭合原版残缺粗体标签<b>，废除男主被嫌弃女装潜入与多余战力定位，正面霸气接回满眼都是 Master 的花嫁希尔德。"},
    {"idx": 1335, "title": "大厅迎归练习与思念羁绊", "category": "排他百合清除", "has_branch": False, "fn": remaster_1335,
     "summary": "清除达菲与纳尔维《我回来了，老婆》排他百合过家家，改为达菲练习将来第一个扑上去迎接 Master 回家的专属欢迎词。"},
    {"idx": 95, "title": "新娘戒指的真正归宿", "category": "排他百合清除", "has_branch": False, "fn": remaster_95,
     "summary": "扭转《我们结婚吧，伊皮斯》百合收尾，重塑为三名少女看清内心后携手奔向真正心爱之人 Master 争取婚戒誓言。"},
    {"idx": 476, "title": "凯因师徒的温和守望", "category": "排他百合清除", "has_branch": False, "fn": remaster_476,
     "summary": "清零对凯因的《哥/老婆/亲爱的/新娘》称谓残留，还原温柔师徒情谊并带出对 Master 的惦念。"},
    {"idx": 523, "title": "三阶段：达菲的心愿起点", "category": "多阶段纯爱精修", "has_branch": False, "fn": remaster_523,
     "summary": "保留原生 phase1/phase2/phase3 完整结构，改写《和莫娜结婚》排他向往为立志追随未来最偏爱自己的 Master。"},
    {"idx": 3518, "title": "海滨约会装扮与心跳攻势", "category": "CP爆破精修", "has_branch": False, "fn": remaster_3518,
     "summary": "废除纳伊尔斯《泳池钓别的帅哥》与错别字，改写为少女们为了赢得 Master 独家海滨约会倾力挑选泳装与长裙。"},
    {"idx": 868, "title": "转角重逢的纯爱契约", "category": "重逢纯爱精修", "has_branch": False, "fn": remaster_868,
     "summary": "移除男主忘带钱包窘境与《中二病/铁壁男》贬低，修复未闭合<b>标签，强化欧莱雅重逢暗影君王时的深情告白契约。"},
    {"idx": 222, "title": "内普蒂斯契约者的私人露台邀约", "category": "NTR相亲爆破", "has_branch": False, "fn": remaster_222,
     "summary": "彻底撤销权惠英与路人男相亲设定，改写为与暗影之主 Master 的露台咖啡私聊及内普蒂斯助攻吃醋日常。"},
    {"idx": 119, "title": "白色情人节定制爱心礼盒争夺战", "category": "穷酸弱主修复", "has_branch": False, "fn": remaster_119,
     "summary": "全数清零《100韩元/打折糖果/仆人/神特么糖果》等负向桥段，改写为 Master 筹备限定心形礼糖引爆四位少女争抢第一名的修罗场。"},
    {"idx": 594, "title": "酸葡萄寓言与战略默契", "category": "傲娇反差精修", "has_branch": False, "fn": remaster_594,
     "summary": "清零《笨蛋Master/懒鬼/狐狸崽》贬低台词，重塑为达菲粘人撒娇、赫拉克勒斯敬服 Master 深藏不露战略眼光的默契互动。"},
]

TIER_A_BY_IDX = {item["idx"]: item for item in TIER_A_CATALOG}


def apply_tier_a(idx, script_dict):
    """Apply Tier A director remaster to script_dict (handling exact twins). Returns meta or None."""
    target_idx = TWIN_MAP.get(idx, idx)
    item = TIER_A_BY_IDX.get(target_idx)
    if not item:
        return None
    cloned = copy.deepcopy(script_dict)
    item["fn"](cloned)
    meta = {
        "idx": idx,
        "canonical_idx": target_idx,
        "is_twin": idx in TWIN_MAP,
        "title": item["title"],
        "category": item["category"],
        "has_branch": item["has_branch"],
        "summary": item["summary"],
    }
    return cloned, meta
