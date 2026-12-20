import json
d=json.load(open('strrefs.json',encoding='utf-8'))
for k,v in sorted(d.items()):
    if 0x602c7000 <= int(k,16) <= 0x602d0000:
        print(k,'|',v['string'][:60],'| adr',v['adr'],'| lit',v['lit'][:4])
