"""Shared settings. Everything secret comes from environment variables."""
import os

W, H, FPS = 1080, 1920, 30
MAX_SECONDS = 105.0         # Shorts can be up to 3 minutes; aim for about 75-90s
MIN_SECONDS = 18.0

VOICE = os.environ.get("EDGE_VOICE", "en-GB-RyanNeural")
VOICE_RATE = os.environ.get("EDGE_RATE", "-5%")
VOICE_PITCH = os.environ.get("EDGE_PITCH", "-4Hz")   # slower and lower: documentary narrator

# Added to every image prompt so all scenes share the same 3D look.
IMAGE_STYLE = (
    "high quality stylized 3D render, Pixar / DreamWorks style, "
    "soft volumetric lighting, rich saturated colors, "
    "clean composition, main subject perfectly centered, "
    "vertical 9:16 framing, no text, no letters, no watermark, "
    "cinematic depth of field"
)


def env(name, default=None, required=False):
    val = os.environ.get(name, default)
    if required and not val:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return val

import random as _r

# a different narrator for each video (one per video, never mixed inside a video); AURA_SPEAKER="" forces the Edge voice
AURA_SPEAKER = os.environ.get("AURA_SPEAKER", _r.choice(["helios", "orpheus", "orion"]))
print(f"[voice] narrator: {AURA_SPEAKER or VOICE}", flush=True)
