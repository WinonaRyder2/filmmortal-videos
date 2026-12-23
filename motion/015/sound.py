import json,subprocess,numpy as np,wave
from scipy.signal import resample_poly,lfilter,butter
src=open('/tmp/v6/snd14.py').read();P='/home/claude/OpenMontage/projects/dirty-harry/';SR=48000
W=json.load(open('/tmp/v6/raw15.json'))['words']+json.load(open('/tmp/v7/w2m.json'));E=json.load(open('/tmp/v6/edges15.json'))
def rd(p):
    w=wave.open(p);return resample_poly(np.frombuffer(w.readframes(w.getnframes()),'<i2').astype(np.float32)/32768,2,1)
vo=rd('/tmp/t15/Algieba.wav').copy();v2=rd('/tmp/t15b/Algieba.wav').copy();_f=int(.05*SR)
def cut(x,t):e=int(t*SR);x[e-_f:e]*=np.linspace(1,0,_f);x[e:]=0
cut(vo,143.11);cut(v2,47.09);vo[int(81.83*SR):int(82.5*SR)]=0;vo[:int(18*SR)]=0;v2[:int(21.8*SR)]=0
sp=lambda x:np.percentile(np.sqrt(np.convolve(x[abs(x).cumsum()>0]**2,np.ones(4800)/4800,'same')),88)
v2*=sp(vo)/sp(v2);A=np.zeros(int(200*SR),np.float32);A[:len(vo)]=vo;A[150*SR:150*SR+len(v2)]=v2;vo=A
db=lambda t:20*np.log10(np.sqrt(np.mean(vo[int(t*SR):int((t+.03)*SR)]**2))+1e-7)
def tail(t):
    while max(db(t),db(t+.03),db(t+.06),db(t+.09))>-52:t+=.01
    return round(t,3)
E[2]=[E[2][0],tail(W[38][1])];E[4]=[E[4][0],tail(W[92][1])];E[1]=[E[1][0],tail(W[21][1])];E[3]=[E[3][0],tail(W[59][1])];E[10]=[94.65,97.15];E[9][1]=94.12;E[11]=[E[11][0],tail(W[218][1])];E[17]=[142.0,143.17]
E=dict(enumerate(E));E[20]=[171.97,185.72];E[21]=[186.68,197.09];LIM={2:39,4:93,1:22,3:60,10:198,11:219}
print({k:E[k] for k in(1,3,11)},[W[i][0] for i in(22,60,219)])
fv=np.sqrt(np.convolve(vo[int(18*SR):int(143*SR)]**2,np.ones(4800)/4800,'same'));ref=np.percentile(fv,88)
C=dict(l='lucky',m='magnum-open',k='makemyday',a='automag',n='mmd2')
def clip(k,a,b):
    x=np.frombuffer(subprocess.run(['ffmpeg','-v','error','-ss',str(a),'-t',str(b-a),'-i',f'/tmp/c15/{C[k]}.mp4','-ac','1','-ar','48000','-f','f32le','-'],capture_output=True).stdout,np.float32).copy()
    f=np.sqrt(np.convolve(x**2,np.ones(4800)/4800,'same'));x*=ref/np.percentile(f,88);x=np.tanh(x*.95)/.95;n=1900;x[:n]*=np.linspace(0,1,n);x[-n:]*=np.linspace(1,0,n);return x
exec(open('/tmp/v7/clips.py').read())
KD={x[0]:x for x in K}
nw=[None]*len(W);Z={};clips=[];ev=[];T=.1
for o in order:
    if isinstance(o,int):
        ix=[i for i,w in enumerate(W) if w[3]==o and i<LIM.get(o,999)];a,b=E[o][0]-.12,E[o][1]+.28
        if o==9:b=94.5
        ev.append((T,vo[int(a*SR):int(b*SR)].copy(),'v'))
        for i in ix:nw[i]=[round(max(W[i][0],E[o][0]-.05)-a+T,3),round(W[i][1]-a+T,3),W[i][2],o]
        T+=b-a+gap.get(o,.5);Z[o]=round(T,3)
    else:
        n,k,a,b,cx,tag,sub=KD[o];x=clip(k,a,b)*lv.get(n,1);ev.append((T,x,'c'));L=len(x)/SR
        clips.append(dict(n=n,a=round(T,3),b=round(T+L,3),k=k,ss=a,cx=cx,tag=tag,sub=[[round(T+s-a,3),q] for s,q in sub]));T+=L+.3
for i,x in enumerate(nw):
    if x is None:nw[i]=[-9,-9,W[i][2],W[i][3]]
