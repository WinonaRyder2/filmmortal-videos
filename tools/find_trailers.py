"""EP016: list official-trailer uploads on the Internet Archive for each movie (short files only, never full films)."""
import json, urllib.parse, urllib.request
UA={"User-Agent":"FilmMortal/1.0 (info@webtronaut.com)"}
def g(u):
    try: return json.loads(urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=60).read())
    except Exception as e: return {"err":repr(e)[:90]}
M=["The Godfather","Die Hard","Die Hard 2","Indiana Jones and the Last Crusade","The Usual Suspects","Reservoir Dogs","X2","X-Men 2","Buried","Black Rain","From Here to Eternity","Superman II","Licence to Kill","Platoon","Apocalypse Now","Lethal Weapon 3","Ocean's Eleven","Four Rooms","WALL-E","Hocus Pocus","Fight Club","Pulp Fiction","The Big Lebowski","Scarface","Out of Sight","The Green Berets","Pork Chop Hill","Constantine","Natural Born Killers","The Deer Hunter","Taxi Driver","Full Metal Jacket","Inglourious Basterds","Dogma","Objective, Burma!","Rambo First Blood Part II","Rocky"]
for m in M:
    t=m.replace("'"," ").replace(","," ").replace("!","")
    q=f'title:("{t}") AND title:(trailer OR teaser OR "tv spot") AND mediatype:movies'
    u="https://archive.org/advancedsearch.php?"+urllib.parse.urlencode({"q":q,"rows":8,"output":"json"})+"&fl[]=identifier&fl[]=title&fl[]=item_size&fl[]=creator"
    r=g(u); print("==",m,r.get("response",{}).get("numFound"),r.get("err",""))
    for d in r.get("response",{}).get("docs",[]): print("  ",d["identifier"],"|",str(d.get("title"))[:80],"|",round(int(d.get("item_size",0))/1e6),"MB |",str(d.get("creator"))[:40])
