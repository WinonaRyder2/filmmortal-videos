import json,re,difflib,random,subprocess,os,sys
R='/home/claude/z/';V='/home/claude/filmmortal-videos/voice/016-'
# file, label, clean ranges (seconds)
def rg(s):return [tuple(map(float,x.split('-'))) for x in s.split()]
F=dict(
gf=('tr/godfather.mp4','THE GODFATHER  1972',rg('3-5 7.2-8.5 10.2-12.4 16.6-20 24.2-26.4 31.6-33 33.2-36.4 42-43.2 43.4-45.6 49.4-53 55.4-57.4 61.4-62.6 62.8-66.4 72-74 74.6-76.8 79.4-81.8 82-84.8 85.4-87.8 88-92 92.8-94.8 100.2-102.6')),
dh=('tr/diehard-c.mp4','DIE HARD  1988',rg('2-5 6-8 8.2-10 12-14 14.2-18 18.2-22 22.2-24.8 26-30 30.4-35 36-41 41.4-46 46.4-51 51.4-55 55.4-59 64-70 72-76.8 77-83 88-92.6 96-101 102-108 108.4-112 112.4-118 118.4-122 122.4-125.8 126-128.6 128.8-132.4 136.4-138.4 142-145')),
vent=('tr/diehard-c.mp4','DIE HARD  1988',rg('128.8-132.6')),
dh2=('tr/diehard2.mp4','DIE HARD 2  1990',rg('3.6-4.7 10.3-10.9')),
res=('tr/reservoir-b.mp4','RESERVOIR DOGS  1992',rg('4.6-9 9.2-15 15.2-18 18.2-20.6 24-27.6 28-31 33.2-34 36-39.8 40.4-43 57-59.4 61-62.6 64-66 66.4-69.6 72-73.2 81-82')),
sus=('tr/suspects.mov','THE USUAL SUSPECTS  1995',rg('9-13.8 14-17.4 18-20.8 21-23.8 25.8-31.6 32-37 37.4-42.4 43-47.6 48-53 53.4-58.6 59-64 64.4-69.6 70-73 73.4-78.8 79-82 84-89.4 90-94.4 95-100 100.4-106 106.4-112 112.6-119.6')),
sus2=('tr/suspects.mov','THE USUAL SUSPECTS  1995',rg('112.6-119.6 73.4-78.8 64.4-69.6')),
susl=('tr/suspects.mov','THE USUAL SUSPECTS  1995',rg('20-20.9 39.2-41 18-20.8 90-94.4')),
bur=('tr/buried2.mp4','BURIED  2010',rg('4-5.8 8.6-11.6 14-15.9 16.3-16.9 17.4-18.9 23.4-24.8 28-29.4 31-35.4 39-41.4 52.4-55 55.2-59')),
lc=('tr/lastcrusade.mkv','INDIANA JONES AND THE LAST CRUSADE  1989',rg('5.8-8 9.4-13 14-16.2 18-20.4 23.6-28 28.4-33 34.8-39.8 40.4-45 45.4-48.4 54.4-60 60.4-65 68.4-74 74.4-79 79.4-85 85.4-89 89.4-91.8')),
lcf=('tr/lastcrusade.mkv','INDIANA JONES AND THE LAST CRUSADE  1989',rg('50.5-52.6 89.4-91.6 63-65')),
cas=('open/casablanca2.mp4','CASABLANCA  1942',rg('15-20 20.4-27.6 28-33 33.6-37 37.4-42 43-49.6 66-75.6 81-83 83.2-90 92.6-99.6 100-103.6 103.8-108.6')),
bcas=('open/casablanca2.mp4','CASABLANCA  1942',rg('83.2-90 93-99.6 102-103.6 66-75.6')),
et=('tr/eternity.mp4','FROM HERE TO ETERNITY  1953',rg('51.8-55.6 55.8-57.4')),
burma=('tr/burma.mp4','OBJECTIVE, BURMA!  1945',rg('13-15.4 18-24.4 39-42 42.4-47 47.4-52 52.4-61 66-70.8 71-79.8 82-85 86-95 103-105')),
plat=('tr/platoon.mp4','PLATOON  1986',rg('1.8-4 4.3-5.2 5.4-7 11.4-13.2 13.4-15 17-18 18.4-21 21.4-24')),
ap=('tr/apocalypse.mp4','APOCALYPSE NOW  1979',rg('0.5-5 18-25 29-35 44-47 66-74 80-87 87.4-92 95-101 101.4-107 128-134 148-155 158-174')),
lw=('tr/lethal3.mp4','LETHAL WEAPON 3  1992',rg('1-3.8 4.2-6.8 7-9.6 10.4-13.8 14-18.4')),
fr=('tr/fourrooms.mp4','FOUR ROOMS  1995',rg('1.2-4.5 4.7-9.9 10.8-12.4')),
we=('tr/walle.mp4','WALL-E  2008',rg('66-68.6 69-75 15.6-20 23-32 33-39 86-92')),
leb=('tr/lebowski.mp4','THE BIG LEBOWSKI  1998',rg('28.4-34 53-55 63.4-68 7.4-9.8')),
fc=('tr/fightclub.avi','FIGHT CLUB  1999',rg('40.6-43 45.8-48.4 12.6-15 69-74 130-133')),
sc=('tr/scarface.mp4','SCARFACE  1983',rg('48.4-50.2 42-46.6 69-71 76-80.4')),
oos=('tr/outofsight.mp4','OUT OF SIGHT  1998',rg('4.6-6 3.4-4.2')),
jm=('tr/jerry.mp4','JERRY MAGUIRE  1996',rg('51-56 63-67 71-75')),
pat=('tr/patient.mp4','THE ENGLISH PATIENT  1996',rg('2.4-5 5.6-8.6 26.4-28.4')),
rk=('tr/rocky4.mp4','ROCKY IV  1985',rg('46-48.6 52.2-56.6 81-84 96-99 104-106.8 109-114 52.2-56.6')),
cob=('tr/cobra.mp4','COBRA  1986',rg('17-19.4 19.8-26 31.6-34')),
lucy=('tr/lucy.mp4','I LOVE LUCY  PHILIP MORRIS AD',rg('6.4-16.4 16.8-28 30-38 62.6-72')),
gw=('tr/gwtw.mp4','CLARK GABLE',rg('82.6-94 104-113')),
gwp=('tr/gwtw.mp4','GONE WITH THE WIND  1939',rg('130.6-142 53-58 104-113')),
cr=('tr/rain.mp4','JOAN CRAWFORD',rg('35-41 18-25 50.4-56')),
jw=('tr/wayne.mp4','JOHN WAYNE  FORT APACHE',rg('37-43.6 53-67 29-34')),
sin=('tr/sinatra.mp4','FRANK SINATRA  SUDDENLY',rg('52.8-56 94.8-98 109.6-116')),
hoc=('tr/hocus.mp4','HOCUS POCUS  1993',rg('5.6-8.6 8.8-12.6 13.6-17 17.4-20.8')),
s2=('tr/superman2.mp4','SUPERMAN II  1980',rg('1159-1163 1166.6-1173 1176.6-1179 1104-1108.6 1127.4-1130 1118.6-1121.6 1151-1153')),
ltk=('tr/ltkset.webm','LICENCE TO KILL  ON SET, 1988',rg('150-156 216-222 229-234 176-182 304-310 416-422')),
hw=('zm/hollywood40.mp4','HOLLYWOOD, 1940',rg('52-57 57.2-59.5 61.6-64 64.6-66.4 77.6-84 84.4-89.4 90-94.6 95-105 128-133')),
gwm=('zm/hollywood40.mp4','HOLLYWOOD, 1940',rg('61.6-64')),
fdr=('zm/fdr.mp4','AMERICA, EARLY 1930s',rg('1464-1470 905-910 2233-2238 1116-1121 1464-1470')),
lsad=('open/luckyad.mp4','LUCKY STRIKE AD  1948',rg('3-11.4 17.6-25 33-38 41-47')),
ww=('open/troops.mp4','US ARMY FILM  JANUARY 1945',rg('30-36 62-68 96-102 410-416 440-446 505-511 540-546 602-608')),
ww2=('open/ww2a.mp4','US ARMY FILM  1945',rg('388-394 440-446 492-498 595-601')),
viet=('tr/viet.mp4','VIETNAM  US ARMY FILM, 1967',rg('84-90 120-126 144-150 192-198 214-220 396-402 456-462 658-664')),
)
PH=dict(open='p07.jpg',black='p03.jpg',austria='p02.jpg',factory='p26.jpg',spark='p04.jpg',spark2='p11.jpg',flame='p33.jpg',shut='p06.jpg',case='p10.jpg',wall='p14.jpg',vz='p43.jpg',vz2='p44.jpg',hut='p22.jpg',marine='p15.jpg',girl='p37.jpg',box='p50.jpg',box2='p51.jpg',pipe='p39.jpg',fmj='p21.jpg',carved='p08.jpg',shelf='p24.jpg',car='p18.jpg',eng='p38.jpg',rose='p41.jpg',dragon='p12.jpg')
PL=dict(austria='THE AUSTRIAN LIGHTER',factory='ZIPPO FACTORY, BRADFORD, PA',hut='MY THO, VIETNAM  US ARMY PHOTO, 1968',marine='A MARINE IN VIETNAM, 1969',vz='CARRIED IN VIETNAM, 1970-72',vz2='CARRIED IN VIETNAM, 1970-72',fmj='FULL METAL JACKET PROP')
# chapter -> [(phrase, "media media ...")] ; S:key:in:out inserts a scene with its own sound just before the phrase
C={
'00b':[("You know that sound","!click"),("It's been in The Godfather","gf"),("It's been in Die Hard","vent"),("It's been in more than two thousand","lcf bur res"),("It's a Zippo","@open"),("And the way it got there","cas hw"),("Because back in the golden age","hw"),("In 1937 and 1938","lsad"),("Clark Gable","gw"),("Joan Crawford","cr"),("Its total bill","lsad hw"),("Decades later","s2"),("A James Bond movie","ltk"),("A little lighter company","@factory"),("So its founder","@shut @case"),("He sent lighters","@case"),("Today we're going to","dh"),("A mob hospital","gf"),("An air vent","vent"),("A burning runway","dh2"),("A coffin","bur"),("And before we're done","susl sus")],
'h':[("First, the quick version","fdr"),("A man named George","fdr"),("watching a well-dressed","fdr @austria"),("So he asks him","@austria"),("And the man says","@austria"),("That's the whole company","@open"),("It opens with one thumb","@black"),("it stays lit","@flame"),("He sells it for","@box"),("It works, or we fix it","@box2"),("In the first full year","@factory"),("Then comes the war","ww"),("In August 1944","ww2 ww"),("And the soldiers brought","ww"),("By 1952","@factory @rose"),("By 1996","@shelf"),("Today, the company","@wall"),("But a lot of companies","@case"),("Almost none","gf dh"),("So how did that happen","lc")],
'deal':[("So let's talk about the deal","hw"),("It's the late 1930s","hw gwm"),("And the biggest brand","lsad"),("We know exactly","lsad"),("In 1937 and 1938","hw"),("Clark Gable, ten thousand","gw"),("Gary Cooper","hw"),("Joan Crawford, ten","cr"),("Barbara Stanwyck","hw"),("And some stars got","lsad"),("The studios were in on it","hw"),("Lucky Strike's ad agency","hw lsad"),("That was the deal in old","gwp hw"),("The studio got free","hw"),("Now look at Zippo","@factory"),("It couldn't afford","gw"),("So George Blaisdell did","@shut"),("During the war","ww"),("He put them in famous","@case"),("Think about what that cost","@box"),("If he had given away","@wall"),("Clark Gable got five","gw"),("And it stuck","@case @shelf"),("That's Dean Martin","@carved"),("There's one made for I Love","lucy"),("There's one from 1956","jw"),("You can't buy that","jw"),("It was just the lighter","sin bcas")],
'later':[("Then the big money","s2"),("In 1979","s2"),("Supergirl got","hw"),("Licence to Kill","ltk"),("And on April 28th","rk"),("He guaranteed","rk cob"),("The fee was","cob rk"),("And Zippo? Two","@open"),("It has no paid","@wall"),("That's the company talking","@factory"),("Zippos became the gift","hw @carved"),("When a movie made","@case @dragon"),("So the deal was never","@spark"),("Hollywood got a prop","dh"),("And Zippo got the close-up","vent")],
'd':[("So what did Zippo get","@shut"),("Start with the money","@factory @rose"),("In 1989","@box"),("Now look at what was","dh"),("The Last Crusade, 1989","lc"),("Die Hard Two, 1990","dh2"),("Reservoir Dogs, 1992","res"),("By 1996","@shelf"),("Five times where","@wall"),("Was that all the movies","@factory"),("it went hard after collectors","@case @carved"),("it sold like crazy","@wall @shelf @carved"),("But think about why","@wall lc dh"),("And then there's the part","@spark"),("The sound","!click"),("Zippo tried to register","@black"),("It's hard to own a noise","@spark2"),("So in 2016","@open"),("And this time they","gf dh lc"),("They handed over","bur"),("In 2018","@flame"),("like the lion that","gwp"),("So that's the real deal","hw"),("The movies got a prop","res"),("And Zippo got sales","@shelf @case"),("Now let's watch","dh")],
'04':[("The company traces","cas"),("And once the war was over","ww burma"),("You put a Zippo in his hand","burma"),("Look at From Here to Eternity","et"),("Donna Reed and Montgomery","et"),("And a Zippo starts","@open"),("And here's where we should","hw"),("Watch an actor","hw"),("Now give him a lighter","sin bcas"),("Suddenly he can stall","bcas"),("He can threaten","res"),("He can decide something","gf"),("Russell Bobbitt knows","@open"),("He says a Zippo fits","dh"),("And he says nothing you see","hw"),("A good prop has to","@spark"),("It has to look good","bur"),("It has to tell you who","sus"),("And it has to work","@flame"),("Every take","hw"),("And what did that man","fdr"),("Because it works","@austria")],
'06':[("Now let's watch it work","gf"),("And Zippo proudly","@open"),("New York","gf")],
'v':[("But a brand that never","@shut"),("In August 1965","viet"),("holding a cigarette lighter","@hut"),("Soldiers started using","@vz @vz2"),("No marketing department","@marine"),("But when Hollywood went","plat ap"),("A soldier, a lighter","ap")],
'08':[("By the eighties","dh"),("That little flame","vent"),("It shows you his face","dh"),("And in the sequel","dh2 dh dh dh dh"),("One lighter. One airplane","dh"),("One profile of the company","dh"),("Then there's Indiana Jones","lc"),("Indy has a lucky lighter","lc"),("It's one of the funniest","lcf lc"),("The Zippo is the one thing","lcf")],
'09':[("In the nineties, directors","res"),("For Lethal Weapon Three","lw"),("the click in the song","@spark2"),("Kids got it too","hoc"),("And in X-Men Two","@dragon @flame"),("Click. Click. Click","!click"),("That's a nervous habit","@spark2"),("In Ocean's Eleven","@black"),("In Four Rooms","fr"),("Even WALL-E","we"),("And then in 2010","bur"),("It's called Buried","bur"),("By Zippo's count","bur"),("Ryan Reynolds burned","bur")],
'more':[("And that's just the start","@wall"),("In Black Rain","@flame @spark2"),("In Pork Chop Hill","ww burma"),("In The Green Berets","viet jw"),("Collectors who track","sc"),("In The Big Lebowski","leb"),("In Out of Sight","oos @case"),("In Fight Club","fc"),("On television","lucy"),("And here's the one","@open"),("A Zippo spokesman told","hw"),("there was a Zippo in every","@case"),("Fargo","jm"),("The English Patient","pat"),("No company on earth","hw @factory")],
'10':[("Which brings us to the promise","sus"),("But look at it","susl sus"),("Collectors have argued","sus"),("And that's the clue","sus"),("If it had been a Zippo","@open"),("A Zippo belongs to a soldier","plat"),("A cop","dh"),("A drifter","leb"),("Keyser","sus2"),("But there is a Zippo in the movie","sus"),("one gets dropped","susl"),("Same movie. Two lighters","susl sus"),("The Zippo does the dirty","susl"),("The Dunhill keeps","sus2"),("That's how much","sus2")],
'e2':[("So let's add it up","hw"),("Lucky Strike, two hundred","lsad"),("for forty-two stars","gw cr"),("Superman Two","s2"),("Licence to Kill","ltk"),("Stallone","rk"),("And Zippo. A few hundred","@shut"),("a promise to fix","@box2"),("The cigarette deals are gone","lsad lucy"),("The lighter is still there","@open"),("Because nobody writes","hw"),("They write a scene","gf"),("somebody needs a light","bur"),("If your product helps","res dh"),("In 1932","fdr"),("Because it works","@austria"),("That might be the best","vent lcf gf")],
'14':[("If you've got a brand","@END"),]}
# scenes with their own sound: chapter -> [(before phrase or 'END', file key, in, out, label)]
S={
'00b':[("It's a Zippo",'dh',126.0,132.9)],
'h':[],
'later':[("Supergirl got",'s2',1156.5,1174.0)],
'04':[("And once the war was over",'cas',82.8,109.0),("Look at From Here to Eternity",'burma',41.8,60.8),("And here's where we should",'et',50.8,57.7)],
'06':[("But that's the moment",'gf',60.4,67.0),("Now ask yourself",'gf',79.3,95.3)],
'v':[("END",'plat',1.6,24.0)],
'08':[("That little flame",'dh',102.0,138.6),("One lighter. One airplane",'dh2',3.3,11.1),("It's one of the funniest",'lc',34.6,65.2)],
'09':[("For Lethal Weapon Three",'res',4.3,46.2),("And in X-Men Two",'hoc',4.6,28.6),("It's called Buried",'bur',8.5,11.8),("One man. One box",'bur',13.9,20.4)],
'more':[("In Out of Sight",'leb',23.4,43.6),("On television",'fc',12.6,19.6)],
'10':[("But look at it",'sus',8.8,42.6),("But there is a Zippo in the movie",'sus',84.0,119.8)],
}
# big numbers: chapter, phrase, big, small, seconds
N=[('00b',"It's been in more than two",'2,000+ MOVIES','',2.6),('00b','paid Clark Gable','$10,000 EACH','Gable, Cooper, Crawford  |  Lucky Strike, 1937-38',5.0),('00b','two hundred eighteen thousand','$218,750','about $3.2 million in 2008 money',5.2),('00b','forty-two thousand','$42,500','Marlboro in Superman II',3.6),('00b','three hundred fifty thousand','$350,000','Lark in Licence to Kill',2.8),
('h','1932','1932','Bradford, Pennsylvania',3.4),('h','a dollar ninety-five','$1.95','It works or we fix it free',4.0),('h','about eleven hundred','1,100 SOLD','first full year  |  3 a day',3.6),('h','the most coveted','"MOST COVETED THING IN THE ARMY"','Ernie Pyle, August 1944',3.4),('h','nine and a half million','$9.5 MILLION','1952',2.8),('h','hundred and fifty million','$150 MILLION','1996, estimated',3.0),('h','seven hundred million','ALMOST 700 MILLION','lighters made',3.4),
('deal','forty-two actors','42 ACTORS','signed by Lucky Strike\'s company, 1937-38',3.4),('deal','Clark Gable, ten thousand','$10,000','Clark Gable',2.4),('deal','Joan Crawford, ten','$10,000','Joan Crawford',2.0),('deal','nine hundred thirty-five','$935,000','to Warner Bros, for a weekly radio show',5.0),('deal','eleven hundred lighters','1,100 LIGHTERS','Zippo\'s first full year',3.0),('deal','hundreds of free lighters','HUNDREDS OF FREE LIGHTERS','sent to celebrities during the war',4.0),('deal','less than two thousand dollars','UNDER $2,000','1,000 lighters at $1.95 each',4.0),
('later','forty-two thousand','$42,500','Marlboro  |  Superman II',4.0),('later','thirty thousand','$30,000','Eve  |  Supergirl',3.0),('later','three hundred fifty','$350,000','Lark  |  Licence to Kill',3.6),('later','no less than five','5 MOVIES','Stallone\'s letter, April 28, 1983',2.6),('later','five hundred thousand','$500,000','the fee in the letter',3.4),('later','It has never paid','"NEVER PAID"','for a movie placement, says Zippo',3.6),
('d','thirty million dollars','$30 MILLION A YEAR','stuck, 1970s to early 1980s',3.4),('d','wrote it off','"DEAD BRAND"','USA Today, 1989',2.6),('d','hundred and fifty million','$150 MILLION','1996, estimated  |  5 times higher',5.0),('d','sixty-five percent','65%','sold outside the US, 1995',3.4),('d','In 2018','TRADEMARKED','the sound of a Zippo, 2018',4.0),
('09','in X-Men Two','X-MEN 2','Pyro and his shark lighter  |  2003',4.0),('09',"In Ocean's Eleven","OCEAN'S ELEVEN",'2001',3.6),('09','three quarters','75% OF THE MOVIE','by Zippo\'s count',3.4),('more','In Black Rain','BLACK RAIN','Michael Douglas  |  1989',4.0),('more','In Pork Chop Hill','PORK CHOP HILL','Gregory Peck  |  1959',2.8),('more','In The Green Berets','THE GREEN BERETS','John Wayne  |  1968',2.8),('more','1996','ALL 5','Best Picture nominees of 1996, says Zippo',4.6),
('10','A small, limping','SPOILER WARNING','The Usual Suspects ending',3.6),('10','is Dunhill','DUNHILL','not a Zippo, say collectors',4.2),
('e2','two hundred eighteen','$218,750','Lucky Strike  |  42 stars',3.6),('e2','forty-two thousand','$42,500','Superman II',2.4),('e2','three hundred fifty','$350,000','Licence to Kill',2.4),('e2','half a million','$500,000','Stallone\'s letter',2.4),('e2','A few hundred free','FREE LIGHTERS','Zippo',3.0)]
tok=lambda s:re.findall(r"[a-z0-9']+",s.lower())
TL={a:(d,o) for a,_,d,o in json.load(open(R+'tl.json'))}
class Al:
    def __init__(s,c):
        s.t=tok(json.load(open(V+c+'.json'))['text']);W=json.load(open(R+f'rec/{c}.json'))['words'];h=[w[0] for w in W];off=TL[c][1]
        s.m={}
        for b in difflib.SequenceMatcher(None,s.t,h,autojunk=False).get_matching_blocks():
            for k in range(b.size):
                if W[b.b+k][1]>=off-.3:s.m[b.a+k]=(W[b.b+k][1]-off,W[b.b+k][2]-off)
        s.d=TL[c][0]
    def at(s,p,after=0):
        q=tok(p)
        for i in range(after,len(s.t)-len(q)+1):
            if s.t[i:i+len(q)-1]==q[:-1] and s.t[i+len(q)-1].startswith(q[-1]):
                if i==0:return 0.0,0
                if i in s.m:
                    e=s.m.get(i-1);x=s.m[i][0];return max(0,(x if not e else max(x-.12,(x+e[1])/2 if x-e[1]<.24 else x-.12))),i
                lo=max([k for k in s.m if k<i],default=None);hi=min([k for k in s.m if k>i],default=None)
                a=s.m[lo][1] if lo is not None else 0;b=s.m[hi][0] if hi is not None else s.d
                return a+(b-a)*(i-(lo or 0)-1)/max(1,(hi or i+1)-(lo or 0)-1),i
        raise KeyError(p)
