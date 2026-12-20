static U16 *decimal(U16*p,U32 value){U16 digits[10];U32 n=0;do{digits[n++]='0'+value%10;value/=10;}while(value);while(n)*p++=digits[--n];return p;}
int list_pages(char*out,void*w,U32 current,U32 total){
    /* Keep the native footer empty, exactly as R9.7. The caller has already
       calculated pagination for this particular list/grid/filter. */
    out[0]=0;if(!w)return 0;
    U32 angle=GET(w,0x34);if(angle!=90&&angle!=180&&angle!=270)angle=0;
    int width=H(w,0x24),left=(short)H(w,0x20),top=(short)H(w,0x22);if(width<400)return 0;
    int font=total>99999?14:total>9999?16:18,x=left+width-344,y=top;
    panel_rect(angle,x,y,344,36,0);if(total<=1||!current||current>total||total>999999)return 0;
    U16 text[40];copy(text,u"стр. ");U16*p=decimal(text+5,current);copy(p,u" из ");p=decimal(p+4,total);*p=0;
    U8 white[8]={255,255,0xe3,255,255,255,8,0};
    F(utf_draw,int(*)(void*,int,int,int,const U16*,int,const void*,int))(w,x+12,y+8,320,text,font,white,angle);return 0;
}
int search_paint(void*w){
    int result=F(original_search,int(*)(void*))(w);void*c=(void*)GET(w,0x18);U32 size=c?GET(c,0x34):0;
    if(size&&size<=128){U32 total=GET(c,0x2c),selected=H(c,0x24);char empty[1];list_pages(empty,w,F(udiv,U32(*)(U32,U32))(selected,size)+1,F(udiv,U32(*)(U32,U32))(total+size-1,size));}return result;
}
