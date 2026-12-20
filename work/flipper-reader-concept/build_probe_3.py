"""probe-2: 8-item menu + X/Y/image tests + selection-frame Y offsets.

Base: concept-v8 (frame 680x68, frame X=32, Y shift 76).
Menu: all 8 original items restored.
- item 2 (Книги): X=60           -> test X
- item 3 (Поиск книг): Y=370     -> test Y (+30)
- item 4 (Файлы): image=0xB1C8  -> test image rendering
- item 6 (Игры): selection_y +25 -> frame lower
- item 7 (Календарь): selection_y -25 -> frame higher
"""
import hashlib
import importlib.util
import struct
import sys
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SOURCE = next(p for p in ROOT.iterdir() if p.is_dir() and p.name.startswith("FW_L31"))
FW = SOURCE / "firmware"
OUT = HERE / "output"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "work/dexp-menu-audit"))
from audit_menu import VARIANTS, BIAS, CODE_OFFSET, crc_rkw, checksums, require

spec = importlib.util.spec_from_file_location("fs", HERE / "fontswap.py")
fs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fs)
Fat16 = fs.Fat16


def make_background():
    W, H = 758, 1024
    bg = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(bg)
    d.rectangle((0, 0, 386, 62), fill=0)
    for x in range(32, 726, 4):
        d.rectangle((x, 64, x + 1, 65), fill=0)
    for y in [184, 299, 414, 529, 645, 760, 875, 990]:
        for x in range(32, 726, 4):
            d.rectangle((x, y, x + 1, y + 1), fill=0)
    return bg


def make_frame(w=680, h=68, border=4):
    im = Image.new("L", (w, h), 127)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, w - 1, h - 1), outline=0, width=border)
    return im


def frame_bytes(im):
    w, h = im.size
    return struct.pack("<4H", w, h, 8, 4) + b"\xcd" * 6 + im.tobytes()


def main():
    manifest = {"name": "DEXP menu probe-2 (8 items, frame Y test)", "patches": {}}
    bs = {}

    for directory, (table, count, expected) in VARIANTS.items():
        name = directory + "/BASE.RKW"
        original = (FW / name).read_bytes()
        require(hashlib.sha256(original).hexdigest() == expected, "unexpected " + name)
        require(all(v["computed"] == v["stored"] for v in checksums(original).values()), "crc")
        data = bytearray(original)

        def edit(offset, before, after, purpose):
            require(data[offset:offset + len(before)] == before, f"{name} @ {offset:x}")
            require(len(before) == len(after), "size")
            data[offset:offset + len(after)] = after

        # keep 8 items: no count patch, no row-ignore
        # left-align all items (X=0) and set imageID=0x20 (unused field → per-item param)
        for i in range(8):
            struct.pack_into("<H", data, table + i * 16 + 4, 0)
            struct.pack_into("<I", data, table + i * 16 + 0, 0x20)
        # record mods: imageID(4) X(2) Y(2) SID(4) action(4)
        struct.pack_into("<HH", data, table + 1 * 16 + 4, 60, 224)   # item 2: X=60
        struct.pack_into("<H", data, table + 2 * 16 + 6, 370)        # item 3: Y=370
        struct.pack_into("<I", data, table + 4 * 16 + 0, 0x40)       # item 5: param 0x40
        struct.pack_into("<I", data, table + 6 * 16 + 0, 0x80)       # item 7 (Календарь): param 0x80
        struct.pack_into("<I", data, table + 7 * 16 + 0, 0x28)       # item 8: param 0x28
        # selection_y (8 int16 at table+128)
        struct.pack_into("<h", data, table + 128 + 5 * 2, 752 + 25)  # item 6 frame lower
        struct.pack_into("<h", data, table + 128 + 6 * 2, 867 - 25)  # item 7 frame higher
        # frame X = record.X + 32 (text stays +48)
        shift = 0 if directory == "SYSTEM" else -0x1C
        edit(0x6004FF58 + shift - BIAS, bytes.fromhex("5f1080e2"), bytes.fromhex("301080e2"), "text inset 48")
        edit(0x6004FF94 + shift - BIAS, bytes.fromhex("280080e2"), bytes.fromhex("200080e2"), "frame inset 32")
        # frame Y shift 76 (replace sign-extend pair)
        y_off = 0x44144 if directory == "SYSTEM" else 0x44128
        edit(y_off, bytes.fromhex("0008a0e1"), bytes.fromhex("4c1041e2"), "frame y shift")
        edit(y_off + 4, bytes.fromhex("4008a0e1"), bytes.fromhex("0000a0e1"), "y nop")
        # per-item 0x20 param: load record.imageID into r1 (instead of mov r1,#0x20)
        param_off = 0x440F0 if directory == "SYSTEM" else 0x440D4
        edit(param_off, bytes.fromhex("2010a0e3"), bytes.fromhex("001096e5"), "param from imageID")
        edit(len(data) - 8, original[-8:-4], struct.pack("<I", crc_rkw(data[CODE_OFFSET:-8])), "body crc")
        edit(len(data) - 4, original[-4:], struct.pack("<I", crc_rkw(data[:-4])), "file crc")
        require(all(v["computed"] == v["stored"] for v in checksums(data).values()), "out crc")
        bs[name] = bytes(data)

    # BMP0: background + frame inserted before RKRS marker
    orig_bmp = (FW / "RESOURCE/BID/BMP0.BIN").read_bytes()
    marker = orig_bmp[-8:]
    require(marker == bytes.fromhex("28000000524b5253"), "end marker")
    bmp = bytearray(orig_bmp[:-8])
    size, off = struct.unpack_from("<II", bmp, 0x800 + (0xB1F8 - 0xB000) * 8)
    require(size == 14 + 758 * 1024, "bg size")
    bmp[off + 14:off + size] = make_background().tobytes()
    fb = frame_bytes(make_frame())
    new_off = len(bmp)
    bmp.extend(fb)
    bmp.extend(marker)
    struct.pack_into("<II", bmp, 0x800 + (0xB1FD - 0xB000) * 8, len(fb), new_off)
    struct.pack_into("<I", bmp, 0x14, len(bmp) - 8)
    struct.pack_into("<I", bmp, 0x44, len(bmp) - 8 - 0x1D00)
    bs["RESOURCE/BID/BMP0.BIN"] = bytes(bmp)

    image = bytearray((SOURCE / "Dexp_S31_xcd_v21.06.02.img").read_bytes())
    vol = Fat16(bytearray(image[148348:-32]))
    for name, data in bs.items():
        vol.write_file(name, data)
    image[148348:-32] = vol.data
    image[-32:] = hashlib.md5(image[:-32]).hexdigest().encode("ascii")
    out = OUT / "Dexp_S31_probe-3.img"
    out.write_bytes(image)
    print("wrote", out, "size", len(image))
    print("SHA256", hashlib.sha256(image).hexdigest())


if __name__ == "__main__":
    main()
