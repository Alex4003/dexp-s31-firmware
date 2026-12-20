/* Optional UI settings. No filesystem work during boot or glyph drawing. */
#include "api.h"
typedef unsigned int U32;
typedef unsigned short U16;
typedef unsigned char U8;
#define F(name,type) ((type)(API_##name))
#define GET(p,o) (*(U32*)((U8*)(p)+(o)))
#define H(p,o) (*(U16*)((U8*)(p)+(o)))
#define ALLOC(n) F(malloc,void*(*)(U32))(n)
#define FREE(p) F(free,void(*)(void*))(p)
#define ID 0x6a21
#define OFF_ID 0x6a22
#define WALL_ID 0x6a23
#define FONT_ID 0x6a24
#define UI_ID 0x6a25
#define CUSTOM_ID 0x6a2a
#define CSS_ID 0x6a2b
#define CSS_CHOICE_ID 0x6a2c
#define OFF_RID 0x7ffe
#define LIMIT 128
#define PATH 240
typedef struct {U16 name[256];U32 dir;} Entry;
typedef struct {U16 path[PATH];U32 count,depth,overflow,error;Entry *items;void *choice;U16 setting[16];U32 cursor,kind,slot,face;} Menu;
typedef struct {U32 zero,first,last;void *fn;} Event;
static int paint(void*);
static int ui_validate(const U16*);
static int ui_apply(const U16*);
static void ui_revert(void);
static void ui_accept(void);
static int ui_current(U16*);
static void reading_ready(void);
static int reading_save_file(Menu*,const U16*);
static void *open_reading(void*);
static void reading_prepare_sample(void*);
static int css_validate(const U16*);
static int css_save(Menu*,const U16*);
static void css_ready(void);
static void *open_css(void*);
static void *css_choice(void*,U32);
static void *open_group(void*,U32);
static void render_ready(void);
static void *open_render(void*,U32);
static U32 kind_of(void*w){U32 id=H(w,0x28);return id==CSS_CHOICE_ID?4:id==0x6a28?3:id==UI_ID?2:id==OFF_ID?1:0;}
static const U16 *filename(U32 kind,U32 part){
    static const U16 *names[3][4]={{u"SLEEP.SET",u"SLEEP.PTH",u"SLEEP.NEW",u"SLEEP.BAK"},{u"POWEROFF.SET",u"POWEROFF.PTH",u"POWEROFF.NEW",u"POWEROFF.BAK"},{u"UIFONT.SET",u"UIFONT.PTH",u"UIFONT.NEW",u"UIFONT.BAK"}};return names[kind][part];
}
static int key(void*,U32,U32);
static void *open_menu(void*,Menu*,const U16*);
static U32 len(const U16 *s){U32 n=0;while(s[n])n++;return n;}
static void copy(U16*d,const U16*s){while((*d++=*s++));}
static void zero(void *p,U32 n){U8*b=p;while(n--)*b++=0;}
void __aeabi_memclr4(void*p,U32 n){zero(p,n);}
void *memcpy(void*d,const void*s,U32 n){U8*a=d;const U8*b=s;while(n--)*a++=*b++;return d;}
void __aeabi_memcpy(void*d,const void*s,U32 n){memcpy(d,s,n);}
void __aeabi_memcpy4(void*d,const void*s,U32 n){memcpy(d,s,n);}
unsigned long long __aeabi_uidivmod(U32 n,U32 d){return F(udiv,unsigned long long(*)(U32,U32))(n,d);}
U32 __aeabi_uidiv(U32 n,U32 d){return (U32)F(udiv,unsigned long long(*)(U32,U32))(n,d);}
static void refresh(void *w){F(invalidate,int(*)(void*,int))(w,1);}
static void close_menu(void*w){F(close_win,int(*)(void*,U32,U32))(w,0,0);}
static Menu *ctx(void*w){return (Menu*)GET(w,0x18);}
static int init(void*w,Menu*m,U32 unused){(void)unused;GET(w,0x18)=(U32)m;return 1;}
static int destroy(void*w){Menu*m=ctx(w);if(m){if(m->items)FREE(m->items);FREE(m);GET(w,0x18)=0;}return 1;}
static Event events[]={{0,1001,1001,init},{0,1004,1004,destroy},{0,1003,1003,paint},{0,1023,1023,key},{0,0xffffffff,0xffffffff,0}};
static U32 prototype[]={0,(U32)events,0xffffffff};
static int supported(const U16*s,U32 kind){U32 n=len(s);if(n<4)return 0;return s[n-4]=='.'&&(kind==4?((s[n-3]|32)=='c'&&(s[n-2]|32)=='s'&&(s[n-1]|32)=='s'):kind>=2?(((s[n-3]|32)=='t')&&((s[n-2]|32)=='t')&&((s[n-1]|32)=='f')):(((s[n-3]|32)=='b')&&((s[n-2]|32)=='m')&&((s[n-1]|32)=='p')));}
static void scan(Menu*m){
    m->items=ALLOC(sizeof(Entry)*LIMIT);if(!m->items){m->error=1;return;}
    if(!m->path[0]){copy(m->items[0].name,u"Память");copy(m->items[1].name,u"Карта");m->count=2;return;}
    void*d=F(opendir,void*(*)(const U16*))(m->path);if(!d){m->error=1;return;}
    U8 info[576];
    for(U32 i=0;i<8192;i++){
        if(F(readdir,int(*)(void*,void*))(d,info)!=0)break;
        const U16 *name=(const U16*)(info+8);U32 n=0;while(n<256&&name[n])n++;
        U32 dir=info[0x210]==3,file=info[0x210]==5;
        if(!n||n==256||name[0]=='.'||len(m->path)+n>=PATH||(!dir&&(!file||!supported(name,m->kind))))continue;
        if(m->count==LIMIT){m->overflow=1;break;}
        Entry*e=&m->items[m->count++];copy(e->name,name);e->dir=dir;
    }
    F(closedir,int(*)(void*))(d);
    /* Directory-first stable ordering, UTF16 lexical within each group. */
    for(U32 i=1;i<m->count;i++)for(U32 j=i;j;j--){Entry*a=&m->items[j-1],*b=&m->items[j];U32 k=0;while(a->name[k]&&a->name[k]==b->name[k])k++;
        if(a->dir>b->dir||(a->dir==b->dir&&a->name[k]<=b->name[k]))break;
        Entry t=*a;*a=*b;*b=t;
    }
}
static void draw(void*w,int y,const U16*s,int font){U8 black[8]={255,0,0xe3,0,255,255,8,0};F(utf_draw,int(*)(void*,int,int,int,const U16*,int,const void*,int))(w,48,y,650,s,font,black,0);}
static int paint(void*w){
    Menu*m=ctx(w);if(!m)return 1;
    F(clear,int(*)(void*,int))(w,4);F(fill,int(*)(void*,int))(0,255);
    F(bitmap,int(*)(int,int,U32,U32))(0,0,0xb1bf,0);
    U8 white[8]={255,255,0xe3,255,255,255,8,0};F(utf_draw,int(*)(void*,int,int,int,const U16*,int,const void*,int))(w,24,8,710,m->kind==4?u"Выбор CSS":m->kind>=2?u"Выбор TTF":u"Выбор BMP",26,white,0);
    U32 selected=m->cursor,first=selected/8*8;
    for(U32 i=first;i<m->count&&i<first+8;i++){
        int y=112+(i-first)*96;
        if(i==selected)F(frame,int(*)(int,int))(32,y-14);
        U16 line[260];U32 n=0;if(m->items[i].dir&&m->path[0]){line[n++]='[';line[n]=0;}else line[0]=0;
        copy(line+n,m->items[i].name);if(m->items[i].dir&&m->path[0]){n=len(line);line[n++]=']';line[n]=0;}
        draw(w,y,line,i==selected?29:26);
    }
    if(!m->count)draw(w,112,m->error?u"Папка недоступна":(m->kind==4?u"Нет файлов CSS":m->kind>=2?u"Нет файлов TTF":u"Нет файлов BMP"),26);
    if(m->error&&m->count)draw(w,880,u"Не удалось применить",24);
    if(m->overflow)draw(w,928,u"Показаны первые 128",18);
    else if(m->path[0])draw(w,928,m->path,18);
    H(w,0x2a)=0;return 1;
}
static void *open_menu(void*parent,Menu*owner,const U16*path){
    if(owner&&owner->depth>=16)return 0;
    Menu*m=ALLOC(sizeof(Menu));if(!m)return 0;zero(m,sizeof(Menu));copy(m->path,path);
    if(owner){m->depth=owner->depth+1;m->choice=owner->choice;copy(m->setting,owner->setting);m->kind=owner->kind;m->slot=owner->slot;m->face=owner->face;}else{
        m->choice=parent;m->kind=kind_of(parent);if(m->kind>=3){m->slot=GET((void*)GET(parent,0x18),0x68);m->face=GET((void*)GET(parent,0x18),0x6c);}const U16*old=(const U16*)GET((void*)GET(parent,0x18),0x40);copy(m->setting,old);
    }
    scan(m);
    void*w=F(create,void*(*)(void*,U32,U32,int,int,int,int,U32,U32,void*,U32,void*,U32))(parent,0x20000441,ID,0,0,758,1024,0,0,m,0,prototype,0);
    if(!w){if(m->items)FREE(m->items);FREE(m);return 0;}refresh(w);return w;
}
static void sibling(U16*d,const U16*setting,const U16*name){d[0]=setting[0];d[1]=':';d[2]='\\';copy(d+3,name);}
static int record(const U16*file,const void*data,U32 n){
    void*f=F(open,void*(*)(const U16*,const char*))(file,"wb");if(!f)return 0;
    U32 written=F(write,U32(*)(const void*,U32,U32,void*))(data,1,n,f);int rc=F(close,int(*)(void*))(f);if(written!=n||rc)return 0;
    U8 check[2048];if(n>sizeof(check))return 0;f=F(open,void*(*)(const U16*,const char*))(file,"rb");if(!f)return 0;
    U32 got=F(read,U32(*)(void*,U32,U32,void*))(check,1,n<=512?512:sizeof(check),f);F(close,int(*)(void*))(f);if(got!=n)return 0;
    for(U32 i=0;i<n;i++)if(check[i]!=((const U8*)data)[i])return 0;return 1;
}
static U32 read_record(const U16*file,void*data,U32 size){
    void*f=F(open,void*(*)(const U16*,const char*))(file,"rb");if(!f)return 0;
    U32 got=F(read,U32(*)(void*,U32,U32,void*))(data,1,size,f);F(close,int(*)(void*))(f);return got;
}
#include "storage.c"
static int selected_path(const U16*setting,U16*path,U32 kind){
    U8 mode[3];U32 got_mode=read_record(setting,mode,3);if(got_mode==2&&mode[0]=='S'&&mode[1]=='0')return 0;
    if(kind&&(got_mode!=2||mode[0]!='S'||mode[1]!='1'))return 0;
    U16 file[20];sibling(file,setting,filename(kind,1));U8 bytes[512];void*f=F(open,void*(*)(const U16*,const char*))(file,"rb");
    if(!f){if(kind)return -1;copy(path,u"D:\\Screens\\sleep.bmp");return 1;}
    U32 got=F(read,U32(*)(void*,U32,U32,void*))(bytes,1,512,f);F(close,int(*)(void*))(f);if(got<18)return -1;
    U32 n=*(U16*)(bytes+4);
    if(*(U32*)bytes!=0x31504c53||n<4||n>=PATH||got!=10+n*2||*(U16*)(bytes+6))return -1;
    const U16*p=(const U16*)(bytes+8);
    if((p[0]!='D'&&p[0]!='E')||p[1]!=':'||p[2]!='\\'||p[n])return -1;
    for(U32 i=0;i<n;i++)if(p[i]<32)return -1;
    copy(path,p);return 1;
}
int paint_choice(void*w){
    void*c=(void*)GET(w,0x18);const U16*setting=(const U16*)GET(c,0x40);U32 cursor=H(c,0x24),kind=kind_of(w);
    F(clear,int(*)(void*,int))(w,4);F(fill,int(*)(void*,int))(0,255);
    F(bitmap,int(*)(int,int,U32,U32))(0,0,0xb1bf,0);
    U8 white[8]={255,255,0xe3,255,255,255,8,0};F(utf_draw,int(*)(void*,int,int,int,const U16*,int,const void*,int))(w,24,8,710,kind>=2?u"Шрифт интерфейса":kind?u"Выключение":u"Сон",26,white,0);
    for(U32 i=0;i<2;i++){int y=112+i*96;if(i==cursor)F(frame,int(*)(int,int))(32,y-14);draw(w,y,i?u"Выбрать файл":u"По умолчанию",i==cursor?29:26);}
    draw(w,350,kind>=2?u"Текущий шрифт:":u"Текущая картинка:",22);U16 path[PATH];int state=selected_path(setting,path,kind);if(kind==2)state=ui_current(path);
    if(state<=0)draw(w,402,state?u"По умолчанию (ошибка пути)":kind>=2?u"PressStart":u"По умолчанию",22);
    else {
        /* Bound each line to 32 UTF16 units at 18 px. The complete 239-unit
           path fits in eight lines, including nested Cyrillic folders. */
        U32 n=len(path);for(U32 pos=0,line=0;pos<n;line++){
            U16 text[33];U32 take=n-pos;if(take>32)take=32;
            if(pos+take<n&&path[pos+take-1]>=0xd800&&path[pos+take-1]<=0xdbff)take--;
            for(U32 i=0;i<take;i++)text[i]=path[pos+i];text[take]=0;draw(w,402+line*44,text,18);pos+=take;
        }
    }
    if(kind==2){draw(w,820,u"Пример: Абв Ёё 0123",26);draw(w,866,u"Путь TTF: латиница",18);}
    else {draw(w,802,u"BMP, 8 бит (256 цветов)",18);draw(w,846,u"758 x 1024 пикселя",18);draw(w,890,u"Без сжатия (BI_RGB)",18);}
    if(GET(c,0x44))draw(w,930,u"Не сохранено",24);
    H(w,0x2a)=0;return 1;
}
static int save(Menu*m,const U16*path){
    U32 n=len(path);if(n<4||n>=PATH)return 0;
    /* Native 601422b0 is stat(path,info), NOT rename. Use only proven file
       read/write calls and verify the final destination before acknowledging.
       A bounded backup allows restoration after a failed write; no claim of
       atomicity across power loss is made. */
    U16 temp[20],dest[20],backup[20];sibling(temp,m->setting,filename(m->kind,2));sibling(dest,m->setting,filename(m->kind,1));sibling(backup,m->setting,filename(m->kind,3));
    U8 bytes[512];zero(bytes,sizeof(bytes));*(U32*)bytes=0x31504c53;*(U16*)(bytes+4)=n;copy((U16*)(bytes+8),path);
    if(!record(temp,bytes,10+n*2))return 0;
    U8 old[512];U32 old_size=read_record(dest,old,512);
    if(old_size==512)return 0;
    if(old_size&&!record(backup,old,old_size))return 0;
    if(!record(dest,bytes,10+n*2)){
        if(old_size)record(dest,old,old_size);else storage_unlink(dest);return 0;
    }
    /* Commit on exactly the volume where SLEEP.PTH was stored. The old
       toggle writer compares native path pointer identity, not text, and
       therefore cannot accept this independently owned path copy. */
    if(!record(m->setting,"S1",2)){
        if(old_size)record(dest,old,old_size);else storage_unlink(dest);return 0;
    }
    return 1;
}
static int key(void*w,U32 raw,U32 unused){
    (void)unused;Menu*m=ctx(w);if(!m||raw>>16)return 1;U32 k=F(normalize,U32(*)(U32))(raw&65535),i=m->cursor;
    if(k==2||k==6||k==0xff00){close_menu(w);return 1;}
    if(k==0x102&&i<m->count){
        U16 path[PATH];copy(path,m->path);
        if(!path[0]){copy(path,i?u"E:\\":u"D:\\");open_menu(w,m,path);return 1;}
        copy(path+len(path),m->items[i].name);
        if(m->items[i].dir){U32 n=len(path);if(n+1<PATH){path[n++]='\\';path[n]=0;open_menu(w,m,path);}return 1;}
        void*p=0;int valid=m->kind==4?css_validate(path):m->kind>=2?ui_validate(path):((p=F(decode,void*(*)(const U16*))(path))!=0);if(p)FREE(p);
        if(valid&&(m->kind!=2||ui_apply(path))){if(m->kind==4?css_save(m,path):m->kind==3?reading_save_file(m,path):save(m,path)){
            if(m->kind==2)ui_accept();if(m->kind==3)reading_prepare_sample(m->choice);
            void*choice=m->choice;GET((void*)GET(choice,0x18),0x44)=0;H((void*)GET(choice,0x18),0x24)=m->kind==3&&m->face?2:1;
            /* Close this picker chain, retaining the native choice parent. */
            while(w!=choice){void*parent=(void*)GET(w,0x10);close_menu(w);w=parent;}refresh(choice);return 1;
        }if(m->kind==2)ui_revert();}m->error=1;refresh(w);return 1;
    }
    int d=0;
    if(k==0x16||k==0x19||k==0x1a||k==0x1e)d=-1;
    if(k==9||k==10||k==14||k==0x21||k==0x22||k==0x26||k==0x35||k==0x36)d=1;
    if(k==0x11||k==0x12)d=-8;if(k==0x31||k==0x32)d=8;
    if(d&&m->count){int next=(int)i+d;if(next<0)next=m->count-1;if(next>=(int)m->count)next=0;m->cursor=next;m->error=0;refresh(w);}return 1;
}
void *open_picker(void*parent){return open_menu(parent,0,u"");}

