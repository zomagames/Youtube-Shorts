"""Real, freely licensed photos from Wikimedia Commons, with the credit text we must show."""
import re
import time

import requests

API = "https://commons.wikimedia.org/w/api.php"
HEADERS = {"User-Agent": "UntoldMomentsShorts/1.0 (https://github.com/zomagames/Youtube-Shorts; educational Shorts channel) python-requests"}
BAD_WORDS = ("logo", "diagram", "map of", "map-", "chart", "screenshot", "poster", "flag of", "icon",
             "coat of arms", "flag", "emblem", "seal of", "banner", "scan", "text", "table", "graph", "infographic", "drawing")
GENERIC = {"view", "photo", "aerial", "close", "up", "from", "of", "the", "a", "an", "in", "on", "at", "and",
           "satellite", "space", "picture", "image", "old", "vintage", "historic", "closeup"}
MIN_H = 900           # photos are shown whole on a blurred background, so modest sizes are fine


def _tags(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s or "")).strip()


def _meta(info, key):
    return _tags(((info.get("extmetadata") or {}).get(key) or {}).get("value", ""))


def _credit(info):
    artist = _meta(info, "Artist")[:40] or "Unknown author"
    lic = _meta(info, "LicenseShortName") or "free licence"
    return f"Photo: {artist} / Wikimedia Commons, {lic}"


def _relevant(query, p, info):
    """Every distinctive word of the query must appear in the file's title, description or categories."""
    toks = [t.lower() for t in re.findall(r"[A-Za-z]{3,}", query) if t.lower() not in GENERIC]
    if len(toks) < 2:        # one-word queries are ambiguous ('Muleta' gave a waterfall and a person): skip, use footage instead
        return False
    need = max(2, -(-len(toks) * 8 // 10))     # at least 80% of the distinctive words (and never fewer than 2)
    hay = " ".join([p.get("title", ""), _meta(info, "ImageDescription")]).lower()   # categories are too loose (a saw "tooth" matched teeth)
    return sum(t.rstrip("s") in hay for t in toks) >= need


def _search(query):
    params = {
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
        "gsrsearch": f"{query} filetype:bitmap", "gsrlimit": 20,
        "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 2400,
    }
    r = requests.get(API, params=params, headers=HEADERS, timeout=30)
    r.raise_for_status()
    pages = (r.json().get("query") or {}).get("pages") or {}
    return sorted(pages.values(), key=lambda p: p.get("index", 999))


def find_photo(query, path, used):
    """Download a good photo for `query` to `path`. Returns the credit text, or None if nothing suitable."""
    query = re.sub(r"[^\w\s\-']", " ", query or "").strip()
    if not query:
        return None
    tries = [query]
    words = query.split()
    if len(words) > 3:
        tries.append(" ".join(words[:3]))
    for q in tries:
        try:
            pages = _search(q)
        except Exception as e:
            print(f"[photo] search failed for '{q}': {str(e)[:150]}", flush=True)
            return None
        for p in pages:
            title = p.get("title", "")
            info = (p.get("imageinfo") or [{}])[0]
            if title in used or info.get("mime") not in ("image/jpeg", "image/png"):
                continue
            if any(b in title.lower() for b in BAD_WORDS):
                continue
            if not _relevant(q, p, info):
                continue
            if info.get("height", 0) < MIN_H or info.get("width", 0) < 900:
                continue
            nonfree = _meta(info, "NonFree").lower() == "true" or "fair use" in _meta(info, "LicenseShortName").lower()
            if nonfree:
                continue
            url = info.get("thumburl") or info.get("url")
            try:
                r = requests.get(url, headers=HEADERS, timeout=60)
                r.raise_for_status()
                if len(r.content) < 20000:
                    continue
                with open(path, "wb") as f:
                    f.write(r.content)
            except Exception as e:
                print(f"[photo] download failed: {str(e)[:150]}", flush=True)
                time.sleep(1)
                continue
            used.add(title)
            print(f"[photo] '{q}' -> {title}", flush=True)
            return _credit(info)
    return None
