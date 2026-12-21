"""Turns scene images + voice + word timings into one 1080x1920 Short with ffmpeg."""
import math
import shutil
import subprocess
from pathlib import Path

from .captions import build_ass
from .config import FPS, H, W

SS = 2  # supersampling factor for smooth motion
FONTS_DIR = Path(__file__).resolve().parent.parent / "fonts"


def run(cmd, cwd=None):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"ffmpeg/ffprobe failed ({cmd[0]}):\n{p.stderr[-1800:]}")
    return p


def duration(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)])
    return float(out.stdout.strip())


def _zoompan(kind, n):
    """Gentle Ken Burns movements: the picture must always stay on screen."""
    cx = "iw/2-(iw/zoom/2)"
    cy = "ih/2-(ih/zoom/2)"

    if kind == 0:  # strong zoom in
        z = f"1+0.08*on/{n}"
        x, y = cx, cy
    elif kind == 1:  # strong zoom out
        z = f"1.08-0.08*on/{n}"
        x, y = cx, cy
    elif kind == 2:  # pan left → right
        z = "1.10"
        x = f"(iw-iw/zoom)*on/{n}"
        y = cy
    elif kind == 3:  # pan right → left
        z = "1.10"
        x = f"(iw-iw/zoom)*(1-on/{n})"
        y = cy
    else:  # tilt up + slight zoom
        z = f"1.08+0.04*on/{n}"
        x = cx
        y = f"(ih-ih/zoom)*(1-on/{n})"

    z = f"({z})+0.07*max(0,1-on/10)"        # quick punch-in at every cut: energy without leaving the screen
    return f"zoompan=z='{z}':x='{x}':y='{y}':d={n}:s={W * SS}x{H * SS}:fps={FPS}"


GRADE = "eq=contrast=1.08:saturation=1.18:brightness=0.01,vignette=PI/5,noise=alls=5:allf=t"


def _compose_photo(src, out):
    """Show a real photo whole (never cropped away) over a blurred, enlarged copy of itself, like documentary shorts do."""
    run(["ffmpeg", "-y", "-i", str(src), "-filter_complex",
         f"[0:v]split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=40:6,eq=brightness=-0.12[bg];"
         f"[b]scale={W - 60}:{H - 700}:force_original_aspect_ratio=decrease[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2",
         "-frames:v", "1", "-q:v", "2", str(out)])


def _clip(image, dur, kind, out):
    n = max(int(math.ceil(dur * FPS)), 2)
    # zoompan rounds to whole pixels, which makes the picture wobble. Drawing it at 2x size and then
    # scaling down hides the rounding, so the motion is smooth.
    iw, ih = int(W * SS * 1.5), int(H * SS * 1.5)
    vf = (
        f"scale={iw}:{ih}:force_original_aspect_ratio=increase,crop={iw}:{ih},"
        f"{_zoompan(kind, n)},scale={W}:{H}:flags=lanczos,{GRADE},format=yuv420p"
    )
    run(["ffmpeg", "-y", "-i", str(image), "-vf", vf, "-frames:v", str(n), "-r", str(FPS),
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(out)])


def _mix_sfx(work, voice, starts, total):
    """Voice + very quiet ambient bed + a soft whoosh at every scene cut. All generated here (no copyright)."""
    whoosh = work / "whoosh.wav"
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anoisesrc=d=0.6:c=pink:a=0.6", "-af",
         "highpass=f=300,lowpass=f=5000,afade=t=in:st=0:d=0.3,afade=t=out:st=0.3:d=0.3",
         "-ar", "44100", "-ac", "2", str(whoosh)])
    cuts = [max(t - 0.25, 0.0) for t in starts[1:]]            # starts just before each cut
    cmd = ["ffmpeg", "-y", "-i", str(voice)]
    for f in (110.0, 164.81, 220.0):
        cmd += ["-f", "lavfi", "-t", f"{total:.2f}", "-i", f"sine=f={f}:r=44100"]
    for _ in cuts:
        cmd += ["-i", str(whoosh)]
    parts = ["[1][2][3]amix=inputs=3:normalize=0,tremolo=f=0.2:d=0.5,lowpass=f=500,"
             "aformat=channel_layouts=stereo,volume=0.08[bed]"]
    labels = ["[0:a]", "[bed]"]
    for k, t in enumerate(cuts):
        ms = int(t * 1000)
        parts.append(f"[{4 + k}]adelay={ms}|{ms},volume=0.25[w{k}]")
        labels.append(f"[w{k}]")
    parts.append("".join(labels) + f"amix=inputs={len(labels)}:duration=first:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[a]")
    out = work / "mixed.wav"
    cmd += ["-filter_complex", ";".join(parts), "-map", "[a]", "-ar", "44100", "-ac", "2", str(out)]
    run(cmd)
    for name, f in (("voice", voice), ("mix", out)):          # levels go to the log so they can be checked
        r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(f), "-af", "volumedetect", "-f", "null", "-"],
                           capture_output=True, text=True)
        lv = [ln.split("]")[-1].strip() for ln in r.stderr.splitlines() if "mean_volume" in ln or "max_volume" in ln]
        print(f"[audio] {name}: {', '.join(lv)}", flush=True)
    return out


