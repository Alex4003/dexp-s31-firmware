"""Regress native list selection branches and the actual button keyboard."""
import struct
import firmware as fw,minimal_theme as theme,minimal_refinements as ref
from arm_check import Arm

WIN=0x71000000;LST=0x71001000;KEY=0x71005000;SP=0x72000000;STOP=0x73000000

def cpu(data):
    a=Arm();a.map(fw.BIAS,data);a.r[13]=SP;a.r[14]=STOP
    a.write(WIN+0x20,0,2);a.write(WIN+0x22,0,2);a.write(WIN+0x24,758,2);a.write(WIN+0x26,1024,2)
    a.write(WIN+0x18,LST);return a

def extra_checks(data,original,meta,variant,c):
    count=0;core=0 if variant=='SYSTEM' else -28
    # Execute original conditional blocks, not a reconstruction of RID meaning.
    # Each row is repainted once for every possible selected position.
    blocks=[(0x600429b0,0x60042cf8,0x60042d94,5,4,8,7),
            (0x600c59a0,0x600c5c8c,0x600c5d28,5,4,6,6),
            (0x600cb0b4,0x600cb214,0x600cb2ac,5,4,7,6),
            (0x600f01cc,0x600f03c8,0x600f0460,4,5,10,8)]
    for fn,start,end,wr,lr,indexreg,visreg in blocks:
        delta=theme.mapping(variant)[fn]-fn
        for selected in range(4):
            seen=[]
            for row in range(4):
                a=cpu(data);a.r[wr]=WIN;a.r[lr]=LST;a.r[indexreg]=row;a.r[visreg]=row
                a.write(LST+0x28,selected+1,2);a.write(LST+0x24,selected,2)
                a.write(LST+2,74,2);a.write(LST+0x1a,100,2)
                def draw(z):seen.append((row,z.r[:3]))
                a.stubs[0x6007882c+core]=draw;a.run(start+delta,{end+delta})
                count+=1
            assert [row for row,p in seen if p[2]==0xb0c5]==[selected],(hex(fn),selected,seen)
            assert len(seen)==4
            for row,p in seen:
                assert p[:2]==[24,74+row*100+8],(hex(fn),selected,row,p)
                assert p[0]+600<640,'Frame intersects metadata'
    for d in meta['bitmap_adapters']:
        for rid in (0xb0c4,0xb0c5,0xb0c6,0xb257,0xb20b):
            a=cpu(data);rot=d['rotated']
            a.r[:4]=[0,20,250,rid] if rot else [20,250,rid,0]
            seen=[];a.stubs[d['target']]=lambda z:seen.append(z.r[:4])
            a.run(d['address'],{STOP});p=seen[0];x,y=(p[1],p[2]) if rot else (p[0],p[1])
            expected=(24,250-d['list_offset']+8) if rid in (0xb0c4,0xb0c5) else (40,196) if rid==0xb257 else (32,196) if rid==0xb0c6 else (20,250)
            assert (x,y)==expected,(d,rid,p,expected);count+=1
    r=meta['refinements'];delta=r['keyboard_delta'];draw=r['keyboard_helper']
    # Execute the entire native input painter: exactly one underline bitmap
    # and one UTF16 call survive, in all orientations, for empty and typed input.
    for angle in (0,90,180,270):
        for text in ('','поиск книги'):
            a=cpu(data);a.r[:2]=[WIN,KEY];a.write(KEY+0x84,angle,2)
            raw=text.encode('utf-16le')+b'\0\0'
            for i,ch in enumerate(raw):a.write(KEY+i,ch,1)
            a.stubs[theme.target(original,0x601395b0+delta)]=lambda z:None
            bitmaps=[];texts=[]
            a.stubs[draw]=lambda z:bitmaps.append(z.r[:3])
            def typed(z):texts.append((z.r[:4],z.read(z.r[13]),z.read(z.r[13]+8),z.read(z.r[13]+12)))
            a.stubs[r['input_text']['target']]=typed
            a.run(0x6013959c+delta,{STOP})
            x=212 if angle in (90,270) else 79;y=229 if angle in (90,270) else 409
            assert bitmaps==[[x,y,ref.INPUT_LINE]],(angle,bitmaps)
            assert len(texts)==1 and texts[0][0]==[WIN,x+4,y+2,592],(angle,texts)
            assert texts[0][1:]==(KEY,32,r['input_text']['black'])
            assert a.r[13]==SP;count+=1
    # Native Russian Enter sections lack a focus branch; the new adapter adds
    # one only for Enter's native selected index, preserving keyboard state.
    for start,end in ((0x601361f0,0x60136230),(0x60137018,0x60137058)):
        for angle in (0,90,180,270):
            for selected in (35,36,37):
                a=cpu(data);a.r[4]=KEY;a.r[5]=65;a.r[7]=8;a.r[10]=180;a.r[11]=36
                a.write(KEY+0x42,40,2);a.write(KEY+0x44,650,2);a.write(KEY+0x84,angle,2);a.write(KEY+0x60,selected)
                seen=[];a.stubs[draw]=lambda z:seen.append((z.r[:3],z.read(z.r[13]),z.read(z.r[13]+4)))
                a.run(start+delta,{end+delta});assert seen[0][0][2]==0xb112
                assert len(seen)==(2 if selected==36 else 1),(selected,seen)
                if selected==36:
                    assert seen[1][0]==[seen[0][0][0]-2,seen[0][0][1]-2,0xb0ff]
                assert all(p[1:]==(8,angle) for p in seen);assert a.r[4]==KEY and a.r[13]==SP
                count+=1
    # Actual final file paint call restores a uniform black bottom edge.
    d=r['header'];a=cpu(data);a.r[5]=WIN;seen=[]
    a.stubs[d['target']]=lambda z:seen.append(z.r[:3]);a.run(d['address'],{STOP})
    assert seen==[[0,58,ref.HEADER_EDGE]];count+=1
    off=0x537e8 if variant=='SYSTEM' else 0x537cc
    # R12.6 replaces the R3 check of an unconditional 550 with the
    # actual F selector for a non-display owner and a display request.
    from native_sleep import HERE, target
    import sys
    sys.path.insert(0,str(HERE.parent/'toolchain'))
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
    from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R6, UC_CPU_ARM_926
    assert target(data,off+fw.BIAS)==0x6001fe4c
    vm=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    vm.ctl_set_cpu_model(UC_CPU_ARM_926)
    vm.mem_map(0x60000000,0x500000)
    vm.mem_write(fw.BIAS,bytes(data))
    mask=0x60359c98 if variant=='SYSTEM' else 0x60359ef0
    for owners,requested,expected in [(4,100,100),(2|(0x220<<32),400,550),
                                       (2|(0x20<<32),24,550),(2,24,24)]:
        vm.mem_write(mask,struct.pack('<QII',owners,450,550))
        vm.reg_write(UC_ARM_REG_R6,requested)
        vm.emu_start(off+fw.BIAS,off+fw.BIAS+4,count=100)
        assert vm.reg_read(UC_ARM_REG_PC)==off+fw.BIAS+4
        assert vm.reg_read(UC_ARM_REG_R0)==expected and vm.reg_read(UC_ARM_REG_R6)==requested
    for key in ('turbo','interval'):
        from performance_firmware import speed_tool
        p=speed_tool().SITES[variant][key][0];assert data[p:p+4]==original[p:p+4]
    count+=1
    return count
