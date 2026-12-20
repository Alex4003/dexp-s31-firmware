import json
c=json.load(open('callers.json'))
for f in ('6003149c','600314dc','600356f8','60031964','600318b0','600321c0','60031bf0'):
    print(f, c.get(f))
