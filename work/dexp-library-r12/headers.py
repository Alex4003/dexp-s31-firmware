"""Replace only four native list title strips; preserve all other RIDs."""
import struct
from native_sleep import fw
RIDS=(0xb0ec,0xb23a,0xb23b,0xb23c)
def patch(base):
    data=bytearray(base);old=fw.bitmap_record(base,RIDS[0]-0xb000)[0]
    record=struct.pack('<4H',758,36,8,4)+base[old+8:old+14]+bytes(758*36)
    where=len(data)-8;data[where:where]=record
    for rid in RIDS:struct.pack_into('<II',data,0x800+(rid-0xb000)*8,len(record),where)
    struct.pack_into('<I',data,0x14,len(data)-8)
    start=struct.unpack_from('<I',data,0x34)[0];struct.pack_into('<I',data,0x44,len(data)-start-8)
    for i in range(struct.unpack_from('<H',base,0x3e)[0]):
        if i+0xb000 in RIDS:continue
        a,n=fw.bitmap_record(base,i);b,m=fw.bitmap_record(data,i);assert base[a:a+n]==data[b:b+m],hex(i)
    assert data[-8:]==base[-8:]
    return bytes(data)
