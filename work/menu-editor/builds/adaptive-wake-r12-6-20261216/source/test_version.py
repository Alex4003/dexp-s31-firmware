"""Verify R12.6 B458 against R12.5. With --image, also verify packaged bytes."""
import argparse
import json
from pathlib import Path
import sys
import unittest
from PIL import Image, ImageChops, ImageDraw, ImageFont

sys.dont_write_bytecode = True
from version_stamp import ROOT, PATH, FONT, apply, fw


HERE = Path(__file__).resolve().parent
BASE_DIR = ROOT / 'work/menu-editor/builds/sleep-keys-r12-5-20261215'
BASE_SHA256 = '7018d3147573bb0a4c76d4c8f558a9f208dd46028fe5466c86e310b1043feb2c'
OLD_BMP_SHA256 = '928dbd209b67c9286221182da54dd3451e9a34a559eaf6159c541fd558ab4b2b'
BMP_SHA256 = '55183be2cd3b4b9bbf6cbf1efd2e4181d1c15d1a8e2181d9c2920a6fa3ad59b7'


def read_bitmap(path, expected=None):
    img = path.read_bytes()
    if expected and fw.digest(img) != expected:
        raise ValueError(f'Unexpected image SHA-256 for {path.name}')
    volume = fw.Fat16(memoryview(img)[fw.VOLUME:-32])
    _, chain, size = volume.files()[PATH]
    return volume.read(chain, size)


class VersionTests(unittest.TestCase):
    image = None
    change = {}

    @classmethod
    def setUpClass(cls):
        baseline = json.loads((ROOT / 'work/BASELINE.json').read_text(encoding='utf-8-sig'))
        if baseline['version'] != 'R11.1' or baseline['sha256'] != '025b59051a45273f7f1fa57291a30963745a3916d12c1e25c247983279bfce80':
            raise ValueError('The selected R11.1 baseline has changed')
        manifest = json.loads((BASE_DIR / 'manifest.json').read_text(encoding='utf-8'))
        if manifest['version'] != 'R12.5' or manifest['output_sha256'] != BASE_SHA256:
            raise ValueError('The selected R12.5 image has changed')
        cls.old = read_bitmap(BASE_DIR / manifest['image_filename'], BASE_SHA256)
        if fw.digest(cls.old) != OLD_BMP_SHA256:
            raise ValueError('Unexpected R12.5 BMP0.BIN')
        cls.new = bytearray(cls.old)
        cls.change = apply(cls.new)
        if cls.image and read_bitmap(cls.image) != cls.new:
            raise ValueError('Packaged BMP0.BIN differs from the verified R12.6 bitmap')
        off, size = fw.bitmap_record(cls.old, 0x458)
        cls.body = slice(off + 14, off + size)
        cls.before = Image.frombytes('L', (560, 456), cls.old[cls.body])
        cls.after = Image.frombytes('L', (560, 456), bytes(cls.new[cls.body]))

    def test_original_version_and_suffix(self):
        self.assertEqual(self.change['version'], "21'06'02 - R12.6")
        # The factory graphic places each period at the top like an apostrophe.
        font = ImageFont.truetype(str(FONT), 16)
        row = Image.new('L', (256, 16), 255)
        draw = ImageDraw.Draw(row)
        for i, char in enumerate('21.06.02'):
            draw.text((i * 16, 0), char, font=font, anchor='lt', fill=0)
        for panel, suffix in [(self.before, ' - R12.5'), (self.after, ' - R12.6')]:
            expected = row.copy()
            ImageDraw.Draw(expected).text((128, 0), suffix, font=font, anchor='lt', fill=0)
            self.assertEqual(panel.crop((24, 108, 280, 124)).tobytes(), expected.tobytes())

    def test_only_64_pixels_of_final_digit_change(self):
        self.assertEqual(len(self.new), len(self.old))
        self.assertEqual(fw.digest(self.new), BMP_SHA256)
        self.assertEqual(self.change['updated_record_sha256'],
                         '880ecd640e9cc8114a534c33f62d711d8b07150b5140eb83a7c1bc69a59d5f13')
        self.assertEqual(self.change['changed_pixels'], 64)
        self.assertTrue(memoryview(self.new)[:self.body.start] == memoryview(self.old)[:self.body.start])
        self.assertTrue(memoryview(self.new)[self.body.stop:] == memoryview(self.old)[self.body.stop:])
        diff = ImageChops.difference(self.before, self.after)
        self.assertEqual(diff.getbbox(), (264, 108, 278, 118))
        self.assertEqual(diff.histogram()[255], 64)
        restored = self.after.copy()
        digit = (264, 108, 280, 124)
        restored.paste(self.before.crop(digit), digit)
        self.assertEqual(restored.tobytes(), self.before.tobytes())

    def test_reject_already_stamped_input_without_mutation(self):
        with self.assertRaises(ValueError):
            apply(self.new)
        self.assertEqual(fw.digest(self.new), BMP_SHA256)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--image', type=Path)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    VersionTests.image = args.image
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(VersionTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if result.wasSuccessful():
        crop = VersionTests.after.crop((0, 78, 560, 212))
        crop.resize((1120, 268), Image.Resampling.NEAREST).save(HERE / 'preview-version.png')
    if args.report:
        report = dict(passed=result.wasSuccessful(), methods=result.testsRun,
                      hardware_tested=False, packaged_image_checked=bool(args.image),
                      base_sha256=BASE_SHA256, bmp_sha256=BMP_SHA256,
                      version_stamp=VersionTests.change)
        args.report.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    raise SystemExit(not result.wasSuccessful())
