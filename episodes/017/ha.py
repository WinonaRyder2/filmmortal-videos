import json,subprocess as sp,numpy as np,wave,sys,os,re
from concurrent.futures import ThreadPoolExecutor
MODE=sys.argv[1];LONG=MODE=='long';R='/home/claude/z/';O=R+f'r17{MODE}/';os.makedirs(O,exist_ok=True);sr=48000
W0=json.load(open(R+'rec/17w.json'));W1=json.load(open(R+'rec/17Lw.json'));W={}
for k,w in W0.items():
    i=max([j for j,x in enumerate(w) if x[2].lower().startswith('written')] or [-1])+1;W[k]=w[i:]
for k,w in W1.items():W['L'+k]=w
A9='crop=1920:1036:0:22'
SRC=dict(pe=('pepsi','crop=1280:692:0:14,eq=gamma=1.05'),ai=('airport','eq=gamma=1.25'),pl=('plane',A9+',eq=gamma=1.4:saturation=1.1'),sc=('scranton','crop=1280:692:0:14,eq=gamma=1.2'),bu=('budget',A9+',eq=gamma=1.6:saturation=1.15'),mo=('mom',A9+',eq=gamma=1.1'),gr=('grocery','eq=gamma=1.15'),jf=('junkfood','crop=1280:692:0:14,eq=gamma=1.15'),
 ad=('vhs-ads','crop=1400:1050:20:12'),tv=('vhs-tv-ad','crop=620:460:10:8,eq=gamma=1.2'),ho=('home','eq=gamma=1.2'),ha=('ha2-airport',A9),co=('ha2-coke',A9),tk=('ha2-talkboy',A9),ta=('talkboy-ad','crop=1400:1050:20:12'),tr=('traps','crop=1920:1036:0:22,eq=gamma=1.3'))
H1='HOME ALONE  1990';H2='HOME ALONE 2  1992'
NM=dict(ad='HOME ALONE VHS  1991',tv='VHS TV AD  1991',ha=H2,co=H2,tk=H2,ta='TALKBOY TV AD  1993')
CUTS=json.load(open(R+'h17/cuts.json'))
nz=lambda s:re.sub(r'[^a-z0-9$%]','',s.lower())
def find(c,ph,frm=0):
    t=[nz(x) for x in ph.split()];ws=[nz(x[2]) for x in W[c]]
    for i in range(frm,len(ws)-len(t)+1):
        if ws[i:i+len(t)]==t:return i,i+len(t)-1
    raise SystemExit(f'phrase not found {c}: {ph}\n'+' '.join(ws))
exec(open(R+f'plan_{MODE}.py').read())   # HEAD, ITEMS, ENDS, SCAP, OUT, MUS
FIX=[('budget sales',"Budget's sales"),("At Pepsi's count,","And Pepsi's count?"),('Macalesters','McCallisters'),('Rider','Ryder'),('budget','Budget'),(' .','.'),(' ,','_,'),('_,',','),(' -','-'),(' %','%'),("O 'Hare","O'Hare"),('Home alone','Home Alone'),('filmimmortal','filmmortal'),('Filmmortal','filmmortal'),(' .com','.com'),('you filthy','ya filthy'),('fact checkers','fact-checkers'),('same card','same cart'),('$2 million at','2 million at')]
MAXC=46 if LONG else 25
def caps(c,i,j):
    out=[];cur=[];
    def fl():
        nonlocal cur
        if cur:
            s=' '.join(x[2] for x in cur)
            for a,b in FIX:s=s.replace(a,b)
            out.append((cur[0][0],cur[-1][1],s));cur=[]
    for x in W[c][i:j+1]:
        if cur and x[2][0].isalnum()|(x[2][0] in '$') and len(' '.join(y[2] for y in cur))+len(x[2])>=MAXC and re.sub(r'[^a-z]','',x[2].lower()) not in('million','billion','back') and not cur[-1][2] in('Budget','budget'):fl()
        cur.append(x)
        if x[2][-1] in '.?!' and (len(' '.join(y[2] for y in cur))>7 or not LONG):fl()
    fl();return out
def dec(a):return np.frombuffer(sp.run(['ffmpeg','-v','error']+a+['-ar',str(sr),'-ac','2','-f','f32le','-'],capture_output=True).stdout,np.float32).reshape(-1,2).copy()
nar={}
def seg(c,a,b):
    if c not in nar:nar[c]=dec(['-i',R+f'rec/17{c}.wav','-af','loudnorm=I=-16:TP=-1.5:LRA=11'])
    return nar[c][int(max(0,a-.07)*sr):int((b+.15)*sr)].copy()
