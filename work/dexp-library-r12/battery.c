/* Same generic dialog lifecycle/keys/timers, only the low-battery paint. */
static void panel_rect(U32 angle,int x,int y,int width,int height,int gray){
    int a=x,b=y;if(angle==90){x=758-b-height;y=a;int t=width;width=height;height=t;}else if(angle==180){x=758-a-width;y=1024-b-height;}else if(angle==270){x=b;y=1024-a-width;int t=width;width=height;height=t;}
    short r[4]={x,y,width,height};F(fill,int(*)(const void*,int))(r,gray);}
int battery_paint(void*w){
    void*c=(void*)GET(w,0x18);U32 sid=c?H(c,6):0;
    if((GET(w,0x1c)&0x30000)||(sid!=0xa123&&sid!=0xa125&&sid!=0xa269))return F(original_battery_paint,int(*)(void*))(w);
    U32 angle=GET(w,0x34);if(angle!=90&&angle!=180&&angle!=270)angle=0;int width=angle==90||angle==270?1024:758,height=angle==90||angle==270?758:1024;
    int x=(width-640)/2,y=(height-258)/2;
    H(w,0x20)=x;H(w,0x22)=y;H(w,0x24)=640;H(w,0x26)=258;
    H(c,2)=x;H(c,4)=y;
    F(clear,int(*)(void*,int))(w,4);
    /* Native bitmap marks the complete surface as damaged before the solid
       border/header/text are drawn; no change to the warning's timer/action. */
    U32 bitmap=angle==90?API_window_bitmap90:angle==180?API_window_bitmap180:angle==270?API_window_bitmap270:API_window_bitmap;
    ((int(*)(void*,int,int,U32,const void*,int))bitmap)(w,x,y,0xb543,0,8);
    panel_rect(angle,x,y,640,258,0);panel_rect(angle,x+3,y+3,634,252,255);panel_rect(angle,x+3,y+3,634,42,0);
    U8 white[8]={255,255,0xe3,255,255,255,8,0},black[8]={255,0,0xe3,0,255,255,8,0};
    F(utf_draw,int(*)(void*,int,int,int,const U16*,int,const void*,int))(w,x+22,y+10,594,u"Низкий заряд",22,white,angle);
    F(utf_draw,int(*)(void*,int,int,int,const U16*,int,const void*,int))(w,x+22,y+94,594,sid==0xa269?u"Батарея разряжена":u"Низкий заряд батареи",24,black,angle);
    F(utf_draw,int(*)(void*,int,int,int,const U16*,int,const void*,int))(w,x+22,y+154,594,u"Подключите зарядку",24,black,angle);
    H(w,0x2a)=0;return 1;
}
