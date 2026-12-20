d=open(r"FW_L31&amp;amp;S31_xcd_v21.06.02\firmware\SYSTEM\BASE.RKW","rb").read(); bias=0x6000BE54
needle=b"ml_LCD_InvalidateRect update screen: %d %d %d %d"
i=d.find(needle); print("str off",hex(i),"VA",hex(i+bias))
import struct
pat=struct.pack("<I",i+bias)
j=d.find(pat)
while j!=-1:
    print("ref at file",hex(j),"VA",hex(j+bias)); j=d.find(pat,j+1)
