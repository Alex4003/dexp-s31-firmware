/* R12 experimental virtual library. Files are never moved or rewritten. */
#define CAT_MAX 16384
#define CAT_POOL (8u*1024*1024)
#define CAT_HASH 131072
#define CAT_TAGS 16
#define CAT_ID 0x6a50
#define CAT_MAGIC 0x31425443
typedef struct {U32 path,title,authors,na,genres,ng,flags,reserved;} CatBook;
typedef struct {CatBook*b;U8*p;U32*hash;U32 n,cap,used,space,gen,slot,drive,skipped,warning;} CatModel;
typedef struct {U32 off,n,value,count,type;} CatRow;
typedef struct {void*d;U32 length,entries;} CatDir;
typedef struct {
    /* Reserve native list scratch fields (+24 selection, +26 previous, etc.).
       Keep all catalogue data outside that region. */
    U8 pad[0x80];U32 cursor,lastkey,presses;
    U32 kind,count,error,depth;CatRow*rows;U16 title[160],prefix[PATH];
    CatModel*building;CatDir dirs[32];U32 level,volume,timer,ticks;U16 path[PATH];
} CatView;
static CatModel*cat_model;
static void*cat_root;
static volatile U32 catalog_dirty;
static int catalog_key(void*,U32,U32);
static int catalog_paint(void*);
static int catalog_tick(void*,U32,U32);
static void*catalog_view(void*,U32,U32,const U16*);
static CatView*cat_ctx(void*w){return (CatView*)GET(w,0x18);}
static U32 cat_fold(U32 x){if(x>='A'&&x<='Z')return x+32;if(x>=0x410&&x<=0x42f)return x+32;return x==0x401?0x451:x;}
static int cat_cmp(const U16*a,U32 an,const U16*b,U32 bn){
    U32 n=an<bn?an:bn;for(U32 i=0;i<n;i++){U32 x=cat_fold(a[i]),y=cat_fold(b[i]);if(x!=y)return x<y?-1:1;}return an<bn?-1:an>bn;
}
static const U16*cat_str(CatModel*m,U32 off){return (const U16*)(m->p+off);}
static void cat_free(CatModel*m){if(!m)return;if(m->b)FREE(m->b);if(m->p)FREE(m->p);if(m->hash)FREE(m->hash);FREE(m);}
static CatModel*cat_new(void){CatModel*m=ALLOC(sizeof(*m));if(!m)return 0;zero(m,sizeof(*m));m->used=4;return m;}
static U32 cat_reserve(CatModel*m,U32 bytes){
    bytes=(bytes+3)&~3u;if(bytes>CAT_POOL-m->used)return 0;
    if(m->used+bytes>m->space){U32 n=m->space?m->space:65536;while(n<m->used+bytes)n*=2;
        U8*p=ALLOC(n);if(!p)return 0;if(m->p){memcpy(p,m->p,m->used);FREE(m->p);}else zero(p,4);m->p=p;m->space=n;}
    U32 off=m->used;m->used+=bytes;zero(m->p+off,bytes);return off;
}
static U32 cat_put(CatModel*m,const U16*s,int normalized){
    U16 temp[PATH];U32 n=0,space=0;
    for(U32 i=0;s[i];i++){U32 c=s[i];if(normalized&&(c<=32||c==0xa0)){space=n!=0;continue;}
        if(space&&n<PATH-1)temp[n++]=' ';space=0;if(n==PATH-1)break;temp[n++]=c;}
    temp[n]=0;if(!n)return 0;
    U32 h=2166136261u;for(U32 i=0;i<n;i++)h=(h^(normalized?cat_fold(temp[i]):temp[i]))*16777619u;
    h=(h^(normalized?1:0))*16777619u;U32 bucket=h&(CAT_HASH-1);
    if(!m->hash){m->hash=ALLOC(CAT_HASH*4);if(!m->hash)return 0;F(cat_memclear,void(*)(void*,U32))(m->hash,CAT_HASH*4);}
    for(U32 i=0;i<CAT_HASH;i++,bucket=(bucket+1)&(CAT_HASH-1)){
        U32 value=m->hash[bucket];if(!value){U32 off=cat_reserve(m,(n+1)*2);if(!off)return 0;memcpy(m->p+off,temp,(n+1)*2);m->hash[bucket]=off|(normalized?0x80000000u:0);return off;}
        if((value>>31)==(U32)(normalized!=0)){U32 off=value&0x7fffffffu;const U16*t=cat_str(m,off);if(normalized?cat_cmp(t,len(t),temp,n)==0:(len(t)==n&&cat_cmp(t,n,temp,n)==0)){
            /* Case is significant for paths and titles. */
            U32 same=1;if(!normalized)for(U32 k=0;k<n;k++)if(t[k]!=temp[k])same=0;if(same)return off;}}
    }return 0;
}
typedef struct {U16 title[160],authors[CAT_TAGS][96],genres[CAT_TAGS][64];U32 na,ng,warning;} CatMeta;
static void cat_text(U16*out,U32 capacity,const U16*s,U32 n){U32 k=0,space=0;for(U32 i=0;i<n;i++){U32 c=s[i];if(c<=32||c==0xa0){space=k!=0;continue;}if(space&&k+1<capacity)out[k++]=' ';space=0;if(k+1<capacity)out[k++]=c;}out[k]=0;}
static int cat_ascii(const U16*s,const char*t){while(*s&&*t)if(*s++!=(U8)*t++)return 0;return !*s&&!*t;}
static U32 cat_entity(const U16*s,U32 n,U32*used){
    *used=0;U16 name[12];U32 i=0;while(i<n&&i<11&&s[i]!=';'){name[i]=s[i];i++;}if(i==n||i==11||s[i]!=';')return '&';name[i]=0;U32 c=0;
    if(cat_ascii(name,"amp"))c='&';else if(cat_ascii(name,"lt"))c='<';else if(cat_ascii(name,"gt"))c='>';else if(cat_ascii(name,"quot"))c='"';else if(cat_ascii(name,"apos"))c='\'';
    else if(name[0]=='#'){U32 base=10,k=1;if(name[k]=='x'||name[k]=='X'){base=16;k++;}for(;k<i;k++){U32 x=name[k];if(x>='0'&&x<='9')x-='0';else if(base==16&&(x|32)>='a'&&(x|32)<='f')x=(x|32)-'a'+10;else return '&';if(c>0x10ffff/base)return '&';c=c*base+x;}if(c>0x10ffff||!c||(c>=0xd800&&c<=0xdfff))c=0xfffd;}
    if(c){*used=i+1;return c;}return '&';
}
static U32 cat_unescape(U16*out,U32 capacity,const U16*s,U32 n){U32 k=0;for(U32 i=0;i<n&&k+1<capacity;i++){
    U32 c=s[i];if(c=='&'){U32 used;c=cat_entity(s+i+1,n-i-1,&used);i+=used;}if(c>65535){if(k+2>=capacity)break;out[k++]=0xd800+((c-0x10000)>>10);c=0xdc00+((c-0x10000)&1023);}out[k++]=c;}out[k]=0;return k;}
