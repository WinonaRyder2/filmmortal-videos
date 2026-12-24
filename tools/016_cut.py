import json,subprocess,numpy as np,wave,re
from faster_whisper import WhisperModel
m=WhisperModel('small.en',device='cpu',compute_type='int8',cpu_threads=2)
def rd(c):
    w=wave.open(f'rec/{c}.wav');return np.frombuffer(w.readframes(w.getnframes()),np.int16).astype(np.float32)/32768
j=json.load(open('rec/10.json'));W=j['words'];a=rd('10')
out=[];T=0
for c in json.load(open('order.json')):
    j=json.load(open(f'rec/{c}.json'));a=rd(c);j['start']={'08':20.74,'09':22.45}.get(c,j['start']);j['end']={'e':78.3}.get(c,j['end']);n=int(.01*24000)
    e=np.array([np.sqrt((a[i:i+n]**2).mean()) for i in range(0,len(a)-n,n)])
    s=int(j['start']*100);t=int(j['end']*100)
    lo=s
    while lo>max(0,s-60) and e[lo]>.006:lo-=1
    hi=min(t,len(e)-1)
    while hi<min(len(e)-1,t+60) and e[hi]>.006:hi+=1
    zz=[(np.diff(np.sign(a[i*n:(i+4)*n]))!=0).mean() for i in range(len(e))];b=len(e)
    while b>0 and zz[b-1]>.4 and e[b-1]>.15:b-=1
    if b<len(e) and b>t-40:hi=min(hi,b-5);print(c,'static cut at',b/100,'speech end',t/100)
    x=a[max(0,lo-3)*n:min(len(a),(hi+4)*n)].copy()
    q=x[-int(.15*24000):];zc=(np.diff(np.sign(q))!=0).mean()
    f=int(.02*24000);x[:f]*=np.linspace(0,1,f);x[-f:]*=np.linspace(1,0,f)
    r=np.sqrt((x[np.abs(x)>.01]**2).mean());x=np.clip(x*(.1/r),-.95,.95)
    w=wave.open(f'rec/{c}_cut.wav','wb');w.setparams((1,2,24000,0,'NONE',''));w.writeframes((x*32767).astype(np.int16).tobytes());w.close()
    y=np.interp(np.arange(0,min(len(x),24000*5),1.5),np.arange(len(x)),x).astype(np.float32);z=x[-24000*5:];z=np.interp(np.arange(0,len(z),1.5),np.arange(len(z)),z).astype(np.float32)
    g=lambda v:''.join(q.text for q in m.transcribe(v,beam_size=5)[0]).strip()
    print(c,round(len(x)/24000,1),'s @',f'{int(T//60)}:{int(T%60):02d}','zc',round(zc,2),'|',g(y)[:60],'...',g(z)[-60:],flush=True)
    out+=[x,np.zeros(int(1.5*24000),np.float32)];T+=len(x)/24000+1.5
x=np.concatenate(out);w=wave.open('nar.wav','wb');w.setparams((1,2,24000,0,'NONE',''));w.writeframes((x*32767).astype(np.int16).tobytes());w.close()
