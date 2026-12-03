#!/usr/bin/env python3
"""
Filmmortal "Placement Files" video engine.

Turns one story file (stories/*.json) into a finished vertical video
(1080x1920, 30 fps) plus a metadata file for the uploader:

  1. Voice   - free open-source Kokoro voice, one clip per beat
  2. Music   - original synthesized score (no licensing), ducked under voice
  3. SFX     - synthesized impacts / whooshes / ticks
  4. Picture - kinetic type + drawn graphics, film grain, light leaks,
               word-by-word captions, the ORIGINAL Filmmortal logo (never redrawn)
  5. Mix     - loudness normalized to -14 LUFS, H.264 + AAC

No movie clips, no movie stills, no third-party logos: nothing to claim.

Usage:
    python3 engine.py stories/001-et-reeses-pieces.json --out out/
"""

import argparse
import json
import math
import os
import random
import re
import subprocess
import sys
from functools import lru_cache

import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy.signal import butter, lfilter

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FPS = 1080, 1920, 30
SR = 48000

# ---------------------------------------------------------------- palette
INK = (244, 244, 247)
MUTE = (161, 161, 176)
DIM = (108, 108, 122)
BG = (5, 5, 7)
RED = (255, 45, 79)

LOOKS = {  # rotate per episode so the channel never looks like one template
    "amber":  {"accent": (255, 192, 77), "leak1": (255, 150, 40), "leak2": (123, 97, 255)},
    "violet": {"accent": (143, 120, 255), "leak1": (123, 97, 255), "leak2": (255, 90, 110)},
    "mint":   {"accent": (52, 226, 165), "leak1": (40, 180, 140), "leak2": (143, 180, 255)},
    "red":    {"accent": (255, 90, 110), "leak1": (255, 60, 80), "leak2": (255, 170, 60)},
}

CANDY = [(255, 120, 20), (255, 120, 20), (110, 60, 30), (255, 205, 40)]

FONT_DIR = os.path.join(HERE, "fonts")
LOGO = os.path.join(HERE, "brand", "filmmortal-original@2x.png")


@lru_cache(None)
def font(kind, size):
    files = {
        "display": "archivo-latin-900-normal.woff",
        "display8": "archivo-latin-800-normal.woff",
        "bold": "Geist-Bold.ttf",
        "semi": "Geist-SemiBold.ttf",
        "mono": "GeistMono-Medium.ttf",
    }
    return ImageFont.truetype(os.path.join(FONT_DIR, files[kind]), size)


