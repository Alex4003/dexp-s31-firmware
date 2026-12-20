"""Run the complete ARM Information painter, down to its drawing calls.

The four input strings are already formatted. This bench checks what the
viewer sends to the native renderer, independently of storage arithmetic.
"""
import json
import struct
import sys
import unittest
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / 'dexp-library-r12-6'
if not (HERE / 'test_telemetry.py').exists():
    sys.path.append(str(OLD))
from test_telemetry import Panel, WINDOW, RESUME, STACK, REGS, fw, literal, target
from test_sleep import STOP

LANGUAGE = 9
SETTINGS = 0x71008000
TEXT = 0x71009000
STRIDE = 0x400
SID_EXIT = 0xA15D
SID_CENTER = 0xA2B1
REFERENCE = {
    'SYSTEM': '5f7c35d50706906b6cd73095d35f47bf9a71912be9dfe91410bcc1004d182ae0',
    'SYSTEM00': 'b94a166b2764659dec6f1db8f357ccb9a7148cc44c52fa883f727f071608cecc',
}
OLD_VALUES = ('0.246(Занято)', '3.588(Всего)', '0.000(Занято)', '0.000(Всего)')
NEW_VALUES = ('Занято 0,26 ГБ', 'Всего 3,76 ГБ', 'Занято 0,00 ГБ', 'Всего 0,00 ГБ')


@lru_cache(maxsize=1)
def _strings():
    # Identical to RESOURCE/SID/STRINGID.BIN in the published R12.6 image.
    resource = fw.resource_file('RESOURCE/SID/STRINGID.BIN')
    assert fw.digest(resource) == '89db4457148cd7c3634159914c32def18458cd8b1b0be1ec513d5ef590ddab91'
    index = struct.unpack_from('<I',resource,0x28+32*LANGUAGE+8)[0]
    return resource,index


def _russian(sid):
    resource,index = _strings()
    size,off = struct.unpack_from('<II',resource,index+(sid-0xa000)*8)
    return resource[off:off+size].decode('utf-16le').rstrip('\0')


class _Information(Panel):
    def __init__(self, raw, values):
        super().__init__(raw)
        # SYSTEM00 has distinct shifts for the dynamic text producer, the
        # final draw and the renderer itself. Use the actual literal loads.
        early = -4 if self.s else 0
        late = -12 if self.s else 0
        self.text_draw = 0x600794fc + (-28 if self.s else 0)
        self.measure = {target(raw,0x60022514+early), target(raw,0x600225f4+early),
                        target(raw,0x6002291c+late)}
        self.wr(literal(raw,0x600224f4+early),SETTINGS)
        self.wr(SETTINGS+0x26,LANGUAGE,2)
        self.wr(literal(raw,0x60022968+late)+4,0)  # sole button selected
        self.vector = literal(raw,0x60022694+early)
        self.slots = {}
        self.entries = []
        for i,value in enumerate(values):
            slot = self.vector+0x1c+8*i
            ptr = TEXT+i*STRIDE
            data = (value+'\0').encode('utf-16le')
            if len(data)>STRIDE:
                raise ValueError('Storage text exceeds the fixture buffer')
            self.wr(slot,ptr)
            self.u.mem_write(ptr,data)
            self.slots[ptr] = (slot,len(data))

    def hook(self,u,pc,size,user):
        if pc in self.measure:
            # Width is a transport fixture. It only affects x of the legacy
            # centered text. Its existence, SID and y are native decisions.
            self.ret(120)
            return
        if pc==getattr(self,'sid',None) or pc==self.text_draw:
            win,x,y,width = [self.r(n) for n in range(4)]
            sp = self.r(13)
            entry = dict(x=x,y=y,width=width,window=win,draw=hex(pc),
                         caller=hex(self.r(14)-4))
            if pc==self.sid:
                sid,font,style,spacing = [self.rd(sp+n) for n in (0,4,8,12)]
                entry.update(kind='label',sid=sid,text=_russian(sid))
            else:
                ptr,limit,font,style,spacing = [self.rd(sp+n) for n in (0,4,8,12,16)]
                entry.update(pointer=hex(ptr),limit=limit)
                if ptr in self.slots:
                    slot,n = self.slots[ptr]
                    entry.update(kind='value',slot=hex(slot))
                else:
                    assert win==WINDOW
                    n = 204  # R12.5+ ASCII scratch buffer, now converted to UTF-16
                    entry.update(kind='telemetry')
                text = bytes(u.mem_read(ptr,n)).decode('utf-16le',errors='replace')
                entry['text'] = text.partition('\0')[0]
            entry.update(size=font,spacing=spacing,style=bytes(u.mem_read(style,8)).hex())
            self.entries.append(entry)
        return super().hook(u,pc,size,user)

    def complete(self):
        # The inherited test stops *before* the storage values. Resume with
        # the same locals, registers and stack, up to the native pop {...,pc}.
        self.u.reg_write(REGS[14],STOP)
        self.paint()
        self.u.emu_start(RESUME,STOP,count=50000)
        assert self.r(15)==STOP and self.r(13)==STACK and self.r(0)==1
        assert self.rd(WINDOW+0x2a,2)==0
        panel = [self.rd(WINDOW+n,2) for n in (0x20,0x22,0x24,0x26)]
        labels = [e for e in self.entries if e['kind']=='label']
        fields = [e for e in self.entries if e['kind']=='value']
        telemetry, = [e for e in self.entries if e['kind']=='telemetry']
        return dict(variant='SYSTEM00' if self.s else 'SYSTEM',
                    panel=panel,bitmap=list(self.panel_image),labels=labels,
                    values=fields,telemetry=telemetry,calls=self.entries,
                    extra_exit=any(e['sid']==SID_CENTER for e in labels),
                    fixture_width=120)


