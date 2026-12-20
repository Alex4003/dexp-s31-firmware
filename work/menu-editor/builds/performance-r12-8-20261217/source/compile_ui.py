"""Reproduce the two existing modules before building the catalogue revision."""
import json
from module import build
from native_sleep import HERE, fw
from customization_firmware import fnv

PREV = HERE.parent/'dexp-library-r12-7'


def sources():
    return {p.name: fw.digest(p.read_bytes()) for p in sorted(HERE.glob('*.c')) +
            [HERE/'module.py', HERE/'compile_ui.py', HERE.parent/'toolchain/ziglang/zig.exe']}


def compile_one(v):
    old = json.loads((PREV/(v+'.json')).read_text(encoding='utf8'))
    payload, ref = build(old['api'], v, reference=True)
    assert payload == (PREV/(v+'-SLEEP.BIN')).read_bytes()
    assert fw.digest(payload) == old['module']['sha256']
    for k in ('exports','bridges','relocations','relocation_offset','api','size'):
        assert ref[k] == old['module'][k], k
    data, meta = build(old['api'], v)
    assert meta['bridges'] == ref['bridges'] and meta['api'] == ref['api']
    assert meta['exports']['paint_choice'] == ref['exports']['paint_choice']
    assert (len(data)+4095)//4096 == (len(payload)+4095)//4096
    meta.update(sha256=fw.digest(data), fnv=fnv(data))
    (HERE/(v+'-SLEEP.BIN')).write_bytes(data)
    (HERE/(v+'-ui.json')).write_text(json.dumps(meta,indent=2)+'\n',encoding='utf8')
    print(v, len(payload), '->', len(data), meta['sha256'], flush=True)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    signature = sources()
    for v in fw.VARIANTS:
        compile_one(v)
    assert sources() == signature
    (HERE/'compiled.json').write_text(json.dumps(signature,indent=2)+'\n',encoding='utf8')
