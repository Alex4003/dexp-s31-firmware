import json
d = json.load(open('strrefs.json', encoding='utf-8'))
n = 0
words = ('sleep', 'idle', 'power', 'wake', 'batt', 'lcd', 'backlight',
         'suspend', 'standby', 'shutdown', 'rtc')
for k, v in sorted(d.items()):
    s = v['string']
    if any(w in s.lower() for w in words):
        n += 1
        print(k, '|', s[:72], '| adr:', ','.join(v['adr'])[:48], '| lit:', len(v['lit']))
print('total sleep-ish', n, 'all', len(d))
