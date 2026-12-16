# -*- coding: utf-8 -*-
"""Read-only inventory of asset/character/*.pck after the v10/v11 overnight batches.
Writes ONLY to 06_贴图空间重绘方案/staging/00_inventory.{md,json}. Never writes to the game dir."""
import os, sys, re, json, glob, hashlib, datetime, collections

ROOT = r"d:\code\workspace\gemini"
G = os.path.join(ROOT, r"dc_client_files\com.NextFloor.DestinyChild\files\asset\character")
CLIENT_FILES = os.path.join(ROOT, r"dc_client_files\com.NextFloor.DestinyChild\files")
W = os.path.join(ROOT, r"dc_bespoke_workshop\05_Al2d真多部件动态Live2D工作流")
CACHE = os.path.join(W, "nativerig_v31_cache")
VCACHE = os.path.join(ROOT, r"dc_model_viewer\.cache")
CAND_DIR = os.path.join(ROOT, r"dc_model_viewer\candidates")
KEEP_DIR = os.path.join(W, "user_approved_keep_backup")
OUT_DIR = os.path.join(ROOT, r"dc_bespoke_workshop\06_贴图空间重绘方案\staging")
XREF = os.path.join(ROOT, r"dc_bespoke_workshop\06_全角色对应温泉与人偶全追踪映射表.json")

T = lambda s: datetime.datetime.strptime(s, "%Y-%m-%d %H:%M:%S").timestamp()
T_0100 = T("2026-12-07 01:00:00")
T_V10_END = T("2026-12-07 02:20:00")
T_V11_A = T("2026-12-07 02:29:00")
T_V11_B = T("2026-12-07 02:31:00")

USER_KEEP_AS_IS = {
    "c009_00", "c009_01", "c009_02", "sc009_01", "c023_00", "c050_01", "c050_02", "c051_00", "c066_00",
    "c069_00", "c072_00", "c082_00", "c085_00", "c107_00", "c110_00", "c112_01", "c121_00", "c125_00",
    "c147_00", "c154_00", "c154_01", "c154_02", "c175_00", "c180_00", "c185_00", "c234_00", "c237_00",
    "c266_00", "c266_01", "c286_00", "c289_00", "c302_00", "c315_01", "c319_00", "c322_00", "c325_00",
    "c325_01", "c326_01", "c327_01", "c328_01", "c331_01", "c412_00",
}
BESPOKE_FINISHED = {"c132_01", "c132_02"}
MC_VIDS = ["c000_01", "c000_10", "c000_11", "c000_12", "c000_13", "c000_14", "c000_15", "c000_16", "c000_17",
           "c000_18", "c444_01", "c444_10", "c444_11"]

_sha_cache = {}


def sha(p):
    p = os.path.normcase(os.path.abspath(p))
    if p not in _sha_cache:
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for blk in iter(lambda: f.read(1 << 20), b""):
                h.update(blk)
        _sha_cache[p] = h.hexdigest()
    return _sha_cache[p]


def fmt_t(ts):
    return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


def vtype(vid):
    if vid.startswith("sc"): return "温泉sc"
    if vid.startswith("xc"): return "人偶xc"
    if re.match(r"^c\d", vid): return "角色c"
    return "其他(" + re.sub(r"\d.*", "", vid) + ")"


# ---------------- reconstruct v10/v11 job order (read-only re-implementation of bn.build_complete_target_manifest)
def male_vids_from_locale():
    sys.path.insert(0, os.path.join(ROOT, "pck_tools"))
    sys.path.insert(0, os.path.join(ROOT, "dc_model_viewer"))
    from moc_renderer import read_pck_entries
    kw = ["南度亨", "沈揆赫", "严祥铉", "闵胜雨", "金明俊", "信用友", "权昌旭", "朴成太", "郑在宪", "崔汉", "洪范基", "金新祐",
          "李相浩", "申庆宪", "安孝民", "张民赫", "崔洛允", "金永善", "金玄旭", "朴约翰", "徐元锡", "孙洙镐", "宋俊锡", "梁锡正",
          "吴仁成", "尹同期", "李基成", "李东勋", "李铉", "林采宪", "全光州", "全泰烈", "郑周元", "赵民洙", "崔胜勋", "表永宰",
          "韩信", "玄庆洙", "黄昌英", "子安武人", "杉田智和", "中村悠一", "樱井孝宏", "福山润", "神谷浩史", "小野大辅", "宫野真守",
          "梶裕贵", "冈本信彦", "松冈祯丞", "内山昂辉", "细谷佳正", "诹访部顺一", "游佐浩二", "鸟海浩辅", "绿川光", "石田彰", "保志总一朗",
          "朴相勋", "金惠成", "金迪奥", "刘东均", "金光国", "严相铉", "金正勋", "郑成勋", "李章源", "崔元亨", "安长赫", "高求仁",
          "李概润", "姜浩哲", "李明浩", "方时宇"]
    _, loc = read_pck_entries(os.path.join(CLIENT_FILES, "locale.pck.orig"))
    out = set()
    for ln in loc[78]["data"].decode("utf-8", "ignore").splitlines():
        ps = ln.split("\t")
        if len(ps) >= 2 and any(k in ps[1] for k in kw):
            out.add(ps[0].strip())
    return out


