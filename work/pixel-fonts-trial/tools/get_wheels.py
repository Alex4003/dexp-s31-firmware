"""Download wheels from PyPI directly (pip is unreliable here)."""
import json
import os
import ssl
import sys
import urllib.request

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE

DEST = os.environ.get("TEMP", ".")


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "pip/26"})
    return urllib.request.urlopen(req, context=CTX, timeout=60).read()


def main(pkgs):
    paths = []
    for pkg in pkgs:
        data = json.loads(get(f"https://pypi.org/pypi/{pkg}/json"))
        ver = data["info"]["version"]
        files = [f for f in data["releases"][ver]
                 if "cp312" in f["filename"] and "win_amd64" in f["filename"]]
        if pkg == "brotli":
            files = [f for f in data["releases"][ver] if "win_amd64" in f["filename"] and "cp312" in f["filename"]]
        pick = files[0]
        out = os.path.join(DEST, pick["filename"])
        with open(out, "wb") as fh:
            fh.write(get(pick["url"]))
        print("saved", out, os.path.getsize(out))
        paths.append(out)
    print("WHLZ", ";".join(paths))


if __name__ == "__main__":
    main(sys.argv[1:])
