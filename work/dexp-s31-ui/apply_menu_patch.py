from hashlib import sha256
from pathlib import Path
import struct
import sys

BASE_VARIANTS = {
    "SYSTEM": {
        "sha256": "951ab3cd255ca6054f6ca1c87ce61cbe9c8372837848030c6f86ff351d7c2a0d",
        "table": 0x34D7B0,
        "count": 0x43B0C,
    },
    "SYSTEM00": {
        "sha256": "8f9b6092372fd234766241c5cbcdc4ee95b6bc4286ff8fde5f53ca965df05a8a",
        "table": 0x34DA04,
        "count": 0x43AF0,
    },
}
EXPECTED_ACTIONS = [0, 1, 10, 3, 2, 13, 14, 5]
EXPECTED_Y = [108, 224, 340, 455, 570, 685, 800, 915]
OLD_TEXT = bytes.fromhex("1f043e04380441043a0420003a043d0438043304")
NEW_TEXT = bytes.fromhex("1104380431043b0438043e04420435043a043004")


def patch_base(data: bytes, table: int, count: int) -> bytes:
    result = bytearray(data)
    records = [data[table + i * 16:table + (i + 1) * 16] for i in range(8)]
    actions = [struct.unpack_from("<I", record, 8)[0] for record in records]
    positions_y = [struct.unpack_from("<I", record, 0)[0] >> 16 for record in records]
    assert actions == EXPECTED_ACTIONS
    assert positions_y == EXPECTED_Y
    assert data[count:count + 4] == bytes.fromhex("0820a0e3")

    options = bytearray(records[7])
    struct.pack_into("<I", options, 0, 345 | (570 << 16))
    kept = [records[i] for i in (0, 1, 2, 3)] + [bytes(options)]
    result[table:table + 80] = b"".join(kept)
    result[count:count + 4] = bytes.fromhex("0520a0e3")
    assert len(result) == len(data)
    return bytes(result)


def main(source: Path, output: Path) -> None:
    for directory, spec in BASE_VARIANTS.items():
        source_path = source / directory / "BASE.RKW"
        data = source_path.read_bytes()
        assert sha256(data).hexdigest() == spec["sha256"]
        patched = patch_base(data, spec["table"], spec["count"])
        target = output / directory / "BASE.RKW"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(patched)
        print(f"{target}: {sha256(patched).hexdigest()}")

    source_path = source / "RESOURCE" / "SID" / "STRINGID.BIN"
    data = source_path.read_bytes()
    assert sha256(data).hexdigest() == "89db4457148cd7c3634159914c32def18458cd8b1b0be1ec513d5ef590ddab91"
    assert data.count(OLD_TEXT) == 1
    patched = data.replace(OLD_TEXT, NEW_TEXT)
    assert len(patched) == len(data)
    assert patched.count(NEW_TEXT) == 1
    target = output / "RESOURCE" / "SID" / "STRINGID.BIN"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(patched)
    print(f"{target}: {sha256(patched).hexdigest()}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
