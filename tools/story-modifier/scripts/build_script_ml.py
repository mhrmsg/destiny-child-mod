# -*- coding: utf-8 -*-
"""Build Deliverable 3: 02_output/script_ml.pck + 02_output/showcase_json/ + 03_reports/staging_changes.json.

Applies Tier A Director Remasters (28 templates / 30 entries) and Tier B Context-Aware
Text + Staging Upgrades across all 3,754 scenario scripts while preserving exact TOC hashes,
BOM (EF BB BF), CRLF line endings, indent=2 formatting, and strict Lua engine syntax invariants.
"""
import os
import sys
import re
import json
import copy
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "pck-toolkit")))
import pck_io as pack_patch
from tier_a_remasters import apply_tier_a, TIER_A_CATALOG, TWIN_MAP

BASE_DIR = r"d:\code\workspace\gemini\dc_bespoke_workshop\08_ML向剧情独立沙盒工程"
CLIENT_PCK = r"d:\code\workspace\gemini\dc_client_files\com.NextFloor.DestinyChild\files\asset\scenario\script.pck"
ROLE_DICT_PATH = os.path.join(BASE_DIR, "01_config", "role_ml_dictionary.json")
OUT_PCK = os.path.join(BASE_DIR, "02_output", "script_ml.pck")
SHOWCASE_DIR = os.path.join(BASE_DIR, "02_output", "showcase_json")
STAGING_REPORT = os.path.join(BASE_DIR, "03_reports", "staging_changes.json")

with open(ROLE_DICT_PATH, encoding="utf-8") as f:
    ROLE_DICT = json.load(f)

SWAPPED_BASES = set(ROLE_DICT["base_groups"]["swapped_female"])
MC_BASES = set(ROLE_DICT["base_groups"]["mc_male"])
FEMALE_BASES = set(ROLE_DICT["base_groups"]["female"])

# Collect clear >=2 char swapped character names (excluding ambiguous common words)
STOP_NAMES = {
    "怪物", "天使", "恶魔", "少女", "女王", "公主", "太阳", "星星", "月亮", "幽灵",
    "人类", "学生", "教师", "老师", "医生", "护士", "警察", "人偶", "骑士", "英雄",
    "魔王", "勇者", "神明", "精灵", "姐姐", "妹妹", "女仆", "助手", "主人", "客人",
    "主君", "Master", "暗影", "达令", "孩子", "家伙", "朋友", "队友", "伙伴",
    "伊芙", "莫娜", "丽莎", "达菲", "巴托丽", "希尔德", "凯瑟琳", "普莫纳", "勒达",
}
SWAPPED_NAMES = set()
for b in SWAPPED_BASES:
    info = ROLE_DICT["roles"].get(b, {})
    cn = info.get("canonical_name", "")
    # extract chinese tokens before parentheses or brackets
    for part in re.split(r"[（）()/\s·_]+", cn):
        part = part.strip()
        if len(part) >= 2 and part not in STOP_NAMES and not re.search(r"[a-zA-Z0-9]", part):
            SWAPPED_NAMES.add(part)
    for sk in info.get("skins", []):
        sname = sk.get("name", "")
        if "_" in sname:
            tail = sname.split("_", 1)[1].strip()
            if len(tail) >= 2 and tail not in STOP_NAMES and "傀儡" not in tail:
                SWAPPED_NAMES.add(tail)

