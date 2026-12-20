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
    int measured=F(utf_width,int(*)(const U16*,int))(text,font);if(measured<0||measured>width-48)return 0;
    F(utf_draw,int(*)(void*,int,int,int,const U16*,int,const void*,int))(w,left+width-12-measured,y+(36-font)/2,measured,text,font,white,angle);return 0;
}
int list_header_sid(void*w,int x,int y,int width,U32 text,U32 font,const void*color,U32 angle){
    U32 caller=(U32)__builtin_return_address(0);
    U32 list=(caller>=API_header0_start&&caller<API_header0_end)||(caller>=API_header1_start&&caller<API_header1_end)||(caller>=API_header2_start&&caller<API_header2_end)||(caller>=API_header3_start&&caller<API_header3_end)||(caller>=API_header4_start&&caller<API_header4_end)||(caller>=API_header5_start&&caller<API_header5_end)||(caller>=API_header6_start&&caller<API_header6_end)||(caller>=API_header7_start&&caller<API_header7_end)||(caller>=API_header8_start&&caller<API_header8_end);
    if(list&&w&&y>=(short)H(w,0x22)&&y<(short)H(w,0x22)+64){
        font=18;y=(short)H(w,0x22)+9;
        if(text==0xa0cf||text==0xa0d0){x=(short)H(w,0x20)+220;width=180;}
    }
    return F(original_sid,int(*)(void*,int,int,int,U32,U32,const void*,U32))(w,x,y,width,text,font,color,angle);
}
int search_paint(void*w){
    int result=F(original_search,int(*)(void*))(w);void*c=(void*)GET(w,0x18);U32 size=c?GET(c,0x34):0;
    if(size&&size<=128){U32 total=GET(c,0x2c),selected=H(c,0x24);char empty[1];list_pages(empty,w,F(udiv,U32(*)(U32,U32))(selected,size)+1,F(udiv,U32(*)(U32,U32))(total+size-1,size));}return result;
}
