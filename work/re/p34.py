import listing
open('aj_wr.txt','w',encoding='utf-8').write(listing.lst(0x60009fe0, 24)+"\n\n"+listing.lst(0x6000a060, 12)+"\n\n"+listing.lst(0x60038a30, 16))
