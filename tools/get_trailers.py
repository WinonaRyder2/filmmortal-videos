"""EP016: fetch studio trailers / TV spots (under 6 minutes each) from the Internet Archive. Output is encrypted before upload."""
import json, os, subprocess, urllib.parse, urllib.request
UA={"User-Agent":"FilmMortal/1.0 (info@webtronaut.com)"}
def g(u):
    try: return json.loads(urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=60).read())
    except Exception as e: return {"err":repr(e)[:90]}
I="""godfather50 the-godfather-50th-anniversary-trailer
godfather the-godfather-trailer
diehard 1988-die-hard
diehard-b acebf5b8074390027420543b2a9a360b
diehard-c die-hard-1988-trailer-1-movieclips-classic-trailers_202204
diehard2 die-hard-2-vhs
suspects the-usual-suspects_202607
reservoir reservoir.dogs.1992.trailer.us
reservoir-b reservoir-dogs_1992_720p_trailer
buried buried-trailer-new
blackrain black-rain-1989-240p-trailer
eternity FromHereToEternityTrailer
platoon platoon-1987-tv-spot
apocalypse apocalypse-now_202109
apocalypse-b apocalypsenowreduxtrailer
lethal3 01-lethal-weapon-3
fourrooms four-rooms-1995
walle wall-e-official-trailer-2008-
fightclub fight-club.mov
pulp pulp-fiction-1994-official-trailer-hd
lebowski TheBigLebowskiTrailer
scarface scarface-1983-teaser-trailer
deerhunter deer-hunter
taxi 1976-taxi-driver
fmj vm429709
basterds inglourious-basterds-GOST-trailer
burma ObjectiveBurmaTrailer
nbk naturalbornkillersausvhsteasertrailer1995""".split("\n")
os.makedirs("t",exist_ok=True)
for l in I:
    o,i=l.split(); m=g(f"https://archive.org/metadata/{i}"); fs=[]
    for f in m.get("files",[]):
        n=f["name"].lower(); L=str(f.get("length","0"))
        try: s=sum(float(x)*60**k for k,x in enumerate(reversed(L.split(":"))))
        except ValueError: s=0
        if n.endswith((".mp4",".m4v",".mov",".mkv",".webm",".mpg",".avi",".ia.mp4")) and int(f.get("size",0))<450e6 and s<360: fs.append((int(f.get("height",0) or 0),int(f["size"]),f["name"]))
    if not fs: print("NOFILE",o,m.get("err","")); continue
    h,z,n=max(fs); p=f"t/{o}{os.path.splitext(n)[1]}"
    r=subprocess.run(["curl","-sSL","--retry","3","-m","600","-A",UA["User-Agent"],"-o",p,f"https://archive.org/download/{i}/"+urllib.parse.quote(n)]).returncode
    print("GOT",o,h,round(z/1e6),"MB",r,flush=True)
for q in ['title:(indiana jones crusade) AND title:(trailer OR spot OR promo OR teaser)','title:(x2 OR "x-men united" OR "x-men 2") AND title:(trailer OR spot) AND title:(men)','title:(hocus pocus) AND title:(1993)','title:(oceans eleven) OR title:("ocean s eleven" trailer)','title:("superman ii") AND title:(trailer OR spot)','title:(licence OR license) AND title:("to kill") AND title:(1989 OR trailer OR spot)','title:("black rain") AND title:(1989 OR spot OR trailer)','title:("usual suspects")','title:(buried) AND title:(ryan reynolds OR 2010)','title:("out of sight") AND title:(trailer OR 1998)','title:(constantine) AND title:(2005 OR trailer)','title:("green berets") AND title:(1968 OR trailer)','title:("sin city") AND title:(trailer)','title:("thelma") AND title:(trailer)','title:("cool hand luke" OR "easy rider" OR "goodfellas") AND title:(trailer)','title:(zippo) AND title:(commercial OR ad OR 1950s)','title:("lost highway" OR "true romance" OR "heat 1995") AND title:(trailer)','title:(maverick OR "top gun") AND title:(1986) AND title:(trailer)']:
    r=g("https://archive.org/advancedsearch.php?"+urllib.parse.urlencode({"q":q+" AND mediatype:movies","rows":7,"output":"json"})+"&fl[]=identifier&fl[]=title&fl[]=item_size")
    print("==",q[:60])
    for d in r.get("response",{}).get("docs",[]): print("  ",d["identifier"],"|",str(d.get("title"))[:80],"|",round(int(d.get("item_size",0))/1e6),"MB")
