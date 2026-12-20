"""Build one device test for text and geometry across the Options screens."""
import argparse
import copy
import json
from pathlib import Path
import struct

import firmware as fw


LAYOUT = {
    'options_title_0': {'font_size': 34},
    'options_row_0': {'x': 132, 'y': 86, 'font_size': 30, 'width': 570},
    'options_row_2': {'spacing': 8, 'width': 540},
    'options_row_3': {'width': 45},
    'options_row_6': {'visible': False},
    'power_row_1': {'x': 142, 'font_size': 28, 'width': 550},
    'clock_row_0': {'y': 90, 'font_size': 29, 'width': 560},
    'shutdown_dialog_title': {'font_size': 20},
    'shutdown_choice_2': {'spacing': 6, 'font_size': 32},
    'economy_dialog_title': {'font_size': 16},
    'economy_choice_4': {'font_size': 32},
    'refresh_dialog_title': {'font_size': 16},
    'language_dialog_title': {'font_size': 36},
}

# Each tuple records the purpose, SYSTEM virtual address, and old/new ARM words.
# SYSTEM00 has the same instructions 12 bytes earlier in this part of the image.
GEOMETRY = (
    ('list_icon_y', 0x60029eb8, 0xe2800009, 0xe2800017),
    ('list_selected_marker_y', 0x60029f44, 0xe2800010, 0xe280001c),
    ('list_idle_marker_y', 0x60029f98, 0xe2800010, 0xe280001c),
    ('list_divider_y', 0x6002a038, 0xe2400005, 0xe240000c),
    ('list_focus_y', 0x60029f0c, 0xe240000c, 0xe2400018),
    ('list_counter_y', 0x6002a080, 0xe59f22e0, 0xe3a02000 | fw.arm_immediate(956)),
    ('list_counter_x', 0x6002a084, 0xe59f12e0, 0xe3a01000 | fw.arm_immediate(304)),
    ('shutdown_window_x', 0x60025640, 0xe3a030db, 0xe3a030bb),
    ('economy_window_x', 0x60025728, 0xe3a030db, 0xe3a030fb),
)


def patch_base(original, variant, config, *, edits=GEOMETRY, system00_addresses=None):
    data = bytearray(fw.patch_base(original, variant, config))
    shift = 0 if variant == 'SYSTEM' else -12
    for name, address, before, after in edits:
        site = address + shift
        if variant == 'SYSTEM00' and system00_addresses is not None:
            site = system00_addresses.get(address, site)
        offset = site - fw.BIAS
        expected = struct.pack('<I', before)
        fw.require(original[offset:offset+4] == expected == data[offset:offset+4],
                   f'{variant}: не совпала инструкция {name} по адресу {site:#x}')
        struct.pack_into('<I', data, offset, after)
    struct.pack_into('<I', data, len(data)-8, fw.crc(data[0x41ac:-8]))
    struct.pack_into('<I', data, len(data)-4, fw.crc(data[:-4]))
    fw.require(fw.check_crc(data), f'{variant}: ошибка CRC после правки геометрии')
    return bytes(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    config = copy.deepcopy(fw.FIVE_DEFAULT)
    config['options_layout'] = LAYOUT
    fw.build(config, args.output, lambda stage: print(stage, flush=True), base_patcher=patch_base)
    path = args.output / 'manifest.json'
    manifest = json.loads(path.read_text(encoding='utf-8'))
    manifest['options_geometry_experiment'] = [
        {'name': name, 'system_address': hex(address), 'system00_address': hex(address-12),
         'before': hex(before), 'after': hex(after)}
        for name, address, before, after in GEOMETRY
    ]
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    print(manifest['output_sha256'], flush=True)


if __name__ == '__main__':
    main()
