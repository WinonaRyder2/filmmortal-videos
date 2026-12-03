# Viral rules (built into the engine, so follow them in every story)

The engine prints a "VIRAL CHECK" warning whenever a story breaks one of these rules. Fix every warning before posting.

1. THE HOOK (first 0-3 s). Voice, big text and real footage all land on frame 0. The first line is the most shocking fact, under 3.5 s, e.g. "M&M's said no to the biggest movie ever." Never open with a logo, an intro or "In 1982...".
2. LENGTH: 30-40 s. The check warns above 45 s.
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
16. MOVIE / SHOW / GAME / MUSIC-VIDEO CLIPS: every episode needs at least 2 real clips, and one of them must show the product on screen (like E.T. pouring Reese's Pieces from the orange bag). Max 5 s each, about 15 s total. Save as clips/<ep>/<slot>.mp4 and reference them with "clip_slot" or a "clips" entry. Official sources first (studio channels, trailers, Movieclips). The Internet Archive works for older titles. Note: YouTube blocks downloads from servers, so Muse grabs YouTube clips in the browser.