# ---------------------------------------------------------------- easing
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease_out(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def ease_back(x):
    x = clamp(x)
    c1, c3 = 1.9, 2.9
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def prog(t, t0, dur):
    return clamp((t - t0) / dur) if dur > 0 else 1.0


# ---------------------------------------------------------------- text layers
@lru_cache(None)
def text_layer(text, kind, size, fill, glow=None, stroke=0, stroke_fill=(0, 0, 0), track=0):
    f = font(kind, size)
    pad = 80 if glow else 24
    if track:
        widths = [f.getbbox(ch)[2] for ch in text]
        tw = sum(widths) + track * (len(text) - 1)
    else:
        bb = f.getbbox(text, stroke_width=stroke)
        tw = bb[2] - bb[0]
    asc, desc = f.getmetrics()
    th = asc + desc + stroke * 2
    img = Image.new("RGBA", (int(tw) + pad * 2 + stroke * 2, th + pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if track:
        x = pad
        for ch, w_ in zip(text, widths):
            d.text((x, pad), ch, font=f, fill=fill)
            x += w_ + track
    else:
        bb = f.getbbox(text, stroke_width=stroke)
        d.text((pad - bb[0], pad), text, font=f, fill=fill,
               stroke_width=stroke, stroke_fill=stroke_fill)
    if glow:
        a = img.split()[3]
        g1 = a.filter(ImageFilter.GaussianBlur(10)).point(lambda v: int(v * 0.9))
        g2 = a.filter(ImageFilter.GaussianBlur(34)).point(lambda v: int(v * 0.6))
        base = Image.new("RGBA", img.size, glow + (0,))
        out = Image.new("RGBA", img.size, (0, 0, 0, 0))
        for g in (g2, g1):
            layer = base.copy()
            layer.putalpha(g)
            out = Image.alpha_composite(out, layer)
        img = Image.alpha_composite(out, img)
    return img


def fit_size(text, kind, start, max_w):
    s = start
    while s > 30:
        bb = font(kind, s).getbbox(text)
        if bb[2] - bb[0] <= max_w:
            return s
        s -= 4
    return s


def place(canvas, layer, cx, cy, scale=1.0, alpha=1.0, rot=0.0):
    if alpha <= 0.01 or scale <= 0.01:
        return
    lay = layer
    if abs(scale - 1) > 0.005:
        lay = lay.resize((max(1, int(lay.width * scale)), max(1, int(lay.height * scale))),
                         Image.BILINEAR)
    if rot:
        lay = lay.rotate(rot, resample=Image.BICUBIC, expand=True)
    if alpha < 0.999:
        a = lay.split()[3].point(lambda v: int(v * alpha))
        lay = lay.copy()
        lay.putalpha(a)
    canvas.alpha_composite(lay, (int(cx - lay.width / 2), int(cy - lay.height / 2)))


# ---------------------------------------------------------------- voice
def tts_beats(beats, voice, speed):
    from kokoro_onnx import Kokoro
    k = Kokoro(os.path.join(HERE, "models", "kokoro-v1.0.onnx"),
               os.path.join(HERE, "models", "voices-v1.0.bin"))
    clips = []
    for b in beats:
        spoken = b.get("speak", b["say"])
        s, sr = k.create(spoken, voice=voice, speed=speed, lang="en-us")
        s = np.asarray(s, dtype=np.float32)
        # trim silence at the edges
        thr = 0.01 * np.max(np.abs(s))
        idx = np.where(np.abs(s) > thr)[0]
        s = s[max(0, idx[0] - int(0.06 * sr)): idx[-1] + int(0.08 * sr)]
        # 24k -> 48k
        x_old = np.arange(len(s))
        x_new = np.linspace(0, len(s) - 1, int(len(s) * SR / sr))
        clips.append(np.interp(x_new, x_old, s).astype(np.float32))
    return clips


def word_times(text, start, dur):
    """Spread the words of a line across its spoken duration (by length)."""
    words = text.split()
    weights = [len(re.sub(r"[^\w$%&']", "", w)) + 2.2 for w in words]
    total = sum(weights)
    out, t = [], start
    for w, wt in zip(words, weights):
        d = dur * wt / total
        out.append((w, t, t + d))
        t += d
    return out


# ---------------------------------------------------------------- music + sfx
def lowpass(x, cutoff):
    b, a = butter(2, cutoff / (SR / 2), "low")
    return lfilter(b, a, x)


def highpass(x, cutoff):
    b, a = butter(2, cutoff / (SR / 2), "high")
    return lfilter(b, a, x)


def synth_score(total, seed=3):
    """Dark, slow cinematic bed: Am - F - C - G pads + soft heartbeat pulse."""
    rng = np.random.default_rng(seed)
    n = int(total * SR)
    t = np.arange(n) / SR
    out = np.zeros(n)
    bar = 4 * 60 / 76  # 76 bpm, 4/4
    chords = [[57, 60, 64], [53, 57, 60], [48, 55, 64], [55, 59, 62]]  # midi
    for i in range(int(total / bar) + 1):
        c = chords[i % 4]
        s0 = int(i * bar * SR)
        s1 = min(n, int((i + 1) * bar * SR + 0.6 * SR))
        if s0 >= n:
            break
        tt = t[s0:s1] - i * bar
        seg = np.zeros(s1 - s0)
        for m in c + [c[0] - 12]:
            f = 440 * 2 ** ((m - 69) / 12)
            for det in (-0.12, 0.0, 0.11):
                ff = f * 2 ** (det / 12)
                ph = rng.random() * 6.28
                seg += np.sign(np.sin(2 * np.pi * ff * tt + ph)) * 0.25 + np.sin(2 * np.pi * ff * tt + ph)
        env = np.minimum(1, tt / 1.2) * np.minimum(1, np.maximum(0, (bar + 0.6 - tt) / 0.9))
        out[s0:s1] += seg * env
    out = lowpass(out, 900)
    # heartbeat pulse
    beat = 60 / 76
    k = 0
    while k * beat < total:
        s0 = int(k * beat * SR)
        L = int(0.35 * SR)
        tt = np.arange(L) / SR
        thump = np.sin(2 * np.pi * (48 + 30 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 9)
        e = min(n, s0 + L)
        out[s0:e] += thump[: e - s0] * 3.0
        k += 1
    out /= np.max(np.abs(out)) + 1e-9
    return out * 0.5


def sfx_impact():
    L = int(0.9 * SR)
    t = np.arange(L) / SR
    boom = np.sin(2 * np.pi * (40 + 70 * np.exp(-t * 18)) * t) * np.exp(-t * 5)
    noise = lowpass(np.random.default_rng(1).standard_normal(L), 2500) * np.exp(-t * 22) * 0.6
    return (boom + noise) * 0.9


def sfx_whoosh(d=0.85):
    """Soft-air transition (Sal, 2026-12-02: the old bright swipe was jarring).
    Dark noise under a slow-moving lowpass (450->1500->500 Hz), a sin^3
    envelope, and a faint breath-tone gliding underneath. Pleasant, still
    clearly a transition."""
    L = int(d * SR)
    t = np.arange(L) / SR
    nz = np.random.default_rng(2).standard_normal(L)
    out = np.zeros(L)
    chunks = 24
    win = int(np.ceil(L / chunks)) * 2
    prof = 450 + 1050 * np.sin(np.pi * np.arange(chunks) / (chunks - 1)) ** 1.5
    for i, cut in enumerate(prof):
        s = int(i * L / chunks)
        e = min(L, s + win)
        seg = lowpass(nz[s:e], float(cut))
        out[s:e] += seg * np.hanning(len(seg))
    out = highpass(out, 180)
    out /= (np.max(np.abs(out)) + 1e-9)
    env = np.sin(np.pi * t / d) ** 3
    f = 280 + 190 * np.sin(np.pi * t / d) - 40 * (t / d)
    ph = np.cumsum(2 * np.pi * f / SR)
    tone = np.sin(ph) * 0.16
    return (out * 0.85 + tone) * env * 0.24


def sfx_tick():
    L = int(0.06 * SR)
    t = np.arange(L) / SR
    return np.sin(2 * np.pi * 2400 * t) * np.exp(-t * 90) * 0.25


def sfx_pop():
    L = int(0.12 * SR)
    t = np.arange(L) / SR
    return np.sin(2 * np.pi * (600 + 900 * np.exp(-t * 40)) * t) * np.exp(-t * 35) * 0.22


def sfx_riser(d=1.4):
    L = int(d * SR)
    t = np.arange(L) / SR
    nz = highpass(np.random.default_rng(5).standard_normal(L), 800)
    tone = np.sin(2 * np.pi * (200 + 500 * (t / d) ** 2) * t) * 0.3
    return (nz * 0.25 + tone) * (t / d) ** 2 * 0.5


def add(track, clip, at, gain=1.0):
    s0 = int(at * SR)
    if s0 >= len(track):
        return
    e = min(len(track), s0 + len(clip))
    track[s0:e] += clip[: e - s0] * gain


# ---------------------------------------------------------------- backgrounds
class Backdrop:
    def __init__(self, look, seed=11):
        rng = np.random.default_rng(seed)
        bw, bh = W + 360, H + 480
        yy, xx = np.mgrid[0:bh, 0:bw].astype(np.float32)
        img = np.zeros((bh, bw, 3), np.float32) + np.array(BG, np.float32)
        for color, cx, cy, r, s in ((look["leak1"], 0.15, 0.2, 700, 0.30),
                                    (look["leak2"], 0.85, 0.78, 800, 0.24),
                                    (look["leak1"], 0.75, 0.05, 420, 0.12)):
            g = np.exp(-(((xx - cx * bw) ** 2 + (yy - cy * bh) ** 2) / (2 * r * r)))
            img += g[..., None] * np.array(color, np.float32) * s
        self.canvas = np.clip(img, 0, 255).astype(np.uint8)
        # vignette
        cy_, cx_ = H / 2, W / 2
        y2, x2 = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.sqrt(((x2 - cx_) / (W * 0.62)) ** 2 + ((y2 - cy_) / (H * 0.62)) ** 2)
        self.vig = np.clip(1.0 - 0.55 * np.clip(d - 0.35, 0, 1) ** 1.4, 0, 1)[..., None].astype(np.float32)
        # film grain (cycled)
        self.grain = [(rng.standard_normal((H // 2, W // 2)) * 9).astype(np.int16)
                      .repeat(2, 0).repeat(2, 1)[..., None] for _ in range(6)]
        # starfield for "night" beats
        self.stars = [(rng.random() * W, rng.random() * H * 0.75, rng.random() * 2.2 + 0.6,
                       rng.random() * 6.28) for _ in range(140)]

    def base(self, t):
        ox = int(180 + 150 * math.sin(t * 0.13))
        oy = int(240 + 200 * math.sin(t * 0.09 + 1.0))
        return Image.fromarray(self.canvas[oy:oy + H, ox:ox + W].copy()).convert("RGBA")

    def finish(self, frame_rgb, i):
        a = frame_rgb.astype(np.float32) * self.vig
        a = a.astype(np.int16) + self.grain[i % len(self.grain)]
        return np.clip(a, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------- beat renderers
class Ctx:
    def __init__(self, look, backdrop):
        self.look = look
        self.acc = look["accent"]
        self.bd = backdrop
        self.sfx = []  # (time, kind)


CX = 500          # content centre x (keeps clear of the platform buttons on the right)
TOP, MID = 420, 820


def draw_big_lines(c, lines, t, dur, color_last=True, y0=None, start=0.0, step=None, max_w=880):
    n = len(lines)
    step = step if step is not None else max(0.22, dur * 0.55 / max(1, n))
    sizes = [fit_size(l, "display", 190, max_w) for l in lines]
    total_h = sum(int(s * 1.02) for s in sizes)
    y = (y0 if y0 is not None else MID - total_h / 2)
    for i, (l, s) in enumerate(zip(lines, sizes)):
        p = prog(t, start + i * step, 0.38)
        col = c.acc if (color_last and i == n - 1) else INK
        glow = c.acc if (color_last and i == n - 1) else None
        lay = text_layer(l, "display", s, col, glow)
        place(c.canvas, lay, CX, y + s * 0.51, scale=1 + 0.18 * (1 - ease_back(p)), alpha=ease_out(p * 1.6))
        y += int(s * 1.02)
    return y


def kicker(c, text, t, y=TOP - 90):
    p = ease_out(prog(t, 0.05, 0.5))
    lay = text_layer(text, "mono", 36, c.acc, track=6)
    place(c.canvas, lay, CX, y, alpha=p)
    d = ImageDraw.Draw(c.canvas)
    w = int(300 * p)
    d.rectangle([CX - w, y + 34, CX + w, y + 37], fill=c.acc + (200,))


def v_cold_open(c, b, t, dur):
    # first frame must already carry the hook (it is the thumbnail people see before swiping)
    kicker(c, b.get("kicker", ""), t + 0.6)
    draw_big_lines(c, b["big"], t, dur, start=-0.45, step=0.5)


def v_stamp(c, b, t, dur):
    lay = text_layer(b["big"][0], "display", 230, INK)
    place(c.canvas, lay, CX, MID - 40, alpha=ease_out(prog(t, 0, 0.25)))
    p = prog(t, 0.3, 0.22)
    if p > 0:
        sl = stamp_layer(b["stamp"])
        shake = (1 - p) * 10
        place(c.canvas, sl, CX + random.uniform(-shake, shake), MID + 120,
              scale=1 + 1.2 * (1 - ease_out(p)), alpha=ease_out(p * 2), rot=-11)


@lru_cache(None)
def stamp_layer(word):
    f = font("display", 150)
    bb = f.getbbox(word)
    w, h = bb[2] - bb[0] + 110, bb[3] - bb[1] + 90
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([6, 6, w - 6, h - 6], 18, outline=RED + (255,), width=12)
    d.text((55 - bb[0], 45 - bb[1]), word, font=f, fill=RED + (255,))
    # worn ink texture
    a = np.array(img.split()[3]).astype(np.float32)
    rng = np.random.default_rng(4)
    a *= (rng.random(a.shape) > 0.13)
    img.putalpha(Image.fromarray(a.astype(np.uint8)))
    return img


def v_script_lock(c, b, t, dur):
    p = ease_out(prog(t, 0, 0.5))
    pw, ph = 600, 780
    x0, y0 = CX - pw / 2, MID - ph / 2 + 60 * (1 - p)
    page = paper_layer(b["label"], b["note"])
    place(c.canvas, page, CX, y0 + ph / 2, alpha=p, rot=-3 * (1 - p) + 2)
    # padlock drops in
    lp = prog(t, 0.55, 0.35)
    if lp > 0:
        lk = lock_layer(c.acc)
        place(c.canvas, lk, CX + 200, y0 + 120 + (1 - ease_back(lp)) * -260, alpha=ease_out(lp * 2))


@lru_cache(None)
def paper_layer(label, note):
    pw, ph = 600, 780
    img = Image.new("RGBA", (pw + 40, ph + 40), (0, 0, 0, 0))
    shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rectangle([28, 28, pw + 20, ph + 20], fill=(0, 0, 0, 160))
    img = Image.alpha_composite(img, shadow.filter(ImageFilter.GaussianBlur(14)))
    d = ImageDraw.Draw(img)
    d.rectangle([12, 12, pw + 12, ph + 12], fill=(236, 235, 230, 255))
    f = font("mono", 54)
    bb = f.getbbox(label)
    d.text((12 + pw / 2 - (bb[2] - bb[0]) / 2, 150), label, font=f, fill=(30, 30, 34))
    rng = random.Random(7)
    y = 290
    while y < ph - 40:
        L = rng.randint(220, 470)
        d.rectangle([80, y, 80 + L, y + 12], fill=(185, 184, 178))
        y += rng.choice([34, 34, 58])
    nf = font("mono", 30)
    d.text((70, 60), note, font=nf, fill=RED)
    return img


@lru_cache(None)
def lock_layer(color):
    img = Image.new("RGBA", (260, 300), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.arc([60, 10, 200, 170], 180, 360, fill=color + (255,), width=26)
    d.rectangle([60, 85, 86, 130], fill=color + (255,))
    d.rectangle([174, 85, 200, 130], fill=color + (255,))
    d.rounded_rectangle([30, 120, 230, 290], 26, fill=color + (255,))
    d.ellipse([112, 170, 148, 206], fill=(20, 16, 10, 255))
    d.rectangle([123, 195, 137, 240], fill=(20, 16, 10, 255))
    glow = img.split()[3].filter(ImageFilter.GaussianBlur(22))
    g = Image.new("RGBA", img.size, color + (0,))
    g.putalpha(glow.point(lambda v: int(v * 0.6)))
    return Image.alpha_composite(g, img)


def candy_dot(c_img, x, y, r, col, alpha=1.0):
    lay = candy_layer(int(r), col)
    place(c_img, lay, x, y, alpha=alpha)


@lru_cache(None)
def candy_layer(r, col):
    s = r * 2 + 30
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse([15, 15 + r * 0.15, 15 + 2 * r, 15 + 2 * r - r * 0.15], fill=col + (255,))
    hl = tuple(min(255, v + 90) for v in col)
    d.ellipse([15 + r * 0.45, 15 + r * 0.35, 15 + r * 0.95, 15 + r * 0.65], fill=hl + (170,))
    glow = img.split()[3].filter(ImageFilter.GaussianBlur(10))
    g = Image.new("RGBA", img.size, col + (0,))
    g.putalpha(glow.point(lambda v: int(v * 0.5)))
    return Image.alpha_composite(g, img)


def v_handoff(c, b, t, dur):
    p0 = ease_out(prog(t, 0, 0.4))
    frm = text_layer(b["from"], "display", 150, DIM)
    place(c.canvas, frm, CX, TOP + 40, alpha=p0)
    sp = ease_out(prog(t, 0.35, 0.35))
    if sp > 0:
        d = ImageDraw.Draw(c.canvas)
        half = frm.width / 2 - 70
        d.rectangle([CX - half, TOP + 38, CX - half + 2 * half * sp, TOP + 50], fill=RED + (255,))
    ap = ease_out(prog(t, 0.5, 0.5))
    if ap > 0:
        d = ImageDraw.Draw(c.canvas)
        y1, y2 = TOP + 150, TOP + 150 + 190 * ap
        d.rectangle([CX - 5, y1, CX + 5, y2], fill=c.acc + (255,))
        if ap > 0.9:
            d.polygon([(CX - 34, y2 - 10), (CX + 34, y2 - 10), (CX, y2 + 34)], fill=c.acc + (255,))
    hp = prog(t, 0.95, 0.4)
    to = text_layer(b["to"], "display", fit_size(b["to"], "display", 190, 900), c.acc, c.acc)
    place(c.canvas, to, CX, TOP + 510, scale=1 + 0.18 * (1 - ease_back(hp)), alpha=ease_out(hp * 1.5))
    sp2 = ease_out(prog(t, 1.6, 0.4))
    sub = text_layer(b["sub"], "bold", 64, INK)
    place(c.canvas, sub, CX, TOP + 680, alpha=sp2)
    for i in range(7):
        dp = prog(t, 1.8 + i * 0.09, 0.2)
        if dp > 0:
            candy_dot(c.canvas, CX - 270 + i * 90, TOP + 790, 26, CANDY[i % 4], ease_out(dp))


def v_counter(c, b, t, dur):
    y0, y1 = b["year_from"], b["year_to"]
    cp = ease_out(prog(t, dur * 0.45, dur * 0.4))  # hold the spoken year first
    yr = int(round(y0 + (y1 - y0) * cp))
    lay = text_layer(str(yr), "mono", 230, INK)
    place(c.canvas, lay, CX, TOP + 60, alpha=ease_out(prog(t, 0, 0.3)))
    # sales line: up, then slipping
    pts = [(0, 0.2), (0.18, 0.55), (0.35, 0.8), (0.5, 0.72), (0.68, 0.5), (0.85, 0.34), (1.0, 0.22)]
    gx0, gx1, gy0, gy1 = CX - 400, CX + 360, MID + 330, MID - 30
    lp = prog(t, 0.2, dur * 0.75)
    d = ImageDraw.Draw(c.canvas)
    d.line([(gx0, gy0), (gx1, gy0)], fill=DIM + (255,), width=3)
    path = []
    for (px, py) in pts:
        if px <= lp:
            path.append((gx0 + px * (gx1 - gx0), gy0 - py * (gy0 - gy1)))
    if len(pts) and lp > 0:
        # interpolate head
        for a_, b_ in zip(pts, pts[1:]):
            if a_[0] <= lp <= b_[0]:
                f_ = (lp - a_[0]) / (b_[0] - a_[0])
                path.append((gx0 + lp * (gx1 - gx0), gy0 - (a_[1] + (b_[1] - a_[1]) * f_) * (gy0 - gy1)))
    if len(path) > 1:
        col = c.acc if lp < 0.4 else RED
        d.line(path, fill=col + (255,), width=12, joint="curve")
        hx, hy = path[-1]
        d.ellipse([hx - 16, hy - 16, hx + 16, hy + 16], fill=col + (255,))
    capp = ease_out(prog(t, dur * 0.55, 0.4))
    cap = text_layer(b["caption"], "display", 92, RED, RED)
    place(c.canvas, cap, CX, gy0 + 110, alpha=capp)
    c.tick_year = yr


def v_money(c, b, t, dur):
    p = prog(t, 0.05, 0.45)
    big = text_layer(b["big"], "display", 470, c.acc, c.acc)
    place(c.canvas, big, CX, MID - 120, scale=1 + 0.3 * (1 - ease_back(p)), alpha=ease_out(p * 1.4))
    sp = ease_out(prog(t, 0.6, 0.4))
    sub = text_layer(b["sub"], "bold", 60, INK)
    place(c.canvas, sub, CX, MID + 230, alpha=sp)


def v_trail(c, b, t, dur):
    d = ImageDraw.Draw(c.canvas)
    for (x, y, r, ph) in c.bd.stars:
        a = int(120 + 110 * math.sin(t * 2 + ph))
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, a))
    n = 18
    for i in range(n):
        u = i / (n - 1)
        x = 140 + u * 720 + 120 * math.sin(u * 5.2)
        y = 1240 - u * 560 + 50 * math.sin(u * 9)
        dp = prog(t, 0.15 + i * (dur * 0.6 / n), 0.18)
        if dp > 0:
            candy_dot(c.canvas, x, y, 22 + 8 * (1 - u), CANDY[i % 4], ease_out(dp))
    draw_big_lines(c, b["big"], t, dur, color_last=False, y0=300, start=0.2, max_w=860)


def v_chart(c, b, t, dur):
    v = b["value"]
    gp = ease_out(prog(t, 0.25, dur * 0.6))
    has_pill = bool(b.get("prompt"))
    base_y = MID + (300 if has_pill else 390)          # labels end above the pill at y~1250
    bw = 230
    d = ImageDraw.Draw(c.canvas)
    max_after = 420 if has_pill else 500                 # keeps the big % clear of the logo/tag
    h_before = min(270, max_after / (1 + v / 100.0))
    h_after = h_before * (1 + v / 100.0)
    ax = CX - 170
    bx = CX + 170
    hb = h_before * ease_out(prog(t, 0.05, 0.4))
    d.rounded_rectangle([ax - bw / 2, base_y - hb, ax + bw / 2, base_y], 14, fill=DIM + (255,))
    ha = h_before + (h_after - h_before) * gp if t > 0.25 else hb
    d.rounded_rectangle([bx - bw / 2, base_y - ha, bx + bw / 2, base_y], 14, fill=c.acc + (255,))
    l1 = text_layer("BEFORE", "mono", 40, MUTE, track=4)
    l2 = text_layer(b.get("after_label", "AFTER"), "mono", 40, c.acc, track=4)
    place(c.canvas, l1, ax, base_y + 50)
    place(c.canvas, l2, bx, base_y + 50)
    pct = int(round(v * gp))
    big = text_layer(f"+{pct}%", "display", 220, c.acc, c.acc)
    place(c.canvas, big, CX, base_y - h_after - 170, alpha=ease_out(prog(t, 0.2, 0.3)))
    cap = text_layer(b["caption"], "mono", 40, MUTE, track=6)
    place(c.canvas, cap, CX, base_y - h_after - 330, alpha=ease_out(prog(t, 0, 0.4)))
    c.tick_pct = pct


def v_statement(c, b, t, dur):
    if b.get("product"):
        y = draw_big_lines(c, b["big"], t, dur, start=0.0, step=0.35, y0=300)
        pp = prog(t, 0.25, 0.5)
        img = product_img(c.story["products"][b["product"]]["src"], 620)
        glow = Image.new("RGBA", (900, 900), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([150, 150, 750, 750], fill=c.acc + (80,))
        place(c.canvas, glow.filter(ImageFilter.GaussianBlur(90)), 540, 930, alpha=ease_out(pp))
        place(c.canvas, img, 540, 940 + 120 * (1 - ease_out(pp)), scale=0.95 + 0.07 * clamp(t / max(dur, .1)),
              alpha=ease_out(pp * 1.4), rot=2 * math.sin(t * 1.4))
        return
    y = draw_big_lines(c, b["big"], t, dur, start=0.15, step=0.45)
    for i in range(9):
        dp = prog(t, 0.9 + i * 0.07, 0.2)
        if dp > 0:
            candy_dot(c.canvas, CX - 360 + i * 90, y + 70, 22, CANDY[i % 4], ease_out(dp))


@lru_cache(None)
def logo_plate(width):
    """The ORIGINAL Filmmortal logo on its own white card. Never recolored or redrawn."""
    logo = Image.open(LOGO).convert("RGBA")
    s = width / logo.width
    logo = logo.resize((int(logo.width * s), int(logo.height * s)), Image.LANCZOS)
    pad_x, pad_y = int(width * 0.06), int(width * 0.07)
    card = Image.new("RGBA", (logo.width + 2 * pad_x, logo.height + 2 * pad_y), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    d.rounded_rectangle([0, 0, card.width - 1, card.height - 1], int(width * 0.03), fill=(255, 255, 255, 255))
    card.alpha_composite(logo, (pad_x, pad_y))
    return card


def v_endcard(c, b, t, dur):
    p = ease_out(prog(t, 0.05, 0.5))
    l1 = text_layer(b["line1"], "display", fit_size(b["line1"], "display", 120, 900), INK)
    place(c.canvas, l1, CX, TOP - 10, alpha=p, scale=1 + 0.15 * (1 - p))
    if b.get("line1b"):
        p2 = ease_out(prog(t, 0.3, 0.4))
        l1b = text_layer(b["line1b"], "display", fit_size(b["line1b"], "display", 120, 900), c.acc, c.acc)
        place(c.canvas, l1b, CX, TOP + 105, alpha=p2, scale=1 + 0.15 * (1 - p2))
    lp = prog(t, 0.45, 0.5)
    place(c.canvas, logo_plate(880), CX, MID + 20, scale=0.92 + 0.08 * ease_back(lp), alpha=ease_out(lp * 1.6))
    sp = ease_out(prog(t, 1.0, 0.4))
    l2 = text_layer(b["line2"], "bold", 64, MUTE)
    place(c.canvas, l2, CX, MID + 250, alpha=sp)
    up = ease_out(prog(t, 1.3, 0.4))
    url = text_layer(b["url"], "mono", 76, c.acc, c.acc)
    place(c.canvas, url, CX, MID + 360, alpha=up)


# ---------------------------------------------------------------- real footage
def fetch_source(cdef):
    """Make sure a clip's source file exists. A story can declare
    "url" (direct video link) and optionally "section": [start_sec, seconds]
    to pull just that slice of a long file (e.g. one shot from a full film).
    Note: YouTube blocks downloads from servers; use direct links (archive.org,
    studio press sites) or commit the file."""
    src = os.path.join(HERE, cdef["src"])
    if os.path.exists(src) and os.path.getsize(src) > 0:
        return src
    url = cdef.get("url")
    if not url:
        raise SystemExit(f"clip source missing: {cdef['src']} (add the file or a \"url\" to the story)")
    os.makedirs(os.path.dirname(src), exist_ok=True)
    print(f"fetching clip source {cdef['src']} from {url}", flush=True)
    sec = cdef.get("section")
    if sec:
        cmd = ["ffmpeg", "-loglevel", "error", "-y", "-ss", str(sec[0]), "-i", url, "-t", str(sec[1]),
               "-c:v", "libx264", "-crf", "14", "-an", src]
    else:
        cmd = ["curl", "-sSfL", "--retry", "3", "-o", src, url]
    subprocess.run(cmd, check=True)
    return src


def _norm_words(text):
    import unicodedata
    t = unicodedata.normalize("NFKD", text.lower())
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    return re.findall(r"[a-z0-9']+", t)


def locate_line(src, line, model_name="small", pad_before=0.25, pad_after=0.4):
    """Find where a spoken/sung line happens in a source video, so a story can
    say "find": "<the line>" instead of hand-pinned start/duration.
    Transcribes once (cached next to the scratch frames) with word timings."""
    import difflib
    cache = os.path.join(HERE, ".work", "transcripts",
                         re.sub(r"[^a-zA-Z0-9]+", "_", os.path.relpath(src, HERE)) + f".{model_name}.json")
    if os.path.exists(cache) and os.path.getmtime(cache) >= os.path.getmtime(src):
        words = json.load(open(cache))
    else:
        from faster_whisper import WhisperModel
        print(f"listening to {os.path.basename(src)} to find the line...", flush=True)
        m = WhisperModel(model_name, device="cpu", compute_type="int8")
        has_audio = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
                                    "stream=index", "-of", "csv=p=0", src], capture_output=True, text=True).stdout.strip()
        if not has_audio:
            raise SystemExit(f"{os.path.basename(src)} has no sound, so the line can't be found. "
                             "Keep the audio when saving a source used with \"find\".")
        pcm = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", src, "-ac", "1", "-ar", "16000",
                              "-f", "f32le", "-"], capture_output=True, check=True).stdout
        audio = np.frombuffer(pcm, dtype=np.float32)
        segs, _ = m.transcribe(audio, word_timestamps=True, vad_filter=False)
        words = [{"w": w.word.strip(), "s": round(w.start, 2), "e": round(w.end, 2)}
                 for sg in segs for w in (sg.words or [])]
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        json.dump(words, open(cache, "w"))
    target = _norm_words(line)
    if not target or not words:
        raise SystemExit(f"could not find the line '{line}' (no speech found in {src})")
    flat = [(_norm_words(w["w"]), w) for w in words]
    toks = [(t, w) for ts, w in flat for t in ts]
    n = len(target)
    best = (0.0, 0, 0)
    tj = " ".join(target)
    for i in range(len(toks)):
        for L in range(max(1, n - 2), n + 3):
            j = i + L
            if j > len(toks):
                break
            r = difflib.SequenceMatcher(None, " ".join(t for t, _ in toks[i:j]), tj).ratio()
            if r > best[0]:
                best = (r, i, j)
    r, i, j = best
    heard = " ".join(t for t, _ in toks[i:j])
    if r < 0.6:
        raise SystemExit(f"could not find '{line}' in {os.path.basename(src)} (closest: '{heard}', {r:.0%} match)")
    start = max(0.0, toks[i][1]["s"] - pad_before)
    end = toks[j - 1][1]["e"] + pad_after
    print(f"found '{line}' at {start:.2f}s (heard '{heard}', {r:.0%} match)", flush=True)
    return round(start, 2), round(end - start, 2), heard, r


def full_frame_crop(path):
    wh = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                         "stream=width,height", "-of", "csv=p=0", path],
                        capture_output=True, text=True).stdout.strip().split(",")
    return [0, 0, int(wh[0]), int(wh[1])]


def extract_clip(src, start, dur, crop, outdir):
    """Cut a short clip once: graded foreground frames + a blurred full-screen backdrop."""
    os.makedirs(outdir, exist_ok=True)
    x, y, w, h = crop
    grade = "eq=contrast=1.10:saturation=1.12:gamma=0.97,unsharp=5:5:0.7"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(start), "-t", str(dur), "-i", src,
                    "-vf", f"crop={w}:{h}:{x}:{y},{grade},scale=1080:-2:flags=lanczos,fps={FPS}",
                    "-q:v", "2", os.path.join(outdir, "f_%04d.jpg")], check=True)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(start), "-t", str(dur), "-i", src,
                    "-vf", f"crop={w}:{h}:{x}:{y},scale=-2:480,crop=270:480,boxblur=18:2,"
                           f"eq=brightness=-0.22:saturation=1.2,scale={W}:{H},fps={FPS}",
                    "-q:v", "4", os.path.join(outdir, "b_%04d.jpg")], check=True)
    return len([f for f in os.listdir(outdir) if f.startswith("f_")])


