#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lossless Destiny Child v2.9.5 `store_*.sav` TLV Codec & Idempotent Table Patcher.

Binary Layout of `SAV\\x00\\x00\\x00@@` DataStore files:
  - Bytes 0..12 (Plain header):
      magic = b"SAV\\x00" (4B)
      ver1  = 0x0000      (uint16 LE)
      ver2  = 0x4040      (uint16 LE)
      size  = total_bytes (uint32 LE, entire file length including 12B header)
  - Bytes 12..end (XOR 0xFF payload):
      zero  = 0           (uint32 LE)
      count = N           (uint32 LE, number of TLV slots; usually 2 for store_*.sav)
      Repeated N times:
        slot_id  = 1 (JSON data) or 2 (27-char SHA1 base64 hash) (uint32 LE)
        byte_len = 8-byte aligned padded byte length             (uint32 LE)
        payload  = UTF-8 bytes + NUL padding to `byte_len`
      trailer = 8 NUL bytes (b"\\x00" * 8)
"""
from __future__ import annotations

import base64
import hashlib
import json
import shutil
import struct
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

SAV_MAGIC = b"SAV\x00"
BACKUP_SUFFIX = ".bak_childsdk"


def sha1_b64_27(raw: bytes) -> str:
    """Compute the 27-char unpadded Base64 SHA-1 digest used by dh/bh/slot-2."""
    return base64.b64encode(hashlib.sha1(raw).digest()).decode("ascii").rstrip("=")


def _pad8(raw: bytes) -> bytes:
    rem = len(raw) % 8
    if rem == 0:
        # Note: strings in slot 2 (27B -> 32B) and JSON in slot 1 are padded to 8B multiple.
        return raw
    return raw + (b"\x00" * (8 - rem))


def read_sav_raw_slots(path: Path) -> Tuple[List[int], Dict[int, bytes]]:
    """Read TLV slots in exact original slot order."""
    raw = Path(path).read_bytes()
    if len(raw) < 20 or raw[:4] != SAV_MAGIC:
        raise ValueError(f"Invalid SAV header in {path}")
    dec = bytes(b ^ 0xFF for b in raw[12:])
    zero, count = struct.unpack_from("<II", dec, 0)
    if zero != 0:
        raise ValueError(f"Unexpected DataStore prefix {zero} in {path}")
    pos = 8
    order: List[int] = []
    slots: Dict[int, bytes] = {}
    for _ in range(count):
        slot_id, blen = struct.unpack_from("<II", dec, pos)
        pos += 8
        val = dec[pos : pos + blen]
        pos += blen
        order.append(slot_id)
        slots[slot_id] = val.rstrip(b"\x00")
    return order, slots


def read_sav_json(path: Path) -> Tuple[Dict[str, Any], List[int], str]:
    """Return `(parsed_json_obj, slot_order, slot2_hash)`."""
    order, slots = read_sav_raw_slots(path)
    if 1 not in slots:
        raise ValueError(f"Slot 1 (JSON payload) missing in {path}")
    obj = json.loads(slots[1].decode("utf-8"))
    h = slots.get(2, b"").decode("utf-8", errors="ignore")
    return obj, order, h


def write_sav_json(
    path: Path,
    obj: Dict[str, Any],
    slot_order: Optional[List[int]] = None,
    recompute_hashes: bool = True,
) -> str:
    """Encode `obj` back into an engine-valid `SAV\\x00` file and return top hash."""
    if slot_order is None:
        slot_order = [2, 1]

    if recompute_hashes:
        if obj.get("isBlockData") and isinstance(obj.get("blocks"), dict):
            bhashes: List[str] = []
            for bid, blk in obj["blocks"].items():
                if isinstance(blk, dict) and "data" in blk:
                    b_raw = json.dumps(blk["data"], ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                    bh = sha1_b64_27(b_raw)
                    blk["bh"] = bh
                    bhashes.append(f"{bid}:{bh}")
            top_h = sha1_b64_27("|".join(sorted(bhashes)).encode("utf-8"))
            obj["dh"] = top_h
        else:
            d_raw = json.dumps(obj.get("data", {}), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            top_h = sha1_b64_27(d_raw)
            obj["dh"] = top_h
    else:
        top_h = str(obj.get("dh", ""))

    json_bytes = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    hash_bytes = top_h.encode("ascii")
    # Slot 2 in official files is always 32 bytes (27 ASCII chars + 5 NUL bytes)
    hash_padded = hash_bytes.ljust(32, b"\x00") if len(hash_bytes) <= 32 else _pad8(hash_bytes + b"\x00")
    json_padded = _pad8(json_bytes)

    payload = bytearray(struct.pack("<II", 0, len(slot_order)))
    for sid in slot_order:
        buf = json_padded if sid == 1 else hash_padded
        payload += struct.pack("<II", sid, len(buf))
        payload += buf
    payload += b"\x00" * 8

    enc = bytes(b ^ 0xFF for b in payload)
    total_len = 12 + len(enc)
    header = SAV_MAGIC + struct.pack("<HHI", 0, 0x4040, total_len)
    Path(path).write_bytes(header + enc)
    return top_h


def ensure_backup(path: Path) -> Path:
    """Create a clean `.bak_childsdk` backup once (never overwrites an existing clean backup)."""
    path = Path(path)
    bak = path.with_name(path.name + BACKUP_SUFFIX)
    if path.exists() and not bak.exists():
        shutil.copy2(path, bak)
    return bak


def restore_backup(path: Path, remove_backup: bool = False) -> bool:
    """Restore `path` from `.bak_childsdk` if present."""
    path = Path(path)
    bak = path.with_name(path.name + BACKUP_SUFFIX)
    if not bak.exists():
        return False
    shutil.copy2(bak, path)
    if remove_backup:
        bak.unlink()
    return True


def flatten_table(path: Path) -> Dict[str, Any]:
    """Read all top-level key->row entries regardless of `isBlockData`."""
    obj, _, _ = read_sav_json(path)
    if obj.get("isBlockData") and isinstance(obj.get("blocks"), dict):
        merged: Dict[str, Any] = {}
        for blk in obj["blocks"].values():
            if isinstance(blk, dict) and isinstance(blk.get("data"), dict):
                merged.update(blk["data"])
        return merged
    return dict(obj.get("data", {}))


def upsert_entries(
    path: Path,
    entries: Dict[str, Any],
    make_backup: bool = True,
    block_id: Optional[str] = None,
) -> str:
    """Idempotently insert or update `entries` into a `store_*.sav` table."""
    path = Path(path)
    if make_backup:
        ensure_backup(path)
    obj, order, _ = read_sav_json(path)
    if obj.get("isBlockData") and isinstance(obj.get("blocks"), dict):
        blocks = obj["blocks"]
        # Update in existing block if key already lives there; otherwise append to last block (or chosen block_id)
        key_to_blk: Dict[str, str] = {}
        for bid, blk in blocks.items():
            if isinstance(blk, dict) and isinstance(blk.get("data"), dict):
                for k in blk["data"].keys():
                    key_to_blk[str(k)] = bid
        target_default = block_id if (block_id and block_id in blocks) else list(blocks.keys())[-1]
        for k, v in entries.items():
            sk = str(k)
            t_bid = key_to_blk.get(sk, target_default)
            blocks.setdefault(t_bid, {"data": {}, "bh": ""})["data"][sk] = v
    else:
        data = obj.setdefault("data", {})
        for k, v in entries.items():
            data[str(k)] = v
    return write_sav_json(path, obj, slot_order=order, recompute_hashes=True)


def delete_entries(path: Path, keys: Iterable[str]) -> int:
    """Delete top-level keys from a `store_*.sav` table (used for non-destructive rollback)."""
    path = Path(path)
    if not path.exists():
        return 0
    key_set = {str(k) for k in keys}
    obj, order, _ = read_sav_json(path)
    removed = 0
    if obj.get("isBlockData") and isinstance(obj.get("blocks"), dict):
        for blk in obj["blocks"].values():
            d = blk.get("data") if isinstance(blk, dict) else None
            if isinstance(d, dict):
                for k in list(d.keys()):
                    if k in key_set:
                        del d[k]
                        removed += 1
    else:
        d = obj.get("data")
        if isinstance(d, dict):
            for k in list(d.keys()):
                if k in key_set:
                    del d[k]
                    removed += 1
    if removed > 0:
        write_sav_json(path, obj, slot_order=order, recompute_hashes=True)
    return removed
