import os
R = "/home/claude/filmmortal-videos"
EP = 13; SPELL = {"volleyball": "volleyballs", "Castaway": "Cast Away"}; VOICE = os.path.join(R, "voice/013-algieba.wav"); WORDS = os.path.join(R, "voice/013-words.json")
C = "clips/013/"
WM = {"h": .87}   # crop above the channel watermark
SRC = {
 "trailer": dict(f=C+"trailer.mp4", box=(1480,1080,220,0)), "meet": dict(f=C+"meet-wilson.mp4", opt=dict(gamma=1.1)),
 "crash": dict(f=C+"crash.mp4", opt=dict(gamma=1.6)), "out": dict(f=C+"crash-outside.mp4", opt=dict(gamma=1.5, **WM)),
 "lose": dict(f=C+"lose-wilson.mp4", opt=WM), "drift": dict(f=C+"wilson-drift.mp4"), "ship": dict(f=C+"ship-rescue.mp4"),
 "home": dict(f=C+"homecoming.mp4", opt=dict(gamma=1.4)), "bowl": dict(f=C+"superbowl.mp4"),
 "story": dict(f=C+"fedex-story.mp4", box=(1360,790,80,143), opt=dict(gamma=1.25)), "open": dict(f=C+"opening.mp4", opt=dict(gamma=1.1)),
 "end": dict(f=C+"ending.mp4", opt=dict(h=.93)), "boxes": dict(f=C+"boxes-washed-up.mp4"),
}
HAVE_BOXES = os.path.exists("/home/claude/filmmortal-videos/clips/013/boxes-washed-up.mp4")
LINES = {0:[(17.68,19.64),(20.22,22.16),(22.75,24.2)],1:[(25.28,26.35),(26.86,29.71)],2:[(30.39,31.47),(32.05,35.27)],3:[(36.12,37.25)],4:[(38.18,39.43)],
 5:[(40.5,42.38)],6:[(43.47,46.02)],7:[(47.12,49.64)],8:[(50.56,51.43),(52.35,54.45)],9:[(55.45,56.48),(57.22,58.29)],10:[(59.5,60.9),(61.81,62.83),(63.67,64.16)],
 11:[(65.18,66.36),(67.07,68.13)],12:[(69.13,70.51),(71.62,72.78)],13:[(73.73,75.07),(76.0,77.54),(78.59,79.43),(80.15,82.67)],14:[(83.65,85.71),(86.45,87.7),(88.57,89.81)],
 15:[(90.61,93.51)],16:[(94.41,95.35),(96.24,97.81)],17:[(98.93,100.84),(101.75,102.46)],18:[(103.42,105.13)],19:[(106.45,110.38),(111.04,112.52)],20:[(113.56,117.47)],
 21:[(121.57,124.15)],22:[(125.02,127.49),(128.43,130.64),(131.2,131.66)],23:[(132.66,137.92)],24:[(138.83,140.2)],25:[(141.08,142.92),(143.56,144.23)],
 26:[(145.25,149.54),(150.47,150.95),(151.78,153.83)],27:[(154.84,157.08),(157.82,158.41),(159.39,161.59)],28:[(162.63,164.01),(164.97,166.0)]}
