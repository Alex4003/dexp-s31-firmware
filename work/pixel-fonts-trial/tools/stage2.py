"""Stage 2: unpack Terminus zip, fetch Medeo Pixel ttf files."""
import io
import os
import ssl
import urllib.request
import zipfile

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "raw")


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 dsh"})
    return urllib.request.urlopen(req, context=CTX, timeout=90).read()


def api(path):
    import json
    return json.loads(get("https://api.github.com" + path))


def save(name, data):
    path = os.path.join(RAW, name)
    with open(path, "wb") as fh:
        fh.write(data)
    print(f"{len(data):>9}  {name}")


if __name__ == "__main__":
    zpath = os.path.join(RAW, "terminus-ttf.zip")
    with zipfile.ZipFile(zpath) as zf:
        print("zip:", [n for n in zf.namelist()])
        for n in zf.namelist():
            if n.lower().endswith((".ttf", ".otf", ".txt")):
                base = "terminus_" + os.path.basename(n)
                save(base, zf.read(n))

    for sub in ("ttf", "variable"):
        try:
            items = api(f"/repos/DNFDEVS/medeo-font/contents/fonts/MedeoPixel/{sub}")
        except Exception as exc:  # noqa: BLE001
            print("medeo", sub, "ERR", exc)
            continue
        for f in items:
            if f["name"].lower().endswith((".ttf", ".otf")):
                save("medeo_" + f["name"], get(f["download_url"]))
