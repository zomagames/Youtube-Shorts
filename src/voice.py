"""Free text-to-speech with edge-tts, including word timings for captions."""
import asyncio
import subprocess

import edge_tts

from .config import VOICE, VOICE_PITCH, VOICE_RATE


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
    weights = [max(len(w), 2) for w in ws]
    scale = total / sum(weights)
    t, words = 0.0, []
    for w, wt in zip(ws, weights):
        words.append({"text": w, "start": t, "end": t + wt * scale})
        t += wt * scale
    return words


def synth_scene(text, path):
    """Write an mp3 for one scene. Returns (word_timings, duration_seconds)."""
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
