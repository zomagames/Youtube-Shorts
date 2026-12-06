"""Free 3D-style image generation. Tries Cloudflare Workers AI first, then Pollinations."""
import base64
import os
import time
from urllib.parse import quote

import requests

from .config import IMAGE_STYLE

CF_MODEL = "@cf/black-forest-labs/flux-1-schnell"


def _cloudflare(prompt, path, seed):
    acct, token = os.environ.get("CF_ACCOUNT_ID"), os.environ.get("CF_API_TOKEN")
    if not (acct and token):
        raise RuntimeError("CF_ACCOUNT_ID / CF_API_TOKEN not set")
    r = requests.post(
        f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{CF_MODEL}",
        headers={"Authorization": f"Bearer {token}"},
        json={"prompt": prompt[:2000], "steps": 6, "seed": seed},
        timeout=120,
    )
    r.raise_for_status()
    data = r.json()
    b64 = (data.get("result") or {}).get("image") or data.get("image")
    if not b64:
        raise RuntimeError(f"no image in Cloudflare reply: {str(data)[:200]}")
    with open(path, "wb") as f:
        f.write(base64.b64decode(b64))


def _pollinations(prompt, path, seed):
    url = f"https://image.pollinations.ai/prompt/{quote(prompt[:1500])}"
    r = requests.get(
        url,
        params={"width": 768, "height": 1344, "seed": seed, "nologo": "true", "model": "flux"},
        timeout=180,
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
                errors.append(f"{name}: {e}")
                time.sleep(3)
    raise RuntimeError("Image generation failed -> " + " | ".join(errors))
