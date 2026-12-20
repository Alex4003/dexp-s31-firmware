/* Two cached rendering profiles. MONO normalization uses the native FT buffer; no configuration I/O in glyph/font hooks. */
#define RENDER_UI 0x6a30
#define RENDER_READER 0x6a31
#define RENDER_CHOICE 0x6a32
typedef struct {U32 magic,version,ui_aa,ui_sat,reader_aa,reader_sat,revision,checksum;} Render;
static Render render_cfg;
static U16 render_file[16];
static U32 render_seen,render_backup,render_last_mode=2,render_last_weight;
static int render_ok(const Render*r){return r->magic==0x31444e52&&r->version==1&&r->ui_aa<=3&&r->reader_aa<=3&&r->ui_sat<=4&&r->reader_sat<=4&&r->checksum==hash_bytes(r,sizeof(*r)-4);}
static void render_apply_ui(void);
static void render_apply_reader(U32);
static void render_ready(void){
    if(render_seen)return;render_seen=1;zero(&render_cfg,sizeof(render_cfg));copy(render_file,u"D:\\RENDER.CFG");
    U8 bytes[sizeof(Render)+1];
    for(U32 backup=0;backup<2;backup++)for(U32 drive=0;drive<2;drive++){
        U16 path[16];copy(path,render_file);path[0]='D'+drive;if(backup)copy(path+10,u"BAK");
        if(read_record(path,bytes,sizeof(bytes))==sizeof(Render)&&render_ok((const Render*)bytes)){
            memcpy(&render_cfg,bytes,sizeof(render_cfg));render_file[0]=path[0];render_backup=backup;goto loaded;
        }
    }
loaded:
    {void*m=*(void**)API_render_manager;if(m)render_last_mode=GET(m,4);render_last_weight=F(render_weight_get,U32(*)(void))();}
    render_apply_ui();render_apply_reader(0);
}
static U32 render_value(U32 domain,U32 field){return domain?(field?render_cfg.reader_sat:render_cfg.reader_aa):(field?render_cfg.ui_sat:render_cfg.ui_aa);}
static int render_commit(U32 domain,U32 field,U32 value,U32 reset){
    Render next;memcpy(&next,&render_cfg,sizeof(next));
    if(reset){if(domain){next.reader_aa=0;next.reader_sat=0;}else{next.ui_aa=0;next.ui_sat=0;}}
    else if(domain){if(field)next.reader_sat=value;else next.reader_aa=value;}else{if(field)next.ui_sat=value;else next.ui_aa=value;}
    if(value>(field?4:3))return 0;
    next.magic=0x31444e52;next.version=1;next.revision=render_cfg.revision+1;next.checksum=hash_bytes(&next,sizeof(next)-4);
    U16 temp[16],backup[16];copy(temp,render_file);copy(backup,temp);copy(temp+10,u"NEW");copy(backup+10,u"BAK");
    if(!record(temp,&next,sizeof(next)))return 0;
    Render old;U32 got=read_record(render_file,&old,sizeof(old));int valid=got==sizeof(old)&&render_ok(&old);
    if(valid&&!record(backup,&old,sizeof(old)))return 0;
    if(!record(render_file,&next,sizeof(next))){if(valid)record(render_file,&old,sizeof(old));else storage_unlink(render_file);return 0;}
    memcpy(&render_cfg,&next,sizeof(next));render_backup=0;
    if(domain)render_apply_reader(1);else render_apply_ui();return 1;
}
void render_font_update(void*c){
    const void*s=(const void*)API_render_ui_state;
    if(render_seen&&render_cfg.ui_aa&&(c==(void*)GET(s,8)||c==(void*)GET(s,0x18))){GET(c,0x48)=render_cfg.ui_aa!=1;GET(c,0x58)=render_cfg.ui_aa==3?1:0;}
    F(render_original_update,void(*)(void*))(c);
}
static void render_apply_ui(void){
    const void*s=(const void*)API_render_ui_state;
    for(U32 i=0;i<2;i++){void*c=(void*)GET(s,i?0x18:8);if(!c)continue;
        /* Restoring defaults restores the verified native LIGHT profile. */
        GET(c,0x48)=render_cfg.ui_aa!=1;GET(c,0x58)=!render_cfg.ui_aa||render_cfg.ui_aa==3?1:0;
        F(render_original_update,void(*)(void*))(c);
    }
}
void render_reader_aa(void*m,U32 requested){render_last_mode=requested;F(render_original_aa,void(*)(void*,U32))(m,render_seen&&render_cfg.reader_aa?render_cfg.reader_aa-1:requested);}
void render_reader_weight(int requested){render_last_weight=requested;F(render_original_weight,void(*)(int))(render_seen&&render_cfg.reader_sat?(int)render_cfg.reader_sat*75:requested);}
static void render_apply_reader(U32 redraw){
    if(!redraw&&!render_cfg.reader_aa&&!render_cfg.reader_sat)return;
    void*m=*(void**)API_render_manager;if(!m)return;
    F(render_original_weight,void(*)(int))(render_cfg.reader_sat?(int)render_cfg.reader_sat*75:(int)render_last_weight);
    F(render_original_aa,void(*)(void*,U32))(m,render_cfg.reader_aa?render_cfg.reader_aa-1:render_last_mode);
    if(redraw){U32 slot=F(render_font_index,U32(*)(void))();if(slot<6)F(render_font_reset,int(*)(U32))(slot);}
}
static U32 render_gray(U32 g,U32 level){U32 darker=(g*(g+1))>>8;return (g*(4-level)+darker*level)>>2;}
/* GUI blitters, including all rotated variants, consume one byte per pixel.
   Native MONO glyphs are packed MSB-first. Reuse the font context's existing
   FT_Bitmap conversion storage; native font_free releases this buffer. */
