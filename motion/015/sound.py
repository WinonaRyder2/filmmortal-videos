import json,subprocess,numpy as np,wave,sys
from scipy.signal import resample_poly,lfilter,butter
P='/home/claude/OpenMontage/projects/dirty-harry/';SR=48000
W=[x[:] for x in json.load(open('/tmp/v7/w4.json'))]
n5=[]
for a,b,t in json.load(open('/tmp/v7/w5.json'))[51:80]:n5.append([a+150,b+150,t,20])
W+=n5   # NRA line = words 232-260
rd=lambda p:(lambda w:resample_poly(np.frombuffer(w.readframes(w.getnframes()),'<i2').astype(np.float32)/32768,2,1))(wave.open(p))
v1=rd('/tmp/t15c/Algieba.wav').copy();v2=rd('/tmp/t15d/Algieba.wav').copy();f_=int(.05*SR)
def cut(x,t):e=int(t*SR);x[e-f_:e]*=np.linspace(1,0,f_);x[e:]=0
E0=len(v1)/SR
db=lambda v,t:20*np.log10(np.sqrt(np.mean(v[int(t*SR):int((t+.03)*SR)]**2))+1e-7)
_e=int(110.695*SR);_n=int(.02*SR);v1[_e-_n:_e]*=np.linspace(1,0,_n);v1[_e:]=0;cut(v2,31.75);v1[:int(18.2*SR)]=0;v2[:int(21.3*SR)]=0
sp=lambda x:np.percentile(np.sqrt(np.convolve(x**2,np.ones(4800)/4800,'same'))[::480],96)
v2*=sp(v1)/sp(v2);vo=np.zeros(int(190*SR),np.float32);vo[:len(v1)]=v1;vo[150*SR:150*SR+len(v2)]=v2;vo/=abs(vo).max()
def edge(a,b):
    while a>0 and min(db(vo,a-.03),db(vo,a-.06),db(vo,a-.09))>-50 or db(vo,a)>-50:a-=.01
    while max(db(vo,b+.03*k) for k in range(5))>-50:b+=.01
    return a,b
E={}
for l in sorted({w[3] for w in W}):
    q=[w for w in W if w[3]==l];E[l]=edge(q[0][0]+.05,q[-1][1]-.05)
E[13]=(109.52,110.63)
v0=rd('/tmp/t15/Algieba.wav');q=v0[int(140.1*SR):int(141.05*SR)].copy();q*=sp(vo[int(18*SR):int(110*SR)])/sp(v0[int(19*SR):int(139*SR)]);vo[185*SR:185*SR+len(q)]=q;E[12]=(185.11,185.82)
for i,w in enumerate(W):
    if w[3]==12:w[0],w[1]=[(185.15,185.35),(185.38,185.6),(185.6,185.85)][i-228]
print({k:(round(a,2),round(b,2)) for k,(a,b) in E.items()})
fv=np.sqrt(np.convolve(vo[int(18*SR):int(110*SR)]**2,np.ones(4800)/4800,'same'));ref=np.percentile(fv,88)
C=dict(l='lucky',m='magnum-open',k='makemyday',a='automag',n='mmd2')
def clip(k,a,b):
    x=np.frombuffer(subprocess.run(['ffmpeg','-v','error','-ss',str(a),'-t',str(b-a),'-i',f'/tmp/c15/{C[k]}.mp4','-ac','1','-ar','48000','-f','f32le','-'],capture_output=True).stdout,np.float32).copy()
    f=np.sqrt(np.convolve(x**2,np.ones(4800)/4800,'same'));x*=ref/np.percentile(f,88);x=np.tanh(x*.95)/.95;n=1900;x[:n]*=np.linspace(0,1,n);x[-n:]*=np.linspace(1,0,n);return x
exec(open('/tmp/v7/clips5.py').read());KD={x[0]:x for x in K}
nw=[None]*len(W);Z={};clips=[];ev=[];T=.05;S0={}
for o in order:
    if isinstance(o,int):
        a,b=E[o][0]-.08,E[o][1]+.12;S0[o]=T;_x=vo[int(a*SR):int(b*SR)].copy();_g=float(np.clip(ref/np.percentile(np.sqrt(np.convolve(_x**2,np.ones(4800)/4800,'same')),82 if o!=12 else 90),.6,2.6));_x*=_g;_x=np.tanh(_x*.9)/.9;ev.append((T,_x,'v'))
        for i,w in enumerate(W):
            if w[3]==o:nw[i]=[round(max(w[0],E[o][0])-a+T,3),round(w[1]-a+T,3),w[2],o]
        T+=b-a+gap.get(o,.6);Z[o]=round(T,3)
    else:
        n,k,a,b,cx,tag,sub=KD[o];x=clip(k,a,b);ev.append((T,x,'c'));L=len(x)/SR
        clips.append(dict(n=n,a=round(T,3),b=round(T+L,3),k=k,ss=a,cx=cx,tag=tag,sub=[[round(T+s-a,3),q] for s,q in sub]));T+=L+cg.get(n,.3)
N=int(T*SR);v=np.zeros(N);cl=np.zeros(N);gate=np.ones(N)
for t0,x,q in ev:
    i=int(t0*SR);x=x[:N-i]
    if q=='v':v[i:i+len(x)]+=x
    else:
        cl[i:i+len(x)]+=x;gate[max(0,i-int(.35*SR)):i+len(x)+int(.1*SR)]=0
open(P+'tl.ts','w').write('const tl:any='+json.dumps(dict(total=T,words=nw,Z=Z,clips=clips))+';export default tl;')
np.savez('/tmp/v7/stems.npz',v=v,cl=cl,gate=gate,T=T);json.dump(dict(Z=Z,S0=S0,clips=clips,T=T),open('/tmp/v7/time5.json','w'))
print('total',round(T,1));[print(c['n'],c['a'],c['b']) for c in clips];print(Z)