@lru_cache(None)
def top_scrim():
    a = np.zeros((H, W), np.float32)
    ys = np.arange(H, dtype=np.float32)
    col = np.clip(1 - ys / 620, 0, 1) ** 1.3 * 200 + np.clip((ys - 1330) / 590, 0, 1) ** 1.5 * 150
    a[:] = col[:, None]
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    img.putalpha(Image.fromarray(a.astype(np.uint8)))
    return img


@lru_cache(maxsize=8)
def clip_frame(path):
    return Image.open(path).convert("RGBA")


def clip_pick(b, t, kind="f"):
    n = b["_n"]
    i = min(n, int(t * FPS) + 1)
    return clip_frame(os.path.join(b["_dir"], f"{kind}_{i:04d}.jpg"))


@lru_cache(None)
def rounded_mask(w, h, r):
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], r, fill=255)
    return m


def clip_panel(c, b, t, dur, cy=962, pw=1000):
    fr = clip_pick(b, t)
    ph = int(pw * fr.height / fr.width)
    # slow push-in across the whole beat; freeze on the last frame if the shot is shorter
    z = 1.0 + 0.07 * clamp(t / max(dur, 0.1))
    zw, zh = int(pw * z), int(ph * z)
    big = fr.resize((zw, zh), Image.BILINEAR)
    ox, oy = (zw - pw) // 2, (zh - ph) // 2
    panel = big.crop((ox, oy, ox + pw, oy + ph))
    p = ease_out(prog(t, 0, 0.3))
    frame = Image.new("RGBA", (pw + 8, ph + 8), c.acc + (255,))
    frame.paste(panel, (4, 4))
    frame.putalpha(rounded_mask(pw + 8, ph + 8, 26))
    sh = Image.new("RGBA", (pw + 90, ph + 90), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([45, 55, pw + 45, ph + 55], 30, fill=(0, 0, 0, 190))
    sh = sh.filter(ImageFilter.GaussianBlur(24))
    place(c.canvas, sh, 540, cy + 6, alpha=p)
    place(c.canvas, frame, 540, cy, scale=0.94 + 0.06 * ease_back(prog(t, 0, 0.35)), alpha=p)
    if t * FPS >= b["_n"] and t * FPS < b["_n"] + 5:   # freeze-frame flash
        fl = Image.new("RGBA", (pw, ph), (255, 255, 255, int(110 * (1 - (t * FPS - b["_n"]) / 5))))
        place(c.canvas, fl, 540, cy)
    cr = text_layer(b["_credit"], "mono", 22, (220, 220, 228), track=2)
    chip = Image.new("RGBA", (cr.width - 10, cr.height - 14), (0, 0, 0, 150))
    chip.alpha_composite(cr.crop((0, 7, cr.width - 10, cr.height - 7)))
    place(c.canvas, chip, 540 - pw / 2 + chip.width / 2 + 18, cy + ph / 2 - 34, alpha=p * 0.95)
    return cy - ph / 2, cy + ph / 2


def v_clip(c, b, t, dur):
    top, _ = clip_panel(c, b, t, dur)
    lines = b.get("headline", [])
    if b.get("kicker"):
        kicker(c, b["kicker"], t + 0.6, y=215)
    if lines:
        sizes = [fit_size(l, "display", 112, 940) for l in lines]
        y = 300
        for i, (l, s) in enumerate(zip(lines, sizes)):
            pp = prog(t, -0.3 + i * 0.35, 0.35)
            last = i == len(lines) - 1
            lay = text_layer(l, "display", s, c.acc if last else INK, c.acc if last else None)
            place(c.canvas, lay, 540, y + s * 0.5, scale=1 + 0.18 * (1 - ease_back(pp)), alpha=ease_out(pp * 1.6))
            y += int(s * 1.0)


def v_fomo(c, b, t, dur):
    # loser up top, stamped; winner below, glowing
    p = ease_out(prog(t, -0.2, 0.3))
    lost = text_layer(b["lost"], "display", 190, (170, 170, 182))
    place(c.canvas, lost, 540, 450, alpha=p)
    sp = prog(t, 0.35, 0.22)
    if sp > 0:
        place(c.canvas, stamp_layer(b["stamp"]), 600, 625, scale=0.72 * (1 + 1.2 * (1 - ease_out(sp))),
              alpha=ease_out(sp * 2), rot=-8)
    d = ImageDraw.Draw(c.canvas)
    lp = ease_out(prog(t, 0.9, 0.4))
    d.rectangle([540 - 380 * lp, 760, 540 + 380 * lp, 763], fill=(255, 255, 255, 90))
    wp = prog(t, dur * 0.42, 0.4)
    won = text_layer(b["won"], "display", fit_size(b["won"], "display", 150, 840), c.acc, c.acc)
    place(c.canvas, won, 540, 930, scale=min(1.12, 1 + 0.2 * (1 - ease_back(wp))), alpha=ease_out(wp * 1.5))
    cp = ease_out(prog(t, dur * 0.42 + 0.45, 0.35))
    chip = gradient_chip_simple(b["chip"], c.acc)
    place(c.canvas, chip, 540, 1085, alpha=cp)
    if b.get("product") and b.get("show_product"):
        pp = prog(t, dur * 0.42 + 0.5, 0.4)
        if pp > 0:
            img = product_img(c.story["products"][b["product"]]["src"], 230)
            place(c.canvas, img, 540, 1215 + 40 * (1 - ease_out(pp)), alpha=ease_out(pp * 1.5))
    else:
        for i in range(9):
            dp = prog(t, dur * 0.42 + 0.6 + i * 0.06, 0.2)
            if dp > 0:
                candy_dot(c.canvas, 540 - 360 + i * 90, 1200, 22, CANDY[i % 4], ease_out(dp))


@lru_cache(None)
def gradient_chip_simple(text, col):
    f = font("bold", 54)
    bb = f.getbbox(text)
    w, h = bb[2] - bb[0] + 70, 92
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, h - 1], 46, fill=col + (255,))
    d.text((35 - bb[0], (h - (bb[3] - bb[1])) / 2 - bb[1]), text, font=f, fill=(12, 10, 8))
    return img



