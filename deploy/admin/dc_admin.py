#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import datetime
import hashlib
import json
import os
import random
import re
import shlex
import subprocess
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pymysql
import yaml

PORT = int(os.environ.get("DC_ADMIN_PORT", "8888"))
PUBLIC_MODE = os.environ.get("DC_PUBLIC_MODE", "1") == "1"
R2_PUBLIC_BASE = os.environ.get("DC_R2_PUBLIC_BASE", "https://res.example.com").rstrip("/")
SERVER_DIR = os.environ.get("DC_SERVER_DIR", "/app")
ADMIN_DIR = os.path.join(SERVER_DIR, "admin")
STATIC_DIR = os.path.join(ADMIN_DIR, "static")
DATAPACK_DIR = os.path.join(SERVER_DIR, "datapack")
BACKUP_DIR = os.path.join(SERVER_DIR, "backups")
YAML_PATH = os.path.join(SERVER_DIR, "application.yaml")
CN_NAMES_PATH = os.path.join(ADMIN_DIR, "child_cn_names.json")

DB_CFG = {
    "host": os.environ.get("DC_DB_HOST", "dc-mysql"),
    "port": int(os.environ.get("DC_DB_PORT", "3306")),
    "user": os.environ.get("DC_DB_USER", "root"),
    "password": os.environ.get("DC_DB_PASS", "changeme"),
    "database": os.environ.get("DC_DB_NAME", "destinychild"),
    "charset": "utf8mb4",
    "cursorclass": pymysql.cursors.DictCursor,
    "autocommit": True,
}

RAID_SEASONS = [
    (0, "第0期 · 老圣诞刀 (Krampus)"),
    (1, "第1期 · 光高达 (Cleopatra前期/光机甲)"),
    (2, "第2期 · 巴里 (Bari)"),
    (3, "第3期 · 蛇萝 (Rita/Apep)"),
    (4, "第4期 · 排球 (泳装达比/夏活)"),
    (5, "第5期 · 摩根 (Morgan)"),
    (6, "第6期 · 亚里亚 (Aria)"),
    (7, "第7期 · 妮可 (Nicole)"),
    (8, "第8期 · 艳后 (Cleopatra)"),
    (9, "第9期 · 火护士 (Demeter)"),
    (10, "第10期 · 狗姐 (Frej/Neptune联动)"),
    (11, "第11期 · 暗达比 (Altered Davi)"),
    (12, "第12期 · 毒奶 (Isolde)"),
    (13, "第13期 · 该隐 (Cain)"),
    (14, "第14期 · 比利 (Billy)"),
    (15, "第15期 · 木凯瑟琳 (Catherine)"),
    (16, "第16期 · 锤子奶 (Pomona/Hildr)"),
    (17, "第17期 · 光赛瑟 (Seth)"),
    (18, "第18期 · 水猫刀 (Neamhain)"),
    (19, "第19期 · 阿罗汉 (Arhat)"),
    (20, "第20期 · 罗密欧 (Romeo)"),
    (21, "第21期 · 卡拉特里 (Kalaratri)"),
    (22, "第22期 · 尤诺 (Juno)"),
    (23, "第23期 · 水白斩鸡 (Virupa)"),
    (24, "第24期 · 铁匠 (Hephaestus)"),
    (25, "第25期 · 木修女 (Miriam)"),
    (26, "第26期 · 卡杜修斯 (Caduceus)"),
    (27, "第27期 · 洛基 (Loki)"),
    (28, "第28期 · 水机车 (Kubaba)"),
    (29, "第29期 · 暗赛瑟 (Dark Seth)"),
    (30, "第30期 · 猛火姐 (Bradamante)"),
    (31, "第31期 · 吸血鬼 (Strigoy)"),
    (32, "第32期 · 光修女 (クララ/光修女)"),
    (33, "第33期 · 易希米 (Ishimi)"),
    (34, "第34期 · 假达比 (Mitra/伪达比)"),
    (35, "第35期 · 拉尼 (Rani)"),
    (36, "第36期 · 易希米复刻 (Ishimi II)"),
    (37, "第37期 · 暗骷髅 (Boreas)"),
    (38, "第38期 · 贝利亚 (Belial)"),
    (39, "第39期 · 海葵 (Anemone)"),
    (40, "第40期 · 老板娘 (Master)"),
    (41, "第41期 · 拉拉 (Lala)"),
    (42, "第42期 · 猪皇 (Erysichthon)"),
    (43, "第43期 · 鲁佛斯 (Rufus)"),
    (44, "第44期 · 嫦娥 (Chang'e)"),
    (45, "第45期 · 光裙 (光礼服)"),
    (46, "第46期 · 娜迦 (Naga)"),
    (47, "第47期 · 执事 (Butler)"),
    (48, "第48期 · 鲸鱼 (Renard/虎鲸)"),
    (49, "第49期 · 木修女II (Miriam)"),
    (50, "第50期 · 薇薇安 (Vivian)"),
    (51, "第51期 · 月月 (Yueyue)"),
    (52, "第52期 · 火狐狸刀 (Tamamo)"),
    (53, "第53期 · 怀旧鲁佛斯 (Encore Rufus)"),
    (54, "第54期 · 怀旧海葵 (Encore Anemone)"),
    (55, "第55期 · 怀旧猪皇 (Encore Erysichthon)"),
    (56, "第56期 · 怀旧贝利亚 (Encore Belial)"),
]

WORLD_SEASONS = [
    (1, "第1期 · 暗狗姐"),
    (2, "第2期 · 木南瓜"),
    (3, "第3期 · 暗魔方"),
    (4, "第4期 · 光史莱姆王"),
    (5, "第5期 · 沙洛美"),
    (6, "第6期 · 火狐狸"),
    (7, "第7期 · 千叶"),
    (8, "第8期 · 大木乃伊"),
    (9, "第9期 · 塔老板"),
    (10, "第10期 · 波拉"),
    (11, "第11期 · 暗魅魔"),
    (12, "第12期 · 火盾"),
    (13, "第13期 · 火奶"),
    (14, "第14期 · 霞 (DOA)"),
    (15, "第15期 · 善雅"),
    (16, "第16期 · 新玛斯"),
    (17, "第17期 · 内普斯"),
    (18, "第18期 · 怀特"),
    (19, "第19期 · 独角兽"),
    (20, "第20期 · 光巴里"),
    (21, "第21期 · 福尔基斯"),
    (22, "第22期 · 木狗奶"),
    (23, "第23期 · 红莲"),
    (24, "第24期 · 萨尼"),
    (25, "第25期 · 水妮可"),
    (26, "第26期 · 木修女"),
    (27, "第27期 · 火剪刀"),
    (28, "第28期 · 珍妮"),
    (29, "第29期 · 蛾子"),
    (30, "第30期 · 索尔"),
    (31, "第31期 · 电话姬"),
    (32, "第32期 · 蒂瓦兹"),
    (33, "第33期 · 小圆"),
    (34, "第34期 · 琵琶"),
    (35, "第35期 · 新独角兽"),
    (36, "第36期 · 火狐狸 (复刻)"),
    (37, "第37期 · 水妮可 (复刻)"),
    (38, "第38期 · 内普斯 (终期)"),
]

BOT_NAME_POOL = [
    "星穹契约·绯月", "纯白之翼·艾莉", "夜樱咏叹调", "微醺莫娜酱", "凛冬白蔷薇",
    "月下嫦娥仙子", "绯红女武神", "琉璃梦境", "深海人鱼姬", "甜心达比酱",
    "丽莎的优等生", "极光蝴蝶", "暗夜魅影·零", "蔷薇十字星", "蜜桃苏打水",
    "星屑旅人", "白银圣女", "幻月魔女", "天鹅绒之吻", "冰晶芙蕾雅",
    "炽天使之歌", "紫罗兰永恒", "猫耳执事娘", "暮光星灵", "樱吹雪之恋",
    "金丝雀之梦", "迷途小魅魔", "银河铁道少女", "泡沫夏恋", "雪见樱华",
    "苍蓝星轨", "黑天鹅芭蕾", "香草可丽饼", "梦境守望者", "琉星花火",
    "红茶爱丽丝", "霜月神乐", "露娜的祈愿", "翡翠森林曲", "琥珀色黄昏",
    "群星的眷属", "海风轻拂", "月光奏鸣曲", "草莓千层酥", "铃兰花嫁",
    "初雪星愿", "奈亚子酱", "微光萤火", "薄荷猫薄荷", "天命候补生A"
]

ATTR_MAP = {"1": "水", "2": "火", "3": "木", "4": "光", "5": "暗"}
ROLE_MAP = {"1": "攻击型", "2": "防御型", "3": "妨碍型", "4": "辅助型", "5": "恢复型", "6": "素材", "7": "强化怪", "9": "进化素材"}

os.makedirs(BACKUP_DIR, exist_ok=True)
os.makedirs(STATIC_DIR, exist_ok=True)
os.makedirs(DATAPACK_DIR, exist_ok=True)

CN_NAMES = {}
if os.path.exists(CN_NAMES_PATH):
    with open(CN_NAMES_PATH, "r", encoding="utf-8") as f:
        CN_NAMES = json.load(f)

CHILD_CATALOG = []
CHILD_BY_IDX = {}


def get_db(autocommit=None):
    cfg = dict(DB_CFG)
    if autocommit is not None:
        cfg["autocommit"] = bool(autocommit)
    return pymysql.connect(**cfg)


