"""Package R12.4 catalogue navigation fix on confirmed R11.1. No device I/O."""
import json,hashlib,shutil
from native_sleep import HERE,EDITOR,BASE_DIR,BASE_HASH,NAME,fw

def build():
    import verify_history
    verify_history.verify()
    suite=json.loads((HERE/'suite-results.json').read_text());assert len(suite)==20 and all(x['exit_code']==0 for x in suite)
    names=['continuous','navigation','catalog','catalog-stress','mono','render','picker','font','reading','backend','paratype','battery','poweroff','poweroff-menu','persistence','redraw','r10','r10-1']
    checks={name:json.loads((HERE/(name+'-verification.json')).read_text()) for name in names}
    assert checks['continuous']['passed'] and checks['continuous']['methods']==7
    assert checks['render']['passed'] and checks['render']['methods']==15
    assert checks['mono']['passed'] and checks['mono']['methods']==7 and checks['mono']['legacy_mono_corruption_reproduced']
    assert checks['catalog']['passed'] and checks['catalog']['methods']==11
    assert checks['catalog-stress']['passed'] and checks['catalog-stress']['methods']==1
    assert checks['navigation']['passed'] and checks['navigation']['methods']==14
    assert checks['navigation']['r12_stuck_cursor_reproduced']
    reg=json.loads((HERE/'regressions.json').read_text());sleep=json.loads((HERE/'sleep-check/sleep-verification.json').read_text())
    assert sleep['passed'] and sleep['methods']==14
    for name in names+['sleep']:assert (HERE/(name+'-tests.log')).read_text(encoding='utf-8').rstrip().endswith('OK'),name
    out=EDITOR/'builds'/NAME;assert not out.exists(),'Preserve published builds'
    oldm=json.loads((BASE_DIR/'manifest.json').read_text(encoding='utf-8'));image=(BASE_DIR/oldm['image_filename']).read_bytes();assert fw.digest(image)==BASE_HASH
    assert image[-32:]==hashlib.md5(image[:-32]).hexdigest().encode('ascii')
    volume=fw.Fat16(memoryview(image)[fw.VOLUME:-32]);entries=volume.files();before=bytes(volume.data);changes={}
    for v in fw.VARIANTS:
        raw=(HERE/(v+'.rkw')).read_bytes();meta=json.loads((HERE/(v+'.json')).read_text());payload=(HERE/(v+'-SLEEP.BIN')).read_bytes();digest=fw.digest(raw)
        assert fw.check_crc(raw) and digest==meta['output_sha256']==reg[v]['base_sha256']==sleep['files'][v]['after']
        for check in checks.values():assert digest==check['files'][v]
        assert fw.digest(payload)==meta['module']['sha256']==checks['render']['modules'][v]
        assert fw.digest(payload)==checks['mono']['modules'][v]
        for path,data in [(v+'/BASE.RKW',raw),(v+'/SLEEP.BIN',payload)]:volume.write(entries[path],data);changes[path]=data
    after=volume.files();assert set(after)==set(entries)
    for path,(_,chain,size) in after.items():
        oldchain,n=entries[path][1:];expected=changes.get(path)
        if expected is None:expected=b''.join(before[volume.offset(c):volume.offset(c)+4096] for c in oldchain)[:n]
        assert volume.read(chain,size)==expected,path
    cursor=0
    for a,b in sorted(volume.allowed):assert before[cursor:a]==volume.data[cursor:a];cursor=max(cursor,b)
    assert before[cursor:]==volume.data[cursor:]
    result=bytearray(image);result[fw.VOLUME:-32]=volume.data;result[-32:]=hashlib.md5(result[:-32]).hexdigest().encode('ascii')
    assert len(result)==len(image) and result[:fw.VOLUME]==image[:fw.VOLUME]
    check=fw.Fat16(memoryview(result)[fw.VOLUME:-32]);final=check.files()
    for p,b in changes.items():assert check.read(final[p][1],final[p][2])==b
    name=fw.image_filename(NAME);manifest={
      'image_filename':name,'output_sha256':fw.digest(result),'size':len(result),
      'base_image':str(BASE_DIR/oldm['image_filename']),'base_sha256':BASE_HASH,'base_version':'R11.1 (owner-confirmed primary, 2026-12-14)',
      'hardware_tested':False,'base_hardware_tested':True,'primary_version_unchanged':'R11.1',
      'library_entry':'Библиотека','history':'original BookShelf history flag', 'root_navigation_diagnostics':False,'library_views':['Все книги','Авторы','Жанры','Папки'],
      'version':'R12.4','fix':'continuous Up and Down for file and stock bookshelf lists; library header without version',
      'r12_hardware_report':'menu appeared; Up/Down did not move selection; OK opened All books',
      'catalogue_navigation_test':'native event dispatcher and original key pass-through; menu selection by key presses',
      'catalogue_cache_compatible_with_r12':True,
      'library_refresh':'USB media-sort completion (synchronous) or manual, native window timer, at most 4 book metadata reads / 48 directory entries per callback',
      'library_metadata':'FB2 title-info: UTF8/Windows1251/UTF16LE/UTF16BE; existing native .info title/author fallback; other books use filename',
      'genre_codes':224,'schema_codes':186,'library_genres':'uncompressed FB2 only; unknown genre codes retained',
      'library_cache':'D/E:\\.dexp-library\\CAT0.BIN and CAT1.BIN, generations + checksum + readback',
      'library_limits':{'books':16384,'pool_bytes':8388608,'authors_per_book':16,'genres_per_book':16,'path_utf16_units':239,'directory_depth':32,'metadata_prefix_bytes':131072},
      'library_file_mutations':'only new catalogue cache; source books are read only',
      'library_cancellation':'Back/Home, window destruction, native focus-lost event 0x3fd',
      'library_hardware_performance_measured':False,
      'boot_prefix_unchanged':True,'fonts_and_bitmaps_identical_to_base':True,'sleep_v2_instructions_identical_to_base':True,
      'changed_files':list(changes),'unchanged_files':len(entries)-len(changes),'added_files':[],
      'files':{p:{'sha256':fw.digest(b),'size':len(b)} for p,b in changes.items()},
      'customization_menu':'Опции → Кастомизация',
      'customization_children':['Обои','Шрифты','CSS','Текст интерфейса','Текст чтения'],
      'book_menu':'Шрифт → Отрисовка текста','book_menu_shared_with':'Кастомизация → Текст чтения',
      'ui_antialiasing':['Штатное','Выкл.','Обычное','Мягкое'],
      'reader_antialiasing':['Штатное','Выкл.','По размеру','Вкл.'],
      'saturation':['Штатная','+1','+2','+3','+4'],'reader_weight_levels':[0,75,150,225,300],
      'reader_default_weight':'delegate native requested value, not force 0',
      'reader_engine_scope':'native CRengine text renderer; Adobe/PDF not asserted',
      'configuration_file':'D/E:\\.dexp-config\\RENDER.CFG','record_size':32,
      'autosave':True,'backup_and_final_readback':True,'profile_reset':'only selected domain',
      'no_configuration_io_in_glyph_hooks':True,'no_configuration_io_in_font_update_hooks':True,
      'mono_fix':'native FT_Bitmap_Convert expands packed MONO to byte coverage before all GUI blitters',
      'mono_buffer_owner':'font context +0x386c; native font_free/FT_Bitmap_Done',
      'mono_allocation_failure':'preserve previous conversion buffer descriptor; return native error; release owned glyph',
      'saved_r11_off_profile_supported':True,'configuration_format_unchanged_from_r11':True,
      'previous_features_preserved':['sleep v2','sleep and poweroff wallpapers','UI TTF','six reading font slots/styles','external CSS','hidden configuration/migration','header/list counters','brightness controls','low battery panel'],
      'verification':checks,'sleep_verification':sleep,'legacy_layout_regression_cases':sum(x['arm_cases'] for x in reg.values()),
      'arm_test_methods':sum(x['methods'] for x in checks.values())+sleep['methods'],
      'preview_type':'Pillow projections of actual ARM draw calls with shipped font/bitmaps; not physical display screenshots'}
    out.mkdir(parents=True);(out/name).write_bytes(result);assert fw.digest((out/name).read_bytes())==manifest['output_sha256']
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    (out/'SHA256SUMS.txt').write_text(manifest['output_sha256']+'  '+name+'\n',encoding='ascii')
    for p in list(HERE.glob('*-verification.json'))+list(HERE.glob('*-tests.log'))+list(HERE.glob('preview-*.png')):shutil.copy2(p,out/p.name)
    for file in ['fb2-schema-codes.txt','GENRES.md','GENRES.html','README.md','CATALOG-TESTING.md','2026-12-14_reverse-dexp-library-r12-4-report.md','hardware-observation.md','scope.md','timeline.md','E-imports.md','SYSTEM.json','SYSTEM00.json','regressions.json','suite-results.json']:shutil.copy2(HERE/file,out/file)
    shutil.copy2(HERE/'sleep-check/sleep-verification.json',out/'sleep-verification.json')
    source=out/'source';source.mkdir()
    for p in list(HERE.glob('*.py'))+list(HERE.glob('*.c')):shutil.copy2(p,source/p.name)
    shutil.copy2(HERE/'fb2-schema-codes.txt',source/'fb2-schema-codes.txt')
    for v in fw.VARIANTS:
        (source/v).mkdir()
        for file in ['api.h','picker.o','compile.log']:shutil.copy2(HERE/v/file,source/v/file)
    (out/'artifact-hashes.json').write_text(json.dumps({str(p.relative_to(out)).replace('\\','/'):fw.digest(p.read_bytes()) for p in out.rglob('*') if p.is_file()},ensure_ascii=False,indent=2),encoding='utf-8')
    (HERE/'artifacts.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:manifest[k] for k in ['image_filename','output_sha256','size','unchanged_files','arm_test_methods','legacy_layout_regression_cases']},ensure_ascii=False),flush=True)
if __name__=='__main__':build()
