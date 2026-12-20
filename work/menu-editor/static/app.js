'use strict';
const $=id=>document.getElementById(id), clone=x=>JSON.parse(JSON.stringify(x));
let info, config, selected=0, busy=false, dirty=false, lastJob=null;
const ctx=$('screen').getContext('2d');
async function api(path,body){const r=await fetch(path,body?{method:'POST',headers:{'Content-Type':'application/json','X-Editor-Token':info.token},body:JSON.stringify(body)}:{});const data=await r.json();if(!r.ok)throw Error(data.error||'Ошибка сервера');return data;}
function field(container,title,key,obj,min,max){const label=document.createElement('label');label.append(title);const input=document.createElement('input');input.type='number';input.min=min;input.max=max;input.step=1;input.value=obj[key];input.setAttribute('aria-label',title);input.oninput=()=>{obj[key]=input.valueAsNumber;dirty=true;if(screenPath.length)inspectElement();draw();};label.append(input);$(container).append(label);}
function statusFields(){
 $('dateSeparator').value=config.date_separator;
 $('statusFields').replaceChildren();const mode=$('clockPreview').value;
 for(const [key,title] of [['time_'+mode,'Часы '+mode+' ч'],['date_'+mode,'Дата '+mode+' ч'],['battery','Батарея']]){for(const axis of ['x','y'])field('statusFields',title+' '+axis.toUpperCase(),axis,config.statusbar[key],0,axis==='x'?(key==='battery'?726:730):(key==='battery'?1008:996));if(key!=='battery'){
   field('statusFields',title+' · размер текста','font_size',config.statusbar[key],16,144);
   field('statusFields',title+' · ширина области','width',config.statusbar[key],16,758);
 }}
}
function fields(){['rowFields','focusFields','dividerFields','headerFields','statusFields','textFields'].forEach(id=>$(id).replaceChildren());const r=config.rows[selected];$('selectedTitle').textContent=info.labels[selected];$('rowLabel').value=r.label;$('rowEnabled').checked=r.enabled;
 [['Размер текста','font_size',32,144],['Размер при выделении','selected_font_size',0,144],['Надпись X','x',48,358],['Надпись Y','y',72,960],['Выделение Y','focus_y',70,1018],['Разделитель Y','divider_y',72,1020]].forEach(a=>field('rowFields',a[0],a[1],r,a[2],a[3]));
 [['Ширина области текста','width',64,708],['Межбуквенный интервал','spacing',0,128]].forEach(a=>field('textFields',a[0],a[1],config.text,a[2],a[3]));
 [['Смещение X','offset_x',-48,64],['Смещение Y','offset_y',-128,128],['Ширина','width',16,726],['Высота','height',1,100],['Толщина рамки','border',1,8]].forEach(a=>field('focusFields',a[0],a[1],config.focus,a[2],a[3]));
 [['Начало X','x',0,740],['Конец X','end',1,758],['Точка','dot',1,4],['Пробел','gap',1,12]].forEach(a=>field('dividerFields',a[0],a[1],config.dividers,a[2],a[3]));
 [['Плашка X','x',0,100],['Плашка Y','y',0,30],['Ширина плашки','width',280,400],['Высота плашки','height',32,70]].forEach(a=>field('headerFields',a[0],a[1],config.header,a[2],a[3]));
 statusFields();
 $('globalTheme').value=config.theme||'';
 $('textContrast').value=config.text.contrast; $('focusMode').value=config.focus.mode;$('divEnabled').checked=config.dividers.enabled;
 $('rows').replaceChildren();info.labels.forEach((label,i)=>{const b=document.createElement('button');b.className=i===selected?'active':'';b.setAttribute('aria-pressed',i===selected);const n=document.createElement('span');n.textContent=String(i+1).padStart(2,'0');b.append(n,config.rows[i].label+(config.rows[i].enabled?'':' · выкл.'));b.onclick=()=>{selected=i;fields();draw();};$('rows').append(b);});}
