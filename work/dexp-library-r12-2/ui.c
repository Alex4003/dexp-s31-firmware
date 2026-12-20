static U16 be16(const U8 *p){return (U16)((p[0]<<8)|p[1]);}
static U32 be32(const U8 *p){return ((U32)p[0]<<24)|((U32)p[1]<<16)|((U32)p[2]<<8)|p[3];}
static int cmap_has(const U8 *p,U32 n,U32 code){
    if(n<4)return 0;U32 count=be16(p+2);if(count>64||4+count*8>n)return 0;
    for(U32 i=0;i<count;i++){U32 off=be32(p+4+i*8+4);if(off>n||n-off<4)continue;const U8 *t=p+off;U32 left=n-off,fmt=be16(t);
        if(fmt==4){U32 len=be16(t+2),seg=left>=8?be16(t+6)/2:0;if(len>left||len<16||!seg||seg>4096||16+seg*8>len)continue;
            U32 ends=14,starts=16+seg*2,deltas=16+seg*4,ranges=16+seg*6;
            for(U32 j=0;j<seg;j++){U32 end=be16(t+ends+j*2),start=be16(t+starts+j*2);if(code<start||code>end)continue;U32 delta=be16(t+deltas+j*2),ro=be16(t+ranges+j*2);if(!ro)return ((code+delta)&65535)!=0;U32 index=ranges+j*2+ro+(code-start)*2;if(index+2>len)break;U32 glyph=be16(t+index);return glyph&&((glyph+delta)&65535);}
        }else if(fmt==12&&left>=16){U32 len=be32(t+4),groups=be32(t+12);if(len>left||groups>4096||16+groups*12>len)continue;for(U32 j=0;j<groups;j++){const U8 *g=t+16+j*12;U32 first=be32(g),last=be32(g+4);if(first<=code&&code<=last)return be32(g+8)+code-first!=0;}}
    }return 0;
}
static int sfnt(const U8 *p,U32 n,int ui){
    if(n<12||be32(p)!=0x00010000)return 0;U32 tables=be16(p+4);if(!tables||tables>128||12+tables*16>n)return 0;
    const U8 *cmap=0;U32 cmapsize=0,required=0;
    const U32 tags[7]={0x636d6170,0x676c7966,0x68656164,0x68686561,0x686d7478,0x6c6f6361,0x6d617870};
    for(U32 i=0;i<tables;i++){const U8 *t=p+12+i*16;U32 tag=be32(t),off=be32(t+8),len=be32(t+12);if(off>n||len>n-off)return 0;if(tag==0x66766172||tag==0x43464620||tag==0x43464632)return 0;for(U32 k=0;k<7;k++)if(tag==tags[k])required|=1u<<k;if(tag==tags[0]){cmap=p+off;cmapsize=len;}}
    if(required!=127)return 0;
    if(ui){for(U32 c=32;c<127;c++)if(!cmap_has(cmap,cmapsize,c))return 0;for(U32 c=0x410;c<=0x44f;c++)if(!cmap_has(cmap,cmapsize,c))return 0;if(!cmap_has(cmap,cmapsize,0x401)||!cmap_has(cmap,cmapsize,0x451))return 0;}
    return 1;
}
static U16 font_family[48];
static U32 font_style;
static void family_name(const U8*raw,U32 n){
    font_family[0]=0;font_style=0;U32 tables=be16(raw+4);
    for(U32 i=0;i<tables;i++){const U8*t=raw+12+i*16;if(be32(t)==0x68656164&&be32(t+12)>=46)font_style=be16(raw+be32(t+8)+44)&3;}
    for(U32 i=0;i<tables;i++){const U8*t=raw+12+i*16;if(be32(t)!=0x6e616d65)continue;U32 off=be32(t+8),size=be32(t+12);if(off>n||size>n-off||size<6)return;
        const U8*p=raw+off;U32 count=be16(p+2),base=be16(p+4);if(count>4096||6+count*12>size||base>size)return;
        for(U32 pass=0;pass<2;pass++)for(U32 j=0;j<count;j++){const U8*r=p+6+j*12;U32 len=be16(r+8),start=base+be16(r+10);
            if(be16(r)!=3||be16(r+6)!=(pass?1:16)||!len||len%2||len>94||start>size||len>size-start)continue;
            U32 k=0;for(;k<len/2;k++)font_family[k]=be16(p+start+k*2);font_family[k]=0;return;
        }return;
    }
}
static char ui_path[PATH],ui_previous[PATH];
static U32 ui_seen,ui_active,ui_transaction;
static int narrow(char*out,const U16*in){
    U32 n=len(in);if(n<4||n>=PATH)return 0;
    for(U32 i=0;i<n;i++){if(in[i]<32||in[i]>126)return 0;out[i]=(char)in[i];}out[n]=0;return 1;
}
static int ui_validate(const U16*file){
    char path[PATH];if(!narrow(path,file))return 0;
    void*f=F(open,void*(*)(const U16*,const char*))(file,"rb");if(!f)return 0;
    int ok=F(seek,int(*)(void*,int,int))(f,0,2)==0;U32 n=F(tell,U32(*)(void*))(f);
    if(!ok||n<12||n>2*1024*1024){F(close,int(*)(void*))(f);return 0;}
    U8*raw=ALLOC(n);if(!raw){F(close,int(*)(void*))(f);return 0;}
    ok=F(seek,int(*)(void*,int,int))(f,0,0)==0&&F(read,U32(*)(void*,U32,U32,void*))(raw,1,n,f)==n;
    if(F(close,int(*)(void*))(f))ok=0;ok=ok&&sfnt(raw,n,1);if(ok)family_name(raw,n);FREE(raw);if(!ok)return 0;
    U32 error=*(U32*)API_ft_error,face=*(U32*)API_ft_face;
    void*c=F(font_make,void*(*)(U32))(0);
    if(c){int result=F(font_load,int(*)(void*,const char*))(c,path);ok=result==0&&GET(c,0x18)>0;F(font_free,void(*)(void*))(c);}else ok=0;
    *(U32*)API_ft_error=error;*(U32*)API_ft_face=face;return ok;
}
/* Only two load sites inside the native UI initializer route here. No module
   bootstrap, file scan or configuration read occurs in this callback. */
