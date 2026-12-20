import json,urllib.request,ssl
ctx=ssl.create_default_context()
d=json.load(urllib.request.urlopen("https://pypi.org/pypi/capstone/json",context=ctx,timeout=60))
for f in d["urls"]:
    print(f["filename"], f["url"])