def ensure_schema_pks(cur=None):
    """Ensure per-user tables include nfguid in their PRIMARY KEY (survives old backup_init.sql restores)."""
    targets = [
        ("user_party", ("nfguid", "idx")),
        ("user_world_boss_party", ("nfguid", "idx")),
        ("user_chapter_boss_party", ("nfguid", "idx")),
        ("user_spa_enter_child", ("nfguid", "indexId", "slot")),
        ("user_spa_child_decoration", ("nfguid", "indexId", "slot")),
    ]
    own_conn = None
    try:
        if cur is None:
            own_conn = get_db()
            cur = own_conn.cursor()
        for tbl, cols in targets:
            cur.execute(
                "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.STATISTICS "
                "WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s AND INDEX_NAME='PRIMARY' ORDER BY SEQ_IN_INDEX",
                (DB_CFG["database"], tbl),
            )
            cur_cols = [r["COLUMN_NAME"] for r in cur.fetchall()]
            if not cur_cols or "nfguid" not in cur_cols:
                pk_sql = ", ".join(f"`{c}`" for c in cols)
                try:
                    if cur_cols:
                        cur.execute(f"ALTER TABLE `{tbl}` DROP PRIMARY KEY, ADD PRIMARY KEY ({pk_sql})")
                    else:
                        cur.execute(f"ALTER TABLE `{tbl}` ADD PRIMARY KEY ({pk_sql})")
                except Exception as ex:
                    print(f"[ensure_schema_pks] warn on {tbl}: {ex}")
        cur.execute("""
            CREATE TABLE IF NOT EXISTS dc_friends (
                nfguid INT NOT NULL,
                friend_nfguid VARCHAR(32) NOT NULL,
                state INT NOT NULL DEFAULT 1,
                mate_point INT NOT NULL DEFAULT 10,
                receive_ts BIGINT NOT NULL DEFAULT 0,
                enable_send_ts BIGINT NOT NULL DEFAULT 0,
                enable_pve_ts BIGINT NOT NULL DEFAULT 0,
                is_battle TINYINT NOT NULL DEFAULT 0,
                win INT NOT NULL DEFAULT 0,
                lose INT NOT NULL DEFAULT 0,
                PRIMARY KEY (nfguid, friend_nfguid)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS dc_world_boss_state (
                season_idx INT PRIMARY KEY,
                encounter_idx INT NOT NULL DEFAULT 1,
                cycle INT NOT NULL DEFAULT 1,
                one_max_hp BIGINT NOT NULL DEFAULT 5000000,
                remain_cur_hp BIGINT NOT NULL DEFAULT 5000000,
                max_phase INT NOT NULL DEFAULT 20,
                cur_phase INT NOT NULL DEFAULT 20,
                join_count INT NOT NULL DEFAULT 12,
                sim_enabled TINYINT NOT NULL DEFAULT 1,
                sim_interval_sec INT NOT NULL DEFAULT 45,
                sim_min_dmg BIGINT NOT NULL DEFAULT 900000,
                sim_max_dmg BIGINT NOT NULL DEFAULT 2800000,
                last_sim_ts BIGINT NOT NULL DEFAULT 0,
                create_ts BIGINT NOT NULL DEFAULT 0,
                update_ts BIGINT NOT NULL DEFAULT 0
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS dc_lobby_ai_config (
                id INT PRIMARY KEY,
                enabled TINYINT NOT NULL DEFAULT 0,
                api_base VARCHAR(255) NOT NULL DEFAULT 'https://api.openai.com/v1',
                api_key VARCHAR(512) NOT NULL DEFAULT '',
                model VARCHAR(128) NOT NULL DEFAULT 'gpt-4o-mini',
                idle_sec INT NOT NULL DEFAULT 45,
                persona TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)
        cur.execute(
            "INSERT IGNORE INTO dc_lobby_ai_config (id, enabled, api_base, api_key, model, idle_sec, persona) "
            "VALUES (1, 0, 'https://api.openai.com/v1', '', 'gpt-4o-mini', 45, %s)",
            ("始终称呼玩家为“Master”，保持天命之子纯爱、贴心且富有角色独特个性的口吻，每次只说1~2句自然中文短台词。",),
        )
    finally:
        if own_conn is not None:
            own_conn.close()


def sha256_pw(pw: str) -> str:
    return hashlib.sha256((pw or "123456").encode("utf-8")).hexdigest()


def load_catalog():
    global CHILD_CATALOG, CHILD_BY_IDX
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT idx, name, role, start_grade, attribute, enable_library, enable_awaken, awaken_group FROM characters WHERE enable_library != '0'")
            chars = cur.fetchall()
            cur.execute("SELECT idx, sub_type, view_idx FROM character_skin WHERE sub_type IN ('1', '2')")
            skins = cur.fetchall()
            cur.execute("SELECT idx, view_idx FROM character_spa_skin")
            spas = cur.fetchall()

        skin_map = {}
        for s in skins:
            cidx = str(s["idx"])
            if cidx not in skin_map or str(s["sub_type"]) == "2":
                skin_map[cidx] = s["view_idx"]
        spa_map = {str(s["idx"]): s["view_idx"] for s in spas}

        cat = []
        by_idx = {}
        for c in chars:
            idx = str(c["idx"])
            vid = skin_map.get(idx) or "0"
            vid1 = vid.replace("_02", "_01")
            cn = CN_NAMES.get(vid) or CN_NAMES.get(vid1) or c["name"] or idx
            item = {
                "idx": idx,
                "kr_name": c["name"] or "",
                "cn_name": cn,
                "view_idx": vid,
                "spa_view_idx": spa_map.get(idx, "0"),
                "grade": int(c["start_grade"] or 3),
                "attr": str(c["attribute"] or "0"),
                "attr_cn": ATTR_MAP.get(str(c["attribute"]), "其他"),
                "role": str(c["role"] or "0"),
                "role_cn": ROLE_MAP.get(str(c["role"]), "特殊"),
                "enable_awaken": str(c["enable_awaken"] or "0"),
                "awaken_group": str(c["awaken_group"] or "0"),
            }
            cat.append(item)
            by_idx[idx] = item

        cat.sort(key=lambda x: (-x["grade"], x["view_idx"], x["idx"]))
        CHILD_CATALOG = cat
        CHILD_BY_IDX = by_idx
    finally:
        conn.close()


def check_dcserver_health():
    try:
        req = urllib.request.Request("http://127.0.0.1:8080/test")
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            body = resp.read().decode("utf-8", errors="ignore").strip()
            return body == "ok"
    except Exception:
        return False


def read_yaml_config():
    with open(YAML_PATH, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    season = data.get("season", {}) or {}
    return {
        "raid": int(season.get("raid", 55)),
        "world": int(season.get("world", 27)),
        "level_max": str(season.get("level_max", 0)),
        "five_star_rate": int(season.get("five_star_rate", 20)),
    }


def write_yaml_and_restart(raid, world, level_max, five_star_rate):
    with open(YAML_PATH, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if "season" not in data or not isinstance(data["season"], dict):
        data["season"] = {}
    data["season"]["raid"] = int(raid)
    data["season"]["world"] = int(world)
    data["season"]["level_max"] = int(level_max)
    data["season"]["five_star_rate"] = max(1, min(100, int(five_star_rate)))

    with open(YAML_PATH, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)

    t0 = time.time()
    subprocess.run(["systemctl", "restart", "dcserver.service"], check=True)
    for _ in range(30):
        if check_dcserver_health():
            return round(time.time() - t0, 1)
        time.sleep(0.5)
    return round(time.time() - t0, 1)


def get_active_bound_nfguid(cur, sid=None):
    if sid and sid.strip():
        cur.execute("SELECT nfguid, username FROM dc_device_sessions WHERE session_key=%s LIMIT 1", (sid.strip(),))
        r = cur.fetchone()
        if r:
            return int(r["nfguid"]), r["username"]
    if not PUBLIC_MODE:
        cur.execute("SELECT nfguid, username FROM dc_device_sessions WHERE session_key='GLOBAL_ACTIVE' LIMIT 1")
        r = cur.fetchone()
        if r:
            return int(r["nfguid"]), r["username"]
    return 0, ""


def bind_device_session(cur, nfguid: int, username: str, sid: str = None, auto_login: int = 1):
    al = 1 if int(auto_login) else 0
    if sid and sid.strip():
        cur.execute("""
            INSERT INTO dc_device_sessions (session_key, nfguid, username, auto_login)
            VALUES (%s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE nfguid=VALUES(nfguid), username=VALUES(username), auto_login=VALUES(auto_login)
        """, (sid.strip(), int(nfguid), username, al))


def set_all_auto_login(cur, auto_login: int = 0, sid: str = None):
    al = 1 if int(auto_login) else 0
    if sid and sid.strip():
        cur.execute("UPDATE dc_device_sessions SET auto_login=%s WHERE session_key=%s", (al, sid.strip()))
    elif not PUBLIC_MODE:
        cur.execute("UPDATE dc_device_sessions SET auto_login=%s", (al,))


def get_gacha_rotation_state():
    now_sec = int(time.time())
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT interval_sec, anchor_ts, manual_pool_id FROM dc_gacha_rotation_config WHERE id=1")
            cfg = cur.fetchone() or {"interval_sec": 10800, "anchor_ts": now_sec, "manual_pool_id": 1}
            interval_sec = int(cfg.get("interval_sec") or 0)
            anchor_ts = int(cfg.get("anchor_ts") or now_sec)
            manual_pool_id = int(cfg.get("manual_pool_id") or 1)

            cur.execute("SELECT * FROM dc_gacha_pools ORDER BY sort_order ASC, pool_id ASC")
            all_pools = cur.fetchall()
            enabled_pools = [p for p in all_pools if int(p.get("is_enabled", 1)) == 1]

            active_pool = enabled_pools[0] if enabled_pools else (all_pools[0] if all_pools else None)
            remain_sec = 0
            next_rotate_str = "手动固定模式（不自动切换）"

            if enabled_pools:
                if interval_sec <= 0:
                    for p in enabled_pools:
                        if int(p["pool_id"]) == manual_pool_id:
                            active_pool = p
                            break
                else:
                    step = max(60, interval_sec)
                    elapsed = max(0, now_sec - anchor_ts)
                    cycle_num = elapsed // step
                    idx = int(cycle_num % len(enabled_pools))
                    active_pool = enabled_pools[idx]
                    next_ts = anchor_ts + (cycle_num + 1) * step
                    remain_sec = max(0, next_ts - now_sec)
                    next_rotate_str = datetime.datetime.fromtimestamp(next_ts).strftime("%Y-%m-%d %H:%M:%S")

            for p in all_pools:
                ids = [x.strip() for x in (p.get("up_char_ids") or "").split(",") if x.strip()]
                names = []
                for cid in ids:
                    ci = CHILD_BY_IDX.get(cid)
                    names.append(ci["cn_name"] if ci else cid)
                p["up_char_names"] = names
                p["is_active"] = bool(active_pool and int(p["pool_id"]) == int(active_pool["pool_id"]))

            if interval_sec == 10800:
                mode_label = "每 3 小时自动轮换"
            elif interval_sec == 86400:
                mode_label = "每 1 天 (24h) 自动轮换"
            elif interval_sec == 604800:
                mode_label = "每 7 天自动轮换"
            elif interval_sec <= 0:
                mode_label = "手动固定指定卡池"
            else:
                mode_label = f"每 {round(interval_sec/3600, 2)} 小时自动轮换"

            return {
                "interval_sec": interval_sec,
                "anchor_ts": anchor_ts,
                "manual_pool_id": manual_pool_id,
                "mode_label": mode_label,
                "remain_sec": remain_sec,
                "next_rotate_str": next_rotate_str,
                "active_pool": active_pool,
                "pools": all_pools,
            }
    finally:
        conn.close()


def get_datapack_manifest():
    mp = os.path.join(DATAPACK_DIR, "datapack_manifest.json")
    manifest = {}
    if os.path.exists(mp):
        try:
            with open(mp, "r", encoding="utf-8") as f:
                manifest = json.load(f)
        except Exception:
            manifest = {}
    packs = []
    if os.path.exists(DATAPACK_DIR):
        for fn in sorted(os.listdir(DATAPACK_DIR)):
            if fn.endswith(".json"):
                continue
            fp = os.path.join(DATAPACK_DIR, fn)
            if os.path.isfile(fp):
                st = os.stat(fp)
                packs.append({
                    "name": fn,
                    "size_mb": round(st.st_size / 1048576, 2),
                    "mtime": datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                    "url": f"/datapack/{urllib.parse.quote(fn)}",
                })
    manifest["hosted_packs"] = packs
    return manifest


def insert_child_for_user(cur, nfguid, cinfo, maxed=False):
    idx = int(cinfo["idx"])
    role = cinfo["role"]
    is_mat = role in ("6", "7", "9")
    if maxed and not is_mat:
        grade = 6
        level = 60
        over_limit = 6
        skill_lvl = 70
        main_awaken = 60 if cinfo["enable_awaken"] == "2" else 10
        p200 = 22 if cinfo["enable_awaken"] == "2" else 0
        p300 = 32 if cinfo["enable_awaken"] == "2" else 0
        p400 = 42 if cinfo["enable_awaken"] == "2" else 0
        p500 = 52 if cinfo["enable_awaken"] == "2" else 0
        ag = cinfo["awaken_group"]
        awaken_reward = int(f"10{ag}02") if (cinfo["enable_awaken"] == "2" and ag and ag != "0") else 0
        attr_lvl = 100 if cinfo["grade"] == 5 else (80 if cinfo["grade"] == 4 else 60)
        open_acc = "1"
        open_sc = "1"
    else:
        grade = cinfo["grade"]
        level = 1
        over_limit = 0
        skill_lvl = 1
        main_awaken = 10
        p200 = p300 = p400 = p500 = 0
        awaken_reward = 0
        attr_lvl = 1
        open_acc = "0"
        open_sc = "0"

    cur.execute("""
        INSERT INTO user_character (
            nfguid, idx, view_idx, spa_view_idx, grade, main_awaken,
            path_200_awaken, path_300_awaken, path_400_awaken, path_500_awaken,
            awaken_achievement_reward, level, attraction_level, attraction_exp,
            bathing_hour, over_limit, exp, protect, weapon, armor, acc_1, soul_carta,
            is_open_soul_carta, is_open_acc_1, is_open_acc_2, is_open_acc_3, acc_2, acc_3,
            skill_1_level, skill_2_level, skill_3_level, underground_hp_per,
            is_exploration, is_spa_enter, is_spa_view_open
        ) VALUES (
            %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s,
            %s, %s, %s, 0,
            0, %s, 0, '0', '0', '0', '0', '0',
            %s, %s, '0', '0', '0', '0',
            %s, %s, %s, 1000,
            '0', '0', '0'
        )
    """, (
        str(nfguid), str(idx), cinfo["view_idx"], cinfo["spa_view_idx"], str(grade), str(main_awaken),
        str(p200), str(p300), str(p400), str(p500),
        str(awaken_reward), str(level), str(attr_lvl),
        str(over_limit),
        open_sc, open_acc,
        str(skill_lvl), str(skill_lvl), str(skill_lvl)
    ))
    return cur.lastrowid


def create_new_game_account(cur, username: str, password: str, nickname: str, start_mode: str = "zero", skip_tutorial: int = 0):
    username = (username or "").strip()
    nickname = (nickname or username or "天命候补生").strip()[:24]
    if not re.match(r"^[A-Za-z0-9_\u4e00-\u9fa5]{2,32}$", username):
        raise ValueError("用户名需为 2~32 位字母、数字、下划线或中文")
    cur.execute("SELECT id FROM dc_accounts WHERE username=%s", (username,))
    if cur.fetchone():
        raise ValueError(f"用户名【{username}】已存在，请直接登录或更换用户名")

    # Allocate unique nfguid via do_platform_login
    sess_token = f"acc_{username}_{int(time.time())}_{random.randint(1000, 9999)}"
    cur.execute(
        "INSERT INTO do_platform_login (uuid, device_name, install_session_id) VALUES (%s, %s, %s)",
        (sess_token, "AccountCenter", sess_token)
    )
    nfguid = int(cur.lastrowid)
    nfg_s = str(nfguid)
    now_ts = int(time.time())

    # Insert starter childs
    starter_uids = []
    for sidx in ("10100002", "10100003", "10100004"):
        cinfo = CHILD_BY_IDX.get(sidx)
        if cinfo:
            starter_uids.append(insert_child_for_user(cur, nfg_s, cinfo, maxed=(start_mode == "max")))
    u1 = str(starter_uids[0]) if len(starter_uids) > 0 else "0"
    u2 = str(starter_uids[1]) if len(starter_uids) > 1 else "0"
    u3 = str(starter_uids[2]) if len(starter_uids) > 2 else "0"

    if start_mode == "max":
        for c in CHILD_CATALOG:
            if c["idx"] in ("10100002", "10100003", "10100004") or c["role"] in ("6", "7", "9"):
                continue
            insert_child_for_user(cur, nfg_s, c, maxed=True)

    # Parties
    for i in range(1, 13):
        if i == 1:
            cur.execute(
                "REPLACE INTO user_party (idx, nfguid, uid1, uid2, uid3, uid4, uid5, leader_uid) VALUES (%s,%s,%s,%s,%s,'0','0',%s)",
                (str(i), nfg_s, u1, u2, u3, u1)
            )
        else:
            cur.execute(
                "REPLACE INTO user_party (idx, nfguid, uid1, uid2, uid3, uid4, uid5, leader_uid) VALUES (%s,%s,'0','0','0','0','0','0')",
                (str(i), nfg_s)
            )
    zeros20 = ",".join(["'0'"] * 20)
    ucols20 = ",".join([f"uid{k}" for k in range(1, 21)])
    for i in range(1, 7):
        cur.execute(
            f"REPLACE INTO user_world_boss_party (idx, nfguid, {ucols20}, leader_uid, drive_skill_slots) VALUES (%s, %s, {zeros20}, '0', '')",
            (str(i), nfg_s)
        )
        cur.execute(
            f"REPLACE INTO user_chapter_boss_party (idx, nfguid, {ucols20}, leader_uid, drive_skill_slots) VALUES (%s, %s, {zeros20}, '0', '')",
            (i, nfg_s)
        )

    is_max = (start_mode == "max")
    is_skip = bool(is_max or int(skip_tutorial or 0))
    init_lv = 100 if is_max else 1
    char_max = 3000 if is_max else 2000
    tut_step = 999 if is_skip else 1
    sub_tut = ("2" * 80) if is_skip else ("0" * 80)
    ug_open = 4 if is_max else 0
    ug_clear = 1 if is_max else 0
    boost_end = now_ts if is_max else 0

    cur.execute("""
        INSERT INTO do_login_user (
            nfguid, friend_max, inventory_max, character_max, share_char, nickname,
            createTS, changeTS, collection_score, collection_score_reward, c,
            tutorial_step, sub_tutorial_step, unit_buff_idx, arena_enemy_refresh,
            summon_mileage, arena_mileage, synthesis_mileage, underground_open_type,
            underground_clear_type, shortNfguid, free_levelup_package_reward,
            paid_levelup_package_reward, exp_boost_end_date, gold_boost_end_date,
            duel_g4_ticket_daily_buy_count, duel_g3_ticket_daily_buy_count,
            duel_ticket_daily_buy_count, arena_ticket_daily_buy_count
        ) VALUES (
            %s, 100, 2000, %s, %s, %s,
            %s, %s, 0, 0, 'V1EHBgUFWwkCAgRUUFVUUVZTAgVQU1ZQVFQGBg8BBww=',
            %s, %s, 52020013, %s,
            0, 0, 0, %s,
            %s, %s, 0,
            0, %s, %s,
            0, 0, 0, 0
        )
    """, (nfg_s, char_max, u1, nickname, now_ts, now_ts, tut_step, sub_tut, now_ts, ug_open, ug_clear, nfg_s, boost_end, boost_end))

    init_gold = 100000000 if is_max else 10000
    init_gem = 10000000 if is_max else 0
    init_bg = 50000 if is_max else 0
    init_fp = 100000 if is_max else 0
    init_onyx = 5000000 if is_max else 0
    init_dc = 500000 if is_max else 0
    init_ac = 500000 if is_max else 0
    init_at = 100 if is_max else 0
    init_sc = 10000 if is_max else 0
    init_rc = 500000 if is_max else 0
    init_spc = 500000 if is_max else 0
    init_wbc = 500000 if is_max else 0

    cur.execute("""
        INSERT INTO do_login (
            nfguid, user_level, user_exp, costume_shop_reset, gold, gem, blood_gem,
            friend_point, onyx, dungeon_coin, arena_coin, arena_trophy, skin_coin,
            raid_coin, spa_coin, world_boss_serial_coin
        ) VALUES (
            %s, %s, 0, 0, %s, %s, %s,
            %s, %s, %s, %s, %s, %s,
            %s, %s, %s
        )
    """, (nfg_s, init_lv, init_gold, init_gem, init_bg, init_fp, init_onyx, init_dc, init_ac, init_at, init_sc, init_rc, init_spc, init_wbc))

    cur.execute("""
        INSERT INTO dc_accounts (username, password_hash, nfguid, nickname, role, status)
        VALUES (%s, %s, %s, %s, 'player', 1)
    """, (username, sha256_pw(password), nfguid, nickname))
    cur.execute("INSERT IGNORE INTO dc_player_activity_stats (nfguid) VALUES (%s)", (nfguid,))
    try:
        today_start = int(datetime.datetime.combine(datetime.date.today(), datetime.time.min).timestamp())
        cur.execute("SELECT bot_id FROM dc_bots ORDER BY bot_id ASC LIMIT 22")
        bot_rows = cur.fetchall()
        for idx_b, br in enumerate(bot_rows):
            st_b = 1 if idx_b < 20 else 3
            mp_b = (10 + idx_b * 5) if idx_b < 20 else 10
            rcv_b = (today_start + 600) if idx_b < 8 else 0
            cur.execute("""
                INSERT IGNORE INTO dc_friends
                (nfguid, friend_nfguid, state, mate_point, receive_ts, enable_send_ts, enable_pve_ts, is_battle, win, lose)
                VALUES (%s, %s, %s, %s, %s, 0, 0, 0, 0, 0)
            """, (nfguid, str(br["bot_id"]), st_b, mp_b, rcv_b))
    except Exception as ex:
        print(f"[create_new_game_account] seed friends warn: {ex}")

    if is_max:
        send_mail_to_user(
            cur, nfguid,
            "★ 欢迎来到天命之子纯爱汉化服 ★",
            f"亲爱的【{nickname}】，欢迎开启契约之旅！特为您奉上开局五星天子召唤券大礼，祝连出心仪老婆！",
            reward_type=1103, reward_idx=1103, reward_count=5
        )
    return nfguid


def send_mail_to_user(cur, nfguid: int, title: str, text: str, reward_type: int = 1, reward_idx: int = 2, reward_count: int = 10000):
    now_ts = int(time.time())
    exp_ts = now_ts + 315360000
    cur.execute("""
        INSERT INTO user_mail (
            nfguid, receiveTS, expireTS, showTS, is_receive_reward,
            reward_type, reward_idx, reward_count, title, text, reason, mail_idx, reward_add_info
        ) VALUES (%s, %s, %s, %s, 0, %s, %s, %s, %s, %s, 'GM福利发放', '1', '')
    """, (str(nfguid), now_ts, exp_ts, now_ts, int(reward_type), int(reward_idx), str(reward_count), title[:60], text[:240]))


def regenerate_bots(cur, preset="standard"):
    mult = 0.25 if preset == "easy" else (2.5 if preset == "hard" else 1.0)
    cur.execute("""
        SELECT c.idx, c.start_grade, c.skill_1, s.view_idx
        FROM characters c
        JOIN character_skin s ON c.idx = s.idx AND s.sub_type = '2'
        WHERE c.start_grade = '5' AND c.enable_library != '0' AND c.role IN ('1','2','3','4','5')
          AND s.view_idx LIKE 'c%'
        LIMIT 140
    """)
    pool = cur.fetchall()
    if len(pool) < 10:
        raise ValueError("角色池不足")
    cur.execute("DELETE FROM dc_bots")
    for i, bname in enumerate(BOT_NAME_POOL):
        bot_id = 90001 + i
        tier_ratio = (50 - i) / 50.0
        lvl = max(3, min(100, int((8 + tier_ratio * 90) * (0.7 if preset == "easy" else 1.0))))
        char_lvl = max(3, min(60, int((5 + tier_ratio * 55) * (0.65 if preset == "easy" else 1.0))))
        grade = 6 if (tier_ratio > 0.45 and preset != "easy") else (5 if tier_ratio > 0.15 else 4)
        over_limit = min(6, int(tier_ratio * 6 * (0.5 if preset == "easy" else 1.0)))
        awaken = 60 if tier_ratio > 0.4 else 10

        team = random.sample(pool, 5)
        party_list = []
        for slot_i, ch in enumerate(team, start=1):
            party_list.append({
                "slot": slot_i,
                "idx": int(ch["idx"]),
                "view_idx": ch["view_idx"],
                "grade": grade,
                "level": char_lvl,
                "over_limit": over_limit,
                "enhancement": over_limit,
                "main_awaken": awaken,
                "skill_1": ch["skill_1"],
            })
        power = int((7500 + (tier_ratio ** 1.8) * 145000) * mult + random.randint(0, 1500))
        wb_daily = int((280000 + (tier_ratio ** 2.4) * 195000000) * mult + random.randint(0, 90000))
        wb_season = wb_daily * random.randint(4, 8)
        raid_dmg = int((220000 + (tier_ratio ** 2.1) * 88000000) * mult + random.randint(0, 60000))
        arena_sc = int(900 + (tier_ratio ** 1.5) * 9500 * (0.6 if preset == "easy" else (1.3 if preset == "hard" else 1.0)) + random.randint(0, 80))

        cur.execute("""
            INSERT INTO dc_bots (bot_id, nickname, level, leader_idx, leader_view_idx, party_json, party_power, wb_daily_damage, wb_season_damage, raid_damage, arena_score)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            bot_id, bname, lvl, str(team[0]["idx"]), team[0]["view_idx"],
            json.dumps(party_list, ensure_ascii=False),
            power, wb_daily, wb_season, raid_dmg, arena_sc
        ))


def list_accounts():
    conn = get_db()
    try:
        with conn.cursor() as cur:
            active_nfg, active_user = get_active_bound_nfguid(cur)
            cur.execute("""
                SELECT l.nfguid, l.user_level, l.user_exp, l.gem, l.gold, l.blood_gem,
                       l.onyx, l.friend_point, l.raid_coin, l.world_boss_serial_coin, l.skin_coin, l.arena_coin,
                       u.nickname, u.character_max, u.inventory_max, u.share_char,
                       a.username, a.role AS acc_role, a.status AS acc_status,
                       DATE_FORMAT(a.last_login, '%%Y-%%m-%%d %%H:%%i') AS last_login,
                       s.wb_daily_damage, s.wb_season_damage, s.raid_damage, s.arena_score, s.arena_win, s.arena_lose
                FROM do_login l
                LEFT JOIN do_login_user u ON l.nfguid = u.nfguid
                LEFT JOIN dc_accounts a ON CAST(l.nfguid AS UNSIGNED) = a.nfguid
                LEFT JOIN dc_player_activity_stats s ON CAST(l.nfguid AS UNSIGNED) = s.nfguid
                ORDER BY CAST(l.nfguid AS UNSIGNED) ASC
            """)
            rows = cur.fetchall()
            for r in rows:
                nfg = str(r["nfguid"])
                r["is_active_bound"] = (int(nfg) == int(active_nfg))
                r["username"] = r["username"] or f"guest_{nfg}"
                r["acc_status"] = 1 if r["acc_status"] is None else int(r["acc_status"])
                r["arena_score"] = int(r["arena_score"] or 1000)
                r["wb_daily_damage"] = int(r["wb_daily_damage"] or 0)
                r["raid_damage"] = int(r["raid_damage"] or 0)
                cur.execute("SELECT COUNT(*) AS cnt, SUM(CASE WHEN CAST(grade AS UNSIGNED)>=5 THEN 1 ELSE 0 END) AS g5 FROM user_character WHERE nfguid=%s", (nfg,))
                stat = cur.fetchone() or {}
                r["character_count"] = int(stat.get("cnt") or 0)
                r["five_star_count"] = int(stat.get("g5") or 0)
            return rows, active_nfg, active_user
    finally:
        conn.close()


