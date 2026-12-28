"""Script writing + fact check through OpenRouter free models."""
import json
import os
import random
import re
import time

import requests

URL = "https://openrouter.ai/api/v1/chat/completions"
# Free model names change often. Override with the OPENROUTER_MODELS secret/variable
# (comma separated). Models are tried in order until one answers.
DEFAULT_MODELS = (
    "openrouter/free,"
    "meta-llama/llama-3.3-70b-instruct:free,"
    "google/gemma-3-27b-it:free,"
    "mistralai/mistral-small-3.2-24b-instruct:free"
)

FORMATS = [
    "a shocking SCALE comparison (how big, old, far, long or fast something really is, compared to something familiar)",
    "a WHAT-IF scenario that has a real, documented scientific answer",
    "the most DANGEROUS or scariest real thing about a place, animal, substance or event",
    "the surprising ORIGIN or hidden story behind an everyday thing",
    "a MYTH people believe that is actually wrong (state the myth, then the truth)",
    "an extreme RECORD (the biggest, oldest, deepest, hottest, fastest...)",
    "a bizarre but fully documented HISTORICAL event that sounds fake",
    "an ABSURD TRUE STORY where an unlikely loser or winner is the surprise, in the style of 'Australia Lost a War Against Birds'",
    "an ABSURD TRUE STORY where an unlikely loser or winner is the surprise, in the style of 'Australia Lost a War Against Birds'",
    "a bizarre but fully documented HISTORICAL event that sounds fake (a famous, funny, well-documented one)",
    "a FAMOUS HISTORIC MOMENT with real archive footage or photos (space missions, disasters, inventions, record-breaking feats) told from a surprising angle",
    "a FAMOUS HISTORIC MOMENT with real archive footage or photos (space missions, disasters, inventions, record-breaking feats) told from a surprising angle",
    "a MYSTERY that scientists still cannot fully explain (only documented facts, no speculation)",
]

SYSTEM = "You write accurate, punchy scripts for faceless YouTube Shorts. You reply with JSON only."

LENGTHS = [
    # (name, scenes, words, seconds, weight)
    ("quick", 5, "55-70", "22-30", 1),
    ("short", 8, "100-120", "35-45", 4),
    ("medium", 11, "140-165", "55-65", 3),
]

