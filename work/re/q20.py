import json
d=json.load(open('strrefs.json',encoding='utf-8'))
for k,v in d.items():
    if 'Hym8563' in v['string']:
        print(k,'|',v['string'],'| adr',v['adr'],'| lit',v['lit'])
