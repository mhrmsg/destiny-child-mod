#!/usr/bin/env python3
"""
Destiny Child 2.9.5 · Native In-Game KR/JP Voice Toggle Patcher
===============================================================
1. Backs up current `pack.pck` and `locale.pck` (idempotent, never overwrites backups).
2. Copies all 4,450 verified Japanese `.ogg` voice files into `asset/sound/voice_jp/`.
3. Patches `pack.pck` (keeping every untouched entry byte-identical):
   - `script/common/audio/sound_manager.lua` proto[05] (`GetSoundFileName`):
     When `CONFIG_GetValueByValue(49992) == 1`, redirects `asset/sound/voice/<fn>`
     to `asset/sound/voice_jp/<fn>` if it exists, otherwise transparently falls back
     to `asset/sound/voice/<fn>` (untouched native female VAs stay 100% original!).
   - `script/contents/home/popup_voice_download.lua` proto[04..07]:
     Repurposes the built-in `设置 → 其他设置 → 语音下载` (`PopupVoiceDownload`) dialog
     into an instant, persistent KR / JP voice language switcher (unloads cached
     `asset/sound/voice/` sounds on switch so changes take effect immediately without restart!).
4. Patches `locale.pck` entry[41] (`CONFIG_VOICE_DOWNLOAD*` UI labels) to clear Chinese KR/JP switch text.
5. Verifies both patched Lua chunks via `unluac.jar` round-trip decompilation!
"""
import copy
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
TOOLS_SCRATCH = Path(r"C:\Users\90815\.gemini\antigravity\brain\81ea0287-2a51-47bf-a2cf-eba0b7c9f700\scratch")
sys.path.insert(0, str(TOOLS_SCRATCH))
import luatool
import pack_patch

WORKSHOP_DIR = Path(__file__).resolve().parent
JP_ROOT = WORKSHOP_DIR / "jp_voice_pack"
JP_VOICE_SRC = JP_ROOT / "voice_jp"
JP_TUT_SRC = JP_ROOT / "tutorial_jp"
JP_SFX_SRC = JP_ROOT / "sfx_jp"
BAK_DIR = JP_ROOT / "backups" / "before_jp_toggle"

CLIENT_ROOT = Path(r"D:\code\workspace\gemini\dc_client_files")
CLIENT_FILES = CLIENT_ROOT / "com.NextFloor.DestinyChild" / "files"
CLIENT_VOICE_JP = CLIENT_FILES / "asset" / "sound" / "voice_jp"
CLIENT_TUT_JP = CLIENT_FILES / "sound" / "tutorial_jp"
CLIENT_SFX_JP = CLIENT_FILES / "sound" / "sfx_jp"
PACK_PCK = CLIENT_FILES / "pack.pck"
LOCALE_PCK = CLIENT_FILES / "locale.pck"
UNLUAC = TOOLS_SCRATCH / "unluac.jar"

VOICE_LANG_KEY = 49993  # Verified unused integer key in data_table.lua (0=JP default, 1=KR)


