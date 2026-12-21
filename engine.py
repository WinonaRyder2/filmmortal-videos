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

Real clips play in their own lane with their original sound (no voice, no music on top).
Every number on screen comes from the episode's research file (see research.py).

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
from functools import lru_cache

import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy.signal import butter, lfilter

import motif as motifs
import research as rs
import clipfind
import shutil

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
    # Webtronaut teal, sampled from the "WI" in the Webtronaut logo: text pops and plate edges in teal, no purple
    "webtronaut": {"accent": (0, 180, 160), "leak1": (0, 150, 135), "leak2": (56, 188, 248), "edge": (0, 180, 160)},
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
TEAL = (9, 66, 72)       # Filmmortal dark teal: the plate behind every line of text
VIOLET = (123, 97, 255)  # Filmmortal violet
CLIP_GAMMA = {}           # clip file name -> gamma, filled from the story's clips.<id>.gamma


def plate(layer, fill=TEAL, alpha=232, padx=30, pady=14, edge=None):
    """Text on a solid rounded dark-teal plate with an edge in the look's colour: readable over any footage."""
    edge = VIOLET if edge is None else edge
    bb = layer.getbbox() or (0, 0, layer.width, layer.height)
    tight = layer.crop(bb)
    w, h = tight.width + padx * 2, tight.height + pady * 2
    img = Image.new("RGBA", (w + 6, h + 6), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([3, 3, w + 2, h + 2], radius=min(22, h // 2), fill=fill + (alpha,),
                        outline=edge + (255,) if edge else None, width=3 if edge else 0)
    img.alpha_composite(tight, (3 + padx, 3 + pady))
    return img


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


def fit_text(text, kind, start, max_w, min_size=30, **kw):
    """A text layer that fits max_w: shrinks (not below min_size), then shortens with an ellipsis."""
    size = max(min_size, fit_size(text, kind, start, max_w))

    def width(t_):   # the letters themselves (a glow's padding doesn't count)
        bb = font(kind, size).getbbox(t_)
        return bb[2] - bb[0] + kw.get("track", 0) * len(t_)
    while width(text) > max_w and len(text) > 6:
        text = text[:-2].rstrip() + "…"
    return text_layer(text, kind, size, **kw)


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
SENT_PAUSE = 0.38      # silence between sentences inside one beat
BEAT_PAUSE = 0.55      # silence after each narrated beat


def _kokoro():
    from kokoro_onnx import Kokoro
    return Kokoro(os.path.join(HERE, "models", "kokoro-v1.0.onnx"),
                  os.path.join(HERE, "models", "voices-v1.0.bin"))


def _trim(s, sr):
    thr = 0.01 * np.max(np.abs(s))
    idx = np.where(np.abs(s) > thr)[0]
    return s[max(0, idx[0] - int(0.05 * sr)): idx[-1] + int(0.07 * sr)]


def tts_beats(beats, voice, speed):
    """One voice clip per narrated beat; sentences are spoken separately with a real
    pause between them. Clip-lane beats get no voice at all (None)."""
    k = None
    clips = []
    for b in beats:
        if b.get("_lane") or not (b.get("speak") or b.get("say")):
            clips.append(None)
            continue
        k = k or _kokoro()
        spoken = b.get("speak", b["say"])
        parts = [x for x in re.split(r"(?<=[.!?])\s+", spoken.strip()) if x]
        out = []
        for j, sent in enumerate(parts):
            a, sr = k.create(sent, voice=voice, speed=speed, lang="en-us")
            a = _trim(np.asarray(a, dtype=np.float32), sr)
            x_old = np.arange(len(a))
            x_new = np.linspace(0, len(a) - 1, int(len(a) * SR / sr))
            out.append(np.interp(x_new, x_old, a).astype(np.float32))
            if j < len(parts) - 1:
                out.append(np.zeros(int(b.get("pause", SENT_PAUSE) * SR), np.float32))
        clips.append(np.concatenate(out))
    return clips


# ---------------------------------------------------------------- natural voice (Gemini TTS, free tier)
GEMINI_TTS_MODELS = ["gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts", "gemini-3.8-flash-tts",
                     "gemini-3.8-flash-lite-tts"]
VOICE_STYLE = ("Say in a confident, warm documentary voice, natural pace, a short pause between paragraphs:")


def gemini_tts(text, voice="Charon", style=VOICE_STYLE):
    """One natural-voice recording (24 kHz mono float). Cached by text, so re-renders cost nothing."""
    import base64
    import hashlib
    import time
    import urllib.error
    import urllib.request
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        return None
    h = hashlib.sha1(f"{voice}|{style}|{text}".encode()).hexdigest()[:16]
    cache = os.path.join(HERE, ".work", "tts", f"{h}.npy")
    if os.path.exists(cache):
        return np.load(cache)
    body = {"contents": [{"parts": [{"text": f"{style}\n\n{text}"}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                                 "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
    last = ""
    for model in GEMINI_TTS_MODELS:
        for attempt in range(3):
            req = urllib.request.Request(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": key})
            try:
                with urllib.request.urlopen(req, timeout=300) as r:
                    d = json.loads(r.read())
                part = d["candidates"][0]["content"]["parts"][0]["inlineData"]
                pcm = np.frombuffer(base64.b64decode(part["data"]), dtype="<i2").astype(np.float32) / 32768.0
                os.makedirs(os.path.dirname(cache), exist_ok=True)
                np.save(cache, pcm)
                print(f"voice: {model} ({voice}), {len(pcm) / 24000:.1f}s", flush=True)
                return pcm
            except urllib.error.HTTPError as e:
                last = f"{model}: HTTP {e.code} {e.read()[:900]!r}"
                if e.code == 429 and attempt < 1 and b"per_day" not in last.encode() and b"PerDay" not in last.encode():
                    time.sleep(20)   # a per-minute limit: wait once; a daily limit: try the next model straight away
                    continue
                break
            except Exception as e:  # noqa: BLE001
                last = f"{model}: {e}"
                time.sleep(5)
    print(f"natural voice unavailable ({last}); using the built-in voice", flush=True)
    return None


def _resample(a, sr_from, sr_to=None):
    sr_to = sr_to or SR
    a = np.asarray(a, dtype=np.float32)
    n = int(len(a) * sr_to / sr_from)
    return np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a).astype(np.float32)


def _tight_take(audio, text):
    """Keep only the stretch of a recording where the script's own words are spoken. The natural
    voice sometimes adds long silences or extra speech after a short line; that is cut away."""
    import difflib
    try:
        heard = hear_words(audio, prompt=text)
    except Exception:  # noqa: BLE001
        return _trim(audio, SR)
    want = [re.sub(r"[^a-z0-9]", "", w.lower()) for w in text.split()]
    want = [w for w in want if w]
    hw = [re.sub(r"[^a-z0-9]", "", w.lower()) for w, _, _ in heard]
    blocks = [b for b in difflib.SequenceMatcher(None, want, hw, autojunk=False).get_matching_blocks() if b.size]
    if not blocks:
        return _trim(audio, SR)
    st = heard[blocks[0].b][1]
    en = heard[blocks[-1].b + blocks[-1].size - 1][2]
    owed = len(want) - blocks[-1].a - blocks[-1].size
    if owed > 0:   # script ends on words heard differently (a number) or too softly to hear: keep them
        rest = heard[blocks[-1].b + blocks[-1].size:]
        got, edge = [], en
        for _, s_, e in rest:
            if s_ - edge < 1.2 and len(got) < owed:
                got.append(e)
                edge = e
        en = max(got) if got else min(len(audio) / SR, en + 0.6 * owed + 0.3)
    if blocks[0].a > 0:
        before = [s_ for _, s_, e in heard[:blocks[0].b]]
        st = min([st] + [s_ for s_ in before[-(blocks[0].a + 1):] if st - s_ < 1.2])
    seg = audio[int(max(0.0, st - 0.08) * SR):int(min(len(audio) / SR, en + 0.3) * SR)]
    if len(audio) - len(seg) > SR:
        print(f"voice: cut {(len(audio) - len(seg)) / SR:.1f}s of extra sound from a {len(audio) / SR:.1f}s take", flush=True)
    return _trim(seg, SR) if len(seg) > SR * 0.2 else seg


def natural_voice_beats(beats, voice):
    """The whole narration read in ONE take (so it flows like a person reading it), then cut
    back into one clip per beat at the pauses between paragraphs, using word timings."""
    import difflib
    idx = [i for i, b in enumerate(beats) if not b.get("_lane") and (b.get("speak") or b.get("say"))]
    if not idx:
        return [None] * len(beats)
    texts = [beats[i].get("speak", beats[i].get("say")).strip() for i in idx]
    pcm = gemini_tts("\n\n".join(texts), voice=voice)
    if pcm is None:
        return None
    audio = _resample(pcm, 24000)
    heard = hear_words(audio, prompt=" ".join(texts))
    hw = [re.sub(r"[^a-z0-9]", "", w.lower()) for w, _, _ in heard]
    want, owner = [], []
    for k, t in enumerate(texts):
        for w in t.split():
            n = re.sub(r"[^a-z0-9]", "", w.lower())
            if n:
                want.append(n)
                owner.append(k)
    sm = difflib.SequenceMatcher(None, want, hw, autojunk=False)
    first, last, last_i = {}, {}, {}
    for a, b_, size in sm.get_matching_blocks():
        for j in range(size):
            k = owner[a + j]
            st, en = heard[b_ + j][1], heard[b_ + j][2]
            first.setdefault(k, st)
            last[k] = en
            last_i[k] = b_ + j
    # the voice sometimes says a paragraph's last word twice ("in ads. Ads."): when the heard word just
    # before the matched last word is an unmatched near-copy of it, the paragraph ends at that first copy
    for k, i_ in last_i.items():
        if i_ >= 1 and hw[i_ - 1] and \
                difflib.SequenceMatcher(None, hw[i_ - 1], hw[i_]).ratio() >= 0.6 and \
                not any(b_ <= i_ - 1 < b_ + s for _, b_, s in sm.get_matching_blocks()):
            last[k] = heard[i_ - 1][2]
    # a paragraph the speech model couldn't match word for word (numbers, names) gets its edges from its
    # neighbours, so one odd word doesn't throw away the whole flowing take
    miss = [k for k in range(len(texts)) if k not in first]
    print(f"voice: one take {len(audio) / SR:.1f}s, followed {sm.ratio():.0%} of the script, "
          f"{len(miss)} of {len(texts)} lines unmatched", flush=True)
    if sm.ratio() >= 0.45 and len(miss) <= max(1, len(texts) // 5):
        for k in miss:
            a0 = last.get(k - 1, 0.0) + 0.25
            b0 = first.get(k + 1, len(audio) / SR) - 0.25
            if b0 - a0 > 0.4:
                first[k], last[k] = a0, b0
    # a paragraph whose LAST (or first) words weren't matched -- usually a number the speech model writes
    # differently ("1,099" heard as "1" ",099") -- keeps every heard word up to the next paragraph, so
    # the number is never cut off mid-word
    matched = set()
    for a, b_, size in sm.get_matching_blocks():
        matched.update(range(a, a + size))
    k_words = {}
    for j, k in enumerate(owner):
        k_words.setdefault(k, []).append(j)
    end_all_ = len(audio) / SR
    for k in range(len(texts)):
        if k not in first:
            continue
        ws = k_words[k]
        n_tail = 0
        while n_tail < len(ws) and ws[-1 - n_tail] not in matched:
            n_tail += 1
        if n_tail:
            # take only as many heard words as the script still owes (a voice that repeats a word, or
            # mumbles an extra one, doesn't get it glued on), chained with short gaps
            nxt = first.get(k + 1, end_all_ + 1)
            tail, edge = [], last[k]
            for w, s_, e in heard:
                if s_ >= last[k] - 0.01 and s_ < nxt - 0.05 and s_ - edge < 1.2 and len(tail) < n_tail:
                    tail.append(e)
                    edge = e
            if tail:
                last[k] = max(last[k], max(tail))
            else:   # spoken too softly for the speech model to hear (a quiet last word): keep ~1 word's room
                last[k] = min(nxt - 0.1, end_all_, last[k] + 0.6 * n_tail + 0.3)
        n_head = 0
        while n_head < len(ws) and ws[n_head] not in matched:
            n_head += 1
        if n_head and k:
            prv = last.get(k - 1, -1)
            head = [s_ for w, s_, e in heard if s_ > prv + 0.05 and s_ <= first[k] + 0.01 and first[k] - s_ < 1.2 * n_head + 0.6]
            if head:
                first[k] = min(first[k], min(head[-n_head:]))
    if len(first) < len(texts) or sm.ratio() < 0.45:   # couldn't follow the take: one take per beat instead
        out = [None] * len(beats)
        for i, t in zip(idx, texts):
            p = gemini_tts(t, voice=voice)
            if p is None:
                return None
            out[i] = _tight_take(_resample(p, 24000), t)
        return out
    out = [None] * len(beats)
    end_all = len(audio) / SR
    for k, i in enumerate(idx):
        # each paragraph is cut tightly around its OWN words (never "everything up to the next one"):
        # anything the voice adds that isn't in the script, such as reading its style instructions
        # aloud, is left out instead of playing over whatever comes next
        lo = max(0.0, first[k] - 0.12) if k else max(0.0, first[k] - 0.05)
        hi = min(end_all, last[k] + 0.35)
        if k + 1 < len(texts):
            hi = min(hi, (last[k] + first[k + 1]) / 2 if first[k + 1] > last[k] else hi)
        if k:
            lo = max(lo, (last[k - 1] + first[k]) / 2 if first[k] > last[k - 1] else lo)
        seg = audio[int(lo * SR):int(hi * SR)]
        out[i] = _trim(seg, SR) if len(seg) > SR * 0.2 else seg
    extra = [w for j, (w, a_, b2) in enumerate(heard)
             if not any(first[k] - 0.2 <= a_ <= last[k] + 0.2 for k in range(len(texts)))]
    if len(extra) > 3:
        print(f"voice: dropped {len(extra)} words that aren't in the script: {' '.join(extra[:12])}...", flush=True)
    return out


_WHISPER = {}


def whisper(model_name="small"):
    if model_name not in _WHISPER:
        from faster_whisper import WhisperModel
        _WHISPER[model_name] = WhisperModel(model_name, device="cpu", compute_type="int8")
    return _WHISPER[model_name]


def _to16k(a, sr=SR):
    a = np.asarray(a, dtype=np.float32)
    n = int(len(a) * 16000 / sr)
    return np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a).astype(np.float32)


def hear_words(audio, sr=SR, prompt=None, confident=False):
    """Word timings from the speech model: [(word, start, end)].
    confident=True (clip subtitles) keeps only clearly heard speech, so song lyrics,
    other languages and mumbles are never subtitled with a wrong guess."""
    segs, _ = whisper().transcribe(_to16k(audio, sr), word_timestamps=True, language="en",
                                   vad_filter=False, initial_prompt=prompt, beam_size=1)
    keep = [sg for sg in segs if not confident or (sg.avg_logprob > -0.6 and sg.no_speech_prob < 0.6)]
    return [(w.word.strip(), w.start, w.end) for sg in keep for w in (sg.words or []) if w.word.strip()]


def align_words(audio, text, start):
    """Caption timing that follows the real voice second by second: match the
    caption's words to what the speech model hears in the generated narration.
    Falls back to an even spread if the model is unavailable."""
    words = text.split()
    try:
        heard = hear_words(audio, prompt=text)
    except Exception as e:  # noqa: BLE001
        print("  (caption timing: speech model unavailable, spreading evenly:", e, ")", flush=True)
        return word_times(text, start, len(audio) / SR)
    import difflib
    a = [re.sub(r"[^a-z0-9]", "", w.lower()) for w in words]
    h = [re.sub(r"[^a-z0-9]", "", w.lower()) for w, _, _ in heard]
    times = [None] * len(words)
    for blk in difflib.SequenceMatcher(None, a, h, autojunk=False).get_matching_blocks():
        for i in range(blk.size):
            _, t0, t1 = heard[blk.b + i]
            times[blk.a + i] = (t0, t1)
    dur = len(audio) / SR
    # fill gaps by interpolating between known neighbours
    known = [i for i, x in enumerate(times) if x]
    if not known:
        return word_times(text, start, dur)
    for i in range(len(words)):
        if times[i]:
            continue
        prev = max([j for j in known if j < i], default=None)
        nxt = min([j for j in known if j > i], default=None)
        t0 = times[prev][1] if prev is not None else 0.0
        t1 = times[nxt][0] if nxt is not None else dur
        gaps = [j for j in range(prev + 1 if prev is not None else 0, nxt if nxt is not None else len(words))]
        k = gaps.index(i)
        step = (t1 - t0) / max(1, len(gaps))
        times[i] = (t0 + k * step, t0 + (k + 1) * step)
    return [(w, start + t0, start + max(t1, t0 + 0.08)) for w, (t0, t1) in zip(words, times)]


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
    """Sparse, low bed: a soft sine pad swells in every other bar (Am - F - C - G),
    nothing else. No heartbeat, no constant drone: the voice and the clips lead."""
    rng = np.random.default_rng(seed)
    n = int(total * SR)
    t = np.arange(n) / SR
    out = np.zeros(n)
    bar = 4 * 60 / 72
    chords = [[57, 60, 64], [53, 57, 60], [48, 55, 64], [55, 59, 62]]
    for i in range(0, int(total / bar) + 1, 2):
        c = chords[(i // 2) % 4]
        s0 = int(i * bar * SR)
        L = int(bar * 1.7 * SR)
        s1 = min(n, s0 + L)
        if s0 >= n:
            break
        tt = t[s0:s1] - i * bar
        seg = np.zeros(s1 - s0)
        for m in c:
            f = 440 * 2 ** ((m - 69) / 12)
            for det in (-0.07, 0.07):
                seg += np.sin(2 * np.pi * f * 2 ** (det / 12) * tt + rng.random() * 6.28)
        swell = np.sin(np.pi * np.clip(tt / (bar * 1.7), 0, 1)) ** 2
        out[s0:s1] += seg * swell
    out = lowpass(out, 650)
    out /= np.max(np.abs(out)) + 1e-9
    return out * 0.38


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
            motifs.draw(c.canvas, c.motif, i, CX - 270 + i * 90, TOP + 790, 26, ease_out(dp), place)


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


def tag_label(fig):
    tag = fig.get("tag", "")
    if tag == "CASH" and fig.get("status") == "disputed":
        return f"{tag} \u00b7 {rs.REPORTED_LABEL}"
    return f"{tag} \u00b7 {rs.TAG_LABEL.get(tag, '')}"


def tag_pill(fig, col):
    return pill(tag_label(fig), col, fg=(12, 10, 8), size=34)


def v_money(c, b, t, dur):
    fig = c.figures.get(b.get("figure")) if b.get("figure") else None
    text = rs.figure_display(fig) if fig else b["big"]
    p = prog(t, 0.05, 0.45)
    big = text_layer(text, "display", fit_size(text, "display", 470, 880), c.acc, c.acc, 7, TEAL)
    place(c.canvas, big, CX, MID - 120, scale=1 + 0.3 * (1 - ease_back(p)), alpha=ease_out(p * 1.4))
    sp = ease_out(prog(t, 0.6, 0.4))
    subt = b.get("sub") or (fig or {}).get("what", "").upper()
    sub = plate(text_layer(subt, "bold", fit_size(subt, "bold", 60, 860), INK))
    place(c.canvas, sub, CX, MID + 230, alpha=sp)
    if fig:
        place(c.canvas, tag_pill(fig, c.acc), CX, MID + 330, alpha=ease_out(prog(t, 0.8, 0.35)))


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
            motifs.draw(c.canvas, c.motif, i, x, y, 22 + 8 * (1 - u), ease_out(dp), place)
    draw_big_lines(c, b["big"], t, dur, color_last=False, y0=300, start=0.2, max_w=860)


def v_count(c, b, t, dur, fig, v):
    """A checked count (e.g. 700 cars made): one bar that fills up and the number counting up. Never a %."""
    gp = ease_out(prog(t, 0.25, dur * 0.6))
    base_y = MID + 390
    d = ImageDraw.Draw(c.canvas)
    hb = 420 * gp
    d.rounded_rectangle([CX - 140, base_y - hb, CX + 140, base_y], 16, fill=c.acc + (255,))
    disp = str((fig or {}).get("display") or "")
    unit = re.sub(r"^[\s\d.,$£€+]+", "", disp).strip()
    pre = "$" if disp.strip().startswith("$") else "£" if disp.strip().startswith("£") else ""
    num = f"{pre}{int(round(v * gp)):,}" + (f" {unit.upper()}" if unit and len(unit) < 12 else "")
    big = text_layer(num, "display", fit_size(num, "display", 200, 960), c.acc, c.acc)
    place(c.canvas, big, CX, base_y - 420 - 170, alpha=ease_out(prog(t, 0.2, 0.3)))
    capt = b.get("caption") or (fig or {}).get("what", "").upper()
    cap = fit_text(capt, "mono", 40, 960, min_size=24, fill=MUTE, track=6)
    place(c.canvas, cap, CX, base_y - 420 - 330, alpha=ease_out(prog(t, 0, 0.4)))
    if fig:
        place(c.canvas, tag_pill(fig, c.acc), CX, base_y + 118, alpha=ease_out(prog(t, 0.6, 0.35)))
    c.tick_pct = int(round(100 * gp))


def v_chart(c, b, t, dur):
    fig = c.figures.get(b.get("figure")) if b.get("figure") else None
    v = float(fig["value"]) if fig else b["value"]
    if fig and not re.search(r"%|percent", f"{fig.get('display', '')} {fig.get('what', '')}", re.I):
        return v_count(c, b, t, dur, fig, v)   # a count or amount, not a growth percentage
    gp = ease_out(prog(t, 0.25, dur * 0.6))
    has_pill = bool(b.get("prompt"))
    base_y = MID + (300 if has_pill else 390)          # labels end above the pill at y~1250
    bw = 230
    d = ImageDraw.Draw(c.canvas)
    max_after = (360 if fig else 420) if has_pill else 500   # keeps the big % clear of the logo/tag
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
    capt = b.get("caption") or (fig or {}).get("what", "").upper()
    cap = text_layer(capt, "mono", 40, MUTE, track=6)
    if cap.width > 960:
        cap = text_layer(capt, "mono", max(24, int(40 * 960 / cap.width)), MUTE, track=4)
    place(c.canvas, cap, CX, base_y - h_after - 330, alpha=ease_out(prog(t, 0, 0.4)))
    if fig:   # tag under the bars, or above the caption when the comment pill owns the bottom
        ty = base_y + 118 if not has_pill else base_y - h_after - 400
        place(c.canvas, tag_pill(fig, c.acc), CX, ty, alpha=ease_out(prog(t, 0.6, 0.35)))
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
            motifs.draw(c.canvas, c.motif, i, CX - 360 + i * 90, y + 70, 22, ease_out(dp), place)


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
    place(c.canvas, logo_plate(800), CX, MID + 20, scale=0.92 + 0.08 * ease_back(lp), alpha=ease_out(lp * 1.6))
    sp = ease_out(prog(t, 1.0, 0.4))
    l2 = text_layer(b["line2"], "bold", fit_size(b["line2"], "bold", 64, 960), MUTE)
    place(c.canvas, l2, CX, MID + 250, alpha=sp)
    up = ease_out(prog(t, 1.3, 0.4))
    url = text_layer(b["url"], "mono", fit_size(b["url"], "mono", 76, 960), c.acc, c.acc)
    place(c.canvas, url, CX, MID + 360, alpha=up)


# ---------------------------------------------------------------- real footage
YOUTUBE = re.compile(r"(youtube\.com|youtu\.be)", re.I)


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
        raise SystemExit(f"source missing: {cdef['src']} (add the file or a \"url\" to the story)")
    if YOUTUBE.search(url):
        raise SystemExit(f"{cdef['src']}: the server doesn't download from YouTube. Give the clip a \"youtube\" "
                         f"link and \"search\" words instead; the clip finder gets a copy it may download.")
    os.makedirs(os.path.dirname(src), exist_ok=True)
    print(f"fetching clip source {cdef['src']} from {url}", flush=True)
    sec = cdef.get("section")
    if sec:
        cmd = ["ffmpeg", "-loglevel", "error", "-y", "-ss", str(sec[0]), "-i", url, "-t", str(sec[1]),
               "-c:v", "libx264", "-crf", "14", "-c:a", "aac", "-b:a", "192k", src]
    else:
        cmd = ["curl", "-sSfL", "--retry", "3", "-o", src, url]
    subprocess.run(cmd, check=True)
    return src


def _norm_words(text):
    import unicodedata
    t = unicodedata.normalize("NFKD", text.lower())
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    return re.findall(r"[a-z0-9']+", t)


def transcript_words(src, model_name="small"):
    """Every spoken word in a source with its time (cached: each source is listened to once)."""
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
    return words


def locate_line(src, line, model_name="small", pad_before=0.25, pad_after=0.4):
    """Find where a spoken/sung line happens in a source video, so a story can
    say "find": "<the line>" instead of hand-pinned start/duration.
    Transcribes once (cached next to the scratch frames) with word timings."""
    import difflib
    words = transcript_words(src, model_name)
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


def content_crop(path, start, dur):
    """The picture without black bars (letterbox / pillarbox), measured on the shot itself."""
    full = full_frame_crop(path)
    out = subprocess.run(["ffmpeg", "-hide_banner", "-ss", str(start), "-t", str(max(1.0, dur)), "-i", path,
                          "-vf", "cropdetect=limit=24:round=2:reset=0", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    found = re.findall(r"crop=(\d+):(\d+):(\d+):(\d+)", out)
    if not found:
        return full
    w, h, x, y = (int(v) for v in found[-1])
    if w * h < 0.45 * full[2] * full[3] or w < 64 or h < 64:   # a dark shot, not bars
        return full
    return [x, y, w, h]


def video_height(path):
    return full_frame_crop(path)[3]


def extract_clip(src, start, dur, crop, outdir, behind_text=False, focus=None, sharp=False, tall=False):
    """Cut a short clip once: graded foreground frames + a blurred full-screen backdrop.
    behind_text: the footage fills the screen, lightly blurred and dimmed, behind a card."""
    os.makedirs(outdir, exist_ok=True)
    x, y, w, h = crop
    if behind_text:
        pre_ = None
        if focus:   # frame a part of the picture (a logo, a sign): [x, y] centre and h, as fractions
            fx, fy, fh = [float(v) for v in focus]
            rh = max(64, int(h * min(1.0, fh)) // 2 * 2)
            rw = min(w, int(rh * 9 / 16) // 2 * 2)
            x0 = int(min(max(0, fx * w - rw / 2), w - rw))
            y0 = int(fy * h - 0.62 * rh)   # the logo sits low on screen, under the title; black fills above
            pre_ = f"crop={w}:{h}:{x}:{y},pad={w}:{h + 2 * rh}:0:{rh}:black,crop={rw}:{rh}:{x0}:{y0 + rh}"
            x, y, w, h = 0, 0, 0, 0
        look_ = ("eq=brightness=-0.04:saturation=1.12:contrast=1.08,unsharp=5:5:0.6" if sharp
                 else "boxblur=1:1,eq=brightness=-0.06:saturation=1.18:contrast=1.06")   # text sits on plates now: keep the footage bright
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(start), "-t", str(dur), "-i", src,
                        "-vf", (pre_ if focus else f"crop={w}:{h}:{x}:{y}") + ",scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,"
                               f"crop=1080:1920,{look_},fps={FPS}",
                        "-pix_fmt", "yuvj420p", "-q:v", "3", os.path.join(outdir, "b_%04d.jpg")], check=True)
        n = len([f for f in os.listdir(outdir) if f.startswith("b_")])
        for i in range(1, n + 1):   # the foreground isn't used behind text; keep the count consistent
            os.link(os.path.join(outdir, f"b_{i:04d}.jpg"), os.path.join(outdir, f"f_{i:04d}.jpg"))
        return n
    g = CLIP_GAMMA.get(os.path.basename(src), 0.97)   # a story can lift a night-time clip: clips.<id>.gamma
    grade = f"eq=contrast=1.10:saturation=1.12:gamma={g},unsharp=5:5:0.7"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(start), "-t", str(dur), "-i", src,
                    "-vf", f"crop={w}:{h}:{x}:{y},{grade},scale={'-2:1000' if tall else '1080:-2'}:flags=lanczos,fps={FPS}",
                    "-pix_fmt", "yuvj420p", "-q:v", "2", os.path.join(outdir, "f_%04d.jpg")], check=True)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(start), "-t", str(dur), "-i", src,
                    "-vf", f"crop={w}:{h}:{x}:{y},scale=-2:480,crop=270:480,boxblur=18:2,"
                           f"eq=brightness=-0.22:saturation=1.2,scale={W}:{H},fps={FPS}",
                    "-pix_fmt", "yuvj420p", "-q:v", "4", os.path.join(outdir, "b_%04d.jpg")], check=True)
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
    if b.get("_square") and fr.width > fr.height:   # big square panel: the middle of the picture
        ox_ = (fr.width - fr.height) // 2
        fr = fr.crop((ox_, 0, ox_ + fr.height, fr.height))
        cy = 1130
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


def clip_stats(c, b, t, top, bottom):
    """A real clip with its facts on screen (no narrator): which role, the product, what Jaguar paid,
    and the brand's sales the year after. Every number comes from the research file."""
    if b.get("seq"):
        kicker(c, b["seq"], t + 0.3, y=318)
    name = (b.get("brand_name") or "").upper()
    if name:
        nl = fit_text(name, "display", 118, 960, min_size=60, fill=INK, glow=c.acc)
        place(c.canvas, nl, CX, 420, scale=1 + 0.25 * (1 - ease_back(prog(t, 0.0, 0.32))),
              alpha=ease_out(prog(t, 0.0, 0.25)))
    if b.get("product"):
        pl = plate(fit_text(b["product"].upper(), "bold", 46, 900, min_size=30, fill=INK))   # teal plate: readable over any footage
        place(c.canvas, pl, CX, 522, alpha=ease_out(prog(t, 0.2, 0.3)))
    sp = prog(t, 0.5, 0.35)
    below_ = bottom + 28   # next free line under the clip
    if b.get("status") and sp > 0:
        col = c.acc if b.get("status_kind") in ("paid", "promo") else (235, 235, 240)
        pil = pill(b["status"], col, size=42, max_w=980)
        h_ = pil.size[1]
        if top - 70 - h_ / 2 >= 560:   # room between the product line and the clip
            place(c.canvas, pil, CX, top - 70, scale=0.8 + 0.2 * ease_back(sp), alpha=ease_out(sp * 1.4))
        else:                          # a tall clip: the pill goes under it instead of over the product line
            place(c.canvas, pil, CX, below_ + h_ // 2, scale=0.8 + 0.2 * ease_back(sp), alpha=ease_out(sp * 1.4))
            below_ += h_ + 16
    elif b.get("status"):
        pil = pill(b["status"], c.acc, size=42, max_w=980)
        if top - 70 - pil.size[1] / 2 < 560:
            below_ += pil.size[1] + 16
    gp = prog(t, 1.1, 0.35)
    if b.get("stat") and gp > 0:   # one sourced number about the brand's deal (checked like any on-screen text)
        pil = pill(b["stat"].upper(), (255, 214, 102), size=40, max_w=980)
        place(c.canvas, pil, CX, below_ + pil.size[1] // 2, scale=0.8 + 0.2 * ease_back(gp), alpha=ease_out(gp * 1.4))
        return
    f = c.figures.get(b.get("growth")) if b.get("growth") else None
    if f and gp > 0:
        v = float(f.get("value") or 0)
        txt = f"{(f.get('label') or '').upper()}: {'+' if v > 0 else ''}{round(v):d}%"
        col = (90, 214, 140) if v > 0 else (236, 96, 96)
        pil = pill(txt, col, size=42, max_w=980)
        place(c.canvas, pil, CX, max(bottom + 62, below_ + pil.size[1] // 2), scale=0.8 + 0.2 * ease_back(gp), alpha=ease_out(gp * 1.4))


def v_clip(c, b, t, dur):
    top, bottom = clip_panel(c, b, t, dur)
    if b.get("cold_open"):   # the hook: the clip in motion, the headline number punched in on top
        txt = b.get("big", "")
        steps_ = b.get("steps") or []
        if steps_:   # numbers one after another, each punched in on its own beat
            per_ = float(b.get("secs", 3.0)) / len(steps_)
            i_ = min(len(steps_) - 1, int(t / per_))
            b = {**b, **steps_[i_]}
            txt, t = b.get("big", ""), t - i_ * per_
        p_ = prog(t, 0.05, 0.28)
        big = text_layer(txt, "display", fit_size(txt, "display", 230, 940), c.acc, c.acc, 7, TEAL)
        place(c.canvas, big, CX, top - 175, scale=1.35 - 0.35 * ease_back(p_), alpha=ease_out(p_ * 1.6))
        if b.get("sub"):
            sl = plate(fit_text(b["sub"].upper(), "bold", 50, 900, min_size=30, fill=INK))
            place(c.canvas, sl, CX, bottom + 70, alpha=ease_out(prog(t, 0.35, 0.3)))
        return
    if b.get("_cut_labels"):
        st_, lab_ = b["_cut_labels"][0]
        for s0_, l0_ in b["_cut_labels"]:
            if t + 1e-6 >= s0_:
                st_, lab_ = s0_, l0_
        b = {**b, **lab_}
        t = (t - st_) * 1.8   # quicker reveal: each shot is on screen for only a couple of seconds
    if b.get("brand_name") or b.get("growth") or b.get("stat"):
        clip_stats(c, b, t, top, bottom)
        return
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
                motifs.draw(c.canvas, c.motif, i, 540 - 360 + i * 90, 1200, 22, ease_out(dp), place)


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
def pill(text, col, fg=(12, 10, 8), size=46, max_w=980):
    """A rounded label. Long text shrinks to fit, then wraps onto two lines; it is never cut off."""
    def width(t, f_):
        bb_ = f_.getbbox(t)
        return bb_[2] - bb_[0]
    size1 = min(size, fit_size(text, "bold", size, max_w - 64))
    lines = [text]
    if size1 < 32 and " " in text:   # too small on one line: two balanced lines read better
        words = text.split()
        best = None
        for i in range(1, len(words)):
            a_, b_ = " ".join(words[:i]), " ".join(words[i:])
            f_ = font("bold", size)
            m = max(width(a_, f_), width(b_, f_))
            if best is None or m < best[0]:
                best = (m, [a_, b_])
        lines = best[1]
        size1 = min(size, min(fit_size(l, "bold", size, max_w - 64) for l in lines))
    size1 = max(18, size1)
    f = font("bold", size1)
    lh = int(size1 * 1.15)
    w = max(width(l, f) for l in lines) + 64
    h = int(size1 * 0.75) + lh * len(lines)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, h - 1], min(h // 2, int(size1 * 0.9)), fill=col + (255,))
    y = (h - lh * len(lines)) / 2
    for l in lines:
        bb = f.getbbox(l)
        d.text(((w - (bb[2] - bb[0])) / 2 - bb[0], y + (lh - (bb[3] - bb[1])) / 2 - bb[1]), l, font=f, fill=fg)
        y += lh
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


# ---------------------------------------------------------------- photos, documents, research charts
@lru_cache(maxsize=16)
def photo_image(path):
    return Image.open(path).convert("RGB")


@lru_cache(maxsize=8)
def photo_backdrop(path, dim=0.42, blur=26):
    """Full-screen, blurred, darkened version of a photo (behind a photo panel or a graphic)."""
    im = photo_image(path)
    s_ = max((W + 160) / im.width, (H + 240) / im.height)
    im = im.resize((int(im.width * s_), int(im.height * s_)), Image.LANCZOS)
    if blur:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    a = (np.asarray(im).astype(np.float32) * dim).astype(np.uint8)
    return Image.fromarray(a).convert("RGBA")


def backdrop_frame(path, t, dur, k, dim=0.42, blur=26):
    """Slow Ken Burns over the backdrop so a still never sits dead."""
    bdp = photo_backdrop(path, dim, blur)
    u = clamp(t / max(dur, 0.1))
    ox = int((bdp.width - W) * (0.5 + (0.35 if k % 2 else -0.35) * (u - 0.5)))
    oy = int((bdp.height - H) * (0.5 + 0.25 * (u - 0.5)))
    return bdp.crop((ox, oy, ox + W, oy + H)).copy()


def photo_path(c, b):
    name = b.get("photo") or (b.get("backdrop") or {}).get("photo")
    pdef = c.story["photos"][name]
    return pdef, pdef["_path"]


def credit_chip(text, max_w=960):
    size = 22
    while size > 14:
        cr = text_layer(text, "mono", size, (220, 220, 228), track=2)
        if cr.width - 10 <= max_w:
            break
        size -= 2
    else:
        while len(text) > 8 and cr.width - 10 > max_w:   # still too long: shorten it
            text = text[:-4].rstrip() + "…"
            cr = text_layer(text, "mono", size, (220, 220, 228), track=2)
    chip = Image.new("RGBA", (cr.width - 10, cr.height - 14), (0, 0, 0, 150))
    chip.alpha_composite(cr.crop((0, 7, cr.width - 10, cr.height - 7)))
    return chip


def headline(c, b, t, y=300, max_w=940, size=112):
    lines = b.get("headline", [])
    if b.get("kicker"):
        kicker(c, b["kicker"], t + 0.6, y=215)
    for i, l in enumerate(lines):
        s_ = fit_size(l, "display", size, max_w)
        pp = prog(t, -0.3 + i * 0.35, 0.35)
        last = i == len(lines) - 1
        lay = text_layer(l, "display", s_, c.acc if last else INK, c.acc if last else None)
        place(c.canvas, lay, 540, y + s_ * 0.5, scale=1 + 0.18 * (1 - ease_back(pp)), alpha=ease_out(pp * 1.6))
        y += int(s_ * 1.0)
    return y


def v_photo(c, b, t, dur):
    """A real still (film still, press photo, archive picture): framed panel with a slow push-in."""
    pdef, path = photo_path(c, b)
    im = photo_image(path)
    pw = 1000
    # the panel sits between the headline and the captions, never under either
    n_head = len(b.get("headline") or [])
    top = (300 + 112 * n_head + 40) if n_head else 230
    bottom = 1340
    ph = min(bottom - top, int(pw * im.height / im.width))
    u = clamp(t / max(dur, 0.1))
    z = 1.04 + 0.08 * u
    s_ = max(pw * z / im.width, ph * z / im.height)
    big = im.resize((int(im.width * s_), int(im.height * s_)), Image.BILINEAR)
    fx = b.get("focus", [0.5, 0.5])
    ox = int(clamp((big.width - pw) * (fx[0] + (0.06 if c.k % 2 else -0.06) * (u - 0.5)), 0, big.width - pw))
    oy = int(clamp((big.height - ph) * fx[1], 0, big.height - ph))
    panel = big.crop((ox, oy, ox + pw, oy + ph)).convert("RGBA")
    p = ease_out(prog(t, 0, 0.3))
    frame = Image.new("RGBA", (pw + 8, ph + 8), c.acc + (255,))
    frame.paste(panel, (4, 4))
    frame.putalpha(rounded_mask(pw + 8, ph + 8, 26))
    cy = top + (bottom - top) / 2
    sh = Image.new("RGBA", (pw + 90, ph + 90), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([45, 55, pw + 45, ph + 55], 30, fill=(0, 0, 0, 190))
    place(c.canvas, sh.filter(ImageFilter.GaussianBlur(24)), 540, cy + 6, alpha=p)
    place(c.canvas, frame, 540, cy, scale=0.94 + 0.06 * ease_back(prog(t, 0, 0.35)), alpha=p)
    chip = credit_chip(pdef.get("credit", ""))
    place(c.canvas, chip, 540 - pw / 2 + chip.width / 2 + 18, cy + ph / 2 - 34, alpha=p * 0.95)
    headline(c, b, t)


def v_document(c, b, t, dur):
    """A document insert (contract, news clipping, report page) on paper, with a marker highlight."""
    pdef, path = photo_path(c, b)
    im = photo_image(path)
    pw = 820
    ph = min(720, int(pw * im.height / im.width))   # leaves room for the credit and the captions
    s_ = max(pw / im.width, ph / im.height)
    doc = im.resize((int(im.width * s_), int(im.height * s_)), Image.LANCZOS)
    fy = b.get("focus", [0.5, 0.0])[1]
    oy = int(clamp((doc.height - ph) * fy, 0, max(0, doc.height - ph)))
    doc = doc.crop((0, oy, pw, oy + ph)).convert("RGBA")
    paper = Image.new("RGBA", (pw + 40, ph + 40), (244, 242, 236, 255))
    paper.alpha_composite(doc, (20, 20))
    hl = b.get("highlight")   # [x, y, w, h] as fractions of the visible page
    hp = ease_out(prog(t, 0.7, 0.5))
    if hl and hp > 0:
        mark = Image.new("RGBA", paper.size, (0, 0, 0, 0))
        x0, y0 = 20 + hl[0] * pw, 20 + hl[1] * ph
        ImageDraw.Draw(mark).rectangle([x0, y0, x0 + hl[2] * pw * hp, y0 + hl[3] * ph], fill=(255, 214, 0, 105))
        paper = Image.alpha_composite(paper, mark)
    shadow = Image.new("RGBA", (paper.width + 80, paper.height + 80), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rectangle([50, 60, paper.width + 30, paper.height + 40], fill=(0, 0, 0, 170))
    p = ease_out(prog(t, 0, 0.35))
    cy = 900 if b.get("headline") else 860
    place(c.canvas, shadow.filter(ImageFilter.GaussianBlur(20)), 540, cy + 10, alpha=p, rot=-1.5)
    place(c.canvas, paper, 540, cy + 60 * (1 - p), alpha=p, rot=-1.5 + 0.6 * math.sin(t * 0.8),
          scale=0.97 + 0.04 * clamp(t / max(dur, 0.1)))
    chip = credit_chip(pdef.get("credit", ""))
    place(c.canvas, chip, 540, cy + ph / 2 + 52, alpha=p * 0.95)
    headline(c, b, t)


def v_bars(c, b, t, dur):
    """Research chart: (a) what each brand paid, (b) what happened to the brand after the film.
    Every row prints its tag (CASH / PROMO / VALUE / SALES). Rows come only from confirmed figures."""
    data = rs.bars_rows(c.research, b)
    rows = data["rows"]
    mode = b.get("mode", "paid")
    only_fees = set(b.get("tags", ["CASH"])) == {"CASH"}
    title = b.get("title") or ("WHO PAID WHAT" if (mode == "paid" and only_fees) else
                               "THE MONEY AROUND IT" if mode == "paid" else "WHAT HAPPENED NEXT")
    tp = ease_out(prog(t, 0, 0.35))
    tl = text_layer(title, "display", fit_size(title, "display", 104, 900), INK)
    place(c.canvas, tl, 540, 400, alpha=tp)
    d = ImageDraw.Draw(c.canvas)
    d.rectangle([540 - 300 * tp, 470, 540 + 300 * tp, 474], fill=c.acc + (220,))
    vmax = max(abs(float(f["value"])) for f in rows) if rows else 1
    n = len(rows)
    row_h = min(210, 760 // max(1, n))
    y = 560 + max(0, (3 - n)) * 70        # few rows sit lower, closer to the middle
    x0, bar_max = 90, 880
    for i, f in enumerate(rows):
        rp = ease_out(prog(t, 0.35 + i * 0.28, 0.6))
        name = (f.get("label") or f.get("brand", "")).upper()
        val = rs.figure_display(f)
        vl = text_layer(val, "display", fit_size(val, "display", 64, 260), c.acc)   # no glow: exact width
        room = (990 + 24 - vl.width) - (x0 - 24) - 36          # the name never runs into the amount
        nl = fit_text(name, "display", 64, room, min_size=32, fill=INK)   # shrink rather than cut a name short
        place(c.canvas, nl, x0 - 24 + nl.width / 2, y - 30 + nl.height / 2, alpha=ease_out(prog(t, 0.3 + i * 0.28, 0.3)))
        bw_ = max(16, bar_max * abs(float(f["value"])) / vmax) * rp
        by = y + 62
        d.rounded_rectangle([x0, by, x0 + bw_, by + 46], 12, fill=c.acc + (255,))
        place(c.canvas, vl, 990 - vl.width / 2 + 24, y - 30 + vl.height / 2,      # right-aligned on the name row
              alpha=ease_out(prog(t, 0.55 + i * 0.28, 0.3)))
        tg = pill(tag_label(f), (40, 40, 48), fg=INK, size=26)
        place(c.canvas, tg, x0 + tg.width / 2, by + 86, alpha=rp)
        y += row_h
    notes = []
    for f in data["excluded"]:
        notes.append(f"{f.get('brand', '').upper()}: {'FEE DISPUTED' if f.get('status') == 'disputed' else 'NO DOCUMENTED FEE'}")
    if mode == "paid" and notes:
        np_ = ease_out(prog(t, 0.6 + n * 0.28, 0.4))
        yy = max(y + 20, 1140)
        for line in notes[:4]:
            nl = fit_text(line, "mono", 34, 940, fill=MUTE, track=2)
            place(c.canvas, nl, 540, yy, alpha=np_)
            yy += 52


def find_moments(src, product, brand=""):
    """Google's AI watches the saved video and lists the best 4-8 s shots of the product in use."""
    import base64
    import hashlib
    import time
    import urllib.error
    import urllib.request
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    h = hashlib.sha1(f"{os.path.getsize(src)}|{os.path.basename(src)}|{product}|{brand}".encode()).hexdigest()[:16]
    # answers are kept next to the clips (committed with the episode), so a re-render never asks again
    memo_path = os.path.join(os.path.dirname(src), "moments.json")
    try:
        memo = json.load(open(memo_path))
    except (OSError, ValueError):
        memo = {}
    # second key that survives a re-download / re-encode of the same video (the length, not the byte size)
    h2 = "d" + hashlib.sha1(f"{round(source_len(src))}|{os.path.basename(src)}|{product}|{brand}".encode()).hexdigest()[:15]
    for kk in (h, h2):
        if kk in memo:
            return memo[kk]
    if not key:
        return None
    total = source_len(src)
    small = os.path.join(HERE, ".work", "moments", f"{h}.mp4")
    os.makedirs(os.path.dirname(small), exist_ok=True)
    for fps, crf in ((2, 32), (1, 34), (1, 38)):
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-t", "900", "-i", src, "-vf", "scale=-2:360",
                        "-r", str(fps), "-c:v", "libx264", "-crf", str(crf), "-an", small], check=True)
        if os.path.getsize(small) < 18_000_000:
            break
    data = base64.b64encode(open(small, "rb").read()).decode()
    prompt = (f"Find up to 4 separate moments in this video where {product}"
              f"{' (' + brand + ')' if brand and brand.lower() not in product.lower() else ''} is clearly on screen "
              "and being used (driven, worn, poured, held, drunk, flown...). Prefer close, well-lit, exciting shots; "
              "avoid on-screen text, channel logos and black frames. Each moment is one continuous shot 4 to 8 "
              "seconds long. Times in seconds from the start of the video. JSON only, best first: "
              '[{"start": 12.5, "end": 18.0, "what": "what we see", "score": 1-10}]. '
              "Return [] if the product never appears.")
    body = {"contents": [{"parts": [{"inlineData": {"mimeType": "video/mp4", "data": data}}, {"text": prompt}]}],
            # low media resolution: ~66 tokens a frame instead of ~258, so a whole film scene fits the free
            # tier's tokens-per-minute limit (product shots are still easy to spot at this size)
            "generationConfig": {"temperature": 0.2, "mediaResolution": "MEDIA_RESOLUTION_LOW"}}
    out, tried_empty = [], 0
    # full Flash models only: the Lite models "see" products that aren't there (a phone on a beach in a bikini scene)
    for model in ("gemini-3.5-flash", "gemini-3-flash-preview", "gemini-3.6-flash", "gemini-flash-latest"):
        req = urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": key})
        try:
            d = None
            for attempt in range(3):   # a per-minute limit clears in under a minute: wait and ask the same model
                try:
                    with urllib.request.urlopen(req, timeout=300) as r:
                        d = json.loads(r.read())
                    break
                except urllib.error.HTTPError as e:
                    msg = e.read().decode("utf-8", "replace")
                    if e.code == 429 and attempt < 2 and not re.search(r"PerDay|per day", msg, re.I):
                        m_ = re.search(r'"retryDelay":\s*"(\d+(?:\.\d+)?)s"', msg)
                        wait = min(70.0, float(m_.group(1)) + 2) if m_ else 45.0
                        print(f"moment finder ({model}): per-minute limit, waiting {wait:.0f}s", flush=True)
                        time.sleep(wait)
                        continue
                    if e.code == 503 and attempt < 2:
                        time.sleep(20)
                        continue
                    raise urllib.error.HTTPError(e.url, e.code, msg[:300], e.headers, None)
            if d is None:
                continue
            text = "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"]
                           if not p.get("thought"))
            m = re.search(r"\[.*\]", text, re.S)
            try:
                raw = json.loads(m.group(0)) if m else []
            except ValueError:
                raw = []
            if isinstance(raw, dict):
                raw = next((v for v in raw.values() if isinstance(v, list)), [])
            for x in raw if isinstance(raw, list) else []:
                if not isinstance(x, dict):
                    continue
                try:
                    if float(x.get("score", 10)) < 6:   # a weak, unsure sighting isn't used
                        continue
                except (TypeError, ValueError):
                    pass
                st, en = _secs(x.get("start", 0)), _secs(x.get("end", 0))
                if en - st < 2 or st < 0 or st >= total:
                    continue
                en = min(en, total, st + LANE_MAX)
                if en - st < LANE_MIN:                       # widen short shots forward, inside the video
                    en = min(total, st + LANE_MIN)
                    st = max(0.0, en - LANE_MIN)
                out.append({"start": round(st, 2), "end": round(en, 2), "what": x.get("what", ""),
                            "score": x.get("score", 0)})
            print(f"moments for {product} in {os.path.basename(src)} ({model}, video {total:.0f}s): "
                  + ("; ".join(f"{o['start']}-{o['end']}s {o['what'][:40]}" for o in out[:4])
                     or "none. The AI said: " + re.sub(r"\s+", " ", text)[:300]), flush=True)
            if out:
                break
            tried_empty += 1
            if tried_empty >= 2:    # two models agree it isn't there
                break
        except urllib.error.HTTPError as e:
            print(f"moment finder ({model}): HTTP {e.code} {str(e.msg)[:200]}", flush=True)
            continue
        except Exception as e:  # noqa: BLE001
            print(f"moment finder ({model}): {e}", flush=True)
            continue
    if not out and tried_empty == 0:
        return None          # no model could answer (busy / out of free quota): unknown, not "not there"
    if out or tried_empty >= 2:   # found, or two models agree it isn't there: remember the answer
        memo[h] = memo[h2] = out
        try:
            json.dump(memo, open(memo_path, "w"), indent=1)
        except OSError:
            pass
    return out


def _secs(v):
    """12.5, "12.5", "0:12.5", "00:01:02" -> seconds."""
    if isinstance(v, (int, float)):
        return float(v)
    parts = str(v).strip().rstrip("s").split(":")
    try:
        sec = 0.0
        for p_ in parts:
            sec = sec * 60 + float(p_)
        return sec
    except ValueError:
        return -1.0


def v_brand(c, b, t, dur):
    """A brand's own card: big brand name, the product, and what it paid (or didn't), over moving footage."""
    name = (b.get("brand_name") or "").upper()
    if b.get("seq") or b.get("kicker"):   # "BRAND 2 OF 6" (made by code, not a claim)
        kicker(c, b.get("seq") or b["kicker"], t + 0.3, y=330)
    p = ease_back(prog(t, 0.0, 0.32))
    # big name: one line if it fits large, otherwise two balanced lines (never cut off)
    lines = [name]
    if fit_size(name, "display", 150, 960) < 110 and " " in name:
        words = name.split()
        best = min(range(1, len(words)), key=lambda k: abs(len(" ".join(words[:k])) - len(" ".join(words[k:]))))
        lines = [" ".join(words[:best]), " ".join(words[best:])]
    size = min(fit_size(ln, "display", 150, 920) for ln in lines)
    y0 = 560 - (len(lines) - 1) * size * 0.48
    for j, ln in enumerate(lines):
        nl = fit_text(ln, "display", size, 920, min_size=60, fill=INK, glow=c.acc, stroke=6, stroke_fill=TEAL)
        place(c.canvas, nl, CX, y0 + j * size * 0.96, scale=1 + 0.35 * (1 - p), alpha=ease_out(prog(t, 0.05 * j, 0.25)))
    shift = (len(lines) - 1) * size * 0.48
    if b.get("product"):
        pl = plate(fit_text(b["product"].upper(), "bold", 54, 900, min_size=34, fill=INK))
        place(c.canvas, pl, CX, 690 + shift, alpha=ease_out(prog(t, 0.25, 0.3)))
    sp = prog(t, 0.55, 0.35)
    if b.get("status") and sp > 0:
        col = c.acc if b.get("status_kind") in ("paid", "promo") else (235, 235, 240)
        pil = pill(b["status"], col, size=52, max_w=980)
        place(c.canvas, pil, CX, 800 + shift, scale=0.8 + 0.2 * ease_back(sp), alpha=ease_out(sp * 1.4))
    if b.get("figure") and c.figures.get(b["figure"]):
        f = c.figures[b["figure"]]
        tp = prog(t, 0.8, 0.3)
        if tp > 0:
            place(c.canvas, tag_pill(f, (40, 40, 48)), CX, 890 + shift, alpha=ease_out(tp))


VISUALS = {
    "cold_open": v_cold_open, "stamp": v_stamp, "script_lock": v_script_lock,
    "handoff": v_handoff, "counter": v_counter, "money": v_money, "trail": v_trail,
    "chart": v_chart, "statement": v_statement, "endcard": v_endcard,
    "clip": v_clip, "fomo": v_fomo, "product": v_product,
    "photo": v_photo, "document": v_document, "bars": v_bars, "brand": v_brand,
}
SFX_AT = {  # (offset into beat, kind)
    "brand": [(0.02, "impact")],
    "cold_open": [(0.05, "whoosh")], "stamp": [(0.32, "impact")],
    "script_lock": [(0.0, "whoosh"), (0.75, "impact_soft")], "handoff": [(0.9, "whoosh")],
    "money": [(0.08, "impact")], "chart": [(0.25, "riser_short")],
    "statement": [(0.1, "whoosh")], "endcard": [(-1.3, "riser"), (0.0, "impact")],
    "clip": [], "fomo": [(0.37, "impact")], "product": [(0.2, "whoosh"), (1.0, "impact_soft")],
    "photo": [(0.0, "whoosh")], "document": [(0.0, "whoosh"), (0.75, "tick")], "bars": [(0.3, "riser_short")],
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
    bar = Image.new("RGBA", (int(total * scale) + 60, int(fsz * 1.45)), (0, 0, 0, 0))
    ImageDraw.Draw(bar).rounded_rectangle([0, 0, bar.width - 1, bar.height - 1], radius=24, fill=TEAL + (215,),
                                          outline=VIOLET + (255,), width=3)
    place(canvas, bar, CX, y + 4)
    x = CX - total * scale / 2
    for (w, t0, t1), dw, wd in zip(chunk, disp, widths):
        active = t0 <= t < t1 + 0.02
        col = acc if active else INK
        lay = text_layer(dw, "display", fsz, col, None, 8, (0, 0, 0))
        pop = 1.08 if active else 1.0
        place(canvas, lay, x + wd * scale / 2, y, scale=scale * pop)
        x += (wd + space) * scale


# ---------------------------------------------------------------- gates + assets
LANE_MIN, LANE_MAX = 4.0, 8.0
VERIFY_MATCH = 0.8   # how clearly a clip's line must be heard before a found copy is trusted


def lane_on(story):
    """Clip lane (original audio, no voice, no music) is the rule from episode 007 on."""
    return rs.requires_research(story) or bool(story.get("clip_lane"))


VIRAL_TAGS = ["#fyp", "#viral", "#foryou"]   # Sal, hardcoded: @brand + these, +#shorts on YouTube only


def brand_handle(story):
    h = story.get("brand_handle") or next((t for t in story.get("hashtags") or [] if str(t).startswith("@")), "")
    h = str(h).strip()
    return ("@" + h.lstrip("@")) if h else ""


def posting_set(story):
    """The hashtag line is fixed: @brand #fyp #viral #foryou (+ #shorts on YouTube).
    No vanity tags, no subject tags; anything else in the story is ignored."""
    handle = brand_handle(story)
    tags = ([handle] if handle else []) + VIRAL_TAGS
    body = re.sub(r"(?<![\w&])#[A-Za-z0-9_]+", "", story.get("description", ""))
    body = re.sub(r"[ \t]+\n", "\n", re.sub(r"[ \t]{2,}", " ", body)).strip()
    head = (story.get("share_line", "") + "\n\n") if story.get("share_line") else ""
    return {"hashtags": tags, "hashtags_youtube": tags + ["#shorts"],
            "description": head + body + "\n\n" + " ".join(tags),
            "description_youtube": head + body + "\n\n" + " ".join(tags + ["#shorts"])}


def ep_dir(story):
    return story["id"].split("-")[0]


def static_checks(story, research):
    """Everything that can be checked before a single frame or sound is made."""
    errors, warnings = rs.fact_gate(story, research)
    vg = rs.visual_gate(story)
    (errors if rs.requires_research(story) else warnings).extend(vg)
    lane = lane_on(story)
    used = {}
    if not brand_handle(story):
        (errors if rs.requires_research(story) else warnings).append(
            "no brand handle: set \"brand_handle\": \"@brand\" (the hashtag line is @brand #fyp #viral #foryou)")
    extra = [t for t in story.get("hashtags") or [] if not str(t).startswith("@") and t not in VIRAL_TAGS + ["#shorts"]]
    if extra or re.search(r"(?<![\w&])#[A-Za-z0-9_]+", story.get("description", "")):
        warnings.append("hashtags are fixed (@brand #fyp #viral #foryou, +#shorts on YouTube); the story's own "
                        f"tags {extra or '(in the description)'} are left out")
    for i, b in enumerate(story.get("beats", [])):
        if b.get("visual") == "clip" or b.get("clip"):
            cdef = (story.get("clips") or {}).get(b.get("clip"))
            if not cdef:
                errors.append(f"beat {i + 1}: clip '{b.get('clip')}' is not defined under \"clips\"")
                continue
            findable = cdef.get("url") or cdef.get("youtube") or cdef.get("search") or \
                (b.get("clip") in clipfind.load_pins(HERE, ep_dir(story)))
            if not findable and not os.path.exists(os.path.join(HERE, cdef["src"])):
                errors.append(f"beat {i + 1}: clip '{b['clip']}' has nothing to find it with: give it a \"youtube\" "
                              f"link, \"search\" words or a direct \"url\"")
            if lane and not cdef.get("official") and b.get("visual") == "clip":
                # third-party uploads: short, and always wrapped in commentary (a narrated beat each side)
                beats_ = story.get("beats", [])
                def narrated(j):
                    return 0 <= j < len(beats_) and beats_[j].get("visual") != "clip" and bool(beats_[j].get("say"))
                annotated = bool(b.get("cold_open") or (b.get("brand_name") and (b.get("status") or b.get("growth") or b.get("stat"))))
                cd_ = story.get("clips", {}).get(b.get("clip"), {})
                if cd_.get("song"):
                    if b.get("cuts") and float(b.get("song_secs", SONG_MONTAGE)) > SONG_MONTAGE:
                        errors.append(f"beat {i + 1}: a song may play its own audio for at most {SONG_MONTAGE:.0f}s "
                                      f"in a montage (longer gets the video blocked on YouTube)")
                    if not b.get("cuts") and "dur" in b and float(b["dur"]) > SONG_MAX:
                        errors.append(f"beat {i + 1}: a song may play its own audio for at most {SONG_MAX:.0f}s "
                                      f"(longer gets the video blocked on YouTube)")
                if b.get("growth") and not (research and any(f.get("id") == b["growth"] for f in research.get("figures", []))):
                    errors.append(f"beat {i + 1}: growth figure '{b['growth']}' is not in the research file")
                if not annotated and not (narrated(i - 1) and narrated(i + 1)):
                    (errors if rs.requires_research(story) else warnings).append(
                        f"beat {i + 1}: '{b['clip']}' isn't an official upload, so it needs narration right before "
                        f"and right after it (commentary around every third-party clip). Mark \"official\": true "
                        f"if it's the studio's, brand's or a trailer.")
            if lane and b.get("visual") == "clip":
                if b.get("say") or b.get("speak"):
                    warnings.append(f"beat {i + 1}: narration on a clip is dropped (clips play with their own sound): "
                                    f"'{(b.get('say') or '')[:50]}'")
                if "dur" in b and not (LANE_MIN <= float(b["dur"]) <= min(30.0 if b.get("cuts") else 15.0, float(b.get("max_dur", LANE_MAX)))):
                    errors.append(f"beat {i + 1}: a shot must be {LANE_MIN:.0f}-{LANE_MAX:.0f}s, this one is {b['dur']}s")
                if "start" in b and "dur" in b:
                    key = cdef["src"]
                    s0, s1 = float(b["start"]), float(b["start"]) + float(b["dur"])
                    for (j, a0, a1) in used.get(key, []):
                        if s0 < a1 and a0 < s1:
                            errors.append(f"beat {i + 1}: reuses footage from beat {j} ({os.path.basename(key)} "
                                          f"{a0:.1f}-{a1:.1f}s). Each shot is used once.")
                    used.setdefault(key, []).append((i + 1, s0, s1))
    for name, pdef in (story.get("photos") or {}).items():
        if not os.path.exists(os.path.join(HERE, pdef["src"])) and not pdef.get("url"):
            errors.append(f"photo '{name}': {pdef['src']} is missing and has no \"url\"")
        if not pdef.get("credit"):
            errors.append(f"photo '{name}' has no credit line")
    for name, pdef in (story.get("products") or {}).items():
        if not os.path.exists(os.path.join(HERE, pdef["src"])):
            errors.append(f"product photo '{name}': {pdef['src']} is missing")
    return errors, warnings


def write_checks(out_dir, story, report):
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, story["id"] + "_checks.json"), "w") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)


def fail(out_dir, story, report, title):
    report["pass"] = False
    write_checks(out_dir, story, report)
    lines = [f"RENDER BLOCKED ({title}):"] + [f"  - {e}" for e in report["errors"]]
    raise SystemExit("\n".join(lines))


# A commercial song (music video, single, ad song) plays with its own audio for at most this long per
# episode. Longer and YouTube's music claims can BLOCK the video worldwide (UMG blocked EP008 for 32s of
# "Desert Rose"); a few seconds only draws a revenue claim. Longer montages of a song's video run under
# the episode's own music after the first SONG_MONTAGE seconds.
SONG_MAX = 8.0
SONG_MONTAGE = 6.0


def build_montage(src, cuts, audio_from, out, song_secs=None):
    """Join several [start, end] stretches of src into one video whose sound is ONE continuous stretch of
    src's own audio (starting at audio_from), so music plays straight through while the picture cuts.
    Each stretch is cut on its own (seeking, so memory stays small), then joined."""
    metas = [(c_[2] if len(c_) > 2 and isinstance(c_[2], dict) else {}) for c_ in cuts]
    zooms = [m_.get("zoom") for m_, c_ in zip(metas, cuts) if float(c_[1]) > float(c_[0])]
    sw_, sh_ = [int(x) for x in subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", src],
        capture_output=True, text=True).stdout.strip().split(",")[:2]]
    holds = [float(m_.get("hold", 0)) for m_ in metas]
    pairs = [(float(c_[0]), float(c_[1]), h_) for c_, h_ in zip(cuts, holds) if float(c_[1]) > float(c_[0])]
    cuts = [(a, b_) for a, b_, _ in pairs]
    holds = [h_ for _, _, h_ in pairs]
    total = round(sum(b_ - a + h_ for (a, b_), h_ in zip(cuts, holds)), 3)
    tmp = out + ".parts"
    os.makedirs(tmp, exist_ok=True)
    names = []
    for i, (a, b_) in enumerate(cuts):
        part = os.path.join(tmp, f"p{i:02d}.mp4")
        hold_ = f",tpad=stop_mode=clone:stop_duration={holds[i]:.3f}" if holds[i] > 0 else ""
        if zooms[i]:   # [x, y, w] as fractions of the frame: punch in so the logo fills the picture
            zx, zy, zw = [float(v) for v in zooms[i]]
            hold_ = (f",crop=trunc(iw*{zw}/2)*2:trunc(ih*{zw}/2)*2:trunc(iw*{zx}):trunc(ih*{zy}),"
                     f"scale={sw_}:{sh_}:flags=lanczos") + hold_
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{a:.3f}", "-t", f"{b_ - a:.3f}", "-i", src,
                        "-an", "-vf", f"fps=30{hold_},format=yuv420p", "-c:v", "libx264", "-crf", "14", "-preset", "veryfast", part],
                       check=True)
        names.append(part)
    lst = os.path.join(tmp, "list.txt")
    with open(lst, "w") as f:
        f.write("".join(f"file '{n}'\n" for n in names))
    vid = os.path.join(tmp, "video.mp4")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", vid], check=True)
    af = []
    if song_secs is not None and song_secs <= 0.05:   # no song at all here: silent track, the score plays under it
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", vid, "-f", "lavfi", "-t", f"{total:.3f}",
                        "-i", "anullsrc=r=48000:cl=stereo", "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                        "-c:a", "aac", "-b:a", "128k", "-shortest", out], check=True)
        shutil.rmtree(tmp, ignore_errors=True)
        return out, total
    if song_secs is not None and song_secs < total:
        fo = 0.6
        af = ["-af", f"afade=t=out:st={max(0.0, song_secs - fo):.3f}:d={fo},apad=whole_dur={total:.3f}",
              "-t", f"{total:.3f}"]
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", vid, "-ss", f"{audio_from:.3f}",
                    "-t", f"{(song_secs if song_secs is not None and song_secs < total else total):.3f}", "-i", src,
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy", *af, "-c:a", "aac", "-b:a", "192k",
                    out], check=True)
    shutil.rmtree(tmp, ignore_errors=True)
    return out, total


def clip_audio(src, start, dur):
    """The shot's own sound, 48 kHz mono, with 25 ms fades so cuts don't click."""
    pcm = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", str(start), "-t", str(dur), "-i", src, "-vn",
                          "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True).stdout
    a = np.frombuffer(pcm, dtype=np.float32).astype(np.float64)
    if len(a) == 0:
        return None
    f = min(len(a) // 4, int(0.025 * SR))
    a[:f] *= np.linspace(0, 1, f)
    a[-f:] *= np.linspace(1, 0, f)
    return a


def has_audio(src):
    return bool(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                                "-of", "csv=p=0", src], capture_output=True, text=True).stdout.strip())


def source_len(src):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", src],
                       capture_output=True, text=True).stdout.strip()
    return float(r or 0)


