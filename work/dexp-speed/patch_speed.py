#!/usr/bin/env python3
"""Патчи скорости для BASE.RKW (DEXP S31, v21.06.02).

Патчи (каждый проверяется по исходным байтам):
  freq      — в PMUSetFreq аргумент PMUSetARMFreq жёстко равен 550 МГц
              (литерал 0x226, который уже есть в прошивке);
              SYSTEM  0x600537E8: e1a00006 -> e59f00b0
              SYSTEM00 0x600537CC: e1a00006 -> e59f00b0
  turbo     — crengine.display.turbo.update = 1 вместо 0. ВНИМАНИЕ: в этой
              сборке ключ только записывается и нигде не читается, эффекта не будет;
              оставлен для полноты и проверки гипотезы.
              SYSTEM  0x6023D3A0: e3a02000 -> e3a02001
              SYSTEM00 0x6023D5E4: e3a02000 -> e3a02001
  intervalN — crengine.display.full.update.interval = N (1..9)
              SYSTEM  0x6023D38C: e3a02001 -> e3a0200N
              SYSTEM00 0x6023D5D0: e3a02001 -> e3a0200N

После правок пересчитываются три внутренних CRC BASE.RKW.
С --build собирается IMG (замена файлов в FAT16 + пересчёт MD5 контейнера).

Примеры:
  python patch_speed.py --patches freq --out out/
  python patch_speed.py --patches freq,turbo,interval3 --build freq-turbo3
"""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FW = ROOT / "FW_L31&amp;amp;S31_xcd_v21.06.02"
BASE_IMG = FW / "Dexp_S31_xcd_v21.06.02.img"
PAYLOAD = 148348
MD5_TAIL = 32

# файл: патч -> (смещение, ожидаемые 4 байта, новые 4 байта)
SITES = {
    "SYSTEM": {
        "freq": (0x537E8, bytes.fromhex("0600a0e1"), bytes.fromhex("b0009fe5")),
        "turbo": (0x23D3A0, bytes.fromhex("0020a0e3"), bytes.fromhex("0120a0e3")),
        "interval": (0x23D388, bytes.fromhex("0120a0e3"), None),
    },
    "SYSTEM00": {
        "freq": (0x537CC, bytes.fromhex("0600a0e1"), bytes.fromhex("b0009fe5")),
        "turbo": (0x23D5E4, bytes.fromhex("0020a0e3"), bytes.fromhex("0120a0e3")),
        "interval": (0x23D5CC, bytes.fromhex("0120a0e3"), None),
    },
}


def crc_table() -> list[int]:
    out = []
    for n in range(256):
        v = n << 24
        for _ in range(8):
            v = ((v << 1) ^ (0x04C10DB7 if v & 0x80000000 else 0)) & 0xFFFFFFFF
        out.append(v)
    return out


CRC_TABLE = crc_table()


def crc(data: bytes) -> int:
    value = 0
    for b in data:
        value = ((value << 8) & 0xFFFFFFFF) ^ CRC_TABLE[(value >> 24) ^ b]
    return value


def check_crc(data: bytes) -> bool:
    return all(crc(data[a:b]) == struct.unpack_from("<I", data, p)[0]
               for a, b, p in ((0, 124, 124), (0x41AC, len(data) - 8, len(data) - 8), (0, len(data) - 4, len(data) - 4)))


def fix_crc(data: bytearray) -> None:
    struct.pack_into("<I", data, 124, crc(bytes(data[0:124])))
    struct.pack_into("<I", data, len(data) - 8, crc(bytes(data[0x41AC:len(data) - 8])))
    struct.pack_into("<I", data, len(data) - 4, crc(bytes(data[:-4])))


