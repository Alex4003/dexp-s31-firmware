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

BASE_DIR = EDITOR / 'builds/info-r12-7-20261216'
BASE_HASH = 'c0e74c03abd151cd2b6aff7dfee93d3d55ba9e20d106a5831d520c70ddf0ca97'
NAME = 'performance-r12-8-20261217'
ROOT=0x2781;CHOICE=0x6a20
NORMAL=26;SELECTED=29;LEFT=48;FRAME_X=32;FIRST_Y=112;PITCH=96
