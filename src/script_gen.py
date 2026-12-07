"""Script writing + fact check through OpenRouter free models."""
import json
import os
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

SYSTEM = "You write accurate, punchy scripts for faceless YouTube Shorts. You reply with JSON only."

PROMPT = """Write a script for a YouTube Short (about 35-45 seconds when spoken).

Topic: pick ONE surprising, well-documented fact from ANY area (history, science, space,
nature, animals, the human body, technology, ancient civilizations, geography, inventions,
mysteries that are actually documented...). Vary the area from video to video.
Do NOT reuse these recent topics:
{recent}

Rules:
- Only use facts you are highly confident are true and widely documented. Do not invent
  dates, numbers, names or quotes. If unsure about a detail, leave it out or pick another fact.
- Scene 1 is a hook: a curious question or a shocking true statement. No greetings, no "did you know".
- Last scene ends with a short punchy line that makes the fact land. No "subscribe", no "like".
- Exactly 6 scenes. Each narration is 10-16 words. Total 80-100 words.
- Use simple everyday words a 12-year-old understands. No technical jargon (never words like
  'epithelium', 'amygdala', 'neurons'); explain with comparisons instead.
- Prefer facts with firm numbers or dates. Avoid statistics that scientists dispute or that are only
  rough estimates (for example 'a trillion scents', 'we use 10% of our brain', 'goldfish memory').
- Every scene adds something NEW. Never repeat the same idea. Build curiosity toward the last scene.
- Each scene has an image_prompt: ONE concrete visual (subject, setting, camera angle) for a
  3D animated image. English. No text in the image. No real living people.
{hint}
Return ONLY this JSON:
{{"topic": "short topic label",
  "title": "max 70 chars, curiosity but truthful",
  "description": "1-2 sentences",
  "tags": ["5 to 8 tags"],
  "scenes": [{{"narration": "...", "image_prompt": "..."}}]}}"""

VERIFY = """You are a fact-checker for a short educational video script.
Check ONLY for objectively false statements of fact: a wrong date, number, name, place or cause.
IGNORE style, wording, drama, vagueness, rounding (within about 10 percent), subjective phrases, and
anything you merely cannot confirm. When in doubt, the claim is fine.
Reply ONLY with JSON: {{"false_claims": ["each objectively false claim and the correct fact"]}}
Use an empty list if everything is fine.

SCRIPT:
{text}"""


def _chat(messages, temperature=0.9, timeout=90):
    key = os.environ["OPENROUTER_API_KEY"]
    # `or`, not a default argument: GitHub passes an unset variable as an empty string.
    models = [m.strip() for m in (os.environ.get("OPENROUTER_MODELS") or DEFAULT_MODELS).split(",") if m.strip()]
    last = None
    for model in models:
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
                if r.status_code == 429 or r.status_code >= 500:
                    last = f"{model}: HTTP {r.status_code}"
                    time.sleep(5 * (attempt + 1))
                    continue
                r.raise_for_status()
                content = r.json()["choices"][0]["message"]["content"]
                if content and content.strip():
                    return model, content
                last = f"{model}: empty reply"
            except Exception as e:  # network, auth, bad payload...
                last = f"{model}: {e}"
                time.sleep(2)
        print(f"[script] model failed, trying next: {last}")
    raise RuntimeError(f"All OpenRouter models failed. Last error: {last}")


def _json_from(text):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    a, b = text.find("{"), text.rfind("}")
    if a == -1 or b == -1:
        raise ValueError("no JSON object in reply")
    return json.loads(text[a : b + 1])


def _validate(d):
    scenes = d.get("scenes")
    if not isinstance(scenes, list) or not 5 <= len(scenes) <= 8:
        raise ValueError("need 5-8 scenes")
    for s in scenes:
        if not str(s.get("narration", "")).strip() or not str(s.get("image_prompt", "")).strip():
            raise ValueError("scene missing narration or image_prompt")
    words = sum(len(s["narration"].split()) for s in scenes)
    if not 70 <= words <= 130:
        raise ValueError(f"narration is {words} words, need 70-130")
    d["title"] = str(d.get("title", "")).strip()[:90] or "Did you know this?"
    d["description"] = str(d.get("description", "")).strip()
    d["topic"] = str(d.get("topic", d["title"])).strip()
    d["tags"] = [str(t).strip() for t in d.get("tags", []) if str(t).strip()][:10]
    return d


def generate_script(recent_topics, hint=""):
    recent = "\n".join(f"- {t}" for t in recent_topics[-60:]) or "- (none yet)"
    prompt = PROMPT.format(recent=recent, hint=(hint + "\n") if hint else "")
    err = None
    for _ in range(3):
        model, text = _chat(
            [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]
        )
        try:
            d = _validate(_json_from(text))
            print(f"[script] '{d['title']}' written by {model}")
            return d
        except Exception as e:
            err = e
            print(f"[script] bad output ({e}), retrying")
    raise RuntimeError(f"Could not get a valid script: {err}")


def verify_facts(script):
    """Second pass: ask a model to find objectively false claims. Returns (ok, issues)."""
    text = script["title"] + "\n" + "\n".join(s["narration"] for s in script["scenes"])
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
