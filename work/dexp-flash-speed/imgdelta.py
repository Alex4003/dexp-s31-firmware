#!/usr/bin/env python3
"""Расчёт дельта-прошивки для IMG DEXP S31 (RKFW + FAT16).

Сравнивает два полных образа одной и той же прошивки и выдаёт план
записи: какие диапазоны NAND-блоков реально изменились. План можно
применять низкоуровневым писателем (rkflashtool-совместимым), который
умеет писать/читать/стирать произвольные LBA.

Проверки:
  * размеры и заголовок RKFW совпадают;
  * полезная нагрузка (FAT16) сравнивается побайтово;
  * диапазоны выравниваются по блоку NAND, чтобы частичная запись
    не теряла данные внутри блока (NAND требует стирания блока).

Выход:
  plan.json      — машиночитаемый план (смещения, блоки, SHA256 блоков);
  patch.bin      — подряд идущие блоки нового образа;
  flash.cmd      — пример команд rkflashtool для записи;
  report.txt     — человекочитаемая сводка.

Пример:
  python imgdelta.py base.img new.img --block 131072 --out out/
"""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
from dataclasses import dataclass
from pathlib import Path

RKFW_MAGIC = b"RKFW"
PAYLOAD_OFFSET = 148348  # заголовок + загрузчики в проверенных образах
MD5_TAIL = 32


def parse_rkfw(data: bytes) -> dict:
    if data[:4] != RKFW_MAGIC:
        raise ValueError("не RKFW: нет сигнатуры")
    if len(data) < PAYLOAD_OFFSET + MD5_TAIL:
        raise ValueError("файл короче ожидаемого")
    payload = len(data) - PAYLOAD_OFFSET - MD5_TAIL
    md5_tail = data[-MD5_TAIL:].decode("ascii", "replace")
    return {
        "size": len(data),
        "header_size": PAYLOAD_OFFSET,
        "payload_size": payload,
        "md5_tail": md5_tail,
        "md5_expected": hashlib.md5(data[:-MD5_TAIL]).hexdigest(),
    }


def parse_bpb(payload: bytes) -> dict:
    if payload[510:512] != b"\x55\xaa":
        raise ValueError("нет сигнатуры 0x55AA в загрузочном секторе")
    bps = struct.unpack_from("<H", payload, 11)[0]
    spc = payload[13]
    reserved = struct.unpack_from("<H", payload, 14)[0]
    nfats = payload[16]
    rootent = struct.unpack_from("<H", payload, 17)[0]
    fatsz = struct.unpack_from("<H", payload, 22)[0]
    total16 = struct.unpack_from("<H", payload, 19)[0]
    total32 = struct.unpack_from("<I", payload, 32)[0]
    total = total16 or total32
    return {
        "bytes_per_sector": bps,
        "sectors_per_cluster": spc,
        "cluster_size": bps * spc,
        "reserved_sectors": reserved,
        "fat_count": nfats,
        "root_entries": rootent,
        "fat_sectors": fatsz,
        "total_sectors": total,
        "fs_bytes": total * bps,
        "label": payload[54:62].decode("ascii", "replace").rstrip(),
        "oem": payload[3:11].decode("ascii", "replace").rstrip(),
    }


def merged_ranges(base: bytes, new: bytes, block: int) -> list[tuple[int, int]]:
    """Блоки, в которых есть хоть одно различие, слитые в смежные диапазоны."""
    if len(base) != len(new):
        raise ValueError("образы разной длины")
    blocks = []
    for off in range(0, len(base), block):
        if base[off:off + block] != new[off:off + block]:
            blocks.append(off)
    ranges: list[list[int]] = []
    for off in blocks:
        if ranges and ranges[-1][1] == off:
            ranges[-1][1] = off + block
        else:
            ranges.append([off, off + block])
    return [(s, e) for s, e in ranges]


