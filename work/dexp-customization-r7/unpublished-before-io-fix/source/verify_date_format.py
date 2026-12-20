"""Check date selection, canvas output and project round-trip in isolated Edge."""
import json
from pathlib import Path
import shutil
import tempfile
import threading
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright
import server

ROOT=Path(__file__).resolve().parent


def main():
    with tempfile.TemporaryDirectory(prefix='date-check-',dir=ROOT) as folder:
        temporary=Path(folder).resolve()
        assert temporary.is_relative_to(ROOT.resolve())
        original=server.HERE;server.HERE=temporary
        shutil.copytree(ROOT/'static',temporary/'static')
        (temporary/'projects').mkdir()
        http=ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path='C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless=True,timeout=20000)
                page=browser.new_page(viewport={'width':1600,'height':1000})
                errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
                page.goto(f'http://127.0.0.1:{http.server_port}',wait_until='networkidle')
                page.wait_for_function("()=>typeof config!=='undefined' && config && info.date_format_version===1")
                assert page.locator('#dateSeparator').input_value()=='-'
                page.evaluate("()=>{window.dateDrawn=[];window.realFillText=ctx.fillText.bind(ctx);ctx.fillText=(text,...args)=>{dateDrawn.push(text);return realFillText(text,...args)}}")
                page.locator('#dateSeparator').select_option('.')
                assert page.evaluate('config.date_separator')=='.'
                for mode in ['12','24']:
                    page.evaluate('dateDrawn=[]')
                    page.locator('#clockPreview').select_option(mode)
                    assert page.evaluate("dateDrawn.includes('01.01.2026')")
                    assert not page.locator('#save').is_disabled()
                page.locator('#save').click()
                page.wait_for_function("()=>document.getElementById('status').textContent==='Проект сохранён'")
                saved=page.locator('#saved').input_value()
                document=json.loads((temporary/'projects'/(saved+'.json')).read_text(encoding='utf-8'))
                assert document['config']['date_separator']=='.'
                page.locator('#dateSeparator').select_option('-')
                page.locator('#saved').select_option(saved)
                page.wait_for_function("()=>config.date_separator==='.' && document.getElementById('status').textContent==='Проект открыт'")
                assert page.locator('#dateSeparator').input_value()=='.'
                page.evaluate("const old=clone(config);delete old.date_separator;load(old)")
                assert page.locator('#dateSeparator').input_value()=='-'
                assert not errors,errors
                browser.close()
        finally:
            http.shutdown();http.server_close();thread.join();server.HERE=original
    result={'date_select':True,'preview_12h':True,'preview_24h':True,'save_reload':True,'legacy_project':True,'page_errors':errors}
    (ROOT/'verification'/'date-format-ui.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result),flush=True)


if __name__=='__main__':main()
