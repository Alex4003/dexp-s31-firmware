"""Read-only comparison on R12.7. No image, firmware or runtime writes to disk."""
import hashlib
import json
from collections import Counter
from pathlib import Path
import struct
import sys
sys.dont_write_bytecode = True
if not __debug__:
    raise RuntimeError("Run with assertions enabled")
WORK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WORK / "dexp-sleep-timers-v2"))
from inspect_firmware import fw, literal, target
from graphics_firmware import resource_image
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_LR, UC_ARM_REG_PC,
                               UC_ARM_REG_SP, UC_CPU_ARM_926)

IMG_SHA = "c0e74c03abd151cd2b6aff7dfee93d3d55ba9e20d106a5831d520c70ddf0ca97"
BASE = WORK / "menu-editor" / "builds" / "info-r12-7-20261216"
W, H = 758, 1024
N = W * H
OBJ, WIN, CTX, HANDLE = 0x71001000, 0x71002000, 0x71003000, 0x71004000
STACK, END = 0x710ff000, 0x710ff100
ARENA, DISPLAY, DEC = 0x62000000, 0x62400000, 0x62500000
SLOTS = (0x2c, 0x24, 0x28)  # previous, current, next

def page(i):
    # Distinct repeatable full frames, no host timing used.
    return hashlib.shake_128(str(i).encode()).digest(N)

class Replay:
    def __init__(self, src, variant):
        self.src = src
        self.b = 0xa8 if variant == "SYSTEM00" else 0
        self.d = -28 if self.b else 0
        self.u = u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        u.ctl_set_cpu_model(UC_CPU_ARM_926)
        for a, size in [(0x60000000, 0x1000000), (ARENA, 0x600000), (0x71000000, 0x100000)]:
            u.mem_map(a, size)
        u.mem_write(fw.BIAS, src)
        self.ops = Counter()
        self.msg = []

    def w(self, a, value, n=4):
        self.u.mem_write(a, int(value).to_bytes(n, "little"))

    def r(self, a, n=4):
        return int.from_bytes(self.u.mem_read(a, n), "little")

    def reg(self, i):
        return self.u.reg_read(UC_ARM_REG_R0+i)

    def call(self, pc, r0, end=END, **args):
        self.u.reg_write(UC_ARM_REG_SP, STACK)
        self.u.reg_write(UC_ARM_REG_LR, END)
        self.u.reg_write(UC_ARM_REG_R0, r0)
        for k, v in args.items():
            self.u.reg_write(UC_ARM_REG_R0+int(k[1:]), v)
        self.u.emu_start(pc, end, count=2000000)
        assert self.u.reg_read(UC_ARM_REG_PC) == end
        return self.reg(0)

    def trap(self, a, action):
        def hit(u, pc, size, data):
            result = action()
            if result is not None:
                u.reg_write(UC_ARM_REG_R0, result)
                u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        self.u.hook_add(UC_HOOK_CODE, hit, begin=a, end=a)

class Book(Replay):
    def __init__(self, src, variant, rotate):
        super().__init__(src, variant)
        b = self.b
        self.w(literal(src, 0x600e7b60+b)+12, OBJ)
        self.w(HANDLE+0x40, 2, 1)
        self.w(HANDLE+0x48, 1, 1)
        self.alloc = []
        self.free = []
        def allocate():
            assert self.reg(0) == 20
            self.alloc.append(0x71005000+32*len(self.alloc))
            return self.alloc[-1]
        self.trap(target(src, 0x600e4cb0+b), allocate)
        self.trap(target(src, 0x600e4d00+b), lambda: self.free.append(self.reg(0)) or 0)
        self.trap(target(src, 0x600e5900+b), lambda: self.msg.append(self.reg(1)) or 0)
        for site in [0x600e589c, 0x600e5984]:
            self.trap(target(src, site+b), lambda: 1)  # successful decoder step
        self.trap(target(src, 0x600e5a40+b), self.decode)
        self.trap(target(src, 0x600e7c98+b), lambda: 0)
        self.trap(target(src, 0x600e7c9c+b), lambda: DISPLAY)
        self.trap(target(src, 0x600e5708+b), self.copy)
        self.trap(target(src, 0x600e4c60+b), self.fill)
        self.trap(target(src, 0x600e588c+b), lambda: self.msg.append(self.reg(1)) or 0)
        self.call(0x600e6d3c+b, 0, 0x600e6dc8+b, r4=OBJ, r5=HANDLE, r6=ARENA, r7=4*N)
        assert self.slots() == self.alloc and len(self.alloc) == 3
        assert [self.r(p+8) for p in self.alloc] == [ARENA+i*N for i in range(3)]
        for i, p in enumerate(self.alloc):
            self.u.mem_write(self.r(p+8), page(i-1))
            self.w(p+16, 2, 1)
        self.ops.clear()
        if rotate:
            # At the two successful branch entries only. Not a firmware patch.
            for site, step in [(0x600e58a8, 1), (0x600e5990, -1)]:
                self.trap(site+b, lambda a=site+b, s=step: self.rotate(a, s))

    def slots(self):
        return [self.r(OBJ+off) for off in SLOTS]

    def rotate(self, pc, step):
        slots = self.slots()
        if any(self.r(p+16, 1) != 2 for p in slots):
            return  # original path
        assert len(set(slots)) == 3 and set(slots) == set(self.alloc)
        for off, p in zip(SLOTS, slots[step:]+slots[:step]):
            self.w(OBJ+off, p)
        self.ops["rotations"] += 1
        self.u.reg_write(UC_ARM_REG_PC, pc+24)  # keep native reset and queue

    def decode(self):
        self.u.mem_write(self.reg(1), struct.pack("<IIII", W, H, DEC, 3))
        return 1

    def copy(self):
        # Record byte counts but let the ARM memcpy run.
        dst, src, n = [self.reg(i) for i in range(3)]
        assert n == N
        key = "paint" if dst == DISPLAY else "prefetch" if src == DEC else "internal"
        self.ops[key] += n

    def fill(self):
        assert self.reg(1) == N and self.reg(2) == 255
        self.ops["clear"] += N

    def move(self, step):
        return self.call((0x600e5838 if step == 1 else 0x600e5920)+self.b, OBJ)

    def show(self):
        self.call(0x600e7c78+self.b, 0, 0x600e7cec+self.b, r4=WIN,
                  r5=literal(self.src, 0x600e7b60+self.b))
        return bytes(self.u.mem_read(DISPLAY, N))

    def refill(self, step, index):
        self.u.mem_write(DEC, page(index))
        assert self.call((0x600e5ad0 if step == 1 else 0x600e5b8c)+self.b, OBJ) == 1

    def close(self):
        self.call(0x600e6b8c+self.b, 0, 0x600e6ba4+self.b, r4=OBJ)
        assert sorted(self.free) == sorted(self.alloc)

