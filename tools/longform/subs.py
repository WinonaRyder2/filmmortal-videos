"""Subtitles: exact script words (numbers as digits) timed to the voice, plus hand-corrected movie lines."""
import json,re
src=open('/home/claude/z/edit.py').read();exec(src.split('random.seed(4)')[0]);P=json.load(open(R+'b/plan.json'))
NUM=[("two hundred eighteen thousand, seven hundred fifty dollars","$218,750"),("forty-two thousand, five hundred dollars","$42,500"),("forty-two thousand, five hundred","$42,500"),("three hundred fifty thousand dollars","$350,000"),("three hundred fifty thousand","$350,000"),("nine hundred thirty-five thousand dollars","$935,000"),("five hundred thousand dollars","$500,000"),("ten thousand dollars","$10,000"),("ten thousand each","$10,000 each"),("ten thousand","$10,000"),("thirty thousand","$30,000"),("a dollar ninety-five","$1.95"),("nine and a half million dollars","$9.5 million"),("hundred and fifty million dollars","$150 million"),("hundred and fifty million","$150 million"),("thirty million dollars","$30 million"),("seven hundred million","700 million"),("two thousand movies","2,000 movies"),("less than two thousand dollars","less than $2,000"),("sixty-five percent","65 percent"),("eleven hundred","1,100"),("forty-two","42"),("filmmortal dot com","filmmortal.com"),("three million","$3 million"),("hundred-dollar","$100")]
C2=[]
for a in P['aud']:
    if a[0]!='nar':continue
    _,c,u,v,t=a;A=Al(c);txt=json.load(open(V+c+'.json'))['text'];words=re.findall(r'\S+',txt);W=[];i=0
    for w in words:
        n=len(tok(w))
        if not n:
            if W:W[-1][0]+=' '+w
            continue
        ks=[k for k in range(i,i+n) if k in A.m];W.append([w,A.m[ks[0]][0] if ks else None,A.m[ks[-1]][1] if ks else None]);i+=n
    # fill gaps in timing
    for k,w in enumerate(W):
        if w[1] is None:
            j=k
            while j<len(W) and W[j][1] is None:j+=1
            s=W[k-1][2] if k else 0;e=W[j][1] if j<len(W) else A.d
            for q in range(k,j):W[q][1]=s+(e-s)*(q-k)/(j-k);W[q][2]=s+(e-s)*(q-k+1)/(j-k)
    # digits
    for a_,b_ in NUM:
        q=[tok(x) for x in a_.split()];k=0
        while k<=len(W)-len(q):
            if [tok(x[0]) for x in W[k:k+len(q)]]==q:
                last=W[k+len(q)-1][0];m=re.search(r'[.,?!]+$',last);W[k:k+len(q)]=[[b_+(m.group() if m else ''),W[k][1],W[k+len(q)-1][2]]]
            k+=1
    W=[w for w in W if u-.05<=w[1]<v-.02 or (w[1]<u and w[2]>u+.1)]
    cur=[]
    def flush():
        if cur:C2.append([t+cur[0][1]-u,t+cur[-1][2]-u,' '.join(x[0] for x in cur)]);cur.clear()
    for k,w in enumerate(W):
        if cur and len(' '.join(x[0] for x in cur))+len(w[0])+1>54:flush()
        cur.append(w)
        if re.search(r'[.?!]$',w[0]) and len(' '.join(x[0] for x in cur))>14 or (re.search(r',$',w[0]) and len(' '.join(x[0] for x in cur))>36):flush()
        elif re.search(r'[.?!]$',w[0]) and k+1<len(W) and W[k+1][1]-w[2]>.6:flush()
    flush()
