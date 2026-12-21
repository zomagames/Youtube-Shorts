"""Animated motion-graphic scenes made with PIL + ffmpeg (no external assets): timeline, counter, comparison bars."""
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
FONT = str(Path(__file__).resolve().parent.parent / "fonts" / "Anton-Regular.ttf")
NAVY, GOLD, WHITE, GREY = (12, 18, 34), (255, 196, 40), (245, 245, 240), (150, 160, 185)


def _f(size):
    return ImageFont.truetype(FONT, size)


def _bg():
    im = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(im)
    for y in range(0, H, 4):
        t = y / H
        d.rectangle([0, y, W, y + 4], fill=(int(12 + 18 * t), int(18 + 14 * t), int(34 + 40 * t)))
    return im


BG = None


def _bgt(t):
    """Background with a slowly drifting glow and moving grid lines so graphic scenes never feel static."""
    import math

    im = BG.copy()
    d = ImageDraw.Draw(im, "RGBA")
    for k in range(3):
        cx = W * (0.2 + 0.3 * k) + 120 * math.sin(t * 5 + k * 2)
        cy = H * (0.25 + 0.25 * k) + 160 * math.cos(t * 4 + k)
        r = 330 + 40 * k
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 196, 40, 10))
    off = int(t * 260) % 120
    for x in range(-120 + off, W, 120):
        d.line([(x, 0), (x, H)], fill=(255, 255, 255, 9), width=2)
    for y in range(-120 + off, H, 120):
        d.line([(0, y), (W, y)], fill=(255, 255, 255, 9), width=2)
    return im


def _ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def _write(frames_fn, dur, out):
    n = max(int(dur * FPS), 30)
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                          "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(out)],
                         stdin=subprocess.PIPE)
    for k in range(n):
        p.stdin.write(frames_fn(k / (n - 1)).tobytes())
    p.stdin.close()
    p.wait()
    return p.returncode == 0


def _fit(d, text, size, maxw):
    f = _f(size)
    while d.textlength(text, font=f) > maxw and size > 36:
        size -= 4
        f = _f(size)
    return f