PROMPT = """Write a script for a YouTube Short that EXPLAINS a story properly (about {secs} seconds when spoken).

Video format for THIS video: {fmt}.
Topic: pick ONE surprising, well-documented fact from ANY area (history, science, space,
nature, animals, the human body, technology, ancient civilizations, geography, inventions,
mysteries that are actually documented...). Vary the area from video to video.
Do NOT reuse these recent topics:
{recent}

Rules:
- Structure every script as HOOK (shocking payoff-promise in line 1), PROOF (concrete evidence), TURN (a twist or
  reversal), ENDING (a line that loops back to the hook). Every scene must change what we see AND advance the story;
  cut any sentence that only explains without something new to show.
- Scene 1 MUST have an overlay of 2-4 words that states the hook (e.g. 'IT WAS A LIE', 'STOPPED BY SEAWATER').
- Narration style: a calm, authoritative BBC / Discovery Channel nature-documentary narrator. Measured, vivid,
  dramatic but never shouting; concrete scene-setting ('In 1932, on the plains of Western Australia...').
- Pick a NARROW, specific story (one named event, object, person-free mystery or experiment), not a broad subject:
  'The 1969 Great Molasses-style flood of one town' beats 'History of floods'.
- Only use facts you are highly confident are true and widely documented. Do not invent
  dates, numbers, names or quotes. If unsure about a detail, leave it out or pick another fact.
- Scene 1 is a HOOK of at most 10 words that opens a curiosity gap: a bold true claim or a question the
  viewer needs answered. Do NOT give the answer yet; reveal it from scene 3 onward and keep building tension.
  No greetings, no \"did you know\", no \"in this video\".
  Use a pattern interrupt: start with the most shocking, specific moment or a contradiction of common belief
  (e.g. 'Everything you were taught about X is wrong'), delivered in under 3 seconds. The hook must be honest
  and the video must answer it.
- The last scene ends with a punchy line OR a short question that invites an opinion in the comments
  (for example \"Would you have guessed that?\"). Make the last line flow back into the first line so the
  Short feels like a loop when it restarts. No \"subscribe\", no \"like\".
- Exactly {scenes} scenes. Each narration is 10-18 words (one or two short sentences). Total {words} words.
- Structure it like a mini documentary, not a list of facts: hook; who/where/when in one clear sentence;
  how it started with concrete details; the escalation or surprising turn; WHY it happened (the real cause or
  mechanism in plain words); what happened next or what it changed; the most striking final detail; and a
  short closing question that invites comments. Spread these beats across your scenes.
  Explain the reasons behind things (because..., which meant..., so...), do not just state facts.
- No filler: never pad with adverbs like 'silently', 'quietly', 'remarkably', 'astonishing', 'incredibly'.
  Every sentence must carry a concrete fact or a clear step of the explanation.
- For sizes, weights, ages and counts, use only figures that are widely documented and consistent across
  sources. If sources disagree, say 'estimated' and pick a different fact instead.
- Write every narration as natural spoken English with correct punctuation: commas in lists and between
  clauses, a full stop at the end of each sentence, and a question mark on the final question. The voice
  reads the punctuation, so missing commas make it sound rushed.
- Use simple everyday words a 12-year-old understands. No technical jargon (never words like
  'epithelium', 'amygdala', 'neurons'); explain with comparisons instead.
- Prefer facts with firm numbers or dates. Avoid statistics that scientists dispute or that are only
  rough estimates (for example 'a trillion scents', 'we use 10% of our brain', 'goldfish memory').
- Every scene adds something NEW. Never repeat the same idea. Build curiosity toward the last scene.
- Each scene has an image_prompt: ONE concrete visual (subject, setting, camera angle) for a
  3D animated image. English. No text in the image. No real living people.
  The image model knows nothing about the story: NAME the subject and describe what it looks like
  (for Venus say 'the planet Venus, a smooth pale-yellow cloud-covered globe, no rings and no moons').
  Never show the Moon or another planet unless that is the subject. Vary the camera angle between scenes.
- Each scene also has image_prompt_2: a DIFFERENT shot of the same subject (extreme close-up detail, dramatic
  low angle, or wide epic view) so the scene can cut between two shots. Same naming rules as image_prompt.
- Each scene also has footage_query (REQUIRED, never empty): 1-3 plain words you would type into a stock-video
  site (Pixabay) to get real footage that fits the scene, even if only loosely: 'forest trees', 'explosion smoke',
  'scientist laboratory', 'old book', 'night sky stars', 'ocean waves'. Prefer common visible things over rare
  names or places (use 'volcano eruption', not 'Mount Vesuvius 79 AD').
- Each scene also has footage_query_2: a DIFFERENT 1-3 word stock-video search for the same scene, using other
  common words (if footage_query is 'ship ocean', this could be 'sailing boat sea').
- Each scene also has archive_query: if real HISTORICAL or DOCUMENTARY VIDEO of the exact event or object that
  this scene talks about probably exists (NASA footage, newsreels, famous experiments), give its specific name
  in 2-5 words, such as 'Apollo 15 hammer feather', 'Great Molasses Flood', 'Hindenburg disaster', 'Tacoma
  Narrows Bridge collapse'. Otherwise "". Give it for as many scenes as honestly fit. NEVER generic ones like 'NASA footage' or 'old film': it must contain
  the proper name of the event, mission or object.
- Each scene may have graphic: an animated motion graphic INSTEAD of a photo, for at most 3 scenes per video and only
  where the narration states real dates, a count or a size comparison. Otherwise null. Exactly one of:
  {{"type": "timeline", "events": [["1917", "Radium factory opens"], ["1922", "First deaths"]]}} (2-4 events, in order),
  {{"type": "counter", "from": 0, "to": 21, "label": "people killed", "prefix": "", "suffix": ""}},
  {{"type": "bars", "items": [["Everest", 8.8], ["Mariana Trench", 10.9]], "unit": "km"}} (2-3 items),
  {{"type": "list", "title": "Symptoms", "items": ["Loose teeth", "Broken jaw", "Anaemia"]}} (2-4 short items the narration names),
  {{"type": "ring", "pct": 73, "label": "of the ocean unexplored"}} (a percentage the narration states).
  Use only numbers/dates you are sure about and that the narration of that scene actually says.
- Each scene also has overlay: a 1-3 word on-screen label for the key date, number or name in that scene
  (e.g. '1969', 'Apollo 15', '21 killed', '1.5 meters'), or "" if none. Use it on at least half of the scenes.
- Each scene also has a photo_query: the MOST SPECIFIC real, photographable thing that the narration of that
  scene names, 2-5 words, exactly as it would be titled on Wikipedia/Wikimedia Commons: for example
  'Mary Celeste ship', 'Armillaria ostoyae', 'Emu War Australia', 'Great Pyramid of Giza', 'magnetron',
  'Tunguska event forest'. Every scene needs a DIFFERENT photo_query naming the specific thing THAT scene's narration talks about
  (a different building, person-free object, place, artifact or event each time) - never the same query twice.
  Use "" when that scene names nothing photographable, and also when
  nothing real can be photographed (comparisons, hypotheticals, abstract ideas). Never name a living person.
{hint}
Return ONLY this JSON:
{{"topic": "short topic label",
  "title": "max 60 chars. A surprising contrast or absurd outcome, plain words, truthful (like 'Australia Lost a War Against Birds')",
  "description": "1-2 sentences",
  "tags": ["5 to 8 tags"],
  "scenes": [{{"narration": "...", "image_prompt": "...", "image_prompt_2": "...", "footage_query": "...", "footage_query_2": "...", "archive_query": "...", "graphic": null, "pictures": [1, 2], "overlay": "...", "photo_query": "..."}}]}}"""

