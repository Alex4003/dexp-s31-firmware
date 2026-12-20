import listing
open('q_batt.txt','w',encoding='utf-8').write(listing.lst(0x600516c0, 30)+"\n\n"+listing.lst(0x6007b280, 30))
