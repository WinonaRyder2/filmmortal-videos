# Viral rules (built into the engine, so follow them in every story)

The engine prints a "VIRAL CHECK" warning whenever a story breaks one of these rules. Fix every warning before posting.

1. THE HOOK (first 0-3 s). Voice, big text and real footage all land on frame 0. The first line is the most shocking fact, under 3.5 s, e.g. "M&M's said no to the biggest movie ever." Never open with a logo, an intro or "In 1982...".
2. LENGTH: set by the number of brands (about 10 s per brand plus hook, setup, chart and end card). An 8-brand record episode runs about 80-100 s; a 2-brand story about 35 s.
3. PACE: the visuals change every 2-4 s. The check warns when one scene runs past 4.8 s.
4. RE-HOOK at about the halfway point: "Crazy part?" or "But here's the thing..."
5. REAL NUMBERS on screen (65%, $0, 11 years), always with a source in the description.
6. FOMO only when it's documented. Otherwise use a "made it iconic" story.
7. COMMENT PROMPT on screen near the payoff ("prompt" field), e.g. "Would YOU have said no? Comment below".
8. LOOP ENDING ("loop": true). The video ends mid-sentence ("Don't be the brand that said no. Like...") and that sentence finishes in the first line ("M&M's said no..."). The music doesn't fade out. Replays count as watch time.
9. FOLLOW CHIP on the end card ("next" field): "NEXT: TOP GUN x RAY-BAN · FOLLOW". Numbered series give people a reason to follow.
10. SHARE LINE: the first line of the caption ("share_line"), e.g. "Send this to someone who loves Reese's Pieces." On Instagram, DM sends are a top ranking signal.
11. PINNED COMMENT ("pinned_comment"): Muse pins it right after posting, e.g. "Which movie brand should we cover next? Top comment picks episode #3." Reply to early comments in the first hour.
12. TITLE: under 50 characters, a curiosity gap, plain words people actually use.
13. PRONUNCIATION: if a brand name sounds wrong, set "speak" with a phonetic spelling (the captions keep the real spelling). The engine never puts a sound effect over the hook's first word.
14. AFTER POSTING: read "Viewed vs swiped away" in YouTube Studio for every Short. If fewer than about 30% stay to watch, rewrite the hook for the next episodes.

# Real assets in every episode (required from episode 002)
15. PRODUCT PHOTO: run `python3 fetch_product.py <brand's official product page> assets/<ep>/product-<name>.png`. It grabs the brand's own photo and cuts out the background. Add it under "products" in the story with credit "PRODUCT PHOTO: <BRAND>". Use it in a "product" scene (who passed -> who said yes, the product slides in with a ring and label) and in a "statement" scene ("product": "<name>").
16. MOVIE / SHOW / GAME / MUSIC-VIDEO CLIPS: every episode needs at least 2 real clips, and one of them must show the product on screen (like E.T. pouring Reese's Pieces from the orange bag). Each shot is 4-8 s, used once, and plays with its ORIGINAL sound: the engine removes narration and music from clip beats by itself. Nobody downloads clips: give each one a "youtube" link, "search" words and a "find" line, and the render finds a copy it may download (the Internet Archive's copy of that YouTube video, archive trailers/commercials, Wikimedia, or a direct "url"), checks the line is in it, and logs it. Official uploads first (studio/franchise channel, the brand's own channel, trailers/EPKs; mark "official": true). Third-party uploads: 4-8 s and a narrated beat right before and after.

# Research and checks (required from episode 007)
17. RESEARCH FILE: one deep-research pass BEFORE scripting, trade sources first (Variety, Ad Age, Campaign, BBC, Guinness, brand annual reports, IRI/Nielsen for sales). stories/<id>.research.json holds the verdict, every figure per brand (tagged CASH / PROMO / VALUE / SALES, status confirmed / disputed / none, with a source), the scene list, the do-not-say list and the could-not-verify list (a famous number that traces to nothing checkable goes there, never in the script). Every number the episode says or shows must be in it. Fee graphics only for confirmed CASH figures.
18. EVERY BEAT HAS A REAL VISUAL: clip, photo, document, product photo or research chart. Text cards need a backdrop photo.
19. LENGTH: the story's "target_sec", worked out from the number of brands. Outside it, the render is blocked.
20. HASHTAGS: fixed by the engine, @brand #fyp #viral #foryou (+#shorts on YouTube). Set "brand_handle".
21. RUN THE CHECKS FIRST: python3 engine.py stories/<id>.json --out out/ --check. The Render button runs them too and won't render a blocked episode.

# v5 (from episode 007)
22. EACH BRAND GETS ITS SEGMENT: a 4-8 s clip of the product being used on screen (film scene first, the brand's tie-in ad only if no scene shows it), then the brand's card over that footage: "BRAND i OF n", name, product, status and the money tag.
23. MONEY WORDS: "PAID $X" only for a confirmed fee. A fee that's only reported is shown as "REPORTEDLY $X" with the tag "REPORTED, NOT CONFIRMED" and always said with "reportedly". No documented fee: "no fee on record" (never "paid nothing", "for free", "without a fee").
24. GROWTH CHART: added for any brand with a checked SALES figure.
25. VOICE: one natural take (Gemini voice "Charon", free tier), split into the beats; Kokoro is only the fallback.
26. HOUSE RULE (Sal, 2026-12-06): product placement is smart money that funds films. Never frame it as "selling out" (no "sellout", "sold out", "cash grab", "shill") in titles, hooks, descriptions or narration in our own voice: that's the insult aimed at our own customers, filmmakers and brands. Quoting a critics' nickname from the time as history ("Buy Another Day", 2002) is fine. The script check enforces it.


## Every ending (standing rule from Sal, Dec 2026)
Every episode closes by asking viewers to like, share and subscribe for more, and points to the filmmortal.com link in the description.

## Brand tags
Tag every brand with its real, verified @ account on every platform. Only brands: no actors, singers or movie accounts. List and rules: docs/BRAND-TAGS.md

## Never delete posts with views
Sal, 2026-12-23: do not delete any post, on any platform, that already has views. Fix the caption instead, or leave it up. Check the view count and tell Sal before suggesting any deletion.

Posts that already have a lot of views: do not edit or delete them at all.

## Viral hashtags on every upload
Sal, 2026-12-23: every upload, on every platform, gets viral hashtags. Instagram and TikTok allow 5 at most, so use #fyp #viral plus 3 about the video (the movie, the star, the topic). Example: #fyp #viral #topgun #tomcruise #movies
