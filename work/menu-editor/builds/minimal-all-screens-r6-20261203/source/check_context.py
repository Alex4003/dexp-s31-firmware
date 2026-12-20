"""Exercise each actual context paint entry and its native selection state."""
import sys,struct
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parents[1]/'dexp-minimal-r4'))
import firmware as fw,minimal_theme as theme,browser_dialogs as bd
from check_reader import cpu,api_stubs,complete,rect,WIN,LST


def check(data,original,meta,variant,c):
    m=meta['browser'];api=meta['reader']['api'];cases=0
    for edit in m['entry_edits']:
        view=int(edit['view_section'])
        for count in ((6,) if view else (3,5,6)):
            for selected in range(count):
                for kind in (0,1):
                    a=cpu(data);a.r[0]=WIN;before=a.r.copy()
                    a.write(WIN+0x1c,0x100000 if kind else 0);a.write(WIN+0x2c,0xa313,2)
                    a.write(LST+0x2c,count);a.write(LST+0x24,selected,2);a.write(LST+0x28,selected+1,2)
                    a.write(LST+0x1c,0x71010000)
                    for i in range(count):a.write(0x71020000+i*16+4,0x71030000+i*64 if kind else 0xa2bc+i)
                    a.stubs[api['getitem']]=lambda z:z.r.__setitem__(0,0x71020000+z.r[1]*16)
                    bm,labels,_=api_stubs(a,api);complete(a,edit['entry'],before)
                    assert rect(a)==[59,267,640,490]
                    first=42+(448-count*56-view*56)//2
                    top=267+first+selected*56+(40 if view and selected>=3 else 0)+(16 if view and selected>=5 else 0)
                    assert bm==[[59,267,bd.PANEL,0],[79,top+3,0xb54b,0]],(edit,count,selected,bm)
                    assert len(labels)==count+1+view
                    assert labels[0]['text']==0xa313 and labels[0]['font']==22 and labels[0]['color']==255 and labels[0]['y']==278
                    body=[p for p in labels[1:] if p['font']==22]
                    assert len(body)==count and all(p['kind']==kind and p['color']==0 for p in body)
                    assert [p['text'] for p in body]==[0x71030000+i*64 if kind else 0xa2bc+i for i in range(count)]
                    assert all(p['x']==89+(580-p['width'])//2 and 267+42<p['y'] and p['y']+22<267+490 for p in body)
                    if view:
                        head=[p for p in labels if p['font']==18]
                        assert len(head)==1 and head[0]['text']==0xa2f7 and head[0]['color']==0
                        assert body[2]['y']+22<head[0]['y']<head[0]['y']+18<body[3]['y']
                        assert body[5]['y']-body[4]['y']==72,'Exit is still grouped with View'
                    assert a.read(LST+0x24,2)==selected and a.read(LST+0x2c)==count
                    cases+=1
        assert theme.u32(data,edit['entry'])==edit['after'] and theme.target(data,edit['entry'])==edit['address']
    # Event routing is the unchanged source of truth for actions; each context
    # create/key/custom/close callback keeps its full machine-code body.
    callbacks=set(e['entry'] for e in m['entry_edits']);targets=set()
    for table,paint in theme.events(original,1003):
        if paint not in callbacks:continue
        for va in range(table-48,table+64,16):
            msg1,msg2,fn,_=struct.unpack_from('<4I',original,va-fw.BIAS)
            if msg1==msg2 and msg1 in (1001,1004,1023,1026) and 0x60010000<=fn<0x602b5000:targets.add(fn)
    for fn in targets:
        end=theme.function_end(original,fn)
        assert data[fn-fw.BIAS:end-fw.BIAS]==original[fn-fw.BIAS:end-fw.BIAS],hex(fn)
    return cases
