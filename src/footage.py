"""Topic-specific real footage. Tries Pexels, then Pixabay (free keys, optional), then Wikimedia Commons (no key)."""
import os
import re

import requests

GENERIC = {"the", "a", "an", "of", "in", "on", "at", "and", "with", "view", "footage", "video", "close", "up", "shot"}
HEADERS = {"User-Agent": "UntoldMomentsShorts/1.0 (https://github.com/zomagames/Youtube-Shorts; educational Shorts channel) python-requests"}


def _tokens(q):
    return [t.lower().rstrip("s") for t in re.findall(r"[A-Za-z]{3,}", q) if t.lower() not in GENERIC]


def _clean(q):
    return re.sub(r"[^\w\s\-']", " ", q or "").strip()


import time as _t
_DL = [0.0]
_SPENT = [0.0]


def _over():
    return _t.time() > _DL[0] > 0


def _save(url, path, headers=None, timeout=150):
    """Streams the file with a hard total deadline so one slow server can never stall the whole run."""
    import time
    end = time.time() + min(timeout, 110)
    buf = bytearray()
    with requests.get(url, headers=headers, timeout=20, stream=True) as d:
        d.raise_for_status()
        for chunk in d.iter_content(262144):
            buf += chunk
            if time.time() > end or len(buf) > 250_000_000:
                print("[footage] download too slow/large, skipped", flush=True)
                return False
    if len(buf) < 100000:
        return False
    with open(path, "wb") as f:
        f.write(buf)
    return True


def _pexels(query, path, used, min_s=4):
    key = os.environ.get("PEXELS_API_KEY")
    query = _clean(query)
    if not key or not query:
        return None
    toks = _tokens(query)
    r = requests.get("https://api.pexels.com/videos/search",
                     params={"query": query, "orientation": "portrait", "per_page": 20, "size": "medium"},
                     headers={"Authorization": key}, timeout=30)
    r.raise_for_status()
    for v in r.json().get("videos", []):
        vid = "pe" + str(v.get("id"))
        slug = (v.get("url") or "").lower()
        if vid in used or v.get("duration", 0) < min_s:
            continue
        if toks and not all(t in slug for t in toks[:2]):
            continue
        files = sorted((f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("height", 0) >= 1280),
                       key=lambda f: f.get("height", 0))
        if files and _save(files[0]["link"], path):
            used.add(vid)
            print(f"[footage] pexels '{query}' -> {slug}", flush=True)
            return f"Footage: {(v.get('user') or {}).get('name', 'Pexels')} / Pexels"
    return None


STOP = GENERIC | {"was", "were", "that", "this", "with", "from", "into", "have", "had", "has", "for", "its", "their",
                  "they", "them", "then", "than", "but", "not", "are", "who", "what", "when", "which", "while", "after",
                  "before", "about", "over", "under", "more", "most", "only", "even", "just", "yet", "still", "never", "ever"}


def _pixabay(query, path, used, min_s=4, alt="", context="", topic=""):
    """Search Pixabay with both queries, score every hit by how many scene words appear in its tags, take the best."""
    key = os.environ.get("PIXABAY_API_KEY")
    query, alt = _clean(query), _clean(alt)
    if not key or not (query or alt):
        return None
    q1, q2 = set(_tokens(query)), set(_tokens(alt))
    ctx = {t for t in _tokens(context) if t not in STOP and len(t) >= 4} - q1 - q2
    pool = {}
    for q in [x for x in (query, alt) if x]:
        try:
            r = requests.get("https://pixabay.com/api/videos/", params={"key": key, "q": q, "per_page": 30}, timeout=30)
            r.raise_for_status()
        except Exception as e:
            print(f"[footage] pixabay search failed for '{q}': {str(e)[:100]}", flush=True)
            continue
        for h in r.json().get("hits", []):
            pool[h.get("id")] = h
    best = []
    for h in pool.values():
        vid = "pb" + str(h.get("id"))
        text = ((h.get("tags") or "") + " " + (h.get("pageURL") or "")).lower()
        if vid in used or h.get("duration", 0) < min_s:
            continue
        score = 3 * sum(t in text for t in q1) + 2 * sum(t in text for t in q2) + sum(t in text for t in ctx)
        tt = {w for w in _tokens(topic) if len(w) >= 4}
        if tt and not any(w in text for w in tt):          # generic stock must still be about the video's subject
            continue
        if q1 and not any(w in text for w in q1):          # the clip must be about the scene's own subject
            continue
        need = 2 if len(ctx) >= 4 else 1                  # must share words with what the narrator actually says
        if ctx and sum(t in text for t in ctx) < need:
            continue
        best.append((score, h))
    best.sort(key=lambda x: -x[0])
    print(f"[footage] pixabay '{query}' / '{alt}': {len(pool)} hits, best scores {[b[0] for b in best[:3]]}", flush=True)
    for score, h in best[:4]:
        if score < 6:                          # a clearly relevant clip, or none at all
            break
        v = h.get("videos") or {}
        f = v.get("large") or v.get("medium") or v.get("small") or {}
        if f.get("url") and _save(f["url"], path):
            used.add("pb" + str(h.get("id")))
            print(f"[footage] pixabay chose (score {score}): {(h.get('tags') or '')[:70]}", flush=True)
            return f"Footage: {h.get('user', 'Pixabay')} / Pixabay"
    return None


