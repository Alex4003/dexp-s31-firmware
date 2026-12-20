/* Private virtual names keep four independently assigned files distinct in
   the native font manager. No user TTF bytes or family tables are rewritten. */
typedef struct AliasFace {void*face;U32 family,style;struct AliasFace*next;} AliasFace;
static AliasFace *alias_faces;
static const char alias_family[6][13]={"DEXP_READ_0","DEXP_READ_1","DEXP_READ_2","DEXP_READ_3","DEXP_READ_4","DEXP_READ_5"};
static int alias_path(const char*name,char*source,U32*slot,U32*face){
    if(!name)return 0;U32 n=0;while(n<PATH+10&&name[n])n++;
    if(n<14||n>=PATH+10)return 0;const char*t=name+n-10;
    if(t[0]!='|'||t[1]!='D'||t[2]!='X'||t[3]!='R'||t[4]<'0'||t[4]>'5'||t[5]<'0'||t[5]>'3'||t[6]!='.'||t[7]!='T'||t[8]!='T'||t[9]!='F')return 0;
    U32 size=n-10;if(size>=PATH)return 0;for(U32 i=0;i<size;i++)source[i]=name[i];source[size]=0;*slot=t[4]-'0';*face=t[5]-'0';return 1;
}
int reading_ft_new(void*library,const char*name,int index,void**out){
    char path[PATH];U32 slot,face;
    if(!alias_path(name,path,&slot,&face))return F(original_ft_new,int(*)(void*,const char*,int,void**))(library,name,index,out);
    int rc=F(original_ft_new,int(*)(void*,const char*,int,void**))(library,path,index,out);if(rc||!out||!*out)return rc;
    AliasFace*n=ALLOC(sizeof(*n));if(!n){F(ft_done,int(*)(void*))(*out);*out=0;return 0x40;}
    n->face=*out;n->family=GET(*out,0x14);n->style=GET(*out,0x0c);n->next=alias_faces;alias_faces=n;
    GET(*out,0x14)=(U32)alias_family[slot];GET(*out,0x0c)=(n->style&~3u)|(face==1?2:face==2?1:face==3?3:0);return rc;
}
void reading_ft_destroy(void*memory,void*face,void*driver){
    AliasFace **p=&alias_faces;
    while(*p){AliasFace*n=*p;if(n->face==face){GET(face,0x14)=n->family;GET(face,0x0c)=n->style;*p=n->next;FREE(n);break;}p=&n->next;}
    /* This is the common lower-level destructor, including library teardown,
       not only the public FT_Done_Face path. Restore before driver cleanup. */
    F(original_ft_destroy,void(*)(void*,void*,void*))(memory,face,driver);
}
