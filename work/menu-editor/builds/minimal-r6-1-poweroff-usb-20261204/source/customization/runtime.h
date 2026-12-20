#ifndef DEXP_CUSTOM_RUNTIME_H
#define DEXP_CUSTOM_RUNTIME_H
typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
typedef int i32;
#define PATHMAX 192
#define LABELMAX 96
#define INIMAX 8192
#define SLOTS 6
#define API(n,t) ((t)A[n])
extern const u32 A[48];
typedef struct {u32 enabled;char label[LABELMAX];char file[4][PATHMAX];u32 mode[4];} Reading;
typedef struct {u32 version,revision;char screen[2][PATHMAX];char ui[PATHMAX];Reading reading[SLOTS];} Config;
typedef struct {Config cfg;u32 loaded,busy,options_cursor,session_revision,ready_retry;char drive;char override[PATHMAX+4];u32 checked[SLOTS];char labels[SLOTS][LABELMAX];} State;
extern State *G;
void *memcpy(void *,const void *,u32);
void *memset(void *,int,u32);
u32 slen(const char *s);
int eq(const char *,const char *);
int copy(char *,const char *,u32);
int lower(int c);
int suffix(const char *,const char *);
int valid_path(const char *,const char *,int);
int utf16(u16 *,u32,const char *);
int utf8(char *,u32,const u16 *);
void defaults(Config *);
int parse(Config *,char *,u32);
u32 serialize(const Config *,char *,u32);
State *state(void);
int reload(void);
int save(const Config *);
int absolute(char *,const char *);
void absolute16(u16 *,const char *);
void *open_file(const char *,const char *);
int exact(void *,void *,u32);
u32 *load_screen(const u16 *);
int validate_font(const char *,int);
int validate_reading(const Reading *);
void *reading_descriptor(u32);
int ui_load(void *,const char *);
void apply_ui(void);
void draw(void *,int,int,int,const char *,int,int);
void message(void *,const char *);
void refresh(void *);
int menu_paint(void *);
int menu_key(void *,u32,u32);
void *open_menu(void *,u32,int,int);
#define ALLOC(n) API(0,void*(*)(u32))(n)
#define FREE(p) API(1,void(*)(void*))(p)
#define CLOSE(p) API(3,int(*)(void*))(p)
#define GET16(p,o) (*(u16 *)((u8 *)(p)+(o)))
#define GET32(p,o) (*(u32 *)((u8 *)(p)+(o)))
#endif
