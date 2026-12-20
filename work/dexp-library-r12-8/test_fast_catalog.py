"""Exercise the compiled ARM catalogue through the real loader and GUI callbacks.

The 10k reference cost and row hashes come from the earlier unmodified-module
audit. Metadata and collision tests also run the reference binary directly.
"""
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

from native_sleep import HERE, fw

assert HERE == Path(__file__).resolve().parent
BASE = HERE.parent / "dexp-library-r12-6"
AUDIT = HERE.parent / "dexp-speed-audit" / "library"
sys.path.insert(0, str(BASE))
import base_harness
import test_picker
from test_catalog import fb2
from test_catalog_stress import LargeH, index
from unicorn import UC_HOOK_BLOCK

CACHE = r"D:\.DEXP-LIBRARY\CAT0.BIN"
FIXTURE = r"D:\Books\fixture.fb2"
PATH, DEST = 0x71600000, 0x71601000
META = 160*2 + 16*(96+64)*2 + 12
SHORT, FULL = 4096, 131072
RESULTS = {v: {} for v in fw.VARIANTS}


def measure(h, run):
    base = h.rd(h.m["module_cache"])
    compare = h.export("cat_row_cmp")
    stats = dict(module_arm_slots=0, comparator_entries=0)

    def block(u, pc, size, arg):
        stats["module_arm_slots"] += size // 4
        if pc == compare:
            stats["comparator_entries"] += 1

    token = h.u.hook_add(UC_HOOK_BLOCK, block, begin=base, end=base+h.m["module"]["size"]-1)
    try:
        return run(), stats
    finally:
        h.u.hook_del(token)


class Bench(LargeH):
    watching = False

    def hook(self, u, pc, size, user):
        if self.watching and self.callbacks.get(pc) == "malloc":
            self.allocations.append(self.r(0))
        if self.watching and self.callbacks.get(pc) == "read":
            buf, width, wanted, handle = (self.r(i) for i in range(4))
            path, pos, _ = self.handles[handle]
            assert path.upper() == FIXTURE.upper() and width == 1
            assert 0 < wanted <= self.limit - pos
            assert pos == self.received
            self.requests.append(wanted)
            if self.bad_at == pos:
                self.ret(0xFFFFFFFF)
                return
            part = self.fs[path][pos:pos+min(wanted, self.chunk)]
            if part:
                u.mem_write(buf, part)
            self.handles[handle][1] += len(part)
            self.received += len(part)
            self.ret(len(part))
            return
        super().hook(u, pc, size, user)

    def metadata(self, raw, *, chunk=FULL, bad_at=None, fail=None, card=False, timed=False):
        self.fs[FIXTURE] = raw
        self.u.mem_write(PATH, (FIXTURE+"\0").encode("utf-16le"))
        self.u.mem_write(DEST, bytes(META)+b"END!")
        self.allocations, self.requests, self.received = [], [], 0
        self.chunk, self.bad_at, self.fail_alloc = chunk, bad_at, fail
        self.limit = 32768 if card else FULL
        old_live, opened = self.live.copy(), len(self.opens)
        self.watching = True
        try:
            def read():
                self.call(self.export("cat_read_meta"), PATH, DEST, int(card))
            stats = {}
            if timed:
                _, stats = measure(self, read)
            else:
                read()
        finally:
            self.watching = False
            self.fail_alloc = None
        assert self.live == old_live and not self.handles
        assert len(self.opens) == opened + 1 and self.u.mem_read(DEST+META, 4) == b"END!"
        data = bytes(self.u.mem_read(DEST, META))
        stats.update(read_bytes=self.received, requests=self.requests, sha256=fw.digest(data))
        return data, stats


def start(variant, cache=None, folder=HERE):
    # Each instance uses its own matching BASE.RKW, relocation map and SLEEP.BIN.
    with patch.object(base_harness, "HERE", folder), patch.object(test_picker, "HERE", folder):
        h = Bench(variant)
        if cache:
            h.fs[CACHE] = cache
        root = h.start()
    assert h.rd(h.m["module_cache"]) and root
    return h, root


def rows(h, window):
    ctx = h.rd(window+24)
    n = h.rd(ctx+0x90)
    return bytes(h.u.mem_read(h.rd(ctx+0x9C), n*20))


