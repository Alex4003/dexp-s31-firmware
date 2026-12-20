#define ROWS 8
#define FILEMAX 512
enum {FONTS=1,SCREENS,READS,SLOT,PICK,PREVIEW,LABEL,NOTICE,SET_PREVIEW};
typedef struct {char name[PATHMAX];u32 dir;} Entry;
typedef struct Menu {u32 kind,cursor,count,slot,face,target,depth,cursors[16],overflow;struct Menu *owner;Reading edit;char folder[PATHMAX],path[PATHMAX],text[160];Entry *files;u8 *pixels;u32 alphabet;void *parent;} Menu;
static const char *families[6]={"Arial","Consola","Corbel","Times New Roman","Trebuc","Verdana"};
static const char *faces[4]={"Обычный","Полужирный","Курсив","Жирный курсив"};
static const u8 black[8]={255,0,0xe3,0,255,255,8,0},white[8]={255,255,0xe3,255,255,255,8,0};
void draw(void *win,int x,int y,int width,const char *text,int size,int bright){u16 line[256];if(utf16(line,256,text)<0)return;API(16,int(*)(void*,int,int,int,const u16*,int,const void*,int))(win,x,y,width,line,size,bright?white:black,0);}
static void centered(void *win,int y,const char *text,int size,int bright){u16 line[256];if(utf16(line,256,text)<0)return;int n=API(18,int(*)(const u16*,int))(line,size);int x=n<718?(758-n)/2:20;draw(win,x,y,738-x,text,size,bright);}
void refresh(void *win){API(15,int(*)(void*,int))(win,1);}
static void close_menu(void *win){API(14,int(*)(void*,u32,u32))(win,0,0);}
static Menu *context(void *win){return (Menu*)GET32(win,0x18);}
static void raster(int x,int y,u32 rid){API(19,int(*)(int,int,u32,u32))(x,y,rid,0);}
static void heading(void *win,const char *s){API(20,int(*)(void*,int))(win,4);raster(0,0,0xb1bf);centered(win,8,s,22,1);}
static void row(void *win,u32 at,u32 selected,const char *s){int y=96+(at%ROWS)*92;if(at==selected)raster(79,y-12,0xb54b);centered(win,y,s,22,0);}
static void footer(void *win,const char *s){centered(win,972,s,16,0);}
static const char *base_folder(Menu *m){return m->target==0?"Screens/":m->target==1?"Fonts/UI/":"Fonts/Reading/";}
static int root_for(const char *folder){State *s=state();if(!s)return 0;char path[PATHMAX+4];char previous=s->drive;const char *drives=s->loaded==1?0:"DECFGHIJKLMNOPQRSTUVWXY";u32 i=0;
    do {if(drives)s->drive=drives[i++];absolute(path,folder);void *dir=API(8,void*(*)(const char*))(path);if(dir){API(10,int(*)(void*))(dir);return 1;}}while(drives&&drives[i]);s->drive=previous;return 0;
}
static void scan(Menu *m){
    if(m->files)FREE(m->files);m->files=0;m->count=0;m->overflow=0;
    char full[PATHMAX+4];if(!absolute(full,m->folder))return;void *dir=API(8,void*(*)(const char*))(full);if(!dir)return;
    m->files=ALLOC(FILEMAX*sizeof(Entry));u8 *info=ALLOC(0x240);if(!m->files||!info){if(info)FREE(info);API(10,int(*)(void*))(dir);return;}
    for(u32 limit=0;limit<8192;limit++){if(API(9,int(*)(void*,void*))(dir,info)!=0)break;
        char name[PATHMAX];u16 *wide=(u16*)(info+8);u32 n=0;while(n<PATHMAX&&wide[n]){if(wide[n]>126||wide[n]<32)break;name[n]=(char)wide[n];n++;}if(n==PATHMAX||wide[n])continue;name[n]=0;
        if(!n||eq(name,".")||eq(name,"..")||slen(m->folder)+n>=PATHMAX-1)continue;
        u32 isdir=info[0x210]==3,isfile=info[0x210]==5;if(!isdir&&(!isfile||!suffix(name,m->target==0?".bmp":".ttf")))continue;
        char rel[PATHMAX];copy(rel,m->folder,PATHMAX);copy(rel+slen(rel),name,PATHMAX-slen(rel));if(!valid_path(rel,base_folder(m),0))continue;
        if(m->count==FILEMAX){m->overflow=1;break;}Entry *e=&m->files[m->count++];copy(e->name,name,PATHMAX);e->dir=isdir;
    }FREE(info);API(10,int(*)(void*))(dir);
    /* Stable directory-first ordering; saved choices remain paths, not indices. */
    for(u32 i=1;i<m->count;i++){Entry e=m->files[i];u32 j=i;while(j){Entry *p=&m->files[j-1];int after=p->dir<e.dir;u32 k=0;if(p->dir==e.dir){while(p->name[k]&&e.name[k]&&lower(p->name[k])==lower(e.name[k]))k++;after=lower(p->name[k])>lower(e.name[k]);}if(!after)break;m->files[j]=*p;j--;}m->files[j]=e;}
}
static int init_window(void *win,void *arg,u32 unused){(void)unused;GET32(win,0x18)=(u32)arg;return 1;}
static int destroy_window(void *win){Menu *m=context(win);if(m){if(m->files)FREE(m->files);if(m->pixels)FREE(m->pixels);FREE(m);GET32(win,0x18)=0;}return 1;}
typedef struct {u32 zero,first,last;void *fn;} Event;
/* Vendor WM_CREATE (1) forwards 1001; WM_DESTROY (2) forwards 1004.
   1002 is coordinate touch, 1003 paint, 1023 normalized key input. */