# Always include canonical Chinese spellings seen in scripts
SWAPPED_NAMES.update({
    "弗雷", "弗雷伊", "芙蕾雅", "洛奇", "洛基", "尤达", "贝尔德雷", "贝尔德莱",
    "姆杜塞拉", "梅多萨拉", "玛土撒拉", "莱奥", "雷奥", "吴德勋", "鲁伯斯",
    "凯因", "凯恩", "阿贝尔", "文道令", "巴贝尔", "杜兰达", "伊皮斯", "笛梵",
    "奥哈德", "塞瑟", "尤诺", "赫克特", "赫卡特", "黑卡蒂", "赫拉克勒斯",
    "萨拉丁", "普塔", "欧西里斯", "麦达斯", "弥达斯", "巴尔", "玛门", "克拉托斯",
    "默林", "伏尔甘", "阿波罗", "弗林斯", "艾利尔斯", "埃尔莫德", "艾尔莫德",
    "萨洛斯", "阿努比斯", "塞赫麦特", "塞墨勒", "奥德修斯", "特里斯丹", "索尔",
    "卡米诺", "卡米尼奥", "蒂瓦兹", "麦伊斯特鲁", "塔纳托斯", "哈迪斯", "卡戎",
    "海姆达尔", "维尔德", "巴克斯", "西布莉", "卡嘎瑟", "杰斐罗斯", "吉尔伽美什",
    "亚瑟", "高文", "兰斯洛特", "莫德雷德", "尼禄", "阿罗汉", "比卢法",
})
# Keep female characters strictly out unless explicitly swapped
for fn_keep in ("蒂瓦兹", "阿罗汉", "比卢法", "伊芙", "莫娜", "丽莎", "达菲", "希尔德", "普莫纳", "娜迦", "摩根", "千叶", "吉蒂内"):
    SWAPPED_NAMES.discard(fn_keep)

# Explicit male NPC speaker tags (keep '他' intact if directly referring to human male NPCs)
MALE_NPC_SPEAKERS = {
    "man", "man1", "man2", "father", "dad", "papa", "grandfather", "grandpa",
    "boy", "brother", "king", "boss", "uncle", "teacher_m", "policeman", "soldier",
    "guard", "priest", "doctor", "manager", "director", "oldman",
}

RE_OTHER_TA = re.compile(r"(?:其|别|无|利|排|维|吉|自|玛)他|他人|他日|他乡|他处|他方|他国|他山|他杀|萨尔他")
RE_NAME_WITH_GE = re.compile(r"(" + "|".join(re.escape(n) for n in sorted(SWAPPED_NAMES, key=len, reverse=True)) + r")(哥哥|兄长|兄弟|大叔|先生|少爷|公子|小子|那小子|这小子)")
SWAPPED_NAMES_RE = re.compile("|".join(re.escape(n) for n in sorted(SWAPPED_NAMES, key=len, reverse=True)))


def fix_richtext_tags(text):
    """Balance and close any unclosed <b> and <color=...> rich-text tags without breaking layout."""
    if not text or ("<" not in text and ">" not in text):
        return text
    # Strip trailing unfinished tag if none, process sequentially
    tokens = re.split(r"(<(?:b|/b|color=[^>]+|/color)>)", text)
    out = []
    stack = []
    for tok in tokens:
        if not tok:
            continue
        if tok == "<b>":
            stack.append("b")
            out.append(tok)
        elif tok == "</b>":
            if "b" in stack:
                # Close inner colors first if wrongly nested like <b><color></b></color>
                temp = []
                while stack and stack[-1] != "b":
                    top = stack.pop()
                    out.append(f"</{top}>")
                    temp.append(top)
                stack.pop()
                out.append("</b>")
                # reopen closed colors if needed? Actually better not leave unclosed later; keep closed cleanly
        elif tok.startswith("<color=") and tok.endswith(">"):
            # If duplicate <color=...> before closing old one (common DC style across \\), close previous color cleanly!
            if "color" in stack:
                while stack and stack[-1] != "color":
                    out.append(f"</{stack.pop()}>")
                if stack and stack[-1] == "color":
                    stack.pop()
                    out.append("</color>")
            stack.append("color")
            out.append(tok)
        elif tok == "</color>":
            if "color" in stack:
                while stack and stack[-1] != "color":
                    out.append(f"</{stack.pop()}>")
                stack.pop()
                out.append("</color>")
        else:
            out.append(tok)
    while stack:
        top = stack.pop()
        out.append(f"</{top}>")
    return "".join(out)