function problem(){const graphicError=graphicProblem();if(graphicError)return graphicError;for(const r of config.rows)if(r.selected_font_size!==0&&(r.selected_font_size<32||r.selected_font_size>144||!Number.isInteger(r.selected_font_size)))return 'Размер при выделении: 0 (как обычный) или 32–144.';if(config.text.width>255&&config.text.width%4!==0)return 'Ширина области текста выше 255 должна быть кратна 4.';for(const r of config.rows)if(r.enabled&&r.x+config.text.width>758)return 'Область текста выходит за правый край.';const active=config.rows.filter(r=>r.enabled);const renamed=config.rows.some((r,i)=>r.enabled&&r.label!==info.labels[i]),dynamic=active.some(r=>r.selected_font_size&&r.selected_font_size!==r.font_size);if(renamed&&active.reduce((n,r)=>n+2*(r.label.length+1),0)>((dynamic?380:512)-(config.text.contrast==='enhanced'?260:0)))return 'Суммарная длина названий слишком велика: сократите подписи.';if(!active.length)return 'Оставьте включённым хотя бы один пункт.';for(const r of config.rows)if(typeof r.label!=='string'||r.label.length<1||r.label.length>32||r.label.trim()!==r.label||!/^[\x20-\x7eА-Яа-яЁё]+$/.test(r.label))return 'Название: 1–32 символа, русские/латинские буквы, цифры и обычные знаки; без пробелов по краям.';for(const input of document.querySelectorAll('input[type=number]')){if(input.disabled||input.dataset.mixed==='true'&&input.value==='')continue;if(!input.checkValidity()||!Number.isInteger(input.valueAsNumber))return 'Проверьте диапазоны числовых полей.';}for(const pos of Object.values(config.statusbar))if(pos.width!==undefined&&(!Number.isInteger(pos.width)||pos.width<16||pos.width>758||(pos.width>255&&pos.width%4!==0)))return 'Ширина часов и даты: 16–758, выше 255 — кратна 4.';for(const [name,pos] of Object.entries(config.statusbar))for(const axis of ['x','y'])if(!(axis==='x'&&name.startsWith('time'))&&pos[axis]>255&&pos[axis]%4!==0)return 'Координаты даты, батареи и Y выше 255 должны быть кратны 4.';const f=config.focus;for(const r of config.rows){if(r.x+f.offset_x<0||r.x+f.offset_x+f.width>758||r.focus_y+f.offset_y<0||r.focus_y+f.offset_y+f.height>1024)return 'Выделение выходит за край экрана.';}for(let i=1;i<active.length;i++){if(active[i].y<active[i-1].y+40)return 'Надписи расположены слишком близко.';if(active[i].focus_y<active[i-1].focus_y+f.height)return 'Области выделения пересекаются.';}if(config.dividers.x>=config.dividers.end)return 'Конец разделителя должен быть правее начала.';return '';}
let screens={},screenPath=[],elementKey='',selectionByScreen={};
function showScreen(path){nativeShow(path);}
function screenElements(id){return nativeElements(id);}
function inspectElement(){nativeInspect();}
function drawOptions(){nativeDraw();}

function screenPoint(event) {
  const rect=$('screen').getBoundingClientRect();
  return {x:(event.clientX-rect.left)*758/rect.width,y:(event.clientY-rect.top)*1024/rect.height};
}
function clampPosition(value, min, max, encoded=false) {
  if(min>max)return null;
  const clamped=Math.max(min,Math.min(max,Math.round(value)));
  if(!encoded||clamped<=255)return clamped;
  return Math.max(min,Math.min(Math.floor(max/4)*4,Math.round(clamped/4)*4));
}

