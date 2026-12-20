import re, sys
p = r"FW_L31&amp;amp;S31_xcd_v21.06.02\firmware\SYSTEM\BASE.RKW"
data = open(p,"rb").read()
print("size", len(data))
# UTF-16LE ASCII strings of length >=4
pat = re.compile(rb"(?:[\x20-\x7e]\x00){4,}")
seen = set()
for m in pat.finditer(data):
    s = m.group().decode("utf-16le", "ignore")
    low = s.lower()
    if any(k in low for k in ("bmp","jpg","jpeg","png","gif","logo","sleep","shutdown","power","wallpaper","desktop","cover","screensaver","standby")):
        if s not in seen:
            seen.add(s)
            print(hex(m.start()), repr(s))
