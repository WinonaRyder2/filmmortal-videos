import json,subprocess,sys,os,re,hashlib
from PIL import Image,ImageFilter,ImageDraw,ImageFont
from concurrent.futures import ThreadPoolExecutor
R='/home/claude/z/';P=json.load(open(R+'b/plan.json'));fs=30
# active picture of each file
CR=R+'b/crops.json';cr=json.load(open(CR)) if os.path.exists(CR) else {}
def probe(f):
    if f in cr:return cr[f]
    o=subprocess.run(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=width,height,sample_aspect_ratio','-of','json',f],capture_output=True,text=True).stdout
    q=json.loads(o)['streams'][0];sar=q.get('sample_aspect_ratio','1:1');a,b=map(int,sar.split(':')) if ':' in sar and sar!='0:1' else (1,1)
    # sample frames where this file is used
    ts=[s[4]+.3 for s in P['shots'] if s[0] in('film','scene') and s[3]==f][:14];bx=[]
    for t in ts:
        g=subprocess.run(['ffmpeg','-v','error','-ss',str(t),'-i',f,'-frames:v','1','-vf','scale=iw:ih,format=gray','-f','rawvideo','-'],capture_output=True).stdout
        import numpy as np
        if len(g)<q['width']*q['height']:continue
        m=np.frombuffer(g,np.uint8)[:q['width']*q['height']].reshape(q['height'],q['width'])>30
        ys=np.where(m.mean(1)>.02)[0];xs=np.where(m.mean(0)>.02)[0]
        if len(ys)>40 and len(xs)>40:bx.append((xs[0],ys[0],xs[-1]+1,ys[-1]+1))
    x0=min(b[0] for b in bx);y0=min(b[1] for b in bx);x1=max(b[2] for b in bx);y1=max(b[3] for b in bx)
    x0+=2;y0+=2;x1-=2;y1-=2
    if 'superman2' in f:x0,y0,x1,y1=2,max(y0,52),q['width']-2,min(y1,428)
    cr[f]=[int(x0),int(y0),int((x1-x0)//2*2),int((y1-y0)//2*2),a/b];return cr[f]
for f in {s[3] for s in P['shots'] if s[0] in('film','scene')}:
    c=probe(f);print(f.split('/')[-1],c,'ratio',round(c[2]*c[4]/c[3],2))
json.dump(cr,open(CR,'w'))
FN='/usr/share/fonts/opentype/inter/InterDisplay-Black.otf'
exec(open(R+'edit.py').read().split('tok=lambda')[0])
def canvas(k):
    o=R+f'b/ph_{k}.jpg'
    if os.path.exists(o):return o
    im=Image.open(R+'zm/'+PH[k]).convert('RGB');W,H=2880,1620;r=im.width/im.height
    if r>1.25 and k!='factory':
        s=max(W/im.width,H/im.height);j=im.resize((int(im.width*s)+1,int(im.height*s)+1));bg=j.crop(((j.width-W)//2,(j.height-H)//2,(j.width-W)//2+W,(j.height-H)//2+H))
    else:
        s=max(480/im.width,270/im.height);j=im.resize((int(im.width*s)+1,int(im.height*s)+1)).crop((0,0,480,270)).filter(ImageFilter.GaussianBlur(14)).resize((W,H)).point(lambda v:int(v*.42))
        s=min(W*.9/im.width,H*.9/im.height);i2=im.resize((int(im.width*s),int(im.height*s)));bg=j;bg.paste(i2,((W-i2.width)//2,(H-i2.height)//2))
    bg.save(o,quality=93);return o
def endcard():
    im=Image.new('RGB',(1920,1080),'#07201E');d=ImageDraw.Draw(im)
    def t(y,s,z,c):
        f=ImageFont.truetype(FN,z);w=d.textlength(s,font=f);d.text(((1920-w)/2,y),s,font=f,fill=c)
    t(150,'Want your brand in a real movie?',70,'#F6F3E6');t(275,'filmmortal.com',190,'#2BE3CB');t(505,'Link in the description',52,'#F6F3E6')
    ws=[ImageDraw.Draw(im).textlength(s,font=ImageFont.truetype(FN,64))+96 for s in('LIKE','SHARE','SUBSCRIBE')];x=(1920-sum(ws)-124)/2
    for s in('LIKE','SHARE','SUBSCRIBE'):
        f=ImageFont.truetype(FN,64);w=d.textlength(s,font=f)+96;d.rounded_rectangle((x,690,x+w,810),24,fill='#00B4A0');d.text((x+48,711),s,font=f,fill='#07201E');x+=w+62
    t(890,'What is the best lighter scene in any movie?',50,'#F6F3E6');im.save(R+'b/end.jpg',quality=95)
endcard();[canvas(k) for k in PH]
E=['-an','-r','30','-c:v','libx264','-preset','veryfast','-crf','17','-pix_fmt','yuv420p','-video_track_timescale','15360','-threads','2']
def one(a):
    i,s,n=a;key=json.dumps([s[0],n]+list(s[3:]));o=R+'b/s/'+hashlib.md5(key.encode()).hexdigest()[:14]+'.mp4';kf=o+'.k'
    if os.path.exists(o) and os.path.exists(kf):return
    k=s[0];tail='fps=30,tpad=stop_mode=clone:stop_duration=6,setsar=1,format=yuv420p'
    if k in('film','scene'):
        x,y,w,h,sar=cr[s[3]];ra=w*sar/h;pre=f'crop={w}:{h}:{x}:{y},scale=trunc({w*sar}/2)*2:{h},setsar=1'
        if k=='film':vf=f'{pre},scale=1920:1080:force_original_aspect_ratio=increase:flags=lanczos,crop=1920:1080,{tail}'
        elif ra>1.6:vf=f'{pre},scale=1920:1080:force_original_aspect_ratio=decrease:flags=lanczos,pad=1920:1080:-1:-1:black,{tail}'
        else:vf=f'{pre},split[a][b];[a]scale=240:135,gblur=6,eq=brightness=-.18,scale=1920:1080[c];[b]scale=-2:1080:flags=lanczos[d];[c][d]overlay=(W-w)/2:0,{tail}'
        d=s[2]-(1.0 if k=='scene' else 0)
        if k=='scene':vf+=f',fade=in:0:8,fade=out:{max(0,int(d*30)-10)}:10'
        c=['-ss',str(s[4]),'-t',str(round(d+.2,3)),'-i',s[3],'-vf',vf] if k=='film' else ['-ss',str(s[4]),'-t',str(round(d,3)),'-i',s[3],'-vf',vf]
        if k=='scene':c[-1]=c[-1].replace('tpad=stop_mode=clone:stop_duration=6','tpad=stop_mode=add:color=black:stop_duration=6')
    elif k=='photo':
        z=(int(hashlib.md5(key.encode()).hexdigest(),16)%2==0);e=f"1+0.07*on/{n}" if z else f"1.07-0.07*on/{n}"
        c=['-i',R+f'b/ph_{s[3]}.jpg','-vf',f"zoompan=z='{e}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={n}:s=1920x1080:fps=30,setsar=1,format=yuv420p"]
    elif k=='click':
        lst=[('shut',.4),('open',.7),('flame',.95),('shut',9)]
        c=[];
        for q,d in lst:c+=['-loop','1','-framerate','30','-t',str(d),'-i',R+f'b/ph_{q}.jpg']
        c+=['-filter_complex',''.join(f'[{j}:v]scale=1920:1080,setsar=1[v{j}];' for j in range(4))+'[v0][v1][v2][v3]concat=n=4,format=yuv420p']
    elif k=='hold':c=['-f','lavfi','-i','color=black:s=1920x1080:r=30','-vf','format=yuv420p']
    else:c=['-loop','1','-framerate','30','-i',R+'b/end.jpg','-vf','setsar=1,format=yuv420p']
    t=o+f'.{i}.tmp.mp4';r=subprocess.run(['ffmpeg','-v','error','-y']+c+['-frames:v',str(n)]+E+[t],capture_output=True,text=True)
    if r.returncode:print('FAIL',i,s,r.stderr[-300:],flush=True);return
    os.replace(t,o);open(kf,'w').write(key)
J=[];tot=round(P['T']*30)
for i,s in enumerate(P['shots']):
    a=round(s[1]*30);b=round(P['shots'][i+1][1]*30) if i+1<len(P['shots']) else tot
    if b>a:J.append((i,s,b-a))
print(len(J),'shots',flush=True)
with ThreadPoolExecutor(2) as ex:list(ex.map(one,J))
open(R+'b/list.txt','w').write(''.join(f"file 's/{hashlib.md5(json.dumps([s[0],n]+list(s[3:])).encode()).hexdigest()[:14]}.mp4'\n" for i,s,n in J));print('DONE',tot,flush=True)
