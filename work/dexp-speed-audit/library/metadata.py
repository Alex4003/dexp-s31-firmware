"""FB2 metadata probe. See grouping.py for original compiler and ARM harness."""
from grouping import *
from test_catalog import fb2

def prefix(src):
    # Benchmark a small prefix and retry with the full original prefix when
    # the XML is incomplete or malformed. Keep the existing .info behaviour.
    a='static void cat_read_meta(const U16*path,CatMeta*m,int card){'
    b='U32 limit=card?32768:131072;'
    c='s[k]=0;cat_xml(m,s,k,card);FREE(s);FREE(b);\n}'
    assert all(src.count(x)==1 for x in (a,b,c))
    src=src.replace(a,'static void cat_read_chunk(const U16*path,CatMeta*m,int card,U32 limit){').replace(b,'')
    src=src.replace(c,'''s[k]=0;cat_xml(m,s,k,card);FREE(s);FREE(b);
    if(!card&&limit==4096&&n==limit&&m->warning){
        zero(m,sizeof(*m));cat_read_chunk(path,m,0,131072);
    }
}
__attribute__((noinline)) void cat_read_meta(const U16*path,CatMeta*m,int card){
    cat_read_chunk(path,m,card,card?32768:4096);
}''')
    return src

def bench(v,exp):
    reads=[]
    original=LargeH.hook
    def watch(self,uc,pc,size,user):
        if pc==self.api['read']:reads.append(self.r(2))
        return original(self,uc,pc,size,user)
    LargeH.hook=watch
    try:vm,root=start(v,exp)
    finally:LargeH.hook=original
    # Invoke the same three-argument function in both variants.
    path='D:\\Books\\fixture.fb2'
    p=vm.alloc(512)
    vm.u.mem_write(p,(path+'\0').encode('utf-16le'))
    meta_size=160*2+16*(96+64)*2+12
    dst=vm.alloc(meta_size)
    results={}
    address=vm.export('cat_read_meta')
    for scenario,enc,pad in [('short','utf-8',0),('late','utf-8',5000),('cp1251','windows-1251',0),('utf16','utf-16',0),('russian','utf-8',0)]:
        raw=fb2(encoding=enc,extra='<annotation>'+'x'*pad+'</annotation>')
        # Prefix within a complete well-formed file padded with spaces.
        if scenario=='russian':
            head,tail=raw.split(b'<body>')
            head+=b'<body><section>'
            head+=b' '*((-len(head))%128)
            line='<p>Далеко за рекой шумели деревья и теплел закат.</p>'.encode('utf-8')
            raw=head+line.ljust(128)*1030+b'</section>'+tail
        else:
            raw+=(' '*132000).encode('utf-16-le' if enc=='utf-16' else enc)
        vm.fs[path]=raw
        vm.u.mem_write(dst,bytes(meta_size))
        reads=[]
        _,stats=run(vm,lambda:vm.call(address,p,dst,0))
        assert reads==([4096,131072] if scenario=='late' else [4096]) if exp else reads==[131072]
        stats.pop('comparator_entries')
        stats.update(result_sha256=fw.digest(bytes(vm.u.mem_read(dst,meta_size))),read_requests=reads)
        assert vm.text(dst)=='Книга' and vm.text(dst+320)=='Лем' and vm.rd(dst+meta_size-4)==0,stats
        print(v,scenario,'experiment' if exp else 'published',stats,flush=True)
        results[scenario]=stats
    for ptr in (p,dst): vm.call(vm.api['free'],ptr)
    vm.cleanup()
    return results

def main():
    report={'scope':'One synthetic FB2 over 128 KiB per test, title-info entirely within the first 4 KiB except in the late case. ARM block slots of decoder and XML parsing. File transport and GUI replaced by fixtures.',
            'hardware_tested':False,'variants':{}}
    with tempfile.TemporaryDirectory(dir=HERE) as folder:
        for v in fw.VARIANTS:
            exp=compile_arm(Path(folder),v,prefix)
            base=bench(v,None)
            fast=bench(v,exp)
            ratios={}
            for name in base:
                assert base[name]['result_sha256']==fast[name]['result_sha256']
                ratios[name]=round(base[name]['module_arm_slots']/fast[name]['module_arm_slots'],2)
            report['variants'][v]={'module_sha256':fw.digest((FIRMWARE/(v+'-SLEEP.BIN')).read_bytes()),'prototype_sha256':fw.digest(exp[0]),'base':base,'experiment':fast,'slot_ratios':ratios}
    (HERE/'metadata.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print(ratios)
if __name__=='__main__':main()
