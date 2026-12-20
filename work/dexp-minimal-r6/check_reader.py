"""Execute complete reader painters with native APIs stubbed at their boundary."""
import struct
import firmware as fw,reader_dialogs as rd,minimal_theme as theme
from arm_check import Arm

WIN=0x71000000;LST=0x71001000;KEY=0x71005000;SP=0x72000000;STOP=0x73000000


def cpu(data):
    a=Arm();a.map(fw.BIAS,data);a.r[13]=SP;a.r[14]=STOP
    for r in range(4,12):a.r[r]=0x12340000+r
    a.write(WIN+0x18,LST);return a


def api_stubs(a,api):
    bitmaps=[];labels=[];fills=[]
    a.stubs[api['bitmap']]=lambda z:bitmaps.append(z.r[:4])
    a.stubs[api['clear']]=lambda z:None
    # Native width routines have different SID/UTF16 argument contracts.
    a.stubs[api['sid_width']]=lambda z:z.r.__setitem__(0,123 if z.r[1]==22 else 520)
    a.stubs[api['utf_width']]=lambda z:z.r.__setitem__(0,167 if z.r[1]==22 else 280)
    def label(z,kind):
        s=z.r[13]
        labels.append({'kind':kind,'win':z.r[0],'x':z.r[1],'y':z.r[2],'width':z.r[3],
                       'text':z.read(s),'font':z.read(s+4),'color':z.read(z.read(s+8)+3,1),'angle':z.read(s+12)})
    a.stubs[api['sid_draw']]=lambda z:label(z,0)
    a.stubs[api['utf_draw']]=lambda z:label(z,1)
    a.stubs[api['fill']]=lambda z:fills.append([z.read(z.r[0]+off,2) for off in (0,2,4,6)]+[z.r[1]])
    return bitmaps,labels,fills


def rect(a):return [a.read(WIN+off,2) for off in (0x20,0x22,0x24,0x26)]


def complete(a,entry,before):
    a.run(entry,{STOP},max_steps=18000)
    assert a.r[0]==1 and a.r[13]==SP and a.r[4:12]==before[4:12],('ABI',hex(entry),a.r)