function homeDragTarget(x,y) {
  const {rows,header,focus,dividers,text,statusbar}=config;
  const mode=$('clockPreview').value;
  const family=previewFont?'DexpUploaded, Verdana, sans-serif':'Verdana, sans-serif';
  const active=rows.map((row,index)=>({row,index})).filter(({row})=>row.enabled);
  const hit=(left,top,width,height,padding=0)=>
    x>=left-padding&&x<=left+width+padding&&y>=top-padding&&y<=top+height+padding;
  const widthOf=(label,size,spacing=0)=>{
    ctx.save();ctx.font=size+'px '+family;
    const width=spacing===0?ctx.measureText(label).width:
      Array.from(label).reduce((sum,ch)=>sum+ctx.measureText(ch).width+spacing,-spacing);
    ctx.restore();return Math.max(12,width);
  };
  const move=(obj,key,value,min,max,encoded=false)=>{
    const next=clampPosition(value,min,max,encoded);
    if(next!==null)obj[key]=next;
  };
  const current=rows[selected];
  if(current.enabled){
    const left=current.x+focus.offset_x,top=current.focus_y+focus.offset_y;
    const edge=Math.max(6,focus.border+2);
    const border=focus.mode==='underline'||Math.min(
      Math.abs(x-left),Math.abs(x-left-focus.width),Math.abs(y-top),Math.abs(y-top-focus.height)
    )<=edge;
    if(border&&hit(left,top,focus.width,focus.height,5)){
      const position=active.findIndex(({row})=>row===current);
      const start=current.focus_y;
      return {resource_id:0xb1fd,move:(_dx,dy)=>move(current,'focus_y',start+dy,
        Math.max(70,-focus.offset_y,(active[position-1]?.row.focus_y??-Infinity)+focus.height),
        Math.min(1018,1024-focus.height-focus.offset_y,(active[position+1]?.row.focus_y??Infinity)-focus.height))};
    }
  }
  for(let i=active.length-1;i>=0;i--){
    const {row,index}=active[i];
    const size=(index===selected&&row.selected_font_size)||row.font_size;
    if(hit(row.x,row.y,Math.min(text.width,widthOf(row.label,size,text.spacing)),size,3)){
      const startX=row.x,startY=row.y;
      return {index,move:(dx,dy)=>{
        move(row,'x',startX+dx,Math.max(48,-focus.offset_x),
          Math.min(358,758-text.width,758-focus.width-focus.offset_x));
        move(row,'y',startY+dy,Math.max(72,(active[i-1]?.row.y??-Infinity)+40),
          Math.min(960,(active[i+1]?.row.y??Infinity)-40));
      }};
    }
  }
  if(dividers.enabled){
    const i=active.findIndex(({row})=>hit(dividers.x,row.divider_y,dividers.end-dividers.x,dividers.dot,5));
    if(i>=0){
      const {row,index}=active[i],start=row.divider_y;
      return {index,move:(_dx,dy)=>move(row,'divider_y',start+dy,
        Math.max(72,(active[i-1]?.row.divider_y??-Infinity)+1),
        Math.min(1020,(active[i+1]?.row.divider_y??Infinity)-1))};
    }
  }
  const statusItems=[
    ['battery',32,16],
    ['date_'+mode,null],
    ['time_'+mode,null]
  ];
  for(const [key,fixedWidth,fixedHeight] of statusItems){
    const pos=statusbar[key];
    const label=key.startsWith('date')?['01','01','2026'].join(config.date_separator):mode==='24'?'14:35':'02:35(pm)';
    const width=fixedWidth??Math.min(pos.width,758-pos.x,widthOf(label,pos.font_size));
    const height=fixedHeight??pos.font_size;
    if(!hit(pos.x,pos.y,width,height,4))continue;
    const startX=pos.x,startY=pos.y;
    return {move:(dx,dy)=>{
      move(pos,'x',startX+dx,0,key==='battery'?726:730,!key.startsWith('time'));
      move(pos,'y',startY+dy,0,key==='battery'?1008:996,true);
    }};
  }
  if(hit(header.x,header.y,header.width,header.height)){
    const startX=header.x,startY=header.y;
    return {resource_id:0xb1f8,move:(dx,dy)=>{
      move(header,'x',startX+dx,0,100);
      move(header,'y',startY+dy,0,Math.min(30,72-header.height));
    }};
  }
  return null;
}

