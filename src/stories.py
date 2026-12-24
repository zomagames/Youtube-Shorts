"""Real, specific stories instead of generic AI trivia: articles from Wikipedia's curated 'Unusual articles' list,
with the encyclopedia text handed to the writer as the only source (more specific AND more accurate)."""
import random

import requests

API = "https://en.wikipedia.org/w/api.php"
HEADERS = {"User-Agent": "UntoldMomentsShorts/1.0 (https://github.com/zomagames/Youtube-Shorts; educational Shorts channel) python-requests"}
LISTS = ["Wikipedia:Unusual articles"]
# mysteries and disasters get the most views on this channel (Vela flash 771, Tunguska 367), so lean on them
MYSTERY_LISTS = ["List of unexplained disappearances", "List of unexplained sounds", "List of industrial disasters",
                 "List of archaeological hoaxes", "List of lost ships", "List of ghost ships", "List of missing aircraft",
                 "List of mysterious deaths", "List of unsolved problems in physics", "List of historical anomalies"]


def _get(url, **kw):
    """GET with backoff: Wikimedia answers 429 to busy shared runner IPs."""
    import time

    for n in range(5):
        r = requests.get(url, headers=HEADERS, timeout=30, **kw)
        if r.status_code != 429:
            return r
        time.sleep(6 * (n + 1))
    return r


def _candidates():
    out = []
    pages = random.sample(MYSTERY_LISTS, 3) if random.random() < 0.7 else []
    for page in pages + LISTS:
        try:
            resp = _get(API, params={"action": "parse", "format": "json", "page": page, "prop": "links", "redirects": 1})
            if resp.status_code != 200 or not resp.text.lstrip().startswith("{"):
                raise RuntimeError(f"HTTP {resp.status_code}")
            links = (resp.json().get("parse") or {}).get("links") or []
            got = [l["*"] for l in links if l.get("ns") == 0 and "exists" in l]
        except Exception as e:
            if page in LISTS:
                raise
            print(f"[story] list '{page}' skipped: {str(e)[:80]}", flush=True)
            continue
        print(f"[story] list '{page}': {len(got)} links", flush=True)
        out += got
    print(f"[story] {len(out)} candidate articles on the unusual-articles list", flush=True)
    return out


def _tokens(s):
    import re

    return {w.lower() for w in re.findall(r"[A-Za-z]{4,}", s)} - {"file", "with", "from", "that", "this", "and", "the"}


def catalog(title):
    """Captioned real pictures about the story: the article's own images, its Commons category, and tightly filtered searches."""
    from . import pool as P

    items, seen = [], set()

    def add(lst, trusted):
        for it in lst:
            if it["id"] in seen:
                continue
            if not trusted:
                want = _tokens(title)
                have = _tokens(it.get("title", "") + " " + it.get("desc", it.get("text", "")))
                if not want or len(want & have) < max(1, len(want) // 2):
                    continue
            seen.add(it["id"])
            items.append(it)

    add(P._wikipedia(title), True)
    try:
        r = requests.get("https://commons.wikimedia.org/w/api.php", headers=HEADERS, timeout=30,
                         params={"action": "query", "format": "json", "list": "categorymembers", "cmtitle": "Category:" + title,
                                 "cmtype": "file", "cmlimit": 60}).json()
        add(P._commons_items([m["title"] for m in (r.get("query") or {}).get("categorymembers", [])]), True)
    except Exception:
        pass
    add(P._commons_search(title), False)
    add(P._loc(title), False)
    add(P._openverse(title), False)
    for k, it in enumerate(items):
        it["n"] = k + 1
        it.setdefault("desc", "")
    return items


def pick(used_topics, min_pictures=18):
    """Returns (title, extract) of an unused, story-like article, or None."""
    try:
        used = " ".join(t.lower() for t in used_topics)
        cands = [c for c in _candidates() if c.lower() not in used and not c.lower().startswith(("list of", "timeline of", "index of"))]
        bad = ("wikipedia", "wiki", "sex", "nut november", "underwear", "dragon", "lesbian", "gay", "porn", "trump", "nazi", "rape", "suicide", "erotic", "fetish", "penis", "vagin", "kill", "murder", "syndrome", "list of", "country", "united states", "world war")
        cands = [c for c in cands if not any(b in c.lower() for b in bad)]
        random.shuffle(cands)
        for title in cands[:45]:
            r = _get(API, params={"action": "query", "format": "json", "prop": "extracts|pageprops", "explaintext": 1,
                                  "titles": title, "redirects": 1}).json()
            for p in (r.get("query") or {}).get("pages", {}).values():
                text = (p.get("extract") or "").strip()[:3800]
                print(f"[story] try '{title}': extract {len(text)} chars", flush=True)
                if len(text) > 1500 and "disambiguation" not in str(p.get("pageprops", {})):
                    cat = catalog(title)
                    print(f"[story] '{title}': {len(cat)} captioned pictures available", flush=True)
                    if len(cat) >= min_pictures:
                        return title, text, cat
    except Exception as e:
        print(f"[story] source unavailable: {str(e)[:120]}", flush=True)
    return None
