"""Preserved R6.1 reader/layout checks with the intentional root hook removed.

New root/choice behavior is tested against the actual ARM image in test_native.
Only legacy screen tests use this temporary in-memory view of the old root.
"""
import sys,json,struct
from native_sleep import HERE,EDITOR,fw,BASE_DIR
for name in ('dexp-repair-r8','dexp-minimal-r6','dexp-minimal-r5','dexp-minimal-r4','dexp-minimal-r3','dexp-minimal'):
    sys.path.append(str(HERE.parent/name))
import verify_refinements as r6
from refinements_r126 import extra_checks
from check_reader import check as reader_check
from check_context import check as context_check
from check_rotation import check as rotation_check

def main():
    result={}
    c=fw.validate(json.loads((EDITOR/'builds/minimal-r6-1-poweroff-usb-20261204/project.json').read_text(encoding='utf-8')))
    for v in fw.VARIANTS:
        raw=fw.resource_file(v+'/BASE.RKW');tested=(HERE/(v+'.rkw')).read_bytes();data=bytearray(tested)
        meta=json.loads((HERE.parent/'dexp-repair-r8/stable'/(v+'.json')).read_text());m=json.loads((HERE/(v+'.json')).read_text())
        for hook in m['hooks'][:2]:struct.pack_into('<I',data,hook['address']-fw.BIAS,hook['before'])
        for item in m['list_pages']:
            for address in (item['argument'],item['call']):data[address-fw.BIAS:address-fw.BIAS+4]=raw[address-fw.BIAS:address-fw.BIAS+4]
        for name in ('light','search','css','open','sid'):
            address=m['reading']['entries'][name];data[address-fw.BIAS:address-fw.BIAS+4]=raw[address-fw.BIAS:address-fw.BIAS+4]
        # This legacy-only projection needs the pre-R10.1 edge helper; the
        # actual R11 image retains R10.1 and is tested by test_r10_1.
        legacy_dir=EDITOR/'builds/customization-r10-20261207';legacy_m=json.loads((legacy_dir/'manifest.json').read_text(encoding='utf-8'))
        prior_r10=(legacy_dir/legacy_m['image_filename']).read_bytes();assert fw.digest(prior_r10)==legacy_m['output_sha256']
        address=__import__('native_sleep').match(raw,v,0x60043144,12)+24;vol=fw.Fat16(memoryview(prior_r10)[fw.VOLUME:-32]);e=vol.files()[v+'/BASE.RKW'];b=vol.read(e[1],e[2]);data[address-fw.BIAS:address-fw.BIAS+4]=b[address-fw.BIAS:address-fw.BIAS+4];old_edge=__import__('native_sleep').target(b,address);data[old_edge-fw.BIAS:old_edge-fw.BIAS+60]=b[old_edge-fw.BIAS:old_edge-fw.BIAS+60]
        address=m['game_touch_reserve'][0];data[address-fw.BIAS:address-fw.BIAS+8]=raw[address-fw.BIAS:address-fw.BIAS+8]
        same=m['reading']['same_slot'];data[same-fw.BIAS:same-fw.BIAS+4]=raw[same-fw.BIAS:same-fw.BIAS+4]
        # Native command-entry identity is an old-suite assertion. Actual R11
        # command dispatch, constructor and new row are covered by test_render.
        command=m['render']['entries']['command'];data[command-fw.BIAS:command-fw.BIAS+4]=raw[command-fw.BIAS:command-fw.BIAS+4]
        menu=m['render']['menu']
        for address in (menu['table_pointer'],menu['constructor']+0xa0):data[address-fw.BIAS:address-fw.BIAS+4]=raw[address-fw.BIAS:address-fw.BIAS+4]
        prior=(HERE.parent/'dexp-sleep-r9-1'/(v+'.rkw')).read_bytes()
        for x in m['released_options_data']:
            off=x['address']-fw.BIAS;data[off:off+x['size']]=prior[off:off+x['size']]
        struct.pack_into('<I',data,len(data)-8,fw.crc(data[0x41ac:-8]));struct.pack_into('<I',data,len(data)-4,fw.crc(data[:-4]))
        counts={}
        for title,fn in (('lists',r6.check),('refinements',extra_checks),('reader',reader_check),('context',context_check),('rotation',rotation_check)):
            counts[title]=fn(data,raw,meta,v,c);print(v,title,counts[title],flush=True)
        ranges=[];start=None
        for i,(before,after) in enumerate(zip(tested,data)):
            if before!=after and start is None:start=i
            if before==after and start is not None:ranges.append({'address':hex(fw.BIAS+start),'size':i-start});start=None
        if start is not None:ranges.append({'address':hex(fw.BIAS+start),'size':len(data)-start})
        result[v]={'base_sha256':fw.digest(tested),'cases':counts,'arm_cases':sum(counts.values()),'legacy_view':{'artifact_modified':False,'restores':['old Options root','list footer/counter arguments','light/search/CSS/open/SID hooks','pre-R10.1 list-edge helper','game reserve','same-slot early return','native font-command entry and table/count','released Options data','CRC'],'changed_byte_ranges':ranges,'new_behavior_verified_by':['test_render','test_reading','test_r10','test_r10_1','test_adaptive']}}
    (HERE/'regressions.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
if __name__=='__main__':main()
