"""Verify clock tools, coordinates and all writes made to the released modules."""
import json
import struct
import unittest
import sys
from native_sleep import HERE, BIAS, fw, target, literal
sys.path.insert(0,str(HERE.parent/'toolchain'))
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0 as R0, UC_ARM_REG_R1 as R1, UC_ARM_REG_R2 as R2,
                               UC_ARM_REG_PC as PC, UC_ARM_REG_SP as SP, UC_ARM_REG_LR as LR,
                               UC_CPU_ARM_926)


class Clock:
    def __init__(self, src, callback, end):
        self.src, self.begin, self.end = src, callback, end
        self.decode = target(src,callback+(0x24 if callback==0x6001f1e4 else 0x20))
        u = self.u = Uc(UC_ARCH_ARM,UC_MODE_ARM)
        u.ctl_set_cpu_model(UC_CPU_ARM_926)
        u.mem_map(0x60000000,0x500000)
        u.mem_write(BIAS,src)
        u.mem_map(0x71000000,0x20000)
        u.hook_add(UC_HOOK_CODE,self.step)

    def step(self,u,pc,size,user):
        self.trace.append(pc)
        if self.begin <= pc < self.end:
            return
        # Return the already decoded key. Treat outside UI and RTC calls
        # as boundaries, recording their addresses and arguments.
        self.calls.append((pc,u.reg_read(R0),u.reg_read(R1),u.reg_read(R2)))
        if pc!=self.decode:
            u.reg_write(R0,0)
        u.reg_write(PC,u.reg_read(LR))

    def execute(self, event):
        u = self.u
        self.trace, self.calls = [], []
        u.mem_write(0x71001000,bytes(256))
        for reg, value in ((R0,0x71001000),(R1,event),(R2,0),(SP,0x7101f000),(LR,0x71008000)):
            u.reg_write(reg,value)
        u.emu_start(self.begin,0x71008000,count=3000)
        assert u.reg_read(PC)==0x71008000 and u.reg_read(SP)==0x7101f000
        return u.reg_read(R0),self.trace,self.calls


class Isolation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.units={}
        for v in fw.VARIANTS:
            old=(HERE.parent/'dexp-library-r12-5'/(v+'.rkw')).read_bytes()
            new=(HERE/(v+'.rkw')).read_bytes()
            cls.units[v]=(old,new)

    def test_limit_to_explicit_spans_and_crc(self):
        for v,(old,new) in self.units.items():
            shift = -16 if v=='SYSTEM00' else 0
            d = -28 if shift else 0
            key = 0x60080718 if shift else 0x60080584
            allowed=[(0x6001fe44,0x6001ff40),(0x600213a0,0x60021650),
                     (0x60022360,0x60022408),(0x60022418,0x60022430),
                     (0x60022468,0x60022498),(0x600224ac,0x600224b0)]
            for a in (key,0x6005f63c+d,0x60049370+shift,0x60048858+shift):
                allowed.append((a,a+4))
            restored=bytearray(new)
            for a,b in allowed:
                restored[a-BIAS:b-BIAS]=old[a-BIAS:b-BIAS]
            self.assertTrue(restored[:-8]==old[:-8])
            self.assertTrue(fw.check_crc(new))
            table=literal(old,0x6005f56c+d)-BIAS
            self.assertEqual(old[table:table+264],new[table:table+264])

    def test_clock_tools_events(self):
        for v,(old,new) in self.units.items():
            delta=0x248 if v=='SYSTEM00' else 0
            for tab,button,touch,limit in [(0x60356b50,0x6001f1e4,0x6001fe44,0x6001f7d8),
                                           (0x60356bd0,0x60021068,0x600213a0,0x600213a0)]:
                off=tab+delta-BIAS
                self.assertEqual(struct.unpack_from('<7I',new,off),(1002,1002,touch,0,1023,1023,button))
                self.assertEqual(old[button-BIAS:limit-BIAS],new[button-BIAS:limit-BIAS])
                a,b=[Clock(src,button,limit) for src in (old,new)]
                for code in range(64):
                    for phase in (0,1):
                        event=code+(phase<<16)
                        self.assertEqual(a.execute(event),b.execute(event),(v,hex(button),code,phase))
                b.begin,b.end=touch,touch+8
                for phase in (0,1,2,3):
                    self.assertEqual(b.execute(phase),(1,[touch,touch+4],[]))


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Isolation))
    if not result.wasSuccessful():
        raise SystemExit(1)
    (HERE/'isolation-verification.json').write_text(json.dumps(dict(
        passed=True,methods=result.testsRun,files={v:fw.digest(n) for v,(_,n) in Isolation.units.items()},
        key_comparisons=512,coordinate_cases=16,fixtures=['decoded key','external callback arguments'],
        hardware_tested=False),indent=2)+'\n',encoding='utf8')
