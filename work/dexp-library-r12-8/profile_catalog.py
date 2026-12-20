"""Use the released loaders and identical small/medium caches on R12.7 and R12.8."""
import json
import struct
from test_fast_catalog import HERE, fw, start, measure, rows
from customization_firmware import fnv

PREV=HERE.parent/'dexp-library-r12-7'


def fixture(n, names):
    pool=bytearray(4)
    records=bytearray()
    def put(data):
        i=len(pool)
        pool.extend(data)
        pool.extend(bytes(-len(pool)%4))
        return i
    def text(s):
        return put((s+'\0').encode('utf-16le'))
    authors=[put(struct.pack('<I',text('Автор %03d'%i))) for i in range(names)]
    genres=[put(struct.pack('<I',text('Жанр %02d'%i))) for i in range(10)]
    for i in range(n):
        records.extend(struct.pack('<8I',text(r'D:\Books\%04d.fb2'%i),
                                   text('Книга %04d'%i),authors[i%names],1,
                                   genres[i%10],1,0,0))
    payload=records+pool
    return struct.pack('<8I',0x31425443,1,7,n,len(pool),fnv(payload),32,0)+payload


def group(v, folder, cache, n, names):
    h, root=start(v,cache,folder)
    assert h.model()['count']==n
    out={}
    for key,k,length in [('authors',1,names),('genres',2,10)]:
        win,cost=measure(h,lambda:h.choose(root,k))
        data=rows(h,win)
        assert len(data)==20*length
        assert sum(r[3] for r in struct.iter_unpack('<5I',data))==n
        out[key]=dict(rows_sha256=fw.digest(data),**cost)
        h.call('key',win,6,0)
    h.cleanup()
    return out


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    report={'scope':'ARM slots in the relocated module while opening Authors or Genres from a loaded synthetic cache. No E Ink or disk timing.',
            'variants':{}}
    for v in fw.VARIANTS:
        cases=[]
        for n,names in [(20,20),(100,100),(500,100),(500,500),(1000,100)]:
            data=fixture(n,names)
            a,b=[group(v,folder,data,n,names) for folder in (PREV,HERE)]
            ratios={}
            for key in a:
                assert a[key]['rows_sha256']==b[key]['rows_sha256']
                ratios[key]=round(a[key]['module_arm_slots']/b[key]['module_arm_slots'],4)
            cases.append(dict(books=n,authors=names,genres=10,before=a,after=b,ratios=ratios))
            print(v,n,names,ratios,flush=True)
        report['variants'][v]=dict(cases=cases,files={p:fw.digest((HERE/(v+p)).read_bytes())
                                                      for p in ('.rkw','-SLEEP.BIN')})
    (HERE/'profile.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
