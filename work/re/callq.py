import json
c=json.load(open('callers.json'))
for f in ('6003c8dc','6003cac8','6003cb14','6003cb68','6003c7c4','6003c9b0','60030f80','60030b98','60030d0c','60031128','6003249c','600321c0'):
    print(f, c.get(f))
