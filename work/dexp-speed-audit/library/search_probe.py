"""Exercise the distinct stock search filter with a populated synthetic vector.
Book creation, cloning, free, iteration and vector lookup run as ARM code.
No assumption is made about real I/O costs or metadata hit rate.
"""
from grouping import *
from collections import Counter
from native_patch import target

class Probe(LargeH):
    def hook(self,u,pc,size,user):
        if getattr(self,'active',False) and pc in self.watch:
            name=self.watch[pc]
            self.calls_seen[name]+=1
            if name=='book_info': return self.ret(int(self.calls_seen[name]%self.miss_period!=0))
            if name=='book_parse':return self.ret(1)
            if name=='compare':return self.ret(0)
        return super().hook(u,pc,size,user)

def bench(v,n=128):
    vm=Probe(v)
    raw=(FIRMWARE/(v+'.rkw')).read_bytes()
    delta=0 if v=='SYSTEM' else 0x244
    search=target(raw,0x600f52dc+delta)
    assert search==0x600ff794+delta
    vm.put_module()
    vm.call(vm.m['module_loader'])
    vm.watch={target(raw,site+delta):name for site,name in [
        (0x600ff8d0,'get'),(0x600ff8ec,'book_new'),(0x600ff900,'copy'),(0x600ff908,'book_info'),
        (0x600ff918,'book_parse'),(0x600ff928,'compare'),(0x600ff934,'book_free')]}
    assert all(vm.api[k]==p for p,k in vm.watch.items() if k.startswith('book_'))
    db=vm.alloc(48)
    vec=vm.alloc(12)
    slots=vm.alloc(n*4)
    path=vm.alloc(512)
    query=vm.alloc(64)
    vm.u.mem_write(query,'probe\0'.encode('utf-16le'))
    for i in range(n):
        vm.u.mem_write(path,(f'D:\\Books\\Book{i:05}.fb2\0').encode('utf-16le'))
        obj=vm.call(vm.export('cat_book'),path)
        assert obj
        vm.wr(slots+i*4,obj)
    vm.wr(vec,n)
    vm.wr(vec+4,slots)
    vm.wr(vec+8,n)
    vm.wr(db,vec)
    vm.active=True
    vm.calls_seen=Counter()
    vm.miss_period=4
    assert vm.call(search,db,query)==1
    vm.active=False
    assert all(vm.calls_seen[key]==(n//4 if key=='book_parse' else n) for key in vm.watch.values()),vm.calls_seen
    return dict(search=hex(search),calls=dict(vm.calls_seen),sites={v:hex(k) for k,v in vm.watch.items()})

if __name__=='__main__':
    out={'scope':'First nonempty query over 128 candidate books. Metadata retrieval, parsing and match result are fixtures. Every fourth card reports a miss. All comparisons report no match. No device timing or measured I/O.',
        'variants':{v:bench(v) for v in fw.VARIANTS}}
    print(out)
    (HERE/'search_probe.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf8')
