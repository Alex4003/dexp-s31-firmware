import struct, os
p = r"FW_L31&amp;amp;S31_xcd_v21.06.02\firmware\RESOURCE\BID\BMP0.BIN"
data = open(p,"rb").read()
print("file", len(data), "magic", data[:8])
# table at 0x800
count = 672
recs = []
for i in range(count):
    off = 0x800 + i*8
    size, addr = struct.unpack_from("<II", data, off)
    recs.append((0xB000+i, size, addr))
print("first", recs[0], "last", recs[-1])
for rid in (0xB1DB,0xB1EB,0xB1EC,0xB27C,0xB213,0xB13C):
    i = rid-0xB000
    size, addr = recs[i][1], recs[i][2]
    w,h,bpp,fmt = struct.unpack_from("<HHHH", data, addr)
    print(hex(rid), "rec", size, hex(addr), "hdr", w,h,bpp,fmt, "end", hex(addr+size))
big=[]
for rid,size,addr in recs:
    w,h,bpp,fmt = struct.unpack_from("<HHHH", data, addr)
    if w>=500 and h>=600:
        big.append((rid,w,h,size,addr,bpp,fmt))
print("big screens:", len(big))
for b in big: print(hex(b[0]), b[1], b[2], b[3], hex(b[4]), b[5], b[6])
