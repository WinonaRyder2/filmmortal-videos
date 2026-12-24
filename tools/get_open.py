"""Download free-to-use footage only (public domain / CC0) for EP016."""
import json, os, subprocess, urllib.parse, urllib.request
H={"User-Agent":"FilmMortal/1.0 (info@webtronaut.com)"}
os.makedirs("open",exist_ok=True)
def get(u,o):
    r=subprocess.run(["curl","-sSL","--retry","3","-m","900","-A",H["User-Agent"],"-o",o,u]); print(o,r.returncode,os.path.exists(o) and os.path.getsize(o),flush=True)
get("https://upload.wikimedia.org/wikipedia/commons/b/b3/Casablanca_trailer_%281942%29.webm","open/casablanca-trailer.webm")
for i,o in [("gov.dod.dimoc.20295","ww2a"),("gov.dod.dimoc.20297","ww2b"),("111-adc-3230","troops"),("LuckyStr1948","luckyad"),("lv_0_20260609192924","zippotricks"),("CasablancaTrailer","casablanca2")]:
    m=json.loads(urllib.request.urlopen(urllib.request.Request(f"https://archive.org/metadata/{i}",headers=H),timeout=60).read())
    print(i,{k:str(m["metadata"].get(k))[:250] for k in("title","creator","licenseurl","rights","description")})
    f=[x for x in m["files"] if x["name"].lower().endswith((".mp4",".mpeg",".mpg",".webm",".mov")) and int(x.get("size",0))<700e6]
    f.sort(key=lambda x:(x["name"].lower().endswith(".mp4"),int(x.get("height",0) or 0),int(x["size"])),reverse=True)
    if f: x=f[0]; get(f"https://archive.org/download/{i}/"+urllib.parse.quote(x["name"]),f"open/{o}{os.path.splitext(x['name'])[1]}")
