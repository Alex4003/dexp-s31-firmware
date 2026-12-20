#define SAMPLE_W 650
#define SAMPLE_H 64
static U8 *sample_active;
static void *sample_resource(U32*size){
    const U16 header[7]={SAMPLE_W,SAMPLE_H,8,4,0xcdcd,0xcdcd,0xcdcd};memcpy((void*)API_bitmap_header,header,14);*size=SAMPLE_W*SAMPLE_H;return sample_active;
}
static U8 *sample_render(const char*path){
    U32 old_error=*(U32*)API_ft_error,old_face=*(U32*)API_ft_face;U8*pixels=0;void*c=F(font_make,void*(*)(U32))(0x756e6963);
    if(!c)goto done;
    if(F(font_load,int(*)(void*,const char*))(c,path)!=0||!GET(c,0x18))goto release;
    F(font_face,void(*)(void*,void*))(c,*(void**)GET(c,0x14));
    GET(c,0x2c)=28;GET(c,0x30)=28;GET(c,0x34)=1;GET(c,0x38)=0;GET(c,0x3c)=0;GET(c,0x58)=1;F(font_update,void(*)(void*))(c);
    pixels=ALLOC(SAMPLE_W*SAMPLE_H);if(!pixels)goto release;for(U32 i=0;i<SAMPLE_W*SAMPLE_H;i++)pixels[i]=255;
    const U16*text=u"Аа Ёё ABC abc 0123";int pen=0;
    for(U32 i=0;text[i];i++){
        U32 glyph=F(font_cmap,U32(*)(void*,U32))(c,text[i]);U32 bitmap[6]={0};int bx=0,by=0,ax=0,ay=0;void*owned=0;
        int rc=F(font_glyph,int(*)(void*,U32,void*,int*,int*,int*,int*,void**))(c,glyph,bitmap,&bx,&by,&ax,&ay,&owned);
        U32 rows=bitmap[0],width=bitmap[1],mode=bitmap[3]&255;int pitch=(int)bitmap[2];const U8*data=(const U8*)bitmap[5];
        if(!rc&&data&&rows<=128&&width<=256&&pitch>0&&pitch<=512&&(mode==1||mode==4)){
            for(U32 y=0;y<rows;y++)for(U32 x=0;x<width;x++){
                int dx=pen+bx+x,dy=48-by+y;if(dx<0||dx>=SAMPLE_W||dy<0||dy>=SAMPLE_H)continue;
                U32 a=mode==1?((data[y*pitch+x/8]&(128>>(x&7)))?255:0):data[y*pitch+x];
                if(mode==4&&bitmap[4]==16)a*=17;else if(mode==4&&bitmap[4]==4)a*=85;
                if(a>255)a=255;U32 gray=255-a;if(gray==127)gray=126;if(gray<pixels[dy*SAMPLE_W+dx])pixels[dy*SAMPLE_W+dx]=gray;
            }
        }
        if(owned)F(glyph_done,void(*)(void*))(owned);
        if(rc){FREE(pixels);pixels=0;break;}pen+=ax>0?ax:1;if(pen>=SAMPLE_W)break;
    }
release:F(font_free,void(*)(void*))(c);
done:*(U32*)API_ft_error=old_error;*(U32*)API_ft_face=old_face;return pixels;
}
