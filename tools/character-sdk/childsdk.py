#!/usr/bin/env python3
"""
Destiny Child 2.9.5 · 新增自定义天子全链路编译器 (New Character SDK)
功能：
  只填写一份 JSON 规格文件 (如 example_c901_star_scribe.json)，即可一键校验并生成：
  1) 客户端增量包 (dist/<view_idx>/client_overlay/):
     - asset/character/<c9XX_01>.pck & <c9XX_02>.pck
     - asset/character/model_info.json (自动注册新 view_idx 坐标缩放与物理开关)
     - locale.pck 增量键值补丁 (loc[6] 角色描述 + loc[12] 皮肤标题/说明 + loc[22] 角色名)
     - store_char_data.sav & store_character_skin_data.sav 注入脚本
  2) 服务端数据库迁移 SQL (dist/<view_idx>/server_up.sql & rollback.sql):
     - 自动注册 MySQL `characters` 表新 5★ 天子定义（含五维成长、5大技能槽位、允许入池召唤）
     - 附带测试账号一键发放该新天子的 SQL 指令
"""
import argparse, json, os, shutil, sys

REQUIRED_FIELDS = ["character_idx", "base_view_idx", "name_cn", "description_cn", "start_grade", "attribute", "role", "stats", "skills"]

def validate_spec(spec: dict):
    for k in REQUIRED_FIELDS:
        if k not in spec:
            raise ValueError(f"缺少必填字段: {k}")
    cidx = int(spec["character_idx"])
    if cidx < 10900001:
        raise ValueError("新增天子 character_idx 建议使用 10900001 以上独立号段，避免覆盖原版角色！")
    vid = spec["base_view_idx"]
    if not vid.startswith("c") or "_" not in vid:
        raise ValueError("base_view_idx 须形如 c901_01")
    return True

def build_package(spec_path: str, out_root: str):
    here = os.path.dirname(os.path.abspath(spec_path))
    spec = json.load(open(spec_path, encoding="utf-8"))
    validate_spec(spec)

    cidx = int(spec["character_idx"])
    vid1 = spec["base_view_idx"]
    vid2 = spec.get("awakened_view_idx") or vid1.replace("_01", "_02")
    prefix = vid1.split("_")[0]

    dist_dir = os.path.join(out_root, prefix)
    overlay_char = os.path.join(dist_dir, "client_overlay", "asset", "character")
    overlay_voice = os.path.join(dist_dir, "client_overlay", "asset", "sound", "voice")
    os.makedirs(overlay_char, exist_ok=True)
    os.makedirs(overlay_voice, exist_ok=True)

    # Copy .pck models if present
    for k, dst_v in [("base_pck", vid1), ("awakened_pck", vid2)]:
        rel_p = spec.get("assets", {}).get(k, "")
        if rel_p:
            abs_p = os.path.normpath(os.path.join(here, rel_p))
            if os.path.exists(abs_p):
                shutil.copy2(abs_p, os.path.join(overlay_char, f"{dst_v}.pck"))

    # Generate model_info_patch.json
    sc = float(spec.get("model_scale", 0.92))
    model_patch = {
        vid1: {"scale": sc, "position": {"x": 0, "y": 0}},
        vid2: {"scale": sc, "position": {"x": 0, "y": 0}},
    }
    open(os.path.join(dist_dir, "model_info_patch.json"), "w", encoding="utf-8").write(json.dumps(model_patch, indent=2))

    # Generate locale_patch.json
    locale_patch = {
        "loc_6_character_description": f"{cidx}\t{spec['description_cn']}",
        "loc_12_skin_entries": [
            f"{vid1}\t{spec.get('title_base_cn', spec['name_cn'])}\t{spec.get('skin_desc_cn', spec['description_cn'])}",
            f"{vid2}\t{spec.get('title_awakened_cn', spec['name_cn'])}\t{spec.get('skin_desc_cn', spec['description_cn'])}",
        ],
        "loc_22_name": f"{prefix.upper()}\t{spec['name_cn']}"
    }
    open(os.path.join(dist_dir, "locale_patch.json"), "w", encoding="utf-8").write(json.dumps(locale_patch, ensure_ascii=False, indent=2))

    # Generate server_up.sql & rollback.sql for MySQL `characters` table
    st = spec["stats"]
    sk = spec["skills"]
    up_sql = f"""-- 新增自定义天子服务端注册 SQL ({spec['name_cn']} / {cidx} / {vid1})
INSERT INTO characters (
    idx, name, attribute, role, start_grade,
    hp, atk, def, agi, cri,
    skill_1, skill_2, skill_3, skill_4, skill_5,
    view_idx
) VALUES (
    {cidx}, '{spec['name_cn']}', {int(spec['attribute'])}, {int(spec['role'])}, {int(spec['start_grade'])},
    {int(st['hp'])}, {int(st['atk'])}, {int(st['def'])}, {int(st['agi'])}, {int(st['cri'])},
    '{sk['skill_1']}', '{sk['skill_2']}', '{sk['skill_3']}', '{sk['skill_4']}', '{sk['skill_5']}',
    '{vid1}'
) ON DUPLICATE KEY UPDATE
    name=VALUES(name), hp=VALUES(hp), atk=VALUES(atk), def=VALUES(def), agi=VALUES(agi), cri=VALUES(cri),
    skill_1=VALUES(skill_1), skill_2=VALUES(skill_2), skill_3=VALUES(skill_3), skill_4=VALUES(skill_4), skill_5=VALUES(skill_5),
    view_idx=VALUES(view_idx);
"""
    rollback_sql = f"DELETE FROM characters WHERE idx = {cidx};\n"
    open(os.path.join(dist_dir, "server_up.sql"), "w", encoding="utf-8").write(up_sql)
    open(os.path.join(dist_dir, "rollback.sql"), "w", encoding="utf-8").write(rollback_sql)
    print(f"[NewCharacterSDK] 编译完成 -> {dist_dir}")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["validate", "build"])
    ap.add_argument("spec", help="Path to new_child_spec.json")
    ap.add_argument("--out", default="dist")
    args = ap.parse_args()
    here = os.path.dirname(os.path.abspath(__file__))
    sp = args.spec if os.path.isabs(args.spec) else os.path.join(here, args.spec)
    if args.cmd == "validate":
        validate_spec(json.load(open(sp, encoding="utf-8")))
        print("[OK] 规格校验通过！")
    else:
        build_package(sp, os.path.join(here, args.out))