random.seed(4);st={}
def take(k,need):
    f,l,r=F[k];s=st.setdefault(k,[0,0.0])
    a,b=r[s[0]%len(r)];a+=s[1];d=min(need,b-a,4.6)
    if need-d<.7 and b-a>=need:d=need
    s[1]+=d
    if (b-(a+d))<1.0:s[0]+=1;s[1]=0.0
    return (R+f,round(a,3),round(d,3),l)
shots=[('click',0.0,2.7)];aud=[];nums=[[0.0,2.6,'2,000+ MOVIES','ONE SOUND']];T=2.7;order=json.load(open(R+'order.json'));used={};cap=[]
def fill(t0,t1,med):
    t=t0;m=med.split();i=0;n=t1-t0
    if med[0]=='!':shots.append(('click',t0,n));return
    if '@END' in med:shots.append(('end',t0,n));return
    share=n/len(m)
    for j,k in enumerate(m):
        e=t0+share*(j+1)
        if k[0]=='@':
            q=max(1,round((e-t)/5.0));w=(e-t)/q
            for z in range(q):shots.append(('photo',t,w,k[1:],z));t+=w
        else:
            while e-t>.05:
                f,a,d,l=take(k,e-t);
                if e-(t+d)<.5:d=e-t
                shots.append(('film',t,d,f,a,l,k));t+=d
