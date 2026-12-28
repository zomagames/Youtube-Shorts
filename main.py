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

from src import model3d, graphics, pool as pictures, verify, footage, images, scale3d, script_gen, stock, video, voice
from src.config import MAX_SECONDS, MIN_SECONDS

ROOT = Path(__file__).parent
HISTORY = ROOT / "data" / "history.json"
WORK = ROOT / "work"
OUT = ROOT / "out" / "short.mp4"
MUSIC = next(iter(sorted((ROOT / "assets" / "music").glob("*.mp3"))), None) if (ROOT / "assets" / "music").exists() else None


def _story_clip(it, base):
    """Downloads one real clip from the story's own Commons file and cuts a 4.5 s piece as mp4."""
    import subprocess
    from src import footage
    raw = Path(str(base) + ".src"); out = Path(str(base) + ".mp4")
    try:
        if not footage._save(it["url"], raw, pictures.HEADERS, 150):
            return None
        d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(raw)],
                                 capture_output=True, text=True, timeout=30).stdout.strip() or 0)
        start = min(max(d * 0.15, 0), max(d - 5, 0), 25)
        r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{start:.1f}", "-i", str(raw), "-t", "4.5", "-an",
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", str(out)], timeout=180)
        return out if r.returncode == 0 and out.exists() else None
    except Exception as e:
        print(f"[video] clip skipped: {str(e)[:100]}", flush=True)
        return None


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


def _needs_credit(c):
    """Only attribution licences (CC BY / CC BY-SA) require a credit; public domain, CC0, NASA, Pixabay and Pexels do not."""
    c = (c or "").lower()
    return "cc by" in c or "cc-by" in c or "attribution" in c


