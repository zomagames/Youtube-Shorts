"""Real, specific stories instead of generic AI trivia: articles from Wikipedia's curated 'Unusual articles' list,
with the encyclopedia text handed to the writer as the only source (more specific AND more accurate)."""
import os
import re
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


CURATED = """Vela incident|Dyatlov Pass incident|Mary Celeste|Flannan Isles Lighthouse|Roanoke Colony|Voynich manuscript|Wow! signal|Taos Hum|Hessdalen lights|Phoenix Lights|Rendlesham Forest incident|Kecksburg UFO incident|Tunguska event|Great Molasses Flood|Halifax Explosion|Hindenburg disaster|Bhopal disaster|Texas City disaster|Lake Nyos|Chernobyl disaster|Kyshtym disaster|Ourang Medan|SS Baychimo|Carroll A. Deering|USS Cyclops (AC-5)|Flight 19|Amelia Earhart|Dancing plague of 1518|Tanganyika laughter epidemic|Hat Man|Kryptos|Zodiac Killer|Cicada 3301|Beale ciphers|Oak Island Money Pit|Antikythera mechanism|Baghdad Battery|Piri Reis map|Nazca Lines|Sacsayhuaman|Gobekli Tepe|Longyou Caves|Bermuda Triangle|Mothman|Lake Lanier|Sodder children disappearance|D. B. Cooper|Max Headroom signal hijacking|Lead Masks Case|Isdal Woman|Tamam Shud case|Somerton Man|Green children of Woolpit|Cottingley Fairies|Piltdown Man|Cardiff Giant|Fiji mermaid|Toynbee tiles|Lost Dutchman's Gold Mine|Amber Room|Library of Alexandria|Lost Colony of Roanoke|Jersey Devil|Dyatlov|Yonaguni Monument|Mount Erebus disaster|Apollo 13|Apollo 12|Chelyabinsk meteor|Carrington Event|Krakatoa|Year Without a Summer|Mount Tambora|Tay Bridge disaster|Tacoma Narrows Bridge (1940)|Quebec Bridge|St. Francis Dam|Johnstown Flood|Banqiao Dam|Vajont Dam|Aberfan disaster|Winnipeg General Strike|Operation Northwoods|Project Azorian|Glomar Explorer|Operation Mincemeat|Ghost Army|Christmas truce|Tsar Bomba|Castle Bravo|Davy Crockett (nuclear device)|Palomares incident|1961 Goldsboro B-52 crash|1983 Soviet nuclear false alarm incident|Stanislav Petrov|Vasily Arkhipov|Cuban Missile Crisis|Able Archer 83|Norwegian rocket incident|Lunar Orbiter 1|Pale Blue Dot|Voyager Golden Record|Pioneer plaque|Arecibo message|Bloop|SOSUS|Lake Vostok|Mel's Hole|Kola Superdeep Borehole|Door to Hell|Darvaza gas crater|Centralia mine fire|Berkeley Pit|Mount Weather|Area 51|Roswell incident|Project Mogul|Operation Paperclip|Unit 731|MKUltra|Project Sunshine|Radium Girls|Triangle Shirtwaist Factory fire|Cocoanut Grove fire|Iroquois Theatre fire|Great Smog of London|Donora smog|Minamata disease|Love Canal|Times Beach, Missouri|Hawk's Nest Tunnel disaster|Lake Peigneur|Kursk submarine disaster|K-129|USS Thresher (SSN-593)|USS Scorpion (SSN-589)|Andrea Doria|SS Edmund Fitzgerald|MV Wilhelm Gustloff|Vasa (ship)|Mary Rose|Tek Sing|Batavia (1628 ship)|Nuestra Senora de Atocha|Whydah Gally|Lusitania|Carpathia|Californian incident|Dancing mania|Kitty Genovese|Phineas Gage|Anneliese Michel|Tarrare|Eyam plague|Great Fire of London|Great Chicago Fire|Peshtigo fire|Toledo War|Pig War (1859)|War of Jenkins' Ear|Emu War|Great Sparrow Campaign|Cadaver Synod|Defenestrations of Prague|Tulip mania|South Sea Bubble|Panic of 1907|Great Stink|Great Hanoi Rat Massacre|Operation Vegetarian|Black Death in England|Plague of Justinian|Spanish flu|Typhoid Mary|Cursed Oak Island|Sutton Hoo|Terracotta Army|Tutankhamun|KV55|Ice Maiden|Otzi|Tollund Man|Lindow Man|Cheddar Man|Kennewick Man|Mungo Man|Antikythera|Rongorongo|Easter Island|Pitcairn Island|Mary Rose|Sarah Winchester|Winchester Mystery House|Hope Diamond|Koh-i-Noor|Stone of Scone|Honjo Masamune|Dreadnought hoax|Orson Welles|The War of the Worlds (1938 radio drama)|Marfa lights|Brown Mountain Lights|Min Min light|Skinwalker Ranch|Hinterkaifeck|Bell Witch|Enfield poltergeist|Amityville|Borley Rectory|Brocken spectre|Fata Morgana (mirage)|Ball lightning|Spontaneous human combustion|Sprites (lightning)|Blood falls|Boiling Lake|Catatumbo lightning|Moeraki Boulders|Giant's Causeway|Door to Hell|Racetrack Playa|Sailing stones|Richat Structure|Eye of the Sahara|Blue Hole (Belize)|Dead Sea scrolls|Shroud of Turin|Ark of the Covenant|Holy Grail|Spear of Destiny|Lost City of Z|Percy Fawcett|Colonel Percy Fawcett|Atlantis|Lemuria|Mu (lost continent)|El Dorado|Lost Cosmonauts|Lost cosmonauts|Soyuz 1|Soyuz 11|Apollo 1|Challenger disaster|Columbia disaster|Space Shuttle Challenger|Hubble Space Telescope|Luna 2|Mars Climate Orbiter|Beresheet|Mars Polar Lander|Phobos-Grunt|Kosmos 482|Skylab|Mir|Gemini 8|Apollo 8|Apollo 11 mission|Black Knight satellite|Wow signal""".split("|")


