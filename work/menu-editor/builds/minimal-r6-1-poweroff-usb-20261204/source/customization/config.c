/* Bounded UTF-8 INI, owned separately from SAVE.BIN. */
State *G;
void *memcpy(void *d,const void *s,u32 n){u8 *a=d;const u8 *b=s;while(n--)*a++=*b++;return d;}
void *memset(void *d,int c,u32 n){u8 *a=d;while(n--)*a++=(u8)c;return d;}
void __aeabi_memcpy(void *d,const void *s,u32 n){memcpy(d,s,n);}
void __aeabi_memcpy4(void *d,const void *s,u32 n){memcpy(d,s,n);}
void __aeabi_memclr(void *d,u32 n){memset(d,0,n);}
void __aeabi_memclr4(void *d,u32 n){memset(d,0,n);}
void __aeabi_memset(void *d,u32 n,int c){memset(d,c,n);}
u32 slen(const char *s){u32 n=0;while(s[n])n++;return n;}
int eq(const char *a,const char *b){while(*a&&*a==*b)a++,b++;return *a==*b;}
int copy(char *d,const char *s,u32 n){u32 k=slen(s);if(k>=n)return 0;memcpy(d,s,k+1);return 1;}
int lower(int c){return c>='A'&&c<='Z'?c+32:c;}
int suffix(const char *s,const char *end){u32 n=slen(s),m=slen(end);if(n<m)return 0;while(m){m--;n--;if(lower(s[n])!=lower(end[m]))return 0;}return 1;}
int valid_path(const char *s,const char *prefix,int empty){
    u32 n=slen(s),i=0,start=0;if(!n)return empty;if(n>=PATHMAX)return 0;
    while(prefix[i]){if(lower(s[i])!=lower(prefix[i]))return 0;i++;}
    if(n<=i)return 0;
    for(i=0;i<=n;i++){
        int c=(u8)s[i];if(c&&((c<32)||(c>126)||c==':'||c=='*'||c=='?'||c=='"'||c=='<'||c=='>'||c=='|'))return 0;
        if(!c||c=='/'){
            u32 k=i-start;if(!k||(k==1&&s[start]=='.')||(k==2&&s[start]=='.'&&s[start+1]=='.')||s[i-1]==' '||s[i-1]=='.')return 0;
            start=i+1;
        }
    }return 1;
}
int utf16(u16 *d,u32 cap,const char *s){
    u32 n=0;while(*s){u32 c=(u8)*s++;
        if(c>=128){u32 a=(u8)*s++;if((a&192)!=128)return -1;
            if(c>=194&&c<224)c=((c&31)<<6)|(a&63);
            else if(c>=224&&c<240){u32 b=(u8)*s++;if((b&192)!=128)return -1;u32 q=((c&15)<<12)|((a&63)<<6)|(b&63);if(q<2048||(q>=0xd800&&q<=0xdfff))return -1;c=q;}
            else return -1;
        }
        if(c<32&&c!='\t')return -1;if(n+1>=cap)return -1;d[n++]=(u16)c;
    }d[n]=0;return n;
}
int utf8(char *d,u32 cap,const u16 *s){u32 n=0;while(*s){u32 c=*s++;if(c>=0xd800&&c<=0xdfff)return 0;u32 k=c<128?1:c<2048?2:3;if(n+k>=cap)return 0;if(k==1)d[n++]=c;else{if(k==3)d[n++]=224|(c>>12);d[n++]=(k==3?128:192)|((c>>6)&(k==3?63:31));d[n++]=128|(c&63);}}d[n]=0;return 1;}
void defaults(Config *c){memset(c,0,sizeof(*c));c->version=1;c->revision=1;}
static char *trim(char *s){while(*s==' '||*s=='\t')s++;u32 n=slen(s);while(n&&(s[n-1]==' '||s[n-1]=='\t'))s[--n]=0;return s;}
static int number(const char *s,u32 *value){u32 n=0;if(!*s)return 0;while(*s){if(*s<'0'||*s>'9'||n>429496729u)return 0;u32 q=n*10+(u32)(*s++-'0');if(q<n)return 0;n=q;}*value=n;return 1;}
static int label_ok(const char *s){u16 text[49];return slen(s)<LABELMAX&&utf16(text,49,s)>=0;}
static int field(Config *c,int section,const char *key,char *v,u32 *seen){
    u32 id=31,n;char *dst=0;const char *prefix=0;
    if(section==0){if(eq(key,"version")){id=0;if(!number(v,&c->version))return 0;}else if(eq(key,"reading_revision")){id=1;if(!number(v,&c->revision)||!c->revision)return 0;}else return 0;}
    else if(section==1){if(eq(key,"sleep"))id=0;else if(eq(key,"poweroff"))id=1;else return 0;dst=c->screen[id];prefix="Screens/";}
    else if(section==2){if(!eq(key,"file"))return 0;id=0;dst=c->ui;prefix="Fonts/UI/";}
    else if(section>=3&&section<9){Reading *r=&c->reading[section-3];
        if(eq(key,"enabled")){id=0;if(!number(v,&r->enabled)||r->enabled>1)return 0;}
        else if(eq(key,"label")){id=1;if(!label_ok(v)||!copy(r->label,v,LABELMAX))return 0;}
        else {const char *names[4]={"regular","bold","italic","bold_italic"};const char *modes[4]={"regular_mode","bold_mode","italic_mode","bold_italic_mode"};int i;
            for(i=0;i<4;i++){if(eq(key,names[i])){id=2+i;dst=r->file[i];prefix="Fonts/Reading/";break;}if(eq(key,modes[i])){id=6+i;if(!number(v,&n)||n>2||(i==0&&n==2))return 0;r->mode[i]=n;break;}}
            if(i==4)return 0;
        }
    }else return 1;
    if(id>=31||(*seen&(1u<<id)))return 0;*seen|=1u<<id;
    if(dst){for(char *p=v;*p;p++)if(*p=='\\')*p='/';if(!valid_path(v,prefix,1)||!copy(dst,v,PATHMAX))return 0;}
    return 1;
}
int parse(Config *out,char *data,u32 n){
    if(!n||n>INIMAX||data[n])return 0;defaults(out);u32 seen[9]={0};int section=-1;u32 i=0;
    if(n>=3&&(u8)data[0]==239&&(u8)data[1]==187&&(u8)data[2]==191)i=3;
    while(i<n){u32 start=i;while(i<n&&data[i]!='\n'&&data[i]!='\r'){if(!data[i])return 0;i++;}u32 end=i;while(i<n&&(data[i]=='\n'||data[i]=='\r'))data[i++]=0;data[end]=0;
        char *s=trim(data+start);if(!*s||*s==';'||*s=='#')continue;
        if(*s=='['){u32 k=slen(s);if(k<3||s[k-1]!=']')return 0;s[k-1]=0;s++;
            if(eq(s,"meta"))section=0;else if(eq(s,"screens"))section=1;else if(eq(s,"ui"))section=2;
            else if(slen(s)==9&&s[0]=='r'&&s[1]=='e'&&s[2]=='a'&&s[3]=='d'&&s[4]=='i'&&s[5]=='n'&&s[6]=='g'&&s[7]=='.'&&s[8]>='0'&&s[8]<='5')section=3+s[8]-'0';else section=9;
        }else {char *v=s;while(*v&&*v!='=')v++;if(!*v||section<0)return 0;*v++=0;s=trim(s);v=trim(v);u32 dummy=0;if(!field(out,section,s,v,section<9?&seen[section]:&dummy))return 0;}
    }
    if(!(seen[0]&1)||out->version!=1)return 0;
    for(i=0;i<SLOTS;i++){Reading *r=&out->reading[i];for(u32 k=0;k<4;k++){if(!(seen[i+3]&(1u<<(6+k))))r->mode[k]=r->file[k][0]?1:0;if(r->mode[k]==1&&!r->file[k][0])return 0;}if(r->enabled&&(!r->file[0][0]||r->mode[0]!=1))return 0;}
    return 1;
}
static int append(char *dst,u32 cap,u32 *n,const char *s){u32 k=slen(s);if(*n+k>=cap)return 0;memcpy(dst+*n,s,k+1);*n+=k;return 1;}
static int digits(char *dst,u32 cap,u32 *n,u32 value){char tmp[11];u32 i=0;do{u32 q=0,r=value;while(r>=10){/* replaced below by constant division in compiler */q=value/10;r=value-q*10;break;}tmp[i++]=(char)('0'+r);value=q;}while(value);while(i){char x[2]={tmp[--i],0};if(!append(dst,cap,n,x))return 0;}return 1;}
u32 serialize(const Config *c,char *dst,u32 cap){u32 n=0;dst[0]=0;
    if(!append(dst,cap,&n,"[meta]\nversion=1\nreading_revision=")||!digits(dst,cap,&n,c->revision)||!append(dst,cap,&n,"\n\n[screens]\nsleep=")||!append(dst,cap,&n,c->screen[0])||!append(dst,cap,&n,"\npoweroff=")||!append(dst,cap,&n,c->screen[1])||!append(dst,cap,&n,"\n\n[ui]\nfile=")||!append(dst,cap,&n,c->ui))return 0;
    const char *names[4]={"regular","bold","italic","bold_italic"};
    for(u32 i=0;i<SLOTS;i++){const Reading *r=&c->reading[i];if(!append(dst,cap,&n,"\n\n[reading.")||!digits(dst,cap,&n,i)||!append(dst,cap,&n,"]\nenabled=")||!digits(dst,cap,&n,r->enabled)||!append(dst,cap,&n,"\nlabel=")||!append(dst,cap,&n,r->label))return 0;
        for(u32 k=0;k<4;k++)if(!append(dst,cap,&n,"\n")||!append(dst,cap,&n,names[k])||!append(dst,cap,&n,"=")||!append(dst,cap,&n,r->file[k])||!append(dst,cap,&n,"\n")||!append(dst,cap,&n,names[k])||!append(dst,cap,&n,"_mode=")||!digits(dst,cap,&n,r->mode[k]))return 0;
    }return append(dst,cap,&n,"\n")?n:0;
}
