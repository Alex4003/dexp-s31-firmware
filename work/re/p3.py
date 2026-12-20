import listing
vas=[0x6003e238,0x6003e1f4,0x6003e2a8]
for v in vas:
    print('# ---- %08x start=%s ----'%(v,listing.func_start(v)))
    print(listing.func(v))
    print()