S0=json.load(open(R+'b/scsub.json'))
FX={1:"He's an easy guy to like.",2:"Come out to the coast, we'll get together, have a few laughs.",3:"The world is on the brink of destruction, | and Metropolis is in ruins.",4:"I know a good deal more about you than you suspect.",5:"I know, for instance, that you're in love with a woman.",6:"It is perhaps a strange circumstance | that we both should be in love with the same woman.",7:"What do you want for Sam?",8:"I don't buy or sell human beings.",9:"That's too bad. That's Casablanca's leading commodity.",10:"You can ask any price you want, | but you must give me those letters.",12:"All right.",13:"I tried to reason with you.",14:"I tried everything.",15:"Now I want those letters.",16:"Into the impenetrable jungle that is Burma.",17:"I saw history being made | with every slash of a jungle knife",18:"as we battled our way through mud and mangrove,",19:"across danger-infested rivers",20:"and over treacherous mountain trails,",21:"smashing the enemy in his own strongholds,",22:"plunging ever onward...",23:"Fredo, you're my older brother, and I love you. | But don't ever take sides with anyone | against the family again. Ever.",24:"Don't ask me about my business, Kay.",25:"Is it true?",26:"Leave the gun.",27:"Take the cannoli.",28:"I dropped out of college and told them | I wanted the infantry, combat, in Vietnam.",30:"Take the pain!",32:"I got a bad feeling on this one, all right?",33:"Watch out!",35:"Tom Berenger, Willem Dafoe, Charlie Sheen.",37:"Don't mean nothing.",38:"The first real movie about the war in Vietnam.",39:"I got some bad news for you. | From up here, it doesn't look like you're in charge.",40:"He is alone, he's tired, | and he hasn't seen diddly-squat from anybody down here!",41:"Hey pal, how you feeling?",42:"All things being equal, I'd rather be in Philadelphia.",43:"I want blood.",44:"And you'll have it.",45:"Only John can drive somebody that crazy.",46:"He's an easy guy to like.",47:"Come out to the coast, we'll get together, have a few laughs.",48:"And a hard man to kill.",49:"Die Hard 2, the thrill machine of the summer. | Bruce Willis. Die Hard 2.",50:"This is intolerable!",51:"No ticket.",53:"I didn't know you could fly a plane.",54:"Fly, yes. Land, no!",55:"You call this archaeology?",56:"Here are your names. Mr. White, Mr. Blonde, Mr. Pink. | Why am I Mr. Pink? | Who cares what your name is?",57:"Yeah, that's easy for you to say. You're Mr. White. | You have a cool-sounding name.",58:"Let's go to work.",59:"What if the manager won't give you the diamonds? | Cut off one of his fingers. The little one.",60:"If they hadn't done what I told them not to do, | they'd still be alive.",62:"For the Sanderson sisters, | Halloween is no ordinary girls' night out.",63:"And after 300 years in the grave, | they're gonna have one busy night.",64:"Brew the potion and suck the lives | out of the children of Salem before sunrise.",65:"Otherwise, it's curtains!",66:"A real busy night.",67:"I put a spell on you!",71:"Are you employed, Mr. Lebowski?",72:"I'm not Mr. Lebowski.",73:"You're Mr. Lebowski.",74:"I'm the Dude.",75:"So that's what you call me, you know?",76:"That, or His Dudeness, | or Duder, or El Duderino, if you're not into the",77:"whole brevity thing.",78:"I want you to hit me as hard as you can.",79:"Why?",80:"How much can you know about yourself | if you've never been in a fight?",81:"Usually, when there is a crime, there is a motive.",82:"I want to know why 27 men died on that pier",83:"for what looks to be $91 million worth of dope | that wasn't there.",84:"Usually, when there is a lineup, | there's only one real suspect.",85:"This whole thing was a shakedown. | There's no way they'd line five felons in the same row.",86:"But this is not the usual crime.",88:"I'm smarter than you, and I'm gonna find out | what I want to know, whether you like it or not.",89:"I work for Keyser Söze.",90:"He feels you owe him.",91:"He does not expect all of you to live, | but those of you who do will have $91 million.",92:"It was Keyser Söze, Agent Kujan. | I mean the devil himself.",93:"I'm telling you, it's Keyser Söze!",94:"There is no Keyser Söze!",95:"Keaton always said, \"I don't believe in God, | but I'm afraid of him.\"",96:"Well, I believe in God, | and the only thing that scares me is Keyser Söze."}
for i,x in FX.items():
    s,e=S0[i][:2];p=[y.strip() for y in x.split('|')];tot=sum(map(len,p));t=s
    for y in p:
        d=(e-s)*len(y)/tot;C2.append([t,t+d,y]);t+=d
C2.sort()
for i,c in enumerate(C2):
    nx=C2[i+1][0] if i+1<len(C2) else P['T'];c[1]=min(max(c[1]+.25,c[0]+.8),nx-.02);c[2]=c[2].replace('Superman Two','Superman II').replace('Die Hard Two','Die Hard 2').replace('X-Men Two','X-Men 2').replace('Lethal Weapon Three','Lethal Weapon 3')
json.dump(C2,open(R+'b/subs.json','w'),ensure_ascii=False)
f=lambda x:f'{int(x//3600):02d}:{int(x%3600//60):02d}:{int(x%60):02d},{int(x%1*1000):03d}'
open(R+'b/subs.srt','w').write('\n'.join(f"{i+1}\n{f(a)} --> {f(b)}\n{x}\n" for i,(a,b,x) in enumerate(C2)))
t=lambda x:f'{int(x//3600)}:{int(x%3600//60):02d}:{x%60:05.2f}'
s=open(R+'b/o.ass').read()
if 'Style: Cap' not in s:s=s.replace('[Events]','Style: Cap,Inter Display ExtraBold,46,&H00FFFFFF,&H0,&H00000000,&HA0000000,0,0,0,0,100,100,0,0,1,4,2,2,80,80,34,1\n[Events]',1)
s='\n'.join(l for l in s.split('\n') if ',Cap,,' not in l)+'\n'+'\n'.join(f"Dialogue: 3,{t(a)},{t(b)},Cap,,0,0,0,,{x}" for a,b,x in C2)
open(R+'b/o.ass','w').write(s)
print(len(C2),'subtitles; longest',max(len(x) for _,_,x in C2),'; too short',sum(b-a<.5 for a,b,_ in C2));print('\n'.join(f'{a:.1f}-{b:.1f} {x}' for a,b,x in C2[:16]+C2[44:70]))
for q in C2:
    if re.search(r'\b(thousand|hundred|million dollars)\b',q[2]):print('NUM?',q[2])
