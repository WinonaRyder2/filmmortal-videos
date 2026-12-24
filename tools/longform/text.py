"""Burn on-screen text only into the shots that have text, then join everything without re-encoding."""
import json,re,hashlib,subprocess,os,time
from concurrent.futures import ThreadPoolExecutor
t0=time.time();R='/home/claude/z/b/';P=json.load(open(R+'plan.json'));L=[l.split("'")[1] for l in open(R+'list.txt')];os.makedirs(R+'t',exist_ok=True)
tot=round(P['T']*30);S=P['shots'];B=[round(s[1]*30) for s in S]+[tot]
J=[(i,B[i],B[i+1]) for i in range(len(S)) if B[i+1]>B[i]];assert len(J)==len(L)
h=lambda x:sum(float(v)*60**k for k,v in enumerate(reversed(x.split(':'))))
txt=open(R+'o.ass').read();head,ev=txt.split('Text\n',1)[0],[l for l in txt.split('\n') if l.startswith('Dialogue')]
E=[(h(e.split(',')[1]),h(e.split(',')[2]),e) for e in ev]
def one(a):
    (i,f0,f1),src=a;s,e=f0/30,f1/30;hit=[(round(x-s,2),round(y-s,2),l.split(',',3)[3]) for x,y,l in E if x<e and y>s]
    if not hit:return src
    k=hashlib.md5(json.dumps([src,hit,head.count('Style')]).encode()).hexdigest()[:14];o=f't/{k}.mp4'
    if not os.path.exists(R+o):
        r=subprocess.run(['ffmpeg','-v','error','-y','-i',R+src,'-vf',f'setpts=PTS+{s:.5f}/TB,ass={R}o.ass,setpts=PTS-STARTPTS','-an','-r','30','-frames:v',str(f1-f0),'-c:v','libx264','-preset','veryfast','-crf','18','-pix_fmt','yuv420p','-video_track_timescale','15360','-threads','2',R+o+'.x.mp4'],capture_output=True,text=True)
        if r.returncode:print('FAIL',i,r.stderr[-200:]);return src
        os.replace(R+o+'.x.mp4',R+o)
    return o
with ThreadPoolExecutor(2) as ex:F=list(ex.map(one,zip(J,L)))
print(sum(f[0]=='t' for f in F),'of',len(F),'shots have text',round(time.time()-t0),'s',flush=True)
open(R+'list2.txt','w').write(''.join(f"file '{f}'\n" for f in F))
subprocess.run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i',R+'list2.txt','-i',R+'mix.wav','-map','0:v','-map','1:a','-c:v','copy','-af','loudnorm=I=-15:TP=-1.5:LRA=14','-ar','48000','-c:a','aac','-b:a','256k','-movflags','+faststart',R+'final.mp4'],check=True)
print('FINAL',round(time.time()-t0),'s',flush=True)
