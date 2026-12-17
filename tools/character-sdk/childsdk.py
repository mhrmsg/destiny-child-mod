#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Destiny Child v2.9.5 Multi-Involvement Character SDK v2 (`childsdk.py`).

End-to-end compiler, relational validator, client patcher, server SQL generator,
and 1-click MuMu / Android ADB deployer & rollback tool across all 10 character
participation dimensions:
  1. Core Identity, Stats & 5 Combat Skills (`store_char_data.sav` + MySQL `characters`)
  2. Multi-Skin Live2D Rigging (`_01` Base, `_02` Awakened, `_10` Costume + `model_info.json`)
  3. Portraits & Battle Cut-ins (`128x128` square, `186x512` vertical battle, `128x128` spa, `512x512` puppet)
  4. Awakening Tree (`E->S`) & 12-Star Ignition Skill Tree (`store_ignition_character_skill_data.sav`)
  5. Bilingual 20-Slot Voice Pack & Subtitles (`voice/`, `voice_jp/`, `loc[78]`, `loc[82]`)
  6. Bidirectional Character Relationship Web & Multi-Child Bond Unit (`store_character_relation_data.sav`, `store_unit_data.sav`)
  7. Hecate's Library Book & 3 Interactive Branching Awakening Stories + Unit Crossover Story
  8. Midnight Parade & Hot Spring Spa (`sc*_01`, `store_character_spa_*`, `loc[70]` 5 touch lines)
  9. Puppet & Diorama Synergy (`xc*_10` Live2D puppet, `yc*_10` item, `store_puppet_data.sav`)
 10. Featured UP Gacha Pool (`dc_gacha_pools`), User Account Grant & 1-Click MuMu Live Showcase
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import asset_builder as ab
import sav_codec as sc

DEFAULT_CLIENT_DIR = os.environ.get(
    "DC_CLIENT_DIR",
    r"D:\code\workspace\gemini\dc_client_files\com.NextFloor.DestinyChild\files",
)
DEFAULT_ADB_EXE = os.environ.get(
    "DC_ADB_EXE",
    r"D:\tool\android\MuMuPlayer\nx_main\adb.exe",
)
ANDROID_FILES_DIR = "/sdcard/Android/data/com.NextFloor.DestinyChild/files"
GAME_PACKAGE = "com.NextFloor.DestinyChild"

ATTR_NAMES = {1: ("water", "水"), 2: ("fire", "火"), 3: ("forest", "木"), 4: ("light", "光"), 5: ("dark", "暗")}
ATTR_ACCENT_RGB = {
    1: (66, 148, 235),
    2: (232, 86, 68),
    3: (72, 186, 112),
    4: (238, 196, 78),
    5: (152, 88, 224),
}
ROLE_NAMES = {1: "攻击型", 2: "防御型", 3: "妨碍型", 4: "辅助型", 5: "恢复型"}

# Battle-tested v2.9.5 5-star skill presets per attribute so custom characters never crash battle
DEFAULT_SKILL_PRESETS = {
    1: {"leader_buff": 11010401, "auto": 25140180, "tap": 35140180, "slide": 45140180, "drive": 55140180},
    2: {"leader_buff": 11020401, "auto": 25240170, "tap": 35240170, "slide": 45240170, "drive": 55240170},
    3: {"leader_buff": 11030401, "auto": 25350190, "tap": 35350190, "slide": 45350190, "drive": 55350190},
    4: {"leader_buff": 11040401, "auto": 25440230, "tap": 35440230, "slide": 45440230, "drive": 55440230},
    5: {"leader_buff": 11050401, "auto": 25510200, "tap": 35510200, "slide": 45510200, "drive": 55510200},
}


def sql_esc(val: Any) -> str:
    return str(val).replace("\\", "\\\\").replace("'", "''")


def default_char_camera(donor_meta: Optional[Dict[str, Any]] = None, is_custom_art: bool = False) -> Dict[str, Any]:
    fallback_contents = {
        "area_left": {"position": {"x": 20, "y": 30}, "scale": 1.15, "flip": False},
        "area_right": {"position": {"x": 20, "y": 30}, "scale": 1.15, "flip": False},
        "none": {"position": {"x": 0, "y": 0}, "scale": 1.0, "flip": False},
        "talk_face": {"position": {"x": 15, "y": -560 if is_custom_art else 980}, "scale": 2.1 if is_custom_art else 3.6, "flip": False},
    }
    if donor_meta and donor_meta.get("home"):
        cp = json.loads(json.dumps(donor_meta))
        if not isinstance(cp.get("contents"), dict):
            cp["contents"] = fallback_contents
        if is_custom_art:
            cp["talk"] = {"position": {"x": 15, "y": -210}, "scale": 1.38, "flip": False}
            cp["talk_zoom"] = {"position": {"x": 15, "y": -420}, "scale": 1.65, "flip": False}
        return cp
    return {
        "modeltype": "live2d",
        "home": {"position": {"x": 0, "y": -20}, "scale": 1.02, "flip": False},
        "talk": {"position": {"x": 0, "y": 620}, "scale": 2.2, "flip": False},
        "ally": {"position": {"x": 8, "y": 240}, "scale": 1.15, "flip": False},
        "enemy": {"position": {"x": 0, "y": 0}, "scale": 1.02, "flip": False},
        "talk_zoom": {"position": {"x": 0, "y": 1320}, "scale": 3.4, "flip": False},
        "drive": {"position": {"x": 0, "y": 0}, "scale": 1.0, "flip": False},
        "selectRect": [
            {"top": 0.36, "right": 0.56, "left": 0.44, "bottom": 0.45},
            {"top": 0.0, "right": 0.0, "left": 0.0, "bottom": 0.0},
            {"top": 0.22, "right": 0.54, "left": 0.42, "bottom": 0.30},
            {"top": 0.36, "right": 0.56, "left": 0.44, "bottom": 0.45},
            {"top": 0.16, "right": 0.54, "left": 0.42, "bottom": 0.24},
        ],
        "contents": {
            "area_left": {"position": {"x": 20, "y": 30}, "scale": 1.15, "flip": False},
            "area_right": {"position": {"x": 20, "y": 30}, "scale": 1.15, "flip": False},
            "none": {"position": {"x": 0, "y": 0}, "scale": 1.0, "flip": False},
            "talk_face": {"position": {"x": 15, "y": 2080}, "scale": 4.8, "flip": False},
        },
    }