/* No DTD/external entity evaluation. Namespace prefixes are discarded. */
static void cat_xml(CatMeta*m,const U16*s,U32 n,int card){
    U16 stack[32][32],author[96],part[240],text[240];U32 depth=0,ti=0,ad=0;author[0]=0;
    for(U32 pos=0;pos<n;){
        if(s[pos]!='<'){U32 start=pos;while(pos<n&&s[pos]!='<')pos++;if(depth&&(card||ti)){
            U32 got=cat_unescape(part,240,s+start,pos-start);cat_text(text,240,part,got);U16*tag=stack[depth-1];
            if(cat_ascii(tag,card?"title":"book-title")&&depth==(card?3:ti+1)&&text[0]){cat_text(m->title,160,text,len(text));}
            else if(card&&depth==3&&cat_ascii(tag,"author")&&text[0]&&!m->na){cat_text(m->authors[m->na++],96,text,len(text));}
            else if(!card&&depth==ti+1&&cat_ascii(tag,"genre")&&text[0]){if(m->ng<CAT_TAGS)cat_text(m->genres[m->ng++],64,text,len(text));else m->warning=1;}
            else if(ad&&depth==ad+1&&text[0]&&(cat_ascii(tag,"first-name")||cat_ascii(tag,"middle-name")||cat_ascii(tag,"last-name")||cat_ascii(tag,"nickname"))){
                U32 k=len(author);if(k&&k<94)author[k++]=' ';for(U32 j=0;text[j]&&k<95;j++)author[k++]=text[j];author[k]=0;}
        }continue;}
        if(pos+3<n&&s[pos+1]=='!'&&s[pos+2]=='-'&&s[pos+3]=='-'){pos+=4;while(pos+2<n&&!(s[pos]=='-'&&s[pos+1]=='-'&&s[pos+2]=='>'))pos++;pos+=pos+2<n?3:0;continue;}
        if(pos+1<n&&(s[pos+1]=='?'||s[pos+1]=='!')){while(pos<n&&s[pos]!='>')pos++;if(pos<n)pos++;continue;}
        U32 closing=pos+1<n&&s[pos+1]=='/';pos+=closing?2:1;U16 tag[32];U32 k=0;
        while(pos<n&&s[pos]>32&&s[pos]!='>'&&s[pos]!='/'){if(s[pos]==':')k=0;else if(k<31)tag[k++]=s[pos];pos++;}tag[k]=0;
        U32 quote=0,last=0;while(pos<n){U32 c=s[pos++];if(quote){if(c==quote)quote=0;}else if(c=='\''||c=='"')quote=c;else if(c=='>')break;last=c;}
        /* A partial end tag at a read boundary cannot finish title-info. */
        if(quote||s[pos-1]!='>')break;
        if(closing){if(!depth||!cat_ascii(tag,"")){if(!depth||cat_cmp(stack[depth-1],len(stack[depth-1]),tag,len(tag))) {m->warning=1;return;}}
            if(ad==depth){if(author[0]){if(m->na<CAT_TAGS)copy(m->authors[m->na++],author);else m->warning=1;}ad=0;}
            if(ti==depth)return;if(depth)depth--;continue;}
        if(depth==32){m->warning=1;return;}copy(stack[depth++],tag);
        if(!card&&depth==3&&cat_ascii(stack[0],"FictionBook")&&cat_ascii(stack[1],"description")&&cat_ascii(tag,"title-info"))ti=depth;
        if(!card&&ti&&depth==ti+1&&cat_ascii(tag,"author")){ad=depth;author[0]=0;}
        if(last=='/'){if(ad==depth)ad=0;if(ti==depth)return;depth--;}
    }m->warning=1;
}
/* Generated from the Windows-1251 mapping; undefined byte 0x98 -> U+FFFD. */
static const U16 cat_cp1251[128]={
0x402,0x403,0x201a,0x453,0x201e,0x2026,0x2020,0x2021,0x20ac,0x2030,0x409,0x2039,0x40a,0x40c,0x40b,0x40f,
0x452,0x2018,0x2019,0x201c,0x201d,0x2022,0x2013,0x2014,0xfffd,0x2122,0x459,0x203a,0x45a,0x45c,0x45b,0x45f,
0xa0,0x40e,0x45e,0x408,0xa4,0x490,0xa6,0xa7,0x401,0xa9,0x404,0xab,0xac,0xad,0xae,0x407,
0xb0,0xb1,0x406,0x456,0x491,0xb5,0xb6,0xb7,0x451,0x2116,0x454,0xbb,0x458,0x405,0x455,0x457,
0x410,0x411,0x412,0x413,0x414,0x415,0x416,0x417,0x418,0x419,0x41a,0x41b,0x41c,0x41d,0x41e,0x41f,
0x420,0x421,0x422,0x423,0x424,0x425,0x426,0x427,0x428,0x429,0x42a,0x42b,0x42c,0x42d,0x42e,0x42f,
0x430,0x431,0x432,0x433,0x434,0x435,0x436,0x437,0x438,0x439,0x43a,0x43b,0x43c,0x43d,0x43e,0x43f,
0x440,0x441,0x442,0x443,0x444,0x445,0x446,0x447,0x448,0x449,0x44a,0x44b,0x44c,0x44d,0x44e,0x44f};
static void cat_decode_meta(CatMeta*m,const U8*b,U32 n,int card,int probe){
    U16*s=ALLOC((n+1)*2);if(!s){m->warning=1;return;}U32 k=0,mode=0,pos=0;
    if(n>=2&&b[0]==255&&b[1]==254){mode=2;pos=2;}else if(n>=2&&b[0]==254&&b[1]==255){mode=3;pos=2;}
    else {for(U32 i=0;i+3<n&&i<200;i++){if(b[i]=='>'||b[i]=='\n')break;if(b[i]=='1'&&b[i+1]=='2'&&b[i+2]=='5'&&b[i+3]=='1')mode=1;}if(n>=3&&b[0]==239&&b[1]==187&&b[2]==191)pos=3;}
    while(pos<n){U32 c=b[pos++];if(mode>=2){if(pos==n)break;U32 d=b[pos++];c=mode==2?c|(d<<8):(c<<8)|d;}
        else if(mode==1)c=c<128?c:cat_cp1251[c-128];
        else if(c>=128){U32 more=c>=0xc2&&c<=0xdf?1:c>=0xe0&&c<=0xef?2:c>=0xf0&&c<=0xf4?3:0,min=more==1?0x80:more==2?0x800:0x10000;
            if(!more){c=0xfffd;m->warning=1;}else {c&=(1u<<(6-more))-1;U32 good=1;for(U32 j=0;j<more;j++){if(pos>=n||(b[pos]&0xc0)!=0x80){good=0;break;}c=(c<<6)|(b[pos++]&63);}if(!good&&pos==n&&probe)break;if(!good||c<min||c>0x10ffff||(c>=0xd800&&c<=0xdfff)){c=0xfffd;m->warning=1;}}}
        if(c>65535){s[k++]=0xd800+((c-0x10000)>>10);c=0xdc00+((c-0x10000)&1023);}s[k++]=c;}
    s[k]=0;cat_xml(m,s,k,card);FREE(s);
}
static void cat_read_meta(const U16*path,CatMeta*m,int card){
    void*f=F(open,void*(*)(const U16*,const char*))(path,"rb");if(!f)return;
    U32 limit=card?32768:4096,n=0;U8*b=ALLOC(limit);
    if(!b)goto error;
    for(;;){
        while(n<limit){
            U32 got=F(read,U32(*)(void*,U32,U32,void*))(b+n,1,limit-n,f);
            if(got>limit-n)goto error;
            if(!got)break;
            n+=got;
        }
        int probe=limit==4096&&n==limit;
        cat_decode_meta(m,b,n,card,probe);
        if(!probe||!m->warning)break;
        /* Keep the same handle. Replay from byte zero so encoding, XML,
           and any split multibyte character are decoded together. */
        zero(m,sizeof(*m));limit=131072;U8*full=ALLOC(limit);
        if(!full)goto error;
        memcpy(full,b,n);FREE(b);b=full;
    }
    goto done;
error:
    m->warning=1;
done:
    if(b)FREE(b);F(close,int(*)(void*))(f);
}
static const U16*cat_genre(const U16*s){
    static const char*keys[]={"sf","sf_space","sf_fantasy","sf_history","sf_horror","sf_detective","sf_action","sf_cyberpunk","sf_humor","detective","det_classic","det_police","det_action","det_thriller","adventure","adv_history","adv_maritime","love","love_contemporary","prose","prose_classic","prose_contemporary","prose_rus_classic","prose_history","children","child_tale","child_prose","child_verse","poetry","science","sci_history","sci_philosophy","sci_psychology","sci_tech","religion","humor","nonf_biography",
        "adv_geo",
        "antique_east",
        "antique_european",
        "child_sf",
        "det_espionage",
        "dystopian",
        "foreign_children",
        "foreign_prose",
        "foreign_sf",
        "foreign_fantasy",
        "foreign_detective",
        "foreign_love",
        "foreign_adventure",
        "foreign_classic",
        "foreign_poetry",
        "foreign_business",
        "foreign_psychology",
        "foreign_publicism",
        "antique",
        "antique_ant",
        "antique_russian",
        "antique_myths",
        "adv_western",
        "adv_indian",
        "adv_animal",
        "child_adv",
        "child_det",
        "child_education",
        "child_fantasy",
        "child_classical",
        "det_history",
        "det_irony",
        "det_crime",
        "det_political",
        "det_maniac",
        "det_hard",
        "det_su",
        "thriller",
        "sf_social",
        "sf_heroic",
        "sf_epic",
        "sf_fantasy_city",
        "sf_postapocalyptic",
        "sf_mystic",
        "sf_space_opera",
        "sf_litrpg",
        "sf_stimpank",
        "sf_popadan",
        "sf_romance",
        "sf_fantasy_irony",
        "sf_science",
        "sf_etc",
        "fantasy_fight",
        "fantasy_epic",
        "fantasy_heroic",
        "fantasy_city",
        "fantasy_humor",
        "fantasy_dark",
        "fantasy_love",
        "prose_military",
        "prose_su_classics",
        "prose_counter",
        "prose_rus",
        "prose_absurd",
        "prose_magic",
        "love_history",
        "love_detective",
        "love_short",
        "love_erotica",
        "love_sf",
        "love_fantasy",
        "dramaturgy",
        "sci_popular",
        "sci_medicine",
        "sci_phys",
        "sci_math",
        "sci_biology",
        "sci_chem",
        "sci_politics",
        "sci_culture",
        "sci_religion",
        "sci_linguistic",
        "sci_juris",
        "sci_business",
        "nonfiction",
        "nonf_publicism",
        "nonf_criticism",
        "nonf_military",
        "religion_rel",
        "religion_esoterics",
        "religion_self",
        "humor_anecdote",
        "humor_prose",
        "humor_verse",
        "home_cooking",
        "home_health",
        "home_sport",
        "home_pets",
        "home_garden",
        "home_children",
        "home_diy",
        "home_crafts",
        "home_entertain",
        "home",
        "reference",
        "ref_dict",
        "ref_encyc",
        "ref_guide",
        "ref_ref",
        "computers",
        "comp_programming",
        "comp_os",
        "comp_www",
        "comp_db",
        "comp_hard",
        "comp_soft",
        "unrecognised",
        "accounting",
        "aphorism_quote",
        "architecture_book",
        "auto_regulations",
        "banking",
        "beginning_authors",
        "cinema_theatre",
        "city_fantasy",
        "comp_osnet",
        "design",
        "dragon_fantasy",
        "economics",
        "essays",
        "foreign_action",
        "foreign_antique",
        "foreign_comp",
        "foreign_contemporary",
        "foreign_contemporary_lit",
        "foreign_desc",
        "foreign_dramaturgy",
        "foreign_edu",
        "foreign_home",
        "foreign_humor",
        "foreign_language",
        "foreign_novel",
        "foreign_other",
        "foreign_religion",
        "geo_guides",
        "geography_book",
        "global_economy",
        "historical_fantasy",
        "home_sex",
        "humor_fantasy",
        "industries",
        "job_hunting",
        "literature_18",
        "literature_19",
        "literature_20",
        "magician_book",
        "management",
        "marketing",
        "military_special",
        "music_dancing",
        "narrative",
        "newspapers",
        "org_behavior",
        "paper_work",
        "pedagogy_book",
        "periodic",
        "personal_finance",
        "popadanec",
        "popular_business",
        "psy_alassic",
        "psy_childs",
        "psy_generic",
        "psy_personal",
        "psy_sex_and_family",
        "psy_social",
        "psy_theraphy",
        "real_estate",
        "russian_contemporary",
        "russian_fantasy",
        "short_story",
        "sketch",
        "small_business",
        "sociology_book",
        "stock",
        "upbringing_book",
        "vampire_book",
        "visual_arts"};
    static const U16*names[]={u"Фантастика",u"Космическая фантастика",u"Фэнтези",u"Альтернативная история",u"Ужасы",u"Фантастический детектив",u"Боевая фантастика",u"Киберпанк",u"Юмористическая фантастика",u"Детектив",u"Классический детектив",u"Полицейский детектив",u"Боевик",u"Триллер",u"Приключения",u"Исторические приключения",u"Морские приключения",u"Любовный роман",u"Современный любовный роман",u"Проза",u"Классическая проза",u"Современная проза",u"Русская классика",u"Историческая проза",u"Детская литература",u"Сказки",u"Детская проза",u"Детские стихи",u"Поэзия",u"Наука",u"История",u"Философия",u"Психология",u"Техника",u"Религия",u"Юмор",u"Биографии",
        u"География и путешествия",
        u"Древневосточная литература",
        u"Старинная европейская литература",
        u"Детская фантастика",
        u"Шпионский детектив",
        u"Антиутопия",
        u"Зарубежная детская литература",
        u"Зарубежная проза",
        u"Зарубежная фантастика",
        u"Зарубежное фэнтези",
        u"Зарубежные детективы",
        u"Зарубежные любовные романы",
        u"Зарубежные приключения",
        u"Зарубежная классика",
        u"Зарубежная поэзия",
        u"Зарубежная деловая литература",
        u"Зарубежная психология",
        u"Зарубежная публицистика",
        u"Старинная литература",
        u"Античная литература",
        u"Древнерусская литература",
        u"Мифы и легенды",
        u"Вестерн",
        u"Индейцы",
        u"Природа и животные",
        u"Детские приключения",
        u"Детские детективы",
        u"Детская познавательная литература",
        u"Детское фэнтези",
        u"Детская классика",
        u"Исторический детектив",
        u"Иронический детектив",
        u"Криминальный детектив",
        u"Политический детектив",
        u"Маньяки",
        u"Крутой детектив",
        u"Советский детектив",
        u"Триллер",
        u"Социальная фантастика",
        u"Героическая фантастика",
        u"Эпическая фантастика",
        u"Городское фэнтези",
        u"Постапокалипсис",
        u"Мистика",
        u"Космическая опера",
        u"ЛитРПГ",
        u"Стимпанк",
        u"Попаданцы",
        u"Романтическая фантастика",
        u"Юмористическое фэнтези",
        u"Научная фантастика",
        u"Прочая фантастика",
        u"Боевое фэнтези",
        u"Эпическое фэнтези",
        u"Героическое фэнтези",
        u"Городское фэнтези",
        u"Юмористическое фэнтези",
        u"Тёмное фэнтези",
        u"Любовное фэнтези",
        u"Военная проза",
        u"Советская классика",
        u"Контркультура",
        u"Современная русская проза",
        u"Абсурдистская проза",
        u"Магический реализм",
        u"Исторический любовный роман",
        u"Любовный детектив",
        u"Короткий любовный роман",
        u"Эротика",
        u"Любовная фантастика",
        u"Любовное фэнтези",
        u"Драматургия",
        u"Научно-популярная литература",
        u"Медицина",
        u"Физика",
        u"Математика",
        u"Биология",
        u"Химия",
        u"Политология",
        u"Культурология",
        u"Религиоведение",
        u"Языкознание",
        u"Юриспруденция",
        u"Деловая литература",
        u"Документальная литература",
        u"Публицистика",
        u"Критика",
        u"Военная документалистика",
        u"Религиозные тексты",
        u"Эзотерика",
        u"Самосовершенствование",
        u"Анекдоты",
        u"Юмористическая проза",
        u"Юмористические стихи",
        u"Кулинария",
        u"Здоровье",
        u"Спорт",
        u"Домашние животные",
        u"Сад и огород",
        u"Воспитание детей",
        u"Сделай сам",
        u"Рукоделие",
        u"Развлечения",
        u"Дом и семья",
        u"Справочная литература",
        u"Словари",
        u"Энциклопедии",
        u"Руководства",
        u"Справочники",
        u"Компьютеры",
        u"Программирование",
        u"Операционные системы",
        u"Интернет",
        u"Базы данных",
        u"Компьютерное оборудование",
        u"Программы",
        u"Неизвестный жанр",
        u"Бухгалтерский учёт",
        u"Афоризмы и цитаты",
        u"Архитектура",
        u"Правила дорожного движения",
        u"Банковское дело",
        u"Начинающие авторы",
        u"Кино и театр",
        u"Городское фэнтези",
        u"Операционные системы и сети",
        u"Дизайн",
        u"Фэнтези о драконах",
        u"Экономика",
        u"Эссе",
        u"Зарубежные боевики",
        u"Зарубежная старинная литература",
        u"Зарубежные книги о компьютерах",
        u"Современная зарубежная проза",
        u"Современная зарубежная литература",
        u"Зарубежные справочники",
        u"Зарубежная драматургия",
        u"Зарубежная учебная литература",
        u"Зарубежные книги о доме и семье",
        u"Зарубежный юмор",
        u"Иностранные языки",
        u"Зарубежные романы",
        u"Прочая зарубежная литература",
        u"Зарубежная религиозная литература",
        u"Путеводители",
        u"География",
        u"Мировая экономика",
        u"Историческое фэнтези",
        u"Интимные отношения",
        u"Юмористическое фэнтези",
        u"Отрасли экономики",
        u"Поиск работы",
        u"Литература XVIII века",
        u"Литература XIX века",
        u"Литература XX века",
        u"Книги о волшебниках",
        u"Управление",
        u"Маркетинг",
        u"Военное дело",
        u"Музыка и танцы",
        u"Повести",
        u"Газеты",
        u"Организационное поведение",
        u"Делопроизводство",
        u"Педагогика",
        u"Периодика",
        u"Личные финансы",
        u"Попаданцы",
        u"О бизнесе популярно",
        u"Классики психологии",
        u"Детская психология",
        u"Общая психология",
        u"Личностный рост",
        u"Семейная психология",
        u"Социальная психология",
        u"Психотерапия",
        u"Недвижимость",
        u"Современная русская литература",
        u"Русское фэнтези",
        u"Рассказы",
        u"Очерки",
        u"Малый бизнес",
        u"Социология",
        u"Фондовый рынок",
        u"Воспитание детей",
        u"Книги о вампирах",
        u"Изобразительное искусство"};
    _Static_assert(sizeof(keys)==sizeof(names),"genre table mismatch");
    for(U32 i=0;i<sizeof(keys)/sizeof(*keys);i++){const U16*p=s;const char*t=keys[i];while(*p&&*t&&cat_fold(*p)==(U8)*t){p++;t++;}if(!*p&&!*t)return names[i];}return s;
}
static const U16*cat_base(const U16*p){const U16*b=p;while(*p){if(*p++=='\\')b=p;}return b;}
static int cat_ext(const U16*p,const U16*ext){U32 n=len(p),k=len(ext);return n>=k&&cat_cmp(p+n-k,k,ext,k)==0;}
static int cat_supported(const U16*p){static const U16*ext[]={u".fb2",u".epub",u".pdf",u".txt",u".rtf",u".html",u".htm",u".mobi",u".prc",u".pdb",u".chm",u".djvu",u".djv",u".doc"};for(U32 i=0;i<sizeof(ext)/sizeof(*ext);i++)if(cat_ext(p,ext[i]))return 1;return 0;}
static void*cat_book(const U16*path){
    void*b=0;F(book_new,int(*)(void**))(&b);if(!b)return 0;const U16*name=cat_base(path);U16 dir[PATH];U32 n=name-path;for(U32 i=0;i<n;i++)dir[i]=path[i];dir[n]=0;
    if(!F(book_name,int(*)(void*,const U16*))(b,name)||!F(book_dir,int(*)(void*,const U16*))(b,dir)){F(book_free,int(*)(void*))(b);return 0;}return b;
}
static int cat_add(CatModel*m,const U16*path){
    if(m->n==CAT_MAX)return 0;
    if(m->n==m->cap){U32 cap=m->cap?m->cap*2:128;CatBook*b=ALLOC(cap*sizeof(*b));if(!b)return 0;if(m->b){memcpy(b,m->b,m->n*sizeof(*b));FREE(m->b);}m->b=b;m->cap=cap;}
    CatMeta*meta=ALLOC(sizeof(*meta));if(!meta)return 0;zero(meta,sizeof(*meta));
    if(cat_ext(path,u".fb2"))cat_read_meta(path,meta,0);
    if(!meta->title[0]||!meta->na){void*b=cat_book(path);if(b){U16*info=F(book_info_path,U16*(*)(void*))(b);if(info){CatMeta*card=ALLOC(sizeof(*card));if(card){zero(card,sizeof(*card));cat_read_meta(info,card,1);if(!meta->title[0])copy(meta->title,card->title);if(!meta->na&&card->na){copy(meta->authors[0],card->authors[0]);meta->na=1;}FREE(card);}FREE(info);}F(book_free,int(*)(void*))(b);}}
    if(!meta->title[0])cat_text(meta->title,160,cat_base(path),len(cat_base(path)));
    CatBook b;zero(&b,sizeof(b));b.path=cat_put(m,path,0);b.title=cat_put(m,meta->title,0);b.flags=meta->warning;
    U32 a[CAT_TAGS],g[CAT_TAGS],ok=b.path&&b.title;
    for(U32 mode=0;mode<2;mode++){U32 count=mode?meta->ng:meta->na,*out=mode?g:a,k=0;
        for(U32 i=0;i<count;i++){U32 off=cat_put(m,mode?cat_genre(meta->genres[i]):meta->authors[i],1);if(!off){ok=0;break;}U32 duplicate=0;for(U32 j=0;j<k;j++)if(out[j]==off)duplicate=1;if(!duplicate)out[k++]=off;}
        if(k){U32 off=cat_reserve(m,k*4);if(!off)ok=0;else memcpy(m->p+off,out,k*4);if(mode){b.genres=off;b.ng=k;}else {b.authors=off;b.na=k;}}}
    FREE(meta);if(!ok)return 0;m->b[m->n++]=b;if(b.flags)m->warning++;return 1;
}
static U32 cat_sum(U32 h,const void*p,U32 n){const U8*b=p;while(n--)h=(h^*b++)*16777619u;return h;}
typedef struct {U32 magic,version,gen,count,bytes,checksum,record,skipped;} CatHeader;
static void cat_cache_path(U16*p,U32 drive,U32 slot){copy(p,u"D:\\.dexp-library\\CAT0.BIN");p[0]='D'+drive;p[20]='0'+slot;}
static int cat_string_valid(CatModel*m,U32 off,U32 max){if(off<4||off&1||off>=m->used)return 0;for(U32 i=0;i<max&&off+i*2+1<m->used;i++)if(!*(U16*)(m->p+off+i*2))return i!=0;return 0;}
static int cat_valid(CatModel*m){
    for(U32 i=0;i<m->n;i++){CatBook*b=m->b+i;if(!cat_string_valid(m,b->path,PATH)||!cat_string_valid(m,b->title,160)||b->reserved||b->flags>1)return 0;
        const U16*p=cat_str(m,b->path);if((p[0]!='D'&&p[0]!='E')||p[1]!=':'||p[2]!='\\')return 0;
        for(U32 k=0;k<2;k++){U32 n=k?b->ng:b->na,off=k?b->genres:b->authors;if(n>CAT_TAGS||(!n&&off)||(n&&(off<4||off&3||off>m->used||n>(m->used-off)/4)))return 0;
            for(U32 j=0;j<n;j++)if(!cat_string_valid(m,((U32*)(m->p+off))[j],k?64:96))return 0;}}
    return 1;
}
static CatModel*cat_load_one(U32 drive,U32 slot){
    U16 path[40];cat_cache_path(path,drive,slot);void*f=F(open,void*(*)(const U16*,const char*))(path,"rb");if(!f)return 0;CatHeader h;CatModel*m=0;U32 ok=0;
    if(F(read,U32(*)(void*,U32,U32,void*))(&h,1,sizeof(h),f)==sizeof(h)&&h.magic==CAT_MAGIC&&h.version==1&&h.record==sizeof(CatBook)&&h.count<=CAT_MAX&&h.bytes>=4&&h.bytes<=CAT_POOL&&!(h.bytes&3)){
        m=cat_new();if(m){m->n=h.count;m->cap=h.count;m->used=h.bytes;m->space=h.bytes;m->gen=h.gen;m->slot=slot;m->drive=drive;m->skipped=h.skipped;m->b=ALLOC(h.count*sizeof(CatBook)+4);m->p=ALLOC(h.bytes);
            if(m->b&&m->p){U32 a=h.count*sizeof(CatBook),b=h.bytes;ok=F(read,U32(*)(void*,U32,U32,void*))(m->b,1,a,f)==a&&F(read,U32(*)(void*,U32,U32,void*))(m->p,1,b,f)==b;
                U8 tail;if(F(read,U32(*)(void*,U32,U32,void*))(&tail,1,1,f))ok=0;
                if(ok)ok=h.checksum==cat_sum(cat_sum(2166136261u,m->b,a),m->p,b)&&cat_valid(m);}}
    }if(F(close,int(*)(void*))(f))ok=0;if(!ok){cat_free(m);return 0;}for(U32 i=0;i<m->n;i++)if(m->b[i].flags)m->warning++;return m;
}
static CatModel*cat_load(void){CatModel*best=0;for(U32 d=0;d<2;d++)for(U32 s=0;s<2;s++){CatModel*m=cat_load_one(d,s);if(m){if(!best||(int)(m->gen-best->gen)>0){cat_free(best);best=m;}else cat_free(m);}}return best;}
static int cat_save(CatModel*m,CatModel*previous){
    if(!m->p&&!cat_reserve(m,0))return 0;
    U32 gen=previous?previous->gen+1:1,slot=previous?1-previous->slot:0;
    for(U32 attempt=0;attempt<2;attempt++){U32 drive=previous?(previous->drive^attempt):attempt;U16 folder[40],path[40];copy(folder,u"D:\\.dexp-library");folder[0]='D'+drive;
        void*d=F(opendir,void*(*)(const U16*))(folder);if(!d){F(mkdir,int(*)(const U16*))(folder);d=F(opendir,void*(*)(const U16*))(folder);}if(!d)continue;F(closedir,int(*)(void*))(d);
        U8 attr[20];zero(attr,20);if(!F(attr_get,int(*)(const U16*,void*,U32))(folder,attr,1)){attr[1]=1;F(attr_set,int(*)(const U16*,const void*,U32))(folder,attr,1);}
        cat_cache_path(path,drive,slot);void*f=F(open,void*(*)(const U16*,const char*))(path,"wb");if(!f)continue;
        CatHeader h={0,1,gen,m->n,m->used,0,sizeof(CatBook),m->skipped};U32 a=m->n*sizeof(CatBook),b=m->used;h.checksum=cat_sum(cat_sum(2166136261u,m->b,a),m->p,b);
        U32 ok=F(write,U32(*)(const void*,U32,U32,void*))(&h,1,sizeof(h),f)==sizeof(h);
        if(ok)ok=F(write,U32(*)(const void*,U32,U32,void*))(m->b,1,a,f)==a&&F(write,U32(*)(const void*,U32,U32,void*))(m->p,1,b,f)==b;
        if(ok&&F(seek,int(*)(void*,int,int))(f,0,0)==0){h.magic=CAT_MAGIC;ok=F(write,U32(*)(const void*,U32,U32,void*))(&h,1,sizeof(h),f)==sizeof(h);}else ok=0;
        if(F(close,int(*)(void*))(f))ok=0;
        if(ok){CatModel*check=cat_load_one(drive,slot);ok=check&&check->gen==gen&&check->n==m->n&&check->used==m->used;cat_free(check);}
        if(ok){m->gen=gen;m->slot=slot;m->drive=drive;return 1;}
    }return 0;
}
static int cat_row_cmp(const CatRow*a,const CatRow*b){if(a->type!=b->type)return a->type>b->type?-1:1;return cat_cmp(cat_str(cat_model,a->off),a->n,cat_str(cat_model,b->off),b->n);}
static void cat_sift(CatRow*r,U32 root,U32 n){for(;;){U32 child=root*2+1;if(child>=n)return;if(child+1<n&&cat_row_cmp(r+child,r+child+1)<0)child++;if(cat_row_cmp(r+root,r+child)>=0)return;CatRow t=r[root];r[root]=r[child];r[child]=t;root=child;}}
static void cat_sort(CatRow*r,U32 n){for(U32 i=n/2;i;i--)cat_sift(r,i-1,n);for(U32 i=n;i>1;){CatRow t=r[0];r[0]=r[--i];r[i]=t;cat_sift(r,0,i);}}
static int cat_rows(CatView*v,U32 filter){
    CatModel*m=cat_model;if(!m)return 1;U32 capacity=m->n;
    if(v->kind==2||v->kind==3){capacity=0;for(U32 i=0;i<m->n;i++){U32 n=v->kind==2?m->b[i].na:m->b[i].ng;capacity+=n?n:1;}}
    if(!capacity)return 1;v->rows=ALLOC(capacity*sizeof(CatRow));if(!v->rows)return 0;
    /* A pool offset identifies an interned label, including zero for an
       absent tag. Collisions and allocation failure use the sorted merge. */
    CatRow**hot=0;
    if((v->kind==2||v->kind==3)&&capacity>=32){
        hot=ALLOC(1024*sizeof(*hot));
        if(hot)F(cat_memclear,void(*)(void*,U32))(hot,1024*sizeof(*hot));
    }
    U32 pre=len(v->prefix);for(U32 i=0;i<m->n;i++){CatBook*b=m->b+i;U32 type=0,off=b->title,n,value=i;
        if(v->kind==2||v->kind==3){U32 count=v->kind==2?b->na:b->ng,*tags=(U32*)(m->p+(v->kind==2?b->authors:b->genres));
            for(U32 j=0;j<(count?count:1);j++){off=count?tags[j]:0;
                if(hot){
                    U32 slot=(off*2654435761u)>>22;CatRow*r=hot[slot];
                    if(r&&r->off==off){r->count++;continue;}
                    hot[slot]=v->rows+v->count;
                }
                n=count?len(cat_str(m,off)):0;U32 rank=1;
                if(v->kind==3&&count){U32 ch=cat_fold(*cat_str(m,off));rank=(ch==0x451||(ch>=0x430&&ch<=0x44f))?3:2;}
                v->rows[v->count++]=(CatRow){off,n,off,1,rank};}continue;}
        if(v->kind==5||v->kind==6){U32 count=v->kind==5?b->na:b->ng,*tags=(U32*)(m->p+(v->kind==5?b->authors:b->genres)),match=!count&&!filter;
            for(U32 j=0;j<count;j++)if(tags[j]==filter)match=1;if(!match)continue;}
        n=len(cat_str(m,off));
        if(v->kind==4){const U16*p=cat_str(m,b->path);U32 pn=len(p);if(pn<=pre||cat_cmp(p,pre,v->prefix,pre))continue;U32 k=pre;while(p[k]&&p[k]!='\\')k++;
            if(p[k]=='\\'){type=1;off=b->path+pre*2;n=k-pre+(pre?0:1);value=i;}else {off=b->title;n=len(cat_str(m,off));}}
        v->rows[v->count++]=(CatRow){off,n,value,1,type};
    }if(hot)FREE(hot);cat_sort(v->rows,v->count);
    if(v->kind==2||v->kind==3||v->kind==4){U32 k=0;for(U32 i=0;i<v->count;i++){
        CatRow*r=v->rows+i;if(k&&r->type&&cat_row_cmp(v->rows+k-1,r)==0){v->rows[k-1].count+=r->count;continue;}v->rows[k++]=*r;}v->count=k;}
    return 1;
}
static void cat_stop(CatView*v){if(v->timer){F(timer_kill,int(*)(U32))(v->timer);v->timer=0;}for(U32 i=0;i<v->level;i++)if(v->dirs[i].d){F(closedir,int(*)(void*))(v->dirs[i].d);v->dirs[i].d=0;}v->level=0;}
static int catalog_init(void*w,CatView*v,U32 unused){(void)unused;GET(w,0x18)=(U32)v;return 1;}
static int catalog_destroy(void*w){CatView*v=cat_ctx(w);if(v){cat_stop(v);cat_free(v->building);if(v->rows)FREE(v->rows);FREE(v);GET(w,0x18)=0;}if(w==cat_root){cat_root=0;cat_free(cat_model);cat_model=0;}return 1;}
/* Native 0x3fd is sent to the old focused window before focus moves away. */
static int catalog_deactivate(void*w){CatView*v=cat_ctx(w);if(v&&v->kind==7&&v->timer){cat_stop(v);v->error=1;}return 1;}
static Event cat_events[]={{0,1001,1001,catalog_init},{0,1004,1004,catalog_destroy},{0,1003,1003,catalog_paint},{0,1021,1021,catalog_deactivate},{0,1023,1023,catalog_key},{0,1025,1025,catalog_tick},{0,0xffffffff,0xffffffff,0}};
static U32 cat_prototype[]={0,(U32)cat_events,0xffffffff};
static void*catalog_view(void*parent,U32 kind,U32 filter,const U16*prefix){
    CatView*v=ALLOC(sizeof(*v));if(!v)return 0;zero(v,sizeof(*v));v->kind=kind;if(prefix)copy(v->prefix,prefix);
    static const U16*titles[]={u"Библиотека",u"Все книги",u"Авторы",u"Жанры",u"Папки",u"Книги автора",u"Книги жанра",u"Обновление каталога"};copy(v->title,titles[kind]);
    if(kind==5||kind==6){if(filter)cat_text(v->title,160,cat_str(cat_model,filter),len(cat_str(cat_model,filter)));else copy(v->title,kind==5?u"Без автора":u"Без жанра");}
    if(!kind)v->count=6;else if(kind!=7&&!cat_rows(v,filter)){if(v->rows)FREE(v->rows);FREE(v);return 0;}
    void*w=F(create,void*(*)(void*,U32,U32,int,int,int,int,U32,U32,void*,U32,void*,U32))(parent,0x20000441,CAT_ID+kind,0,0,758,1024,0,0,v,0,cat_prototype,0);
    if(!w){if(v->rows)FREE(v->rows);FREE(v);return 0;}refresh(w);return w;
}
void*catalog_open(void*parent){
    if(cat_root)return cat_root;catalog_dirty=0;cat_model=cat_load();void*w=catalog_view(parent,0,0,0);if(!w){cat_free(cat_model);cat_model=0;return F(catalog_original,void*(*)(void*))(parent);}cat_root=w;return w;
}
static void cat_line(void*w,int y,const U16*s,U32 font){U16 text[240];U32 n=len(s);if(n>239)n=239;for(U32 i=0;i<n;i++)text[i]=s[i];text[n]=0;
    if(F(utf_width,int(*)(const U16*,int))(text,font)>640){U32 lo=0,hi=n;while(lo<hi){U32 mid=(lo+hi+1)/2;U16 c=text[mid];text[mid]=0;int width=F(utf_width,int(*)(const U16*,int))(text,font);text[mid]=c;if(width<=590)lo=mid;else hi=mid-1;}if(lo&&text[lo-1]>=0xd800&&text[lo-1]<=0xdbff)lo--;copy(text+lo,u"...");}draw(w,y,text,font);
}
static void cat_counter(void*w,int y,const U16*label,U32 value){U16 text[80];copy(text,label);U16*p=decimal(text+len(text),value);*p=0;draw(w,y,text,18);}
static int catalog_paint(void*w){
    CatView*v=cat_ctx(w);if(!v)return 1;F(clear,int(*)(void*,int))(w,4);F(fill,int(*)(void*,int))(0,255);F(bitmap,int(*)(int,int,U32,U32))(0,0,0xb1bf,0);
    U8 white[8]={255,255,0xe3,255,255,255,8,0};F(utf_draw,int(*)(void*,int,int,int,const U16*,int,const void*,int))(w,24,9,v->count>8?378:710,v->title,18,white,0);
    if(v->count>8){char empty[1];list_pages(empty,w,v->cursor/8+1,(v->count+7)/8);}
    static const U16*root[]={u"Все книги",u"Авторы",u"Жанры",u"Папки",u"Обновить каталог",u"Штатная библиотека"};
    if(v->kind==7){draw(w,112,v->timer?u"Сканирование книг...":v->error==1?u"Обновление отменено":v->error==2?u"Не удалось обновить каталог":u"Каталог обновлён",26);
        if(v->building){cat_counter(w,230,u"Найдено книг: ",v->building->n);cat_line(w,310,v->path,18);cat_counter(w,410,u"Пропущено: ",v->building->skipped);}
        draw(w,700,u"Назад — закрыть / отменить",22);if(v->error==2){draw(w,500,u"Прежний каталог сохранён",22);draw(w,550,u"Проверьте память и доступ к диску",18);}H(w,0x2a)=0;return 1;}
    U32 first=v->cursor/8*8;for(U32 i=first;i<v->count&&i<first+8;i++){U32 y=112+(i-first)*96;int font=i==v->cursor?29:26;if(i==v->cursor)F(frame,int(*)(int,int))(32,y-14);
        if(!v->kind){cat_line(w,y,root[i],font);continue;}CatRow*r=v->rows+i;U16 text[PATH];
        if(!r->off)copy(text,v->kind==2?u"Без автора":u"Без жанра");else {const U16*s=cat_str(cat_model,r->off);U32 n=r->n;if(n>=PATH)n=PATH-1;for(U32 j=0;j<n;j++)text[j]=s[j];text[n]=0;}
        if(v->kind==4&&r->type&&!v->prefix[0])copy(text,text[0]=='D'?u"Память":u"Карта");cat_line(w,y,text,font);
        if(r->type)cat_counter(w,y+33,u"Книг: ",r->count);else {CatBook*b=cat_model->b+r->value;const U16*a=b->na?cat_str(cat_model,*(U32*)(cat_model->p+b->authors)):u"Без автора";cat_line(w,y+33,a,18);}}
    if(!v->count)draw(w,112,u"Нет книг в этом разделе",26);
    if(!v->kind){cat_counter(w,760,u"Книг в каталоге: ",cat_model?cat_model->n:0);if(!cat_model)draw(w,815,u"Выберите «Обновить каталог»",22);else if(cat_model->skipped)cat_counter(w,815,u"Пропущено при сканировании: ",cat_model->skipped);}
    if(v->error)draw(w,875,u"Не удалось открыть. Обновите каталог",18);H(w,0x2a)=0;return 1;
}
static int cat_skip_dir(const U16*n){return n[0]=='.'||equal_name(n,u"BookInformations")||equal_name(n,u"Thumbnails")||equal_name(n,u"Annotations")||equal_name(n,u"System Volume Information")||equal_name(n,u"$RECYCLE.BIN");}
static int cat_batch(CatView*v,int usb){
    CatModel*m=v->building;
    for(U32 budget=0,books=0;budget<48&&books<4;budget++){
        if(!v->level){if(v->volume==2){return 1;}
            copy(v->path,v->volume++?u"E:\\":u"D:\\");void*d=F(opendir,void*(*)(const U16*))(v->path);if(!d){if(usb&&v->volume==1)return -1;continue;}v->dirs[v->level++]=(CatDir){d,3,0};}
        CatDir*frame=&v->dirs[v->level-1];U8 info[576];int rc=F(readdir,int(*)(void*,void*))(frame->d,info);if(rc){F(closedir,int(*)(void*))(frame->d);frame->d=0;v->level--;if(v->level)v->path[v->dirs[v->level-1].length]=0;continue;}
        if(++frame->entries>131072){return -1;}
        U16*name=(U16*)(info+8);U32 n=0;while(n<256&&name[n])n++;if(!n||n==256||name[0]=='.')continue;
        U32 dir=info[0x210]==3,file=info[0x210]==5,base=frame->length;if(dir&&cat_skip_dir(name))continue;
        if(base+n+(dir?1:0)>=PATH){m->skipped++;continue;}v->path[base]=0;copy(v->path+base,name);
        if(dir){if(v->level==32){m->skipped++;continue;}v->path[base+n]='\\';v->path[base+n+1]=0;void*d=F(opendir,void*(*)(const U16*))(v->path);if(d)v->dirs[v->level++]=(CatDir){d,base+n+1,0};else m->skipped++;}
        else if(file&&cat_supported(name)){books++;if(!cat_add(m,v->path)){return -1;}}
    }return 0;
}