def _protect_other_ta(s):
    saved = []
    def _sub(m):
        saved.append(m.group(0))
        return f"\x01TA{len(saved)-1}\x01"
    return RE_OTHER_TA.sub(_sub, s), saved


def _restore_other_ta(s, saved):
    for i, orig in enumerate(saved):
        s = s.replace(f"\x01TA{i}\x01", orig)
    return s


# Targeted Tier B exact step patches for well-known structural anomalies found in global audit
EXACT_TIER_B_STEPS = {
    45: {
        ("phase1", "29"): "听到擅长调制秘药的〈奇才天子〉的传闻后，便亲自赶到这里，没想到全是奥德修斯的谋划。",
    },
    54: {
        ("phase2", "6"): "执事姐姐刚才还一直陪着我呢，\\不过她突然说有要紧事要处理就先走了……",
        ("phase2", "46"): "慢走，蒂瓦兹。等真正醒悟过来，\\你就会明白世间最珍惜你的究竟是谁。",
        ("phase2", "58"): "错了。\\能真正夺走蒂瓦兹全部心神的，从来只有那位独一无二的 Master。",
    },
    88: {
        ("phase1", "3"): "搞什么，今天怎么满屋子都在忙忙碌碌找帮手。",
        ("phase1", "4"): "原本负责站台的可爱侍应生们都跑哪儿去了？",
        ("phase1", "8"): "那个见习侍女做的甜点\\倒是还剩不少呢。",
        ("phase1", "32"): "你以为就只是那样？传闻中那家伙故意女扮俏装溜进来凑热闹呢。",
        ("phase1", "59"): "你也糊涂啦？怎么能随随便便怀疑人家身份——她可是正经的 <b><color=ff7480>俏丽天子</color></b> 啊！",
    },
    212: {
        ("phase1", "20"): "谢谢你的鼓励，泰奥法诺！只要有大家一起陪伴，在 Master 面前我也一定要拿出勇气！",
        ("phase1", "51"): "呜呜呜… 咦？！怀、怀亚特姐姐！\\没、没哭啦，这是演习面对 Master 表白时太感动的演技测试！",
        ("phase1", "69"): "怀亚特姐姐……谢谢你特地安慰我。",
        ("phase1", "79"): "好主意。\\把大家和泰奥法诺一起喊上去向 Master 献殷勤，德勋肯定更来劲。",
        ("phase1", "80"): "哈哈，好呀好呀，快喊上大家顺便去吃大餐，养足精神下次一齐在 Master 面前大显身手！",
    },
    241: {
        ("phase1", "28"): "少装傻，嘴上说着去打探 Master 的行程，结果偷偷蹲在这里踩点呢吧。",
    },
    386: {
        ("phase1", "14"): "你好，阿尔特米西亚姐姐~ 大家关系越来越好了呢，我也希望能早日成为最配得上站在 Master 身旁的得力干将！",
        ("phase1", "15"): "呜……连对着 Master 的那份心意我都还没敢说出口，每次一紧张连对视都要脸红呢……",
    },
    662: {
        ("phase1", "15"): "她呀，卡嘎瑟……\\替我寻回了《记忆中的场所》，而且……陪伴左右已经好久了！",
        ("phase1", "19"): "你、你好……伊皮斯……\\真正配得上缔结新娘誓约的对象……就在大家翘首以盼的那位 Master 身边呢。",
        ("phase1", "27"): "别再独自徘徊了，伊皮斯——一起回到 Master 身侧开启真正的新生吧。",
    },
    1428: {
        ("phase1", "30"): "<b>哇哦哦！！一起把最棒的应援献给 Master 吧，泰奥法诺！！</b>",
        ("phase1", "31"): "虽然还没排练好送给 Master 的誓约致辞……\\<b>但请收下这份一起声援 Master 的纪念应援公仔吧！！</b>",
        ("phase1", "32"): "咦、咦？吴德勋怎么拿公仔当练习道具啦！",
        ("phase1", "34"): "怀亚特，快帮忙拉住兴奋过头的德勋啦~！",
        ("phase1", "35"): "她这是激动的拿公仔当排练对象呢……\\对 Master 的热情倒真是热烈得像百年一遇呢…",
    },
    1571: {
        ("phase1", "9"): "我从来不要什么敷衍的同行者。\\只想问您一句，Master——您愿意牵起我的手、许下永恒誓约吗？",
    },
    1740: {
        ("phase1", "16"): "哪怕把少女赶走也绝不动摇。\\唯独那位真正的 Master——请允许少女成为您麾下最忠贞的伴侣吧！",
    },
    2996: {
        ("phase1", "73"): "凯特莱效忠的那位真正 Master……听闻是位深藏不露的沉稳人物呢？",
    },
}


