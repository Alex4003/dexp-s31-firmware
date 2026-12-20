"""Verify R12.8 preview, test provenance, costs and hashes for packaging."""
from io import BytesIO
import sys
from PIL import Image, ImageDraw, ImageFont
from build import HERE, PREV, VARIANTS, base, contents, read, write, fw, stamp
import regress


def picture():
    sys.path[1:1]=[str(PREV),str(regress.OLD)]
    from test_info_screen import render
    from test_storage import Storage, PHOTO, expected
    _,_,get=contents(base())
    old=get(stamp.PATH)
    bmp=bytearray(old)
    change=stamp.apply(bmp)
    assert change['version']=="21'06'02 - R12.8" and change['changed_pixels']==92
    off,size=fw.bitmap_record(bmp,stamp.RECORD)
    assert bmp[:off+14]==old[:off+14] and bmp[off+size:]==old[off+size:]
    panel=Image.frombytes('L',(560,456),bytes(bmp[off+14:off+size]))
    restored=panel.copy()
    before=Image.frombytes('L',panel.size,old[off+14:off+size])
    restored.paste(before.crop(stamp.RECT),stamp.RECT)
    assert restored.tobytes()==before.tobytes()
    font=ImageFont.truetype(str(stamp.FONT),16)
    row=Image.new('L',(256,16),255)
    draw=ImageDraw.Draw(row)
    for i,c in enumerate('21.06.02'):
        draw.text((i*16,0),c,font=font,fill=0,anchor='lt')
    draw.text((128,0),stamp.SUFFIX,font=font,fill=0,anchor='lt')
    assert panel.crop((24,108,280,124)).tobytes()==row.tobytes()
    ttf=get('FONT/UIFONT.TTF')
    renders=[]
    for v in VARIANTS:
        raw=(HERE/(v+'.rkw')).read_bytes()
        screen=render(raw,Storage(raw,v).run(PHOTO))
        assert not screen['extra_exit']
        assert [c['text'] for c in screen['values']]==list(expected(PHOTO[0])+expected(None))
        img=panel.copy()
        draw=ImageDraw.Draw(img)
        left,top,_,_=screen['panel']
        for c in screen['calls']:
            x,y=c['x']-left,c['y']-top
            f=ImageFont.truetype(BytesIO(ttf),c['size'])
            a,b,r,d=draw.textbbox((0,0),c['text'],font=f)
            assert c['spacing']==0 and r-a<=c['width'] and x+r<=img.width and y+d-b<=img.height
            style=bytes.fromhex(c['style'])
            draw.text((x,y-b),c['text'],font=f,fill=style[1] if c['y']>top+50 else 255)
        renders.append(img)
    assert renders[0].tobytes()==renders[1].tobytes()
    renders[0].save(HERE/'preview.png')
    return fw.digest(bmp)


def checks(info):
    files={v:info['files'][v+'/BASE.RKW']['sha256'] for v in VARIANTS}
    ui={v:info['files'][v+'/SLEEP.BIN']['sha256'] for v in VARIANTS}
    hashes=regress.inputs()
    runs=read(HERE/'regress.json')
    assert set(runs)==set(regress.JOBS)
    for name,r in runs.items():
        src=(PREV if name in ('info_screen','storage') else regress.OLD)/(
            'regression.py' if name=='regression' else 'test_'+name+'.py')
        assert r['passed'] and r['inputs']==hashes and (name=='regression' or r['methods']>0), name
        runner='suite.py' if name=='continuous' else 'regress.py'
        assert r['runner']==regress.signature(HERE/runner) and r['source']==regress.signature(src)
        assert r['log']==regress.signature(HERE/(name+'-tests.log'))
    cat=read(HERE/'fast-catalog-verification.json')
    font=read(HERE/'glyph-verification.json')
    for r in (cat,font):
        assert r['passed'] and r['methods']==5 and r['files']==files
    assert cat['modules']==ui
    layout=read(HERE/'regressions.json')
    profile=read(HERE/'profile.json')['variants']
    clock=read(HERE/'clock.json')
    f_before=read(regress.OLD/'adaptive-verification.json')['observations']
    for v in VARIANTS:
        assert profile[v]['files']=={'.rkw':files[v],'-SLEEP.BIN':ui[v]}
        assert len(profile[v]['cases'])==5
        assert layout[v]['base_sha256']==files[v]
        assert font['results'][v]['matched_output_pairs']==754
        assert clock[v]['sites']['loaded_sha256']==files[v]
        assert clock[v]['frames']==f_before[v]['frames']
        assert hashes[v+'.rkw']==files[v] and hashes[v+'-SLEEP.BIN']==ui[v]
        assert (HERE/(v+'-SLEEP.BIN')).read_bytes().count('Библиотека\0'.encode('utf-16le'))>=1
    legacy=sum(layout[v]['arm_cases'] for v in VARIANTS)
    assert legacy==2148
    code=[*HERE.glob('*.py'),*HERE.glob('*.c')]
    reports=['regress.json','regressions.json','clock.json','compiled.json','profile.json','fb2-schema-codes.txt',
             'fast-catalog-verification.json','glyph-verification.json','preview.png']
    return dict(passed=True,hardware_tested=False,files=files,modules=ui,
                image_sha256=info['output_sha256'],bitmap=info['files'][stamp.PATH]['sha256'],
                test_methods=sum(r['methods'] for r in runs.values())+10,
                legacy_layout_cases=legacy,regression_suites=len(runs),
                sources={p.name:regress.signature(p) for p in sorted(code)},
                reports={name:regress.signature(HERE/name) for name in reports})


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    digest=picture()
    print('Preview checked, bitmap',digest,flush=True)
    if '--preview' not in sys.argv:
        from build import assemble
        image, info=assemble()
        report=checks(info)
        assert digest==report['bitmap']
        write(HERE/'checks.json',report)
        print(report['test_methods'],'tests and',report['legacy_layout_cases'],'layout cases OK')
