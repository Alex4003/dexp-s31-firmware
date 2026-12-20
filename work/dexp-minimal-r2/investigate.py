"""Read-only source/call-site evidence for the hardware-reported regressions."""
import json,re,struct,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'menu-editor'))
sys.path.insert(0,str(HERE.parent/'dexp-minimal'))
import firmware as fw
from native_patch import target,u32
from analyze import disasm

def main():
    b=fw.resource_file('SYSTEM/BASE.RKW')
    if len(sys.argv)>1:
        start,end=map(lambda x:int(x,16),sys.argv[1:3]);s=disasm(start,end)
        (HERE/(hex(start)+'.txt')).write_text(s,encoding='utf-8')
        if len(sys.argv)>3:
            lines=s.splitlines()
            for i,line in enumerate(lines):
                if ' bl ' in line and any(t in line for t in sys.argv[3:]):
                    print('\n'.join(lines[max(0,i-12):i+1]));print()
        else:print(s)
        return
    raw=fw.resource_file('RESOURCE/SID/STRINGID.BIN');si=struct.unpack_from('<I',raw,0x28+9*32+8)[0]
    for i in range(856):
        n,o=struct.unpack_from('<II',raw,si+i*8);s=raw[o:o+n].decode('utf-16le').rstrip('\0')
        if any(t in s.lower() for t in ('загруз','поиск','сохранить заклад','открыть заклад')):
            refs=[hex(m.start()+fw.BIAS) for m in re.finditer(re.escape(struct.pack('<I',0xa000+i)),b) if m.start()%4==0]
            print(hex(0xa000+i),s,refs[:18])
    for addr in (0x600e8fc8,0x600e8fd4,0x600e91f0,0x600e91f8):
        print(hex(addr),list(map(hex,struct.unpack_from('<6H',b,addr-fw.BIAS))))

if __name__=='__main__':main()