def sanitize_tier_b_text(idx, phase_name, step_key, txt, ctx):
    """Apply safe, high-precision ML + gender-swap rewrites on one dialogue line.
    Returns (new_txt, substantive_rewrite_bool).
    """
    orig = txt
    substantive = False

    # 0. Exact targeted patches
    ep = EXACT_TIER_B_STEPS.get(idx, {}).get((phase_name, step_key))
    if ep is not None:
        return fix_richtext_tags(ep), True

    cur_base = ctx["cur_base"]
    win_bases = ctx["win_bases"]
    win_speakers = ctx["win_speakers"]
    has_mc_win = any(b in MC_BASES for b in win_bases) or ("Master" in txt) or ("主人" in txt) or ("主公" in txt) or ("契约者" in txt)
    has_sw_win = any(b in SWAPPED_BASES for b in win_bases) or (cur_base in SWAPPED_BASES)
    has_male_npc = any(sp.lower() in MALE_NPC_SPEAKERS for sp in win_speakers)
    mentions_sw_name = bool(SWAPPED_NAMES_RE.search(txt))
    is_mc_line = cur_base in MC_BASES

    # 1. Explicit swapped-character + male-title combinations (regardless of window)
    if RE_NAME_WITH_GE.search(txt):
        def _rep_name_ge(m):
            nm, tit = m.group(1), m.group(2)
            mp = {"哥哥": "姐姐", "兄长": "姐姐", "兄弟": "姐妹", "大叔": "姐姐", "先生": "小姐",
                  "少爷": "大小姐", "公子": "大小姐", "小子": "家伙", "那小子": "那丫头", "这小子": "这丫头"}
            return nm + mp.get(tit, "")
        txt = RE_NAME_WITH_GE.sub(_rep_name_ge, txt)
        substantive = True

    # 2. Global safe terms targeting swapped cast / universal ML flaws
    rep_global = [
        ("男天子", "俏天子"),
        ("是个男人", "是个强者"),
        ("珍贵的男人", "值得信赖的同伴"),
        ("男职员", "店员"),
        ("小鬼Master", "Master"),
        ("傻瓜Master", "Master"),
        ("笨蛋Master", "Master"),
        ("废物Master", "Master"),
        ("废物质Master", "Master"),
        ("胆小鬼Master", "谨慎的Master"),
        ("最弱体恶魔", "低调的恶魔"),
        ("最弱体", "新晋恶魔"),
        ("最弱恶魔", "隐匿实力的恶魔"),
        ("最弱者", "低调潜行者"),
        ("100元韩币", "微薄心意"),
        ("100韩币", "微薄心意"),
        ("可怜虫居然是我的Master", "看似闲散的您居然就是我的Master"),
        ("孤单可怜虫", "孤单死板鬼"),
        ("这个可怜虫", "这家伙"),
        ("愚蠢的仆人", "Master"),
        ("吝啬鬼仆人", "坏心眼的Master"),
        ("区区仆人", "Master"),
        ("向麦伊斯特鲁告白", "向 Master 告白"),
        ("跟麦伊斯特鲁交往", "留在 Master 身边"),
        ("去相亲", "去赴 Master 的约会"),
        ("相亲对象", "心仪之人"),
        ("钓美男", "准备惊喜约会"),
        ("跟我结婚吧, 伊皮斯", "我们一起去见 Master 吧"),
        ("我们结婚吧, 伊皮斯", "我们一起去见 Master 吧"),
        ("我要和莫娜姐姐结婚!", "我要永远陪在最喜欢的 Master 和莫娜姐姐身边！"),
        ("不能和莫娜姐姐结婚~!", "达菲还没有向 Master 和莫娜姐姐撒娇够呢~！"),
        ("和莫娜姐姐结婚", "一直黏在 Master 和莫娜姐姐身边"),
        ("我是前夫", "我是旧日搭档"),
        ("那个前夫", "那位旧搭档"),
    ]
    for old_w, new_w in rep_global:
        if old_w in txt:
            if old_w == "是个男人" and is_mc_line:
                continue  # allow Master c000/c444 affirming his manhood
            txt = txt.replace(old_w, new_w)
            substantive = True

    # Specific safe CP lines when non-MC characters act romantically toward Wyatt/Theophano/Deokhun/Maestro
    if cur_base in ("c481", "c482", "c483") or any(w in txt for w in ("泰奥法诺", "怀亚特", "吴德勋", "车太贤")):
        if "告白" in txt and "Master" not in txt:
            txt = txt.replace("向泰奥法诺", "向 Master ").replace("向怀亚特", "向 Master ")
            txt = txt.replace("向德勋", "向 Master ").replace("向太贤", "向 Master ")
            substantive = True
        if "车太贤" in txt:
            txt = txt.replace("车太贤先生", "车泰妍小姐").replace("车太贤", "车泰妍")
            substantive = True
        if cur_base == "c482" and "先生" in txt:
            txt = txt.replace("先生", "小姐")
            substantive = True
        if cur_base == "c482" and "泰奥法诺小姐" in txt:
            txt = txt.replace("泰奥法诺小姐", "泰奥法诺姐妹")
            substantive = True

    # 3. Context-aware swapped-female male nouns & '他' -> '她'
    # Guardrail: ONLY convert when it won't collide with MC Master or human male NPCs
    prot, saved = _protect_other_ta(txt)

    if (cur_base in SWAPPED_BASES or (has_sw_win and mentions_sw_name)) and not is_mc_line:
        if "他" in prot:
            # Explicit mention of swapped female in line AND no Master/male-NPC ambiguity
            if mentions_sw_name and not ("Master" in prot and "给他" in prot) and not has_male_npc:
                if not re.search(r"爸爸|父亲|爷爷|大爷|老头|男人|男的|老公|丈夫|男朋友|Master", prot):
                    prot = prot.replace("他们", "她们").replace("他", "她")
                    substantive = True
            # No Master and no male NPC in 5-step window -> swapped-cast scene
            elif not has_mc_win and not has_male_npc and (cur_base in SWAPPED_BASES):
                if not re.search(r"爸爸|父亲|爷爷|大爷|老头|男生|男性|男子|男朋友|男的|丈夫|老公", prot):
                    prot = prot.replace("他们", "她们").replace("他", "她")
                    substantive = True

        # Replace male nouns when swapped character speaks of self or another swapped female
        if not has_mc_win and not has_male_npc:
            for m_w, f_w in [
                ("老哥", "大姐"), ("老兄", "大姐"), ("大哥", "大姐"),
                ("帅哥", "大美人"), ("男孩子", "女孩子"), ("那男的", "那家伙"),
            ]:
                if m_w in prot:
                    prot = prot.replace(m_w, f_w)
                    substantive = True
            if mentions_sw_name:
                for m_w, f_w in [("那家伙", "她"), ("少爷", "大小姐"), ("公子", "大小姐")]:
                    if m_w in prot and m_w != "那家伙":
                        prot = prot.replace(m_w, f_w)
                        substantive = True

    txt = _restore_other_ta(prot, saved)

    # 4. Third-party romance / girlfriend fixes anchored to Master when spoken by Child
    if "女朋友" in txt and cur_base not in ("none", "c000", "c444") and cur_base.startswith("c"):
        if "圣诞节限定女朋友" in txt:
            txt = txt.replace("圣诞节限定女朋友", "只属于 Master 的圣诞恋人")
            substantive = True
        elif "女朋友的事" in txt:
            txt = txt.replace("女朋友的事", "心上人的事")
            substantive = True
        elif "找女朋友" in txt or "有女朋友" in txt:
            txt = txt.replace("找女朋友", "被迷住心神").replace("有女朋友", "早有心属之人")
            substantive = True

    # 5. Soft tragic farewell touches (only exact hopeless farewells, preserving dramatic tension safely)
    if not is_mc_line and any(w in txt for w in ("再也见不到Master", "永别了Master", "永别了，Master")):
        txt = txt.replace("再也见不到Master", "定会再度回到 Master 身旁").replace("永别了Master", "请等我回来，Master").replace("永别了，Master", "请等我回来，Master")
        substantive = True

    final_txt = fix_richtext_tags(txt)
    return final_txt, substantive


