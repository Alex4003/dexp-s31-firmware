import json
c=json.load(open('callers.json'))
for f in ('60009ff0','6000a004','6000a060','60038a4c','60038a20','60031da4'):
    print(f,c.get(f))