def _commons(query, path, used, min_s=4):
    """Free-licensed video from Wikimedia Commons. Often landscape, it gets cropped to 9:16."""
    query = _clean(query)
    if not query:
        return None
    toks = _tokens(query)
    params = {"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
              "gsrsearch": f"{query} filetype:video", "gsrlimit": 15, "prop": "imageinfo",
              "iiprop": "url|size|mime|extmetadata"}
    r = requests.get("https://commons.wikimedia.org/w/api.php", params=params, headers=HEADERS, timeout=30)
    r.raise_for_status()
    pages = sorted(((r.json().get("query") or {}).get("pages") or {}).values(), key=lambda p: p.get("index", 999))
    for p in pages:
        title = p.get("title", "")
        info = (p.get("imageinfo") or [{}])[0]

        def meta(k):
            return re.sub(r"<[^>]+>", "", ((info.get("extmetadata") or {}).get(k) or {}).get("value", "")).strip()

        if title in used or not (info.get("mime") or "").startswith("video"):
            continue
        if any(b in title.lower() for b in ("news", "cns", "report", "interview", "broadcast", "tv", "trailer", "logo", "screencast")):
            continue
        if info.get("duration", 0) < min_s or info.get("size", 0) > 40_000_000:
            continue
        if meta("NonFree").lower() == "true" or "fair use" in meta("LicenseShortName").lower():
            continue
        hay = (title + " " + meta("ImageDescription") + " " + meta("Categories")).lower()
        if toks and not all(t in hay for t in toks[:2]):
            continue
        if _save(info["url"], path, HEADERS, 180):
            used.add(title)
            print(f"[footage] commons '{query}' -> {title}", flush=True)
            return f"Footage: {(meta('Artist') or 'unknown')[:40]} / Wikimedia Commons, {meta('LicenseShortName') or 'free licence'}"
    return None


def _nasa(query, path, used, min_s=4):
    """Public-domain NASA video (space, science, Earth, aircraft). No key needed."""
    query = _clean(query)
    if not query:
        return None
    toks = _tokens(query)
    r = requests.get("https://images-api.nasa.gov/search", params={"q": query, "media_type": "video"},
                     headers=HEADERS, timeout=30)
    r.raise_for_status()
    for it in (r.json().get("collection", {}).get("items") or [])[:15]:
        if _over():
            break
        d = (it.get("data") or [{}])[0]
        nid = "na" + str(d.get("nasa_id"))
        hay = ((d.get("title") or "") + " " + (d.get("description") or "") + " " + " ".join(d.get("keywords") or [])).lower()
        if nid in used or (toks and not all(t in hay for t in toks[:2])):
            continue
        try:
            lst = requests.get(it["href"], headers=HEADERS, timeout=30).json()
        except Exception:
            continue
        mp4 = [u for u in lst if u.lower().endswith(".mp4")]
        pick = next((u for u in mp4 if "~large" in u), None) or next((u for u in mp4 if "~medium" in u), None) \
            or next((u for u in mp4 if "~orig" not in u), None)
        if pick and _save(pick.replace("http://", "https://"), path, HEADERS, 180):
            used.add(nid)
            print(f"[footage] nasa '{query}' -> {d.get('title')}", flush=True)
            return "Footage: NASA (public domain)"
    return None


