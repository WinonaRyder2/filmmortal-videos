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
- Real clips play in their own lane with their original sound (see "One click"
  below): 4–8 seconds per shot, each shot used once, official sources only
  (studio channels, official trailers, Movieclips, archive.org). Product photos
  live in `assets/<ep>/product-*.png`, credited in the description.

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
  audio. In the clip lane a found line is widened to at least 4 s and cut at 8 s.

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

## Autopilot: a topic in, a finished episode out (v5)

Admin → **New episode from a topic** → type e.g. `Die Another Day (2002)` → **Make episode**. No length to
pick: the length follows the number of brands (about 10 s per brand + hook, setup, chart, end card).

**Run 1, prepare (about 10-15 min, on GitHub, nothing on anyone's computer):**
1. **Research, free.** Wikipedia finds the sources (the film's article, the brands' and products' articles,
   and Wikipedia's search for pages naming both the film and each brand); the cited trade/news pages are
   read (Internet Archive copy if a page is gone). Gemini (free tier) copies figures out of each page and
   code checks every quote and number is really on that page. Unchecked numbers go to `could_not_verify`
   and are never said or shown.
2. **Brand line-up.** Brands actually seen on screen; each is kept only if a source puts it in the film
   (a source saying it isn't, like Smirnoff in Die Another Day, drops it).
3. **One YouTube video per brand**, chosen by the AI from YouTube's search listing: real film scenes on the
   official channel first, the brand's tie-in ad only as a last resort. Two brands can share a scene.
4. **Script** with a segment per brand, checked (facts, wording, length, claims). Money words:
   PAID $X (confirmed), REPORTEDLY $X (reported only, always said with "reportedly"), NO FEE ON RECORD.
5. The card turns **Needs clips** and lists the videos. GitHub can't download from YouTube (bot wall), so
   Muse saves each one to Drive/Dropbox and pastes the link on the card.

**Run 2, render ("Clips saved: render"):** downloads the linked videos, finds the exact seconds the product
is on screen (Gemini watches a small copy), records the voice in one natural take (Gemini voice **Charon**,
free; Kokoro as fallback), builds hook → setup → each brand's clip + brand card (+ growth chart when a
SALES figure exists) → who-paid chart → end card, captions, music, and pushes it to the queue as ready.

Needs one free key: `GEMINI_API_KEY` in the repo's Actions secrets (aistudio.google.com).
Each run leaves `stories/<id>.autopilot-log.txt` showing what was checked and what was left out.

## One click: what the engine now does on its own (from episode 007)

Everything Sarah did by hand on EP001–EP007 is built in. A render either comes
out finished and checked, or it is **blocked before anything renders** with a
plain list of what to fix (shown on the episode card in admin).

1. **Research file, fact gate.** Each episode has `stories/<id>.research.json`
   (format at the top of `research.py`): the verdict, every figure per brand, the
   scene list and a do-not-say list. Every figure is tagged `CASH` (fee paid),
   `PROMO` (the brand's own campaign spend), `VALUE` (analyst exposure estimate)
   or `SALES` (reported sales/orders change), with status `confirmed`, `disputed`
   or `none`. The render is blocked if the script, title or description uses a
   number that isn't in the research file, says anything on the do-not-say list,
   or shows a fee graphic for a fee that's disputed or undocumented (EP007: BMW's
   "$3M"; Omega / Aston Martin / Bollinger have no documented fee).
2. **Clip lane.** A `"visual": "clip"` beat plays the real scene with its own
   original sound: no narration, no music, no effects on top (any `say` on a clip
   beat is dropped and listed). One shot is 4–8 s and used once; the beat lasts
   exactly as long as the shot, so clips are never looped, stretched or frozen.
   The clip's own dialogue is subtitled automatically. Sources must keep their audio.
3. **Charts from research.** `"visual": "bars"` with `"mode": "paid"` (what each
   brand paid; fees only unless `"tags": ["CASH", "PROMO", "VALUE"]`) or
   `"mode": "growth"` (what happened to the brand after the film). Rows come only
   from confirmed figures; every row prints its tag on screen; disputed or
   undocumented fees appear only as a "FEE DISPUTED / NO DOCUMENTED FEE" note.
   Money cards (`"figure": "<id>"`) and growth charts (`"chart"`, `"figure"`) also
   read the number from research and print the tag.
4. **Visual gate.** Every beat needs a real visual: a clip, a `photo`, a
   `document`, a product photo, or a chart. A text card (money, stamp, fomo...)
   needs a `"backdrop": {"photo": "<name>"}`. No beat ships on a placeholder.
5. **Nothing cropped.** Every scene is drawn at two settle points before the
   render; anything touching the left or right edge blocks it (EP005's $1.5B
   card). Big numbers are fitted to the safe width automatically.
6. **Motif per episode.** The card motif is generated from the episode's subject
   (`"subject"` in research): martini/olive, sunglasses lens, sneaker, watch,
   wheel, candy or film reel, colored from the episode's own product photo.
   Pin it with `"motif": {"shape": "olive"}` if needed.
7. **Logo from the first frame**, every episode.
8. **Clips find themselves (nobody downloads anything).** `clipfind.py` gets each
   clip onto the server in this order: already in the repo → the exact copy a
   previous render used (pinned in `clips/<ep>/clip-log.json`) → a direct `url`
   (press room, studio page) → the Internet Archive's copy of the `youtube` video →
   an Internet Archive search (movie trailers, TV commercials, clips) → a Wikimedia
   Commons search. A search hit is used only if the speech model hears the beat's
   `find` line in it. The server never downloads from YouTube itself. If nothing
   is found, the render is blocked with what was tried, so the scene can be swapped.
   Photos and documents with a `url` are fetched the same way.
9. **Narration timing.** Each sentence is spoken separately with a real pause
   between sentences and after each beat; captions follow the actual voice word
   by word (timed by the speech model, not estimated). Music is a sparse, low pad:
   silent under every clip, silent for the scene after a clip, and sitting out
   every other narrated scene, so there are real stretches of silence.
10. **Length.** Every cut must land inside the episode's target (30–40 s unless
    the story sets `"target_sec": [min, max]`), or the render is blocked.
11. **Third-party clips** (not `"official": true`) need a narrated beat right
    before and right after them: always wrapped in commentary.
12. **Clip log.** Every render writes `clips/<ep>/clip-log.json` (committed with the
    queue): brand, scene, source page, in/out seconds used, sound confirmed. To swap
    a clip, change its entry and re-render.
13. **Status goes out by itself.** The run writes its stage to `queue/<id>.json`
    (started → checked → landed, or blocked / error, with times) and pings
    filmmortal.com, which notifies the admins once per stage. The admin page checks
    GitHub live every 15 s while something renders and when the tab comes back, and
    flags a run that ended without its status landing.
14. **Hashtags are fixed**: `@brand #fyp #viral #foryou` (`"brand_handle"` in the
    story), plus `#shorts` on YouTube (`description_youtube` in the queue file).
    Any other tag in the story is dropped.

Run every check without rendering:

```bash
python3 engine.py stories/<id>.json --out out/ --check
python3 tests/test_gates.py        # proves each gate blocks what it should
```

### Story fields added

```json
"brand_handle": "@bmw",
"target_sec": [30, 40],
"clips": {
  "tnd-bmw": {"src": "clips/007/tnd-bmw.mp4", "search": "tomorrow never dies trailer",
              "youtube": "https://www.youtube.com/watch?v=...", "official": true,
              "brand": "BMW", "scene": "Q hands Bond the BMW 750", "credit": "TOMORROW NEVER DIES (1997), MGM"}
},
"photos": {
  "z3-press": {"src": "assets/007/z3.jpg", "url": "https://...", "credit": "PHOTO: BMW GROUP ARCHIVE"},
  "nyt-1995": {"src": "assets/007/nyt.jpg", "url": "https://...", "credit": "THE NEW YORK TIMES, 1995"}
},
"beats": [
  {"visual": "clip", "clip": "tnd-bmw", "find": "Your new BMW. Will you need collision coverage?"},
  {"visual": "photo", "photo": "z3-press", "headline": ["THE Z3 DEBUT"], "say": "..."},
  {"visual": "document", "photo": "nyt-1995", "highlight": [0.08, 0.30, 0.7, 0.05], "say": "..."},
  {"visual": "money", "figure": "bmw-promo", "backdrop": {"photo": "z3-press"}, "say": "..."},
  {"visual": "bars", "mode": "paid", "say": "..."},
  {"visual": "bars", "mode": "growth", "say": "..."}
]
```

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

A failed render marks the queue file `error` with the run link. A render stopped
by a check marks it `blocked` and lists every problem on the admin card.

## Posting

Finished episodes wait in `queue/` with `"status": "ready"`. Post one per day
to YouTube Shorts, Instagram Reels and Facebook Reels (TikTok too) using the
title and description exactly as written, then use **Mark posted** in the admin
(it writes the platform URLs and `"status": "posted"` into the queue file). See `MUSE-HANDOFF.md` for the full posting rules.
