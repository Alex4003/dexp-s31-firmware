"""Exercise the actual HTTP handlers without network permission requirements."""
import copy
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import firmware as fw
import server
from test_graphics import asset, element
from PIL import Image


def request(path, config=None, token=None):
    handler=object.__new__(server.Handler)
    handler.path=path;handler.server=SimpleNamespace(server_port=8765)
    body=json.dumps({'name':'Проверка графики','config':config,'screen':'main'},ensure_ascii=False).encode()
    handler.headers={'Host':'127.0.0.1:8765','X-Editor-Token':token or server.TOKEN,'Content-Length':str(len(body))}
    handler.rfile=BytesIO(body);handler.wfile=BytesIO();handler.response=None;handler.sent_headers={}
    handler.send_response=lambda status:setattr(handler,'response',status)
    handler.send_header=lambda name,value:handler.sent_headers.update({name:value})
    handler.end_headers=lambda:None
    (handler.do_GET if config is None else handler.do_POST)()
    return handler


class GraphicsApiTests(unittest.TestCase):
    def test_preview_catalog_and_static(self):
        c=copy.deepcopy(fw.DEFAULT);c['graphics']['elements']=[element('text',text='Две\nстроки',font_size=32)]
        preview=request('/api/graphics-preview',c)
        self.assertEqual(preview.response,200)
        self.assertEqual(set(json.loads(preview.wfile.getvalue())),{'back','front'})
        catalog=request('/api/graphics-resources')
        self.assertEqual(len(json.loads(catalog.wfile.getvalue())),672)
        image=request('/api/graphics-resource?id=45650')
        self.assertEqual(image.response,200);self.assertEqual(image.wfile.getvalue()[:8],b'\x89PNG\r\n\x1a\n')
        script=request('/graphics.js')
        self.assertEqual(script.response,200);self.assertIn(b'function graphicsInit',script.wfile.getvalue())
        self.assertIn("img-src 'self' data: blob:",script.sent_headers['Content-Security-Policy'])

    def test_save_reopen_images_order_and_replacements(self):
        c=copy.deepcopy(fw.DEFAULT);c['graphics']['assets']=[asset(Image.new('RGBA',(3,3),(0,0,0,255)))]
        c['graphics']['elements']=[element('image',asset_id='asset1'),element(id='two')]
        c['graphics']['replacements']=[dict(resource_id=0xb252,asset_id='asset1')]
        workspace=server.HERE.resolve()
        with TemporaryDirectory(dir=workspace) as folder,patch.object(server,'HERE',Path(folder)):
            self.assertTrue(Path(folder).resolve().is_relative_to(workspace))
            saved=request('/api/save',c)
            self.assertEqual(saved.response,200)
            key=json.loads(saved.wfile.getvalue())['id']
            reopened=request('/api/project?id='+key)
            self.assertEqual(json.loads(reopened.wfile.getvalue())['config'],fw.validate(c))

    def test_invalid_graphics_and_auth_do_not_save(self):
        c=copy.deepcopy(fw.DEFAULT);c['graphics']['elements']=[element(width=759)]
        self.assertEqual(request('/api/save',c).response,400)
        self.assertEqual(request('/api/save',fw.DEFAULT,'invalid').response,403)
        self.assertEqual(request('/api/graphics-resource?id=1').response,400)


if __name__=='__main__':unittest.main()