let elementDrag=null;
$('screen').addEventListener('pointerdown',event=>{
  if(!config||elementDrag||event.button!==0)return;
  const {x,y}=screenPoint(event);
  const graphic=graphicHit(x,y);
  if(graphic){
    graphicSelected=graphic.id;graphicsControls();if(graphic.type==='resource')nativeBindImage(null,{resource_id:graphic.resource_id});
    elementDrag={id:event.pointerId,graphicId:graphic.id,x:graphic.x,y:graphic.y,startX:x,startY:y};
    $('screen').setPointerCapture(event.pointerId);draw();return;
  }
  if(!screenPath.length){
    const target=homeDragTarget(x,y);
    if(!target)return;
    if(target.resource_id)nativeBindImage(null,{resource_id:target.resource_id});
    if(target.index!==undefined){selected=target.index;fields();}
    elementDrag={id:event.pointerId,homeMove:target.move,startX:x,startY:y};
    $('screen').setPointerCapture(event.pointerId);
    draw();return;
  }
  const item=screenElements(screenPath.at(-1)).reverse().find(({style:s,drawn})=>
    drawn&&x>=s.x&&x<=s.x+s.width&&y>=s.y&&y<=s.y+s.height);
  if(!item)return;
  elementKey=item.key;graphicSelected='';if(item.owner_index!==undefined){selectionByScreen[screenPath.at(-1)]=item.owner_index;nativeNavigation();}
  inspectElement();
  // Blank space belongs to the window; dragging it must not move the screen.
  if(item.shape==='window'&&x>item.style.x+8&&x<item.style.x+item.style.width-8&&y>item.style.y+8&&y<item.style.y+item.style.height-8){draw();return;}
  elementDrag={id:event.pointerId,key:item.key,x:item.local_style.x,y:item.local_style.y,state:nativeEditState,startX:x,startY:y,focus:item.only_selected,offsetX:item.local_style.offset_x??0,offsetY:item.local_style.offset_y??0};
  $('screen').setPointerCapture(event.pointerId);
  inspectElement();draw();
});
$('screen').addEventListener('pointermove',event=>{
  const drag=elementDrag;
  if(!drag||drag.id!==event.pointerId)return;
  const point=screenPoint(event);
  const dx=point.x-drag.startX,dy=point.y-drag.startY;
  if(!drag.moved&&Math.hypot(dx,dy)<5)return;
  drag.moved=true;
  if(drag.graphicId){
    const e=graphicData().elements.find(e=>e.id===drag.graphicId);
    e.x=Math.max(-758,Math.min(757,Math.round(drag.x+dx)));
    e.y=Math.max(-1024,Math.min(1023,Math.round(drag.y+dy)));
    dirty=true;graphicPreview=null;draw();return;
  }
  if(drag.homeMove){
    drag.homeMove(dx,dy);
    dirty=true;draw();return;
  }
  const saved=config.options_layout[drag.key]??={};
  const target=drag.state==='selected'?(saved.selected??={}):saved;
  if(drag.focus){
    target.offset_x=Math.max(-758,Math.min(758,Math.round(drag.offsetX+dx)));
    target.offset_y=Math.max(-1024,Math.min(1024,Math.round(drag.offsetY+dy)));
    nativeSelectionControls();
  }else{
    target.x=nativeGeometry(drag.key,'x',Math.max(-758,Math.min(757,Math.round(drag.x+dx))),drag.state);
    target.y=nativeGeometry(drag.key,'y',Math.max(-1024,Math.min(1023,Math.round(drag.y+dy))),drag.state);
  }
  dirty=true;nativeWanted='';draw();
});
for(const event of ['pointerup','pointercancel','lostpointercapture']){
  $('screen').addEventListener(event,pointer=>{
    if(!elementDrag||elementDrag.id!==pointer.pointerId)return;
    const moved=elementDrag.moved;
    const graphic=elementDrag.graphicId;
    elementDrag=null;
    if(graphic){graphicsControls();draw();return;}
    if(screenPath.length)inspectElement();
    else if(moved){fields();draw();}
  });
}

