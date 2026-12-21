"""Record the same script in several narrator voices, one WAV each (runs on GitHub, where the key lives)."""
import base64, json, os, sys, time, urllib.error, urllib.request, wave
s = json.load(open(sys.argv[1]))
os.makedirs("takes", exist_ok=True)
for v in s["voices"]:
    body = {"contents": [{"parts": [{"text": s["style"] + "\n\n" + s["text"]}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {
                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": v}}}}}
    for m in s["models"]:
        try:
            r = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                data=json.dumps(body).encode(),
                headers={"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"].strip()})
            d = json.loads(urllib.request.urlopen(r, timeout=300).read())
            pcm = base64.b64decode(d["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
            with wave.open(f"takes/{v}.wav", "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(pcm)
            print(v, m, round(len(pcm) / 48000, 1), "s", flush=True)
            break
        except urllib.error.HTTPError as e:
            print(v, m, e.code, e.read()[:300], flush=True)
        except Exception as e:  # noqa: BLE001
            print(v, m, repr(e)[:300], flush=True)
        time.sleep(3)
    time.sleep(22)