def make_short(hist):
    """Returns (script, final_duration). Retries with a new script if facts or length are off."""
    topics = [v["topic"] for v in hist["videos"]]
    hint = ""
    if os.environ.get("FORCE_TOPIC"):
        hint = "The topic MUST be: " + os.environ["FORCE_TOPIC"]
        os.environ["FORCE_TOPIC_HINT"] = hint + ". Be careful with exact numbers; if unsure, leave them out."
    if os.environ.get("FORCE_3D"):   # the Blender 3D format is off unless asked for (it looked too plain)
        try:
            return make_3d_short(hist)
        except Exception as e:
            print(f"[3d] failed, using the normal format instead: {str(e)[:300]}", flush=True)
    for attempt in range(1, 7):
        print(f"--- attempt {attempt}: writing script")
        script = script_gen.generate_script(topics, (hint + " " + os.environ.get("FORCE_TOPIC_HINT", "")).strip())
        ok, issues = script_gen.verify_facts(script)
        if not ok:
            print("[fact-check] rejected:", issues)
            topics.append(script["topic"])  # do not pick it again this run
            hint = "Previous attempt was rejected by a fact-checker. Choose a different, extremely well-known fact."
            if attempt >= 2:
                hint += " Pick a famous, thoroughly documented event (Apollo missions, Titanic, Hindenburg, Chernobyl, Wright brothers, Great Fire of London, Pompeii...) and state ONLY the basic facts you are 100% sure of; no exact minute counts or small numbers."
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
            scenes.append({"audio": mp3, "words": words, "dur": dur})
            total += dur + 0.3
        print(f"[voice] {total:.1f}s of narration")
        if total > MAX_SECONDS or total < MIN_SECONDS:
            print("[length] outside the allowed range, rewriting")
            hint = "The last script was too long." if total > MAX_SECONDS else "The last script was too short."
            hint += " Aim for the word count requested."
            topics.append(script["topic"])
            continue

        (WORK / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False))

        print("--- images")
        used_photos, credits, used_clips = set(), [], set()
        seen_q = set()
        real_shots = []
        missing = 0
        used_pool = set()
        pool = [] if script.get("catalog") else pictures.build(script["topic"], [x.get("photo_query", "") for x in script["scenes"] if x.get("photo_query")], WORK)
        by_n = {c["n"]: c for c in script.get("catalog", [])}
        m3 = model3d.match(script) if by_n and os.environ.get("MODEL3D", "1") == "1" else None
        if m3:
            print(f"[3d] '{m3[0]['name']}' fits scene {m3[1] + 1}", flush=True)
        for i, s in enumerate(script["scenes"]):
            shots = []
            img = WORK / f"scene{i}.jpg"
            if by_n and s.get("pictures") is not None:       # story mode: the writer bound exact, captioned real pictures to this scene
                for k, n in enumerate(s["pictures"]):
                    it = by_n[n]
                    pth = WORK / f"story{i}_{k}.jpg"
                    if it.get("kind") == "video":
                        vp = _story_clip(it, WORK / f"vid{i}_{k}")
                        if vp:
                            shots.insert(0, ("clip", vp))
                            if _needs_credit(it["credit"]):
                                credits.append(it["credit"])
                            print(f"[video] scene {i + 1}: real footage '{it['title'][:60]}'", flush=True)
                        continue
                    if pictures._download(it["url"], pth):
                        shots.append(("photo", pth))
                        if _needs_credit(it["credit"]):
                            credits.append(it["credit"])
                if m3 and m3[1] == i and shots:
                    mp = model3d.render(m3[0], WORK / f"model3d{i}.mp4", scenes[i]["dur"] / 2 + 0.4, WORK)
                    if mp:
                        shots = [("clip", mp)] + shots[:1]
                if s.get("graphic"):
                    try:
                        gp = WORK / f"graphic{i}.mp4"
                        if graphics.render(s["graphic"], scenes[i]["dur"] + 0.5, gp):
                            shots = [("clip", gp)]
                    except Exception as e:
                        print(f"[graphic] skipped: {str(e)[:120]}", flush=True)
                if not shots:
                    try:
                        images.make_image(s["image_prompt"], img, seed=1000 * attempt + i)
                        shots.append(("ai", img))
                    except Exception as e:
                        print(f"[image {i + 1}] AI skipped: {str(e)[:120]}", flush=True)
                if not shots:
                    missing += 1
                scenes[i]["shots"] = shots
                print(f"[scene {i + 1}/{len(script['scenes'])}] shots: {[k for k, _ in shots]}", flush=True)
                continue
            if s.get("photo_query") and s["photo_query"].lower() not in seen_q:          # a real picture of the exact thing the narrator names
                try:
                    seen_q.add(s["photo_query"].lower())
                    credit = stock.find_photo(s["photo_query"], img, used_photos)
                except Exception as e:
                    credit = None
                    print(f"[photo] skipped: {str(e)[:150]}", flush=True)
                if credit and verify.matches(img, s["photo_query"] + " (" + s.get("narration", "")[:120] + ")") is False:
                    print(f"[verify] photo rejected for scene {i + 1}", flush=True)
                    credit = None
                if credit:
                    shots.append(("photo", img))
                    if _needs_credit(credit):
                        scenes[i]["credit"] = credit
                        credits.append(credit)
            clip = WORK / f"footage{i}.mp4"
            fcredit = None
            if s.get("archive_query"):        # real archive video of the exact event comes first
                try:
                    fcredit = footage.find_archive(s["archive_query"], clip, used_clips)
                    if fcredit:
                        print(f"[archive] scene {i + 1}: '{s['archive_query']}'", flush=True)
                except Exception as e:
                    print(f"[archive] skipped: {str(e)[:150]}", flush=True)
            try:
                if fcredit:
                    raise StopIteration
                fcredit = footage.find_clip(s.get("footage_query") or s.get("photo_query") or " ".join(script["topic"].split()[:2]), clip, used_clips, alt=s.get("footage_query_2", ""), context=s.get("narration", ""), topic=script["topic"] + " " + script.get("title", ""))
            except StopIteration:
                pass
            except Exception as e:
                fcredit = None
                print(f"[footage] skipped: {str(e)[:150]}", flush=True)
            if fcredit and verify.matches(clip, (s.get("archive_query") or s.get("footage_query") or "") + " (" + s.get("narration", "")[:120] + ")") is False:
                print(f"[verify] clip rejected for scene {i + 1}", flush=True)
                fcredit = None
            if fcredit:
                shots.append(("clip", clip))
                if _needs_credit(fcredit):
                    credits.append(fcredit)
            if s.get("graphic"):                                 # animated timeline / counter / bars scene
                try:
                    gp = WORK / f"graphic{i}.mp4"
                    if graphics.render(s["graphic"], scenes[i]["dur"] + 0.5, gp):
                        shots = [("clip", gp)]
                        print(f"[graphic] scene {i + 1}: {s['graphic']['type']}", flush=True)
                except Exception as e:
                    print(f"[graphic] skipped: {str(e)[:150]}", flush=True)
            if not any(k in ("photo",) for k, _ in shots) and not (s.get("graphic") and shots):     # a different real, verified picture of the topic for this scene
                pick = pictures.best_for(pool, used_pool | {"c:" + x for x in used_photos}, s.get("narration", "") + " " + s.get("photo_query", ""))
                if pick:
                    used_pool.add(pick["id"])
                    shots.insert(0, ("photo", pick["path"]))
                    if _needs_credit(pick["credit"]):
                        credits.append(pick["credit"])
            if not shots:                      # nothing real and relevant found: an AI image of exactly what the narrator says
                try:
                    images.make_image(s["image_prompt"], img, seed=1000 * attempt + i)
                    shots.append(("ai", img))
                    img2 = WORK / f"scene{i}b.jpg"
                    images.make_image(s.get("image_prompt_2") or s["image_prompt"], img2, seed=1000 * attempt + i + 500)
                    shots.append(("ai", img2))
                except Exception as e:
                    print(f"[image {i + 1}] AI skipped: {str(e)[:120]}", flush=True)
                if not shots:
                    missing += 1
            real_shots.extend(x for x in shots if x[0] in ("photo", "clip"))
            scenes[i]["shots"] = shots
            print(f"[scene {i + 1}/{len(scenes)}] shots: {[k for k, _ in shots]}", flush=True)

        if missing:                       # never fill gaps with AI images or repeats: pick another topic instead
            print(f"[reject] {missing} scene(s) without a real picture: choosing another topic", flush=True)
            topics.append(script["topic"])
            hint = "Choose a topic with many well-known real photographs (historic events, places, famous objects)."
            continue

        print("--- video")
        dur = video.build_video(scenes, WORK, OUT, MUSIC)
        print(f"[video] {OUT} ({dur:.1f}s)")
        script["credits"] = sorted(set(credits))
        return script, dur
    raise RuntimeError("Could not produce a good Short after 6 attempts")


