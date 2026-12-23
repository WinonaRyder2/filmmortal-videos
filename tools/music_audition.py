"""Download freely licensed (CC BY) tracks and have a listener model describe them. Runs on GitHub."""
import base64, json, os, re, subprocess, time, urllib.parse, urllib.request
os.makedirs("music", exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0"}
def get(u, t=90):
    return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=t).read()
INC = ["Hard Boiled", "Covert Affair", "Hidden Agenda", "Slow Burn", "I Knew a Guy", "Interloper", "Guts and Bourbon", "Bass Vibes", "Spy Glass"]
from concurrent.futures import ThreadPoolExecutor
def one(a):
    name, u = a
    try:
        subprocess.run(["curl", "-sSL", "-m", "50", "-A", UA["User-Agent"], "-o", f"music/{name}.mp3", u], check=True, capture_output=True)
        z = os.path.getsize(f"music/{name}.mp3"); ok = z > 300000 and open(f"music/{name}.mp3", "rb").read(3) in (b"ID3", b"\xff\xfb\x90", b"\xff\xfb\xb0", b"\xff\xfb\xe0", b"\xff\xfb\xd0", b"\xff\xfb\xa0")
        if not ok: os.remove(f"music/{name}.mp3")
        print("ok" if ok else "no", name, z, flush=True)
    except Exception as e: print("no", name, repr(e)[-70:], flush=True)
def page(u):
    try: return subprocess.run(["curl", "-sSL", "-m", "30", "-A", UA["User-Agent"], u], capture_output=True).stdout.decode("utf8", "ignore")
    except Exception: return ""
jobs = [("KM " + n, "https://incompetech.com/music/royalty-free/mp3-royaltyfree/" + urllib.parse.quote(n + ".mp3")) for n in INC]
jobs += [("AN " + x, f"https://audionautix.com/Music/{x}.mp3") for x in ["PepperFunk", "90SecondsOfFunk", "LineOfFire", "HeadingWest", "DoubleBlues", "HeavyDrumsBass", "HardBounce", "BrookersBlues"]]
jobs = list(dict(jobs).items())
with ThreadPoolExecutor(8) as ex: list(ex.map(one, jobs))
K = os.environ["GEMINI_API_KEY"].strip()
P = """You are a film music supervisor. This is a candidate background bed for a serious, cool tribute video about Clint Eastwood's Dirty Harry (1971, San Francisco cop thriller, Lalo Schifrin style jazz-funk), under a calm narrator. Reply as JSON only: {"instruments":"...","mood":"...","sounds_live_0_10":n,"sounds_like_video_game_0_10":n,"fit_dirty_harry_0_10":n,"distracting_under_voice_0_10":n,"note":"one sentence"}"""
R = {}
T0 = time.time()
for f in sorted(os.listdir("music")):
    if time.time() - T0 > 560: break
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "music/" + f, "-ss", "8", "-t", "40", "-ac", "1", "-b:a", "64k", "/tmp/c.mp3"])
    b = {"contents": [{"parts": [{"text": P}, {"inlineData": {"mimeType": "audio/mpeg", "data": base64.b64encode(open("/tmp/c.mp3", "rb").read()).decode()}}]}], "generationConfig": {"responseMimeType": "application/json"}}
    for m in ["gemini-3.8-flash", "gemini-3.5-flash", "gemini-3.1-flash-lite", "gemini-flash-lite-latest", "gemini-flash-latest"] * 2:
        try:
            r = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent", data=json.dumps(b).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": K})
            t = json.loads(urllib.request.urlopen(r, timeout=60).read())["candidates"][0]["content"]["parts"][-1]["text"]
            R[f] = t; print("##", f, m, re.sub(r"\s+", " ", t), flush=True); break
        except Exception as e:
            print("  err", f, m, repr(e)[:90], flush=True); time.sleep(3)
    time.sleep(4)
json.dump(R, open("music/ratings.json", "w"), indent=1)