/* Choice windows share the cursor/path/error offsets. The new off choice
   owns a 0x68-byte context and its own lifecycle, independent of ListWin. */
int mode_write(U32 value,const U16*path){return value<=1&&record(path,value?"S1":"S0",2);}
int choice_enter(void*w){
    void*c=(void*)GET(w,0x18);
    if(H(c,0x24)==1){if(!open_picker(w)){GET(c,0x44)=1;refresh(w);}return 1;}
    U32 kind=kind_of(w);if(kind==2&&!ui_apply(0)){GET(c,0x44)=1;refresh(w);return 1;}
    if(record((const U16*)GET(c,0x40),"S0",2)){if(kind==2)ui_accept();close_menu(w);}
    else{if(kind==2)ui_revert();GET(c,0x44)=1;refresh(w);}return 1;
}
static int off_destroy(void*w){void*c=(void*)GET(w,0x18);if(c)FREE(c);GET(w,0x18)=0;return 1;}
static int off_key(void*w,U32 raw,U32 unused){
    (void)unused;if(raw>>16)return 1;U32 k=F(normalize,U32(*)(U32))(raw&65535);void*c=(void*)GET(w,0x18);
    if(k==2||k==6||k==0xff00){close_menu(w);return 1;}if(k==0x102)return choice_enter(w);
    int move=k==0x16||k==0x19||k==0x1a||k==0x1e||k==0x11||k==0x12||k==0x31||k==0x32||k==9||k==10||k==14||k==0x21||k==0x22||k==0x26||k==0x35||k==0x36;
    if(move){H(c,0x24)=!H(c,0x24);GET(c,0x44)=0;refresh(w);}return 1;
}
static Event off_events[]={{0,1001,1001,init},{0,1004,1004,off_destroy},{0,1003,1003,paint_choice},{0,1023,1023,off_key},{0,0xffffffff,0xffffffff,0}};
static U32 off_prototype[]={0,(U32)off_events,0xffffffff};
static U32 setting_for(U16*setting,U32 kind){
    U8 mode[3];setting[0]='D';setting[1]=':';setting[2]='\\';copy(setting+3,filename(kind,0));
    if(read_record(setting,mode,3)==2&&mode[0]=='S'&&mode[1]<='1'&&mode[1]>='0')return mode[1]-'0';
    setting[0]='E';if(read_record(setting,mode,3)==2&&mode[0]=='S'&&mode[1]<='1'&&mode[1]>='0')return mode[1]-'0';
    setting[0]='D';return kind?0:1;
}
static U32 off_setting(U16*setting){return setting_for(setting,1);}
static void *choice_window(void*parent,U32 kind){
    U8*c=ALLOC(0x68);if(!c)return 0;zero(c,0x68);U16*setting=(U16*)(c+0x48);H(c,0x24)=setting_for(setting,kind);GET(c,0x40)=(U32)setting;
    void*w=F(create,void*(*)(void*,U32,U32,int,int,int,int,U32,U32,void*,U32,void*,U32))(parent,0x20000441,kind>=2?UI_ID:kind?OFF_ID:0x6a20,0,0,758,1024,0,0,c,0,off_prototype,0);
    if(!w){FREE(c);return 0;}refresh(w);return w;
}
void *open_sleep_choice(void*parent){return choice_window(parent,0);}
void *open_poweroff_choice(void*parent){return choice_window(parent,1);}
void *open_ui_choice(void*parent){return choice_window(parent,2);}
static int group_paint(void*w){
    U32 wall=H(w,0x28)==WALL_ID,custom=H(w,0x28)==CUSTOM_ID,count=custom?5:2;void*c=(void*)GET(w,0x18);
    F(clear,int(*)(void*,int))(w,4);F(fill,int(*)(void*,int))(0,255);F(bitmap,int(*)(int,int,U32,U32))(0,0,0xb1bf,0);
    U8 white[8]={255,255,0xe3,255,255,255,8,0};F(utf_draw,int(*)(void*,int,int,int,const U16*,int,const void*,int))(w,24,8,710,custom?u"Кастомизация":wall?u"Обои":u"Шрифты",26,white,0);
    for(U32 i=0;i<count;i++){int y=112+i*96;if(i==H(c,0x24))F(frame,int(*)(int,int))(32,y-14);draw(w,y,custom?(i==0?u"Обои":i==1?u"Шрифты":i==2?u"CSS":i==3?u"Текст интерфейса":u"Текст чтения"):wall?(i?u"Выключение":u"Сон"):(i?u"Шрифты чтения":u"Шрифт интерфейса"),i==H(c,0x24)?29:26);}
    if(GET(c,0x44))draw(w,900,u"Не удалось открыть",24);H(w,0x2a)=0;return 1;
}
static int group_key(void*w,U32 raw,U32 unused){
    (void)unused;if(raw>>16)return 1;U32 k=F(normalize,U32(*)(U32))(raw&65535);void*c=(void*)GET(w,0x18);
    if(k==2||k==6||k==0xff00){close_menu(w);return 1;}
    if(H(w,0x28)==CUSTOM_ID){
        U32 i=H(c,0x24);if(k==0x102){if(!(i>=3?open_render(w,i-3):i==2?open_css(w):open_group(w,i?FONT_ID:WALL_ID))){GET(c,0x44)=1;refresh(w);}return 1;}
        int move=k==0x16||k==0x19||k==0x1a||k==0x1e||k==0x11||k==0x12?-1:k==9||k==10||k==14||k==0x21||k==0x22||k==0x26||k==0x35||k==0x36?1:0;
        if(move){H(c,0x24)=(i+5+move)%5;GET(c,0x44)=0;refresh(w);}return 1;
    }
    if(k==0x102){if(!(H(w,0x28)==FONT_ID&&H(c,0x24)?open_reading(w):choice_window(w,H(w,0x28)==WALL_ID?H(c,0x24):2))){GET(c,0x44)=1;refresh(w);}return 1;}
    return off_key(w,raw,0);
}
static Event group_events[]={{0,1001,1001,init},{0,1004,1004,off_destroy},{0,1003,1003,group_paint},{0,1023,1023,group_key},{0,0xffffffff,0xffffffff,0}};
static U32 group_prototype[]={0,(U32)group_events,0xffffffff};
static void *open_group(void*parent,U32 id){
    void*c=ALLOC(0x68);if(!c)return 0;zero(c,0x68);
    void*w=F(create,void*(*)(void*,U32,U32,int,int,int,int,U32,U32,void*,U32,void*,U32))(parent,0x20000441,id,0,0,758,1024,0,0,c,0,group_prototype,0);
    if(!w){FREE(c);return 0;}refresh(w);return w;
}
void *open_wallpapers(void*parent){return open_group(parent,WALL_ID);}
void *open_fonts(void*parent){return open_group(parent,FONT_ID);}
void *open_customization(void*parent){return open_group(parent,CUSTOM_ID);}
#include "ui.c"
#include "aliases.c"
#include "samples.c"
#include "reading.c"
#include "battery.c"
#include "css.c"
#include "lists.c"
#include "light.c"
#include "render.c"
#include "catalog.c"
static void *off_pixels;
static void release_poweroff(void){if(off_pixels)FREE(off_pixels);off_pixels=0;}
int poweroff_create(void){
    release_poweroff();U16 setting[16],path[PATH];off_setting(setting);
    if(selected_path(setting,path,1)==1)off_pixels=F(decode,void*(*)(const U16*))(path);
    /* Native gray bitmap mode 8 reserves 0x7f for transparency. Replace this
       one gray level so a full-screen photo cannot retain old screen pixels. */
    if(off_pixels)for(U32 i=0;i<758*1024;i++)if(((U8*)off_pixels)[i]==127)((U8*)off_pixels)[i]=126;
    return F(original_poweroff_create,int(*)(void))();
}
int poweroff_paint(void*w){
    if(!off_pixels)return F(original_poweroff_paint,int(*)(void*))(w);
    /* Same gray window bitmap path as the stock shutdown, including damage. */
    F(window_bitmap,int(*)(void*,int,int,U32,const void*,int))(w,0,0,OFF_RID,0,8);
    H(w,0x2a)=0;return 1;
}
int poweroff_destroy(void*w){release_poweroff();return F(original_poweroff_destroy,int(*)(void*))(w);}
void *poweroff_resource(U32 id,U32 resource,U32 cache,U32*size){
    (void)id;(void)resource;(void)cache;
    if(id==0x7ffc)return sample_resource(size);
    const U16 header[7]={758,1024,8,4,0xcdcd,0xcdcd,0xcdcd};
    memcpy((void*)API_bitmap_header,header,14);*size=758*1024;return off_pixels;
}