VERIFY = """You are a fact-checker for a short educational video script.
Check ONLY for objectively false statements of fact: a wrong date, number, name, place or cause.
IGNORE style, wording, drama, vagueness, rounding (within about 10 percent), subjective phrases, and
anything you merely cannot confirm. When in doubt, the claim is fine.
Reply ONLY with JSON: {{"false_claims": ["each objectively false claim and the correct fact"]}}
Use an empty list if everything is fine.

SCRIPT:
{text}"""


def _free_models():
    """Ask OpenRouter which models are free RIGHT NOW (names go stale quickly). Biggest first."""
    override = (os.environ.get("OPENROUTER_MODELS") or "").strip()
    if override:
        return [m.strip() for m in override.split(",") if m.strip()]
    found = []
    try:
        r = requests.get("https://openrouter.ai/api/v1/models", timeout=30)
        r.raise_for_status()
        for m in r.json().get("data", []):
            mid = m.get("id", "")
            pr = m.get("pricing") or {}
            try:
                free = float(pr.get("prompt", 1)) == 0 and float(pr.get("completion", 1)) == 0
            except (TypeError, ValueError):
                free = False
            outs = (m.get("architecture") or {}).get("output_modalities") or ["text"]
            bad = any(x in mid.lower() for x in ("embed", "guard", "vision", "image", "audio", "-vl", "coder", "moderation"))
            if mid and free and outs == ["text"] and not bad and (m.get("context_length") or 0) >= 16000:
                nums = re.findall(r"(\d+(?:\.\d+)?)b", mid.lower())
                size = max((float(n) for n in nums), default=0.0)
                found.append((size, mid))
        found.sort(reverse=True)
        print(f"[script] {len(found)} free models available right now")
    except Exception as e:
        print(f"[script] could not list free models ({e}); using built-in list")
    ids = [mid for _, mid in found[:8]]
    for m in DEFAULT_MODELS.split(","):
        if m not in ids:
            ids.append(m)
    return ids


