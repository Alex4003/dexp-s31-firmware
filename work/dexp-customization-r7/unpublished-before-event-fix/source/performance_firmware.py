"""Integrate the reviewed freq-only patch; leave display policies unchanged."""
from functools import lru_cache
import importlib.util
from pathlib import Path
import struct

@lru_cache(maxsize=1)
def speed_tool():
    path=Path(__file__).resolve().parents[1]/'dexp-speed'/'patch_speed.py'
    spec=importlib.util.spec_from_file_location('dexp_reviewed_speed',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module

def patch(data,variant,mhz):
    if mhz!=550:raise ValueError('Поддерживается только штатный верхний предел 550 МГц')
    tool=speed_tool();off,before,after=tool.SITES[variant]['freq']
    if struct.unpack_from('<I',data,off+8+0xb0)[0]!=550:raise ValueError('Не совпал литерал частоты')
    log=[];tool.apply(data,variant,['freq'],log)
    return log
