"""Build a test image for text, fields and positioning inside Options dialogs."""

import argparse
import copy
from functools import partial
import json
from pathlib import Path

import firmware as fw
from build_options_probe import patch_base


# SYSTEM instruction addresses and complete expected/replacement words.
# Only window creation coordinates and paint instructions are changed.
EDITS = (
    # Refresh: option text uses a separate renderer from the title.
    ('refresh_window_x', 0x600267a4, 0xe3a030db, 0xe3a030bb),
    ('refresh_window_y', 0x60026798, 0xe3a0304c, 0xe3a03064),
    ('refresh_options_size', 0x6002ad58, 0xe3a01018, 0xe3a01014),
    ('refresh_options_margin_x', 0x6002ad9c, 0xe2800014, 0xe2800022),
    ('refresh_indicator_x_first', 0x6002adf8, 0xe2400028, 0xe2400040),
    ('refresh_indicator_x_second', 0x6002ae50, 0xe2400028, 0xe2400040),
    ('refresh_indicator_x_third', 0x6002aef0, 0xe2400028, 0xe2400040),
    ('refresh_indicator_y_first', 0x6002ade4, 0xe2800010, 0xe280001a),
    ('refresh_indicator_y_second', 0x6002ae3c, 0xe2800010, 0xe280001a),
    ('refresh_indicator_y_third', 0x6002aedc, 0xe2800010, 0xe280001a),
    # Time: keep the heading and captions at stock size.
    ('time_window_x', 0x60025828, 0xe3a030db, 0xe3a030bb),
    ('time_window_y', 0x600257ec, 0xe3a0104c, 0xe3a01060),
    ('time_values_size', 0x6002444c, 0xe3a01018, 0xe3a0101c),
    ('time_values_y', 0x60024460, 0xe28000b6, 0xe28000bc),
    ('time_format_x', 0x600244bc, 0xe240006e, 0xe2400064),
    ('time_format_y', 0x600244cc, 0xe28000b6, 0xe28000bc),
    ('time_ok_y', 0x6002453c, 0xe28020ff, 0xe28020f1),
    # Date: reduce the values and move Cancel inside its own row.
    ('date_window_x', 0x6002591c, 0xe3a030db, 0xe3a030fb),
    ('date_window_y', 0x600258e0, 0xe3a0104c, 0xe3a01038),
    ('date_values_size', 0x600248d8, 0xe3a01018, 0xe3a01014),
    ('date_values_y', 0x600248ec, 0xe28000b6, 0xe28000c0),
    ('date_cancel_y', 0x600249c8, 0xe2802e15, 0xe2802f51),
    # Languages: the UTF-16 choice text does not use the title's SID.
    ('language_choices_size', 0x60023634, 0xe59d1024, 0xe3a01014),
    ('language_choices_margin_x', 0x6002368c, 0xe2800009, 0xe2800015),
    ('language_choices_y', 0x60023674, 0xe28110bd, 0xe28110b1),
    ('language_title_y', 0x600235a4, 0xe280207c, 0xe2802076),
    ('language_window_x', 0x6002545c, 0xe3a030db, 0xe3a030f3),
    # Confirmation panels: move warning text while retaining action and focus.
    ('format_window_y', 0x600266f4, 0xe3e01087, 0xe3e0106f),
    ('format_warning_x', 0x6002a7ac, 0xe2800005, 0xe2800017),
    ('format_warning_size', 0x6002a7c0, 0xe3a01016, 0xe3a01012),
    ('format_warning_y', 0x6002a7dc, 0xe28020a5, 0xe28020af),
    ('format_ok_y', 0x6002a84c, 0xe2802022, 0xe2802018),
    ('reset_warning_x', 0x60022ae0, 0xe2800005, 0xe2800021),
    ('reset_title_buttons_warning_size', 0x600229cc, 0xe3a06018, 0xe3a06014),
    ('reset_window_x', 0x60025248, 0xe3a030db, 0xe3a030fb),
    # Information: size controls for the heading, version value and Exit.
    ('info_title_size', 0x600223bc, 0xe3a01018, 0xe3a0101c),
    ('info_version_measure', 0x6002246c, 0xe3a01014, 0xe3a01018),
    ('info_version_size', 0x6002248c, 0xe3a01014, 0xe3a01018),
    ('info_version_y', 0x600224a8, 0xe281101c, 0xe2811019),
    ('info_exit_measure', 0x60022910, 0xe3a01018, 0xe3a0101c),
    ('info_exit_size', 0x60022934, 0xe3a01018, 0xe3a0101c),
    ('info_exit_y', 0x60022950, 0xe28110dc, 0xe28110d4),
    # Power: move the complete panels and their separate selection underlines.
    ('shutdown_window_y', 0x60025624, 0xe3a0304c, 0xe3a03070),
    ('economy_window_y', 0x600256ec, 0xe3a0104c, 0xe3a0103c),
    ('shutdown_focus_y', 0x60024040, 0xe2811038, 0xe281102e),
    ('economy_focus_y', 0x60024250, 0xe2811038, 0xe281102e),
)

# The two builds of the Information renderer diverge in this range.
SYSTEM00_ADDRESSES = {
    0x600223bc: 0x600223bc,
    0x6002246c: 0x6002246c,
    0x6002248c: 0x6002248c,
    0x600224a8: 0x600224a8,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    manifest = fw.build(copy.deepcopy(fw.FIVE_DEFAULT), args.output,
                        lambda stage: print(stage, flush=True),
                        base_patcher=partial(patch_base, edits=EDITS,
                                             system00_addresses=SYSTEM00_ADDRESSES))
    manifest['options_dialog_experiments'] = [
        {'name': name, 'system_address': hex(address),
         'system00_address': hex(SYSTEM00_ADDRESSES.get(address, address-12)),
         'before': hex(before), 'after': hex(after)}
        for name, address, before, after in EDITS
    ]
    (args.output / 'manifest.json').write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    print(manifest['output_sha256'], flush=True)


if __name__ == '__main__':
    main()
