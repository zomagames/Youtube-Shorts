"""Word-by-word highlighted captions as an ASS subtitle file."""
from .config import W, H

HEADER = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,DejaVu Sans,68,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,6,3,2,80,80,280,1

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


def _chunks(words, size=3):
    cur = []
    for w in words:
        cur.append(w)
        if len(cur) == size or w["text"].rstrip().endswith((".", "?", "!")):
            yield cur
            cur = []
    if cur:
        yield cur


def build_ass(words, path):
    """words: [{'text','start','end'}] in absolute video time."""
    lines = [HEADER]
    for chunk in _chunks(words):
        for i, w in enumerate(chunk):
            start = w["start"]
            # End just before the next word starts (or a tiny bit after last word)
            end = chunk[i + 1]["start"] if i + 1 < len(chunk) else w["end"] + 0.12

            parts = []
            for j, x in enumerate(chunk):
                color = YELLOW if j == i else WHITE
                parts.append(f"{color}{_clean(x['text'])}")

            # Single clean line – no overlapping dialogues
            text = " ".join(parts)
            lines.append(
                f"Dialogue: 0,{_ts(start)},{_ts(end)},Cap,,0,0,0,,{text}\n"
            )

    with open(path, "w", encoding="utf-8") as f:
        f.write("".join(lines))
