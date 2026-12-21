"""Free text-to-speech with edge-tts, including word timings for captions."""
import asyncio
import os
import subprocess
import time

import edge_tts

from .config import AURA_SPEAKER, VOICE, VOICE_PITCH, VOICE_RATE


async def _synth(text, path):
    comm = edge_tts.Communicate(text, VOICE, rate=VOICE_RATE, pitch=VOICE_PITCH, boundary="WordBoundary")
    words = []
    with open(path, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 1e7  # 100-ns ticks -> seconds
                words.append(
                    {"text": chunk["text"], "start": start, "end": start + chunk["duration"] / 1e7}
                )
    return words


def _probe(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


def _estimate(text, total):
    """Fallback if the service returned no word timings: spread words by length."""
    ws = text.split()
    weights = [max(len(w), 2) + (5 if w.endswith((",", ";", ":")) else 0) + (9 if w.endswith((".", "?", "!")) else 0) for w in ws]
    scale = total / sum(weights)
    t, words = 0.0, []
    for w, wt in zip(ws, weights):
        words.append({"text": w, "start": t, "end": t + wt * scale})
        t += wt * scale
    return words


def _aura(text, path):
    """Natural-sounding Deepgram Aura voice through Cloudflare Workers AI (free tier). No word timings: they are estimated."""
    import requests

    acc, tok = os.environ.get("CF_ACCOUNT_ID"), os.environ.get("CF_API_TOKEN")
    if not acc or not tok:
        raise RuntimeError("no Cloudflare credentials")
    r = requests.post(f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/@cf/deepgram/aura-1",
                      headers={"Authorization": "Bearer " + tok},
                      json={"text": text, "speaker": AURA_SPEAKER, "encoding": "mp3"}, timeout=120)
    r.raise_for_status()
    if len(r.content) < 3000:
        raise RuntimeError("empty audio")
    with open(path, "wb") as f:
        f.write(r.content)


def synth_scene(text, path):
    """Write an mp3 for one scene. Returns (word_timings, duration_seconds)."""
    if AURA_SPEAKER:
        for n in range(5):
            try:
                if n:
                    time.sleep(8 * n)           # Aura rate-limits bursts: back off and retry
                _aura(text, path)
                dur = _probe(path)
                return _estimate(text, dur), dur
            except Exception as e:
                print(f"[voice] aura failed, trying again/falling back: {str(e)[:120]}", flush=True)
    last = None
    for _ in range(3):
        try:
            words = asyncio.run(_synth(text, path))
            dur = _probe(path)
            if not words:
                words = _estimate(text, dur)
            return words, dur
        except Exception as e:
            last = e
    raise RuntimeError(f"edge-tts failed: {last}")