def list_bots():
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT bot_id, nickname, level, leader_idx, leader_view_idx, party_power,
                       wb_daily_damage, wb_season_damage, raid_damage, arena_score
                FROM dc_bots
                ORDER BY arena_score DESC
            """)
            rows = cur.fetchall()
            for r in rows:
                vid = r["leader_view_idx"] or ""
                r["leader_cn"] = CN_NAMES.get(vid) or CN_NAMES.get(vid.replace("_02", "_01")) or vid
            return rows
    finally:
        conn.close()


def create_backup(tag="manual"):
    safe_tag = re.sub(r"[^A-Za-z0-9_\-\u4e00-\u9fa5]", "_", tag or "snapshot")[:32]
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    fname = f"dc_{ts}_{safe_tag}.sql"
    fpath = os.path.join(BACKUP_DIR, fname)
    env = os.environ.copy()
    env["MYSQL_PWD"] = str(DB_CFG["password"])
    with open(fpath, "wb") as out_f:
        subprocess.run(
            [
                "mysqldump",
                "-h", str(DB_CFG["host"]),
                "-P", str(DB_CFG["port"]),
                "-u", str(DB_CFG["user"]),
                "--single-transaction",
                str(DB_CFG["database"]),
            ],
            stdout=out_f,
            env=env,
            check=True,
        )
    return fname


def list_backups():
    items = []
    init_sql = os.path.join(SERVER_DIR, "backup_init.sql")
    if os.path.exists(init_sql):
        st = os.stat(init_sql)
        items.append({
            "name": "backup_init.sql",
            "label": "初始建服原版备份 (backup_init.sql)",
            "size_mb": round(st.st_size / 1048576, 2),
            "mtime": datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            "builtin": True,
        })
    for fn in sorted(os.listdir(BACKUP_DIR), reverse=True):
        if not fn.endswith(".sql"):
            continue
        fp = os.path.join(BACKUP_DIR, fn)
        st = os.stat(fp)
        items.append({
            "name": fn,
            "label": fn,
            "size_mb": round(st.st_size / 1048576, 2),
            "mtime": datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            "builtin": False,
        })
    return items


def restore_backup(fname):
    if fname == "backup_init.sql":
        fp = os.path.join(SERVER_DIR, "backup_init.sql")
    else:
        if "/" in fname or "\\" in fname or not fname.endswith(".sql"):
            raise ValueError("非法备份文件名")
        fp = os.path.join(BACKUP_DIR, fname)
    if not os.path.exists(fp):
        raise FileNotFoundError("备份文件不存在")
    env = os.environ.copy()
    env["MYSQL_PWD"] = str(DB_CFG["password"])
    with open(fp, "rb") as in_f:
        subprocess.run(
            [
                "mysql",
                "-h", str(DB_CFG["host"]),
                "-P", str(DB_CFG["port"]),
                "-u", str(DB_CFG["user"]),
                str(DB_CFG["database"]),
            ],
            stdin=in_f,
            env=env,
            check=True,
        )
    ensure_schema_pks()




def get_wb_state():
    cfg = read_yaml_config()
    s_idx = int(cfg.get("world") or 37)
    now = int(time.time())
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT IGNORE INTO dc_world_boss_state "
                "(season_idx, encounter_idx, cycle, one_max_hp, remain_cur_hp, max_phase, cur_phase, join_count, sim_enabled, sim_interval_sec, sim_min_dmg, sim_max_dmg, last_sim_ts, create_ts, update_ts) "
                "VALUES (%s,1,1,5000000,5000000,20,20,12,1,45,900000,2800000,%s,%s,%s)",
                (s_idx, now, now, now),
            )
            cur.execute("SELECT * FROM dc_world_boss_state WHERE season_idx=%s LIMIT 1", (s_idx,))
            row = cur.fetchone() or {}
            wname = dict(WORLD_SEASONS).get(s_idx, f"第{s_idx}期")
            row["season_name"] = wname
            return row
    finally:
        conn.close()


def apply_wb_admin_action(body: dict):
    act = (body.get("action") or "").strip()
    st = get_wb_state()
    s_idx = int(st.get("season_idx") or 37)
    now = int(time.time())
    conn = get_db()
    try:
        with conn.cursor() as cur:
            if act == "set_config":
                en = 1 if int(body.get("sim_enabled", 1)) else 0
                interval = max(10, min(3600, int(body.get("sim_interval_sec", 45))))
                min_d = max(10000, int(body.get("sim_min_dmg", 900000)))
                max_d = max(min_d + 10000, int(body.get("sim_max_dmg", 2800000)))
                cur.execute(
                    "UPDATE dc_world_boss_state SET sim_enabled=%s, sim_interval_sec=%s, sim_min_dmg=%s, sim_max_dmg=%s, update_ts=%s WHERE season_idx=%s",
                    (en, interval, min_d, max_d, now, s_idx),
                )
                return f"已更新世界BOSS协作模拟配置（{'启用' if en else '暂停'}，间隔 {interval}s）！", get_wb_state()
            elif act == "tick_now":
                one_max = max(100000, int(st.get("one_max_hp") or 5000000))
                max_ph = max(1, int(st.get("max_phase") or 20))
                cur_ph = max(1, min(max_ph, int(st.get("cur_phase") or 20)))
                rem_hp = max(1, min(one_max, int(st.get("remain_cur_hp") or one_max)))
                min_d = max(10000, int(st.get("sim_min_dmg") or 900000))
                max_d = max(min_d + 10000, int(st.get("sim_max_dmg") or 2800000))
                total_dmg = random.randint(min_d, max_d)
                total_rem = (cur_ph - 1) * one_max + rem_hp - total_dmg
                cycle = max(1, int(st.get("cycle") or 1))
                enc = max(1, int(st.get("encounter_idx") or 1))
                create_ts = int(st.get("create_ts") or now)
                if total_rem <= 0:
                    cycle += 1
                    enc += 1
                    cur_ph = max_ph
                    rem_hp = one_max
                    create_ts = now
                else:
                    cur_ph = ((total_rem - 1) // one_max) + 1
                    rem_hp = total_rem - (cur_ph - 1) * one_max
                cur.execute("SELECT bot_id FROM dc_bots ORDER BY RAND() LIMIT 4")
                bots = [int(r["bot_id"]) for r in cur.fetchall()]
                if bots:
                    per_bot = max(50000, total_dmg // len(bots))
                    for bid in bots:
                        j = max(10000, int(per_bot * random.uniform(0.75, 1.25)))
                        cur.execute(
                            "UPDATE dc_bots SET wb_daily_damage = wb_daily_damage + %s, wb_season_damage = wb_season_damage + %s WHERE bot_id=%s",
                            (j, j, bid),
                        )
                joins = max(1, int(st.get("join_count") or 12)) + len(bots)
                cur.execute(
                    "UPDATE dc_world_boss_state SET encounter_idx=%s, cycle=%s, remain_cur_hp=%s, cur_phase=%s, join_count=%s, last_sim_ts=%s, create_ts=%s, update_ts=%s WHERE season_idx=%s",
                    (enc, cycle, rem_hp, cur_ph, joins, now, create_ts, now, s_idx),
                )
                return f"已模拟 {len(bots)} 名人机协同造成 {total_dmg:,} 点伤害！（当前 Phase {cur_ph}/{max_ph}）", get_wb_state()
            elif act == "reset_phase":
                one_max = max(100000, int(st.get("one_max_hp") or 5000000))
                max_ph = max(1, int(st.get("max_phase") or 20))
                cur.execute(
                    "UPDATE dc_world_boss_state SET cur_phase=%s, remain_cur_hp=%s, update_ts=%s WHERE season_idx=%s",
                    (max_ph, one_max, now, s_idx),
                )
                return f"已重置世界BOSS阶段为 Phase {max_ph}/{max_ph}！", get_wb_state()
            else:
                raise ValueError("未知世界BOSS模拟操作")
    finally:
        conn.close()


def get_lobby_ai_config(mask_key=False):
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id, enabled, api_base, api_key, model, idle_sec, persona FROM dc_lobby_ai_config WHERE id=1 LIMIT 1")
            row = cur.fetchone()
            if not row:
                row = {
                    "id": 1,
                    "enabled": 0,
                    "api_base": "https://api.openai.com/v1",
                    "api_key": "",
                    "model": "gpt-4o-mini",
                    "idle_sec": 45,
                    "persona": "始终称呼玩家为“Master”，保持天命之子纯爱、贴心且富有角色独特个性的口吻，每次只说1~2句自然中文短台词。",
                }
            raw_k = str(row.get("api_key") or "")
            out = {
                "enabled": int(row.get("enabled") or 0),
                "api_base": str(row.get("api_base") or "https://api.openai.com/v1"),
                "model": str(row.get("model") or "gpt-4o-mini"),
                "idle_sec": max(10, min(600, int(row.get("idle_sec") or 45))),
                "persona": str(row.get("persona") or ""),
                "has_api_key": bool(raw_k.strip()),
                "api_key_masked": (raw_k[:4] + "****" + raw_k[-4:]) if len(raw_k) >= 10 else ("****" if raw_k else ""),
            }
            if not mask_key:
                out["api_key"] = raw_k
            return out
    finally:
        conn.close()


def save_lobby_ai_config(body: dict):
    cur_cfg = get_lobby_ai_config(mask_key=False)
    enabled = 1 if int(body.get("enabled", cur_cfg["enabled"])) else 0
    api_base = (body.get("api_base") or cur_cfg["api_base"] or "https://api.openai.com/v1").strip()[:255]
    raw_key_in = body.get("api_key")
    if raw_key_in is None:
        api_key = cur_cfg["api_key"]
    else:
        s_key = str(raw_key_in).strip()
        if s_key == "" or "****" in s_key:
            api_key = cur_cfg["api_key"] if s_key and "****" in s_key else ("" if body.get("clear_key") else cur_cfg["api_key"])
        else:
            api_key = s_key[:512]
    model = (body.get("model") or cur_cfg["model"] or "gpt-4o-mini").strip()[:128]
    idle_sec = max(10, min(600, int(body.get("idle_sec", cur_cfg["idle_sec"]))))
    persona = str(body.get("persona") if body.get("persona") is not None else cur_cfg["persona"]).strip()[:1200]
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO dc_lobby_ai_config (id, enabled, api_base, api_key, model, idle_sec, persona) VALUES (1,%s,%s,%s,%s,%s,%s) "
                "ON DUPLICATE KEY UPDATE enabled=VALUES(enabled), api_base=VALUES(api_base), api_key=VALUES(api_key), model=VALUES(model), idle_sec=VALUES(idle_sec), persona=VALUES(persona)",
                (enabled, api_base, api_key, model, idle_sec, persona),
            )
    finally:
        conn.close()
    return get_lobby_ai_config(mask_key=True)


def _beijing_time_period():
    bj = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8)))
    h = bj.hour
    if 5 <= h < 9:
        return "清晨", h
    if 9 <= h < 12:
        return "上午", h
    if 12 <= h < 14:
        return "正午", h
    if 14 <= h < 18:
        return "午后", h
    if 18 <= h < 22:
        return "夜晚", h
    return "深夜", h


def _resolve_child_lore(char_idx: str, skin_id: str):
    c = CHILD_BY_IDX.get(str(char_idx or ""))
    if not c and skin_id:
        for it in CHILD_CATALOG:
            if it.get("view_idx") == skin_id or (skin_id.split("_")[0] in (it.get("view_idx") or "")):
                c = it
                break
    cn_name = (CN_NAMES.get(str(skin_id or "")) or (c and c.get("cn_name")) or CN_NAMES.get(f"{str(skin_id or '').split('_')[0]}_01") or "莫娜")
    attr_cn = (c and c.get("attr_cn")) or "暗"
    role_cn = (c and c.get("role_cn")) or "辅助型"
    return cn_name, attr_cn, role_cn


def _preset_lobby_fallback(cn_name: str, attr_cn: str, role_cn: str, period: str, trigger: str):
    if trigger == "idle":
        pool = [
            f"{period}的微风很舒服呢，Master~ 在我身边稍微放松一下吧？",
            f"一直在注视着Master哦。只要你需要，随时牵起我的手就好。",
            f"今天状态绝佳呢！不管是去夜世界还是逛温泉，我都只跟着Master走。",
            f"{cn_name}正在待命中~ Master心里有没有也想着我呢？",
        ]
    else:
        pool = [
            f"哎呀，Master突然摸过来真让人心跳加速……再多陪我待一会儿好不好？",
            f"嗯？{period}叫我有什么事呀，Master？随时都为你效劳哦！",
            f"作为Master专属的{attr_cn}属性{role_cn}天子，{cn_name}今天也只为你一个人闪耀！",
            f"能感受到契约的温度呢。无论发生什么，我都不会离开Master身边的。",
        ]
    return random.choice(pool)


def generate_lobby_ai_talk(body: dict):
    cfg = get_lobby_ai_config(mask_key=False)
    enabled = bool(cfg.get("enabled"))
    force_ai = bool(body.get("force_ai", False))
    char_idx = str(body.get("char_idx") or "10100002")
    skin_id = str(body.get("skin_id") or "c002_01")
    bg_idx = str(body.get("bg_idx") or "1")
    bg_name = str(body.get("bg_name") or "").strip()
    deco_ids = str(body.get("deco_ids") or "").strip()
    trigger = "idle" if str(body.get("trigger") or "tap").lower() == "idle" else "tap"

    cn_name, attr_cn, role_cn = _resolve_child_lore(char_idx, skin_id)
    period, bj_hour = _beijing_time_period()
    fallback_line = _preset_lobby_fallback(cn_name, attr_cn, role_cn, period, trigger)

    if (not enabled and not force_ai) or not cfg.get("api_key"):
        return {
            "ok": True,
            "enabled": enabled,
            "fallback": True,
            "idle_sec": cfg["idle_sec"],
            "char_name": cn_name,
            "source": "preset_fallback",
            "reason": "未启用AI" if (not enabled and not force_ai) else "未配置API Key",
            "text": fallback_line,
        }

    api_base = (cfg.get("api_base") or "https://api.openai.com/v1").rstrip("/")
    if api_base.endswith("/chat/completions"):
        endpoint = api_base
    elif api_base.endswith("/v1") or api_base.endswith("/v1beta"):
        endpoint = api_base + "/chat/completions"
    else:
        endpoint = api_base + "/v1/chat/completions"

    action_desc = "玩家刚刚在主页画面轻触/点击了你（交互反馈）" if trigger == "tap" else "大厅安静了一小会儿，你主动开口向身旁的Master搭话"
    scene_parts = [f"现在是现实{period}（约{bj_hour}点）"]
    if bg_name:
        scene_parts.append(f"大厅背景：{bg_name}")
    elif bg_idx:
        scene_parts.append(f"大厅背景编号：#{bg_idx}")
    if deco_ids:
        scene_parts.append(f"装饰贴纸：{deco_ids}")

    sys_prompt = (
        f"你是手游《天命之子 (Destiny Child)》里的天子角色「{cn_name}」（属性：{attr_cn}，定位：{role_cn}）。"
        f"玩家是你的契约之主「Master」。"
        f"{cfg.get('persona') or ''} "
        "严禁输出任何系统说明、括号动作旁白或超过40字的冗长独白，直接用角色口吻说出1~2句自然生动的简体中文短句即可（15~36字最佳）。"
    )
    user_prompt = f"场景信息：{'；'.join(scene_parts)}。\n触发动作：{action_desc}。\n请直接输出「{cn_name}」对Master说的一句台词："

    payload = json.dumps({
        "model": cfg.get("model") or "gpt-4o-mini",
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.85,
        "max_tokens": 90,
    }, ensure_ascii=False).encode("utf-8")

    try:
        req = urllib.request.Request(
            endpoint,
            data=payload,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {cfg['api_key']}",
                "User-Agent": "DestinyChild-LobbyAI/1.0",
            },
        )
        with urllib.request.urlopen(req, timeout=3.5) as resp:
            raw = resp.read().decode("utf-8", "replace")
        res_obj = json.loads(raw)
        txt = ((res_obj.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        txt = re.sub(r'^["「『“]+|["」』”]+$', '', txt.strip())
        txt = re.sub(r'\s+', ' ', txt).strip()
        if not txt:
            raise ValueError("AI返回空内容")
        if len(txt) > 64:
            txt = txt[:62].rstrip("，,、 ") + "…"
        return {
            "ok": True,
            "enabled": enabled,
            "fallback": False,
            "idle_sec": cfg["idle_sec"],
            "char_name": cn_name,
            "source": "live_ai",
            "text": txt,
        }
    except Exception as ex:
        return {
            "ok": True,
            "enabled": enabled,
            "fallback": True,
            "idle_sec": cfg["idle_sec"],
            "char_name": cn_name,
            "source": "preset_fallback",
            "error_msg": str(ex)[:140],
            "text": fallback_line,
        }


def build_gacha_rates_html(group_str: str) -> str:
    rot = get_gacha_rotation_state()
    cfg = read_yaml_config()
    pools_by_group = {str(p.get("group_idx")): p for p in rot.get("pools", [])}
    active = rot.get("active_pool") or {}
    g = (group_str or "").strip() or str(active.get("group_idx") or "3005")
    pool = pools_by_group.get(g)

    def esc(s):
        return (str(s or "")
                .replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
                .replace('"', "&quot;"))

    if pool:
        title = pool.get("title") or f"当期限定 UP 卡池 (#{g})"
        rate5 = int(pool.get("five_star_rate") or cfg.get("five_star_rate", 25))
        up_pct = int(pool.get("up_rate_pct") or 60)
        up_ids = [x.strip() for x in (pool.get("up_char_ids") or "").split(",") if x.strip()]
        rate4 = min(35, max(0, 100 - rate5))
        rate3 = max(0, 100 - rate5 - rate4)
        subtitle = "限时精选 UP 天子召唤概率公示"
        is_item = False
    elif g == "1003":
        title = "血石召唤 · 五星天子必中池"
        rate5, up_pct, up_ids, rate4, rate3 = 100, 0, [], 0, 0
        subtitle = "消耗血石召唤 · 全数必得 ★5 稀有天子"
        is_item = False
    elif g == "1004":
        title = "金币福利召唤池"
        rate5 = int(cfg.get("five_star_rate", 20))
        rate4 = min(35, max(0, 100 - rate5))
        rate3 = max(0, 100 - rate5 - rate4)
        up_pct, up_ids = 0, []
        subtitle = "每日金币畅抽 · 同样享受高爆率"
        is_item = False
    elif g in ("2001", "2002"):
        title = "五星魂卡精选召唤" if g == "2002" else "五星神装精选召唤"
        rate5, rate4, rate3, up_pct, up_ids = 100, 0, 0, 0, []
        subtitle = "必出 ★5 高阶装备 / 灵魂宪章"
        is_item = True
    else:
        title = "全图鉴水晶天子常驻召唤"
        rate5 = int(cfg.get("five_star_rate", 20))
        rate4 = min(35, max(0, 100 - rate5))
        rate3 = max(0, 100 - rate5 - rate4)
        up_pct, up_ids = 0, []
        subtitle = "收录全图鉴常驻 ★3 ~ ★5 天子"
        is_item = False

    all_5 = [c for c in CHILD_CATALOG if c.get("grade") == 5 and c.get("role") in ("1", "2", "3", "4", "5")]
    all_4 = [c for c in CHILD_CATALOG if c.get("grade") == 4 and c.get("role") in ("1", "2", "3", "4", "5")]
    up_rows_html = ""
    if up_ids:
        up_total_r = round(rate5 * (up_pct / 100.0), 2)
        each_r = round(up_total_r / len(up_ids), 3)
        cards = []
        for cid in up_ids:
            ci = CHILD_BY_IDX.get(cid) or {}
            cn = ci.get("cn_name") or cid
            attr_cn = ci.get("attr_cn") or "-"
            role_cn = ci.get("role_cn") or "-"
            cards.append(
                f"<tr><td><b>{esc(cn)}</b></td><td>{esc(attr_cn)} · {esc(role_cn)}</td>"
                f"<td class='rate'>{each_r:.3f}%</td></tr>"
            )
        up_rows_html = (
            f"<div class='sec-title'>★ 当期精选 UP 天子明细（占 ★5 出货权重 {up_pct}%，合计 {up_total_r:.2f}%）</div>"
            f"<table><thead><tr><th>天子名称</th><th>属性/职业</th><th>单卡出货率</th></tr></thead>"
            f"<tbody>{''.join(cards)}</tbody></table>"
        )

    other_5_rate = round(rate5 * ((100 - up_pct) / 100.0), 2) if up_ids else float(rate5)
    non_up_cnt = max(1, len(all_5) - len(up_ids))
    each_other_5 = round(other_5_rate / non_up_cnt, 4)

    if is_item:
        summary_rows = (
            f"<tr><td><span class='badge s5'>★5 高阶</span></td>"
            f"<td>{'五星灵魂宪章' if g == '2002' else '五星武器 / 防具 / 饰品'}</td>"
            f"<td class='rate'>全部均分</td></tr>"
        )
    elif g == "1003":
        summary_rows = (
            f"<tr><td><span class='badge s5'>★5 天子</span></td>"
            f"<td>共 {len(all_5)} 位（均分全部 ★5 天子）</td>"
            f"<td class='rate'>必出（每位约 {100.0 / max(1, len(all_5)):.3f}%）</td></tr>"
        )
    else:
        summary_rows = (
            f"<tr><td><span class='badge s5'>★5 天子</span></td>"
            f"<td>共 {len(all_5)} 位" + (f"（含 {len(up_ids)} 位 UP，其余每位约 {each_other_5:.4f}%）" if up_ids else f"（每位约 {each_other_5:.4f}%）") + "</td>"
            f"<td class='rate'>{rate5}.00%</td></tr>"
            f"<tr><td><span class='badge s4'>★4 天子</span></td>"
            f"<td>共 {len(all_4)} 位（池内均分）</td>"
            f"<td class='rate'>{rate4}.00%</td></tr>"
            f"<tr><td><span class='badge s3'>★3 天子</span></td>"
            f"<td>全常驻三星天子（池内均分）</td>"
            f"<td class='rate'>{rate3}.00%</td></tr>"
        )

    pool_tabs = []
    for p in rot.get("pools", []):
        if int(p.get("is_enabled", 1)) != 1:
            continue
        pg = str(p.get("group_idx"))
        act_cls = " active" if pg == g else ""
        pool_tabs.append(f"<a class='pill{act_cls}' href='/gacha_rates?group={pg}'>#{pg}</a>")
    for cg, cname in [("1002", "常驻水晶"), ("1003", "血石必5"), ("1004", "金币池"), ("2001", "神装池"), ("2002", "魂卡池")]:
        act_cls = " active" if cg == g else ""
        pool_tabs.append(f"<a class='pill{act_cls}' href='/gacha_rates?group={cg}'>{cname}</a>")

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<title>召唤概率公示 · {esc(title)}</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{min-height:100vh;color:#f7f1de;font-family:-apple-system,'PingFang SC','Microsoft YaHei',sans-serif;
  background:radial-gradient(circle at 50% 0%,#4b2248 0%,#1d132b 50%,#110d1b 100%);padding:14px 12px 26px;}}
.wrap{{max-width:560px;margin:0 auto;background:linear-gradient(180deg,#2d243b,#191525);
  border:2px solid #cfa349;border-radius:10px;padding:16px 14px;box-shadow:0 10px 30px rgba(0,0,0,.7);}}
.hdr{{text-align:center;margin-bottom:12px;}}
.ribbon{{display:inline-block;padding:6px 22px;font-weight:900;font-size:17px;color:#fff4ce;letter-spacing:2px;
  background:linear-gradient(180deg,#b3488a,#6c1c4e);border:2px solid #e7c675;border-radius:4px;box-shadow:0 3px 10px rgba(0,0,0,.5);}}
.title{{font-size:16px;font-weight:800;color:#ffd77a;margin-top:10px;}}
.sub{{font-size:12px;color:#cbbba0;margin-top:3px;}}
.pills{{display:flex;flex-wrap:wrap;gap:6px;margin:12px 0;justify-content:center;}}
.pill{{padding:5px 10px;font-size:11.5px;border-radius:14px;text-decoration:none;color:#d6c7a8;
  border:1px solid #6b5431;background:rgba(0,0,0,.35);}}
.pill.active{{background:linear-gradient(180deg,#f5c964,#c88b28);color:#261604;font-weight:800;border-color:#fff0bf;}}
.sec-title{{font-size:13px;font-weight:800;color:#ffe29a;margin:14px 0 7px;padding-left:8px;border-left:3px solid #e7c675;}}
table{{width:100%;border-collapse:collapse;background:rgba(12,10,20,.72);border:1px solid #5c4829;border-radius:6px;overflow:hidden;font-size:12.5px;}}
th,td{{padding:8px 10px;border-bottom:1px solid rgba(255,215,122,.12);text-align:left;}}
th{{background:rgba(207,163,73,.16);color:#ffd77a;font-weight:800;font-size:12px;}}
td.rate{{text-align:right;font-weight:800;color:#ffd978;white-space:nowrap;}}
.badge{{display:inline-block;padding:2px 7px;border-radius:4px;font-size:11px;font-weight:800;}}
.s5{{background:linear-gradient(90deg,#d98a1e,#ffd75e);color:#2b1802;}}
.s4{{background:#5d3ca6;color:#f3eaff;}}
.s3{{background:#344a66;color:#d8ebff;}}
.note{{margin-top:12px;padding:10px;border-radius:6px;background:rgba(0,0,0,.35);border:1px solid #4d3d5c;font-size:11.5px;line-height:1.65;color:#cbbcd8;}}
</style>
</head>
<body>
<div class="wrap">
  <div class="hdr">
    <div class="ribbon">召唤概率公示</div>
    <div class="title">{esc(title)}</div>
    <div class="sub">卡池编号 #{esc(g)} · {esc(subtitle)}</div>
  </div>
  <div class="pills">{''.join(pool_tabs)}</div>
  <div class="sec-title">★ 星级总概率分布</div>
  <table>
    <thead><tr><th>稀有度</th><th>范围说明</th><th style="text-align:right">综合概率</th></tr></thead>
    <tbody>{summary_rows}</tbody>
  </table>
  {up_rows_html}
  <div class="note">
    <div>• 实时读取服务端数据库配置（含轮换卡池独立爆率与 UP 权重）。</div>
    <div>• 11 连召唤在主五星率 ≥ 10% 时，第 11 抽享有五星保底机制。</div>
    <div>• 当前全服轮换模式：{esc(rot.get('mode_label'))} · 下次轮换：{esc(rot.get('next_rotate_str'))}</div>
  </div>
</div>
</body>
</html>"""