_END = [0.0]          # hard deadline for one _chat call, so rate limits can never stall a run for an hour
_DEAD = set()          # models that refused or were rate limited in this run: do not waste time on them again


def _chat(messages, temperature=0.9, timeout=90):
    """Tries every free model; if ALL fail (rate limits are often temporary) waits and tries the list again."""
    err = None
    _END[0] = time.time() + 480
    for rnd in range(3):
        if time.time() > _END[0]:
            break
        try:
            return _chat_once(messages, temperature, min(timeout, 50))
        except RuntimeError as e:
            err = e
            try:
                return _cloudflare_chat(messages, temperature)     # second free source when OpenRouter is rate limited
            except Exception as ce:
                print(f"[script] cloudflare fallback failed: {str(ce)[:150]}", flush=True)
            _DEAD.clear()
            print(f"[script] all models failed (round {rnd + 1}), waiting before retrying", flush=True)
            time.sleep(60)
    raise err or RuntimeError("chat deadline reached")


def _cloudflare_chat(messages, temperature=0.9):
    tok, acc = os.environ.get("CF_API_TOKEN"), os.environ.get("CF_ACCOUNT_ID")
    if not tok or not acc:
        raise RuntimeError("no Cloudflare credentials")
    for model in ("@cf/meta/llama-3.3-70b-instruct-fp8-fast", "@cf/meta/llama-3.1-8b-instruct"):
        r = requests.post(f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/{model}",
                          headers={"Authorization": f"Bearer {tok}"},
                          json={"messages": messages, "temperature": min(temperature, 0.7), "max_tokens": 4096, "response_format": {"type": "json_object"}}, timeout=120)
        if r.status_code == 200:
            res = (r.json().get("result") or {}).get("response") or ""
            if not isinstance(res, str):
                res = json.dumps(res)
            if res.strip():
                return "cloudflare/" + model, res
        print(f"[script] cloudflare {model}: HTTP {r.status_code}", flush=True)
    raise RuntimeError("cloudflare chat failed")


def _chat_once(messages, temperature=0.9, timeout=90):
    key = os.environ["OPENROUTER_API_KEY"]
    last = None
    for model in _free_models():
        if model in _DEAD:
            continue
        if time.time() > _END[0]:
            raise RuntimeError("chat deadline reached")
        for attempt in range(2):
            try:
                r = requests.post(
                    URL,
                    headers={
                        "Authorization": f"Bearer {key}",
                        "Content-Type": "application/json",
                        "HTTP-Referer": "https://github.com",
                        "X-Title": "nexxocaps-shorts",
                    },
                    json={"model": model, "messages": messages, "temperature": temperature},
                    timeout=timeout,
                )
                if r.status_code in (404, 400, 401, 403):
                    last = f"{model}: HTTP {r.status_code} {r.text[:150]}"
                    break  # model gone or request refused: do not retry this one
                if r.status_code == 429 or r.status_code >= 500:
                    last = f"{model}: HTTP {r.status_code}"
                    time.sleep(5 * (attempt + 1))
                    continue
                r.raise_for_status()
                content = r.json()["choices"][0]["message"]["content"]
                if content and content.strip():
                    return model, content
                last = f"{model}: empty reply"
            except Exception as e:  # network, bad payload...
                last = f"{model}: {str(e)[:200]}"
                time.sleep(2)
        _DEAD.add(model)
        print(f"[script] model failed, trying next: {last}", flush=True)
    raise RuntimeError(f"All OpenRouter models failed. Last error: {last}")


def _json_from(text):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    a, b = text.find("{"), text.rfind("}")
    if a == -1 or b == -1:
        raise ValueError("no JSON object in reply")
    return json.loads(text[a : b + 1])