def check(data,original,meta,variant,c):
    m=meta['reader'];api=m['api'];cases=0
    # Counts include the native Exit row. Long lists exercise both page edges.
    for count in (3,4,7,8,9,10,14):
        for selected in range(count):
            for kind in (0,1):
                for angle in (0,90,180,270):
                    a=cpu(data);a.r[0]=WIN;before=a.r.copy()
                    a.write(WIN+0x1c,0x100000 if kind else 0);a.write(WIN+0x2c,0xa2a9,2)
                    a.write(LST+0x2c,count);a.write(LST+0x24,selected,2);a.write(LST+0x28,selected+1,2)
                    a.write(LST+0x1c,0x71010000)
                    for i in range(count):a.write(0x71020000+i*16+4,0x71030000+i*64 if kind else 0xa2bc+i)
                    a.stubs[api['angle_get']]=lambda z:z.r.__setitem__(0,angle)
                    a.stubs[api['format_get']]=lambda z:z.r.__setitem__(0,3)
                    a.stubs[api['getitem']]=lambda z:z.r.__setitem__(0,0x71020000+z.r[1]*16)
                    bm,labels,_=api_stubs(a,api);complete(a,m['properties']['entry'],before)
                    n=min(10,count);height=90+56*n;vw,vh=(1024,758) if angle in (90,270) else (758,1024)
                    x=(vw-640)//2;y=(vh-height)//2
                    assert rect(a)==[x,y,640,height],(variant,count,selected,angle,rect(a))
                    assert bm[0]==[x,y,rd.PANEL_BASE+n,angle] and len(bm)==2,(variant,count,selected,kind,angle,bm)
                    first=max(0,selected-9);frame=bm[1]
                    assert frame==[x+20,y+75+(selected-first)*56,rd.FRAME,angle],(count,selected,frame)
                    assert len(labels)==n+1 and labels[0]['color']==255 and labels[0]['font']==22
                    assert labels[0]['y']==y+16 and labels[0]['text']==0xa2a9
                    for i,label in enumerate(labels[1:]):
                        assert label['kind']==kind and label['font']==22 and label['color']==0
                        assert label['text']==(0x71030000+(first+i)*64 if kind else 0xa2bc+first+i)
                        assert label['y']==y+89+i*56 and label['angle']==angle
                        assert label['x']==x+30+(580-label['width'])//2
                        assert x+20<label['x'] and label['x']+label['width']<x+620
                        assert y+54<label['y'] and label['y']+22<y+height
                    assert a.read(LST+0x24,2)==selected and a.read(LST+0x28,2)==selected-first+1
                    assert a.read(LST+0x34)==n and a.read(WIN+0x2a,2)==0
                    cases+=1
    for angle in (0,90,180,270):
        for text in ('','123'):
            a=cpu(data);a.r[:2]=[WIN,KEY];before=a.r.copy();a.write(KEY+0x84,angle,2)
            for i,ch in enumerate((text+'\0').encode('utf-16le')):a.write(KEY+i,ch,1)
            for off,value in ((0x20,10),(0x22,20),(0x24,738),(0x26,984)):a.write(WIN+off,value,2)
            bm,labels,_=api_stubs(a,api);complete(a,m['goto']['entry'],before)
            x,y=(192,40) if angle in (90,270) else (59,200)
            assert bm==[[x,y,rd.INPUT_PANEL,angle],[x+20,y+130,0xb531,angle]]
            assert [(l['text'],l['font'],l['y'],l['color']) for l in labels]==[(0xa2a4,22,y+16,255),(KEY,32,y+132,0)]
            assert rect(a)==[10,20,738,984],'Keyboard window bounds changed'
            assert all(a.read(KEY+i,1)==ch for i,ch in enumerate((text+'\0').encode('utf-16le')))
            cases+=1
    for icon in (0xb1aa,0xb1ab,0xb1b6):
        for sid in (0xa2af,0xa0c3):
            for angle in (0,90,180,270):
                a=cpu(data);a.r[0]=WIN;before=a.r.copy();a.write(WIN+0x34,angle)
                a.write(LST,icon,2);a.write(LST+6,sid,2)
                bm,labels,_=api_stubs(a,api);complete(a,meta['repairs']['waiting']['entry'],before)
                x,y=(192,279) if angle in (90,270) else (59,412)
                assert bm==[[x,y,rd.NOTICE_PANEL,angle]]
                assert rect(a)==[x,y,640,200]
                assert [(l['font'],l['color'],l['y']) for l in labels]==[(22,255,y+16),(24,0,y+110)]
                assert labels[1]['text']==sid
                cases+=1
    a=cpu(data);a.r[0]=WIN;before=a.r.copy()
    for off,value in ((0x20,169),(0x22,410),(0x24,420),(0x26,169),(0x2e,0xb13e)):a.write(WIN+off,value,2)
    bm,labels,fills=api_stubs(a,api);complete(a,m['usb']['entry'],before)
    assert bm==[[0,0,0xb220,0]] and not fills and rect(a)==[0,0,758,1024]
    assert len(labels)==1 and labels[0]['text']==0xa135 and labels[0]['font']==32 and labels[0]['y']==meta['reader']['usb']['caption_y']
    assert labels[0]['x']==(758-labels[0]['width'])//2 and labels[0]['color']==0
    cases+=1
    for d in m['status_titles']:
        for width in (758,1024):
            a=cpu(data);a.r[:4]=[WIN,4,3,200];before=a.r.copy();a.write(WIN+0x24,width,2);a.write(WIN+0x20,10,2);a.write(WIN+0x22,4,2)
            a.write(SP,0x71030000);a.write(SP+12,90)
            _,labels,_=api_stubs(a,api);a.run(d['address'],{STOP})
            assert len(labels)==1 and labels[0]['x']==23 and labels[0]['y']==12 and labels[0]['width']==width-374
            assert labels[0]['font']==22 and labels[0]['color']==255 and labels[0]['text']==0x71030000 and labels[0]['angle']==90
            assert a.r[13]==SP and a.r[4:12]==before[4:12]
            cases+=1
    # Every reader property still dispatches to the original native key/action
    # code. Compare full function bodies; no simulated action replaces them.
    early=theme.mapping(variant)[0x600ea5b4]-0x600ea5b4
    for canon in (0x600eb608,0x600ec308,0x600ec6d4,0x600ec88c,0x600ecaf4,0x600eccac,0x600eceac,0x600ed078,0x600ed260,0x600ed470):
        start=canon+early;end=theme.function_end(original,start)
        assert data[start-fw.BIAS:end-fw.BIAS]==original[start-fw.BIAS:end-fw.BIAS],hex(start)
    for edit in m['entry_edits']:
        assert u32(data,edit['entry'])==edit['after'] and theme.target(data,edit['entry'])==edit['address']
    return cases


u32=theme.u32
