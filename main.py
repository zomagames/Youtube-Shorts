"""Daily Shorts bot.

  python main.py              write, render and upload one Short
  python main.py dry-run      same, but do not upload (video is saved in out/)
  python main.py delete-last  delete the most recent Short from YouTube
  python main.py repost       delete the most recent Short, then post a new one
"""
import argparse
import datetime
import json
import os
import shutil
import sys
from pathlib import Path

from src import footage, images, scale3d, script_gen, stock, video, voice
from src.config import MAX_SECONDS, MIN_SECONDS

ROOT = Path(__file__).parent
HISTORY = ROOT / "data" / "history.json"
WORK = ROOT / "work"
OUT = ROOT / "out" / "short.mp4"
MUSIC = next(iter(sorted((ROOT / "assets" / "music").glob("*.mp3"))), None) if (ROOT / "assets" / "music").exists() else None


def load_history():
    return json.loads(HISTORY.read_text()) if HISTORY.exists() else {"videos": []}


def save_history(h):
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    HISTORY.write_text(json.dumps(h, indent=2, ensure_ascii=False) + "\n")


def make_3d_short(hist):
    recent = " ".join(v["topic"] for v in hist["videos"][-6:])
    names = [n for n, *_ in scale3d.LANDMARKS + scale3d.MOUNTAINS if n in recent]
    items = scale3d.pick_items(names)
    script = scale3d.write_script(items)
    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    print("--- voice")
    scenes, starts, total = [], [], 0.0
    for i, s in enumerate(script["scenes"]):
        mp3 = WORK / f"voice{i}.mp3"
        words, dur = voice.synth_scene(s["narration"], mp3)
        scenes.append({"audio": mp3, "words": words})
        starts.append(total)
        total += dur + 0.3
    print(f"[voice] {total:.1f}s of narration")
    if not MIN_SECONDS <= total <= MAX_SECONDS:
        raise RuntimeError(f"3D narration is {total:.0f}s, outside the allowed range")
    (WORK / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False))
    print("--- 3d render")
    bg = scale3d.render(items, starts, total, WORK)
    print("--- video")
    dur = video.build_video(scenes, WORK, OUT, MUSIC, bg_video=bg)
    print(f"[video] {OUT} ({dur:.1f}s)")
    script["credits"] = []
    script["description"] += "\n\nHeights are real; the 3D scene is simplified and not to exact shape."
    return script, dur


def make_short(hist):
    """Returns (script, final_duration). Retries with a new script if facts or length are off."""
    topics = [v["topic"] for v in hist["videos"]]
    hint = ""
    if os.environ.get("FORCE_3D"):   # the Blender 3D format is off unless asked for (it looked too plain)
        try:
            return make_3d_short(hist)
        except Exception as e:
            print(f"[3d] failed, using the normal format instead: {str(e)[:300]}", flush=True)
    for attempt in range(1, 5):
        print(f"--- attempt {attempt}: writing script")
        script = script_gen.generate_script(topics, hint)
        ok, issues = script_gen.verify_facts(script)
        if not ok:
            print("[fact-check] rejected:", issues)
            topics.append(script["topic"])  # do not pick it again this run
            hint = "Previous attempt was rejected by a fact-checker. Choose a different, extremely well-known fact."
            continue

        if WORK.exists():
            shutil.rmtree(WORK)
        WORK.mkdir(parents=True)

        print("--- voice")
        scenes = []
        total = 0.0
        for i, s in enumerate(script["scenes"]):
            mp3 = WORK / f"voice{i}.mp3"
            words, dur = voice.synth_scene(s["narration"], mp3)
            scenes.append({"audio": mp3, "words": words})
            total += dur + 0.3
        print(f"[voice] {total:.1f}s of narration")
        if total > MAX_SECONDS or total < MIN_SECONDS:
            print("[length] outside the allowed range, rewriting")
            hint = "The last script was too long." if total > MAX_SECONDS else "The last script was too short."
            hint += " Aim for 85-95 words in total."
            topics.append(script["topic"])
            continue

        (WORK / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False))

        print("--- images")
        used_photos, credits, used_clips = set(), [], set()
        for i, s in enumerate(script["scenes"]):
            img = WORK / f"scene{i}.jpg"
            credit = None
            clip = WORK / f"footage{i}.mp4"
            try:
                fcredit = footage.find_clip(s.get("footage_query", ""), clip, used_clips)
            except Exception as e:
                fcredit = None
                print(f"[footage] skipped: {str(e)[:150]}", flush=True)
            if fcredit:
                scenes[i]["footage"] = clip
                credits.append(fcredit)
                print(f"[image {i + 1}/{len(scenes)}] via real footage", flush=True)
                continue
            if s.get("photo_query") and os.environ.get("USE_PHOTOS"):   # real photos only when asked: they break the 3D look
                try:
                    credit = stock.find_photo(s["photo_query"], img, used_photos)
                except Exception as e:
                    print(f"[photo] skipped: {str(e)[:150]}", flush=True)
            if credit:
                provider = "real photo"
                scenes[i]["credit"] = credit
                credits.append(credit)
            else:
                provider = images.make_image(s["image_prompt"], img, seed=1000 * attempt + i)
            scenes[i]["image"] = img
            img2 = WORK / f"scene{i}b.jpg"
            try:
                images.make_image(s.get("image_prompt_2") or s["image_prompt"], img2, seed=1000 * attempt + i + 500)
                scenes[i]["images"] = [img, img2]
            except Exception as e:
                print(f"[image {i + 1}b] skipped: {str(e)[:120]}", flush=True)
            print(f"[image {i + 1}/{len(scenes)}] via {provider}")

        print("--- video")
        dur = video.build_video(scenes, WORK, OUT, MUSIC)
        print(f"[video] {OUT} ({dur:.1f}s)")
        script["credits"] = sorted(set(credits))
        return script, dur
    raise RuntimeError("Could not produce a good Short after 4 attempts")


def post(dry):
    hist = load_history()
    script, dur = make_short(hist)
    if dry:
        print("Dry run: not uploading. Title:", script["title"])
        return
    from src import upload

    desc = script["description"]
    if script.get("credits"):
        desc += "\n\nImage credits:\n" + "\n".join(script["credits"])
    vid = upload.upload(OUT, script["title"], desc, script["tags"])
    print(f"Uploaded: https://youtube.com/shorts/{vid}")
    hist["videos"].append({
        "id": vid,
        "topic": script["topic"],
        "title": script["title"],
        "date": datetime.datetime.utcnow().strftime("%Y-%m-%d"),
        "seconds": round(dur, 1),
        "status": "live",
    })
    save_history(hist)


def delete_last():
    from src import upload

    hist = load_history()
    live = [v for v in hist["videos"] if v.get("status") == "live"]
    if not live:
        print("Nothing to delete.")
        return
    v = live[-1]
    upload.delete(v["id"])
    v["status"] = "deleted"
    save_history(hist)
    print(f"Deleted {v['id']} ({v['title']})")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("action", nargs="?", default="post",
                    choices=["post", "dry-run", "delete-last", "repost"])
    a = ap.parse_args()
    if a.action == "post":
        post(dry=False)
    elif a.action == "dry-run":
        post(dry=True)
    elif a.action == "delete-last":
        delete_last()
    elif a.action == "repost":
        delete_last()
        post(dry=False)
    sys.exit(0)
