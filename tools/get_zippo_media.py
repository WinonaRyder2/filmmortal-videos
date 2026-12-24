"""EP016: freely licensed Zippo photos, a real click recording, 1930s public-domain film. Writes credits.json."""
import json, os, re, subprocess, urllib.parse, urllib.request
UA={"User-Agent":"FilmMortal/1.0 (info@webtronaut.com)"}
def g(u):
    try: return json.loads(urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=60).read())
    except Exception as e: print("ERR",repr(e)[:90]); return {}
os.makedirs("t",exist_ok=True); cred={}; n=0
def dl(u,o): return subprocess.run(["curl","-sSL","--retry","3","-m","600","-A",UA["User-Agent"],"-o",o,u]).returncode
for q,k in [("Zippo lighter","bitmap"),("Zippo museum Bradford","bitmap"),("Zippo Vietnam lighter","bitmap"),("Zippo 1930s OR 1940s lighter","bitmap"),("Zippo car","bitmap"),("Zippo factory Bradford Pennsylvania","bitmap"),("Zippo","audio"),("lighter click sound","audio"),("cigarette lighter","audio"),("lighter flame dark","video"),("Feuerzeug Zippo","video"),("Zippo lighter opening","video")]:
    p=dict(action="query",format="json",generator="search",gsrsearch=f"{q} filetype:{k}",gsrnamespace=6,gsrlimit=14,prop="imageinfo",iiprop="url|size|extmetadata|mime",iiurlwidth=2400)
    for x in (g("https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode(p)).get("query",{}).get("pages",{}) or {}).values():
        t=x["title"]; i=x["imageinfo"][0]; L=i["extmetadata"].get("LicenseShortName",{}).get("value","")
        if t in [c["title"] for c in cred.values()]: continue
        if k=="bitmap" and (not re.search("zippo",t,re.I) or i.get("width",0)<900): continue
        n+=1; o=f"t/z{n:02d}_{k}."+("jpg" if k=="bitmap" else i["url"].split("?")[0].rsplit(".",1)[-1])
        if i.get("size",0)>120e6 and k!="bitmap": continue
        dl(i.get("thumburl") if k=="bitmap" and i.get("width",0)>2400 else i["url"],o)
        cred[o]=dict(title=t,license=L,author=re.sub("<[^>]+>","",i["extmetadata"].get("Artist",{}).get("value",""))[:80],page=i.get("descriptionurl")); print("GOT",o,t,L,i.get("width"),i.get("duration",""),flush=True)
for q in ['title:(depression) AND year:[1930 TO 1938] AND (collection:prelinger OR collection:newsandpublicaffairs OR collection:FedFlix)','title:(zippo) AND mediatype:audio','title:(hollywood) AND year:[1934 TO 1941] AND collection:prelinger','title:(tokyo) AND collection:prelinger','title:("factory" OR "machine shop") AND year:[1934 TO 1942] AND collection:prelinger']:
    m="" if "mediatype" in q else " AND mediatype:movies"
    r=g("https://archive.org/advancedsearch.php?"+urllib.parse.urlencode({"q":q+m,"rows":6,"output":"json"})+"&fl[]=identifier&fl[]=title&fl[]=year&fl[]=licenseurl"); print("==",q[:60])
    for d in r.get("response",{}).get("docs",[]): print("  ",d)
json.dump(cred,open("t/credits.json","w"),indent=1)
