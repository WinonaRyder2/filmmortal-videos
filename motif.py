"""
Per-episode card motif.

EP001's orange/brown/yellow candy dots were hardcoded on every card. Now each
episode gets its own motif, generated from its subject:

  shape   picked from the research "subject" (or the title / products):
          martini, olive, vodka, bond   -> olive (green olive + red pimento)
          sunglasses, ray-ban, aviator  -> lens  (aviator lens with highlight)
          sneaker, shoe, adidas, nike   -> sneaker
          watch, casio, rolex, omega    -> watch
          car, bmw, aston, wheel        -> wheel
          candy, mint, chocolate, m&m   -> candy
          anything else                 -> reel  (film reel)
  colors  taken from the episode's own product photo when there is one
          (dominant colors), otherwise the shape's natural colors.

A story or research file can pin it: "motif": {"shape": "olive", "colors": [[r,g,b], ...]}.
"""
import os
import re
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

KEYWORDS = [
    ("olive", r"martini|olive|vodka|cocktail|bond|007|shaken"),
    ("lens", r"sunglass|ray-?ban|aviator|wayfarer|shades|lens|oakley"),
    ("sneaker", r"sneaker|shoe|adidas|nike|jordan|reebok|converse|superstar"),
    ("watch", r"watch|casio|rolex|omega|timex|seiko|swatch"),
    ("wheel", r"\bcar\b|bmw|aston|wheel|audi|ford|porsche|mercedes|ferrari|\bz3\b"),
    ("candy", r"candy|mint|chocolate|m&m|reese|pieces|gum|snack|cereal"),
]
DEFAULT_COLORS = {
    "olive": [(96, 140, 54), (124, 168, 70), (214, 60, 48)],
    "lens": [(40, 52, 64), (196, 160, 82), (90, 120, 150)],
    "sneaker": [(240, 240, 240), (30, 30, 34), (220, 60, 60)],
    "watch": [(200, 200, 205), (40, 40, 46), (230, 190, 90)],
    "wheel": [(30, 30, 34), (180, 184, 190), (220, 60, 60)],
    "candy": [(255, 120, 20), (110, 60, 30), (255, 205, 40)],
    "reel": [(200, 200, 210), (70, 70, 80), (255, 192, 77)],
}


def pick_shape(text):
    t = (text or "").lower()
    for shape, rx in KEYWORDS:
        if re.search(rx, t):
            return shape
    return "reel"


def photo_colors(path, n=3):
    """Dominant colors of a product photo (opaque pixels only)."""
    try:
        im = Image.open(path).convert("RGBA")
    except Exception:  # noqa: BLE001
        return None
    im.thumbnail((160, 160))
    a = np.asarray(im).reshape(-1, 4).astype(np.float32)
    a = a[a[:, 3] > 200][:, :3]
    if len(a) < 50:
        return None
    # drop near-white / near-black background-ish pixels, keep saturated ones first
    lum = a.mean(1)
    keep = a[(lum > 25) & (lum < 240)]
    if len(keep) < 50:
        keep = a
    rng = np.random.default_rng(3)
    cent = keep[rng.choice(len(keep), n, replace=False)]
    for _ in range(12):
        d = ((keep[:, None, :] - cent[None]) ** 2).sum(2)
        lab = d.argmin(1)
        for k in range(n):
            if (lab == k).any():
                cent[k] = keep[lab == k].mean(0)
    counts = np.bincount(lab, minlength=n)
    s2 = cent.max(1) - cent.min(1)
    order = np.argsort(-(counts * (0.4 + s2 / 255)))
    return [tuple(int(v) for v in cent[k]) for k in order]


def resolve(story, research, here):
    pinned = (story.get("motif") or (research or {}).get("motif") or {})
    subject = " ".join(str(x) for x in [
        (research or {}).get("subject", ""), story.get("title", ""), " ".join((story.get("products") or {}).keys())])
    shape = pinned.get("shape") or pick_shape(subject)
    colors = pinned.get("colors")
    if not colors:
        for p in (story.get("products") or {}).values():
            c = photo_colors(os.path.join(here, p["src"]))
            if c:
                # keep the shape's own body color first so an olive stays an olive
                colors = [DEFAULT_COLORS[shape][0]] + c[:2] if shape in ("olive", "candy") else c
                break
    colors = [tuple(c) for c in (colors or DEFAULT_COLORS[shape])]
    return {"shape": shape, "colors": colors}


# ------------------------------------------------------------------ drawing
def _glow(img, col, k=0.5):
    glow = img.split()[3].filter(ImageFilter.GaussianBlur(10))
    g = Image.new("RGBA", img.size, tuple(col) + (0,))
    g.putalpha(glow.point(lambda v: int(v * k)))
    return Image.alpha_composite(g, img)