JOB = ROOT / "job"


def prepare():
    """Cloud half of the local-AI-video flow: script, voice and first-frame images go into job/.
    Your PC then animates each image into a clip, and `finish` builds and uploads the video."""
    hist = load_history()
    topics = [v["topic"] for v in hist["videos"]]
    hint = ""
    for attempt in range(1, 5):
        print(f"--- attempt {attempt}: writing script")
        script = script_gen.generate_script(topics, hint)
        ok, issues = script_gen.verify_facts(script)
        if not ok:
            print("[fact-check] rejected:", issues)
            topics.append(script["topic"])
            hint = "Previous attempt was rejected by a fact-checker. Choose a different, extremely well-known fact."
            continue
        if JOB.exists():
            shutil.rmtree(JOB)
        JOB.mkdir(parents=True)
        print("--- voice")
        meta, total = [], 0.0
        for i, sc in enumerate(script["scenes"]):
            words, dur = voice.synth_scene(sc["narration"], JOB / f"voice{i}.mp3")
            meta.append({"words": words, "dur": dur})
            total += dur + 0.3
        print(f"[voice] {total:.1f}s of narration")
        if total > MAX_SECONDS or total < MIN_SECONDS:
            hint = "The last script was too " + ("long." if total > MAX_SECONDS else "short.") + " Aim for the word count requested."
            topics.append(script["topic"])
            continue
        print("--- images")
        for i, sc in enumerate(script["scenes"]):
            provider = images.make_image(sc["image_prompt"], JOB / f"scene{i}.jpg", seed=1000 * attempt + i)
            print(f"[image {i + 1}/{len(script['scenes'])}] via {provider}")
        (JOB / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False))
        (JOB / "scenes.json").write_text(json.dumps(meta))
        print(f"[prepare] job ready in {JOB}: {script['title']}")
        return
    raise RuntimeError("Could not prepare a job after 4 attempts")


def finish(dry):
    """Builds the video from job/ (clips made on the PC; falls back to the still for any missing clip) and uploads it."""
    if not (JOB / "DONE").exists():
        print("No finished job (job/DONE missing): nothing to do.")
        return
    script = json.loads((JOB / "script.json").read_text())
    meta = json.loads((JOB / "scenes.json").read_text())
    scenes = []
    for i, m in enumerate(meta):
        sc = {"audio": JOB / f"voice{i}.mp3", "words": m["words"], "image": JOB / f"scene{i}.jpg"}
        clip = JOB / f"clip{i}.mp4"
        if clip.exists():
            sc["footage"] = clip
        scenes.append(sc)
    print(f"[finish] {sum('footage' in x for x in scenes)}/{len(scenes)} scenes have AI video clips")
    WORK.mkdir(parents=True, exist_ok=True)
    dur = video.build_video(scenes, WORK, OUT, MUSIC)
    print(f"[video] {OUT} ({dur:.1f}s)")
    if dry:
        print("Dry run: not uploading. Title:", script["title"])
        return
    from src import upload

    vid = upload.upload(OUT, script["title"], script["description"], script["tags"])
    print(f"Uploaded: https://youtube.com/shorts/{vid}")
    hist = load_history()
    hist["videos"].append({"id": vid, "topic": script["topic"], "title": script["title"],
                           "date": datetime.datetime.utcnow().strftime("%Y-%m-%d"),
                           "seconds": round(dur, 1), "status": "live"})
    save_history(hist)


