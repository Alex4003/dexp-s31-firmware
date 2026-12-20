"""R9.1: fix only R9's menu paint; retain the hardware-confirmed sleep logic."""
from pathlib import Path
import json,struct,sys
HERE=Path(__file__).resolve().parent
EDITOR=HERE.parent/'menu-editor'
sys.path.insert(0,str(EDITOR))
import firmware as fw
import minimal_theme as mt
from native_patch import Asm,BIAS,u32,need,literal,target
from options_firmware import branch
from customization_firmware import match
from external_screens import fragmented

BASE_DIR=EDITOR/'builds/sleep-only-r9-20261204'
BASE_HASH='c054a5c1b14f8a6353caf653f8d51d57781f1ba554fe9aa53451013354e5e918'
NAME='sleep-only-r9-1-20261204'
ROOT=0x2781;CHOICE=0x6a20
NORMAL=26;SELECTED=29;LEFT=48;FRAME_X=32;FIRST_Y=112;PITCH=96

def label(api,black,white):
    # r3 bit0: UTF16 vs SID. bit1: selected row. Headers keep white text.
    # R6.1 Options text: x=48, normal=26, selected=29. Native draw primitives
    # receive the real left coordinate; no centered-width shim is involved.
    a=Asm();a.push(0x4010);a.sub(13,13,16);a.mr(12,3)
    a.store(1,13);a.mov(1,NORMAL);a.e(0xe31c0002);a.mov(1,SELECTED,cond=1);a.store(1,13,4)
    a.l(1,black);a.l(4,white);a.cmp(2,8);a.mr(1,4,cond=0);a.store(1,13,8)
    a.mov(1,0);a.store(1,13,12);a.mov(1,LEFT);a.mov(1,24,cond=0);a.l(3,650)
    a.e(0xe31c0001);a.b('utf',cond=1);a.call(api['sid_draw']);a.b('done')
    a.mark('utf');a.call(api['utf_draw'])
    a.mark('done');a.add(13,13,16);a.pop(0x8010);return a

def paint(api,old,title,stock,disk,error,table,count,draw):
    a=Asm();a.half(12,0,0x28);a.l(3,ROOT);a.cr(12,3);a.b('ours',cond=0)
    a.l(3,CHOICE);a.cr(12,3);a.b(old,cond=1)
    a.mark('ours');a.push(0x41f0);a.sub(13,13,8);a.mr(4,0);a.mr(5,12);a.load(6,4,0x18)
    a.mov(1,4);a.call(api['clear'])  # native update-mode setter, NOT a fill
    # Native fill(NULL,255) writes every framebuffer pixel and expands its
    # dirty rectangle. It runs on every repaint, before header, frame or text.
    a.mov(0,0);a.mov(1,255);a.call(api['fill'])
    a.mov(0,0);a.mov(1,0);a.l(2,0xb1bf);a.mov(3,0);a.call(api['bitmap'])
    a.mr(0,4);a.l(1,title);a.l(12,ROOT);a.cr(5,12);a.mov(1,0xa000,cond=0);a.add(1,1,0x31,cond=0)
    a.mov(2,8);a.mov(3,1);a.mov(3,0,cond=0);a.call(draw)
    a.mov(7,0);a.mov(8,count+1);a.l(0,ROOT);a.cr(5,0);a.mov(8,2,cond=1)
    a.mark('row');a.mov(0,PITCH);a.e(0xe0020097);a.add(2,2,FIRST_Y);a.half(0,6,0x24);a.cr(7,0);a.b('no_frame',cond=1)
    a.mov(0,FRAME_X);a.sub(1,2,14);a.l(2,0xb0c6);a.mov(3,0);a.call(api['bitmap'])
    a.mark('no_frame');a.l(0,ROOT);a.cr(5,0);a.b('choice',cond=1)
    a.cmp(7,count);a.l(1,title);a.mov(3,1);a.b('text',cond=0)
    a.l(0,table);a.e(0xe0871087,0xe0800101);a.load(1,0,4);a.mov(3,0);a.b('text')
    a.mark('choice');a.cmp(7,0);a.l(1,stock);a.l(0,disk);a.mr(1,0,cond=1);a.mov(3,1)
    a.mark('text');a.half(0,6,0x24);a.cr(7,0);a.e(0x03833002)
    a.mov(0,PITCH);a.e(0xe0020097);a.add(2,2,FIRST_Y);a.mr(0,4);a.call(draw)
    a.add(7,7,1);a.cr(7,8);a.b('row',cond=3)
    a.l(0,CHOICE);a.cr(5,0);a.b('done',cond=1);a.load(0,6,0x44);a.cmp(0,0);a.b('done',cond=0)
    a.mr(0,4);a.l(1,error);a.l(2,900);a.mov(3,1);a.call(draw)
    a.mark('done');a.mov(0,0);a.sh(0,4,0x2a);a.mov(0,1);a.add(13,13,8);a.pop(0x81f0)
    return a

