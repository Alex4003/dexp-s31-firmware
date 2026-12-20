"""Package R10 customization/CSS/list headers on hardware-confirmed R9.7."""
import json,hashlib,shutil
from native_sleep import HERE,EDITOR,BASE_DIR,BASE_HASH,NAME,fw

def build():
    verified=json.loads((HERE/'picker-verification.json').read_text());redraw=json.loads((HERE/'redraw-verification.json').read_text());reg=json.loads((HERE/'regressions.json').read_text());persist=json.loads((HERE/'persistence-verification.json').read_text());off=json.loads((HERE/'poweroff-verification.json').read_text());offmenu=json.loads((HERE/'poweroff-menu-verification.json').read_text());fonts=json.loads((HERE/'font-verification.json').read_text());assert fonts['methods']==9 and fonts['native_ui_initializer']
    reading=json.loads((HERE/'reading-verification.json').read_text());battery=json.loads((HERE/'battery-verification.json').read_text());backend=json.loads((HERE/'backend-verification.json').read_text());assert reading['methods']==9 and battery['methods']==4 and backend['methods']==1
    paratype=json.loads((HERE/'paratype-verification.json').read_text());assert paratype['methods']==7 and paratype['assignment_combinations_per_variant']==12
    r10=json.loads((HERE/'r10-verification.json').read_text());assert r10['methods']==11 and r10['native_brightness_key_handler']
    fix=json.loads((HERE/'r10-1-verification.json').read_text());assert fix['methods']==9
    assert verified['cpu']=='ARM926EJ-S' and verified['methods']==14 and redraw['methods']==4 and persist['methods']==3 and persist['actual_native_file_wrappers'] and off['methods']==4 and offmenu['methods']==3
    for name in ('picker-tests.log','redraw-tests.log','persistence-tests.log','poweroff-tests.log','poweroff-menu-tests.log','font-tests.log','reading-tests.log','battery-tests.log','backend-tests.log','paratype-tests.log','r10-tests.log','r10-1-tests.log'):assert (HERE/name).read_text(encoding='utf-8').rstrip().endswith('OK'),name
    out=EDITOR/'builds'/NAME;assert not out.exists(),'Preserve published builds'
    oldm=json.loads((BASE_DIR/'manifest.json').read_text(encoding='utf-8'));image=(BASE_DIR/oldm['image_filename']).read_bytes();assert fw.digest(image)==BASE_HASH
    volume=fw.Fat16(memoryview(image)[fw.VOLUME:-32]);entries=volume.files();before=bytes(volume.data);changes={};new={}
    for v in fw.VARIANTS:
        raw=(HERE/(v+'.rkw')).read_bytes();meta=json.loads((HERE/(v+'.json')).read_text());payload=(HERE/(v+'-SLEEP.BIN')).read_bytes()
        assert fw.digest(raw)==meta['output_sha256']==verified['files'][v]==redraw['files'][v]==reg[v]['base_sha256']==persist['files'][v]==off['files'][v]==offmenu['files'][v]==fonts['files'][v]==reading['files'][v]==battery['files'][v]==backend['files'][v] and fw.check_crc(raw)
        assert fw.digest(payload)==meta['module']['sha256']
        assert fw.digest(raw)==paratype['files'][v]
        assert fw.digest(raw)==r10['files'][v]==fix['files'][v]
        path=v+'/BASE.RKW';assert len(raw)==entries[path][2];volume.write(entries[path],raw);changes[path]=raw
        path=v+'/SLEEP.BIN';volume.write(entries[path],payload);changes[path]=payload
    import headers
    path='RESOURCE/BID/BMP0.BIN';old=entries[path];graphic=headers.patch(volume.read(old[1],old[2]));volume.write(old,graphic);changes[path]=graphic
    after=volume.files();assert set(after)==set(entries)|set(new)
    for path,(_,chain,size) in after.items():
        if path in changes:expected=changes[path]
        else:
            _,oldchain,n=entries[path];expected=b''.join(before[volume.offset(c):volume.offset(c)+4096] for c in oldchain)[:n]
        assert volume.read(chain,size)==expected,path
    cursor=0
    for a,b in sorted(volume.allowed):assert before[cursor:a]==volume.data[cursor:a];cursor=max(cursor,b)
    assert before[cursor:]==volume.data[cursor:]
    result=bytearray(image);result[fw.VOLUME:-32]=volume.data;result[-32:]=hashlib.md5(result[:-32]).hexdigest().encode('ascii')
    assert len(result)==len(image) and result[:fw.VOLUME]==image[:fw.VOLUME]
    out.mkdir(parents=True);name=fw.image_filename(NAME);(out/name).write_bytes(result);assert fw.digest((out/name).read_bytes())==fw.digest(result)
    check=fw.Fat16(memoryview(result)[fw.VOLUME:-32]);final=check.files()
    for p,b in changes.items():assert check.read(final[p][1],final[p][2])==b
    manifest={'image_filename':name,'output_sha256':fw.digest(result),'size':len(result),'base_image':str(BASE_DIR/oldm['image_filename']),'base_sha256':BASE_HASH,'base_boot_and_sleep_hardware_confirmed':True,'hardware_tested':False,'files':{p:{'sha256':fw.digest(b),'size':len(b)} for p,b in changes.items()},'added_files':list(new),'unchanged_files':len(entries)-5,'boot_prefix_unchanged':True,'bitmaps_and_fonts_identical_to_r9_5':True,'ui_font_init_uses_cache_only':True,'no_configuration_io_during_boot':True,'picker_load_trigger':'Options/main input, native shutdown or generic dialog creation','frame':'native rectangle fill 680x68 at x=32, rowY-14, border=3','normal_font':26,'selected_font':29,'setting':'Опции → Обои → Сон → Выбрать файл','formats':['BMP 758x1024 8-bit BI_RGB'],'settings':['SLEEP.SET','SLEEP.PTH','POWEROFF.SET','POWEROFF.PTH','UIFONT.SET','UIFONT.PTH'],'font_verification':fonts,'ui_font_setting':'Опции → Шрифты → Шрифт интерфейса','ui_font_default':'PressStart','ui_font_limit_bytes':2097152,'ui_font_path_encoding':'printable ASCII','ui_font_restore':'first main-menu key input after startup','reading_verification':reading,'battery_verification':battery,'backend_verification':backend,'reading_settings':['READ'+str(i)+'.CFG' for i in range(6)],'reading_menu':'Опции → Шрифты → Шрифты чтения','reading_slots':6,'reading_apply':'next book opening; selecting the same reading slot also reloads','low_battery_panel':[640,258],'low_battery_border':3,'low_battery_header':42,'poweroff_verification':off,'poweroff_menu_verification':offmenu,'poweroff_native_bitmap':True,'poweroff_setting':'Опции → Обои → Выключение → Выбрать файл','poweroff_default':'stock','menu_choices':['По умолчанию','Выбрать файл'],'current_path_footer':True,'native_rename_api_removed':True,'final_destination_readback':True,'persistence_verification':persist,'backward_compatible_default':'Screens/sleep.bmp on D/E if SLEEP.PTH is absent','picker_verification':verified,'redraw_verification':redraw,'regression_cases':sum(x['arm_cases'] for x in reg.values())}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8');(out/'SHA256SUMS.txt').write_text(fw.digest(result)+'  '+name+'\n',encoding='ascii')
    manifest.update({'bitmaps_and_fonts_identical_to_r9_6':manifest.pop('bitmaps_and_fonts_identical_to_r9_5'),'paratype_verification':paratype,'manual_role_assignment':True,'reading_previews':True,'user_ttf_files_modified':False,'reading_native_family_aliases':['DEXP_READ_'+str(i) for i in range(6)],'ui_reading_and_wallpaper_records_backward_compatible':True})
    manifest.update({'bitmaps_and_fonts_identical_to_r10':False,'r10_verification':r10,'customization_menu':'Опции → Кастомизация','customization_children':['Обои','Шрифты','CSS'],'css_settings':['CSS'+str(i)+'.CFG' for i in range(8)],'css_formats':['RTF','TXT','CHM','EPUB','FB2','HTML','MOBI','PDB'],'css_encoding':'UTF-8','css_limit_bytes':131072,'css_fallback':'native resolver on missing/unreadable/invalid external CSS','list_counter_format':'стр. N из M','list_counter_single_page_hidden':True,'reading_counter_unchanged':True,'brightness_style':'text-only; native key/PWM/save retained','wallpaper_requirements_shown':True,'after_book_footer_removed':True,'native_reserve_source':'unused coordinate callback in hidden Games selector'})
    manifest.update({'r10_1_verification':fix,'configuration_directory':'.dexp-config','configuration_hidden_fat_attribute':True,'legacy_root_migration':'first main-menu input; verified copy before unlink; conflicts preserved under legacyN names','header_height':36,'counter_right_margin':12,'fonts_identical_to_r10':True,'modified_graphic_rids':[hex(x) for x in headers.RIDS]})
    for key in list(manifest):
        if key.startswith('bitmaps_and_fonts_identical'):manifest.pop(key)
    manifest['fonts_identical_to_r10']=True;manifest['picker_load_trigger']='main-menu input, native sleep settings request, shutdown or generic dialog creation'
    manifest['setting']='Опции → Кастомизация → Обои → Сон → Выбрать файл';manifest['poweroff_setting']='Опции → Кастомизация → Обои → Выключение → Выбрать файл';manifest['ui_font_setting']='Опции → Кастомизация → Шрифты → Шрифт интерфейса';manifest['reading_menu']='Опции → Кастомизация → Шрифты → Шрифты чтения'
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    for file in ('README.md','r10-1-verification.json','r10-1-tests.log','filesystem-attributes.txt','fs-disassembly.txt','scope.md','timeline.md','2026-12-07_reverse-dexp-config-header-report.md','r10-verification.json','r10-tests.log','css-disassembly.txt','css-reader.txt','format-names.txt','paratype-verification.json','paratype-tests.log','picker-verification.json','picker-tests.log','persistence-verification.json','persistence-tests.log','poweroff-verification.json','poweroff-tests.log','poweroff-menu-verification.json','poweroff-menu-tests.log','font-verification.json','font-tests.log','reading-verification.json','reading-tests.log','battery-verification.json','battery-tests.log','backend-verification.json','backend-tests.log','redraw-verification.json','redraw-tests.log','regressions.json','regression-tests.log','SYSTEM.json','SYSTEM00.json','preview-header-books.png','preview-header-files.png','preview-header-history.png','preview-options.png','preview-options-light.png','preview-customization.png','preview-css-formats.png','preview-css-choice.png','preview-brightness.png','preview-list-header.png','preview-reading-slots.png','preview-reading-faces.png','preview-reading-regular.png','preview-reading-bold.png','preview-paratype-medium.png','preview-paratype-samples.png','preview-low-battery-0.png','preview-low-battery-90.png','preview-wallpapers.png','preview-fonts.png','preview-ui-font.png','preview-ttf-picker.png','preview-sleep-choice.png','preview-poweroff-choice.png','preview-file-picker.png'):
        shutil.copy2(HERE/file,out/file)
    source=out/'source';source.mkdir()
    for file in list(HERE.glob('*.py'))+list(HERE.glob('*.c')):shutil.copy2(file,source/file.name)
    for v in fw.VARIANTS:
        (source/v).mkdir()
        for file in ('api.h','picker.o','compile.log'):shutil.copy2(HERE/v/file,source/v/file)
    shutil.copy2(HERE.parent/'dexp-minimal-r6/convert_screen.py',out/'convert_screen.py')
    inventory={str(p.relative_to(out)).replace('\\','/'):fw.digest(p.read_bytes()) for p in out.rglob('*') if p.is_file()}
    (out/'artifact-hashes.json').write_text(json.dumps(inventory,ensure_ascii=False,indent=2),encoding='utf-8');(HERE/'artifacts.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'image':str(out/name),'sha256':fw.digest(result),'size':len(result),'added_files':list(new),'unchanged_files':len(entries)-5},ensure_ascii=False),flush=True)
if __name__=='__main__':build()
