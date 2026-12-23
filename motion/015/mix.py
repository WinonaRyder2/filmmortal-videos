import numpy as np,subprocess,json,wave
from scipy.signal import lfilter,butter
SR=48000;d=np.load('stems.npz');v,cl,gate=d['v'],d['cl'],d['gate'];N=len(v);T=json.load(open('time5.json'))
x=np.frombuffer(subprocess.run(['ffmpeg','-v','error','-i','/tmp/mus2/KM Hard Boiled.mp3','-af','acompressor=threshold=-24dB:ratio=2.5:attack=30:release=400','-ac','2','-ar','48000','-f','f32le','-'],capture_output=True).stdout,np.float32).reshape(-1,2).copy()
st=int(np.argmax(abs(x).max(1)>.02));x=x[st:]
# music only plays between scenes: use it continuously so no phrase is wasted under a scene
on=gate>.5;m=np.zeros((N,2),np.float32);p=0;i=0
while i<N:
    if on[i]:
        j=i
        while j<N and on[j]:j+=1
        L=j-i;seg=x[p:p+L].copy();f=int(.45*SR);a=np.ones(L);a[:min(f,L)]=np.linspace(0,1,min(f,L))
        r=int(.5*SR);a[-min(r,L):]*=np.linspace(1,0,min(r,L));m[i:j]=seg*a[:,None];p+=max(0,L-int(.5*SR));i=j
    else:i+=1
sp=np.sqrt(np.convolve(v**2,np.ones(4800)/4800,'same'));ref=np.percentile(sp[sp>1e-4],70);mr=np.sqrt((m[on]**2).mean());m*=ref/mr
b,a=butter(2,3/(SR/2));e=np.clip(lfilter(b,a,sp)/ref*2.2,0,1);g=10**((-15.5-4.5*e)/20)   # about 15 dB under the voice in gaps, 20 under speech
m*=g[:,None];f=int(2.4*SR);m[-f:]*=np.linspace(1,0,f)[:,None]
out=(v*.8+cl*.8)[:,None]+m*.8;out/=max(1,abs(out).max()/.97)
w=wave.open('mix5.wav','w');w.setparams((2,2,SR,0,'NONE',''));w.writeframes((out*32767).astype('<i2').tobytes());w.close();print('music used',round(p/SR),'of',round(len(x)/SR),'s')
