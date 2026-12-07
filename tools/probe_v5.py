"""Probe (temporary): Gemini TTS voices, YouTube search listing, Gemini video moment finding."""
import base64
import json
import os
import subprocess
import time
import urllib.error
import urllib.request
import wave

KEY = os.environ["GEMINI_API_KEY"]
OUT = "probe_out"
os.makedirs(OUT, exist_ok=True)
API = "https://generativelanguage.googleapis.com/v1beta"


def call(model, body, timeout=300):
    req = urllib.request.Request(f"{API}/models/{model}:generateContent", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "x-goog-api-key": KEY})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"error": e.code, "body": e.read().decode()[:400]}


# 1. which models
req = urllib.request.Request(f"{API}/models?pageSize=300", headers={"x-goog-api-key": KEY})
models = [m["name"].split("/")[-1] for m in json.loads(urllib.request.urlopen(req).read())["models"]]
tts = [m for m in models if "tts" in m]
print("TTS models:", tts)
print("flash models:", [m for m in models if "flash" in m and "tts" not in m][:25])

# 2. TTS samples
LINE = ("Twenty companies. Seventy million dollars. One James Bond movie. "
        "Aston Martin, Omega, Finlandia, Bollinger and Heineken all wanted a piece of Die Another Day. "
        "Here's who paid, and who didn't.")
STYLE = "Read this like a confident, warm documentary narrator on a viral short. Natural pace, clear brand names:"
for model in tts[:3]:
    for voice in ["Charon", "Orus", "Fenrir", "Puck"]:
        d = call(model, {"contents": [{"parts": [{"text": f"{STYLE} {LINE}"}]}],
                         "generationConfig": {"responseModalities": ["AUDIO"],
                                              "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}})
        if "error" in d:
            print("TTS", model, voice, "ERR", d["error"], d["body"][:200])
            break
        part = d["candidates"][0]["content"]["parts"][0]["inlineData"]
        pcm = base64.b64decode(part["data"])
        fn = f"{OUT}/voice_{model}_{voice}.wav"
        with wave.open(fn, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(24000)
            w.writeframes(pcm)
        print("TTS", model, voice, part.get("mimeType"), round(len(pcm) / 48000, 1), "s ->", fn)
        time.sleep(7)

# 3. YouTube search listing (search page only: no video page, no download)
for q in ["Die Another Day Aston Martin Vanquish car chase", "Die Another Day official trailer 007"]:
    r = subprocess.run(["yt-dlp", "--flat-playlist", "--no-warnings", "--print",
                        "%(id)s | %(channel)s | %(duration)s | %(title)s", f"ytsearch8:{q}"],
                       capture_output=True, text=True, timeout=120)
    print("SEARCH", q, "exit", r.returncode)
    print(r.stdout[:1500])
    print(r.stderr[-400:])

# 4. Gemini watches a video and finds the moments
subprocess.run("curl -sSL -o t.mp4 https://archive.org/download/turner_video_378751/378751.mp4 && "
               "ffmpeg -loglevel error -y -t 240 -i t.mp4 -vf scale=-2:360 -r 2 -c:v libx264 -crf 32 -an small.mp4",
               shell=True, check=True)
data = base64.b64encode(open("small.mp4", "rb").read()).decode()
print("video bytes", len(data) * 3 // 4)
lite = [m for m in models if "flash-lite" in m and "tts" not in m and "image" not in m]
full = [m for m in models if m.startswith("gemini-3") and "flash" in m and "lite" not in m and "tts" not in m
        and "image" not in m and "live" not in m]
for model in lite[:1] + full[:1]:
    d = call(model, {"contents": [{"parts": [
        {"inlineData": {"mimeType": "video/mp4", "data": data}},
        {"text": "List every moment (start and end time as m:ss) where a car, a watch, a bottle of drink, or a "
                 "phone is clearly visible on screen, with what it is and its brand if recognisable. JSON only: "
                 "[{\"start\":\"m:ss\",\"end\":\"m:ss\",\"what\":\"...\",\"brand\":\"...\",\"clarity\":1-5}]"}]}]})
    if "error" in d:
        print("VIDEO", model, "ERR", d["error"], d["body"][:300])
        continue
    print("VIDEO", model, d["candidates"][0]["content"]["parts"][0].get("text", "")[:1500])
