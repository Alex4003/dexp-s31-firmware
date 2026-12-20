import json
d=json.load(open('strrefs.json',encoding='utf-8'))
for k,v in sorted(d.items()):
    s=v['string']
    if any(w in s.lower() for w in ('sleep','idle','power','wake','batt','lcd','backlight','suspend','standby','shutdown','rtc')):
        print(k, '|', s, '| refs:', ','.join(v['refs']))
