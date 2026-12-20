from native_sleep import *
def verify():
 image=next(BASE_DIR.glob('*.img')).read_bytes()
 assert fw.digest(image)==BASE_HASH
 vol=fw.Fat16(memoryview(image)[fw.VOLUME:-32])
 for v in fw.VARIANTS:
  _,chain,size=vol.files()[v+'/BASE.RKW']
  old=vol.read(chain,size);new=(HERE/(v+'.rkw')).read_bytes()
  c=json.loads((HERE/(v+'.json')).read_text())['catalog']
  for site,dst in [('media_site','media'),('label_site','label')]:
   assert target(new,c[site])==c[dst] and u32(new,c[site])>>24==0xeb
  assert target(old,c['media_site'])==c['progress'] and target(old,c['label_site'])==c['sid']
  assert new[c['name']-BIAS:c['name']-BIAS+22].decode('utf-16le')=='Библиотека'+chr(0)
  entry=c['entry'];gate=c['gate'];tramp=c['original'];flag=c['flags']+2
  assert target(new,entry)==gate and literal(new,gate)==flag-2
  assert u32(new,gate+4)==0xe1dcc0b2 and u32(new,gate+8)==0xe35c0000
  assert u32(new,gate+12)>>28==1 and target(new,gate+12)==tramp
  assert target(new,gate+16)==c['shim']
  assert u32(new,tramp)==u32(old,entry) and target(new,tramp+4)==entry+4
  dispatch=c['dispatch']-BIAS
  assert new[dispatch:dispatch+0x94]==old[dispatch:dispatch+0x94]
  for addr in range(entry-0x3000,entry,4):
   if u32(new,addr+4)==0xe1d000b0 and u32(new,addr+8)==0xe3500000 and u32(new,addr)&0x0f7f0000==0x051f0000 and literal(new,addr)==flag and u32(new,addr+16)&0x0f7f0000==0x051f0000 and literal(new,addr+16)==0xa23d:
    assert new[addr-BIAS:addr-BIAS+48]==old[addr-BIAS:addr-BIAS+48]
    print(v,hex(addr),hex(flag),'native history SID 0xA23D and trampoline OK')
    break
  else:raise AssertionError(v)
if __name__=='__main__':verify()