def sync_tier_b_staging(act, cur_base, prev_txt, new_txt, substantive, counters):
    """Synchronize facial, distance, screen_effect, before_effect, after_effect, voiceid for Tier B."""
    is_mc = cur_base in MC_BASES
    fac = act.get("facial", "")

    # 1. Master dignity staging upgrade (always enforced on MC lines)
    if is_mc:
        if fac in ("cry", "pain", "unfair", "shock", "nonsense"):
            act["facial"] = "serious" if fac in ("pain", "cry") else "smile"
            counters["mc_facial_upgraded"] += 1
        elif fac == "confused" and substantive:
            act["facial"] = "idle"
            counters["mc_facial_upgraded"] += 1
        if act.get("before_effect") in ("shake", "shake_weak"):
            act["before_effect"] = "none"
            counters["shake_cleared"] += 1
        if act.get("screen_effect") in ("dialog_shake", "shake", "shake_weak"):
            act["screen_effect"] = "none"
            counters["shake_cleared"] += 1
        if act.get("after_effect") in ("shake", "shake_weak"):
            act["after_effect"] = "none"
            counters["shake_cleared"] += 1

    # 2. Substantively rewritten line: clear potentially conflicting voiceid + sync romance facial/distance
    if substantive:
        if "voiceid" in act:
            act.pop("voiceid", None)
            counters["voiceid_cleared"] += 1
        if not is_mc and cur_base not in ("none", ""):
            if any(k in new_txt for k in ("Master", "心上人", "恋人", "新娘", "约会", "告白", "喜欢", "♡")):
                if fac in ("", "idle", "angry", "sigh", "confused", "unfair"):
                    new_fac = "shy" if any(k in new_txt for k in ("告白", "约会", "恋人", "新娘", "喜欢")) else "smile"
                    if act.get("facial") != new_fac:
                        act["facial"] = new_fac
                        counters["heroine_facial_synced"] += 1
                if act.get("distance", "") in ("", "normal", "far"):
                    if any(k in new_txt for k in ("告白", "恋人", "新娘", "只属于 Master")):
                        act["distance"] = "near"
                        counters["distance_closer"] += 1


