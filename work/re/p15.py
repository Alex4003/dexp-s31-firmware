import listing
open('r_batt.txt','w',encoding='utf-8').write(listing.lst(0x60051560, 80))
