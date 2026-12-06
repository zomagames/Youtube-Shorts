"""Free 3D-style image generation. Tries Cloudflare Workers AI first, then Pollinations."""
import base64
import os
import re
import time
from urllib.parse import quote

import requests

from .config import IMAGE_STYLE

CF_MODEL = "@cf/black-forest-labs/flux-1-schnell"


def _cloudflare(prompt, path, seed):
    acct, token = os.environ.get("CF_ACCOUNT_ID"), os.environ.get("CF_API_TOKEN")
    if not (acct and token):
        raise RuntimeError("CF_ACCOUNT_ID / CF_API_TOKEN not set")
    url = f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{CF_MODEL}"
    prompt = re.sub(r"\.{2,}", ".", prompt)[:2000]
    last = None
    # Try the documented parameters first, then the bare minimum.
    for body in ({"prompt": prompt, "steps": 4}, {"prompt": prompt}):
        r = requests.post(url, headers={"Authorization": f"Bearer {token}"}, json=body, timeout=45)
        if r.status_code == 200:
            data = r.json()
            b64 = (data.get("result") or {}).get("image") or data.get("image")
            if not b64:
                raise RuntimeError(f"no image in Cloudflare reply: {str(data)[:200]}")
            with open(path, "wb") as f:
                f.write(base64.b64decode(b64))
            return
        last = f"HTTP {r.status_code}: {r.text[:300]}"  # show Cloudflare's own explanation
        if r.status_code not in (400, 422):
            break
    raise RuntimeError(last)


def _pollinations(prompt, path, seed):
    time.sleep(8)  # the anonymous tier rate-limits quickly (HTTP 402/429)
    url = f"https://image.pollinations.ai/prompt/{quote(prompt[:1500])}"
    r = requests.get(
        url,
        params={"width": 768, "height": 1344, "seed": seed, "nologo": "true", "model": "flux"},
        timeout=60,
    )
    r.raise_for_status()
    if not r.headers.get("content-type", "").startswith("image"):
        raise RuntimeError("Pollinations did not return an image")
    with open(path, "wb") as f:
        f.write(r.content)


def make_image(scene_prompt, path, seed):
    prompt = f"{scene_prompt}. {IMAGE_STYLE}"
    errors = []
    for name, fn in (("cloudflare", _cloudflare), ("pollinations", _pollinations)):
        for attempt in range(2):
            try:
                fn(prompt, str(path), seed + attempt)
                if os.path.getsize(path) > 5000:
                    return name
                errors.append(f"{name}: file too small")
            except Exception as e:
                errors.append(f"{name}: {str(e)[:300]}")
                print(f"[image] {name} attempt {attempt + 1} failed: {str(e)[:300]}", flush=True)
                time.sleep(3)
    raise RuntimeError("Image generation failed -> " + " | ".join(errors))
