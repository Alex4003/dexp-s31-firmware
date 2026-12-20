"""Compile/link optional variant-bound ARM926 UI/reading settings module."""
from io import BytesIO
from pathlib import Path
import json,os,struct,subprocess,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'toolchain'))
from elftools.elf.elffile import ELFFile
from elftools.elf.relocation import RelocationSection

def build(api,variant,reference=False):
    source=HERE.parent/'dexp-library-r12-4' if reference else HERE
    folder=HERE/(('reference-' if reference else '')+variant);folder.mkdir(exist_ok=True)
    (folder/'api.h').write_text('\n'.join('#define API_'+name+' '+hex(value) for name,value in api.items())+'\n',encoding='ascii')
    obj=folder/'picker.o';env=dict(os.environ,ZIG_GLOBAL_CACHE_DIR=str(HERE/'cache-global'),ZIG_LOCAL_CACHE_DIR=str(HERE/'cache-local'))
    command=[str(HERE.parent/'toolchain/ziglang/zig.exe'),'cc','-target','arm-freestanding-eabi','-mcpu=arm926ej_s','-marm','-Oz','-ffreestanding','-fno-builtin','-fno-stack-protector','-fno-unwind-tables','-fno-asynchronous-unwind-tables','-I',str(folder),'-c',str(HERE/'picker.c'),'-o',str(obj)]
    command[command.index('-c')+1]=str(source/'picker.c')
    result=subprocess.run(command,env=env,capture_output=True,text=True);(folder/'compile.log').write_text(result.stdout+result.stderr,encoding='utf-8')
    if result.returncode:raise RuntimeError(result.stderr)
    elf=ELFFile(BytesIO(obj.read_bytes()));image=bytearray(160);bases={};relocations=[];sections=list(elf.iter_sections());symbols=elf.get_section_by_name('.symtab')
    for i,s in enumerate(sections):
        if not s['sh_flags']&2 or s.name.startswith('.ARM.exidx'):continue
        image.extend(bytes((-len(image))%max(4,s['sh_addralign'])));bases[i]=len(image)
        image.extend(bytes(s['sh_size']) if s['sh_type']=='SHT_NOBITS' else s.data())
    def address(symbol):
        idx=symbol['st_shndx'];assert isinstance(idx,int) and idx in bases,('unresolved',symbol.name)
        return bases[idx]+symbol['st_value']
    for s in sections:
        if not isinstance(s,RelocationSection) or s['sh_info'] not in bases:continue
        tab=elf.get_section(s['sh_link'])
        for r in s.iter_relocations():
            at=bases[s['sh_info']]+r['r_offset'];kind=r['r_info_type'];w=struct.unpack_from('<I',image,at)[0]
            if kind==40:continue
            to=address(tab.get_symbol(r['r_info_sym']))
            if kind==2:struct.pack_into('<I',image,at,(to+w)&0xffffffff);relocations.append(at)
            elif kind in (28,29):
                off=w&0xffffff;off-=1<<24 if off&(1<<23) else 0;disp=to+off*4-at;assert disp%4==0 and -(1<<25)<=disp<(1<<25)
                struct.pack_into('<I',image,at,(w&0xff000000)|((disp//4)&0xffffff))
            elif kind==3:struct.pack_into('<I',image,at,(to+w-at)&0xffffffff)
            else:raise ValueError(('relocation',kind))
    exports={s.name:address(s) for s in symbols.iter_symbols() if s.name and isinstance(s['st_shndx'],int) and s['st_shndx'] in bases}
    bridges={}
    for slot,name in enumerate(('poweroff_create','poweroff_paint','poweroff_destroy','poweroff_resource','choice_enter','open_fonts','mode_write','ui_font_load','ui_ready','open_customization','reading_descriptor','absolute_font_join','reading_label','battery_paint','reading_ft_new','reading_ft_destroy','css_style','list_pages','light_paint','search_paint','storage_open','list_header_sid','render_font_update','render_glyph','render_reader_aa','render_reader_weight','render_reader_command','render_font_glyph'),8):
        at=slot*4;to=exports[name];struct.pack_into('<I',image,at,0xea000000|(((to-at-8)//4)&0xffffff));bridges[name]=at
    image.extend(bytes((-len(image))%4));reloc_at=len(image);image.extend(struct.pack('<%dI'%len(relocations),*relocations))
    at=144;to=exports['catalog_open'];struct.pack_into('<I',image,at,0xea000000|(((to-at-8)//4)&0xffffff));bridges['catalog_open']=at
    at=148;to=exports['catalog_usb'];struct.pack_into('<I',image,at,0xea000000|(((to-at-8)//4)&0xffffff));bridges['catalog_usb']=at
    struct.pack_into('<8I',image,0,0x32504c53,1 if variant=='SYSTEM' else 2,len(image),reloc_at,len(relocations),exports['open_picker'],1,0)
    return bytes(image),{'exports':exports,'bridges':bridges,'relocations':relocations,'relocation_offset':reloc_at,'size':len(image),'api':api,'command':command}