t=0;V=[];A=[];CAP=[];LAB=[];BIG=[];used=[]
def add(k,a,d,fx,z,spd=1):
    global t
    n=max(1,round(d*30));d=n/30;V.append((k,a,n,fx,z,spd));LAB.append((t,t+d,NM.get(k,H1)));e=a+d*spd
    for q in CUTS[SRC[k][0]]:
        if a+.04<q<a+.3 or e-.3<q<e-.02:print(f'  flash {k} {a:.2f}-{e:.2f} cut {q}  at t={t:.1f}')
    for kk,x,y,tt in used:
        if kk==k and min(y,e)-max(x,a)>.12:print(f'  REPEAT {k} {a:.2f}-{e:.2f} vs {x:.2f}-{y:.2f} t={t:.1f}/{tt:.1f}')
    used.append((k,a,e,t));t+=d
for it in ITEMS:
    if it[0]=='S':
        _,k,a,b,fx=it[:5];o=it[5] if len(it)>5 else {};A.append(('s',k,a,round((b-a)*30)/30,t,o.get('g',1)))
        for u,v,x1,x2,*tp in o.get('big',[]):BIG.append((t+u,t+v,x1,x2,*tp))
        add(k,a,b-a,fx,o.get('z',1))
    else:
        _,c,p0,p1,sh=it[:5];o=it[5] if len(it)>5 else {};i=find(c,p0)[0];j=find(c,p1,i)[1];a=W[c][i][0];b=W[c][j][1];q=t+o.get('pre',.1);x=seg(c,a,b);A.append(('n',x,q))
        for u,v,s in caps(c,i,j):CAP.append((q+u-a+.05,q+v-a+.14,s))
        for ph,du,x1,x2,*tp in o.get('big',[]):
            u=W[c][find(c,ph,i)[0]][0];BIG.append((q+u-a,q+u-a+du,x1,x2,*tp))
        end=q+len(x)/sr+o.get('post',.08);st=[]
        for s in sh:st.append(t if s[2] is None else q+W[c][find(c,s[2],i)[0]][0]-a)
        st[0]=t;st.append(end)
        T0=t
        for s,u,v in zip(sh,st,st[1:]):
            f=round(v*30)/30-t
            if f<.25:print('  short shot',s,f)
            add(s[0],s[1],f,s[3],s[4] if len(s)>4 else 1,s[5] if len(s)>5 else 1)
        BIG=[(x[0],min(x[1],t),*x[2:]) if T0<=x[0]<t else x for x in BIG]
E0=t;q=E0+.15;EN=[]
for c,p0,p1 in ENDS:
    i=find(c,p0)[0];j=find(c,p1,i)[1];y=seg(c,W[c][i][0],W[c][j][1]);EN.append((q,y));q+=len(y)/sr+.25
tot=q+.6;BIG=[(x[0],min(x[1],BIG[i+1][0]-.01) if i+1<len(BIG) else x[1],*x[2:]) for i,x in enumerate(BIG)]
print(MODE,'body',round(E0,1),'total',round(tot,1),'shots',len(V))
if 'plan' in sys.argv:
    for c in CAP:print(f'{c[0]:.1f} {c[2]}')
    sys.exit()
