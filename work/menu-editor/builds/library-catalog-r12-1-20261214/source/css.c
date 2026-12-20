/* Optional per-format stylesheet; the native resolver owns the returned
   lString8. Never initialize configuration from a boot/render callback. */
#define CSS_MAX 131072
typedef struct {U32 magic,version;U16 path[PATH];U32 checksum;} Css;
static Css styles[8];
static U16 css_records[8][16];
static U32 css_seen;
static const U16 *css_names[]={u"RTF",u"TXT",u"CHM",u"EPUB",u"FB2",u"HTML",u"MOBI",u"PDB"};
static int css_utf8(const U8*p,U32 n){
    for(U32 i=0;i<n;){U32 c=p[i++],more=0,min=0;if(!c||c<9||(c>13&&c<32))return 0;if(c<128)continue;
        if(c>=0xc2&&c<=0xdf){c&=31;more=1;min=128;}else if(c>=0xe0&&c<=0xef){c&=15;more=2;min=2048;}else if(c>=0xf0&&c<=0xf4){c&=7;more=3;min=65536;}else return 0;
        if(more>n-i)return 0;while(more--){U32 v=p[i++];if((v&0xc0)!=0x80)return 0;c=(c<<6)|(v&63);}if(c<min||c>0x10ffff||(c>=0xd800&&c<=0xdfff))return 0;
    }return 1;
}
static int css_syntax(const U8*p,U32 n){
    if(!css_utf8(p,n))return 0;U32 depth=0,rules=0,quote=0,comment=0,escape=0;
    for(U32 i=0;i<n;i++){U32 c=p[i];if(comment){if(c=='*'&&i+1<n&&p[i+1]=='/'){comment=0;i++;}continue;}
        if(quote){if(escape)escape=0;else if(c=='\\')escape=1;else if(c==quote)quote=0;continue;}
        if(c=='/'&&i+1<n&&p[i+1]=='*'){comment=1;i++;continue;}if(c=='\''||c=='"'){quote=c;continue;}
        if(c=='{'){if(++depth>32)return 0;rules++;}else if(c=='}'){if(!depth)return 0;depth--;}
    }return rules&&!depth&&!quote&&!comment;
}
static U8 *css_read(const U16*path){
    char name[PATH];if(!narrow(name,path))return 0;
    void*f=F(open,void*(*)(const U16*,const char*))(path,"rb");if(!f)return 0;
    U32 ok=F(seek,int(*)(void*,int,int))(f,0,2)==0,n=F(tell,U32(*)(void*))(f);
    U8*p=ok&&n>=4&&n<=CSS_MAX?ALLOC(n+1):0;if(p){ok=F(seek,int(*)(void*,int,int))(f,0,0)==0&&F(read,U32(*)(void*,U32,U32,void*))(p,1,n,f)==n;p[n]=0;}
    if(F(close,int(*)(void*))(f))ok=0;
    if(p){if(!ok||!css_syntax(p,n)){FREE(p);p=0;}else if(n>=3&&p[0]==0xef&&p[1]==0xbb&&p[2]==0xbf){for(U32 i=3;i<=n;i++)p[i-3]=p[i];}}
    return p;
}
static int css_validate(const U16*path){U8*p=css_read(path);if(!p)return 0;FREE(p);return 1;}
static int css_record_ok(const Css*r){
    if(r->magic!=0x31535343||r->version!=1||r->path[PATH-1]||r->checksum!=hash_bytes(r,sizeof(*r)-4))return 0;
    if(!r->path[0])return 1;char path[PATH];return (r->path[0]=='D'||r->path[0]=='E')&&r->path[1]==':'&&r->path[2]=='\\'&&narrow(path,r->path);
}
static void css_ready(void){
    if(css_seen)return;css_seen=1;
    for(U32 i=0;i<8;i++){U16*file=css_records[i];copy(file,u"D:\\CSS0.CFG");file[6]='0'+i;zero(&styles[i],sizeof(Css));
        for(U32 d=0;d<2;d++){U8 bytes[sizeof(Css)+1];file[0]='D'+d;if(read_record(file,bytes,sizeof(bytes))==sizeof(Css)&&css_record_ok((Css*)bytes)){memcpy(&styles[i],bytes,sizeof(Css));break;}if(d)file[0]='D';}
    }
}
static int css_commit(U32 slot,const U16*path){
    if(slot>=8)return 0;Css next;zero(&next,sizeof(next));next.magic=0x31535343;next.version=1;if(path)copy(next.path,path);next.checksum=hash_bytes(&next,sizeof(next)-4);
    U16 temp[16],backup[16];copy(temp,css_records[slot]);copy(backup,temp);U32 n=len(temp);temp[n-3]='N';temp[n-2]='E';temp[n-1]='W';backup[n-3]='B';backup[n-2]='A';backup[n-1]='K';
    if(!record(temp,&next,sizeof(next)))return 0;Css old;U32 got=read_record(css_records[slot],&old,sizeof(old));
    if(got==sizeof(old)&&!record(backup,&old,sizeof(old)))return 0;
    if(!record(css_records[slot],&next,sizeof(next))){if(got==sizeof(old))record(css_records[slot],&old,sizeof(old));else storage_unlink(css_records[slot]);return 0;}
    memcpy(&styles[slot],&next,sizeof(next));return 1;
}
static int css_save(Menu*m,const U16*path){return m->slot<8&&css_commit(m->slot,path);}
void *css_style(void*dest,const char*base,U32 format){
    /* Confirmed legacy doc_format_t: FB2=1, TXT=2, RTF=3, EPUB=4,
       HTML=5, CHM=7, PDB=10, MOBI=11. Unknown formats keep native behavior. */
    int slot=format==3?0:format==2?1:format==7?2:format==4?3:format==1?4:format==5?5:format==11?6:format==10?7:-1;
    if(ui_seen&&css_seen&&slot>=0&&styles[slot].path[0]){U8*p=css_read(styles[slot].path);if(p){F(string_ctor,void*(*)(void*,const char*))(dest,(const char*)p);FREE(p);return dest;}}
    return F(original_css,void*(*)(void*,const char*,U32))(dest,base,format);
}
static int css_paint(void*w){
    void*c=(void*)GET(w,0x18);U32 group=H(w,0x28)==CSS_ID,slot=GET(c,0x68),cursor=H(c,0x24),count=group?8:2;
    F(clear,int(*)(void*,int))(w,4);F(fill,int(*)(void*,int))(0,255);F(bitmap,int(*)(int,int,U32,U32))(0,0,0xb1bf,0);
    U8 white[8]={255,255,0xe3,255,255,255,8,0};F(utf_draw,int(*)(void*,int,int,int,const U16*,int,const void*,int))(w,24,8,710,group?u"CSS":css_names[slot],26,white,0);
    for(U32 i=0;i<count;i++){int y=112+i*96;if(i==cursor)F(frame,int(*)(int,int))(32,y-14);draw(w,y,group?css_names[i]:i?u"Выбрать файл":u"По умолчанию",i==cursor?29:26);}
    if(!group){draw(w,350,u"Выбрано:",22);const U16*path=styles[slot].path;if(!path[0])draw(w,402,u"По умолчанию",22);else for(U32 pos=0,line=0;pos<len(path);line++){U16 s[33];U32 n=len(path)-pos;if(n>32)n=32;for(U32 i=0;i<n;i++)s[i]=path[pos+i];s[n]=0;draw(w,402+line*38,s,18);pos+=n;}
        draw(w,812,u"CSS, UTF-8, до 128 КиБ",18);draw(w,854,u"Путь: латиница",18);
    }
    if(GET(c,0x44))draw(w,928,u"Не удалось сохранить",22);H(w,0x2a)=0;return 1;
}
static int css_key(void*w,U32 raw,U32 unused){
    (void)unused;if(raw>>16)return 1;U32 k=F(normalize,U32(*)(U32))(raw&65535);void*c=(void*)GET(w,0x18);U32 group=H(w,0x28)==CSS_ID,count=group?8:2,cursor=H(c,0x24);
    if(k==2||k==6||k==0xff00){close_menu(w);return 1;}
    if(k==0x102){if(group){css_choice(w,cursor);return 1;}if(cursor){if(!open_picker(w)){GET(c,0x44)=1;refresh(w);}return 1;}if(css_commit(GET(c,0x68),0))close_menu(w);else{GET(c,0x44)=1;refresh(w);}return 1;}
    int move=k==0x16||k==0x19||k==0x1a||k==0x1e||k==0x11||k==0x12?-1:k==9||k==10||k==14||k==0x21||k==0x22||k==0x26||k==0x35||k==0x36?1:0;
    if(move){H(c,0x24)=(cursor+count+move)%count;GET(c,0x44)=0;refresh(w);}return 1;
}
static Event css_events[]={{0,1001,1001,init},{0,1004,1004,off_destroy},{0,1003,1003,css_paint},{0,1023,1023,css_key},{0,0xffffffff,0xffffffff,0}};
static U32 css_prototype[]={0,(U32)css_events,0xffffffff};
static void *css_window(void*parent,U32 id,U32 slot){
    U8*c=ALLOC(0x78);if(!c)return 0;zero(c,0x78);GET(c,0x68)=slot;GET(c,0x40)=(U32)(c+0x48);copy((U16*)(c+0x48),css_records[slot]);if(id==CSS_CHOICE_ID)H(c,0x24)=styles[slot].path[0]?1:0;
    void*w=F(create,void*(*)(void*,U32,U32,int,int,int,int,U32,U32,void*,U32,void*,U32))(parent,0x20000441,id,0,0,758,1024,0,0,c,0,css_prototype,0);if(!w){FREE(c);return 0;}refresh(w);return w;
}
static void *open_css(void*w){css_ready();return css_window(w,CSS_ID,0);}
static void *css_choice(void*w,U32 slot){return css_window(w,CSS_CHOICE_ID,slot);}