for c in order:
    A=Al(c);an=[];p=0
    for ph,m in C[c]:
        x,p=A.at(ph,p);an.append([x,m]);p+=1
    if c=='14':an=[[0,'@END']]
    sc=[]
    for ph,k,a,b in S.get(c,[]):sc.append([A.d if ph=='END' else A.at(ph)[0],k,a,b])
    cuts=sorted(set([x[0] for x in sc]));shift=lambda x,inc=True:sum((b-a+1.0) for y,k,a,b in sc if (y<=x+.001 if inc else y<x-.001))
    base=T
    pts=[x for x,_ in an]+[A.d]
    prev=0.0
    # narration pieces
    for y in cuts+[A.d]:
        if y-prev>.05:aud.append(('nar',c,prev,y,base+prev+shift(prev)));
        prev=y
    for i,(x,m) in enumerate(an):
        a,b=x,pts[i+1]
        inner=[y for y in cuts if a+.05<y<b-.05]
        seg=[a]+inner+[b]
        for u,v in zip(seg,seg[1:]):
            if v-u>.04:fill(base+u+shift(u),base+v+shift(u),m)
    for y,k,a,b in sc:
        g=base+y+shift(y,False);d=b-a;f,l,_=F[k]
        shots.append(('scene',g,d+1.0,R+f,a,l,k));aud.append(('scene',R+f,a,d,g+.35))
    for cc,ph,b,s_,du in N:
        if cc==c:
            x,_=A.at(ph);nums.append([base+x+shift(x),du,b,s_])
    end=A.d+sum(b-a+1.0 for _,_,a,b in sc)
    T=base+end+(1.2 if c!='14' else 3.5)
    if c!='14':shots.append(('hold',base+end,1.2))
    else:shots.append(('endhold',base+end,3.5))
    used[c]=round(base,2)
shots.sort(key=lambda s:s[1])
# close every gap: each shot runs to the next one
for i,s in enumerate(shots):
    e=shots[i+1][1] if i+1<len(shots) else T
    shots[i]=(s[0],s[1],round(e-s[1],4))+tuple(s[3:])
json.dump(dict(shots=shots,aud=aud,nums=nums,T=T,ch=used),open(R+'b/plan.json','w'),indent=0)
print('total',round(T/60,2),'min',len(shots),'shots',used,'min shot',min(s[2] for s in shots if s[0]!='hold'))