def _validate(d):
    scenes = d.get("scenes")
    if not isinstance(scenes, list) or not 5 <= len(scenes) <= 16:
        raise ValueError("need 7-16 scenes")
    for s in scenes:
        if not str(s.get("narration", "")).strip() or not str(s.get("image_prompt", "")).strip():
            raise ValueError("scene missing narration or image_prompt")
    for s in scenes:
        s["photo_query"] = str(s.get("photo_query") or "").strip()[:60]
        s["overlay"] = str(s.get("overlay") or "").strip()[:22]
        from . import graphics as _g
        s["graphic"] = _g.clean(s["graphic"]) if isinstance(s.get("graphic"), dict) else None
        s["footage_query"] = str(s.get("footage_query") or "").strip()[:50]
        s["footage_query_2"] = str(s.get("footage_query_2") or "").strip()[:50]
        s["archive_query"] = str(s.get("archive_query") or "").strip()[:60]
        if len([w for w in re.findall(r"[A-Za-z0-9]{3,}", s["archive_query"].lower()) if w not in ("nasa", "footage", "video", "film", "old", "documentary", "historical", "archive", "newsreel")]) < 2:
            s["archive_query"] = ""
        s["image_prompt_2"] = str(s.get("image_prompt_2") or "").strip() or s["image_prompt"] + ", extreme close-up detail"
    words = sum(len(s["narration"].split()) for s in scenes)
    if not 50 <= words <= 250:
        raise ValueError(f"narration is {words} words, need 50-250")
    d["title"] = str(d.get("title", "")).strip()[:90] or "Did you know this?"
    d["description"] = str(d.get("description", "")).strip()
    d["topic"] = str(d.get("topic", d["title"])).strip()
    d["tags"] = [str(t).strip() for t in d.get("tags", []) if str(t).strip()][:10]
    return d


def _winners():
    """Titles of our best performing videos so far (from data/stats.json), as a style hint."""
    try:
        import pathlib
        d = json.loads((pathlib.Path(__file__).resolve().parent.parent / "data" / "stats.json").read_text())
        top = sorted(d.values(), key=lambda v: -v.get("views", 0))[:3]
        top = [v["title"] for v in top if v.get("views", 0) >= 30]
        return ("Our best performing Shorts so far: " + "; ".join(top) + ". Aim for similar appeal (famous moment, strong visuals) but a DIFFERENT topic.") if top else ""
    except Exception:
        return ""


