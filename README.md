# filmmortal-videos

The engine behind Filmmortal's short-video series **"The Brand That Said No"** —
one real product-placement story per episode: who was asked first and said no
(only when it's on record), who said yes, what happened, with sourced numbers.

## How it works

- `engine.py` turns one story file (`stories/*.json`) into a finished 9:16
  video (1080x1920, H.264, -14 LUFS) plus a posting `.json` with the title,
  description, hashtags and sources.
- Voice: Kokoro (free, open source, offline), voice `am_michael` with
  broadcast EQ and compression. Music and sound effects are generated in
  code — nothing to license.
- The logo is the ORIGINAL Filmmortal logo (`brand/filmmortal-original@2x.png`),
  shown as-is. Never redraw or restyle it.
- Real clips: when `clips/<ep>/<slot>.mp4` exists, the engine swaps it in for
  the drawn graphic automatically. Max 5 seconds per clip, ~15 seconds total
  per episode, official sources only (studio channels, official trailers,
  Movieclips). Product photos live in `assets/<ep>/product-*.png`, credited in
  the description.

## Render

Locally:

```bash
pip install -r requirements.txt
# put kokoro-v1.0.onnx and voices-v1.0.bin in models/ (see models/README.txt)
python3 engine.py stories/001-et-reeses-pieces.json --out out/
# preview stills: add --preview 0,5,10
```

On GitHub: Actions → "Render episode" → Run workflow. The Kokoro model files
are cached between runs. The finished mp4 + json land as a workflow artifact.

## Posting

Finished episodes wait in `queue/` with `"status": "ready"`. Post one per day
to YouTube Shorts, Instagram Reels and Facebook Reels (TikTok too) using the
title and description exactly as written, then set `"status": "posted"` and
add the `posted` URLs. See `MUSE-HANDOFF.md` for the full posting rules.
