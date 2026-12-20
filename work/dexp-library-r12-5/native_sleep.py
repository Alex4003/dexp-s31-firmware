"""Shared release paths and APIs used by the retained regression harness."""
from pathlib import Path
import sys
HERE = Path(__file__).resolve().parent
EDITOR = HERE.parent / 'menu-editor'
sys.path.insert(0, str(EDITOR))
import firmware as fw
from native_patch import Asm, BIAS, need, u32, literal, target
from options_firmware import branch
from customization_firmware import match

BASE_DIR = EDITOR / 'builds/library-catalog-r12-4-20261214'
BASE_HASH = 'ac059ae43d34781f425e846d6646bfc4938f27b92ae9b3dd4da13ccec1844525'
NAME = 'sleep-keys-r12-5-20261215'
ROOT=0x2781;CHOICE=0x6a20
NORMAL=26;SELECTED=29;LEFT=48;FRAME_X=32;FIRST_Y=112;PITCH=96
