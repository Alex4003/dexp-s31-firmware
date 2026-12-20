import listing
vas=[0x600318f4,0x600318b0,0x6003190c,0x60031ab8,0x60031e0c]
open('h_stop.txt','w',encoding='utf-8').write(listing.funcs(vas))
print(open('h_stop.txt',encoding='utf-8').read())
