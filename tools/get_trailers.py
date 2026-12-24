"""EP016: fetch studio trailers / TV spots (under 6 minutes each) from the Internet Archive. Output is encrypted before upload."""
import json, os, subprocess, urllib.parse, urllib.request
UA={"User-Agent":"FilmMortal/1.0 (info@webtronaut.com)"}
def g(u):
    try: return json.loads(urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=60).read())
    except Exception as e: return {"err":repr(e)[:90]}
I="""superman2 in-shot-20250906-193946228
buried2 trailer-buried-sepolto
jerry JerryMaguireTrailer
patient the-english-patient-1996-trailer
rocky4 rocky-iv_202108
cobra cobra_202108
lucy pmlucy
gwtw gone-with-the-wind_202108
rain rain-trailer
wayne fort-apache-1948-official-trailer-john-wayne-henry-fonda-western-movie-hd
sinatra suddenly-1954-movie-trailer-frank-sinatra-sterling-hayden
hocus hocus-pocus-promo
viet 111-lc-51895""".split("\n")
os.makedirs("t",exist_ok=True)
for l in I:
    o,i=l.split(); m=g(f"https://archive.org/metadata/{i}"); fs=[]
    for f in m.get("files",[]):
        n=f["name"].lower(); L=str(f.get("length","0"))
        try: s=sum(float(x)*60**k for k,x in enumerate(reversed(L.split(":"))))
        except ValueError: s=0
        if n.endswith((".mp4",".m4v",".mov",".mkv",".webm",".mpg",".avi",".ia.mp4")) and int(f.get("size",0))<900e6 and s<5400: fs.append((int(f.get("height",0) or 0),int(f["size"]),f["name"]))
    if not fs: print("NOFILE",o,m.get("err","")); continue
    h,z,n=max(fs); p=f"t/{o}{os.path.splitext(n)[1]}"
    r=subprocess.run(["curl","-sSL","--retry","3","-m","600","-A",UA["User-Agent"],"-o",p,f"https://archive.org/download/{i}/"+urllib.parse.quote(n)]).returncode
    print("GOT",o,h,round(z/1e6),"MB",r,flush=True)
for q in ['title:("x2") AND title:(xmen OR "x-men") AND title:(2003)', 'title:("green berets") AND year:1968']:
    r=g("https://archive.org/advancedsearch.php?"+urllib.parse.urlencode({"q":q+" AND mediatype:movies","rows":7,"output":"json"})+"&fl[]=identifier&fl[]=title&fl[]=item_size")
    print("==",q[:60])
    for d in r.get("response",{}).get("docs",[]): print("  ",d["identifier"],"|",str(d.get("title"))[:80],"|",round(int(d.get("item_size",0))/1e6),"MB")