def _limit(path, max_s=40):
    """Archive videos can be long: keep a 40 second piece from the first part so loops stay short."""
    import subprocess

    try:
        d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                                 capture_output=True, text=True, timeout=30).stdout.strip() or 0)
    except Exception:
        return True
    if d > 600:
        return False                               # a whole documentary: not an event clip
    if d > max_s + 5:
        path = str(path)
        tmp = path + ".cut.mp4"
        start = min(d * 0.1, 30)
        r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{start:.1f}", "-i", path, "-t", str(max_s),
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-an", tmp], timeout=120)
        if r.returncode == 0:
            os.replace(tmp, path)
    return True


def _archive_org(query, path, used, min_s=4):
    """Public-domain / openly licensed historical video from the Internet Archive."""
    query = _clean(query)
    if not query:
        return None
    toks = _tokens(query)
    r = requests.get("https://archive.org/advancedsearch.php",
                     params={"q": f"({query}) AND mediatype:movies", "fl[]": ["identifier", "title", "licenseurl", "collection"],
                             "rows": 15, "output": "json", "sort[]": "downloads desc"}, headers=HEADERS, timeout=30)
    r.raise_for_status()
    for d in r.json().get("response", {}).get("docs", []):
        ident = d.get("identifier", "")
        title = (d.get("title") or "")
        if isinstance(title, list):
            title = " ".join(title)
        cols = d.get("collection") or []
        cols = cols if isinstance(cols, list) else [cols]
        lic = (d.get("licenseurl") or "").lower()
        free = "publicdomain" in lic or "creativecommons" in lic or any(c in ("nasa", "prelinger", "nasa_gsfc") for c in cols)
        if _over():
            break
        if not free or "ia" + ident in used:
            continue
        low = (title + " " + ident).lower()
        if any(b in low for b in ("hoax", "fake", "conspiracy", "debunk", "reaction", "exposed", "truth", "mystery", "disney", "podcast", "lecture", "?")):
            continue
        if toks and not all(t in low for t in toks[:3]):
            continue
        try:
            files = requests.get(f"https://archive.org/metadata/{ident}", headers=HEADERS, timeout=30).json().get("files", [])
        except Exception:
            continue
        mp4 = sorted((f for f in files if f.get("name", "").lower().endswith(".mp4") and 300_000 < int(f.get("size", 0) or 0) < 60_000_000),
                     key=lambda f: -int(f.get("size", 0) or 0))
        if mp4 and _save(f"https://archive.org/download/{ident}/{mp4[0]['name']}", path, HEADERS, 240):
            if not _limit(path):
                continue
            used.add("ia" + ident)
            print(f"[footage] archive.org '{query}' -> {title}", flush=True)
            return "Footage: Internet Archive (public domain / open licence)"
    return None


def find_archive(query, path, used):
    """Historical footage of one specific event or object (NASA, Wikimedia Commons, Internet Archive). Strict matching."""
    if _SPENT[0] > 240:                       # total time budget for archive searching in one video
        return None
    t0 = _t.time()
    try:
        return _find_archive(query, path, used, t0)
    finally:
        _SPENT[0] += _t.time() - t0
        _DL[0] = 0.0


def _find_archive(query, path, used, t0):
    for fn in (_nasa, _commons, _archive_org):
        _DL[0] = _t.time() + 30
        if _t.time() - t0 > 60:
            break
        try:
            c = fn(query, path, used)
            if c and fn is not _archive_org and not _limit(path):
                c = None
        except Exception as e:
            print(f"[footage] archive {fn.__name__} failed: {str(e)[:120]}", flush=True)
            c = None
        if c:
            return c
    return None


def find_clip(query, path, used, alt="", context="", topic=""):
    """Returns a credit string, or None when no matching clip was found."""
    sources = [_pexels, _pixabay]       # NASA/Commons only for specific archive queries (they matched loosely here)
    for fn in sources:
        try:
            c = fn(query, path, used, alt=alt, context=context, topic=topic) if fn is _pixabay else fn(query, path, used)
        except Exception as e:
            print(f"[footage] {fn.__name__} failed: {str(e)[:120]}", flush=True)
            c = None
        if c:
            return c
    print(f"[footage] none found for '{query}'", flush=True)
    return None
