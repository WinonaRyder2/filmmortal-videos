# Filmmortal "Placement Files": what Muse needs to do

## MAKING AN EPISODE (from v5, Sal 2026-12-06): 3 steps, nothing else

1. **Start it.** Admin → Videos → "New episode from a topic". Type the film/show and year, e.g.
   `Die Another Day (2002)`, and press **Make episode**. The engine researches the brands and the money (every
   number checked on its source page), picks the brands that are really on screen, writes the script and
   chooses one YouTube video per brand. This takes about 10-15 minutes. Nothing for you to do meanwhile.
2. **Save the videos it lists.** The card turns amber: **"Needs clips"**, with one row per video (brand, YouTube
   link, file name). For each row: save that exact YouTube video as an mp4 (best quality you can get, 720p or
   better), upload it to Google Drive or Dropbox, set sharing to **"Anyone with the link"**, paste the share link
   into the row's box and press **Save**. Don't trim or edit the video: the engine finds the exact seconds
   where the product is on screen by itself.
3. **Render.** When every row has a link, press **"Clips saved: render"**. The card shows progress and turns
   green ("ready") with the finished mp4. Then post it as below.

If a card says **blocked**, open it: it lists exactly what's wrong in plain words. If it's a video link that
won't open, fix the sharing setting and press "Try render again". Anything else: send the list to Sal/Claude.

You never write scripts, research files or JSON by hand. Voice (Charon), music, captions, charts, brand cards
and hashtags are all done by the engine.

---

The engine makes every video on its own: research notes, script, voice, music,
graphics, captions and the finished file. **Muse only uploads.**

## What the engine drops in the queue

For every episode, two files with the same name:

- `001-et-reeses-pieces.mp4`: the finished vertical video (1080x1920, 30 fps, about 45 s, loudness set to -14 LUFS)
- `001-et-reeses-pieces.json`: everything needed to post it:

```json
{
  "id": "001-et-reeses-pieces",
  "file": "001-et-reeses-pieces.mp4",
  "title": "Spielberg Wanted M&M's in E.T. Mars Said No.",
  "description": "...full caption with link and hashtags...",
  "hashtags": ["#ET", "#ProductPlacement", "..."],
  "platforms": ["youtube_shorts", "facebook_reels", "instagram_reels"],
  "contains_ai_voice": true,
  "status": "ready"
}
```

## Muse's job (the minimum)

1. Find queue items with `"status": "ready"`, oldest first.
2. Post **one per day** to the Filmmortal accounts:
   - YouTube: upload as a Short. Use `title` as the title and `description_youtube` as the description (it's the same text plus #shorts).
   - Instagram: post as a Reel. Use `description` as the caption.
   - Facebook: post as a Reel on the Filmmortal page. Use `description` as the caption.
3. Upload the mp4 exactly as it is. Do not trim it, add music, add a filter or re-caption it. The audio is already mixed and the captions are burned in.
4. Write back to the same JSON: set `"status": "posted"` and add
   `"posted": {"youtube": "<url>", "instagram": "<url>", "facebook": "<url>", "at": "<ISO time>"}`.
   If a platform fails, set `"status": "error"` and add `"error": "<what happened>"`. Don't retry the same file more than twice.

## Rules

- Never post the same `id` twice on the same platform.
- Don't change titles or descriptions. They are written to match real search terms and they carry the sources.
- Leave the "altered or synthetic content" box OFF. The narration voice is AI, but the videos show no real people and no realistic fake events. If a platform asks directly about an AI voice, answer yes.

## Optional, later: Flow b-roll

If you want cinematic background shots from the Pro Flow account, Muse can generate them in batches and drop them into `broll/<theme>/` (for example `broll/candy/`, `broll/cars/` or `broll/studio-night/`). They should be vertical 9:16 clips, 4–8 seconds long, with no real people, no logos and no movie imagery. The engine can then pick from that library. The videos work without it.


## HASHTAG POLICY (hardcoded, Sal 2026-12-03, narrowed to VIRAL ONLY by Sal 2026-12-04 — do not deviate)

Every episode, every platform: the caption's hashtag line is ONLY the brand's @ handle plus the viral reach block. Nothing else. No subject tags.
- All platforms: @<brand> #fyp #viral #foryou
- YouTube adds #shorts: @<brand> #fyp #viral #foryou #shorts
NEVER add subject tags (no #topgun, no #sneakers, no #movies), never vanity tags (#Filmmortal, #ProductPlacement), never the artist/brand name as a hashtag. Sal narrowed this on 2026-12-04 ("Viral hashtags only") after EP004's viral-only-style performance; EP005 shipped with the viral-only line.

## MONEY CARD WIDTH (fixed in the engine, 2026-12-06)

The money scene now fits "big" to the safe width on its own, and every scene is test-drawn before the render: anything touching the left or right edge blocks the render (that is how EP005's "$1.5B" crop would be caught). Write the figure the normal way ("$1.5B"); it comes from the research file via `"figure"`.

## AUTOPILOT (Sal, 2026-12-06)

New episodes start from a topic: admin → "New episode from a topic" → Make episode. The engine researches (every number checked on its source page), writes the research file and script, finds clips and photos, checks and renders. Nobody writes research files or scripts by hand anymore; a hand-written story still works the old way.

## FROM EPISODE 007: research file + checks (Sal, 2026-12-06)

Every new episode needs `stories/<id>.research.json` (verdict, every figure tagged CASH / PROMO / VALUE / SALES with status and source, scene list, do-not-say list). The Render button runs the checks first; a blocked episode shows the list of problems on its admin card and nothing is rendered. Clips play with their own sound, 4-8 s each, no narration over them. Clips: since v5 Muse saves the exact YouTube videos the engine lists (step 2 at the top); the render finds the product moment inside each one and logs it in `clips/<ep>/clip-log.json`. Hashtags are fixed by the engine (@brand #fyp #viral #foryou, +#shorts on YouTube). Status (started / checked / landed / blocked) is pushed to the admins by the run itself. Full details in README "One click".