def build_video(scenes, work, out, music=None, bg_video=None):
    """
    scenes: [{'image': path, 'audio': path, 'words': [{'text','start','end'}]}]
            word times are relative to that scene's audio file.
    Returns the final duration in seconds.
    """
    work, out = Path(work), Path(out)
    work.mkdir(parents=True, exist_ok=True)
    out.parent.mkdir(parents=True, exist_ok=True)

    motions = [0, 2, 1, 3, 4]
    wavs, clips, all_words, offset, starts, credits = [], [], [], 0.0, [], []
    overlays = []
    for i, s in enumerate(scenes):
        wav = work / f"scene{i}.wav"
        # small breath of silence after each scene, normalised format for clean concat
        run(["ffmpeg", "-y", "-i", str(s["audio"]), "-af", "apad=pad_dur=0.3",
             "-ar", "44100", "-ac", "2", str(wav)])
        d = duration(wav)
        clip = work / f"clip{i}.mp4"
        if s.get("shots"):     # several shots per scene: real photo, stock footage clip, AI image...
            parts = []
            n = len(s["shots"])
            for k, (kind, src) in enumerate(s["shots"]):
                part = work / f"clip{i}_{k}.mp4"
                dd = d / n
                if kind == "clip":
                    run(["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(src), "-t", f"{dd:.3f}",
                         "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},{GRADE},format=yuv420p",
                         "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", str(part)])
                else:
                    if kind == "photo":
                        comp = work / f"photo{i}_{k}.jpg"
                        _compose_photo(src, comp)
                        src = comp
                    _clip(src, dd, motions[(i * 2 + k) % len(motions)], part)
                parts.append(part)
            if n == 1:
                shutil.copy(parts[0], clip)
            else:
                (work / f"parts{i}.txt").write_text("".join(f"file '{p}'\n" for p in parts))
                run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(work / f"parts{i}.txt"),
                     "-c", "copy", str(clip)])
        elif s.get("footage"):   # real footage: loop/trim to the scene length, fill the 9:16 frame, same grade
            run(["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(s["footage"]), "-t", f"{d:.3f}",
                 "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},{GRADE},format=yuv420p",
                 "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", str(clip)])
        elif bg_video:
            run(["ffmpeg", "-y", "-ss", f"{offset:.3f}", "-t", f"{d:.3f}", "-i", str(bg_video),
                 "-vf", f"scale={W}:{H},fps={FPS},format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
                 "-crf", "20", "-frames:v", str(max(int(round(d * FPS)), 2)), str(clip)])
        else:
            imgs = s.get("images") or [s["image"]]
            if len(imgs) == 1:
                _clip(imgs[0], d, motions[i % len(motions)], clip)
            else:   # two shots per scene: cut halfway, different camera move each, for a faster rhythm
                halves = []
                for k, im in enumerate(imgs):
                    part = work / f"clip{i}_{k}.mp4"
                    _clip(im, d / len(imgs), motions[(i * 2 + k) % len(motions)], part)
                    halves.append(part)
                (work / f"parts{i}.txt").write_text("".join(f"file '{p}'\n" for p in halves))
                run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(work / f"parts{i}.txt"),
                     "-c", "copy", str(clip)])
        for w in s["words"]:
            all_words.append({"text": w["text"], "start": offset + w["start"], "end": offset + w["end"]})
        starts.append(offset)
        if s.get("overlay"):
            overlays.append((offset + 0.15, offset + min(d - 0.1, 3.2), s["overlay"]))
        if s.get("credit"):
            credits.append((offset + 0.2, offset + d - 0.1, s["credit"]))
        wavs.append(wav)
        clips.append(clip)
        offset += d

    (work / "audio_list.txt").write_text("".join(f"file '{p}'\n" for p in wavs))
    (work / "video_list.txt").write_text("".join(f"file '{p}'\n" for p in clips))
    voice = work / "voice.wav"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(work / "audio_list.txt"), "-c", "copy", str(voice)])

    try:
        voice = _mix_sfx(work, voice, starts, offset)   # sound design; falls back to plain voice on any problem
    except Exception as e:
        print(f"[video] sound design skipped: {str(e)[:200]}")

    build_ass(all_words, work / "captions.ass", credits, overlays)

    cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(work / "video_list.txt"), "-i", str(voice)]
    if music and Path(music).exists():
        cmd += ["-stream_loop", "-1", "-i", str(music),
                "-filter_complex",
                "[1:a]volume=1.0[v];[2:a]volume=0.10[m];[v][m]amix=inputs=2:duration=first,volume=2[a]",
                "-map", "0:v", "-map", "[a]"]
    else:
        cmd += ["-map", "0:v", "-map", "1:a"]
    cmd += ["-vf", f"ass=captions.ass:fontsdir={FONTS_DIR}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
            "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-b:a", "160k",
            "-movflags", "+faststart", "-shortest", str(out.resolve())]
    run(cmd, cwd=str(work))  # cwd = work dir so the ass path stays simple
    return duration(out)
