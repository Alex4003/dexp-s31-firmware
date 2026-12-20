/* Native key handler and hardware/PWM operations are retained. */
int light_paint(void*w){
    if(H(w,0x28)!=0x2785)return F(original_light,int(*)(void*))(w);
    H(w,0x20)=0;H(w,0x22)=0;H(w,0x24)=758;H(w,0x26)=1024;
    F(clear,int(*)(void*,int))(w,4);F(fill,int(*)(void*,int))(0,255);panel_rect(0,0,0,758,36,0);
    U8 white[8]={255,255,0xe3,255,255,255,8,0};F(utf_draw,int(*)(void*,int,int,int,const U16*,int,const void*,int))(w,24,8,710,u"Яркость",26,white,0);
    U32 on=*(U32*)API_light_on,level=H((void*)API_options_state,2);if(level>4)level=0;
    draw(w,106,on?u"Подсветка включена":u"Подсветка выключена",26);
    for(U32 i=0;i<5;i++){int y=218+i*96;U16 text[16];copy(text,u"Уровень ");text[8]='1'+i;text[9]=0;if(i==level)F(frame,int(*)(int,int))(32,y-14);draw(w,y,text,i==level?29:26);}
    draw(w,830,u"Стрелки: настройка",20);draw(w,878,u"OK: сохранить",20);H(w,0x2a)=0;return 1;
}
