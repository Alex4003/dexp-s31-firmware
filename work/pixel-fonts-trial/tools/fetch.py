"""Download files over HTTPS (schannel is broken here, OpenSSL works)."""
import os
import ssl
import sys
import urllib.request

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def fetch(url, dest=None, timeout=90):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 dsh"})
    data = urllib.request.urlopen(req, context=CTX, timeout=timeout).read()
    if dest:
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as fh:
            fh.write(data)
        print(f"OK {len(data):>9} {dest}")
    return data


if __name__ == "__main__":
    pairs = sys.argv[1:]
    for i in range(0, len(pairs), 2):
        try:
            fetch(pairs[i], pairs[i + 1])
        except Exception as exc:  # noqa: BLE001
            print(f"ERR {pairs[i]} -> {exc}")
