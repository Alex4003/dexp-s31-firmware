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

BASE_DIR = EDITOR / 'builds/sleep-keys-r12-5-20261215'
BASE_HASH = '7018d3147573bb0a4c76d4c8f558a9f208dd46028fe5466c86e310b1043feb2c'
NAME = 'adaptive-wake-r12-6-20261216'
ROOT=0x2781;CHOICE=0x6a20
NORMAL=26;SELECTED=29;LEFT=48;FRAME_X=32;FIRST_Y=112;PITCH=96
