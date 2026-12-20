"""Build the user's requested IMG and audit the bytes extracted from it."""
import json
from pathlib import Path
import shutil
import struct
import sys
from PIL import Image,ImageDraw

HERE=Path(__file__).resolve().parent
EDITOR=HERE.parent/'menu-editor'
sys.path.insert(0,str(EDITOR))
sys.path.insert(1,str(HERE.parent/'dexp-minimal'))
import firmware as fw
import graphics_firmware as gfx
import minimal_theme as theme
import native_screens as scenes
from verify_font_build import verify as verify_fonts
from verify_refinements import NAME
from make_project import main_preview

def main():
    project=json.loads((EDITOR/'projects'/(NAME+'.json')).read_text(encoding='utf-8'))
    c=fw.validate(project['config']);out=EDITOR/'builds'/NAME
    tested=json.loads((HERE/'verification.json').read_text(encoding='utf-8'))
    if not out.exists():fw.build(c,out,lambda message:print(message,flush=True))
    else:assert json.loads((out/'project.json').read_text(encoding='utf-8'))==c
    manifest=json.loads((out/'manifest.json').read_text(encoding='utf-8'))
    image=(out/manifest['image_filename']).read_bytes()
    volume=fw.Fat16(memoryview(image)[fw.VOLUME:-32]);entries=volume.files()
    def file(path):
        _,chain,n=entries[path];return volume.read(chain,n)
    for v in fw.VARIANTS:
        data=file(v+'/BASE.RKW')
        assert fw.digest(data)==tested['variants'][v]['sha256'],'IMG does not contain the ARM-tested '+v
        assert fw.check_crc(data)
    bitmap=file('RESOURCE/BID/BMP0.BIN')
    assert fw.digest(bitmap)==tested['bitmap_sha256'],'IMG bitmap differs from verified resources'
    assert struct.unpack_from('<I',bitmap,0x14)[0]==len(bitmap)-8
    assert struct.unpack_from('<I',bitmap,0x44)[0]==len(bitmap)-8-struct.unpack_from('<I',bitmap,0x34)[0]
    count=struct.unpack_from('<H',bitmap,0x3e)[0]
    assert 0x800+count*8<=struct.unpack_from('<I',bitmap,0x34)[0]
    assert bitmap[-8:]==bytes.fromhex('28000000524b5253')
    for i in range(count):fw.bitmap_record(bitmap,i)
    original=gfx.original_bitmap();skins=theme.resource_images(c,original)
    for rid,im in skins.items():
        off,n=fw.bitmap_record(bitmap,rid-0xb000)
        assert struct.unpack_from('<HH',bitmap,off)==im.size
        assert bitmap[off+14:off+n]==im.tobytes(),hex(rid)
    assets={a['id']:a for a in c['graphics']['assets']}
    for r in c['graphics']['replacements']:
        im=gfx.keyed(gfx.asset_image(assets[r['asset_id']])[0])
        off,n=fw.bitmap_record(bitmap,r['resource_id']-0xb000)
        assert struct.unpack_from('<HH',bitmap,off)==im.size
        assert bitmap[off+14:off+n]==im.tobytes(),('USB logo',hex(r['resource_id']))
    compared=0
    for index,im in scenes.bitmap_records(c,original):
        off,n=fw.bitmap_record(bitmap,index)
        assert bitmap[off+14:off+n]==im.tobytes(),('native screen',hex(index))
        compared+=1
    print('Проверено растров настроек:',compared,'; ресурсов темы:',len(skins),flush=True)
    verify_fonts(c,out)
    tested.update(bitmap_sha256=fw.digest(bitmap),native_bitmaps_compared=compared,reskinned_resources=len(skins),
                  rkr_header_and_all_records_valid=True,output_sha256=fw.digest(image))
    (out/'theme-verification.json').write_text(json.dumps(tested,ensure_ascii=False,indent=2),encoding='utf-8')
    for v in fw.VARIANTS:shutil.copy2(HERE/(v+'-theme-plan.json'),out/(v+'-theme-plan.json'))
    manifest['theme_details']={'resources':[f'{r:04X}' for r in sorted(skins)],
      'paint_components':len(theme.FULL|theme.MODAL|theme.OTHER),'dialog_font_size':18,'selected_dialog_font_size':20,
      'normal_list_font_size':22,'selected_list_font_size':22,
      'reader_header_font_size':22,'reader_property_font_size':22,'usb_caption_font_size':32,'reader_panel_width':640,'reader_frame_width':600,
      'context_panel_size':[640,490],'context_header_height':42,'context_view_heading':True,'waiting_font_size':80,'reader_status_color':'white','reader_battery_color':'white',
      'list_counters':False,'book_page_counter':True,'date_format':'DD.MM.YYYY',
      'native_screens':len(scenes.PAGES),'runtime_tested':False,
      'reader_pages_x_from_right':328,'reader_clock_x_from_right':168,'reader_battery_y_delta':-4,
      'reader_header_widths':[758,1024],'rotated_white_native_color':255,
      'external_screens':{'sleep':'Screens/sleep.bmp','poweroff':'Screens/poweroff.bmp','format':'BMP 758x1024 8-bit BI_RGB','stock_fallback':True,'preload_poweroff_before_unmount':True},
      'usb_logo_source':'usb-logo.bmp','usb_caption_below_logo':True}
    manifest['checks'].update(theme_arm_execution=True,theme_resources_equal_to_plan=True,rkr_header_and_all_records=True,native_bitmaps_preserved=True)
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    (out/'dexp-menu-project-minimal.json').write_text(json.dumps(project,ensure_ascii=False,indent=2),encoding='utf-8')
    main_preview(c).save(out/'preview-main.png')
    for sid in scenes.PAGES:scenes.preview(c,sid).save(out/f'preview-{sid}.png')
    for file in ('README-external-screens.md','convert_screen.py'):
        shutil.copy2(HERE/file,out/file)
    featured=['main','options','language','time','information','refresh']
    sheet=Image.new('RGB',(3*379,2*536),'#ddd');d=ImageDraw.Draw(sheet)
    for i,sid in enumerate(featured):
        im=Image.open(out/f'preview-{sid}.png').convert('RGB');im.thumbnail((379,512))
        xx=(i%3)*379;yy=(i//3)*536;d.text((xx+8,yy+4),sid,fill='black');sheet.paste(im,(xx,yy+24))
    sheet.save(out/'preview-overview.png')
    print(json.dumps({'image':str(out/manifest['image_filename']),'sha256':manifest['output_sha256'],
                     'size':len(image),'verification':tested},ensure_ascii=False),flush=True)

if __name__=='__main__':main()
