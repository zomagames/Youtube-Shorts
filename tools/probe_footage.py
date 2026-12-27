"""python tools/probe_footage.py "<event>" "<nasa/ia query>"  -> tries each free footage source, saves a 4 s sample + 3 frames of each."""
import os, sys, subprocess, json, requests
sys.path.insert(0, os.getcwd())
from src import stories, stock, footage
ev = sys.argv[1]; q = sys.argv[2] if len(sys.argv) > 2 else ev
out = "footage-probe"; os.makedirs(out, exist_ok=True)
H = stock.HEADERS

def sample(name, url, headers=None):
    raw = f"{out}/{name}.src"
    try:
        if not footage._save(url, raw, headers, 150):
            print(f"[{name}] download failed"); return
        subprocess.run(["ffmpeg","-y","-v","error","-ss","3","-i",raw,"-t","4","-an","-vf","scale=360:-2","-c:v","libx264","-crf","28",f"{out}/{name}.mp4"],timeout=120)
        for k,t in enumerate((0.5,2,3.5)):
            subprocess.run(["ffmpeg","-y","-v","error","-ss",str(t),"-i",f"{out}/{name}.mp4","-frames:v","1","-q:v","4",f"{out}/{name}_{k}.jpg"],timeout=60)
        os.remove(raw)
    except Exception as e:
        print(f"[{name}] error {str(e)[:100]}")

print("== 1. Commons clips from the Wikipedia article / category")
v = stories._videos(ev); print(len(v))
for x in v[:6]: print(" -", x["title"][:80], int(x["duration"]), "s")
if v: sample("commons", v[0]["url"], H)

print("== 2. Internet Archive (public-domain movies)")
try:
    r = requests.get("https://archive.org/advancedsearch.php", headers=H, timeout=40, params={"q": f'({q}) AND mediatype:movies', "fl[]": ["identifier","title","downloads"], "rows": 8, "output": "json", "sort[]": "downloads desc"}).json()
    docs = r["response"]["docs"]; print(len(docs))
    for d in docs: print(" -", d["identifier"], "|", d.get("title","")[:70])
    for d in docs:
        files = requests.get(f"https://archive.org/metadata/{d['identifier']}", headers=H, timeout=40).json().get("files", [])
        mp4 = [f for f in files if f["name"].lower().endswith(".mp4") and 3e6 < int(f.get("size", 0) or 0) < 150e6]
        if mp4:
            print("   sampling", d["identifier"], mp4[0]["name"]); sample("archive", f"https://archive.org/download/{d['identifier']}/{mp4[0]['name']}", H); break
except Exception as e: print("error", e)

print("== 3. NASA image & video library")
try:
    r = requests.get("https://images-api.nasa.gov/search", params={"q": q, "media_type": "video"}, headers=H, timeout=40).json()
    items = r["collection"]["items"]; print(len(items))
    for it in items[:6]: print(" -", it["data"][0]["title"][:80])
    if items:
        links = requests.get(items[0]["href"], headers=H, timeout=40).json()
        mp4 = [l for l in links if l.endswith(".mp4") and "mobile" not in l and "small" not in l] or [l for l in links if l.endswith(".mp4")]
        if mp4: sample("nasa", mp4[0].replace("http://","https://"), H)
except Exception as e: print("error", e)

print("== 4. Pixabay stock video")
try:
    r = requests.get("https://pixabay.com/api/videos/", params={"key": os.environ.get("PIXABAY_API_KEY",""), "q": q, "per_page": 5}, timeout=40).json()
    hits = r.get("hits", []); print(len(hits))
    for h in hits: print(" -", h.get("tags","")[:70])
    if hits: sample("pixabay", hits[0]["videos"]["medium"]["url"], H)
except Exception as e: print("error", e)