@lru_cache(None)
def product_img(path, height):
    im = Image.open(os.path.join(HERE, path)).convert("RGBA")
    s_ = height / im.height
    im = im.resize((int(im.width * s_), height), Image.LANCZOS)
    pad = 60
    out = Image.new("RGBA", (im.width + pad * 2, im.height + pad * 2), (0, 0, 0, 0))
    sh = Image.new("RGBA", out.size, (0, 0, 0, 0))
    a = im.split()[3]
    shadow = Image.new("RGBA", im.size, (0, 0, 0, 255)); shadow.putalpha(a.point(lambda v: int(v * 0.65)))
    sh.alpha_composite(shadow, (pad + 10, pad + 22))
    out = Image.alpha_composite(out, sh.filter(ImageFilter.GaussianBlur(18)))
    out.alpha_composite(im, (pad, pad))
    return out


def v_product(c, b, t, dur):
    """Real product photo: slides up, settles, gets a ring + label."""
    pdef = c.story["products"][b["product"]]
    # who passed -> who said yes
    p0 = ease_out(prog(t, -0.1, 0.3))
    a = text_layer(b["from"], "display", fit_size(b["from"], "display", 80, 300), DIM)
    place(c.canvas, a, 230, 330, alpha=p0)
    d = ImageDraw.Draw(c.canvas)
    sp = ease_out(prog(t, 0.2, 0.25))
    if sp > 0:
        d.rectangle([230 - a.width / 2 + 24, 326, 230 - a.width / 2 + 24 + (a.width - 48) * sp, 336], fill=RED + (255,))
    ap = ease_out(prog(t, 0.3, 0.3))
    if ap > 0:
        d.rectangle([395, 326, 395 + 90 * ap, 336], fill=c.acc + (255,))
        if ap > 0.9:
            d.polygon([(480, 311), (480, 351), (512, 331)], fill=c.acc + (255,))
    bp = prog(t, 0.45, 0.35)
    bb = text_layer(b["to"], "display", fit_size(b["to"], "display", 80, 470), c.acc, c.acc)
    place(c.canvas, bb, 545 + bb.width / 2 - 80, 330, alpha=ease_out(bp * 1.5), scale=1 + 0.15 * (1 - ease_back(bp)))
    # product
    pp = prog(t, 0.25, 0.55)
    img = product_img(pdef["src"], 640)
    y = 900 + 140 * (1 - ease_out(pp))
    rot = -4 * (1 - ease_out(pp)) + 1.5 * math.sin(t * 1.3)
    zoom = 0.96 + 0.06 * clamp(t / max(dur, 0.1))
    glow = Image.new("RGBA", (900, 900), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([150, 150, 750, 750], fill=c.acc + (90,))
    place(c.canvas, glow.filter(ImageFilter.GaussianBlur(90)), 540, 880, alpha=ease_out(pp))
    place(c.canvas, img, 540, y, scale=zoom, alpha=ease_out(pp * 1.4), rot=rot)
    # ring callout + label
    rp = ease_out(prog(t, 1.0, 0.4))
    if rp > 0:
        d = ImageDraw.Draw(c.canvas)
        r = 300
        d.arc([540 - r, 870 - r * 1.08, 540 + r, 870 + r * 1.08], -90, -90 + 360 * rp, fill=c.acc + (230,), width=8)
    lp = ease_out(prog(t, 1.2, 0.35))
    place(c.canvas, pill(b["label"], c.acc, size=48), 540, 1235, alpha=lp, scale=0.9 + 0.1 * ease_back(lp))
    cr = text_layer(pdef["credit"], "mono", 22, (200, 200, 210), track=2)
    place(c.canvas, cr, 540, 1300, alpha=lp * 0.8)


@lru_cache(None)
def pill(text, col, fg=(12, 10, 8), size=46):
    f = font("bold", size)
    bb = f.getbbox(text)
    w, h = bb[2] - bb[0] + 64, int(size * 1.75)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, h - 1], h // 2, fill=col + (255,))
    d.text((32 - bb[0], (h - (bb[3] - bb[1])) / 2 - bb[1]), text, font=f, fill=fg)
    return img