def shot(i):
    k,a,n,fx,z,spd=V[i];f,cr=SRC[k];o=O+f's{i:03d}.mp4';key=O+f's{i:03d}.k';sig=repr((V[i],SRC[k],5))
    if os.path.exists(o) and os.path.exists(key) and open(key).read()==sig:return o
    fx,fy=fx if isinstance(fx,tuple) else (fx,.5)
    pre=f"[0:v]{cr},setsar=1,setpts=(PTS-STARTPTS)/{spd},{'framerate=fps=30:interp_start=0:interp_end=255:scene=100' if spd<.65 and k!='ad' else 'fps=30'},tpad=stop=10:stop_mode=clone"
    if not LONG:
        h=round(900*z/2)*2
        fc=pre+f",split[a][b];[a]scale=108:192:force_original_aspect_ratio=increase,crop=108:192,gblur=6,eq=brightness=-.2,scale=1080:1920,setsar=1[g];[b]scale=-2:{h}:flags=lanczos,crop=1080:900:'min(max(iw*{fx}-540,0),iw-1080)':'min(max(ih*{fy}-450,0),ih-900)',setsar=1[f];[g][f]overlay=0:420,format=yuv420p[v]"
    elif k in('ad','tv','ta'):
        fc=pre+",split[a][b];[a]scale=192:108:force_original_aspect_ratio=increase,crop=192:108,gblur=6,eq=brightness=-.2,scale=1920:1080,setsar=1[g];[b]scale=-2:1080:flags=lanczos,setsar=1[f];[g][f]overlay=(W-w)/2:0,format=yuv420p[v]"
    else:
        w=round(1920*z*1.002/2)*2+(0 if k!='tr' else 300)
        fc=pre+f",scale={w}:-2:flags=lanczos,scale='max(iw,ih*0+iw)':-2,scale=w='if(lt(ih,1080),-2,iw)':h='max(ih,1080)':flags=lanczos,crop=1920:1080:'min(max(iw*{fx}-960,0),iw-1920)':{'0' if k=='tr' else f'min(max(ih*{fy}-540\\,0)\\,ih-1080)'},setsar=1,format=yuv420p[v]"
    sp.run(['ffmpeg','-v','error','-y','-ss',f'{a:.3f}','-t',f'{n/30*spd+.1:.3f}','-i',R+'h17/'+f+'.mp4','-filter_complex',fc,'-map','[v]','-frames:v',str(n),'-c:v','libx264','-preset','ultrafast','-crf','14','-r','30',o],check=True);open(key,'w').write(sig);return o