def process_tier_b(idx, data, counters):
    """Process one non-Tier-A script safely in-place."""
    cloned = copy.deepcopy(data)
    text_rewrites = 0
    tag_fixes = 0

    for p_name, p_dict in cloned.items():
        if not isinstance(p_dict, dict):
            continue
        keys = sorted(p_dict.keys(), key=lambda x: int(x) if str(x).isdigit() else 999999)
        # Precompute resolved active base and speaker per step for +/- 5 window lookup
        step_meta = []
        cur_ch = "none"
        for k in keys:
            a = p_dict[k]
            if not isinstance(a, dict) or a.get("type") != "talk":
                step_meta.append((k, "none", ""))
                continue
            ch = a.get("char", "")
            if ch and ch not in ("none", "keep"):
                cur_ch = ch
            elif ch == "none":
                cur_ch = "none"
            base = cur_ch.split("_")[0] if cur_ch != "none" else "none"
            sp = a.get("speaker", "")
            step_meta.append((k, base, sp))

        for pos_i, k in enumerate(keys):
            a = p_dict[k]
            if not isinstance(a, dict) or a.get("type") != "talk":
                continue
            _, cur_base, _ = step_meta[pos_i]
            lo = max(0, pos_i - 5)
            hi = min(len(keys), pos_i + 6)
            win_bases = [step_meta[j][1] for j in range(lo, hi) if step_meta[j][1] != "none"]
            win_speakers = [step_meta[j][2] for j in range(lo, hi) if step_meta[j][2] not in ("", "none", "same", "same_full")]
            ctx = {
                "cur_base": cur_base,
                "win_bases": win_bases,
                "win_speakers": win_speakers,
            }
            old_txt = a.get("dialogue", "")
            new_txt, sub = sanitize_tier_b_text(idx, p_name, k, old_txt, ctx)
            if new_txt != old_txt:
                a["dialogue"] = new_txt
                if sub:
                    text_rewrites += 1
                    counters["tier_b_dialogue_rewrites"] += 1
                else:
                    tag_fixes += 1
                    counters["tier_b_tag_closures"] += 1
            sync_tier_b_staging(a, cur_base, old_txt, new_txt, sub, counters)

    return cloned, text_rewrites, tag_fixes