def render(raw, values):
    """Return a JSON-ready transcript for one sealed RKW and four str values.

    All coordinates are absolute. Calls are recorded in native order. The
    style field contains exactly eight bytes as hex, size is the font size
    argument and width is the drawing limit, not a measured string width.
    """
    values = tuple(values)
    if len(values)!=4 or any(not isinstance(s,str) or not s or '\0' in s for s in values):
        raise ValueError('Expected four non-empty, NUL-free storage strings')
    return _Information(bytes(raw),values).complete()


class InfoScreen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = {}
        for v in fw.VARIANTS:
            old = (OLD/(v+'.rkw')).read_bytes()
            new = (HERE/(v+'.rkw')).read_bytes()
            assert fw.digest(old)==REFERENCE[v]
            cls.results[v] = dict(before=render(old,OLD_VALUES),after=render(new,NEW_VALUES))

    def test_one_exit_and_unchanged_headers(self):
        for v,pair in self.results.items():
            with self.subTest(v=v):
                old,new = pair['before'],pair['after']
                self.assertTrue(old['extra_exit'])
                self.assertFalse(new['extra_exit'])
                extra, = [e for e in old['labels'] if e['sid']==SID_CENTER]
                self.assertEqual((extra['text'],extra['y'],extra['size']),('Выход',504,24))
                self.assertEqual(new['labels'],[e for e in old['labels'] if e['sid']!=SID_CENTER])
                self.assertEqual([(e['sid'],e['x'],e['y'],e['size']) for e in new['labels']],
                    [(41407,123,364,16),(41406,123,434,16),(41441,123,504,16),
                     (41442,123,574,16),(SID_EXIT,127,670,20),(41683,117,302,18)])
                self.assertEqual([e['sid'] for e in new['labels'] if e['text']=='Выход'],[SID_EXIT])
                self.assertEqual(new['panel'],[99,284,560,456])
                self.assertEqual(new['bitmap'],[99,284,0xb458])
                self.assertEqual(new['telemetry'],old['telemetry'])
                self.assertEqual(new['telemetry']['text'],'S0 F0 P0 A0 T0 C628 W00:00')

    def test_storage_fields(self):
        for v,pair in self.results.items():
            for side,values,font in [('before',OLD_VALUES,16),('after',NEW_VALUES,14)]:
                with self.subTest(v=v,side=side):
                    screen = pair[side]
                    self.assertEqual(screen['variant'],v)
                    fields = screen['values']
                    self.assertEqual([e['text'] for e in fields],list(values))
                    self.assertEqual([(e['x'],e['y']) for e in fields],
                                     [(123,532),(379,532),(123,602),(379,602)])
                    self.assertEqual([(e['width'],e['size']) for e in fields],[(246,font)]*4)


if __name__=='__main__':
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(InfoScreen))
    if result.wasSuccessful():
        report = dict(passed=True,methods=result.testsRun,files={v:fw.digest((HERE/(v+'.rkw')).read_bytes())
                      for v in fw.VARIANTS},screens=InfoScreen.results,hardware_tested=False,
                      fixtures=['Russian text inputs','font measurement','bitmap and text drawing boundary'])
        (HERE/'info-screen-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    raise SystemExit(not result.wasSuccessful())