function draw(){$('sizeValue').textContent='Размер '+config.rows[selected].font_size+' = 0x'+config.rows[selected].font_size.toString(16).toUpperCase()+' · штатный 32 = 0x20';const error=problem();$('validation').textContent=error;$('build').disabled=busy||!!error;$('save').disabled=!!error;
ctx.fillStyle='#fff';ctx.fillRect(0,0,758,1024);const h=config.header,d=config.dividers,f=config.focus;const family=previewFont?'DexpUploaded, Verdana, sans-serif':'Verdana, sans-serif';if(screenPath.length){drawOptions(family);return;}ctx.fillStyle='#000';ctx.fillRect(h.x,h.y,h.width,h.height);
if(d.enabled&&d.dot+d.gap>0)for(const r of config.rows.filter(r=>r.enabled))for(let x=d.x;x<d.end;x+=d.dot+d.gap)ctx.fillRect(x,r.divider_y,Math.min(d.dot,d.end-x),d.dot);
graphicsDraw('back','main');
ctx.textBaseline='top';ctx.font='32px '+family;ctx.fillStyle='white';ctx.fillText('Меню',48,20);const mode=$('clockPreview').value,s=config.statusbar,t=s['time_'+mode],date=s['date_'+mode],battery=s.battery;ctx.fillStyle='black';const statusWarnings=[];
function statusText(text,pos,label){
  ctx.save();
  ctx.font=pos.font_size+'px '+family;
  const available=Math.max(0,Math.min(pos.width,758-pos.x));
  if(ctx.measureText(text).width>available)statusWarnings.push(label);
  ctx.beginPath();
  ctx.rect(pos.x,pos.y,available,1024-pos.y);
  ctx.clip();
  ctx.fillText(text,pos.x,pos.y);
  ctx.restore();
}
statusText(mode==='24'?'14:35':'02:35(pm)',t,'часы');
statusText(['01','01','2026'].join(config.date_separator),date,'дата');
$('statusTextWarning').textContent=statusWarnings.length?'В предпросмотре обрезаются '+statusWarnings.join(' и ')+'. Увеличьте ширину области, перенесите текст левее или уменьшите размер.':'';
ctx.fillRect(battery.x,battery.y,29,2);ctx.fillRect(battery.x,battery.y+14,29,2);ctx.fillRect(battery.x,battery.y,2,16);ctx.fillRect(battery.x+27,battery.y,2,16);ctx.fillRect(battery.x+29,battery.y+5,3,6);ctx.fillRect(battery.x+4,battery.y+4,18,8);
ctx.fillStyle='black';let clipped=false;
config.rows.filter(r=>r.enabled).forEach(r=>{ctx.save();ctx.font=((r===config.rows[selected]&&r.selected_font_size)||r.font_size)+'px '+family;ctx.beginPath();ctx.rect(r.x,r.y,config.text.width,1024-r.y);ctx.clip();let x=r.x;for(const ch of r.label){ctx.fillText(ch,x,r.y);x+=ctx.measureText(ch).width+config.text.spacing;}if(x-config.text.spacing>r.x+config.text.width)clipped=true;ctx.restore();});
$('textWarning').textContent=clipped?'В схеме часть текста обрезана. Увеличьте ширину области, уменьшите размер или интервал.':'';
const row=config.rows[selected],x=row.x+f.offset_x,y=row.focus_y+f.offset_y;ctx.fillStyle='#000';if(row.enabled){if(f.mode==='underline')ctx.fillRect(x,y,f.width,f.height);else{const b=f.border;ctx.fillRect(x,y,f.width,b);ctx.fillRect(x,y+f.height-b,f.width,b);ctx.fillRect(x,y,b,f.height);ctx.fillRect(x+f.width-b,y,b,f.height);}}
graphicsDraw('front','main');
if($('guides').checked&&row.enabled){ctx.save();ctx.strokeStyle='#78aa91';ctx.lineWidth=1;ctx.setLineDash([5,6]);ctx.strokeRect(row.x-.5,row.y-.5,config.text.width,row.selected_font_size||row.font_size);ctx.beginPath();ctx.moveTo(row.x,72);ctx.lineTo(row.x,1024);ctx.stroke();ctx.restore();}}
function load(c){config=clone(c);config.date_separator??='-';config.graphics??={assets:[],elements:[],replacements:[]};graphicSelected="";graphicPreview=null;graphicWanted="";graphicImageCache.clear();nativeCache=null;nativeLastGood.clear();nativeWanted="";config.options_layout??={};if(config.rows.length===5){const old=config.rows;config.rows=clone(info.default.rows);[4,5,6].forEach(i=>config.rows[i].enabled=false);[0,1,2,3,7].forEach((source,i)=>config.rows[source]=old[i]);}config.focus.offset_y??=0;config.statusbar??=clone(info.default.statusbar);config.text??=clone(info.default.text);config.text.contrast??='normal';config.text.font??=null;for(const [key,pos] of Object.entries(config.statusbar))if(key!=='battery'){pos.font_size??=28;pos.width??=200;}config.rows.forEach((r,i)=>{r.label??=info.labels[i];r.enabled??=true;r.font_size??=32;r.selected_font_size??=0;});fields();restorePreviewFont();readingFontControls();graphicsControls();if(screenPath.length)inspectElement();draw();dirty=true;}
async function projects(){const list=await api('/api/projects');$('saved').replaceChildren(new Option('Выберите проект…',''));list.forEach(p=>$('saved').add(new Option(p.name+' · '+p.id.slice(0,15),p.id)));}
function fail(e){$('status').textContent=e.message;}
$('rowLabel').oninput=()=>{config.rows[selected].label=$('rowLabel').value;dirty=true;const buttons=$('rows').children;buttons[selected].lastChild.textContent=config.rows[selected].label+(config.rows[selected].enabled?'':' · выкл.');draw();};
$('rowEnabled').onchange=()=>{config.rows[selected].enabled=$('rowEnabled').checked;dirty=true;fields();draw();};
$('preset').onchange=()=>load(info[$('preset').value]);
$('focusMode').onchange=()=>{const mode=$('focusMode').value;config.focus=clone((mode==='frame'?info.frame:info.default).focus);config.rows.forEach((r,i)=>r.focus_y=mode==='frame'?r.y-8:r.y+(info.default.rows[i].focus_y-info.default.rows[i].y));dirty=true;fields();if(screenPath.length)inspectElement();draw();};
$('textContrast').onchange=()=>{config.text.contrast=$('textContrast').value;dirty=true;draw();};
$('globalTheme').onchange=()=>{config.theme=$('globalTheme').value||null;dirty=true;draw();};
$('dateSeparator').onchange=()=>{config.date_separator=$('dateSeparator').value;dirty=true;draw();};
$('divEnabled').onchange=()=>{config.dividers.enabled=$('divEnabled').checked;dirty=true;if(screenPath.length)inspectElement();draw();};$('guides').onchange=draw;$('clockPreview').onchange=()=>{statusFields();draw();};
$('save').onclick=async()=>{try{const p=await api('/api/save',{name:$('projectName').value,config});await projects();$('saved').value=p.id;dirty=false;$('status').textContent='Проект сохранён';}catch(e){fail(e);}};
$('saved').onchange=async()=>{if(!$('saved').value)return;try{const p=await api('/api/project?id='+encodeURIComponent($('saved').value));load(p.config);$('projectName').value=p.name;dirty=false;$('status').textContent='Проект открыт';}catch(e){fail(e);}};
$('build').onclick=async()=>{try{await api('/api/build',{config:clone(config)});$('downloads').replaceChildren();busy=true;draw();poll();}catch(e){fail(e);}};
async function poll() {
  try {
    const s=await api('/api/status');
    busy=s.state==='running';
    document.body.classList.toggle('busy',busy);
    $('status').textContent=s.message;
    draw();
    if(s.state==='done'&&s.job!==lastJob){
      lastJob=s.job;
      const downloads=$('downloads');
      downloads.replaceChildren();
      const files=[
        [s.image_filename??'firmware.img',s.image_filename??'Скачать IMG'],
        ['manifest.json','Проверки сборки'],['project.json','Настройки'],['SHA256SUMS.txt','SHA256']
      ];
      for(const [file,label] of files){
        const link=document.createElement('a');
        link.href='/builds/'+encodeURIComponent(s.job)+'/'+encodeURIComponent(file);
        link.textContent=label;
        downloads.append(link);
      }
      $('status').textContent+=(s.baseline?' · Побайтовое совпадение с рабочей сборкой':' · На устройстве ещё не проверен');
    }
    if(busy)setTimeout(poll,1200);
  }catch(e){busy=false;draw();fail(e);}
}
function download(obj){const url=URL.createObjectURL(new Blob([JSON.stringify(obj,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='dexp-menu-project.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
$('export').onclick=()=>download({name:$('projectName').value,config});
$('import').onchange=async()=>{try{const file=$('import').files[0];if(!file)return;if(file.size>(info.max_project_bytes??65536))throw Error('Файл проекта слишком большой');const p=JSON.parse(await file.text());const raw=p.config||p;const normalized=await api('/api/normalize',{config:raw});const c=normalized.config;const result=await api('/api/save',{name:p.name||'Импортированный проект',config:c});load(c);$('projectName').value=p.name||'Импортированный проект';await projects();$('saved').value=result.id;dirty=false;$('status').textContent='Проект импортирован и сохранён';}catch(e){fail(e);}finally{$('import').value='';}};
window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue='';}});
(async()=>{try{info=await api('/api/info');if(info.graphics_version!==2||info.fonts_version!==1||info.native_version!==5||info.theme_version!==1||info.date_format_version!==1)throw Error('Перезапустите сервер редактора: Ctrl+C в прежнем окне, затем start.cmd.');config=clone(info.default);nativeInit();graphicsInit();fontsInit();fields();draw();await projects();await poll();}catch(e){fail(e);$('build').disabled=true;$('save').disabled=true;}})();
