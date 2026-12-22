"""Real, specific stories instead of generic AI trivia: articles from Wikipedia's curated 'Unusual articles' list,
with the encyclopedia text handed to the writer as the only source (more specific AND more accurate)."""
import random

import requests

API = "https://en.wikipedia.org/w/api.php"
HEADERS = {"User-Agent": "UntoldMomentsShorts/1.0 (educational Shorts channel)"}
LISTS = ["Wikipedia:Unusual articles"]


def _candidates():
    out = []
    for page in LISTS:
        params = {"action": "query", "format": "json", "titles": page, "prop": "links", "pllimit": "max", "plnamespace": 0}
        while True:
            r = requests.get(API, params=params, headers=HEADERS, timeout=30).json()
            for p in (r.get("query") or {}).get("pages", {}).values():
                out += [l["title"] for l in p.get("links", [])]
            if "continue" not in r:
                break
            params.update(r["continue"])
    return out


def pick(used_topics):
    """Returns (title, extract) of an unused, story-like article, or None."""
    try:
        used = " ".join(t.lower() for t in used_topics)
        cands = [c for c in _candidates() if c.lower() not in used and not c.lower().startswith(("list of", "timeline of", "index of"))]
        random.shuffle(cands)
        for title in cands[:25]:
            r = requests.get(API, params={"action": "query", "format": "json", "prop": "extracts|pageprops", "explaintext": 1,
                                          "exchars": 3800, "titles": title, "redirects": 1}, headers=HEADERS, timeout=30).json()
            for p in (r.get("query") or {}).get("pages", {}).values():
                text = (p.get("extract") or "").strip()
                if len(text) > 1500 and "disambiguation" not in str(p.get("pageprops", {})):
                    print(f"[story] source article: {title}", flush=True)
                    return title, text
    except Exception as e:
        print(f"[story] source unavailable: {str(e)[:120]}", flush=True)
    return None
