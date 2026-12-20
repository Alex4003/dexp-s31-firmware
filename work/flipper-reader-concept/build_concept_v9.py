"""concept-v4: selection frame. Appends a frame image to BMP0, repoints 0xB1FD to it,
and shifts the draw Y by -76 so the frame wraps the row. Starts from the original image."""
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
OUT.mkdir(exist_ok=True)
sys.path.insert(0, str(ROOT / "work/dexp-menu-audit"))
from audit_menu import VARIANTS, BIAS, CODE_OFFSET, crc_rkw, checksums, require

spec = importlib.util.spec_from_file_location("fs", HERE / "fontswap.py")
fs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fs)
Fat16 = fs.Fat16

RKFW_HEADER = 148348
MD5_SIZE = 32


def make_background():
    W, H = 758, 1024
    bg = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(bg)
    d.rectangle((0, 0, 386, 62), fill=0)
    for x in range(32, 726, 4):
        d.rectangle((x, 64, x + 1, 65), fill=0)
    for y in [184, 299, 414, 529, 644]:
        for x in range(32, 726, 4):
            d.rectangle((x, y, x + 1, y + 1), fill=0)
    return bg


def make_frame(w=680, h=68, border=4):
    im = Image.new("L", (w, h), 127)  # 127 = transparent key
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, w - 1, h - 1), outline=0, width=border)
    return im


def frame_bytes(im):
    w, h = im.size
    return struct.pack("<4H", w, h, 8, 4) + b"\xcd" * 6 + im.tobytes()


def main():
    manifest = {"name": "DEXP concept v4 (selection frame)", "patches": {}}
    bs = REPLACEMENTS = {}

    # BASE.RKW: v1 menu patch + Y shift -76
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

        records = [original[table + i * 16:table + (i + 1) * 16] for i in range(8)]
        new_rows = bytearray()
        for slot, source_index in enumerate([0, 1, 2, 3, 7]):
            r = bytearray(records[source_index])
            struct.pack_into("<HH", r, 4, 0, [108, 224, 340, 455, 570][slot])
            new_rows.extend(r)
        edit(table, original[table:table + 80], bytes(new_rows), "menu")
        edit(count, bytes.fromhex("0820a0e3"), bytes.fromhex("0520a0e3"), "count")
        shift = 0 if directory == "SYSTEM" else -0x1C
        edit(0x6004FF58 + shift - BIAS, bytes.fromhex("5f1080e2"), bytes.fromhex("301080e2"), "text inset")
        edit(0x6004FF94 + shift - BIAS, bytes.fromhex("280080e2"), bytes.fromhex("200080e2"), "underline inset 40 to 32")
        size_off = 0x440F0 if directory == "SYSTEM" else 0x440D4
        edit(size_off, bytes.fromhex("2010a0e3"), bytes.fromhex("4010a0e3"), "menu font size 0x20 -> 0x40")
        src, dst = 0x60050354 + shift, 0x60050424 + shift
        delta = dst - src - 8
        edit(src - BIAS, bytes.fromhex("00005ee3"), struct.pack("<I", 0xEA000000 | ((delta >> 2) & 0xFFFFFF)), "rows")
        # Y shift: replace sign-extend pair (lsl/asr) with sub r1,r1,#76 + nop
        y_off = 0x44144 if directory == "SYSTEM" else 0x44128
        edit(y_off, bytes.fromhex("0008a0e1"), bytes.fromhex("4c1041e2"), "y shift")
        edit(y_off + 4, bytes.fromhex("4008a0e1"), bytes.fromhex("0000a0e1"), "y nop")
        edit(len(data) - 8, original[-8:-4], struct.pack("<I", crc_rkw(data[CODE_OFFSET:-8])), "body crc")
        edit(len(data) - 4, original[-4:], struct.pack("<I", crc_rkw(data[:-4])), "file crc")
        require(all(v["computed"] == v["stored"] for v in checksums(data).values()), "out crc")
        bs[name] = bytes(data)
        manifest["patches"][name] = "menu 5 + Y shift"

    # BMP0: background + frame inserted BEFORE the RKRS end marker, container length updated
    orig_bmp = (FW / "RESOURCE/BID/BMP0.BIN").read_bytes()
    marker = orig_bmp[-8:]
    require(marker == bytes.fromhex("28000000524b5253"), "unexpected end marker")
    bmp = bytearray(orig_bmp[:-8])
    size, off = struct.unpack_from("<II", bmp, 0x800 + (0xB1F8 - 0xB000) * 8)
    bg = make_background()
    require(size == 14 + 758 * 1024, "bg size")
    bmp[off + 14:off + size] = bg.tobytes()

    fb = frame_bytes(make_frame())
    new_off = len(bmp)
    bmp.extend(fb)
    bmp.extend(marker)
    struct.pack_into("<II", bmp, 0x800 + (0xB1FD - 0xB000) * 8, len(fb), new_off)
    struct.pack_into("<I", bmp, 0x14, len(bmp) - 8)
    struct.pack_into("<I", bmp, 0x44, len(bmp) - 8 - 0x1D00)
    bs["RESOURCE/BID/BMP0.BIN"] = bytes(bmp)
    manifest["patches"]["RESOURCE/BID/BMP0.BIN"] = {"frame": {"w": 680, "h": 80, "offset": hex(new_off)}}

    # assemble
    image = bytearray((SOURCE / "Dexp_S31_xcd_v21.06.02.img").read_bytes())
    require(image[:4] == b"RKFW", "rkfw")
    vol = Fat16(bytearray(image[RKFW_HEADER:-MD5_SIZE]))
    for name, data in bs.items():
        vol.write_file(name, data)
    image[RKFW_HEADER:-MD5_SIZE] = vol.data
    image[-MD5_SIZE:] = hashlib.md5(image[:-MD5_SIZE]).hexdigest().encode("ascii")

    out = OUT / "Dexp_S31_v21.06.02_concept-v9.img"
    out.write_bytes(image)
    print("wrote", out, "size", len(image))
    print("SHA256", hashlib.sha256(image).hexdigest())
    print("BMP0 new size", len(bmp), "frame at", hex(new_off))


if __name__ == "__main__":
    main()
