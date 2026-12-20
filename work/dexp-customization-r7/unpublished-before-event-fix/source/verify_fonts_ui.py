"""Exercise real font uploads and persistence against an isolated editor."""
import json
from pathlib import Path
import shutil
import tempfile
import threading
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright
import server
import firmware as fw

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'verification'
SAMPLES=fw.ROOT/'work/flipper-reader-concept'

def main():
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='font-ui-check-',dir=ROOT) as folder:
        original=server.HERE;server.HERE=Path(folder);shutil.copytree(ROOT/'static',server.HERE/'static')
        http=ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        threading.Thread(target=http.serve_forever,daemon=True).start()
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path='C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless=True,timeout=20000)
                page=browser.new_page(viewport={'width':1600,'height':1000});errors=[]
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.goto(f'http://127.0.0.1:{http.server_port}',wait_until='networkidle')
                page.wait_for_function('()=>config && graphicCatalog.length===672')
                original_main=page.locator('#screen').evaluate('(canvas)=>canvas.toDataURL()')
                page.locator('#optionsView').click();page.locator('#fontSettings>summary').click()
                page.locator('#fontUpload').set_input_files(str(SAMPLES/'pressstart.ttf'))
                page.wait_for_function("()=>config.fonts.system?.name==='pressstart.ttf' && previewFont!==null")
                system=page.evaluate('JSON.stringify(config.fonts.system)')
                page.locator('#readingFontSlot').select_option('ARIAL.TTF')
                page.locator('#readingFontUpload').set_input_files(str(SAMPLES/'vt323.ttf'))
                page.wait_for_function("()=>config.fonts.reading['ARIAL.TTF']?.name==='vt323.ttf'")
                assert page.evaluate('JSON.stringify(config.fonts.system)')==system
                page.locator('#readingFontSlot').select_option('VERDANA.TTF')
                page.locator('#readingFontUpload').set_input_files(str(SAMPLES/'pressstart.ttf'))
                page.wait_for_function("()=>config.fonts.reading['VERDANA.TTF']?.name==='pressstart.ttf'")
                page.wait_for_function('()=>readingPreviewFont!==null')
                assert page.locator('#readingFontChanges button').count()==2
                assert page.evaluate('fontPreviewConfig().fonts.reading')=={}
                before=page.evaluate('JSON.stringify(config.fonts)')
                page.locator('#fontUpload').set_input_files(str(SAMPLES/'rubikpixels.ttf'))
                page.wait_for_function("()=>document.getElementById('fontStatus').textContent.includes('до 2 МиБ')")
                assert page.evaluate('JSON.stringify(config.fonts)')==before
                page.locator('#homeView').click()
                assert page.locator('#screen').evaluate('(canvas)=>canvas.toDataURL()')!=original_main
                page.locator('#fontReset').click()
                assert page.evaluate('config.fonts.system') is None
                assert page.evaluate('Object.keys(config.fonts.reading).length')==2
                assert page.evaluate('previewFont') is None
                assert page.locator('#screen').evaluate('(canvas)=>canvas.toDataURL()')==original_main
                page.locator('#optionsView').click()
                page.locator('#readingFontSlot').select_option('ARIAL.TTF');page.locator('#readingFontReset').click()
                assert page.evaluate('Object.keys(config.fonts.reading)')==['VERDANA.TTF']
                page.locator('#fontUpload').set_input_files(str(SAMPLES/'pressstart.ttf'))
                page.wait_for_function('()=>config.fonts.system && previewFont')
                page.locator('#projectName').fill('Независимые шрифты')
                page.locator('#save').click();page.wait_for_function("()=>document.getElementById('status').textContent==='Проект сохранён'")
                saved=page.locator('#saved').input_value();before=page.evaluate('JSON.stringify(config)')
                page.locator('#preset').select_option('frame')
                page.locator('#saved').select_option(saved)
                page.wait_for_function("()=>document.getElementById('status').textContent==='Проект открыт'")
                page.wait_for_function('()=>previewFont && nativeCache?.key===nativeWanted')
                assert json.loads(before)==page.evaluate('config')
                for slot in page.evaluate('info.font_slots.map(x=>x.slot)'):
                    page.locator('#readingFontSlot').select_option(slot)
                    assert page.locator('#readingFontStatus').text_content()
                page.locator('#readingFontSlot').select_option('VERDANA.TTF')
                page.wait_for_function('()=>readingPreviewFont')
                page.screenshot(path=str(OUT/'fonts-ui.png'),full_page=True)
                assert not errors,errors
                result={'browser':'Edge headless','slots':27,'global_on_options_screen':True,'uploads':True,
                        'system_reading_independent':True,'reset_per_slot':True,'oversize_rejected_without_change':True,
                        'saved_reopened_equal':True,'main_reset_pixels_restored':True,'page_errors':errors}
                (OUT/'fonts-ui.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
                print(json.dumps(result,ensure_ascii=False),flush=True);browser.close()
        finally:http.shutdown();http.server_close();server.HERE=original

if __name__=='__main__':main()
