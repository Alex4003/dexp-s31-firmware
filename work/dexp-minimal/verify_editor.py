"""Import/reopen the actual themed project in an isolated headless editor."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright

HERE=Path(__file__).resolve().parent
EDITOR=HERE.parent/'menu-editor';sys.path.insert(0,str(EDITOR))
import server
import native_screens as scenes
from make_project import NAME

def main():
    with tempfile.TemporaryDirectory(prefix='minimal-editor-',dir=HERE) as tmp:
        previous=server.HERE;server.HERE=Path(tmp)
        shutil.copytree(EDITOR/'static',server.HERE/'static')
        http=ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        threading.Thread(target=http.serve_forever,daemon=True).start()
        print('Local editor server ready',flush=True)
        try:
            with sync_playwright() as p:
                print('Starting hidden Edge',flush=True)
                browser=p.chromium.launch(executable_path='C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless=True,timeout=20000)
                page=browser.new_page(viewport={'width':1600,'height':1000});errors=[]
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.goto(f'http://127.0.0.1:{http.server_port}',wait_until='domcontentloaded',timeout=20000)
                page.wait_for_function("()=>typeof config!=='undefined' && config && info.theme_version===1")
                print('Importing actual project',flush=True)
                page.locator('#import').set_input_files(str(EDITOR/'projects'/(NAME+'.json')))
                page.wait_for_function("()=>document.getElementById('status').textContent==='Проект импортирован и сохранён'")
                assert page.evaluate('config.theme')=='minimal'
                assert page.evaluate('config.rows.filter(r=>r.enabled).length')==5
                page.locator('#fontSettings').evaluate('(e)=>e.open=true')
                assert page.locator('#globalTheme').input_value()=='minimal'
                page.locator('#globalTheme').select_option('');assert page.evaluate('config.theme') is None
                page.locator('#globalTheme').select_option('minimal')
                page.locator('#guides').uncheck()
                count=0
                for sid,definition in scenes.definitions().items():
                    print('Preview '+sid,flush=True)
                    path=[sid];parent=scenes.PAGES[sid].get('parent')
                    while parent:
                        path.insert(0,parent);parent=scenes.PAGES[parent].get('parent')
                    page.evaluate('(path)=>nativeShow(path)',path)
                    for index in range(len(definition['selections'])):
                        page.locator('#previewSelection').select_option(str(index))
                        page.wait_for_function("()=>nativeCache?.key===nativeWanted && nativeCache?.screen===screenPath.at(-1)")
                        assert not page.locator('#build').is_disabled(),sid
                        count+=1
                page.locator('#save').click()
                page.wait_for_function("()=>document.getElementById('status').textContent==='Проект сохранён'")
                saved=page.locator('#saved').input_value();before=page.evaluate('config')
                page.locator('#preset').select_option('frame')
                page.locator('#saved').select_option(saved)
                page.wait_for_function("()=>document.getElementById('status').textContent==='Проект открыт'")
                assert page.evaluate('config')==before
                page.evaluate("nativeShow(['options'])")
                page.wait_for_function("()=>nativeCache?.key===nativeWanted && nativeCache?.screen==='options'")
                page.screenshot(path=str(HERE/'editor-project.png'),full_page=True)
                assert not errors,errors
                result={'import_actual_project':True,'theme_toggle_and_save_reopen':True,'five_main_items':True,
                        'native_screens':len(scenes.PAGES),'states_visited':count,'page_errors':errors}
                (HERE/'editor-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
                print(json.dumps(result,ensure_ascii=False),flush=True);browser.close()
        finally:
            http.shutdown();http.server_close();server.HERE=previous

if __name__=='__main__':main()