def collision_index():
    """Interleave duplicate labels, direct-map collisions and absent tags."""
    pool, records = bytearray(4), bytearray()

    def put(data):
        off = len(pool)
        pool.extend(data)
        pool.extend(bytes((-len(pool)) % 4))
        return off

    def text(label):
        return put((label+"\0").encode("utf-16le"))

    def slot(off):
        return ((off * 2654435761) & 0xFFFFFFFF) >> 22

    a = text("Александр")
    while slot(len(pool)) != slot(a):
        pool.extend(bytes(4))
    b = text("Борис")
    assert a != b and slot(a) == slot(b)
    labels = [(a,), (a,), (b,), (b,), (), (a, b)] * 10
    for i, tags in enumerate(labels):
        path, title = text(f"D:\\{i}.fb2"), text(f"Книга {i:02}")
        pos = put(struct.pack("<%dI" % len(tags), *tags)) if tags else 0
        records.extend(struct.pack("<8I", path, title, pos, len(tags), pos, len(tags), 0, 0))
    payload = records + pool
    checksum = 2166136261
    for b in payload:
        checksum = ((checksum ^ b) * 16777619) & 0xFFFFFFFF
    return struct.pack("<8I", 0x31425443, 1, 7, len(labels), len(pool), checksum, 32, 0) + payload