def post(dry):
    hist = load_history()
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule" and (ROOT / "data" / "paused").exists():
        print("Posting is paused (data/paused exists): skipping this scheduled run", flush=True)
        return
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule" and not dry:
        today = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
        if any(v.get("date") == today and v.get("status") == "live" for v in hist["videos"]):
            print("Already posted today: skipping this scheduled run", flush=True)
            return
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
        "date": (os.environ.get("PUBLISH_AT") or datetime.datetime.utcnow().strftime("%Y-%m-%d"))[:10],
        "seconds": round(dur, 1),
        "status": "live",
    })
    save_history(hist)


def upload_preview():
    """Publishes the video of the last dry-run (previews/last.mp4 + previews/script.json) exactly as the user approved it."""
    import json, shutil
    from src import upload

    hist = load_history()
    script = json.load(open(ROOT / "previews" / "script.json"))
    OUT.parent.mkdir(exist_ok=True)
    shutil.copy(ROOT / "previews" / "last.mp4", OUT)
    desc = script["description"]
    if script.get("credits"):
        desc += "\n\nImage credits:\n" + "\n".join(script["credits"])
    vid = upload.upload(OUT, script["title"], desc, script["tags"])
    print(f"Uploaded: https://youtube.com/shorts/{vid}")
    hist["videos"].append({"id": vid, "topic": script["topic"], "title": script["title"],
                           "date": (os.environ.get("PUBLISH_AT") or datetime.datetime.utcnow().strftime("%Y-%m-%d"))[:10],
                           "seconds": 59.8, "status": "live"})
    save_history(hist)


