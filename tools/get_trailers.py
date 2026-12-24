"""EP016: fetch studio trailers / TV spots (under 6 minutes each) from the Internet Archive. Output is encrypted before upload."""
import json, os, subprocess, urllib.parse, urllib.request
UA={"User-Agent":"FilmMortal/1.0 (info@webtronaut.com)"}
def g(u):
    try: return json.loads(urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=60).read())
    except Exception as e: return {"err":repr(e)[:90]}
I="""superman2 in-shot-20250906-193946228
outofsight 1998-out-of-sight-movie-promo
lastcrusade youtube-p1yPX8Gpa6E
truerom true-romance.-title-28
coolhand cool-hand-luke-1967_202109
constfeat youtube-1UAXH22qJII
ltkset youtube-jEvB0fiYf10
hocusend 20261025_20261025_1154""".split("\n")
os.makedirs("t",exist_ok=True)
for l in I:
    o,i=l.split(); m=g(f"https://archive.org/metadata/{i}"); fs=[]
    for f in m.get("files",[]):
        n=f["name"].lower(); L=str(f.get("length","0"))
        try: s=sum(float(x)*60**k for k,x in enumerate(reversed(L.split(":"))))
        except ValueError: s=0
        if n.endswith((".mp4",".m4v",".mov",".mkv",".webm",".mpg",".avi",".ia.mp4")) and int(f.get("size",0))<900e6 and s<900: fs.append((int(f.get("height",0) or 0),int(f["size"]),f["name"]))
    if not fs: print("NOFILE",o,m.get("err","")); continue
    h,z,n=max(fs); p=f"t/{o}{os.path.splitext(n)[1]}"
    r=subprocess.run(["curl","-sSL","--retry","3","-m","600","-A",UA["User-Agent"],"-o",p,f"https://archive.org/download/{i}/"+urllib.parse.quote(n)]).returncode
    print("GOT",o,h,round(z/1e6),"MB",r,flush=True)
for q in ['title:(buried) AND title:(trailer OR clip) AND year:2010', 'title:(buried) AND (reynolds)', 'title:("indiana jones") AND title:(trailer)', 'title:("last crusade") AND title:(1989 OR trailer OR spot OR promo)', 'title:("x-men") AND title:(trailer) AND title:(2 OR united)', 'title:("hocus pocus") AND title:(trailer OR spot OR promo OR commercial)', 'title:("ocean") AND title:(eleven) AND title:(trailer OR spot OR promo)', 'title:("superman") AND title:(II) AND title:(trailer OR teaser)', 'title:(licence OR license) AND title:(kill) AND title:(tv OR spot OR teaser)', 'title:("black rain") AND title:(douglas OR tv OR spot)', 'title:(gable) AND title:(trailer)', 'title:("gone with the wind") AND title:(trailer)', 'title:(crawford) AND title:(trailer)', 'title:("gary cooper") AND title:(trailer)', 'title:("grand hotel" OR "san francisco" OR "saratoga" OR "test pilot" OR "boom town") AND title:(trailer)', 'title:(sinatra) AND title:(trailer)', 'title:("i love lucy") AND title:(philip morris OR commercial OR cigarette)', 'title:("john wayne") AND title:(trailer)', 'title:(fargo) AND title:(trailer)', 'title:("jerry maguire") AND title:(trailer)', 'title:("english patient") AND title:(trailer)', 'title:("superman") AND title:(marlboro)', 'title:("rocky iv") AND title:(trailer)', 'title:(cobra) AND title:(1986) AND title:(trailer)', 'title:(vietnam) AND title:(marines) AND collection:FedFlix', 'title:("strategic hamlet" OR "search and destroy") AND title:(vietnam)']:
    r=g("https://archive.org/advancedsearch.php?"+urllib.parse.urlencode({"q":q+" AND mediatype:movies","rows":7,"output":"json"})+"&fl[]=identifier&fl[]=title&fl[]=item_size")
    print("==",q[:60])
    for d in r.get("response",{}).get("docs",[]): print("  ",d["identifier"],"|",str(d.get("title"))[:80],"|",round(int(d.get("item_size",0))/1e6),"MB")
