/* Optional BMP picker. Loaded only by explicit "Выбрать файл" input.
   No font hooks, boot callbacks, shutdown handling or INI parser. */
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
#define LIMIT 128
#define PATH 240
typedef struct {U16 name[256];U32 dir;} Entry;
typedef struct {U16 path[PATH];U32 count,depth,overflow,error;Entry *items;void *choice;U16 setting[16];U32 cursor;} Menu;
typedef struct {U32 zero,first,last;void *fn;} Event;
static int paint(void*);
static int key(void*,U32,U32);
static void *open_menu(void*,Menu*,const U16*);
static U32 len(const U16 *s){U32 n=0;while(s[n])n++;return n;}
static void copy(U16*d,const U16*s){while((*d++=*s++));}
static void zero(void *p,U32 n){U8*b=p;while(n--)*b++=0;}
void *memcpy(void*d,const void*s,U32 n){U8*a=d;const U8*b=s;while(n--)*a++=*b++;return d;}
void __aeabi_memcpy(void*d,const void*s,U32 n){memcpy(d,s,n);}
void __aeabi_memcpy4(void*d,const void*s,U32 n){memcpy(d,s,n);}
static void refresh(void *w){F(invalidate,int(*)(void*,int))(w,1);}
static void close_menu(void*w){F(close_win,int(*)(void*,U32,U32))(w,0,0);}
static Menu *ctx(void*w){return (Menu*)GET(w,0x18);}
static int init(void*w,Menu*m,U32 unused){(void)unused;GET(w,0x18)=(U32)m;return 1;}
static int destroy(void*w){Menu*m=ctx(w);if(m){if(m->items)FREE(m->items);FREE(m);GET(w,0x18)=0;}return 1;}
static Event events[]={{0,1001,1001,init},{0,1004,1004,destroy},{0,1003,1003,paint},{0,1023,1023,key},{0,0xffffffff,0xffffffff,0}};
static U32 prototype[]={0,(U32)events,0xffffffff};
static int bmp(const U16*s){U32 n=len(s);if(n<4)return 0;return s[n-4]=='.'&&((s[n-3]|32)=='b')&&((s[n-2]|32)=='m')&&((s[n-1]|32)=='p');}
static void scan(Menu*m){
    m->items=ALLOC(sizeof(Entry)*LIMIT);if(!m->items){m->error=1;return;}
    if(!m->path[0]){copy(m->items[0].name,u"Память");copy(m->items[1].name,u"Карта");m->count=2;return;}
    void*d=F(opendir,void*(*)(const U16*))(m->path);if(!d){m->error=1;return;}
    U8 info[576];
    for(U32 i=0;i<8192;i++){
        if(F(readdir,int(*)(void*,void*))(d,info)!=0)break;
        const U16 *name=(const U16*)(info+8);U32 n=0;while(n<256&&name[n])n++;
        U32 dir=info[0x210]==3,file=info[0x210]==5;
        if(!n||n==256||name[0]=='.'||len(m->path)+n>=PATH||(!dir&&(!file||!bmp(name))))continue;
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
    U8 white[8]={255,255,0xe3,255,255,255,8,0};F(utf_draw,int(*)(void*,int,int,int,const U16*,int,const void*,int))(w,24,8,710,u"Выбор BMP",26,white,0);
    U32 selected=m->cursor,first=selected/8*8;
    for(U32 i=first;i<m->count&&i<first+8;i++){
        int y=112+(i-first)*96;
        if(i==selected)F(frame,int(*)(int,int))(32,y-14);
        U16 line[260];U32 n=0;if(m->items[i].dir&&m->path[0]){line[n++]='[';line[n]=0;}else line[0]=0;
        copy(line+n,m->items[i].name);if(m->items[i].dir&&m->path[0]){n=len(line);line[n++]=']';line[n]=0;}
        draw(w,y,line,i==selected?29:26);
    }
    if(!m->count)draw(w,112,m->error?u"Папка недоступна":u"Нет файлов BMP",26);
    if(m->error&&m->count)draw(w,880,u"Не удалось применить",24);
    if(m->overflow)draw(w,928,u"Показаны первые 128",18);
    else if(m->path[0])draw(w,928,m->path,18);
    H(w,0x2a)=0;return 1;
}
static void *open_menu(void*parent,Menu*owner,const U16*path){
    if(owner&&owner->depth>=16)return 0;
    Menu*m=ALLOC(sizeof(Menu));if(!m)return 0;zero(m,sizeof(Menu));copy(m->path,path);
    if(owner){m->depth=owner->depth+1;m->choice=owner->choice;copy(m->setting,owner->setting);}else{
        m->choice=parent;const U16*old=(const U16*)GET((void*)GET(parent,0x18),0x40);copy(m->setting,old);
    }
    scan(m);
    void*w=F(create,void*(*)(void*,U32,U32,int,int,int,int,U32,U32,void*,U32,void*,U32))(parent,0x20000441,ID,0,0,758,1024,0,0,m,0,prototype,0);
    if(!w){if(m->items)FREE(m->items);FREE(m);return 0;}refresh(w);return w;
}
static void sibling(U16*d,const U16*setting,const U16*name){d[0]=setting[0];d[1]=':';d[2]='\\';copy(d+3,name);}
static int record(const U16*file,const void*data,U32 n){
    void*f=F(open,void*(*)(const U16*,const char*))(file,"wb");if(!f)return 0;
    U32 written=F(write,U32(*)(const void*,U32,U32,void*))(data,1,n,f);int rc=F(close,int(*)(void*))(f);if(written!=n||rc)return 0;
    U8 check[512];f=F(open,void*(*)(const U16*,const char*))(file,"rb");if(!f)return 0;
    U32 got=F(read,U32(*)(void*,U32,U32,void*))(check,1,sizeof(check),f);F(close,int(*)(void*))(f);if(got!=n)return 0;
    for(U32 i=0;i<n;i++)if(check[i]!=((const U8*)data)[i])return 0;return 1;
}
static int save(Menu*m,const U16*path){
    U32 n=len(path);if(n<4||n>=PATH)return 0;
    /* Keep last committed path in a backup. Actual rename semantics are
       checked; no claim of power-loss atomicity is made. */
    U16 temp[20],dest[20],backup[20];sibling(temp,m->setting,u"SLEEP.NEW");sibling(dest,m->setting,u"SLEEP.PTH");sibling(backup,m->setting,u"SLEEP.BAK");
    U8 bytes[512];zero(bytes,sizeof(bytes));*(U32*)bytes=0x31504c53;*(U16*)(bytes+4)=n;copy((U16*)(bytes+8),path);
    if(!record(temp,bytes,10+n*2))return 0;
    F(unlink,int(*)(const U16*))(backup);
    void*f=F(open,void*(*)(const U16*,const char*))(dest,"rb");U32 existed=f!=0;
    if(f){F(close,int(*)(void*))(f);if(F(rename,int(*)(const U16*,const U16*))(dest,backup))return 0;}
    if(F(rename,int(*)(const U16*,const U16*))(temp,dest)){if(existed)F(rename,int(*)(const U16*,const U16*))(backup,dest);return 0;}
    /* Commit on exactly the volume where SLEEP.PTH was stored. The old
       toggle writer compares native path pointer identity, not text, and
       therefore cannot accept this independently owned path copy. */
    if(!record(m->setting,"S1",2)){
        F(unlink,int(*)(const U16*))(dest);if(existed)F(rename,int(*)(const U16*,const U16*))(backup,dest);return 0;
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
        void*p=F(decode,void*(*)(const U16*))(path);if(p){FREE(p);if(save(m,path)){
            void*choice=m->choice;GET((void*)GET(choice,0x18),0x44)=0;H((void*)GET(choice,0x18),0x24)=1;
            /* Close this picker chain, retaining the native choice parent. */
            while(w!=choice){void*parent=(void*)GET(w,0x10);close_menu(w);w=parent;}refresh(choice);return 1;
        }}m->error=1;refresh(w);return 1;
    }
    int d=0;
    if(k==0x16||k==0x19||k==0x1a||k==0x1e)d=-1;
    if(k==9||k==10||k==14||k==0x21||k==0x22||k==0x26||k==0x35||k==0x36)d=1;
    if(k==0x11||k==0x12)d=-8;if(k==0x31||k==0x32)d=8;
    if(d&&m->count){int next=(int)i+d;if(next<0)next=m->count-1;if(next>=(int)m->count)next=0;m->cursor=next;m->error=0;refresh(w);}return 1;
}
void *open_picker(void*parent){return open_menu(parent,0,u"");}
