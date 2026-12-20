"""Checks with a free vision model (Cloudflare Workers AI) that a picture really shows what the narrator is talking about."""
import base64
import os
import subprocess

import requests

MODEL = "@cf/meta/llama-3.2-11b-vision-instruct"
_BROKEN = [0]


def _frame(path):
    """A still image for a photo, or the middle frame for a video clip."""
    p = str(path)
    if p.lower().endswith((".mp4", ".webm", ".mov")):
        out = p + ".frame.jpg"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "1.5", "-i", p, "-frames:v", "1", "-vf", "scale=512:-2", out],
                       timeout=60)
        return out
    out = p + ".small.jpg"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", p, "-vf", "scale=512:-2", "-frames:v", "1", out], timeout=60)
    return out


def matches(path, subject, narration=""):
    """True / False, or None when the checker is unavailable (then the picture is accepted)."""
    acc, tok = os.environ.get("CF_ACCOUNT_ID"), os.environ.get("CF_API_TOKEN")
    if not acc or not tok or _BROKEN[0] >= 3:
        return None
    try:
        img = open(_frame(path), "rb").read()
        prompt = (f"Is this picture CLEARLY UNRELATED to: {subject}? Old archive photos, people, places, objects, documents and "
                  "scenes that could plausibly illustrate that subject count as related. Answer with exactly one word, yes or no.")
        r = requests.post(f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/{MODEL}",
                          headers={"Authorization": "Bearer " + tok},
                          json={"messages": [{"role": "user", "content": [
                              {"type": "text", "text": prompt},
                              {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(img).decode()}}]}],
                              "max_tokens": 8}, timeout=90)
        if r.status_code != 200:
            _BROKEN[0] += 1
            print(f"[verify] unavailable (HTTP {r.status_code}): {r.text[:120]}", flush=True)
            return None
        res = r.json().get("result") or {}
        ans = (((res.get("choices") or [{}])[0].get("message") or {}).get("content") or res.get("response") or "").strip().lower()
        print(f"[verify] '{subject}' -> {ans[:20]}", flush=True)
        if ans.startswith("yes"):       # yes = clearly unrelated
            return False
        if ans.startswith("no"):
            return True
        return None
    except Exception as e:
        _BROKEN[0] += 1
        print(f"[verify] error: {str(e)[:120]}", flush=True)
        return None