int render_font_glyph(void*c,U32 glyph,U32*bitmap,int*bx,int*by,int*ax,int*ay,void**owned){
    int rc=F(render_original_glyph,int(*)(void*,U32,U32*,int*,int*,int*,int*,void**))(c,glyph,bitmap,bx,by,ax,ay,owned);
    if(rc||(bitmap[3]&255)!=1||!bitmap[0]||!bitmap[1])return rc;
    U32 input[6]={bitmap[0],bitmap[1],bitmap[2],bitmap[5],2|(1u<<16),0};
    U8*out=(U8*)c+0x386c;
    U32 previous[6];memcpy(previous,out,24);
    rc=F(render_bitmap_convert,int(*)(void*,const void*,void*,int))(*(void**)c,input,out,1);
    if(rc){
        /* FT_Bitmap_Convert changes dimensions before growing its buffer. */
        memcpy(out,previous,24);
        if(*owned){F(glyph_done,void(*)(void*))(*owned);*owned=0;}
        zero(bitmap,24);*(U32*)API_ft_error=rc;return rc;
    }
    U8*data=(U8*)GET(out,12);int pitch=(int)GET(out,8);
    for(U32 y=0;y<bitmap[0];y++)for(U32 x=0;x<bitmap[1];x++)data[y*pitch+x]=data[y*pitch+x]?255:0;
    bitmap[2]=pitch;bitmap[3]=4;bitmap[4]=256;bitmap[5]=(U32)data;return 0;
}
/* Adapter supplies the caller's surface/rectangle registers as explicit args.
   Baseline math, skip threshold and clipping match the prior ARM dispatcher. */