def build_families(male_cv, use_live_mod):
    xref = json.load(open(XREF, encoding="utf-8"))
    ex_fem_fam = {"c038", "c063", "c086", "c130", "c142", "c218", "c261", "c316", "c377", "c389", "c422", "c497", "c510"}
    ex_fem = {"c319_01", "c319_02", "c346_02", "c361_01", "c361_02", "c362_10", "c413_01", "c413_02", "c481_01",
              "c481_02", "c481_88", "c482_01", "c482_02", "c482_10", "c488_01", "c488_02", "c488_20"}
    ex_male = {"c141_00", "c141_01", "c141_02", "c319_00", "c362_01", "c362_02", "c362_11"}
    fams = []
    for bc, ch in sorted(xref["characters"].items()):
        if not bc.startswith("c") or bc in ("c000", "c444") or bc in ex_fem_fam:
            continue
        ms, bosses = [], []
        for sk in ch["skins"]:
            v = sk["vid"]
            if v in ex_fem:
                continue
            pc = os.path.join(G, f"{v}.pck"); po = pc + ".orig"
            live_mod = False
            if use_live_mod and os.path.exists(pc) and os.path.exists(po):
                live_mod = os.path.getsize(pc) != os.path.getsize(po) or sha(pc) != sha(po)
            cand = os.path.exists(os.path.join(CAND_DIR, f"char_{v}.pck"))
            if not ((v in ex_male) or live_mod or cand or (v in male_cv)):
                continue
            if re.search(r"_(87|88|89)$", v): bosses.append(v)
            else: ms.append(v)
        if not ms:
            continue
        base_male = (f"{bc}_01" in ms) or (f"{bc}_02" in ms)
        spas = [sp["spa_vid"] for sp in ch["spa"] if sp["pck_exists"]] if base_male else []
        pups = ch["puppets"] if base_male else []
        fams.append(dict(base_char=bc, male_skins=ms, boss_clones=bosses, spas=spas, puppets=pups))
    return fams


def job_order(fams):
    jobs, seen = [], set()
    for f in fams:
        if f["base_char"] == "c009":
            continue
        for v in f["male_skins"]:
            if v not in seen and v not in USER_KEEP_AS_IS and v not in BESPOKE_FINISHED:
                jobs.append(v); seen.add(v)
        for v in f["spas"]:
            if v not in seen and v not in USER_KEEP_AS_IS and v not in BESPOKE_FINISHED:
                jobs.append(v); seen.add(v)
        for p in f["puppets"]:
            lv = p.get("live2d_vid")
            if p.get("live2d_pck_exists") and lv and lv not in seen and lv not in USER_KEEP_AS_IS:
                jobs.append(lv); seen.add(lv)
    for v in ["m056_00", "m056_01", "m056_02", "sm056_01", "xm056_10", "m059_00", "m059_01", "m059_02", "sm059_01", "v017_02"]:
        if v not in seen and v not in USER_KEEP_AS_IS:
            jobs.append(v); seen.add(v)
    return jobs


def v10_eligible(vid):
    prev = os.path.join(CACHE, "preview_c066_01_v10.png" if vid == "c066_01" else f"preview_{vid}.png")
    return os.path.exists(os.path.join(G, f"{vid}.pck.orig")) and os.path.exists(prev)


