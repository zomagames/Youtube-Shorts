"""Tests the ffmpeg part with fake images/audio (no internet, no API keys needed)."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import video  # noqa: E402

work = ROOT / "work_test"
work.mkdir(exist_ok=True)

scenes = []
texts = [
    "This is the first scene of the test video.",
    "Here comes the second scene with more words.",
    "And a third scene to check panning.",
]
for i, t in enumerate(texts):
    img = work / f"img{i}.jpg"
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"testsrc2=s=1024x1024:r=1:d=1",
                    "-frames:v", "1", str(img)], check=True, capture_output=True)
    mp3 = work / f"v{i}.mp3"
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"sine=frequency={300 + 100 * i}:duration={2.2 + i * 0.4}",
                    str(mp3)], check=True, capture_output=True)
    ws = t.split()
    d = 2.2 + i * 0.4
    words = [{"text": w, "start": k * d / len(ws), "end": (k + 1) * d / len(ws)} for k, w in enumerate(ws)]
    scenes.append({"image": img, "audio": mp3, "words": words})

out = ROOT / "out_test" / "test.mp4"
dur = video.build_video(scenes, work, out, music=None)
print("OK, duration", round(dur, 2), "->", out)
