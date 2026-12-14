"""Topic-specific real footage. Tries Pexels, then Pixabay (free keys, optional), then Wikimedia Commons (no key)."""
import os
import re

import requests

GENERIC = {"the", "a", "an", "of", "in", "on", "at", "and", "with", "view", "footage", "video", "close", "up", "shot"}
HEADERS = {"User-Agent": "nexxocaps-shorts/1.0 (https://github.com/zomagames/Youtube-Shorts; educational shorts bot)"}


def _tokens(q):
    return [t.lower().rstrip("s") for t in re.findall(r"[A-Za-z]{3,}", q) if t.lower() not in GENERIC]


def _clean(q):
    return re.sub(r"[^\w\s\-']", " ", q or "").strip()


def _save(url, path, headers=None, timeout=150):
    d = requests.get(url, headers=headers, timeout=timeout)
    d.raise_for_status()
    if len(d.content) < 100000:
        return False
    with open(path, "wb") as f:
        f.write(d.content)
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


def _pixabay(query, path, used, min_s=4):
    key = os.environ.get("PIXABAY_API_KEY")
    query = _clean(query)
    if not key or not query:
        return None
    toks = _tokens(query)
    r = requests.get("https://pixabay.com/api/videos/", params={"key": key, "q": query, "per_page": 20}, timeout=30)
    r.raise_for_status()
    hits = r.json().get("hits", [])
    print(f"[footage] pixabay '{query}': {len(hits)} hits", flush=True)
    for h in hits:
        vid = "pb" + str(h.get("id"))
        tags = (h.get("tags") or "").lower()
        if vid in used or h.get("duration", 0) < min_s:
            continue
        if toks and not any(t in tags for t in toks):      # Pixabay already ranks by relevance; need at least one word in its tags
            continue
        v = h.get("videos") or {}
        f = v.get("medium") or v.get("large") or v.get("small") or {}
        if f.get("url") and _save(f["url"], path):
            used.add(vid)
            print(f"[footage] pixabay '{query}' -> {tags[:60]}", flush=True)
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
        pick = next((u for u in mp4 if "~medium" in u), None) or next((u for u in mp4 if "~large" in u), None) \
            or next((u for u in mp4 if "~orig" not in u), None)
        if pick and _save(pick.replace("http://", "https://"), path, HEADERS, 180):
            used.add(nid)
            print(f"[footage] nasa '{query}' -> {d.get('title')}", flush=True)
            return "Footage: NASA (public domain)"
    return None


def find_clip(query, path, used, fallback=""):
    """Returns a credit string, or None when no matching clip was found."""
    sources = [_pexels, _pixabay, _nasa, _commons]
    queries = [query] if query else []        # exact query only: loose retries returned unrelated clips
    for q in queries:                      # exact words first, then looser ones
        for fn in sources:
            try:
                c = fn(q, path, used)
            except Exception as e:
                print(f"[footage] {fn.__name__} failed: {str(e)[:120]}", flush=True)
                c = None
            if c:
                return c
    print(f"[footage] none found for '{query}'", flush=True)
    return None