def diff_staging_stats(orig_d, new_d):
    """Compare exact staging fields and dialogues between original and modified script."""
    def _flatten(doc):
        out = {}
        for p, pd in doc.items():
            if not isinstance(pd, dict): continue
            for k, a in pd.items():
                if isinstance(a, dict) and a.get("type") == "talk":
                    out[(p, k)] = a
        return out

    o_flat = _flatten(orig_d)
    n_flat = _flatten(new_d)
    stats = Counter()
    for key, na in n_flat.items():
        oa = o_flat.get(key)
        if not oa:
            stats["added_talk_steps"] += 1
            if "branch" in na:
                stats["branches_added"] += 1
            continue
        if oa.get("dialogue", "") != na.get("dialogue", ""):
            stats["dialogue_changed"] += 1
        for fld in ("facial", "distance", "pos", "char", "before_effect", "after_effect", "screen_effect"):
            if oa.get(fld, "") != na.get(fld, ""):
                stats[f"staging_{fld}_changed"] += 1
        if "voiceid" in oa and "voiceid" not in na:
            stats["voiceid_cleared"] += 1
        if "branch" in na and "branch" not in oa:
            stats["branches_added"] += 1
    if len(new_d) > len(orig_d):
        stats["phases_added"] += len(new_d) - len(orig_d)
    return stats


