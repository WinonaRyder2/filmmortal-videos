"""List free-to-use footage (Wikimedia Commons with its licence, Internet Archive with its rights field)."""
import json, urllib.parse, urllib.request
def g(u):
    try: return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "FilmMortal/1.0 (info@webtronaut.com)"}), timeout=60).read())
    except Exception as e: print("  err", repr(e)[:120]); return {}
for q in ["Casablanca 1942 trailer","From Here to Eternity trailer","Objective Burma trailer","Zippo lighter","Zippo","soldiers 1945 homecoming","Vietnam village burning 1965","cigarette lighter flame","Humphrey Bogart trailer","Bradford Pennsylvania"]:
    print("== commons", q)
    p = dict(action="query", format="json", generator="search", gsrsearch=q+" filetype:video", gsrnamespace=6, gsrlimit=6, prop="imageinfo", iiprop="url|size|extmetadata")
    for x in (g("https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode(p)).get("query",{}).get("pages",{}) or {}).values():
        i = x["imageinfo"][0]; print("  ", x["title"], f'{i.get("width")}x{i.get("height")} {i.get("duration",0):.0f}s', i["extmetadata"].get("LicenseShortName",{}).get("value"), i["url"])
for q in ['title:(casablanca) AND title:(trailer)','title:("from here to eternity")','title:(zippo)','title:(vietnam) AND zippo','title:(cam ne)','title:(soldiers) AND title:(cigarettes) AND collection:prelinger','title:(cigarette) AND collection:prelinger','title:("combat bulletin")','title:(troops) AND title:(home) AND year:1945']:
    print("== archive", q)
    u = "https://archive.org/advancedsearch.php?"+urllib.parse.urlencode({"q": q+" AND mediatype:movies", "rows": 8, "output": "json"})+"".join("&fl[]="+f for f in ("identifier","title","year","licenseurl","rights","creator"))
    for x in g(u).get("response",{}).get("docs",[]): print("  ", {k: str(v)[:110] for k, v in x.items()})
