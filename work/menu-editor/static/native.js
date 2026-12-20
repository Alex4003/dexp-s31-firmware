'use strict';
let nativeCache=null,nativeWanted='',nativeTimer=null,nativeRequest=0,nativeEditState='normal';
const nativeLastGood=new Map();
let nativeChecked={},nativeTimeFormat=1,nativeLanguage=9;
function nativeIndex(id=screenPath.at(-1)){
  const value=selectionByScreen[id];
  if(Number.isInteger(value))return value;
  const index=screens[id]?.children?.indexOf(value);return index>=0?index:0;
}
function nativeEffective(e,id=screenPath.at(-1),selectedIndex=nativeIndex(id)){
  const out={...clone(e.defaults),...clone(config.options_layout[e.key]??{})};
  if(e.owner_index===selectedIndex){
    Object.assign(out,out.selected??{});
    if(out.selected_font_size)out.font_size=out.selected_font_size;
    if(out.selected_resource_id!=null){out.resource_id=out.selected_resource_id;delete out.asset_id;}
    if(out.selected_asset_id!=null)out.asset_id=out.selected_asset_id;
  }
  const saved=config.options_layout[e.key]??{};
  if(e.only_selected&&out.focus_mode){
    const box=nativeFocusGeometry(e,out.focus_mode,selectedIndex);
    for(const [k,v] of Object.entries(box))if(!Object.hasOwn(saved,k)&&!(e.owner_index===selectedIndex&&Object.hasOwn(saved.selected??{},k)))out[k]=v;
    if(out.focus_mode==='frame'){
      out.fill=null;
      if(!Object.hasOwn(saved,'stroke')&&!(e.owner_index===selectedIndex&&Object.hasOwn(saved.selected??{},'stroke')))out.stroke=2;
    }else if(out.focus_mode==='fill'&&!Object.hasOwn(saved,'fill')&&!(e.owner_index===selectedIndex&&Object.hasOwn(saved.selected??{},'fill')))out.fill=224;
    out.x+=out.offset_x??0;out.y+=out.offset_y??0;
  }
  if(e.sid&&!Object.hasOwn(saved,'text')&&!(e.owner_index===selectedIndex&&Object.hasOwn(saved.selected??{},'text')))out.text=info.native_strings?.[nativeLanguage]?.[e.sid]??out.text;
  if(out.header_shape&&!Object.hasOwn(saved,'header_shape')&&(out.asset_id||out.resource_id!==e.defaults.resource_id||config.graphics.replacements.some(r=>r.resource_id===out.resource_id)))out.header_shape='stock';
  return out;
}
function nativeFocusGeometry(e,mode,index=-1){
  const base=e.defaults;
  const id=e.key.split('_')[0],page=screens[id];
  const entries=page.elements.filter(v=>v.owner_index===e.owner_index&&!v.only_selected&&!v.only_checked);
  const settings={...base,...config.options_layout[e.key]};if(e.owner_index===index)Object.assign(settings,settings.selected??{});
  if(settings.focus_anchor==='text'){
    const text=entries.find(v=>v.shape==='text');
    if(text){const s=nativeEffective(text,id,index);return mode==='underline'?{x:s.x,y:s.y+s.height+2,width:s.width,height:base.height}:{x:s.x-6,y:s.y-6,width:s.width+12,height:s.height+12};}
  }
  if(mode==='underline')return Object.fromEntries(['x','y','width','height'].map(k=>[k,base[k]]));
  const items=entries.filter(v=>v.shape==='text'||page.children).map(v=>nativeEffective(v,id,index));
  const top=Math.min(...items.map(s=>s.y))-6,bottom=Math.max(...items.map(s=>s.y+s.height))+6;
  const win=nativeWindow(id),y=Math.max(0,Math.min(win.height-1,Number.isFinite(top)?top:base.y-46));
  const x=Math.max(0,Math.min(base.x,...items.map(s=>s.x-6))),right=Math.min(win.width,Math.max(base.x+base.width,...items.map(s=>s.x+s.width+6)));
  return {x,y,width:Math.max(1,right-x),height:Math.max(1,Math.min(win.height,Number.isFinite(bottom)?bottom:base.y+6)-y)};
}
function nativeFocusMode(mode,keys=null,state='normal'){
  const page=screens[screenPath.at(-1)];
  for(const e of page.elements.filter(e=>e.only_selected&&e.shape==='rect'&&(!keys||keys.includes(e.key)))){
    const saved=config.options_layout[e.key]??={},target=state==='selected'?(saved.selected??={}):saved;
    const current=nativeEffective(e,screenPath.at(-1),e.owner_index);
    // Box modes share geometry. Crossing the underline/box boundary fits the
    // row again; the inspector keeps its ordinary geometry controls afterward.
    if((current.focus_mode==='underline')!==(mode==='underline')){
      delete target.y;delete target.height;
      if(state==='normal'&&saved.selected){delete saved.selected.y;delete saved.selected.height;}
    }
    target.focus_mode=mode;
    if(state==='normal'&&saved.selected)delete saved.selected.focus_mode;
  }
  nativeNavigation();nativeInspect();nativeChanged();
}
const nativeSelectionSpecs=[
  ['nativeSelectionStroke','focus','stroke','Толщина рамки',0,32],
  ['nativeSelectionOffsetX','focus','offset_x','Смещение X',-758,758],
  ['nativeSelectionOffsetY','focus','offset_y','Смещение Y',-1024,1024],
  ['nativeSelectionWidth','focus','width','Ширина рамки · 0 авто',0,758],
  ['nativeSelectionHeight','focus','height','Высота рамки · 0 авто',0,1024],
  ['nativeSelectionTone','focus','tone','Оттенок рамки',0,255],
  ['nativeSelectionFill','focus','fill','Заливка выделения · -1 прозрачная',-1,255],
  ['nativeSelectionFont','text','font_size','Размер текста',8,144],
  ['nativeSelectionFontSelected','text','selected_font_size','Размер при выделении',0,144],
  ['nativeSelectionTextWidth','text','width','Ширина области текста',1,758],
  ['nativeSelectionTextHeight','text','height','Высота области текста',1,1024],
  ['nativeSelectionSpacing','text','spacing','Межбуквенный интервал',0,128],
  ['nativeSelectionTextTone','text','selected_tone','Оттенок выделенного текста',0,255]
];
function nativeSelectionTargets(){
  const id=screenPath.at(-1),page=screens[id];if(!page)return {focus:[],text:[]};
  const item=$('nativeSelectionScope')?.value==='item',index=nativeIndex(id);
  const entries=page.elements.filter(e=>e.owner_index!==undefined&&(!item||e.owner_index===index));
  return {focus:entries.filter(e=>e.only_selected&&e.shape==='rect'),text:entries.filter(e=>e.shape==='text'&&!e.only_selected)};
}
function nativeSelectionSet(group,prop,value){
  for(const e of nativeSelectionTargets()[group]){
    const saved=config.options_layout[e.key]??={};
    if(prop==='selected_font_size'){
      saved.selected_font_size=value;if(saved.selected)delete saved.selected.font_size;
    }else if(prop==='selected_tone'){
      (saved.selected??={}).tone=value;
    }else{
      if(group==='focus'&&['width','height'].includes(prop)&&value===0)delete saved[prop];
      else saved[prop]=prop==='fill'&&value<0?null:value;
      if(saved.selected&&!(group==='text'&&prop==='font_size'))delete saved.selected[prop];
      if(prop==='focus_anchor'){
        for(const k of ['x','y']){delete saved[k];if(saved.selected)delete saved.selected[k];}
      }
    }
  }
  nativeInspect();nativeChanged();
}
function nativeSelectionControls(force=false){
  if(!screenPath.length||!$('nativeSelectionFields'))return;
  const id=screenPath.at(-1),targets=nativeSelectionTargets();
  const valueFor=(e,group,prop)=>{
    const saved=config.options_layout[e.key]??{},normal=nativeEffective(e,id,-1),active=nativeEffective(e,id,e.owner_index);
    if(prop==='selected_font_size')return saved.selected_font_size||saved.selected?.font_size||0;
    if(prop==='selected_tone')return active.tone;
    if(prop==='fill')return active.fill??-1;
    if(group==='focus'&&['width','height'].includes(prop))return saved.selected?.[prop]??saved[prop]??0;
    return (group==='focus'?active:normal)[prop]??0;
  };
  $('nativeSelectionTitle').textContent='Выбран пункт: '+screens[id].selections[nativeIndex(id)];
  for(const [control,group,prop] of nativeSelectionSpecs){
    const input=$(control),values=targets[group].map(e=>valueFor(e,group,prop)),mixed=new Set(values).size>1;
    if(force||document.activeElement!==input){input.value=mixed?'':String(values[0]??0);input.setCustomValidity('');}
    input.dataset.mixed=String(mixed);input.placeholder=mixed?'Разные':'';
    input.disabled=!values.length||(prop==='fill'&&targets.focus.every(e=>nativeEffective(e,id,e.owner_index).focus_mode==='frame'));
  }
  for(const [control,prop] of [['nativeFocusMode','focus_mode'],['nativeSelectionAnchor','focus_anchor']]){
    const values=targets.focus.map(e=>nativeEffective(e,id,e.owner_index)[prop]);
    $(control).value=new Set(values).size===1?values[0]:'';
  }
}
function nativeSelectionInit(){
  const fields=$('nativeSelectionFields');
  const label=document.createElement('label');label.append('Привязка рамки');const anchor=document.createElement('select');anchor.id='nativeSelectionAnchor';
  for(const [value,title] of [['','Разные привязки'],['row','Ко всей строке'],['text','К надписи пункта']])anchor.add(new Option(title,value));
  anchor.onchange=()=>{if(anchor.value)nativeSelectionSet('focus','focus_anchor',anchor.value);};label.append(anchor);fields.before(label);
  for(const [id,group,prop,title,min,max] of nativeSelectionSpecs){
    const label=document.createElement('label');label.append(title);const input=document.createElement('input');input.id=id;input.type='number';input.min=min;input.max=max;input.step=1;input.disabled=true;input.setAttribute('aria-label',title);
    input.oninput=()=>{
      input.setCustomValidity('');
      if(prop==='selected_font_size'&&input.valueAsNumber>0&&input.valueAsNumber<8)input.setCustomValidity('Размер при выделении: 0 или 8–144');
      if(input.checkValidity()&&Number.isInteger(input.valueAsNumber))nativeSelectionSet(group,prop,input.valueAsNumber);
      else draw();
    };
    input.onblur=()=>nativeSelectionControls();label.append(input);fields.append(label);
  }
  $('nativeSelectionScope').onchange=()=>nativeSelectionControls(true);
}
function nativeWindow(id=screenPath.at(-1)){
  const e=screens[id]?.elements[0];return e?nativeEffective(e,id,-1):{x:0,y:0,width:758,height:1024};
}
function nativeElements(id){
  const win=nativeWindow(id),index=nativeIndex(id);
  return screens[id].elements.map(e=>{
    const local=nativeEffective(e,id,index),style={...local};
    if(e.shape!=='window'){style.x+=win.x;style.y+=win.y;}
    const drawn=style.visible&&(!e.only_selected||e.owner_index===index)&&(!e.only_checked||e.owner_index===(nativeChecked[id]??({refresh:1,shutdown:1,economy:2,language:9}[id]??0)));
    return {...e,style,local_style:local,drawn};
  }).sort((a,b)=>a.style.z-b.style.z);
}
function nativeChanged(){dirty=true;nativeWanted='';draw();}
function nativeGeometry(key,property,value,state='normal'){
  const id=key.split('_')[0],e=screens[id]?.elements.find(e=>e.key===key);
  if(!e)return value;
  const s=nativeEffective(e,id,state==='selected'?e.owner_index:-1);
  if(e.shape==='window'){
    if(property==='x')return Math.max(0,Math.min(758-s.width,value));
    if(property==='y')return Math.max(0,Math.min(1024-s.height,value));
    if(property==='width')return Math.max(1,Math.min(758-s.x,value));
    if(property==='height')return Math.max(1,Math.min(1024-s.y,value));
  }
  if((e.live||e.sid)&&['x','y'].includes(property))return Math.max(0,Math.min(nativeWindow(id)[property==='x'?'width':'height']-1,value));
  return value;
}
function nativeSet(key,property,value,state=nativeEditState){
  const e=screens[key.split('_')[0]]?.elements.find(e=>e.key===key);
  if(e?.only_selected&&['x','y'].includes(property)){
    const current=nativeEffective(e,key.split('_')[0],state==='selected'?e.owner_index:-1),offset=property==='x'?'offset_x':'offset_y';
    nativeSet(key,offset,Math.max(property==='x'?-758:-1024,Math.min(property==='x'?758:1024,(current[offset]??0)+value-current[property])),state);
    return nativeEffective(e,key.split('_')[0],state==='selected'?e.owner_index:-1)[property];
  }
  value=nativeGeometry(key,property,value,state);
  const saved=config.options_layout[key]??={};
  if(state==='selected'){
    (saved.selected??={})[property]=value;
    if(property==='font_size')delete saved.selected_font_size;
    if(property==='asset_id'){saved.selected_resource_id=null;saved.selected_asset_id=null;saved.selected.resource_id=null;}
    if(property==='resource_id'){saved.selected_asset_id=null;saved.selected_resource_id=null;saved.selected.asset_id=null;}
  }else saved[property]=value;
  if(e?.defaults.header_shape&&['asset_id','resource_id'].includes(property))(state==='selected'?saved.selected:saved).header_shape='stock';
  nativeSelectionControls();nativeChanged();return e?.only_selected&&['x','y'].includes(property)?nativeEffective(e,undefined,state==='selected'?e.owner_index:-1)[property]:value;
}
function nativeSelect(index){
  const id=screenPath.at(-1),page=screens[id];
  const n=page.selections.length;selectionByScreen[id]=((index%n)+n)%n;
  const prefix=page.children?'row_':page.fields&&index<3?'value_':'choice_';
  const number=page.fields&&index>=3?index-3:index;
  const key=id+'_'+prefix+number;if(page.elements.some(e=>e.key===key))elementKey=key;
  nativeNavigation();nativeInspect();nativeWanted='';draw();
}
function nativeNavigation(){
  const id=screenPath.at(-1),page=screens[id],nav=$('optionsRows');nav.replaceChildren();
  page.selections.forEach((title,i)=>{
    const row=document.createElement('div');row.className='screen-nav-row';
    const select=document.createElement('button');select.type='button';select.textContent=title;select.className=nativeIndex(id)===i?'active':'';
    select.setAttribute('aria-pressed',String(nativeIndex(id)===i));select.onclick=()=>nativeSelect(i);row.append(select);
    if(page.children){const open=document.createElement('button');open.type='button';open.textContent='→';open.setAttribute('aria-label','Открыть '+title);open.onclick=()=>{selectionByScreen[id]=i;nativeShow([...screenPath,page.children[i]]);};row.append(open);}
    nav.append(row);
  });
  $('previewSelection').replaceChildren(...page.selections.map((title,i)=>new Option(title,String(i))));$('previewSelection').value=String(nativeIndex(id));
  $('previewCheckedWrap').hidden=!page.checked_count;
  if(page.checked_count){$('previewChecked').replaceChildren(...page.selections.slice(0,page.checked_count).map((t,i)=>new Option(t,String(i))));$('previewChecked').value=String(nativeChecked[id]??({refresh:1,shutdown:1,economy:2,language:9}[id]??0));}
  $('previewTimeWrap').hidden=id!=='time';
  nativeSelectionControls(true);
}
function nativeShow(path){
  screenPath=path;const on=path.length>0;
  $('homeNavigation').hidden=on;$('homeRowSettings').hidden=on;$('homeStatusSettings').hidden=on;
  $('optionsNavigation').hidden=!on;$('optionsInspector').hidden=!on;$('nativePreviewControls').hidden=!on;
  $('sharedDesign').hidden=on;elementDrag=null;graphicSelected='';
  if(!on)for(const [id] of nativeSelectionSpecs)$(id).disabled=true;
  for(const [id,active] of [['homeView',!on],['optionsView',on]]){$(id).classList.toggle('active',active);$(id).setAttribute('aria-pressed',String(active));}
  $('screenPath').textContent=['Главное меню',...path.map(id=>screens[id].title)].join(' → ');$('screenBack').hidden=!on;
  if(on){
    const id=path.at(-1);elementKey=selectionByScreen[id+'_element']??screens[id].elements[0].key;
    nativeNavigation();nativeInspect();
  }
  nativeWanted='';nativeCache=on?nativeLastGood.get(path.at(-1))??null:null;if(config){graphicsControls();draw();}
}
function nativeBindImage(e,s){
  const rid=s?.asset_id?e?.defaults?.resource_id:s?.resource_id;
  if(!rid)return;
  const picker=$('graphicReplacementResource');if(!picker)return;
  picker.value=String(rid);picker.onchange?.();
  const crop=e?.crop?' · часть ресурса '+e.crop.join(', '):'';
  $('graphicResourceBinding').textContent=(e?.title??'Картинка')+' → '+rid.toString(16).toUpperCase()+crop+'. Для замены только этого элемента используйте его свойства.';
}
function nativeImageChoice(key,e,s,selectedState){
  const label=document.createElement('label');label.append(selectedState?'Картинка при выделении':'Картинка');
  const select=document.createElement('select');select.setAttribute('aria-label',selectedState?'Картинка при выделении':'Картинка');
  select.add(new Option(selectedState?'Как в обычном состоянии':'Штатная картинка','inherit'));
  for(const r of graphicCatalog)select.add(new Option(r.id.toString(16).toUpperCase()+' · '+r.width+' × '+r.height,'resource:'+r.id));
  for(const a of graphicData().assets)select.add(new Option('Файл · '+a.name,'asset:'+a.id));
  const saved=config.options_layout[key]??{};
  const current=selectedState?(saved.selected??{}):saved;
  const aid=s.asset_id;
  const rid=s.resource_id;
  select.value=aid?'asset:'+aid:rid?'resource:'+rid:'inherit';
  select.onchange=()=>{
    const [kind,value]=select.value.split(':');const state=selectedState?'selected':'normal';
    if(kind==='inherit'){
      const rec=config.options_layout[key]??={};if(selectedState){rec.selected_resource_id=null;rec.selected_asset_id=null;if(rec.selected){delete rec.selected.resource_id;delete rec.selected.asset_id;}}
      else {delete rec.resource_id;delete rec.asset_id;}
      nativeChanged();
    }else{
      nativeSet(key,kind==='asset'?'asset_id':'resource_id',kind==='asset'?value:Number(value),state);
      const rec=state==='selected'?config.options_layout[key].selected:config.options_layout[key];
      rec[kind==='asset'?'resource_id':'asset_id']=null;
    }
    nativeInspect();
  };
  label.append(select);$('elementFields').append(label);
}
function nativeInspect(){
  if(!screenPath.length)return;
  const id=screenPath.at(-1),items=nativeElements(id),e=items.find(e=>e.key===elementKey)??items[0];elementKey=e.key;
  selectionByScreen[id+'_element']=elementKey;
  const picker=$('elementPicker');picker.replaceChildren(...items.map(e=>new Option(e.title,e.key)));picker.value=elementKey;
  $('elementFields').replaceChildren();
  $('elementEditState').disabled=e.owner_index===undefined;
  if(e.owner_index===undefined)nativeEditState='normal';$('elementEditState').value=nativeEditState;
  const saved=config.options_layout[e.key]??{};
  const normal=nativeEffective(e,id,-1);const selectedStyle=nativeEffective(e,id,e.owner_index);
  const s=nativeEditState==='selected'?selectedStyle:normal;
  $('elementOrigin').textContent=saved&&Object.keys(saved).length?'Свойства записаны в проект':'Штатный элемент · '+e.key;
  $('elementFirmware').textContent=e.live?'Положение, размер, цвет и оба состояния применяются к IMG. Значение берётся из читалки во время работы.':'Все показанные свойства применяются к IMG и к предпросмотру.';
  $('resetElement').disabled=!Object.keys(saved).length;
  $('hideNativeElement').textContent=s.visible?'Убрать элемент с экрана':'Вернуть элемент на экран';
  const specs=[['x','X',e.shape==='window'||e.live?0:-758,757],['y','Y',e.shape==='window'||e.live?0:-1024,1023],['width','Ширина',1,758],['height','Высота',1,1024],['tone','Оттенок · 0 чёрный / 255 белый',0,255]];
  if(['window','rect','image'].includes(e.shape))specs.push(['stroke',e.shape==='image'?'Рамка вокруг картинки · 0 без рамки':'Толщина рамки',0,32]);
  if(e.shape!=='window'&&!e.live&&!e.only_checked)specs.push(['z','Порядок отрисовки',-1000,1000]);
  if(e.only_checked){const hint=document.createElement('p');hint.className='hint';hint.textContent='Отметка выбранного значения находится на уровне 40. Другие элементы с порядком выше 40 и новые элементы переднего слоя перекрывают её.';$('elementFields').append(hint);}
  if(e.shape==='text'){
    specs.push(['font_size','Размер текста',8,144],['spacing','Межбуквенный интервал',0,128]);
    if(nativeEditState==='normal'&&e.owner_index!==undefined)specs.push(['selected_font_size','Размер при выделении · 0 как обычный',0,144]);
  }
  if(e.shape==='divider')specs.push(['dot','Длина штриха',1,758],['gap','Промежуток',0,128]);
  if(e.only_selected&&e.shape==='rect'){
    specs.push(['offset_x','Смещение X',-758,758],['offset_y','Смещение Y',-1024,1024]);
    const label=document.createElement('label');label.append('Форма этого выделения');const select=document.createElement('select');select.setAttribute('aria-label','Форма этого выделения');
    for(const [value,title] of [['underline','Подчёркивание'],['frame','Прямоугольная рамка'],['fill','Залитый прямоугольник']])select.add(new Option(title,value));
    select.value=s.focus_mode;select.onchange=()=>nativeFocusMode(select.value,[e.key],nativeEditState);label.append(select);$('elementFields').append(label);
  }
  for(const [prop,title,min,max] of specs){
    const label=document.createElement('label');label.append(title);const input=document.createElement('input');input.type='number';input.min=min;input.max=max;input.step=1;input.value=s[prop]??0;input.setAttribute('aria-label',title);
    input.oninput=()=>{if(input.checkValidity()&&Number.isInteger(input.valueAsNumber))input.value=nativeSet(e.key,prop,input.valueAsNumber,prop==='selected_font_size'?'normal':nativeEditState);};label.append(input);$('elementFields').append(label);
  }
  if(e.shape==='text'&&!e.live){
    const label=document.createElement('label');label.append('Надпись');const input=document.createElement('textarea');input.value=s.text;input.maxLength=512;input.rows=2;
    input.oninput=()=>nativeSet(e.key,'text',input.value);label.append(input);$('elementFields').append(label);
    if(e.sid){
      const hint=document.createElement('p');hint.className='hint';hint.textContent='Штатная надпись следует языку читалки. Изменённый вручную текст одинаков для всех языков.';
      const restore=document.createElement('button');restore.type='button';restore.textContent='Вернуть штатный перевод';restore.onclick=()=>{delete saved.text;if(saved.selected)delete saved.selected.text;nativeInspect();nativeChanged();};
      $('elementFields').append(hint,restore);
    }
  }
  if(e.shape==='image'){
    if(e.defaults.header_shape){
      const label=document.createElement('label');label.append('Форма заголовка');const select=document.createElement('select');select.setAttribute('aria-label','Форма заголовка');
      select.add(new Option('Прямоугольник','rect'));select.add(new Option('Штатная или выбранная картинка','stock'));select.value=s.header_shape;
      select.onchange=()=>nativeSet(e.key,'header_shape',select.value);label.append(select);$('elementFields').append(label);
    }
    nativeImageChoice(e.key,e,normal,false);
    if(e.owner_index!==undefined)nativeImageChoice(e.key,e,selectedStyle,true);
    const upload=document.createElement('button');upload.type='button';upload.textContent='Загрузить картинку для этого элемента';upload.onclick=()=>{graphicUploadTarget={key:e.key,state:nativeEditState};$('graphicUpload').click();};$('elementFields').append(upload);
    const source=document.createElement('p');source.className='hint';source.textContent='Исходный ресурс '+(e.defaults.resource_id?.toString(16).toUpperCase()??'—')+(e.crop?' · картинка внутри панели':'');$('elementFields').append(source);
    nativeBindImage(e,nativeEffective(e,id,nativeIndex(id)));
  }
  if((e.shape==='window'||e.shape==='rect')&&s.focus_mode!=='frame'){
    const label=document.createElement('label');label.append('Заливка · -1 прозрачная, 0–255 оттенок');const input=document.createElement('input');input.type='number';input.min=-1;input.max=255;input.value=s.fill??-1;
    input.oninput=()=>{if(input.checkValidity())nativeSet(e.key,'fill',input.valueAsNumber<0?null:input.valueAsNumber);};label.append(input);$('elementFields').append(label);
    if(e.shape==='window'&&e.defaults.resource_id)nativeBindImage(e,s);
  }
  const label=document.createElement('label');label.className='inline';const toggle=document.createElement('input');toggle.type='checkbox';toggle.checked=s.visible;toggle.onchange=()=>nativeSet(e.key,'visible',toggle.checked);label.append(toggle,' Показывать');$('elementFields').append(label);
  nativeSelectionControls();
}
function nativeDraw(){
  const id=screenPath.at(-1),selectedIndex=nativeIndex(id),checked=nativeChecked[id]??null;
  const previewConfig=fontPreviewConfig();
  const key=JSON.stringify([id,selectedIndex,checked,nativeTimeFormat,nativeLanguage,previewConfig]);
  if(nativeCache?.key===key){nativeWanted=key;ctx.drawImage(nativeCache.image,0,0);}
  else{
    // Keep the previous image during the short raster refresh. Its position is
    // not advertised as exact until the response for this configuration arrives.
    if(nativeCache?.screen===id)ctx.drawImage(nativeCache.image,0,0);
    if(nativeWanted!==key){nativeWanted=key;clearTimeout(nativeTimer);const request=++nativeRequest;
      $('nativePreviewStatus').textContent='Обновляю вид для IMG…';
      nativeTimer=setTimeout(async()=>{
        try{
          const result=await api('/api/native-preview',{config:clone(previewConfig),screen:id,selected:selectedIndex,checked,time_format:nativeTimeFormat,language:nativeLanguage});
          const image=new Image();await new Promise((resolve,reject)=>{image.onload=resolve;image.onerror=reject;image.src='data:image/png;base64,'+result.image;});
          if(request!==nativeRequest||key!==nativeWanted)return;
          nativeCache={key,screen:id,image};nativeLastGood.set(id,nativeCache);$('nativePreviewStatus').textContent='Статические элементы: точный вид для IMG · живые значения и перевод показаны примером';$('nativeGeometryRepair').hidden=true;draw();
        }catch(error){if(request===nativeRequest){$('nativePreviewStatus').textContent=error.message;$('validation').textContent=error.message;$('nativeGeometryRepair').hidden=!error.message.includes('Окно должно находиться');}}
      },180);
    }
  }
  if($('guides').checked){
    const e=nativeElements(id).find(e=>e.key===elementKey);if(e){ctx.save();ctx.strokeStyle='#4b946c';ctx.lineWidth=1;ctx.setLineDash([5,4]);ctx.strokeRect(e.style.x,e.style.y,e.style.width,e.style.height);ctx.restore();}
    const g=graphicCurrent();if(g?.screen===id){const w=nativeWindow(id);ctx.save();ctx.strokeStyle='#4b946c';ctx.setLineDash([4,3]);ctx.strokeRect(w.x+g.x,w.y+g.y,g.width,g.height);ctx.restore();}
  }
}
function nativeInit(){
  screens=info.scene_models;
  const box=document.createElement('div');box.id='nativePreviewControls';box.hidden=true;box.innerHTML=`<div class="state-preview"><button id="previewPrevious" type="button" aria-label="Предыдущий пункт">↑</button><label>Выделенный пункт<select id="previewSelection"></select></label><button id="previewNext" type="button" aria-label="Следующий пункт">↓</button></div><label id="previewCheckedWrap">Выбранное значение в читалке · только для просмотра<select id="previewChecked"></select></label><label id="previewTimeWrap">Формат часов для просмотра<select id="previewTime"><option value="1">24 часа</option><option value="0">12 часов</option></select></label><p class="hint" id="nativePreviewStatus"></p>`;
  document.querySelector('.canvas-toolbar').after(box);
  const focusLabel=document.createElement('label');focusLabel.append('Форма выделения');const focus=document.createElement('select');focus.id='nativeFocusMode';
  for(const [value,title] of [['','Разные настройки у пунктов'],['underline','Подчёркивание'],['frame','Прямоугольная рамка'],['fill','Залитый прямоугольник']])focus.add(new Option(title,value));
  focus.onchange=()=>{if(focus.value)nativeFocusMode(focus.value,nativeSelectionTargets().focus.map(e=>e.key));};focusLabel.append(focus);$('nativeSelectionFields').before(focusLabel);
  nativeSelectionInit();
  const language=document.createElement('label');language.append('Язык читалки для просмотра');const langs=document.createElement('select');langs.id='nativePreviewLanguage';
  for(const [id,title] of Object.entries(info.native_languages))langs.add(new Option(title,id));langs.value=String(nativeLanguage);langs.onchange=()=>{nativeLanguage=Number(langs.value);nativeInspect();nativeWanted='';draw();};language.append(langs);box.append(language);
  const repair=document.createElement('button');repair.id='nativeGeometryRepair';repair.type='button';repair.hidden=true;repair.textContent='Вернуть окно в границы экрана';
  repair.onclick=()=>{for(const p of Object.values(screens)){const key=p.elements[0].key,rec=config.options_layout[key];if(!rec)continue;const s={...p.elements[0].defaults,...rec};rec.width=Math.max(1,Math.min(758,s.width));rec.height=Math.max(1,Math.min(1024,s.height));rec.x=Math.max(0,Math.min(758-rec.width,s.x));rec.y=Math.max(0,Math.min(1024-rec.height,s.y));}nativeInspect();nativeChanged();};box.append(repair);
  const state=document.createElement('label');state.append('Редактируемое состояние');const select=document.createElement('select');select.id='elementEditState';select.add(new Option('Обычное','normal'));select.add(new Option('Выделенное','selected'));state.append(select);$('elementFields').before(state);
  select.onchange=()=>{nativeEditState=select.value;nativeInspect();draw();};
  $('previewSelection').onchange=()=>nativeSelect(Number($('previewSelection').value));$('previewPrevious').onclick=()=>nativeSelect(nativeIndex()-1);$('previewNext').onclick=()=>nativeSelect(nativeIndex()+1);
  $('previewChecked').onchange=()=>{nativeChecked[screenPath.at(-1)]=Number($('previewChecked').value);nativeWanted='';draw();};$('previewTime').onchange=()=>{nativeTimeFormat=Number($('previewTime').value);nativeWanted='';draw();};
  $('homeView').onclick=()=>nativeShow([]);$('optionsView').onclick=()=>nativeShow(['options']);$('screenBack').onclick=()=>nativeShow(screenPath.slice(0,-1));
  $('elementPicker').onchange=()=>{elementKey=$('elementPicker').value;const e=screens[screenPath.at(-1)].elements.find(e=>e.key===elementKey);if(e?.owner_index!==undefined)selectionByScreen[screenPath.at(-1)]=e.owner_index;graphicSelected='';nativeNavigation();nativeInspect();nativeWanted='';draw();};
  $('resetElement').onclick=()=>{delete config.options_layout[elementKey];nativeInspect();nativeChanged();};
  $('hideNativeElement').onclick=()=>{
    const e=screens[screenPath.at(-1)].elements.find(e=>e.key===elementKey),visible=!nativeEffective(e).visible;
    const saved=config.options_layout[elementKey]??={};saved.visible=visible;if(saved.selected)delete saved.selected.visible;
    nativeInspect();nativeChanged();
  };
}