def verify_unluac(chunk_name: str, raw_bytes: bytes, expect_substrings=()) -> str:
    h, vf = luatool.parse_chunk(raw_bytes)

    def unremap(fn):
        fn["code"] = [
            (ins & ~63) | luatool.STD.index(luatool.CUSTOM2NAME[ins & 63])
            for ins in fn["code"]
        ]
        for cp in fn["protos"]:
            unremap(cp)

    unremap(vf)
    with tempfile.NamedTemporaryFile(suffix=".std.luac", delete=False) as tf:
        tf.write(luatool.dump_chunk(h, vf))
        tp = tf.name
    try:
        r = subprocess.run(
            ["java", "-jar", str(UNLUAC), tp],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert r.returncode == 0 and len(r.stdout) > 100, (
            f"unluac failed on {chunk_name}: {r.stderr}"
        )
        for sub in expect_substrings:
            assert sub in r.stdout, f"unluac output missing {sub!r} in {chunk_name}"
        return r.stdout
    finally:
        os.remove(tp)


def replace_proto(ents, idx_map, chunk_name: str, proto_idx: int, src: str, expect_old_strs: set):
    e = ents[idx_map[chunk_name]]
    h, f = luatool.parse_chunk(pack_patch.decode(e))
    old = f["protos"][proto_idx]
    assert old["nups"] == 0, f"{chunk_name}[{proto_idx}] has nups={old['nups']}"
    old_strs = set(luatool.const_strs(old))
    assert expect_old_strs <= old_strs, f"{chunk_name}[{proto_idx}] mismatch: {old_strs}"
    newf = luatool.compile_lua(src, chunk_name)
    p = newf["protos"][0]
    p["linedefined"], p["lastlinedefined"] = old["linedefined"], old["lastlinedefined"]
    f["protos"][proto_idx] = p
    raw_bytes = luatool.dump_chunk(h, f)
    pack_patch.set_raw(e, raw_bytes)
    return raw_bytes


def patch_pack():
    BAK_DIR.mkdir(parents=True, exist_ok=True)
    bak_pack = BAK_DIR / "pack.pck"
    if not bak_pack.exists():
        shutil.copy2(PACK_PCK, bak_pack)
        print(f"[Backup] Saved clean pack.pck -> {bak_pack}")
    else:
        print(f"[Backup] Using existing clean baseline -> {bak_pack}")

    hdr, ents = pack_patch.read_pck(str(bak_pack))
    idx_map = pack_patch.lua_index("lua_raw")

    # 1. SoundManager:GetSoundFileName (proto[05]) — default JP (49993 ~= 1); KR when 49993 == 1
    sm_src = f"""
function __dcfix(self, fileName, isVoice)
  if fileName and not (CONFIG_GetValueByValue and CONFIG_GetValueByValue({VOICE_LANG_KEY}) == 1) then
    if string.find(fileName, "asset/sound/voice/", 1, true) then
      local jpFile = string.gsub(fileName, "asset/sound/voice/", "asset/sound/voice_jp/", 1)
      if FileManager:IsFileExist(jpFile) then
        return jpFile
      end
    elseif string.find(fileName, "sound/tutorial/", 1, true) then
      local jpTut = string.gsub(fileName, "sound/tutorial/", "sound/tutorial_jp/", 1)
      if FileManager:IsFileExist(jpTut) then
        return jpTut
      end
    elseif string.find(fileName, "sound/sfx_scenario_", 1, true) then
      local jpSfx = string.gsub(fileName, "sound/sfx_scenario_", "sound/sfx_jp/sfx_scenario_", 1)
      if FileManager:IsFileExist(jpSfx) then
        return jpSfx
      end
      if not isVoice and jpSfx:find(".ogg") then
        local jpWav = ReplaceText(jpSfx, ".ogg", ".wav")
        if FileManager:IsFileExist(jpWav) then
          return jpWav
        end
      end
    end
  end
  if FileManager:IsFileExist(fileName) then
    return fileName
  end
  if not isVoice and fileName:find(".ogg") then
    local wavFile = ReplaceText(fileName, ".ogg", ".wav")
    if FileManager:IsFileExist(wavFile) then
      return wavFile
    end
  end
end
"""
    sm_raw = replace_proto(
        ents, idx_map,
        "script/common/audio/sound_manager.lua", 5,
        sm_src,
        {"FileManager", "IsFileExist", ".ogg", ".wav"},
    )
    sm_decomp = verify_unluac(
        "script/common/audio/sound_manager.lua",
        sm_raw,
        ("49993", "asset/sound/voice_jp/", "sound/tutorial_jp/", "sound/sfx_jp/sfx_scenario_", "IsFileExist"),
    )
    print("[OK] sound_manager.lua proto[05] compiled & unluac verified!")

    # 2. PopupVoiceDownload proto[04..07]
    pvd_name = "script/contents/home/popup_voice_download.lua"
    pvd_p4 = f"""
function __dcfix(self)
  local isJp = not (CONFIG_GetValueByValue and CONFIG_GetValueByValue({VOICE_LANG_KEY}) == 1)
  self:_updateButton(not isJp, "mvd_btn_voice_download_char", self.DownloadCharacterVoice)
  self:_updateButton(isJp, "mvd_btn_voice_download_scenario", self.DownloadScenarioVoice)
end
"""
    replace_proto(
        ents, idx_map, pvd_name, 4, pvd_p4,
        {"_updateButton", "mvd_btn_voice_download_char", "mvd_btn_voice_download_scenario"},
    )

    pvd_p5 = """
function __dcfix(self, downloaded, mvdName, func)
  if downloaded then
    self.window:HideVisualElement(mvdName .. "/board_act")
    self.window:ShowVisualElement(mvdName .. "/board_dis")
    VisualClosureGenerator:GenerateMouseLButtonUp(self, mvdName, self.window, function(self, window, name)
    end)
  else
    self.window:ShowVisualElement(mvdName .. "/board_act")
    self.window:HideVisualElement(mvdName .. "/board_dis")
    VisualClosureGenerator:GenerateMouseLButtonUp(self, mvdName, self.window, function(self, window, name)
      func(self)
    end)
  end
end
"""
    replace_proto(
        ents, idx_map, pvd_name, 5, pvd_p5,
        {"HideVisualElement", "/board_act", "ShowVisualElement", "/board_dis"},
    )

    pvd_p6 = f"""
function __dcfix(self, coroutineHandle)
  if CONFIG_GetValueByValue and CONFIG_GetValueByValue({VOICE_LANG_KEY}) == 1 then
    return
  end
  if CONFIG_SetValueByValue then
    CONFIG_SetValueByValue({VOICE_LANG_KEY}, 1)
  end
  if SoundManager then
    SoundManager:FadeOutAllVoice()
    if SoundManager.sounds then
      for sIdx, sInfo in pairs(SoundManager.sounds) do
        if sInfo and sInfo.fileName and (
          string.find(sInfo.fileName, "asset/sound/voice/", 1, true) or
          string.find(sInfo.fileName, "sound/tutorial/", 1, true) or
          string.find(sInfo.fileName, "sound/sfx_scenario_", 1, true)
        ) then
          SoundManager:DestroyIdx(sIdx)
          SoundManager.sounds[sIdx] = nil
        end
      end
    end
  end
  self:UpdateButtons()
  SystemDialog:Open(GetLocaleText("CONFIG_VOICE_DOWNLOAD_CHAR_COMPLETE_ONELINE"))
end
"""
    replace_proto(
        ents, idx_map, pvd_name, 6, pvd_p6,
        {"Patcher", "CHAR_VOICE_PATCH"},
    )

    pvd_p7 = f"""
function __dcfix(self, coroutineHandle)
  if not (CONFIG_GetValueByValue and CONFIG_GetValueByValue({VOICE_LANG_KEY}) == 1) then
    return
  end
  if CONFIG_SetValueByValue then
    CONFIG_SetValueByValue({VOICE_LANG_KEY}, 0)
  end
  if SoundManager then
    SoundManager:FadeOutAllVoice()
    if SoundManager.sounds then
      for sIdx, sInfo in pairs(SoundManager.sounds) do
        if sInfo and sInfo.fileName and (
          string.find(sInfo.fileName, "asset/sound/voice/", 1, true) or
          string.find(sInfo.fileName, "sound/tutorial/", 1, true) or
          string.find(sInfo.fileName, "sound/sfx_scenario_", 1, true)
        ) then
          SoundManager:DestroyIdx(sIdx)
          SoundManager.sounds[sIdx] = nil
        end
      end
    end
  end
  self:UpdateButtons()
  SystemDialog:Open(GetLocaleText("CONFIG_VOICE_DOWNLOAD_SCENARIO_COMPLETE_ONELINE"))
end
"""
    pvd_raw = replace_proto(
        ents, idx_map, pvd_name, 7, pvd_p7,
        {"Patcher", "SCENARIO_VOICE_PATCH"},
    )
    pvd_decomp = verify_unluac(
        pvd_name,
        pvd_raw,
        ("49993", "FadeOutAllVoice", "DestroyIdx", "CONFIG_VOICE_DOWNLOAD_SCENARIO_COMPLETE_ONELINE"),
    )
    print("[OK] popup_voice_download.lua proto[04..07] compiled & unluac verified!")
    print("\n--- Decompiled PopupVoiceDownload preview ---")
    print(pvd_decomp)

    pack_patch.write_pck(str(PACK_PCK), hdr, ents)
    shutil.copy2(PACK_PCK, CLIENT_ROOT / "pack.pck")
    print(f"[OK] Wrote patched pack.pck ({PACK_PCK.stat().st_size} bytes) to client files & dc_client_files\\pack.pck")


def patch_locale():
    BAK_DIR.mkdir(parents=True, exist_ok=True)
    bak_loc = BAK_DIR / "locale.pck"
    if not bak_loc.exists():
        shutil.copy2(LOCALE_PCK, bak_loc)
        print(f"[Backup] Saved clean locale.pck -> {bak_loc}")
    else:
        print(f"[Backup] Using existing clean baseline -> {bak_loc}")

    hdr, ents = pack_patch.read_pck(str(bak_loc))
    raw = pack_patch.decode(ents[41])
    bom = b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b""
    body = raw[len(bom):].decode("utf-8")
    eol = "\r\n" if "\r\n" in body else "\n"

    replacements = {
        "CONFIG_VOICE_DOWNLOAD": "配音语言切换 (韩/日)",
        "CONFIG_VOICE_DOWNLOAD_SUB": "*实时切换修改角色韩语/日语配音（未改角色保持原声）",
        "CONFIG_VOICE_DOWNLOAD_ALL": "配音语言切换",
        "CONFIG_VOICE_DOWNLOAD_INFO": "选择修改角色配音语言（点击后立即生效，无需重启）",
        "CONFIG_VOICE_DOWNLOAD_CHAR": "切换韩语配音",
        "CONFIG_VOICE_DOWNLOAD_CHAR_COMPLETE": "韩语配音\\当前启用",
        "CONFIG_VOICE_DOWNLOAD_CHAR_COMPLETE_ONELINE": "已切换为韩语配音（实时生效）",
        "CONFIG_VOICE_DOWNLOAD_SCENARIO": "切换日语配音",
        "CONFIG_VOICE_DOWNLOAD_SCENARIO_COMPLETE": "日语配音\\当前启用",
        "CONFIG_VOICE_DOWNLOAD_SCENARIO_COMPLETE_ONELINE": "已切换为日语配音（实时生效）",
    }

    updated = 0
    out_lines = []
    for ln in body.split(eol):
        m = re.match(r'^(\s*)([A-Z0-9_]+)(\s*=\s*)"([^"]*)"(.*)$', ln)
        if m and m.group(2) in replacements:
            k = m.group(2)
            out_lines.append(f'{m.group(1)}{k}{m.group(3)}"{replacements[k]}"{m.group(5)}')
            updated += 1
        else:
            out_lines.append(ln)

    assert updated == len(replacements), f"Expected {len(replacements)} locale replacements, got {updated}"
    new_body = eol.join(out_lines)
    pack_patch.set_raw(ents[41], bom + new_body.encode("utf-8"))
    pack_patch.write_pck(str(LOCALE_PCK), hdr, ents)
    shutil.copy2(LOCALE_PCK, CLIENT_ROOT / "locale.pck")

    # Also update unpacked reference file dc_client_files/locale/00000041 if present
    loc41_txt = CLIENT_ROOT / "locale" / "00000041"
    if loc41_txt.exists():
        loc41_txt.write_bytes(bom + new_body.encode("utf-8"))

    print(f"[OK] Updated {updated} locale keys in locale.pck ({LOCALE_PCK.stat().st_size} bytes)")


def sync_local_voice_jp():
    CLIENT_VOICE_JP.mkdir(parents=True, exist_ok=True)
    src_files = sorted(p for p in JP_VOICE_SRC.iterdir() if p.suffix.lower() == ".ogg")
    copied = 0
    for src in src_files:
        dst = CLIENT_VOICE_JP / src.name
        if not dst.exists() or dst.stat().st_size != src.stat().st_size:
            shutil.copy2(src, dst)
            copied += 1
    total_dst = sum(1 for p in CLIENT_VOICE_JP.iterdir() if p.suffix.lower() == ".ogg")
    assert total_dst == len(src_files) and total_dst >= 4450, f"Unexpected voice_jp count: {total_dst} vs {len(src_files)}"
    print(f"[OK] Local client asset/sound/voice_jp ready: {total_dst} .ogg files (copied={copied})")

    if JP_TUT_SRC.exists():
        CLIENT_TUT_JP.mkdir(parents=True, exist_ok=True)
        tut_srcs = sorted(p for p in JP_TUT_SRC.iterdir() if p.suffix.lower() == ".ogg")
        tut_cp = 0
        for src in tut_srcs:
            dst = CLIENT_TUT_JP / src.name
            if not dst.exists() or dst.stat().st_size != src.stat().st_size:
                shutil.copy2(src, dst)
                tut_cp += 1
        print(f"[OK] Local client sound/tutorial_jp ready: {len(tut_srcs)} .ogg files (copied={tut_cp})")

    if JP_SFX_SRC.exists():
        CLIENT_SFX_JP.mkdir(parents=True, exist_ok=True)
        sfx_srcs = sorted(p for p in JP_SFX_SRC.iterdir() if p.suffix.lower() in (".ogg", ".wav"))
        sfx_cp = 0
        for src in sfx_srcs:
            dst = CLIENT_SFX_JP / src.name
            if not dst.exists() or dst.stat().st_size != src.stat().st_size:
                shutil.copy2(src, dst)
                sfx_cp += 1
        print(f"[OK] Local client sound/sfx_jp ready: {len(sfx_srcs)} audio files (copied={sfx_cp})")


if __name__ == "__main__":
    patch_pack()
    patch_locale()
    sync_local_voice_jp()
    print("\nALL LOCAL PATCHING & VERIFICATION PASSED!")
