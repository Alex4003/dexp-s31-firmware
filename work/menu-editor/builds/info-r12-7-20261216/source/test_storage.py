"""Run native volume queries, dispatch and numeric formatting with fixture disk sizes."""
import struct
import sys
import unittest
from information import HERE, WORK, EXPECTED, BIAS, literal, target
sys.path.insert(0,str(WORK/'toolchain'))
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_CPU_ARM_926, UC_ARM_REG_R0 as R0, UC_ARM_REG_R1 as R1,
                               UC_ARM_REG_R4 as R4, UC_ARM_REG_R7 as R7, UC_ARM_REG_R8 as R8,
                               UC_ARM_REG_R11 as FP, UC_ARM_REG_PC as PC,
                               UC_ARM_REG_SP as SP, UC_ARM_REG_LR as LR)

STACK=0x71010000
CONFIG=0x71002000
PHOTO=((3588*1024,246*1024),None)


def expected(disk):
    total,occupied=disk or (0,0)
    def gb(n):
        rounded=(n*1024+5_000_000)//10_000_000
        return f'{rounded//100},{rounded%100:02d} ГБ'
    return ('Занято '+gb(occupied),'Всего '+gb(total))


class Storage:
    def __init__(self,src,v):
        self.k=k=0 if v=='SYSTEM' else -12
        self.table=literal(src,0x60024bc4+k)
        u=self.u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
        u.ctl_set_cpu_model(UC_CPU_ARM_926)
        u.mem_map(0x60000000,0x500000)
        u.mem_write(BIAS,src)
        u.mem_map(0x71000000,0x30000)
        u.mem_write(literal(src,0x60024d00+k),struct.pack('<I',CONFIG))
        for field,pc in [('lock',0x60024cd4),('unlock',0x60024cf8),('disk',0x60024ce0),
                         ('free',0x60024ce8),('alloc',0x60024dd0)]:
            dest=target(src,pc+k)
            u.hook_add(UC_HOOK_CODE,self.external,field,begin=dest,end=dest)

    def external(self,u,pc,size,operation):
        ret=0
        if operation=='alloc':
            n=u.reg_read(R0)
            assert 0<n<=100
            ret=0x71020000+256*len(self.allocs)
            self.allocs.append((ret,n))
            u.mem_write(ret-4,b'\xa5'*(n+8))
            if self.fail:
                ret=0
        elif operation in ('disk','free'):
            drive=bytes(u.mem_read(u.reg_read(R0),4))
            assert drive in (b'D:\\\0',b'E:\\\0'),drive
            self.calls.append((operation,drive[0]))
            disk=self.disks[0 if drive[0]==68 else 1]
            if operation=='disk':
                if disk is None:
                    ret=0xffffffff
                else:
                    u.mem_write(u.reg_read(R1)+8,struct.pack('<I',disk[0]))
            else:
                ret=disk[0]-disk[1]
        u.reg_write(R0,ret)
        u.reg_write(PC,u.reg_read(LR))

    def run(self,disks,lang=9,guard=True,fail=False):
        self.disks=disks
        self.fail=fail
        self.calls=[]
        self.allocs=[]
        u=self.u
        u.mem_write(CONFIG+0x26,struct.pack('<H',lang))
        for reg,value in [(R4,3),(R7,self.table),(R8,0),(SP,STACK),(FP,STACK+0x28)]:
            u.reg_write(reg,value)
        end=0x60025148+self.k
        u.emu_start(0x60024bd0+self.k,end,count=100000)
        assert u.reg_read(PC)==end and u.reg_read(SP)==STACK
        assert u.reg_read(R4)==7 and u.reg_read(R7)==self.table
        assert len(self.allocs)==4
        lines=[]
        for i,(p,n) in enumerate(self.allocs):
            slot=self.table+0x1c+8*i
            assert int.from_bytes(u.mem_read(slot,4),'little')==(0 if fail else p)
            if guard:
                for pos in (p-4,p+n):
                    assert bytes(u.mem_read(pos,4))==b'\xa5'*4,(hex(p),n)
            if not fail:
                data=bytes(u.mem_read(p,n))
                text=data.decode('utf-16le' if lang==9 else 'ascii',errors='replace')
                assert '\0' in text
                lines.append(text.split('\0',1)[0])
        return tuple(lines)


class Quantities(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pairs={v:(Storage((HERE.parent/'dexp-library-r12-6'/(v+'.rkw')).read_bytes(),v),
                      Storage((HERE/(v+'.rkw')).read_bytes(),v)) for v in EXPECTED}

    def test_before_and_after(self):
        for old,new in self.pairs.values():
            self.assertEqual(old.run(PHOTO,guard=False),
                             ('0.246(Занято)','3.588(Всего)','0.000(Занято)','0.000(Всего)'))
            self.assertEqual(new.run(PHOTO),
                             ('Занято 0,26 ГБ','Всего 3,76 ГБ','Занято 0,00 ГБ','Всего 0,00 ГБ'))
            self.assertEqual(old.calls,new.calls)

    def test_rounding_and_large_cards(self):
        # Near half a hundredth, the rollover to 1 GB, and the 32-bit limit.
        vals=(0,1,4882,4883,78124,78125,971679,971680,976562,976563,
              32*1024**2,256*1024**2,1024**3,0x7fffffff,0xffffffff)
        for _,vm in self.pairs.values():
            for n in vals:
                disks=((n,n),(0xffffffff,n))
                self.assertEqual(vm.run(disks),expected(disks[0])+expected(disks[1]))
                self.assertEqual(vm.calls,[('disk',68),('free',68),('disk',69),('free',69)])
                self.assertEqual(vm.run((PHOTO[0],None))[2:],expected(None))

    def test_non_russian_dispatch(self):
        for old,new in self.pairs.values():
            for lang in (0,1,10):
                for disks in (PHOTO,((975313,923222),(32001310,3001457))):
                    self.assertEqual(old.run(disks,lang),new.run(disks,lang))

    def test_allocation_failure(self):
        for _,vm in self.pairs.values():
            self.assertEqual(vm.run(PHOTO,fail=True),())


if __name__=='__main__':
    unittest.main(verbosity=2)