# ---------------- backup candidate index
def index_candidates():
    idx = collections.defaultdict(list)
    roots = [
        os.path.join(W, "output_models"),
        KEEP_DIR,
        CAND_DIR,
        VCACHE,
    ]
    roots += glob.glob(os.path.join(ROOT, "dc_mod_assets", "*", "after"))
    roots += glob.glob(os.path.join(ROOT, "dc_mod_assets", "sets", "*", "after"))
    roots += [os.path.join(ROOT, r"dc_mod_assets\09_31名原版女角修改版备份\character_pck"),
              os.path.join(ROOT, r"dc_mod_assets\14_4层定制Live2D样板与AI女声重制\live2d_pck"),
              os.path.join(ROOT, r"dc_bespoke_workshop\04_待确认外部样板模型\staged_pcks")]
    for r in roots:
        if not os.path.isdir(r):
            continue
        for dp, _, fns in os.walk(r):
            for fn in fns:
                m = re.match(r"^(?:char_)?([a-z]+\d+_\d+)\.pck$", fn)
                if m:
                    p = os.path.join(dp, fn)
                    idx[m.group(1)].append(p)
    # G-side extra backup suffixes (not .orig)
    for fn in os.listdir(G):
        m = re.match(r"^([a-z]+\d+_\d+)\.pck\.(.+)$", fn)
        if m and m.group(2) != "orig":
            idx[m.group(1)].append(os.path.join(G, fn))
    return idx


