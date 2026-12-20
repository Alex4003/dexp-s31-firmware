import urllib.request, zipfile, io, os, ssl
url="https://files.pythonhosted.org/packages/50/e6/6f06fdb6a9ed32b2f7cd9c036b92d5324112c3ef7080f2c71efc367d40dd/capstone-5.0.9-py3-none-win_amd64.whl"
dst=os.path.abspath(r"work\re\lib")
os.makedirs(dst, exist_ok=True)
raw=urllib.request.urlopen(url, timeout=120).read()
print("bytes", len(raw))
z=zipfile.ZipFile(io.BytesIO(raw))
for n in z.namelist():
    z.extract(n, dst)
print("extracted to", dst)