tm=lambda x:f'{int(x//3600)}:{int(x%3600//60):02d}:{x%60:05.2f}'
PX,PY=(1920,1080) if LONG else (1080,1920)
ST=dict(short="""Style: Head,Inter Display Black,74,&H00E6F3F6,&H0,&H001E2007,&H0,0,0,0,0,100,100,0,0,1,5,2,8,60,60,190,1
Style: Lab,Inter Display Black,36,&H001E2007,&H0,&H00CBE32B,&H0,0,0,0,0,100,100,1,0,3,12,0,7,40,40,446,1
Style: Big,Inter Display Black,130,&H00CBE32B,&H0,&H001E2007,&H0,0,0,0,0,100,100,0,0,1,10,4,2,40,40,690,1
Style: Sub,Inter Display ExtraBold,46,&H00FFFFFF,&H0,&H001E2007,&H0,0,0,0,0,100,100,0,0,1,7,2,2,50,50,630,1
Style: Cap,Inter Display ExtraBold,60,&H00FFFFFF,&H0,&H00000000,&H0,0,0,0,0,100,100,0,0,1,6,2,8,80,80,1360,1
""",long="""Style: Lab,Inter Display Black,30,&H001E2007,&H0,&H00CBE32B,&H0,0,0,0,0,100,100,1,0,3,10,0,7,60,40,52,1
Style: Big,Inter Display Black,170,&H00CBE32B,&H0,&H001E2007,&H0,0,0,0,0,100,100,0,0,1,12,5,2,40,40,250,1
Style: Sub,Inter Display ExtraBold,54,&H00FFFFFF,&H0,&H001E2007,&H0,0,0,0,0,100,100,0,0,1,8,2,2,50,50,185,1
Style: Cap,Inter Display ExtraBold,54,&H00FFFFFF,&H0,&H00000000,&H0,0,0,0,0,100,100,0,0,1,6,2,2,80,80,60,1
""")[MODE]
H=f"""[Script Info]
ScriptType: v4.00+
PlayResX: {PX}
PlayResY: {PY}
WrapStyle: 0
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
{ST}[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
L=[]
if not LONG:L.append(f"Dialogue: 1,{tm(0)},{tm(E0)},Head,,0,0,0,,{HEAD}")
ml=[]
for a,b,s in LAB:
    if ml and ml[-1][2]==s and abs(ml[-1][1]-a)<.01:ml[-1][1]=b
    else:ml.append([a,b,s])
for a,b,s in ml:L.append(f"Dialogue: 2,{tm(a)},{tm(b)},Lab,,0,0,0,,{s}")
for a,b,x,y,*tp in BIG:
    P1,P2=('','') if not tp else (('{\\an8\\pos(540,515)}','{\\an8\\pos(540,655)}') if not LONG else ('{\\an8\\pos(960,120)}','{\\an8\\pos(960,300)}'))
    z=(130 if len(x)<=11 else 108 if len(x)<=14 else 84) if not LONG else (170 if len(x)<=14 else 130)
    L.append(f"Dialogue: 3,{tm(a)},{tm(b)},Big,,0,0,0,,{P1}{{\\fs{z}\\fscx80\\fscy80\\t(0,120,\\fscx104\\fscy104)\\t(120,200,\\fscx100\\fscy100)}}{x}")
    if y:L.append(f"Dialogue: 3,{tm(a)},{tm(b)},Sub,,0,0,0,,{P2}{y}")
for x in A:
    if x[0]=='s':
        for k,u,v,s in SCAP:
            if x[1]==k and x[2]-.3<=u<x[2]+x[3]:CAP.append((x[4]+max(0,u-x[2]),x[4]+min(x[3],v-x[2]),'{\\i1}'+s))
CAP.sort();CAP=[(a,min(b,CAP[i+1][0]) if i+1<len(CAP) else b,x) for i,(a,b,x) in enumerate(CAP)]
for a,b,x in CAP:L.append(f"Dialogue: 4,{tm(a)},{tm(b)},Cap,,0,0,0,,{x}")
open(O+'v.ass','w').write(H+'\n'.join(L));json.dump(dict(E0=E0,tot=tot,big=BIG,used=used),open(O+'t.json','w'))
N=int(tot*sr);out=np.zeros((N+sr*3,2),np.float32);g=np.full(N//480+301,10**(-9/20),np.float32)
def put(y,q,f):
    y[:f]*=np.linspace(0,1,f)[:,None];y[-f:]*=np.linspace(1,0,f)[:,None];i=int(q*sr);out[i:i+len(y)]+=y
for x in A+[('n',y,q) for q,y in EN]:
    if x[0]=='n':
        _,y,q=x;put(y,q,300);g[int(q*100):int((q+len(y)/sr)*100)]=10**(-17/20)
    else:
        _,k,a,d,q,gg=x;y=dec(['-ss',str(a),'-t',str(d),'-i',R+'h17/'+SRC[k][0]+'.mp4','-vn']);r=np.sqrt((y**2).mean())+1e-6;y=np.tanh(y*min(6,.14/r)*gg);put(y,q,int(.05*sr));g[max(0,int(q*100)-12):int((q+d)*100)+8]=0
g=np.convolve(np.pad(g,15,'edge'),np.ones(31)/31,'valid')
m=np.zeros_like(out);cut=[x*E0 if x<1 else tot for x in MUS[1]]
for i,(f,ss) in enumerate(MUS[0]):
    y=dec(['-ss',str(ss),'-i',f'/tmp/mus3/{f}.mp3','-t',str(cut[i+1]-cut[i]+1.2),'-af','loudnorm=I=-20:TP=-3']);a,b=int(cut[i]*sr),int(cut[i+1]*sr);y=y[:b-a+sr];n=sr;y[:n]*=np.linspace(0,1,n)[:,None];y[-n:]*=np.linspace(1,0,n)[:,None];y=y[:len(m)-a];m[a:a+len(y)]+=y
out+=m*np.interp(np.arange(len(out))/480,np.arange(len(g)),g)[:,None].astype(np.float32);out=out[:N];out[-sr//2:]*=np.linspace(1,0,sr//2)[:,None]
w=wave.open(O+'mix.wav','wb');w.setnchannels(2);w.setsampwidth(2);w.setframerate(sr);w.writeframes((np.clip(np.tanh(out),-1,1)*32767).astype(np.int16).tobytes());w.close()
with ThreadPoolExecutor(2) as ex:fs=list(ex.map(shot,range(len(V))))
open(O+'l.txt','w').write('\n'.join(f"file '{f}'" for f in fs))
sp.run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i',O+'l.txt','-c','copy',O+'clean.mp4'],check=True)
if 'clean' in sys.argv:sys.exit()
sp.run(['ffmpeg','-v','error','-y','-i',O+'clean.mp4','-loop','1','-framerate','30','-t',f'{tot-E0:.3f}','-i',O+'end.png','-i',O+'mix.wav','-filter_complex',f"[0:v]setpts=N/30/TB,ass={O}v.ass,format=yuv420p[m];[1:v]setsar=1,format=yuv420p[e];[m][e]concat=n=2:v=1[v];[2:a]loudnorm=I=-14:TP=-1.5:LRA=11[a]",'-map','[v]','-map','[a]','-r','30','-c:v','libx264','-preset','veryfast','-crf','20' if LONG else '19','-maxrate','6M' if LONG else '9M','-bufsize','18M','-ar','48000','-c:a','aac','-b:a','160k','-movflags','+faststart',OUT],check=True);print('done',os.path.getsize(OUT)//1000000,'MB')
