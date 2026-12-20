static u16 be16(const u8 *p){return (u16)((p[0]<<8)|p[1]);}
static u32 be32(const u8 *p){return ((u32)p[0]<<24)|((u32)p[1]<<16)|((u32)p[2]<<8)|p[3];}
static int cmap_has(const u8 *p,u32 n,u32 code){
    if(n<4)return 0;u32 count=be16(p+2);if(count>64||4+count*8>n)return 0;
    for(u32 i=0;i<count;i++){u32 off=be32(p+4+i*8+4);if(off>n||n-off<4)continue;const u8 *t=p+off;u32 left=n-off,fmt=be16(t);
        if(fmt==4){u32 len=be16(t+2),seg=left>=8?be16(t+6)/2:0;if(len>left||len<16||!seg||seg>4096||16+seg*8>len)continue;
            u32 ends=14,starts=16+seg*2,deltas=16+seg*4,ranges=16+seg*6;
            for(u32 j=0;j<seg;j++){u32 end=be16(t+ends+j*2),start=be16(t+starts+j*2);if(code<start||code>end)continue;u32 delta=be16(t+deltas+j*2),ro=be16(t+ranges+j*2);if(!ro)return ((code+delta)&65535)!=0;u32 index=ranges+j*2+ro+(code-start)*2;if(index+2>len)break;u32 glyph=be16(t+index);return glyph&&((glyph+delta)&65535);}
        }else if(fmt==12&&left>=16){u32 len=be32(t+4),groups=be32(t+12);if(len>left||groups>4096||16+groups*12>len)continue;for(u32 j=0;j<groups;j++){const u8 *g=t+16+j*12;u32 first=be32(g),last=be32(g+4);if(first<=code&&code<=last)return be32(g+8)+code-first!=0;}}
    }return 0;
}
static int sfnt(const u8 *p,u32 n,int ui){
    if(n<12||be32(p)!=0x00010000)return 0;u32 tables=be16(p+4);if(!tables||tables>128||12+tables*16>n)return 0;
    const u8 *cmap=0;u32 cmapsize=0,required=0;
    const u32 tags[7]={0x636d6170,0x676c7966,0x68656164,0x68686561,0x686d7478,0x6c6f6361,0x6d617870};
    for(u32 i=0;i<tables;i++){const u8 *t=p+12+i*16;u32 tag=be32(t),off=be32(t+8),len=be32(t+12);if(off>n||len>n-off)return 0;if(tag==0x66766172||tag==0x43464620||tag==0x43464632)return 0;for(u32 k=0;k<7;k++)if(tag==tags[k])required|=1u<<k;if(tag==tags[0]){cmap=p+off;cmapsize=len;}}
    if(required!=127)return 0;
    if(ui){for(u32 c=32;c<127;c++)if(!cmap_has(cmap,cmapsize,c))return 0;for(u32 c=0x410;c<=0x44f;c++)if(!cmap_has(cmap,cmapsize,c))return 0;if(!cmap_has(cmap,cmapsize,0x401)||!cmap_has(cmap,cmapsize,0x451))return 0;}
    return 1;
}
int validate_font(const char *rel,int ui){
    char path[PATHMAX+4];if(!absolute(path,rel))return 0;
    void *f=API(2,void*(*)(const char*,const char*))(path,"rb");if(!f)return 0;
    int ok=API(6,int(*)(void*,int,int))(f,0,2)==0;u32 n=API(7,u32(*)(void*))(f);
    if(!ok||n<12||n>2*1024*1024){CLOSE(f);return 0;}
    u8 *raw=ALLOC(n);if(!raw){CLOSE(f);return 0;}ok=API(6,int(*)(void*,int,int))(f,0,0)==0&&exact(f,raw,n);if(CLOSE(f))ok=0;
    ok=ok&&sfnt(raw,n,ui);FREE(raw);if(!ok)return 0;
    u32 old_error=*(u32*)A[32],old_face=*(u32*)A[33];
    void *ctx=API(23,void*(*)(u32))(0);if(!ctx){*(u32*)A[32]=old_error;*(u32*)A[33]=old_face;return 0;}
    int result=API(24,int(*)(void*,const char*))(ctx,path);
    ok=result==0&&GET32(ctx,0x18)>0;
    API(25,void(*)(void*))(ctx);*(u32*)A[32]=old_error;*(u32*)A[33]=old_face;
    return ok;
}
int validate_reading(const Reading *r){
    if(!r->enabled||r->mode[0]!=1||!r->file[0][0]||!validate_font(r->file[0],0))return 0;
    for(u32 i=1;i<4;i++)if(r->mode[i]==1&&!validate_font(r->file[i],0))return 0;
    return 1;
}
int ui_load(void *ctx,const char *stock){
    ensure();State *s=state();if(!s)return API(24,int(*)(void*,const char*))(ctx,stock);
    char path[PATHMAX+4];const char *candidate=0;
    if(s->override[0])candidate=s->override;
    else if(s->cfg.ui[0]&&validate_font(s->cfg.ui,1)&&absolute(path,s->cfg.ui))candidate=path;
    /* A failed native parse must also fall back, not only a failed fopen. */
    if(candidate){int result=API(24,int(*)(void*,const char*))(ctx,candidate);if(result==0&&GET32(ctx,0x18))return result;}
    return API(24,int(*)(void*,const char*))(ctx,stock);
}
void apply_ui(void){State *s=state();if(!s||s->busy)return;s->busy=1;API(22,int(*)(void))();s->busy=0;}
void *reading_descriptor(u32 slot){
    ensure();State *s=state();
    if(s)s->session_revision=s->cfg.revision;
    if(!s||slot>=SLOTS||!s->cfg.reading[slot].enabled)return API(26,void*(*)(u32))(slot);
    Reading *r=&s->cfg.reading[slot];
    /* Validate at session descriptor construction, never during glyph draws.
       Disappearance/replacement through USB is checked anew on reopening. */
    s->session_revision=s->cfg.revision;
    if(!validate_reading(r))return API(26,void*(*)(u32))(slot);
    char paths[4][PATHMAX+4];const char *names[4];const char *stock=(const char*)(A[29]+slot*128);
    for(u32 i=0;i<4;i++){if(r->mode[i]==1){absolute(paths[i],r->file[i]);names[i]=paths[i];}else if(r->mode[i]==2){absolute(paths[i],r->file[0]);names[i]=paths[i];}else names[i]=stock+i*32;}
    return API(27,void*(*)(const char*,const char*,const char*,const char*,const char*))("C:\\FONT",names[0],names[1],names[2],names[3]);
}
/* The native manager passes C++ string objects. Absolute paths must go through
   the same narrow helper for both registration and family-name lookup. */
int absolute_font_join(void *dest,void *manager,void *name){
    const u32 *shared=*(const u32 **)name;
    const char *p=shared?(const char *)shared[3]:0;
    if(p&&((p[0]>='A'&&p[0]<='Z')||(p[0]>='a'&&p[0]<='z'))&&p[1]==':'&&(p[2]=='\\'||p[2]=='/'))
        return API(31,int(*)(void*,void*))(dest,name);
    return API(30,int(*)(void*,void*,void*))(dest,manager,name);
}
