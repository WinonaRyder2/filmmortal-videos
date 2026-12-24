import json,subprocess,numpy as np,wave
R='/home/claude/z/';P=json.load(open(R+'b/plan.json'));sr=48000;L=int((P['T'])*sr)+sr
out=np.zeros((L,2),np.float32);act=np.zeros(L//480+2,np.float32);mus=np.zeros((L,2),np.float32)
def dec(a):return np.frombuffer(subprocess.run(['ffmpeg','-v','error']+a+['-ar',str(sr),'-ac','2','-f','f32le','-'],capture_output=True).stdout,np.float32).reshape(-1,2).copy()
def put(b,x,t):
    i=int(t*sr);n=min(len(x),L-i);b[i:i+n]+=x[:n]
nar={}
for a in P['aud']:
    if a[0]=='nar':
        _,c,u,v,t=a
        if c not in nar:nar[c]=dec(['-i',R+f'rec/{c}_cut.wav','-af','loudnorm=I=-16:TP=-1.5:LRA=11'])
        x=nar[c][int(u*sr):int(v*sr)].copy();f=240;x[:f]*=np.linspace(0,1,f)[:,None];x[-f:]*=np.linspace(1,0,f)[:,None];put(out,x,t);act[int(t*100):int((t+len(x)/sr)*100)]=1
    else:
        _,f,a0,d,t=a;x=dec(['-ss',str(a0),'-t',str(d),'-i',f,'-vn','-af','loudnorm=I=-17:TP=-1.5:LRA=11'])
        n=int(.25*sr);x[:n]*=np.linspace(0,1,n)[:,None];n=int(.5*sr);x[-n:]*=np.linspace(1,0,n)[:,None];put(out,x,t-.35);act[int((t-.35)*100):int((t+d)*100)]=2
k=dec(['-i',R+'click.ogg']);k*=.75/np.abs(k).max()
for s in P['shots']:
    if s[0]=='click':
        put(out,k if s[1]<1 or s[2]>2.4 else k*.55,s[1]);act[int(s[1]*100):int((s[1]+min(2.6,s[2]))*100)]=np.maximum(act[int(s[1]*100):int((s[1]+min(2.6,s[2]))*100)],3)
T='/tmp/mus2/';M=dict([('00b','KM I Knew a Guy'),('h','AN HeadingWest'),('deal','KM Guts and Bourbon'),('later','KM Hard Boiled'),('d','KM Bass Vibes'),('04','KM Slow Burn'),('08','KM Hard Boiled'),('09','KM Covert Affair'),('more','KM I Knew a Guy'),('10','KM Spy Glass'),('e2','KM Guts and Bourbon'),('14','KM Guts and Bourbon')])
ch=sorted(P['ch'].items(),key=lambda x:x[1])
for i,(c,t) in enumerate(ch):
    if c not in M or c=='14':continue
    e=ch[i+1][1] if i+1<len(ch) else P['T']
    if c=='e2':e=P['T']
    x=dec(['-i',T+M[c]+'.mp3','-af','loudnorm=I=-20:TP=-3']);need=int((e-t)*sr);x=np.tile(x,(need//len(x)+1,1))[:need];n=int(1.0*sr);x[:n]*=np.linspace(0,1,n)[:,None];x[-n:]*=np.linspace(1,0,n)[:,None];put(mus,x,t)
# music level: low under voice, a little up in pauses, silent under scenes and clicks
g=np.where(act==1,10**(-17/20),np.where(act==0,10**(-11/20),0)).astype(np.float32)
z=act>=2
w=np.ones(41)/41;g=np.convolve(np.pad(g,20,'edge'),w,'valid')
block=np.convolve(z.astype(np.float32),np.ones(61),'same')>0;g=np.where(z,0,np.where(block,g*.35,g));g=np.convolve(np.pad(g,15,'edge'),np.ones(31)/31,'valid')
G=np.interp(np.arange(L)/480,np.arange(len(g)),g).astype(np.float32);out+=mus*G[:,None]
pk=np.abs(out).max();print('peak',pk);out=np.tanh(out*.95)/np.tanh(.95)*.92 if pk>.98 else out
w=wave.open(R+'b/mix.wav','wb');w.setnchannels(2);w.setsampwidth(2);w.setframerate(sr);out=out[:int(P['T']*sr)];w.writeframes((np.clip(out,-1,1)*32767).astype(np.int16).tobytes());w.close();print('ok',len(out)/sr)
