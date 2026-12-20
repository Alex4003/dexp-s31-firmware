import base,struct
D=base.load()
want=[[300,600,900,1800,3600],[3600,7200,10800,14400],[300,600,900,1800,3600,7200]]
for i in range(0,len(D)-40,2):
    vals=[struct.unpack_from('<H',D,i+2*k)[0] for k in range(6)]
    v32=[struct.unpack_from('<I',D,i+4*k)[0] for k in range(5)]
    for w in want:
        if vals[:len(w)]==w or v32[:len(w)]==w:
            print("off %x va %x"%(i,base.to_va(i)), vals, v32)
