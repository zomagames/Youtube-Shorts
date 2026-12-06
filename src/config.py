"""Shared settings. Everything secret comes from environment variables."""
import os

W, H, FPS = 1080, 1920, 30
MAX_SECONDS = 58.0          # keep Shorts safely under 60s
MIN_SECONDS = 25.0

VOICE = os.environ.get("EDGE_VOICE", "en-US-AndrewNeural")
VOICE_RATE = os.environ.get("EDGE_RATE", "+8%")

# Added to every image prompt so all scenes share the same 3D look.
IMAGE_STYLE = (
    "stylized 3D animated render, Pixar-like, soft cinematic lighting, rich colors, "
    "vertical composition, main subject centered, no text, no letters, no watermark"
)


def env(name, default=None, required=False):
    val = os.environ.get(name, default)
    if required and not val:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return val