def _hl(col, amt=90):
    return tuple(min(255, v + amt) for v in col)


@lru_cache(None)
def icon(shape, r, col, accent):
    """One motif icon, ~2r across."""
    r = int(r)
    s = r * 2 + 34
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    o = 17
    if shape == "olive":
        d.ellipse([o, o + r * 0.18, o + 2 * r, o + 2 * r - r * 0.18], fill=col + (255,))
        d.ellipse([o + r * 0.62, o + r * 0.62, o + r * 1.38, o + r * 1.38], fill=accent + (255,))
        d.ellipse([o + r * 0.25, o + r * 0.35, o + r * 0.7, o + r * 0.6], fill=_hl(col) + (150,))
    elif shape == "lens":
        d.ellipse([o, o + r * 0.1, o + 2 * r, o + 2 * r - r * 0.1], fill=col + (255,))
        d.ellipse([o, o + r * 0.1, o + 2 * r, o + 2 * r - r * 0.1], outline=accent + (255,), width=max(2, r // 7))
        d.polygon([(o + r * 0.45, o + r * 0.5), (o + r * 0.85, o + r * 0.35), (o + r * 0.6, o + r * 1.0)],
                  fill=(255, 255, 255, 120))
    elif shape == "sneaker":
        d.rounded_rectangle([o, o + r * 1.25, o + 2 * r, o + r * 1.6], r // 5, fill=(245, 245, 245, 255))
        d.polygon([(o + r * 0.05, o + r * 1.3), (o + r * 0.15, o + r * 0.55), (o + r * 0.85, o + r * 0.45),
                   (o + r * 1.15, o + r * 0.9), (o + r * 1.95, o + r * 1.05), (o + r * 1.98, o + r * 1.3)],
                  fill=col + (255,))
        for k in range(3):
            x = o + r * (0.5 + 0.22 * k)
            d.line([(x, o + r * 0.62), (x + r * 0.18, o + r * 1.22)], fill=accent + (255,), width=max(2, r // 9))
    elif shape == "watch":
        d.rounded_rectangle([o + r * 0.7, o - r * 0.0, o + r * 1.3, o + 2 * r], r // 6, fill=_hl(col, -60) + (255,))
        d.ellipse([o + r * 0.25, o + r * 0.25, o + r * 1.75, o + r * 1.75], fill=col + (255,))
        d.ellipse([o + r * 0.42, o + r * 0.42, o + r * 1.58, o + r * 1.58], fill=(20, 20, 24, 255))
        d.line([(o + r, o + r), (o + r, o + r * 0.6)], fill=accent + (255,), width=max(2, r // 8))
        d.line([(o + r, o + r), (o + r * 1.3, o + r * 1.1)], fill=(240, 240, 240, 255), width=max(2, r // 10))
    elif shape == "wheel":
        d.ellipse([o, o, o + 2 * r, o + 2 * r], fill=(24, 24, 28, 255))
        d.ellipse([o + r * 0.35, o + r * 0.35, o + r * 1.65, o + r * 1.65], fill=col + (255,))
        for k in range(5):
            import math
            a = k * 2 * math.pi / 5
            d.line([(o + r, o + r), (o + r + r * 0.6 * math.cos(a), o + r + r * 0.6 * math.sin(a))],
                   fill=(30, 30, 34, 255), width=max(2, r // 7))
        d.ellipse([o + r * 0.85, o + r * 0.85, o + r * 1.15, o + r * 1.15], fill=accent + (255,))
    elif shape == "candy":
        d.ellipse([o, o + r * 0.15, o + 2 * r, o + 2 * r - r * 0.15], fill=col + (255,))
        d.ellipse([o + r * 0.45, o + r * 0.35, o + r * 0.95, o + r * 0.65], fill=_hl(col) + (170,))
    else:  # reel
        d.ellipse([o, o, o + 2 * r, o + 2 * r], fill=col + (255,))
        for (fx, fy) in ((0.55, 0.55), (1.45, 0.55), (0.55, 1.45), (1.45, 1.45), (1.0, 1.0)):
            rr = r * (0.22 if (fx, fy) != (1.0, 1.0) else 0.14)
            d.ellipse([o + r * fx - rr, o + r * fy - rr, o + r * fx + rr, o + r * fy + rr], fill=(16, 16, 20, 255))
    return _glow(img, col)


def draw(canvas, motif, i, x, y, r, alpha, place):
    cols = motif["colors"]
    col = tuple(cols[i % len(cols)])
    accent = tuple(cols[(i + 1) % len(cols)]) if motif["shape"] != "olive" else (214, 60, 48)
    place(canvas, icon(motif["shape"], int(r), col, accent), x, y, alpha=alpha)