def layout_issues(ctx, timeline):
    """Render each scene at two settle points; anything touching the left/right
    edge of the frame is cropped on phones and fails the render."""
    issues = []
    band = 14
    for k, seg in enumerate(timeline):
        b = seg["b"]
        for frac in (0.55, 0.95):
            lt = min(seg["dur"] - 0.05, max(1.2, seg["dur"] * frac))
            layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            ctx.canvas, ctx.k = layer, k
            VISUALS[b["visual"]](ctx, b, lt, seg["dur"])
            overlays(ctx, b, lt, seg["dur"])
            a = np.asarray(layer.split()[3])[60:H - 60]
            if (a[:, :band] > 150).any() or (a[:, -band:] > 150).any():
                side = "left" if (a[:, :band] > 150).any() else "right"
                issues.append(f"scene {k + 1} ({b['visual']}): content runs off the {side} edge")
                break
    return issues


# ---------------------------------------------------------------- main
def add_cold_open(story):
    """Rule for every clips-only episode: the first 3 seconds are the strongest moment of the strongest
    clip, in full motion with its own sound, with the headline number on screen. Never a narrated or
    static card first. The story may name the clip / number in "hook"; otherwise the first clip and
    the first big number are used."""
    beats = story.get("beats") or []
    if not story.get("clips_only") or story.get("no_cold_open") or not beats or beats[0].get("cold_open"):
        return
    clips_ = [b for b in beats if b.get("visual") == "clip" and b.get("clip")]
    if not clips_:
        return
    hk = story.get("hook") or {}
    src_b = next((b for b in clips_ if b["clip"] == hk.get("clip")), None)
    if src_b is None:   # the hook may use a clip that otherwise only runs behind narration
        src_b = {"clip": hk["clip"]} if hk.get("clip") in (story.get("clips") or {}) else clips_[0]
    money = next((b for b in beats if b.get("visual") == "money" and b.get("big")), None) or {}
    big = hk.get("big") or money.get("big")
    if not big:
        return
    cold = {"visual": "clip", "clip": src_b["clip"], "cold_open": True, "big": big,
            "sub": hk.get("sub", money.get("sub", "")),
            "secs": max(2.0, min(6.0, float(hk.get("secs", COLD_OPEN_SEC)))),
            "steps": hk.get("steps") or []}   # several headline numbers, one after another
    for key in ("moment", "find", "find_pad_before", "find_pad_after", "find_fallback", "cuts",
                "cuts_audio_from", "song_secs", "moment_rank", "start"):
        if key in src_b:
            cold[key] = json.loads(json.dumps(src_b[key]))
    if hk.get("moment"):
        cold["moment"] = hk["moment"]
        cold.pop("find", None)
    if "start" in hk:   # the hook may show its own moment of the clip
        cold["start"] = float(hk["start"])
        cold["dur"] = cold["secs"]
        for k_ in ("moment", "find", "cuts"):
            cold.pop(k_, None)
    beats.insert(0, cold)


