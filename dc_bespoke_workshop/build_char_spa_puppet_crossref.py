import binascii
import glob
import json
import os
import re
import struct
import sys

CLIENT = r"d:\code\workspace\gemini\dc_client_files\com.NextFloor.DestinyChild\files"
LOC_DIR = r"d:\code\workspace\gemini\dc_client_files\locale"
VIEWER_DIR = r"d:\code\workspace\gemini\dc_model_viewer"
WORKSHOP_DIR = r"d:\code\workspace\gemini\dc_bespoke_workshop"

sys.path.insert(0, r"d:\code\workspace\gemini\pck_tools")
import pck_crypt
import yappy


def load_sav_json(filename):
    path = os.path.join(CLIENT, filename)
    if not os.path.exists(path):
        return {}
    raw = open(path, "rb").read()
    dec = bytes(b ^ 0xFF for b in raw)
    j0 = dec.find(b'{"')
    if j0 < 0:
        j0 = dec.find(b"[")
    if j0 < 0:
        return {}
    txt = dec[j0:].rstrip(b"\x00 \r\n\t").decode("utf-8", errors="ignore")
    try:
        obj = json.loads(txt)
        if isinstance(obj, dict):
            if "blocks" in obj and isinstance(obj["blocks"], dict):
                merged = {}
                for blk in obj["blocks"].values():
                    if isinstance(blk, dict) and isinstance(blk.get("data"), dict):
                        merged.update(blk["data"])
                    elif isinstance(blk, dict):
                        merged.update(blk)
                return merged
            if "data" in obj and isinstance(obj["data"], dict):
                return obj["data"]
        return obj
    except Exception:
        # Fallback regex extraction for giant/quirky sav files
        out = {}
        for m in re.finditer(r'"([^"]+)":\{([^{}]+)\}', txt):
            k, body = m.group(1), m.group(2)
            row = {}
            for fm in re.finditer(r'"([^"]+)":(?:"([^"]*)"|(-?\d+(?:\.\d+)?))', body):
                fk, fs, fn = fm.group(1), fm.group(2), fm.group(3)
                row[fk] = fs if fs is not None else (int(fn) if fn.isdigit() or (fn.startswith("-") and fn[1:].isdigit()) else fn)
            out[k] = row
        return out


def read_pck_entries_raw(pck_path):
    if not os.path.exists(pck_path):
        return []
    with open(pck_path, "rb") as f:
        f.seek(8)
        cnt = struct.unpack("<i", f.read(4))[0]
        toc = [struct.unpack("<8sbiiii", f.read(25)) for _ in range(cnt)]
        out = []
        for hb, fl, off, szp, sz, _ in toc:
            f.seek(off)
            r = f.read(szp)
            if fl == 3:
                raw = yappy.yappy_uncompress(pck_crypt.decrypt(r), sz)
            elif fl == 2:
                raw = pck_crypt.decrypt(r)
            elif fl == 1:
                raw = yappy.yappy_uncompress(r, sz)
            else:
                raw = r
            out.append((hb.hex(), raw))
        return out


def is_pck_modified(pck_path):
    orig = pck_path + ".orig"
    if not os.path.exists(pck_path) or not os.path.exists(orig):
        return False
    if os.path.getsize(pck_path) != os.path.getsize(orig):
        return True
    return open(pck_path, "rb").read() != open(orig, "rb").read()