/* Called once by the media-sort worker, before its final progress notification.
   Never change the live model: open lists refer to its offsets. */

void catalog_usb(void){
    CatView*v=ALLOC(sizeof(*v));if(!v)return;zero(v,sizeof(*v));
    v->building=cat_new();
    if(v->building){
        int rc;do{rc=cat_batch(v,1);}while(!rc);
        cat_stop(v);
        if(rc>0){
            CatModel*old=cat_load();
            if(cat_save(v->building,old))catalog_dirty=1;
            cat_free(old);
        }
        cat_free(v->building);
    }
    FREE(v);
}
static int catalog_tick(void*w,U32 unused,U32 timer){
    (void)unused;CatView*v=cat_ctx(w);if(!v||v->kind!=7||!v->timer||timer!=v->timer)return 1;CatModel*m=v->building;
    int rc=cat_batch(v,0);
    if(!rc){if(++v->ticks%32==0)refresh(w);return 1;}
    cat_stop(v);
    if(rc>0&&cat_save(m,cat_model)){cat_free(cat_model);cat_model=m;v->building=0;v->error=0;}
    else v->error=2;
    refresh(w);return 1;
}
static int catalog_key(void*w,U32 raw,U32 unused){
    (void)unused;CatView*v=cat_ctx(w);if(!v||raw>>16)return 1;U32 k=F(normalize,U32(*)(U32))(raw&65535);
    if(k==2||k==6||k==0xff00){cat_stop(v);close_menu(w);return 1;}
    if(v->kind==7)return 1;
    if(!v->kind&&catalog_dirty){CatModel*latest=cat_load();if(latest){cat_free(cat_model);cat_model=latest;catalog_dirty=0;}}
    if(k==0x102&&v->cursor<v->count){
        if(!v->kind){U32 i=v->cursor;if(i<4){if(!catalog_view(w,i+1,0,0)){v->error=1;refresh(w);}return 1;}
            if(i==5){void*parent=(void*)GET(w,0x10);close_menu(w);F(catalog_original,void*(*)(void*))(parent);return 1;}
            void*scan=catalog_view(w,7,0,0);if(!scan){v->error=1;refresh(w);return 1;}CatView*s=cat_ctx(scan);s->building=cat_new();if(!s->building){s->error=2;refresh(scan);return 1;}
            s->timer=F(timer_set,U32(*)(void*,U32,void*))(scan,5,(void*)GET(scan,0xc));if(!s->timer)s->error=2;refresh(scan);return 1;}
        CatRow*r=v->rows+v->cursor;
        if(v->kind==2||v->kind==3){if(!catalog_view(w,v->kind+3,r->value,0))v->error=1;}
        else if(v->kind==4&&r->type){const U16*p=cat_str(cat_model,cat_model->b[r->value].path);U16 prefix[PATH];U32 n=len(v->prefix)+r->n;if(!v->prefix[0])n=r->n;else n++;for(U32 j=0;j<n;j++)prefix[j]=p[j];prefix[n]=0;if(!catalog_view(w,4,0,prefix))v->error=1;}
        else {const U16*path=cat_str(cat_model,cat_model->b[r->value].path);void*f=F(open,void*(*)(const U16*,const char*))(path,"rb");if(!f){v->error=1;refresh(w);return 1;}F(close,int(*)(void*))(f);
            void*b=cat_book(path);if(!b){v->error=1;refresh(w);return 1;}F(book_id,U32(*)(void*))(b);if(!F(book_info,int(*)(void*))(b))F(book_parse,int(*)(void*))(b);
            U32 app=(cat_ext(path,u".epub")||cat_ext(path,u".pdf"))?0x08290001:0x081a0001;
            if(!F(app_launch,int(*)(U32,U32,U32,void*))(app,0,0x10001,b)){F(book_free,int(*)(void*))(b);v->error=1;}}
        if(v->error)refresh(w);return 1;}
    /* Match the key families used by the confirmed R11.1 picker. The stock
       normalize API is bx lr, so it does not convert 0x16 / 0x0e to 0x20 / 0x21.
       Both left page buttons are previous-page, both right buttons next-page. */
    int step=0;
    if(k==0x15||k==0x1d||k==0x16||k==0x19||k==0x1a||k==0x1e )step=-1;
    else if(k==9||k==10||k==14||k==0x25||k==0x21||k==0x22||k==0x26||k==0x35||k==0x36)step=1;
    else if(k==0x11||k==0x12)step=-8;
    else if(k==0x31||k==0x32)step=8;
    if(!v->kind){
        /* Single-screen menu: page keys also step one item. */
        if(step<0)step=-1;
        if(step>0)step=1;
        if(!step)return 1;
        if(step)v->cursor=(v->cursor+6+step)%6;
        v->error=0;refresh(w);return 1;
    }
    if(!step||!v->count)return 1;
    int next=(int)v->cursor+step;if(next<0)next=0;if(next>=(int)v->count)next=v->count-1;U32 i=(U32)next;
    if(i!=v->cursor){v->cursor=i;v->error=0;refresh(w);}return 1;
}
