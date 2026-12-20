'use strict';
let previewFont=null,fontRequest=0,fontUploadRequest=0,readingPreviewRequest=0,readingPreviewFont=null;
function fontData(){return config.fonts??={system:null,reading:{}};}
function fontPreviewConfig(){return {...config,fonts:{system:fontData().system,reading:{}}};}
function fontBytes(font){return Uint8Array.from(atob(font.data),ch=>ch.charCodeAt(0));}
function resetPreviewFont(){if(previewFont)document.fonts.delete(previewFont);previewFont=null;}
function fontControls(message){
  const font=fontData().system;$('fontReset').hidden=!font;
  $('fontStatus').textContent=message||(font?font.name+' · отдельный системный файл':'Штатная Verdana · шрифты чтения независимы');
  $('systemFontSample').style.fontFamily=font&&previewFont?'DexpUploaded':'Verdana, sans-serif';
}
async function restorePreviewFont(){
  const request=++fontRequest;resetPreviewFont();fontControls();const font=fontData().system;
  if(!font){draw();return;}
  try{
    const face=await new FontFace('DexpUploaded',fontBytes(font)).load();if(request!==fontRequest)return;
    document.fonts.add(face);previewFont=face;fontControls();draw();
  }catch{if(request===fontRequest){fontControls(font.name+' · браузер не смог показать образец');draw();}}
}
async function readingFontControls(){
  const slot=$('readingFontSlot').value,fonts=fontData().reading,font=fonts[slot],request=++readingPreviewRequest;
  if(readingPreviewFont)document.fonts.delete(readingPreviewFont);readingPreviewFont=null;
  $('readingFontSample').style.fontFamily='Verdana, sans-serif';
  $('readingFontReset').disabled=!font;
  $('readingFontStatus').textContent=font?font.name+' → '+slot:'Штатный файл '+slot;
  $('readingFontChanges').replaceChildren();
  for(const [target,replacement] of Object.entries(fonts)){
    const row=document.createElement('div');row.className='font-replacement';
    const button=document.createElement('button');button.type='button';button.textContent=target+' → '+replacement.name;
    button.onclick=()=>{$('readingFontSlot').value=target;readingFontControls();};row.append(button);$('readingFontChanges').append(row);
  }
  if(!font)return;
  try{
    const face=await new FontFace('DexpReadingUploaded',fontBytes(font)).load();if(request!==readingPreviewRequest)return;
    document.fonts.add(face);readingPreviewFont=face;$('readingFontSample').style.fontFamily='DexpReadingUploaded';
  }catch{if(request===readingPreviewRequest)$('readingFontStatus').textContent+=' · браузер не смог показать образец';}
}
function fontsChanged(){
  dirty=true;nativeWanted='';nativeCache=null;graphicPreview=null;graphicWanted='';fontControls();readingFontControls();draw();
}
async function fontUpload(input,slot){
  const file=input.files[0];input.value='';if(!file)return;
  const request=++fontUploadRequest,current=config,status=slot?'readingFontStatus':'fontStatus';
  try{
    if(!/\.ttf$/i.test(file.name)||file.name.length>180||!file.size||file.size>(info.max_font_bytes??2097152))throw Error('Выберите статический TTF до 2 МиБ');
    $(status).textContent='Проверяю '+file.name+'…';
    const bytes=new Uint8Array(await file.arrayBuffer());
    await new FontFace('DexpValidation',bytes).load();
    let binary='';for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));
    const font={name:file.name,data:btoa(binary)},candidate=clone(config);
    if(slot)candidate.fonts.reading[slot]=font;else candidate.fonts.system=font;
    const result=await api('/api/normalize',{config:candidate});
    if(request!==fontUploadRequest||config!==current)return;
    config.fonts=result.config.fonts;fontsChanged();if(!slot)await restorePreviewFont();
  }catch(error){if(request===fontUploadRequest)$(status).textContent=error.message||'Не удалось загрузить шрифт';}
}
function fontsInit(){
  $('readingFontSlot').replaceChildren(...info.font_slots.map(item=>new Option(item.label+' · '+item.slot,item.slot)));
  $('fontUpload').onchange=()=>fontUpload($('fontUpload'),null);
  $('readingFontUpload').onchange=()=>fontUpload($('readingFontUpload'),$('readingFontSlot').value);
  $('fontReset').onclick=()=>{++fontUploadRequest;fontData().system=null;fontsChanged();restorePreviewFont();};
  $('readingFontReset').onclick=()=>{++fontUploadRequest;delete fontData().reading[$('readingFontSlot').value];fontsChanged();};
  $('readingFontSlot').onchange=readingFontControls;
  fontControls();readingFontControls();restorePreviewFont();
}
