#!/usr/bin/env python3
"""Shot-by-shot assembler: every spoken phrase has its own shot, footage shown big and bright.
  cut.py edl.py out.mp4 [--stills t1,t2,...] [--sheet]"""
import sys, os, json, wave, subprocess, runpy, functools
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
W, H, FPS, SR = 1080, 1920, 30, 48000
PY, PH = 300, 1010                       # picture panel
TEAL = (0, 180, 160); BRIGHT = (38, 224, 200); INK = (6, 14, 16)
E = runpy.run_path(sys.argv[1]); SRC, VOICE, WORDS, LINES, SEQ = (E[k] for k in ("SRC", "VOICE", "WORDS", "LINES", "SEQ"))
P = lambda f: f if os.path.isabs(f) else os.path.join(ROOT, f)
def font(n, s): return ImageFont.truetype(os.path.join(ROOT, "fonts", n), s)
def ff(n): # heavy display face from the woff
    p = f"/tmp/{n}.ttf"
    if not os.path.exists(p):
        from fontTools.ttLib import TTFont
        t = TTFont(os.path.join(ROOT, "fonts", n + ".woff")); t.flavor = None; t.save(p)
    return p
def heavy(s): return ImageFont.truetype(ff("archivo-latin-900-normal"), s)
# ---------- voice
w = wave.open(VOICE); VSR = w.getframerate()
V = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
words = []
for a_, b_, c_ in json.load(open(WORDS)):   # glue "$429" + ".6" and "30" + "%" back together, and use the script's spelling
    if words and (c_[0] == "%" or (c_[0] == "." and len(c_) > 1) or (c_[0] == "," and len(c_) > 1)): words[-1][1] = b_; words[-1][2] += c_
    else: words.append([a_, b_, E.get("SPELL", {}).get(c_, c_)])
def voice(line):
    """Audio for one line with long inner pauses tightened; returns audio(48k), word times in line time."""
    segs = LINES[line]; out = []; m = []; t = 0
    for k, (a, b) in enumerate(segs):
        a0, b0 = max(0, a - .04), b + .06
        x = V[int(a0 * VSR):int(b0 * VSR)].copy(); f = int(.012 * VSR)
        x[:f] *= np.linspace(0, 1, f); x[-f:] *= np.linspace(1, 0, f)
        m.append((a0, b0, t)); out.append(x); t += len(x) / VSR
        if k < len(segs) - 1:
            out.append(np.zeros(int(.2 * VSR), np.float32)); t += .2
    x = np.concatenate(out); n = int(len(x) * SR / VSR)
    y = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)
    ws = []
    for s, e, wd in words:
        for a0, b0, off in m:
            if a0 - .45 <= (s + e) / 2 <= b0 + .1: ws.append([max(0, s - a0) + off, e - a0 + off, wd]); break
    return y, ws, t
def clip_audio(src, ss, d, sp=1):
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(ss), "-t", str(d), "-i", P(SRC[src]["f"]), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True).stdout
    x = np.frombuffer(r, np.float32).copy(); n = int(d * SR); x = np.pad(x, (0, max(0, n - len(x))))[:n]
    f = int(.03 * SR); x[:f] *= np.linspace(0, 1, f); x[-f:] *= np.linspace(1, 0, f); return x
