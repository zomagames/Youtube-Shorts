"""Channel assistant. Runs when the repo owner comments on an issue (including by replying to a GitHub notification email).
Understands plain English, runs a small set of safe commands, answers as an issue comment (which GitHub emails back)."""
import json, os, re, subprocess, sys
sys.path.insert(0, os.getcwd())

REPO = os.environ["GITHUB_REPOSITORY"]
ISSUE = os.environ["ISSUE_NUMBER"]
BODY = os.environ["COMMENT_BODY"]
# drop quoted email history ("On ... wrote:" and lines starting with >)
BODY = re.split(r"\n\s*On .{5,80} wrote:|\n>", "\n" + BODY)[0].strip()[:1500]


def gh(*a, inp=None):
    return subprocess.run(["gh", *a], capture_output=True, text=True, input=inp)


def say(text):
    gh("api", "-X", "POST", f"repos/{REPO}/issues/{ISSUE}/comments", "-f", f"body={text}")
    print(text)


def dispatch(workflow, **inputs):
    args = ["api", "-X", "POST", f"repos/{REPO}/actions/workflows/{workflow}/dispatches", "-f", "ref=main"]
    for k, v in inputs.items():
        args += ["-f", f"inputs[{k}]={v}"]
    r = gh(*args)
    return r.returncode == 0, r.stderr[:200]


def read(path, n=3000):
    try:
        return open(path, encoding="utf-8").read()[:n]
    except Exception:
        return ""


# ---- deterministic confirmations first (never left to the model)
m = re.match(r"\s*confirm delete ([A-Za-z0-9_-]{11})", BODY, re.I)
if m:
    ok, err = dispatch("daily.yml", action="delete-id", video_id=m.group(1))
    say(f"Deleting video {m.group(1)}. It will be gone in about a minute." if ok else f"Could not start the delete: {err}")
    sys.exit(0)
if re.match(r"\s*confirm prune", BODY, re.I):
    ok, err = dispatch("daily.yml", action="prune")
    say("Removing the low-view videos listed in the last report." if ok else f"Could not start the prune: {err}")
    sys.exit(0)

hist = json.load(open("data/history.json"))["videos"][-12:] if os.path.exists("data/history.json") else []
ctx = {"report": read("data/report.md"), "paused": os.path.exists("data/paused"),
       "recent_videos": [{"id": v["id"], "title": v["title"], "date": v["date"], "status": v.get("status")} for v in hist]}

PROMPT = """You are the assistant for the YouTube channel "Untold Moments" (automatic Shorts about historical mysteries and disasters).
The channel owner wrote (by email reply):
\"\"\"{body}\"\"\"

Context: {ctx}

Pick ONE action and answer with JSON only: {{"action": "...", "arg": "...", "reply": "..."}}
Actions:
- "status": owner asks how things are going / numbers / report. reply = short summary from the context.
- "pause": stop automatic daily posting.   - "resume": restart automatic daily posting.
- "post_now": generate and publish a video now. arg = optional exact Wikipedia article title for the story, else "".
- "delete": owner wants a video deleted. arg = its 11-character id from recent_videos (match by title). reply = ask them to reply exactly "CONFIRM DELETE <id>".
- "prune": delete low-view videos. reply = ask them to reply exactly "CONFIRM PRUNE".
- "chat": anything else: answer helpfully and honestly in 1-4 short sentences. If it needs code changes, say it must be asked in the Claude chat.
Never claim to have done something the action list cannot do. Do not say anything is queued, scheduled or in progress unless the context shows it. Keep reply short, plain English."""

from src import script_gen
try:
    _, raw = script_gen._chat([{"role": "user", "content": PROMPT.format(body=BODY, ctx=json.dumps(ctx)[:5000])}], temperature=0.3)
    j = script_gen._json_from(raw)
except Exception as e:
    say(f"I could not understand that right now ({str(e)[:80]}). Try again in a few minutes.")
    sys.exit(0)

act, arg, reply = j.get("action", "chat"), str(j.get("arg", "")).strip(), str(j.get("reply", "")).strip()
if act == "pause":
    open("data/paused", "w").write("paused by owner\n")
    subprocess.run("git config user.name shorts-bot && git config user.email bot@users.noreply.github.com && git add data/paused && git commit -qm 'pause posting' && git pull -q --rebase origin main && git push -q", shell=True)
    reply = reply or "Automatic posting is paused. Reply \"resume\" to start it again. Already scheduled videos still go live."
elif act == "resume":
    if os.path.exists("data/paused"):
        subprocess.run("git config user.name shorts-bot && git config user.email bot@users.noreply.github.com && git rm -q data/paused && git commit -qm 'resume posting' && git pull -q --rebase origin main && git push -q", shell=True)
    reply = reply or "Automatic posting is back on."
elif act == "post_now":
    ok, err = dispatch("daily.yml", action="post", privacy="public", story=arg)
    reply = ("Starting a new video now. It takes about 45-60 minutes and I will email you when it is up." if ok else f"Could not start it: {err}")
elif act == "status":
    reply = reply or ctx["report"][:1500] or "No report yet."
elif act not in ("delete", "prune", "chat"):
    reply = reply or "I am not sure what you want. You can say: pause, resume, post one now, delete a video, or how are we doing."
say(reply or "Done.")
