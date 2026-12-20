import json
c=json.load(open('callers.json'))
for f in ('60031bf0','60031d64','60031d44','60031da4','60030c68','60030d0c','60031a6c','60031aa4','6003249c'):
    print(f,c.get(f))
