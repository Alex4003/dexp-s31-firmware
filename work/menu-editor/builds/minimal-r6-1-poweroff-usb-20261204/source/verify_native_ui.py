"""Real browser check of the editor against its own isolated local server."""
import json
from pathlib import Path
import shutil
import tempfile
import threading
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright
import server

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'verification'

def main():
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='ui-check-',dir=ROOT) as folder:
        original=server.HERE;server.HERE=Path(folder)
        shutil.copytree(ROOT/'static',server.HERE/'static')
        http=ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path='C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless=True,timeout=20000)
                page=browser.new_page(viewport={'width':1600,'height':1000})
                errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
                page.goto(f'http://127.0.0.1:{http.server_port}',wait_until='networkidle',timeout=20000)
                page.wait_for_function("()=>typeof config !== 'undefined' && config && graphicCatalog.length===672")
                page.locator('#optionsView').click()
                page.wait_for_function("()=>nativeCache?.screen==='options'")
                assert page.locator('#optionsGeometry').count()==0
                assert page.locator('#nativeSelectionSettings').is_visible()
                assert not page.locator('#save').is_disabled()
                def rendered():page.wait_for_function("()=>nativeCache?.key===nativeWanted && nativeCache?.screen===screenPath.at(-1)",timeout=20000)
                # The reported add/delete and main/back sequence must change
                # real pixels and never move the full-screen root window.
                page.locator('#guides').uncheck();rendered()
                plain=page.locator('#screen').evaluate('(c)=>c.toDataURL()')
                page.locator('#graphicType').select_option('resource');page.locator('#graphicAdd').click();rendered()
                assert page.locator('#screen').evaluate('(c)=>c.toDataURL()')!=plain
                page.locator('#graphicDelete').click();rendered()
                assert page.locator('#screen').evaluate('(c)=>c.toDataURL()')==plain
                page.locator('#homeView').click();page.locator('#optionsView').click();rendered()
                assert page.locator('#screen').evaluate('(c)=>c.toDataURL()')==plain
                box=page.locator('#screen').bounding_box();sx=box['width']/758;sy=box['height']/1024
                page.mouse.move(box['x']+400*sx,box['y']+900*sy);page.mouse.down();page.mouse.move(box['x']+480*sx,box['y']+940*sy,steps=6);page.mouse.up()
                assert page.evaluate('nativeWindow().x===0 && nativeWindow().y===0')
                page.locator('#elementPicker').select_option('options_window')
                page.locator('#elementFields input[aria-label="X"]').fill('100')
                assert page.evaluate('nativeWindow().x')==0
                # Repair an old project already damaged by an earlier drag.
                page.evaluate("config.options_layout.options_window={x:25,y:10};nativeChanged()")
                page.locator('#nativeGeometryRepair').wait_for(state='visible');page.locator('#nativeGeometryRepair').click();rendered()
                assert page.evaluate('nativeWindow().x===0 && nativeWindow().y===0')
                page.locator('#nativePreviewLanguage').select_option('1');rendered()
                assert page.evaluate("nativeEffective(screens.options.elements.find(e=>e.key==='options_row_0')).text")=='Refresh mode'
                english=page.locator('#screen').evaluate('(c)=>c.toDataURL()')
                page.locator('#elementPicker').select_option('options_row_0')
                page.locator('#elementFields textarea').fill('MY CAPTION');rendered()
                page.locator('#nativePreviewLanguage').select_option('9');rendered()
                assert page.evaluate("nativeEffective(screens.options.elements.find(e=>e.key==='options_row_0')).text")=='MY CAPTION'
                page.get_by_role('button',name='Вернуть штатный перевод',exact=True).click();rendered()
                assert page.evaluate("nativeEffective(screens.options.elements.find(e=>e.key==='options_row_0')).text")!='MY CAPTION'
                assert page.locator('#screen').evaluate('(c)=>c.toDataURL()')!=english
                page.locator('#elementPicker').select_option('options_plate_0')
                page.locator('#elementFields select[aria-label="Форма заголовка"]').select_option('rect');rendered()
                rect=page.locator('#screen').evaluate('(c)=>c.toDataURL()')
                page.locator('#elementFields select[aria-label="Форма заголовка"]').select_option('stock');rendered()
                assert page.locator('#screen').evaluate('(c)=>c.toDataURL()')!=rect
                page.locator('#elementFields select[aria-label="Форма заголовка"]').select_option('rect');rendered()
                page.locator('#elementFields select[aria-label="Картинка"]').select_option('resource:'+str(0xb253));rendered()
                assert page.evaluate('config.options_layout.options_plate_0.header_shape')=='stock'
                page.locator('#elementFields select[aria-label="Картинка"]').select_option('resource:'+str(0xb23c));rendered()
                page.locator('#elementFields select[aria-label="Форма заголовка"]').select_option('rect');rendered()
                page.locator('#elementPicker').select_option('options_icon_1');rendered()
                icon=page.locator('#screen').evaluate('(c)=>c.toDataURL()');page.locator('#hideNativeElement').click();rendered()
                assert page.locator('#screen').evaluate('(c)=>c.toDataURL()')!=icon
                page.locator('#homeView').click();page.locator('#optionsView').click();rendered()
                assert page.evaluate("nativeEffective(screens.options.elements.find(e=>e.key==='options_icon_1')).visible") is False
                page.locator('#hideNativeElement').click();rendered()
                assert page.locator('#screen').evaluate('(c)=>c.toDataURL()')==icon
                page.locator('#fontSettings>summary').click();assert page.locator('#textContrast').is_visible()
                page.locator('#textContrast').select_option('enhanced');rendered()
                assert page.evaluate('config.text.contrast')=='enhanced'
                page.locator('#textContrast').select_option('normal');rendered()
                page.locator('#previewSelection').select_option('3')
                page.locator('#elementPicker').select_option('options_row_3')
                page.locator('#elementFields input[aria-label="Размер текста"]').fill('22')
                page.locator('#elementFields input[aria-label="Размер при выделении · 0 как обычный"]').fill('40')
                page.locator('#elementEditState').select_option('selected')
                page.locator('#elementFields input[aria-label="Размер текста"]').fill('44')
                assert page.evaluate('config.options_layout.options_row_3.selected.font_size')==44
                page.locator('#elementPicker').select_option('options_marker_3')
                assert page.locator('#graphicReplacementResource').input_value()==str(0xb259)
                page.locator('#elementFields select[aria-label="Картинка"]').select_option('resource:'+str(0xb253))
                page.locator('#elementFields select[aria-label="Картинка при выделении"]').select_option('resource:'+str(0xb252))
                assert page.evaluate("nativeEffective(screens.options.elements.find(e=>e.key==='options_marker_3'),'options',3).resource_id")==0xb252
                # Exercise a click on the native image on the actual canvas.
                page.locator('#guides').uncheck()
                canvas=page.locator('#screen');box=canvas.bounding_box()
                page.mouse.click(box['x']+694/758*box['width'],box['y']+367/1024*box['height'])
                assert page.locator('#elementPicker').input_value()=='options_marker_3'
                assert page.locator('#graphicReplacementResource').input_value()==str(0xb252)
                page.get_by_role('button',name='Открыть Питание',exact=True).click()
                page.get_by_role('button',name='Открыть Автовыключение',exact=True).click()
                page.wait_for_function("()=>nativeCache?.screen==='shutdown'")
                assert not page.locator('#previewTimeWrap').is_visible()
                page.locator('#previewSelection').select_option('2')
                page.locator('#elementPicker').select_option('shutdown_choice_2')
                page.locator('#elementFields input[aria-label="Размер текста"]').fill('36')
                page.locator('#graphicType').select_option('text')
                page.locator('#graphicAdd').click()
                assert page.evaluate('graphicCurrent().screen')=='shutdown'
                page.locator('#graphicFields textarea').fill('Новый элемент окна')
                assert page.evaluate('graphicCurrent().text')=='Новый элемент окна'
                # Visit every page/state, waiting for the real shared renderer.
                states=0
                for sid in page.evaluate('Object.keys(screens)'):
                    page.evaluate('(sid)=>nativeShow([sid])',sid)
                    rendered();underline=page.locator('#screen').evaluate('(c)=>c.toDataURL()')
                    page.locator('#nativeFocusMode').select_option('frame');rendered()
                    # Common settings must be available without selecting a
                    # separate focus element in the advanced inspector.
                    page.locator('#nativeSelectionScope').select_option('screen')
                    page.locator('#nativeSelectionStroke').fill('5')
                    page.locator('#nativeSelectionAnchor').select_option('text')
                    page.locator('#nativeSelectionOffsetX').fill('-9')
                    page.locator('#nativeSelectionOffsetY').fill('7')
                    page.locator('#nativeSelectionWidth').fill('240')
                    page.locator('#nativeSelectionHeight').fill('60')
                    page.locator('#nativeSelectionFontSelected').fill('36');rendered()
                    assert not page.locator('#save').is_disabled()
                    assert page.evaluate("()=>nativeSelectionTargets().focus.every(e=>{const s=nativeEffective(e,screenPath.at(-1),e.owner_index);return s.stroke===5&&s.offset_x===-9&&s.offset_y===7&&s.width===240&&s.height===60})")
                    assert page.evaluate("()=>nativeSelectionTargets().text.every(e=>nativeEffective(e,screenPath.at(-1),e.owner_index).font_size===36)")
                    # Applying only to the selected item must preserve peers.
                    page.locator('#previewSelection').select_option('0')
                    page.locator('#nativeSelectionScope').select_option('item')
                    page.locator('#nativeSelectionStroke').fill('3')
                    page.locator('#nativeSelectionFontSelected').fill('42');rendered()
                    assert page.evaluate("()=>nativeSelectionTargets().text.every(e=>nativeEffective(e,screenPath.at(-1),e.owner_index).font_size===42)")
                    if sid!='information':
                        page.locator('#previewSelection').select_option('1')
                        assert page.locator('#nativeSelectionStroke').input_value()=='5'
                        assert page.locator('#nativeSelectionFontSelected').input_value()=='36'
                        page.locator('#previewSelection').select_option('0')
                    page.locator('#nativeSelectionScope').select_option('screen')
                    page.locator('#nativeSelectionStroke').fill('5')
                    page.locator('#nativeSelectionFontSelected').fill('36')
                    page.locator('#nativeSelectionFontSelected').fill('0');rendered()
                    assert page.evaluate("()=>nativeSelectionTargets().text.every(e=>nativeEffective(e,screenPath.at(-1),e.owner_index).font_size===nativeEffective(e,screenPath.at(-1),-1).font_size)")
                    page.locator('#nativeSelectionFontSelected').fill('36');rendered()
                    assert page.locator('#screen').evaluate('(c)=>c.toDataURL()')!=underline
                    assert page.evaluate("()=>screens[screenPath.at(-1)].elements.filter(e=>e.only_selected).every(e=>nativeEffective(e,screenPath.at(-1),e.owner_index).focus_mode==='frame')")
                    focus_key=page.evaluate("()=>screens[screenPath.at(-1)].elements.find(e=>e.only_selected).key")
                    page.locator('#elementPicker').select_option(focus_key)
                    assert page.locator('#elementFields select[aria-label="Форма этого выделения"]').input_value()=='frame'
                    page.locator('#elementFields select[aria-label="Форма этого выделения"]').select_option('fill');rendered()
                    assert page.locator('#nativeFocusMode').input_value()==('fill' if sid=='information' else '')
                    page.locator('#nativeFocusMode').select_option('frame');rendered()
                    # The UI's hit/inspector geometry must match the compiler.
                    matched=page.evaluate("""async()=>{
                      const sid=screenPath.at(-1),e=screens[sid].elements.find(e=>e.only_selected),s=nativeEffective(e,sid,e.owner_index);
                      return {key:e.key,style:s};
                    }""")
                    from native_screens import style,element_map
                    c=page.evaluate('config');expected=style(c,element_map()[matched['key']][1],0)
                    assert {k:matched['style'][k] for k in ('x','y','width','height','fill','stroke')}=={k:expected[k] for k in ('x','y','width','height','fill','stroke')}
                    if sid=='options':
                        # Dragging and absolute inspector coordinates retain
                        # the relative anchor rather than detaching the box.
                        page.locator('#elementEditState').select_option('normal')
                        s=page.evaluate("nativeEffective(screens.options.elements.find(e=>e.key==='options_focus_0'),'options',0)")
                        canvas=page.locator('#screen');canvas.scroll_into_view_if_needed();rect=canvas.bounding_box();sx=rect['width']/758;sy=rect['height']/1024
                        x=rect['x']+(s['x']+1)*sx;y=rect['y']+(s['y']+s['height']/2)*sy
                        page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+12*sx,y+8*sy,steps=6);page.mouse.up();rendered()
                        rec=page.evaluate('config.options_layout.options_focus_0')
                        assert abs(rec['offset_x']-3)<=1 and abs(rec['offset_y']-15)<=1
                        assert 'x' not in rec and 'y' not in rec
                        x_input=page.locator('#elementFields input[aria-label="X"]');x_input.fill(str(int(x_input.input_value())+10));rendered()
                        rec=page.evaluate('config.options_layout.options_focus_0');assert 'x' not in rec
                        before=page.evaluate("nativeEffective(screens.options.elements.find(e=>e.key==='options_focus_0'),'options',0).x")
                        page.locator('#elementPicker').select_option('options_row_0')
                        x_input=page.locator('#elementFields input[aria-label="X"]');x_input.fill(str(int(x_input.input_value())+20));rendered()
                        assert page.evaluate("nativeEffective(screens.options.elements.find(e=>e.key==='options_focus_0'),'options',0).x")==before+20
                        page.locator('#nativeSelectionOffsetX').fill('-9');page.locator('#nativeSelectionOffsetY').fill('7');rendered()
                    for index in range(page.evaluate('(sid)=>screens[sid].selections.length',sid)):
                        page.locator('#previewSelection').select_option(str(index))
                        page.wait_for_function("()=>nativeCache?.key===nativeWanted && nativeCache?.screen===screenPath.at(-1)",timeout=20000)
                        states+=1
                page.evaluate("nativeShow(['options','power','shutdown'])")
                page.locator('#projectName').fill('Проверка всех экранов')
                page.locator('#save').click()
                page.wait_for_function("()=>document.getElementById('status').textContent==='Проект сохранён'")
                saved=page.locator('#saved').input_value();before=page.evaluate('JSON.stringify(config)')
                page.locator('#preset').select_option('frame')
                page.locator('#saved').select_option(saved)
                page.wait_for_function("()=>document.getElementById('status').textContent==='Проект открыт'")
                assert json.loads(before)==page.evaluate('config')
                page.wait_for_function("()=>nativeCache?.key===nativeWanted")
                page.screenshot(path=str(OUT/'native-ui.png'),full_page=True)
                page.locator('#nativeSelectionSettings').screenshot(path=str(OUT/'selection-settings-panel.png'))
                assert not errors,errors
                result={'browser':'Microsoft Edge headless','states_visited':states,'save_reopen_equal':True,'image_canvas_binding':True,'modal_element':True,'normal_selected_fonts_icons':True,'stock_add_delete_real_pixels':True,'main_back_keeps_preview':True,'blank_drag_safe':True,'window_clamped_and_repaired':True,'language_preview_custom_restore':True,'rect_stock_header':True,'native_image_hide_restore_pixels':True,'global_contrast_accessible':True,'focus_modes_all_12_screens':True,'focus_geometry_matches_compiler':True,'common_selection_panel_all_12_screens':True,'thickness_offsets_dimensions':True,'selected_font_inherit_and_override':True,'scope_screen_and_item':True,'page_errors':errors}
                (OUT/'native-ui.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
                print(json.dumps(result,ensure_ascii=False),flush=True)
                browser.close()
        finally:
            http.shutdown();http.server_close();server.HERE=original

if __name__=='__main__':main()