def generate_script(recent_topics, hint=""):
    hint = (hint + " " + _winners()).strip()
    recent = "\n".join(f"- {t}" for t in recent_topics[-60:]) or "- (none yet)"
    name, nscenes, nwords, nsecs, _w = random.choices(LENGTHS, weights=[x[4] for x in LENGTHS])[0]
    print(f"[script] target length: {name} ({nsecs}s, {nscenes} scenes)")
    src = None
    if "MUST be" not in hint and os.environ.get("STORY_SOURCE", "1") == "1" and (os.environ.get("STORY_TITLE") or random.random() < 0.85):
        from . import stories
        src = stories.pick(recent_topics)
    if src:
        lines = "\n".join(f"[{c['n']}]{' (REAL VIDEO CLIP, ' + str(int(c['duration'])) + 's)' if c.get('kind') == 'video' else ''} {c['title'][:70]} - {c['desc'][:110]}" for c in src[2][:60])
        hint += (f"\nWrite about this specific story: '{src[0]}'. Use ONLY facts stated in this encyclopedia text (do not invent or "
                 f"add details) and set \"topic\" to exactly '{src[0]}'.\n"
                 "EXPLAIN IT PROPERLY: say who/where/when, what exactly happened, WHY it happened (the cause or mechanism, in plain words), "
                 "what happened afterwards and what is known today. At least two scenes must explain the cause. No unexplained jargon.\n"
                 "PAYOFF IS MANDATORY. The script must (1) open ONE concrete question or mystery in the first two scenes, "
                 "(2) build evidence, (3) deliver the ANSWER in the last third: the real cause, who or what was responsible, what was hidden or "
                 "discovered, and what changed because of it. If the case is genuinely unsolved, say so plainly and give the two leading explanations "
                 "and the specific reason neither is proven. Never end on sadness, a vague moral or 'we will never know' without those specifics. "
                 "For disasters: the exact cause, who knew about the danger, and the law, rule or design that changed afterwards.\n"
                 "REAL VIDEO CLIPS: items marked REAL VIDEO CLIP are genuine moving footage of this story. Bind one to a scene (as one of its "
                 "numbers in `pictures`, listed FIRST) ONLY if its title/caption shows exactly what that scene's narration describes. Use at most 3 clips, "
                 "never invent a match, and skip them if none fits.\n"
                 "REAL PICTURES: below is the list of real pictures we have. Write the story so it can be SHOWN with them. For every scene add "
                 "\"pictures\": [2 or 3 numbers] of pictures that literally show what that scene's narration says; use each picture at most once "
                 "in the whole video; never use a picture that does not fit.\n"
                 f"--- AVAILABLE PICTURES ---\n{lines}\n--- SOURCE TEXT ---\n{src[1]}\n--- END ---")
    prompt = PROMPT.format(recent=recent, hint=(hint + "\n") if hint else "", fmt=random.choice(FORMATS),
                           scenes=nscenes, words=nwords, secs=nsecs)
    err = None
    for attempt in range(4):
        model, text = _chat(
            [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]
        )
        try:
            d = _validate(_json_from(text))
            if src:
                d["topic"] = src[0]
                d["source_text"] = src[1]
                d["catalog"] = _assign_pictures(d, src[2])
            if src and not _has_payoff(d) and attempt < 3:
                raise ValueError("no clear question and answer (payoff)")
            if src:
                d = _polish(d)
                d = _best_title(d)
            print(f"[script] '{d['title']}' written by {model}")
            return d
        except Exception as e:
            err = e
            print(f"[script] bad output ({e}), retrying")
    raise RuntimeError(f"Could not get a valid script: {err}")


JUDGE = """You are a strict YouTube Shorts editor. Read this script.
Answer with JSON only: {{"question": "<the one open question the video raises>", "answer": "<the specific answer or explanation it gives, or 'none'>", "has_payoff": true|false, "boring": true|false}}
has_payoff is true ONLY if the video raises a clear question AND gives a concrete answer (a cause, a culprit, a discovery, a consequence) or states exactly why the case is unsolved.
boring is true if it is a bland recap of facts with no tension.

{text}"""


def _has_payoff(d):
    text = d["title"] + "\n" + "\n".join(s["narration"] for s in d["scenes"])
    try:
        _, reply = _chat([{"role": "user", "content": JUDGE.format(text=text)}], temperature=0.1)
        j = _json_from(reply)
        ok = bool(j.get("has_payoff")) and not j.get("boring") and str(j.get("answer", "none")).lower() != "none"
        print(f"[script] editor check: payoff={ok} q={str(j.get('question'))[:90]!r} a={str(j.get('answer'))[:90]!r}", flush=True)
        return ok
    except Exception as e:
        print(f"[script] editor check unavailable ({e}); continuing", flush=True)
        return True


POLISH = """You are a documentary scriptwriter. Rewrite this YouTube Short script so it is read aloud by a calm, gripping narrator.
Rules: keep EXACTLY {n} narrations in the same order with the same facts (add NO new facts, change no numbers or names).
Each narration is 1-2 spoken sentences, 12-22 words, full sentences with a subject and verb (never a bullet fragment like 'Built by X in 1957').
Use tension and plain cause-and-effect words (because, so, but, until). Open with a gripping, specific first line.
The final line must land the real twist or consequence, not a generic question.
Also give a punchy title of at most 7 words that promises the payoff.
Example of the voice: 'They knew the mountain was moving. They filled the reservoir anyway. And on one October night, it fell.'

TITLE: {title}
NARRATIONS:
{lines}

Reply with JSON only: {{"title": "...", "narrations": ["...", ...]}}"""


