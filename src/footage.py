"""Topic-specific real stock footage from Pexels (free licence, no credit required)."""
import os
import re

import requests

API = "https://api.pexels.com/videos/search"
GENERIC = {"the", "a", "an", "of", "in", "on", "at", "and", "with", "view", "footage", "video", "close", "up", "shot"}


def _tokens(q):
    return [t.lower().rstrip("s") for t in re.findall(r"[A-Za-z]{3,}", q) if t.lower() not in GENERIC]


def find_clip(query, path, used, min_s=4):
    """Download a portrait clip matching `query` to `path`. Returns a credit string or None."""
    key = os.environ.get("PEXELS_API_KEY")
    query = re.sub(r"[^\w\s\-']", " ", query or "").strip()
    if not key or not query:
        return None
    toks = _tokens(query)
    for q in (query, " ".join(query.split()[:2])):
        try:
            r = requests.get(API, params={"query": q, "orientation": "portrait", "per_page": 20, "size": "medium"},
                             headers={"Authorization": key}, timeout=30)
            r.raise_for_status()
            vids = r.json().get("videos", [])
        except Exception as e:
            print(f"[footage] search failed for '{q}': {str(e)[:120]}", flush=True)
            return None
        for v in vids:
            vid = v.get("id")
            slug = (v.get("url") or "").lower()          # e.g. .../video/waves-crashing-on-rocks-1234/
            if vid in used or v.get("duration", 0) < min_s:
                continue
            if toks and not all(t in slug for t in toks[:2]):   # the clip's own title must mention the subject
                continue
            files = [f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("height", 0) >= 1280]
            files.sort(key=lambda f: f.get("height", 0))
            if not files:
                continue
            try:
                d = requests.get(files[0]["link"], timeout=120)
                d.raise_for_status()
                if len(d.content) < 100000:
                    continue
                open(path, "wb").write(d.content)
            except Exception as e:
                print(f"[footage] download failed: {str(e)[:120]}", flush=True)
                continue
            used.add(vid)
            print(f"[footage] '{q}' -> {slug}", flush=True)
            return f"Footage: {(v.get('user') or {}).get('name', 'Pexels')} / Pexels"
    return None
