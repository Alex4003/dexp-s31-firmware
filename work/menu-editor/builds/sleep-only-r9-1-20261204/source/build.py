"""Derive R9.1 directly from R9; replace only two same-length BASE.RKW files."""
import json,hashlib,shutil
from native_sleep import HERE,EDITOR,BASE_DIR,BASE_HASH,NAME,fw

def build():
    native=json.loads((HERE/'native-verification.json').read_text());regressions=json.loads((HERE/'regressions.json').read_text());redraw=json.loads((HERE/'redraw-verification.json').read_text())
    assert native['cpu']=='ARM926EJ-S' and native['test_methods']==15
    assert (HERE/'native-tests.log').read_text(encoding='utf-8').rstrip().endswith('OK')
    assert redraw['methods']==4 and redraw['r9_failure_reproduced'] and redraw['native_fill_and_dirty_bounds_executed']
    assert (HERE/'redraw-tests.log').read_text(encoding='utf-8').rstrip().endswith('OK')
    out=EDITOR/'builds'/NAME
    assert not out.exists(),'Build directory already exists; preserve published artifacts'
    oldm=json.loads((BASE_DIR/'manifest.json').read_text(encoding='utf-8'));image=(BASE_DIR/oldm['image_filename']).read_bytes();assert fw.digest(image)==BASE_HASH
    vol=fw.Fat16(memoryview(image)[fw.VOLUME:-32]);entries=vol.files();before=bytes(vol.data)
    changes={}
    for v in fw.VARIANTS:
        raw=(HERE/(v+'.rkw')).read_bytes();m=json.loads((HERE/(v+'.json')).read_text());assert fw.digest(raw)==m['output_sha256']==native['files'][v]==redraw['files'][v]==regressions[v]['base_sha256'];assert fw.check_crc(raw)
        path=v+'/BASE.RKW';assert len(raw)==entries[path][2];vol.write(entries[path],raw);changes[path]=raw
    final_entries=vol.files();assert final_entries==entries
    for path,(_,chain,size) in entries.items():
        old=b''.join(before[vol.offset(c):vol.offset(c)+4096] for c in chain)[:size]
        expected=changes.get(path,old);assert vol.read(chain,size)==expected,path
    cursor=0
    for a,b in sorted(vol.allowed):assert before[cursor:a]==vol.data[cursor:a];cursor=max(cursor,b)
    assert before[cursor:]==vol.data[cursor:]
    result=bytearray(image);result[fw.VOLUME:-32]=vol.data;result[-32:]=hashlib.md5(result[:-32]).hexdigest().encode('ascii')
    assert len(result)==len(image) and result[:fw.VOLUME]==image[:fw.VOLUME]
    out.mkdir(parents=True);name=fw.image_filename(NAME);(out/name).write_bytes(result);assert fw.digest((out/name).read_bytes())==fw.digest(result)
    check=fw.Fat16(memoryview(result)[fw.VOLUME:-32]);after=check.files()
    for path,raw in changes.items():assert check.read(after[path][1],after[path][2])==raw
    manifest={'image_filename':name,'output_sha256':fw.digest(result),'size':len(result),'base_image':str(BASE_DIR/oldm['image_filename']),'base_sha256':BASE_HASH,'base_boot_and_sleep_hardware_confirmed':True,'base_menu_rendering_bug_confirmed':True,'hardware_tested':False,'changed_files':{k:fw.digest(v) for k,v in changes.items()},'unchanged_files':len(entries)-2,'boot_prefix_unchanged':True,'bitmaps_and_fonts_identical_to_r9':True,'sleep_logic_identical_to_r9':True,'full_background_fill':True,'text_left':48,'normal_font':26,'selected_font':29,'no_new_fat_entries':True,'no_custom_module':True,'no_boot_hooks':True,'no_settings_io_during_boot':True,'external_poweroff':False,'setting':'Опции → Картинка сна → Штатная / С диска','sleep_path':'Screens/sleep.bmp','settings_path':'SLEEP.SET','default':'С диска, затем штатная при ошибке BMP','native_verification':native,'redraw_verification':redraw,'regression_cases':sum(x['arm_cases'] for x in regressions.values())}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    (out/'SHA256SUMS.txt').write_text(fw.digest(result)+'  '+name+'\n',encoding='ascii')
    for file in ('native-verification.json','native-tests.log','redraw-verification.json','redraw-tests.log','regressions.json','regression-tests.log','SYSTEM.json','SYSTEM00.json','README.md','scope.md','timeline.md','2026-12-04_reverse-dexp-menu-repaint-report.md','preview-options.png','preview-sleep-choice.png'):
        shutil.copy2(HERE/file,out/file)
    source=out/'source';source.mkdir()
    for file in HERE.glob('*.py'):shutil.copy2(file,source/file.name)
    shutil.copy2(HERE.parent/'dexp-minimal-r6/convert_screen.py',out/'convert_screen.py')
    # Separate test record: the original R6.1 image and its metadata stay intact.
    hashes={str(p.relative_to(out)).replace('\\','/'):fw.digest(p.read_bytes()) for p in out.rglob('*') if p.is_file()}
    (out/'artifact-hashes.json').write_text(json.dumps(hashes,ensure_ascii=False,indent=2),encoding='utf-8')
    (HERE/'artifacts.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'image':str(out/name),'sha256':manifest['output_sha256'],'size':len(result),'changed_files':list(changes),'unchanged_files':len(entries)-2},ensure_ascii=False),flush=True)

if __name__=='__main__':build()