def _polish(d):
    n = len(d["scenes"])
    lines = "\n".join(f"{i + 1}. {s['narration']}" for i, s in enumerate(d["scenes"]))
    try:
        _, reply = _chat([{"role": "user", "content": POLISH.format(n=n, title=d["title"], lines=lines)}], temperature=0.7)
        j = _json_from(reply)
        nar = [str(x).strip() for x in j.get("narrations", [])]
        if len(nar) != n or any(len(x.split()) < 8 or len(x.split()) > 32 for x in nar):
            raise ValueError("rewrite had wrong shape")
        for sc, t in zip(d["scenes"], nar):
            sc["narration"] = t
        t = str(j.get("title", "")).strip()
        if 2 <= len(t.split()) <= 10:
            d["title"] = t
        print("[script] narration polished", flush=True)
    except Exception as e:
        print(f"[script] polish skipped ({str(e)[:80]})", flush=True)
    return d


TITLES = """Write 6 alternative YouTube Shorts titles for this video, then pick the single strongest.
Strong = specific, under 60 characters, creates a curiosity gap that the video answers, no clickbait lies, no ALL CAPS, no hashtags.
Video script:
{text}

Reply with JSON only: {{"options": ["...", "..."], "best": "..."}}"""


def _best_title(d):
    text = d["title"] + "\n" + "\n".join(s["narration"] for s in d["scenes"])
    try:
        _, reply = _chat([{"role": "user", "content": TITLES.format(text=text)}], temperature=0.8)
        t = str(_json_from(reply).get("best", "")).strip().strip('"')
        if 12 <= len(t) <= 70 and t.upper() != t:
            print(f"[script] title: {d['title']!r} -> {t!r}", flush=True)
            d["title"] = t
    except Exception as e:
        print(f"[script] title pass skipped ({str(e)[:60]})", flush=True)
    return d


def _assign_pictures(d, cat):
    """Validates the writer's picture choices (each picture once) and tops scenes up to 2+ pictures of the same story."""
    by_n = {c["n"]: c for c in cat}
    used = set()
    for s in d["scenes"]:
        ids = []
        for n in s.get("pictures") or []:
            try:
                n = int(n)
            except Exception:
                continue
            if n in by_n and n not in used and n not in ids:
                ids.append(n)
        s["pictures"] = ids[:3]
        used.update(s["pictures"])
    words = lambda x: {w.lower() for w in re.findall(r"[A-Za-z]{4,}", x)}
    for s in d["scenes"]:
        while len(s["pictures"]) < 2:
            rest = [c for c in cat if c["n"] not in used and c.get("kind") != "video"]
            if not rest:
                break
            nar = words(s["narration"])
            best = max(rest, key=lambda c: len(nar & words(c["title"] + " " + c["desc"])))
            s["pictures"].append(best["n"])
            used.add(best["n"])
    return cat


def verify_facts(script):
    """Second pass: ask a model to find objectively false claims. Returns (ok, issues)."""
    text = script["title"] + "\n" + "\n".join(s["narration"] for s in script["scenes"])
    if script.get("source_text"):
        text = "REFERENCE (trusted encyclopedia text; claims that match it are TRUE):\n" + script["source_text"] + "\n\nSCRIPT TO CHECK:\n" + text
    try:
        for _ in range(2):
            _, reply = _chat([{"role": "user", "content": VERIFY.format(text=text)}], temperature=0.1)
            try:
                d = _json_from(reply)
                issues = [str(i) for i in d.get("false_claims", []) if str(i).strip()]
                return (not issues), issues
            except Exception:
                if re.search(r'"false_claims"\s*:\s*\[\s*\]', reply):
                    return True, []
        raise ValueError("no readable verdict from the fact-checker")
    except Exception as e:
        # Verifier unavailable: do not block the daily post, but say so in the log.
        print(f"[script] fact check unavailable ({e}); continuing without it")
        return True, []