# ---------- timeline
T = []; caps = []; vo = []; mv = []; t = 0.0   # shots (t0,t1,src,ss,opts,label,big), caption words
def norm(s): return "".join(c for c in s.lower() if c.isalnum())
labels = []; bigs = []
for it in SEQ:
    t0 = t
    if "line" in it:
        y, ws, d = voice(it["line"]); lead = it.get("lead", .12); tail = it.get("tail", .2)
        if "fix" in it: 
            for i, wd in it["fix"].items(): ws[i][2] = wd
        vo.append((t + lead, y)); dur = round((lead + d + tail) * FPS) / FPS
        marks = []
        for sh in it["shots"]:
            if sh[0] == "": marks.append(0.0); continue
            if isinstance(sh[0], (int, float)): marks.append(float(sh[0])); continue
            c = [s for s, e, wd in ws if norm(wd).startswith(norm(sh[0]))]
            assert c, (it["line"], sh[0], [q[2] for q in ws])
            marks.append(c[0] + lead - .08)
        marks.append(dur)
        for sh, a, b in zip(it["shots"], marks, marks[1:]):
            T.append((t + a, t + b, sh[1], sh[2], sh[3] if len(sh) > 3 else {}))
            g = it.get("under", 0)
            if g and not SRC[sh[1]].get("mute"): mv.append((t + a, clip_audio(sh[1], sh[2], b - a) * 1.0, "under", g))
        for i, (s, e, wd) in enumerate(ws): caps.append((t + lead + s, t + lead + e, wd, id(it)))
        if it.get("big"):
            for wd, big, sub in it["big"]:
                c = [s for s, e, x in ws if norm(x).startswith(norm(wd))] if wd else [0]
                assert c, (it["line"], wd, [q[2] for q in ws]); bigs.append([t + lead + c[0] - .05, t + dur, big, sub])
    else:
        dur = 0
        for sh in it["shots"]:
            src, ss, d = sh[0], sh[1], sh[2]; o = sh[3] if len(sh) > 3 else {}
            T.append((t + dur, t + dur + d, src, ss, o))
            if not it.get("audio"): mv.append((t + dur, clip_audio(src, ss, d), "clip", it.get("gain")))
            dur += d
        if it.get("audio"): mv.append((t, clip_audio(it["audio"][0], it["audio"][1], dur), "clip", it.get("gain")))
        for a, b, q in it.get("quote", []): caps.append((t + a, t + b, q, "q"))
        if it.get("big"): bigs.append([t + .2, t + dur, *it["big"][0][1:]])
    if it.get("chart"): bigs.append([t, t + dur, "CHART", it["chart"]])
    if it.get("end"): bigs.append([t, t + dur, "END", ""])
    labels.append((t, t + dur, it.get("label"), it.get("sub")))
    t += dur
for i in range(len(bigs) - 1):
    if bigs[i + 1][0] < bigs[i][1]: bigs[i][1] = bigs[i + 1][0]
TOTAL = t
if "--plan" in sys.argv:
    for a, b, s, ss, o in T: print(f"{a:6.2f}-{b:6.2f} {s:12} @{ss}")
    print("total", round(TOTAL, 1)); sys.exit()
if "--dump" in sys.argv:
    json.dump(dict(total=TOTAL, bigs=[x[:4] for x in bigs], labels=labels, quotes=[[a, b, w_] for a, b, w_, k in caps if k == "q"], shots=[[a, b, x, ss] for a, b, x, ss, o in T], opts=[o for *_, o in T], words=[[a, b, w_] for a, b, w_, k in caps if k != "q"]), open(sys.argv[2], "w")); sys.exit()
