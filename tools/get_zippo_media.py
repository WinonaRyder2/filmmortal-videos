"""EP016: freely licensed Zippo photos (Commons category + search) and 1930s public-domain film."""
import json, os, re, subprocess, urllib.parse, urllib.request
UA={"User-Agent":"FilmMortal/1.0 (info@webtronaut.com)"}
def g(u):
    try: return json.loads(urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=60).read())
    except Exception as e: print("ERR",repr(e)[:120]); return {}
os.makedirs("t",exist_ok=True); cred={}; T={}
C="https://commons.wikimedia.org/w/api.php?"
cats=["Category:Zippo","Category:Zippo lighters","Category:Zippo/Case Museum"]; seen=set()
while cats:
    c=cats.pop(0)
    if c in seen or len(seen)>25: continue
    seen.add(c)
    for m in g(C+urllib.parse.urlencode(dict(action="query",format="json",list="categorymembers",cmtitle=c,cmlimit=200))).get("query",{}).get("categorymembers",[]):
        if m["ns"]==14: cats.append(m["title"])
        elif m["ns"]==6: T[m["title"]]=1
for q in ["Zippo","Zippo lighter flame","Bradford Pennsylvania Main Street"]:
    for m in g(C+urllib.parse.urlencode(dict(action="query",format="json",list="search",srsearch=q,srnamespace=6,srlimit=40))).get("query",{}).get("search",[]):
        if re.search("zippo|bradford",m["title"],re.I): T[m["title"]]=1
print("titles",len(T)); L=list(T)[:110]
for a in range(0,len(L),40):
    for x in g(C+urllib.parse.urlencode(dict(action="query",format="json",titles="|".join(L[a:a+40]),prop="imageinfo",iiprop="url|size|extmetadata|mime",iiurlwidth=1920))).get("query",{}).get("pages",{}).values():
        if "imageinfo" not in x: continue
        i=x["imageinfo"][0]
        if i["mime"] not in("image/jpeg","image/png") or i["width"]<800 or len(cred)>=60: continue
        o=f"t/p{len(cred):02d}.jpg"; subprocess.run(["curl","-sSL","-m","120","-A",UA["User-Agent"],"-o",o,i.get("thumburl") or i["url"]])
        e=i["extmetadata"]; cred[o]=dict(title=x["title"],license=e.get("LicenseShortName",{}).get("value",""),author=re.sub("<[^>]+>","",e.get("Artist",{}).get("value",""))[:80],page=i.get("descriptionurl")); print("GOT",o,x["title"],cred[o]["license"],i["width"],flush=True)
for i,o in [("gov.fdr.257","fdr"),("Alchemis1940","hollywood40")]:
    m=g(f"https://archive.org/metadata/{i}"); f=[x for x in m.get("files",[]) if x["name"].lower().endswith(".mp4") and int(x.get("size",0))<700e6]
    if f:
        x=max(f,key=lambda x:int(x["size"])); subprocess.run(["curl","-sSL","-m","900","-A",UA["User-Agent"],"-o",f"t/{o}.mp4",f"https://archive.org/download/{i}/"+urllib.parse.quote(x["name"])]); print("GOT",o,x["size"])
json.dump(cred,open("t/credits.json","w"),indent=1)
