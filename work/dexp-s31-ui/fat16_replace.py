from pathlib import Path
import struct
import sys

PATHS = ("SYSTEM/BASE.RKW", "SYSTEM00/BASE.RKW", "RESOURCE/SID/STRINGID.BIN")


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

    def next_cluster(self, cluster: int) -> int:
        return struct.unpack_from("<H", self.data, self.fat_offset + cluster * 2)[0]

    def clusters(self, start: int):
        result = []
        cluster = start
        while 2 <= cluster < 0xFFF8:
            assert cluster not in result
            result.append(cluster)
            cluster = self.next_cluster(cluster)
        assert cluster >= 0xFFF8
        return result

    def cluster_offset(self, cluster: int) -> int:
        return (self.data_sector + (cluster - 2) * self.spc) * self.bps

    def read_chain(self, start: int, size: int) -> bytes:
        clusters = self.clusters(start)
        available = len(clusters) * self.spc * self.bps
        assert size <= available
        content = b"".join(self.data[self.cluster_offset(c):self.cluster_offset(c) + self.spc * self.bps] for c in clusters)
        return content if size == 0 else content[:size]

    @staticmethod
    def short_name(name: str) -> bytes:
        parts = name.upper().split(".")
        stem = parts[0].encode("ascii")
        extension = parts[1].encode("ascii") if len(parts) > 1 else b""
        assert len(stem) <= 8 and len(extension) <= 3
        return stem.ljust(8) + extension.ljust(3)

    def find(self, path: str):
        components = path.split("/")
        directory = self.data[self.root_offset:self.root_offset + self.root_entries * 32]
        entry = None
        for index, component in enumerate(components):
            wanted = self.short_name(component)
            entry = None
            for offset in range(0, len(directory), 32):
                candidate = directory[offset:offset + 32]
                if candidate[0] == 0:
                    break
                if candidate[0] == 0xE5 or candidate[11] == 0x0F:
                    continue
                if candidate[:11] == wanted:
                    entry = candidate
                    break
            assert entry is not None, path
            cluster = struct.unpack_from("<H", entry, 26)[0]
            size = struct.unpack_from("<I", entry, 28)[0]
            if index + 1 < len(components):
                assert entry[11] & 0x10
                directory = self.read_chain(cluster, size)
        cluster = struct.unpack_from("<H", entry, 26)[0]
        size = struct.unpack_from("<I", entry, 28)[0]
        return cluster, size

    def replace(self, path: str, expected: bytes, replacement: bytes) -> None:
        assert len(expected) == len(replacement)
        cluster, size = self.find(path)
        assert size == len(replacement)
        current = self.read_chain(cluster, size)
        if current == replacement:
            print(f"{path}: already patched")
            return
        assert current == expected, f"Unexpected original content: {path}"
        clusters = self.clusters(cluster)
        block_size = self.spc * self.bps
        for index, item in enumerate(clusters):
            chunk = replacement[index * block_size:(index + 1) * block_size]
            offset = self.cluster_offset(item)
            self.data[offset:offset + len(chunk)] = chunk
        assert self.read_chain(cluster, size) == replacement
        print(f"{path}: replaced {size} bytes in {len(clusters)} clusters")


def main(source: Path, patched: Path, image: Path) -> None:
    data = bytearray(image.read_bytes())
    fat = Fat16(data)
    for path in PATHS:
        fat.replace(path, (source / path).read_bytes(), (patched / path).read_bytes())
    image.write_bytes(data)
    print(f"Verified FAT16 image: {image}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