def main():
    t0 = datetime.datetime.now()
    pcks = sorted(fn[:-4] for fn in os.listdir(G) if re.match(r"^[^.]+\.pck$", fn))
    print(f"[inv] {len(pcks)} pck files", flush=True)

    male_cv = male_vids_from_locale()
    jobs_strict = job_order(build_families(male_cv, use_live_mod=False))
    jobs_loose = job_order(build_families(male_cv, use_live_mod=True))
    LAST_V10 = "c352_00"
    def v10_set(jobs):
        if LAST_V10 not in jobs:
            return set(), []
        upto = jobs[: jobs.index(LAST_V10) + 1]
        return {v for v in upto if v10_eligible(v)}, upto
    v10_strict, upto_strict = v10_set(jobs_strict)
    v10_loose, upto_loose = v10_set(jobs_loose)
    print(f"[inv] v10 reconstructed strict={len(v10_strict)} loose={len(v10_loose)}", flush=True)

    cands = index_candidates()
    rows = []
    for vid in pcks:
        p = os.path.join(G, f"{vid}.pck")
        st = os.stat(p)
        mt = st.st_mtime
        h = sha(p)
        orig = p + ".orig"
        has_orig = os.path.exists(orig)
        orig_sha = sha(orig) if has_orig and mt >= T_0100 else None
        by_mtime_v10 = (T_0100 <= mt <= T_V10_END) and vid not in BESPOKE_FINISHED
        in_v11 = T_V11_A <= mt <= T_V11_B
        v10_recon = vid in v10_loose
        # uncertain = only selected because current file differs from .orig (live_mod, which v10/v11 themselves cause)
        v10_uncertain = (vid in v10_loose) and (vid not in set(jobs_strict))
        v10 = by_mtime_v10 or (v10_recon and mt >= T_0100)
        row = dict(
            vid=vid, type=vtype(vid), protagonist=vid.startswith(("c000_", "c444_")),
            mtime=fmt_t(mt), size=st.st_size, sha12=h[:12], sha256=h,
            v10_overwritten=v10, v10_by_mtime_survivor=by_mtime_v10, v10_by_job_order=v10_recon and mt >= T_0100,
            v10_uncertain_gender_rule=v10_uncertain and mt >= T_0100,
            v11_overwritten=in_v11,
            special="c286_10 于 02:26:46 单独被改(v11试跑?)" if vid == "c286_10" else (
                "手工精修(非批量) 01:19~01:20" if vid in BESPOKE_FINISHED and T_0100 <= mt <= T_V10_END else ""),
            modified_after_0100=mt >= T_0100,
            has_orig=has_orig,
            cur_equals_orig=(orig_sha == h) if orig_sha else None,
            has_preview=os.path.exists(os.path.join(CACHE, f"preview_{vid}.png")),
            has_gpt_v32=os.path.exists(os.path.join(CACHE, f"gpt_v32_{vid}.png")),
            has_rest_json=os.path.exists(os.path.join(VCACHE, f"cubism21_v31_{vid}.json")),
            in_keep=vid in USER_KEEP_AS_IS,
        )
        # recovery candidates (only hash for affected or keep models to save time)
        cl = []
        need_hash = row["modified_after_0100"] or row["in_keep"]
        for cp in cands.get(vid, []):
            cst = os.stat(cp)
            e = dict(path=cp, mtime=fmt_t(cst.st_mtime), mtime_ts=cst.st_mtime, size=cst.st_size)
            if need_hash:
                e["sha12"] = sha(cp)[:12]
                if has_orig:
                    e["is_vanilla_orig"] = sha(cp) == sha(orig)
                e["equals_current"] = sha(cp) == h
            cl.append(e)
        cl.sort(key=lambda e: e["mtime_ts"], reverse=True)
        pre = [e for e in cl if e["mtime_ts"] < T_0100 and not e.get("is_vanilla_orig") and not e.get("equals_current")]
        row["recovery_candidates"] = [{k: v for k, v in e.items() if k != "mtime_ts"} for e in cl]
        row["best_pre_v10_candidate"] = ({k: v for k, v in pre[0].items() if k != "mtime_ts"} if pre else None)
        row["recoverable_modded"] = bool(pre)
        if row["in_keep"]:
            kp = os.path.join(KEEP_DIR, f"{vid}.pck")
            row["keep_backup_exists"] = os.path.exists(kp)
            row["keep_backup_sha12"] = sha(kp)[:12] if os.path.exists(kp) else None
            row["keep_sha_match"] = (sha(kp) == h) if os.path.exists(kp) else None
        rows.append(row)

    by = {r["vid"]: r for r in rows}

    # ---------- special section
    def info(p):
        if not os.path.exists(p): return None
        return dict(path=p, mtime=fmt_t(os.path.getmtime(p)), size=os.path.getsize(p), sha256=sha(p))
    special = {
        "c132_02": dict(current=info(os.path.join(G, "c132_02.pck")), v94_approved=info(os.path.join(G, "c132_02.pck.v94_approved")),
                        orig=info(os.path.join(G, "c132_02.pck.orig"))),
        "c132_01": dict(current=info(os.path.join(G, "c132_01.pck")), orig=info(os.path.join(G, "c132_01.pck.orig"))),
        "c066_01": dict(current=info(os.path.join(G, "c066_01.pck")), orig=info(os.path.join(G, "c066_01.pck.orig")),
                        staging_restore_v96=info(os.path.join(OUT_DIR, "c066_01_restore_v96", "c066_01.pck"))),
    }
    for k, d in special.items():
        d["other_candidates"] = by.get(k, {}).get("recovery_candidates", [])

    # ---------- summary
    v10s = [r["vid"] for r in rows if r["v10_overwritten"]]
    v11s = [r["vid"] for r in rows if r["v11_overwritten"]]
    union = sorted(set(v10s) | set(v11s) | ({"c286_10"} if "c286_10" in by else set()))
    keep_changed = [r["vid"] for r in rows if r["in_keep"] and r.get("keep_sha_match") is False]
    keep_missing = sorted(USER_KEEP_AS_IS - set(pcks))
    keep_mtime_after = [r["vid"] for r in rows if r["in_keep"] and r["modified_after_0100"]]
    other_after = [r["vid"] for r in rows if r["modified_after_0100"] and r["vid"] not in union]
    summary = dict(
        total_pck=len(rows),
        v10_count=len(v10s), v10_survivors_by_mtime=sum(r["v10_by_mtime_survivor"] for r in rows),
        v10_reconstructed_strict=len(v10_strict), v10_reconstructed_loose=len(v10_loose),
        v10_uncertain=[r["vid"] for r in rows if r["v10_uncertain_gender_rule"]],
        v11_count=len(v11s), union_count=len(union),
        union_with_female_art=sum(1 for v in union if by[v]["has_preview"] or by[v]["has_gpt_v32"]),
        union_with_preview=sum(1 for v in union if by[v]["has_preview"]),
        union_with_gpt_v32=sum(1 for v in union if by[v]["has_gpt_v32"]),
        union_with_rest_json=sum(1 for v in union if by[v]["has_rest_json"]),
        union_with_orig=sum(1 for v in union if by[v]["has_orig"]),
        union_recoverable_modded=sum(1 for v in union if by[v]["recoverable_modded"]),
        union_recoverable_list=[v for v in union if by[v]["recoverable_modded"]],
        protagonist_in_union=[v for v in union if by[v]["protagonist"]],
        keep_changed=keep_changed, keep_missing=keep_missing, keep_mtime_after_0100=keep_mtime_after,
        modified_after_0100_not_in_union=other_after,
        v10_only=sorted(set(v10s) - set(v11s)), v11_only=sorted(set(v11s) - set(v10s)),
        v10_and_v11=sorted(set(v10s) & set(v11s)),
        generated=fmt_t(datetime.datetime.now().timestamp()),
        elapsed_sec=(datetime.datetime.now() - t0).total_seconds(),
    )
    os.makedirs(OUT_DIR, exist_ok=True)
    out = dict(summary=summary, special=special, notes=[
        "v10 判定 = (01:00~02:20 mtime 且非 c132_01/02) 或 (按 v10 脚本 job 顺序重建、在最后一个 v10 幸存文件 c352_00 之前、满足 .orig+preview 条件、且当前 mtime>=01:00)。",
        "v10/v11 均未写出 manifest（v10_goal_audit_manifest.json / v11_goal_audit_manifest.json 不存在），因此 v10 被 v11 覆盖部分只能按 job 顺序推断。",
        "v11 判定 = mtime 在 02:29:00~02:31:00。c286_10 (02:26:46) 单独标注并计入并集。",
        "注意：v10 前的真实状态多为 12-06 17:00~18:59 批量(nativerig v3.x)写入的版本，这些版本没有单独备份；候选多为 dc_mod_assets/06_男性天子性转女性换皮/after (12-05) 等更早的改版，只能算‘较早改版’而非‘确切覆盖前版本’。",
        "best_pre_v10_candidate = mtime<01:00、非原版 .orig、非当前文件的最新备份；无法用哈希证明它就是 v10 前的确切版本（无覆盖前哈希记录）。",
    ], rows=rows)
    json.dump(out, open(os.path.join(OUT_DIR, "00_inventory.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # ---------- markdown
    B = lambda x: "Y" if x else ("" if x is None else "-")
    L = []
    L.append("# 00 盘点：asset/character/*.pck（v10/v11 夜间批量覆盖后）\n")
    L.append(f"生成时间 {summary['generated']}，脚本 `06_贴图空间重绘方案/tools/inventory.py`（只读）。机器可读版：`00_inventory.json`。\n")
    L.append("## 汇总\n")
    s = summary
    L += [f"- pck 总数：{s['total_pck']}",
          f"- 被 v10 覆盖：**{s['v10_count']}**（其中 mtime 仍是 v10 时间的幸存文件 {s['v10_survivors_by_mtime']}；按 job 顺序重建 strict={s['v10_reconstructed_strict']} / loose={s['v10_reconstructed_loose']}；其中 {len(s['v10_uncertain'])} 个仅靠 live_mod(当前≠.orig) 入选——locale CV 名单几乎不命中，v10 运行时这些文件已是 12-05/12-06 改版，同样 live_mod，故判定可信；v11 实际覆盖序列 c007_00→c237_01 与重建顺序完全吻合）",
          f"- 被 v11 覆盖：**{s['v11_count']}**（02:29~02:30）；另 c286_10 02:26:46 单独被改",
          f"- 并集（v10 ∪ v11 ∪ c286_10）：**{s['union_count']}**；v10 独有 {len(s['v10_only'])}、v11 独有 {len(s['v11_only'])}、两者都有 {len(s['v10_and_v11'])}",
          f"- 并集中有女版原画（preview 或 gpt_v32）：**{s['union_with_female_art']}**（preview {s['union_with_preview']} / gpt_v32 {s['union_with_gpt_v32']}）；有 rest-pose json {s['union_with_rest_json']}；有 .orig {s['union_with_orig']}",
          f"- 并集中可找回非原版的覆盖前备份候选：**{s['union_recoverable_modded']}**：{', '.join(s['union_recoverable_list']) or '无'}",
          f"- 并集中主角模型：{', '.join(s['protagonist_in_union']) or '无'}",
          f"- **保留名单被改动（sha 与 user_approved_keep_backup 不一致）：{', '.join(s['keep_changed']) or '0 个'}**；保留名单缺文件：{', '.join(s['keep_missing']) or '无'}；保留名单 mtime>=01:00：{', '.join(s['keep_mtime_after_0100']) or '无'}",
          f"- 01:00 之后被改但不在并集：{', '.join(s['modified_after_0100_not_in_union']) or '无'}",
          ""]
    L.append("## 重点：c132_02 / c132_01 / c066_01\n")
    for k, d in special.items():
        L.append(f"### {k}")
        for kk in ("current", "v94_approved", "orig", "staging_restore_v96"):
            if kk in d:
                x = d[kk]
                L.append(f"- {kk}: " + (f"sha256 `{x['sha256']}` mtime {x['mtime']} size {x['size']}" if x else "不存在"))
        if k == "c132_02" and d["current"] and d["v94_approved"]:
            same = d["current"]["sha256"] == d["v94_approved"]["sha256"]
            L.append(f"- 当前 vs v94_approved：**{'相同' if same else '不同'}**（当前 mtime {d['current']['mtime']}，v94_approved mtime {d['v94_approved']['mtime']}；当前较新，推测为脖子修正版）")
        if k == "c066_01" and d["current"] and d.get("staging_restore_v96"):
            L.append(f"- 当前 vs staging 重建：{'相同' if d['current']['sha256'] == d['staging_restore_v96']['sha256'] else '不同'}")
        oc = d["other_candidates"]
        if oc:
            L.append("- 其他备份候选：" + "; ".join(f"`{e['path']}` {e['mtime']} sha12={e.get('sha12','')}" for e in oc[:6]))
        L.append("")
    L.append("## 受影响模型明细（并集 + 01:00 后被改 + 保留名单）\n")
    hdr = "| vid | 类型 | 主角 | mtime | 大小 | sha12 | v10 | v11 | 特殊 | .orig | preview | gpt_v32 | rest json | 保留 | 保留sha一致 | 覆盖前候选(最新) |"
    L.append(hdr); L.append("|" + "|".join(["---"] * (hdr.count("|") - 1)) + "|")
    def mdrow(r):
        bc = r["best_pre_v10_candidate"]
        bcs = f"`{os.path.relpath(bc['path'], ROOT)}` {bc['mtime']}" if bc else ""
        v10s_ = ("Y(mtime)" if r["v10_by_mtime_survivor"] else ("Y(顺序推断)" if r["v10_overwritten"] else "-")) + ("?" if r["v10_uncertain_gender_rule"] else "")
        return (f"| {r['vid']} | {r['type']} | {B(r['protagonist'])} | {r['mtime'][5:]} | {r['size']} | {r['sha12']} | {v10s_} | {B(r['v11_overwritten'])} | {r['special']} | "
                f"{B(r['has_orig'])} | {B(r['has_preview'])} | {B(r['has_gpt_v32'])} | {B(r['has_rest_json'])} | {B(r['in_keep'])} | {B(r.get('keep_sha_match')) if r['in_keep'] else ''} | {bcs} |")
    aff = [r for r in rows if r["vid"] in union or r["modified_after_0100"] or r["in_keep"]]
    for r in aff:
        L.append(mdrow(r))
    L.append("")
    L.append("## 全部 pck（简表）\n")
    L.append("| vid | 类型 | mtime | 大小 | sha12 | v10 | v11 | .orig | preview | gpt_v32 | rest json | 保留 | 候选数 |")
    L.append("|" + "|".join(["---"] * 13) + "|")
    for r in rows:
        L.append(f"| {r['vid']} | {r['type']} | {r['mtime'][5:]} | {r['size']} | {r['sha12']} | {B(r['v10_overwritten'])} | {B(r['v11_overwritten'])} | {B(r['has_orig'])} | "
                 f"{B(r['has_preview'])} | {B(r['has_gpt_v32'])} | {B(r['has_rest_json'])} | {B(r['in_keep'])} | {len(r['recovery_candidates'])} |")
    L.append("\n## 说明\n")
    L += ["- " + n for n in out["notes"]]
    open(os.path.join(OUT_DIR, "00_inventory.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if not isinstance(v, list) or len(v) < 40}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
