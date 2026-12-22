import json,re,subprocess,numpy as np,wave
from scipy.signal import resample_poly,lfilter,butter
src=open('/tmp/v6/snd14.py').read();P='/home/claude/OpenMontage/projects/waynes-world/'
d=json.load(open('/tmp/v6/raw14.json'));E=json.load(open('/tmp/v6/edges.json'));SR=48000;_w=wave.open('/tmp/t14/Algieba.wav');vo=resample_poly(np.frombuffer(_w.readframes(_w.getnframes()),'<i2').astype(np.float32)/32768,2,1);W=d['words'];vo/=abs(vo).max()
C=dict(s='sponsor',t='trailer',b='bohemian')
def clip(k,a,b):
    x=np.frombuffer(subprocess.run(['ffmpeg','-v','error','-ss',str(a),'-t',str(b-a),'-i',f'/tmp/c14/{C[k]}.mp4','-ac','1','-ar','48000','-f','f32le','-'],capture_output=True).stdout,np.float32).copy()
    f=np.sqrt(np.convolve(x**2,np.ones(4800)/4800,'same'));x*=ref/np.percentile(f,88);x=np.tanh(x*.95)/.95;n=1900;x[:n]*=np.linspace(0,1,n);x[-n:]*=np.linspace(1,0,n);return x
fv=np.sqrt(np.convolve(vo**2,np.ones(4800)/4800,'same'));ref=np.percentile(fv,88)
# clip: name, src, in, out, [centre, option], strip number, subtitles [[from,text]]
K=[('A1','s',13.05,17.66,[.48,''],1,[[13.1,"Contract or no,"],[14.15,"I will not bow to any sponsor."]]),
('A2','s',22.72,29.1,[.52,''],2,[[22.8,"Maybe I'm wrong on this one,"],[24.3,"but for me, the beast"],[25.35,"doesn't include selling out."]]),
('A3','s',37.6,43.95,[.45,''],3,[[37.9,"It's like people only do things"],[39.85,"because they get paid."],[41.7,"And that's just really sad."]]),
('A4','s',53.1,57.3,[.55,''],4,[[53.3,"Ah, Nuprin."],[54.35,"Little. Yellow. Different."]]),
('A5','s',63.95,69.5,[.29,''],5,[[64.0,"Yes."],[65.05,"And it's the choice"],[66.0,"of a new generation."]]),
('B','t',41.8,45.92,[.68,''],0,[[41.9,"Here I am with the contract"],[43.55,"for $5,000."]]),
('N','t',94.12,97.64,[.5,'fit'],0,[[94.15,"We're not worthy!"]]),
('C','b',15.2,19.65,[.45,''],0,[[15.3,"I think we'll go with"],[16.55,"a little Bohemian Rhapsody, gentlemen."],[18.55,"Good call."]]),
('Q','b',111.0,117.8,[.5,'wide'],0,[[111,""]]),
('D','t',101.2,106.0,[.5,'fit'],0,[[101.3,"It just might be the greatest"],[103.3,"motion picture ever made."],[105.05,"Are you mental?"]])]
KD={x[0]:x for x in K}
order=[0,1,'A1','A2','A3','A4','A5','B',5,6,7,8,9,4,'N',10,11,'C','Q',12,13,'D',14,15,16,17,18]
gap={0:.5,1:.6,5:.9,6:1.5,7:.9,8:1.1,9:1.0,4:1.0,10:.9,11:1.0,12:1.2,13:.7,14:1.4,15:1.0,16:1.1,17:1.0,18:3.4}
lv=dict(Q=1.25,B=.76,N=.76,C=.9,D=.76)
nw=[None]*len(W);Z={};clips=[];ev=[];T=.1
for o in order:
    if isinstance(o,int):
        ix=[i for i,w in enumerate(W) if w[3]==o];a,b=E[o][0]-.12,E[o][1]+.3
        if o<18:b=min(b,E[o+1][0]-.04)
        ev.append((T,vo[int(max(0,a)*SR):int(b*SR)].copy(),'v'))
        for i in ix:nw[i]=[round(W[i][0]-max(0,a)+T,3),round(W[i][1]-max(0,a)+T,3),W[i][2],o]
        T+=b-max(0,a)+gap[o];Z[o]=round(T,3)
    else:
        n,k,a,b,cx,st,sub=KD[o];x=clip(k,a,b)*lv.get(n,1);ev.append((T,x,'c'));L=len(x)/SR
        clips.append(dict(n=n,a=round(T,3),b=round(T+L,3),k=k,ss=a,cx=cx[0],o=cx[1],strip=st,sub=[[round(T+s-a,3),q] for s,q in sub]));T+=L+(0 if n in('A1','A2','A3','A4','A5','C') else .16)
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
w=wave.open('/tmp/v6/mix17.wav','w');w.setparams((1,2,SR,0,'NONE',''));w.writeframes((mix*32767).astype('<i2').tobytes());w.close()
open(P+'tl.ts','w').write('const tl:any='+json.dumps(dict(total=T,words=nw,Z=Z,clips=clips,starts=[0]))+';export default tl;')
print('total',round(T,1));[print(c['n'],c['a'],c['b']) for c in clips];print(Z)
