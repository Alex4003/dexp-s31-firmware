"""Verify native pixel output, not merely the text adapter's color metadata."""
import struct
import firmware as fw
import minimal_theme as theme
from verify_refinements import cpu,SP,STOP

def check(data,original,meta,variant,c):
    core=0 if variant=='SYSTEM' else -28;cases=0
    color=meta['adapters'][0]['white']
    assert data[color-fw.BIAS:color-fw.BIAS+4]==bytes((255,255,0xe3,255))
    fb=0x75000000;glyph=0x75010000;pixels=0x75020000;start=fb+512
    values=(0,64,255,128,255,16);w=3;h=2;stride=32
    for angle,entry,dx,dy in ((0,theme.target(data,0x60079288+core),1,stride),(90,0x600734a0+core,stride,-1),(180,0x60075cd4+core,-1,-stride),(270,0x6007341c+core,-stride,1)):
        a=cpu(data);a.r[:4]=[start,fb+4096 if angle==0 else fb,glyph,color];a.write(SP,stride)
        for off,value in ((0,h),(4,w),(8,w),(20,pixels)):a.write(glyph+off,value)
        for i,value in enumerate(values):a.write(pixels+i,value,1)
        for i in range(1024):a.write(fb+i,0,1)
        before=a.r.copy();a.run(entry,{STOP})
        for y in range(h):
            for x in range(w):assert a.read(start+dx*x+dy*y,1)==values[y*w+x],(variant,angle,x,y)
        assert a.r[13]==SP and a.r[4:12]==before[4:12];cases+=1
    # Reader-only battery adjustment runs once through native rotation dispatch.
    late=theme.mapping(variant)[0x6010ade8]-0x6010ade8
    for angle in (0,90,180,270):
        a=cpu(data);a.r[:4]=[713,12,0xb508,angle];seen=[]
        for t in (0x6007882c,0x60078858,0x600788b0):a.stubs[t+core]=lambda z:seen.append(z.r[:3])
        a.stubs[0x60073070+core]=lambda z:seen.append([z.r[1],z.r[2],z.r[3]])
        a.run(0x6010aaa8+late,{STOP});assert seen==[[713,8,0xb508]];cases+=1
    # Exercise the actual grayscale-buffer API used by external screens.
    from native_patch import literal
    gray=meta['external_screens']['native_gray'];a=cpu(data)
    a.write(literal(original,gray+4),8,2);a.write(literal(original,gray+0x14),6,2)
    a.write(literal(original,gray+0x24),fb)
    a.r[:4]=[2,1,pixels,glyph]
    for i,value in enumerate((0,0,3,2)):a.write(glyph+2*i,value,2)
    for i,value in enumerate(values):a.write(pixels+i,value,1)
    a.run(gray,{STOP})
    for y in range(2):
        for x in range(3):assert a.read(fb+(y+1)*8+x+2,1)==values[y*3+x]
    cases+=1
    for desc in meta['repairs']['white_status']:
        for width in (758,1024):
            a=cpu(data);a.r[0]=0x71000000;a.write(0x71000024,width,2);seen=[]
            def draw(z):
                seen.append(z.r[:4]);assert z.read(SP+4)==22
            a.stubs[desc['target']]=draw;a.run(desc['adapter'],{STOP})
            pages=desc['role']=='pages'
            assert seen==[[0x71000000,width-(328 if pages else 168),8,160 if pages else 124]]
            cases+=1
    return cases
