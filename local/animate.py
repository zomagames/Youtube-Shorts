"""Runs on YOUR PC (NVIDIA GPU). Turns each scene image of the newest job into a short AI video clip,
then pushes the clips to the "job" branch so GitHub can build and upload the video.

  python local/animate.py          one pass: if a new job is waiting, animate it
  python local/animate.py --loop   check every 10 minutes (leave it running)
"""
import argparse
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = "https://github.com/zomagames/Youtube-Shorts.git"
HERE = Path(__file__).resolve().parent
JOBREPO = HERE / "_job"                      # a local clone of the "job" branch
MODEL = "stabilityai/stable-video-diffusion-img2vid-xt"
SIZES = [(576, 1024), (512, 896), (448, 768)]   # tried in this order if the GPU runs out of memory


def sh(*cmd, cwd=None, check=True):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if check and r.returncode:
        raise RuntimeError(f"{' '.join(cmd)}\n{r.stdout[-800:]}\n{r.stderr[-800:]}")
    return r


def sync():
    """Get the newest job. Returns True if there is a job that still needs animating."""
    if not (JOBREPO / ".git").exists():
        if JOBREPO.exists():
            shutil.rmtree(JOBREPO, ignore_errors=True)
        sh("git", "clone", "--branch", "job", "--single-branch", REPO, str(JOBREPO))
    else:
        r = sh("git", "fetch", "origin", "job", cwd=JOBREPO, check=False)
        if r.returncode:
            print("[animate] no job branch yet or no internet:", r.stderr.strip()[:150])
            return False
        ahead = sh("git", "rev-list", "origin/job..HEAD", cwd=JOBREPO, check=False).stdout.strip()
        if ahead:                           # finished clips committed earlier but never pushed: push them, never reset
            print("[animate] found finished clips that were not pushed yet, pushing them now", flush=True)
            sh("git", "push", "origin", "job", cwd=JOBREPO)
            print("[animate] clips pushed. GitHub will now build and upload the video.", flush=True)
            return False
        before = sh("git", "rev-parse", "HEAD", cwd=JOBREPO).stdout.strip()
        after = sh("git", "rev-parse", "origin/job", cwd=JOBREPO).stdout.strip()
        if before != after:                 # only wipe local files when a NEW job arrived (keeps clips of a job in progress)
            sh("git", "reset", "--hard", "origin/job", cwd=JOBREPO)
            sh("git", "clean", "-fd", cwd=JOBREPO)
    job = JOBREPO / "job"
    return (job / "script.json").exists() and not (job / "DONE").exists()


def make_pipe():
    import torch
    from diffusers import StableVideoDiffusionPipeline

    if not torch.cuda.is_available():
        sys.exit("No NVIDIA GPU found by PyTorch. Re-run local\\setup.bat and check the CUDA install.")
    pipe = StableVideoDiffusionPipeline.from_pretrained(MODEL, torch_dtype=torch.float16, variant="fp16")
    pipe.enable_model_cpu_offload()
    pipe.unet.enable_forward_chunking()
    return pipe


def animate_one(pipe, image_path, out_mp4, tmp):
    import torch
    from PIL import Image

    img = Image.open(image_path).convert("RGB")
    last = None
    for w, h in SIZES:
        # crop the picture to 9:16 around the centre, then resize
        iw, ih = img.size
        target = w / h
        if iw / ih > target:
            nw = int(ih * target)
            crop = img.crop(((iw - nw) // 2, 0, (iw - nw) // 2 + nw, ih))
        else:
            nh = int(iw / target)
            crop = img.crop((0, (ih - nh) // 2, iw, (ih - nh) // 2 + nh))
        crop = crop.resize((w, h), Image.LANCZOS)
        try:
            gen = torch.manual_seed(42)
            frames = pipe(crop, num_frames=25, decode_chunk_size=2, motion_bucket_id=140,
                          noise_aug_strength=0.03, fps=7, generator=gen, width=w, height=h).frames[0]
            break
        except torch.cuda.OutOfMemoryError as e:
            last = e
            torch.cuda.empty_cache()
            print(f"[animate] out of memory at {w}x{h}, trying smaller", flush=True)
    else:
        raise RuntimeError(f"GPU out of memory at every size: {last}")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    for k, fr in enumerate(frames):
        fr.save(tmp / f"f{k:03d}.png")
    # 7 fps -> smooth 24 fps, then play forward+backward so the clip is twice as long (the builder loops it if needed)
    vf = ("minterpolate=fps=24:mi_mode=mci:mc_mode=aobmc:vsbmc=1,split[a][b];[b]reverse[r];[a][r]concat=n=2:v=1,"
          "scale=1080:1920:flags=lanczos,format=yuv420p")
    sh("ffmpeg", "-y", "-v", "error", "-framerate", "7", "-i", str(tmp / "f%03d.png"), "-filter_complex", vf,
       "-c:v", "libx264", "-crf", "18", "-preset", "fast", str(out_mp4))


def run_once(pipe_holder):
    if not sync():
        print("[animate] no new job", flush=True)
        return False
    job = JOBREPO / "job"
    scenes = sorted(job.glob("scene*.jpg"), key=lambda p: int(p.stem[5:]))
    print(f"[animate] new job with {len(scenes)} scenes", flush=True)
    if pipe_holder[0] is None:
        pipe_holder[0] = make_pipe()
    for p in scenes:
        n = int(p.stem[5:])
        out = job / f"clip{n}.mp4"
        if out.exists():
            continue
        t0 = time.time()
        try:
            animate_one(pipe_holder[0], p, out, HERE / "_tmp")
            print(f"[animate] scene {n + 1}/{len(scenes)} done in {time.time() - t0:.0f}s", flush=True)
        except Exception as e:
            print(f"[animate] scene {n + 1} failed, the still image will be used: {str(e)[:200]}", flush=True)
    (job / "DONE").write_text("done\n")
    sh("git", "config", "user.name", "local-animator", cwd=JOBREPO)
    sh("git", "config", "user.email", "local@localhost", cwd=JOBREPO)
    sh("git", "add", "-A", cwd=JOBREPO)
    sh("git", "commit", "-m", "clips from local PC", cwd=JOBREPO)
    sh("git", "push", "origin", "job", cwd=JOBREPO)
    print("[animate] clips pushed. GitHub will now build and upload the video.", flush=True)
    return True


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--shutdown", action="store_true", help="turn the PC off 2 minutes after a job is finished and pushed")
    a = ap.parse_args()
    holder = [None]
    while True:
        try:
            if run_once(holder) and a.shutdown:
                print("[animate] all done. Shutting down in 2 minutes (run 'shutdown /a' to cancel).", flush=True)
                subprocess.run(["shutdown", "/s", "/t", "120"])
                break
        except Exception as e:
            print("[animate] error:", str(e)[:500], flush=True)
        if not a.loop:
            break
        time.sleep(600)