def main():
    os.makedirs(os.path.dirname(OUT_PCK), exist_ok=True)
    os.makedirs(SHOWCASE_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(STAGING_REPORT), exist_ok=True)

    hdr, ents = pack_patch.read_pck(CLIENT_PCK)
    assert len(ents) == 3754, f"Expected 3754 entries, got {len(ents)}"

    counters = Counter()
    global_staging = Counter()
    tier_a_stats = []
    modified_script_indices = []
    tier_b_sample_scores = []

    for idx, e in enumerate(ents):
        raw_bytes = pack_patch.decode(e)
        bom = b"\xef\xbb\xbf" if raw_bytes.startswith(b"\xef\xbb\xbf") else b""
        orig_txt = raw_bytes.decode("utf-8-sig")
        orig_data = json.loads(orig_txt)

        res = apply_tier_a(idx, orig_data)
        if res is not None:
            new_data, meta = res
            # Guarantee balanced rich-text tags across all untouched Tier A steps too
            for pd in new_data.values():
                if isinstance(pd, dict):
                    for act in pd.values():
                        if isinstance(act, dict) and act.get("type") == "talk" and "dialogue" in act:
                            act["dialogue"] = fix_richtext_tags(act["dialogue"])
            counters["tier_a_scripts"] += 1
            st = diff_staging_stats(orig_data, new_data)
            for k, v in st.items():
                global_staging[k] += v
            tier_a_stats.append({**meta, "changes": dict(st)})

            # Save Showcase JSON
            out_json_name = f"tier_a_idx_{idx:04d}.json"
            with open(os.path.join(SHOWCASE_DIR, out_json_name), "w", encoding="utf-8") as sf:
                json.dump(new_data, sf, ensure_ascii=False, indent=2)
            modified_script_indices.append(idx)
        else:
            new_data, rew, tfix = process_tier_b(idx, orig_data, counters)
            st = diff_staging_stats(orig_data, new_data)
            for k, v in st.items():
                global_staging[k] += v
            if st or rew or tfix:
                counters["tier_b_scripts_modified"] += 1
                modified_script_indices.append(idx)
                score = st.get("dialogue_changed", 0) + sum(v for kk, v in st.items() if kk.startswith("staging_"))
                tier_b_sample_scores.append((score, idx, dict(st)))

        # Pack back cleanly with UTF-8 BOM + CRLF + indent=2 if changed or preserve exact byte-identical if unchanged
        if new_data != orig_data:
            new_json_txt = json.dumps(new_data, ensure_ascii=False, indent=2)
            crlf_txt = new_json_txt.replace("\r\n", "\n").replace("\n", "\r\n")
            if orig_txt.endswith("\r\n") or orig_txt.endswith("\n"):
                crlf_txt += "\r\n"
            pack_patch.set_raw(e, bom + crlf_txt.encode("utf-8"))

    # Also export top-20 highest-impact Tier B showcase JSONs for inspection
    tier_b_sample_scores.sort(reverse=True)
    top_tier_b = []
    _, orig_ents_readonly = pack_patch.read_pck(CLIENT_PCK)
    for score, tidx, st in tier_b_sample_scores[:20]:
        new_d = json.loads(pack_patch.decode(ents[tidx]).decode("utf-8-sig"))
        out_json_name = f"tier_b_idx_{tidx:04d}.json"
        with open(os.path.join(SHOWCASE_DIR, out_json_name), "w", encoding="utf-8") as sf:
            json.dump(new_d, sf, ensure_ascii=False, indent=2)
        top_tier_b.append({"idx": tidx, "impact_score": score, "changes": st, "file": out_json_name})

    pack_patch.write_pck(OUT_PCK, hdr, ents)

    staging_report = {
        "total_scripts": len(ents),
        "tier_a_scripts_applied": counters["tier_a_scripts"],
        "tier_a_canonical_count": len(TIER_A_CATALOG),
        "tier_b_scripts_modified": counters["tier_b_scripts_modified"],
        "total_scripts_modified": counters["tier_a_scripts"] + counters["tier_b_scripts_modified"],
        "tier_b_counters": dict(counters),
        "global_diff_stats": dict(global_staging),
        "tier_a_details": tier_a_stats,
        "top_tier_b_samples": top_tier_b,
        "modified_indices": modified_script_indices,
    }
    with open(STAGING_REPORT, "w", encoding="utf-8") as f:
        json.dump(staging_report, f, ensure_ascii=False, indent=2)

    print("Wrote:", OUT_PCK, os.path.getsize(OUT_PCK))
    print("Tier A applied:", counters["tier_a_scripts"], "unique:", len(TIER_A_CATALOG))
    print("Tier B modified:", counters["tier_b_scripts_modified"])
    print("Total scripts modified:", counters["tier_a_scripts"] + counters["tier_b_scripts_modified"], "/ 3754")
    print("Global diff stats:", dict(global_staging))
    print("Tier B counters:", dict(counters))


if __name__ == "__main__":
    main()
