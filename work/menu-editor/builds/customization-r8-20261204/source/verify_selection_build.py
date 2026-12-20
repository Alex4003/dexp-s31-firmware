"""Compile the unified selection controls using the public editor builder."""
import json
from pathlib import Path
import firmware as fw
from build_native_probe import verify as verify_native
from verify_font_build import verify as verify_fonts

HERE=Path(__file__).resolve().parent
NAME='selection-controls-20261203'

def main():
    c=fw.validate(json.loads((HERE/'projects'/(NAME+'.json')).read_text(encoding='utf-8'))['config'])
    out=HERE/'builds'/NAME
    if not out.exists():fw.build(c,out,lambda message:print(message,flush=True))
    else:assert json.loads((out/'project.json').read_text(encoding='utf-8'))==c
    result=verify_native(c,out);verify_fonts(c,out)
    print(json.dumps(result,ensure_ascii=False),flush=True)

if __name__=='__main__':main()