def default_spa_camera(donor_meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if donor_meta and "waveScale" in donor_meta:
        return json.loads(json.dumps(donor_meta))
    return {
        "modeltype": "live2d",
        "position": {"x": 0, "y": 84},
        "wavePosition": {"x": 0, "y": 0},
        "scale": 0.37,
        "waveScale": 1.0,
        "faceRect": {"top": 42.0, "right": 146.0, "left": 76.0, "bottom": 104.0},
    }


def load_spec(spec_path: Path) -> Dict[str, Any]:
    return json.loads(Path(spec_path).read_text(encoding="utf-8"))


def make_template_spec(char_code: str, char_idx: int, name_cn: str, attr: int = 4, role: int = 4) -> Dict[str, Any]:
    num_str = char_code[1:] if char_code.startswith("c") else "901"
    num_int = int(num_str) if num_str.isdigit() else 901
    skills = DEFAULT_SKILL_PRESETS.get(attr, DEFAULT_SKILL_PRESETS[4])
    return {
        "schema": "dc295_new_child_v2",
        "character_idx": int(char_idx),
        "char_code": char_code,
        "names": {
            "cn": name_cn,
            "kr": name_cn,
            "title_base": f"星轨观测者_{name_cn}",
            "title_awakened": f"极星誓约_{name_cn}",
            "title_costume": f"夜宴星纱_{name_cn}",
            "cv": "早见沙织",
            "biography": f"掌管魔界星象书库的契约天子，跨越千重星轨只为观测并守护唯一Master的命运。\\「无论星辰如何流转，我的笔尖永远只追随你的身影。」",
            "interest": "观测Master身边的每一颗吉星",
            "like": "与Master共度的深夜茶会与星盘推演",
            "hate": "任何试图篡改Master命运的裂界入侵者",
            "archive_tags": [
                {"category": "所属", "desc": "夜世界·星象秘典局"},
                {"category": "定位", "desc": "Master专属首席星记官"},
                {"category": "契约信物", "desc": "极星银羽笔"},
            ],
        },
        "combat": {
            "attribute": attr,
            "role": role,
            "start_grade": 5,
            "stats": {"hp": 2160, "atk": 1085, "def": 945, "agi": 1120, "cri": 960},
            "skills": dict(skills),
            "drive_name": "极星天球·永恒誓约",
            "enable_ignition": True,
        },
        "skins": [
            {
                "sub_type": 1,
                "view_idx": f"{char_code}_01",
                "donor_vid": "c573_01",
                "hue_shift_deg": -28.0,
                "sat_scale": 1.08,
                "val_scale": 1.02,
                "desc": f"手持银羽星盘降临于Master身畔的初始契约盛装。",
            },
            {
                "sub_type": 2,
                "view_idx": f"{char_code}_02",
                "donor_vid": "c573_02",
                "hue_shift_deg": -35.0,
                "sat_scale": 1.14,
                "val_scale": 1.04,
                "desc": f"与Master缔结至高灵魂誓约后绽放极星神辉的S级觉醒礼装。",
            },
            {
                "sub_type": 10,
                "view_idx": f"{char_code}_10",
                "donor_vid": "c576_02",
                "hue_shift_deg": 24.0,
                "sat_scale": 1.12,
                "val_scale": 1.03,
                "costume_idx": 500000 + num_int * 10 + 1,
                "item_idx": 7900000 + num_int,
                "desc": f"只为与Master独处晚宴而换上的月光星纱特别定制礼服。",
            },
        ],
        "spa": {
            "enabled": True,
            "view_idx": f"s{char_code}_01",
            "donor_vid": "sc001_01",
            "hue_shift_deg": -24.0,
            "costume_idx": 300000 + num_int * 10 + 1,
            "bathing_hour": 6,
            "towel_spend_count": 1,
            "desc": f"在魔界秘汤的氤氲热气中卸下防备、脸颊绯红的{name_cn}。",
            "touch_lines": [
                "呀……！Master，温泉水汽把星盘都熏得看不清了，别靠这么近嘛……♡",
                "平日里都在替你记录作战日程，偶尔像这样并肩泡在热汤里，感觉心跳快要停不下来了。",
                "后背……想要你帮我轻轻擦一下？只准这一次哦，绝对不可以告诉莫娜她们！",
                "你看夜空里的那颗主星，在水面的倒影里离我好近……就像现在的Master一样。",
                "泡完温泉之后，来我的书房喝杯热牛奶吧？今晚的私密观测日志，只写给你一个人看♡",
            ],
        },
        "puppet": {
            "enabled": True,
            "item_idx": 11000900 + (num_int % 100),
            "static_vid": f"y{char_code}_10",
            "live2d_vid": f"x{char_code}_10",
            "donor_live2d_vid": "xc051_10",
            "hue_shift_deg": -28.0,
            "grade": 4,
            "skill_1": 33220124,
            "name_cn": f"星记官_{name_cn}人偶",
            "desc": f"凝聚{name_cn}星辰守护之力的精致动态契约人偶，装备后在战斗中与主君同频共鸣。",
        },
        "voice": {
            "donor_prefix": "c573_01",
            "subtitles": {
                "boss_long": f"星盘已锁定胜局——Master，早安！今天也请允许{name_cn}陪伴在你左右♡",
                "boss_short": "星轨晴朗，随时可以出发哦，Master！",
                "ctskill": "星辰流转，听我号令！",
                "death_1": "对不起，Master……星光暂时黯淡了……",
                "death_2": "只要你还在……我一定会再度回到你身边……",
                "drive": "群星倾泻，铭刻只属于主君的胜利——极星天球·永恒誓约！",
                "hit_1": "唔……！",
                "hit_2": "别想越过我的星界防线！",
                "hit_3": "这点冲击，休想伤到Master分毫！",
                "prskill": "星辉加护，绽放吧！",
                "skill": "命运的轨迹，由我改写！",
                "spa": "呼……热腾腾的温泉，连指尖都暖起来了呢♡",
                "startbt": "观测完毕，所有不利于Master的变数都将在此肃清。",
                "story1": "从翻开星象秘典的第一页起，我就一直在寻找你的名字。",
                "story2": "莫娜和丽莎总是笑我一提到你就停不下笔……可你是真的无可替代呀。",
                "story3": "把你的手交给我吧，无论是今夜还是永恒，我都只属于你一人♡",
                "true1": "第一重星印解封——我的视线，已经再也离不开你了。",
                "true2": "第二重星印共鸣——听见了吗？这是只为你而跳动的脉搏。",
                "true3": "最终极星觉醒！Master，请收下我全部的魔力、真名与爱意吧♡",
                "victory": "完美的推演结果！Master，快夸夸我吧~",
            },
        },
        "relations": {
            "links": [
                {"target_idx": 10100001, "backlink": True, "note": "唯一挚爱与誓死守护的契约主君 Master"},
                {"target_idx": 10100002, "backlink": False, "note": "共同辅佐主君起居与夜世界事务的前辈秘书莫娜"},
                {"target_idx": 10100003, "backlink": False, "note": "每晚核对作战日程与战术演算的默契搭档丽莎"},
            ],
            "unit_bond": {
                "idx": 37,
                "name_cn": f"星夜秘书室·{name_cn}特辑",
                "desc": f"当首席星记官{name_cn}与莫娜、丽莎、达菲齐聚Master宅邸，连最棘手的魔王争霸战也变成了温馨甜蜜的夜茶会！",
                "companions": [10100002, 10100003, 10100004],
                "buff_idx": 52020016,
                "reward_gem_1": 300,
                "reward_gem_2": 500,
            },
        },
        "story": {
            "hecate_book_idx": 100900 + (num_int % 100),
            "hecate_group_idx": 4500,
            "book_sort": 1,
            "speaker_key": char_code.upper(),
            "shelf_title": f"星契\\{name_cn}\\专属卷",
            "book_title": f"极星观测录：{name_cn}的誓约",
            "book_subtitle": "Destiny Child Special Bond",
            "book_desc": f"跨越万千星轨降临于Master身畔的首席星记官{name_cn}，与莫娜、丽莎、达菲交织出的三幕互动纯爱羁绊篇章。",
        },
        "gacha_and_grant": {
            "up_pool": {
                "enabled": True,
                "pool_id": num_int,
                "group_idx": 3900 + (num_int % 100),
                "title": f"星轨誓约 · 原创五星【{name_cn}】限定特选UP召唤",
                "banner_mvd": "summon_child_gem_pick_01.mvd",
                "up_rate_pct": 80,
                "five_star_rate": 30,
                "sort_order": 0,
            },
            "grant_nfguids": ["100", "24"],
            "set_as_lobby_leader": True,
            "grant_full_awakening": True,
        },
    }


def _resolve_spec_rel(p_str: Optional[str], base_dir: Path) -> Optional[Path]:
    if not p_str:
        return None
    p = Path(p_str)
    return p if p.is_absolute() else (base_dir / p).resolve()


def validate_spec(spec: Dict[str, Any], client_dir: Path, spec_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Validate spec against client static tables and compute 10-Dimension Involvement Report."""
    sdir = spec_dir or _HERE
    issues: List[str] = []
    warnings: List[str] = []
    cidx = str(spec["character_idx"])
    char_code = str(spec["char_code"])

    char_table = sc.flatten_table(client_dir / "store_char_data.sav")
    already_in_client = cidx in char_table
    if already_in_client:
        warnings.append(f"character_idx {cidx} 已存在于 store_char_data.sav（执行 apply 将幂等覆盖更新）")

    # Verify relation targets exist
    for rel in spec.get("relations", {}).get("links", []):
        t = str(rel.get("target_idx", "0"))
        if t != "0" and t not in char_table:
            issues.append(f"关系网目标角色 target_idx={t} 在 store_char_data.sav 中不存在")

    # Verify unit_bond.idx is contiguous (<= max_existing + 1) because Lua LibraryBadgeManager loops 1..map_length(UNIT_DATA)
    unit_cfg = spec.get("relations", {}).get("unit_bond")
    if isinstance(unit_cfg, dict) and unit_cfg.get("idx"):
        unit_tbl = sc.flatten_table(client_dir / "store_unit_data.sav")
        u_ints = sorted(int(k) for k in unit_tbl.keys() if k.isdigit())
        uidx_int = int(unit_cfg["idx"])
        max_contiguous = 0
        for u_k in u_ints:
            if u_k == max_contiguous + 1:
                max_contiguous = u_k
            elif u_k > max_contiguous + 1:
                break
        if uidx_int > max_contiguous + 1:
            issues.append(
                f"relations.unit_bond.idx={uidx_int} 必须连续（当前最大连续组合ID为 {max_contiguous}，新组合请设为 {max_contiguous + 1}），否则客户端 LibraryBadgeManager 按 1..N 遍历会报 nil！"
            )
    char_asset_dir = client_dir / "asset" / "character"
    for sk in spec.get("skins", []):
        vid = sk["view_idx"]
        donor = sk.get("donor_vid")
        custom_pck = _resolve_spec_rel(sk.get("pck_path"), sdir)
        custom_img = _resolve_spec_rel(sk.get("image_path"), sdir)
        if custom_img and not custom_img.is_file():
            issues.append(f"皮肤 {vid} 指定的立绘图片 image_path 不存在: {custom_img}")
        elif custom_pck and not custom_pck.is_file():
            issues.append(f"皮肤 {vid} 指定的 pck_path 不存在: {custom_pck}")
        elif donor and not custom_img and not (char_asset_dir / f"{donor}.pck").is_file():
            issues.append(f"皮肤 {vid} 指定的 donor_vid 模型包不存在: {donor}.pck")

    spa = spec.get("spa", {})
    if spa.get("enabled"):
        d_spa = spa.get("donor_vid", "sc001_01")
        if not (char_asset_dir / f"{d_spa}.pck").is_file():
            issues.append(f"温泉 donor_vid 模型包不存在: {d_spa}.pck")

    puppet = spec.get("puppet", {})
    if puppet.get("enabled") and puppet.get("donor_live2d_vid"):
        dp = puppet["donor_live2d_vid"]
        if not (char_asset_dir / f"{dp}.pck").is_file():
            warnings.append(f"动态人偶 donor_live2d_vid={dp}.pck 不存在，将退化为静态人偶")

    dimensions = {
        "1_核心战斗与五维属性": bool(spec.get("combat")),
        "2_多形态Live2D皮肤体系": len(spec.get("skins", [])) >= 2,
        "3_全规格头像与必杀切入立绘": True,
        "4_E至S觉醒与12红星点火树": bool(spec.get("combat", {}).get("enable_ignition", True)),
        "5_双语20槽位语音与字幕": len(spec.get("voice", {}).get("subtitles", {})) >= 15,
        "6_双向关系网与多角色羁绊组合": bool(spec.get("relations", {}).get("links")) and bool(spec.get("relations", {}).get("unit_bond")),
        "7_赫卡特图书馆与多分支互动剧场": bool(spec.get("story", {}).get("hecate_book_idx")),
        "8_百鬼夜行与魔界温泉触碰互动": bool(spa.get("enabled")),
        "9_动态人偶与图鉴道具联动": bool(puppet.get("enabled")),
        "10_限定UP召唤池与主界面实机直装": bool(spec.get("gacha_and_grant")),
    }
    score = sum(1 for v in dimensions.values() if v)
    return {
        "ok": len(issues) == 0,
        "character_idx": cidx,
        "char_code": char_code,
        "already_in_client": already_in_client,
        "score": f"{score}/10",
        "dimensions": dimensions,
        "issues": issues,
        "warnings": warnings,
    }


def build_sav_and_sql_plan(spec: Dict[str, Any], client_dir: Path) -> Tuple[Dict[str, Dict[str, Any]], Dict[int, Dict[str, str]], str, str]:
    """Build exact 15-table `store_*.sav` rows, 13-table `locale.pck` rows, and 10-table MySQL `up/down` SQL."""
    cidx = str(spec["character_idx"])
    char_code = str(spec["char_code"])
    num_int = int(char_code[1:]) if char_code[1:].isdigit() else 901
    names = spec["names"]
    cn_name = str(names["cn"])
    kr_name = str(names.get("kr", cn_name))
    combat = spec["combat"]
    attr = int(combat["attribute"])
    role = int(combat["role"])
    grade = int(combat.get("start_grade", 5))
    st = combat["stats"]
    sk = combat["skills"]
    lib_num = str(599990000 + num_int)

    sav_patches: Dict[str, Dict[str, Any]] = {}
    loc_patches: Dict[int, Dict[str, str]] = {idx: {} for idx in ab.LOCALE_INDICES.values()}

    # 1. store_char_data.sav
    sav_patches["store_char_data.sav"] = {
        cidx: {
            "idx": cidx,
            "name": kr_name,
            "attribute": str(attr),
            "role": str(role),
            "start_grade": str(grade),
            "hp": str(st["hp"]),
            "atk": str(st["atk"]),
            "def": str(st["def"]),
            "agi": str(st["agi"]),
            "cri": str(st["cri"]),
            "skill_1": str(sk["leader_buff"]),
            "skill_2": str(sk["auto"]),
            "skill_3": str(sk["tap"]),
            "skill_4": str(sk["slide"]),
            "skill_5": str(sk["drive"]),
            "enable_awaken": "2",
            "awaken_group": "501",
            "ignition_group": "511" if combat.get("enable_ignition", True) else "0",
            "enable_library": lib_num,
            "library_open_date": "0000-00-00 00:00:00",
            "new_tag": "1",
            "buy_arena_coin": "10000",
            "buy_dungeon_coin": "10000",
            "bbs_idx": "1000",
            "peerage": "1",
        }
    }

    # Locale: Biography, Drive skill, Secret Likes/Hates, Archive Tags
    attr_en, _ = ATTR_NAMES.get(attr, ("light", "光"))
    loc_patches[6][cidx] = str(names.get("biography", f"与Master缔结永恒星契的原创天子{cn_name}。"))
    loc_patches[21][cidx] = f"{combat.get('drive_name', '极星天球')}\tsfx_atk_skill_drive_{attr_en}_{char_code}"
    loc_patches[74][f"{char_code}_profile"] = str(
        names.get("profile", names.get("biography", f"与Master缔结永恒星契的原创天子{cn_name}。"))
    )
    loc_patches[74][f"{char_code}_interest"] = str(names.get("interest", "观测Master的星轨"))
    loc_patches[74][f"{char_code}_like"] = str(names.get("like", "与Master独处的时光"))
    loc_patches[74][f"{char_code}_hate"] = str(names.get("hate", "打扰Master休息的敌人"))
    for tag_i, tag_obj in enumerate(names.get("archive_tags", []), start=1):
        loc_patches[61][f"{cidx}_{tag_i}"] = f"{tag_obj['category']}\t{tag_obj['desc']}"

    # 2. store_character_skin_data.sav & store_character_costume_data.sav
    skin_dict: Dict[str, Any] = {}
    costume_entries: Dict[str, Any] = {}
    item_entries: Dict[str, Any] = {}
    skin_vids: List[str] = []

    for sk_item in spec.get("skins", []):
        sub_t = str(sk_item["sub_type"])
        vid = str(sk_item["view_idx"])
        skin_vids.append(vid)
        skin_lib = str(390000 + num_int) if int(sub_t) >= 10 else "0"
        skin_dict[sub_t] = {
            "idx": cidx,
            "type": "0",
            "sub_type": sub_t,
            "view_idx": vid,
            "is_voice": "0",
            "drive_skill_effect": "none",
            "enable_library": skin_lib,
            "library_open_date": "0000-00-00 00:00:00",
        }
        if sub_t == "1":
            t_label = names.get("title_base", f"契约_{cn_name}")
        elif sub_t == "2":
            t_label = names.get("title_awakened", f"觉醒_{cn_name}")
        else:
            t_label = names.get("title_costume", f"华服_{cn_name}")
        loc_patches[12][vid] = f"{t_label}\t{sk_item.get('desc', t_label)}"
        loc_patches[78][vid] = str(names.get("cv", "特邀声优"))

        if int(sub_t) >= 10:
            c_cost_idx = str(sk_item.get("costume_idx", 500000 + num_int * 10 + 1))
            costume_entries[c_cost_idx] = {
                "idx": c_cost_idx,
                "character_idx": cidx,
                "view_idx": vid,
                "name": t_label,
                "sub_type": sub_t,
                "grade": "5",
                "is_voice": "0",
                "price_type": "3",
                "price": "5000",
                "buy_skin_coin": "120",
                "add_mileage": "2000",
                "new_tag": "1",
                "enable_library": str(390000 + num_int),
                "library_open_date": "0000-00-00 00:00:00",
                "period_over": "0",
                "period_library": "0",
            }
            if sk_item.get("item_idx"):
                iidx = str(sk_item["item_idx"])
                item_entries[iidx] = {
                    "idx": iidx,
                    "name": t_label,
                    "view_idx": vid,
                    "grade": "5",
                    "category": "25",
                    "type": "25",
                    "rare_level": "1",
                    "is_stack": "1",
                    "new_tag": "1",
                    "hp": "0", "atk": "0", "def": "0", "cri": "0", "agi": "0",
                    "enhancement": "0", "enhancement_status_idx": "0", "over_limit_status_idx": "0",
                    "ignition_tree_idx": "0", "add_option": "0",
                    "option_1_group_idx": "0", "option_2_group_idx": "0", "option_3_group_idx": "0",
                    "sell_price_type": "3", "sell_price_count": "1000",
                    "buy_spa_coin": "0", "buy_arena_coin": "0", "buy_dungeon_coin": "0",
                    "enable_library": "0", "library_open_date": "0000-00-00 00:00:00",
                }
                loc_patches[75][iidx] = f"{t_label}时装箱\t开启后即可获得{cn_name}专属限定皮肤【{t_label}】。"

    sav_patches["store_character_skin_data.sav"] = {cidx: [skin_dict]}
    if costume_entries:
        sav_patches["store_character_costume_data.sav"] = costume_entries

    # 3. Ignition 12-star skill table
    if combat.get("enable_ignition", True):
        ign_levels: Dict[str, Any] = {}
        for lv in range(1, 13):
            red = (lv + 1) // 2
            ign_levels[str(lv)] = {
                "character_idx": cidx,
                "ignition_level": str(lv),
                "redstar": str(red),
                "skill_1": str(sk["leader_buff"]) if lv == 1 else "0",
                "skill_2": str(sk["auto"]) if lv == 1 else "0",
                "skill_3": str(sk["tap"]) if lv in (1, 4, 11) else "0",
                "skill_4": str(sk["slide"]) if lv in (1, 8, 12) else "0",
                "skill_5": str(sk["drive"]) if lv in (1, 6, 12) else "0",
            }
        sav_patches["store_ignition_character_skill_data.sav"] = {cidx: ign_levels}

    # 4. Spa tables
    spa = spec.get("spa", {})
    spa_vid = "0"
    if spa.get("enabled"):
        spa_vid = str(spa["view_idx"])
        sav_patches["store_character_spa_info_data.sav"] = {
            cidx: {
                "idx": cidx,
                "bathing_hour": str(spa.get("bathing_hour", 6)),
                "is_wisp_only": "0",
                "towel_spend_count": str(spa.get("towel_spend_count", 1)),
            }
        }
        sav_patches["store_character_spa_skin_data.sav"] = {
            cidx: [{"1": {"idx": cidx, "type": "0", "sub_type": "1", "view_idx": spa_vid}}]
        }
        spa_cidx = str(spa.get("costume_idx", 300000 + num_int * 10 + 1))
        sav_patches["store_character_spa_costume_data.sav"] = {
            spa_cidx: {
                "idx": spa_cidx,
                "character_idx": cidx,
                "view_idx": spa_vid,
                "type": "0",
                "sub_type": "1",
                "price_type": "3",
                "price": "5000",
                "buy_skin_coin": "999999",
            }
        }
        loc_patches[12][spa_vid] = f"温泉_{cn_name}\t{spa.get('desc', f'正在享受魔界温泉浴的{cn_name}。')}"
        spa_base = spa_vid.split("_")[0]  # sc901
        for s_i, line_txt in enumerate(spa.get("touch_lines", [])[:5], start=1):
            loc_patches[70][f"{spa_base}_spa_{s_i}"] = str(line_txt)

    # 5. Puppet & Item tables
    puppet = spec.get("puppet", {})
    if puppet.get("enabled"):
        p_iidx = str(puppet["item_idx"])
        p_svid = str(puppet["static_vid"])
        p_lvid = str(puppet.get("live2d_vid", "0"))
        p_name = str(puppet.get("name_cn", f"人偶_{cn_name}"))
        item_entries[p_iidx] = {
            "idx": p_iidx,
            "name": p_name,
            "view_idx": p_svid,
            "grade": str(puppet.get("grade", 4)),
            "category": "101001",
            "type": "101",
            "rare_level": "1",
            "is_stack": "0",
            "new_tag": "1",
            "hp": "0", "atk": "0", "def": "0", "cri": "0", "agi": "0",
            "enhancement": "0", "enhancement_status_idx": "0", "over_limit_status_idx": "0",
            "ignition_tree_idx": "0", "add_option": "0",
            "option_1_group_idx": "0", "option_2_group_idx": "0", "option_3_group_idx": "0",
            "sell_price_type": "301", "sell_price_count": "1000",
            "buy_spa_coin": "0", "buy_arena_coin": "500000", "buy_dungeon_coin": "100000",
            "enable_library": str(4000900 + (num_int % 100)),
            "library_open_date": "0000-00-00 00:00:00",
        }
        sav_patches["store_puppet_data.sav"] = {
            p_iidx: {
                "item_idx": p_iidx,
                "name": p_name,
                "live2d_vid": p_lvid,
                "attribute": str(attr),
                "skill_1": str(puppet.get("skill_1", 33220124)),
                "skill_2": "0",
                "skill_3": "0",
            }
        }
        loc_patches[75][p_iidx] = f"{p_name}\t{puppet.get('desc', f'{cn_name}的专属契约人偶。')}"

    if item_entries:
        sav_patches["store_item_data.sav"] = item_entries

    # 6. Bidirectional Character Relations & Bond Unit
    rels = spec.get("relations", {}).get("links", [])
    r1 = str(rels[0]["target_idx"]) if len(rels) >= 1 else "0"
    r2 = str(rels[1]["target_idx"]) if len(rels) >= 2 else "0"
    r3 = str(rels[2]["target_idx"]) if len(rels) >= 3 else "0"
    rel_patch: Dict[str, Any] = {
        cidx: {
            "character_idx": cidx,
            "relation_1_idx": r1,
            "relation_2_idx": r2,
            "relation_3_idx": r3,
        }
    }
    # Optional bidirectional back-link on target characters that have an empty "0" relation slot
    existing_rels = sc.flatten_table(client_dir / "store_character_relation_data.sav")
    for r_obj in rels:
        if r_obj.get("backlink"):
            t_id = str(r_obj["target_idx"])
            t_row = dict(existing_rels.get(t_id, {"character_idx": t_id, "relation_1_idx": "0", "relation_2_idx": "0", "relation_3_idx": "0"}))
            if cidx not in (t_row.get("relation_1_idx"), t_row.get("relation_2_idx"), t_row.get("relation_3_idx")):
                for slot_k in ("relation_1_idx", "relation_2_idx", "relation_3_idx"):
                    if str(t_row.get(slot_k, "0")) == "0":
                        t_row[slot_k] = cidx
                        rel_patch[t_id] = t_row
                        break
    sav_patches["store_character_relation_data.sav"] = rel_patch

    unit_cfg = spec.get("relations", {}).get("unit_bond")
    if isinstance(unit_cfg, dict) and unit_cfg.get("idx"):
        uidx = str(unit_cfg["idx"])
        comps = [cidx] + [str(x) for x in unit_cfg.get("companions", [])[:4]]
        while len(comps) < 5:
            comps.append("0")
        b_idx = str(unit_cfg.get("buff_idx", 52020016))
        sav_patches["store_unit_data.sav"] = {
            uidx: {
                "1": {
                    "idx": uidx, "sort": "1", "awaken_state": "1", "buff_idx": b_idx,
                    "character_idx_1": comps[0], "character_idx_2": comps[1], "character_idx_3": comps[2],
                    "character_idx_4": comps[3], "character_idx_5": comps[4],
                    "reward_gem": str(unit_cfg.get("reward_gem_1", 300)),
                    "reward_summon_scroll_idx": "2201", "reward_summon_scroll_count": "1",
                },
                "2": {
                    "idx": uidx, "sort": "1", "awaken_state": "2", "buff_idx": b_idx,
                    "character_idx_1": comps[0], "character_idx_2": comps[1], "character_idx_3": comps[2],
                    "character_idx_4": comps[3], "character_idx_5": comps[4],
                    "reward_gem": str(unit_cfg.get("reward_gem_2", 500)),
                    "reward_summon_scroll_idx": "2101", "reward_summon_scroll_count": "1",
                },
            }
        }
        loc_patches[48][uidx] = f"{unit_cfg.get('name_cn', f'{cn_name}羁绊组')}\t{unit_cfg.get('desc', '')}"

    # 7. Hecate's Library Book, Group (Top of 5-star shelf 4500!), and 3 Awakening Stories
    story_cfg = spec.get("story", {})
    if story_cfg.get("hecate_book_idx"):
        b_idx = str(story_cfg["hecate_book_idx"])
        g_idx = str(story_cfg.get("hecate_group_idx", 4500))
        sav_patches["store_hecate_book_data.sav"] = {
            b_idx: {
                "book_idx": b_idx,
                "img_book_cover": "book_cover_affection",
                "img_book_inside": "",
                "img_book_cover_vid": f"{char_code}_01",
                "is_hide_until_unlock": "0",
                "ribbon_type": "1",
                "book_start_date": "2023-01-01 00:00:00",
                "ribbon_end_date": "2030-12-31 23:59:59",
            }
        }
        existing_groups = sc.flatten_table(client_dir / "store_hecate_group_data.sav")
        grp_obj = dict(existing_groups.get(g_idx, {}))
        grp_obj[b_idx] = {
            "book_idx": b_idx,
            "group_idx": g_idx,
            "book_sort": str(story_cfg.get("book_sort", 1)),
        }
        sav_patches["store_hecate_group_data.sav"] = {g_idx: grp_obj}

        ep_titles = [
            f"第1幕 · 星盘契约：与{cn_name}的初遇",
            f"第2幕 · 夜巡茶会：秘书室的秘密速写",
            f"第3幕 · 极星觉醒：只属于主君的终章",
        ]
        custom_eps = story_cfg.get("episodes", [])
        for i_ep, ep_obj in enumerate(custom_eps[:3]):
            if ep_obj.get("title"):
                ep_titles[i_ep] = str(ep_obj["title"])

        stories_obj: Dict[str, Any] = {}
        for s_num, unlock_awk in ((1, "20"), (2, "40"), (3, "60")):
            s_idx = f"{b_idx}00{s_num}"
            stories_obj[s_idx] = {
                "story_idx": s_idx,
                "book_idx": b_idx,
                "story_sort": str(s_num),
                "scenario_json": f"awaken_{cidx}_{s_num}",
                "unlock_type": "91001",
                "unlock_value_1": cidx,
                "unlock_value_2": unlock_awk,
                "unlock_value_3": "0",
                "need_book_idx": "0",
                "need_story_idx": "0",
                "price_type": "3",
                "price_count": "100",
                "story_start_date": "2023-01-01 00:00:00",
            }
            loc_patches[59][s_idx] = f"{ep_titles[s_num - 1]}\t{cn_name}专属互动分支剧情第{s_num}幕"
        sav_patches["store_hecate_story_data.sav"] = {b_idx: stories_obj}

        loc_patches[86][b_idx] = (
            f"{story_cfg.get('shelf_title', cn_name)}\t"
            f"{story_cfg.get('book_title', f'{cn_name}好感物语')}\t"
            f"{story_cfg.get('book_subtitle', '羁绊剧场')}\t"
            f"{story_cfg.get('book_desc', '')}"
        )

    spk_key = str(story_cfg.get("speaker_key", char_code.upper())).upper()
    loc_patches[22][spk_key] = cn_name

    # 8. Voice subtitles (all 20 slots registered under both `cXXX_<slot>` and `cXXX_01_<slot>` / `cXXX_02_<slot>`)
    subs = spec.get("voice", {}).get("subtitles", {})
    for slot in ab.VOICE_20_SLOTS:
        line_val = str(subs.get(slot, f"Master，{cn_name}随时听候你的差遣。"))
        loc_patches[82][f"{char_code}_{slot}"] = line_val
        for svid in skin_vids:
            loc_patches[82][f"{svid}_{slot}"] = line_val

    # 9. Build Comprehensive 10-Table MySQL `server_up.sql` & `server_down.sql`
    up_lines = [
        f"-- Destiny Child Character SDK v2 — Server Migration UP for {cidx} ({char_code} / {cn_name})",
        "SET NAMES utf8mb4;",
        "START TRANSACTION;",
        "",
        "-- 1. Master Character Row (`characters`)",
        f"DELETE FROM `characters` WHERE `idx` = '{sql_esc(cidx)}';",
        (
            "INSERT INTO `characters` (`idx`,`name`,`role`,`start_grade`,`hp`,`cri`,`agi`,`def`,`atk`,"
            "`skill_1`,`skill_2`,`skill_3`,`skill_4`,`skill_5`,`ignition_group`,`enable_awaken`,`awaken_group`,"
            "`enable_library`,`library_open_date`,`attribute`,`new_tag`,`buy_arena_coin`,`buy_dungeon_coin`,`bbs_idx`,`peerage`) VALUES ("
            f"'{sql_esc(cidx)}','{sql_esc(cn_name)}','{role}','{grade}',"
            f"'{st['hp']}','{st['cri']}','{st['agi']}','{st['def']}','{st['atk']}',"
            f"'{sk['leader_buff']}','{sk['auto']}','{sk['tap']}','{sk['slide']}','{sk['drive']}',"
            f"'{'511' if combat.get('enable_ignition', True) else '0'}','2','501',"
            f"'{lib_num}','0000-00-00 00:00:00','{attr}','1','10000','10000','1000','1');"
        ),
        "",
        "-- 2. Character Skins (`character_skin`)",
        f"DELETE FROM `character_skin` WHERE `idx` = '{sql_esc(cidx)}' OR `character_idx` = '{sql_esc(cidx)}';",
    ]
    for sk_item in spec.get("skins", []):
        sub_t = str(sk_item["sub_type"])
        vid = str(sk_item["view_idx"])
        skin_lib = str(390000 + num_int) if int(sub_t) >= 10 else "0"
        up_lines.append(
            "INSERT INTO `character_skin` (`idx`,`sub_type`,`view_idx`,`name`,`type`,`is_voice`,"
            "`drive_skill_effect`,`enable_library`,`library_open_date`,`character_idx`) VALUES ("
            f"'{sql_esc(cidx)}','{sql_esc(sub_t)}','{sql_esc(vid)}','{sql_esc(cn_name)}','0','0','none','{skin_lib}','0000-00-00 00:00:00','{sql_esc(cidx)}');"
        )

    if spa.get("enabled"):
        up_lines.extend([
            "",
            "-- 3. Spa Skin (`character_spa_skin`)",
            f"DELETE FROM `character_spa_skin` WHERE `idx` = '{sql_esc(cidx)}';",
            f"INSERT INTO `character_spa_skin` (`idx`,`view_idx`,`type`,`sub_type`) VALUES ('{sql_esc(cidx)}','{sql_esc(spa_vid)}','0','1');",
        ])

    up_lines.extend([
        "",
        "-- 4. Awakening Template (`character_awakens`)",
        f"DELETE FROM `character_awakens` WHERE `character_idx` = '{sql_esc(cidx)}';",
        (
            "INSERT INTO `character_awakens` (`character_idx`,`main_awaken`,`path_200_awaken`,`path_300_awaken`,"
            "`path_400_awaken`,`path_500_awaken`,`is_open_voice_true3`,`level`,`over_limit`,`ignition_level`) VALUES ("
            f"'{sql_esc(cidx)}','60','22','32','42','52','1','60','6','12');"
        ),
    ])

    if combat.get("enable_ignition", True):
        up_lines.extend([
            "",
            "-- 5. Ignition 12-Star Skill Rows (`ignition_character_skill`)",
            f"DELETE FROM `ignition_character_skill` WHERE `character_idx` = '{sql_esc(cidx)}';",
        ])
        for lv_s, row_i in sav_patches["store_ignition_character_skill_data.sav"][cidx].items():
            up_lines.append(
                "INSERT INTO `ignition_character_skill` (`character_idx`,`ignition_level`,`skill_1`,`skill_2`,`skill_3`,`skill_4`,`skill_5`,`redstar`) VALUES ("
                f"'{sql_esc(cidx)}','{lv_s}','{row_i['skill_1']}','{row_i['skill_2']}','{row_i['skill_3']}','{row_i['skill_4']}','{row_i['skill_5']}','{row_i['redstar']}');"
            )

    if item_entries:
        up_lines.extend(["", "-- 6. Items & Puppet (`item`, `puppet`)"])
        for iidx, irow in item_entries.items():
            up_lines.append(f"DELETE FROM `item` WHERE `idx` = '{sql_esc(iidx)}';")
            cols = [
                "idx", "name", "view_idx", "grade", "category", "enhancement", "enhancement_status_idx",
                "over_limit_status_idx", "type", "rare_level", "hp", "atk", "def", "cri", "agi",
                "ignition_tree_idx", "is_stack", "new_tag", "add_option", "option_1_group_idx",
                "option_2_group_idx", "option_3_group_idx", "sell_price_count", "sell_price_type",
                "buy_spa_coin", "buy_arena_coin", "buy_dungeon_coin", "enable_library", "library_open_date",
            ]
            vals = ",".join(f"'{sql_esc(irow[c])}'" for c in cols)
            up_lines.append(f"INSERT INTO `item` ({','.join('`'+c+'`' for c in cols)}) VALUES ({vals});")

    if puppet.get("enabled"):
        p_iidx = str(puppet["item_idx"])
        prow = sav_patches["store_puppet_data.sav"][p_iidx]
        up_lines.append(f"DELETE FROM `puppet` WHERE `item_idx` = '{sql_esc(p_iidx)}';")
        up_lines.append(
            "INSERT INTO `puppet` (`item_idx`,`name`,`live2d_vid`,`attribute`,`skill_1`,`skill_2`,`skill_3`) VALUES ("
            f"'{sql_esc(p_iidx)}','{sql_esc(prow['name'])}','{sql_esc(prow['live2d_vid'])}','{prow['attribute']}','{prow['skill_1']}','0','0');"
        )

    gacha_grant = spec.get("gacha_and_grant", {})
    up_pool = gacha_grant.get("up_pool", {})
    if up_pool.get("enabled"):
        pid = int(up_pool.get("pool_id", num_int))
        gidx = int(up_pool.get("group_idx", 3901))
        ptitle = sql_esc(up_pool.get("title", f"原创五星【{cn_name}】限定UP召唤"))
        bmvd = sql_esc(up_pool.get("banner_mvd", "summon_child_gem_pick_01.mvd"))
        upr = int(up_pool.get("up_rate_pct", 80))
        fsr = int(up_pool.get("five_star_rate", 30))
        sord = int(up_pool.get("sort_order", 0))
        up_lines.extend([
            "",
            "-- 7. Featured UP Gacha Pool (`dc_gacha_pools`)",
            f"DELETE FROM `dc_gacha_pools` WHERE `pool_id` = {pid};",
            (
                "INSERT INTO `dc_gacha_pools` (`pool_id`,`group_idx`,`title`,`banner_mvd`,`up_char_ids`,`up_rate_pct`,`five_star_rate`,`is_enabled`,`sort_order`) VALUES "
                f"({pid},{gidx},'{ptitle}','{bmvd}','{sql_esc(cidx)}',{upr},{fsr},1,{sord});"
            ),
        ])

    grant_uids = [str(u) for u in gacha_grant.get("grant_nfguids", [])]
    full_awk = bool(gacha_grant.get("grant_full_awakening", True))
    active_view = f"{char_code}_02" if (full_awk and f"{char_code}_02" in skin_vids) else f"{char_code}_01"
    if grant_uids:
        up_lines.extend(["", "-- 8. Grant Character, Archive Awakening & Lobby Showcase to Active Accounts"])
        for nf in grant_uids:
            nf_e = sql_esc(nf)
            up_lines.append(f"DELETE FROM `user_character` WHERE `nfguid` = '{nf_e}' AND `idx` = '{sql_esc(cidx)}';")
            up_lines.append(
                "INSERT INTO `user_character` (`nfguid`,`idx`,`view_idx`,`spa_view_idx`,`grade`,`main_awaken`,"
                "`path_200_awaken`,`path_300_awaken`,`path_400_awaken`,`path_500_awaken`,`awaken_achievement_reward`,"
                "`level`,`attraction_level`,`attraction_exp`,`bathing_hour`,`over_limit`,`exp`,`protect`,"
                "`weapon`,`armor`,`acc_1`,`soul_carta`,`is_open_soul_carta`,`is_open_acc_1`,`is_open_acc_2`,`is_open_acc_3`,"
                "`acc_2`,`acc_3`,`skill_1_level`,`skill_2_level`,`skill_3_level`,`underground_hp_per`,"
                "`is_exploration`,`is_spa_enter`,`is_spa_view_open`) VALUES ("
                f"'{nf_e}','{sql_esc(cidx)}','{sql_esc(active_view)}','{sql_esc(spa_vid)}',"
                f"'{'6' if full_awk else str(grade)}','{'60' if full_awk else '10'}',"
                f"'{'22' if full_awk else '0'}','{'32' if full_awk else '0'}','{'42' if full_awk else '0'}','{'52' if full_awk else '0'}','{'1050102' if full_awk else '0'}',"
                f"'{'60' if full_awk else '1'}','{'100' if full_awk else '1'}','0','0','{'6' if full_awk else '0'}','0','1',"
                f"'0','0','0','0','1','1','0','0','0','0','{'70' if full_awk else '1'}','{'70' if full_awk else '1'}','{'70' if full_awk else '1'}','1000','0','0','1');"
            )
            if gacha_grant.get("set_as_lobby_leader", True):
                up_lines.extend([
                    "SET @new_char_uid := LAST_INSERT_ID();",
                    f"UPDATE `do_login_user` SET `share_char` = CAST(@new_char_uid AS CHAR) WHERE `nfguid` = '{nf_e}';",
                    f"DELETE FROM `user_home_character_slot` WHERE `nfguid` = '{nf_e}';",
                    (
                        "INSERT INTO `user_home_character_slot` (`nfguid`,`home_uid`,`uid`,`user_x`,`user_y`,`zoom_offset_x`,`zoom_offset_y`,`zoom_scale`) "
                        f"VALUES ('{nf_e}',1,CAST(@new_char_uid AS CHAR),0,0,0,0,1);"
                    ),
                    f"UPDATE `user_home_edit_info` SET `uid1` = CAST(@new_char_uid AS CHAR), `uid2` = '0' WHERE `nfguid` = '{nf_e}';",
                ])
            up_lines.append(f"DELETE FROM `user_character_awakens` WHERE `nfguid` = '{nf_e}' AND `character_idx` = '{sql_esc(cidx)}';")
            up_lines.append(
                "INSERT INTO `user_character_awakens` (`character_idx`,`nfguid`,`main_awaken`,`path_200_awaken`,"
                "`path_300_awaken`,`path_400_awaken`,`path_500_awaken`,`is_open_voice_true3`,`level`,`over_limit`,`ignition_level`) VALUES ("
                f"'{sql_esc(cidx)}','{nf_e}','60','22','32','42','52','1','60','6','12');"
            )
            if story_cfg.get("hecate_book_idx") and nf.isdigit():
                b_idx = str(story_cfg["hecate_book_idx"])
                for s_num in (1, 2, 3):
                    p_key = f"{b_idx}_{b_idx}00{s_num}"
                    up_lines.append(
                        f"REPLACE INTO `dc_shop_purchases` (`nfguid`,`shop_type`,`product_id`,`buy_times`,`updated_date`) "
                        f"VALUES ({int(nf)},'hecate_sc','{sql_esc(p_key)}',2,DATE_FORMAT(NOW(),'%Y-%m-%d'));"
                    )

    up_lines.append("")
    up_lines.append("COMMIT;")

    down_lines = [
        f"-- Destiny Child Character SDK v2 — Server Migration DOWN for {cidx} ({char_code})",
        "SET NAMES utf8mb4;",
        "START TRANSACTION;",
        f"UPDATE `do_login_user` u JOIN `user_character` uc ON u.`share_char` = CAST(uc.`uid` AS CHAR) "
        f"SET u.`share_char` = (SELECT CAST(MIN(uc2.`uid`) AS CHAR) FROM `user_character` uc2 WHERE uc2.`nfguid` = u.`nfguid` AND uc2.`idx` <> '{sql_esc(cidx)}') "
        f"WHERE uc.`idx` = '{sql_esc(cidx)}';",
        f"UPDATE `user_home_character_slot` hs JOIN `user_character` uc ON hs.`uid` = CAST(uc.`uid` AS CHAR) "
        f"JOIN `do_login_user` u ON u.`nfguid` = hs.`nfguid` "
        f"SET hs.`uid` = u.`share_char` WHERE uc.`idx` = '{sql_esc(cidx)}';",
        f"UPDATE `user_home_edit_info` he JOIN `user_character` uc ON he.`uid1` = CAST(uc.`uid` AS CHAR) "
        f"JOIN `do_login_user` u ON u.`nfguid` = he.`nfguid` "
        f"SET he.`uid1` = u.`share_char` WHERE uc.`idx` = '{sql_esc(cidx)}';",
        f"DELETE FROM `user_character` WHERE `idx` = '{sql_esc(cidx)}';",
        f"DELETE FROM `user_character_awakens` WHERE `character_idx` = '{sql_esc(cidx)}';",
        f"DELETE FROM `ignition_character_skill` WHERE `character_idx` = '{sql_esc(cidx)}';",
        f"DELETE FROM `character_awakens` WHERE `character_idx` = '{sql_esc(cidx)}';",
        f"DELETE FROM `character_spa_skin` WHERE `idx` = '{sql_esc(cidx)}';",
        f"DELETE FROM `character_skin` WHERE `idx` = '{sql_esc(cidx)}' OR `character_idx` = '{sql_esc(cidx)}';",
        f"DELETE FROM `characters` WHERE `idx` = '{sql_esc(cidx)}';",
    ]
    for iidx in item_entries.keys():
        down_lines.append(f"DELETE FROM `puppet` WHERE `item_idx` = '{sql_esc(iidx)}';")
        down_lines.append(f"DELETE FROM `item` WHERE `idx` = '{sql_esc(iidx)}';")
    if up_pool.get("enabled"):
        down_lines.append(f"DELETE FROM `dc_gacha_pools` WHERE `pool_id` = {int(up_pool.get('pool_id', num_int))};")
    if story_cfg.get("hecate_book_idx"):
        b_idx = str(story_cfg["hecate_book_idx"])
        down_lines.append(f"DELETE FROM `dc_shop_purchases` WHERE `shop_type` = 'hecate_sc' AND `product_id` LIKE '{sql_esc(b_idx)}\\_%';")
    down_lines.append("COMMIT;")

    return sav_patches, loc_patches, "\n".join(up_lines) + "\n", "\n".join(down_lines) + "\n"


def render_relation_markdown(spec: Dict[str, Any], val_report: Dict[str, Any]) -> str:
    cidx = spec["character_idx"]
    code = spec["char_code"]
    cn = spec["names"]["cn"]
    skins = [s["view_idx"] for s in spec.get("skins", [])]
    spa_v = spec.get("spa", {}).get("view_idx", "无")
    pup_v = spec.get("puppet", {}).get("live2d_vid", "无")
    book_id = spec.get("story", {}).get("hecate_book_idx", "无")
    unit_id = spec.get("relations", {}).get("unit_bond", {}).get("idx", "无")
    rels = [str(r["target_idx"]) for r in spec.get("relations", {}).get("links", [])]

    lines = [
        f"# 多参与度天子全链路拓扑报告：{cn} (`{code}` / `{cidx}`)",
        "",
        f"- **多参与度完备度评分**: `{val_report['score']}`",
        f"- **主立绘与皮肤形态**: `{', '.join(skins)}`",
        f"- **温泉形态**: `{spa_v}` | **动态人偶**: `{pup_v}`",
        f"- **赫卡特专属书籍**: `{book_id}`（含 3 幕分支互动剧情） | **天子羁绊组合**: `Unit #{unit_id}`",
        f"- **双向人物关系网连接目标**: `{', '.join(rels)}`",
        "",
        "```mermaid",
        "flowchart TD",
        f'  CORE["{cn} ({code} / {cidx})"]',
        f'  SKINS["多形态 Live2D: {",".join(skins)}"]',
        f'  ICONS["四维图标: 128方头像 / 186x512战斗切入 / 温泉 / 512人偶"]',
        f'  GROW["成长线: E-S满觉醒 + 12红星点火技能树"]',
        f'  VOICE["双语20槽位语音 + 字幕 + CV署名"]',
        f'  REL["双向关系网 ({",".join(rels)}) + 羁绊组合 #{unit_id}"]',
        f'  STORY["赫卡特书架 #{book_id}: 3幕分支好感剧场 + 组合联动剧场"]',
        f'  SPA["魔界温泉 ({spa_v}): 泡澡养成 + 5条触碰台词"]',
        f'  PUP["人偶系统 ({pup_v}): 动态人偶 + 背包图鉴"]',
        f'  SRV["服务端10表 + 限定UP召唤池 + 主界面看板实装"]',
        "  CORE --> SKINS & ICONS & GROW & VOICE & REL & STORY & SPA & PUP & SRV",
        "```",
    ]
    return "\n".join(lines) + "\n"


def build_bundle(spec_path: Path, client_dir: Path, out_dir: Optional[Path] = None) -> Path:
    spec_path = Path(spec_path).resolve()
    sdir = spec_path.parent
    spec = load_spec(spec_path)
    val = validate_spec(spec, client_dir, spec_dir=sdir)
    if not val["ok"]:
        raise RuntimeError(f"Spec 校验失败: {val['issues']}")

    char_code = str(spec["char_code"])
    cidx = str(spec["character_idx"])
    attr = int(spec["combat"]["attribute"])
    accent = ATTR_ACCENT_RGB.get(attr, (88, 128, 212))

    dist_dir = out_dir if out_dir else (_HERE / "dist" / char_code)
    if dist_dir.exists():
        shutil.rmtree(dist_dir)
    overlay_dir = dist_dir / "client_files"
    overlay_dir.mkdir(parents=True, exist_ok=True)

    mi_orig = json.loads((client_dir / "asset" / "character" / "model_info.json").read_text(encoding="utf-8"))
    mi_patch: Dict[str, Any] = {}
    asset_rel_files: List[str] = []

    # 1. Compile all skins (Live2D unpacked + .pck + 128x128 portrait + 186x512 battle portrait)
    skin_vids: List[str] = []
    first_render_rgba = None
    for sk_item in spec.get("skins", []):
        vid = str(sk_item["view_idx"])
        skin_vids.append(vid)
        donor_vid = str(sk_item.get("donor_vid", "c040_01"))
        donor_pck = client_dir / "asset" / "character" / f"{donor_vid}.pck"
        img_p = _resolve_spec_rel(sk_item.get("image_path"), sdir)
        pck_p = _resolve_spec_rel(sk_item.get("pck_path"), sdir)
        if img_p:
            import io as _io
            from PIL import Image
            import al2d_dc21_pipeline as al2d  # type: ignore
            raw_png = img_p.read_bytes()
            h_deg = float(sk_item.get("hue_shift_deg", 0.0)) if int(sk_item.get("sub_type", 1)) >= 10 else 0.0
            if abs(h_deg) >= 0.5:
                raw_png = ab.shift_png_palette(
                    raw_png,
                    hue_shift_deg=h_deg,
                    sat_scale=float(sk_item.get("sat_scale", 1.0)),
                    val_scale=float(sk_item.get("val_scale", 1.0)),
                )
            src_im = Image.open(_io.BytesIO(raw_png)).convert("RGBA")
            rigged_bytes = al2d.build_al2d_dc21_pck_bytes(str(donor_pck), src_im, str(client_dir), is_chibi_puppet=False)
            tmp_pck = dist_dir / f"_rigged_{vid}.pck"
            tmp_pck.write_bytes(rigged_bytes)
            src_pck = tmp_pck
            rgba_override: Optional[Any] = al2d.cutout_clean_rgba(src_im)
        elif pck_p:
            src_pck = pck_p
            rgba_override = None
        else:
            src_pck = donor_pck
            rgba_override = None

        res = ab.unpack_pck_to_live2d_dir(
            src_pck,
            target_vid=vid,
            out_char_dir=overlay_dir / "asset" / "character",
            write_companion_pck=True,
            hue_shift_deg=0.0 if img_p else float(sk_item.get("hue_shift_deg", 0.0)),
            sat_scale=1.0 if img_p else float(sk_item.get("sat_scale", 1.0)),
            val_scale=1.0 if img_p else float(sk_item.get("val_scale", 1.0)),
        )
        if img_p and src_pck.exists():
            src_pck.unlink()
        asset_rel_files.extend(res["files"])

        mi_patch[vid] = sk_item.get("camera") or default_char_camera(
            mi_orig.get("c040_01" if img_p else donor_vid),
            is_custom_art=bool(img_p),
        )

        rgba = rgba_override if rgba_override is not None else ab.render_character_rgba(res["pck_path"])
        if first_render_rgba is None:
            first_render_rgba = rgba

        pfx = ab.pck_shard_prefix(vid)
        sq_rel = f"asset/icon/portrait/{pfx}/{vid}.png"
        bt_rel = f"asset/icon/portrait_battle/{pfx}/{vid}.png"
        (overlay_dir / sq_rel).parent.mkdir(parents=True, exist_ok=True)
        (overlay_dir / bt_rel).parent.mkdir(parents=True, exist_ok=True)
        (overlay_dir / sq_rel).write_bytes(ab.make_square_icon_128(rgba, accent_rgb=accent, is_spa=False))
        (overlay_dir / bt_rel).write_bytes(ab.make_battle_portrait_186x512(rgba, accent_rgb=accent))
        asset_rel_files.extend([sq_rel, bt_rel])

    # 2. Compile Spa Live2D + Spa 128x128 icon
    spa = spec.get("spa", {})
    if spa.get("enabled"):
        svid = str(spa["view_idx"])
        d_spa = str(spa.get("donor_vid", "sc001_01"))
        d_spa_pck = client_dir / "asset" / "character" / f"{d_spa}.pck"
        s_img_p = _resolve_spec_rel(spa.get("image_path"), sdir)
        if s_img_p:
            from PIL import Image
            import al2d_dc21_pipeline as al2d  # type: ignore
            s_src_im = Image.open(s_img_p).convert("RGBA")
            s_rigged = al2d.build_al2d_dc21_pck_bytes(str(d_spa_pck), s_src_im, str(client_dir), is_chibi_puppet=False)
            tmp_spck = dist_dir / f"_rigged_{svid}.pck"
            tmp_spck.write_bytes(s_rigged)
            src_spck = tmp_spck
            s_rgba_override: Optional[Any] = al2d.cutout_clean_rgba(s_src_im)
        else:
            src_spck = d_spa_pck
            s_rgba_override = None

        s_res = ab.unpack_pck_to_live2d_dir(
            src_spck,
            target_vid=svid,
            out_char_dir=overlay_dir / "asset" / "character",
            write_companion_pck=True,
            hue_shift_deg=0.0 if s_img_p else float(spa.get("hue_shift_deg", 0.0)),
            sat_scale=1.0 if s_img_p else float(spa.get("sat_scale", 1.0)),
            val_scale=1.0 if s_img_p else float(spa.get("val_scale", 1.0)),
        )
        if s_img_p and src_spck.exists():
            src_spck.unlink()
        asset_rel_files.extend(s_res["files"])
        mi_patch[svid] = spa.get("camera") or default_spa_camera(mi_orig.get("sc040_01" if s_img_p else d_spa))

        s_rgba = s_rgba_override if s_rgba_override is not None else ab.render_character_rgba(s_res["pck_path"])
        spfx = ab.pck_shard_prefix(svid)
        spa_icon_rel = f"asset/icon/spa/{spfx}/{svid}.png"
        (overlay_dir / spa_icon_rel).parent.mkdir(parents=True, exist_ok=True)
        (overlay_dir / spa_icon_rel).write_bytes(ab.make_square_icon_128(s_rgba, accent_rgb=accent, is_spa=True))
        asset_rel_files.append(spa_icon_rel)

    # 3. Compile Puppet Live2D + 512x512 Puppet Icon
    puppet = spec.get("puppet", {})
    if puppet.get("enabled"):
        yvid = str(puppet["static_vid"])
        lvid = str(puppet.get("live2d_vid", "0"))
        dp_vid = str(puppet.get("donor_live2d_vid", "xc051_10"))
        dp_pck = client_dir / "asset" / "character" / f"{dp_vid}.pck"
        p_rgba = first_render_rgba
        p_img_p = _resolve_spec_rel(puppet.get("image_path"), sdir)
        if lvid != "0" and (p_img_p or dp_pck.is_file()):
            if p_img_p:
                from PIL import Image
                import al2d_dc21_pipeline as al2d  # type: ignore
                p_src_im = Image.open(p_img_p).convert("RGBA")
                p_rigged = al2d.build_al2d_dc21_pck_bytes(str(dp_pck), p_src_im, str(client_dir), is_chibi_puppet=True)
                tmp_ppck = dist_dir / f"_rigged_{lvid}.pck"
                tmp_ppck.write_bytes(p_rigged)
                src_ppck = tmp_ppck
                p_rgba_override: Optional[Any] = al2d.cutout_clean_rgba(p_src_im)
            else:
                src_ppck = dp_pck
                p_rgba_override = None

            p_res = ab.unpack_pck_to_live2d_dir(
                src_ppck,
                target_vid=lvid,
                out_char_dir=overlay_dir / "asset" / "character",
                write_companion_pck=True,
                hue_shift_deg=0.0 if p_img_p else float(puppet.get("hue_shift_deg", 0.0)),
            )
            if p_img_p and src_ppck.exists():
                src_ppck.unlink()
            asset_rel_files.extend(p_res["files"])
            mi_patch[lvid] = default_char_camera(mi_orig.get("c040_01" if p_img_p else dp_vid))
            p_rgba = p_rgba_override if p_rgba_override is not None else ab.render_character_rgba(p_res["pck_path"])

        ypfx = ab.pck_shard_prefix(yvid)
        pup_icon_rel = f"asset/image_puppet/{ypfx}/{yvid}.png"
        (overlay_dir / pup_icon_rel).parent.mkdir(parents=True, exist_ok=True)
        if p_rgba is not None:
            (overlay_dir / pup_icon_rel).write_bytes(ab.make_puppet_icon_512(p_rgba))
            asset_rel_files.append(pup_icon_rel)

    # 4. Compile 20-Slot Bilingual Voice Pack
    v_cfg = spec.get("voice", {})
    custom_vdir = Path(v_cfg["custom_dir"]) if v_cfg.get("custom_dir") else None
    v_files = ab.compile_voice_pack(
        client_dir=client_dir,
        out_root=overlay_dir,
        target_skin_vids=skin_vids,
        char_code=char_code,
        custom_voice_dir=custom_vdir,
        donor_voice_prefix=str(v_cfg.get("donor_prefix", "c573_01")),
    )
    asset_rel_files.extend(v_files)

    # 5. Compile Interactive Awakening & Unit Crossover Scenarios
    scen_files, awaken_patch = ab.build_interactive_scenarios(spec, overlay_dir)
    asset_rel_files.extend(scen_files)

    # 6. Build 15-table SAV patches, 13-table Locale patches, and 10-table Server SQL
    sav_patches, loc_patches, sql_up, sql_down = build_sav_and_sql_plan(spec, client_dir)

    (dist_dir / "sav_patches.json").write_text(json.dumps(sav_patches, ensure_ascii=False, indent=2), encoding="utf-8")
    (dist_dir / "locale_patches.json").write_text(
        json.dumps({str(k): v for k, v in loc_patches.items() if v}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (dist_dir / "model_info_patch.json").write_text(json.dumps(mi_patch, ensure_ascii=False, indent=2), encoding="utf-8")
    (dist_dir / "scenario_list_patch.json").write_text(json.dumps({"awakenDict": awaken_patch}, ensure_ascii=False, indent=2), encoding="utf-8")
    (dist_dir / "server_up.sql").write_text(sql_up, encoding="utf-8")
    (dist_dir / "server_down.sql").write_text(sql_down, encoding="utf-8")
    (dist_dir / "relation_graph.md").write_text(render_relation_markdown(spec, val), encoding="utf-8")

    manifest = {
        "schema": "dc295_bundle_v2",
        "character_idx": cidx,
        "char_code": char_code,
        "name_cn": spec["names"]["cn"],
        "involvement_score": val["score"],
        "sav_tables_count": len(sav_patches),
        "locale_tables_count": sum(1 for v in loc_patches.values() if v),
        "asset_files_count": len(asset_rel_files),
        "asset_files": sorted(set(asset_rel_files)),
    }
    (dist_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"[OK] Built multi-involvement bundle -> {dist_dir}\n"
        f"     Involvement={val['score']} | SAV tables={len(sav_patches)} | "
        f"Locale tables={manifest['locale_tables_count']} | Asset files={len(manifest['asset_files'])}"
    )
    return dist_dir


def apply_to_client(spec_path: Path, client_dir: Path) -> List[str]:
    """Compile bundle and apply all patches & overlay assets to local `client_dir`."""
    spec = load_spec(spec_path)
    char_code = str(spec["char_code"])
    dist_dir = _HERE / "dist" / char_code
    if not (dist_dir / "manifest.json").is_file():
        build_bundle(spec_path, client_dir, dist_dir)

    overlay_dir = dist_dir / "client_files"
    sav_patches: Dict[str, Dict[str, Any]] = json.loads((dist_dir / "sav_patches.json").read_text(encoding="utf-8"))
    loc_raw: Dict[str, Dict[str, str]] = json.loads((dist_dir / "locale_patches.json").read_text(encoding="utf-8"))
    mi_patch: Dict[str, Any] = json.loads((dist_dir / "model_info_patch.json").read_text(encoding="utf-8"))
    scen_patch: Dict[str, Any] = json.loads((dist_dir / "scenario_list_patch.json").read_text(encoding="utf-8"))
    manifest: Dict[str, Any] = json.loads((dist_dir / "manifest.json").read_text(encoding="utf-8"))

    modified_rel: List[str] = []

    # 1. Copy all compiled overlay assets (`asset/**`)
    for rel in manifest["asset_files"]:
        src = overlay_dir / rel
        dst = client_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        modified_rel.append(rel)

    # 2. Patch 15 `store_*.sav` tables via lossless TLV codec
    for sav_fn, entries in sav_patches.items():
        sav_p = client_dir / sav_fn
        if sav_p.is_file():
            sc.upsert_entries(sav_p, entries, make_backup=True)
            modified_rel.append(sav_fn)

    # 3. Patch `locale.pck`
    loc_p = client_dir / "locale.pck"
    ab.patch_locale_pck(loc_p, {int(k): v for k, v in loc_raw.items()}, make_backup=True)
    modified_rel.append("locale.pck")

    # 4. Patch `asset/character/model_info.json`
    mi_p = client_dir / "asset" / "character" / "model_info.json"
    sc.ensure_backup(mi_p)
    mi_obj = json.loads(mi_p.read_text(encoding="utf-8"))
    mi_obj.update(mi_patch)
    mi_p.write_text(json.dumps(mi_obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    modified_rel.append("asset/character/model_info.json")

    # 5. Patch `asset/scenario/scenario_list.json` & enable loose scenario fallback in `pack.pck`
    sl_p = client_dir / "asset" / "scenario" / "scenario_list.json"
    sc.ensure_backup(sl_p)
    sl_obj = json.loads(sl_p.read_text(encoding="utf-8"))
    sl_obj.setdefault("awakenDict", {}).update(scen_patch.get("awakenDict", {}))
    sl_p.write_text(json.dumps(sl_obj, ensure_ascii=False, indent=2), encoding="utf-8")
    modified_rel.append("asset/scenario/scenario_list.json")

    if ab.patch_pack_pck_ext_scenario(client_dir / "pack.pck", make_backup=True):
        modified_rel.append("pack.pck")

    all_mod = sorted(set(modified_rel))
    (dist_dir / "deployed_manifest.json").write_text(
        json.dumps({"modified_files": all_mod, "added_assets": manifest["asset_files"]}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"[OK] Applied {len(all_mod)} files to local client: {client_dir}")
    return all_mod


def push_to_mumu(
    client_dir: Path,
    rel_files: List[str],
    adb_exe: Path,
    device: str = "127.0.0.1:16384",
    restart_game: bool = True,
) -> None:
    """Tar-stream delta files over ADB to MuMu 12 and optionally restart Destiny Child."""
    if not adb_exe.is_file():
        raise FileNotFoundError(f"ADB executable not found: {adb_exe}")
    subprocess.run([str(adb_exe), "connect", device], capture_output=True, timeout=10)

    with tempfile.NamedTemporaryFile(prefix="dc_childsdk_", suffix=".tar", delete=False) as tf_tmp:
        tar_path = Path(tf_tmp.name)
    mumu_pack_tmp: Optional[Path] = None

    try:
        # Patch MuMu's live OTA pack.pck in-place so we never downgrade its [DC-OTA] pack_tag
        with tempfile.NamedTemporaryFile(prefix="dc_mumu_pack_", suffix=".pck", delete=False) as pf_tmp:
            mumu_pack_tmp = Path(pf_tmp.name)
        r_pull = subprocess.run(
            [str(adb_exe), "-s", device, "pull", f"{ANDROID_FILES_DIR}/pack.pck", str(mumu_pack_tmp)],
            capture_output=True,
            timeout=30,
        )
        include_mumu_pack = False
        if r_pull.returncode == 0 and mumu_pack_tmp.is_file() and mumu_pack_tmp.stat().st_size > 100000:
            include_mumu_pack = ab.patch_pack_pck_ext_scenario(mumu_pack_tmp, make_backup=False)

        with tarfile.open(tar_path, "w") as tf:
            for rel in rel_files:
                norm_rel = rel.replace("\\", "/")
                if norm_rel == "pack.pck":
                    continue
                lp = client_dir / rel.replace("/", os.sep)
                if lp.is_file():
                    tf.add(str(lp), arcname=norm_rel)
            if include_mumu_pack and mumu_pack_tmp is not None:
                tf.add(str(mumu_pack_tmp), arcname="pack.pck")
        r_push = subprocess.run(
            [str(adb_exe), "-s", device, "push", str(tar_path), "/data/local/tmp/_childsdk_sync.tar"],
            capture_output=True,
            timeout=60,
        )
        if r_push.returncode != 0:
            raise RuntimeError(f"ADB push failed: {r_push.stderr.decode('utf-8', 'ignore')}")

        extract_cmd = (
            f"UID=$(dumpsys package {GAME_PACKAGE} | grep -o 'userId=[0-9]*' | head -n1 | cut -d= -f2); "
            f"mkdir -p {ANDROID_FILES_DIR} && "
            f"cd {ANDROID_FILES_DIR} && "
            f"tar -tf /data/local/tmp/_childsdk_sync.tar | xargs rm -rf 2>/dev/null || true; "
            f"tar --no-same-owner -xf /data/local/tmp/_childsdk_sync.tar -C {ANDROID_FILES_DIR} && "
            f"([ -n \"$UID\" ] && chown -R \"$UID:ext_data_rw\" {ANDROID_FILES_DIR}/asset {ANDROID_FILES_DIR}/*.sav {ANDROID_FILES_DIR}/*.pck 2>/dev/null || true) && "
            f"rm -f /data/local/tmp/_childsdk_sync.tar"
        )
        r_ext = subprocess.run([str(adb_exe), "-s", device, "shell", "su", "0", "sh"], input=(extract_cmd + "\n").encode("utf-8"), capture_output=True, timeout=60)
        if r_ext.returncode != 0:
            r_ext = subprocess.run([str(adb_exe), "-s", device, "shell", extract_cmd], capture_output=True, timeout=60)
        if r_ext.returncode != 0:
            raise RuntimeError(f"ADB tar extract failed: {r_ext.stderr.decode('utf-8', 'ignore')}")
    finally:
        if tar_path.exists():
            tar_path.unlink()
        if mumu_pack_tmp is not None and mumu_pack_tmp.exists():
            mumu_pack_tmp.unlink()

    if restart_game:
        subprocess.run([str(adb_exe), "-s", device, "shell", f"am force-stop {GAME_PACKAGE}"], capture_output=True, timeout=10)
        subprocess.run(
            [str(adb_exe), "-s", device, "shell", f"monkey -p {GAME_PACKAGE} -c android.intent.category.LAUNCHER 1"],
            capture_output=True,
            timeout=10,
        )
    print(f"[OK] Synced {len(rel_files)} files to MuMu ({device}){' and restarted game' if restart_game else ''}.")


def run_server_sql_ssh(sql_path: Path, ssh_host: str, ssh_key: Optional[str], mysql_container: str = "dc-mysql") -> None:
    sql_text = sql_path.read_text(encoding="utf-8")
    bash_cmd = (
        f"sudo docker exec -i {mysql_container} sh -c "
        "'exec mysql -uroot -p\"$MYSQL_ROOT_PASSWORD\" --default-character-set=utf8mb4 -D destinychild' <<'EOSQL'\n"
        f"{sql_text}\n"
        "EOSQL\n"
    )
    ssh_cmd = ["ssh", "-o", "StrictHostKeyChecking=no"]
    if ssh_key:
        ssh_cmd.extend(["-i", ssh_key])
    ssh_cmd.extend([ssh_host, "bash -s"])
    r = subprocess.run(ssh_cmd, input=bash_cmd.encode("utf-8"), capture_output=True, timeout=45)
    if r.returncode != 0:
        raise RuntimeError(f"Server MySQL execution failed:\n{r.stderr.decode('utf-8', 'replace')}")
    print(f"[OK] Executed {sql_path.name} on remote MySQL ({ssh_host} / {mysql_container}).")


def rollback_character(
    spec_path: Path,
    client_dir: Path,
    do_mumu: bool = False,
    adb_exe: Optional[Path] = None,
    device: str = "127.0.0.1:16384",
    ssh_host: Optional[str] = None,
    ssh_key: Optional[str] = None,
) -> None:
    spec = load_spec(spec_path)
    char_code = str(spec["char_code"])
    cidx = str(spec["character_idx"])
    dist_dir = _HERE / "dist" / char_code

    sav_patches: Dict[str, Dict[str, Any]] = json.loads((dist_dir / "sav_patches.json").read_text(encoding="utf-8"))
    loc_raw: Dict[str, Dict[str, str]] = json.loads((dist_dir / "locale_patches.json").read_text(encoding="utf-8"))
    mi_patch: Dict[str, Any] = json.loads((dist_dir / "model_info_patch.json").read_text(encoding="utf-8"))
    manifest: Dict[str, Any] = json.loads((dist_dir / "manifest.json").read_text(encoding="utf-8"))

    resync_list: List[str] = []
    # 1. Remove SAV rows (or restore group entry cleanly)
    for sav_fn, entries in sav_patches.items():
        sav_p = client_dir / sav_fn
        if not sav_p.is_file():
            continue
        if sav_fn == "store_hecate_group_data.sav":
            b_idx = str(spec.get("story", {}).get("hecate_book_idx", ""))
            g_idx = str(spec.get("story", {}).get("hecate_group_idx", "4500"))
            grp_tbl = sc.flatten_table(sav_p)
            if g_idx in grp_tbl and isinstance(grp_tbl[g_idx], dict) and b_idx in grp_tbl[g_idx]:
                del grp_tbl[g_idx][b_idx]
                sc.upsert_entries(sav_p, {g_idx: grp_tbl[g_idx]}, make_backup=False)
        else:
            # For relation backlinks, only delete `cidx` and clear backlink slots pointing to `cidx`
            if sav_fn == "store_character_relation_data.sav":
                sc.delete_entries(sav_p, [cidx])
                rel_tbl = sc.flatten_table(sav_p)
                for rk, rv in rel_tbl.items():
                    if isinstance(rv, dict):
                        changed = False
                        for sk_f in ("relation_1_idx", "relation_2_idx", "relation_3_idx"):
                            if str(rv.get(sk_f)) == cidx:
                                rv[sk_f] = "0"
                                changed = True
                        if changed:
                            sc.upsert_entries(sav_p, {rk: rv}, make_backup=False)
            else:
                sc.delete_entries(sav_p, entries.keys())
        resync_list.append(sav_fn)

    # 2. Remove locale keys
    ab.remove_locale_keys(client_dir / "locale.pck", {int(k): v.keys() for k, v in loc_raw.items()})
    resync_list.append("locale.pck")

    # 3. Remove model_info keys & scenario_list awakenDict entry
    mi_p = client_dir / "asset" / "character" / "model_info.json"
    mi_obj = json.loads(mi_p.read_text(encoding="utf-8"))
    for k in mi_patch.keys():
        mi_obj.pop(k, None)
    mi_p.write_text(json.dumps(mi_obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    resync_list.append("asset/character/model_info.json")

    sl_p = client_dir / "asset" / "scenario" / "scenario_list.json"
    sl_obj = json.loads(sl_p.read_text(encoding="utf-8"))
    sl_obj.get("awakenDict", {}).pop(cidx, None)
    sl_p.write_text(json.dumps(sl_obj, ensure_ascii=False, indent=2), encoding="utf-8")
    resync_list.append("asset/scenario/scenario_list.json")

    # 4. Remove added asset files locally
    for rel in manifest.get("asset_files", []):
        fp = client_dir / rel
        if fp.is_file():
            fp.unlink()

    if do_mumu and adb_exe:
        push_to_mumu(client_dir, resync_list, adb_exe=adb_exe, device=device, restart_game=True)

    if ssh_host and (dist_dir / "server_down.sql").is_file():
        run_server_sql_ssh(dist_dir / "server_down.sql", ssh_host=ssh_host, ssh_key=ssh_key)

    print(f"[OK] Rolled back character {char_code} ({cidx}).")


def main() -> None:
    ap = argparse.ArgumentParser(description="Destiny Child v2.9.5 Multi-Involvement Character SDK v2")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Scaffold a 10-dimension multi-involvement character spec JSON")
    p_init.add_argument("char_code", help="Character code prefix, e.g. c901")
    p_init.add_argument("--idx", type=int, default=10200901, help="Unique character_idx, e.g. 10200901")
    p_init.add_argument("--name", default="阿斯特蕾亚", help="Chinese character name")
    p_init.add_argument("--attr", type=int, default=4, choices=[1, 2, 3, 4, 5], help="1=水 2=火 3=木 4=光 5=暗")
    p_init.add_argument("--role", type=int, default=4, choices=[1, 2, 3, 4, 5], help="1=攻 2=防 3=妨 4=辅 5=恢")
    p_init.add_argument("--out", help="Output JSON spec path")

    p_val = sub.add_parser("validate", help="Validate spec & print 10-Dimension Involvement Scorecard")
    p_val.add_argument("spec", help="Path to character spec JSON")
    p_val.add_argument("--client-dir", default=DEFAULT_CLIENT_DIR)

    p_bld = sub.add_parser("build", help="Compile all Live2D, icons, voices, stories, SAV patches & SQL")
    p_bld.add_argument("spec", help="Path to character spec JSON")
    p_bld.add_argument("--client-dir", default=DEFAULT_CLIENT_DIR)
    p_bld.add_argument("--out", help="Custom output dist directory")

    p_app = sub.add_parser("apply", help="Build and apply character into local client files (with backups)")
    p_app.add_argument("spec", help="Path to character spec JSON")
    p_app.add_argument("--client-dir", default=DEFAULT_CLIENT_DIR)

    p_mumu = sub.add_parser("deploy-mumu", help="Apply locally and sync delta over ADB to MuMu 12")
    p_mumu.add_argument("spec", help="Path to character spec JSON")
    p_mumu.add_argument("--client-dir", default=DEFAULT_CLIENT_DIR)
    p_mumu.add_argument("--adb", default=DEFAULT_ADB_EXE)
    p_mumu.add_argument("--device", default="127.0.0.1:16384")
    p_mumu.add_argument("--no-restart", action="store_true")

    p_srv = sub.add_parser("deploy-server", help="Execute compiled 10-table server_up.sql over SSH")
    p_srv.add_argument("spec", help="Path to character spec JSON")
    p_srv.add_argument("--ssh-host", default=os.environ.get("DC_SSH_HOST", ""), required=not bool(os.environ.get("DC_SSH_HOST")))
    p_srv.add_argument("--ssh-key", default=os.environ.get("DC_SSH_KEY", ""))
    p_srv.add_argument("--mysql-container", default="dc-mysql")

    p_rb = sub.add_parser("rollback", help="Cleanly remove injected character from client, MuMu, and/or server")
    p_rb.add_argument("spec", help="Path to character spec JSON")
    p_rb.add_argument("--client-dir", default=DEFAULT_CLIENT_DIR)
    p_rb.add_argument("--mumu", action="store_true")
    p_rb.add_argument("--adb", default=DEFAULT_ADB_EXE)
    p_rb.add_argument("--device", default="127.0.0.1:16384")
    p_rb.add_argument("--ssh-host", default=os.environ.get("DC_SSH_HOST", ""))
    p_rb.add_argument("--ssh-key", default=os.environ.get("DC_SSH_KEY", ""))

    args = ap.parse_args()

    if args.cmd == "init":
        spec_obj = make_template_spec(args.char_code, args.idx, args.name, attr=args.attr, role=args.role)
        out_p = Path(args.out) if args.out else (_HERE / f"{args.char_code}_{args.name}.json")
        out_p.write_text(json.dumps(spec_obj, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[OK] Wrote 10-dimension template spec -> {out_p}")
    elif args.cmd == "validate":
        sp_p = Path(args.spec).resolve()
        rep = validate_spec(load_spec(sp_p), Path(args.client_dir), spec_dir=sp_p.parent)
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        sys.exit(0 if rep["ok"] else 1)
    elif args.cmd == "build":
        build_bundle(Path(args.spec), Path(args.client_dir), Path(args.out) if args.out else None)
    elif args.cmd == "apply":
        apply_to_client(Path(args.spec), Path(args.client_dir))
    elif args.cmd == "deploy-mumu":
        rel_mod = apply_to_client(Path(args.spec), Path(args.client_dir))
        push_to_mumu(
            Path(args.client_dir),
            rel_mod,
            adb_exe=Path(args.adb),
            device=args.device,
            restart_game=not args.no_restart,
        )
    elif args.cmd == "deploy-server":
        sp = load_spec(Path(args.spec))
        dist_dir = _HERE / "dist" / str(sp["char_code"])
        if not (dist_dir / "server_up.sql").is_file():
            build_bundle(Path(args.spec), Path(DEFAULT_CLIENT_DIR), dist_dir)
        run_server_sql_ssh(
            dist_dir / "server_up.sql",
            ssh_host=args.ssh_host,
            ssh_key=args.ssh_key or None,
            mysql_container=args.mysql_container,
        )
    elif args.cmd == "rollback":
        rollback_character(
            Path(args.spec),
            Path(args.client_dir),
            do_mumu=args.mumu,
            adb_exe=Path(args.adb) if args.mumu else None,
            device=args.device,
            ssh_host=args.ssh_host or None,
            ssh_key=args.ssh_key or None,
        )


if __name__ == "__main__":
    main()