def apply(data: bytearray, name: str, patches: list[str], log: list[str]) -> None:
    for p in patches:
        key = "interval" if p.startswith("interval") else p
        if key not in SITES[name]:
            raise SystemExit(f"неизвестный патч {p}")
        off, before, after = SITES[name][key]
        if key == "interval":
            n = int(p[len("interval"):] or "3")
            if not 1 <= n <= 9:
                raise SystemExit("interval 1..9")
            after = bytes.fromhex(f"0{n}20a0e3")
        if bytes(data[off:off + 4]) != before:
            raise SystemExit(f"{name}: по смещению 0x{off:x} не ожидаемые байты "
                             f"({bytes(data[off:off+4]).hex()}), патч {p} не применён")
        data[off:off + 4] = after
        note = "  (ключ не читается сборкой — эффекта не ждать)" if key == "turbo" else ""
        log.append(f"{name}: {p} @0x{off:x} {before.hex()} -> {after.hex()}{note}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--patches", default="freq", help="через запятую: freq,turbo,interval3")
    ap.add_argument("--out", type=Path, default=Path("work/dexp-speed/out"))
    ap.add_argument("--build", default=None, help="имя сборки: собрать IMG в out/<имя>/")
    args = ap.parse_args()

    patches = [p.strip() for p in args.patches.split(",") if p.strip()]
    args.out.mkdir(parents=True, exist_ok=True)
    log: list[str] = []
    result = {}
    for name in ("SYSTEM", "SYSTEM00"):
        src = FW / "firmware" / name / "BASE.RKW"
        data = bytearray(src.read_bytes())
        if not check_crc(bytes(data)):
            raise SystemExit(f"{name}/BASE.RKW: исходные CRC неверны")
        apply(data, name, patches, log)
        fix_crc(data)
        assert check_crc(bytes(data)), "CRC после патча неверны"
        dst = args.out / f"{name}_BASE.RKW"
        dst.write_bytes(bytes(data))
        result[name] = {"path": str(dst), "sha256": hashlib.sha256(bytes(data)).hexdigest()}

    print("\n".join(log))
    print(json.dumps(result, ensure_ascii=False, indent=2))

    if args.build:
        build_img(args.build, args.out)

    return 0


def build_img(name: str, out: Path) -> None:
    sys.path.insert(0, str(ROOT / "work" / "dexp-s31-ui"))
    from fat16_replace import Fat16  # noqa: E402

    target = out / name
    target.mkdir(parents=True, exist_ok=True)
    raw = bytearray(BASE_IMG.read_bytes())
    assert raw[:4] == b"RKFW"
    payload = Fat16(bytearray(raw[PAYLOAD:PAYLOAD + len(raw) - PAYLOAD - MD5_TAIL]))
    for system in ("SYSTEM", "SYSTEM00"):
        patched = (out / f"{system}_BASE.RKW").read_bytes()
        cluster, size = payload.find(f"{system}/BASE.RKW")
        chain = payload.clusters(cluster)
        assert size == len(patched), (size, len(patched))
        block = payload.spc * payload.bps
        for i, c in enumerate(chain):
            chunk = patched[i * block:(i + 1) * block]
            off = payload.cluster_offset(c)
            payload.data[off:off + len(chunk)] = chunk
        assert payload.read_chain(cluster, size) == patched

    img = bytearray(raw)
    img[PAYLOAD:PAYLOAD + len(payload.data)] = payload.data
    img[-MD5_TAIL:] = hashlib.md5(bytes(img[:-MD5_TAIL])).hexdigest().encode("ascii")
    path = target / f"DEXP-S31-{name}.img"
    path.write_bytes(bytes(img))

    # проверка результата
    check = path.read_bytes()
    fs = Fat16(bytearray(check[PAYLOAD:PAYLOAD + len(payload.data)]))
    for system in ("SYSTEM", "SYSTEM00"):
        patched = (out / f"{system}_BASE.RKW").read_bytes()
        cluster, size = fs.find(f"{system}/BASE.RKW")
        assert fs.read_chain(cluster, size) == patched
    assert check[-MD5_TAIL:].decode() == hashlib.md5(check[:-MD5_TAIL]).hexdigest()
    print(f"IMG: {path}  ({len(check)} B)  sha256={hashlib.sha256(check).hexdigest()}")


if __name__ == "__main__":
    raise SystemExit(main())
