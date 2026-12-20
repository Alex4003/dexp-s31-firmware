"""Download verified DEXP releases or restore test inputs. No device I/O."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
REPO = "Alex4003/dexp-s31-firmware"
ASSETS = json.loads((ROOT / "scripts/assets.json").read_text(encoding="utf-8"))
IMAGES = ASSETS["images"]


def destination(relative):
    path = (ROOT / relative).resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError(f"Outside the project: {path}")
    return path


def verify(path, meta):
    if path.stat().st_size != meta["size"]:
        raise ValueError(f"Unexpected size: {path}")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != meta["sha256"]:
        raise ValueError(f"SHA-256 mismatch: {path}")


def download(tag, meta, target):
    if target.exists():
        verify(target, meta)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        subprocess.run(["gh", "release", "download", tag, "--repo", REPO,
                        "--pattern", target.name, "--dir", tmp], check=True)
        data = Path(tmp) / target.name
        verify(data, meta)
        if target.exists():
            verify(target, meta)
        else:
            data.rename(target)


def restore_img(source, blocks):
    # Records in the companion ZIP contain an offset, length and replacement bytes.
    image = bytearray(source)
    pos = end = 0
    while pos < len(blocks):
        start, size = struct.unpack_from("<IH", blocks, pos)
        pos += 6
        if not (end <= start and 0 < size <= 4096 and
                start + size <= len(image) and pos + size <= len(blocks)):
            raise ValueError("Invalid image block")
        end = start + size
        image[start:end] = blocks[pos:pos + size]
        pos += size
    return image


def restore_inputs(archive):
    verify(archive, ASSETS["archive"])
    base = IMAGES["r11.1"]
    path = destination(base["path"])
    verify(path, base)
    source = path.read_bytes()
    with zipfile.ZipFile(archive) as z:
        for item in ASSETS["inputs"]:
            name = item["path"]
            target = destination(name)
            if target.exists():
                verify(target, item)
                continue
            if name.endswith(".img"):
                data = restore_img(source, z.read(name + ".blocks"))
            else:
                data = z.read(name)
            if len(data) != item["size"] or hashlib.sha256(data).hexdigest() != item["sha256"]:
                raise ValueError(f"Bad input: {name}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as output:
                output.write(data)
            verify(target, item)
    print("Verified build inputs:", len(ASSETS["inputs"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("fetch", "verify", "inputs"))
    parser.add_argument("--only", choices=IMAGES, help="One release for fetch or verify")
    opt = parser.parse_args()
    if opt.action == "inputs" and opt.only:
        parser.error("Use inputs without --only")
    for tag in [opt.only] if opt.only else IMAGES:
        meta = IMAGES[tag]
        path = destination(meta["path"])
        if opt.action != "verify":
            download(tag, meta, path)
        verify(path, meta)
        print(tag, meta["sha256"], path.name)
    if opt.action == "inputs":
        archive = ASSETS["archive"]
        path = destination(".artifacts/" + archive["path"])
        download("r11.1", archive, path)
        restore_inputs(path)


if __name__ == "__main__":
    main()
