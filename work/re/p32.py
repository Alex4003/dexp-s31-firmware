import base, listing
D=base.load()
off=base.to_off(0x6035cab0)
print(D[off:off+64].hex())
open('ah_adc.txt','w',encoding='utf-8').write(listing.lst(0x6003daa0, 45))
