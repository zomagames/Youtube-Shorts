"""Real 3D shots: picks a free, licensed model (Poly Haven CC0 scans, NASA public domain) that matches the story,
and renders it with Blender (Cycles, PBR, HDRI lighting, depth of field, glow).  Blender is installed by the workflow
(BLENDER_BIN).  Everything here fails soft: no model / no Blender / render error -> None and the video uses photos only."""
import math, os, re, shutil, subprocess, time, urllib.parse
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tools" / "blender" / "model_shot.py"
NASA = "https://raw.githubusercontent.com/nasa/NASA-3D-Resources/master/3D%20Models/"

# source: "ph" = Poly Haven model id, "nasa" = path in the NASA 3D Resources repo
MODELS = [
    {"name": "bronze naval cannon", "src": "ph", "id": "cannon_01", "style": "studio", "hdri": "studio_small_09",
     "kw": ["cannon", "cannons", "gun", "guns", "warship", "navy", "naval", "battleship", "pirate", "siege", "artillery", "fort", "broadside"]},
    {"name": "Stardust spacecraft", "src": "nasa", "id": "Stardust/Stardust.glb", "style": "space", "hdri": "kloppenheim_06_puresky",
     "kw": ["stardust", "comet", "probe", "spacecraft", "satellite", "nasa", "orbit", "solar panels", "space probe", "vela"]},
    {"name": "Spitzer Space Telescope", "src": "nasa", "id": "Spitzer Space Telescope/Spitzer Space Telescope.glb", "style": "space",
     "hdri": "kloppenheim_06_puresky", "kw": ["telescope", "infrared", "spitzer", "observatory", "astronomers"]},
]


def match(script):
    """Returns (model, scene_index) for the scene that best talks about a model we can render, or None."""
    best = None
    for m in MODELS:
        pat = re.compile(r"\b(" + "|".join(re.escape(k) for k in m["kw"]) + r")\b", re.I)
        for i, s in enumerate(script["scenes"]):
            if i == 0:
                continue                      # scene 1 is the hook: a real photo opens the video
            hits = len(pat.findall(s["narration"]))
            if hits and (best is None or hits > best[0]):
                best = (hits, m, i)
    if best is None:
        return None
    return best[1], best[2]


def _fetch(m, work):
    if m["src"] == "nasa":
        p = work / "model.glb"
        r = requests.get(NASA + urllib.parse.quote(m["id"]), timeout=180)
        r.raise_for_status()
        p.write_bytes(r.content)
        return p
    f = requests.get(f"https://api.polyhaven.com/files/{m['id']}", timeout=60).json()["gltf"]
    g = f["2k" if "2k" in f else sorted(f)[0]]["gltf"]
    d = work / "ph"; d.mkdir(parents=True, exist_ok=True)
    p = d / os.path.basename(g["url"])
    p.write_bytes(requests.get(g["url"], timeout=180).content)
    for rel, inc in (g.get("include") or {}).items():
        dst = d / rel; dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(requests.get(inc["url"], timeout=180).content)
    return p


def render(m, out_mp4, seconds, work, width=720, height=1280, samples=36):
    """Renders the model shot to out_mp4 (1080x1920 h264).  Returns the path or None."""
    blender = os.environ.get("BLENDER_BIN") or shutil.which("blender")
    if not blender:
        print("[3d] Blender not installed; skipping 3D shot", flush=True)
        return None
    t0 = time.time()
    try:
        work = Path(work) / "b3d"; shutil.rmtree(work, ignore_errors=True); work.mkdir(parents=True)
        model = _fetch(m, work)
        hd = requests.get(f"https://api.polyhaven.com/files/{m['hdri']}", timeout=60).json()["hdri"]["2k"]["hdr"]["url"]
        (work / "sky.hdr").write_bytes(requests.get(hd, timeout=180).content)
        frames = max(48, min(120, int(math.ceil(seconds * 24))))
        fr = work / "frames"; fr.mkdir()
        r = subprocess.run([blender, "-b", "-P", str(SCRIPT), "--", str(model), str(work / "sky.hdr"), str(fr), str(frames),
                            str(width), str(height), str(samples), m["style"]],
                           capture_output=True, text=True, timeout=55 * 60)
        n = len(list(fr.glob("f_*.png")))
        if n < frames:
            print(f"[3d] render incomplete ({n}/{frames}): {(r.stdout + r.stderr)[-400:]}", flush=True)
            return None
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", "24", "-i", str(fr / "f_%04d.png"),
                        "-vf", "scale=1080:1920:flags=lanczos,unsharp=5:5:0.6,noise=alls=3:allf=t",
                        "-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p", str(out_mp4)], check=True)
        print(f"[3d] rendered '{m['name']}' {frames} frames in {int(time.time() - t0)} s", flush=True)
        return Path(out_mp4)
    except Exception as e:
        print(f"[3d] skipped: {str(e)[:200]}", flush=True)
        return None