# =============================================================================
# IN-GAME STARTUP LOGIN / DATA PACK DOWNLOAD & IMPORT / REGISTER PORTAL (/auth)
# =============================================================================
AUTH_HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
<title>天命之子 · 契约者登录</title>
<style>
/* game-like skin: dark navy panels, thin double gold frame, ribbon title, yellow/gray DC buttons */
* { box-sizing: border-box; margin: 0; padding: 0; -webkit-tap-highlight-color: transparent; }
html, body { height: 100%; }
body {
  font-family: "Microsoft YaHei", "PingFang SC", sans-serif; color: #efe6d2; min-height: 100vh;
  background: #0b0a14 url('/static/notice_chibi_portrait_v2.png') center top / cover no-repeat fixed;
  display: flex; flex-direction: column; align-items: center; padding: 26px 14px 20px; overflow-y: auto;
}
body:before { content: ""; position: fixed; inset: 0; background: radial-gradient(ellipse at center, rgba(20,14,40,.55) 0%, rgba(6,5,12,.92) 75%); z-index: 0; }
.frame {
  position: relative; z-index: 1; width: 100%; max-width: 460px; margin: auto 0;
  background: linear-gradient(180deg, rgba(36,30,58,.97), rgba(18,16,32,.97));
  border: 2px solid #b8924a; border-radius: 6px; padding: 30px 18px 18px;
  box-shadow: 0 0 0 4px rgba(20,16,30,.95), 0 0 0 5px #6d5428, 0 14px 40px rgba(0,0,0,.7);
}
.frame:before, .frame:after { content: ""; position: absolute; width: 18px; height: 18px; border: 2px solid #e2c27a; }
.frame:before { left: -6px; top: -6px; border-right: none; border-bottom: none; }
.frame:after { right: -6px; bottom: -6px; border-left: none; border-top: none; }
.ribbon {
  position: absolute; left: 50%; top: -19px; transform: translateX(-50%); white-space: nowrap;
  background: linear-gradient(180deg, #7b2f63, #4a1a40); color: #ffe7a8; font-weight: 900; letter-spacing: 3px;
  padding: 8px 34px; font-size: 16px; border: 2px solid #d6b36a; border-radius: 3px;
  text-shadow: 0 2px 0 #2a0c22; box-shadow: 0 4px 10px rgba(0,0,0,.6);
}
.sub { text-align: center; font-size: 12px; color: #b9a98a; margin-bottom: 12px; }
.cur-box { background: rgba(0,0,0,.35); border: 1px solid #4b3f63; border-radius: 4px; padding: 9px 11px; margin-bottom: 12px; font-size: 12.5px; line-height: 1.55; }
.cur-box b { color: #ffd77a; }
.tabs { display: flex; gap: 6px; margin-bottom: 12px; }
.tab { flex: 1; text-align: center; padding: 9px 2px; font-size: 13px; font-weight: 800; cursor: pointer; color: #9c8fb8;
  background: linear-gradient(180deg, #2b2542, #1d1830); border: 1px solid #4a3f66; border-radius: 3px; }
.tab.active { color: #2a1a05; background: linear-gradient(180deg, #ffe39a, #e6b04a 55%, #c98d2a); border-color: #fff0c2; }
.panel { display: none; }
.panel.active { display: block; }
label { display: block; font-size: 12px; color: #d8c79f; margin: 2px 0 5px; font-weight: 700; }
input[type="text"], input[type="password"], select {
  width: 100%; background: #0f0d1b; color: #fff6e0; border: 1px solid #5d4d7c; border-radius: 3px;
  padding: 11px 12px; font-size: 15px; margin-bottom: 11px; outline: none; box-shadow: inset 0 2px 6px rgba(0,0,0,.6);
}
input:focus, select:focus { border-color: #e2c27a; }
.chk-row { display: flex; align-items: center; gap: 8px; margin: 0 0 13px; font-size: 12.5px; color: #e9dcbc; cursor: pointer; }
.chk-row input { width: 18px; height: 18px; accent-color: #d8a940; }
.btn { width: 100%; border: 2px solid #fff0c2; border-radius: 4px; padding: 12px; font-size: 16px; font-weight: 900; cursor: pointer;
  color: #2a1a05; letter-spacing: 2px; background: linear-gradient(180deg, #fff1b8 0%, #f2c45a 45%, #cf9230 100%);
  box-shadow: 0 3px 0 #7a5317, 0 6px 12px rgba(0,0,0,.5); text-shadow: 0 1px 0 #fff3c9; }
.btn:active { transform: translateY(2px); box-shadow: 0 1px 0 #7a5317; }
.btn-sub { width: 100%; border: 2px solid #b9b3c9; border-radius: 4px; padding: 10px; font-size: 14px; font-weight: 800; cursor: pointer;
  color: #f2eefa; background: linear-gradient(180deg, #7b7590, #4e4962 60%, #3a3549); margin-top: 8px; text-decoration: none; display: block; text-align: center; box-shadow: 0 3px 0 #23202e; }
.acc-item { background: rgba(15,13,27,.82); border: 1px solid #6b5330; border-radius: 4px; padding: 9px 11px; margin-bottom: 7px; display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.acc-item.cur { border-color: #e2c27a; box-shadow: inset 0 0 10px rgba(226,194,122,.16); }
.acc-name { font-weight: 800; font-size: 13.5px; color: #fff6e0; }
.acc-item.cur .acc-name { color: #ffd77a; }
.acc-meta { font-size: 11.5px; color: #b9a98a; margin-top: 2px; }
.btn-mini { border: 1.5px solid #fff0c2; border-radius: 3px; padding: 6px 11px; font-size: 12px; font-weight: 900; cursor: pointer; white-space: nowrap;
  color: #2a1a05; background: linear-gradient(180deg, #ffe79e, #dfb046 58%, #be8322); box-shadow: 0 2px 0 #6b4712; }
.btn-mini.active { color: #ffe7a8; border-color: #d6b36a; background: linear-gradient(180deg, #6b2956, #431839); box-shadow: 0 2px 0 #230c1e; }
.quick-row { display: flex; justify-content: space-between; align-items: center; margin-top: 6px; font-size: 12px; color: #b9a98a; }
.link-chip { background: rgba(216,169,64,.14); border: 1px solid #8c6c34; color: #ffd77a; border-radius: 3px; padding: 4px 8px; font-size: 11.5px; font-weight: 700; cursor: pointer; }
.dp-card { background: rgba(0,0,0,.3); border: 1px solid #4b3f63; border-radius: 3px; padding: 11px; margin-bottom: 11px; font-size: 12.5px; line-height: 1.6; }
.msg { display: none; margin-bottom: 12px; padding: 10px 12px; border-radius: 3px; font-size: 13px; font-weight: 700; line-height: 1.5; }
.msg.ok { display: block; background: rgba(216,169,64,.16); border: 1px solid #d8a940; color: #ffe7a8; }
.msg.err { display: block; background: rgba(190,40,80,.2); border: 1px solid #e0507a; color: #ffc6d6; }
.foot { text-align: center; font-size: 11px; color: #8d809f; margin-top: 12px; }
</style>
</head>
<body>
<div class="frame">
  <div class="ribbon">契约者登录</div>
  <div class="sub">DESTINY CHILD · 账号登录 / 注册新契约</div>
  <div class="cur-box" id="curBox">正在连接契约服务器……</div>
  <div id="msgBox" class="msg"></div>
  <div class="tabs">
    <div class="tab active" onclick="swTab(0)">登 录</div>
    <div class="tab" id="tabReg" onclick="swTab(2)">注册 / 切换</div>
    <div class="tab" id="tabDp" onclick="swTab(1)">数据包</div>
  </div>
  <div class="panel active" id="p0">
    <label>账号</label>
    <input type="text" id="lUser" placeholder="请输入您的账号">
    <label>密码</label>
    <input type="password" id="lPass" placeholder="请输入密码">
    <div style="display:flex;justify-content:space-between;align-items:center;margin:0 0 13px;">
      <label class="chk-row" for="lSave" style="margin:0;"><input type="checkbox" id="lSave" checked><span>记住我（下次自动登录）</span></label>
      <button type="button" id="btnFillMaster" class="link-chip" onclick="fillMaster()">填入主号 master</button>
    </div>
    <button class="btn" onclick="doLogin()">登 录</button>
  </div>
  <div class="panel" id="p1">
    <div class="dp-card" id="dpInfoBox">正在读取数据包信息……</div>
    <a id="dpDownloadBtn" href="/datapack/dc_master_love_r9_datapack.tar.gz" class="btn" style="display:block;text-align:center;text-decoration:none;margin-bottom:10px;">下载最新数据包</a>
    <label>导入本地数据包 (.tar.gz / .zip / .pck)</label>
    <input type="file" id="dpFileInput" accept=".gz,.tgz,.zip,.pck,.json" style="width:100%;background:#0f0d1b;padding:9px;border-radius:3px;border:1px dashed #b8924a;margin-bottom:8px;color:#d8c79f;font-size:12px;">
    <button class="btn-sub" onclick="uploadLocalDataPack()">上传并导入</button>
  </div>
  <div class="panel" id="p2">
    <label>新账号（2~32 位字母 / 数字 / 下划线 / 中文）</label>
    <input type="text" id="rUser" placeholder="请输入新账号名">
    <label>密码</label>
    <input type="password" id="rPass" placeholder="请设置登录密码（至少 4 位）">
    <label>昵称</label>
    <input type="text" id="rNick" placeholder="请输入游戏内昵称">
    <div id="rModeWrap">
      <label>开局方式</label>
      <select id="rMode">
        <option value="zero">Lv.1 从零开始（标准体验 · 逐步解锁）</option>
        <option value="max">Lv.100 全图鉴满配</option>
      </select>
    </div>
    <label class="chk-row" for="rSkipTut"><input type="checkbox" id="rSkipTut"><span>跳过新手教程（默认不勾选，从零开启完整引导）</span></label>
    <button class="btn" onclick="doRegister()" style="margin-bottom:14px;">创建账号</button>
    <div id="quickWrap">
      <label>已有账号快速切换</label>
      <div id="quickList">加载中……</div>
    </div>
  </div>
  <div class="foot">完成后点右上角【X】关闭本页，回到游戏点击【是】即可进入</div>
</div>

<script>
const QP = new URLSearchParams(location.search);
const SID = QP.get('sid') || '';

function escHtml(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
}

function fillMaster() {
  document.getElementById('lUser').value = 'master';
  document.getElementById('lPass').value = '123456';
}

// Restore locally saved credentials if available
try {
  const savedU = localStorage.getItem('dc_saved_user');
  const savedP = localStorage.getItem('dc_saved_pass');
  if (savedU) document.getElementById('lUser').value = savedU;
  if (savedP) document.getElementById('lPass').value = savedP;
} catch (e) {}

if (QP.get('tab') === 'register') swTab(2);

function swTab(idx) {
  document.querySelectorAll('.tab').forEach((el) => el.classList.toggle('active', el.getAttribute('onclick') === 'swTab(' + idx + ')'));
  document.querySelectorAll('.panel').forEach((el) => el.classList.toggle('active', el.id === 'p' + idx));
}

function showMsg(txt, ok=true) {
  const b = document.getElementById('msgBox');
  b.className = 'msg ' + (ok ? 'ok' : 'err');
  b.innerHTML = txt;
}

async function refreshAuthInfo() {
  try {
    const r = await fetch('/api/auth/info?sid=' + encodeURIComponent(SID));
    const d = await r.json();
    if (d.public_mode) {
      const elDp = document.getElementById('tabDp'); if (elDp) elDp.style.display = 'none';
      const elFm = document.getElementById('btnFillMaster'); if (elFm) elFm.style.display = 'none';
      const elQw = document.getElementById('quickWrap'); if (elQw) elQw.style.display = 'none';
      const elMw = document.getElementById('rModeWrap'); if (elMw) elMw.style.display = 'none';
      const elTr = document.getElementById('tabReg'); if (elTr) elTr.textContent = '注册新号';
    }
    if (d.current) {
      document.getElementById('curBox').innerHTML =
        `当前绑定：<b>${escHtml(d.current.username)}</b> · 昵称：<b>${escHtml(d.current.nickname)}</b> (#${d.current.nfguid} · Lv.${d.current.user_level})<br>` +
        `免密直连状态：<b>${d.auto_login ? '✅ 已开启（下次启动免输直进）' : '🔑 待登录确认（登录后自动开启）'}</b>`;
      if (!document.getElementById('lUser').value && d.current.username) {
        document.getElementById('lUser').value = d.current.username;
      }
    } else {
      document.getElementById('curBox').innerHTML =
        `当前状态：<b>未绑定账号</b><br>新玩家请点击下方【注册新号】创建专属契约，已有账号直接登录即可`;
    }
    if (d.datapack) {
      const dp = d.datapack;
      document.getElementById('dpInfoBox').innerHTML =
        `<div style="color:#ffd77a;font-weight:800;font-size:13.5px;margin-bottom:4px;">📦 ${escHtml(dp.title || '服务端核心数据包')}</div>` +
        `<div>版本号：<b>${escHtml(dp.version || 'v9.0')}</b> · 大小：<b>${escHtml(dp.package_size_mb || '?')} MB</b></div>` +
        `<div>更新时间：${escHtml(dp.updated_at || '-')}</div>` +
        `<div style="color:#9c8fb8;font-size:11px;word-break:break-all;margin-top:3px;">SHA256: ${escHtml((dp.package_sha256 || '').slice(0, 32))}...</div>`;
      if (dp.package_name) {
        document.getElementById('dpDownloadBtn').href = '/datapack/' + encodeURIComponent(dp.package_name);
      }
    }
    const q = document.getElementById('quickList');
    q.innerHTML = (d.accounts || []).map(a => `
      <div class="acc-item${a.is_active_bound ? ' cur' : ''}">
        <div>
          <div class="acc-name">
            ${escHtml(a.nickname || '候补生')} <span style="font-size:11.5px;color:#b9a98a">(@${escHtml(a.username)} · #${a.nfguid})</span>
          </div>
          <div class="acc-meta">Lv.${a.user_level} · ★5×${a.five_star_count}</div>
        </div>
        <button type="button" class="btn-mini${a.is_active_bound ? ' active' : ''}" data-nfg="${a.nfguid}" data-user="${escHtml(a.username)}" onclick="quickSwitch(Number(this.dataset.nfg), this.dataset.user)">
          ${a.is_active_bound ? '当前已绑定' : '切到此号'}
        </button>
      </div>
    `).join('');
  } catch (e) {
    showMsg('连接登录服务失败：' + escHtml(e.message || e), false);
  }
}

async function doLogin() {
  const u = document.getElementById('lUser').value.trim();
  const p = document.getElementById('lPass').value;
  if (!u) return showMsg('请输入账号名', false);
  const remember = document.getElementById('lSave').checked ? 1 : 0;
  try {
    const r = await fetch('/api/auth/login', {
      method: 'POST', headers: {'Content-Type':'application/json'},
      body: JSON.stringify({ username: u, password: p, sid: SID, auto_login: remember })
    });
    const d = await r.json();
    if (!d.ok) return showMsg(escHtml(d.error || '登录失败'), false);
    try {
      if (remember) {
        localStorage.setItem('dc_saved_user', u);
        localStorage.setItem('dc_saved_pass', p);
      } else {
        localStorage.removeItem('dc_saved_pass');
      }
    } catch (e) {}
    showMsg(`登录成功！已绑定【${escHtml(d.nickname)}】(#${d.nfguid})${remember ? '，并已开启下次自动直连' : ''}。<br>请关闭本页，回到游戏点击【是】进入游戏。`, true);
    refreshAuthInfo();
  } catch (e) {
    showMsg('请求异常：' + escHtml(e.message || e), false);
  }
}

async function doRegister() {
  const u = document.getElementById('rUser').value.trim();
  const p = document.getElementById('rPass').value;
  if (!u) return showMsg('请输入新账号名', false);
  try {
    const r = await fetch('/api/auth/register', {
      method: 'POST', headers: {'Content-Type':'application/json'},
      body: JSON.stringify({
        username: u,
        password: p,
        nickname: document.getElementById('rNick').value,
        start_mode: document.getElementById('rMode').value,
        skip_tutorial: document.getElementById('rSkipTut').checked ? 1 : 0,
        sid: SID,
        auto_login: 1
      })
    });
    const d = await r.json();
    if (!d.ok) return showMsg(escHtml(d.error || '注册失败'), false);
    try { localStorage.setItem('dc_saved_user', u); localStorage.setItem('dc_saved_pass', p); } catch (e) {}
    showMsg(`新账号【${escHtml(d.nickname)}】(#${d.nfguid}) 创建并保存成功！<br>请关闭本页，回到游戏点击【是】进入游戏。`, true);
    refreshAuthInfo();
  } catch (e) {
    showMsg('请求异常：' + escHtml(e.message || e), false);
  }
}

async function quickSwitch(nfguid, username) {
  try {
    const r = await fetch('/api/auth/quick_switch', {
      method: 'POST', headers: {'Content-Type':'application/json'},
      body: JSON.stringify({ nfguid, username, sid: SID, auto_login: 1 })
    });
    const d = await r.json();
    if (!d.ok) return showMsg(escHtml(d.error || '切换失败'), false);
    showMsg(`已切换并绑定为【${escHtml(d.nickname)}】(#${d.nfguid})！请关闭本页并在游戏内点击【是】进入。`, true);
    refreshAuthInfo();
  } catch (e) {
    showMsg('请求异常：' + escHtml(e.message || e), false);
  }
}

async function uploadLocalDataPack() {
  const inp = document.getElementById('dpFileInput');
  if (!inp.files || !inp.files.length) return showMsg('⚠️ 请先选择本地数据包文件 (.tar.gz / .zip / .pck)', false);
  const file = inp.files[0];
  showMsg(`⏳ 正在上传并导入数据包【${file.name}】(${(file.size/1048576).toFixed(2)} MB)...`, true);
  const r = await fetch('/api/datapack/import?filename=' + encodeURIComponent(file.name), {
    method: 'POST',
    headers: {'Content-Type': 'application/octet-stream'},
    body: file
  });
  const d = await r.json();
  if (!d.ok) return showMsg('❌ 导入失败: ' + d.error, false);
  showMsg(`✅ 本地数据包【${d.filename}】(${d.size_mb} MB) 已成功导入服务端并开放客户端同步！`, true);
  refreshAuthInfo();
}

refreshAuthInfo();
</script>
</body>
</html>
"""


# =============================================================================
# IN-GAME 4K CHIBI PICTORIAL NOTICE (/notice_pictorial)
# =============================================================================
NOTICE_HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
<title>天命之子画报特刊</title>
<style>
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
  font-family: "Microsoft YaHei", "PingFang SC", sans-serif;
  background: linear-gradient(180deg, #1d1230 0%, #101322 100%);
  color: #f6f7fb;
  padding: 12px;
}
.magazine {
  max-width: 680px; margin: 0 auto;
  background: #171b2d; border: 2px solid #f5b942; border-radius: 18px;
  overflow: hidden; box-shadow: 0 12px 34px rgba(0,0,0,0.55);
}
.mag-head {
  background: linear-gradient(135deg, #f5b942 0%, #ff6b9d 100%);
  color: #16121e; padding: 11px 16px; display: flex; justify-content: space-between; align-items: center;
}
.mag-head h1 { font-size: 17px; font-weight: 900; letter-spacing: 0.5px; }
.mag-badge { background: #16121e; color: #ffd166; font-size: 11px; font-weight: 800; padding: 4px 9px; border-radius: 99px; }
.poster-wrap { position: relative; width: 100%; background: #0e101a; border-bottom: 2px solid rgba(245,185,66,0.45); }
.poster-wrap img { width: 100%; display: block; height: auto; }
.mag-body { padding: 14px 16px; display: grid; gap: 11px; }
.sec {
  background: rgba(255,255,255,0.04); border: 1px solid rgba(245,185,66,0.28);
  border-radius: 12px; padding: 11px 13px;
}
.sec-title { font-size: 14px; font-weight: 800; color: #ffd166; margin-bottom: 5px; display: flex; justify-content: space-between; align-items: center; }
.sec p, .sec li { font-size: 12.5px; color: #dce3f5; line-height: 1.6; }
.sec ul { padding-left: 18px; }
.tool-bar { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 4px; }
.tbtn {
  flex: 1; min-width: 150px; border: none; border-radius: 9px; padding: 10px 12px;
  font-size: 12.5px; font-weight: 800; cursor: pointer; text-align: center; text-decoration: none;
}
.tbtn-pink { background: linear-gradient(135deg, #ff5c8d, #ff8552); color: #fff; }
.tbtn-blue { background: #264f78; color: #fff; border: 1px solid #4889cc; }
</style>
</head>
<body>
<div class="magazine">
  <div class="mag-head">
    <h1>★ 天命之子画报特刊 ★</h1>
    <span class="mag-badge">VOL.09 纯爱典藏号</span>
  </div>
  <div class="poster-wrap">
    <img src="/static/notice_chibi_4k.png" alt="Master纯爱Q版画报">
  </div>
  <div class="mag-body">
    <div class="sec">
      <div class="sec-title">
        <span>🎡 当期活动限定 UP 卡池实况</span>
        <span id="rotModeTag" style="font-size:11px;color:#3ddc97;">读取中...</span>
      </div>
      <p id="rotPoolText">正在同步服务端轮换卡池...</p>
    </div>

    <div class="sec">
      <div class="sec-title"><span>💖 版本核心纯爱指南</span><span>ALL-IN-ONE</span></div>
      <ul>
        <li><b>唯一主角纯爱线</b>：全主线与好感剧情不失忆、不散伙，全员天子与魔女红颜从始至终唯爱 <b>Master</b> 一人！</li>
        <li><b>看板娘点触直充 648</b>：在大厅轻触看板角色即可秒领 <b>¥648 豪华水晶+红石直充礼包</b>！</li>
        <li><b>全商店 & 通行证全通</b>：魔客商店、快闪店、M.R.S免广告商店、红石/魔镜/乱斗/裂界/皮肤商店及恶魔通行证(30阶)/任务通行证已全部打通！</li>
        <li><b>竞技场全女性人机</b>：恶魔争霸赛与无尽决斗已自动入驻 50 支全女性天子 AI 战队！</li>
      </ul>
    </div>

    <div class="tool-bar">
      <button class="tbtn tbtn-pink" onclick="logoutAutoLogin()">🔑 切换账号（下次启动弹出登录框）</button>
      <a class="tbtn tbtn-blue" href="/auth">📦 打开账号与数据包中心</a>
    </div>
    <div id="noticeMsg" style="font-size:12px;color:#3ddc97;text-align:center;font-weight:700;"></div>
  </div>
</div>
<script>
async function loadNoticeState() {
  try {
    const r = await fetch('/api/gacha_rotation');
    const d = await r.json();
    if (d.ok && d.rotation && d.rotation.active_pool) {
      const p = d.rotation.active_pool;
      document.getElementById('rotModeTag').innerText = d.rotation.mode_label;
      const remMin = Math.floor((d.rotation.remain_sec || 0) / 60);
      const remTxt = d.rotation.interval_sec > 0 ? `（距下期轮换约 ${Math.floor(remMin/60)}小时${remMin%60}分）` : '（后台手动固定中）';
      document.getElementById('rotPoolText').innerHTML =
        `<b style="color:#fff;">${p.title}</b><br>` +
        `五星总爆率：<b style="color:#ffd166;">${p.five_star_rate}%</b> · 当期UP占比：<b style="color:#ff7aa2;">${p.up_rate_pct}%</b> ${remTxt}`;
    }
  } catch (e) {}
}
async function logoutAutoLogin() {
  const r = await fetch('/api/auth/logout_auto', {method:'POST', headers:{'Content-Type':'application/json'}, body:'{}'});
  const d = await r.json();
  if (d.ok) {
    document.getElementById('noticeMsg').innerText = '✅ 已解除免密自动直连！下次重启游戏标题页将弹出账号密码登录框。';
  }
}
loadNoticeState();
</script>
</body>
</html>
"""


# =============================================================================
# FULL WEB ADMIN CONSOLE (/)
# =============================================================================
HTML_PAGE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>天命之子 · 全活动、人机排位与多账号GM管理中心</title>
<style>
:root {
  --bg: #0d0f17;
  --card: #161a27;
  --card2: #1e2436;
  --border: #2c3550;
  --gold: #f5b942;
  --pink: #ff5c8d;
  --green: #3ddc97;
  --blue: #58a6ff;
  --text: #eef1f8;
  --muted: #949eb8;
}
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
  font-family: -apple-system, BlinkMacSystemFont, "Microsoft YaHei", "PingFang SC", sans-serif;
  background: radial-gradient(circle at top, #1b2038 0%, var(--bg) 55%);
  color: var(--text);
  min-height: 100vh;
  padding-bottom: 60px;
}
header {
  background: rgba(22, 26, 39, 0.94);
  border-bottom: 1px solid var(--border);
  padding: 14px 24px;
  position: sticky; top: 0; z-index: 50;
  backdrop-filter: blur(10px);
  display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px;
}
.brand { display: flex; align-items: center; gap: 12px; }
.brand-badge {
  background: linear-gradient(135deg, var(--gold), #ff7b00);
  color: #111; font-weight: 900; padding: 6px 12px; border-radius: 8px; letter-spacing: 1px;
}
.brand h1 { font-size: 19px; font-weight: 700; }
.status-pill {
  display: inline-flex; align-items: center; gap: 8px;
  background: var(--card2); border: 1px solid var(--border);
  padding: 6px 14px; border-radius: 999px; font-size: 13px;
}
.dot { width: 10px; height: 10px; border-radius: 50%; background: #888; }
.dot.ok { background: var(--green); box-shadow: 0 0 8px var(--green); }
.dot.err { background: var(--pink); box-shadow: 0 0 8px var(--pink); }

.container { max-width: 1280px; margin: 22px auto; padding: 0 16px; display: grid; gap: 20px; }
.grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(380px, 1fr)); gap: 20px; }
.card {
  background: var(--card); border: 1px solid var(--border); border-radius: 14px;
  padding: 20px; box-shadow: 0 10px 28px rgba(0,0,0,0.35);
}
.card-title {
  font-size: 17px; font-weight: 700; margin-bottom: 6px;
  display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap;
  color: var(--gold);
}
.card-sub { font-size: 13px; color: var(--muted); margin-bottom: 14px; line-height: 1.5; }
label { display: block; font-size: 12px; color: var(--muted); margin-bottom: 5px; font-weight: 600; }
select, input[type="text"], input[type="number"], input[type="password"], textarea {
  width: 100%; background: var(--card2); color: var(--text);
  border: 1px solid var(--border); border-radius: 8px;
  padding: 9px 12px; font-size: 13px; outline: none; font-family: inherit;
}
select:focus, input:focus, textarea:focus { border-color: var(--gold); }
.form-row { margin-bottom: 12px; }
.range-wrap { display: flex; align-items: center; gap: 12px; }
.range-wrap input[type="range"] { flex: 1; accent-color: var(--gold); cursor: pointer; }
.range-val {
  min-width: 62px; text-align: center; font-weight: 800; color: var(--gold);
  background: var(--card2); padding: 6px 10px; border-radius: 8px; border: 1px solid var(--border);
}

.btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 6px;
  border: none; border-radius: 8px; padding: 9px 14px;
  font-size: 13px; font-weight: 700; cursor: pointer; transition: 0.15s;
}
.btn:disabled { opacity: 0.5; cursor: not-allowed; }
.btn-gold { background: linear-gradient(135deg, var(--gold), #ff922b); color: #151515; }
.btn-blue { background: #264f78; color: #fff; border: 1px solid #3b7bbf; }
.btn-green { background: #1c5e46; color: #eafff5; border: 1px solid #2ea87a; }
.btn-danger { background: #5a1f32; color: #ffdbe5; border: 1px solid #a8385b; }
.btn-ghost { background: var(--card2); color: var(--text); border: 1px solid var(--border); }
.btn-group { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }

.stat-grid {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(135px, 1fr)); gap: 10px; margin: 12px 0 14px;
}
.stat-box {
  background: var(--card2); border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px;
}
.stat-box .k { font-size: 12px; color: var(--muted); }
.stat-box .v { font-size: 15px; font-weight: 800; margin-top: 3px; color: #fff; }
.stat-box .v.gold { color: var(--gold); }
.stat-box .v.pink { color: var(--pink); }
.stat-box .v.blue { color: var(--blue); }

.scroll-box {
  max-height: 320px; overflow-y: auto; margin-top: 10px;
  border: 1px solid var(--border); border-radius: 10px; background: var(--card2);
}
.list-row {
  display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap;
  padding: 9px 13px; border-bottom: 1px solid rgba(255,255,255,0.05); font-size: 13px;
}
.list-row:last-child { border-bottom: none; }
.tag { display: inline-block; padding: 2px 7px; border-radius: 5px; font-size: 11px; font-weight: 700; margin-right: 4px; }
.tag-5 { background: #594112; color: #ffd466; border: 1px solid #b38324; }
.tag-4 { background: #3b2854; color: #d8b4fe; }
.tag-3 { background: #243b55; color: #93c5fd; }
.attr-1 { color: #60a5fa; } .attr-2 { color: #f87171; } .attr-3 { color: #4ade80; }
.attr-4 { color: #fde047; } .attr-5 { color: #c084fc; }

#toast {
  position: fixed; bottom: 24px; right: 24px; z-index: 999;
  background: #1f2937; color: #fff; border: 1px solid var(--gold);
  padding: 12px 20px; border-radius: 10px; box-shadow: 0 10px 25px rgba(0,0,0,0.5);
  display: none; font-size: 14px; font-weight: 600; max-width: 440px;
}
</style>
</head>
<body>
<header>
  <div class="brand">
    <span class="brand-badge">DESTINY CHILD</span>
    <h1>天命之子 · 全活动、人机排位与多账号管理控制台</h1>
  </div>
  <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
    <a href="/auth" target="_blank" class="btn btn-blue" style="text-decoration:none;">📱 打开游戏内登录/注册页 (/auth)</a>
    <div class="status-pill">
      <span id="srvDot" class="dot"></span>
      <span id="srvText">检测状态中...</span>
    </div>
    <button class="btn btn-ghost" onclick="loadAll()">刷新数据</button>
  </div>
</header>

<div class="container">
  <!-- Row 0: Scheduled Gacha Pool Rotation + Pass/Attendance + Data Pack Center -->
  <div class="grid-2">
    <div class="card">
      <div class="card-title">
        <span>🎡 活动限定卡池定时轮换控制台</span>
        <span id="gachaModeBadge" class="tag tag-5">加载中...</span>
      </div>
      <div class="card-sub">支持 <b>3小时轮换 / 1天轮换 / 7天轮换 / 自定义小时 / 手动固定</b>，与游戏内【召唤】活动池及 Q版画报实时联动，无需重启服务端即刻生效！</div>

      <div id="activePoolBanner" style="background:var(--card2);border:1px solid var(--gold);border-radius:10px;padding:11px 13px;margin-bottom:12px;font-size:13px;line-height:1.6;">
        正在读取当前生效的活动卡池...
      </div>

      <div class="btn-group" style="margin-bottom:12px;">
        <button class="btn btn-gold" onclick="setGachaInterval(10800)">⏱️ 设为 3 小时轮换</button>
        <button class="btn btn-blue" onclick="setGachaInterval(86400)">📅 设为 1 天轮换</button>
        <button class="btn btn-green" onclick="setGachaInterval(604800)">🗓️ 设为 7 天轮换</button>
        <button class="btn btn-ghost" onclick="promptCustomInterval()">🔧 自定义轮换时长</button>
        <button class="btn btn-danger" onclick="rotateNextPoolNow()">⏭️ 立即切到下一期卡池</button>
      </div>

      <div class="scroll-box" id="gachaPoolsBox" style="max-height:240px;"></div>
    </div>

    <div class="card">
      <div class="card-title">🎖️ 通行证奖励、每日签到与服务端数据包中心</div>
      <div class="card-sub">管理恶魔通行证 (Season 191 · 30阶豪华奖励)、任务通行证 (775~787)、每日签到记录及客户端数据包在线下发/本地导入。</div>

      <div style="background:var(--card2);border:1px solid var(--border);border-radius:10px;padding:12px;margin-bottom:12px;font-size:13px;line-height:1.6;">
        <div>🎖️ <b>恶魔通行证</b>：第 191 期已全局开启（直通 30 阶满阶 + 豪华付费轨解锁，领奖进度持久化入库）</div>
        <div>📜 <b>任务通行证</b>：第 775 ~ 787 期全任务链奖励常驻开放领取</div>
        <div>📅 <b>每日签到系统</b>：每日首登自动弹窗并发放 <b>1888钻+20万金币+1万玛瑙+888钻礼函</b>，同日重登绝不重复弹窗</div>
      </div>

      <div class="btn-group" style="margin-bottom:14px;">
        <button class="btn btn-gold" onclick="playerAction('reset_devil_pass')">🔄 重置当前号恶魔通行证领奖状态 (可重领30阶)</button>
        <button class="btn btn-blue" onclick="playerAction('reset_attendance_today')">📅 重置当前号今日签到状态 (重登可测签到)</button>
        <button class="btn btn-ghost" onclick="logoutAutoLoginAdmin()">🔑 设为下次启动弹出账号密码登录框</button>
        <a href="/notice_pictorial" target="_blank" class="btn btn-green" style="text-decoration:none;">🖼️ 预览游戏内 4K Q版画报 Notice</a>
      </div>

      <hr style="border:none;border-top:1px solid var(--border);margin:12px 0;">
      <div id="adminDpBox" style="font-size:12.5px;color:var(--muted);margin-bottom:8px;">正在读取托管数据包...</div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
        <a id="adminDpDl" href="/datapack/dc_master_love_r9_datapack.tar.gz" class="btn btn-blue" style="text-decoration:none;">☁️ 下载服务端数据包</a>
        <input type="file" id="adminDpFile" style="flex:1;min-width:180px;font-size:12px;">
        <button class="btn btn-gold" onclick="adminUploadDp()">📤 导入新数据包</button>
      </div>
    </div>
  </div>

  <!-- Row 1: Multi-Account Center & AI Bot Ranking Control -->
  <div class="grid-2">
    <div class="card">
      <div class="card-title">👤 多账号注册登录与客户端绑定管理</div>
      <div class="card-sub">游戏开局点击屏幕会弹出【账号登录中心】，也可在此直接注册新号、切换模拟器当前登录账号、改名、重置密码或封禁账号。</div>

      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:10px;">
        <input type="text" id="newAccUser" placeholder="新用户名 (如 player2)">
        <input type="password" id="newAccPass" value="123456" placeholder="登录密码">
        <input type="text" id="newAccNick" placeholder="游戏角色昵称">
        <select id="newAccMode">
          <option value="zero">🌱 Lv.1 零起步爽抽档</option>
          <option value="max">⚡ Lv.100 全图鉴满配档</option>
        </select>
      </div>
      <label style="display:flex;align-items:center;gap:8px;margin:0 0 10px;font-size:12.5px;color:var(--text);cursor:pointer;">
        <input type="checkbox" id="newAccSkipTut" style="width:16px;height:16px;"> <span>跳过新手教程（默认不勾选）</span>
      </label>
      <button class="btn btn-gold" style="width:100%;" onclick="adminCreateAccount()">➕ 创建新游戏账号并设为当前登录</button>

      <div class="scroll-box" id="accListBox"></div>
    </div>

    <div class="card">
      <div class="card-title">🤖 世界Boss / PVP争霸赛 / Raid 人机排位控制台</div>
      <div class="card-sub">内置 50 名全女性天子阵容 AI 人机，实时参与世界 Boss 每日/赛季榜、恶魔争霸赛 5v5 匹配与百强榜、拉格纳 Raid 助战与伤害榜。</div>

      <div class="btn-group" style="margin-bottom:12px;">
        <button class="btn btn-green" onclick="botAction('regen', 'easy')">🌱 重生 50 名新手友好人机</button>
        <button class="btn btn-gold" onclick="botAction('regen', 'standard')">⚖️ 重生 50 名标准梯度人机</button>
        <button class="btn btn-danger" onclick="botAction('regen', 'hard')">🔥 重生 50 名高难神仙人机</button>
        <button class="btn btn-blue" onclick="botAction('simulate_tick', '')">📈 模拟全服人机实时刷分 (+15%)</button>
      </div>

      <div class="scroll-box" id="botListBox" style="max-height:265px;"></div>
    </div>
  </div>

  <!-- Row 2: Raid/WorldBoss Season Switcher & Gacha Config -->
  <div class="grid-2">
    <div class="card">
      <div class="card-title">🔥 历代 57 期 Raid & 38 期世界 Boss 切换台</div>
      <div class="card-sub">支持全部历史活动与魔镜商店、兰菲商店、金币/经验/进化地下城全开，切换赛季后约 4 秒自动平滑重启生效。</div>

      <div class="form-row">
        <label>拉格纳 Raid 赛季（共 57 期 Boss）</label>
        <input type="text" id="raidFilter" placeholder="输入中文名筛选 Raid Boss（如：嫦娥、巴里、鲸鱼）..." oninput="filterSelect('raidSelect', window.RAIDS, this.value)" style="margin-bottom:6px;">
        <select id="raidSelect"></select>
      </div>

      <div class="form-row">
        <label>世界 Boss 试炼赛季（共 38 期 Boss）</label>
        <input type="text" id="worldFilter" placeholder="输入中文名筛选世界 Boss（如：火狐狸、小圆、红莲）..." oninput="filterSelect('worldSelect', window.WORLDS, this.value)" style="margin-bottom:6px;">
        <select id="worldSelect"></select>
      </div>
    </div>

    <div class="card">
      <div class="card-title">💎 无限爽抽卡爆率 & 养成模式控制</div>
      <div class="card-sub">客户端【召唤】页已汉化重绘全部 6 大卡池横幅（精选UP、常驻水晶、血石必出五星、金币福利、五星神装、五星魂卡）。</div>

      <div class="form-row">
        <label>水晶/金币池 五星天子出货率（官服原版 3%，血石池固定 100% 必出五星）</label>
        <div class="range-wrap">
          <input type="range" id="rateSlider" min="3" max="100" step="1" value="20" oninput="document.getElementById('rateVal').innerText = this.value + '%'">
          <span id="rateVal" class="range-val">20%</span>
        </div>
      </div>

      <div class="form-row">
        <label>新抽天子与装备养成模式（level_max）</label>
        <select id="levelMaxSelect">
          <option value="0">🌱 从零养成模式（抽到为 1 级初始态，体验升级升星乐趣）</option>
          <option value="1">⚡ 到手满配模式（新抽天子直接 6 星 60 级 +6 满觉醒，装备 +15）</option>
        </select>
      </div>

      <button class="btn btn-gold" id="btnSaveCfg" onclick="saveConfig()" style="width:100%;padding:12px;margin-top:8px;">
        🚀 应用活动赛季与抽卡设定（自动平滑重启后端 ~4秒）
      </button>
    </div>
  </div>

  <!-- Row 3: Selected Account GM Toolbox + Kanban + Mail Sender -->
  <div class="card">
    <div class="card-title">
      <span>👑 角色资源、排位积分、看板娘与邮件 GM 工具箱</span>
      <select id="accSelect" style="width:auto;min-width:260px;" onchange="renderSelectedAccount()"></select>
    </div>
    <div class="card-sub">修改货币、等级、看板或发送邮件后，在游戏内切换界面或打开邮箱即可立即看到效果。</div>

    <div class="stat-grid" id="accStats"></div>

    <div class="btn-group">
      <button class="btn btn-gold" onclick="playerAction('refill_currency')">💰 一键补满千万钻/血石/全活动代币 + 2000格背包</button>
      <button class="btn btn-green" onclick="playerAction('clean_fodder')">🧹 一键分解 1~4 星狗粮换玛瑙</button>
      <button class="btn btn-blue" onclick="setPlayerLevel(3)">🔓 设为 Lv.3 (解锁Raid/WB/竞技场)</button>
      <button class="btn btn-ghost" onclick="setPlayerLevel(1)">🌱 设为 Lv.1</button>
      <button class="btn btn-ghost" onclick="setPlayerLevel(100)">🔥 设为 Lv.100</button>
      <button class="btn btn-blue" onclick="playerAction('set_calm_mc_kanban', {mc_skin:'c000_01'})">🎩 设「沉稳黑西装男主」为看板</button>
      <button class="btn btn-ghost" onclick="playerAction('set_calm_mc_kanban', {mc_skin:'c000_13'})">🧥 设「干练马甲男主」为看板</button>
      <button class="btn btn-ghost" onclick="playerAction('set_calm_mc_kanban', {mc_skin:'c000_17'})">👓 设「知性眼镜男主」为看板</button>
      <button class="btn btn-ghost" onclick="editArenaScore()">🏆 修改玩家 PVP 争霸赛积分</button>
      <button class="btn btn-danger" onclick="resetZero()">🔄 重置该号为纯净 Lv.1 零起步</button>
      <button class="btn btn-ghost" onclick="unlockAllMax()">🌟 解锁该号全图鉴满配</button>
    </div>

    <hr style="border:none;border-top:1px solid var(--border);margin:16px 0;">

    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;align-items:end;">
      <div>
        <label>📬 发送中文福利邮件 · 标题</label>
        <input type="text" id="mailTitle" value="★ 管理员专属福利补给 ★">
      </div>
      <div>
        <label>邮件正文</label>
        <input type="text" id="mailText" value="亲爱的契约者，请查收管理员发放的专属福利附件！">
      </div>
      <div>
        <label>附件奖励类型</label>
        <select id="mailGift">
          <option value="1103:1103">🎫 五星天子必出召唤券 (1103)</option>
          <option value="1:2">💎 钻石 / 水晶</option>
          <option value="1:4">🩸 血石 (红石)</option>
          <option value="1:3">🪙 金币</option>
          <option value="1:5">🔮 玛瑙 (Onyx)</option>
          <option value="1:14">🪞 世界Boss魔镜碎片</option>
          <option value="1:11">⚔️ 拉格纳Raid代币</option>
          <option value="1:13">🏆 恶魔争霸赛奖牌</option>
        </select>
      </div>
      <div>
        <label>数量 & 发送对象</label>
        <div style="display:flex;gap:6px;">
          <input type="number" id="mailCount" value="10" min="1" style="width:90px;">
          <button class="btn btn-gold" onclick="sendMail(false)">发给当前号</button>
          <button class="btn btn-blue" onclick="sendMail(true)">全服群发</button>
        </div>
      </div>
    </div>
  </div>

  <!-- Row 3.5: World Boss Coop Sim & Lobby AI Mascot -->
  <div class="grid-2">
    <div class="card">
      <div class="card-title">
        <span>⚔️ 世界 BOSS 实时协作模拟控制台</span>
        <span id="wbStateBadge" class="tag tag-5">读取中...</span>
      </div>
      <div class="card-sub">后台每 5 秒轮询，按设定间隔随机指派 <code>dc_bots</code> 人机对当前 Phase 造成分段伤害并同步累加每日/赛季排行分数。</div>

      <div id="wbStateBanner" style="background:var(--card2);border:1px solid var(--border);border-radius:10px;padding:10px 12px;margin-bottom:11px;font-size:12.5px;line-height:1.6;">
        正在读取世界 BOSS 实时状态...
      </div>

      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:10px;">
        <div>
          <label>协同模拟开关</label>
          <select id="wbSimEnabled">
            <option value="1">✅ 开启自动人机协同讨伐</option>
            <option value="0">⏸️ 暂停自动协同（仅手动/玩家打）</option>
          </select>
        </div>
        <div>
          <label>攻击周期 (秒，建议 30~120)</label>
          <input type="number" id="wbSimInterval" value="45" min="10" max="3600">
        </div>
        <div>
          <label>单轮总伤害下限</label>
          <input type="number" id="wbSimMinDmg" value="900000" min="10000" step="50000">
        </div>
        <div>
          <label>单轮总伤害上限</label>
          <input type="number" id="wbSimMaxDmg" value="2800000" min="20000" step="50000">
        </div>
      </div>

      <div class="btn-group">
        <button class="btn btn-gold" onclick="saveWbSim()">💾 保存模拟设置</button>
        <button class="btn btn-blue" onclick="wbAction('tick_now')">⚡ 立即模拟一轮人机攻击</button>
        <button class="btn btn-ghost" onclick="wbAction('reset_phase')">🔄 重置 Phase HP</button>
      </div>
    </div>

    <div class="card">
      <div class="card-title">
        <span>💬 AI 看板娘对话设置（大厅原生气泡）</span>
        <span id="aiCfgBadge" class="tag tag-3">未启用</span>
      </div>
      <div class="card-sub">点击主页看板角色或每隔设定秒数，异步生成 1~2 句贴合角色口吻的中文纯爱台词（4 秒超时自动降级，绝不卡主页）。</div>

      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px;">
        <div>
          <label>实时 AI 对话开关</label>
          <select id="aiEnabled">
            <option value="0">🔇 默认关闭（仅点击走预设纯爱台词）</option>
            <option value="1">🤖 一键启用（点击+定时均实时生成）</option>
          </select>
        </div>
        <div>
          <label>不定时搭话间隔 (秒)</label>
          <input type="number" id="aiIdleSec" value="45" min="10" max="600">
        </div>
      </div>
      <div style="display:grid;grid-template-columns:2fr 1fr;gap:8px;margin-bottom:8px;">
        <div>
          <label>OpenAI 兼容 API Base URL</label>
          <input type="text" id="aiApiBase" placeholder="https://api.openai.com/v1">
        </div>
        <div>
          <label>Model 名称</label>
          <input type="text" id="aiModel" placeholder="gpt-4o-mini">
        </div>
      </div>
      <div class="form-row">
        <label>API Key（留空则保留已存密钥）</label>
        <input type="password" id="aiApiKey" placeholder="sk-...">
      </div>
      <div class="form-row">
        <label>额外人设指令</label>
        <input type="text" id="aiPersona" placeholder="始终称呼Master，温柔且带有各自性格...">
      </div>

      <div class="btn-group">
        <button class="btn btn-gold" onclick="saveLobbyAiConfig()">💾 保存 AI 设置</button>
        <button class="btn btn-green" onclick="testLobbyAiTalk()">🧪 测试生成一句话</button>
      </div>
      <div id="aiTestOut" style="margin-top:8px;font-size:12.5px;color:#9ef5cc;min-height:18px;"></div>
    </div>
  </div>

  <!-- Row 4: Child Search & Snapshots -->
  <div class="grid-2">
    <div class="card">
      <div class="card-title">🎴 2,729 全汉化天子检索与定向发放</div>
      <div class="card-sub">支持按中文名（如：嫦娥、莫娜、巴里、伊芙、达比）或编号（如 c576）搜索并直接发入选中账号背包。</div>

      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <input type="text" id="childQuery" placeholder="输入天子中文名 / c编号..." style="flex:2;min-width:150px;" onkeydown="if(event.key==='Enter')searchChilds()">
        <select id="childGrade" style="flex:1;min-width:90px;" onchange="searchChilds()">
          <option value="">全部星级</option>
          <option value="5" selected>★5 五星</option>
          <option value="4">★4 四星</option>
          <option value="3">★3 三星</option>
        </select>
        <select id="childGrantMode" style="flex:1;min-width:115px;">
          <option value="0">Lv.1 初始态</option>
          <option value="1">6星满级+6</option>
        </select>
        <button class="btn btn-gold" onclick="searchChilds()">搜索</button>
      </div>

      <div class="scroll-box" id="childResults"></div>
    </div>

    <div class="card">
      <div class="card-title">💾 数据库存档快照备份与一键无损回档</div>
      <div class="card-sub">包含全部账号、抽卡记录、人机排行与活动状态，随时备份或一键回档。</div>

      <div style="display:flex;gap:8px;">
        <input type="text" id="backupTag" placeholder="输入存档备注名（如：纯爱汉化初始档）">
        <button class="btn btn-blue" onclick="createBackup()" style="white-space:nowrap;">➕ 新建快照</button>
      </div>

      <div class="scroll-box" id="backupList"></div>
    </div>
  </div>
</div>

<div id="toast"></div>

<script>
window.RAIDS = [];
window.WORLDS = [];
window.ACCOUNTS = [];

function showToast(msg, isErr=false) {
  const el = document.getElementById('toast');
  el.style.borderColor = isErr ? '#ff5c8d' : '#f5b942';
  el.innerText = msg;
  el.style.display = 'block';
  clearTimeout(window._toastTimer);
  window._toastTimer = setTimeout(() => { el.style.display = 'none'; }, 4200);
}

async function api(path, method='GET', body=null) {
  const opts = { method, headers: {'Content-Type': 'application/json'} };
  if (body) opts.body = JSON.stringify(body);
  const r = await fetch(path, opts);
  const data = await r.json();
  if (!r.ok || data.ok === false) throw new Error(data.error || '请求失败');
  return data;
}

function filterSelect(selId, items, kw, keepVal=null) {
  const sel = document.getElementById(selId);
  const cur = keepVal !== null ? String(keepVal) : sel.value;
  const q = (kw || '').trim().toLowerCase();
  sel.innerHTML = '';
  items.forEach(it => {
    if (!q || it.name.toLowerCase().includes(q) || String(it.id).includes(q)) {
      const opt = document.createElement('option');
      opt.value = it.id;
      opt.textContent = `[#${it.id}] ${it.name}`;
      sel.appendChild(opt);
    }
  });
  if ([...sel.options].some(o => o.value === cur)) sel.value = cur;
}

function fmtNum(n) { return Number(n || 0).toLocaleString(); }
function curNfguid() { return document.getElementById('accSelect').value || '24'; }

function renderSelectedAccount() {
  const nfg = curNfguid();
  const acc = window.ACCOUNTS.find(a => String(a.nfguid) === String(nfg)) || window.ACCOUNTS[0];
  const box = document.getElementById('accStats');
  if (!acc) {
    box.innerHTML = '<div style="color:var(--muted)">暂无账号</div>';
    return;
  }
  box.innerHTML = `
    <div class="stat-box"><div class="k">账号 / 昵称</div><div class="v">${acc.username} · ${acc.nickname || '候补生'} (#${acc.nfguid})</div></div>
    <div class="stat-box"><div class="k">等级 / 状态</div><div class="v gold">Lv.${acc.user_level} ${acc.is_active_bound?'[当前绑定]':''}</div></div>
    <div class="stat-box"><div class="k">持有天子 (★5+)</div><div class="v">${acc.character_count} (${acc.five_star_count})</div></div>
    <div class="stat-box"><div class="k">钻石 / 血石</div><div class="v blue">${fmtNum(acc.gem)} / ${fmtNum(acc.blood_gem)}</div></div>
    <div class="stat-box"><div class="k">金币 / 玛瑙</div><div class="v gold">${fmtNum(acc.gold)} / ${fmtNum(acc.onyx)}</div></div>
    <div class="stat-box"><div class="k">PVP争霸赛积分</div><div class="v pink">${fmtNum(acc.arena_score)} (${acc.arena_win||0}胜)</div></div>
    <div class="stat-box"><div class="k">今日世界Boss伤害</div><div class="v">${fmtNum(acc.wb_daily_damage)}</div></div>
    <div class="stat-box"><div class="k">Raid最高伤害</div><div class="v">${fmtNum(acc.raid_damage)}</div></div>
  `;
}

async function loadAll() {
  try {
    const st = await api('/api/status');
    const dot = document.getElementById('srvDot');
    const txt = document.getElementById('srvText');
    if (st.healthy) {
      dot.className = 'dot ok';
      txt.innerText = `后端在线 (:8080) | 当前登录 #${st.active_nfguid}(${st.active_username}) | Raid #${st.config.raid} · WB #${st.config.world}`;
    } else {
      dot.className = 'dot err';
      txt.innerText = '游戏服务正在启动或未就绪';
    }
    window.RAIDS = st.raids;
    window.WORLDS = st.worlds;
    filterSelect('raidSelect', window.RAIDS, document.getElementById('raidFilter').value, st.config.raid);
    filterSelect('worldSelect', window.WORLDS, document.getElementById('worldFilter').value, st.config.world);
    document.getElementById('levelMaxSelect').value = String(st.config.level_max);
    document.getElementById('rateSlider').value = st.config.five_star_rate;
    document.getElementById('rateVal').innerText = st.config.five_star_rate + '%';

    window.ACCOUNTS = st.accounts || [];
    const accSel = document.getElementById('accSelect');
    const prevAcc = accSel.value || String(st.active_nfguid);
    accSel.innerHTML = '';
    window.ACCOUNTS.forEach(a => {
      const o = document.createElement('option');
      o.value = a.nfguid;
      o.textContent = `${a.is_active_bound?'🟢 ':''}${a.nickname || '玩家'} (@${a.username} · #${a.nfguid} · Lv.${a.user_level})`;
      accSel.appendChild(o);
    });
    if (prevAcc && [...accSel.options].some(o => o.value === String(prevAcc))) accSel.value = String(prevAcc);
    renderSelectedAccount();

    // Render Multi-Account Management List
    document.getElementById('accListBox').innerHTML = window.ACCOUNTS.map(a => `
      <div class="list-row">
        <div>
          <b style="color:${a.is_active_bound?'#3ddc97':'#fff'}">${a.nickname || '候补生'}</b>
          <span style="color:var(--muted);margin-left:6px;">@${a.username} · #${a.nfguid} · Lv.${a.user_level} · ★5×${a.five_star_count}</span>
          ${a.acc_status === 0 ? '<span class="tag" style="background:#5a1f32;color:#ffb3c9;">已封禁</span>' : ''}
        </div>
        <div style="display:flex;gap:5px;flex-wrap:wrap;">
          <button class="btn ${a.is_active_bound?'btn-green':'btn-gold'}" style="padding:5px 9px;font-size:12px;" onclick="switchActiveAcc(${a.nfguid}, '${a.username}')">${a.is_active_bound?'当前已绑定':'切到此号'}</button>
          <button class="btn btn-ghost" style="padding:5px 9px;font-size:12px;" onclick="renameAcc(${a.nfguid}, '${(a.nickname||'').replace(/'/g,'')}')">改名</button>
          <button class="btn btn-ghost" style="padding:5px 9px;font-size:12px;" onclick="resetAccPw(${a.nfguid}, '${a.username}')">改密</button>
          <button class="btn btn-danger" style="padding:5px 9px;font-size:12px;" onclick="toggleBanAcc(${a.nfguid}, ${a.acc_status===0?1:0})">${a.acc_status===0?'解封':'封禁'}</button>
        </div>
      </div>
    `).join('');

    // Render Bots List
    document.getElementById('botListBox').innerHTML = (st.bots || []).map((b, idx) => `
      <div class="list-row">
        <div>
          <span class="tag tag-5">#${idx+1}</span>
          <b>${b.nickname}</b>
          <span style="color:var(--muted);font-size:12px;margin-left:6px;">Lv.${b.level} · 队长:${b.leader_cn} · 战力:${fmtNum(b.party_power)}</span>
          <div style="font-size:11px;color:#9aa5c4;margin-top:2px;">PVP积分: <b style="color:#ff5c8d">${b.arena_score}</b> | 世界Boss: <b style="color:#f5b942">${fmtNum(b.wb_daily_damage)}</b> | Raid: <b>${fmtNum(b.raid_damage)}</b></div>
        </div>
        <button class="btn btn-ghost" style="padding:5px 9px;font-size:12px;" onclick="editBot(${b.bot_id}, '${b.nickname}', ${b.arena_score}, ${b.wb_daily_damage})">编辑</button>
      </div>
    `).join('');

    // Render Scheduled Gacha Rotation & DataPack
    if (st.gacha_rotation) {
      const gr = st.gacha_rotation;
      document.getElementById('gachaModeBadge').innerText = gr.mode_label;
      const ap = gr.active_pool;
      const remMin = Math.floor((gr.remain_sec || 0) / 60);
      document.getElementById('activePoolBanner').innerHTML = ap ? (
        `<div>🟢 <b>当前生效卡池</b>：<span style="color:var(--gold);font-weight:800;">${ap.title}</span> (Group #${ap.group_idx})</div>` +
        `<div>五星总出货率：<b>${ap.five_star_rate}%</b> · UP角色占五星权重：<b>${ap.up_rate_pct}%</b> · UP阵容：${(ap.up_char_names||[]).join(' / ') || '全五星均摊'}</div>` +
        `<div style="color:var(--muted);font-size:12px;">下次自动切换时间：${gr.next_rotate_str} ${gr.interval_sec > 0 ? `(剩余 ${Math.floor(remMin/60)}h ${remMin%60}m)` : ''}</div>`
      ) : '暂无启用卡池';

      document.getElementById('gachaPoolsBox').innerHTML = (gr.pools || []).map(p => `
        <div class="list-row">
          <div>
            ${p.is_active ? '<span class="tag" style="background:#1c5e46;color:#9ef5cc;">当前生效</span>' : `<span class="tag tag-3">#${p.pool_id}</span>`}
            <b style="color:${p.is_enabled ? '#fff' : '#777'}">${p.title}</b>
            <div style="font-size:11.5px;color:var(--muted);margin-top:2px;">
              ★5爆率: <b style="color:var(--gold)">${p.five_star_rate}%</b> | UP权重: <b>${p.up_rate_pct}%</b> | UP天子: ${(p.up_char_names||[]).join('、') || '全图鉴五星'}
            </div>
          </div>
          <div style="display:flex;gap:5px;flex-wrap:wrap;">
            <button class="btn btn-gold" style="padding:4px 9px;font-size:12px;" onclick="pinPoolNow(${p.pool_id})">固定此池</button>
            <button class="btn btn-ghost" style="padding:4px 9px;font-size:12px;" onclick="editPoolRates(${p.pool_id}, '${p.title.replace(/'/g,'')}', ${p.five_star_rate}, ${p.up_rate_pct}, '${p.up_char_ids||''}')">改爆率/UP</button>
            <button class="btn ${p.is_enabled?'btn-danger':'btn-green'}" style="padding:4px 9px;font-size:12px;" onclick="togglePoolEnable(${p.pool_id}, ${p.is_enabled?0:1})">${p.is_enabled?'停用':'启用'}</button>
          </div>
        </div>
      `).join('');
    }

    if (st.datapack) {
      const dp = st.datapack;
      document.getElementById('adminDpBox').innerHTML =
        `📦 当前托管数据包：<b style="color:#fff">${dp.package_name || 'dc_master_love_r9_datapack.tar.gz'}</b> (${dp.package_size_mb || '?'} MB · 更新于 ${dp.updated_at || '-'})`;
      if (dp.package_name) document.getElementById('adminDpDl').href = '/datapack/' + encodeURIComponent(dp.package_name);
    }

    // Render World Boss Coop State & Lobby AI Config
    if (st.wb_state) {
      const wb = st.wb_state;
      document.getElementById('wbStateBadge').innerText = `Cycle #${wb.cycle || 1} · Phase ${wb.cur_phase || 1}/${wb.max_phase || 20}`;
      document.getElementById('wbStateBanner').innerHTML =
        `<div>👹 <b>${wb.season_name || '世界BOSS'}</b> · 讨伐人次：<b>${fmtNum(wb.join_count)}</b> · 当前单阶段HP：<b style="color:var(--gold)">${fmtNum(wb.remain_cur_hp)} / ${fmtNum(wb.one_max_hp)}</b></div>`;
      const setIfIdle = (id, val) => { const el = document.getElementById(id); if (el && document.activeElement !== el) el.value = val; };
      setIfIdle('wbSimEnabled', String(wb.sim_enabled ? 1 : 0));
      setIfIdle('wbSimInterval', String(wb.sim_interval_sec || 45));
      setIfIdle('wbSimMinDmg', String(wb.sim_min_dmg || 900000));
      setIfIdle('wbSimMaxDmg', String(wb.sim_max_dmg || 2800000));
    }
    if (st.lobby_ai_config) {
      const ai = st.lobby_ai_config;
      const bg = document.getElementById('aiCfgBadge');
      bg.innerText = ai.enabled ? (ai.has_api_key ? '🤖 AI已启用' : '⚠️ 已启用(缺Key)') : '预设模式';
      bg.className = 'tag ' + (ai.enabled ? 'tag-5' : 'tag-3');
      const setIfIdle = (id, val) => { const el = document.getElementById(id); if (el && document.activeElement !== el) el.value = val; };
      setIfIdle('aiEnabled', String(ai.enabled ? 1 : 0));
      setIfIdle('aiIdleSec', String(ai.idle_sec || 45));
      setIfIdle('aiApiBase', ai.api_base || '');
      setIfIdle('aiModel', ai.model || '');
      setIfIdle('aiPersona', ai.persona || '');
      const keyEl = document.getElementById('aiApiKey');
      if (keyEl && document.activeElement !== keyEl && !keyEl.value && ai.api_key_masked) {
        keyEl.placeholder = '已存密钥: ' + ai.api_key_masked + ' (留空不改)';
      }
    }

    // Render Backups
    document.getElementById('backupList').innerHTML = (st.backups || []).map(b => `
      <div class="list-row">
        <div>
          <div style="font-weight:700;">${b.label}</div>
          <div style="font-size:12px;color:var(--muted);">${b.mtime} · ${b.size_mb} MB</div>
        </div>
        <div style="display:flex;gap:6px;">
          <button class="btn btn-green" style="padding:5px 10px;font-size:12px;" onclick="restoreBackup('${b.name}')">恢复此档</button>
          ${b.builtin ? '' : `<button class="btn btn-danger" style="padding:5px 10px;font-size:12px;" onclick="deleteBackup('${b.name}')">删除</button>`}
        </div>
      </div>
    `).join('');
  } catch (e) {
    showToast('加载失败: ' + e.message, true);
  }
}

async function adminCreateAccount() {
  try {
    const res = await api('/api/auth/register', 'POST', {
      username: document.getElementById('newAccUser').value,
      password: document.getElementById('newAccPass').value,
      nickname: document.getElementById('newAccNick').value,
      start_mode: document.getElementById('newAccMode').value,
      skip_tutorial: document.getElementById('newAccSkipTut').checked ? 1 : 0,
    });
    document.getElementById('newAccUser').value = '';
    document.getElementById('newAccNick').value = '';
    showToast(`🎉 已创建并绑定新账号【${res.nickname}】(#${res.nfguid})！`);
    await loadAll();
  } catch (e) { showToast(e.message, true); }
}

async function switchActiveAcc(nfguid, username) {
  try {
    const res = await api('/api/auth/quick_switch', 'POST', { nfguid, username });
    showToast(`✅ 模拟器当前登录账号已切换为【${res.nickname}】(#${res.nfguid})！退回标题重进即生效！`);
    await loadAll();
  } catch (e) { showToast(e.message, true); }
}

async function renameAcc(nfguid, oldNick) {
  const nick = prompt('请输入新的角色中文昵称：', oldNick);
  if (!nick) return;
  try {
    await api('/api/account_manage', 'POST', { action: 'rename', nfguid, nickname: nick });
    showToast('✅ 昵称已更新！');
    await loadAll();
  } catch (e) { showToast(e.message, true); }
}

async function resetAccPw(nfguid, username) {
  const pw = prompt(`请输入账号 @${username} 的新密码：`, '123456');
  if (!pw) return;
  try {
    await api('/api/account_manage', 'POST', { action: 'passwd', nfguid, password: pw });
    showToast('✅ 密码已重置！');
  } catch (e) { showToast(e.message, true); }
}

async function toggleBanAcc(nfguid, status) {
  try {
    await api('/api/account_manage', 'POST', { action: 'status', nfguid, status });
    showToast(status === 0 ? '🚫 账号已封禁' : '✅ 账号已解封');
    await loadAll();
  } catch (e) { showToast(e.message, true); }
}

async function botAction(action, preset) {
  try {
    const res = await api('/api/bot_manage', 'POST', { action, preset });
    showToast('✅ ' + res.message);
    await loadAll();
  } catch (e) { showToast(e.message, true); }
}

async function editBot(bot_id, oldNick, oldScore, oldWb) {
  const nick = prompt('修改人机昵称：', oldNick);
  if (nick === null) return;
  const sc = prompt('修改人机 PVP 争霸赛积分：', oldScore);
  if (sc === null) return;
  const wb = prompt('修改人机世界 Boss 每日伤害：', oldWb);
  if (wb === null) return;
  try {
    await api('/api/bot_manage', 'POST', { action: 'edit_one', bot_id, nickname: nick, arena_score: Number(sc), wb_daily_damage: Number(wb) });
    showToast('✅ 人机数据已保存！');
    await loadAll();
  } catch (e) { showToast(e.message, true); }
}

async function editArenaScore() {
  const sc = prompt('请输入当前选中角色的新 PVP 争霸赛积分（如 5000）：', '3500');
  if (!sc) return;
  playerAction('set_arena_score', { score: Number(sc) });
}

async function sendMail(allUsers=false) {
  const [rtype, ridx] = document.getElementById('mailGift').value.split(':').map(Number);
  try {
    const res = await api('/api/send_mail', 'POST', {
      nfguid: allUsers ? 'ALL' : curNfguid(),
      title: document.getElementById('mailTitle').value,
      text: document.getElementById('mailText').value,
      reward_type: rtype,
      reward_idx: ridx,
      reward_count: Number(document.getElementById('mailCount').value || 1),
    });
    showToast('✅ ' + res.message);
  } catch (e) { showToast(e.message, true); }
}

async function saveConfig() {
  const btn = document.getElementById('btnSaveCfg');
  btn.disabled = true;
  btn.innerText = '⏳ 正在保存配置并平滑重启游戏服务...';
  try {
    const res = await api('/api/save_config', 'POST', {
      raid: Number(document.getElementById('raidSelect').value),
      world: Number(document.getElementById('worldSelect').value),
      level_max: Number(document.getElementById('levelMaxSelect').value),
      five_star_rate: Number(document.getElementById('rateSlider').value),
    });
    showToast(`✅ 配置已生效！游戏服务重启耗时 ${res.elapsed}s`);
    await loadAll();
  } catch (e) {
    showToast('保存失败: ' + e.message, true);
  } finally {
    btn.disabled = false;
    btn.innerText = '🚀 应用活动赛季与抽卡设定（自动平滑重启后端 ~4秒）';
  }
}

async function playerAction(action, extra={}) {
  try {
    const res = await api('/api/player_action', 'POST', { nfguid: curNfguid(), action, ...extra });
    showToast('✅ ' + res.message);
    await loadAll();
  } catch (e) { showToast('操作失败: ' + e.message, true); }
}

function setPlayerLevel(lv) { playerAction('set_level', { level: lv }); }
function resetZero() {
  if (!confirm('确认将该账号重置为【纯净 Lv.1 从零开始】吗？（会自动先创建备份）')) return;
  playerAction('reset_zero');
}
function unlockAllMax() {
  if (!confirm('确认一键解锁该账号全图鉴 6星满级+6 天子吗？（会自动先创建备份）')) return;
  playerAction('unlock_all_max');
}

async function searchChilds() {
  const q = document.getElementById('childQuery').value;
  const grade = document.getElementById('childGrade').value;
  const res = await api(`/api/search_childs?q=${encodeURIComponent(q)}&grade=${encodeURIComponent(grade)}`);
  const box = document.getElementById('childResults');
  if (!res.items.length) {
    box.innerHTML = '<div style="padding:16px;color:var(--muted);text-align:center;">未找到匹配的天子</div>';
    return;
  }
  box.innerHTML = res.items.map(c => `
    <div class="list-row">
      <div>
        <span class="tag tag-${c.grade}">★${c.grade}</span>
        <b class="attr-${c.attr}">[${c.attr_cn}·${c.role_cn}]</b>
        <span style="font-weight:700;margin-left:4px;">${c.cn_name}</span>
        <span style="color:var(--muted);font-size:12px;margin-left:6px;">(${c.view_idx} / #${c.idx})</span>
      </div>
      <button class="btn btn-gold" style="padding:5px 11px;font-size:12px;" onclick="grantChild('${c.idx}', '${c.cn_name.replace(/'/g, '')}')">发放</button>
    </div>
  `).join('');
}

async function grantChild(idx, name) {
  const maxed = document.getElementById('childGrantMode').value === '1';
  try {
    await api('/api/grant_child', 'POST', { nfguid: curNfguid(), idx, maxed, count: 1 });
    showToast(`✅ 已发放【${name}】(${maxed ? '6星满配' : 'Lv.1初始'}) 到账号 #${curNfguid()}！`);
    await loadAll();
  } catch (e) { showToast('发放失败: ' + e.message, true); }
}

async function createBackup() {
  const tag = document.getElementById('backupTag').value || '手动快照';
  try {
    const res = await api('/api/backup_create', 'POST', { tag });
    document.getElementById('backupTag').value = '';
    showToast('✅ 已创建存档快照: ' + res.name);
    await loadAll();
  } catch (e) { showToast('备份失败: ' + e.message, true); }
}

async function restoreBackup(name) {
  if (!confirm(`确认恢复存档【${name}】吗？`)) return;
  try {
    await api('/api/backup_restore', 'POST', { name });
    showToast('✅ 已成功回档至: ' + name);
    await loadAll();
  } catch (e) { showToast('回档失败: ' + e.message, true); }
}

async function deleteBackup(name) {
  if (!confirm(`确认删除备份文件【${name}】吗？`)) return;
  try {
    await api('/api/backup_delete', 'POST', { name });
    showToast('🗑️ 已删除备份: ' + name);
    await loadAll();
  } catch (e) { showToast('删除失败: ' + e.message, true); }
}

async function setGachaInterval(sec) {
  try {
    const res = await api('/api/gacha_rotation', 'POST', { action: 'set_interval', interval_sec: sec });
    showToast('✅ ' + res.message);
    await loadAll();
  } catch (e) { showToast(e.message, true); }
}

async function promptCustomInterval() {
  const hrs = prompt('请输入自动轮换间隔小时数（如 3、6、12、24、168，输入 0 为关闭自动轮换）：', '6');
  if (hrs === null) return;
  const sec = Math.max(0, Math.round(Number(hrs) * 3600));
  await setGachaInterval(sec);
}

async function rotateNextPoolNow() {
  try {
    const res = await api('/api/gacha_rotation', 'POST', { action: 'rotate_next' });
    showToast('✅ ' + res.message);
    await loadAll();
  } catch (e) { showToast(e.message, true); }
}

async function pinPoolNow(pool_id) {
  try {
    const res = await api('/api/gacha_rotation', 'POST', { action: 'pin_pool', pool_id });
    showToast('✅ ' + res.message);
    await loadAll();
  } catch (e) { showToast(e.message, true); }
}

async function togglePoolEnable(pool_id, is_enabled) {
  try {
    const res = await api('/api/gacha_rotation', 'POST', { action: 'toggle_pool', pool_id, is_enabled });
    showToast('✅ ' + res.message);
    await loadAll();
  } catch (e) { showToast(e.message, true); }
}

async function editPoolRates(pool_id, oldTitle, oldFive, oldUp, oldChars) {
  const title = prompt('修改活动卡池标题：', oldTitle);
  if (title === null) return;
  const five = prompt('修改该池五星总出货率 (1~100%)：', oldFive);
  if (five === null) return;
  const up = prompt('修改当期 UP 天子占五星权重 (1~100%)：', oldUp);
  if (up === null) return;
  const chars = prompt('修改 UP 天子编号列表（英文逗号分隔，留空为全五星均摊）：', oldChars);
  if (chars === null) return;
  try {
    const res = await api('/api/gacha_rotation', 'POST', {
      action: 'edit_pool', pool_id, title, five_star_rate: Number(five), up_rate_pct: Number(up), up_char_ids: chars
    });
    showToast('✅ ' + res.message);
    await loadAll();
  } catch (e) { showToast(e.message, true); }
}

async function logoutAutoLoginAdmin() {
  try {
    await api('/api/auth/logout_auto', 'POST', {});
    showToast('✅ 已重置！模拟器下次启动标题界面将弹出账号密码登录框！');
  } catch (e) { showToast(e.message, true); }
}

async function adminUploadDp() {
  const inp = document.getElementById('adminDpFile');
  if (!inp.files || !inp.files.length) return showToast('请先选择本地数据包文件', true);
  const f = inp.files[0];
  showToast('⏳ 正在上传数据包 ' + f.name + ' ...');
  const r = await fetch('/api/datapack/import?filename=' + encodeURIComponent(f.name), {
    method: 'POST', headers: {'Content-Type': 'application/octet-stream'}, body: f
  });
  const d = await r.json();
  if (!d.ok) return showToast(d.error, true);
  showToast(`✅ 数据包 ${d.filename} (${d.size_mb} MB) 已导入托管！`);
  await loadAll();
}

async function saveWbSim() {
  try {
    const res = await api('/api/wb_sim', 'POST', {
      action: 'set_config',
      sim_enabled: Number(document.getElementById('wbSimEnabled').value),
      sim_interval_sec: Number(document.getElementById('wbSimInterval').value),
      sim_min_dmg: Number(document.getElementById('wbSimMinDmg').value),
      sim_max_dmg: Number(document.getElementById('wbSimMaxDmg').value),
    });
    showToast('✅ ' + res.message);
    await loadAll();
  } catch (e) { showToast(e.message, true); }
}

async function wbAction(action) {
  try {
    const res = await api('/api/wb_sim', 'POST', { action });
    showToast('✅ ' + res.message);
    await loadAll();
  } catch (e) { showToast(e.message, true); }
}

async function saveLobbyAiConfig() {
  try {
    await api('/api/lobby_ai_config', 'POST', {
      enabled: Number(document.getElementById('aiEnabled').value),
      idle_sec: Number(document.getElementById('aiIdleSec').value),
      api_base: document.getElementById('aiApiBase').value,
      api_key: document.getElementById('aiApiKey').value,
      model: document.getElementById('aiModel').value,
      persona: document.getElementById('aiPersona').value,
    });
    document.getElementById('aiApiKey').value = '';
    showToast('✅ 已保存「AI 看板娘对话」设置！');
    await loadAll();
  } catch (e) { showToast(e.message, true); }
}

async function testLobbyAiTalk() {
  const out = document.getElementById('aiTestOut');
  out.innerText = '⏳ 正在测试生成台词...';
  try {
    await saveLobbyAiConfig();
    const res = await api('/api/lobby_ai_talk', 'POST', {
      nfguid: curNfguid(), char_idx: '10100002', skin_id: 'c002_01', bg_idx: 1, trigger: 'tap', force_ai: true
    });
    const tag = res.source === 'live_ai' ? '🤖 实时AI' : ('📜 预设降级' + (res.error_msg ? ' (' + res.error_msg + ')' : ''));
    out.innerText = `[${tag}] ${res.char_name}: “${res.text}”`;
  } catch (e) {
    out.innerText = '❌ 测试失败: ' + e.message;
  }
}

loadAll();
searchChilds();
</script>
</body>
</html>
"""


DOWNLOAD_HTML = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>天命之子 修改版 · 官方下载与资源中心</title>
<style>
*{box-sizing:border-box}
body{margin:0;min-height:100vh;background:#0d0f18;color:#eef2ff;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei",sans-serif;padding:24px 16px;display:flex;justify-content:center}
.wrap{width:100%;max-width:680px}
.card{background:#171b29;border:1px solid #3d3422;border-radius:14px;padding:24px;margin-bottom:16px;box-shadow:0 12px 32px rgba(0,0,0,.45)}
h1{margin:0 0 8px;color:#f5c451;font-size:24px;text-align:center}
.sub{text-align:center;color:#9ba6be;font-size:13px;margin-bottom:20px;line-height:1.6}
.btn{display:block;width:100%;padding:13px 16px;border-radius:8px;text-align:center;text-decoration:none;font-weight:800;font-size:15px;margin-bottom:10px;transition:opacity .15s}
.btn:hover{opacity:.9}
.btn-gold{background:linear-gradient(180deg,#ffe494,#f0be4a 55%,#cf9230);color:#1d1406}
.btn-blue{background:#2b4372;color:#f1f6ff;border:1px solid #4868a8}
.btn-dark{background:#23293d;color:#d6e0f5;border:1px solid #39425e}
h2{margin:0 0 12px;color:#f5c451;font-size:16px}
.steps{margin:0;padding-left:20px;color:#cfd8eb;font-size:13.5px;line-height:1.8}
.part-row{display:flex;justify-content:space-between;align-items:center;padding:8px 10px;background:#101420;border:1px solid #262e45;border-radius:6px;margin-bottom:6px;font-size:12.5px;gap:8px}
.part-row a{color:#f5c451;text-decoration:none;font-weight:700;white-space:nowrap}
.meta{color:#8e9bb5;font-size:11.5px}
.note{font-size:12px;color:#95a2bd;background:#101420;border-left:3px solid #f5c451;padding:10px 12px;border-radius:4px;line-height:1.6}
</style>
</head>
<body>
<div class="wrap">
  <div class="card">
    <h1>天命之子 修改版 · 下载中心</h1>
    <div class="sub">公网服务器在线运行 · 全量资源由 Cloudflare R2 全球加速分发（含完整中文 / 韩语与日语配音切换）</div>
    <a class="btn btn-gold" href="https://res.example.com/dc-installer.apk">下载一键合并安装包（内置游戏本体 + 自动拉资源 · 50.4 MB）</a>
    <a class="btn btn-dark" href="https://res.example.com/dc-pc-installer.bat">电脑 / 模拟器 / 安卓11+ USB 全自动安装脚本 (.bat)</a>
    <a class="btn btn-blue" href="https://res.example.com/destiny-child-2.9.5.apk">仅下载纯净游戏本体 APK (destiny-child-2.9.5.apk · 50.4 MB)</a>
    <div class="note">
      <b>首次游玩说明：</b><br>
      1. <b>单文件一键安装包（上方金色按钮）</b>：只需下载这 <b>1 个 APK（50.4 MB）</b>，已离线内置纯净游戏本体（零 AppGuard 报错）与 Cloudflare R2 自动下载器；装完游戏与资源后可直接卸载安装壳，桌面仅留 <b>1 个《天命之子》</b> 图标。<br>
      2. <b>安卓 11~16 实机 / MuMu 12</b>：因安卓 11+ 系统限制第三方 App 直写 <code>Android/data</code>，最省事的方式是在电脑上双击运行 <code>dc-pc-installer.bat</code>（全自动装好且设备里只留 1 个游戏 App）；也可直接用合并安装包校验下载全部 ZIP 到 <code>Download/DestinyChildMod</code>，再用 MT管理器 / ZArchiver 解压到 <code>Android/data/com.NextFloor.DestinyChild/files/</code>。<br>
      3. 进入游戏后会弹出注册/登录页面，请点击【注册新号】创建自己的独立账号。
    </div>
  </div>
  <div class="card">
    <h2>云端资源分包直链（总计约 9.08 GB · 支持断点续传）</h2>
    <div id="partsList" class="meta">正在读取最新清单...</div>
  </div>
</div>
<script>
fetch('/api/datapack/manifest').then(r=>r.json()).then(d=>{
  const dp = d.datapack || d;
  const parts = dp.parts || [];
  const box = document.getElementById('partsList');
  if(!parts.length){ box.textContent='暂无可用分包'; return; }
  box.innerHTML = `<div class="meta" style="margin-bottom:10px;">当前版本：<b>${dp.version||'-'}</b> · 更新于 ${dp.updated_at||'-'} · 共 ${parts.length} 个分包 (${dp.total_size_mb||'?'} MB)</div>` +
    parts.map(p=>`<div class="part-row"><div><b>${p.filename}</b><div class="meta">${(p.size/1048576).toFixed(1)} MB · ${p.file_count} 文件 · SHA256: ${(p.sha256||'').slice(0,12)}...</div></div><a href="${p.url}">直链下载</a></div>`).join('');
}).catch(()=>{ document.getElementById('partsList').textContent='清单加载失败，请刷新重试'; });
</script>
</body>
</html>
"""


class AdminHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def send_json(self, obj, code=200):
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def send_html(self, html_str):
        raw = html_str.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def read_json(self):
        length = int(self.headers.get("Content-Length", 0))
        if length <= 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            self.send_html(HTML_PAGE)
            return

        if parsed.path == "/download":
            self.send_html(DOWNLOAD_HTML.replace("https://res.example.com", R2_PUBLIC_BASE))
            return

        if parsed.path == "/auth":
            self.send_html(AUTH_HTML)
            return

        if parsed.path == "/notice_pictorial":
            self.send_html(NOTICE_HTML)
            return

        if parsed.path == "/gacha_rates":
            qs = urllib.parse.parse_qs(parsed.query)
            grp = (qs.get("group", [""])[0] or "").strip()
            self.send_html(build_gacha_rates_html(grp))
            return

        if parsed.path.startswith("/static/"):
            fn = os.path.basename(urllib.parse.unquote(parsed.path[len("/static/"):]))
            fp = os.path.join(STATIC_DIR, fn)
            if os.path.isfile(fp):
                ctype = "image/png" if fn.lower().endswith(".png") else ("image/jpeg" if fn.lower().endswith((".jpg", ".jpeg")) else "application/octet-stream")
                data = open(fp, "rb").read()
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "public, max-age=3600")
                self.end_headers()
                self.wfile.write(data)
                return
            self.send_json({"ok": False, "error": "Static file not found"}, 404)
            return

        if parsed.path.startswith("/datapack/"):
            fn = os.path.basename(urllib.parse.unquote(parsed.path[len("/datapack/"):]))
            if PUBLIC_MODE:
                self.send_response(302)
                self.send_header("Location", f"{R2_PUBLIC_BASE}/{urllib.parse.quote(fn)}")
                self.end_headers()
                return
            fp = os.path.join(DATAPACK_DIR, fn)
            if os.path.isfile(fp):
                st = os.stat(fp)
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Disposition", f'attachment; filename="{fn}"')
                self.send_header("Content-Length", str(st.st_size))
                self.end_headers()
                with open(fp, "rb") as f:
                    while True:
                        chunk = f.read(1048576)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                return
            self.send_json({"ok": False, "error": "DataPack not found"}, 404)
            return

        if parsed.path == "/api/datapack/manifest":
            self.send_json({"ok": True, "datapack": get_datapack_manifest()})
            return

        if parsed.path == "/api/gacha_rotation":
            self.send_json({"ok": True, "rotation": get_gacha_rotation_state()})
            return

        if parsed.path == "/api/auth/info":
            qs = urllib.parse.parse_qs(parsed.query)
            sid = (qs.get("sid", [""])[0] or "").strip()
            auto_login_flag = 0
            if PUBLIC_MODE:
                cur_acc = None
                if sid:
                    conn = get_db()
                    try:
                        with conn.cursor() as cur:
                            cur.execute(
                                "SELECT s.nfguid, s.auto_login, a.username, a.nickname, "
                                "COALESCE(l.user_level, 1) AS user_level "
                                "FROM dc_device_sessions s "
                                "JOIN dc_accounts a ON a.nfguid = s.nfguid "
                                "LEFT JOIN do_login l ON l.nfguid = CAST(s.nfguid AS CHAR) "
                                "WHERE s.session_key=%s LIMIT 1",
                                (sid,),
                            )
                            rr = cur.fetchone()
                            if rr:
                                auto_login_flag = int(rr.get("auto_login") or 0)
                                cur_acc = {
                                    "nfguid": int(rr["nfguid"]),
                                    "username": rr["username"],
                                    "nickname": rr["nickname"],
                                    "user_level": int(rr.get("user_level") or 1),
                                }
                    finally:
                        conn.close()
                self.send_json({
                    "ok": True,
                    "public_mode": True,
                    "current": cur_acc,
                    "accounts": [],
                    "auto_login": auto_login_flag,
                    "datapack": get_datapack_manifest(),
                })
                return
            accs, active_nfg, active_user = list_accounts()
            cur_acc = next((a for a in accs if int(a["nfguid"]) == int(active_nfg)), accs[0] if accs else None)
            conn = get_db()
            try:
                with conn.cursor() as cur:
                    for k in ([sid, "GLOBAL_ACTIVE"] if sid else ["GLOBAL_ACTIVE"]):
                        if not k:
                            continue
                        cur.execute("SELECT auto_login FROM dc_device_sessions WHERE session_key=%s LIMIT 1", (k,))
                        rr = cur.fetchone()
                        if rr:
                            auto_login_flag = int(rr.get("auto_login") or 0)
                            break
            finally:
                conn.close()
            self.send_json({"ok": True, "public_mode": False, "current": cur_acc, "accounts": accs, "auto_login": auto_login_flag, "datapack": get_datapack_manifest()})
            return

        if parsed.path == "/api/status":
            accs, active_nfg, active_user = list_accounts()
            self.send_json({
                "ok": True,
                "healthy": check_dcserver_health(),
                "active_nfguid": active_nfg,
                "active_username": active_user,
                "config": read_yaml_config(),
                "raids": [{"id": k, "name": v} for k, v in RAID_SEASONS],
                "worlds": [{"id": k, "name": v} for k, v in WORLD_SEASONS],
                "accounts": accs,
                "bots": list_bots(),
                "backups": list_backups(),
                "gacha_rotation": get_gacha_rotation_state(),
                "wb_state": get_wb_state(),
                "lobby_ai_config": get_lobby_ai_config(mask_key=True),
                "datapack": get_datapack_manifest(),
            })
            return

        if parsed.path == "/api/search_childs":
            qs = urllib.parse.parse_qs(parsed.query)
            q = (qs.get("q", [""])[0] or "").strip().lower()
            grade = (qs.get("grade", [""])[0] or "").strip()
            out = []
            for c in CHILD_CATALOG:
                if c["role"] in ("6", "7", "9") and not q:
                    continue
                if grade and str(c["grade"]) != grade:
                    continue
                if q and not (q in c["cn_name"].lower() or q in c["kr_name"].lower() or q in c["view_idx"].lower() or q in c["idx"]):
                    continue
                out.append(c)
                if len(out) >= 60:
                    break
            self.send_json({"ok": True, "items": out})
            return

        self.send_json({"ok": False, "error": "Not found"}, 404)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        try:
            if parsed.path == "/api/datapack/import":
                qs = urllib.parse.parse_qs(parsed.query)
                raw_fn = (qs.get("filename", ["imported_datapack.tar.gz"])[0] or "imported_datapack.tar.gz").strip()
                safe_fn = re.sub(r"[^A-Za-z0-9._\-\u4e00-\u9fa5]", "_", os.path.basename(raw_fn))
                if not safe_fn:
                    safe_fn = f"datapack_{int(time.time())}.tar.gz"
                length = int(self.headers.get("Content-Length", 0))
                if length <= 0:
                    raise ValueError("上传的数据包内容为空")
                dest_p = os.path.join(DATAPACK_DIR, safe_fn)
                h = hashlib.sha256()
                rem = length
                with open(dest_p, "wb") as out_f:
                    while rem > 0:
                        chunk = self.rfile.read(min(1048576, rem))
                        if not chunk:
                            break
                        out_f.write(chunk)
                        h.update(chunk)
                        rem -= len(chunk)
                sz_mb = round(os.path.getsize(dest_p) / 1048576, 2)
                mp = os.path.join(DATAPACK_DIR, "datapack_manifest.json")
                manifest = get_datapack_manifest()
                manifest.update({
                    "version": f"Custom-{datetime.datetime.now().strftime('%m%d-%H%M')}",
                    "title": f"导入数据包 · {safe_fn}",
                    "updated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "package_name": safe_fn,
                    "package_size": os.path.getsize(dest_p),
                    "package_size_mb": sz_mb,
                    "package_sha256": h.hexdigest(),
                    "download_url": f"https://res.example.com/{urllib.parse.quote(safe_fn)}",
                })
                with open(mp, "w", encoding="utf-8") as mf:
                    json.dump(manifest, mf, ensure_ascii=False, indent=2)
                self.send_json({"ok": True, "filename": safe_fn, "size_mb": sz_mb, "sha256": h.hexdigest()})
                return

            body = self.read_json()

            if parsed.path == "/api/auth/logout_auto":
                sid = body.get("sid") or ""
                conn = get_db()
                try:
                    with conn.cursor() as cur:
                        set_all_auto_login(cur, auto_login=0, sid=sid)
                    self.send_json({"ok": True})
                finally:
                    conn.close()
                return

            if parsed.path == "/api/wb_sim":
                msg, wb_st = apply_wb_admin_action(body)
                self.send_json({"ok": True, "message": msg, "wb_state": wb_st})
                return

            if parsed.path == "/api/lobby_ai_config":
                cfg_out = save_lobby_ai_config(body)
                self.send_json({"ok": True, "lobby_ai_config": cfg_out})
                return

            if parsed.path == "/api/lobby_ai_talk":
                self.send_json(generate_lobby_ai_talk(body))
                return

            if parsed.path == "/api/gacha_rotation":
                act = body.get("action")
                conn = get_db()
                try:
                    with conn.cursor() as cur:
                        if act == "set_interval":
                            sec = max(0, int(body.get("interval_sec", 10800)))
                            cur.execute("UPDATE dc_gacha_rotation_config SET interval_sec=%s, anchor_ts=UNIX_TIMESTAMP() WHERE id=1", (sec,))
                            msg = f"卡池定时轮换周期已更新（{sec}秒）！" if sec > 0 else "已切换为手动固定卡池模式！"
                        elif act == "rotate_next":
                            st_rot = get_gacha_rotation_state()
                            en_pools = [p for p in st_rot["pools"] if int(p.get("is_enabled", 1)) == 1]
                            if not en_pools:
                                raise ValueError("没有启用中的活动卡池")
                            cur_id = int(st_rot["active_pool"]["pool_id"]) if st_rot["active_pool"] else int(en_pools[0]["pool_id"])
                            cur_idx = next((i for i, p in enumerate(en_pools) if int(p["pool_id"]) == cur_id), 0)
                            nxt_idx = (cur_idx + 1) % len(en_pools)
                            nxt_pool = en_pools[nxt_idx]
                            interval_sec = int(st_rot["interval_sec"])
                            if interval_sec <= 0:
                                cur.execute("UPDATE dc_gacha_rotation_config SET manual_pool_id=%s WHERE id=1", (int(nxt_pool["pool_id"]),))
                            else:
                                new_anchor = int(time.time()) - nxt_idx * max(60, interval_sec)
                                cur.execute("UPDATE dc_gacha_rotation_config SET anchor_ts=%s, manual_pool_id=%s WHERE id=1", (new_anchor, int(nxt_pool["pool_id"])))
                            msg = f"已立即轮换至【{nxt_pool['title']}】！"
                        elif act == "pin_pool":
                            pid = int(body.get("pool_id", 1))
                            cur.execute("UPDATE dc_gacha_pools SET is_enabled=1 WHERE pool_id=%s", (pid,))
                            cur.execute("UPDATE dc_gacha_rotation_config SET interval_sec=0, manual_pool_id=%s WHERE id=1", (pid,))
                            msg = f"已手动固定当前活动卡池为 #{pid}！"
                        elif act == "toggle_pool":
                            pid = int(body.get("pool_id", 1))
                            en = 1 if int(body.get("is_enabled", 1)) else 0
                            cur.execute("UPDATE dc_gacha_pools SET is_enabled=%s WHERE pool_id=%s", (en, pid))
                            msg = f"卡池 #{pid} 状态已更新！"
                        elif act == "edit_pool":
                            pid = int(body.get("pool_id", 1))
                            title = (body.get("title") or "活动限定UP池").strip()[:120]
                            five = max(1, min(100, int(body.get("five_star_rate", 25))))
                            up = max(1, min(100, int(body.get("up_rate_pct", 60))))
                            chars = re.sub(r"[^0-9,]", "", body.get("up_char_ids") or "")
                            cur.execute("UPDATE dc_gacha_pools SET title=%s, five_star_rate=%s, up_rate_pct=%s, up_char_ids=%s WHERE pool_id=%s",
                                        (title, five, up, chars, pid))
                            msg = f"已更新卡池 #{pid} 配置！"
                        else:
                            raise ValueError("未知卡池轮换操作")
                    self.send_json({"ok": True, "message": msg})
                finally:
                    conn.close()
                return

            # 1. Auth Login
            if parsed.path == "/api/auth/login":
                uname = (body.get("username") or "").strip()
                pw = body.get("password") or ""
                sid = body.get("sid") or ""
                conn = get_db()
                try:
                    with conn.cursor() as cur:
                        cur.execute("SELECT * FROM dc_accounts WHERE username=%s LIMIT 1", (uname,))
                        acc = cur.fetchone()
                        if not acc or acc["password_hash"] != sha256_pw(pw):
                            raise ValueError("用户名或密码错误")
                        if int(acc["status"]) == 0:
                            raise ValueError("该账号已被管理员封禁")
                        nfg = int(acc["nfguid"])
                        bind_device_session(cur, nfg, uname, sid, auto_login=int(body.get("auto_login", 1)))
                        cur.execute("UPDATE dc_accounts SET last_login=NOW() WHERE nfguid=%s", (nfg,))
                    self.send_json({"ok": True, "nfguid": nfg, "username": uname, "nickname": acc["nickname"]})
                finally:
                    conn.close()
                return

            # 2. Auth Register (explicit transaction so mid-way failure never leaves orphan rows)
            if parsed.path == "/api/auth/register":
                uname = (body.get("username") or "").strip()
                pw = body.get("password") or "123456"
                nick = (body.get("nickname") or uname).strip()
                mode = "zero" if PUBLIC_MODE else (body.get("start_mode") or "zero")
                skip_tut = 1 if int(body.get("skip_tutorial") or 0) else 0
                sid = body.get("sid") or ""
                conn = get_db(autocommit=False)
                try:
                    conn.begin()
                    with conn.cursor() as cur:
                        nfg = create_new_game_account(cur, uname, pw, nick, start_mode=mode, skip_tutorial=skip_tut)
                        bind_device_session(cur, nfg, uname, sid, auto_login=int(body.get("auto_login", 1)))
                    conn.commit()
                    self.send_json({"ok": True, "nfguid": nfg, "username": uname, "nickname": nick})
                except Exception:
                    try:
                        conn.rollback()
                    except Exception:
                        pass
                    raise
                finally:
                    conn.close()
                return

            # 3. Quick Switch Account
            if parsed.path == "/api/auth/quick_switch":
                if PUBLIC_MODE:
                    self.send_json({"ok": False, "error": "Public mode forbids quick switch"}, 403)
                    return
                nfg = int(body.get("nfguid", 24))
                sid = body.get("sid") or ""
                conn = get_db()
                try:
                    with conn.cursor() as cur:
                        cur.execute("SELECT username, nickname, status FROM dc_accounts WHERE nfguid=%s LIMIT 1", (nfg,))
                        acc = cur.fetchone()
                        uname = acc["username"] if acc else f"user_{nfg}"
                        if acc and int(acc["status"]) == 0:
                            raise ValueError("该账号处于封禁状态，请先解封")
                        cur.execute("SELECT nickname FROM do_login_user WHERE nfguid=%s", (str(nfg),))
                        urow = cur.fetchone()
                        nick = (urow["nickname"] if urow else (acc["nickname"] if acc else uname))
                        bind_device_session(cur, nfg, uname, sid, auto_login=int(body.get("auto_login", 1)))
                    self.send_json({"ok": True, "nfguid": nfg, "username": uname, "nickname": nick})
                finally:
                    conn.close()
                return

            # 4. Account Management (Rename / Password / Ban)
            if parsed.path == "/api/account_manage":
                act = body.get("action")
                nfg = int(body.get("nfguid", 24))
                conn = get_db()
                try:
                    with conn.cursor() as cur:
                        if act == "rename":
                            nick = (body.get("nickname") or "DestinyChild").strip()[:24]
                            cur.execute("UPDATE do_login_user SET nickname=%s WHERE nfguid=%s", (nick, str(nfg)))
                            cur.execute("UPDATE dc_accounts SET nickname=%s WHERE nfguid=%s", (nick, nfg))
                        elif act == "passwd":
                            pw = body.get("password") or "123456"
                            cur.execute("UPDATE dc_accounts SET password_hash=%s WHERE nfguid=%s", (sha256_pw(pw), nfg))
                        elif act == "status":
                            st = int(body.get("status", 1))
                            cur.execute("INSERT IGNORE INTO dc_accounts (username, password_hash, nfguid, nickname, role, status) VALUES (%s, %s, %s, %s, 'player', %s)",
                                        (f"user_{nfg}", sha256_pw("123456"), nfg, f"玩家{nfg}", st))
                            cur.execute("UPDATE dc_accounts SET status=%s WHERE nfguid=%s", (st, nfg))
                    self.send_json({"ok": True})
                finally:
                    conn.close()
                return

            # 5. AI Bot Leaderboard Management
            if parsed.path == "/api/bot_manage":
                act = body.get("action")
                conn = get_db()
                try:
                    with conn.cursor() as cur:
                        if act == "regen":
                            preset = body.get("preset") or "standard"
                            regenerate_bots(cur, preset=preset)
                            msg = f"已重新生成 50 名全女性阵容 AI 人机（档位：{preset}）！"
                        elif act == "simulate_tick":
                            cur.execute("""
                                UPDATE dc_bots
                                SET wb_daily_damage = ROUND(wb_daily_damage * (1.08 + RAND()*0.12)),
                                    wb_season_damage = wb_season_damage + ROUND(wb_daily_damage * 0.25),
                                    raid_damage = ROUND(raid_damage * (1.05 + RAND()*0.10)),
                                    arena_score = GREATEST(850, arena_score + FLOOR(-15 + RAND()*45))
                            """)
                            msg = "已模拟全服 50 名 AI 人机实时刷榜增长！"
                        elif act == "edit_one":
                            bid = int(body.get("bot_id"))
                            nick = (body.get("nickname") or "AI契约者").strip()[:32]
                            sc = max(500, int(body.get("arena_score", 1000)))
                            wb = max(0, int(body.get("wb_daily_damage", 500000)))
                            cur.execute("UPDATE dc_bots SET nickname=%s, arena_score=%s, wb_daily_damage=%s WHERE bot_id=%s", (nick, sc, wb, bid))
                            msg = "人机数据已更新！"
                        else:
                            raise ValueError("未知人机操作")
                    self.send_json({"ok": True, "message": msg})
                finally:
                    conn.close()
                return

            # 6. Mail Sender
            if parsed.path == "/api/send_mail":
                target = str(body.get("nfguid", "24"))
                title = (body.get("title") or "系统福利邮件").strip()
                text = (body.get("text") or "请查收附件奖励！").strip()
                rtype = int(body.get("reward_type", 1))
                ridx = int(body.get("reward_idx", 2))
                rcnt = max(1, int(body.get("reward_count", 1)))
                conn = get_db()
                try:
                    with conn.cursor() as cur:
                        if target == "ALL":
                            cur.execute("SELECT nfguid FROM do_login")
                            ids = [int(r["nfguid"]) for r in cur.fetchall()]
                        else:
                            ids = [int(target)]
                        for uid in ids:
                            send_mail_to_user(cur, uid, title, text, rtype, ridx, rcnt)
                    self.send_json({"ok": True, "message": f"成功向 {len(ids)} 个角色发送中文福利邮件！请在游戏邮箱查收！"})
                finally:
                    conn.close()
                return

            # 7. Save Config
            if parsed.path == "/api/save_config":
                elapsed = write_yaml_and_restart(
                    body.get("raid", 55),
                    body.get("world", 27),
                    body.get("level_max", 0),
                    body.get("five_star_rate", 20),
                )
                self.send_json({"ok": True, "elapsed": elapsed})
                return

            # 8. Player GM Actions
            if parsed.path == "/api/player_action":
                nfg = str(body.get("nfguid", "24"))
                act = body.get("action")
                conn = get_db()
                try:
                    with conn.cursor() as cur:
                        if act == "refill_currency":
                            cur.execute("""
                                UPDATE do_login SET
                                    gem=10000000, gold=100000000, blood_gem=50000, onyx=10000000,
                                    friend_point=100000, raid_coin=5000000, world_boss_serial_coin=5000000,
                                    skin_coin=10000, arena_coin=5000000, dungeon_coin=5000000, spa_coin=500000
                                WHERE nfguid=%s
                            """, (nfg,))
                            cur.execute("UPDATE do_login_user SET character_max=2000, inventory_max=2000 WHERE nfguid=%s", (nfg,))
                            msg = "已补满千万钻石、5万血石、1亿金币、千万玛瑙及全部活动代币，背包扩容至 2000！"

                        elif act == "set_level":
                            lv = max(1, min(100, int(body.get("level", 1))))
                            cur.execute("UPDATE do_login SET user_level=%s, user_exp=0 WHERE nfguid=%s", (lv, nfg))
                            msg = f"已将玩家等级设为 Lv.{lv}！"

                        elif act == "set_arena_score":
                            sc = max(800, min(99999, int(body.get("score", 3000))))
                            cur.execute("INSERT IGNORE INTO dc_player_activity_stats (nfguid) VALUES (%s)", (int(nfg),))
                            cur.execute("UPDATE dc_player_activity_stats SET arena_score=%s WHERE nfguid=%s", (sc, int(nfg)))
                            msg = f"已将角色 PVP 争霸赛积分设为 {sc}！"

                        elif act in ("set_calm_mc_kanban", "set_female_mc_kanban"):
                            mc_skin = body.get("mc_skin", "c000_01")
                            if mc_skin not in ("c000_01", "c000_13", "c000_17", "c000_18"):
                                mc_skin = "c000_01"
                            skin_labels = {
                                "c000_01": "沉稳黑西装男主 (c000_01)",
                                "c000_13": "干练马甲男主 (c000_13)",
                                "c000_17": "知性眼镜男主 (c000_17)",
                                "c000_18": "沉稳男主二部 (c000_18)",
                            }
                            cur.execute("SELECT uid FROM user_character WHERE nfguid=%s AND view_idx LIKE 'c000_%%' LIMIT 1", (nfg,))
                            r = cur.fetchone()
                            if r:
                                mc_uid = r["uid"]
                                cur.execute("UPDATE user_character SET view_idx=%s WHERE uid=%s", (mc_skin, mc_uid))
                            else:
                                cur.execute("""
                                    INSERT INTO user_character (
                                        nfguid, idx, view_idx, spa_view_idx, grade, main_awaken,
                                        path_200_awaken, path_300_awaken, path_400_awaken, path_500_awaken,
                                        awaken_achievement_reward, level, attraction_level, attraction_exp,
                                        bathing_hour, over_limit, exp, protect, weapon, armor, acc_1, soul_carta,
                                        is_open_soul_carta, is_open_acc_1, is_open_acc_2, is_open_acc_3, acc_2, acc_3,
                                        skill_1_level, skill_2_level, skill_3_level, underground_hp_per,
                                        is_exploration, is_spa_enter, is_spa_view_open
                                    ) VALUES (
                                        %s, '10100001', %s, '0', '5', '10',
                                        '0', '0', '0', '0',
                                        '0', '50', '100', 0,
                                        0, '6', 0, '1', '0', '0', '0', '0',
                                        '1', '1', '0', '0', '0', '0',
                                        '50', '50', '50', 1000,
                                        '0', '0', '0'
                                    )
                                """, (nfg, mc_skin))
                                mc_uid = cur.lastrowid
                            cur.execute("UPDATE do_login_user SET share_char=%s WHERE nfguid=%s", (str(mc_uid), nfg))
                            cur.execute("DELETE FROM user_home_edit_info WHERE nfguid=%s", (int(nfg),))
                            msg = f"已发放【{skin_labels.get(mc_skin, mc_skin)}】(UID:{mc_uid}) 并设为大厅主看板！退回标题重进即可在大厅欣赏！"

                        elif act == "clean_fodder":
                            protected = set()
                            cur.execute("SELECT share_char FROM do_login_user WHERE nfguid=%s", (nfg,))
                            r = cur.fetchone()
                            if r and r.get("share_char"):
                                protected.add(str(r["share_char"]))
                            cur.execute("SELECT uid1,uid2,uid3,uid4,uid5,leader_uid FROM user_party WHERE nfguid=%s", (nfg,))
                            for pr in cur.fetchall():
                                for k in ("uid1", "uid2", "uid3", "uid4", "uid5", "leader_uid"):
                                    if pr.get(k) and str(pr[k]) != "0":
                                        protected.add(str(pr[k]))

                            cur.execute("SELECT uid, idx, grade, protect FROM user_character WHERE nfguid=%s", (nfg,))
                            del_uids = []
                            seen_starters = set()
                            for uc in cur.fetchall():
                                uid_s = str(uc["uid"])
                                idx_s = str(uc["idx"])
                                if uid_s in protected or str(uc["protect"]) in ("1", "true", "True"):
                                    continue
                                if idx_s in ("10100001", "10100002", "10100003", "10100004") and idx_s not in seen_starters:
                                    seen_starters.add(idx_s)
                                    continue
                                if int(uc["grade"] or 3) <= 4:
                                    del_uids.append(uid_s)

                            if del_uids:
                                fmt = ",".join(["%s"] * len(del_uids))
                                cur.execute(f"DELETE FROM user_character WHERE uid IN ({fmt})", tuple(del_uids))
                                bonus_onyx = len(del_uids) * 5000
                                cur.execute("UPDATE do_login SET onyx = onyx + %s WHERE nfguid=%s", (bonus_onyx, nfg))
                                msg = f"已清理 {len(del_uids)} 只 1~4 星重复天子，转化获得 +{bonus_onyx:,} 玛瑙！"
                            else:
                                msg = "当前没有可清理的 1~4 星重复天子。"

                        elif act == "reset_zero":
                            create_backup("重置前自动备份")
                            cur.execute("DELETE FROM user_character WHERE nfguid=%s", (nfg,))
                            starter_uids = []
                            for sidx in ("10100002", "10100003", "10100004"):
                                cinfo = CHILD_BY_IDX.get(sidx)
                                if cinfo:
                                    starter_uids.append(insert_child_for_user(cur, nfg, cinfo, maxed=False))
                            u1 = str(starter_uids[0]) if len(starter_uids) > 0 else "0"
                            u2 = str(starter_uids[1]) if len(starter_uids) > 1 else "0"
                            u3 = str(starter_uids[2]) if len(starter_uids) > 2 else "0"
                            cur.execute("UPDATE user_party SET uid1='0',uid2='0',uid3='0',uid4='0',uid5='0',leader_uid='0' WHERE nfguid=%s", (nfg,))
                            cur.execute("UPDATE user_party SET uid1=%s,uid2=%s,uid3=%s,uid4='0',uid5='0',leader_uid=%s WHERE nfguid=%s AND idx='1'", (u1, u2, u3, u1, nfg))
                            for ptbl in ("user_world_boss_party", "user_chapter_boss_party"):
                                cur.execute("SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='destinychild' AND TABLE_NAME=%s AND (COLUMN_NAME LIKE 'uid%%' OR COLUMN_NAME LIKE '%%leader%%')", (ptbl,))
                                cols = [r["COLUMN_NAME"] for r in cur.fetchall()]
                                if cols:
                                    set_clause = ",".join([f"`{c}`='0'" for c in cols])
                                    cur.execute(f"UPDATE `{ptbl}` SET {set_clause} WHERE nfguid=%s", (nfg,))
                            cur.execute(
                                "UPDATE do_login_user SET share_char=%s, summon_mileage=0, arena_mileage=0, synthesis_mileage=0, "
                                "character_max=2000, inventory_max=2000, tutorial_step=1, sub_tutorial_step=%s, "
                                "exp_boost_end_date=0, gold_boost_end_date=0 WHERE nfguid=%s",
                                (u1, "0" * 80, nfg)
                            )
                            cur.execute("""
                                UPDATE do_login SET
                                    user_level=1, user_exp=0, gem=0, gold=10000,
                                    blood_gem=0, onyx=0, friend_point=0,
                                    dungeon_coin=0, arena_coin=0, arena_trophy=0,
                                    skin_coin=0, raid_coin=0, spa_coin=0, world_boss_serial_coin=0
                                WHERE nfguid=%s
                            """, (nfg,))
                            if str(nfg) != "24":
                                cur.execute("DELETE FROM dc_shop_purchases WHERE nfguid=%s", (int(nfg),))
                                cur.execute("DELETE FROM dc_user_devil_pass WHERE nfguid=%s", (int(nfg),))
                                cur.execute("DELETE FROM dc_user_diary WHERE nfguid=%s", (int(nfg),))
                                cur.execute("DELETE FROM dc_user_scrolls WHERE nfguid=%s", (int(nfg),))
                            msg = "已重置为纯净 Lv.1 从零起步存档（1万金币、0钻、主线/通行证/新手教程从零开始）！"

                        elif act == "unlock_all_max":
                            create_backup("全图鉴前自动备份")
                            cur.execute("SELECT idx FROM user_character WHERE nfguid=%s", (nfg,))
                            owned = {str(r["idx"]) for r in cur.fetchall()}
                            added = 0
                            for c in CHILD_CATALOG:
                                if c["idx"] in owned or c["role"] in ("6", "7", "9"):
                                    continue
                                insert_child_for_user(cur, nfg, c, maxed=True)
                                added += 1
                            cur.execute("UPDATE do_login_user SET character_max=3000 WHERE nfguid=%s", (nfg,))
                            msg = f"已补全发放 {added} 名未拥有的全图鉴 6星满级+6 天子！"
                        elif act == "reset_devil_pass":
                            cur.execute("DELETE FROM dc_user_devil_pass WHERE nfguid=%s", (int(nfg),))
                            msg = "已重置该账号恶魔通行证领奖状态，30阶免费与豪华奖励可重新领取！"

                        elif act == "reset_attendance_today":
                            cur.execute("UPDATE dc_user_attendance SET last_claim_date='' WHERE nfguid=%s", (int(nfg),))
                            msg = "已重置今日签到标记，下次登录游戏将弹出签到板并发放奖励！"

                        else:
                            raise ValueError("未知操作")
                    self.send_json({"ok": True, "message": msg})
                finally:
                    conn.close()
                return

            if parsed.path == "/api/grant_child":
                nfg = str(body.get("nfguid", "24"))
                idx = str(body.get("idx", ""))
                maxed = bool(body.get("maxed", False))
                count = max(1, min(11, int(body.get("count", 1))))
                cinfo = CHILD_BY_IDX.get(idx)
                if not cinfo:
                    raise ValueError("未找到该天子编号")
                conn = get_db()
                try:
                    with conn.cursor() as cur:
                        uids = [insert_child_for_user(cur, nfg, cinfo, maxed=maxed) for _ in range(count)]
                    self.send_json({"ok": True, "uids": uids})
                finally:
                    conn.close()
                return

            if parsed.path == "/api/backup_create":
                name = create_backup(body.get("tag", "snapshot"))
                self.send_json({"ok": True, "name": name})
                return

            if parsed.path == "/api/backup_restore":
                restore_backup(body.get("name", ""))
                self.send_json({"ok": True})
                return

            if parsed.path == "/api/backup_delete":
                fn = body.get("name", "")
                if "/" in fn or "\\" in fn or fn == "backup_init.sql":
                    raise ValueError("不可删除该备份")
                fp = os.path.join(BACKUP_DIR, fn)
                if os.path.exists(fp):
                    os.remove(fp)
                self.send_json({"ok": True})
                return

            self.send_json({"ok": False, "error": "Unknown API"}, 404)
        except Exception as e:
            self.send_json({"ok": False, "error": str(e)}, 500)


if __name__ == "__main__":
    ensure_schema_pks()
    load_catalog()
    print(f"[dc_admin_v2] Loaded {len(CHILD_CATALOG)} characters. Listening on 0.0.0.0:{PORT}...")
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), AdminHandler)
    srv.serve_forever()
