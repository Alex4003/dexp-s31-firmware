State *state(void){if(!G){G=ALLOC(sizeof(State));if(G){memset(G,0,sizeof(*G));defaults(&G->cfg);G->drive='D';}}return G;}
int absolute(char *d,const char *rel){State *s=state();if(!s||slen(rel)>=PATHMAX)return 0;d[0]=s->drive;d[1]=':';d[2]='\\';u32 i=0;do{d[i+3]=rel[i]=='/'?'\\':rel[i];}while(rel[i++]);return 1;}
void absolute16(u16 *d,const char *rel){char p[PATHMAX+4];if(!absolute(p,rel)){*d=0;return;}u32 i=0;do{d[i]=(u8)p[i];}while(p[i++]);}
void *open_file(const char *rel,const char *mode){char path[PATHMAX+4];return absolute(path,rel)?API(2,void*(*)(const char*,const char*))(path,mode):0;}
int exact(void *f,void *dst,u32 n){u8 *p=dst;while(n){u32 k=API(4,u32(*)(void*,u32,u32,void*))(p,1,n,f);if(!k||k>n)return 0;n-=k;p+=k;}return 1;}
static char *read_text(const char *name,u32 *size){
    *size=0;
    void *f=open_file(name,"rb");if(!f)return 0;
    int ok=API(6,int(*)(void*,int,int))(f,0,2)==0;
    u32 n=API(7,u32(*)(void*))(f);if(!ok){CLOSE(f);return 0;}
    if(n>INIMAX){if(!CLOSE(f))*size=0xffffffffu;return 0;}
    char *text=ALLOC(n+1);if(!text){CLOSE(f);return 0;}
    ok=API(6,int(*)(void*,int,int))(f,0,0)==0&&exact(f,text,n);int closed=CLOSE(f);text[n]=0;
    if(!ok||closed){FREE(text);return 0;}*size=n;return text;
}
int reload(void){
    State *s=state();if(!s||s->busy)return 0;s->busy=1;
    Config *candidate=ALLOC(sizeof(Config));if(!candidate){s->busy=0;return 0;}
    /* Only the two user-media volumes. Missing INI must not probe unrelated
       service/device volumes during normal UI operation. */
    static const char drives[]="DE";char previous=s->drive;int found=0;
    for(u32 i=0;drives[i]&&!found;i++){s->drive=drives[i];
        const char *names[2]={"customization.ini","customization.bak"};
        for(u32 j=0;j<2&&!found;j++){u32 n=0;char *text=read_text(names[j],&n);if(text){if(parse(candidate,text,n)){memcpy(&s->cfg,candidate,sizeof(Config));found=1;}FREE(text);}}
    }
    if(!found){s->drive=previous;defaults(&s->cfg);s->loaded=2;}else s->loaded=1;
    memset(s->checked,0,sizeof(s->checked));s->busy=0;FREE(candidate);return found;
}
static int exists(const char *name){void *f=open_file(name,"rb");if(!f)return 0;CLOSE(f);return 1;}
static int rename_file(const char *a,const char *b){char aa[PATHMAX+4],bb[PATHMAX+4];if(!absolute(aa,a)||!absolute(bb,b))return 0;return API(11,int(*)(const char*,const char*))(aa,bb)==0;}
static int remove_file(const char *name){char path[PATHMAX+4];return absolute(path,name)&&API(12,int(*)(const char*))(path)==0;}
int save(const Config *candidate){
    State *s=state();if(!s||s->busy)return 0;s->busy=1;
    char *text=ALLOC(INIMAX+1);Config *verify=ALLOC(sizeof(Config));int ok=0,moved=0;
    if(!text||!verify)goto done;
    u32 n=serialize(candidate,text,INIMAX+1);if(!n)goto done;
    void *f=open_file("customization.tmp","wb");if(!f)goto done;u32 pos=0;
    while(pos<n){u32 k=API(5,u32(*)(const void*,u32,u32,void*))(text+pos,1,n-pos,f);if(!k||k>n-pos)break;pos+=k;}
    if(CLOSE(f)||pos!=n)goto done;
    u32 nn;char *readback=read_text("customization.tmp",&nn);if(!readback)goto done;
    int same=nn==n&&eq(readback,text)&&parse(verify,readback,nn);FREE(readback);if(!same)goto done;
    if(exists("customization.ini")){
        /* A damaged primary must never overwrite the valid recovery copy. */
        readback=read_text("customization.ini",&nn);
        /* An I/O/allocation failure is not proof of invalid contents. */
        if(!readback&&nn!=0xffffffffu)goto done;
        int primary_ok=readback&&parse(verify,readback,nn);if(readback)FREE(readback);
        if(primary_ok){
            if(exists("customization.bak")&&!remove_file("customization.bak"))goto done;
            if(!rename_file("customization.ini","customization.bak"))goto done;moved=1;
        }else if(!remove_file("customization.ini"))goto done;
    }
    if(!rename_file("customization.tmp","customization.ini")){if(moved)rename_file("customization.bak","customization.ini");goto done;}
    readback=read_text("customization.ini",&nn);if(!readback)goto done;
    same=nn==n&&eq(readback,text)&&parse(verify,readback,nn);FREE(readback);if(!same)goto done;
    memcpy(&s->cfg,candidate,sizeof(Config));s->loaded=1;memset(s->checked,0,sizeof(s->checked));ok=1;
done:
    if(text)FREE(text);if(verify)FREE(verify);s->busy=0;return ok;
}
/* No filesystem access occurs in a glyph callback. Configuration is lazy once,
   and reread only at explicit refresh, startup/main-ready, or USB completion. */
void ensure(void){State *s=state();if(s&&!s->loaded)reload();}
u32 *load_screen(const u16 *original){
    ensure();State *s=state();if(!s)return 0;u32 which=original[11]=='s'?0:1;
    if(s->loaded==2){
        /* Preserve R6's fixed file convention when there is no configuration.
           An explicit empty INI assignment still means the embedded screen. */
        u16 path[40];u32 i=0;do{path[i]=original[i];}while(original[i++]&&i<39);path[39]=0;
        for(u32 d=0;d<2;d++){path[0]=d?'E':'D';u32 *p=API(28,u32*(*)(const u16*))(path);if(p)return p;}
        return 0;
    }
    if(!s->cfg.screen[which][0])return 0;u16 path[PATHMAX+4];absolute16(path,s->cfg.screen[which]);
    return API(28,u32*(*)(const u16*))(path);
}
void customization_reset(void){State *s=state();if(!s)return;Config *c=ALLOC(sizeof(Config));if(!c)return;defaults(c);c->revision=s->cfg.revision+1;if(!c->revision)c->revision=1;if(!save(c))memcpy(&s->cfg,c,sizeof(Config));FREE(c);}
int font_refresh_needed(void){ensure();State *s=state();return s&&s->cfg.revision!=s->session_revision;}
int on_ready(void){State *s=state();if(!s)return 0;if(!s->ready_retry){s->ready_retry=1;reload();if(s->loaded==1)apply_ui();}return 1;}

