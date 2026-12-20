"""Build an offline search page from the exact code table in the compiled source."""
from pathlib import Path
import json,html
HERE=Path(__file__).resolve().parent
def create():
    src=(HERE/'catalog.c').read_text('utf8')
    codes=json.loads('['+src.split('static const char*keys[]={')[1].split('};')[0]+']')
    titles=json.loads('['+src.split('static const U16*names[]={')[1].split('};')[0].replace('u"','"')+']')
    std=set((HERE/'fb2-schema-codes.txt').read_text().splitlines())
    assert len(set(codes))==len(titles)==224 and len(std)==186 and std<=set(codes)
    rows=''.join(f'<tr data-kind="{int(k in std)}"><td>{html.escape(t)}</td><td><code>{html.escape(k)}</code></td><td>{"FB2" if k in std else "Доп."}</td></tr>' for k,t in sorted(zip(codes,titles),key=lambda p:p[1].casefold()))
    page="""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Жанры FB2 · DEXP S31</title>
<style>
*{box-sizing:border-box}body{max-width:870px;margin:0 auto;padding:30px 16px 70px;background:#faf9f5;color:#182b30;font:16px/1.5 system-ui,sans-serif}
header{color:#28645b;letter-spacing:2px;font:bold 13px monospace}h1{font: bold 38px Georgia,serif;margin:12px 0}
p{max-width:72ch;margin:12px 0;color:#435558}a{color:#125f53}section{display:flex;flex-wrap:wrap;gap:8px;align-items:center;position:sticky;top:0;padding:14px 0;background:#faf9f5}
input,select{padding:10px;font:inherit;border:1px solid #aebdb9;border-radius:6px;color:inherit;background:white}
input{flex:1;min-width:190px}output{min-width:96px;text-align:right;font-size:14px}table{width:100%;border-collapse:collapse;text-align:left}
td,th{padding:10px 8px;border-bottom:1px solid #d6dfdb}th{color:white;background:#235950;font-size:14px}td:last-child{font-size:13px;color:#496467}
code{font:15px monospace;color:#1b534d;overflow-wrap:anywhere}tr:hover{background:#e8f1ec}
@media(max-width:550px){body{font-size:14px}code{font-size:12px}td,th{padding:9px 4px}td{overflow-wrap:anywhere}td:first-child{width:48%}}
</style>
<header>DEXP S31 / R12.4</header><h1>Жанры FB2</h1>
<p>В <a href="https://github.com/gribuser/fb2/blob/master/FictionBookGenres.xsd">схеме FB2</a> перечислено 186 кодов. Читалка также переводит 38 дополнительных. Можно искать по части названия или кода.</p>
<section><input type="search" aria-label="Поиск" placeholder="Например, физика или sci_phys" id="query"><select id="group" aria-label="Группа"><option value="">Все коды</option><option value="1">Из схемы FB2</option><option value="0">Дополнительные</option></select><output id="result">224 из 224</output></section>
<table><thead><tr><th>Название</th><th>Код в книге</th><th>Группа</th></tr></thead><tbody>ROWS</tbody></table>
<p id="none" hidden>Совпадений нет. Если код отсутствует в словаре, библиотека покажет его без перевода.</p>
<p>Для применения новых переводов обновите каталог. Если у книги несколько жанров, она появится в нескольких группах. Книги без жанра находятся в конце списка.</p>
<script>
const q=document.querySelector('#query'),g=document.querySelector('#group'),rows=[...document.querySelectorAll('tbody tr')];
const norm=s=>s.toLowerCase().replaceAll('ё','е').replaceAll('_',' ').trim();
function show(){let n=0;const key=norm(q.value);for(const r of rows){
r.hidden=(g.value!==''&&g.value!==r.dataset.kind)||!norm(r.cells[0].textContent+' '+r.cells[1].textContent).includes(key);
if(!r.hidden)n++}document.querySelector('#result').textContent=n+' из '+rows.length;document.querySelector('#none').hidden=n!==0}
q.oninput=g.onchange=show;show()
</script></html>"""
    (HERE/'GENRES.html').write_text(page.replace('ROWS',rows),'utf8')
if __name__=='__main__':create()
