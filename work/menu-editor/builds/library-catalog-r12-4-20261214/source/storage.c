/* Only our named root records are redirected. User assets remain in place. */
static U32 storage_seen,storage_volumes;
static int equal_name(const U16*a,const U16*b){while(*a&&*b){U32 x=*a++,y=*b++;if(x>='a'&&x<='z')x-=32;if(y>='a'&&y<='z')y-=32;if(x!=y)return 0;}return *a==*b;}
static int technical(const U16*p){
    if(!p||!((p[0]=='D')||(p[0]=='E'))||p[1]!=':'||p[2]!='\\')return 0;
    p+=3;U16 name[20];
    if(equal_name(p,u"RENDER.CFG")||equal_name(p,u"RENDER.NEW")||equal_name(p,u"RENDER.BAK"))return 1;
    for(U32 k=0;k<3;k++)for(U32 j=0;j<4;j++)if(equal_name(p,filename(k,j)))return 1;
    for(U32 k=0;k<2;k++)for(U32 i=0;i<(k?8:6);i++)for(U32 j=0;j<3;j++){
        copy(name,k?u"CSS0.CFG":u"READ0.CFG");name[k?3:4]='0'+i;U32 n=len(name);if(j)copy(name+n-3,j==1?u"NEW":u"BAK");if(equal_name(p,name))return 1;
    }
    return equal_name(p,u"customization.ini");
}
static void storage_path(U16*out,const U16*root){copy(out,u"D:\\.dexp-config\\");out[0]=root[0];copy(out+16,root+3);}
static int storage_volume(U32 drive){
    U16 folder[20];copy(folder,u"D:\\.dexp-config");folder[0]='D'+drive;
    void*d=F(opendir,void*(*)(const U16*))(folder);
    if(!d){F(mkdir,int(*)(const U16*))(folder);d=F(opendir,void*(*)(const U16*))(folder);}
    if(!d)return 0;F(closedir,int(*)(void*))(d);
    /* Preserve read-only/timestamps; the native FAT setter only changes
       the hidden boolean and the metadata supplied by its paired getter. */
    U8 info[20];zero(info,sizeof(info));if(!F(attr_get,int(*)(const U16*,void*,U32))(folder,info,1)){info[1]=1;F(attr_set,int(*)(const U16*,const void*,U32))(folder,info,1);}
    storage_volumes|=1u<<drive;return 1;
}
void *storage_open(const U16*path,const char*mode){
    if(!technical(path))return F(original_open,void*(*)(const U16*,const char*))(path,mode);
    U16 mapped[64];storage_path(mapped,path);
    if(mode[0]!='r'){U32 drive=path[0]-'D';if(!(storage_volumes&(1u<<drive))&&!storage_volume(drive))return 0;return F(original_open,void*(*)(const U16*,const char*))(mapped,mode);}
    void*f=F(original_open,void*(*)(const U16*,const char*))(mapped,mode);
    return f?f:F(original_open,void*(*)(const U16*,const char*))(path,mode);
}
static int storage_unlink(const U16*path){U16 mapped[64];if(technical(path)){storage_path(mapped,path);path=mapped;}return F(unlink,int(*)(const U16*))(path);}
static int stored_equal(const U16*path,const U8*bytes,U32 n){
    void*f=F(original_open,void*(*)(const U16*,const char*))(path,"rb");if(!f)return 0;U8 check[512];U32 pos=0,ok=1;
    while(pos<n){U32 take=n-pos;if(take>sizeof(check))take=sizeof(check);if(F(read,U32(*)(void*,U32,U32,void*))(check,1,take,f)!=take){ok=0;break;}for(U32 i=0;i<take;i++)if(check[i]!=bytes[pos+i])ok=0;pos+=take;}
    if(F(read,U32(*)(void*,U32,U32,void*))(check,1,1,f))ok=0;if(F(close,int(*)(void*))(f))ok=0;return ok;
}
static void migrate_record(const U16*root){
    void*f=F(original_open,void*(*)(const U16*,const char*))(root,"rb");if(!f)return;
    U32 ok=F(seek,int(*)(void*,int,int))(f,0,2)==0,n=F(tell,U32(*)(void*))(f);U8*bytes=ok&&n<=65536?ALLOC(n+1):0;
    if(bytes)ok=F(seek,int(*)(void*,int,int))(f,0,0)==0&&F(read,U32(*)(void*,U32,U32,void*))(bytes,1,n,f)==n;else ok=0;
    if(F(close,int(*)(void*))(f))ok=0;if(!ok){if(bytes)FREE(bytes);return;}
    U16 dest[64];storage_path(dest,root);U32 available=0;
    for(U32 attempt=0;attempt<11;attempt++){
        if(attempt){copy(dest+16,u"legacy0-");dest[22]='0'+attempt-1;copy(dest+24,root+3);}
        if(stored_equal(dest,bytes,n)){available=1;break;}
        f=F(original_open,void*(*)(const U16*,const char*))(dest,"rb");if(f){F(close,int(*)(void*))(f);continue;}
        f=F(original_open,void*(*)(const U16*,const char*))(dest,"wb");if(!f)break;
        U32 written=F(write,U32(*)(const void*,U32,U32,void*))(bytes,1,n,f),closed=F(close,int(*)(void*))(f);
        if(written==n&&!closed&&stored_equal(dest,bytes,n)){available=1;break;}
        F(unlink,int(*)(const U16*))(dest);break;
    }
    if(available)F(unlink,int(*)(const U16*))(root);FREE(bytes);
}
static void storage_ready(void){
    if(storage_seen)return;storage_seen=1;
    for(U32 d=0;d<2;d++)if(storage_volume(d)){
        U16 path[32];copy(path,u"D:\\");path[0]='D'+d;
        for(U32 k=0;k<3;k++)for(U32 j=0;j<4;j++){copy(path+3,filename(k,j));migrate_record(path);}
        for(U32 k=0;k<2;k++)for(U32 i=0;i<(k?8:6);i++)for(U32 j=0;j<3;j++){
            copy(path+3,k?u"CSS0.CFG":u"READ0.CFG");path[k?6:7]='0'+i;U32 n=len(path);if(j)copy(path+n-3,j==1?u"NEW":u"BAK");migrate_record(path);
        }
        copy(path+3,u"customization.ini");migrate_record(path);
    }
}
