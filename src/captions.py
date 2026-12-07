"""Word-by-word highlighted captions as an ASS subtitle file."""
from .config import W, H

HEADER = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,DejaVu Sans,72,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,6,3,2,80,80,430,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

WHITE = r"{\c&HFFFFFF&}"
YELLOW = r"{\c&H00FFFF&}"  # ASS is BGR → this is yellow


def _ts(t):
    t = max(t, 0.0)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def _clean(w):
    return w.replace("{", "(").replace("}", ")").replace("\n", " ").upper()


MAX_CHARS = 16   # one caption line must fit the screen width at this font size
MAX_WORDS = 3


def _chunks(words):
    cur, n = [], 0
    for w in words:
        t = _clean(w["text"])
        if cur and (len(cur) >= MAX_WORDS or n + 1 + len(t) > MAX_CHARS):
            yield cur
            cur, n = [], 0
        cur.append(w)
        n += len(t) + (1 if n else 0)
        if w["text"].rstrip().endswith((".", "?", "!", ",", ";", ":")):
            yield cur
            cur, n = [], 0
    if cur:
        yield cur


def build_events(words):
    """Returns [(start, end, chunk_index, word_index, chunk)] that NEVER overlap in time."""
    ev = []
    for chunk in _chunks(words):
        for i, w in enumerate(chunk):
            start = w["start"]
            end = chunk[i + 1]["start"] if i + 1 < len(chunk) else w["end"] + 0.12
            ev.append([start, end, chunk, i])
    ev.sort(key=lambda e: e[0])
    for k, e in enumerate(ev):
        if k + 1 < len(ev):
            e[1] = min(e[1], ev[k + 1][0])      # never run into the next caption
        if k and e[0] < ev[k - 1][1]:
            e[0] = ev[k - 1][1]
        e[1] = max(e[1], e[0] + 0.04)           # keep a minimum visible time
    # the max() above can push an end past the next start on very fast speech: fix once more
    for k in range(len(ev) - 1):
        if ev[k][1] > ev[k + 1][0]:
            ev[k + 1][0] = ev[k][1]
    return ev


def build_ass(words, path):
    """words: [{'text','start','end'}] in absolute video time."""
    lines = [HEADER]
    for start, end, chunk, i in build_events(words):
        text = " ".join((YELLOW if j == i else WHITE) + _clean(x["text"]) for j, x in enumerate(chunk))
        n = sum(len(_clean(x["text"])) for x in chunk) + len(chunk) - 1
        fs = max(44, min(72, int(880 / (0.85 * n))))   # long lines shrink instead of leaving the screen
        lines.append(f"Dialogue: 0,{_ts(start)},{_ts(end)},Cap,,0,0,0,,{{\\fs{fs}}}{text}\n")
    with open(path, "w", encoding="utf-8") as f:
        f.write("".join(lines))
