import json
d=json.load(open('strrefs.json',encoding='utf-8'))
for k,v in d.items():
    if 'ARMFreq' in v['string'] or 'PMU' in v['string'][:6]:
        print(k,'|',v['string'][:60],'| adr',v['adr'][:3],'| lit',v['lit'][:3])
