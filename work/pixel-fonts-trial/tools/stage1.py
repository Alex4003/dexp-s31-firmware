"""Stage 1: pull candidate pixel fonts (HTTPS via OpenSSL)."""
import json
import os
import ssl
import urllib.request

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "raw")


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 dsh"})
    return urllib.request.urlopen(req, context=CTX, timeout=90).read()


def save(name, data):
    os.makedirs(RAW, exist_ok=True)
    path = os.path.join(RAW, name)
    with open(path, "wb") as fh:
        fh.write(data)
    print(f"{len(data):>9}  {name}")


def api(path):
    return json.loads(get("https://api.github.com" + path))


def dl(url, name):
    try:
        save(name, get(url))
    except Exception as exc:  # noqa: BLE001
        print("ERR", name, exc)


def medeo():
    items = api("/repos/DNFDEVS/medeo-font/contents/fonts")
    print("medeo:", [i["name"] for i in items])
    for it in items:
        if it["type"] != "dir" or "pixel" not in it["name"].lower():
            continue
        sub = api(f"/repos/DNFDEVS/medeo-font/contents/fonts/{it['name']}")
        for f in sub:
            print("  ", f["name"], f["size"])
            if f["name"].lower().endswith(".ttf"):
                dl(f["download_url"], "medeo_" + f["name"])


if __name__ == "__main__":
    dl("https://raw.githubusercontent.com/YuRaNnNzZZ/PixellariCyrillic/master/Pixellari.ttf", "Pixellari.ttf")
    dl("https://github.com/SolidZORO/zpix-pixel-font/releases/download/v3.3.0/zpix.ttf", "Zpix.ttf")
    try:
        save("terminus-ttf.zip", get("https://files.ax86.net/terminus-ttf/files/4.49.3/terminus-ttf-4.49.3.zip"))
    except Exception as exc:  # noqa: BLE001
        print("ERR terminus", exc)
    medeo()