def overlays(c, b, t, dur):
    """Engagement prompts drawn on top of any scene."""
    if b.get("prompt"):
        pp = prog(t, b.get("prompt_at", 0.6), 0.3)
        if pp > 0:
            wob = 1 + 0.04 * math.sin(t * 9) * (1 - clamp((t - 1.5) / 1.0))
            py = 1320 if b.get("visual") == "chart" else 1300
            place(c.canvas, pill(b["prompt"], INK), 540, py, scale=(0.85 + 0.15 * ease_back(pp)) * wob,
                  alpha=ease_out(pp * 1.5))
    if b.get("next"):
        np_ = prog(t, 0.9, 0.35)
        if np_ > 0:
            place(c.canvas, pill(b["next"], c.acc, size=40), 540, MID + 470, alpha=ease_out(np_ * 1.5),
                  scale=0.9 + 0.1 * ease_back(np_))


VISUALS = {
    "cold_open": v_cold_open, "stamp": v_stamp, "script_lock": v_script_lock,
    "handoff": v_handoff, "counter": v_counter, "money": v_money, "trail": v_trail,
    "chart": v_chart, "statement": v_statement, "endcard": v_endcard,
    "clip": v_clip, "fomo": v_fomo, "product": v_product,
}
SFX_AT = {  # (offset into beat, kind)
    "cold_open": [(0.05, "whoosh")], "stamp": [(0.32, "impact")],
    "script_lock": [(0.0, "whoosh"), (0.75, "impact_soft")], "handoff": [(0.9, "whoosh")],
    "money": [(0.08, "impact")], "chart": [(0.25, "riser_short")],
    "statement": [(0.1, "whoosh")], "endcard": [(-1.3, "riser"), (0.0, "impact")],
    "clip": [(0.0, "whoosh")], "fomo": [(0.37, "impact")], "product": [(0.2, "whoosh"), (1.0, "impact_soft")],
}