def split_title(char, cut, encoding, bom=b""):
    head = bom + "<FictionBook><description><title-info>".encode(encoding)
    tag = "<book-title>".encode(encoding)
    pad = " ".encode(encoding)
    head += pad * ((SHORT - len(head) - len(tag) - cut)//len(pad)) + tag
    assert len(head) + cut == SHORT
    return head + (char+" мир</book-title></title-info></description></FictionBook>").encode(encoding)


class FastCatalog(unittest.TestCase):
    def test_01_groups_10000(self):
        cache = index()
        audit = json.loads((AUDIT / "grouping.json").read_text("utf8"))
        self.assertEqual(len(cache), audit["cache_bytes"])
        for v in fw.VARIANTS:
            ref = audit["variants"][v]
            self.assertEqual(fw.digest((BASE/(v+"-SLEEP.BIN")).read_bytes()), ref["module_sha256"])
            h, root = start(v, cache)
            self.assertEqual(h.model()["count"], 10000)
            for i, name in [(1, "authors"), (2, "genres")]:
                w, cost = measure(h, lambda: h.choose(root, i))
                raw, old = rows(h, w), ref["base"][name]
                self.assertEqual(fw.digest(raw), old["rows_sha256"])
                self.assertEqual(len(raw), old["rows"] * 20)
                self.assertEqual(sum(r[3] for r in struct.iter_unpack("<5I", raw)), 10000)
                self.assertLess(cost["module_arm_slots"], old["module_arm_slots"])
                RESULTS[v][name] = dict(reference=old, current=cost, rows_sha256=fw.digest(raw))
                h.call("key", w, 6, 0)
            h.cleanup()

    def test_02_collision_empty_multiple_labels_and_out_of_memory(self):
        cache = collision_index()
        for v in fw.VARIANTS:
            expected = {}
            for folder, fail in ((BASE, None), (HERE, None), (HERE, 4096)):
                h, root = start(v, cache, folder)
                for kind in (1, 2):
                    h.allocations, h.fail_alloc, h.watching = [], fail, True
                    w = h.choose(root, kind)
                    h.watching, h.fail_alloc = False, None
                    self.assertEqual(h.allocations.count(4096), int(folder == HERE))
                    raw = rows(h, w)
                    self.assertEqual(raw, expected.setdefault(kind, raw))
                    tags = list(struct.iter_unpack("<5I", raw))
                    self.assertEqual(sorted(x[3] for x in tags), [10, 30, 30])
                    for i, (off, _, _, count, _) in enumerate(tags):
                        books = h.choose(w, i)
                        self.assertEqual(len(rows(h, books)), count*20)
                        self.assertEqual(count, 30 if off else 10)
                        h.call("key", books, 6, 0)
                    h.call("key", w, 6, 0)
                h.cleanup()
            RESULTS[v]["collision_counts"] = [10, 30, 30]

    def test_03_short_and_long_headers(self):
        head, tail = fb2(extra="<annotation></annotation>").split(b"<body>")
        head += b"<body><section>"
        line = "<p>Далеко за рекой шумели деревья и теплел закат.</p>".encode()
        russian = head + b" "*(-len(head) % 128) + line.ljust(128)*1030 + b"</section>" + tail
        fixtures = {"russian": russian, "late": fb2(extra="<annotation>"+"x"*5000+"</annotation>")+b" "*FULL,
                    "cp1251": fb2(encoding="windows-1251")+b" "*FULL,
                    "utf16": fb2(encoding="utf-16")+b" \0"*65536,
                    "utf16be": b"\xfe\xff"+fb2(encoding="utf-16-be")+b"\0 "*65536}
        for v in fw.VARIANTS:
            old, _ = start(v, folder=BASE)
            h, _ = start(v)
            RESULTS[v]["fb2"] = {}
            for name, raw in fixtures.items():
                timed = name in ("russian", "late")
                prior, ref = old.metadata(raw, timed=timed)
                got, stats = h.metadata(raw, timed=timed)
                self.assertEqual(got, prior, name)
                self.assertEqual(stats["requests"], [SHORT, FULL-SHORT] if name == "late" else [SHORT])
                self.assertEqual(struct.unpack_from("<3I", got, META-12), (1, 1, 0))
                if name == "russian":
                    self.assertLess(stats["module_arm_slots"], ref["module_arm_slots"])
                RESULTS[v]["fb2"][name] = dict(reference=ref, current=stats)
            h.cleanup()
            old.cleanup()

    def test_04_boundaries_and_partial_transport(self):
        splits = [(split_title("😀", i, "utf-8"), "😀 мир") for i in (1, 2, 3)]
        splits += [(split_title("Ё", 1, "utf-8"), "Ё мир"),
                   (split_title("😀", 2, "utf-16-le", b"\xff\xfe"), "😀 мир"),
                   (split_title("😀", 2, "utf-16-be", b"\xfe\xff"), "😀 мир")]
        left, right = fb2().split(b"</title-info>")
        splits.append((left.ljust(SHORT-len(b"</title-info")) + b"</title-info>" + right, "Книга"))
        fake = fb2(extra="<!-- </title-info> "+"x"*4100+" -->")
        splits.append((fake, "Книга"))
        for v in fw.VARIANTS:
            old, _ = start(v, folder=BASE)
            h, _ = start(v)
            for raw, title in splits:
                prior, _ = old.metadata(raw)
                got, stats = h.metadata(raw, chunk=127)
                self.assertEqual(got, prior)
                self.assertEqual(h.text(DEST), title)
                self.assertEqual(stats["read_bytes"], len(raw))
                self.assertEqual(got[-4:], bytes(4))
            # A split in the body after the complete header must not force a full read.
            raw = fb2().ljust(SHORT-1) + "😀".encode()
            got, stats = h.metadata(raw)
            self.assertEqual(got, old.metadata(raw)[0])
            self.assertEqual(stats["read_bytes"], SHORT)
            raw = "<bookStorage><book><title>Карточка</title></book></bookStorage>".encode()+b" "*FULL
            got, stats = h.metadata(raw, card=True)
            self.assertEqual(got, old.metadata(raw, card=True)[0])
            self.assertEqual(stats["requests"], [32768])
            RESULTS[v]["split_headers"] = len(splits)
            h.cleanup()
            old.cleanup()

    def test_05_malformed_bounded_and_failures(self):
        long = fb2(extra="<annotation>" + "x" * (FULL+512) + "</annotation>")
        for v in fw.VARIANTS:
            old, _ = start(v, folder=BASE)
            h, _ = start(v)
            for raw in (long, b"<broken>" + b" "*FULL, fb2().replace(b"sf", b"\xff") + b" "*FULL):
                got, stats = h.metadata(raw)
                self.assertEqual(got, old.metadata(raw)[0])
                self.assertEqual(stats["read_bytes"], FULL)
                self.assertEqual(got[-4:], struct.pack("<I", 1))
            for error in (dict(fail=SHORT), dict(fail=FULL), dict(fail=2*(FULL+1)),
                          dict(bad_at=0), dict(bad_at=SHORT)):
                got, _ = h.metadata(long, **error)
                self.assertEqual(got, bytes(META-4) + struct.pack("<I", 1))
            h.cleanup()
            old.cleanup()
            RESULTS[v]["failure_cases"] = 5


def digests(ext):
    return {v: fw.digest((HERE/(v+ext)).read_bytes()) for v in fw.VARIANTS}


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O")
    files, modules = digests(".rkw"), digests("-SLEEP.BIN")
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(FastCatalog))
    assert files == digests(".rkw") and modules == digests("-SLEEP.BIN")
    report = dict(passed=result.wasSuccessful(), methods=result.testsRun, files=files, modules=modules,
                  hardware_tested=False, results=RESULTS, reference_grouping="dexp-speed-audit/library/grouping.json",
                  scope="ARM instruction slots in executed SLEEP.BIN blocks. File transport and GUI are simulated.")
    (HERE/"fast-catalog-verification.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")
    raise SystemExit(not result.wasSuccessful())
