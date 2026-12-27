"""Record several takes of several scripts in one run. args: takes, then json files."""
import base64, json, os, sys, time, urllib.error, urllib.request, wave
from concurrent.futures import ThreadPoolExecutor
K = int(sys.argv[1]); os.makedirs("takes", exist_ok=True)
def one(j):
    f, k = j; s = json.load(open(f)); n = os.path.basename(f)[:-5]
    body = {"contents": [{"parts": [{"text": s["style"] + "\n\n" + s["text"]}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {
                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": s["voices"][0]}}}}}
    for t in range(7):
        try:
            r = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{s['models'][0]}:generateContent",
                data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"].strip()})
            d = json.loads(urllib.request.urlopen(r, timeout=300).read())
            pcm = base64.b64decode(d["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
            with wave.open(f"takes/{n}_{k}.wav", "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(pcm)
            print(n, k, round(len(pcm) / 48000, 1), "s", flush=True); return
        except urllib.error.HTTPError as e:
            print(n, k, e.code, e.read()[:200], flush=True); time.sleep(25)
        except Exception as e:  # noqa: BLE001
            print(n, k, repr(e)[:200], flush=True); time.sleep(10)
with ThreadPoolExecutor(3) as ex: list(ex.map(one, [(f, k) for k in range(K) for f in sys.argv[2:]]))