def _candidates():
    out = []
    if random.random() < 0.8:
        c = list(dict.fromkeys(CURATED))
        print(f"[story] {len(c)} curated mystery/disaster topics", flush=True)
        return c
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


VIDEO_EXT = (".webm", ".ogv", ".mp4", ".mpg", ".mpeg", ".mov")


def _videos(title):
    """Real moving footage that belongs to the story itself: video files used in its Wikipedia article or filed in its Commons category."""
    names = []
    try:
        r = _get(API, params={"action": "query", "format": "json", "prop": "images", "imlimit": 200, "titles": title, "redirects": 1}).json()
        for p in (r.get("query") or {}).get("pages", {}).values():
            names += [i["title"] for i in p.get("images", []) if i["title"].lower().endswith(VIDEO_EXT)]
        r = requests.get("https://commons.wikimedia.org/w/api.php", headers=HEADERS, timeout=30,
                         params={"action": "query", "format": "json", "list": "categorymembers", "cmtitle": "Category:" + title,
                                 "cmtype": "file", "cmlimit": 60}).json()
        names += [m["title"] for m in (r.get("query") or {}).get("categorymembers", []) if m["title"].lower().endswith(VIDEO_EXT)]
    except Exception:
        return []
    out = []
    for i in range(0, len(names[:30]), 20):
        try:
            r = requests.get("https://commons.wikimedia.org/w/api.php", headers=HEADERS, timeout=30,
                             params={"action": "query", "format": "json", "titles": "|".join(names[i:i + 20]), "prop": "imageinfo",
                                     "iiprop": "url|size|mime|extmetadata"}).json()
        except Exception:
            continue
        for p in (r.get("query") or {}).get("pages", {}).values():
            info = (p.get("imageinfo") or [{}])[0]
            dur = float(info.get("duration") or 0)
            if not info.get("url") or dur < 4 or dur > 900 or info.get("size", 0) > 120_000_000:
                continue
            if any(b in p.get("title", "").lower() for b in ("animation", "diagram", "simulation", "trailer", "interview", "lecture")):
                continue
            from . import stock
            if stock._meta(info, "NonFree").lower() == "true":
                continue
            out.append({"id": "v:" + p["title"], "kind": "video", "url": info["url"], "title": p["title"][5:], "duration": dur,
                        "desc": re.sub(r"<[^>]+>", "", stock._meta(info, "ImageDescription")).strip(),
                        "credit": stock._credit(info), "source": "Wikimedia Commons"})
    return out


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
    vids = _videos(title)
    if vids:
        print(f"[story] '{title}': {len(vids)} real video clips of the event", flush=True)
    add(vids, True)
    for k, it in enumerate(items):
        it["n"] = k + 1
        it.setdefault("desc", "")
    return items


def pick(used_topics, min_pictures=18):
    """Returns (title, extract) of an unused, story-like article, or None."""
    forced = os.environ.get("STORY_TITLE", "").strip()
    try:
        if forced:
            r = _get(API, params={"action": "query", "format": "json", "prop": "extracts", "explaintext": 1, "titles": forced, "redirects": 1}).json()
            for p in (r.get("query") or {}).get("pages", {}).values():
                text = (p.get("extract") or "").strip()[:3800]
                cat = catalog(forced)
                print(f"[story] forced '{forced}': extract {len(text)} chars, {len(cat)} pictures", flush=True)
                if len(text) > 800 and sum(1 for c in cat if c.get('kind') != 'video') >= 8:
                    return forced, text, cat
            return None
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
                    if sum(1 for c in cat if c.get('kind') != 'video') >= min_pictures:
                        return title, text, cat
    except Exception as e:
        print(f"[story] source unavailable: {str(e)[:120]}", flush=True)
    return None