N=int(T*SR);v=np.zeros(N);cl=np.zeros(N);gate=np.ones(N)
exec(src[src.index('rng=np.random'):src.index('def chug')])
def bass(f,s):x=t(s);return np.tanh(1.8*lp(2*((f*x)%1)-1,520))*np.exp(-x*2.2)*np.minimum(1,(s-x)/.03)*np.minimum(1,x/.004)
def ep(fs,s=1.4):x=t(s);return sum((np.sin(2*np.pi*f*x+1.1*np.exp(-x*6)*np.sin(2*np.pi*f*x))+.25*np.sin(2*np.pi*f*7*x)*np.exp(-x*22)) for f in fs)/len(fs)*np.exp(-x*2.6)*np.minimum(1,x/.004)
def pad(fs,s):x=t(s);y=sum(2*((f*k*x)%1)-1 for f in fs for k in(1,1.005));return lp(y,900)/len(fs)*np.minimum(1,x/.9)*np.minimum(1,(s-x)/.9)
for t0,x,q in ev:
    i=int(t0*SR);x=x[:N-i]
    if q=='v':
        m_=int(.02*SR);x[:m_]*=np.linspace(0,1,m_);x[-m_:]*=np.linspace(1,0,m_);v[i:i+len(x)]+=x
    else:
        cl[i:i+len(x)]+=x;f=int(.15*SR);gate[max(0,i-f):i+len(x)+int(.05*SR)]=0
gate=np.convolve(gate,np.ones(9600)/9600,'same')
w0=lambda i:nw[i][0];m=np.zeros(N);b=60/92;KK,S,H=kick(),snare(),hat();quiet=w0(287)-.3;sad0,sad1=w0(13)-.4,Z[1]
E1=41.2;prog=[(41.2,[196,247,294,370]),(41.2,[196,247,294,370]),(55,[220,262,330,392]),(49,[196,247,294,330])]
for bar in range(int(T/(4*b))+1):
    r,ch=prog[bar%4];t0=bar*4*b
    slow=t0+2*b>quiet or sad0<t0+b*2<sad1
    if slow:add(m,ep(ch,3),t0,.5);add(m,pad([c/2 for c in ch[:3]],4*b+.8),t0,.16);add(m,bass(r,1.6),t0,.35);continue
    for q,k,s in((0,2,.3),(.75,2,.14),(1.5,2.38,.2),(2.25,2,.14),(2.5,3,.25),(3.25,2.67,.2),(3.75,2.38,.14)):add(m,bass(r*k/ (1 if r<50 else 1.0),s+.08),t0+q*b,.62)
    for q in(0,.75,2.5):add(m,KK,t0+q*b,.9)
    for q in(1,3):add(m,S,t0+q*b,.55)
    for e in range(16):add(m,H,t0+e*b/4,[.8,.25,.5,.3][e%4])
    add(m,ep(ch),t0+.5*b,.42);add(m,ep(ch,.35),t0+2.25*b,.3)
m/=abs(m).max();env=lp(abs(v),6);duck=1-.5*np.clip(env/.06,0,1);m*=.2*duck;m[-int(2.2*SR):]*=np.linspace(1,0,int(2.2*SR))
fx=np.zeros(N)
def thud():x=t(.35);return np.sin(2*np.pi*(60*x+6*(1-np.exp(-x*40))))*np.exp(-x*11)+lp(rng.normal(size=len(x)),1500)*np.exp(-x*45)
def ding(f=1568):x=t(.9);return sum(np.sin(2*np.pi*f*k*x)*g*np.exp(-x*(4+k)) for k,g in((1,.5),(2.01,.3),(3.02,.15)))
def wh():x=t(.35);return hp(lp(rng.normal(size=len(x)),3500),500)*np.sin(np.pi*x/.35)**2*.6
for i in(32,49,68,108,129,141,157,188,226,311,340,355):add(fx,wh(),w0(i)-.2,.4)
for i in(44,150,230,337):add(fx,thud(),w0(i),.6)
for i in(82,85,165,180,323,336,342):add(fx,ding(),w0(i),.28)
mix=v*.8+cl*.8+m*gate+fx*.35;mix/=max(1,abs(mix).max()/.97)
w=wave.open('/tmp/v7/mix.wav','w');w.setparams((1,2,SR,0,'NONE',''));w.writeframes((mix*32767).astype('<i2').tobytes());w.close()
open(P+'tl.ts','w').write('const tl:any='+json.dumps(dict(total=T,words=nw,Z=Z,clips=clips))+';export default tl;')
print('total',round(T,1));[print(c['n'],c['a'],c['b']) for c in clips];print(Z)
