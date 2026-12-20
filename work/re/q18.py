import listing
open('ak_wr2.txt','w',encoding='utf-8').write(listing.lst(0x60009f80, 40)+"\n\n"+listing.lst(0x600389e0, 40))