static Event events[]={{0,1001,1001,init_window},{0,1004,1004,destroy_window},{0,1003,1003,menu_paint},{0,1023,1023,menu_key},{0,0xffffffff,0xffffffff,0}};
static u32 prototype[3]={0,(u32)events,0xffffffff};
void *open_menu(void *parent,u32 kind,int slot,int face){ensure();if(!state())return 0;Menu *m=ALLOC(sizeof(Menu));if(!m)return 0;memset(m,0,sizeof(*m));m->kind=kind;m->slot=slot;m->face=face;m->parent=parent;
    if(kind==SLOT&&slot>=0&&slot<6)memcpy(&m->edit,&state()->cfg.reading[slot],sizeof(Reading));
    /* CreateWindow forwards stack +0x14 as WM_CREATE's r2; +0x18 is
       the focus argument, not user data. Preserve this native ABI. */
    void *win=API(13,void*(*)(void*,u32,u32,int,int,int,int,u32,u32,void*,u32,void*,u32))(parent,0x20000441,0x6a10+kind,0,0,758,1024,0,0,m,0,prototype,0);
    if(!win){FREE(m);return 0;}return win;
}
static void *picker(void *parent,Menu *owner,u32 target,u32 slot,u32 face){void *w=open_menu(parent,PICK,slot,face);if(!w)return 0;Menu *m=context(w);m->owner=owner;m->target=target;copy(m->folder,base_folder(m),PATHMAX);root_for(m->folder);scan(m);refresh(w);return w;}
void message(void *parent,const char *s){void *win=open_menu(parent,NOTICE,0,0);if(win){copy(context(win)->text,s,160);refresh(win);}}
static const char *title(Menu *m){if(m->kind==FONTS)return "Шрифты";if(m->kind==SCREENS)return "Заставки";if(m->kind==READS)return "Шрифты чтения";if(m->kind==SLOT)return families[m->slot];if(m->kind==LABEL)return "Название в списке";if(m->kind==NOTICE)return "Сообщение";if(m->kind==SET_PREVIEW)return "Проверка начертаний";if(m->kind==PREVIEW)return "Предпросмотр";return m->target==0?(m->slot?"Экран выключения":"Экран сна"):m->target==1?"Шрифт интерфейса":faces[m->face];}
static const char *mode_name(Reading *r,u32 i){return r->mode[i]==0?"штатный":r->mode[i]==2?"как обычный":r->file[i];}
static void display_path(char *d,u32 cap,const char *s){if(copy(d,s,cap))return;if(cap<4){if(cap)d[0]=0;return;}u32 n=cap-4;memcpy(d,s,n);copy(d+n,"...",4);}
static void label_item(Menu *m,u32 i,char *s){State *g=state();s[0]=0;
    if(m->kind==FONTS){copy(s,i?"Шрифты чтения":"Шрифт интерфейса",160);return;}
    if(m->kind==SCREENS){copy(s,i?"Экран выключения":"Экран сна",160);return;}
    if(m->kind==READS){if(i<6)copy(s,g->cfg.reading[i].enabled&&g->cfg.reading[i].label[0]?g->cfg.reading[i].label:families[i],160);else copy(s,i==6?"Перечитать файлы":"Вернуть все назначения",160);return;}
    if(m->kind==SLOT){if(i==0){copy(s,"Название: ",160);copy(s+slen(s),m->edit.label[0]?m->edit.label:families[m->slot],160-slen(s));}else if(i<=4){copy(s,faces[i-1],160);copy(s+slen(s),": ",160-slen(s));const char *v=mode_name(&m->edit,i-1);const char *p=v;for(;*v;v++)if(*v=='/')p=v+1;display_path(s+slen(s),160-slen(s),p);}else copy(s,i==5?"Проверить и применить":"Вернуть штатный слот",160);return;}
    if(m->kind==PICK){u32 base=m->target==2&&m->face?3:2;
        if(i==0){copy(s,m->target==0?"Штатная заставка":m->target==1?"Штатный шрифт":"Штатное начертание",160);return;}
        if(base==3&&i==1){copy(s,"Как обычный внешний",160);return;}if(i==base-1){copy(s,"Обновить список / Применить",160);return;}
        Entry *e=&m->files[i-base];if(e->dir)copy(s,"[Папка] ",160);display_path(s+slen(s),160-slen(s),e->name);return;
    }
    if(m->kind==PREVIEW||m->kind==SET_PREVIEW)copy(s,i?"Отмена":m->kind==SET_PREVIEW?"Применить":"Назначить",160);
    if(m->kind==NOTICE)copy(s,"Назад",160);
}
static u32 count(Menu *m){if(m->kind<=SCREENS)return 2;if(m->kind==READS)return 8;if(m->kind==SLOT)return 7;if(m->kind==PICK)return m->count+(m->target==2&&m->face?3:2);if(m->kind==NOTICE)return 1;return 2;}
static void preview_picture(void *win,Menu *m){if(!m->pixels)return;u16 r[4]={0,0,379,512};API(37,int(*)(int,int,const void*,const u16*))(189,220,m->pixels,r);}
static void sample_font(void *win,const char *rel,int y,const char *name){State *g=state();char path[PATHMAX+4];if(rel&&*rel){if(rel[1]==':')copy(path,rel,sizeof(path));else absolute(path,rel);copy(g->override,path,sizeof(g->override));}else copy(g->override,(const char*)A[38],sizeof(g->override));apply_ui();draw(win,40,y,678,name,22,0);draw(win,40,y+34,678,"АБВГД абвгд Ёё ABC abc 012345",22,0);}
static void preview_fonts(void *win,Menu *m){
    if(m->pixels){u16 r[4]={0,0,678,510};API(37,int(*)(int,int,const void*,const u16*))(40,180,m->pixels,r);return;}
    if(m->alphabet){draw(win,40,260,678,"Недостаточно памяти для предпросмотра",18,0);return;}
    m->alphabet=1;
    if(m->kind==PREVIEW)sample_font(win,m->path,260,"Пример выбранного файла");
    else if(m->owner)for(u32 i=0;i<4;i++){Reading *r=&m->owner->edit;char stock[PATHMAX];copy(stock,"C:\\FONT\\",PATHMAX);copy(stock+8,(const char*)A[29]+m->slot*128+i*32,PATHMAX-8);const char *p=r->mode[i]==1?r->file[i]:r->mode[i]==2?r->file[0]:stock;sample_font(win,p,180+i*120,faces[i]);}
    state()->override[0]=0;apply_ui();
    /* Cache rendered pixels once, never reopen fonts on every repaint. */
    u8 *frame=*(u8**)A[41];
    if(frame&&*(u16*)A[42]==758&&*(u16*)A[43]==1024){m->pixels=ALLOC(678*510);if(m->pixels)for(u32 y=0;y<510;y++)memcpy(m->pixels+y*678,frame+(y+180)*758+40,678);}
}
static const u16 keyboard_ru[]=u"АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯабвгдеёжзийклмнопрстуфхцчшщъыьэюя";
static const u16 keyboard_en[]=u"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_.";
static void keyboard_paint(void *win,Menu *m){centered(win,92,m->edit.label[0]?m->edit.label:"Введите название",24,0);const u16 *keys=m->alphabet?keyboard_en:keyboard_ru;u32 n=0;while(keys[n])n++;
    for(u32 i=0;i<n;i++){u32 x=48+(i%9)*74,y=180+(i/9)*70;if(i==m->cursor)raster(x-6,y-12,0xb560);u16 v[2]={keys[i],0};char s[5];utf8(s,5,v);draw(win,x+10,y,60,s,22,0);}
    const char *actions[5]={"Пробел","Удалить","Раскладка","Сохранить","Отмена"};for(u32 i=0;i<5;i++){int y=750+i*44;if(m->cursor==n+i)raster(79,y-11,0xb54b);centered(win,y,actions[i],18,0);}
}
int menu_paint(void *win){Menu *m=context(win);if(!m)return 1;heading(win,title(m));
    if(m->kind==LABEL){keyboard_paint(win,m);goto done;}
    if(m->kind==PREVIEW||m->kind==SET_PREVIEW){if(m->kind==PREVIEW&&m->target==0)preview_picture(win,m);else preview_fonts(win,m);draw(win,20,90,718,m->path,18,0);raster(0,0,0xb1bf);centered(win,8,title(m),22,1);if(m->cursor==0)raster(79,820-12,0xb54b);if(m->cursor==1)raster(79,912-12,0xb54b);centered(win,820,m->kind==SET_PREVIEW?"Применить":"Назначить",22,0);centered(win,912,"Отмена",22,0);goto done;}
    if(m->kind==NOTICE){
        /* Wrap on UTF-8 character boundaries and preferably at spaces. */
        const char *p=m->text;int y=130;
        while(*p&&y<800){char line[160];u32 n=0,last=0;int width=0;
            while(p[n]&&n<sizeof(line)-4){u32 k=((u8)p[n]<128)?1:((u8)p[n]<224)?2:3;memcpy(line+n,p+n,k);n+=k;line[n]=0;u16 wide[80];if(utf16(wide,80,line)<0)break;width=API(18,int(*)(const u16*,int))(wide,20);if(width>678){n=last?last:n-k;break;}if(p[n-1]==' ')last=n;}
            if(!n)break;line[n]=0;draw(win,40,y,678,line,20,0);p+=n;while(*p==' ')p++;y+=34;
        }
        if(m->cursor==0)raster(79,820-12,0xb54b);centered(win,820,"Назад",22,0);goto done;
    }
    u32 all=count(m),start=(m->cursor/ROWS)*ROWS;char s[160];for(u32 i=start;i<all&&i<start+ROWS;i++){label_item(m,i,s);row(win,i,m->cursor,s);}
    if(m->kind==PICK&&!m->count)draw(win,28,900,700,"Папка пуста или недоступна",18,0);
    footer(win,m->kind==PICK?(m->overflow?"Первые 512 файлов. Разделите по папкам":"Назад — вверх / отмена; влево-вправо — страницы"):"Назад — возврат; влево-вправо — страницы");
done:GET16(win,0x2a)=0;return 1;}
static int commit_slot(void *win,Menu *slot){State *g=state();Config *c=ALLOC(sizeof(Config));if(!c)return 0;memcpy(c,&g->cfg,sizeof(Config));memcpy(&c->reading[slot->slot],&slot->edit,sizeof(Reading));c->revision++;if(!c->revision)c->revision=1;int ok=save(c);FREE(c);if(!ok)message(win,"Не удалось сохранить настройки");return ok;}
static void preview(void *win,Menu *picker_menu,const char *path){
    int ok=picker_menu->target==0?1:validate_font(path,picker_menu->target==1);u8 *small=0;
    if(picker_menu->target==0){u16 abs[PATHMAX+4];absolute16(abs,path);u8 *raw=API(28,u8*(*)(const u16*))(abs);if(!raw)ok=0;else{small=ALLOC(379*512);if(small)for(u32 y=0;y<512;y++)for(u32 x=0;x<379;x++){u32 at=y*2*758+x*2;small[y*379+x]=(u8)(((u32)raw[at]+raw[at+1]+raw[at+758]+raw[at+759])/4);}else ok=0;FREE(raw);}}
    if(!ok){if(small)FREE(small);message(win,"Файл не поддерживается или повреждён");return;}
    void *child=open_menu(win,PREVIEW,picker_menu->slot,picker_menu->face);if(!child){if(small)FREE(small);return;}Menu *m=context(child);m->owner=picker_menu;m->target=picker_menu->target;m->pixels=small;copy(m->path,path,PATHMAX);refresh(child);
}
static void assign(void *win,Menu *m,int stock){Menu *p=m->kind==PREVIEW?m->owner:m;State *g=state();const char *path=stock?"":m->path;
    if(p->target==2){Reading *r=&p->owner->edit;copy(r->file[p->face],path,PATHMAX);r->mode[p->face]=stock?0:1;if(p->face==0&&!stock){r->enabled=1;if(!r->label[0]){const char *base=path;for(const char *q=path;*q;q++)if(*q=='/')base=q+1;copy(r->label,base,LABELMAX);u32 n=slen(r->label);if(n>4&&suffix(r->label,".ttf"))r->label[n-4]=0;}}close_menu(win);return;}
    Config *c=ALLOC(sizeof(Config));if(!c)return;memcpy(c,&g->cfg,sizeof(Config));if(p->target==0)copy(c->screen[p->slot],path,PATHMAX);else copy(c->ui,path,PATHMAX);int ok=save(c);FREE(c);if(!ok){message(win,"Не удалось сохранить настройки");return;}if(p->target==1)apply_ui();close_menu(win);
}
static void activate_picker(void *win,Menu *m){u32 base=m->target==2&&m->face?3:2;if(!m->cursor){assign(win,m,1);return;}if(base==3&&m->cursor==1){m->owner->edit.mode[m->face]=2;m->owner->edit.file[m->face][0]=0;close_menu(win);return;}if(m->cursor==base-1){reload();apply_ui();root_for(m->folder);scan(m);m->cursor=0;refresh(win);return;}
    Entry *e=&m->files[m->cursor-base];char rel[PATHMAX];copy(rel,m->folder,PATHMAX);copy(rel+slen(rel),e->name,PATHMAX-slen(rel));
    if(e->dir){if(m->depth==16||slen(rel)+1>=PATHMAX){message(win,"Слишком длинный путь");return;}m->cursors[m->depth++]=m->cursor;copy(m->folder,rel,PATHMAX);copy(m->folder+slen(m->folder),"/",PATHMAX-slen(m->folder));scan(m);m->cursor=0;refresh(win);}else preview(win,m,rel);
}
static void activate_slot(void *win,Menu *m){if(m->cursor==0){void *c=open_menu(win,LABEL,m->slot,0);if(c){Menu *q=context(c);q->owner=m;memcpy(&q->edit,&m->edit,sizeof(Reading));refresh(c);}return;}if(m->cursor<=4){picker(win,m,2,m->slot,m->cursor-1);return;}
    if(m->cursor==6){memset(&m->edit,0,sizeof(Reading));if(commit_slot(win,m))close_menu(win);return;}
    if(!validate_reading(&m->edit)){message(win,"Выберите обычный TTF и проверьте начертания");return;}void *c=open_menu(win,SET_PREVIEW,m->slot,0);if(c){context(c)->owner=m;refresh(c);}
}
static void activate_reads(void *win,Menu *m){if(m->cursor<6){open_menu(win,SLOT,m->cursor,0);return;}Config *c=ALLOC(sizeof(Config));if(!c)return;memcpy(c,&state()->cfg,sizeof(Config));if(m->cursor==7)memset(c->reading,0,sizeof(c->reading));c->revision++;if(!c->revision)c->revision=1;int ok=save(c);FREE(c);message(win,ok?"Закройте и снова откройте книгу для применения":"Не удалось сохранить настройки");}
static void activate_label(void *win,Menu *m){const u16 *keys=m->alphabet?keyboard_en:keyboard_ru;u32 n=0;while(keys[n])n++;u32 len=slen(m->edit.label);
    if(m->cursor<n){u16 c[2]={keys[m->cursor],0};char s[5];utf8(s,5,c);if(len+slen(s)<LABELMAX-1)copy(m->edit.label+len,s,LABELMAX-len);}
    else switch(m->cursor-n){case 0:if(len<LABELMAX-2)copy(m->edit.label+len," ",LABELMAX-len);break;case 1:if(len){do{len--;}while(len&&((u8)m->edit.label[len]&192)==128);m->edit.label[len]=0;}break;case 2:m->alphabet=!m->alphabet;m->cursor=0;break;case 3:if(label_ok(m->edit.label)){copy(m->owner->edit.label,m->edit.label,LABELMAX);close_menu(win);return;}break;default:close_menu(win);return;}
    refresh(win);
}
static void activate(void *win,Menu *m){switch(m->kind){case FONTS:if(m->cursor)open_menu(win,READS,0,0);else picker(win,0,1,0,0);break;case SCREENS:picker(win,0,0,m->cursor,0);break;case READS:activate_reads(win,m);break;case SLOT:activate_slot(win,m);break;case PICK:activate_picker(win,m);break;case PREVIEW:if(m->cursor)close_menu(win);else assign(win,m,0);break;case LABEL:activate_label(win,m);break;case NOTICE:close_menu(win);break;case SET_PREVIEW:if(!m->cursor&&commit_slot(win,m->owner)){void *parent=m->parent;close_menu(win);message(parent,"Закройте и снова откройте книгу для применения");}else if(m->cursor)close_menu(win);break;}}
static int direction(u32 key){if(key==0x16||key==0x19||key==0x1a||key==0x1e)return -1;if(key==9||key==10||key==14||key==0x21||key==0x22||key==0x26||key==0x35||key==0x36)return 1;if(key==0x11||key==0x12)return -ROWS;if(key==0x31||key==0x32)return ROWS;return 0;}
int menu_key(void *win,u32 raw,u32 unused){(void)unused;Menu *m=context(win);if(!m||raw>>16)return 1;u32 key=API(21,u32(*)(u32))(raw&65535);
    if(key==2||key==6||key==0xff00){if(m->kind==PICK&&m->depth){u32 n=slen(m->folder);if(n)m->folder[--n]=0;while(n&&m->folder[n-1]!='/')m->folder[--n]=0;scan(m);m->cursor=m->cursors[--m->depth];if(m->cursor>=count(m))m->cursor=0;refresh(win);}else close_menu(win);return 1;}
    if(key==0x102){activate(win,m);return 1;}int delta=direction(key);if(!delta)return 1;u32 total=count(m);if(m->kind==LABEL){const u16 *keys=m->alphabet?keyboard_en:keyboard_ru;total=5;for(u32 i=0;keys[i];i++)total++;if(delta==1||delta==-1)delta*=9;else delta=delta>0?1:-1;}
    int value=(int)m->cursor+delta;if(value<0)value=(int)total-1;if(value>=(int)total)value=0;m->cursor=value;refresh(win);return 1;
}
int options_paint(void *win){if(GET16(win,0x28)!=0x2781)return API(35,int(*)(void*))(win);ensure();State *g=state();if(!g)return API(35,int(*)(void*))(win);heading(win,"Опции");u32 total=A[40]+2,start=(g->options_cursor/ROWS)*ROWS;const u32 *table=(const u32*)A[39];for(u32 i=start;i<total&&i<start+ROWS;i++){if(i>=A[40])row(win,i,g->options_cursor,i==A[40]?"Шрифты":"Заставки");else{int y=96+(i%ROWS)*92;if(i==g->options_cursor)raster(79,y-12,0xb54b);API(17,int(*)(void*,int,int,int,u32,int,const void*,int))(win,100,y,558,table[i*3+1],22,black,0);}}footer(win,"Влево-вправо — страницы; Назад — выход");GET16(win,0x2a)=0;return 1;}
int options_key(void *win,u32 raw,u32 p){if(GET16(win,0x28)!=0x2781)return API(36,int(*)(void*,u32,u32))(win,raw,p);ensure();State *g=state();if(!g)return API(36,int(*)(void*,u32,u32))(win,raw,p);if(raw>>16)return 1;u32 key=API(21,u32(*)(u32))(raw&65535);if(key==0x102){if(g->options_cursor>=A[40])open_menu(win,g->options_cursor==A[40]?FONTS:SCREENS,0,0);else{void *list=(void*)GET32(win,0x18);if(list)GET16(list,0x24)=g->options_cursor;API(34,int(*)(void*,u32))(win,g->options_cursor);}return 1;}if(key==2||key==6||key==0xff00){close_menu(win);return 1;}int d=direction(key);if(d){int n=(int)g->options_cursor+d;if(n<0)n=A[40]+1;if(n>=(int)A[40]+2)n=0;g->options_cursor=n;refresh(win);}return 1;}
int reading_label(void *win,u32 text,int x,int y,u32 angle,u32 kind,u32 font,u32 color,u32 width){ensure();State *s=state();if(s&&GET16(win,0x2c)==A[46]&&!kind){const u16 *ids=(const u16*)A[47];for(u32 i=0;i<SLOTS;i++)if(text==ids[i]&&s->cfg.reading[i].enabled&&s->cfg.reading[i].label[0]){u16 value[49];if(utf16(value,49,s->cfg.reading[i].label)>=0)return API(45,int(*)(void*,u32,int,int,u32,u32,u32,u32,u32))(win,(u32)value,x,y,angle,1,font,color,width);}}
    return API(45,int(*)(void*,u32,int,int,u32,u32,u32,u32,u32))(win,text,x,y,angle,kind,font,color,width);
}
