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

## Story clip fields

```json
"clips": {
  "promo": {
    "src": "clips/001/promo480.mp4",
    "url": "https://archive.org/download/.../file.mp4",
    "section": [937.9, 4.3],
    "crop": [115, 0, 630, 480],
    "credit": "E.T. (1982) · UNIVERSAL"
  }
}
```

- `url`: if `src` isn't in the repo, the engine downloads it at render time.
  `section` (optional) pulls just `[start_sec, seconds]` of a long file, e.g.
  one shot from a full film. YouTube blocks server downloads, so use direct
  links (archive.org, studio press sites) or commit the file.
- `crop` is optional; without it the full frame is used.
- No hand-pinned timestamps needed: give a scene `"find": "<the line as spoken or sung>"`
  instead of `start`/`dur`. The engine listens to the source (with word timings),
  cuts that moment with a little padding, and records what it heard and how well
  it matched under `found_clips` in the posting JSON. The source must keep its
  audio. Clips over 5 s get a viral-check warning.

## Product photos

```bash
python3 fetch_product.py assets/003/product-casio.png \
  --page https://www.casio.com/... --query "Casio F-91W" --brand Casio
# optional: --image <official press-kit image URL>
```

Tries the press image, then the brand's own page, then Wikimedia Commons (free
licence only; skips counterfeit / teardown / custom photos). Brand sites that
block automated requests (403) just fall through. Writes the PNG plus a `.json`
with source, licence, author and credit line. The engine lists every asset in
the posting JSON (`asset_credits`) and adds Commons credits to the description.
- Every render writes `out/<id>_clips.jpg` (first / middle / last frame of each
  clip) and `out/<id>_clips/`, so a wrong shot is caught before posting.

## Render

Locally:

```bash
pip install -r requirements.txt
# put kokoro-v1.0.onnx and voices-v1.0.bin in models/ (see models/README.txt)
python3 engine.py stories/001-et-reeses-pieces.json --out out/
# preview stills: add --preview 0,5,10
```

On GitHub: Actions → "Render episode" → Run workflow (or the Render button in
filmmortal.com/admin/videos). The Kokoro model files are cached between runs.
A full render then:

1. uploads a slim artifact (mp4, posting JSON, clip previews; no scratch frames),
2. puts the mp4 and clip sheet on the private release `ep-<id>` (the admin
   plays it inline from there),
3. writes `queue/<id>.json`: status `rendered` (never downgrades `approved` /
   `posted`), `viral_check` pass/warnings, and the release info.

A failed render marks the queue file `error` with the run link.

## Posting

Finished episodes wait in `queue/` with `"status": "ready"`. Post one per day
to YouTube Shorts, Instagram Reels and Facebook Reels (TikTok too) using the
title and description exactly as written, then use **Mark posted** in the admin
(it writes the platform URLs and `"status": "posted"` into the queue file). See `MUSE-HANDOFF.md` for the full posting rules.
