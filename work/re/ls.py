import os
for n in os.listdir('.'):
    if n.startswith('FW'):
        print(repr(n))
        print([repr(x) for x in os.listdir(n)])
