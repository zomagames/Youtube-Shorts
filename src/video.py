"""Turns scene images + voice + word timings into one 1080x1920 Short with ffmpeg."""
import math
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
    """Stronger Ken Burns movements."""
    cx = "iw/2-(iw/zoom/2)"
    cy = "ih/2-(ih/zoom/2)"

    if kind == 0:  # strong zoom in
        z = f"1+0.45*on/{n}"
        x, y = cx, cy
    elif kind == 1:  # strong zoom out
        z = f"1.45-0.45*on/{n}"
        x, y = cx, cy
    elif kind == 2:  # pan left → right
        z = "1.35"
        x = f"(iw-iw/zoom)*on/{n}"
        y = cy
    elif kind == 3:  # pan right → left
        z = "1.35"
        x = f"(iw-iw/zoom)*(1-on/{n})"
        y = cy
    else:  # tilt up + slight zoom
        z = f"1.25+0.15*on/{n}"
        x = cx
        y = f"(ih-ih/zoom)*(1-on/{n})"

    return f"zoompan=z='{z}':x='{x}':y='{y}':d={n}:s={W * SS}x{H * SS}:fps={FPS}"


def _clip(image, dur, kind, out):
    n = max(int(math.ceil(dur * FPS)), 2)
    # zoompan rounds to whole pixels, which makes the picture wobble. Drawing it at 2x size and then
    # scaling down hides the rounding, so the motion is smooth.
    iw, ih = int(W * SS * 1.5), int(H * SS * 1.5)
    vf = (
        f"scale={iw}:{ih}:force_original_aspect_ratio=increase,crop={iw}:{ih},"
        f"{_zoompan(kind, n)},scale={W}:{H}:flags=lanczos,format=yuv420p"
    )
    run(["ffmpeg", "-y", "-i", str(image), "-vf", vf, "-frames:v", str(n), "-r", str(FPS),
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(out)])


def build_video(scenes, work, out, music=None):
    """
    scenes: [{'image': path, 'audio': path, 'words': [{'text','start','end'}]}]
            word times are relative to that scene's audio file.
    Returns the final duration in seconds.
    """
    work, out = Path(work), Path(out)
    work.mkdir(parents=True, exist_ok=True)
    out.parent.mkdir(parents=True, exist_ok=True)

    motions = [0, 2, 1, 3, 4]
    wavs, clips, all_words, offset = [], [], [], 0.0
    for i, s in enumerate(scenes):
        wav = work / f"scene{i}.wav"
        # small breath of silence after each scene, normalised format for clean concat
        run(["ffmpeg", "-y", "-i", str(s["audio"]), "-af", "apad=pad_dur=0.3",
             "-ar", "44100", "-ac", "2", str(wav)])
        d = duration(wav)
        clip = work / f"clip{i}.mp4"
        _clip(s["image"], d, motions[i % len(motions)], clip)
        for w in s["words"]:
            all_words.append({"text": w["text"], "start": offset + w["start"], "end": offset + w["end"]})
        wavs.append(wav)
        clips.append(clip)
        offset += d

    (work / "audio_list.txt").write_text("".join(f"file '{p}'\n" for p in wavs))
    (work / "video_list.txt").write_text("".join(f"file '{p}'\n" for p in clips))
    voice = work / "voice.wav"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(work / "audio_list.txt"), "-c", "copy", str(voice)])

    build_ass(all_words, work / "captions.ass")

    cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(work / "video_list.txt"), "-i", str(voice)]
    if music and Path(music).exists():
        cmd += ["-stream_loop", "-1", "-i", str(music),
                "-filter_complex",
                "[1:a]volume=1.0[v];[2:a]volume=0.10[m];[v][m]amix=inputs=2:duration=first,volume=2[a]",
                "-map", "0:v", "-map", "[a]"]
    else:
        cmd += ["-map", "0:v", "-map", "1:a"]
    cmd += ["-vf", f"ass=captions.ass:fontsdir={FONTS_DIR}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
            "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-b:a", "160k",
            "-movflags", "+faststart", "-shortest", str(out.resolve())]
    run(cmd, cwd=str(work))  # cwd = work dir so the ass path stays simple
    return duration(out)