int ui_font_load(void*c,const char*stock){
    (void)stock;ui_active=0;
    if(ui_path[0]){int r=F(font_load,int(*)(void*,const char*))(c,ui_path);if(r==0&&GET(c,0x18)){ui_active=1;return r;}}
    return F(font_load,int(*)(void*,const char*))(c,"C:\\FONT\\UIFONT.TTF");
}
static void ui_revert(void){
    if(!ui_transaction)return;memcpy(ui_path,ui_previous,PATH);ui_transaction=0;
    F(ui_init,int(*)(void))();
}
static void ui_accept(void){ui_transaction=0;}
static int ui_apply(const U16*file){
    memcpy(ui_previous,ui_path,PATH);ui_transaction=1;zero(ui_path,PATH);
    if(file&&!narrow(ui_path,file)){ui_revert();return 0;}
    int r=F(ui_init,int(*)(void))();
    if(r!=1||(file&&!ui_active)){ui_revert();return 0;}return 1;
}
void ui_ready(void){
    if(ui_seen)return;ui_seen=1;storage_ready();reading_ready();css_ready();render_ready();
    U16 setting[16],path[PATH];setting_for(setting,2);
    if(selected_path(setting,path,2)==1&&ui_validate(path)&&ui_apply(path))ui_accept();
}

static int ui_current(U16*out){if(!ui_active)return 0;U32 i=0;do{out[i]=(U8)ui_path[i];}while(ui_path[i++]);return 1;}
