"""Download freely licensed (CC BY) tracks and have a listener model describe them. Runs on GitHub."""
import base64, json, os, re, subprocess, time, urllib.parse, urllib.request
os.makedirs("music", exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0"}
def get(u, t=90):
    return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=t).read()
INC = ["Hard Boiled", "Funkorama", "Guts and Bourbon", "Covert Affair", "Hidden Agenda", "Cool Vibes", "Slow Burn", "I Knew a Guy",
       "Bass Vibes", "Backed Vibes Clean", "Faster Does It", "Hitman", "Interloper", "Crossing the Chasm", "Night on the Docks - Sax",
       "Heavy Interlude", "Blue Feather", "Mining by Moonlight", "Spy Glass", "Vibing Over Venus", "Groove Grove", "Shades of Spring"]
for n in INC:
    try:
        d = get("https://incompetech.com/music/royalty-free/mp3-royaltyfree/" + urllib.parse.quote(n + ".mp3"))
        open(f"music/KM {n}.mp3", "wb").write(d); print("ok", n, len(d) // 1000, flush=True)
    except Exception as e: print("no", n, repr(e)[:80], flush=True)
for g in ["funk", "blues", "western", "rock", "jazz", "cinematic"]:
    try:
        h = get(f"https://audionautix.com/index.php?genre={g}").decode("utf8", "ignore")
        m = list(dict.fromkeys(re.findall(r'(?:Music/)([^"\'<>]+?\.mp3)', h)))
        print("audionautix", g, len(m), m[:40], flush=True)
    except Exception as e: print("an", g, repr(e)[:80], flush=True)
AN = ["BlackHighway", "TexasTechno", "DirtyGertie", "BusStop", "TheVoyage", "RoadhouseBlues", "GuitarsBlues", "BigCarTheft", "WhiskeyontheMississippi", "ThruTheNight", "DetourSting", "Threshold", "BluesAlley", "FunkyJunky", "SevenAndEight", "SlammingOff"]
for n in AN:
    try:
        d = get(f"https://audionautix.com/Music/{n}.mp3")
        if len(d) > 200000: open(f"music/AN {n}.mp3", "wb").write(d); print("ok", n, flush=True)
    except Exception as e: print("no", n, repr(e)[:60], flush=True)
K = os.environ["GEMINI_API_KEY"].strip()
P = """You are a film music supervisor. This is a candidate background bed for a serious, cool tribute video about Clint Eastwood's Dirty Harry (1971, San Francisco cop thriller, Lalo Schifrin style jazz-funk), under a calm narrator. Reply as JSON only: {"instruments":"...","mood":"...","sounds_live_0_10":n,"sounds_like_video_game_0_10":n,"fit_dirty_harry_0_10":n,"distracting_under_voice_0_10":n,"note":"one sentence"}"""
R = {}
for f in sorted(os.listdir("music")):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "music/" + f, "-t", "75", "-ac", "1", "-b:a", "64k", "/tmp/c.mp3"])
    b = {"contents": [{"parts": [{"text": P}, {"inlineData": {"mimeType": "audio/mpeg", "data": base64.b64encode(open("/tmp/c.mp3", "rb").read()).decode()}}]}], "generationConfig": {"responseMimeType": "application/json"}}
    for m in ["gemini-3.8-flash", "gemini-3.5-flash", "gemini-2.5-flash"]:
        try:
            r = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent", data=json.dumps(b).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": K})
            t = json.loads(urllib.request.urlopen(r, timeout=120).read())["candidates"][0]["content"]["parts"][-1]["text"]
            R[f] = t; print("##", f, m, re.sub(r"\s+", " ", t), flush=True); break
        except Exception as e: print("  err", f, m, repr(e)[:90], flush=True); time.sleep(4)
    time.sleep(5)
json.dump(R, open("music/ratings.json", "w"), indent=1)