def test_book(raw, variant):
    normal, model = (Book(raw, variant, flag) for flag in (False, True))
    steps = (1, 1, -1, 1, -1, -1, -1, 1)
    index = 0
    for step in steps:
        index += step
        for vm in (normal, model):
            assert vm.move(step) == 1
            assert vm.show() == page(index)
            assert vm.msg[-2:] == [0x816c, 0x8169]
            empty = vm.slots()[1+step]
            assert vm.r(empty+16, 1) == 0
            assert vm.u.mem_read(vm.r(empty+8), N) == b"\xff"*N
            vm.refill(step, index+step)
            for i, p in enumerate(vm.slots()):
                assert vm.r(p+16, 1) == 2
                assert vm.u.mem_read(vm.r(p+8), N) == page(index+i-1)
        assert normal.msg == model.msg
    for vm in (normal, model):
        vm.close()
        for key in ("paint", "clear", "prefetch"):
            assert vm.ops[key] == len(steps)*N
    assert normal.ops["internal"] == 2*len(steps)*N
    assert model.ops["internal"] == 0 and model.ops["rotations"] == len(steps)
    print("Serialized", len(steps), "turns:", dict(normal.ops), "vs", dict(model.ops))

    # Capture a real in-flight paint source pointer at the memcpy boundary.
    # This is an injected interleaving, NOT evidence that tasks overlap in use.
    for rotate in (False, True):
        vm = Book(raw, variant, rotate)
        vm.call(0x600e7c78+vm.b, 0, 0x600e7cb8+vm.b, r4=WIN,
                r5=literal(raw, 0x600e7b60+vm.b))
        dst, src, n = [vm.reg(i) for i in range(3)]
        assert dst == DISPLAY and n == N
        assert vm.move(1) == 1
        vm.call(target(raw, 0x600e7cb8+vm.b), dst, r1=src, r2=n)
        saved = bytes(vm.u.mem_read(dst, n))
        assert saved == page(0 if rotate else 1)
        assert vm.show() == page(1)
    print("Captured pre-turn paint pointer: original shows 1, model shows 0")

    for step in (1, -1):
        vm = Book(raw, variant, True)
        vm.w(vm.slots()[1+step]+16, 1, 1)
        assert vm.move(step) == 0
        assert vm.msg == [0x817d if step == 1 else 0x817e] and not vm.ops
        vm.w(vm.slots()[1+step]+16, 2, 1)
        vm.w(vm.slots()[1-step]+16, 1, 1)
        assert vm.move(step) == 1
        assert vm.ops["rotations"] == 0 and vm.ops["internal"] == 2*N

