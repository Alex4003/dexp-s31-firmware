"""Measure cat_rows on the compiled R12.5 code vs an in-memory ARM experiment.
No firmware is produced. Run from the project root using python -B -X utf8.
"""
from pathlib import Path
import json,sys,struct,hashlib,shutil,tempfile
HERE=Path(__file__).resolve().parent
WORK=HERE.parents[1]
TOOLS=WORK/'toolchain'
SOURCES=WORK/'dexp-library-r12-4'
FIRMWARE=WORK/'dexp-library-r12-5'
sys.path[:0]=[str(FIRMWARE),str(TOOLS)]
from test_catalog_stress import LargeH,index
from test_catalog import fw,WIN
from unicorn import UC_HOOK_BLOCK
from customization_firmware import fnv

def groups(src):
    # Direct mapped hot row index, collisions naturally go to existing sort.
    # A pointer match is sufficient due to interning. Unequal offsets can
    # still compare equal: combine complete counts in the final pass.
    changes=[
        ('    U32 pre=len(v->prefix);for(U32 i=0;i<m->n;i++){CatBook*b=m->b+i;U32 type=0,off=b->title,n=len(cat_str(m,off)),value=i;',
         '''    U32*hot=0;
    if(v->kind==2||v->kind==3){
        hot=ALLOC(1024*4);
        if(hot)F(cat_memclear,void(*)(void*,U32))(hot,1024*4);
    }
    U32 pre=len(v->prefix);for(U32 i=0;i<m->n;i++){CatBook*b=m->b+i;U32 type=0,off=b->title,n=0,value=i;'''),
        ('off=count?tags[j]:0;n=count?len(cat_str(m,off)):0;U32 rank=1;',
        '''off=count?tags[j]:0;
                if(hot){
                    U32 slot=(off*2654435761u)>>22;
                    U32 cached=hot[slot];
                    if(cached&&v->rows[cached-1].off==off){v->rows[cached-1].count++;continue;}
                    hot[slot]=v->count+1;
                }
                n=count?len(cat_str(m,off)):0;U32 rank=1;'''),
        ('        if(v->kind==4){const U16*p=cat_str(m,b->path);', '        n=len(cat_str(m,off));\n        if(v->kind==4){const U16*p=cat_str(m,b->path);'),
        ('    }cat_sort(v->rows,v->count);','    }if(hot)FREE(hot);cat_sort(v->rows,v->count);'),
        ('v->rows[k-1].count++;continue;', 'v->rows[k-1].count+=r->count;continue;')]
    for a,b in changes:
        assert src.count(a)==1,a
        src=src.replace(a,b)
    return src

def compile_arm(folder,v,patch):
    # A copy of the exact R12.4 module compiler, with the original toolchain
    # path and temporary, private object/cache paths. Verify baseline binary.
    src=(SOURCES/'module.py').read_text('utf8')
    env={'__file__':str(folder/'module.py'),'TOOLS':TOOLS}
    exec(compile(src.replace("HERE.parent/'toolchain'",'TOOLS').replace("HERE.parent/'toolchain/","TOOLS/'"),str(SOURCES/'module.py'),'exec'),env)
    for path in SOURCES.glob('*.c'):
        shutil.copyfile(path,folder/path.name)
    source=(folder/'catalog.c').read_text('utf8')
    assert source==(FIRMWARE/'catalog.c').read_text('utf8')
    api=json.loads((FIRMWARE/(v+'.json')).read_text('utf8'))['api']
    old,meta=env['build'](api,v)
    assert old==(FIRMWARE/(v+'-SLEEP.BIN')).read_bytes()
    (folder/'catalog.c').write_text(patch(source),'utf8')
    new,meta=env['build'](api,v)
    return new,meta

def start(v,experiment=None,cache=None):
    vm=LargeH(v)
    vm.put_module()
    if cache:
        vm.fs['D:\\.DEXP-LIBRARY\\CAT0.BIN']=cache
    if experiment:
        # Only the emulator's in-memory loader sees the experimental module.
        b,meta=experiment
        vm.fs['C:\\'+v+'\\SLEEP.BIN']=b
        loader=next(x for x in vm.m['allocations'] if x['name']=='screens explicit load fragment 0')
        at=loader['address']+240
        for offset,value in [(0,len(b)),(4,len(b)),(12,len(b)),(20,fnv(b)),(24,meta['relocation_offset']),(28,len(meta['relocations']))]:
            vm.wr(at+offset,value)
        vm.m['module']=meta
    vm.call(vm.m['module_loader'])
    root=vm.call(vm.m['catalog']['entry'],WIN)
    assert vm.rd(vm.m['module_cache'])
    return vm,root

def run(vm,f):
    # A basic block size is instruction slots, not cycles or physical time.
    stats={'module_arm_slots':0,'comparator_entries':0}
    cmp=vm.export('cat_row_cmp')
    def hook(uc,pc,size,user):
        stats['module_arm_slots']+=size//4
        if pc==cmp:stats['comparator_entries']+=1
    base=vm.rd(vm.m['module_cache'])
    h=vm.u.hook_add(UC_HOOK_BLOCK,hook,begin=base,end=base+vm.m['module']['size']-1)
    try: result=f()
    finally:vm.u.hook_del(h)
    return result,stats

def bench(v,experiment,cache):
    vm,root=start(v,experiment,cache)
    assert vm.model()['count']==10000
    result={}
    for i,name,n in ((1,'authors',100),(2,'genres',4)):
        w,stats=run(vm,lambda:vm.choose(root,i))
        rows=vm.rd(w+24)
        count=vm.rd(rows+0x90)
        assert count==n,(name,count)
        raw=bytes(vm.u.mem_read(vm.rd(rows+0x9c),20*count))
        assert sum(struct.unpack_from('<I',raw,j*20+12)[0] for j in range(count))==10000
        stats.update(rows=count,rows_sha256=fw.digest(raw))
        result[name]=stats
        print(v,'prototype' if experiment else 'published',name,stats,flush=True)
        vm.call('key',w,6,0)
    vm.cleanup()
    return result

def main():
    cache=index()
    out={'books':10000,'cache_bytes':len(cache),'hardware_tested':False,
        'scope':'ARM instruction slots in executed blocks of the relocated module, from selection through window creation. Does not include rendering, I/O or native external procedures.',
        'variants':{}}
    with tempfile.TemporaryDirectory(dir=HERE) as folder:
        for v in fw.VARIANTS:
            exp=compile_arm(Path(folder),v,groups)
            base=bench(v,None,cache)
            fast=bench(v,exp,cache)
            ratios={}
            for name in base:
                assert base[name]['rows_sha256']==fast[name]['rows_sha256']
                ratios[name]=round(base[name]['module_arm_slots']/fast[name]['module_arm_slots'],2)
            out['variants'][v]={'module_sha256':fw.digest((FIRMWARE/(v+'-SLEEP.BIN')).read_bytes()),'prototype_sha256':fw.digest(exp[0]),'base':base,'experiment':fast,'slot_ratios':ratios}
    (HERE/'grouping.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf8')
    print(ratios)

if __name__=='__main__':main()
