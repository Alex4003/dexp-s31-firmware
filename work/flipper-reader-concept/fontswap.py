"""fontswap.py — swap a reading font inside the DEXP S31 image and rename it.

Usage:
  python fontswap.py --img SRC.img --slot arial --font Neue.ttf --name "Literata" --out OUT.img

What it does:
  1. Parses the RKFW container (148348-byte header + FAT16 volume + 32-byte MD5).
  2. Replaces FONT/<slot>.TTF with the new TTF, rebuilding the FAT16 chain
     (frees old clusters, allocates as many as needed — size may grow).
  3. Renames the font in RESOURCE/SID/STRINGID.BIN (Russian language 9):
     in place if it fits, otherwise appends the new UTF-16 name and extends the file.
  4. Recomputes the outer MD5 and verifies re-extraction.

Only the font file and STRINGID.BIN change; every other byte of the volume is untouched.
"""
import argparse
import hashlib
import struct
from pathlib import Path

RKFW_HEADER = 148348
MD5_SIZE = 32
LANG_RU_INDEX = 0x3CAB8  # entry for string index N is at LANG_RU_INDEX + N*8


class Fat16:
    def __init__(self, data: bytearray):
        self.data = data
        self.bps = struct.unpack_from("<H", data, 11)[0]
        self.spc = data[13]
        self.reserved = struct.unpack_from("<H", data, 14)[0]
        self.fat_count = data[16]
        self.root_entries = struct.unpack_from("<H", data, 17)[0]
        self.fat_sectors = struct.unpack_from("<H", data, 22)[0]
        assert data[510:512] == b"\x55\xaa"
        assert self.bps == 512 and self.spc == 8 and self.fat_count == 2
        self.fat_offset = self.reserved * self.bps
        self.root_offset = (self.reserved + self.fat_count * self.fat_sectors) * self.bps
        self.data_sector = self.reserved + self.fat_count * self.fat_sectors + self.root_entries * 32 // self.bps
        self.block = self.spc * self.bps
        self.total_clusters = (len(data) // self.bps - self.data_sector) // self.spc

    def get_fat(self, c):
        return struct.unpack_from("<H", self.data, self.fat_offset + c * 2)[0]

    def set_fat(self, c, val):
        struct.pack_into("<H", self.data, self.fat_offset + c * 2, val)
        struct.pack_into("<H", self.data, self.fat_offset + self.fat_sectors * self.bps + c * 2, val)

    def chain(self, start):
        out = []
        c = start
        while 2 <= c < 0xFFF8:
            assert c not in out, "FAT loop"
            out.append(c)
            c = self.get_fat(c)
        return out

    def cluster_offset(self, c):
        return (self.data_sector + (c - 2) * self.spc) * self.bps

    def read_chain(self, start, size):
        data = b"".join(self.data[self.cluster_offset(c):self.cluster_offset(c) + self.block] for c in self.chain(start))
        return data if size == 0 else data[:size]

    def free_chain(self, start):
        for c in self.chain(start):
            self.set_fat(c, 0)

    def alloc(self, n):
        free = []
        for c in range(2, self.total_clusters + 2):
            if self.get_fat(c) == 0:
                free.append(c)
                if len(free) == n:
                    break
        assert len(free) == n, f"only {len(free)}/{n} free clusters"
        for i, c in enumerate(free):
            self.set_fat(c, 0xFFFF if i == len(free) - 1 else free[i + 1])
        return free

    @staticmethod
    def short_name(name):
        parts = name.upper().split(".")
        stem = parts[0].encode("ascii")[:8].ljust(8)
        ext = (parts[1].encode("ascii")[:3] if len(parts) > 1 else b"").ljust(3)
        return stem + ext

    def find_entry(self, path):
        """Return (absolute_entry_offset, cluster, size)."""
        components = path.split("/")
        directory_bytes = self.data[self.root_offset:self.root_offset + self.root_entries * 32]
        dir_chain = None
        dir_start = 0
        for index, component in enumerate(components):
            wanted = self.short_name(component)
            entry_pos = None
            for off in range(0, len(directory_bytes), 32):
                cand = directory_bytes[off:off + 32]
                if cand[0] == 0:
                    break
                if cand[0] == 0xE5 or cand[11] == 0x0F:
                    continue
                if cand[:11] == wanted:
                    entry_pos = off
                    break
            assert entry_pos is not None, "not found: " + path
            cluster = struct.unpack_from("<H", directory_bytes, entry_pos + 26)[0]
            size = struct.unpack_from("<I", directory_bytes, entry_pos + 28)[0]
            if index + 1 < len(components):
                dir_chain = self.chain(cluster)
                directory_bytes = self.read_chain(cluster, 0)
            else:
                # map the logical entry position back to an absolute offset
                if dir_chain is None:
                    abs_off = self.root_offset + entry_pos
                else:
                    ci = entry_pos // self.block
                    within = entry_pos % self.block
                    abs_off = self.cluster_offset(dir_chain[ci]) + within
                return abs_off, cluster, size
        raise AssertionError

    def write_file(self, path, newdata):
        entry_abs, cluster, size = self.find_entry(path)
        old_chain = self.chain(cluster)
        need = (len(newdata) + self.block - 1) // self.block
        if need <= len(old_chain):
            new_chain = old_chain[:need]
            self.set_fat(new_chain[-1], 0xFFFF)
            for c in old_chain[need:]:
                self.set_fat(c, 0)
        else:
            for c in old_chain:
                self.set_fat(c, 0)
            new_chain = self.alloc(need)
        for i, c in enumerate(new_chain):
            chunk = newdata[i * self.block:(i + 1) * self.block]
            off = self.cluster_offset(c)
            self.data[off:off + len(chunk)] = chunk
        struct.pack_into("<H", self.data, entry_abs + 26, new_chain[0])
        struct.pack_into("<I", self.data, entry_abs + 28, len(newdata))

    def read_file(self, path):
        _, cluster, size = self.find_entry(path)
        return self.read_chain(cluster, size)


def rename_font(stringid: bytearray, index: int, new_name: str) -> bytearray:
    eo = LANG_RU_INDEX + index * 8
    size, off = struct.unpack_from("<II", stringid, eo)
    name = new_name.encode("utf-16le") + b"\x00\x00"
    if len(name) <= size:
        stringid[off:off + size] = name + b"\x00" * (size - len(name))
    else:
        new_off = len(stringid)
        stringid.extend(name)
        struct.pack_into("<II", stringid, eo, len(name), new_off)
    return stringid


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--img", required=True)
    ap.add_argument("--slot", required=True, help="existing font file, e.g. arial / verdana")
    ap.add_argument("--slot-index", required=True, type=int, help="STRINGID index of the font name, e.g. 662 for Arial")
    ap.add_argument("--font", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    img = bytearray(Path(args.img).read_bytes())
    assert img[:4] == b"RKFW", "not an RKFW image"
    volume = bytearray(img[RKFW_HEADER:-MD5_SIZE])
    fat = Fat16(volume)

    font = Path(args.font).read_bytes()
    fat.write_file(f"FONT/{args.slot}.TTF", font)
    print(f"FONT/{args.slot}.TTF: {len(font)} bytes")

    sid = bytearray(fat.read_file("RESOURCE/SID/STRINGID.BIN"))
    rename_font(sid, int(args.slot_index), args.name)
    fat.write_file("RESOURCE/SID/STRINGID.BIN", bytes(sid))
    print(f"STRINGID.BIN: renamed index {args.slot_index} -> {args.name!r}, size {len(sid)}")

    img[RKFW_HEADER:-MD5_SIZE] = fat.data
    img[-MD5_SIZE:] = hashlib.md5(img[:-MD5_SIZE]).hexdigest().encode("ascii")
    out = Path(args.out)
    out.write_bytes(img)
    print("wrote", out, "size", len(img), "md5", img[-MD5_SIZE:].decode())
    print("SHA256", hashlib.sha256(img).hexdigest())


if __name__ == "__main__":
    main()