SEQ = [
 dict(line=0, lead=.35, tail=.5, under=.5, shots=[("", "out", 116.0, dict(cx=.5)), ("FedEx said", "trailer", 53.1, dict(fit=1, gamma=1.25)) if 0 else ("said", "trailer", 53.1, dict(fit=1, gamma=1.25)), ("and", "out", 80.75, dict(cx=.55))],
      big=[("zero", "$0", "WHAT FEDEX PAID FOR THIS SCENE")]),
 dict(line=1, label="CHUCK NOLAND", shots=[("", "story", 29.0, dict(cx=.6)), ("works", "story", 18.6, dict(cx=.62)), ("lives", "trailer", 5.2, dict(cx=.5, gamma=1.5))]),
 dict(line=2, label="CHRISTMAS EVE", tail=.4, shots=[("", "trailer", 33.0, dict(gamma=1.25)), ("woman", "trailer", 36.0, dict(gamma=1.25, cx=.6))]),
 dict(line=3, label="THE AIRPORT", shots=[("", "trailer", 45.0, dict(gamma=1.5, cx=.55))]),
 dict(line=4, label="FEDEX FLIGHT", lead=.3, tail=1.4, under=.3, shots=[("", "trailer", 53.0, dict(fit=1, gamma=1.25))]),
 dict(clip=1, label="THE CRASH", gain=.15, shots=[("out", 1.2, 2.4, dict(gamma=1.7)), ("trailer", 62.6, 1.3, dict(gamma=1.6)), ("out", 12.3, 1.2, dict(gamma=1.7)),
      ("out", 23.2, 2.2, dict(gamma=1.3, cx=.45)), ("out", 81.0, 2.8, dict(cx=.62)), ("out", 115.6, 2.35, dict(cx=.42)) ]),
 dict(line=5, label="WASHED ASHORE", tail=.9, shots=[("", "trailer", 85.95, dict(cx=.45)), ("empty", "trailer", 94.15, dict(fit=1))]),
 dict(line=6, label="FEDEX BOXES", tail=.6, shots=[("", "boxes", 30.0)] if HAVE_BOXES else [("", "meet", 12.0, dict(z=1.8, cx=.17, cy=.82)), ("wash", "meet", 17.3, dict(speed=.3))]),
 dict(line=7, label="WILSON", shots=[("", "meet", 17.3, dict(speed=.25, z=1.3, cx=.5, cy=.8)), ("Wilson", "meet", 70.2, dict(cx=.5))]),
 dict(line=8, label="WILSON", tail=.5, shots=[("", "meet", 40.2, dict(cx=.5)), ("bloody", "meet", 110.5, dict(cx=.45)), ("face", "meet", 126.5, dict(cx=.45))]),
 dict(line=9, label="WILSON", tail=.5, shots=[("", "meet", 131.0, {}), ("only", "meet", 139.0, dict(cx=.42))]),
 dict(clip=1, label="FIRE", gain=.14, shots=[("meet", 329.0, 7.0, dict(cx=.55))], quote=[(1.0, 4.2, "“Look what I have created!”"), (4.4, 6.9, "“I have made fire!”")]),
 dict(line=10, label="FOUR YEARS LATER", tail=.35, shots=[("", "lose", 9.4, dict(cx=.7)), ("builds", "lose", .4, dict(cx=.5)), ("leaves", "lose", 5.0, dict(cx=.6))]),
 dict(line=11, label="WILSON", tail=.4, shots=[("", "drift", 26.2, dict(z=1.5, cx=.55, cy=.55)), ("loses", "drift", 28.4, dict(z=3.2, cx=.637, cy=.56, to=(.69, .565)))]),
 dict(clip=1, label="“WILSON!”", gain=.13, audio=("lose", 108.6), quote=[(.6, 3.6, "“I'm sorry!”"), (4.4, 9.5, "“I'm sorry, Wilson!”"), (10.2, 13.2, "“Wilson!”")], shots=[
      ("lose", 25.2, 1.3, dict(cx=.55)), ("lose", 49.1, 1.4, dict(z=3.4, cx=.648, cy=.5, to=(.667, .47))), ("lose", 56.0, 1.7, dict(z=1.9, cx=.54, cy=.5)),
      ("lose", 22.7, 1.0, dict(z=3.2, cx=.6, cy=.63)), ("drift", 36.9, 1.4, dict(cx=.68)), ("lose", 50.9, 1.0, dict(z=3.2, cx=.697, cy=.51)), ("lose", 52.4, 1.35, dict(cx=.6)),
      ("drift", 28.7, 1.25, dict(z=3.4, cx=.64, cy=.565, to=(.69, .565))), ("drift", 45.9, 1.6, dict(cx=.6)), ("drift", 29.9, .9, dict(z=3.2, cx=.72, cy=.54))]),
 dict(line=12, label="RESCUED", tail=.5, under=.6, shots=[("", "drift", 113.0, dict(gamma=1.3, cx=.6)), ("cargo", "ship", 21.8, dict(cx=.62))]),
 dict(clip=1, label="RESCUED", gain=.1, shots=[("ship", 83.6, 2.6, dict(cx=.45)), ("ship", 88.0, 1.5, dict(cx=.4)), ("ship", 92.0, 1.7, dict(cx=.55))]),
 dict(line=13, label="HOME", tail=.3, shots=[("", "home", .3, {}), ("and", "home", 152.0, dict(cx=.55, push=0)), ("That's", "home", 140.2, dict(cx=.42)), ("real", "home", 141.2, dict(z=1.35, cx=.42, cy=.42))]),
 dict(clip=1, label="FRED SMITH", gain=.14, shots=[("home", 141.0, 5.0, dict(cx=.42, push=0))], quote=[(1.0, 5.0, "“FedEx lost five of our sons.”")]),
 dict(line=14, label="THE LAST BOX", shots=[("", "end", 34.4, dict(cx=.68)), ("angel", "end", 36.4, dict(z=2.1, cx=.72, cy=.36)), ("He", "end", 11.0, dict(cx=.5))]),
 dict(line=15, label="THE NOTE", tail=.8, shots=[("", "end", 18.5, dict(z=1.35, cx=.55, cy=.4))]),
 dict(line=16, label="ALL THE TIME IN THE WORLD", tail=.9, shots=[("", "end", 146.0, dict(cx=.42)), ("all", "end", 123.0, dict(cx=.42))]),
 dict(line=17, label="THE DEAL", tail=.7, shots=[("", "open", 55.0, dict(cx=.42)), ("Zero", "open", 49.6, dict(cx=.35))], big=[("Zero", "$0", "WHAT FEDEX PAID")]),
 dict(line=18, label="WILSON", tail=.4, shots=[("", "meet", 126.3, dict(cx=.42))], big=[("", "FREE", "BALLS GIVEN BY WILSON")]),
 dict(line=19, label="BOX OFFICE", shots=[("", "open", 15.5, dict(fit=1)), ("on", "open", 8.0, dict(cx=.75))], big=[("$429", "$429.6M", "BOX OFFICE"), ("on", "$90M", "BUDGET")]),
 dict(line=20, label="FEDEX", shots=[("", "open", 146.0, dict(cx=.42)), ("saw", "open", 150.0, dict(cx=.45))], big=[("54", "54M", "PEOPLE SAW THE BRAND, FEDEX SAYS")]),
 dict(line=21, label="FEDEX", tail=.5, shots=[("", "open", 63.0, dict(cx=.45))], big=[("jumped", "+30%", "JOB APPLICATIONS, REPORTEDLY")]),
 dict(line=22, label="WILSON", tail=.4, shots=[("", "meet", 139.2, dict(cx=.42)), ("more", "meet", 141.5, dict(z=1.4, cx=.42, cy=.5))], big=[("11", "11 MIN", "WILSON'S SCREEN TIME"), ("21", "21+ ADS", "WORTH OF TV TIME, FREE")]),
 dict(line=23, label="THE REAL BALL", tail=.4, shots=[("", "meet", 134.0, dict(cx=.5)), ("sold", "meet", 137.0, dict(cx=.4))], big=[("sold", "$308K", "SOLD AT AUCTION, 2021")]),
 dict(line=24, label="DR PEPPER", shots=[("", "home", 6.0, dict(cx=.42))]),
 dict(clip=1, label="DR PEPPER", gain=.12, shots=[("home", 14.8, 4.4, dict(cx=.42))], quote=[(.8, 4.4, "“One Dr. Pepper. Two cups of ice.”")]),
 dict(line=25, label="SUPER BOWL AD", tail=.3, shots=[("", "bowl", 7.2, {}), ("Super", "bowl", 13.8, {})]),
 dict(clip=1, label="SUPER BOWL AD", gain=.13, shots=[("bowl", 30.4, 6.2, {})], quote=[(.2, 3.4, "“What's in the package?”"), (3.8, 6.2, "“A satellite phone, GPS...”")]),
 dict(line=26, label="FEDEX REVENUE", tail=.3, shots=[("", "story", 169.0, dict(cx=.7, gamma=1.6)), ("This", "open", 52.6, dict(cx=.6))], chart=[("Cast Away year", 20.1, "$20.1B"), ("This year", 94.7, "$94.7B")]),
 dict(line=27, label="FRED SMITH", tail=.3, shots=[("", "home", 140.0, dict(cx=.42, z=1.2, cy=.42)), ("welcomed", "home", 160.0, dict(cx=.55, push=0))], big=[("", "1944–2025", "FOUNDER OF FEDEX")]),
 dict(line=28, tail=.8, end=1, shots=[("", "end", 130.0, {})]),
]
