# Long videos (16:9): one command
`edit.py` is the only file that changes per episode: footage list, which clip goes behind which spoken words, scenes with their own sound, big numbers.
Then `bash build.sh`: times it, mixes sound, renders only shots that changed, burns text only where there is text, joins without re-encoding. A small change to a 26 minute video takes about 4 minutes.
Trailers: `tools/get_trailers.py` (Internet Archive trailers and TV spots, encrypted in transit; keep raw clips out of this public repo). Check each file is the right movie before using it.
`cs.py` makes a check sheet with one frame of every shot. Look at all of it before sending.
