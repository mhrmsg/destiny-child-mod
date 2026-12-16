# -*- coding: utf-8 -*-
"""Shared safe helpers for Tier A director remasters and Lua engine branch syntax."""
import copy


def sort_phase_keys(phase_dict):
    return sorted(phase_dict.keys(), key=lambda x: int(x) if str(x).isdigit() else 999999)


def reindex_phase(actions):
    """Build consecutive '1'..'N' phase dict from a list of action dicts."""
    return {str(i + 1): act for i, act in enumerate(actions)}


def patch_step(phase_dict, step_num, dialogue=None, clear_voice=True, **fields):
    """Mutate a single step in phase_dict safely while preserving non-dialogue control fields."""
    key = str(step_num)
    if key not in phase_dict:
        raise KeyError(f"Step {key} not found in phase (keys={sort_phase_keys(phase_dict)})")
    act = phase_dict[key]
    if dialogue is not None:
        act["dialogue"] = dialogue
        if clear_voice:
            act.pop("voiceid", None)
    elif fields.get("clear_voice"):
        act.pop("voiceid", None)

    for k, v in fields.items():
        if k == "clear_voice":
            continue
        if k == "_del":
            for dk in v:
                act.pop(dk, None)
        else:
            act[k] = v


def patch_phase(phase_dict, patch_map):
    """Apply {step_num: {kw...}} to phase_dict."""
    for step_num, kw in patch_map.items():
        patch_step(phase_dict, step_num, **kw)


def sanitize_weak_mc_staging(phase_dict):
    """Ensure c000 / c444 never displays weak cry/pain/shock/unfair/shake in remastered scripts."""
    cur_ch = "none"
    for k in sort_phase_keys(phase_dict):
        act = phase_dict[k]
        if act.get("type") != "talk":
            continue
        ch = act.get("char", "")
        if ch == "none":
            cur_ch = "none"
        elif ch and ch != "keep":
            cur_ch = ch
        if cur_ch.startswith("c000") or cur_ch.startswith("c444"):
            fac = act.get("facial", "")
            if fac in ("cry", "pain", "unfair", "shock", "nonsense"):
                act["facial"] = "serious" if fac in ("pain", "cry") else "smile"
            elif fac == "confused":
                act["facial"] = "idle"
            if act.get("before_effect") in ("shake", "shake_weak"):
                act["before_effect"] = "none"
            if act.get("screen_effect") in ("dialog_shake", "shake", "shake_weak"):
                act["screen_effect"] = "none"
            if act.get("after_effect") in ("shake", "shake_weak"):
                act["after_effect"] = "none"


def make_talk(dialogue, char="none", speaker="same", pos="center", distance="normal",
              facial="idle", background=None, bgm=None, before_effect=None,
              after_effect=None, screen_effect=None, one_ani=None, branch=None,
              branch_theme=None):
    d = {
        "type": "talk",
        "dialogue": dialogue,
        "char": char,
        "speaker": speaker if char != "none" or speaker != "same" else "none",
        "pos": pos,
        "distance": distance,
        "facial": facial,
    }
    if background:
        d["background"] = background
    if bgm:
        d["bgm"] = bgm
    if before_effect:
        d["before_effect"] = before_effect
    if after_effect:
        d["after_effect"] = after_effect
    if screen_effect:
        d["screen_effect"] = screen_effect
    if one_ani:
        d["one_ani"] = one_ani
    if branch:
        d["branch"] = branch
        d["branch_theme"] = branch_theme or "ux/talk/btn_script_select_form_01.mvd"
    return d


def apply_branch_split(script_dict, split_after_step, prompt_talk,
                       branch1_label, branch1_steps,
                       branch2_label, branch2_steps,
                       converge_prepend=None, branch_bg=None):
    """Split script_dict['phase1'] cleanly into:
      phase1 (1..split_after_step + prompt choice talk with target '2'/'3')
      phase2 (branch1_steps + jump_phase -> '4')
      phase3 (branch2_steps + jump_phase -> '4')
      phase4 (converge_prepend + remaining original phase1 steps from split_after_step+1..end)
    Ensures Lua engine invariant: consecutive 1..K keys, valid background on step 1 of new phases,
    and jump_phase target '4' at end of phase2 & phase3.
    """
    p1 = script_dict["phase1"]
    keys = sort_phase_keys(p1)
    # Infer active background up to split_after_step
    last_bg = None
    last_bgm = None
    head_acts = []
    tail_acts = []
    for k in keys:
        idx_num = int(k)
        act = p1[k]
        if idx_num <= split_after_step:
            if act.get("background") and act.get("background") not in ("back", "keep"):
                last_bg = act["background"]
            if act.get("bgm") and act.get("bgm") not in ("keep", "100"):
                last_bgm = act["bgm"]
            head_acts.append(act)
        else:
            tail_acts.append(act)

    use_bg = branch_bg or last_bg or "bg089_f"

    choice_act = copy.deepcopy(prompt_talk)
    choice_act["branch_theme"] = choice_act.get("branch_theme") or "ux/talk/btn_script_select_form_01.mvd"
    choice_act["branch"] = {
        "branch1": {"selection": branch1_label, "target": "2"},
        "branch2": {"selection": branch2_label, "target": "3"},
    }
    head_acts.append(choice_act)

    def _prep_branch(steps):
        out = [copy.deepcopy(s) for s in steps]
        if out and out[0].get("type") == "talk" and not out[0].get("background"):
            out[0]["background"] = use_bg
        out.append({"type": "jump_phase", "target": "4"})
        return reindex_phase(out)

    p4_list = [copy.deepcopy(s) for s in (converge_prepend or [])] + tail_acts
    if p4_list and not p4_list[0].get("background"):
        p4_list[0]["background"] = use_bg
    if p4_list and last_bgm and not p4_list[0].get("bgm"):
        p4_list[0]["bgm"] = last_bgm

    script_dict["phase1"] = reindex_phase(head_acts)
    script_dict["phase2"] = _prep_branch(branch1_steps)
    script_dict["phase3"] = _prep_branch(branch2_steps)
    script_dict["phase4"] = reindex_phase(p4_list)