void render_glyph(U8*start,U8*end,const U32*bitmap,const U8*color,U32 stride,const void*surface,const void*rect){
    U32 rows=bitmap[0],width=bitmap[1];int pitch=(int)bitmap[2];const U8*source=(const U8*)bitmap[5];
    if(start>=end||!source||!stride||rows>4096||width>4096)return;
    U32 tag=color[2],tone=(tag==0xe3||tag==0xe4)?color[3]:0,enhanced=tag==0xe1||tag==0xe3||tag==0xe4;
    U32 level=render_seen?render_cfg.ui_sat:0,white=color[1]==255;
    U32 clip=tag==0xe4,clipx=0,clipw=0;U8*clipstart=start;U8*rowstart=start;U8*rowend=end;
    if(clip){
        if(!surface||!rect)return;int x=*(const short*)rect-(int)H(surface,0x14),y=*(const short*)((const U8*)rect+2)-(int)H(surface,0x16);
        if(x<0)x=0;if(y<0)y=0;clipx=x;clipw=H(rect,4);U32 height=H(rect,6);if(!height||!clipw)return;
        clipstart=end-H(surface,0xa)*stride+(U32)y*stride+(U32)x;
        U8*limit=clipstart+(height-1)*stride+clipw;if(limit<end)end=limit;
        rowstart=clipstart-clipx;
        while(rowstart>start)rowstart-=stride;while(rowstart+stride<=start)rowstart+=stride;
        rowend=rowstart+clipx+clipw;rowstart+=clipx;if(rowstart<clipstart)rowstart=clipstart;
    }
    for(U32 y=0;y<rows&&start<end;y++,start+=stride,source+=pitch){
        for(U32 x=0;x<width;x++){
            U8*p=start+x;U32 a=source[x];if(a<=10||p>=end||(clip&&(p<rowstart||p>=rowend)))continue;
            U32 g=255-a;
            if(!white){if(enhanced)g=(g*(g+1))>>8;if(tone)g=(g*(256-tone)>>8)+tone;g=render_gray(g,level);}
            else g=255-render_gray(g,level);
            *p=(U8)g;
        }
        if(clip){rowend+=stride;rowstart=rowend-clipw;if(rowstart<clipstart)rowstart=clipstart;}
    }
}
static const U16 *render_aa_name(U32 domain,U32 value){
    static const U16*ui[]={u"Штатное",u"Выкл.",u"Обычное",u"Мягкое"};
    static const U16*reader[]={u"Штатное",u"Выкл.",u"По размеру",u"Вкл."};return domain?reader[value]:ui[value];
}
static const U16 *render_sat_name(U32 value){static const U16*names[]={u"Штатная",u"+1",u"+2",u"+3",u"+4"};return names[value];}
static int render_paint(void*w){
    void*c=(void*)GET(w,0x18);U32 domain=GET(c,0x68),field=GET(c,0x6c),choice=H(w,0x28)==RENDER_CHOICE,cursor=H(c,0x24);
    F(clear,int(*)(void*,int))(w,4);F(fill,int(*)(void*,int))(0,255);F(bitmap,int(*)(int,int,U32,U32))(0,0,0xb1bf,0);
    U8 white[8]={255,255,0xe3,255,255,255,8,0};F(utf_draw,int(*)(void*,int,int,int,const U16*,int,const void*,int))(w,24,8,710,domain?u"Текст чтения":u"Текст интерфейса",26,white,0);
    U32 count=choice?(field?5:4):3;
    for(U32 i=0;i<count;i++){
        int y=112+i*(choice?96:192);if(i==cursor)F(frame,int(*)(int,int))(32,y-14);
        const U16*text=choice?(field?render_sat_name(i):render_aa_name(domain,i)):i==0?u"Сглаживание":i==1?u"Насыщенность":u"По умолчанию";
        draw(w,y,text,i==cursor?29:26);
        if(!choice&&i<2)draw(w,y+64,i?render_sat_name(render_value(domain,1)):render_aa_name(domain,render_value(domain,0)),22);
    }
    if(!choice){draw(w,754,u"Изменения сохраняются автоматически",18);draw(w,798,domain?u"Для встроенного движка чтения":u"Общий профиль интерфейса",18);}
    if(GET(c,0x44))draw(w,912,u"Не удалось сохранить",22);else if(render_backup)draw(w,912,u"Восстановлено из копии",18);
    H(w,0x2a)=0;return 1;
}
static void *render_window(void*,U32,U32,U32);
static int render_key(void*w,U32 raw,U32 unused){
    (void)unused;if(raw>>16)return 1;U32 k=F(normalize,U32(*)(U32))(raw&65535);void*c=(void*)GET(w,0x18);
    U32 domain=GET(c,0x68),field=GET(c,0x6c),choice=H(w,0x28)==RENDER_CHOICE,cursor=H(c,0x24),count=choice?(field?5:4):3;
    if(k==2||k==6||k==0xff00){close_menu(w);return 1;}
    if(k==0x102){
        if(!choice&&cursor<2){render_window(w,domain,cursor,1);return 1;}
        if(render_commit(domain,field,choice?cursor:0,!choice)){if(choice){void*parent=(void*)GET(w,0x10);close_menu(w);if(parent)refresh(parent);}else{GET(c,0x44)=0;refresh(w);}}
        else{GET(c,0x44)=1;refresh(w);}return 1;
    }
    int step=k==0x16||k==0x19||k==0x1a||k==0x1e||k==0x11||k==0x12?-1:k==9||k==10||k==14||k==0x21||k==0x22||k==0x26||k==0x35||k==0x36?1:0;
    if(step){H(c,0x24)=(cursor+count+step)%count;GET(c,0x44)=0;refresh(w);}return 1;
}
static Event render_events[]={{0,1001,1001,init},{0,1004,1004,off_destroy},{0,1003,1003,render_paint},{0,1023,1023,render_key},{0,0xffffffff,0xffffffff,0}};
static U32 render_prototype[]={0,(U32)render_events,0xffffffff};
static void *render_window(void*parent,U32 domain,U32 field,U32 choice){
    U8*c=ALLOC(0x78);if(!c)return 0;zero(c,0x78);GET(c,0x68)=domain;GET(c,0x6c)=field;if(choice)H(c,0x24)=render_value(domain,field);
    void*w=F(create,void*(*)(void*,U32,U32,int,int,int,int,U32,U32,void*,U32,void*,U32))(parent,0x20000441,choice?RENDER_CHOICE:domain?RENDER_READER:RENDER_UI,0,0,758,1024,0,0,c,0,render_prototype,0);
    if(!w){FREE(c);return 0;}refresh(w);return w;
}
static void *open_render(void*parent,U32 domain){ui_ready();render_ready();return render_window(parent,domain,0,0);}
int render_reader_command(void*w,U32 command,U32 unused){
    if((command&65535)==0x141&&H((void*)GET(w,0x18),0x24)==7){open_render(w,1);return 1;}
    return F(render_original_command,int(*)(void*,U32,U32))(w,command,unused);
}
