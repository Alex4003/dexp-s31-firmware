"""Verify the assembled dialog at the ARM renderer boundary and draw a preview."""
from io import BytesIO, StringIO
import unittest
from PIL import Image, ImageDraw, ImageFont
from build import HERE, PREVIOUS, EXPECTED, base, contents, read, write, fw, stamp
from information import BIAS
from test_info_screen import InfoScreen, render
from test_storage import Quantities, Storage, PHOTO, expected
from regress import TESTS, digest


def check_module(v,original):
    new=(HERE/(v+'.rkw')).read_bytes()
    assert fw.digest(original)==EXPECTED[v] and fw.check_crc(new)
    k=-12 if v=='SYSTEM00' else 0
    spans=[(0x60022964,4),(0x60024cfc,4),(0x60024d14,152),(0x60024db0,4),
           (0x60024e08,136),(0x60024eec,4),(0x60024f04,24),(0x60024f94,18),
           (0x60024fa8,8),(0x60024fc0,16),(0x60025014,4),(0x6002506c,20)]
    for desc in (0x6002ae3c,0x6002a800,0x6002a840,0x6002a880):
        spans.extend([(desc+8,2),(desc+40,2)])
    copy=bytearray(new)
    for start,length in spans:
        off=start+k-BIAS
        copy[off:off+length]=original[off:off+length]
    assert copy[:-8]==original[:-8]
    assert (HERE/(v+'-SLEEP.BIN')).read_bytes()==(PREVIOUS/(v+'-SLEEP.BIN')).read_bytes()
    edits=read(HERE/(v+'.json'))['release_edits']
    replay=bytearray(original)
    for e in edits:
        i=int(e['file_offset'],16)
        j=i+len(e['before'])//2
        assert replay[i:j].hex()==e['before']
        replay[i:j]=bytes.fromhex(e['bytes'])
    assert replay==new
    return new


def stamp_test(bmp):
    bm=bytearray(bmp)
    change=stamp.apply(bm)
    off,size=fw.bitmap_record(bm,stamp.RECORD)
    assert change['version']=="21'06'02 - R12.7"
    assert bm[:off+14]==bmp[:off+14] and bm[off+size:]==bmp[off+size:]
    panel=Image.frombytes('L',(560,456),bytes(bm[off+14:off+size]))
    restored=panel.copy()
    before=Image.frombytes('L',panel.size,bmp[off+14:off+size])
    restored.paste(before.crop(stamp.RECT),stamp.RECT)
    assert restored.tobytes()==before.tobytes()
    font=ImageFont.truetype(str(stamp.FONT),16)
    row=Image.new('L',(256,16),255)
    draw=ImageDraw.Draw(row)
    for i,c in enumerate('21.06.02'):
        draw.text((i*16,0),c,font=font,fill=0,anchor='lt')
    draw.text((128,0),' - R12.7',font=font,fill=0,anchor='lt')
    assert panel.crop((24,108,280,124)).tobytes()==row.tobytes()
    return panel,fw.digest(bm)


def preview(panel,screen,ttf):
    image=panel.copy()
    draw=ImageDraw.Draw(image)
    left,top,w,h=screen['panel']
    for c in screen['calls']:
        x,y=c['x']-left,c['y']-top
        f=ImageFont.truetype(BytesIO(ttf),c['size'])
        style=bytes.fromhex(c['style'])
        text=c['text']
        a,b,r,d=draw.textbbox((0,0),text,font=f)
        assert c['spacing']==0 and r-a<=c['width'] and x+r<=w and y+d-b<=h
        if c['kind']=='value':
            for value in expected((0xffffffff,0xffffffff)):
                assert f.getlength(value)<=c['width']
        draw.text((x,y-b),text,font=f,fill=style[1] if c['y']>top+50 else 255)
    return image


def run():
    assert all((HERE/(v+'.rkw')).exists() for v in EXPECTED)
    _,_,get=contents(base())
    panel,bitmap=stamp_test(get(stamp.PATH))
    font=get('FONT/UIFONT.TTF')
    assert get('RESOURCE/SID/STRINGID.BIN')==fw.resource_file('RESOURCE/SID/STRINGID.BIN')
    log=StringIO()
    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(c)
                             for c in (Quantities,InfoScreen))
    report=unittest.TextTestRunner(stream=log,verbosity=2).run(suite)
    print(log.getvalue(),flush=True)
    assert report.wasSuccessful() and report.testsRun==6 and not report.skipped
    screens={}
    previews=[]
    hashes={}
    for v in EXPECTED:
        raw=check_module(v,get(v+'/BASE.RKW'))
        hashes[v]=fw.digest(raw)
        storage=Storage(raw,v)
        screen=render(raw,storage.run(PHOTO))
        screens[v]=screen
        assert screen['extra_exit'] is False
        assert [c['text'] for c in screen['values']]==list(expected(PHOTO[0])+expected(None))
        previews.append(preview(panel,screen,font))
    assert previews[0].tobytes()==previews[1].tobytes()
    previews[0].save(HERE/'preview.png')
    tests=read(HERE/'regress.json')
    assert tests['files']==hashes and tests['tests']=={n:list(t) for n,t in TESTS.items()}
    assert tests['runner']==digest(HERE/'regress.py') and tests['log']==digest(HERE/'regress.log')
    assert all(digest(PREVIOUS/('test_'+n+'.py'))==h for n,h in tests['sources'].items())
    (HERE/'checks.log').write_bytes(log.getvalue().encode('utf8')+(HERE/'regress.log').read_bytes())
    summary=dict(passed=True,files=hashes,bitmap=bitmap,hardware_tested=False,
                 sources={p.name:digest(p) for p in HERE.glob('*.py')},
                 test_methods=report.testsRun+sum(m for _,m in TESTS.values()),
                 simulations=tests,rendered=screens,preview_sha256=digest(HERE/'preview.png'))
    write(HERE/'checks.json',summary)
    print(hashes,summary['test_methods'],'tests OK')


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    run()
