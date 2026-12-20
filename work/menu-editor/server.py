"""Local editor. Start with python server.py --open. Bound to loopback only."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
import argparse
import datetime
import json
import mimetypes
import re
import secrets
import threading
import webbrowser
import base64
from io import BytesIO
import graphics_firmware as graphics
import native_screens as native
import fonts_firmware as fonts
import native_localization as l10n
from firmware import DEFAULT, LABELS, MAX_PROJECT_BYTES, frame_preset, validate, build, image_filename

HERE=Path(__file__).resolve().parent
TOKEN=secrets.token_urlsafe(32)
LOCK=threading.Lock()
STATUS={'state':'idle','message':'Готов к работе'}

def identifier():return datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)

def safe_id(value):
    if not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',value):raise ValueError('Неверное имя проекта')
    return value

def run_build(c,job):
    def progress(message):
        with LOCK:STATUS.update(message=message)
    try:
        manifest=build(c,HERE/'builds'/job,progress)
        with LOCK:STATUS.update(state='done',message='Образ собран и проверен',sha256=manifest['output_sha256'],job=job,baseline=manifest['baseline_byte_exact'],image_filename=manifest['image_filename'])
    except Exception as e:
        message=('Недостаточно оперативной памяти для сборки. Закройте лишние приложения и повторите.'
                 if isinstance(e,MemoryError) else str(e) or type(e).__name__)
        with LOCK:STATUS.update(state='error',message=message)

class Handler(BaseHTTPRequestHandler):
    def reply(self,data,status=200):
        raw=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(raw)
    def allowed_host(self):return self.headers.get('Host') in [f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}']
    def do_GET(self):
        try:
            if not self.allowed_host():return self.reply({'error':'Неверный Host'},403)
            url=urlsplit(self.path);p=url.path
            if p=='/api/info':return self.reply({'app':'dexp-menu-editor','date_format_version':1,'theme_version':1,'native_version':5,'native_languages':l10n.LANGUAGES,'native_strings':l10n.strings(),'graphics_version':2,'fonts_version':1,'font_slots':fonts.catalog(),'max_font_bytes':2*1024*1024,'max_fonts_total_bytes':fonts.MAX_TOTAL_BYTES,'default':DEFAULT,'frame':frame_preset(),'labels':LABELS,'token':TOKEN,'max_project_bytes':MAX_PROJECT_BYTES,'scene_models':native.definitions()})
            if p=='/api/status':
                with LOCK:payload=STATUS.copy()
                return self.reply(payload)
            if p=='/api/projects':
                items=[]
                for f in sorted((HERE/'projects').glob('*.json'),reverse=True):
                    obj=json.loads(f.read_text(encoding='utf-8'));items.append({'id':f.stem,'name':obj['name']})
                return self.reply(items)
            if p=='/api/graphics-resources':return self.reply(graphics.resources())
            if p=='/api/graphics-resource':
                rid=int(parse_qs(url.query).get('id',['0'])[0])
                if not 0xb000<=rid<=0xb29f:raise ValueError('Ресурс: B000–B29F')
                buffer=BytesIO();graphics.resource_image(graphics.original_bitmap(),rid).save(buffer,format='PNG')
                raw=buffer.getvalue()
                self.send_response(200);self.send_header('Content-Type','image/png')
                self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw);return
            if p=='/api/project':
                key=safe_id(parse_qs(url.query).get('id',[''])[0])
                obj=json.loads((HERE/'projects'/(key+'.json')).read_text(encoding='utf-8'));obj['config']=validate(obj['config']);return self.reply(obj)
            if p=='/':file=HERE/'static/index.html'
            elif p in ['/app.js','/graphics.js','/native.js','/fonts.js','/style.css']:file=HERE/'static'/p[1:]
            elif p.startswith('/builds/'):
                parts=p.split('/')
                if len(parts)!=4:raise FileNotFoundError()
                job=safe_id(parts[2])
                folder=HERE/'builds'/job
                versioned=image_filename(job)
                if parts[3] not in (versioned,'firmware.img','manifest.json','project.json','screens.json','SHA256SUMS.txt'):
                    raise FileNotFoundError()
                if not (folder/'manifest.json').is_file():raise FileNotFoundError()
                file=folder/parts[3]
                if parts[3] in (versioned,'firmware.img') and not file.is_file():
                    file=folder/('firmware.img' if parts[3]==versioned else versioned)
            else:raise FileNotFoundError()
            if not file.is_file():raise FileNotFoundError()
            self.send_response(200);self.send_header('Content-Type',mimetypes.guess_type(file.name)[0] or 'application/octet-stream')
            self.send_header('Content-Length',str(file.stat().st_size));self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' data: blob:; script-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'")
            if p.startswith('/builds/'):
                download_name=versioned if file.suffix=='.img' else f'{file.parent.name}-{file.name}'
                self.send_header('Content-Disposition',f'attachment; filename="{download_name}"')
            self.end_headers()
            with file.open('rb') as stream:
                while chunk:=stream.read(1024*1024):self.wfile.write(chunk)
        except FileNotFoundError:self.reply({'error':'Не найдено'},404)
        except (ValueError,KeyError) as e:self.reply({'error':str(e)},400)
    def do_POST(self):
        try:
            origin=self.headers.get('Origin')
            expected={f'http://127.0.0.1:{self.server.server_port}',f'http://localhost:{self.server.server_port}'}
            if not self.allowed_host() or (origin is not None and origin not in expected) or self.headers.get('X-Editor-Token')!=TOKEN:
                return self.reply({'error':'Запрос отклонён'},403)
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=MAX_PROJECT_BYTES:raise ValueError('Некорректный размер запроса')
            body=json.loads(self.rfile.read(length));c=validate(body['config'])
            if self.path=='/api/normalize':return self.reply({'config':c})
            if self.path=='/api/native-preview':
                sid=body.get('screen');index=body.get('selected',0);checked=body.get('checked');fmt=body.get('time_format',1)
                if sid not in native.PAGES or type(index) is not int or not -1<=index<len(native.definitions()[sid]['selections']):raise ValueError('Неверное состояние экрана')
                if checked is not None and (type(checked) is not int or not 0<=checked<max(1,native.definitions()[sid]['checked_count'])):raise ValueError('Неверное выбранное значение')
                if fmt not in (0,1):raise ValueError('Неверный формат часов')
                language=body.get('language',9)
                if type(language) is not int or not 0<=language<21:raise ValueError('Неверный язык просмотра')
                im=native.preview(c,sid,index,checked,fmt,language);buffer=BytesIO();im.save(buffer,format='PNG')
                return self.reply({'image':base64.b64encode(buffer.getvalue()).decode('ascii')})
            if self.path=='/api/graphics-preview':
                screen=body.get('screen')
                if screen not in graphics.SCREENS:raise ValueError('Неизвестный экран')
                result={}
                for layer in ('back','front'):
                    im=graphics.keyed(graphics.render_layer(c,screen,layer));rgba=im.convert('RGBA')
                    rgba.putalpha(im.point(lambda v:0 if v==127 else 255))
                    buffer=BytesIO();rgba.save(buffer,format='PNG')
                    result[layer]=base64.b64encode(buffer.getvalue()).decode('ascii')
                return self.reply(result)
            if self.path=='/api/save':
                name=body.get('name','Моё меню')
                if not isinstance(name,str) or not 1<=len(name.strip())<=100:raise ValueError('Название: от 1 до 100 символов')
                key=identifier();folder=HERE/'projects';folder.mkdir(exist_ok=True)
                (folder/(key+'.json')).write_text(json.dumps({'name':name.strip(),'config':c},ensure_ascii=False,indent=2),encoding='utf-8')
                return self.reply({'id':key})
            if self.path=='/api/build':
                with LOCK:
                    if STATUS['state']=='running':return self.reply({'error':'Сборка уже выполняется'},409)
                    job=identifier();STATUS.clear();STATUS.update(state='running',message='Запускаю сборку',job=job)
                threading.Thread(target=run_build,args=(c,job),daemon=True).start()
                return self.reply({'job':job},202)
            self.reply({'error':'Неизвестная команда'},404)
        except (ValueError,KeyError,TypeError) as e:self.reply({'error':str(e)},400)
    def log_message(self,*args):pass

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--port',type=int,default=8765);parser.add_argument('--open',action='store_true');args=parser.parse_args()
    url=f'http://127.0.0.1:{args.port}'
    try:server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    except OSError:
        if args.open:
            from urllib.request import urlopen
            try:
                with urlopen(url+'/api/info',timeout=2) as response:existing=json.load(response)
                if existing.get('app')=='dexp-menu-editor':
                    if existing.get('graphics_version')!=2 or existing.get('fonts_version')!=1 or existing.get('native_version')!=5 or existing.get('theme_version')!=1:
                        print('Остановите прежний сервер редактора (Ctrl+C в его окне), затем снова откройте start.cmd.',flush=True)
                        raise SystemExit(1)
                    webbrowser.open(url)
                    raise SystemExit(0)
            except (OSError,ValueError):pass
        raise
    print('DEXP Menu Editor: '+url,flush=True)
    if args.open:webbrowser.open(url)
    try:server.serve_forever()
    except KeyboardInterrupt:server.server_close()
