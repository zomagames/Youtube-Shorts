"""Word-by-word highlighted captions as an ASS subtitle file.

Design rules (so the text never jumps around):
  * ONE fixed anchor point for every caption (\\an5\\pos): text is always centred on the same spot.
  * ONE fixed font size. Only a very long single word is shrunk to stay on screen.
  * Max 2 words per group, groups never overlap in time.
  * The word being spoken is highlighted; a short pop-in plays when a new group appears.
"""
from .config import H, W

FONT = "Anton"          # the file lives in fonts/ and is loaded through ffmpeg's fontsdir option
FONT_SIZE = 170
POS_X, POS_Y = W // 2, int(H * 0.64)   # above the area YouTube covers with its own buttons and title
MAX_CHARS = 14
MAX_WORDS = 2
AVG_CHAR_W = 0.30       # measured: an uppercase Anton letter is about 0.26 x font size wide (generous)
MAX_WIDTH = 900         # px; keeps a 90 px margin on each side

HEADER = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{FONT},{FONT_SIZE},&H00FFFFFF,&H00FFFFFF,&H00101010,&H90000000,0,0,0,0,100,100,2,0,1,11,5,5,60,60,60,1
Style: Credit,{FONT},34,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,0.5,0,1,3,0,1,40,40,40,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

WHITE = r"{\c&HFFFFFF&}"
YELLOW = r"{\c&H00E5FF&}"   # ASS colours are BGR, so this is a warm yellow (#FFE500)


def _ts(t):
    t = max(t, 0.0)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def _clean(w):
    return w.replace("{", "(").replace("}", ")").replace("\n", " ").upper()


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
    """Returns [[start, end, chunk, word_index]] that NEVER overlap in time."""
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
    for k in range(len(ev) - 1):                # the max() above can push an end past the next start
        if ev[k][1] > ev[k + 1][0]:
            ev[k + 1][0] = ev[k][1]
    return ev


def _size_for(n_chars):
    """Fixed size, unless the line would not fit the screen (only very long words)."""
    fit = int(MAX_WIDTH / (AVG_CHAR_W * max(n_chars, 1)))
    return min(FONT_SIZE, max(60, fit))


def build_ass(words, path, credits=(), overlays=()):
    """words: [{'text','start','end'}] in absolute video time. credits: [(start, end, text)] small photo credits."""
    lines = [HEADER]
    last_chunk = None
    for start, end, chunk, i in build_events(words):
        text = " ".join((YELLOW if j == i else WHITE) + _clean(x["text"]) for j, x in enumerate(chunk))
        n = sum(len(_clean(x["text"])) for x in chunk) + len(chunk) - 1
        tags = rf"{{\an5\pos({POS_X},{POS_Y})\fs{_size_for(n)}}}"
        if chunk is not last_chunk:   # pop-in only when a NEW group appears, not on each highlight change
            tags += r"{\fscx82\fscy82\t(0,110,\fscx100\fscy100)}"
            last_chunk = chunk
        lines.append(f"Dialogue: 0,{_ts(start)},{_ts(end)},Cap,,0,0,0,,{tags}{text}\n")
    for cs, ce, ctext in credits:
        ctext = ctext.replace("{", "(").replace("}", ")").replace("\n", " ")
        lines.append(f"Dialogue: 1,{_ts(cs)},{_ts(ce)},Credit,,0,0,0,,{{\\an1\\pos(40,1600)\\alpha&H40&}}{ctext}\n")
    for os_, oe, otext in overlays:
        otext = otext.replace("{", "(").replace("}", ")").replace("\n", " ").upper()
        lines.append(f"Dialogue: 2,{_ts(os_)},{_ts(oe)},Credit,,0,0,0,,{{\\an8\\pos(540,300)\\fs140\\bord10\\3c&H101010&\\c&H0000E5FF&\\fscx85\\fscy85\\t(0,140,\\fscx100\\fscy100)}}{otext}\n")
    with open(path, "w", encoding="utf-8") as f:
        f.write("".join(lines))
