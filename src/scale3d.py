"""Format: real 3D height comparison, rendered with Blender. Heights are a fixed, checked list (never invented by the AI)."""
import json
import random
import shutil
import subprocess
from pathlib import Path

from . import script_gen

SCENE = Path(__file__).resolve().parent.parent / "tools" / "blender" / "scale_scene.py"

# name, height in metres (ground to highest point), shape, colour
LANDMARKS = [
    ("Statue of Liberty", 93, "tower", [0.4, 0.75, 0.65]),
    ("Big Ben", 96, "box", [0.8, 0.7, 0.45]),
    ("Great Pyramid", 139, "mountain", [0.85, 0.7, 0.4]),
    ("Washington Monument", 169, "tower", [0.9, 0.9, 0.88]),
    ("Space Needle", 184, "tower", [0.85, 0.85, 0.9]),
    ("Eiffel Tower", 330, "tower", [0.55, 0.5, 0.45]),
    ("Willis Tower", 442, "box", [0.3, 0.32, 0.38]),
    ("Empire State Building", 443, "box", [0.75, 0.7, 0.6]),
    ("Taipei 101", 508, "tower", [0.3, 0.65, 0.55]),
    ("CN Tower", 553, "tower", [0.75, 0.75, 0.8]),
    ("Burj Khalifa", 828, "box", [0.7, 0.75, 0.85]),
]
MOUNTAINS = [
    ("Mount Fuji", 3776, "mountain", [0.45, 0.5, 0.6]),
    ("Kilimanjaro", 5895, "mountain", [0.5, 0.45, 0.4]),
    ("Mount Everest", 8849, "mountain", [0.5, 0.45, 0.4]),
]
PERSON = ("A person", 1.75, "person", [0.2, 0.4, 0.9])


def pick_items(recent_names=()):
    pool = [x for x in LANDMARKS if x[0] not in recent_names] or LANDMARKS
    n = random.choice([3, 4])
    items = random.sample(pool, n)
    if random.random() < 0.5:
        items[random.randrange(n)] = random.choice(MOUNTAINS)       # a mountain makes the big reveal
        items = list({x[0]: x for x in items}.values())
    if random.random() < 0.35:
        items.append(PERSON)
    items.sort(key=lambda x: x[1])
    return [{"name": a, "height": b, "shape": c, "color": d} for a, b, c, d in items]


def _facts(items):
    big = items[-1]
    lines = [f"- {i['name']}: {i['height']:,} m" for i in items]
    for i in items[:-1]:
        r = big["height"] / i["height"]
        lines.append(f"- {big['name']} is about {r:.1f} times as tall as {i['name']}")
    return "\n".join(lines)


def write_script(items):
    n = len(items)
    prompt = f"""Write a 30-40 second YouTube Short narration, in English, comparing these heights in 3D.
Use ONLY these facts and numbers, do not add other numbers:
{_facts(items)}

Structure: exactly {n + 2} scenes.
Scene 1: a hook of at most 10 words that creates curiosity, for example 'Which of these is taller than you think?'. Never write 'in 3D today'.
Scenes 2 to {n + 1}: one scene per object, in this order: {", ".join(i["name"] for i in items)}. Each is 10-14 words, says its name and height, and adds one short comparison to the previous object. Do NOT describe cities or skylines, and no filler words like 'proudly' or 'iconic'.
Scene {n + 2}: a final scene of 12-20 words that stuns with the biggest comparison and ends with a short question that invites comments.
Simple words. Total 85-110 words. No emojis.

Reply with JSON only:
{{"title": "...(max 70 chars, curiosity, no clickbait lies)", "description": "one sentence", "tags": ["..."], "scenes": [{{"narration": "..."}}]}}"""
    err = None
    for _ in range(3):
        model, text = script_gen._chat(
            [{"role": "system", "content": script_gen.SYSTEM}, {"role": "user", "content": prompt}])
        try:
            d = script_gen._json_from(text)
            sc = d["scenes"]
            if len(sc) != n + 2 or any(not str(s.get("narration", "")).strip() for s in sc):
                raise ValueError(f"need {n + 2} scenes")
            words = sum(len(s["narration"].split()) for s in sc)
            if not 70 <= words <= 125:
                raise ValueError(f"{words} words")
            d["title"] = str(d.get("title", "")).strip()[:90] or "How tall is it really?"
            d["description"] = str(d.get("description", "")).strip()
            d["tags"] = [str(t).strip() for t in d.get("tags", []) if str(t).strip()][:10] + ["3d", "comparison"]
            d["topic"] = "3D size comparison: " + ", ".join(i["name"] for i in items)
            for s in d["scenes"]:
                s["image_prompt"] = ""
                s["photo_query"] = ""
            print(f"[script] 3D scale script '{d['title']}' written by {model}")
            return d
        except Exception as e:
            err = e
            print(f"[script] bad 3D output ({e}), retrying")
    raise RuntimeError(f"Could not get a 3D script: {err}")


def render(items, scene_starts, total, outdir):
    """Render the 3D scene with Blender. The camera moves to the object each scene talks about.
    Returns the path of a silent 1080x1920 mp4 of length `total` seconds."""
    outdir = Path(outdir)
    frames = outdir / "bl"
    if frames.exists():
        shutil.rmtree(frames)
    frames.mkdir(parents=True)
    n = len(items)
    # scene 0 = hook (wide), scenes 1..n = each object, last scene = wide reveal
    focus = [{"t": scene_starts[0], "i": -1}]
    for k in range(n):
        focus.append({"t": scene_starts[k + 1], "i": k})
    focus.append({"t": scene_starts[n + 1], "i": -1})
    spec = {"seconds": total + 0.5, "fps": 24, "width": 720, "height": 1280, "items": items, "focus": focus}
    (outdir / "spec.json").write_text(json.dumps(spec))
    p = subprocess.run(["blender", "-b", "-P", str(SCENE), "--", str(outdir / "spec.json"), str(frames)],
                       capture_output=True, text=True, timeout=1500)
    done = len(list(frames.glob("f_*.png")))
    print(f"[blender] {done} frames rendered", flush=True)
    if done < 24:
        raise RuntimeError("Blender failed: " + (p.stdout + p.stderr)[-600:])
    out = outdir / "scale3d.mp4"
    cmd = ["ffmpeg", "-y", "-v", "error", "-framerate", "24", "-i", str(frames / "f_%04d.png"),
           "-vf", "scale=1080:1920:flags=lanczos,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "18", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr[-500:])
    shutil.rmtree(frames, ignore_errors=True)
    return out
