"""Read-only inspection of Arial files in the named source IMG and unpacked FONT."""
from io import BytesIO
from pathlib import Path
import hashlib
import json
import struct
import sys
from PIL import ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'work/menu-editor'))
import firmware as fw

source = ROOT / 'FW_L31&amp;amp;S31_xcd_v21.06.02'
image = (source / 'Dexp_S31_xcd_v21.06.02.img').read_bytes()
image_hash = hashlib.sha256(image).hexdigest()
volume = fw.Fat16(memoryview(image)[fw.VOLUME:-32])
entries = volume.files()
result = {'image_sha256': image_hash, 'editor_baseline_sha256': fw.BASELINE_HASH,
          'image_matches_editor_baseline': image_hash == fw.BASELINE_HASH, 'files': []}
for filename in ['arial.TTF', 'arialbd.TTF', 'ariali.TTF', 'arialbi.TTF']:
    unpacked = (source / 'firmware/FONT' / filename).read_bytes()
    _, chain, size = entries['FONT/' + filename.upper()]
    raw = volume.read(chain, size)
    assert raw[:4] == b'\x00\x01\x00\x00', (filename, raw[:4])
    count = struct.unpack_from('>H', raw, 4)[0]
    tables = {}
    for i in range(count):
        tag, checksum, offset, length = struct.unpack_from('>4sIII', raw, 12+i*16)
        assert offset+length <= len(raw)
        tables[tag.decode('ascii')] = (offset, length)
    face = ImageFont.truetype(BytesIO(raw), 24)
    family, subfamily = face.getname()
    head = tables['head'][0]
    os2 = tables['OS/2'][0]
    item = {
        'filename': filename, 'size': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(),
        'matches_unpacked_font': raw == unpacked, 'sfnt_signature': raw[:4].hex(),
        'unpacked_sha256': hashlib.sha256(unpacked).hexdigest(),
        'is_collection_ttcf': raw[:4] == b'ttcf',
        'has_fvar': 'fvar' in tables, 'has_gvar': 'gvar' in tables,
        'family': family, 'subfamily': subfamily,
        'weight_class': struct.unpack_from('>H', raw, os2+4)[0],
        'mac_style': struct.unpack_from('>H', raw, head+44)[0],
        'table_tags': sorted(tables),
    }
    assert not item['has_fvar'] and not item['is_collection_ttcf']
    result['files'].append(item)
assert [item['mac_style'] for item in result['files']] == [0, 1, 2, 3]
result['conclusion'] = 'Four distinct static Arial TTF files, one face per file. Whole-image identity and unpacked-file matches are recorded separately.'
(HERE / 'arial-files-evidence.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(result, ensure_ascii=False, indent=2))