def patch(raw,variant,meta):
    data=bytearray(raw);m=json.loads(json.dumps(meta))
    released=[x for x in m['allocations'] if x['name'].startswith(('sleep paint fragment','sleep label fragment'))]
    kept=[x for x in m['allocations'] if x not in released]
    spans=[tuple(x) for x in m['reserves']]
    for allocation in kept:
        lo,hi=allocation['address'],allocation['address']+allocation['size'];free=[]
        for a,b in spans:
            if hi<=a or lo>=b:free.append((a,b))
            else:
                if a<lo:free.append((a,lo))
                if hi<b:free.append((hi,b))
        spans=free
    pool=mt.CodePool.__new__(mt.CodePool);pool.data=data;pool.spans=[list(s) for s in spans];pool.allocations=[]
    prior=fw.resource_file(variant+'/BASE.RKW');api=m['api']
    plan=json.loads((HERE.parent/'dexp-repair-r8/stable'/(variant+'.json')).read_text())
    for key in ('fill','sid_draw','utf_draw'):api[key]=plan['reader']['api'][key]
    black=next(x['address'] for x in plan['allocations'] if x['name']=='theme black text')
    white=next(x['address'] for x in plan['allocations'] if x['name']=='theme white text')
    draw=fragmented(pool,label(api,black,white),'sleep label')
    text=m['strings'];painted=fragmented(pool,paint(api,m['oldpaint'],text['title'],text['stock'],text['disk'],text['error'],m['table'],m['count'],draw),'sleep paint')
    entry=m['hooks'][0]['address'];before=u32(data,entry);after=branch(entry,painted);struct.pack_into('<I',data,entry-BIAS,after)
    struct.pack_into('<I',data,len(data)-8,fw.crc(data[0x41ac:-8]));struct.pack_into('<I',data,len(data)-4,fw.crc(data[:-4]));need(fw.check_crc(data),'Bad BASE CRC')
    m.update(base_sha256=fw.digest(raw),output_sha256=fw.digest(data),allocations=kept+pool.allocations,paint=painted,draw=draw,
             paint_fix_hooks=[{'address':entry,'before':before,'after':after,'adapter':painted}],paint_fix_allocations=pool.allocations,released_paint=released,
             code_bytes=sum(x['size'] for x in kept+pool.allocations),free_bytes=sum(b-a for a,b in pool.spans),
             native_full_fill=True,normal_font=NORMAL,selected_font=SELECTED,text_left=LEFT,frame_x=FRAME_X,first_y=FIRST_Y,pitch=PITCH,unchanged_sleep_logic=True)
    m['hooks'][0].update(after=after,adapter=painted)
    return bytes(data),m

def prepare():
    manifest=json.loads((BASE_DIR/'manifest.json').read_text(encoding='utf-8'));image=(BASE_DIR/manifest['image_filename']).read_bytes();need(fw.digest(image)==BASE_HASH,'R9 hash mismatch')
    vol=fw.Fat16(memoryview(image)[fw.VOLUME:-32]);entries=vol.files()
    for v in fw.VARIANTS:
        _,chain,size=entries[v+'/BASE.RKW'];raw=vol.read(chain,size);meta=json.loads((BASE_DIR/(v+'.json')).read_text())
        result,m=patch(raw,v,meta);(HERE/(v+'.rkw')).write_bytes(result);(HERE/(v+'.json')).write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding='utf-8')
        print(v,m['code_bytes'],'bytes;',m['free_bytes'],'free;',fw.digest(result),flush=True)
if __name__=='__main__':prepare()
