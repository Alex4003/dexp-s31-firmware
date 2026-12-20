import listing
v=0x602C8604
print('start', hex(listing.func_start(v) or 0))
open('l_batt.txt','w',encoding='utf-8').write(listing.lst(listing.func_start(v) or v-0x40, 220))