# ---------- text
def rgba(im): a = np.asarray(im); return a[..., 2::-1].astype(np.uint8), a[..., 3:4].astype(np.uint16)
def put(fr, tile, x, y, k=1.0):
    c, a = tile; h, w_ = a.shape[:2]; x, y = int(x), int(y)
    if x < 0 or y < 0 or x + w_ > W or y + h > H:
        x0, y0 = max(0, -x), max(0, -y); c = c[y0:H - y, x0:W - x]; a = a[y0:H - y, x0:W - x]; x, y = max(0, x), max(0, y); h, w_ = a.shape[:2]
    a = (a * int(256 * k)) >> 8; r = fr[y:y + h, x:x + w_]
    fr[y:y + h, x:x + w_] = ((r.astype(np.uint16) * (255 - a) + c.astype(np.uint16) * a) // 255).astype(np.uint8)
@functools.lru_cache(None)
def text(s, size, col, f="heavy", maxw=1010, stroke=0):
    mk = (lambda z: heavy(z)) if f == "heavy" else (lambda z: font(f, z))
    fo = mk(size)
    while fo.getlength(s) > maxw: size -= 2; fo = mk(size)
    b = fo.getbbox(s, stroke_width=stroke); im = Image.new("RGBA", (b[2] - b[0] + 8, b[3] - b[1] + 8), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((4 - b[0], 4 - b[1]), s, font=fo, fill=col + (255,), stroke_width=stroke, stroke_fill=INK + (255,)); return rgba(im)
@functools.lru_cache(None)
def capline(ws, act, quote=False):
    size = 74 if not quote else 60; fo = heavy(size); sp = 20
    L = [fo.getlength(x.upper() if not quote else x) for x in ws]
    while sum(L) + sp * (len(ws) - 1) > 1000: size -= 2; fo = heavy(size); L = [fo.getlength(x.upper() if not quote else x) for x in ws]
    w_ = int(sum(L) + sp * (len(ws) - 1)) + 40; im = Image.new("RGBA", (w_, size + 50), (0, 0, 0, 0)); d = ImageDraw.Draw(im); x = 20
    for i, (s, l) in enumerate(zip(ws, L)):
        if i == act: d.rounded_rectangle((x - 13, 6, x + l + 13, size + 32), 14, fill=TEAL + (255,))
        d.text((x, 10), s.upper() if not quote else s, font=fo, fill=(255, 255, 255, 255), stroke_width=0 if i == act else 5, stroke_fill=INK + (255,)); x += l + sp
    return rgba(im)
groups = []
for s, e, wd, k in caps:
    if k == "q": groups.append([s, e, (wd,), [s], True]); continue
    g = groups[-1] if groups else None
    if g and not g[4] and g[5] == k and len(g[2]) < 4 and len(" ".join(g[2])) + len(wd) < 19 and not g[2][-1][-1] in ".?!," and s - g[1] < .5:
        g[1] = e; g[2] += (wd,); g[3].append(s)
    else: groups.append([s, e, (wd,), [s], False, k])
for a, b in zip(groups, groups[1:]):
    a[1] = min(a[1] + .35, b[0]) if b[0] > a[1] else a[1]
logo = Image.open(os.path.join(ROOT, "brand", "filmmortal-original@2x.png")).convert("RGBA")
def logot(w_, pad=18):
    l = logo.resize((w_, int(logo.height * w_ / logo.width)), Image.LANCZOS); im = Image.new("RGBA", (l.width + pad * 2, l.height + pad * 2), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, im.width - 1, im.height - 1), 16, fill=(255, 255, 255, 255)); im.alpha_composite(l, (pad, pad)); return rgba(im)
LOGO, LOGOB = logot(210, 12), logot(700, 40)
# ---------- pictures
class Shot:
    def __init__(s, a, b, src, ss, o):
        S = SRC[src]; box = S.get("box"); sp = o.get("speed", 1); vf = []
        if box: vf.append(f"crop={box[0]}:{box[1]}:{box[2]}:{box[3]}")
        vf += [f"setpts=(PTS-STARTPTS)/{sp}", f"fps={FPS}", "scale=1600:-2:flags=lanczos" if not o.get("z") else "scale=1920:-2"]
        s.n = round(b * FPS) - round(a * FPS)
        s.p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", str(ss), "-i", P(SRC[src]["f"]), "-an", "-vf", ",".join(vf), "-frames:v", str(s.n + 1), "-f", "image2pipe", "-c:v", "bmp", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=1 << 24)
        s.o = {**S.get("opt", {}), **o}; g = s.o.get("gamma", 1.0); gn = s.o.get("gain", 1.0)
        s.lut = np.clip(((np.arange(256) / 255) ** (1 / g)) * 255 * gn, 0, 255).astype(np.uint8); s.last = None; s.i = 0
    def raw(s):
        h = s.p.stdout.read(6)
        if len(h) < 6: return s.last
        n = int.from_bytes(h[2:6], "little"); d = h + s.p.stdout.read(n - 6)
        s.last = cv2.LUT(cv2.imdecode(np.frombuffer(d, np.uint8), 1), s.lut); return s.last
    def frame(s):
        im = s.raw(); o = s.o; k = s.i / max(1, s.n); s.i += 1
        h, w_ = im.shape[:2]
        fr = cv2.resize(cv2.GaussianBlur(cv2.resize(im, (54, 96), interpolation=cv2.INTER_AREA), (0, 0), 5), (W, H), interpolation=cv2.INTER_CUBIC)
        fr = cv2.addWeighted(fr, .34, fr, 0, 4)
        ih = int(h * o.get("h", 1.0))
        if o.get("fit"):
            nh = int(ih * W / w_); y = PY + (PH - nh) // 2; fr[y:y + nh] = cv2.resize(im[:ih], (W, nh), interpolation=cv2.INTER_AREA); return fr, y, nh
        z = o.get("z", 1.0) * (1 + o.get("push", .035) * k); ch = ih / z; cw = ch * W / PH
        if cw > w_: cw = w_; ch = cw * PH / W
        cx, cy = o.get("cx", .5), o.get("cy", .5)
        if "to" in o: cx += (o["to"][0] - cx) * k; cy += (o["to"][1] - cy) * k
        x = min(max(cx * w_ - cw / 2, 0), w_ - cw); y = min(max(cy * h - ch / 2, 0), ih - ch)
        M = np.array([[W / cw, 0, -x * W / cw], [0, PH / ch, -y * PH / ch]], np.float32)
        fr[PY:PY + PH] = cv2.warpAffine(im, M, (W, PH), flags=cv2.INTER_CUBIC); return fr, PY, PH
def at(L, t): 
    for x in L:
        if x[0] <= t < x[1]: return x
def ease(x): x = min(1, max(0, x)); return 1 - (1 - x) ** 3
def compose(fr, t):
    b = at(bigs, t); l = at(labels, t)
    if b and b[2] == "END":
        fr[:] = cv2.addWeighted(fr, .25, fr, 0, 0); fr[:, :, :] = np.maximum(fr, np.array([[[28, 34, 4]]], np.uint8))
        for tl, y in ((text("DON'T BE THE BRAND", 96, (255, 255, 255)), 520), (text("THAT SAID NO.", 128, BRIGHT), 640), (LOGOB, 860), (text("Brands + filmmakers meet here", 50, (225, 240, 238), "Geist-SemiBold.ttf"), 1210), (text("filmmortal.com", 92, BRIGHT), 1300), (text("FOLLOW FOR THE NEXT DEAL", 46, (255, 255, 255)), 1450)):
            put(fr, tl, (W - tl[1].shape[1]) // 2, y)
        return fr
    put(fr, LOGO, 40, 56); hd = text(f"THE BRAND THAT SAID NO  #{E['EP']:03d}", 30, (200, 222, 220), "GeistMono-Medium.ttf"); put(fr, hd, W - 40 - hd[1].shape[1], 84)
    if l and l[2]:
        k = ease((t - l[0]) / .25); tl = text(l[2], 82, (255, 255, 255)); put(fr, tl, 40, 180 + 14 * (1 - k), k)
    q = at(groups, t); yc = 1390
    if b and b[2] == "CHART":
        yc = 1690; k = ease((t - b[0] - .3) / 1.0); rows = b[3]; mx = max(r[1] for r in rows)
        for i, (nm, v, txt) in enumerate(rows):
            kk = ease((t - b[0] - .2 - i * 4.3) / .9); y = 1370 + i * 150
            put(fr, text(nm, 40, (225, 240, 238), "Geist-SemiBold.ttf"), 50, y)
            x1 = 50 + int(720 * v / mx * kk); cv2.rectangle(fr, (50, y + 52), (max(52, x1), y + 112), TEAL[::-1], -1)
            if kk > .5: put(fr, text(txt, 66, (255, 255, 255)), x1 + 18, y + 54)
    elif b:
        yc = 1640; k = ease((t - b[0]) / .22); tl = text(b[2], 190, BRIGHT, stroke=7); put(fr, tl, (W - tl[1].shape[1]) // 2, 1350 + 30 * (1 - k), k)
        s_ = text(b[3], 44, (255, 255, 255), "Geist-Bold.ttf"); put(fr, s_, (W - s_[1].shape[1]) // 2, 1550, k)
    if q:
        a = max([i for i, s in enumerate(q[3]) if s <= t + .02], default=0); tl = capline(q[2], -1 if q[4] else a, q[4]); put(fr, tl, (W - tl[1].shape[1]) // 2, yc)
    return fr
def render(times=None):
    N = round(TOTAL * FPS); si = -1; cur = None; want = set(round(x * FPS) for x in times) if times else None
    if not times:
        enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "/tmp/v6/pic.mp4"], stdin=subprocess.PIPE)
    out = []; F = [(round(a * FPS), round(b * FPS), s, ss, o) for a, b, s, ss, o in T]
    for j, (a, b, s, ss, o) in enumerate(F):
        if want is not None and not any(a <= x < b for x in want): continue
        c = Shot(a / FPS, b / FPS, s, ss, o)
        for n in range(a, b):
            if want is None:
                fr, y, h = c.frame(); enc.stdin.write(compose(fr, n / FPS).tobytes())
            else:
                fr, y, h = c.frame()
                if n in want: out.append((n / FPS, compose(fr, n / FPS).copy()))
        c.p.stdout.close(); c.p.kill()
    if times: return out
    enc.stdin.close(); enc.wait()
if "--stills" in sys.argv:
    ts = sys.argv[sys.argv.index("--stills") + 1]
    ts = [(a + b) / 2 for a, b, *_ in T] if ts == "all" else [float(x) for x in ts.split(",")]
    R = [cv2.resize(f, (270, 480), interpolation=cv2.INTER_AREA) for _, f in render(ts)]
    for r, (tt, _) in zip(R, [(x, 0) for x in sorted(ts)]): cv2.putText(r, f"{tt:.1f}", (200, 472), 0, .5, (0, 255, 255), 1)
    c = 11; R += [np.zeros_like(R[0])] * (-len(R) % c); cv2.imwrite(sys.argv[2], np.vstack([np.hstack(R[i:i + c]) for i in range(0, len(R), c)])); sys.exit()
# ---------- sound
n = int(TOTAL * SR) + SR; voi = np.zeros(n, np.float32); mov = np.zeros(n, np.float32); duck = np.ones(n, np.float32)
rms = lambda x: float(np.sqrt((x ** 2).mean()) + 1e-6)
vr = np.concatenate([y for _, y in vo]); gv = .13 / rms(vr[np.abs(vr) > .01])
for tt, y in vo: i = int(tt * SR); voi[i:i + len(y)] += y * gv
for tt, x, kind, g in mv:
    i = int(tt * SR); act = x[np.abs(x) > .15 * np.abs(x).max()]
    x = np.tanh(x * ((g or .12) / rms(act)) * 1.0) if kind == "clip" else x * (g * .12 / max(rms(act), .02))
    mov[i:i + len(x)] += x[:n - i]
    if kind == "clip": duck[max(0, i - SR // 5):i + len(x)] = .12
sys.path.insert(0, ROOT); os.chdir(ROOT)
import engine
try: mus = np.asarray(engine.synth_score(TOTAL + 1), np.float32); mus = mus.mean(1) if mus.ndim > 1 else mus
except Exception as ex: print("no music", ex); mus = np.zeros(n, np.float32)
if getattr(engine, "SR", SR) != SR: mus = np.interp(np.arange(n) * engine.SR / SR, np.arange(len(mus)), mus)
mus = np.pad(mus, (0, max(0, n - len(mus))))[:n]; k = SR // 4; duck = np.convolve(duck, np.ones(k) / k, "same") if False else cv2.blur(duck[None], (k, 1))[0]
mus = mus / (rms(mus)) * .022 * duck
mix = voi + mov + mus; mix = np.tanh(mix * 1.05)[:int(TOTAL * SR)]
f = int(.4 * SR); mix[-f:] *= np.linspace(1, 0, f)
with wave.open("/tmp/v6/mix.wav", "wb") as q: q.setnchannels(1); q.setsampwidth(2); q.setframerate(SR); q.writeframes((np.clip(mix, -1, 1) * 32000).astype("<i2").tobytes())
if "--audio-only" in sys.argv: sys.exit()
render()
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "/tmp/v6/pic.mp4", "-i", "/tmp/v6/mix.wav", "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", sys.argv[2]], check=True); print("done", round(TOTAL, 1))
