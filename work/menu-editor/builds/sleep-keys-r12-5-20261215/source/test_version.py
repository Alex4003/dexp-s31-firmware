"""Verify R12.5 B458 against R11.1. With --image, also verify packaged bytes."""
import argparse
import json
from pathlib import Path
import sys
import unittest
from PIL import Image, ImageChops, ImageDraw, ImageFont

sys.dont_write_bytecode = True
from version_stamp import ROOT, PATH, FONT, apply, fw


HERE = Path(__file__).resolve().parent
BASE_SHA256 = '025b59051a45273f7f1fa57291a30963745a3916d12c1e25c247983279bfce80'
BMP_SHA256 = '928dbd209b67c9286221182da54dd3451e9a34a559eaf6159c541fd558ab4b2b'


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
        if baseline['version'] != 'R11.1' or baseline['sha256'] != BASE_SHA256:
            raise ValueError('The selected R11.1 baseline has changed')
        cls.old = read_bitmap(ROOT / baseline['image_path'], BASE_SHA256)
        cls.new = bytearray(cls.old)
        cls.change = apply(cls.new)
        if cls.image and read_bitmap(cls.image) != cls.new:
            raise ValueError('Packaged BMP0.BIN differs from the verified R12.5 bitmap')
        off, size = fw.bitmap_record(cls.old, 0x458)
        cls.body = slice(off + 14, off + size)
        cls.before = Image.frombytes('L', (560, 456), cls.old[cls.body])
        cls.after = Image.frombytes('L', (560, 456), bytes(cls.new[cls.body]))

    def test_original_version_and_suffix(self):
        self.assertEqual(self.change['version'], "21'06'02 - R12.5")
        # The factory graphic places each period at the top like an apostrophe.
        font = ImageFont.truetype(str(FONT), 16)
        row = Image.new('L', (256, 16), 255)
        draw = ImageDraw.Draw(row)
        for i, char in enumerate('21.06.02'):
            draw.text((i * 16, 0), char, font=font, anchor='lt', fill=0)
        draw.text((128, 0), ' - R12.5', font=font, anchor='lt', fill=0)
        self.assertEqual(self.after.crop((24, 108, 280, 124)).tobytes(), row.tobytes())
        self.assertEqual(self.before.crop((24, 108, 152, 124)).tobytes(),
                         row.crop((0, 0, 128, 16)).tobytes())

    def test_only_480_white_pixels_change(self):
        self.assertEqual(len(self.new), len(self.old))
        self.assertEqual(fw.digest(self.new), BMP_SHA256)
        self.assertTrue(memoryview(self.new)[:self.body.start] == memoryview(self.old)[:self.body.start])
        self.assertTrue(memoryview(self.new)[self.body.stop:] == memoryview(self.old)[self.body.stop:])
        self.assertEqual(self.before.crop((152, 108, 280, 124)).getextrema(), (255, 255))
        diff = ImageChops.difference(self.before, self.after)
        self.assertEqual(diff.getbbox(), (170, 108, 278, 122))
        self.assertEqual(diff.histogram()[255], 480)
        restored = self.after.copy()
        restored.paste(255, (152, 108, 280, 124))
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
