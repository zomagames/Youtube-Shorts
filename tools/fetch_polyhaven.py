"""python fetch_polyhaven.py <model_id> <out_dir>  -> downloads the 2k gltf + textures, prints the .gltf path"""
import sys, os, requests
mid, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
f = requests.get(f"https://api.polyhaven.com/files/{mid}", timeout=60).json()["gltf"]
res = "2k" if "2k" in f else sorted(f)[0]
g = f[res]["gltf"]
path = os.path.join(out, os.path.basename(g["url"]))
open(path, "wb").write(requests.get(g["url"], timeout=120).content)
for rel, inc in (g.get("include") or {}).items():
    dst = os.path.join(out, rel); os.makedirs(os.path.dirname(dst), exist_ok=True)
    open(dst, "wb").write(requests.get(inc["url"], timeout=120).content)
print(path)