def main():
    print("[1/5] Loading locale strings (character names, skin names, item/puppet/carta names)...")
    _, loc_ents = None, read_pck_entries_raw(os.path.join(CLIENT, "locale.pck"))

    # Parse all tab-separated locale files for IDs and view_idx names
    item_names = {}       # 1100xxxx (puppets), soul cartas, spa items -> CN name
    char_idx_names = {}   # 1010xxxx / 1020xxxx -> CN name
    vid_names = {}        # c051_01 -> CN name
    spa_names = {}        # sc051_01 -> CN name

    # Priority 1: loc_ents[75] is the dedicated Item/Puppet/Carta Name table!
    if len(loc_ents) > 75:
        for ln in loc_ents[75][1].decode("utf-8", errors="ignore").splitlines():
            if "\t" in ln:
                ps = ln.split("\t")
                k, v = ps[0].strip(), ps[1].strip()
                if k and v:
                    item_names[k] = v

    for li, (_, raw) in enumerate(loc_ents):
        txt = raw.decode("utf-8", errors="ignore")
        for ln in txt.splitlines():
            if "\t" not in ln:
                continue
            ps = ln.split("\t")
            k = ps[0].strip()
            v = ps[1].strip()
            if not k or not v:
                continue
            if re.match(r"^[cmvxsig]+\d{3}_\d{2}$", k):
                if k not in vid_names and "{value" not in v:
                    vid_names[k] = v
            elif k.startswith(("1100", "1060", "1070", "25")):
                if "{value" not in v and "%" not in v:
                    item_names.setdefault(k, v)
            elif k.startswith(("1010", "1020", "1030")):
                if "{value" not in v:
                    char_idx_names.setdefault(k, v)

    print(f"  Loaded {len(vid_names)} view_idx names, {len(item_names)} item names, {len(char_idx_names)} char_idx names.")

    print("[2/5] Decrypting store_*.sav tables...")
    sav_char = load_sav_json("store_char_data.sav")
    sav_skin = load_sav_json("store_character_skin_data.sav")
    sav_costume = load_sav_json("store_character_costume_data.sav")
    sav_spa_skin = load_sav_json("store_character_spa_skin_data.sav")
    sav_spa_costume = load_sav_json("store_character_spa_costume_data.sav")
    sav_puppet = load_sav_json("store_puppet_data.sav")
    sav_item = load_sav_json("store_item_data.sav")
    sav_carta = load_sav_json("store_soul_carta_info_data.sav")

    print(
        f"  sav counts: char={len(sav_char)}, skin={len(sav_skin)}, costume={len(sav_costume)}, "
        f"spa_skin={len(sav_spa_skin)}, spa_costume={len(sav_spa_costume)}, "
        f"puppet={len(sav_puppet)}, item={len(sav_item)}, carta={len(sav_carta)}"
    )

    # Load VA mapping if available
    va_map_path = os.path.join(
        WORKSHOP_DIR,
        "02_韩系顶级声优_IndexTTS2与GoogleFlow配音工程",
        "va_1to1_mapping.json",
    )
    va_map = {}
    if os.path.exists(va_map_path):
        raw_va = json.load(open(va_map_path, encoding="utf-8"))
        if isinstance(raw_va, dict):
            va_map = raw_va.get("mappings", raw_va)

    # Scan all character/*.pck on disk
    char_dir = os.path.join(CLIENT, "asset", "character")
    disk_char_pcks = {}
    for fn in sorted(os.listdir(char_dir)):
        if fn.endswith(".pck"):
            vid = fn[:-4]
            disk_char_pcks[vid] = is_pck_modified(os.path.join(char_dir, fn))

    cand_dir = os.path.join(VIEWER_DIR, "candidates")
    cand_ids = set()
    if os.path.isdir(cand_dir):
        for fn in os.listdir(cand_dir):
            if fn.endswith(".pck"):
                cand_ids.add(fn[:-4].replace("__", ":"))

    # -------------------------------------------------------------------------
    # Map ALL 253 Puppets: item_idx -> (ycXXX_10, xcXXX_10, ycK, slot, name, modified)
    # -------------------------------------------------------------------------
    print("[3/5] Resolving exact .pck slots for Puppets (yc*/ym*), Spa Icons (sc*/sm*), and Soul Cartas (pc*/ig*)...")
    puppet_items_by_vid = {}
    carta_items_by_vid = {}
    for iid, row in sav_item.items():
        if not isinstance(row, dict):
            continue
        v = str(row.get("view_idx", "")).strip()
        if not v or v == "0":
            continue
        if v.startswith(("yc", "ym")):
            puppet_items_by_vid.setdefault(v, []).append((str(iid), item_names.get(str(iid), ""), row))
        elif v.startswith(("pc", "ig")):
            carta_items_by_vid.setdefault(v, []).append((str(iid), item_names.get(str(iid), ""), row))

    puppet_live2d_by_iid = {}
    for pid, prow in sav_puppet.items():
        if not isinstance(prow, dict):
            continue
        iid = str(prow.get("item_idx", pid))
        l2d = str(prow.get("live2d_vid", prow.get("live2d_view_idx", prow.get("char_view_idx", "0")))).strip()
        # Check any field starting with xc or xm if key name differs
        if not l2d.startswith(("xc", "xm")):
            for kv in prow.values():
                if isinstance(kv, str) and kv.startswith(("xc", "xm")):
                    l2d = kv.strip()
                    break
        puppet_live2d_by_iid[iid] = (l2d if l2d not in ("0", "") else None, prow)

    puppet_slot_map = {}      # "yc0:39" -> full dict
    puppet_by_base_char = {}  # "c051" -> list of puppet dicts

    for pfx in ["yc0", "yc1", "yc2", "yc3", "yc4", "ym0", "ym1", "ym2"]:
        vids_sorted = sorted(v for v in puppet_items_by_vid.keys() if v.startswith(pfx))
        cur_pck = os.path.join(CLIENT, "asset", "image_puppet", f"{pfx}.pck")
        orig_pck = cur_pck + ".orig"
        cur_e = read_pck_entries_raw(cur_pck)
        orig_e = read_pck_entries_raw(orig_pck) if os.path.exists(orig_pck) else cur_e
        assert len(vids_sorted) == len(cur_e), f"Puppet count mismatch for {pfx}: sav={len(vids_sorted)} vs pck={len(cur_e)}"

        for slot_i, vid in enumerate(vids_sorted):
            # yc051_10 -> c051; ym038_10 -> m038
            base_char = vid[1:].split("_")[0]
            items = puppet_items_by_vid[vid]
            iids = [x[0] for x in items]
            names = [x[1].lstrip("_") for x in items if x[1]]
            cn_name = " / ".join(dict.fromkeys(names)) if names else vid
            l2d_vid = None
            grade = items[0][2].get("grade", "")
            for iid in iids:
                lv, _ = puppet_live2d_by_iid.get(iid, (None, {}))
                if lv:
                    l2d_vid = lv
                    break
            # Fallback check on disk if xcXXX_10.pck exists
            cand_xc = "x" + vid[1:]
            has_l2d_pck = (l2d_vid in disk_char_pcks) if l2d_vid else (cand_xc in disk_char_pcks)
            if not l2d_vid and cand_xc in disk_char_pcks:
                l2d_vid = cand_xc

            static_mod = (cur_e[slot_i][1] != orig_e[slot_i][1])
            l2d_mod = disk_char_pcks.get(l2d_vid, False) if l2d_vid else False

            entry = {
                "slot_key": f"{pfx}:{slot_i}",
                "studio_id": f"puppet:{pfx}:{slot_i}",
                "pck_file": f"asset/image_puppet/{pfx}.pck",
                "icon_pck_file": f"asset/icon/item/{pfx}.pck",
                "slot": slot_i,
                "static_vid": vid,
                "base_char": base_char,
                "item_ids": iids,
                "name_cn": cn_name,
                "grade": grade,
                "static_modified": static_mod,
                "live2d_vid": l2d_vid,
                "live2d_studio_id": f"char:{l2d_vid}" if (l2d_vid and l2d_vid in disk_char_pcks) else None,
                "live2d_pck_exists": bool(l2d_vid and l2d_vid in disk_char_pcks),
                "live2d_modified": l2d_mod,
            }
            puppet_slot_map[f"{pfx}:{slot_i}"] = entry
            puppet_by_base_char.setdefault(base_char, []).append(entry)

    # -------------------------------------------------------------------------
    # Map Soul Carta Slots: pc0..pc2, ig0
    # -------------------------------------------------------------------------
    carta_slot_map = {}
    for pfx in ["ig0", "pc0", "pc1", "pc2"]:
        cur_pck = os.path.join(CLIENT, "asset", "soul_carta", f"{pfx}.pck")
        if not os.path.exists(cur_pck):
            continue
        cur_e = read_pck_entries_raw(cur_pck)
        orig_e = read_pck_entries_raw(cur_pck + ".orig") if os.path.exists(cur_pck + ".orig") else cur_e
        vids_sorted = sorted(v for v in carta_items_by_vid.keys() if v.startswith(pfx))
        print(f"  Soul Carta {pfx}: sav_vids={len(vids_sorted)}, pck_slots={len(cur_e)}")
        if len(vids_sorted) == len(cur_e):
            for slot_i, vid in enumerate(vids_sorted):
                items = carta_items_by_vid[vid]
                # Prefer normal non-prism name first
                names = [x[1] for x in items if x[1] and "棱镜" not in x[1]] or [x[1] for x in items if x[1]]
                cn_name = names[0] if names else vid
                carta_slot_map[f"{pfx}:{slot_i}"] = {
                    "slot_key": f"{pfx}:{slot_i}",
                    "studio_id": f"carta:{pfx}:{slot_i}",
                    "carta_vid": vid,
                    "name_cn": cn_name,
                    "item_ids": [x[0] for x in items],
                    "modified": cur_e[slot_i][1] != orig_e[slot_i][1],
                }

    # -------------------------------------------------------------------------
    # Map Spa Live2D (scXXX_01 / smXXX_01) & Spa Icons (asset/icon/spa/scK.pck)
    # -------------------------------------------------------------------------
    spa_by_base_char = {}
    all_spa_vids_sav = set()
    def collect_spa_vids(node):
        if isinstance(node, str) and re.match(r"^s[cm]\d{3}_\d{2}$", node.strip()):
            all_spa_vids_sav.add(node.strip())
        elif isinstance(node, dict):
            for vv in node.values():
                collect_spa_vids(vv)
        elif isinstance(node, list):
            for vv in node:
                collect_spa_vids(vv)

    for tbl in (sav_spa_skin, sav_spa_costume):
        collect_spa_vids(tbl)

    # Check Spa icon pcks sc0..sc5, sm0..sm2
    spa_icon_slot_by_vid = {}
    for spfx in ["sc0", "sc1", "sc2", "sc3", "sc4", "sc5", "sm0", "sm1", "sm2"]:
        ipck = os.path.join(CLIENT, "asset", "icon", "spa", f"{spfx}.pck")
        if not os.path.exists(ipck):
            continue
        ie = read_pck_entries_raw(ipck)
        svids = sorted(v for v in (all_spa_vids_sav | {k for k in disk_char_pcks if k.startswith(spfx)}) if v.startswith(spfx))
        print(f"  Spa icon {spfx}: vids={len(svids)}, pck_slots={len(ie)}")
        if len(svids) == len(ie):
            for si, sv in enumerate(svids):
                spa_icon_slot_by_vid[sv] = f"asset/icon/spa/{spfx}.pck#{si}"

    for vid in sorted(all_spa_vids_sav | {k for k in disk_char_pcks if re.match(r"^s[cm]\d{3}_\d{2}$", k)}):
        base_char = vid[1:].split("_")[0]  # sc051_01 -> c051
        pck_exists = vid in disk_char_pcks
        spa_by_base_char.setdefault(base_char, []).append({
            "spa_vid": vid,
            "studio_id": f"char:{vid}" if pck_exists else None,
            "pck_file": f"asset/character/{vid}.pck" if pck_exists else None,
            "pck_exists": pck_exists,
            "modified": disk_char_pcks.get(vid, False),
            "has_candidate": f"char:{vid}" in cand_ids,
            "spa_icon_slot": spa_icon_slot_by_vid.get(vid),
        })

    # -------------------------------------------------------------------------
    # Build Master Character Cross-Reference (c000..c599, m001..m299)
    # -------------------------------------------------------------------------
    print("[4/5] Building unified Character <-> Skin <-> Spa <-> Puppet cross-reference...")
    all_base_chars = set()
    skins_by_base = {}
    chibis_by_base = {}

    for vid, mod in disk_char_pcks.items():
        m_c = re.match(r"^([cm]\d{3})_(\d{2}[a-z]?)$", vid)
        if m_c:
            bc = m_c.group(1)
            all_base_chars.add(bc)
            skins_by_base.setdefault(bc, []).append({
                "vid": vid,
                "studio_id": f"char:{vid}",
                "name_cn": vid_names.get(vid, ""),
                "modified": mod,
                "has_candidate": f"char:{vid}" in cand_ids,
            })
            continue
        m_x = re.match(r"^x([cm]\d{3})_(\d{2})$", vid)
        if m_x:
            bc = m_x.group(1)
            suf = m_x.group(2)
            all_base_chars.add(bc)
            if suf != "10":
                chibis_by_base.setdefault(bc, []).append({
                    "vid": vid,
                    "studio_id": f"char:{vid}",
                    "modified": mod,
                })

    for bc in list(spa_by_base_char.keys()) + list(puppet_by_base_char.keys()):
        if re.match(r"^[cm]\d{3}$", bc):
            all_base_chars.add(bc)

    # Map character_idx -> base_char via store_character_skin_data.sav
    char_idx_by_base = {}
    for sid, srow in sav_skin.items():
        if not isinstance(srow, dict):
            continue
        v = str(srow.get("view_idx", "")).strip()
        cidx = str(srow.get("character_idx", "")).strip()
        m_c = re.match(r"^([cm]\d{3})_", v)
        if m_c and cidx and cidx != "0":
            char_idx_by_base.setdefault(m_c.group(1), []).append(cidx)

    characters_out = {}
    for bc in sorted(all_base_chars):
        skins = sorted(skins_by_base.get(bc, []), key=lambda x: x["vid"])
        spas = sorted(spa_by_base_char.get(bc, []), key=lambda x: x["spa_vid"])
        puppets = puppet_by_base_char.get(bc, [])
        chibis = sorted(chibis_by_base.get(bc, []), key=lambda x: x["vid"])
        cidxs = sorted(set(char_idx_by_base.get(bc, [])))

        # Pick best canonical Chinese character name
        cn_name = ""
        for pref_suf in ["_01", "_02", "_00", "_10"]:
            pv = bc + pref_suf
            if vid_names.get(pv):
                cn_name = vid_names[pv]
                break
        if not cn_name:
            for sk in skins:
                if sk["name_cn"]:
                    cn_name = sk["name_cn"]
                    break
        if not cn_name and cidxs:
            for ci in cidxs:
                if char_idx_names.get(ci):
                    cn_name = char_idx_names[ci]
                    break
        if not cn_name and puppets:
            cn_name = puppets[0]["name_cn"].replace("人偶", "").replace("傀儡", "")
        if not cn_name:
            cn_name = bc

        any_skin_mod = any(s["modified"] or s["has_candidate"] for s in skins)
        any_spa_mod = any(s["modified"] or s["has_candidate"] for s in spas)
        any_pup_mod = any(p["static_modified"] or p["live2d_modified"] for p in puppets)
        va_info = va_map.get(bc)

        role_tag = "唯一男主" if bc in ("c000", "c444") else ("已性转/重点追踪" if (any_skin_mod or bc in va_map) else "原版女角/其他")

        characters_out[bc] = {
            "base_char": bc,
            "name_cn": cn_name,
            "role_tag": role_tag,
            "character_idxs": cidxs,
            "skins": skins,
            "spa": spas,
            "puppets": puppets,
            "battle_chibis": chibis,
            "va_clone": va_info if isinstance(va_info, dict) else None,
            "flags": {
                "has_spa_pck": any(s["pck_exists"] for s in spas),
                "has_puppet": len(puppets) > 0,
                "has_live2d_puppet": any(p["live2d_pck_exists"] for p in puppets),
                "skin_modified_or_cand": any_skin_mod,
                "spa_modified": any_spa_mod,
                "puppet_modified": any_pup_mod,
            },
        }

    summary_stats = {
        "total_characters": len(characters_out),
        "characters_with_spa_pck": sum(1 for c in characters_out.values() if c["flags"]["has_spa_pck"]),
        "characters_with_spa_sav_entry": sum(1 for c in characters_out.values() if len(c["spa"]) > 0),
        "characters_with_static_puppet": sum(1 for c in characters_out.values() if c["flags"]["has_puppet"]),
        "characters_with_live2d_puppet": sum(1 for c in characters_out.values() if c["flags"]["has_live2d_puppet"]),
        "total_puppet_slots": len(puppet_slot_map),
        "modified_static_puppets": sum(1 for p in puppet_slot_map.values() if p["static_modified"]),
        "total_live2d_puppets": sum(1 for p in puppet_slot_map.values() if p["live2d_pck_exists"]),
        "modified_live2d_puppets": sum(1 for p in puppet_slot_map.values() if p["live2d_modified"]),
        "genderbent_or_tracked_chars": sum(1 for c in characters_out.values() if c["role_tag"] == "已性转/重点追踪"),
        "resolved_soul_carta_slots": len(carta_slot_map),
    }
    print("  Summary stats:", json.dumps(summary_stats, ensure_ascii=False, indent=2))

    # Save JSON
    json_out_path = os.path.join(WORKSHOP_DIR, "06_全角色对应温泉与人偶全追踪映射表.json")
    full_payload = {
        "summary": summary_stats,
        "characters": characters_out,
        "puppet_slots": puppet_slot_map,
        "carta_slots": carta_slot_map,
    }
    with open(json_out_path, "w", encoding="utf-8") as f:
        json.dump(full_payload, f, ensure_ascii=False, indent=2)

    # Save Markdown report
    print("[5/5] Writing Markdown master cross-reference table...")
    md = []
    md.append("# 《天命之子 Destiny Child》全角色 ↔ 温泉 (`sc*`) ↔ 动态/图鉴人偶 (`xc*` / `yc*`) 完整追踪映射总表\n")
    md.append("## 一、全局资产关联统计\n")
    md.append(f"- **已索引角色总数 (`c000`–`c570` / `m001`–`m280`)**：`{summary_stats['total_characters']}` 名")
    md.append(f"- **拥有实装温泉 Live2D 模型 (`asset/character/sc*_01.pck` / `sm*_01.pck`)**：`{summary_stats['characters_with_spa_pck']}` 名（数据表预留共 `{summary_stats['characters_with_spa_sav_entry']}` 名）")
    md.append(f"- **拥有图鉴静态人偶 (`asset/image_puppet/yc0..yc4, ym0..ym2.pck`)**：`{summary_stats['total_puppet_slots']}` 个槽位（覆盖 `{summary_stats['characters_with_static_puppet']}` 名角色，其中已性转替换 `{summary_stats['modified_static_puppets']}` 个）")
    md.append(f"- **拥有装备动态 Live2D 人偶 (`asset/character/xc*_10.pck` / `xm*_10.pck`)**：`{summary_stats['total_live2d_puppets']}` 个（其中已性转替换 `{summary_stats['modified_live2d_puppets']}` 个）")
    md.append(f"- **唯一男主 (`c000` / `c444`) + 性转女化重点追踪角色**：`2 + {summary_stats['genderbent_or_tracked_chars']}` 名\n")

    def fmt_row(c):
        bc = c["base_char"]
        nm = c["name_cn"]
        sk_str = ", ".join(
            f"`{s['vid']}`" + ("★" if s["has_candidate"] else ("✓" if s["modified"] else ""))
            for s in c["skins"]
        ) or "—"
        spa_parts = []
        for sp in c["spa"]:
            if sp["pck_exists"]:
                st = "✓已改" if sp["modified"] else "原版(浴巾)"
                ic = f" ({sp['spa_icon_slot'].split('/')[-1]})" if sp.get("spa_icon_slot") else ""
                spa_parts.append(f"`{sp['spa_vid']}` [{st}]{ic}")
            else:
                spa_parts.append(f"`{sp['spa_vid']}` [仅表无pck]")
        spa_str = "<br>".join(spa_parts) if spa_parts else "无温泉"

        pup_parts = []
        for p in c["puppets"]:
            st_s = "✓已女化" if p["static_modified"] else "原版"
            l2d_s = (
                f" + 动态 `{p['live2d_vid']}`({'✓已改' if p['live2d_modified'] else '原版'})"
                if p["live2d_pck_exists"]
                else " (纯静态无xc)"
            )
            pup_parts.append(f"**{p['name_cn']}** (`{p['static_vid']}` → `{p['slot_key']}` [{st_s}]){l2d_s}")
        pup_str = "<br>".join(pup_parts) if pup_parts else "无人偶"
        return f"| `{bc}` | **{nm}** | {sk_str} | {spa_str} | {pup_str} |"

    md.append("## 二、唯一男主 (`Master` 程肖宇) 关联资产\n")
    md.append("| 角色ID | 中文名 | 皮肤模型 (`✓`已改 / `★`候选) | 对应温泉 (`sc*`) | 对应图鉴人偶 (`yc*[slot]`) & 动态人偶 (`xc*_10`) |")
    md.append("| :--- | :--- | :--- | :--- | :--- |")
    for bc in ("c000", "c444"):
        if bc in characters_out:
            md.append(fmt_row(characters_out[bc]))

    md.append("\n## 三、全部性转女化 / 重点追踪角色（本体 ↔ 温泉 ↔ 人偶 一一对应表）\n")
    md.append("> 说明：在 `http://127.0.0.1:18765/` 右侧详情栏现已内置 **【🔗 同角色关联资产一键跳转】**，点击任意角色皮肤即可一键跳到她的 `♨️温泉(sc)`、`🧸动态人偶(xc)` 或 `🖼️图鉴人偶(yc)` 槽位。\n")
    md.append("| 角色ID | 中文名 | 皮肤模型 (`✓`已改 / `★`候选) | 对应温泉 (`sc*`) | 对应图鉴人偶 (`yc*[slot]`) & 动态人偶 (`xc*_10`) |")
    md.append("| :--- | :--- | :--- | :--- | :--- |")
    for bc, c in characters_out.items():
        if c["role_tag"] == "已性转/重点追踪":
            md.append(fmt_row(c))

    md.append("\n## 四、全角色完整索引总表（含全部原生女角与怪物 `c001`–`c570` / `m001`–`m280`）\n")
    md.append("| 角色ID | 中文名 | 类别 | 皮肤数 | 温泉 (`sc*`/`sm*`) | 图鉴人偶槽位 (`yc*`/`ym*`) | 动态人偶 (`xc*_10`/`xm*_10`) |")
    md.append("| :--- | :--- | :--- | :---: | :--- | :--- | :--- |")
    for bc, c in characters_out.items():
        spa_short = ", ".join(f"`{s['spa_vid']}`" for s in c["spa"] if s["pck_exists"]) or "—"
        pup_short = ", ".join(f"`{p['slot_key']}` ({p['name_cn']})" for p in c["puppets"]) or "—"
        l2d_short = ", ".join(f"`{p['live2d_vid']}`" for p in c["puppets"] if p["live2d_pck_exists"]) or "—"
        md.append(f"| `{bc}` | {c['name_cn']} | {c['role_tag']} | {len(c['skins'])} | {spa_short} | {pup_short} | {l2d_short} |")

    md_out_path = os.path.join(WORKSHOP_DIR, "06_全角色对应温泉与人偶全追踪映射表.md")
    with open(md_out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")
    print(f"Done! Wrote:\n  {json_out_path}\n  {md_out_path}")


if __name__ == "__main__":
    main()