def timeline(events, dur, out):
    events = events[:4]
    n = len(events)
    ys = [520 + k * (900 // max(n - 1, 1)) if n > 1 else 960 for k in range(n)]

    def frame(t):
        im = _bgt(t)
        d = ImageDraw.Draw(im)
        x = 250
        top, bot = ys[0], ys[-1]
        prog = _ease(t * 1.15)
        d.line([(x, top), (x, top + (bot - top) * prog)], fill=GOLD, width=10)
        for k, (date, label) in enumerate(events):
            appear = (k + 0.3) / (n + 0.6)
            a = _ease((t - appear * 0.8) / 0.12)
            if a <= 0:
                continue
            r = int(26 * a)
            d.ellipse([x - r, ys[k] - r, x + r, ys[k] + r], fill=GOLD, outline=WHITE, width=5)
            off = int((1 - a) * 60)
            d.text((x + 90 + off, ys[k] - 125), str(date), font=_f(120), fill=GOLD)
            lf = _fit(d, str(label), 60, W - x - 140)
            d.text((x + 90 + off, ys[k] + 30), str(label), font=lf, fill=tuple(int(c * a + 30 * (1 - a)) for c in WHITE))
        return im

    return _write(frame, dur, out)


def counter(start, end, label, dur, out, prefix="", suffix=""):
    def frame(t):
        im = _bgt(t)
        d = ImageDraw.Draw(im)
        v = start + (end - start) * _ease(t * 1.4)
        txt = f"{prefix}{int(round(v)):,}{suffix}"
        f = _fit(d, txt, 330, W - 120)
        d.text((W / 2, 800), txt, font=f, fill=GOLD, anchor="mm")
        lf = _fit(d, label.upper(), 90, W - 160)
        d.text((W / 2, 1050), label.upper(), font=lf, fill=WHITE, anchor="mm")
        d.rectangle([W / 2 - 160, 1130, W / 2 + 160, 1138], fill=GOLD)
        return im

    return _write(frame, dur, out)


def bars(items, unit, dur, out):
    items = items[:3]
    mx = max(v for _, v in items) or 1

    def frame(t):
        im = _bgt(t)
        d = ImageDraw.Draw(im)
        base = 1500
        bw = 220 if len(items) == 3 else 280
        gap = (W - len(items) * bw) // (len(items) + 1)
        for k, (name, v) in enumerate(items):
            x0 = gap + k * (bw + gap)
            h = int(900 * (v / mx) * _ease(t * 1.5 - k * 0.12))
            d.rectangle([x0, base - h, x0 + bw, base], fill=GOLD if v == mx else (110, 130, 190))
            val = f"{v:g} {unit}".strip()
            d.text((x0 + bw / 2, base - h - 50), val, font=_fit(d, val, 70, bw + gap - 10), fill=WHITE, anchor="mm")
            d.text((x0 + bw / 2, base + 70), str(name).upper(), font=_fit(d, str(name).upper(), 60, bw + gap - 10), fill=WHITE, anchor="mm")
        d.line([(60, base), (W - 60, base)], fill=GREY, width=4)
        return im

    return _write(frame, dur, out)


def listing(items, title, dur, out):
    items = items[:4]
    n = len(items)

    def frame(t):
        im = _bgt(t)
        d = ImageDraw.Draw(im)
        if title:
            d.text((W / 2, 330), title.upper(), font=_fit(d, title.upper(), 110, W - 140), fill=GOLD, anchor="mm")
        for k, txt in enumerate(items):
            a = _ease((t - (k + 0.2) / (n + 0.8) * 0.85) / 0.12)
            if a <= 0:
                continue
            y = 620 + k * 290
            x = int(110 - (1 - a) * 220)
            d.ellipse([x, y - 60, x + 120, y + 60], fill=GOLD)
            d.text((x + 60, y), str(k + 1), font=_f(90), fill=NAVY, anchor="mm")
            d.text((x + 170, y), str(txt), font=_fit(d, str(txt), 74, W - x - 230), fill=tuple(int(c * a + 25 * (1 - a)) for c in WHITE), anchor="lm")
        return im

    return _write(frame, dur, out)


def ring(pct, label, dur, out):
    import math

    pct = max(0.0, min(100.0, pct))

    def frame(t):
        im = _bgt(t)
        d = ImageDraw.Draw(im)
        cx, cy, r = W // 2, 820, 330
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(60, 72, 110), width=46)
        sweep = 360 * pct / 100 * _ease(t * 1.4)
        d.arc([cx - r, cy - r, cx + r, cy + r], -90, -90 + sweep, fill=GOLD, width=46)
        d.text((cx, cy), f"{int(round(pct * _ease(t * 1.4)))}%", font=_f(280), fill=WHITE, anchor="mm")
        d.text((cx, 1300), label.upper(), font=_fit(d, label.upper(), 90, W - 160), fill=GOLD, anchor="mm")
        return im

    return _write(frame, dur, out)


def render(g, dur, out):
    """g: validated graphic dict. Returns True when a clip was written."""
    global BG
    if BG is None:
        BG = _bg()
    t = g.get("type")
    if t == "timeline":
        return timeline(g["events"], dur, out)
    if t == "counter":
        return counter(g["from"], g["to"], g["label"], dur, out, g.get("prefix", ""), g.get("suffix", ""))
    if t == "bars":
        return bars(g["items"], g.get("unit", ""), dur, out)
    if t == "list":
        return listing(g["items"], g.get("title", ""), dur, out)
    if t == "ring":
        return ring(g["pct"], g["label"], dur, out)
    return False


def clean(g):
    """Validate/normalise what the language model wrote; returns None if unusable."""
    try:
        t = g.get("type")
        if t == "timeline":
            ev = [(str(a)[:10], str(b)[:34]) for a, b in g["events"] if str(a).strip() and str(b).strip()]
            return {"type": t, "events": ev[:4]} if len(ev) >= 2 else None
        if t == "counter":
            return {"type": t, "from": float(g.get("from", 0)), "to": float(g["to"]), "label": str(g["label"])[:40],
                    "prefix": str(g.get("prefix", ""))[:3], "suffix": str(g.get("suffix", ""))[:6]}
        if t == "bars":
            it = [(str(a)[:18], float(b)) for a, b in g["items"]]
            return {"type": t, "items": it[:3], "unit": str(g.get("unit", ""))[:8]} if len(it) >= 2 else None
        if t == "list":
            it = [str(x)[:40] for x in g["items"] if str(x).strip()]
            return {"type": t, "items": it[:4], "title": str(g.get("title", ""))[:24]} if len(it) >= 2 else None
        if t == "ring":
            return {"type": t, "pct": float(g["pct"]), "label": str(g["label"])[:36]}
    except Exception:
        return None
    return None