# ---------------------------------------------------------------- captions
def caption_chunks(words):
    chunks, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= 3 or re.search(r"[.,?!]$", w[0]):
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    return chunks


def draw_caption(canvas, chunk, t, acc):
    y = 1420
    fsz = 74
    f = font("display", fsz)
    words = [w for (w, _, _) in chunk]
    disp = [w.upper() for w in words]
    space = 22
    widths = [f.getbbox(w, stroke_width=8)[2] - f.getbbox(w, stroke_width=8)[0] for w in disp]
    total = sum(widths) + space * (len(disp) - 1)
    scale = min(1.0, 900 / total)
    x = CX - total * scale / 2
    for (w, t0, t1), dw, wd in zip(chunk, disp, widths):
        active = t0 <= t < t1 + 0.02
        col = acc if active else INK
        lay = text_layer(dw, "display", fsz, col, None, 8, (0, 0, 0))
        pop = 1.08 if active else 1.0
        place(canvas, lay, x + wd * scale / 2, y, scale=scale * pop)
        x += (wd + space) * scale


# ---------------------------------------------------------------- main
def build(story_path, out_dir, preview=False):
    story = json.load(open(story_path))
    look = LOOKS[story.get("look", "amber")]
    beats = story["beats"]
    os.makedirs(out_dir, exist_ok=True)
    work = os.path.join(HERE, ".work", story["id"])   # scratch frames never ship in the artifact
    os.makedirs(work, exist_ok=True)

    print("voice...", flush=True)
    clips = tts_beats(beats, story.get("voice", "am_michael"), story.get("speed", 1.0))

    # timeline
    loop = bool(story.get("loop"))
    lead, gap = (0.05 if loop else 0.35), 0.32
    starts, t = [], lead
    timeline = []
    for b, cl in zip(beats, clips):
        vd = len(cl) / SR
        bdur = vd + gap + ((0.08 - gap) if (loop and b["visual"] == "endcard") else (2.6 if b["visual"] == "endcard" else 0))
        bstart = 0.0 if not timeline else t - 0.18  # first scene owns frame 0; later pictures lead voice a touch
        timeline.append({"b": b, "start": bstart, "vstart": t, "vdur": vd, "dur": bdur + (t - bstart)})
        t += bdur
    total = t + (0.0 if loop else 0.2)
    timeline[-1]["dur"] += 1.0
    warn = []
    if total > 45: warn.append(f"length {total:.0f}s > 45s target (aim 30-40s)")
    if timeline[0]["vdur"] > 3.6: warn.append("hook line > 3.5s: shorten the first sentence")
    for seg in timeline:
        if seg["vdur"] > 4.8: warn.append(f"scene '{seg['b']['say'][:30]}...' runs {seg['vdur']:.1f}s: split it (change visuals every 2-4s)")
    if not any(b.get("prompt") for b in beats): warn.append("no comment prompt on screen")
    if not loop: warn.append("no loop ending")
    n_clips = sum(1 for b in beats if b.get("clip") or (b.get("clip_slot") and os.path.exists(
        os.path.join(HERE, "clips", story["id"].split("-")[0], b["clip_slot"] + ".mp4"))))
    if n_clips < 2: warn.append(f"only {n_clips} real clip(s): use at least 2, one showing the product")
    if not story.get("products"): warn.append("no real product photo (assets/<ep>/product-*.png)")
    story["_viral_warnings"] = warn
    for w_ in warn: print("VIRAL CHECK:", w_, flush=True)   # end card holds through the very last frame
    print(f"length {total:.1f}s", flush=True)

    # audio
    voice = np.zeros(int(total * SR) + SR)
    for seg, cl in zip(timeline, clips):
        add(voice, cl, seg["vstart"])
    vraw, vpro = os.path.join(work, "voice_raw.wav"), os.path.join(work, "voice_fx.wav")
    sf.write(vraw, (voice / (np.max(np.abs(voice)) + 1e-9) * 0.8).astype(np.float32), SR)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", vraw, "-af",
                    "highpass=f=75,equalizer=f=140:t=q:w=1.2:g=3.5,equalizer=f=320:t=q:w=1:g=-2,"
                    "equalizer=f=4200:t=q:w=1.4:g=2.5,acompressor=threshold=-20dB:ratio=3.5:attack=4:release=90:makeup=3,"
                    "aecho=0.85:0.4:38:0.06", "-ar", str(SR), "-ac", "1", vpro], check=True)
    voice = sf.read(vpro, dtype="float32")[0].astype(np.float64)
    music = synth_score(total + 1)
    music = np.pad(music, (0, max(0, len(voice) - len(music))))[: len(voice)]
    env = np.full(len(voice), 0.34)
    for seg in timeline:
        s0 = int((seg["vstart"] - 0.15) * SR)
        e0 = int((seg["vstart"] + seg["vdur"] + 0.1) * SR)
        env[max(0, s0):e0] = 0.11
    end_seg = timeline[-1]
    if not loop:
        env[int((end_seg["vstart"] + end_seg["vdur"] + 0.2) * SR):] = 0.5
    env = np.convolve(env, np.ones(int(0.12 * SR)) / int(0.12 * SR), mode="same")
    fade = np.ones(len(voice))
    fl = int((0.03 if loop else 1.2) * SR)
    fade[int(total * SR) - fl:int(total * SR)] = np.linspace(1, 0, fl)
    fade[int(total * SR):] = 0
    sfx = np.zeros(len(voice))
    kinds = {"impact": (sfx_impact(), 0.7), "impact_soft": (sfx_impact(), 0.35),
             "whoosh": (sfx_whoosh(), 0.6), "riser": (sfx_riser(), 0.6),
             "riser_short": (sfx_riser(0.9), 0.45)}
    for seg in timeline:
        for off, kind in ([] if seg is timeline[0] else SFX_AT.get(seg["b"]["visual"], [])):  # never mask the hook word
            clip, g = kinds[kind]
            add(sfx, clip, max(0, seg["start"] + off), g)
        if seg["b"]["visual"] in ("trail", "handoff", "statement"):
            n = 18 if seg["b"]["visual"] == "trail" else (7 if seg["b"]["visual"] == "handoff" else 9)
            for i in range(n):
                if seg["b"]["visual"] == "trail":
                    off = 0.15 + i * (seg["dur"] * 0.6 / n)
                elif seg["b"]["visual"] == "handoff":
                    off = 1.8 + i * 0.09
                else:
                    off = 0.9 + i * 0.07
                add(sfx, sfx_pop(), seg["start"] + off, 0.6)
    mix = voice * 1.0 + music * env * fade + sfx * fade
    mix = mix / (np.max(np.abs(mix)) + 1e-9) * 0.89
    stereo = np.stack([mix, mix], 1).astype(np.float32)
    raw_wav = os.path.join(work, "mix.wav")
    sf.write(raw_wav, stereo, SR)

    # captions: word timing per beat
    cap_chunks = []
    for seg in timeline:
        text = seg["b"].get("caption_text", seg["b"]["say"])
        wt = word_times(text, seg["vstart"], seg["vdur"])
        for ch in caption_chunks(wt):
            cap_chunks.append(ch)

    # picture
    # Muse drops scene clips as clips/<episode>/<slot>.mp4; when present they replace the graphic
    for b in beats:
        slot = b.get("clip_slot")
        if slot:
            p_ = os.path.join(HERE, "clips", story["id"].split("-")[0], slot + ".mp4")
            if not os.path.exists(p_) and b.get("slot_url"):
                fetch_source({"src": os.path.relpath(p_, HERE), "url": b["slot_url"], "section": b.get("slot_section")})
            if os.path.exists(p_):
                wh = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                     "stream=width,height", "-of", "csv=p=0", p_],
                                    capture_output=True, text=True).stdout.strip().split(",")
                story["clips"][slot] = {"src": os.path.relpath(p_, HERE), "crop": [0, 0, int(wh[0]), int(wh[1])],
                                        "credit": story["clips"]["promo"]["credit"]}
                b.update({"visual": "clip", "clip": slot, "start": b.get("slot_start", 0.0),
                          "dur": b.get("slot_dur", 4.0), "headline": b.get("big", [])})
    clip_prev_dir = os.path.join(out_dir, story["id"] + "_clips")
    os.makedirs(clip_prev_dir, exist_ok=True)
    clip_rows = []
    for k, b in enumerate(beats):
        if b.get("clip"):
            cdef = story["clips"][b["clip"]]
            src = fetch_source(cdef)
            crop = cdef.get("crop") or full_frame_crop(src)   # no crop given -> full frame
            if b.get("find") and "start" not in b:
                st, du, heard, r = locate_line(src, b["find"], b.get("find_model", "small"))
                b["start"], b["dur"] = st, b.get("dur", du)
                b["_found"] = {"line": b["find"], "heard": heard, "match": round(r, 2), "start": st, "dur": du}
                if du > 5.2:
                    story.setdefault("_viral_warnings", []).append(
                        f"found clip for '{b['find'][:30]}' runs {du:.1f}s (keep clips under 5s)")
            d_ = os.path.join(work, f"clip_{k:02d}")
            b["_dir"] = d_
            b["_n"] = extract_clip(src, b.get("start", 0.0), b.get("dur", 4.0), crop, d_)
            b["_credit"] = cdef.get("credit", "")
            # first / middle / last frame so a wrong shot is caught before posting
            picks = []
            for tag, idx in (("first", 1), ("mid", max(1, b["_n"] // 2)), ("last", b["_n"])):
                im = Image.open(os.path.join(d_, f"f_{idx:04d}.jpg")).convert("RGB")
                p_ = os.path.join(clip_prev_dir, f"{k:02d}_{b['clip']}_{tag}.jpg")
                im.save(p_, quality=88)
                picks.append(im)
            clip_rows.append((k, b, picks))
    if clip_rows:
        tw, th = 360, 203
        sheet = Image.new("RGB", (tw * 3 + 40, len(clip_rows) * (th + 54) + 20), (18, 18, 22))
        dsh = ImageDraw.Draw(sheet)
        for r, (k, b, picks) in enumerate(clip_rows):
            y0 = 20 + r * (th + 54)
            label = f"scene {k + 1} · {b['clip']} · {b.get('start', 0.0)}s +{b.get('dur', 4.0)}s · \"{b['say'][:48]}\""
            dsh.text((12, y0), label, font=font("mono", 18), fill=(255, 200, 90))
            for i_, (tag, im) in enumerate(zip(("first", "mid", "last"), picks)):
                th_im = im.copy()
                th_im.thumbnail((tw, th))
                sheet.paste(th_im, (10 + i_ * (tw + 10), y0 + 26))
                dsh.text((14 + i_ * (tw + 10), y0 + 28), tag, font=font("mono", 16), fill=(255, 255, 255))
        sheet.save(os.path.join(out_dir, story["id"] + "_clips.jpg"), quality=85)
    bd = Backdrop(look)
    ctx = Ctx(look, bd)
    ctx.story = story
    n_frames = int(total * FPS)
    silent = os.path.join(work, "picture.mp4")
    if preview:
        frames_to_draw = [int(f * FPS) for f in preview]
    else:
        frames_to_draw = range(n_frames)
    proc = None
    if not preview:
        proc = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
             "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium",
             "-crf", "16", "-pix_fmt", "yuv420p", silent], stdin=subprocess.PIPE)
    random.seed(1)
    for i in frames_to_draw:
        tt = i / FPS
        cur = None
        for seg in timeline:
            if seg["start"] <= tt < seg["start"] + seg["dur"]:
                cur = seg
        if cur and cur["b"].get("clip"):
            canvas = clip_pick(cur["b"], tt - cur["start"] + (0.55 if cur is timeline[0] else 0), "b").copy()
            canvas.alpha_composite(top_scrim())
        else:
            canvas = bd.base(tt)
        ctx.canvas = canvas
        if cur:
            lt = tt - cur["start"]
            if cur is timeline[0]:
                lt += 0.55
            # quick crossfade-out at the end of each beat
            out_a = 1.0
            if cur["b"]["visual"] != "endcard":
                out_a = clamp((cur["dur"] - lt) / 0.2)
            layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            ctx.canvas = layer
            VISUALS[cur["b"]["visual"]](ctx, cur["b"], lt, cur["dur"])
            overlays(ctx, cur["b"], lt, cur["dur"])
            if out_a < 1:
                a = layer.split()[3].point(lambda v: int(v * out_a))
                layer.putalpha(a)
            # cut punch: content lands slightly big and settles
            if lt < 0.22 and cur is not timeline[0]:
                zp = 1 + 0.05 * (1 - ease_out(lt / 0.22))
                zl = layer.resize((int(W * zp), int(H * zp)), Image.BILINEAR)
                ox, oy = (zl.width - W) // 2, (zl.height - H) // 2
                layer = zl.crop((ox, oy, ox + W, oy + H))
            canvas.alpha_composite(layer)
            if lt < 0.16 and cur is not timeline[0]:   # light flash on each cut
                fa = int(40 * (1 - lt / 0.16))
                canvas.alpha_composite(Image.new("RGBA", (W, H), look["accent"] + (fa,)))
            ctx.canvas = canvas
            # small original logo bug, top-left, from beat 2 until the end card
            if cur is not timeline[0] and cur["b"]["visual"] != "endcard":
                plate = logo_plate(290)
                canvas.alpha_composite(plate, (56, 128))
            # series tag
            if cur["b"]["visual"] != "endcard":
                tag = text_layer(f"{story['series']}  #{story['episode']:03d}", "mono", 30, MUTE, track=3)
                ty = 128 + logo_plate(290).height + 34 if cur is not timeline[0] else 150
                canvas.alpha_composite(tag, (56 - 24, int(ty - tag.height / 2)))
        # captions (not on end card hold)
        for ch in cap_chunks:
            if ch[0][1] - 0.05 <= tt < ch[-1][2] + 0.12:
                if not (cur and cur["b"]["visual"] == "endcard"):
                    draw_caption(canvas, ch, tt, look["accent"])
                break
        frame = bd.finish(np.array(canvas.convert("RGB")), i)
        if preview:
            pdir = os.path.join(out_dir, story["id"] + "_preview")
            os.makedirs(pdir, exist_ok=True)
            Image.fromarray(frame).save(os.path.join(pdir, f"preview_{tt:05.1f}.jpg"), quality=88)
        else:
            proc.stdin.write(frame.tobytes())
        if i % 150 == 0:
            print(f"  frame {i}/{n_frames}", flush=True)
    if preview:
        return work
    proc.stdin.close()
    proc.wait()

    final = os.path.join(out_dir, story["id"] + ".mp4")
    # two-pass loudness to -14 LUFS (platform standard)
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", raw_wav, "-af",
                        "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True)
    txt = r.stderr[r.stderr.rindex("{"):]
    j = json.loads(txt[: txt.index("}") + 1])
    af = ("loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={input_i}:measured_TP={input_tp}:"
          "measured_LRA={input_lra}:measured_thresh={input_thresh}:offset={target_offset}:linear=true").format(**j)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", silent, "-i", raw_wav, "-af", af,
                    "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-maxrate", "8M",
                    "-bufsize", "16M", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                    "-ar", "48000", "-shortest", "-movflags", "+faststart", final], check=True)
    # thumbnail = cold-open frame
    meta = {
        "id": story["id"],
        "file": os.path.basename(final),
        "title": story["title"],
        "description": (story.get("share_line", "") + "\n\n" if story.get("share_line") else "") + story["description"] + "\n\n" + " ".join(story["hashtags"]),
        "hashtags": story["hashtags"],
        "sources": story["sources"],
        "platforms": ["youtube_shorts", "facebook_reels", "instagram_reels"],
        "aspect": "9:16",
        "duration_sec": round(total, 1),
        "contains_ai_voice": True,
        "pinned_comment": story.get("pinned_comment", ""),
        "share_line": story.get("share_line", ""),
        "viral_check": {"pass": not story.get("_viral_warnings"), "warnings": story.get("_viral_warnings", [])},
        "clip_previews": os.path.basename(story["id"] + "_clips.jpg") if os.path.exists(
            os.path.join(out_dir, story["id"] + "_clips.jpg")) else "",
        "status": "ready",
    }
    json.dump(meta, open(os.path.join(out_dir, story["id"] + ".json"), "w"), indent=2)
    print("done:", final)
    return final


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("story")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    ap.add_argument("--preview", default="", help="comma list of seconds to dump as PNGs")
    a = ap.parse_args()
    pv = [float(x) for x in a.preview.split(",")] if a.preview else None
    build(a.story, a.out, pv)