def report():
    """Weekly report (data/report.md): what worked, what did not, and videos that are candidates for removal."""
    stats = json.load(open(ROOT / "data" / "stats.json")) if (ROOT / "data" / "stats.json").exists() else {}
    now = datetime.datetime.now(datetime.timezone.utc)
    rows = []
    for vid, v in stats.items():
        try:
            pub = datetime.datetime.fromisoformat(v["published"].replace("Z", "+00:00"))
        except Exception:
            continue
        rows.append({"id": vid, "title": v.get("title", ""), "views": int(v.get("views", 0)), "likes": int(v.get("likes", 0)),
                     "age": (now - pub).days, "privacy": v.get("privacy", "")})
    live = [r for r in rows if r["privacy"] == "public"]
    week = [r for r in live if r["age"] <= 7]
    L = [f"# Untold Moments weekly report ({now:%Y-%m-%d})", "",
         f"Public videos: {len(live)} | total views: {sum(r['views'] for r in live)} | posted in the last 7 days: {len(week)}", ""]
    L.append("## Best videos (all time)")
    for r in sorted(live, key=lambda r: -r["views"])[:5]:
        L.append(f"- {r['views']} views, {r['likes']} likes: {r['title']} (https://youtube.com/shorts/{r['id']})")
    L.append(""); L.append("## This week")
    for r in sorted(week, key=lambda r: -r["views"]):
        L.append(f"- {r['views']} views, {r['likes']} likes: {r['title']}")
    cand = [r for r in live if r["age"] >= 7 and r["views"] < 20]
    L.append(""); L.append("## Prune candidates (older than 7 days, under 20 views)")
    L += [f"- {r['views']} views: {r['title']} ({r['id']})" for r in cand] or ["- none"]
    L.append(""); L.append("To remove them, run the Daily Short workflow with action `prune`. Nothing is deleted automatically.")
    (ROOT / "data" / "report.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))


def prune(min_age=7, max_views=20):
    from src import upload
    stats = json.load(open(ROOT / "data" / "stats.json"))
    hist = load_history()
    now = datetime.datetime.now(datetime.timezone.utc)
    for vid, v in stats.items():
        pub = datetime.datetime.fromisoformat(v["published"].replace("Z", "+00:00"))
        if v.get("privacy") == "public" and (now - pub).days >= min_age and int(v.get("views", 0)) < max_views:
            upload.delete(vid)
            for h in hist["videos"]:
                if h["id"] == vid:
                    h["status"] = "deleted"
            print(f"Deleted {vid} ({v.get('title')})", flush=True)
    save_history(hist)


COMMENT_PROMPT = """You run the YouTube channel "Untold Moments" (short videos about real historical mysteries and disasters).
Video: "{title}"
A viewer wrote: "{text}"

Decide and reply with JSON only: {{"skip": true|false, "reply": "..."}}.
skip = true if the comment is spam, a link or self-promotion, abusive or hateful, asks for private information, political bait, or something you cannot answer honestly.
Otherwise write a short reply (max 25 words) in a relaxed, friendly, lowercase-ish chat voice, as the channel owner would. Rules:
- answer a question only with facts you are sure of; if unsure say you will look into it
- if they criticise quality or the voice or narration, thank them and say you are working on improving it, never argue
- never claim to be a human, never deny that visuals and voice are partly AI-made
- no hashtags, no links, at most one emoji"""


def comments(max_replies=6):
    import random, time
    from src import upload, script_gen
    titles = {h["id"]: h["title"] for h in load_history()["videos"]}
    done = 0
    for c in upload.comments_to_answer():
        if done >= max_replies:
            break
        try:
            _, raw = script_gen._chat([{"role": "user", "content": COMMENT_PROMPT.format(title=titles.get(c["video"], "a video"), text=c["text"][:400])}], temperature=0.7)
            j = script_gen._json_from(raw)
            text = str(j.get("reply", "")).strip()
            if j.get("skip") or not text or len(text.split()) > 40 or "http" in text.lower():
                print(f"[comments] skipped: {c['text'][:60]!r}", flush=True)
                continue
            upload.reply_comment(c["parent"], text)
            print(f"[comments] replied to {c['text'][:60]!r}: {text}", flush=True)
            done += 1
            time.sleep(random.uniform(20, 90))
        except Exception as e:
            print(f"[comments] error: {str(e)[:120]}", flush=True)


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


def delete_id(vid):
    from src import upload
    hist = load_history()
    upload.delete(vid)
    for h in hist["videos"]:
        if h["id"] == vid:
            h["status"] = "deleted"
    save_history(hist)
    print(f"Deleted {vid}", flush=True)


def delete_old(before="2026-12-11"):
    """Removes the weak early still-image videos (user approved)."""
    from src import upload

    hist = load_history()
    for v in hist["videos"]:
        if v.get("status") == "live" and v.get("date", "9") < before:
            try:
                upload.delete(v["id"])
                v["status"] = "deleted"
                print(f"Deleted {v['id']} ({v['title']})", flush=True)
            except Exception as e:
                print(f"Could not delete {v['id']}: {str(e)[:150]}", flush=True)
    save_history(hist)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("action", nargs="?", default="post",
                    choices=["post", "dry-run", "delete-last", "repost", "prepare", "finish", "finish-dry", "stats", "delete-old", "branding", "upload-preview", "report", "prune", "comments", "delete-id"])
    a = ap.parse_args()
    if a.action == "post":
        post(dry=False)
    elif a.action == "dry-run":
        post(dry=True)
    elif a.action == "delete-last":
        delete_last()
    elif a.action == "branding":
        from src import upload

        upload.branding(str(ROOT / "assets" / "banner.png"),
                        "One surprising true story from history, science and space, every day.\n\n"
                        "Real stories. Real footage. New Short daily.\n\n"
                        "Some visuals and the voice are AI-generated; facts are checked before posting.",
                        '"untold moments" "history facts" "space" "true stories" "science facts" shorts')
        print("Branding updated")
    elif a.action == "delete-old":
        delete_old()
    elif a.action == "stats":
        from src import upload

        hist = load_history()
        res = upload.stats([v["id"] for v in hist["videos"]])
        (ROOT / "data" / "stats.json").write_text(json.dumps(res, indent=2))
        for vid, v in sorted(res.items(), key=lambda kv: kv[1]["published"]):
            print(f"{v['published'][:10]}  views={v['views']:<5} likes={v['likes']:<3} comments={v['comments']:<3} {v['privacy']:<8} {v['title']}")
    elif a.action == "prepare":
        prepare()
    elif a.action == "finish":
        finish(dry=False)
    elif a.action == "finish-dry":
        finish(dry=True)
    elif a.action == "delete-id":
        delete_id(os.environ["VIDEO_ID"])
    elif a.action == "report":
        report()
    elif a.action == "prune":
        prune()
    elif a.action == "comments":
        comments()
    elif a.action == "upload-preview":
        upload_preview()
    elif a.action == "repost":
        delete_last()
        post(dry=False)
    sys.exit(0)
