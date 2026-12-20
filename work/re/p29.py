import listing
open('ae_pmu.txt','w',encoding='utf-8').write(listing.lst(0x600479a8, 45)+"\n\n"+listing.lst(0x60047adc, 40))