class Menu(Replay):
    def __init__(self, src, variant):
        super().__init__(src, variant)
        d = self.d
        self.w(WIN+0x18, CTX)
        self.w(WIN+0x24, W, 2)
        self.w(WIN+0x26, H, 2)
        self.w(CTX+6, literal(src, 0x6004f860+d), 2)
        self.w(CTX+0x2c, 5)
        self.w(CTX+0x34, 8)
        self.trap(target(src, 0x6004fb70+d), self.bitmap)
        for site in [0x6004fbb4, 0x6004fe38, 0x6004fe60, 0x6004ff10,
                     0x6004ff28, 0x6004ff34]:
            self.trap(target(src, site+d), lambda: 0)
        self.trap(target(src, 0x6004ff60+d), self.label)
        self.trap(target(src, 0x6004fb40+d), self.mode)

    def bitmap(self):
        self.bitmaps.append(tuple(self.reg(i) for i in range(3)))
        return 0

    def label(self):
        self.labels.append((self.reg(4), self.reg(1), self.reg(2), self.r(self.u.reg_read(UC_ARM_REG_SP)+4)))
        return 0

    def mode(self):
        self.modes.append(self.reg(1))

    def paint(self, row, force=False):
        self.modes, self.labels, self.bitmaps = [], [], []
        self.w(WIN+0x2a, 0x8000, 2)
        self.w(CTX+0x24, row, 2)
        self.w(CTX+0x28, row+1, 2)
        self.w(CTX+0x44, int(force), 1)
        self.call(0x6004fab4+self.d, WIN)
        assert self.modes == ([0] if force else [4])
        assert self.r(WIN+0x1c) & 0x3000 == (0 if force else 0x2000)
        assert self.bitmaps[0] == (0, 0, 0xb1c8) and self.bitmaps[-1][2] == 0xb1fd
        assert len(self.labels) == 5
        return self.bitmaps[-1], self.labels


def inputs():
    manifest = json.loads((BASE/"manifest.json").read_text(encoding="utf-8"))
    data = (BASE/manifest["image_filename"]).read_bytes()
    assert fw.digest(data) == IMG_SHA == manifest["output_sha256"]
    volume = fw.Fat16(memoryview(data)[fw.VOLUME:-32])
    files = volume.files()

    def read(name):
        return volume.read(*files[name][1:])

    return read


def test_menu(raw, variant, menu_resources):
    from PIL import ImageFont
    from io import BytesIO
    background, border, sid, ttf = menu_resources
    assert (background.size, border.size) == ((W, H), (680, 68))
    assert background.getchannel('A').getextrema() == (255, 255)
    base = background.convert("L").tobytes()
    edge = border.convert("L").tobytes()
    alpha = border.getchannel("A").tobytes()
    vm = Menu(raw, variant)
    names = []
    items = literal(raw, 0x6004fef4+vm.d)
    ru = struct.unpack_from("<I", sid, 0x28+9*32+8)[0]
    for i in range(5):
        code = vm.r(items + 16*i + 8, 2)
        n, p = struct.unpack_from("<II", sid, ru + (code-0xa000)*8)
        names.append(sid[p:p+n].decode("utf-16le").strip("\0"))
    names[1] = "Библиотека"  # R12.7 main-label override
    glyphs = {(i, size): ImageFont.truetype(BytesIO(ttf), size).getmask(text, mode="L")
              for i, text in enumerate(names) for size in (32, 37)}
    layout = [vm.paint(i) for i in range(5)]
    assert vm.paint(0, force=True) == layout[0]
    positions = [pos[:2] for pos, _ in layout]
    assert positions == [(32, y) for y in (190, 306, 422, 537, 652)]

    def render(frame, selected, rows):
        # Software model of stationary RU rows only. Actual display API, SID
        # rasterization and waveform are outside the comparison.
        for i in rows:
            x, y = positions[i]
            if len(rows) < 5:
                for line in range(68):
                    a = (y+line)*W+x
                    frame[a:a+680] = base[a:a+680]
            item, tx, ty, size = layout[selected][1][i]
            assert item == i and size == (37 if selected == i else 32)
            mask = glyphs[i, size]
            width, height = mask.size
            assert x <= tx and tx+width <= x+680 and y <= ty and ty+height <= y+68
            for index, opacity in enumerate(mask):
                if opacity:
                    a = (ty+index//width)*W + tx+index%width
                    frame[a] = (frame[a]*(255-opacity)+127)//255
            if selected == i:
                for index, opacity in enumerate(alpha):
                    if opacity:
                        a = (y+index//680)*W + x+index%680
                        frame[a] = (frame[a]*(255-opacity)+edge[index]*opacity+127)//255
        return frame

    states = [render(bytearray(base), selected, range(5)) for selected in range(5)]
    transitions = 0
    for old in range(5):
        for new in range(5):
            if old != new:
                got = render(states[old].copy(), new, (old, new))
                assert got == states[new]
                transitions += 1
    print("Stationary RU menu:", transitions, "moves, background bytes", N, "vs", 2*680*68)

if __name__ == "__main__":
    read = inputs()
    bmp = read("RESOURCE/BID/BMP0.BIN")
    resources = (resource_image(bmp, 0xb1c8), resource_image(bmp, 0xb1fd),
                 read("RESOURCE/SID/STRINGID.BIN"), read("FONT/UIFONT.TTF"))
    del bmp
    for variant in ("SYSTEM", "SYSTEM00"):
        src = read(variant+"/BASE.RKW")
        assert src == (WORK/"dexp-library-r12-7"/(variant+".rkw")).read_bytes()
        print(variant, fw.digest(src))
        test_book(src, variant)
        test_menu(src, variant, resources)
