'use strict';
const graphicsScreens={main:'Главное меню',options:'Опции',power:'Питание',clock:'Время/Дата',refresh:'Обновление экрана',shutdown:'Автовыключение',economy:'Экономичный режим',language:'Язык',format:'Форматирование',reset:'Сброс настроек',information:'Информация',time:'Настройки времени',date:'Настройки даты'};
const graphicsTypes={text:'Текст',image:'Своя картинка',resource:'Штатная картинка',line:'Линия',point:'Точка',rect:'Прямоугольник',ellipse:'Круг / эллипс',triangle:'Треугольник'};
let graphicSelected='',graphicCatalog=[],graphicPreview=null,graphicTimer=null,graphicWanted='',graphicRequest=0;
let graphicUploadTarget=null;
const graphicImageCache=new Map();
function graphicScreen(){return screenPath.at(-1)??'main';}
function graphicData(){return config.graphics??={assets:[],elements:[],replacements:[]};}
function graphicCurrent(){return graphicData().elements.find(e=>e.id===graphicSelected);}
function graphicId(){return crypto.randomUUID();}
function graphicAssetSource(a){const mime=a.data.startsWith('/9j/')?'image/jpeg':a.data.startsWith('Qk')?'image/bmp':'image/png';return 'data:'+mime+';base64,'+a.data;}
function graphicChanged(){dirty=true;graphicPreview=null;graphicWanted='';graphicsControls();draw();}
function graphicOption(label,value){return new Option(label,String(value));}
function graphicControl(title,tag='input'){
  const label=document.createElement('label');label.append(title);const el=document.createElement(tag);label.append(el);$('graphicFields').append(label);return el;
}
function graphicNumber(e,key,title,min,max){
  const el=graphicControl(title);el.type='number';el.min=min;el.max=max;el.step=1;el.value=e[key];
  el.oninput=()=>{e[key]=el.valueAsNumber;dirty=true;graphicPreview=null;draw();};
}
function graphicResourceOptions(select){
  select.replaceChildren(...graphicCatalog.map(r=>graphicOption(r.id.toString(16).toUpperCase()+' · '+r.width+' × '+r.height,r.id)));
}
function graphicsControls(){
  if(!config)return;
  const screen=graphicScreen(),supported=screen in graphicsScreens,g=graphicData();
  $('graphicScreenName').textContent=supported?graphicsScreens[screen]+(screen==='main'?'':' · координаты внутри окна'):'Выберите экран';
  $('graphicAdd').disabled=!supported;
  const elements=g.elements.filter(e=>e.screen===screen).sort((a,b)=>Number(a.layer==='front')-Number(b.layer==='front'));
  if(!elements.some(e=>e.id===graphicSelected))graphicSelected=elements.at(-1)?.id??'';
  $('graphicLayers').replaceChildren(...elements.map((e,i)=>graphicOption((i+1)+'. '+e.name+(e.visible?'':' · скрыт')+(e.layer==='back'?' · фон':''),e.id)));
  $('graphicLayers').value=graphicSelected;
  $('graphicFields').replaceChildren();
  const e=graphicCurrent();
  for(const id of ['graphicUp','graphicDown','graphicDuplicate','graphicDelete'])$(id).disabled=!e;
  if(e){
    let el=graphicControl('Название');el.value=e.name;el.maxLength=100;el.onchange=event=>{e.name=event.currentTarget.value;graphicChanged();};
    el=graphicControl('Положение относительно штатного содержимого','select');
    el.add(graphicOption('Поверх содержимого','front'));el.add(graphicOption('Под штатным содержимым','back'));
    el.value=e.layer;el.onchange=event=>{e.layer=event.currentTarget.value;graphicChanged();};
    el=graphicControl('Показывать элемент');el.type='checkbox';el.checked=e.visible;el.onchange=event=>{e.visible=event.currentTarget.checked;graphicChanged();};
    const grid=document.createElement('div');grid.className='grid';grid.id='graphicNumbers';$('graphicFields').append(grid);
    const numbers=[['x','X',-758,757],['y','Y',-1024,1023],['width','Ширина',1,758],['height','Высота',1,1024]];
    if(!['image','resource'].includes(e.type))numbers.push(['tone','Цвет · 0 чёрный / 255 белый',0,255]);
    if(['line','rect','ellipse','triangle'].includes(e.type))numbers.push(['stroke','Толщина',1,32]);
    for(const [key,title,lo,hi] of numbers){
      graphicNumber(e,key,title,lo,hi);grid.append($('graphicFields').lastChild);
    }
    if(e.type==='text'){
      el=graphicControl('Текст','textarea');el.value=e.text;el.maxLength=512;el.rows=3;
      el.oninput=event=>{e.text=event.currentTarget.value;dirty=true;graphicPreview=null;draw();};graphicNumber(e,'font_size','Размер текста, px',8,144);
    }
    if(['rect','ellipse','triangle'].includes(e.type)){
      el=graphicControl('Заливка','select');el.add(graphicOption('Прозрачная','none'));el.add(graphicOption('Задать серый цвет','tone'));el.value=e.fill===null?'none':'tone';
      el.onchange=event=>{e.fill=event.currentTarget.value==='none'?null:224;graphicChanged();};
      if(e.fill!==null)graphicNumber(e,'fill','Цвет заливки · 0–255',0,255);
    }
    if(e.type==='image'){
      el=graphicControl('Картинка из проекта','select');for(const a of g.assets)el.add(graphicOption(a.name,a.id));el.value=e.asset_id;
      el.onchange=event=>{e.asset_id=event.currentTarget.value;graphicChanged();};
    }
    if(e.type==='resource'){
      el=graphicControl('Штатный ресурс','select');graphicResourceOptions(el);el.value=e.resource_id;
      el.onchange=event=>{e.resource_id=Number(event.currentTarget.value);const r=graphicCatalog.find(r=>r.id===e.resource_id);e.width=Math.min(758,r.width);e.height=Math.min(1024,r.height);graphicChanged();};
    }
  }
  const assetSelect=$('graphicReplacementAsset'),previous=assetSelect.value;
  assetSelect.replaceChildren(...g.assets.map(a=>graphicOption(a.name,a.id)));if(g.assets.some(a=>a.id===previous))assetSelect.value=previous;
  $('graphicReplace').disabled=!g.assets.length;
  $('graphicReplacements').replaceChildren();
  for(const r of g.replacements){
    const row=document.createElement('div');row.className='graphic-replacement';
    const text=document.createElement('span');text.textContent=r.resource_id.toString(16).toUpperCase()+' → '+g.assets.find(a=>a.id===r.asset_id)?.name;
    const remove=document.createElement('button');remove.type='button';remove.textContent='Убрать';remove.onclick=()=>{g.replacements.splice(g.replacements.indexOf(r),1);graphicChanged();};
    row.append(text,remove);$('graphicReplacements').append(row);
  }
  $('graphicAssetsStatus').textContent=g.assets.length+' / 32 картинок · '+g.elements.length+' / 64 элементов';
}
function graphicNew(type,asset){
  const screen=graphicScreen();if(!(screen in graphicsScreens))return;
  const g=graphicData();if(g.elements.length>=64)throw Error('Допустимо до 64 элементов');
  if(type==='image'&&!asset&&!g.assets.length){$('graphicUpload').click();return;}
  const win=screen==='main'?{width:758,height:1024}:nativeWindow(screen);
  const e={id:graphicId(),name:graphicsTypes[type],screen,layer:'front',type,x:Math.min(48,Math.floor(win.width/8)),y:screen==='main'?720:Math.min(72,Math.floor(win.height/4)),width:Math.min(180,win.width),height:Math.min(80,win.height),visible:true,tone:0,fill:null,stroke:2};
  if(type==='text')Object.assign(e,{text:'Новый текст',font_size:32,width:Math.max(1,Math.min(400,win.width-e.x)),height:60});
  if(type==='image')e.asset_id=(asset??g.assets.at(-1)).id;
  if(type==='resource')Object.assign(e,{resource_id:0xb253,width:55,height:55});
  if(type==='line')e.height=1;
  if(type==='point')e.width=e.height=8;
  if(asset){const w=asset.width??180,h=asset.height??80,scale=Math.min(1,win.width/w,win.height/h);e.width=Math.max(1,Math.round(w*scale));e.height=Math.max(1,Math.round(h*scale));}
  g.elements.push(e);graphicSelected=e.id;graphicChanged();
}
function graphicMove(direction){
  const g=graphicData(),e=graphicCurrent();if(!e)return;
  const peers=g.elements.filter(item=>item.screen===e.screen&&item.layer===e.layer),peer=peers[peers.indexOf(e)+direction];if(!peer)return;
  const a=g.elements.indexOf(e),b=g.elements.indexOf(peer);[g.elements[a],g.elements[b]]=[g.elements[b],g.elements[a]];graphicChanged();
}
function graphicImage(src){
  if(graphicImageCache.has(src))return graphicImageCache.get(src);
  const image=new Image();graphicImageCache.set(src,image);image.onload=()=>draw();image.src=src;return image;
}
function graphicApprox(screen,layer){
  const g=graphicData();
  for(const e of g.elements){
    if(!e.visible||e.screen!==screen||e.layer!==layer)continue;
    ctx.save();ctx.translate(e.x,e.y);ctx.beginPath();ctx.rect(0,0,e.width,e.height);ctx.clip();ctx.fillStyle=ctx.strokeStyle=`rgb(${e.tone} ${e.tone} ${e.tone})`;ctx.lineWidth=e.stroke;
    const w=e.width,h=e.height;
    if(e.type==='image'||e.type==='resource'){
      const a=e.type==='image'?g.assets.find(a=>a.id===e.asset_id):g.assets.find(a=>a.id===g.replacements.find(r=>r.resource_id===e.resource_id)?.asset_id);
      const image=graphicImage(a?graphicAssetSource(a):'/api/graphics-resource?id='+e.resource_id);
      if(image.complete&&image.naturalWidth)ctx.drawImage(image,0,0,w,h);
    }else if(e.type==='text'){
      ctx.textBaseline='top';ctx.font=e.font_size+'px '+(previewFont?'DexpUploaded':'Verdana');e.text.split('\n').forEach((line,i)=>ctx.fillText(line,0,i*(e.font_size+4)));
    }else{
      ctx.beginPath();
      if(e.type==='line'){ctx.moveTo(0,0);ctx.lineTo(w-1,h-1);}
      if(e.type==='rect')ctx.rect(.5,.5,w-1,h-1);
      if(e.type==='ellipse'||e.type==='point')ctx.ellipse(w/2,h/2,w/2-.5,h/2-.5,0,0,Math.PI*2);
      if(e.type==='triangle'){ctx.moveTo(w/2,0);ctx.lineTo(w-1,h-1);ctx.lineTo(0,h-1);ctx.closePath();}
      if(e.fill!==null||e.type==='point'){ctx.fillStyle=e.type==='point'?ctx.strokeStyle:`rgb(${e.fill} ${e.fill} ${e.fill})`;ctx.fill();}ctx.stroke();
    }
    ctx.restore();
  }
}
function graphicPreviewKey(screen){return JSON.stringify([screen,config.graphics,config.fonts?.system??config.text.font]);}
function graphicProblem(){
  const active=config.rows.filter(r=>r.enabled),dynamic=active.some(r=>r.selected_font_size&&r.selected_font_size!==r.font_size);
  const renamed=config.rows.some((r,i)=>r.enabled&&r.label!==info.labels[i]);
  let used=config.text.contrast==='enhanced'?260:0;
  if(renamed)used+=Math.ceil((60+active.reduce((n,r)=>n+2*(r.label.length+1),0))/4)*4;
  const limit=dynamic?440:graphicData().elements.some(e=>e.visible&&e.screen==='main'&&e.layer==='front')?468:572;
  if(used>limit)return 'Не хватает резерва для совместных правок. Сократите названия или правки текста «Опций», либо отключите усиленный контраст.';
  for(const e of graphicData().elements){
    if(!e.name.trim())return 'Введите название нового элемента.';
    if(e.type==='text'&&!e.text.length)return 'Введите текст нового элемента.';
  }
  return '';
}
function graphicsDraw(layer,screen=graphicScreen()){
  if(!(screen in graphicsScreens))return;
  if(!graphicData().elements.some(e=>e.visible&&e.screen===screen))return;
  const key=graphicPreviewKey(screen);
  if(graphicPreview?.key===key)ctx.drawImage(graphicPreview[layer],0,0);else{
    graphicApprox(screen,layer);
    if(graphicWanted!==key){
      graphicWanted=key;clearTimeout(graphicTimer);const request=++graphicRequest;
      graphicTimer=setTimeout(async()=>{
        try{
          const result=await api('/api/graphics-preview',{config:clone(fontPreviewConfig()),screen});
          const images=await Promise.all(['back','front'].map(layer=>new Promise((resolve,reject)=>{const im=new Image();im.onload=()=>resolve(im);im.onerror=reject;im.src='data:image/png;base64,'+result[layer];})));
          if(request!==graphicRequest||key!==graphicPreviewKey(screen))return;
          graphicPreview={key,back:images[0],front:images[1]};$('graphicPreviewStatus').textContent='Точный слой для IMG';draw();
        }catch(e){if(request===graphicRequest)$('graphicPreviewStatus').textContent='Схема · '+(e.message??'предпросмотр недоступен');}
      },220);
    }
  }
  if(layer==='front'&&$('guides').checked){
    const e=graphicCurrent();if(e?.visible&&e.screen===screen){ctx.save();ctx.strokeStyle='#4b946c';ctx.lineWidth=1;ctx.setLineDash([5,4]);ctx.strokeRect(e.x,e.y,e.width,e.height);ctx.restore();}
  }
}
function graphicHit(x,y){if(!$('graphicDragMode').checked)return;if(graphicScreen()!=='main'){const win=nativeWindow();x-=win.x;y-=win.y;if(x<0||y<0||x>=win.width||y>=win.height)return;}return graphicData().elements.filter(e=>e.screen===graphicScreen()).sort((a,b)=>Number(a.layer==='front')-Number(b.layer==='front')).reverse().find(e=>e.visible&&x>=e.x&&x<e.x+e.width&&y>=e.y&&y<e.y+e.height);}
function graphicsInit(){
  const panel=document.createElement('details');panel.id='graphicsPanel';panel.open=true;
  panel.innerHTML=`<summary>Новые элементы и слои</summary><p class="hint" id="graphicScreenName"></p>
    <div class="graphic-add"><select id="graphicType" aria-label="Тип нового элемента"></select><button id="graphicAdd" type="button">Добавить</button></div>
    <label>Слои · нижний элемент поверх предыдущих<select id="graphicLayers" size="5"></select></label>
    <label class="inline"><input id="graphicDragMode" type="checkbox" checked> Выбирать новые элементы на макете</label>
    <div class="graphic-actions"><button id="graphicDown" type="button">Назад</button><button id="graphicUp" type="button">Вперёд</button><button id="graphicDuplicate" type="button">Копия</button><button id="graphicDelete" type="button">Удалить</button></div>
    <div id="graphicFields"></div><p class="hint" id="graphicPreviewStatus">Предпросмотр новых слоёв уточняется автоматически.</p>
    <p class="hint">Статические надписи и фигуры сохраняются как изображения. Порядок слоёв действует между новыми элементами. Всплывающие окна рисуются поверх добавленного слоя.</p>
    <label>Загрузить картинку · PNG, JPEG, BMP до 2 МиБ<input id="graphicUpload" type="file" accept=".png,.jpg,.jpeg,.bmp,image/png,image/jpeg,image/bmp"></label>
    <p class="hint" id="graphicAssetsStatus"></p>
    <details id="graphicResourceDetails"><summary>Заменить штатную картинку</summary><p class="hint" id="graphicResourceBinding">Выберите картинку на макете: её ресурс появится здесь.</p><label>Ресурс<select id="graphicReplacementResource"></select></label><img id="graphicResourcePreview" alt="Штатный ресурс" class="resource-preview"><label>Картинка из проекта<select id="graphicReplacementAsset"></select></label><div class="graphic-actions"><button id="graphicReplace" type="button">Заменить ресурс везде</button><button id="graphicAssetDelete" type="button">Удалить картинку</button></div><p class="hint">Глобальная замена сохраняет штатный размер и действует во всех местах использования. В свойствах выбранной картинки можно заменить только её, отдельно для обычного и выделенного состояния. Все картинки проекта — до 8 МиБ.</p><div id="graphicReplacements"></div></details>`;
  $('optionsInspector').after(panel);
  for(const [type,title] of Object.entries(graphicsTypes))$('graphicType').add(graphicOption(title,type));
  $('graphicAdd').onclick=()=>{try{graphicNew($('graphicType').value);}catch(e){fail(e);}};
  $('graphicLayers').onchange=()=>{graphicSelected=$('graphicLayers').value;graphicsControls();draw();};
  $('graphicUp').onclick=()=>graphicMove(1);$('graphicDown').onclick=()=>graphicMove(-1);
  $('graphicDelete').onclick=()=>{const g=graphicData();g.elements=g.elements.filter(e=>e.id!==graphicSelected);graphicSelected='';graphicChanged();};
  $('graphicDuplicate').onclick=()=>{try{const e=graphicCurrent();if(!e)return;if(graphicData().elements.length>=64)throw Error('Допустимо до 64 элементов');const n={...clone(e),id:graphicId(),name:(e.name+' · копия').slice(0,100),x:Math.min(757,e.x+12),y:Math.min(1023,e.y+12)};graphicData().elements.push(n);graphicSelected=n.id;graphicChanged();}catch(e){fail(e);}};
  $('graphicUpload').onchange=async()=>{
    const file=$('graphicUpload').files[0];$('graphicUpload').value='';if(!file){graphicUploadTarget=null;return;}
    try{
      const g=graphicData();if(file.size>2097152||!file.size||g.assets.length>=32)throw Error('До 32 картинок, каждая до 2 МиБ');
      const bytes=new Uint8Array(await file.arrayBuffer());let binary='';for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));
      const asset={id:graphicId(),name:file.name.slice(0,180),data:btoa(binary)};
      const im=new Image();await new Promise((resolve,reject)=>{im.onload=resolve;im.onerror=()=>reject(Error('Не удалось открыть картинку'));im.src=graphicAssetSource(asset);});
      if(im.width>2048||im.height>2048)throw Error('Размер картинки — до 2048 × 2048');
      const total=g.assets.reduce((n,a)=>n+Math.floor(a.data.length*3/4),file.size);if(total>8388608)throw Error('Все картинки — до 8 МиБ');
      g.assets.push(asset);
      if(graphicUploadTarget){const target=graphicUploadTarget;graphicUploadTarget=null;nativeSet(target.key,'asset_id',asset.id,target.state);nativeInspect();graphicChanged();}
      else if(graphicScreen() in graphicsScreens&&g.elements.length<64)graphicNew('image',{...asset,width:im.width,height:im.height});else graphicChanged();
    }catch(e){graphicUploadTarget=null;fail(e);}
  };
  $('graphicReplacementResource').onchange=()=>{$('graphicResourcePreview').src='/api/graphics-resource?id='+$('graphicReplacementResource').value;};
  $('graphicReplace').onclick=()=>{const g=graphicData(),rid=Number($('graphicReplacementResource').value);if(!rid||!$('graphicReplacementAsset').value)return;const replacement={resource_id:rid,asset_id:$('graphicReplacementAsset').value};const i=g.replacements.findIndex(r=>r.resource_id===rid);if(i<0){if(g.replacements.length>=32)return fail(Error('До 32 замен'));g.replacements.push(replacement);}else g.replacements[i]=replacement;graphicChanged();};
  $('graphicAssetDelete').onclick=()=>{const g=graphicData(),id=$('graphicReplacementAsset').value;if(g.elements.some(e=>e.asset_id===id)||g.replacements.some(r=>r.asset_id===id)||JSON.stringify(config.options_layout).includes(JSON.stringify(id)))return fail(Error('Картинка используется: сначала удалите её элементы и замены.'));g.assets=g.assets.filter(a=>a.id!==id);graphicChanged();};
  api('/api/graphics-resources').then(items=>{graphicCatalog=items;graphicResourceOptions($('graphicReplacementResource'));$('graphicReplacementResource').value=0xb252;$('graphicReplacementResource').onchange();graphicsControls();}).catch(fail);
  graphicsControls();
}
