"""A pool of REAL pictures about one topic from several free sources (Wikipedia article images, Wikimedia Commons, Openverse),
each checked by a vision model, so every scene can get its own different, relevant picture."""
import re
import time

import requests

from . import stock, verify

HEADERS = stock.HEADERS
GOOD = ("image/jpeg", "image/png")


def _tok(s):
    return {w.lower().rstrip("s") for w in re.findall(r"[A-Za-z]{4,}", s or "")} - {"file", "jpeg", "jpg", "png", "with", "from", "that", "this"}


def _download(url, path):
    try:
        r = requests.get(url, headers=HEADERS, timeout=60)
        r.raise_for_status()
        if len(r.content) < 25000:
            return False
        open(path, "wb").write(r.content)
        return True
    except Exception:
        return False


def _commons_items(titles):
    """Image info for a list of 'File:...' titles (batches of 40)."""
    out = []
    for i in range(0, len(titles), 40):
        params = {"action": "query", "format": "json", "titles": "|".join(titles[i:i + 40]), "prop": "imageinfo",
                  "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 2400}
        try:
            r = requests.get(stock.API, params=params, headers=HEADERS, timeout=30)
            pages = (r.json().get("query") or {}).get("pages") or {}
        except Exception:
            continue
        for p in pages.values():
            info = (p.get("imageinfo") or [{}])[0]
            title = p.get("title", "")
            if info.get("mime") not in GOOD or info.get("height", 0) < stock.MIN_H or info.get("width", 0) < 900:
                continue
            if any(b in title.lower() for b in stock.BAD_WORDS):
                continue
            if stock._meta(info, "NonFree").lower() == "true" or "fair use" in stock._meta(info, "LicenseShortName").lower():
                continue
            out.append({"id": "c:" + title, "url": info.get("thumburl") or info.get("url"), "title": title[5:],
                        "desc": re.sub(r"<[^>]+>", "", stock._meta(info, "ImageDescription")).strip(),
                        "text": (title + " " + stock._meta(info, "ImageDescription")).lower(),
                        "credit": stock._credit(info), "source": "Wikimedia Commons"})
    return out


def _wikipedia(topic):
    """Images used in the Wikipedia article about the topic: they are about the topic by construction."""
    try:
        r = requests.get("https://en.wikipedia.org/w/api.php", headers=HEADERS, timeout=30,
                         params={"action": "query", "format": "json", "list": "search", "srsearch": topic, "srlimit": 2})
        hits = (r.json().get("query") or {}).get("search") or []
    except Exception:
        return []
    titles = []
    for h in hits[:2]:
        try:
            r = requests.get("https://en.wikipedia.org/w/api.php", headers=HEADERS, timeout=30,
                             params={"action": "query", "format": "json", "titles": h["title"], "prop": "images", "imlimit": 60})
            for p in (r.json().get("query") or {}).get("pages", {}).values():
                titles += [i["title"] for i in p.get("images", []) if i["title"].lower().endswith((".jpg", ".jpeg", ".png"))]
        except Exception:
            continue
    items = _commons_items(list(dict.fromkeys(titles))[:80])
    for it in items:
        it["trusted"] = True            # used in the topic's own Wikipedia article: relevant by construction
    return items


def _commons_search(query):
    try:
        pages = stock._search(query)
    except Exception:
        return []
    return _commons_items([p["title"] for p in pages[:12]])


def _openverse(query):
    try:
        r = requests.get("https://api.openverse.org/v1/images/", headers=HEADERS, timeout=30,
                         params={"q": query, "page_size": 15, "license_type": "commercial", "mature": "false"})
        if r.status_code != 200:
            return []
        res = r.json().get("results") or []
    except Exception:
        return []
    out = []
    for x in res:
        if (x.get("width") or 0) < 900 or (x.get("height") or 0) < 700 or not x.get("url"):
            continue
        lic = (x.get("license") or "").lower()
        ver = x.get("license_version") or ""
        label = {"cc0": "CC0", "pdm": "Public domain"}.get(lic, f"CC {lic.upper()} {ver}".strip())
        creator = (x.get("creator") or "Unknown")[:40]
        out.append({"id": "o:" + str(x.get("id")), "url": x["url"], "title": x.get("title") or "",
                    "text": ((x.get("title") or "") + " " + " ".join(t.get("name", "") for t in (x.get("tags") or []))).lower(),
                    "credit": f"Photo: {creator} / {x.get('source', 'Openverse')}, {label}", "source": "Openverse"})
    return out


def _loc(query):
    """Library of Congress photo archive: public-domain historical photographs (no key needed)."""
    try:
        r = requests.get("https://www.loc.gov/photos/", headers=HEADERS, timeout=30, params={"q": query, "fo": "json", "c": 20})
        res = r.json().get("results") or []
    except Exception:
        return []
    out = []
    for x in res:
        imgs = [u for u in (x.get("image_url") or []) if isinstance(u, str) and u.lower().split("?")[0].endswith((".jpg", ".jpeg", ".png"))]
        rights = " ".join(x.get("rights") or x.get("rights_advisory") or []) if isinstance(x.get("rights") or x.get("rights_advisory"), list) else str(x.get("rights") or x.get("rights_advisory") or "")
        if not imgs or ("no known restrictions" not in rights.lower() and "public domain" not in rights.lower() and "no known copyright" not in rights.lower()):
            continue
        out.append({"id": "l:" + str(x.get("id")), "url": imgs[-1], "title": x.get("title") or "",
                    "text": ((x.get("title") or "") + " " + " ".join(x.get("subject") or [])).lower(),
                    "credit": "Photo: Library of Congress (public domain)", "source": "Library of Congress"})
    return out


def _pixabay_photos(query):
    import os

    key = os.environ.get("PIXABAY_API_KEY")
    if not key:
        return []
    try:
        r = requests.get("https://pixabay.com/api/", timeout=30, params={"key": key, "q": query, "image_type": "photo", "per_page": 15, "safesearch": "true", "min_width": 1000})
        hits = r.json().get("hits") or []
    except Exception:
        return []
    toks = _tok(query)
    out = []
    for h in hits:
        tags = (h.get("tags") or "").lower()
        if toks and not (toks & _tok(tags)):
            continue
        out.append({"id": "p:" + str(h.get("id")), "url": h.get("largeImageURL"), "title": tags, "text": tags,
                    "credit": "Photo: Pixabay", "source": "Pixabay"})
    return out


def build(topic, queries, work, want=16):
    """Returns a list of verified, downloaded pictures {path, title, text, credit}."""
    cands, seen = [], set()
    for items in [_wikipedia(topic), _loc(topic), _commons_search(topic)] + [_commons_search(q) for q in queries[:4]] + \
                 [_loc(q) for q in queries[:3]] + [_pixabay_photos(q) for q in queries[:4]] + \
                 [_openverse(topic)] + [_openverse(q) for q in queries[:2]]:
        for it in items:
            if it["id"] not in seen:
                seen.add(it["id"])
                cands.append(it)
    ttok = _tok(topic)
    print(f"[pool] {len(cands)} candidate pictures for '{topic}'", flush=True)
    pool, checked = [], 0
    for it in cands:
        if len(pool) >= want or checked >= 30:
            break
        path = work / f"pool{len(pool)}_{checked}.jpg"
        if not _download(it["url"], path):
            continue
        checked += 1
        ok = True if it.get("trusted") else verify.matches(path, topic)   # saves free AI quota
        if ok is not True:                 # unrelated OR could not be checked: do not risk a butterfly in a radium video
            continue
        it["path"] = path
        pool.append(it)
    print(f"[pool] kept {len(pool)} verified pictures", flush=True)
    return pool


def best_for(pool, used, text):
    """The unused pool picture whose title/description shares most words with the scene text."""
    words = _tok(text)
    best, score = None, -1
    for it in pool:
        if it["id"] in used:
            continue
        sc = len(words & _tok(it["text"]))
        if sc > score:
            best, score = it, sc
    return best if score >= 1 or (best and best.get("trusted")) else None
