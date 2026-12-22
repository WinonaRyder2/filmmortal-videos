import json,re,subprocess,numpy as np,wave
from scipy.signal import resample_poly,lfilter,butter
src=open('/tmp/v6/snd14.py').read();P='/tmp/v6/alt/'
d=json.load(open('/tmp/v6/w14.json'));SR=48000;vo=resample_poly(np.load('/tmp/v6/vo14.npy'),2,1);W=d['words'];vo/=abs(vo).max()
C=dict(s='sponsor',t='trailer',b='bohemian')
def clip(k,a,b):
    x=np.frombuffer(subprocess.run(['ffmpeg','-v','error','-ss',str(a),'-t',str(b-a),'-i',f'/tmp/c14/{C[k]}.mp4','-ac','1','-ar','48000','-f','f32le','-'],capture_output=True).stdout,np.float32).copy()
    f=np.sqrt(np.convolve(x**2,np.ones(4800)/4800,'same'));x*=ref/np.percentile(f,88);x=np.tanh(x*.95)/.95;n=1900;x[:n]*=np.linspace(0,1,n);x[-n:]*=np.linspace(1,0,n);return x
fv=np.sqrt(np.convolve(vo**2,np.ones(4800)/4800,'same'));ref=np.percentile(fv,88)
# clip: name, src, in, out, [centre, option], strip number, subtitles [[from,text]]
K=[('A1','s',13.15,17.3,[.48,''],1,[[13.2,"Contract or no,"],[14.15,"I will not bow to any sponsor."]]),
('A2','s',24.35,28.7,[.54,''],2,[[24.4,"For me, the beast"],[25.35,"doesn't include selling out."]]),
('A3','s',37.7,43.5,[.45,''],3,[[37.9,"It's like people only do things"],[39.75,"because they get paid."],[41.7,"And that's just really sad."]]),
('A4','s',53.25,56.5,[.53,''],4,[[53.3,"Ah, Nuprin."],[54.35,"Little. Yellow. Different."]]),
('A5','s',64.15,67.9,[.29,''],5,[[64.2,"Yes."],[65.05,"And it's the choice"],[66.0,"of a new generation."]]),
('B','t',41.85,45.2,[.68,''],0,[[41.9,"Here I am with the contract"],[43.55,"for $5,000."]]),
('N','t',94.15,97.4,[.5,'fit'],0,[[94.2,"We're not worthy!"]]),
('C','b',15.7,19.4,[.45,''],0,[[15.75,"I think we'll go with"],[16.75,"a little Bohemian Rhapsody, gentlemen."],[18.55,"Good call."]]),
('D','t',101.35,105.85,[.5,'fit'],0,[[101.4,"It just might be the greatest"],[103.3,"motion picture ever made."],[105.05,"Are you mental?"]])]
KD={x[0]:x for x in K}
order=[0,1,'A1','A2','A3','A4','A5','B',5,6,7,8,9,4,'N',10,11,'C',12,13,'D',14,15,16,17,18]
gap={0:.35,1:.3,5:.7,6:1.3,7:.7,8:1.0,9:.9,4:.7,10:.7,11:.9,12:1.1,13:.45,14:1.3,15:.8,16:.8,17:.8,18:4.0}
nw=[None]*len(W);Z={};clips=[];ev=[];T=.1
for o in order:
    if isinstance(o,int):
        ix=[i for i,w in enumerate(W) if w[3]==o];a,b=W[ix[0]][0]-.06,W[ix[-1]][1]+.14
        nx=[w for w in W if w[3]==o+1]
        if nx:b=min(b,nx[0][0]-.03)
        ev.append((T,vo[int(max(0,a)*SR):int(b*SR)].copy(),'v'))
        for i in ix:nw[i]=[round(W[i][0]-max(0,a)+T,3),round(W[i][1]-max(0,a)+T,3),W[i][2],o]
        T+=b-max(0,a)+gap[o];Z[o]=round(T,3)
    else:
        n,k,a,b,cx,st,sub=KD[o];x=clip(k,a,b)*(1 if n[0]=='A' else .76);ev.append((T,x,'c'));L=len(x)/SR
        clips.append(dict(n=n,a=round(T,3),b=round(T+L,3),k=k,ss=a,cx=cx[0],o=cx[1],strip=st,sub=[[round(T+s-a,3),q] for s,q in sub]));T+=L+(.12 if n[0]!='A' or n=='A5' else 0)
for i,x in enumerate(nw):
    if x is None:nw[i]=[-9,-9,W[i][2],W[i][3]]
N=int(T*SR);v=np.zeros(N);cl=np.zeros(N);gate=np.ones(N)
for t0,x,q in ev:
    i=int(t0*SR);x=x[:N-i]
    if q=='v':
        m_=int(.02*SR);x[:m_]*=np.linspace(0,1,m_);x[-m_:]*=np.linspace(1,0,m_);v[i:i+len(x)]+=x
    else:
        cl[i:i+len(x)]+=x;f=int(.12*SR);gate[max(0,i-f):i+len(x)+int(.05*SR)]=0
gate=np.convolve(gate,np.ones(4800)/4800,'same')
body=src[src.index('rng=np.random'):src.index("mix=v*.8")]
a=body.index('starts=');b=body.index('mix=') if 'mix=' in body else len(body)
body=body[:a]+'''
for i in (13,107,126,148,157,190,212,221,236,249,258,270):add(fx,wh(),w0(i)-.2,.45)
for c in clips:
    if c['strip']:add(fx,pr(),c['a'],.12)
for i in(11,95,117,125,63,73,220,276):add(fx,thud(),w0(i),.7)
for i in(167,174,179,209,216,234):add(fx,ding(),w0(i)+.2,.3)
add(fx,ring(),w0(258)-.75,.3)
'''
w0=lambda i:nw[i][0]
exec(body)
mix=v*.8+cl*.8+m*gate+fx*.35;mix/=max(1,abs(mix).max()/.97)
w=wave.open('/tmp/v6/alt/mix.wav','w');w.setparams((1,2,SR,0,'NONE',''));w.writeframes((mix*32767).astype('<i2').tobytes());w.close()
open(P+'tl.ts','w').write('const tl:any='+json.dumps(dict(total=T,words=nw,Z=Z,clips=clips,starts=[0]))+';export default tl;')
print('total',round(T,1));[print(c['n'],c['a'],c['b']) for c in clips];print(Z)