@dataclass
class Plan:
    block: int
    base_size: int
    changed_blocks: int
    total_blocks: int
    ranges: list[tuple[int, int]]
    bytes_changed: int

    def as_dict(self, base_info: dict, new_info: dict, base_sha: str, new_sha: str) -> dict:
        return {
            "format": "dexp-rk2808-delta/1",
            "base": {**base_info, "sha256": base_sha},
            "new": {**new_info, "sha256": new_sha},
            "nand_block_size": self.block,
            "payload_size": self.base_size,
            "total_blocks": self.total_blocks,
            "changed_blocks": self.changed_blocks,
            "bytes_changed": self.bytes_changed,
            "share": round(self.bytes_changed / self.base_size, 6) if self.base_size else 0,
            "ranges": [
                {
                    "start": s,
                    "end": e,
                    "start_lba": s // 512,
                    "sectors": (e - s) // 512,
                    "sha256": None,  # заполняется при записи patch.bin
                }
                for s, e in self.ranges
            ],
        }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("base", type=Path, help="образ, который сейчас на устройстве")
    ap.add_argument("new", type=Path, help="новый образ")
    ap.add_argument("--block", type=int, default=131072, help="размер блока NAND, байт (по умолчанию 128 КиБ)")
    ap.add_argument("--out", type=Path, default=Path("delta-out"), help="каталог результата")
    ap.add_argument("--lba-base", type=int, default=0,
                    help="LBA, с которого нагрузка образа начинается на NAND (уточняется чтением устройства)")
    ap.add_argument("--lk", default="rkflashtool", help="имя утилиты записи для flash.cmd")
    args = ap.parse_args()

    base_raw = args.base.read_bytes()
    new_raw = args.new.read_bytes()
    base_info, new_info = parse_rkfw(base_raw), parse_rkfw(new_raw)
    if base_info["payload_size"] != new_info["payload_size"]:
        raise SystemExit("размер полезной нагрузки не совпадает — это не дельта-совместимая пара")

    base = base_raw[PAYLOAD_OFFSET:-MD5_TAIL]
    new = new_raw[PAYLOAD_OFFSET:-MD5_TAIL]
    bpb = parse_bpb(base)
    if bpb["fs_bytes"] != len(base):
        print(f"внимание: FS по BPB {bpb['fs_bytes']} != длина нагрузки {len(base)}")

    args.block = max(args.block, bpb["bytes_per_sector"])
    ranges = merged_ranges(base, new, args.block)
    changed = sum(e - s for s, e in ranges)
    total_blocks = (len(base) + args.block - 1) // args.block
    plan = Plan(args.block, len(base), changed // args.block, total_blocks, ranges, changed)

    args.out.mkdir(parents=True, exist_ok=True)
    patch_path = args.out / "patch.bin"
    with patch_path.open("wb") as fh:
        for s, e in ranges:
            fh.write(new[s:e])

    data = plan.as_dict(base_info, new_info,
                        hashlib.sha256(base_raw).hexdigest(),
                        hashlib.sha256(new_raw).hexdigest())
    # SHA256 каждого куска patch.bin
    offset = 0
    for item in data["ranges"]:
        n = item["end"] - item["start"]
        item["patch_offset"] = offset
        item["sha256"] = hashlib.sha256(patch_path.read_bytes()[offset:offset + n]).hexdigest()
        offset += n
    data["patch_sha256"] = hashlib.sha256(patch_path.read_bytes()).hexdigest()
    (args.out / "plan.json").write_bytes(json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"))

    chunks = args.out / "chunks"
    chunks.mkdir(exist_ok=True)
    lines = ["@echo off", "rem LBA base and tool mode must be confirmed by reading the device first"]
    for item in data["ranges"]:
        lba = args.lba_base + item["start_lba"]
        name = f"chunk_{item['start']:08x}.bin"
        (chunks / name).write_bytes(new[item["start"]:item["end"]])
        lines.append(f"rem LBA 0x{lba:x} size {item['sectors']} sectors (offset 0x{item['start']:x})")
        lines.append(f"{args.lk} w 0x{lba:08x} 0x{item['sectors']:04x} < chunks\\{name}")
    (args.out / "flash.cmd").write_bytes(("\r\n".join(lines) + "\r\n").encode("ascii"))

    report = [
        f"base : {args.base}",
        f"new  : {args.new}",
        f"payload: {len(base)} B ({len(base)/1048576:.2f} MiB), блок {args.block} B",
        f"изменено: {changed} B ({changed/1048576:.2f} MiB), блоков {plan.changed_blocks} из {total_blocks}",
        f"доля: {100*changed/len(base):.2f} %",
        f"диапазонов: {len(ranges)}",
        f"patch.bin: {patch_path.stat().st_size} B",
        "",
        "первые диапазоны:",
    ]
    for item in data["ranges"][:10]:
        report.append(f"  {item['start']:#010x}..{item['end']:#010x}  LBA {item['start_lba']:#x} "
                      f"({item['sectors']} секторов)")
    (args.out / "report.txt").write_bytes(("\n".join(report) + "\n").encode("utf-8"))
    print("\n".join(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