COLD_OPEN_SEC = 3.0


def build(story_path, out_dir, preview=False, check_only=False):
    story = json.load(open(story_path))
    add_cold_open(story)
    research = rs.load_research(story_path, story)
    hard = rs.requires_research(story)
    look = LOOKS[story.get("look", "amber")]
    global VIOLET
    VIOLET = look.get("edge", (123, 97, 255))   # plate and bar edges follow the look (teal for "webtronaut")
    for _c in story.get("clips", {}).values():
        if _c.get("gamma") and _c.get("src"):
            CLIP_GAMMA[os.path.basename(_c["src"])] = float(_c["gamma"])
    beats = story["beats"]
    os.makedirs(out_dir, exist_ok=True)
    work = os.path.join(HERE, ".work", story["id"])   # scratch frames never ship in the artifact
    os.makedirs(work, exist_ok=True)
    lane = lane_on(story)

    # ---- 1. gates that need nothing rendered
    errors, warnings = static_checks(story, research)
    report = {"id": story["id"], "research": os.path.relpath(research["_path"], HERE) if research else None,
              "errors": errors, "warnings": warnings, "pass": not errors}
    if errors:
        fail(out_dir, story, report, "fact / visual / asset checks")
    print("checks: research + facts + visuals OK" + (f" ({len(warnings)} warnings)" if warnings else ""), flush=True)

    # ---- 2. assets: photos and documents (fetched on the server when the story gives a URL)
    for name, pdef in (story.get("photos") or {}).items():
        pdef["_path"] = fetch_source(pdef)

    # Muse drops scene clips as clips/<episode>/<slot>.mp4; when present they replace the graphic
    for b in beats:
        slot = b.get("clip_slot")
        if slot:
            p_ = os.path.join(HERE, "clips", ep_dir(story), slot + ".mp4")
            if not os.path.exists(p_) and b.get("slot_url"):
                fetch_source({"src": os.path.relpath(p_, HERE), "url": b["slot_url"], "section": b.get("slot_section")})
            if os.path.exists(p_):
                story.setdefault("clips", {})[slot] = {"src": os.path.relpath(p_, HERE), "crop": full_frame_crop(p_),
                                                       "credit": (story.get("clips", {}).get("promo") or {}).get("credit", "")}
                b.update({"visual": "clip", "clip": slot, "start": b.get("slot_start", 0.0),
                          "dur": b.get("slot_dur", 4.0), "headline": b.get("big", [])})
    if hard:
        vg = rs.visual_gate(story)
        missing = [f"beat {i + 1}: clip slot '{b['clip_slot']}' has no file" for i, b in enumerate(beats)
                   if b.get("clip_slot") and not b.get("clip")]
        if vg or missing:
            report["errors"] += vg + missing
            fail(out_dir, story, report, "visual gate")

    # ---- 3. clips: fetch, find the line, cut the shot, keep its own sound
    clip_prev_dir = os.path.join(out_dir, story["id"] + "_clips")
    os.makedirs(clip_prev_dir, exist_ok=True)
    clip_rows, shots = [], {}
    # find every clip on the server by itself (repo -> pinned -> direct link -> archive.org copy of the
    # YouTube video -> archive searches), checked by hearing the scene's line in it
    pins = clipfind.load_pins(HERE, ep_dir(story))
    clip_recs = {}
    # links Muse pasted on the episode's admin card (Google Drive, Dropbox, any direct link)
    qpath = os.path.join(HERE, "queue", f"{story['id']}.json")
    try:
        qfile = json.load(open(qpath))
    except FileNotFoundError:
        qfile = {}
    except ValueError:
        # a half-finished git merge can leave the card file unreadable: use the last committed copy instead
        # of silently forgetting every pasted link
        try:
            raw = subprocess.run(["git", "show", f"HEAD:queue/{story['id']}.json"], cwd=HERE,
                                 capture_output=True, text=True, check=True).stdout
            qfile = json.loads(raw)
            report["warnings"].append("the episode card file was mid-merge; used its last saved copy for the clip links")
        except Exception:
            report["errors"].append("the episode card file (queue) is unreadable, so the pasted clip links couldn't be "
                                    "read. This is an engine problem, not the clips.")
            qfile = {}
    for need in qfile.get("clips_needed") or []:
        if need.get("file_url"):
            for cdef in story.get("clips", {}).values():
                if cdef.get("src") == need.get("save_as") and not os.path.exists(os.path.join(HERE, cdef["src"])):
                    cdef["url"] = need["file_url"]

    def _verify(path, line):   # a search hit counts only when the line is clearly heard (80%+)
        try:
            return locate_line(path, line)[3] >= VERIFY_MATCH
        except SystemExit:
            return False
    for name in dict.fromkeys(b["clip"] for b in beats if b.get("clip")):
        cdef = story["clips"][name]
        lines = [b["find"] for b in beats if b.get("clip") == name and b.get("find") and "start" not in b]
        try:
            rec_ = clipfind.resolve(HERE, name, cdef, lines, pins, _verify, log=lambda m: print(m, flush=True))
            cand_ = rec_.pop("_cand", None)
            if cand_:   # reuse the transcript made while checking the candidate (no second listen)
                tdir = os.path.join(HERE, ".work", "transcripts")
                key = lambda p_: re.sub(r"[^a-zA-Z0-9]+", "_", os.path.relpath(p_, HERE)) + ".small.json"  # noqa: E731
                if os.path.exists(os.path.join(tdir, key(cand_))):
                    shutil.copyfile(os.path.join(tdir, key(cand_)), os.path.join(tdir, key(os.path.join(HERE, cdef["src"]))))
            clip_recs[name] = rec_
        except clipfind.NotFound as e:
            if cdef.get("youtube"):   # the usual case: Muse hasn't saved this one yet
                report["errors"].append(f"video for {cdef.get('brand') or name} isn't saved yet: save "
                                        f"{cdef['youtube']} and paste its link on the episode's card "
                                        f"(or commit it as {cdef['src']}).")
            else:
                report["errors"].append(f"clip '{name}' couldn't be found anywhere the server may download from. "
                                        f"Tried: {'; '.join(e.tried) or 'nothing'}. Swap the scene, or add a direct "
                                        f"link or better \"search\" words.")
        except Exception as e:  # noqa: BLE001
            report["errors"].append(f"clip '{name}': fetching failed ({e})")
    if report["errors"]:
        fail(out_dir, story, report, "clips")
    for k, b in enumerate(beats):
        if not b.get("clip"):
            continue
        if lane and b.get("visual") != "clip" and (b.get("say") or b.get("speak")) and not story.get("voice_over_footage"):
            # house rule: the voice never plays over film footage. Real clips play alone, with their own sound;
            # the narrated card goes over the product photo, or the plain background when there is none.
            ck = b.pop("clip")
            for key_ in ("after_shot", "moment", "moment_rank", "optional", "start", "dur"):
                b.pop(key_, None)
            if "backdrop" not in b and ck in (story.get("photos") or {}):
                b["backdrop"] = {"photo": ck, "dim": 0.40, "blur": 0}
            continue
        cdef = story["clips"][b["clip"]]
        src = fetch_source(cdef)
        if b.get("cuts"):
            # a montage of several shots from one source (e.g. every angle of the car in a music video), cut to
            # one continuous stretch of the source's own sound so the song never jumps
            try:
                song_s = min(SONG_MONTAGE, float(b.get("song_secs", SONG_MONTAGE))) if cdef.get("song") else None
                src, total_c = build_montage(src, b["cuts"], float(b.get("cuts_audio_from", b["cuts"][0][0])),
                                             os.path.join(work, f"montage_{k:02d}.mp4"), song_secs=song_s)
                b["start"], b["dur"] = 0.0, total_c
                labs_, at_ = [], 0.0
                for c_ in b["cuts"]:
                    meta_ = c_[2] if len(c_) > 2 and isinstance(c_[2], dict) else {}
                    labs_.append((round(at_, 3), {k_: v_ for k_, v_ in meta_.items() if k_ != "hold"}))
                    at_ += float(c_[1]) - float(c_[0]) + float(meta_.get("hold", 0))
                if any(l_ for _, l_ in labs_):
                    b["_cut_labels"] = labs_   # each shot of the montage names its own brand
                if song_s is not None and song_s < total_c:
                    b["_music_from"] = song_s   # the episode's own music takes over from here
            except subprocess.CalledProcessError:
                report["errors"].append(f"scene {k + 1}: couldn't build the montage from {os.path.basename(src)}")
                continue
        crop = cdef.get("crop")   # no crop given -> the picture minus any black bars (worked out below)
        shot = lane and b.get("visual") == "clip"   # a real shot with its own sound (other beats: footage behind text)
        if b.get("moment") and "start" not in b:      # the AI watches the saved video and picks the product shot
            ms = find_moments(src, b["moment"], cdef.get("brand", ""))
            if ms is None:
                report["errors"].append(
                    f"scene {k + 1}: Google's free AI was busy or out of today's free quota while looking for "
                    f"{b['moment'][:60]} in {os.path.basename(src)}. Nothing is wrong with the video: press "
                    f"\"Try render again\" later (the free quota resets at midnight Pacific).")
                continue
            taken = [(a0, a1) for (_, a0, a1) in shots.get(cdef["src"], [])]
            rank = int(b.get("moment_rank", 1)) - 1
            total_v = source_len(src) or 0
            # only sightings that are inside the saved video (it may have been trimmed since the AI watched it)
            ms = [m for m in ms if not total_v or m["start"] + LANE_MIN <= total_v]
            free = [m for m in ms if all(m["end"] <= a0 or m["start"] >= a1 for a0, a1 in taken)]
            cands = free or ms
            if shot and cands:
                # a real clip must play with its own sound: skip sightings where the video is silent
                order = cands[min(rank, len(cands) - 1):] + cands[:min(rank, len(cands) - 1)]
                def _loud(m):
                    d0 = max(LANE_MIN, min(LANE_MAX, m["end"] - m["start"]))
                    if total_v:
                        d0 = min(d0, total_v - m["start"])
                    try:
                        a_ = clip_audio(src, m["start"], d0)
                        return float(np.sqrt(np.mean(a_ ** 2))) >= 1e-3
                    except Exception:
                        return True
                loud = [m for m in order if _loud(m)]
                if order and not loud:
                    report["warnings"].append(f"scene {k + 1}: every sighting in {os.path.basename(src)} is silent")
                pick = (loud or order)[0]
            else:
                pick = cands[min(rank, len(cands) - 1)] if cands else None
            if not pick:
                if story.get("clips_only") and b.get("brand_name"):
                    # in a clips-only episode the clip IS the role: dropping it would leave counts like
                    # "1 OF 11" wrong, so stop and say which link to replace
                    report["errors"].append(
                        f"scene {k + 1}: {b['brand_name']}: the saved video never shows {b['moment'][:80]}. "
                        f"Replace the {b['brand_name']} link on the card with a clip where it's clearly on screen.")
                    continue
                if b.get("optional"):   # the brand keeps its card; only this shot is dropped
                    report["warnings"].append(f"scene {k + 1}: {b['moment']} not seen in {os.path.basename(src)}; "
                                              f"shot dropped")
                    b["_skip"] = True
                    continue
                report["errors"].append(f"scene {k + 1}: couldn't find {b['moment']} on screen in "
                                        f"{os.path.basename(src)}. Check it's the right video.")
                continue
            b["start"], b["dur"] = pick["start"], max(LANE_MIN, min(LANE_MAX, pick["end"] - pick["start"]))
            b["_found"] = {"moment": b["moment"], "what": pick.get("what", ""), "start": pick["start"]}
        if b.get("after_shot") and "start" not in b:   # footage that continues right after the brand's shot
            prev = next((x for x in reversed(beats[:k]) if x.get("clip") == b["clip"] and x.get("_lane")), None)
            if b["clip"] in (story.get("photos") or {}):
                # the voice line plays over a clear photo of the product: a film frame cropped to the tall screen
                # can cut the product out (the champagne bucket sits at the edge of the shot)
                ck = b.pop("clip")
                b.pop("after_shot", None)
                b["backdrop"] = {"photo": ck, "dim": 0.40, "blur": 0}
                continue
            if prev:   # the card plays over the SAME product shot the voice is talking about, never other footage
                b["start"], b["dur"] = round(prev["start"], 2), 10.0
                total_ = source_len(src)
                if total_ and b["start"] + b["dur"] > total_:
                    b["start"] = round(max(0.0, total_ - b["dur"] - 0.1), 2)
            else:      # no product shot was found: no film footage at all (it could show anything)
                ck = b.pop("clip")
                b.pop("after_shot", None)
                if ck in (story.get("photos") or {}):
                    b["backdrop"] = {"photo": ck, "dim": 0.45, "blur": 4}
                report["warnings"].append(f"scene {k + 1}: no shot of {b.get('brand_name', ck)} was found, so its "
                                          f"card shows {'its product photo' if 'backdrop' in b else 'the plain background'}"
                                          f" instead of film footage")
                continue
        if b.get("find") and "start" not in b:
            try:
                st, du, heard, r = locate_line(src, b["find"], b.get("find_model", "small"),
                                               pad_before=float(b.get("find_pad_before", 0.25)),
                                               pad_after=float(b.get("find_pad_after", 0.4)))
            except SystemExit as e:
                fb = b.get("find_fallback")
                if not fb:
                    raise
                # the scene file is the right scene; play its set window instead of stopping the render
                st, du, heard, r = float(fb.get("start", 0)), float(fb.get("dur", 8)), "", 0.0
                report.setdefault("warnings", []).append(f"{b.get('clip')}: {e}; played {st:.0f}s-{st+du:.0f}s of the scene instead")
            b["start"], b["dur"] = st, b.get("dur", du)
            b["_found"] = {"line": b["find"], "heard": heard, "match": round(r, 2), "start": st, "dur": du}
        start, dur = float(b.get("start", 0.0)), float(b.get("dur", 4.0))
        if shot:
            b["_lane"] = True
            if not has_audio(src):
                report["errors"].append(f"scene {k + 1}: {cdef['src']} has no sound. Clips play with their own "
                                        f"audio, so keep the audio when saving the source.")
                continue
            total_len = source_len(src)
            if dur < LANE_MIN:   # widen around the line, inside the source, to the 4 s minimum
                extra = LANE_MIN - dur
                start = max(0.0, start - min(0.3, extra * 0.15))   # mostly after the line: start on it
                dur = LANE_MIN
            cap_ = min(30.0 if b.get("cuts") else 15.0, float(b.get("max_dur", LANE_MAX)))   # dialogue or a montage may run longer
            if cdef.get("song") and not b.get("cuts"):
                cap_ = min(cap_, SONG_MAX)   # a song's own audio stays short (see SONG_MAX)
            if b.get("cold_open"):
                cap_ = float(b.get("secs", COLD_OPEN_SEC))
            if cdef.get("song") and not b.get("cuts"):   # the cold open's seconds of a song count toward that song's limit
                used_ = sum(d_ for (src_, d_) in story.get("_song_used", []) if src_ == cdef["src"])
                cap_ = min(cap_, max(LANE_MIN if not used_ else 2.0, SONG_MAX - used_))
            if dur > cap_:
                report["warnings"].append(f"scene {k + 1}: shot cut to {cap_:.0f}s (was {dur:.1f}s)")
                dur = cap_
            if start + dur > total_len:   # never freeze or loop: the source decides the end
                start = max(0.0, total_len - dur)
            if cdef.get("song"):   # a montage only uses its song_secs of the song; the score plays the rest
                story.setdefault("_song_used", []).append(
                    (cdef["src"], min(dur, float(b.get("song_secs", SONG_MONTAGE))) if b.get("cuts") else dur))
            for (j, a0, a1) in shots.get(cdef["src"], []):
                if b.get("cold_open") or (beats[j - 1].get("cold_open") if 0 < j <= len(beats) else False):
                    continue   # the cold open is a teaser of a moment the episode shows again
                if start < a1 - 0.05 and a0 < start + dur - 0.05:
                    report["errors"].append(f"scene {k + 1} reuses footage from scene {j} "
                                            f"({os.path.basename(cdef['src'])} {a0:.1f}-{a1:.1f}s). Each shot is used once.")
            shots.setdefault(cdef["src"], []).append((k + 1, start, start + dur))
        b["start"], b["dur"] = round(start, 2), round(dur, 2)
        if not crop:
            crop = content_crop(src, start, dur)
        if shot:   # quality floor: picture height after removing black bars
            floor = int(story.get("min_clip_height") or cdef.get("min_height") or 320)
            if crop[3] < floor:
                report["errors"].append(f"scene {k + 1}: {os.path.basename(cdef['src'])} is too low quality "
                                        f"({crop[2]}x{crop[3]} picture, needs at least {floor} lines). Find a better copy.")
        d_ = os.path.join(work, f"clip_{k:02d}")
        if os.path.isdir(d_):
            for f_ in os.listdir(d_):
                os.remove(os.path.join(d_, f_))
        b["_dir"] = d_
        if not shot:   # footage behind a card never runs past the end of its video
            total_ = source_len(src)
            if total_ and start + dur > total_ - 0.1:
                start = max(0.0, total_ - dur - 0.1)
                dur = min(dur, max(1.0, total_ - start - 0.1))
                b["start"], b["dur"] = round(start, 2), round(dur, 2)
        try:
            b["_n"] = extract_clip(src, start, dur, crop, d_, behind_text=not shot,
                                   focus=None if shot else b.get("focus"), sharp=bool(b.get("sharp")),
                                   tall=bool(shot and story.get("big_clips")))
            if shot and story.get("big_clips"):
                b["_square"] = True   # the real clip fills a big square panel instead of a thin strip
        except subprocess.CalledProcessError:
            report["errors"].append(f"scene {k + 1}: couldn't cut {dur:.1f}s at {start:.1f}s from "
                                    f"{os.path.basename(cdef['src'])} (the video may be shorter or damaged). "
                                    f"Re-save that video and paste its link again.")
            b["_skip"] = True
            continue
        if not b["_n"]:
            report["errors"].append(f"scene {k + 1}: no frames came out of {os.path.basename(cdef['src'])} at "
                                    f"{start:.1f}s. Re-save that video and paste its link again.")
            b["_skip"] = True
            continue
        b["_credit"] = cdef.get("credit", "")
        b["_src"] = src
        if shot:
            b["_cdur"] = b["_n"] / FPS     # the beat lasts exactly as long as the shot: no loop, stretch or freeze
            if b["_cdur"] < (float(b.get("secs", COLD_OPEN_SEC)) if b.get("cold_open") else LANE_MIN) - 0.1:
                report["errors"].append(f"scene {k + 1}: only {b['_cdur']:.1f}s of footage (needs {LANE_MIN:.0f}-{LANE_MAX:.0f}s)")
            b["_audio"] = clip_audio(src, start, b["_cdur"])
            score_only_ = b.get("cuts") and b.get("_music_from") is not None and b["_music_from"] <= 0.05
            if not score_only_ and float(np.sqrt(np.mean(b["_audio"] ** 2))) < 1e-3:
                report["errors"].append(f"scene {k + 1}: the shot from {cdef['src']} is silent at "
                                        f"{start:.1f}-{start + b['_cdur']:.1f}s. Clips must play with their own sound.")
        picks = []
        for tag, idx in (("first", 1), ("mid", max(1, b["_n"] // 2)), ("last", b["_n"])):
            im = Image.open(os.path.join(d_, f"f_{idx:04d}.jpg")).convert("RGB")
            im.save(os.path.join(clip_prev_dir, f"{k:02d}_{b['clip']}_{tag}.jpg"), quality=88)
            picks.append(im)
        clip_rows.append((k, b, picks))
    beats[:] = [b for b in beats if not b.get("_skip")]   # shots the AI couldn't confirm are left out
    if report["errors"]:
        fail(out_dir, story, report, "clip lane")
    # the clip log: brand, scene, source, in/out seconds used, sound confirmed (kept in the episode folder)
    clip_shots = []
    for k, b in enumerate(beats):
        if b.get("clip") and b.get("_dir"):
            cdef = story["clips"][b["clip"]]
            a_ = b.get("_audio")
            used = b.get("_cdur", b["dur"])
            clip_shots.append({"scene": k + 1, "clip": b["clip"], "brand": cdef.get("brand", ""),
                               "what": cdef.get("scene") or b.get("find") or "",
                               "source": (clip_recs.get(b["clip"]) or {}).get("page")
                               or (clip_recs.get(b["clip"]) or {}).get("download_url") or cdef.get("url") or cdef["src"],
                               "in": b["start"], "out": round(b["start"] + used, 2), "seconds_used": round(used, 2),
                               "audio_confirmed": bool(a_ is not None and float(np.sqrt(np.mean(a_ ** 2))) >= 1e-3)})
    report["clip_log"] = {"clips": list(clip_recs.values()), "shots": clip_shots}
    if clip_recs:
        clipfind.write_log(HERE, ep_dir(story), story["id"], list(clip_recs.values()), clip_shots)
    if clip_rows:
        tw, th = 360, 203
        sheet = Image.new("RGB", (tw * 3 + 40, len(clip_rows) * (th + 54) + 20), (18, 18, 22))
        dsh = ImageDraw.Draw(sheet)
        for r_, (k, b, picks) in enumerate(clip_rows):
            y0 = 20 + r_ * (th + 54)
            what = b.get("find") or b.get("what") or b.get("say") or ""
            label = f"scene {k + 1} · {b['clip']} · {b['start']}s +{b['dur']}s · \"{what[:48]}\""
            dsh.text((12, y0), label, font=font("mono", 18), fill=(255, 200, 90))
            for i_, (tag, im) in enumerate(zip(("first", "mid", "last"), picks)):
                th_im = im.copy()
                th_im.thumbnail((tw, th))
                sheet.paste(th_im, (10 + i_ * (tw + 10), y0 + 26))
                dsh.text((14 + i_ * (tw + 10), y0 + 28), tag, font=font("mono", 16), fill=(255, 255, 255))
        sheet.save(os.path.join(out_dir, story["id"] + "_clips.jpg"), quality=85)

    # ---- 4. voice (narrated beats only), with real pauses
    print("voice...", flush=True)
    vclips = None
    if story.get("tts", "natural") == "natural":   # Google's natural voice when the key is there
        vclips = natural_voice_beats(beats, story.get("narrator", "Charon"))
        report["voice"] = f"natural ({story.get('narrator', 'Charon')})" if vclips else "built-in"
    if vclips is None:
        vclips = tts_beats(beats, story.get("voice", "am_michael"), story.get("speed", 1.0))

    # ---- 5. timeline: narration and clips take turns, nothing overlaps
    loop = bool(story.get("loop"))
    t = 0.05 if loop else 0.35
    timeline = []
    for b, cl in zip(beats, vclips):
        prev_lane = bool(timeline and timeline[-1]["b"].get("_lane"))
        if b.get("_lane"):
            st = t if timeline else 0.0
            timeline.append({"b": b, "start": st, "vstart": st, "vdur": 0.0, "dur": b["_cdur"]})
            t = st + b["_cdur"]
            continue
        vd = len(cl) / SR
        is_end = b["visual"] == "endcard"
        pause = b.get("pause_after", BEAT_PAUSE)
        bdur = vd + pause + ((0.08 - pause) if (loop and is_end) else (2.6 if is_end else 0))
        if not timeline:
            bstart = 0.0                      # first scene owns frame 0
        elif prev_lane:
            bstart, t = t, t + 0.25           # after a clip: picture cuts in, voice follows a breath later
        else:
            bstart = t - 0.18                 # picture leads the voice a touch
        timeline.append({"b": b, "start": bstart, "vstart": t, "vdur": vd, "dur": bdur + (t - bstart)})
        t += bdur
    total = t + (0.0 if loop else 0.2)
    timeline[-1]["dur"] += 1.0
    for a_, b_ in zip(timeline, timeline[1:]):   # no gaps or overlaps between scenes
        a_["dur"] = max(a_["dur"], b_["start"] - a_["start"])

    warn = report["warnings"]
    tmin, tmax = story.get("target_sec") or [30, 40]   # the format: 30-40 s unless the story sets its own
    report["length"] = {"sec": round(total, 1), "target": [tmin, tmax]}
    if not (tmin <= total <= tmax + 0.5):
        msg = (f"length {total:.1f}s is outside the episode's {tmin}-{tmax}s target: "
               + ("cut beats or shorten lines" if total > tmax else "it's too short, add a beat"))
        if lane:
            report["errors"].append(msg)
        else:
            warn.append(msg)
    if timeline[0]["vdur"] > 3.6: warn.append("hook line > 3.5s: shorten the first sentence")
    for seg in timeline:
        if not seg["b"].get("_lane") and seg["vdur"] > 4.8:
            warn.append(f"scene '{seg['b'].get('say', '')[:30]}...' runs {seg['vdur']:.1f}s: split it (change visuals every 2-4s)")
    if not any(b.get("prompt") for b in beats): warn.append("no comment prompt on screen")
    if not loop: warn.append("no loop ending")
    n_clips = sum(1 for b in beats if b.get("clip"))
    if n_clips < 2: warn.append(f"only {n_clips} real clip(s): use at least 2, one showing the product")
    if not story.get("products"): warn.append("no real product photo (assets/<ep>/product-*.png)")
    for w_ in warn: print("CHECK:", w_, flush=True)
    print(f"length {total:.1f}s", flush=True)

    # ---- 6. picture context + layout gate (nothing may run off the frame)
    bd = Backdrop(look)
    ctx = Ctx(look, bd)
    ctx.story, ctx.research, ctx.k = story, research, 0
    ctx.figures = rs.figures(research)
    ctx.motif = motifs.resolve(story, research, HERE)
    report["motif"] = {"shape": ctx.motif["shape"], "colors": [list(c) for c in ctx.motif["colors"]]}
    report["scenes"] = [{"beat": beats.index(seg["b"]) if seg["b"] in beats else k, "visual": seg["b"].get("visual"),
                         "start": round(seg["start"], 2), "dur": round(seg["dur"], 2),
                         "clip_lane": bool(seg["b"].get("_lane"))} for k, seg in enumerate(timeline)]
    issues = layout_issues(ctx, timeline)
    if issues:
        (report["errors"] if hard else warn).extend(issues)
        if hard:
            fail(out_dir, story, report, "layout")
    if report["errors"]:
        fail(out_dir, story, report, "length")
    if check_only:
        report["pass"] = True
        report["duration_sec"] = round(total, 1)
        write_checks(out_dir, story, report)
        return report

    # ---- 7. audio: voice, the clips' own sound, sparse music, effects
    voice = np.zeros(int(total * SR) + SR)
    for seg, cl in zip(timeline, vclips):
        if cl is not None:
            add(voice, cl, seg["vstart"])
    vraw, vpro = os.path.join(work, "voice_raw.wav"), os.path.join(work, "voice_fx.wav")
    sf.write(vraw, (voice / (np.max(np.abs(voice)) + 1e-9) * 0.8).astype(np.float32), SR)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", vraw, "-af",
                    "highpass=f=75,equalizer=f=140:t=q:w=1.2:g=3.5,equalizer=f=320:t=q:w=1:g=-2,"
                    "equalizer=f=4200:t=q:w=1.4:g=2.5,acompressor=threshold=-20dB:ratio=3.5:attack=4:release=90:makeup=3,"
                    "aecho=0.85:0.4:38:0.06", "-ar", str(SR), "-ac", "1", vpro], check=True)
    voice = sf.read(vpro, dtype="float32")[0].astype(np.float64)
    voice = np.pad(voice, (0, max(0, int(total * SR) + SR - len(voice))))[: int(total * SR) + SR]
    act = np.abs(voice) > 0.02
    v_rms = float(np.sqrt(np.mean(voice[act] ** 2))) if act.any() else 0.2
    lane_track = np.zeros(len(voice))
    lane_mask = np.zeros(len(voice), bool)
    # house rule: during a clip the narrator is fully muted (the clip plays with its own sound)
    clip_mask = np.zeros(len(voice))
    for seg in timeline:
        if seg["b"].get("_lane"):
            clip_mask[int(seg["start"] * SR):int((seg["start"] + seg["dur"]) * SR)] = 1.0
    ramp = int(0.04 * SR)
    clip_mask = np.convolve(clip_mask, np.ones(ramp) / ramp, mode="same")
    voice_overlap = float(np.sum(np.abs(voice) * clip_mask > 0.02)) / SR
    if voice_overlap > 0.25:
        report["warnings"].append(f"narration ran {voice_overlap:.1f}s into clips; muted there")
    voice = voice * (1.0 - np.clip(clip_mask, 0, 1))
    for seg in timeline:
        a = seg["b"].get("_audio")
        if a is None:
            continue
        c_act = np.abs(a) > 0.01
        c_rms = float(np.sqrt(np.mean(a[c_act] ** 2))) if c_act.any() else 0.0
        g = clamp(v_rms / c_rms * 0.95, 0.3, 6.0) if c_rms > 1e-4 else 1.0   # match the narrator's loudness
        add(lane_track, a, seg["start"], g)
        mf = seg["b"].get("_music_from")
        own_ = seg["dur"] if mf is None else (0.0 if mf <= 0.05 else max(0.5, mf - 0.6))   # 0: a score-only montage
        s0, e0 = int(seg["start"] * SR), int((seg["start"] + own_) * SR)
        lane_mask[max(0, s0):e0] = True
    music = synth_score(total + 1)
    music = np.pad(music, (0, max(0, len(voice) - len(music))))[: len(voice)]
    env = np.full(len(voice), 0.17)                    # between lines: low
    for seg in timeline:
        if seg["vdur"] > 0:
            s0 = int((seg["vstart"] - 0.15) * SR)
            e0 = int((seg["vstart"] + seg["vdur"] + 0.1) * SR)
            env[max(0, s0):e0] = 0.06                  # under the voice: barely there
    env[lane_mask] = 0.0                               # under a clip: nothing
    # stretches of silence: the scene right after a clip lets the clip land, and the music
    # sits out every other narrated scene, so it never runs wall-to-wall
    k_n = 0
    for k_, seg in enumerate(timeline):
        if seg["b"].get("_lane"):
            continue
        after_clip = k_ > 0 and timeline[k_ - 1]["b"].get("_lane")
        if (after_clip or k_n % 2 == 1) and seg is not timeline[-1]:
            env[int(seg["start"] * SR):int((seg["start"] + seg["dur"]) * SR)] = 0.0
        k_n += 1
    end_seg = timeline[-1]
    if not loop:
        env[int((end_seg["vstart"] + end_seg["vdur"] + 0.2) * SR):] = 0.26
    for seg in timeline:   # a song montage's tail runs under the episode's own music, no voice
        mf = seg["b"].get("_music_from")
        if mf is not None:
            a0_, a1_ = int((seg["start"] + max(0.0, mf - 0.6)) * SR), int((seg["start"] + seg["dur"]) * SR)
            # the score breathes between phrases; with nothing else playing, layer it with itself half a
            # phrase later so the montage never drops to dead air
            shifted = np.roll(music, -int(3.25 * SR))
            music[a0_:a1_] = 0.62 * music[a0_:a1_] + 0.62 * shifted[a0_:a1_]
            env[a0_:a1_] = 0.26
    env = np.convolve(env, np.ones(int(0.12 * SR)) / int(0.12 * SR), mode="same")
    env[lane_mask] = 0.0
    report["music_share"] = round(float(np.mean(env[: int(total * SR)] > 0.01)), 2)
    if report["music_share"] > 0.6:
        report["warnings"].append(f"music plays under {report['music_share']:.0%} of the episode (keep it under 60%)")
    fade = np.ones(len(voice))
    fl = int((0.03 if loop else 1.2) * SR)
    fade[int(total * SR) - fl:int(total * SR)] = np.linspace(1, 0, fl)
    fade[int(total * SR):] = 0
    sfx = np.zeros(len(voice))
    kinds = {"impact": (sfx_impact(), 0.7), "impact_soft": (sfx_impact(), 0.35),
             "whoosh": (sfx_whoosh(), 0.6), "riser": (sfx_riser(), 0.6),
             "riser_short": (sfx_riser(0.9), 0.45), "tick": (sfx_tick(), 0.8)}
    for seg in timeline:
        if seg["b"].get("_lane"):
            continue                                    # clips keep their own sound only
        for off, kind in ([] if seg is timeline[0] else SFX_AT.get(seg["b"]["visual"], [])):  # never mask the hook word
            clip_, g = kinds[kind]
            add(sfx, clip_, max(0, seg["start"] + off), g)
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
    sfx[lane_mask] = 0.0
    mix = voice * 1.0 + lane_track + music * env * fade + sfx * fade
    mix = mix / (np.max(np.abs(mix)) + 1e-9) * 0.89
    stereo = np.stack([mix, mix], 1).astype(np.float32)
    raw_wav = os.path.join(work, "mix.wav")
    sf.write(raw_wav, stereo, SR)

    # ---- 8. captions: narration timed to the real voice; clips subtitled with their own dialogue
    print("timing captions to the voice...", flush=True)
    cap_chunks = []
    for seg, cl in zip(timeline, vclips):
        b = seg["b"]
        if cl is not None:
            text = b.get("caption_text", b["say"])
            wt = align_words(cl, text, seg["vstart"]) if not preview else word_times(text, seg["vstart"], seg["vdur"])
            cap_chunks += caption_chunks(wt)
        elif (b.get("_lane") and b.get("_audio") is not None and b.get("subtitles", True) and not preview
              and not (story.get("clips") or {}).get(b.get("clip"), {}).get("song")):   # never put song lyrics on screen
            try:
                heard = hear_words(b["_audio"], confident=True)
            except Exception as e:  # noqa: BLE001
                heard = []
                print("  (clip subtitles skipped:", e, ")", flush=True)
            cap_chunks += caption_chunks([(w, seg["start"] + s0, seg["start"] + s1) for w, s0, s1 in heard])
    cap_chunks.sort(key=lambda ch: ch[0][1])

    # ---- 9. picture
    n_frames = int(total * FPS)
    silent = os.path.join(work, "picture.mp4")
    frames_to_draw = [int(f * FPS) for f in preview] if preview else range(n_frames)
    proc = None
    if not preview:
        proc = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
             "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium",
             "-crf", "16", "-pix_fmt", "yuv420p", silent], stdin=subprocess.PIPE)
    random.seed(1)
    for i in frames_to_draw:
        tt = i / FPS
        cur, ck = None, 0
        for k_, seg in enumerate(timeline):
            if seg["start"] <= tt < seg["start"] + seg["dur"]:
                cur, ck = seg, k_
        hook_shift = 0.55 if (cur is timeline[0] and not (cur and cur["b"].get("_lane"))) else 0.0
        lt = (tt - cur["start"] + hook_shift) if cur else 0.0
        b = cur["b"] if cur else {}
        if b.get("clip"):
            canvas = clip_pick(b, lt, "b").copy()
            canvas.alpha_composite(top_scrim())
        elif b.get("visual") in ("photo", "document") or b.get("backdrop"):
            pth = story["photos"][b.get("photo") or b["backdrop"]["photo"]]["_path"]
            dim = 0.42 if b.get("visual") in ("photo", "document") else b.get("backdrop", {}).get("dim", 0.5)
            blur = 26 if b.get("visual") in ("photo", "document") else b.get("backdrop", {}).get("blur", 6)
            canvas = backdrop_frame(pth, lt, cur["dur"], ck, dim, blur)
            canvas.alpha_composite(top_scrim())
        else:
            canvas = bd.base(tt)
        ctx.canvas, ctx.k = canvas, ck
        if cur:
            out_a = 1.0
            if b["visual"] != "endcard":
                out_a = clamp((cur["dur"] - lt + hook_shift) / 0.2)
            layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            ctx.canvas = layer
            VISUALS[b["visual"]](ctx, b, lt, cur["dur"])
            overlays(ctx, b, lt, cur["dur"])
            if out_a < 1:
                layer.putalpha(layer.split()[3].point(lambda v: int(v * out_a)))
            if lt < 0.22 and cur is not timeline[0]:          # cut punch
                zp = 1 + 0.05 * (1 - ease_out(lt / 0.22))
                zl = layer.resize((int(W * zp), int(H * zp)), Image.BILINEAR)
                ox, oy = (zl.width - W) // 2, (zl.height - H) // 2
                layer = zl.crop((ox, oy, ox + W, oy + H))
            canvas.alpha_composite(layer)
            if lt < 0.16 and cur is not timeline[0]:          # light flash on each cut
                fa = int(40 * (1 - lt / 0.16))
                canvas.alpha_composite(Image.new("RGBA", (W, H), look["accent"] + (fa,)))
            ctx.canvas = canvas
            # the ORIGINAL logo, top-left, from the very first frame until the end card
            if b["visual"] != "endcard":
                canvas.alpha_composite(logo_plate(290), (56, 128))
                tag = text_layer(f"{story['series']}  #{story['episode']:03d}", "mono", 30, MUTE, track=3)
                ty = 128 + logo_plate(290).height + 34
                canvas.alpha_composite(tag, (56 - 24, int(ty - tag.height / 2)))
        for ch in cap_chunks:
            if ch[0][1] - 0.05 <= tt < ch[-1][2] + 0.12:
                if not (cur and b.get("visual") == "endcard"):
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
        write_checks(out_dir, story, report)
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

    credits = []
    for name, pdef in (story.get("products") or {}).items():
        side = os.path.splitext(os.path.join(HERE, pdef["src"]))[0] + ".json"
        info = json.load(open(side)) if os.path.exists(side) else {}
        credits.append({"type": "product", "name": name, "credit_line": info.get("credit_line") or pdef.get("credit", ""),
                        "source": info.get("source", ""), "url": info.get("url", ""), "license": info.get("license", "")})
    for name, pdef in (story.get("photos") or {}).items():
        credits.append({"type": "photo", "name": name, "credit_line": pdef.get("credit", ""), "url": pdef.get("url", "")})
    for name, cdef in (story.get("clips") or {}).items():
        credits.append({"type": "clip", "name": name, "credit_line": cdef.get("credit", ""), "url": cdef.get("url", "")})
    report["pass"] = True
    report["duration_sec"] = round(total, 1)
    write_checks(out_dir, story, report)
    meta = {
        "id": story["id"],
        "file": os.path.basename(final),
        "title": story["title"],
        **posting_set(story),
        "sources": story["sources"],
        "platforms": ["youtube_shorts", "facebook_reels", "instagram_reels"],
        "aspect": "9:16",
        "duration_sec": round(total, 1),
        "contains_ai_voice": True,
        "pinned_comment": story.get("pinned_comment", ""),
        "share_line": story.get("share_line", ""),
        "viral_check": {"pass": not report["warnings"], "warnings": report["warnings"]},
        "checks": {"pass": True, "research": report["research"], "motif": report.get("motif"), "scenes": report.get("scenes"),
                   "length": report.get("length"), "music_share": report.get("music_share")},
        "clip_log": report.get("clip_log"),
        "found_clips": [b["_found"] for b in beats if b.get("_found")],
        "asset_credits": credits,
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
    ap.add_argument("--preview", default="", help="comma list of seconds to dump as stills")
    ap.add_argument("--check", action="store_true", help="run every gate (facts, visuals, clips, layout) and stop")
    a = ap.parse_args()
    pv = [float(x) for x in a.preview.split(",")] if a.preview else None
    build(a.story, a.out, pv, check_only=a.check)
