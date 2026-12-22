import json,numpy as np,wave
from scipy.signal import lfilter,butter,resample_poly
P='/home/claude/OpenMontage/projects/waynes-world/'
d=json.load(open('/tmp/v6/w14.json'));vo=np.load('/tmp/v6/vo14.npy');SR=48000;vo=resample_poly(vo,2,1)
W=d['words'];out=[];nw=[];shift=.1;prev=0;out.append(np.zeros(int(.1*SR)))
last=W[-1][3]
for li in range(last+1):
    ws=[w for w in W if w[3]==li]; nxt=[w for w in W if w[3]==li+1]
    end=(ws[-1][1]+nxt[0][0])/2 if nxt else len(vo)/SR
    out.append(vo[int(prev*SR):int(end*SR)])
    nw+=[[round(a+shift,3),round(b+shift,3),t,i] for a,b,t,i in ws]
    g={4:1.3,6:1.5,8:1.2,11:1.6,12:1.4,14:1.8}.get(li,.85) if nxt else 4.0
    out.append(np.zeros(int(g*SR)));shift+=g;prev=end
v=np.concatenate(out);N=len(v);T=N/SR;v/=abs(v).max()
rng=np.random.default_rng(1)
def lp(x,f):b,a=butter(2,f/(SR/2));return lfilter(b,a,x)
def hp(x,f):b,a=butter(2,f/(SR/2),'high');return lfilter(b,a,x)
def add(m,x,t,g=1.):
    i=int(t*SR)
    if i<0 or i>=N:return
    n=min(len(x),N-i);m[i:i+n]+=x[:n]*g
t=lambda s:np.arange(int(s*SR))/SR
def kick():x=t(.28);return np.sin(2*np.pi*(48*x+9*(1-np.exp(-x*28))))*np.exp(-x*13)
def snare():x=t(.2);return (hp(rng.normal(size=len(x)),1500)*.35+np.sin(2*np.pi*190*x)*.5)*np.exp(-x*20)
def hat():x=t(.05);return hp(rng.normal(size=len(x)),7000)*np.exp(-x*80)*.3
def chug(f,s=.2,o=1):
    x=t(s);y=sum(2*((f*k*x+p)%1)-1 for k,p in((1,0),(1.004,.3),(1.5,.1),(2,.6)));y=np.tanh(y*2.2);y=lp(hp(y,90),1900 if o else 3000);return y*np.exp(-x*(13 if o else 2.5))*np.minimum(1,x/.003)
def bass(f,s=.27):x=t(s);return np.tanh(2*lp(2*((f*x)%1)-1,420))*np.exp(-x*3)*np.minimum(1,(s-x)/.02)
m=np.zeros(N);bpm=104;b=60/bpm;K,S,H=kick(),snare(),hat()
roots=[82.41,82.41,98.0,110.0];C={}
def c(f,s,o):
    k=(f,s,o)
    if k not in C:C[k]=chug(f,s,o)
    return C[k]
for bar in range(int(T/(4*b))+1):
    r=roots[bar%4];t0=bar*4*b
    for e in range(8):
        te=t0+e*b/2;add(m,H,te,.5 if e%2 else .8);add(m,bass(r/2),te,.55)
        if e in(0,3,6):add(m,c(r,.55,0),te,.16)
        else:add(m,c(r,.2,1),te,.2)
    for q in(0,1.5,2):add(m,K,t0+q*b,.9)
    for q in(1,3):add(m,S,t0+q*b,.6)
m/=abs(m).max()
env=lp(abs(v),6);duck=1-.55*np.clip(env/.06,0,1)
m*=.17*duck;m[-int(1.5*SR):]*=np.linspace(1,0,int(1.5*SR))
# sound effects on picture events
fx=np.zeros(N);w0=lambda i:nw[i][0]
def pr():x=t(.3);return hp(rng.normal(size=len(x)),2000)*(np.sin(2*np.pi*26*x)>0)*.5*np.minimum(1,(.3-x)/.05)
def thud():x=t(.35);return np.sin(2*np.pi*(60*x+6*(1-np.exp(-x*40))))*np.exp(-x*11)+lp(rng.normal(size=len(x)),1500)*np.exp(-x*45)
def ding(f=1568):x=t(.9);return sum(np.sin(2*np.pi*f*k*x)*g*np.exp(-x*(4+k)) for k,g in((1,.5),(2.01,.3),(3.02,.15)))
def wh():x=t(.35);return hp(lp(rng.normal(size=len(x)),3500),500)*np.sin(np.pi*x/.35)**2*.6
def ring():x=t(.9);return (np.sin(2*np.pi*440*x)+np.sin(2*np.pi*480*x))*.3*(np.sin(2*np.pi*20*x)>-.3)*np.minimum(1,(.9-x)/.05)
starts=[0,13,24,40,50,65,74,79,96,107,126,148,157,190,212,221,236,249,258,270]
for i in starts[1:]:add(fx,wh(),w0(i)-.22,.5)
for i in(44,46,47,48,49):add(fx,pr(),w0(i),.35);add(fx,thud(),w0(i),.5)
for i in(11,23,95,117,125,163,220,276):add(fx,thud(),w0(i),.8)
for i in(167,174,179,209,216,234):add(fx,ding(),w0(i)+.2,.32)
for i in(58,59,60):add(fx,ding(1046+(i-58)*260),w0(i),.2)
add(fx,ring(),w0(258)-.75,.35);add(fx,ring(),w0(262),.13)
mix=v*.8+m+fx*.35;mix/=max(1,abs(mix).max()/.97)
w=wave.open('/tmp/v6/mix14.wav','w');w.setparams((1,2,SR,0,'NONE','' ));w.writeframes((mix*32767).astype('<i2').tobytes());w.close()
open(P+'tl.ts','w').write('const tl:any='+json.dumps(dict(total=T,words=nw,starts=starts))+';export default tl;')
print(T)
