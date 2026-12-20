/* Six stable native slots; regular TTF defines the replacement family.
   Other faces explicitly use stock, the regular face, or a matching TTF. */
#define READ_ID 0x6a26
#define SLOT_ID 0x6a27
#define FACE_ID 0x6a28
#define SAMPLES_ID 0x6a29
#define RSLOTS 6
#define RMAGIC 0x31464452
static const U16 *stock_names[]={u"Arial",u"Consola",u"Corbel",u"Times New Roman",u"Trebuc",u"Verdana"};
static const U16 *face_names[]={u"Обычный",u"Полужирный",u"Курсив",u"Жирный курсив"};
typedef struct {U32 magic,version,revision,mode[4];U16 name[48];char file[4][PATH];U32 checksum;} Reading;
static Reading reading[RSLOTS];
static U16 reading_files[RSLOTS][20];
static U32 reading_seen,reading_valid[RSLOTS];
static U32 hash_bytes(const void*p,U32 n){const U8*b=p;U32 h=2166136261;while(n--)h=(h^*b++)*16777619;return h;}
static void reading_defaults(Reading*r){zero(r,sizeof(*r));r->magic=RMAGIC;r->version=1;}
static void widen(U16*d,const char*s){U32 i=0;do{d[i]=(U8)s[i];}while(s[i++]);}
static int reading_record_ok(const Reading*r){
    if(r->magic!=RMAGIC||r->version!=1||r->checksum!=hash_bytes(r,sizeof(*r)-4)||r->name[47])return 0;
    for(U32 i=0;i<4;i++){
        if(r->mode[i]>2||(!i&&r->mode[i]==2))return 0;
        if(r->mode[i]!=1)continue;const char*s=r->file[i];U32 n=0;
        while(n<PATH&&s[n]){if((U8)s[n]<32||(U8)s[n]>126)return 0;n++;}
        if(n<4||n==PATH||(s[0]!='D'&&s[0]!='E')||s[1]!=':'||s[2]!='\\')return 0;
    }return 1;
}
static void reading_ready(void){
    if(reading_seen)return;reading_seen=1;
    for(U32 i=0;i<RSLOTS;i++){
        U16*file=reading_files[i];copy(file,u"D:\\READ0.CFG");file[7]='0'+i;reading_defaults(&reading[i]);
        Reading r;U8 bytes[sizeof(r)+1];reading_valid[i]=0;
        for(U32 drive=0;drive<2;drive++){
            file[0]='D'+drive;
            if(read_record(file,bytes,sizeof(bytes))==sizeof(r)&&(memcpy(&r,bytes,sizeof(r)),reading_record_ok(&r))){memcpy(&reading[i],&r,sizeof(r));break;}
            if(drive==1)file[0]='D';
        }
    }
}
static int reading_commit(U32 slot,Reading*r){
    r->magic=RMAGIC;r->version=1;r->revision=reading[slot].revision+1;r->checksum=hash_bytes(r,sizeof(*r)-4);
    U16 temp[20],backup[20];copy(temp,reading_files[slot]);copy(backup,temp);U32 n=len(temp);temp[n-3]='N';temp[n-2]='E';temp[n-1]='W';backup[n-3]='B';backup[n-2]='A';backup[n-1]='K';
    if(!record(temp,r,sizeof(*r)))return 0;
    Reading old;U32 got=read_record(reading_files[slot],&old,sizeof(old));
    if(got==sizeof(old)&&!record(backup,&old,sizeof(old)))return 0;
    if(!record(reading_files[slot],r,sizeof(*r))){if(got==sizeof(old))record(reading_files[slot],&old,sizeof(old));else storage_unlink(reading_files[slot]);return 0;}
    memcpy(&reading[slot],r,sizeof(*r));reading_valid[slot]=0;return 1;
}
static int reading_save_file(Menu*m,const U16*file){
    if(m->slot>=RSLOTS||m->face>=4||!font_family[0])return 0;
    Reading next;memcpy(&next,&reading[m->slot],sizeof(next));
    if(m->face&&next.mode[0]!=1)return 0;
    if(!m->face){
        copy(next.name,font_family);
        /* A new regular family starts with explicit regular-for-all modes. */
        for(U32 i=1;i<4;i++){next.mode[i]=2;zero(next.file[i],PATH);}
    }
    if(!narrow(next.file[m->face],file))return 0;next.mode[m->face]=1;return reading_commit(m->slot,&next);
}
void *reading_descriptor(U32 slot){
    if(slot>=RSLOTS||!ui_seen)return F(original_descriptor,void*(*)(U32))(slot);
    reading_ready();Reading*r=&reading[slot];reading_valid[slot]=2;
    if(r->mode[0]!=1)return F(original_descriptor,void*(*)(U32))(slot);
    U16 file[PATH],family[48];
    for(U32 i=0;i<4;i++)if(r->mode[i]==1){
        widen(file,r->file[i]);if(!ui_validate(file)||!font_family[0])return F(original_descriptor,void*(*)(U32))(slot);
        if(!i)copy(family,font_family);
    }
    copy(r->name,family);
    char aliases[4][PATH+10];const char*names[4];
    for(U32 i=0;i<4;i++){
        const char*source=r->mode[i]==1?r->file[i]:r->mode[i]==2?r->file[0]:(const char*)(API_reading_table+slot*128+i*32);
        U32 n=0;if(!r->mode[i]){const char*base="C:\\FONT\\";while(*base)aliases[i][n++]=*base++;}
        while(*source&&n<PATH-1)aliases[i][n++]=*source++;
        const char*tag="|DXR00.TTF";U32 first=n;while(*tag)aliases[i][n++]=*tag++;aliases[i][n]=0;aliases[i][first+4]='0'+slot;aliases[i][first+5]='0'+i;names[i]=aliases[i];
    }
    void*d=F(descriptor_new,void*(*)(const char*,const char*,const char*,const char*,const char*))("C:\\FONT",names[0],names[1],names[2],names[3]);if(d){for(U32 i=0;i<5;i++)if(!GET(d,i*4)){F(descriptor_free,int(*)(void*))(d);return F(original_descriptor,void*(*)(U32))(slot);}reading_valid[slot]=1;}return d;
}
int absolute_font_join(void*dest,void*manager,void*name){
    U32 shared=GET(name,0);const char*p=shared?(const char*)GET((void*)shared,12):0;
    if(p&&((p[0]>='A'&&p[0]<='Z')||(p[0]>='a'&&p[0]<='z'))&&p[1]==':'&&(p[2]=='\\'||p[2]=='/'))return F(string_copy,int(*)(void*,void*))(dest,name);
    return F(original_join,int(*)(void*,void*,void*))(dest,manager,name);
}
int reading_label(void*w,U32 text,int left,int y,U32 angle,U32 kind,U32 font,const void*color,U32 width){
    if(!kind&&H(w,0x28)==0x321a&&text==0x6a40){text=(U32)u"Отрисовка текста";kind=1;}
    if(!kind&&H(w,0x28)==0x321a&&reading_seen){
        const U16*sids=(const U16*)API_reading_sids;
        for(U32 i=0;i<RSLOTS;i++)if(text==sids[i]&&reading_valid[i]!=2&&reading[i].mode[0]==1){text=(U32)reading[i].name;kind=1;break;}
    }
    return F(original_label,int(*)(void*,U32,int,int,U32,U32,U32,const void*,U32))(w,text,left,y,angle,kind,font,color,width);
}
typedef struct {U8 *pixels[4];U32 count;} ReadingSamples;
static void sample_path(U32 slot,U32 face,char*out){
    Reading*r=&reading[slot];const char*p=r->mode[face]==1?r->file[face]:r->mode[face]==2&&r->mode[0]==1?r->file[0]:(const char*)(API_reading_table+slot*128+face*32);U32 n=0;
    if(p[1]!=':'){const char*base="C:\\FONT\\";while(*base)out[n++]=*base++;}while(*p&&n<PATH-1)out[n++]=*p++;out[n]=0;
}
static void reading_release_samples(void*c){
    ReadingSamples*s=(ReadingSamples*)GET(c,0x70);if(!s)return;for(U32 i=0;i<s->count;i++)if(s->pixels[i])FREE(s->pixels[i]);FREE(s);GET(c,0x70)=0;
}
static void reading_prepare_sample(void*w){
    U32 id=H(w,0x28);if(id!=FACE_ID&&id!=SAMPLES_ID)return;void*c=(void*)GET(w,0x18);reading_release_samples(c);
    ReadingSamples*s=ALLOC(sizeof(*s));if(!s)return;zero(s,sizeof(*s));s->count=id==SAMPLES_ID?4:1;GET(c,0x70)=(U32)s;
    for(U32 i=0;i<s->count;i++){char path[PATH];sample_path(GET(c,0x68),id==SAMPLES_ID?i:GET(c,0x6c),path);s->pixels[i]=sample_render(path);}
}
static void reading_draw_sample(void*w,U32 item,int y){
    void*c=(void*)GET(w,0x18);ReadingSamples*s=(ReadingSamples*)GET(c,0x70);
    if(!s||item>=s->count||!s->pixels[item]){draw(w,y+18,u"Образец недоступен",20);return;}
    sample_active=s->pixels[item];F(window_bitmap,int(*)(void*,int,int,U32,const void*,int))(w,48,y,0x7ffc,0,8);sample_active=0;
}
static int reading_destroy(void*w){void*c=(void*)GET(w,0x18);if(c)reading_release_samples(c);return off_destroy(w);}
static int reading_paint(void*w){
    void*c=(void*)GET(w,0x18);U32 id=H(w,0x28),slot=GET(c,0x68),face=GET(c,0x6c),cursor=H(c,0x24),count=id==READ_ID?8:id==SLOT_ID?6:id==SAMPLES_ID?0:face?3:2;
    F(clear,int(*)(void*,int))(w,4);F(fill,int(*)(void*,int))(0,255);F(bitmap,int(*)(int,int,U32,U32))(0,0,0xb1bf,0);
    const U16*title=id==READ_ID?u"Шрифты чтения":id==SLOT_ID?stock_names[slot]:id==SAMPLES_ID?u"Образцы":face_names[face];
    U8 white[8]={255,255,0xe3,255,255,255,8,0};F(utf_draw,int(*)(void*,int,int,int,const U16*,int,const void*,int))(w,24,8,710,title,26,white,0);
    for(U32 i=0;i<count;i++){
        const U16*text=id==READ_ID?(i<6?stock_names[i]:i==6?u"Перечитать файлы":u"Сбросить все"):id==SLOT_ID?(i<4?face_names[i]:i==4?u"Образцы":u"По умолчанию"):!i?u"По умолчанию":face&&i==1?u"Как обычный":u"Выбрать файл";
        int y=112+i*96;if(i==cursor)F(frame,int(*)(int,int))(32,y-14);draw(w,y,text,i==cursor?29:26);
    }
    if(id==SLOT_ID){draw(w,730,u"Гарнитура:",22);draw(w,778,reading[slot].mode[0]==1?reading[slot].name:stock_names[slot],22);}
    if(id==FACE_ID){
        Reading*r=&reading[slot];U32 mode=r->mode[face];draw(w,430,u"Выбрано:",22);
        if(mode!=1)draw(w,478,mode==2?u"Обычное начертание":u"Штатный файл",22);
        else{U16 path[PATH];widen(path,r->file[face]);U32 n=len(path);for(U32 pos=0,line=0;pos<n;line++){U16 part[33];U32 k=n-pos;if(k>32)k=32;for(U32 i=0;i<k;i++)part[i]=path[pos+i];part[k]=0;draw(w,478+line*34,part,18);pos+=k;}}
    }
    if(id==FACE_ID){draw(w,766,u"Образец:",18);reading_draw_sample(w,0,806);}
    if(id==SAMPLES_ID)for(U32 i=0;i<4;i++){int y=112+i*208;draw(w,y,face_names[i],24);char path[PATH];sample_path(slot,i,path);const char*name=path;for(const char*p=path;*p;p++)if(*p=='\\')name=p+1;U16 line[PATH];widen(line,name);draw(w,y+36,line,18);reading_draw_sample(w,i,y+72);}
    if(GET(c,0x44))draw(w,944,GET(c,0x44)==2?u"Файлы перечитаны":u"Не сохранено",18);
    H(w,0x2a)=0;return 1;
}
static void *reading_window(void*,U32,U32,U32);
static int reading_key(void*w,U32 raw,U32 unused){
    (void)unused;if(raw>>16)return 1;U32 k=F(normalize,U32(*)(U32))(raw&65535);void*c=(void*)GET(w,0x18);U32 id=H(w,0x28),slot=GET(c,0x68),face=GET(c,0x6c),cursor=H(c,0x24),count=id==READ_ID?8:id==SLOT_ID?6:id==SAMPLES_ID?0:face?3:2;
    if(k==2||k==6||k==0xff00){close_menu(w);return 1;}
    if(k==0x102){
        if(id==READ_ID){
            if(cursor<6)reading_window(w,SLOT_ID,cursor,0);
            else if(cursor==6){reading_seen=0;reading_ready();GET(c,0x44)=2;refresh(w);}
            else{U32 ok=1;for(U32 i=0;i<RSLOTS;i++){Reading r;reading_defaults(&r);if(!reading_commit(i,&r))ok=0;}GET(c,0x44)=ok?0:1;refresh(w);}return 1;
        }
        if(id==SLOT_ID&&cursor<4){reading_window(w,FACE_ID,slot,cursor);return 1;}
        if(id==SLOT_ID&&cursor==4){reading_window(w,SAMPLES_ID,slot,0);return 1;}
        if(id==SAMPLES_ID)return 1;
        if(id==FACE_ID&&cursor==(face?2:1)){if(!open_picker(w)){GET(c,0x44)=1;refresh(w);}return 1;}
        Reading next;memcpy(&next,&reading[slot],sizeof(next));
        if(id==SLOT_ID||!face)reading_defaults(&next);else{next.mode[face]=cursor?2:0;zero(next.file[face],PATH);}
        if(reading_commit(slot,&next))close_menu(w);else{GET(c,0x44)=1;refresh(w);}return 1;
    }
    int d=0;if(k==0x16||k==0x19||k==0x1a||k==0x1e||k==0x11||k==0x12)d=-1;
    if(k==9||k==10||k==14||k==0x21||k==0x22||k==0x26||k==0x35||k==0x36||k==0x31||k==0x32)d=1;
    if(d&&count){int n=(int)cursor+d;if(n<0)n=count-1;if(n>=(int)count)n=0;H(c,0x24)=n;GET(c,0x44)=0;refresh(w);}return 1;
}
static Event reading_events[]={{0,1001,1001,init},{0,1004,1004,reading_destroy},{0,1003,1003,reading_paint},{0,1023,1023,reading_key},{0,0xffffffff,0xffffffff,0}};
static U32 reading_prototype[]={0,(U32)reading_events,0xffffffff};
static void *reading_window(void*parent,U32 id,U32 slot,U32 face){
    U8*c=ALLOC(0x78);if(!c)return 0;zero(c,0x78);GET(c,0x68)=slot;GET(c,0x6c)=face;GET(c,0x40)=(U32)(c+0x48);copy((U16*)(c+0x48),reading_files[slot]);
    if(id==FACE_ID){U32 mode=reading[slot].mode[face];H(c,0x24)=mode==1?(face?2:1):mode==2?1:0;}
    void*w=F(create,void*(*)(void*,U32,U32,int,int,int,int,U32,U32,void*,U32,void*,U32))(parent,0x20000441,id,0,0,758,1024,0,0,c,0,reading_prototype,0);
    if(!w){FREE(c);return 0;}reading_prepare_sample(w);refresh(w);return w;
}
static void *open_reading(void*parent){reading_ready();return reading_window(parent,READ_ID,0,0);}
